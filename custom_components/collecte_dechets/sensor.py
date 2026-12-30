"""Prochains passages, alertes, déchèterie et points de tri les plus proches."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfLength, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import WASTE, icon, label
from .coordinator import DechetsConfigEntry, DechetsCoordinator
from .entity import DechetsEntity
from .schedule import spoken


async def async_setup_entry(
    hass: HomeAssistant, entry: DechetsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([
        NextTypes(coordinator, "next_types", "mdi:trash-can-outline"),
        NextDate(coordinator, "next_date"),
        NextDays(coordinator, "next_days", "mdi:calendar-clock"),
        WeekCount(coordinator, "week_count", "mdi:calendar-week"),
        LastDate(coordinator, "last_date", "mdi:calendar-check"),
        CancelledDate(coordinator, "cancelled_date", "mdi:calendar-remove"),
        AlertCount(coordinator, "alert_count", "mdi:bullhorn"),
        LastAlert(coordinator, "last_alert", "mdi:bullhorn-outline"),
        Owner(coordinator, "owner", "mdi:office-building"),
        LastRead(coordinator, "last_read"),
    ])
    known: set[str] = set()

    @callback
    def add_more() -> None:
        """Un type de déchet peut apparaître plus tard ; les lieux sont lus après le démarrage."""
        new: list[SensorEntity] = []
        for code in coordinator.data:
            if code not in known:
                known.add(code)
                new += [TypeDate(coordinator, code), TypeDays(coordinator, code)]
        if coordinator.centers and "center" not in known:
            known.add("center")
            new += [
                Center(coordinator, "center", "mdi:recycle-variant"),
                CenterDistance(coordinator, "center_distance", "mdi:map-marker-distance"),
                CenterChange(coordinator, "center_opens", "mdi:door-open"),
                CenterChange(coordinator, "center_closes", "mdi:door-closed"),
            ]
        for code in coordinator.points:
            if f"point_{code}" not in known:
                known.add(f"point_{code}")
                new.append(Point(coordinator, code))
        if new:
            async_add_entities(new)

    add_more()
    entry.async_on_unload(coordinator.async_add_listener(add_more))


def _left(day: date) -> int:
    return (day - dt_util.now().date()).days


def _spoken(day: date | None) -> str | None:
    return spoken(day, dt_util.now().date()) if day else None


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
            "quand": _spoken(days[0] if days else None),
            "jours_restants": _left(days[0]) if days else None,
            "prochains_passages": [d.isoformat() for d in days],
        }
        if self._code is None:
            out["types"] = [label(c) for c in self.coordinator.types_on(days[0])] if days else []
        else:
            out |= self.coordinator.guide(self._code)
        return out


class TypeDate(NextDate):
    """Prochain passage d'un type, avec ses consignes de tri."""

    def __init__(self, coordinator: DechetsCoordinator, code: str) -> None:
        super().__init__(coordinator, code, icon(code))
        self._code = code
        if code not in WASTE:
            self._attr_translation_key = None
            self._attr_name = label(code)


class NextTypes(DechetsEntity, SensorEntity):
    """Ce qu'il faut sortir au prochain passage."""

    @property
    def native_value(self) -> str | None:
        days = self.coordinator.upcoming()
        return " + ".join(label(c) for c in self.coordinator.types_on(days[0]))[:255] if days else None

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
    _code: str | None = None

    @property
    def native_value(self) -> int | None:
        days = self.coordinator.upcoming(self._code)
        return _left(days[0]) if days else None


class TypeDays(NextDays):
    def __init__(self, coordinator: DechetsCoordinator, code: str) -> None:
        super().__init__(coordinator, f"days_{code}", icon(code))
        self._code = code
        self._attr_translation_key = "days_type"
        self._attr_translation_placeholders = {"type": label(code).lower()}


class WeekCount(DechetsEntity, SensorEntity):
    """Nombre de jours de collecte dans les 7 jours, aujourd'hui compris."""

    @property
    def _days(self) -> list[date]:
        return [d for d in self.coordinator.upcoming() if _left(d) < 7]

    @property
    def native_value(self) -> int:
        return len(self._days)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "passages": [
                {"date": d.isoformat(), "types": [label(c) for c in self.coordinator.types_on(d)]} for d in self._days
            ]
        }


