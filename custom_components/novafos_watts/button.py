"""Button to rebuild the water history."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import WattsCoordinator
from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WattsCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(RebuildHistoryButton(coordinator, d) for d in coordinator.device_ids)


class RebuildHistoryButton(CoordinatorEntity[WattsCoordinator], ButtonEntity):
    _attr_has_entity_name = True
    _attr_name = "Rebuild history"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: WattsCoordinator, device_id: str) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_rebuild_history"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name="Novafos water",
            manufacturer="Novafos",
        )

    async def async_press(self) -> None:
        await self.coordinator.async_rebuild_history(self._device_id)
