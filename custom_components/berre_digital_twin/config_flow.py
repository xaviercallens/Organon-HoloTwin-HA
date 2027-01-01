"""Config flow for the Berre-les-Alpes Digital Twin integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

from .const import (
    CONF_OUTDOOR_TEMP_ENTITY,
    CONF_POOL_COVER_ENTITY,
    CONF_POOL_TEMP_ENTITY,
    CONF_TWIN_SERVER_URL,
    CONF_WEATHER_ENTITY,
    CONF_WEST_SHUTTERS_ENTITY,
    DEFAULT_NAME,
    DEFAULT_TWIN_SERVER_URL,
    DEFAULT_WEATHER_ENTITY,
    DOMAIN,
    PARCEL_ID,
)


def _build_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(
                CONF_WEATHER_ENTITY,
                default=defaults.get(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY),
            ): str,
            vol.Optional(
                CONF_OUTDOOR_TEMP_ENTITY,
                default=defaults.get(CONF_OUTDOOR_TEMP_ENTITY, ""),
            ): str,
            vol.Optional(
                CONF_POOL_TEMP_ENTITY,
                default=defaults.get(CONF_POOL_TEMP_ENTITY, "sensor.piscine_temperature_eau"),
            ): str,
            vol.Optional(
                CONF_WEST_SHUTTERS_ENTITY,
                default=defaults.get(CONF_WEST_SHUTTERS_ENTITY, "cover.volets_terrasse_ouest"),
            ): str,
            vol.Optional(
                CONF_POOL_COVER_ENTITY,
                default=defaults.get(CONF_POOL_COVER_ENTITY, "cover.piscine_volet_immerge"),
            ): str,
            vol.Optional(
                CONF_TWIN_SERVER_URL,
                default=defaults.get(CONF_TWIN_SERVER_URL, DEFAULT_TWIN_SERVER_URL),
            ): str,
        }
    )


class BerreDigitalTwinConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Berre-les-Alpes Digital Twin."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        await self.async_set_unique_id(PARCEL_ID)
        self._abort_if_unique_id_configured()

        if user_input is not None:
            return self.async_create_entry(title=DEFAULT_NAME, data=user_input)

        return self.async_show_form(step_id="user", data_schema=_build_schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return BerreDigitalTwinOptionsFlow(config_entry)


class BerreDigitalTwinOptionsFlow(config_entries.OptionsFlow):
    """Allow rebinding physical sensors or 3D viewer URL at any time."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        merged = {**self._entry.data, **self._entry.options}
        return self.async_show_form(step_id="init", data_schema=_build_schema(merged))
