"""Number platform for setpoints & shutter simulation in the Berre-les-Alpes Digital Twin."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTemperature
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
            BerreTwinNumber(
                coordinator,
                key="sejour_setpoint",
                name="Consigne Thermique Séjour",
                attr_name="sejour_setpoint_c",
                min_val=15.0,
                max_val=26.0,
                step=0.5,
                unit=UnitOfTemperature.CELSIUS,
                device_class=NumberDeviceClass.TEMPERATURE,
                icon="mdi:thermostat",
            ),
            BerreTwinNumber(
                coordinator,
                key="west_shutters_virtual",
                name="Occultation Volets Ouest (Simulation)",
                attr_name="virtual_west_shutters_pct",
                min_val=0.0,
                max_val=100.0,
                step=10.0,
                unit=PERCENTAGE,
                device_class=None,
                icon="mdi:window-shutter-cog",
            ),
        ]
    )


class BerreTwinNumber(CoordinatorEntity[BerreTwinCoordinator], NumberEntity):
    """Adjustable numeric parameter for the Digital Twin."""

    _attr_has_entity_name = True
    _attr_mode = NumberMode.SLIDER

    def __init__(
        self,
        coordinator: BerreTwinCoordinator,
        key: str,
        name: str,
        attr_name: str,
        min_val: float,
        max_val: float,
        step: float,
        unit: str,
        device_class: NumberDeviceClass | None,
        icon: str,
    ) -> None:
        super().__init__(coordinator)
        self._target_attr = attr_name
        self._attr_unique_id = f"{PARCEL_ID}_{key}"
        self._attr_name = name
        self._attr_native_min_value = min_val
        self._attr_native_max_value = max_val
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_icon = icon
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> float:
        return float(getattr(self.coordinator, self._target_attr))

    async def async_set_native_value(self, value: float) -> None:
        setattr(self.coordinator, self._target_attr, value)
        await self.coordinator.async_request_refresh()
