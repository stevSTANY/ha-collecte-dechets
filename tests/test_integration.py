"""Page de configuration et entités dans un vrai Home Assistant, avec des réponses inventées."""
from datetime import date, datetime, timedelta, timezone

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

from custom_components.collecte_dechets import api
from custom_components.collecte_dechets.const import DOMAIN

HOUSE, FLAT = "individual_housing", "collective_housing"


def city(code, name, *postcodes):
    return {"code": code, "nom": name, "codesPostaux": list(postcodes)}


def places(*names):
    return [{"data": {"features": [
        {"geometry": {"coordinates": [2.0, 48.0]},
         "properties": {"id": f"99001_{n}", "label": n, "citycode": "99001", "type": "housenumber"}} for n in names
    ]}}]


def hit(kind, hours, owner="Agglo inventée", housings=(), sector="single", schedule_type="regular", mode="truck", places=0, **metas):
    return {"_source": {
        "id": f"{mode}-{kind}", "instances": [{"id": 7, "type": "WasteCollection"}, {"id": 8, "type": "Connector"}],
        "serviceables": [{"type": "Facility"}] * places,
        "contacts": [{"type": "PhoneNumber", "metas": {"value": "00 00 00 00 00"}}, {"type": "Email", "metas": None}],
        "metas": {"sectorization": sector, "collection_mode": mode, "garbage_types": [kind] if isinstance(kind, str) else kind, **metas},
        "maintainers": [{"role": "owner", "name": owner}], "public_types": [{"slug": h} for h in housings],
        "schedules": [{"schedule_type": schedule_type, "opening_hours": hours, "start_at": None, "end_at": None}],
    }}


DEMO = hit("sapin", "Mo-Su", owner="Publidata")
CENTER = hit("omr", "", sector="multiple", mode="recycling_center", places=2)
BINS = hit("verre", "", sector="multiple", mode="recycling_bin", places=3)


def alert(n, title, start, end=None, owner="Agglo inventée"):
    return {"_source": {"id": n, "name": title, "blurb": f"<p>Texte&nbsp;<b>{n}</b><br>suite</p>", "start_at": start, "end_at": end,
                        "maintainers": [{"role": "owner", "name": owner}]}}


def place(name, lat, hours="24/7"):
    return {"_source": {"name": name, "address": f"rue {name}", "location": {"lat": lat, "lon": 2.0}, "opening_hours": hours, "facility_status": "opened"}}


ALERTS = [alert(1, "Déchèteries fermées", "2026-12-20T08:00:00.000Z"), alert(2, "Finie", "2026-12-01T08:00:00.000Z", "2026-12-02T08:00:00.000Z"),
          alert(3, "Démo", "2026-12-20T08:00:00.000Z", owner="Publidata"), alert(4, "Trop vieille", "2026-06-01T08:00:00.000Z")]
PLACES = {"recycling_center-omr": [place("Loin", 49.0), place("Près", 48.01, "Mo-Sa 09:00-12:45,14:00-17:45; PH off")],
          "recycling_bin-verre": [place("B", 48.02), place("A", 48.001)]}
HITS = [hit("omr", "We", housings=[HOUSE]), hit("omr", "Mo", housings=[FLAT]), hit("emb", "week 1-53 We"),
        hit("verre", "Fr[1]"), hit("nouveau", "Th"), hit("dv", "Mo-Su", sector="multiple"), DEMO]


@pytest.fixture
def web(aioclient_mock):
    def answer(cities=(), addresses=None, hits=None, status=200, alerts=()):
        aioclient_mock.clear_requests()
        aioclient_mock.get(api.CITIES_URL, json=list(cities))
        aioclient_mock.get(api.GEOCODER_URL, json=addresses if addresses is not None else places("1 rue Test"))
        async def search(method, url, data):
            kind = url.query["types[]"]
            assert kind != "Alert" or url.query.getall("instances[]") == ["7"]
            found = (HITS if hits is None else hits) if "WasteCollection" in kind else (
                alerts if kind == "Alert" else PLACES[url.query["services[]"]])
            return AiohttpClientMockResponse(method, url, status=status, json={"hits": {"hits": list(found)}})
        aioclient_mock.get(api.SEARCH_URL, side_effect=search)
        return aioclient_mock
    return answer


async def start(hass):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})


async def send(hass, result, data):
    return await hass.config_entries.flow.async_configure(result["flow_id"], data)


async def add(hass, housing=HOUSE):
    r = await send(hass, await start(hass), {"city": "Testville"})
    assert r["step_id"] == "address" and r["description_placeholders"] == {"city": "Testville"}
    r = await send(hass, r, {"address": "1 rue Test", "housing": housing})
    await hass.async_block_till_done()
    return r


