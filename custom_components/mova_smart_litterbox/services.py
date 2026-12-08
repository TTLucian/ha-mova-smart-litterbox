import probatio
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er

from .api import MovaApiError, MovaAuthError
from .const import DOMAIN
from .coordinator import MovaLitterboxCoordinator

SERVICE_FACTORY_RESET = "factory_reset"
SERVICE_CALIBRATE_SCALE = "calibrate_scale"
SERVICE_SYNC_TIMEZONE = "sync_timezone"
CONFIRM_SCHEMA = probatio.Schema(
    {
        probatio.Required("entity_id"): cv.entity_id,
        probatio.Required("confirm"): probatio.All(bool, probatio.In([True])),
    }
)


async def async_register_services(hass: HomeAssistant) -> None:
    async def async_resolve_coordinator(entity_id: str) -> MovaLitterboxCoordinator:
        registry_entry = er.async_get(hass).async_get(entity_id)
        if registry_entry is None or registry_entry.platform != DOMAIN or registry_entry.config_entry_id is None:
            raise HomeAssistantError("entity_id must belong to a configured MOVA Litter Box")
        config_entry = hass.config_entries.async_get_entry(registry_entry.config_entry_id)
        if config_entry is None or not isinstance(config_entry.runtime_data, MovaLitterboxCoordinator):
            raise HomeAssistantError("The selected MOVA device is not loaded")
        return config_entry.runtime_data

    async def async_factory_reset(call: ServiceCall) -> None:
        if call.context.user_id is None:
            raise HomeAssistantError("Factory reset must be called manually from Home Assistant")
        coordinator = await async_resolve_coordinator(call.data["entity_id"])
        try:
            await coordinator.async_factory_reset()
        except (MovaApiError, MovaAuthError) as err:
            raise HomeAssistantError(f"Factory reset request failed: {err}") from err

    async def async_calibrate_scale(call: ServiceCall) -> None:
        if call.context.user_id is None:
            raise HomeAssistantError("Scale calibration must be called manually from Home Assistant")
        coordinator = await async_resolve_coordinator(call.data["entity_id"])
        try:
            await coordinator.async_calibrate_scale()
        except (MovaApiError, MovaAuthError) as err:
            raise HomeAssistantError(f"Scale calibration request failed: {err}") from err

    async def async_sync_timezone(call: ServiceCall) -> None:
        if call.context.user_id is None:
            raise HomeAssistantError("Timezone sync must be called manually from Home Assistant")
        coordinator = await async_resolve_coordinator(call.data["entity_id"])
        try:
            await coordinator.async_sync_timezone()
        except (MovaApiError, MovaAuthError) as err:
            raise HomeAssistantError(f"Timezone sync request failed: {err}") from err

    if not hass.services.has_service(DOMAIN, SERVICE_FACTORY_RESET):
        hass.services.async_register(
            DOMAIN,
            SERVICE_FACTORY_RESET,
            async_factory_reset,
            schema=CONFIRM_SCHEMA,
        )
    if not hass.services.has_service(DOMAIN, SERVICE_CALIBRATE_SCALE):
        hass.services.async_register(
            DOMAIN,
            SERVICE_CALIBRATE_SCALE,
            async_calibrate_scale,
            schema=CONFIRM_SCHEMA,
        )
    if not hass.services.has_service(DOMAIN, SERVICE_SYNC_TIMEZONE):
        hass.services.async_register(
            DOMAIN,
            SERVICE_SYNC_TIMEZONE,
            async_sync_timezone,
            schema=CONFIRM_SCHEMA,
        )


def async_remove_services_if_unused(hass: HomeAssistant, unloading_entry_id: str) -> None:
    another_entry_loaded = any(
        entry.entry_id != unloading_entry_id and entry.state is ConfigEntryState.LOADED
        for entry in hass.config_entries.async_entries(DOMAIN)
    )
    if not another_entry_loaded:
        for service in (
            SERVICE_FACTORY_RESET,
            SERVICE_CALIBRATE_SCALE,
            SERVICE_SYNC_TIMEZONE,
        ):
            if hass.services.has_service(DOMAIN, service):
                hass.services.async_remove(DOMAIN, service)
