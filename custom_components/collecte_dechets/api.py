"""Recherche de la ville (geo.api.gouv.fr), de l'adresse et des collectes (Publidata). Lecture seule, sans compte."""
from __future__ import annotations

from html import unescape
from math import asin, cos, radians, sin, sqrt
import re
from typing import Any

import aiohttp

CITIES_URL = "https://geo.api.gouv.fr/communes"
GEOCODER_URL = "https://api.publidata.io/v2/geocoder"
SEARCH_URL = "https://api.publidata.io/v2/search"
TIMEOUT = aiohttp.ClientTimeout(total=30)
# Publidata ajoute à toutes les adresses de France ses propres collectes de démonstration.
DEMO_OWNER = "publidata"


class ApiError(Exception):
    """Le service ne répond pas, ou répond autre chose que prévu."""


async def _get(session: aiohttp.ClientSession, url: str, params: dict[str, Any]) -> Any:
    try:
        async with session.get(url, params=params, timeout=TIMEOUT) as response:
            response.raise_for_status()
            return await response.json()
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        # Pas de détail de l'erreur : il contiendrait l'adresse.
        raise ApiError(f"{url} : {type(err).__name__}") from None


async def cities(session: aiohttp.ClientSession, query: str) -> list[dict[str, str]]:
    """Communes qui correspondent à un nom ou à un code postal : [{code, name, postcode}]."""
    query = query.strip()
    postal = query.isdigit() and len(query) == 5
    params = {"fields": "nom,code,codesPostaux", "limit": "20"}
    params |= {"codePostal": query} if postal else {"nom": query, "boost": "population"}
    found = await _get(session, CITIES_URL, params)
    if not isinstance(found, list):
        raise ApiError("communes : réponse inattendue")
    return [
        {
            "code": c["code"],
            "name": c["nom"],
            "postcode": query if postal else next(iter(c.get("codesPostaux") or []), ""),
        }
        for c in found
    ]


async def addresses(session: aiohttp.ClientSession, city_code: str, query: str) -> list[dict[str, Any]]:
    """Adresses de la commune : [{id, label, lat, lon}]."""
    params = {"q": query, "citycode": city_code, "limit": "10", "lookup": "publidata"}
    found = await _get(session, GEOCODER_URL, params)
    out = []
    try:
        for feature in found[0]["data"]["features"] if found else []:
            lon, lat = feature["geometry"]["coordinates"]
            place = feature["properties"]
            if place.get("type") != "municipality":  # la commune est déjà filtrée par le service
                out.append({"id": place["id"], "label": place["label"], "lat": lat, "lon": lon})
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as err:
        raise ApiError("adresses : réponse inattendue") from err
    return out


def plain(text: Any) -> str:
    """Texte sans balises HTML."""
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>", "\n", str(text or ""))
    lines = (" ".join(line.split()) for line in unescape(re.sub(r"<[^>]+>", "", text)).splitlines())
    return "\n".join(line for line in lines if line)


def _owner(source: dict[str, Any]) -> str | None:
    return next((m.get("name") for m in source.get("maintainers") or [] if m.get("role") == "owner"), None)


def _is_demo(source: dict[str, Any]) -> bool:
    return (_owner(source) or "").strip().lower() == DEMO_OWNER


def _filled(text: str) -> bool:
    """Faux si le champ a gardé le texte d'exemple de Publidata."""
    return bool(text) and not re.match(r"(?i)exemple de |déchet \d+$", text)


def _guide(metas: dict[str, Any], key: str) -> list[str]:
    items = metas.get(key)
    return [i for i in (plain(x) for x in items) if _filled(i)] if isinstance(items, list) else []


