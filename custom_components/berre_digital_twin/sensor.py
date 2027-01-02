"""Sensor platform v3.0 for the Berre-les-Alpes Digital Twin (Electricity, Heating/Calorific, Water & Cisterns)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PARCEL_ID
from .coordinator import BerreTwinCoordinator


@dataclass(frozen=True, kw_only=True)
class BerreTwinSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]
    attrs_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None


SENSOR_DESCRIPTIONS: tuple[BerreTwinSensorDescription, ...] = (
    # --- 1. PRODUCTION D'ÉLECTRICITÉ & LINKY TRIPHASÉ ---
    BerreTwinSensorDescription(
        key="total_installed_pv_power",
        name="Production Solaire Active Totale",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:solar-power",
        value_fn=lambda d: d["snapshot"]["electricity_production"]["total_installed_pv_w"],
        attrs_fn=lambda d: d["snapshot"]["electricity_production"],
    ),
    BerreTwinSensorDescription(
        key="ecoflow_60sw_pv_power",
        name="Production EcoFlow 60° Sud-Ouest",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:solar-panel-large",
        value_fn=lambda d: d["snapshot"]["electricity_production"]["ecoflow_sw60_pv_w"],
    ),
    BerreTwinSensorDescription(
        key="atelier_ground_pv_power",
        name="Production Solaire Atelier 24 V",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:solar-panel",
        value_fn=lambda d: d["snapshot"]["electricity_production"]["atelier_ground_pv_w"],
    ),
    BerreTwinSensorDescription(
        key="linky_algebraic_grid_import",
        name="Soutirage Net Linky Triphasé (L1+L2+L3)",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:transmission-tower-import",
        value_fn=lambda d: d["snapshot"]["electricity_production"]["triphase_linky"]["grid_import_billed_w"],
        attrs_fn=lambda d: d["snapshot"]["electricity_production"]["triphase_linky"],
    ),
    BerreTwinSensorDescription(
        key="solar_pv_potential",
        name="Potentiel Solaire Max Toiture Villa",
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:solar-power-variant",
        value_fn=lambda d: d["snapshot"]["solar"]["total_pv_potential_kw"],
        attrs_fn=lambda d: {"roof_planes": d["snapshot"]["solar"]["roof_planes"]},
    ),
    # --- 2. CITERNE D'ÉLECTRICITÉ (163,94 kWh) ---
    BerreTwinSensorDescription(
        key="electricity_cistern_available_kwh",
        name="Citerne d'Électricité — Réserve Totale Disponible",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:battery-charging-high",
        value_fn=lambda d: d["snapshot"]["electricity_cistern"]["total_available_kwh"],
        attrs_fn=lambda d: d["snapshot"]["electricity_cistern"],
    ),
    BerreTwinSensorDescription(
        key="electricity_cistern_batteries_only_kwh",
        name="Citerne d'Électricité — Batteries Pures (EcoFlow+24V+PHEV)",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:home-battery",
        value_fn=lambda d: d["snapshot"]["electricity_cistern"]["batteries_only_available_kwh"],
    ),
    BerreTwinSensorDescription(
        key="electricity_cistern_fill_pct",
        name="Citerne d'Électricité — Taux de Remplissage",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gauge-full",
        value_fn=lambda d: d["snapshot"]["electricity_cistern"]["fill_total_pct"],
    ),
    BerreTwinSensorDescription(
        key="electricity_cistern_net_flow_w",
        name="Citerne d'Électricité — Flux Net Charge/Décharge",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:swap-vertical-bold",
        value_fn=lambda d: d["snapshot"]["electricity_cistern"]["net_charging_flow_w"],
    ),
    BerreTwinSensorDescription(
        key="blackout_autonomy_batch_days",
        name="Autonomie Secours Vitale (Mode Batch 48V + 60 L SP98)",
        native_unit_of_measurement=UnitOfTime.DAYS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:shield-home-outline",
        value_fn=lambda d: d["snapshot"]["electricity_cistern"]["autonomy_days_zero_sun"][
            "survie_critique_2_5kwh_j"
        ],
        attrs_fn=lambda d: d["snapshot"]["electricity_cistern"]["autonomy_days_zero_sun"],
    ),
    BerreTwinSensorDescription(
        key="ev_router_recommended_amps",
        name="Palier Routeur VE Outlander Recommandé",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:ev-station",
        value_fn=lambda d: d["snapshot"]["ecoflow_tempo_ve"]["recommended_ev_charge_amps"],
    ),
    BerreTwinSensorDescription(
        key="ecoworthy_24v_soc",
        name="État de Charge Parc 24 V Plomb Atelier",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:car-battery",
        value_fn=lambda d: d["snapshot"]["cave_atelier"]["ecoworthy_24v"]["estimated_soc_pct"],
    ),
    # --- 3. CHAUFFAGE & MODÈLE CALORIFIQUE RC ---
    BerreTwinSensorDescription(
        key="calorific_heating_active_w",
        name="Chauffage Calorifique Actif (Daikin + HEXA Pro)",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fire-circle",
        value_fn=lambda d: d["snapshot"]["calorific_model"]["instant_balance_w"]["active_heating_total_w"],
        attrs_fn=lambda d: d["snapshot"]["calorific_model"]["heating_systems"],
    ),
    BerreTwinSensorDescription(
        key="calorific_passive_solar_w",
        name="Apports Calorifiques Solaires Passifs Vitrages",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:white-balance-sunny",
        value_fn=lambda d: d["snapshot"]["calorific_model"]["instant_balance_w"]["passive_solar_glazing_w"],
    ),
    BerreTwinSensorDescription(
        key="calorific_envelope_losses_w",
        name="Déperditions Calorifiques Enveloppe RC",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:home-thermometer",
        value_fn=lambda d: d["snapshot"]["calorific_model"]["instant_balance_w"]["total_losses_w"],
        attrs_fn=lambda d: d["snapshot"]["calorific_model"]["instant_balance_w"],
    ),
    BerreTwinSensorDescription(
        key="ecs_200l_stored_calorific_kwh",
        name="Stockage Calorifique Ballon ECS 200 L",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water-boiler",
        value_fn=lambda d: d["snapshot"]["calorific_model"]["heating_systems"]["dhw_ecs_200l"][
            "stored_calorific_kwh_th"
        ],
    ),
    BerreTwinSensorDescription(
        key="heat_pump_cop",
        name="COP Pompe à Chaleur Daikin",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:heat-pump",
        value_fn=lambda d: d["snapshot"]["thermal"]["heat_pump_cop_heat"],
    ),
    BerreTwinSensorDescription(
        key="hvac_power_estimate",
        name="Puissance Électrique Chauffage PAC",
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:lightning-bolt",
        value_fn=lambda d: d["snapshot"]["thermal"]["total_hvac_elec_kw"],
    ),
    BerreTwinSensorDescription(
        key="hvac_savings_24h",
        name="Économie PAC Prédictive 24h",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:leaf-circle",
        value_fn=lambda d: d["simulation_24h"]["savings"]["hvac_kwh_saved_24h"],
        attrs_fn=lambda d: d["simulation_24h"]["savings"],
    ),
    BerreTwinSensorDescription(
        key="atelier_abs_humidity",
        name="Humidité Absolue Atelier (Magnus-Tetens)",
        native_unit_of_measurement="g/m³",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water-percent",
        value_fn=lambda d: d["snapshot"]["cave_atelier"]["atelier_psychro"]["abs_humidity_gm3"],
        attrs_fn=lambda d: d["snapshot"]["cave_atelier"],
    ),
    BerreTwinSensorDescription(
        key="atelier_dew_point",
        name="Point de Rosée Atelier",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-water",
        value_fn=lambda d: d["snapshot"]["cave_atelier"]["atelier_psychro"]["dew_point_c"],
    ),
    # --- 4. CONSOMMATION D'EAU, PISCINE & CITERNE PLUVIALE 40 m3 ---
    BerreTwinSensorDescription(
        key="water_total_daily_consumption",
        name="Consommation Totale Eau Propriété",
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water-pump",
        value_fn=lambda d: d["snapshot"]["water_system"]["supply_split_l_per_day"][
            "total_property_consumption_l_day"
        ],
        attrs_fn=lambda d: d["snapshot"]["water_system"],
    ),
    BerreTwinSensorDescription(
        key="water_mains_daily_draw",
        name="Consommation Eau Réseau Public",
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:faucet",
        value_fn=lambda d: d["snapshot"]["water_system"]["supply_split_l_per_day"]["from_mains_network_l_day"],
    ),
    BerreTwinSensorDescription(
        key="water_cistern_daily_draw",
        name="Prélèvement Eau de Pluie Citerne 40 m³",
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:watering-can",
        value_fn=lambda d: d["snapshot"]["water_system"]["supply_split_l_per_day"]["from_cistern_40m3_l_day"],
    ),
    BerreTwinSensorDescription(
        key="cistern_40m3_volume",
        name="Citerne Pluviale 40 m³ — Volume Disponible",
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:storage-tank",
        value_fn=lambda d: d["snapshot"]["water_system"]["cistern_40m3"]["current_volume_m3"],
        attrs_fn=lambda d: d["snapshot"]["water_system"]["cistern_40m3"],
    ),
    BerreTwinSensorDescription(
        key="cistern_40m3_autonomy_days",
        name="Citerne Pluviale 40 m³ — Autonomie",
        native_unit_of_measurement=UnitOfTime.DAYS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:calendar-clock",
        value_fn=lambda d: d["snapshot"]["water_system"]["cistern_40m3"]["autonomy_days"],
    ),
    BerreTwinSensorDescription(
        key="pool_filtration_target",
        name="Durée Filtration Piscine Cible (12×6 m)",
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:pool",
        value_fn=lambda d: d["snapshot"]["pool"]["recommended_filtration_h_per_day"],
        attrs_fn=lambda d: d["snapshot"]["pool"],
    ),
    BerreTwinSensorDescription(
        key="pool_evaporation_daily",
        name="Évaporation Piscine Estimée",
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water-minus",
        value_fn=lambda d: d["snapshot"]["pool"]["estimated_evaporation_l_per_day"],
    ),
    # --- 5. MOTEURS SCIENTIFIQUES v4.2 (PVLIB, POUSSE ORGANIQUE FAO-56/WOFOST & CONSO BOTTOM-UP) ---
    BerreTwinSensorDescription(
        key="pv_performance_ratio_pct",
        name="Performance Ratio Solaire PR (Modèle pvlib)",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:solar-power-variant-outline",
        value_fn=lambda d: d["snapshot"]["electricity_production"]["mean_performance_ratio_pct"],
        attrs_fn=lambda d: d["snapshot"]["electricity_production"]["pv_arrays_detail"],
    ),
    BerreTwinSensorDescription(
        key="pv_ecoflow_cell_temp",
        name="Température Cellule PV 60° SO (Modèle Faiman)",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-lines",
        value_fn=lambda d: d["snapshot"]["electricity_production"]["ecoflow_cell_temp_c"],
    ),
    BerreTwinSensorDescription(
        key="house_flexible_shiftable_power",
        name="Puissance Électrique Flexible Pilotable (HC / Solaire)",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:tune-vertical",
        value_fn=lambda d: d["snapshot"]["electricity_production"]["triphase_linky"]["flexible_shiftable_w"],
        attrs_fn=lambda d: d["snapshot"]["electricity_production"]["consumption_breakdown"],
    ),
    BerreTwinSensorDescription(
        key="fao56_et0_penman_monteith",
        name="Évapotranspiration Référence FAO-56 Penman-Monteith",
        native_unit_of_measurement="mm/j",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-sunny-alert",
        value_fn=lambda d: d["snapshot"]["organic_growth"]["et0_fao56_mm_day"],
        attrs_fn=lambda d: d["snapshot"]["organic_growth"],
    ),
    BerreTwinSensorDescription(
        key="organic_canopy_lai",
        name="Indice Foliaire Canopée Potager (LAI WOFOST)",
        native_unit_of_measurement="m²/m²",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:sprout",
        value_fn=lambda d: d["snapshot"]["organic_growth"]["canopy_lai_m2_m2"],
    ),
    BerreTwinSensorDescription(
        key="organic_root_zone_moisture",
        name="Humidité Racinaire Sol Vivant (Modèle AquaCrop)",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.MOISTURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water-check",
        value_fn=lambda d: d["snapshot"]["organic_growth"]["root_zone_moisture_pct"],
        attrs_fn=lambda d: d["snapshot"]["organic_growth"]["living_soil"],
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: BerreTwinCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = [BerreTwinSensor(coordinator, desc) for desc in SENSOR_DESCRIPTIONS]

    for idx, zone in enumerate(coordinator.data["snapshot"]["thermal"]["zones"]):
        entities.append(BerreZonePredictedTempSensor(coordinator, idx, zone["id"], zone["name"]))

    async_add_entities(entities)


class BerreTwinSensor(CoordinatorEntity[BerreTwinCoordinator], SensorEntity):
    """Summary physics sensor for the Berre-les-Alpes Digital Twin."""

    entity_description: BerreTwinSensorDescription
    _attr_has_entity_name = True

    def __init__(self, coordinator: BerreTwinCoordinator, description: BerreTwinSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{PARCEL_ID}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


class BerreZonePredictedTempSensor(CoordinatorEntity[BerreTwinCoordinator], SensorEntity):
    """1-hour ahead predicted temperature sensor for each property thermal zone."""

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:home-thermometer-outline"

    def __init__(self, coordinator: BerreTwinCoordinator, idx: int, zone_id: str, zone_name: str) -> None:
        super().__init__(coordinator)
        self._idx = idx
        self._attr_unique_id = f"{PARCEL_ID}_zone_pred_{zone_id}"
        self._attr_name = f"Température Prévue +1h — {zone_name.split('(')[0].strip()}"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> float:
        return self.coordinator.data["snapshot"]["thermal"]["zones"][self._idx]["predicted_temp_1h_c"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.coordinator.data["snapshot"]["thermal"]["zones"][self._idx]
