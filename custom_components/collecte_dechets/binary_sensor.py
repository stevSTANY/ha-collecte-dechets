"""Collecte aujourd'hui ou demain, alerte en cours, déchèterie ouverte."""
from __future__ import annotations

from datetime import timedelta
import re
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import label
from .coordinator import DechetsConfigEntry, DechetsCoordinator
from .entity import DechetsEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: DechetsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([
        CollectionDay(coordinator, "today", 0),
        CollectionDay(coordinator, "tomorrow", 1),
        AlertOn(coordinator, "alert", "mdi:bullhorn"),
    ])
    added = False

    @callback
    def add_center() -> None:
        nonlocal added
        if coordinator.centers and not added:
            added = True
            async_add_entities([CenterOpen(coordinator, "center_open")])

    add_center()
    entry.async_on_unload(coordinator.async_add_listener(add_center))


class CollectionDay(DechetsEntity, BinarySensorEntity):
    def __init__(self, coordinator: DechetsCoordinator, key: str, offset: int) -> None:
        super().__init__(coordinator, key, "mdi:trash-can")
        self._offset = offset

    @property
    def _types(self) -> list[str]:
        return self.coordinator.types_on(dt_util.now().date() + timedelta(days=self._offset))

    @property
    def is_on(self) -> bool:
        return bool(self._types)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"types": [label(c) for c in self._types]}


class AlertOn(DechetsEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.alerts)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"titres": [a["title"] for a in self.coordinator.alerts]}


class CenterOpen(DechetsEntity, BinarySensorEntity):
    """D'après les horaires publiés. Une fermeture exceptionnelle n'est souvent annoncée que par une alerte."""

    _attr_device_class = BinarySensorDeviceClass.OPENING

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.centers:
            return None
        openings = self.coordinator.openings(self.coordinator.centers[0], 1)
        now = dt_util.now()
        return None if openings is None else any(start <= now < end for start, end in openings)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "alertes_a_verifier": [
                a["title"] for a in self.coordinator.alerts
                if re.search(r"d[ée]ch[èeé]t+e?r", f"{a['title']} {a['text']}", re.I)
            ]
        }
