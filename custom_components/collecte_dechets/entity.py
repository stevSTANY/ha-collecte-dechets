"""Base des entités."""
from __future__ import annotations

from yarl import URL

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DechetsCoordinator


def web_link(value: str | None) -> str | None:
    """Adresse du site si Home Assistant peut l'accepter : http(s):// obligatoire, sinon rien."""
    try:
        url = URL(value or "")
    except (TypeError, ValueError):
        return None
    return value if url.scheme in ("http", "https") and url.host else None


class DechetsEntity(CoordinatorEntity[DechetsCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = "Données : Publidata et la collectivité"

    def __init__(self, coordinator: DechetsCoordinator, key: str, icon: str | None = None) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        if icon:
            self._attr_icon = icon
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Poubelles",
            manufacturer=coordinator.owner,
            configuration_url=web_link(coordinator.contacts.get("Website")),
            entry_type=DeviceEntryType.SERVICE,
        )
