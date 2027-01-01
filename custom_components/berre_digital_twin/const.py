"""Constants for the Berre-les-Alpes Digital Twin Home Assistant integration."""

DOMAIN = "berre_digital_twin"
DEFAULT_NAME = "Villa Berre-les-Alpes (AK 5)"

CONF_WEATHER_ENTITY = "weather_entity"
CONF_OUTDOOR_TEMP_ENTITY = "outdoor_temp_entity"
CONF_POOL_TEMP_ENTITY = "pool_temp_entity"
CONF_WEST_SHUTTERS_ENTITY = "west_shutters_entity"
CONF_POOL_COVER_ENTITY = "pool_cover_entity"
CONF_TWIN_SERVER_URL = "twin_server_url"

DEFAULT_WEATHER_ENTITY = "weather.maison"
DEFAULT_TWIN_SERVER_URL = ""

PARCEL_ID = "REF-HILLSIDE-4290M2"
DEFAULT_LATITUDE = 43.82
DEFAULT_LONGITUDE = 7.32
DEFAULT_ELEVATION_M = 415.0

PLATFORMS = ["sensor", "binary_sensor", "switch", "number"]
SERVICE_SIMULATE_SCENARIO = "simulate_scenario"
