"""Prochains passages, tous types confondus et par type."""
from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import WASTE, icon, label
from .coordinator import DechetsConfigEntry, DechetsCoordinator
from .entity import DechetsEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: DechetsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([NextTypes(coordinator, "next_types"), NextDate(coordinator, "next_date"), NextDays(coordinator, "next_days")])
    known: set[str] = set()

    @callback
    def add_types() -> None:
        """Un type de déchet peut apparaître plus tard."""
        new = [code for code in coordinator.data if code not in known]
        known.update(new)
        async_add_entities(TypeDate(coordinator, code) for code in new)

    add_types()
    entry.async_on_unload(coordinator.async_add_listener(add_types))


class NextDate(DechetsEntity, SensorEntity):
    """Date du prochain passage."""

    _attr_device_class = SensorDeviceClass.DATE
    _code: str | None = None

    @property
    def native_value(self) -> date | None:
        return next(iter(self.coordinator.upcoming(self._code)), None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        days = self.coordinator.upcoming(self._code)[:10]
        out: dict[str, Any] = {
            "jours_restants": (days[0] - dt_util.now().date()).days if days else None,
            "prochains_passages": [d.isoformat() for d in days],
        }
        if self._code is None:
            out["types"] = [label(c) for c in self.coordinator.types_on(days[0])] if days else []
        return out


class TypeDate(NextDate):
    def __init__(self, coordinator: DechetsCoordinator, code: str) -> None:
        super().__init__(coordinator, code)
        self._code = code
        self._attr_icon = icon(code)
        if code not in WASTE:
            self._attr_translation_key = None
            self._attr_name = label(code)


class NextTypes(DechetsEntity, SensorEntity):
    """Ce qu'il faut sortir au prochain passage."""

    @property
    def native_value(self) -> str | None:
        days = self.coordinator.upcoming()
        return " + ".join(label(c) for c in self.coordinator.types_on(days[0])) if days else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "passages": [
                {"date": d.isoformat(), "types": [label(c) for c in self.coordinator.types_on(d)]}
                for d in self.coordinator.upcoming()[:10]
            ]
        }


class NextDays(DechetsEntity, SensorEntity):
    """Nombre de jours avant le prochain passage (0 = aujourd'hui)."""

    _attr_native_unit_of_measurement = UnitOfTime.DAYS

    @property
    def native_value(self) -> int | None:
        days = self.coordinator.upcoming()
        return (days[0] - dt_util.now().date()).days if days else None
