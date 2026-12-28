"""Collectes, alertes et lieux de dépôt de l'adresse."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import api, schedule
from .const import (
    ALERT_DURATION,
    CACHE_MAX_AGE,
    CONF_ADDRESS_ID,
    CONF_HOUSING,
    DAYS_AFTER,
    DAYS_BEFORE,
    DOMAIN,
    MAX_PLACES,
    PLACES_INTERVAL,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)
CENTER = "recycling_center"
BIN = "recycling_bin"

type DechetsConfigEntry = ConfigEntry[DechetsCoordinator]


def store(hass: HomeAssistant, entry: ConfigEntry) -> Store[dict[str, Any]]:
    return Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")


class DechetsCoordinator(DataUpdateCoordinator[dict[str, list[date]]]):
    """Jours de collecte par type de déchet ; le reste est à côté (alertes, déchèteries, points de tri)."""

    config_entry: DechetsConfigEntry

    def __init__(self, hass: HomeAssistant, entry: DechetsConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self._store = store(hass, entry)
        # Gardé sur disque : {address_id, read, services, alerts, seen, places, places_read}
        self._kept: dict[str, Any] | None = None
        self._unknown: set[str] = set()
        self._cancelled: dict[str, set[date]] = {}
        self._truck: list[dict[str, Any]] = []

    @property
    def _where(self) -> tuple[str, float, float]:
        place = self.config_entry.data
        return place[CONF_ADDRESS_ID], place[CONF_LATITUDE], place[CONF_LONGITUDE]

    async def _async_update_data(self) -> dict[str, list[date]]:
        if self._kept is None:
            kept = await self._store.async_load() or {}
            self._kept = kept if kept.get("address_id") == self._where[0] else {"address_id": self._where[0]}
        session = async_get_clientsession(self.hass)
        try:
            found = await api.services(session, *self._where)
            if not api.truck(found, self.config_entry.data[CONF_HOUSING]):
                raise api.ApiError("aucune collecte pour cette adresse")
        except api.ApiError as err:
            read = self.last_read
            if read is None or dt_util.utcnow() - read > CACHE_MAX_AGE:
                raise UpdateFailed(str(err)) from err
            _LOGGER.info("Dernier calendrier connu utilisé : %s", err)
            self._truck = api.truck(self._kept["services"], self.config_entry.data[CONF_HOUSING])
        else:
            self._kept |= {"services": found, "read": dt_util.utcnow().isoformat()}
            self._truck = api.truck(found, self.config_entry.data[CONF_HOUSING])
            await self._async_read_alerts()
            await self._store.async_save(self._kept)
            read = dt_util.parse_datetime(self._kept.get("places_read") or "")
            if read is None or dt_util.utcnow() - read > PLACES_INTERVAL:
                # À part : la liste est longue, le calendrier ne doit pas l'attendre.
                self.config_entry.async_create_background_task(self.hass, self._async_read_places(), f"{DOMAIN} lieux")
        return self._calendar()

    async def _async_read_alerts(self) -> None:
        instances = sorted({i for s in self._truck for i in s["instances"]})
        try:
            found = await api.alerts(async_get_clientsession(self.hass), instances, *self._where)
        except api.ApiError as err:
            _LOGGER.info("Alertes non lues : %s", err)
            return
        if "seen" not in self._kept:  # première lecture : rien n'est « nouveau »
            self._kept["seen"] = [a["id"] for a in found]
        self._kept["alerts"] = found

    async def _async_read_places(self) -> None:
        """La déchèterie la plus proche et le point de tri le plus proche de chaque type."""
        session = async_get_clientsession(self.hass)
        out: dict[str, Any] = {CENTER: [], BIN: {}}
        for service in self._kept["services"]:
            if service["mode"] not in (CENTER, BIN) or not 0 < service["places"] <= MAX_PLACES:
                continue
            if service["owner"] != self.owner:
                continue
            try:
                found = await api.places(session, service["id"], *self._where[1:])
            except api.ApiError as err:
                _LOGGER.info("Lieux non lus, nouvel essai à la prochaine lecture : %s", err)
                return
            if service["mode"] == CENTER:
                out[CENTER] += [p for p in found if p not in out[CENTER]]
            else:
                for code in service["types"]:
                    out[BIN][code] = sorted(out[BIN].get(code, []) + found[:3], key=lambda p: p["distance"])[:3]
        out[CENTER].sort(key=lambda p: p["distance"])
        self._kept |= {"places": out, "places_read": dt_util.utcnow().isoformat()}
        await self._store.async_save(self._kept)
        self.async_update_listeners()

    def _calendar(self) -> dict[str, list[date]]:
        today = dt_util.now().date()
        out: dict[str, set[date]] = {}
        cancelled: dict[str, set[date]] = {}
        for service in self._truck:
            days, off = schedule.dates(
                service["schedules"], today - timedelta(days=DAYS_BEFORE), today + timedelta(days=DAYS_AFTER), self._warn
            )
            for code in service["types"]:
                out.setdefault(code, set()).update(days)
                cancelled.setdefault(code, set()).update(off)
        self._cancelled = {code: days - out[code] for code, days in cancelled.items()}
        return {code: sorted(days) for code, days in out.items()}

    def _warn(self, text: str) -> None:
        if text not in self._unknown:
            self._unknown.add(text)
            _LOGGER.warning("Horaire de collecte non compris, ignoré : %s", text)

    @property
    def last_read(self) -> datetime | None:
        return dt_util.parse_datetime((self._kept or {}).get("read") or "")

    @property
    def owner(self) -> str | None:
        return next((s["owner"] for s in self._truck if s["owner"]), None)

    @property
    def contacts(self) -> dict[str, str]:
        return next((s["contacts"] for s in self._truck if s["contacts"]), {})

    def guide(self, code: str) -> dict[str, Any]:
        """Consignes de tri d'un type."""
        service = next((s for s in self._truck if code in s["types"]), None)
        if service is None:
            return {}
        found = {"accepte": service["accepted"], "refuse": service["refused"], "consigne": service["rules"]}
        return {k: v for k, v in found.items() if v}

    def upcoming(self, code: str | None = None) -> list[date]:
        """Jours de collecte à partir d'aujourd'hui, d'un type ou de tous."""
        today = dt_util.now().date()
        codes = self.data if code is None else [code]
        return sorted({d for c in codes for d in self.data.get(c, []) if d >= today})

    def past(self) -> list[date]:
        """Jours de collecte passés, du plus récent au plus ancien."""
        today = dt_util.now().date()
        return sorted({d for days in self.data.values() for d in days if d < today}, reverse=True)

    def types_on(self, day: date) -> list[str]:
        return [code for code, days in self.data.items() if day in days]

    def cancelled(self) -> list[tuple[date, list[str]]]:
        """Collectes annulées à venir (jours fériés), avec leurs types."""
        today = dt_util.now().date()
        days = sorted({d for off in self._cancelled.values() for d in off if d >= today})
        return [(d, [c for c, off in self._cancelled.items() if d in off]) for d in days]

    @property
    def alerts(self) -> list[dict[str, Any]]:
        """Alertes en cours."""
        now = dt_util.utcnow()
        out = []
        for alert in (self._kept or {}).get("alerts") or []:
            start = dt_util.parse_datetime(alert["start"])
            end = dt_util.parse_datetime(alert["end"] or "")
            if start and start <= now < (end or start + ALERT_DURATION):
                out.append(alert)
        return out

    def take_new_alerts(self) -> list[dict[str, Any]]:
        """Alertes en cours pas encore signalées ; elles sont ensuite notées comme vues."""
        seen = self._kept.setdefault("seen", [])
        new = [a for a in self.alerts if a["id"] not in seen]
        if new:
            seen.extend(a["id"] for a in new)
            self._store.async_delay_save(lambda: self._kept, 1)
        return new

    @property
    def centers(self) -> list[dict[str, Any]]:
        return ((self._kept or {}).get("places") or {}).get(CENTER) or []

    @property
    def points(self) -> dict[str, list[dict[str, Any]]]:
        return ((self._kept or {}).get("places") or {}).get(BIN) or {}

    def openings(self, place: dict[str, Any], days: int = 21) -> list[tuple[datetime, datetime]] | None:
        """Ouvertures à partir d'aujourd'hui ; None si les horaires ne sont pas publiés ou pas compris."""
        if place["status"] not in (None, "opened"):
            return []
        found = schedule.hours(place["hours"], dt_util.now().date(), days)
        if found is None:
            return None
        zone = dt_util.get_default_time_zone()
        out: list[tuple[datetime, datetime]] = []
        for day, spans in found.items():
            for first, last in spans:
                start = datetime(day.year, day.month, day.day, first // 60, first % 60, tzinfo=zone)
                end = (
                    dt_util.start_of_local_day(day + timedelta(days=1)) if last == 1440
                    else datetime(day.year, day.month, day.day, last // 60, last % 60, tzinfo=zone)
                )
                if out and out[-1][1] >= start:
                    out[-1] = (out[-1][0], end)
                else:
                    out.append((start, end))
        return out