class LastDate(DechetsEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DATE

    @property
    def native_value(self) -> date | None:
        return next(iter(self.coordinator.past()), None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        day = self.native_value
        return {"quand": _spoken(day), "types": [label(c) for c in self.coordinator.types_on(day)] if day else []}


class CancelledDate(DechetsEntity, SensorEntity):
    """Prochaine collecte supprimée, par exemple un jour férié."""

    _attr_device_class = SensorDeviceClass.DATE

    @property
    def native_value(self) -> date | None:
        return next((d for d, _ in self.coordinator.cancelled()), None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "quand": _spoken(self.native_value),
            "annulations": [
                {"date": d.isoformat(), "types": [label(c) for c in codes]}
                for d, codes in self.coordinator.cancelled()[:10]
            ]
        }


class AlertCount(DechetsEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int:
        return len(self.coordinator.alerts)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "alertes": [
                {"titre": a["title"], "texte": a["text"][:500], "debut": a["start"], "fin": a["end"]}
                for a in self.coordinator.alerts[:10]
            ]
        }


class LastAlert(DechetsEntity, SensorEntity):
    """Titre de l'alerte en cours la plus récente."""

    @property
    def native_value(self) -> str | None:
        return next((a["title"][:255] for a in self.coordinator.alerts), None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        alert = next(iter(self.coordinator.alerts), None)
        return {"texte": alert["text"][:2000], "debut": alert["start"], "fin": alert["end"]} if alert else {}


class Owner(DechetsEntity, SensorEntity):
    """Collectivité qui publie les données, avec ses contacts."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str | None:
        return self.coordinator.owner

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        names = {
            "PhoneNumber": "telephone", "TollFreePhoneNumber": "numero_vert", "Email": "courriel",
            "Website": "site", "Form": "formulaire",
        }
        return {names[k]: v for k, v in self.coordinator.contacts.items() if k in names}


class LastRead(DechetsEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.last_read


def _clock(moment: datetime) -> str:
    return moment.strftime("%H:%M")


def _km(place: dict[str, Any]) -> float:
    return round(place["distance"] / 1000, 1)


class Center(DechetsEntity, SensorEntity):
    """Déchèterie la plus proche."""

    @property
    def native_value(self) -> str | None:
        return next((p["name"][:255] for p in self.coordinator.centers), None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        places = self.coordinator.centers
        if not places:
            return {}
        today = dt_util.now().date()
        openings = self.coordinator.openings(places[0], 7)
        week = None if openings is None else {
            (today + timedelta(days=n)).isoformat(): [
                f"{_clock(start)}-{_clock(end)}" for start, end in openings if start.date() == today + timedelta(days=n)
            ]
            for n in range(7)
        }
        return {
            "adresse": places[0]["address"],
            "latitude": places[0]["lat"],
            "longitude": places[0]["lon"],
            "distance_km": _km(places[0]),
            "horaires": week,
            "autres": [{"nom": p["name"], "adresse": p["address"], "distance_km": _km(p)} for p in places[1:8]],
        }


class CenterDistance(DechetsEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_suggested_display_precision = 1

    @property
    def native_value(self) -> float | None:
        return next((_km(p) for p in self.coordinator.centers), None)


class CenterChange(DechetsEntity, SensorEntity):
    """Prochaine ouverture ou prochaine fermeture de la déchèterie la plus proche."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        if not self.coordinator.centers:
            return None
        index = 0 if self.translation_key == "center_opens" else 1
        openings = self.coordinator.openings(self.coordinator.centers[0]) or []
        return next((o[index] for o in openings if o[index] > dt_util.now()), None)


class Point(DechetsEntity, SensorEntity):
    """Distance du point de tri le plus proche, à vol d'oiseau."""

    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.METERS
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: DechetsCoordinator, code: str) -> None:
        super().__init__(coordinator, f"point_{code}", icon(code))
        self._code = code
        self._attr_translation_key = "point"
        self._attr_translation_placeholders = {"type": label(code).lower()}

    @property
    def native_value(self) -> int | None:
        return next((p["distance"] for p in self.coordinator.points.get(self._code, [])), None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        places = self.coordinator.points.get(self._code, [])
        if not places:
            return {}
        return {
            "nom": places[0]["name"],
            "adresse": places[0]["address"],
            "latitude": places[0]["lat"],
            "longitude": places[0]["lon"],
            "autres": [{"adresse": p["address"], "distance_m": p["distance"]} for p in places[1:]],
        }
