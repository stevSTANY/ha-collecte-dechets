"""Poubelles à sortir ce soir : pratique pour une notification."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import label
from .coordinator import DechetsConfigEntry
from .entity import DechetsEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: DechetsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([Tomorrow(entry.runtime_data, "tomorrow")])


class Tomorrow(DechetsEntity, BinarySensorEntity):
    @property
    def _day(self) -> date:
        return dt_util.now().date() + timedelta(days=1)

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.types_on(self._day))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"types": [label(c) for c in self.coordinator.types_on(self._day)]}
