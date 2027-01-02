"""DataUpdateCoordinator connecting Home Assistant entities to the Digital Twin physics core."""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_OUTDOOR_TEMP_ENTITY,
    CONF_POOL_COVER_ENTITY,
    CONF_POOL_TEMP_ENTITY,
    CONF_TWIN_SERVER_URL,
    CONF_WEATHER_ENTITY,
    CONF_WEST_SHUTTERS_ENTITY,
    DEFAULT_NAME,
    DOMAIN,
    PARCEL_ID,
)
from .physics_core import BerreDigitalTwinEngine, load_property_model

_LOGGER = logging.getLogger(__name__)


class BerreTwinCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator running the Berre-les-Alpes multi-zone & pool physics twin."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=dt.timedelta(minutes=5),
        )
        self.entry = entry
        self.engine: BerreDigitalTwinEngine | None = None

        # Virtual controls (used when no physical actuator is bound yet or for overrides)
        self.auto_pilot_enabled: bool = True
        self.virtual_pool_cover_closed: bool = True
        self.virtual_west_shutters_pct: float = 0.0
        self.sejour_setpoint_c: float = 20.5

    @property
    def cfg(self) -> dict[str, Any]:
        return {**self.entry.data, **self.entry.options}

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, PARCEL_ID)},
            name=DEFAULT_NAME,
            manufacturer="Organon Digital Twin",
            model="Villa 200 m² + Piscine 12×6 m + Terrain 4 290 m² (Alt. 414.6 m)",
            sw_version="4.2.0",
            configuration_url=self.cfg.get(CONF_TWIN_SERVER_URL) or None,
        )

    def _read_float_state(self, entity_id: str | None, fallback: float) -> float:
        if not entity_id:
            return fallback
        st = self.hass.states.get(entity_id)
        if st is None or st.state in ("unknown", "unavailable", ""):
            return fallback
        try:
            return float(st.state)
        except (ValueError, TypeError):
            return fallback

    async def _async_ensure_engine(self) -> BerreDigitalTwinEngine:
        if self.engine is None:
            model = await self.hass.async_add_executor_job(load_property_model)
            self.engine = BerreDigitalTwinEngine(model)
        return self.engine

    async def _async_update_data(self) -> dict[str, Any]:
        engine = await self._async_ensure_engine()

        # Sync living-room setpoint override into thermal zone 0
        for z in engine.model["thermal_zones"]:
            if z["id"] == "sejour_cuisine":
                z["target_temp_c"] = self.sejour_setpoint_c

        # Read weather & physical entities from Home Assistant state machine
        outdoor_temp = 12.5
        humidity = 58.0
        wind_kmh = 9.0
        clouds_pct = 20.0

        weather_id = self.cfg.get(CONF_WEATHER_ENTITY)
        if weather_id:
            w_state = self.hass.states.get(weather_id)
            if w_state is not None:
                attrs = w_state.attributes
                if attrs.get("temperature") is not None:
                    outdoor_temp = float(attrs["temperature"])
                if attrs.get("humidity") is not None:
                    humidity = float(attrs["humidity"])
                if attrs.get("wind_speed") is not None:
                    wind_kmh = float(attrs["wind_speed"])
                if attrs.get("cloud_coverage") is not None:
                    clouds_pct = float(attrs["cloud_coverage"])

        outdoor_temp = self._read_float_state(self.cfg.get(CONF_OUTDOOR_TEMP_ENTITY), outdoor_temp)
        pool_water_temp = self._read_float_state(self.cfg.get(CONF_POOL_TEMP_ENTITY), max(11.0, outdoor_temp + 1.5))

        # West shutters position (HA cover: current_position 100=open -> closed_pct = 100 - pos)
        west_shutters_closed = self.virtual_west_shutters_pct
        cover_id = self.cfg.get(CONF_WEST_SHUTTERS_ENTITY)
        if cover_id:
            c_state = self.hass.states.get(cover_id)
            if c_state is not None and c_state.state not in ("unknown", "unavailable"):
                pos = c_state.attributes.get("current_position")
                if pos is not None:
                    west_shutters_closed = max(0.0, min(100.0, 100.0 - float(pos)))
                elif c_state.state == "closed":
                    west_shutters_closed = 100.0

        # Pool cover state
        pool_cover_closed = self.virtual_pool_cover_closed
        pc_id = self.cfg.get(CONF_POOL_COVER_ENTITY)
        if pc_id:
            pc_state = self.hass.states.get(pc_id)
            if pc_state is not None and pc_state.state not in ("unknown", "unavailable"):
                pool_cover_closed = pc_state.state == "closed"

        # Optional per-zone temperature sensors mapped in property_twin.json
        zone_temps: dict[str, float] = {}
        for z in engine.model["thermal_zones"]:
            ent = z.get("ha_temp_entity")
            if ent and self.hass.states.get(ent) is not None:
                zone_temps[z["id"]] = self._read_float_state(ent, z["target_temp_c"])

        now = dt_util.now()
        snapshot = engine.evaluate_snapshot(
            timestamp=now,
            outdoor_temp_c=outdoor_temp,
            outdoor_humidity_pct=humidity,
            wind_speed_kmh=wind_kmh,
            cloud_cover_pct=clouds_pct,
            west_shutters_closed_pct=west_shutters_closed,
            pool_cover_closed=pool_cover_closed,
            pool_water_temp_c=pool_water_temp,
            zone_temps_c=zone_temps,
            hvac_enabled=True,
        )
        sim_24h = engine.simulate_24h_counterfactual(
            start_time=now,
            mean_outdoor_temp_c=outdoor_temp,
            cloud_cover_pct=clouds_pct,
            pool_water_temp_c=pool_water_temp,
        )

        # Optional push to external 3D Twin Viewer server if configured
        server_url = (self.cfg.get(CONF_TWIN_SERVER_URL) or "").strip().rstrip("/")
        if server_url:
            try:
                session = async_get_clientsession(self.hass)
                await session.post(
                    f"{server_url}/api/ha-sync",
                    json={
                        "outdoor_temp_c": outdoor_temp,
                        "outdoor_humidity_pct": humidity,
                        "wind_speed_kmh": wind_kmh,
                        "cloud_cover_pct": clouds_pct,
                        "west_shutters_closed_pct": west_shutters_closed,
                        "pool_cover_closed": pool_cover_closed,
                        "pool_water_temp_c": pool_water_temp,
                        "zone_temps_c": zone_temps,
                    },
                    timeout=4,
                )
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Optional 3D Twin server sync skipped: %s", err)

        return {"snapshot": snapshot, "simulation_24h": sim_24h}
