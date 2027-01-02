"""Digital Twin custom integration v4.1.0 for Home Assistant."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse

from .const import DOMAIN, PLATFORMS, SERVICE_SIMULATE_SCENARIO
from .coordinator import BerreTwinCoordinator
from .seasonal_core import run_annual_4seasons_simulation

SERVICE_SIMULATE_YEAR = "simulate_year"

SERVICE_SCHEMA = vol.Schema(
    {
        vol.Optional("mean_outdoor_temp_c", default=12.0): vol.Coerce(float),
        vol.Optional("diurnal_swing_c", default=8.5): vol.Coerce(float),
        vol.Optional("cloud_cover_pct", default=15.0): vol.Coerce(float),
        vol.Optional("pool_water_temp_c", default=15.0): vol.Coerce(float),
    }
)

SERVICE_YEAR_SCHEMA = vol.Schema(
    {
        vol.Optional("heated_area_m2"): vol.Coerce(float),
        vol.Optional("ubat_w_m2_k"): vol.Coerce(float),
        vol.Optional("heating_setpoint_c"): vol.Coerce(float),
        vol.Optional("occupants"): vol.Coerce(int),
        vol.Optional("ecoflow_pv_kwp"): vol.Coerce(float),
        vol.Optional("citerne_c4_pv_kwp"): vol.Coerce(float),
        vol.Optional("ev_daily_km"): vol.Coerce(float),
        vol.Optional("cistern_capacity_m3"): vol.Coerce(float),
        vol.Optional("annual_rain_factor"): vol.Coerce(float),
        vol.Optional("mulching_drip_efficiency"): vol.Coerce(float),
        vol.Optional("potager_m2"): vol.Coerce(float),
        vol.Optional("greenhouse_m2"): vol.Coerce(float),
        vol.Optional("orchard_trees_count"): vol.Coerce(int),
        vol.Optional("olive_trees_count"): vol.Coerce(int),
        vol.Optional("agro_maturity_year"): vol.Coerce(int),
        vol.Optional("compost_brf_amendment"): vol.Coerce(float),
        vol.Optional("panel_soiling_loss_pct"): vol.Coerce(float),
        vol.Optional("telework_days_per_week"): vol.Coerce(float),
    }
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Digital Twin from a config entry."""
    coordinator = BerreTwinCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if not hass.services.has_service(DOMAIN, SERVICE_SIMULATE_SCENARIO):

        async def _handle_simulate_scenario(call: ServiceCall) -> ServiceResponse:
            active_coord: BerreTwinCoordinator = next(iter(hass.data[DOMAIN].values()))
            engine = await active_coord._async_ensure_engine()
            result: dict[str, Any] = engine.simulate_24h_counterfactual(
                mean_outdoor_temp_c=call.data["mean_outdoor_temp_c"],
                diurnal_swing_c=call.data["diurnal_swing_c"],
                cloud_cover_pct=call.data["cloud_cover_pct"],
                pool_water_temp_c=call.data["pool_water_temp_c"],
            )
            hass.bus.async_fire(f"{DOMAIN}_simulation_completed", result["savings"])
            return result

        hass.services.async_register(
            DOMAIN,
            SERVICE_SIMULATE_SCENARIO,
            _handle_simulate_scenario,
            schema=SERVICE_SCHEMA,
            supports_response=SupportsResponse.OPTIONAL,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SIMULATE_YEAR):

        async def _handle_simulate_year(call: ServiceCall) -> ServiceResponse:
            result: dict[str, Any] = await hass.async_add_executor_job(
                run_annual_4seasons_simulation, dict(call.data)
            )
            hass.bus.async_fire(f"{DOMAIN}_annual_simulation_completed", result["annual_kpis"])
            return result

        hass.services.async_register(
            DOMAIN,
            SERVICE_SIMULATE_YEAR,
            _handle_simulate_year,
            schema=SERVICE_YEAR_SCHEMA,
            supports_response=SupportsResponse.OPTIONAL,
        )

    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_SIMULATE_SCENARIO)
            hass.services.async_remove(DOMAIN, SERVICE_SIMULATE_YEAR)
    return unload_ok
