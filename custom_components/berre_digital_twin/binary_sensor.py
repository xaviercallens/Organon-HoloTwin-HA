"""Binary sensor platform v2.0 for the Berre-les-Alpes Digital Twin."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PARCEL_ID
from .coordinator import BerreTwinCoordinator


@dataclass(frozen=True, kw_only=True)
class BerreTwinBinarySensorDescription(BinarySensorEntityDescription):
    is_on_fn: Callable[[dict[str, Any]], bool]


BINARY_SENSORS: tuple[BerreTwinBinarySensorDescription, ...] = (
    BerreTwinBinarySensorDescription(
        key="frost_risk_415m",
        name="Risque de Gel Colline (415 m)",
        device_class=BinarySensorDeviceClass.COLD,
        icon="mdi:snowflake-alert",
        is_on_fn=lambda d: bool(d["snapshot"]["weather"]["frost_risk_415m"]),
    ),
    BerreTwinBinarySensorDescription(
        key="west_overheat_alert",
        name="Surchauffe Solaire Façade Ouest",
        device_class=BinarySensorDeviceClass.HEAT,
        icon="mdi:weather-sunny-alert",
        is_on_fn=lambda d: (
            d["snapshot"]["solar"]["azimuth_deg"] > 195.0
            and d["snapshot"]["solar"]["ghi_wm2"] > 480.0
            and d["snapshot"]["weather"]["outdoor_temp_c"] >= 24.0
        ),
    ),
    BerreTwinBinarySensorDescription(
        key="solar_surplus_window",
        name="Créneau Solaire Optimal (Piscine / PAC)",
        device_class=BinarySensorDeviceClass.POWER,
        icon="mdi:solar-power",
        is_on_fn=lambda d: (
            d["snapshot"]["solar"]["total_pv_potential_kw"] >= 2.5
            and d["snapshot"]["solar"]["total_pv_potential_kw"]
            > d["snapshot"]["thermal"]["total_hvac_elec_kw"]
        ),
    ),
    BerreTwinBinarySensorDescription(
        key="diff_vent_cave_allowed",
        name="Ventilation Différentielle Cave Autorisée",
        device_class=BinarySensorDeviceClass.RUNNING,
        icon="mdi:fan-auto",
        is_on_fn=lambda d: bool(d["snapshot"]["cave_atelier"]["differential_vent_cave_on"]),
    ),
    BerreTwinBinarySensorDescription(
        key="atelier_3d_corrosion_hazard",
        name="Risque Humidité Filaments 3D & Outillage (>65% HR)",
        device_class=BinarySensorDeviceClass.MOISTURE,
        icon="mdi:printer-3d-nozzle-alert",
        is_on_fn=lambda d: bool(d["snapshot"]["cave_atelier"]["assets_3d_labs"]["tooling_corrosion_risk"]),
    ),
    BerreTwinBinarySensorDescription(
        key="shelly_ev_router_target",
        name="Consigne Routeur VE Shelly Pro 1PM",
        device_class=BinarySensorDeviceClass.PLUG,
        icon="mdi:car-electric",
        is_on_fn=lambda d: bool(d["snapshot"]["ecoflow_tempo_ve"]["shelly_ev_router_contactor_on"]),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: BerreTwinCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([BerreTwinBinarySensor(coordinator, desc) for desc in BINARY_SENSORS])


class BerreTwinBinarySensor(CoordinatorEntity[BerreTwinCoordinator], BinarySensorEntity):
    """Alert & scheduling window binary sensor."""

    entity_description: BerreTwinBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(self, coordinator: BerreTwinCoordinator, description: BerreTwinBinarySensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{PARCEL_ID}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool:
        return self.entity_description.is_on_fn(self.coordinator.data)
