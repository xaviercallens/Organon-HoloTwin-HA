"""Switch platform for virtual/autopilot controls of the Berre-les-Alpes Digital Twin."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PARCEL_ID
from .coordinator import BerreTwinCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: BerreTwinCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            BerreTwinSwitch(
                coordinator,
                key="auto_pilot",
                name="Autopilote Jumeau Numérique",
                icon="mdi:robot-happy-outline",
                attr_name="auto_pilot_enabled",
            ),
            BerreTwinSwitch(
                coordinator,
                key="virtual_pool_cover",
                name="Volet Piscine Fermé (Simulation / Défaut)",
                icon="mdi:window-shutter",
                attr_name="virtual_pool_cover_closed",
            ),
        ]
    )


class BerreTwinSwitch(CoordinatorEntity[BerreTwinCoordinator], SwitchEntity):
    """Toggle switch driving the Digital Twin state."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: BerreTwinCoordinator,
        key: str,
        name: str,
        icon: str,
        attr_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"{PARCEL_ID}_{key}"
        self._attr_device_info = coordinator.device_info
        self._target_attr = attr_name

    @property
    def is_on(self) -> bool:
        return bool(getattr(self.coordinator, self._target_attr))

    async def async_turn_on(self, **kwargs: Any) -> None:
        setattr(self.coordinator, self._target_attr, True)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        setattr(self.coordinator, self._target_attr, False)
        await self.coordinator.async_request_refresh()