async def test_flow_and_entities(hass, web, freezer):
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to("2026-12-28 12:00:00+00:00")  # lundi
    mock = web([city("99001", "Testville", "99000")])
    r = await add(hass)
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["title"] == "Poubelles Testville", r
    assert r["data"]["city_code"] == "99001" and r["data"]["housing"] == HOUSE
    search = [c for c in mock.mock_calls if 'WasteCollection' in c[1].query.get('types[]', '')][-1][1].query
    assert search["address_id"] == "99001_1 rue Test" and search["lat"] == "48.0" and search["lon"] == "2.0"

    states = {s.entity_id: s for s in hass.states.async_all()}
    assert states["sensor.poubelles_household_waste"].state == "2026-12-30"
    assert states["sensor.poubelles_household_waste"].attributes["jours_restants"] == 2
    assert states["sensor.poubelles_glass"].state == "2027-01-01" and states["sensor.poubelles_nouveau"].state == "2026-12-31"
    assert states["sensor.poubelles_to_put_out"].state == "Ordures ménagères + Emballages"
    assert states["sensor.poubelles_days_until_collection"].state == "2"
    assert states["binary_sensor.poubelles_collection_tomorrow"].state == "off"
    assert not any("christmas" in e or "garden" in e for e in states), "démonstration ou collecte générale non écartée"
    events = await hass.services.async_call("calendar", "get_events", {
        "entity_id": "calendar.poubelles_collections", "start_date_time": "2026-12-30 00:00:00", "end_date_time": "2027-01-02 00:00:00",
    }, blocking=True, return_response=True)
    found = [(e["start"], e["summary"]) for e in events["calendar.poubelles_collections"]["events"]]
    assert sorted(found) == [("2026-12-30", "Emballages"), ("2026-12-30", "Ordures ménagères"), ("2026-12-31", "Nouveau"), ("2027-01-01", "Verre")]

    # À minuit, tout avance sans nouvelle lecture.
    calls = mock.call_count
    freezer.move_to("2026-12-28 23:00:06+00:00")
    async_fire_time_changed(hass, datetime(2026, 12, 28, 23, 0, 6, tzinfo=timezone.utc))
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.poubelles_collection_tomorrow").state == "on"
    assert hass.states.get("sensor.poubelles_days_until_collection").state == "1"

    # Une nouvelle lecture a lieu toute seule et le calendrier modifié est suivi.
    web(hits=[hit("omr", "Sa"), hit("bio", "Su")])
    freezer.tick(timedelta(hours=13))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.poubelles_household_waste").state == "2027-01-02"
    assert hass.states.get("sensor.poubelles_organic_waste").state == "2027-01-03"

    # Panne du service : le dernier calendrier sert encore, puis plus après 30 jours.
    entry = r["result"]
    web(status=500)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert hass.states.get("sensor.poubelles_household_waste").state == "2027-01-02"
    freezer.tick(timedelta(days=31))
    await hass.config_entries.async_reload(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert await hass.config_entries.async_remove(entry.entry_id)


async def test_housing_and_duplicates(hass, web, freezer):
    freezer.move_to("2026-12-28 12:00:00+00:00")
    web([city("99001", "Testville", "99000")])
    assert (await add(hass, FLAT))["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get("sensor.poubelles_household_waste").state == "2026-12-28"
    r = await add(hass, FLAT)
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "already_configured"


async def test_errors_and_lists(hass, web):
    web([])
    r = await send(hass, await start(hass), {"city": "Nullepart"})
    assert r["errors"] == {"city": "city_not_found"}
    web([city("99001", "Testville", "99000"), city("99002", "Testville-sur-Mer")])
    r = await send(hass, r, {"city": "Testville"})
    assert r["step_id"] == "city"
    web(addresses=[], hits=[])
    r = await send(hass, r, {"city_code": "99001"})
    r = await send(hass, r, {"address": "rien", "housing": HOUSE})
    assert r["errors"] == {"address": "address_not_found"}
    web(hits=[DEMO])
    r = await send(hass, r, {"address": "1 rue Test", "housing": HOUSE})
    assert r["errors"] == {"base": "not_covered"}
    web(status=500)
    r = await send(hass, r, {"address": "1 rue Test", "housing": HOUSE})
    assert r["errors"] == {"base": "cannot_connect"}
    web(addresses=places("1 rue A", "1 rue B"))
    r = await send(hass, r, {"address": "1 rue", "housing": HOUSE})
    assert r["step_id"] == "pick"
    r = await send(hass, r, {"address_id": "99001_1 rue B"})
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["data"]["address"] == "1 rue B"


async def test_reconfigure(hass, web):
    web([city("99001", "Testville", "99000")])
    entry = (await add(hass))["result"]
    ids = {s.entity_id for s in hass.states.async_all()}
    web([city("99001", "Testville", "99000")], addresses=places("9 rue Neuve"))
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id})
    r = await send(hass, r, {"city": "99000"})
    r = await send(hass, r, {"address": "9 rue Neuve", "housing": HOUSE})
    await hass.async_block_till_done()
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "reconfigure_successful"
    assert entry.data["address"] == "9 rue Neuve" and ids == {s.entity_id for s in hass.states.async_all()}


