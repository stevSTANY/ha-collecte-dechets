"""Recherche de la ville (geo.api.gouv.fr), de l'adresse et des collectes (Publidata). Lecture seule, sans compte."""
from __future__ import annotations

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


async def _get(session: aiohttp.ClientSession, url: str, params: dict[str, str]) -> Any:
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


def keep(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Garde l'utile des collectes de secteur : [{types, housings, owner, schedules}]."""
    out = []
    for hit in hits:
        source = hit["_source"]
        metas = source.get("metas") or {}
        owners = [m.get("name") or "" for m in source.get("maintainers") or [] if m.get("role") == "owner"]
        if any(o.strip().lower() == DEMO_OWNER for o in owners):
            continue
        if metas.get("sectorization") != "single" or not metas.get("garbage_types") or not source.get("schedules"):
            continue
        out.append({
            "types": metas["garbage_types"],
            "housings": [t["slug"] for t in source.get("public_types") or []],
            "owner": owners[0] if owners else None,
            "schedules": [
                {k: s.get(k) for k in ("schedule_type", "opening_hours", "start_at", "end_at")}
                for s in source["schedules"]
            ],
        })
    return out


async def services(session: aiohttp.ClientSession, address_id: str, lat: float, lon: float) -> list[dict[str, Any]]:
    """Collectes en porte-à-porte qui passent à cette adresse."""
    params = {
        "size": "999",
        "types[]": "Platform::Services::WasteCollection",
        "collection_modes[]": "truck",
        "address_id": address_id,
        "lat": str(lat),
        "lon": str(lon),
    }
    found = await _get(session, SEARCH_URL, params)
    try:
        return keep(found["hits"]["hits"])
    except (AttributeError, KeyError, TypeError) as err:
        raise ApiError("collectes : réponse inattendue") from err


def for_housing(found: list[dict[str, Any]], housing: str) -> list[dict[str, Any]]:
    """Une collecte sans type de logement vaut pour tous."""
    return [s for s in found if not s["housings"] or housing in s["housings"]]
