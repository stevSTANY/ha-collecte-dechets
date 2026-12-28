"""Calendrier des collectes."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import label
from .coordinator import DechetsConfigEntry
from .entity import DechetsEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: DechetsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([DechetsCalendar(entry.runtime_data, "calendar")])


class DechetsCalendar(DechetsEntity, CalendarEntity):
    def _event(self, day: date, codes: list[str]) -> CalendarEvent:
        return CalendarEvent(start=day, end=day + timedelta(days=1), summary=" + ".join(label(c) for c in codes))

    @property
    def event(self) -> CalendarEvent | None:
        days = self.coordinator.upcoming()
        return self._event(days[0], self.coordinator.types_on(days[0])) if days else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        start, end = dt_util.as_local(start_date), dt_util.as_local(end_date)
        return [
            self._event(day, [code])
            for code, days in self.coordinator.data.items()
            for day in days
            if dt_util.start_of_local_day(day) < end and dt_util.start_of_local_day(day + timedelta(days=1)) > start
        ]
