"""Base commune des entités."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_ADDRESS_LABEL, DOMAIN
from .coordinator import CollecteCoordinator


class CollecteEntity(CoordinatorEntity[CollecteCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: CollecteCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.entry
        self._attr_unique_id = f"{coordinator.address_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.address_id)},
            name="Collecte des déchets",
            manufacturer="Collect'iV",
            model=entry.data.get(CONF_ADDRESS_LABEL),
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"https://{coordinator.client.host}/tabs/calendrier",
        )
