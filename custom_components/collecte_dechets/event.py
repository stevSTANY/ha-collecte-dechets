"""Nouvelle alerte de la collectivité : pour déclencher une notification."""
from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DechetsConfigEntry
from .entity import DechetsEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: DechetsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([NewAlert(entry.runtime_data, "new_alert", "mdi:bullhorn")])


class NewAlert(DechetsEntity, EventEntity):
    _attr_event_types = ["alert"]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._handle_coordinator_update()

    @callback
    def _handle_coordinator_update(self) -> None:
        # De la plus ancienne à la plus récente : la dernière reste affichée.
        for alert in reversed(self.coordinator.take_new_alerts()):
            self._trigger_event("alert", {"titre": alert["title"], "texte": alert["text"][:1000], "fin": alert["end"]})
            self.async_write_ha_state()
        super()._handle_coordinator_update()