async def test_alerts_and_places(hass, web, freezer):
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to("2026-12-28 12:00:00+00:00")  # lundi 13 h, heure de Paris
    guide = {"accepted_waste": ["Pots", "déchet 1"], "collection_rules_blurb": "<p>La veille au soir</p>"}
    hits = [hit("verre", "Mo", **guide), hit("omr", "Fr"), hit("omr", "PH off", schedule_type="closed"), CENTER, BINS]
    hits[1]["_source"]["schedules"] += hits.pop(2)["_source"]["schedules"]
    web([city("99001", "Testville", "99000")], hits=hits, alerts=ALERTS)
    entry = (await add(hass))["result"]
    await hass.async_block_till_done(wait_background_tasks=True)
    get = lambda name: hass.states.get(name)
    glass = get("sensor.poubelles_glass").attributes
    assert glass["accepte"] == ["Pots"] and glass["consigne"] == "La veille au soir" and "refuse" not in glass
    assert get("sensor.poubelles_days_until_verre").state == "0" and get("binary_sensor.poubelles_collection_today").state == "on"
    assert get("sensor.poubelles_next_cancelled_collection").state == "2027-01-01"
    assert get("sensor.poubelles_last_collection").state == "2026-12-21" and get("sensor.poubelles_collections_in_7_days").state == "1"
    assert get("sensor.poubelles_number_of_alerts").state == "1" and get("binary_sensor.poubelles_alert_in_progress").state == "on"
    assert get("sensor.poubelles_latest_alert").state == "Déchèteries fermées"
    assert get("sensor.poubelles_latest_alert").attributes["texte"] == "Texte 1\nsuite"
    assert get("event.poubelles_new_alert").state == "unknown", "une alerte déjà là à l'installation n'est pas nouvelle"
    assert get("sensor.poubelles_local_authority").attributes["telephone"] == "00 00 00 00 00"

    near = get("sensor.poubelles_nearest_recycling_centre")
    assert near.state == "Près" and near.attributes["distance_km"] == 1.1 and near.attributes["autres"][0]["nom"] == "Loin"
    assert near.attributes["horaires"]["2026-12-28"] == ["09:00-12:45", "14:00-17:45"] and near.attributes["horaires"]["2027-01-01"] == []
    assert get("binary_sensor.poubelles_recycling_centre_open").state == "off"
    assert get("binary_sensor.poubelles_recycling_centre_open").attributes["alertes_a_verifier"] == ["Déchèteries fermées"]
    assert get("sensor.poubelles_recycling_centre_opens").state == "2026-12-28T13:00:00+00:00"
    assert get("sensor.poubelles_recycling_centre_closes").state == "2026-12-28T16:45:00+00:00"
    assert get("sensor.poubelles_drop_off_point_verre").state == "111"
    freezer.move_to("2026-12-28 13:00:05+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert get("binary_sensor.poubelles_recycling_centre_open").state == "on"

    # Une nouvelle alerte déclenche l'événement une seule fois, même après un redémarrage.
    mock = web(hits=hits, alerts=[*ALERTS, alert(9, "Neige", "2026-12-28T20:00:00.000Z", "2026-12-30T00:00:00.000Z")])
    freezer.tick(timedelta(hours=13))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    event = get("event.poubelles_new_alert")
    assert event.attributes["titre"] == "Neige" and event.state.startswith("2026-12-29")
    assert not any("Facility" in c[1].query.get("types[]", "") for c in mock.mock_calls), "les lieux sont relus une fois par semaine"
    freezer.tick(timedelta(seconds=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert get("event.poubelles_new_alert").state in (event.state, "unknown")
    assert get("sensor.poubelles_nearest_recycling_centre").state == "Près"
    freezer.move_to("2026-12-30 08:00:05+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert get("sensor.poubelles_number_of_alerts").state == "1", "l'alerte finie disparaît"


@pytest.mark.parametrize(("site", "link"), [
    ("https://www.example.fr/dechets", "https://www.example.fr/dechets"), ("http://example.fr", "http://example.fr"),
    ("www.example.fr", None), ("ftp://example.fr", None), ("https://", None), ("http://example.fr:port", None),
])
async def test_website(hass, web, freezer, site, link):
    """Un site sans http(s):// ne doit pas empêcher l'ajout des capteurs."""
    freezer.move_to("2026-12-28 12:00:00+00:00")
    truck = hit("omr", "We")
    truck["_source"]["contacts"].append({"type": "Website", "metas": {"value": site}})
    web([city("99001", "Testville", "99000")], hits=[truck])
    entry = (await add(hass))["result"]
    assert hass.states.get("sensor.poubelles_household_waste").state == "2026-12-30"
    assert hass.states.get("sensor.poubelles_local_authority").attributes["site"] == site
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.configuration_url == link
