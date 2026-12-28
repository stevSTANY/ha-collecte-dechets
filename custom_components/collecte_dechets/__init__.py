"""Collecte des déchets : jours de passage des poubelles à une adresse française, d'après Publidata."""
from __future__ import annotations

from datetime import datetime

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change

from .coordinator import DechetsConfigEntry, DechetsCoordinator, store

PLATFORMS = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.EVENT, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: DechetsConfigEntry) -> bool:
    coordinator = DechetsCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def refresh(_: datetime) -> None:
        coordinator.async_update_listeners()

    # Changement de jour, ouverture des déchèteries, fin des alertes : sans nouvelle lecture.
    entry.async_on_unload(async_track_time_change(hass, refresh, minute=range(0, 60, 5), second=5))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DechetsConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: DechetsConfigEntry) -> None:
    await store(hass, entry).async_remove()
