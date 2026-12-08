from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import MovaApiClient, MovaApiError, MovaAuthError
from .const import (
    CONF_COUNTRY,
    CONF_DID,
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    CONF_REGION,
    PLATFORMS,
)
from .coordinator import MovaLitterboxCoordinator
from .services import async_register_services, async_remove_services_if_unused

type MovaConfigEntry = ConfigEntry[MovaLitterboxCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: MovaConfigEntry) -> bool:
    session = async_get_clientsession(hass)
    client = MovaApiClient(
        session=session,
        email=entry.data[CONF_EMAIL],
        password=entry.data[CONF_PASSWORD],
        country=entry.data[CONF_COUNTRY],
        region=entry.data.get(CONF_REGION),
    )
    client.did = entry.data[CONF_DID]

    stored_refresh = entry.data.get(CONF_REFRESH_TOKEN)
    if stored_refresh:
        client._refresh_token_value = stored_refresh

    try:
        await client.ensure_token()
    except MovaAuthError as err:
        raise ConfigEntryAuthFailed(f"Authentication failed: {err}") from err
    except MovaApiError as err:
        raise ConfigEntryNotReady(f"Failed to connect to MOVA: {err}") from err

    if client.refresh_token_value != stored_refresh:
        new_data = {**entry.data, CONF_REFRESH_TOKEN: client.refresh_token_value}
        hass.config_entries.async_update_entry(entry, data=new_data)

    timezone = hass.config.time_zone

    coordinator = MovaLitterboxCoordinator(hass, client, entry, timezone)
    try:
        await coordinator.async_setup()
    except (MovaApiError, MovaAuthError) as err:
        raise ConfigEntryNotReady(f"Failed to set up MOVA: {err}") from err
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    registry = er.async_get(hass)
    retired_user_setting_keys = {
        f"{client.did}_weight_unit",
        f"{client.did}_auto_firmware_update",
    }
    retired_notice_keys = {
        f"{client.did}_visit_notifications",
        f"{client.did}_abnormal_visit_notifications",
        f"{client.did}_consumable_notifications",
        f"{client.did}_auto_update_pet_weight",
    }
    for registry_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (
            registry_entry.unique_id in retired_user_setting_keys and registry_entry.domain in {"select", "switch"}
        ) or (registry_entry.unique_id in retired_notice_keys and registry_entry.domain == "switch"):
            registry.async_remove(registry_entry.entity_id)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.start_mqtt_client()
    await async_register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MovaConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_shutdown()
        async_remove_services_if_unused(hass, entry.entry_id)
    return unload_ok
