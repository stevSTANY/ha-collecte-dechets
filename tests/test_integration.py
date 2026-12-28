"""Page de configuration et entités dans un vrai Home Assistant, avec des réponses inventées."""
from datetime import date, datetime, timedelta, timezone

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import async_fire_time_changed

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


def hit(kind, hours, owner="Agglo inventée", housings=(), sector="single", schedule_type="regular"):
    return {"_source": {
        "metas": {"sectorization": sector, "garbage_types": [kind] if isinstance(kind, str) else kind},
        "maintainers": [{"role": "owner", "name": owner}], "public_types": [{"slug": h} for h in housings],
        "schedules": [{"schedule_type": schedule_type, "opening_hours": hours, "start_at": None, "end_at": None}],
    }}


DEMO = hit("sapin", "Mo-Su", owner="Publidata")
HITS = [hit("omr", "We", housings=[HOUSE]), hit("omr", "Mo", housings=[FLAT]), hit("emb", "week 1-53 We"),
        hit("verre", "Fr[1]"), hit("nouveau", "Th"), hit("dv", "Mo-Su", sector="multiple"), DEMO]


@pytest.fixture
def web(aioclient_mock):
    def answer(cities=(), addresses=None, hits=None, status=200):
        aioclient_mock.clear_requests()
        aioclient_mock.get(api.CITIES_URL, json=list(cities))
        aioclient_mock.get(api.GEOCODER_URL, json=addresses if addresses is not None else places("1 rue Test"))
        aioclient_mock.get(api.SEARCH_URL, json={"hits": {"hits": HITS if hits is None else hits}}, status=status)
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
    search = [c for c in mock.mock_calls if str(c[1]).startswith(api.SEARCH_URL)][-1][1].query
    assert search["address_id"] == "99001_1 rue Test" and search["lat"] == "48.0" and search["lon"] == "2.0"

    states = {s.entity_id: s for s in hass.states.async_all()}
    print(sorted(states))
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