def keep(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Garde l'utile de chaque collecte."""
    out = []
    for hit in hits:
        source = hit["_source"]
        metas = source.get("metas") or {}
        if _is_demo(source) or not metas.get("garbage_types"):
            continue
        rules = plain(metas.get("collection_rules_blurb"))
        out.append({
            "id": source.get("id"),
            "mode": metas.get("collection_mode"),
            "sector": metas.get("sectorization") == "single",
            "types": metas["garbage_types"],
            "housings": [t["slug"] for t in source.get("public_types") or []],
            "owner": _owner(source),
            "schedules": [
                {k: s.get(k) for k in ("schedule_type", "opening_hours", "start_at", "end_at")}
                for s in source.get("schedules") or []
            ],
            "accepted": _guide(metas, "accepted_waste"),
            "refused": _guide(metas, "rejected_waste"),
            "rules": rules if _filled(rules) else "",
            "contacts": {
                c["type"]: c["metas"]["value"]
                for c in source.get("contacts") or [] if c.get("type") and (c.get("metas") or {}).get("value")
            },
            "places": sum(p.get("type") == "Facility" for p in source.get("serviceables") or []),
            "instances": [i["id"] for i in source.get("instances") or [] if i.get("type") == "WasteCollection"],
        })
    return out


async def _search(session: aiohttp.ClientSession, params: dict[str, Any]) -> list[dict[str, Any]]:
    found = await _get(session, SEARCH_URL, {"size": "999", **params})
    try:
        return found["hits"]["hits"]
    except (KeyError, TypeError) as err:
        raise ApiError("recherche : réponse inattendue") from err


async def services(session: aiohttp.ClientSession, address_id: str, lat: float, lon: float) -> list[dict[str, Any]]:
    """Toutes les façons de se débarrasser de ses déchets à cette adresse : camion, points de tri, déchèteries."""
    hits = await _search(session, {
        "types[]": "Platform::Services::WasteCollection", "address_id": address_id, "lat": str(lat), "lon": str(lon)
    })
    try:
        return keep(hits)
    except (AttributeError, KeyError, TypeError) as err:
        raise ApiError("collectes : réponse inattendue") from err


async def alerts(
    session: aiohttp.ClientSession, instances: list[int], address_id: str, lat: float, lon: float
) -> list[dict[str, Any]]:
    """Alertes publiées par la collectivité, de la plus récente à la plus ancienne."""
    if not instances:
        return []
    hits = await _search(session, {
        "types[]": "Alert", "instances[]": [str(i) for i in instances],
        "address_id": address_id, "lat": str(lat), "lon": str(lon),
    })
    out: dict[tuple[str, str], dict[str, Any]] = {}
    try:
        for source in (h["_source"] for h in hits):
            start = source.get("start_at") or source.get("created_at")
            if _is_demo(source) or not source.get("name") or not start:
                continue
            alert = {
                "id": str(source["id"]), "title": plain(source["name"]), "text": plain(source.get("blurb")),
                "start": start, "end": source.get("end_at"),
            }
            out.setdefault((alert["title"], start[:10]), alert)
    except (AttributeError, KeyError, TypeError) as err:
        raise ApiError("alertes : réponse inattendue") from err
    return sorted(out.values(), key=lambda a: a["start"], reverse=True)


def distance(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
    """Mètres à vol d'oiseau."""
    a, b = radians(lat1), radians(lat2)
    h = sin((b - a) / 2) ** 2 + cos(a) * cos(b) * sin(radians(lon2 - lon1) / 2) ** 2
    return round(12_742_000 * asin(sqrt(h)))


async def places(session: aiohttp.ClientSession, service_id: str, lat: float, lon: float) -> list[dict[str, Any]]:
    """Lieux d'une collecte (déchèteries, points de tri), du plus proche au plus loin."""
    hits = await _search(session, {"types[]": "Platform::Facility", "services[]": str(service_id)})
    out = []
    try:
        for source in (h["_source"] for h in hits):
            where = source.get("location")
            if not where:
                continue
            out.append({
                "name": plain(source.get("name")), "address": plain(source.get("address")),
                "lat": where["lat"], "lon": where["lon"], "hours": source.get("opening_hours"),
                "status": source.get("facility_status"), "distance": distance(lat, lon, where["lat"], where["lon"]),
            })
    except (AttributeError, KeyError, TypeError) as err:
        raise ApiError("lieux : réponse inattendue") from err
    return sorted(out, key=lambda x: x["distance"])


def truck(found: list[dict[str, Any]], housing: str) -> list[dict[str, Any]]:
    """Collectes en porte-à-porte du secteur."""
    return [s for s in for_housing(found, housing) if s["mode"] == "truck" and s["sector"] and s["schedules"]]


def for_housing(found: list[dict[str, Any]], housing: str) -> list[dict[str, Any]]:
    """Une collecte sans type de logement vaut pour tous."""
    return [s for s in found if not s["housings"] or housing in s["housings"]]
