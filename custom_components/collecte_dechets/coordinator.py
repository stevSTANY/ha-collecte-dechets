"""Calendrier de collecte de l'adresse."""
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
from .const import CACHE_MAX_AGE, CONF_ADDRESS_ID, CONF_HOUSING, DAYS_AFTER, DAYS_BEFORE, DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

type DechetsConfigEntry = ConfigEntry[DechetsCoordinator]


def store(hass: HomeAssistant, entry: ConfigEntry) -> Store[dict[str, Any]]:
    return Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")


class DechetsCoordinator(DataUpdateCoordinator[dict[str, list[date]]]):
    """Jours de collecte par type de déchet."""

    config_entry: DechetsConfigEntry

    def __init__(self, hass: HomeAssistant, entry: DechetsConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self._store = store(hass, entry)
        self._unknown: set[str] = set()
        self.owner: str | None = None

    async def _async_update_data(self) -> dict[str, list[date]]:
        place = self.config_entry.data
        try:
            found = await api.services(
                async_get_clientsession(self.hass), place[CONF_ADDRESS_ID], place[CONF_LATITUDE], place[CONF_LONGITUDE]
            )
            if not found:
                raise api.ApiError("aucune collecte pour cette adresse")
            await self._store.async_save(
                {"address_id": place[CONF_ADDRESS_ID], "read": dt_util.utcnow().isoformat(), "services": found}
            )
        except api.ApiError as err:
            found = await self._async_cached()
            if found is None:
                raise UpdateFailed(str(err)) from err
            _LOGGER.info("Dernier calendrier connu utilisé : %s", err)
        return self._calendar(api.for_housing(found, place[CONF_HOUSING]))

    async def _async_cached(self) -> list[dict[str, Any]] | None:
        kept = await self._store.async_load()
        if not kept or kept["address_id"] != self.config_entry.data[CONF_ADDRESS_ID]:
            return None
        if dt_util.utcnow() - datetime.fromisoformat(kept["read"]) > CACHE_MAX_AGE:
            return None
        return kept["services"]

    def _calendar(self, found: list[dict[str, Any]]) -> dict[str, list[date]]:
        today = dt_util.now().date()
        out: dict[str, set[date]] = {}
        self.owner = next((s["owner"] for s in found if s["owner"]), None)
        for service in found:
            days = schedule.dates(
                service["schedules"], today - timedelta(days=DAYS_BEFORE), today + timedelta(days=DAYS_AFTER), self._warn
            )
            for code in service["types"]:
                out.setdefault(code, set()).update(days)
        return {code: sorted(days) for code, days in out.items()}

    def _warn(self, text: str) -> None:
        if text not in self._unknown:
            self._unknown.add(text)
            _LOGGER.warning("Horaire de collecte non compris, ignoré : %s", text)

    def upcoming(self, code: str | None = None) -> list[date]:
        """Jours de collecte à partir d'aujourd'hui, d'un type ou de tous."""
        today = dt_util.now().date()
        codes = self.data if code is None else [code]
        return sorted({d for c in codes for d in self.data.get(c, []) if d >= today})

    def types_on(self, day: date) -> list[str]:
        return [code for code, days in self.data.items() if day in days]
