import asyncio
import logging
import ssl
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    MovaApiClient,
    MovaApiError,
    MovaAuthError,
    MovaDeviceOfflineError,
    MovaUnsupportedOperationError,
)
from .const import CONF_REFRESH_TOKEN, READABLE_PROPERTIES, SCAN_INTERVAL_SECONDS
from .consumables import find_consumable
from .mqtt import MovaMqttClient, PropertyUpdates, create_mqtt_ssl_context

_LOGGER = logging.getLogger(__name__)
_ACTION_PENDING_TIMEOUT_SECONDS = 120
_ACTIVE_DEVICE_STATUS_VALUES = set(range(1, 14)) | set(range(15, 19))
_CONTROL_ACTIONS = {(3, 4), (3, 5), (3, 6)}
_MOMENTARY_ACTION_PROPERTIES = {(3, 13), (3, 14)}
_NOTICE_SETTINGS = {
    "normalVisitFlag",
    "abNormalVisitFlag",
    "materialFlag",
}


class MovaLitterboxCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    def __init__(
        self,
        hass: HomeAssistant,
        client: MovaApiClient,
        entry: ConfigEntry,
        timezone: str,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="MOVA Litter Box",
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.client = client
        self._entry = entry
        self.timezone = timezone
        self.device_info: dict[str, Any] = {}
        self.pet_info: list[dict[str, Any]] = []
        self._mqtt_task: asyncio.Task[None] | None = None
        self._mqtt_client: MovaMqttClient | None = None
        self._action_request_pending = False
        self._action_seen_active = False
        self._action_request_started: float | None = None
        self._property_update_generation: dict[tuple[int, int], int] = {}
        self._selected_schedule_slots: dict[tuple[int, int], int] = {}
        self._selected_cleaning_schedule = 0
        self._mqtt_connected: bool | None = None
        self._mqtt_last_message: datetime | None = None
        self._device_reachable: bool | None = None
        self._device_reachability_checked_at: datetime | None = None
        self._user_device_data_supported: bool | None = None

    async def async_setup(self) -> None:
        """Fetch device and pet info once during setup."""
        self.device_info = await self.client.get_device_info()
        self.pet_info = await self.client.get_pet_info()
        mqtt_domains: dict[str, Any] | None = None
        try:
            mqtt_domains = await self.client.get_mqtt_domain_list()
        except (TimeoutError, MovaApiError, aiohttp.ClientError) as err:
            _LOGGER.debug(
                "MOVA regional MQTT broker discovery failed: %s",
                type(err).__name__,
                exc_info=True,
            )
        try:
            mqtt_metadata = await self.client.get_device_mqtt_metadata()
        except (TimeoutError, MovaApiError, aiohttp.ClientError) as err:
            _LOGGER.debug(
                "MOVA device MQTT binding lookup failed: %s",
                type(err).__name__,
                exc_info=True,
            )
            return

        if mqtt_metadata is None:
            _LOGGER.debug("MOVA MQTT binding lookup did not find the configured device")
            return

        _LOGGER.debug(
            "MOVA device MQTT binding: model=%s bind_domain=%s",
            mqtt_metadata.get("model"),
            mqtt_metadata.get("bindDomain"),
        )
        region_data = mqtt_domains.get("data") if mqtt_domains else None
        region_url = region_data.get("regionUrl") if isinstance(region_data, dict) else None
        try:
            mqtt_ssl_context = await self.hass.async_add_executor_job(create_mqtt_ssl_context)
        except (OSError, ssl.SSLError) as err:
            _LOGGER.exception(
                "Unable to initialize MOVA MQTT TLS; live updates are disabled: %s",
                type(err).__name__,
            )
            return

        self._mqtt_client = MovaMqttClient(
            uid=self.client.uid,
            get_access_token=self.async_get_mqtt_access_token,
            did=self.client.did,
            master_uid=mqtt_metadata.get("masterUid"),
            model=mqtt_metadata.get("model"),
            region=self.client.region,
            region_url=region_url,
            bind_domain=mqtt_metadata.get("bindDomain"),
            ssl_context=mqtt_ssl_context,
            on_properties_changed=self.async_apply_mqtt_properties,
            on_connection_changed=self.async_set_mqtt_connected,
            on_message_received=self.async_record_mqtt_message,
        )

    async def async_get_mqtt_access_token(self) -> str | None:
        """Return a current access token for MQTT connection attempts."""
        try:
            await self.client.ensure_token()
        except (TimeoutError, MovaApiError, aiohttp.ClientError) as err:
            _LOGGER.warning(
                "Unable to refresh MOVA credentials for MQTT: %s",
                type(err).__name__,
            )
            return None
        return self.client.access_token

    def start_mqtt_client(self) -> None:
        """Start the MQTT listener without blocking Home Assistant startup."""
        if self._mqtt_client is not None:
            self._mqtt_task = self.hass.async_create_background_task(
                self._mqtt_client.async_run(),
                f"{self.name} MQTT listener",
                eager_start=False,
            )
            self._mqtt_client = None

    @property
    def mqtt_connected(self) -> bool | None:
        """Return whether Home Assistant's MQTT listener is connected to MOVA."""
        return self._mqtt_connected

    @property
    def mqtt_last_message(self) -> datetime | None:
        """Return when the last message arrived on this device's MQTT topic."""
        return self._mqtt_last_message

    @property
    def device_reachable(self) -> bool | None:
        """Return the latest reachability result from the REST property probe."""
        return self._device_reachable

    @property
    def device_reachability_checked_at(self) -> datetime | None:
        """Return when the last REST property reachability probe completed."""
        return self._device_reachability_checked_at

    @property
    def user_device_data_supported(self) -> bool | None:
        """Return whether MOVA accepts app-level user-device data operations."""
        return self._user_device_data_supported

    def async_set_mqtt_connected(self, connected: bool) -> None:
        """Record the MQTT listener's broker connection state."""
        if self._mqtt_connected == connected:
            return
        self._mqtt_connected = connected
        self.async_update_listeners()

    def selected_schedule_slot(self, coordinate: tuple[int, int], slot_count: int) -> int:
        if slot_count <= 0:
            return 0
        index = self._selected_schedule_slots.get(coordinate, 0)
        index = min(max(index, 0), slot_count - 1)
        self._selected_schedule_slots[coordinate] = index
        return index

    def async_select_schedule_slot(self, coordinate: tuple[int, int], index: int) -> None:
        if index < 0:
            raise HomeAssistantError("Schedule interval index cannot be negative")
        if self._selected_schedule_slots.get(coordinate, 0) == index:
            return
        self._selected_schedule_slots[coordinate] = index
        self.async_update_listeners()

    def selected_cleaning_schedule_slot(self, slot_count: int) -> int:
        if slot_count <= 0:
            return 0
        self._selected_cleaning_schedule = min(max(self._selected_cleaning_schedule, 0), slot_count - 1)
        return self._selected_cleaning_schedule

    def async_select_cleaning_schedule_slot(self, index: int) -> None:
        if index < 0:
            raise HomeAssistantError("Cleaning schedule interval index cannot be negative")
        self._selected_cleaning_schedule = index
        self.async_update_listeners()

    def async_record_mqtt_message(self) -> None:
        """Record an inbound message from the configured device topic."""
        self._mqtt_last_message = datetime.now(tz=UTC)
        self.async_update_listeners()

    def _set_device_reachability(self, reachable: bool | None) -> None:
        self._device_reachable = reachable
        self._device_reachability_checked_at = datetime.now(tz=UTC)
        self.async_update_listeners()

    @staticmethod
    def _property_results_indicate_reachability(
        results: list[dict[str, Any]],
    ) -> bool | None:
        if not results:
            return None
        return not all(result.get("code") == -4003 for result in results)

    def async_apply_mqtt_properties(self, updates: PropertyUpdates) -> None:
        """Apply known MQTT property updates and notify entities immediately."""
        self._apply_property_updates(updates)
        self._reconcile_pending_action()

    async def async_set_property(self, siid: int, piid: int, value: Any) -> None:
        """Set a property and optimistically update state until telemetry refreshes it."""
        await self.client.set_property(siid, piid, value)
        self._apply_property_updates({(siid, piid): value})

    def _apply_property_updates(self, updates: PropertyUpdates) -> None:
        if self.data is None:
            _LOGGER.debug("Ignoring property updates received before initial REST data")
            return

        properties = self.data.get("properties")
        if not isinstance(properties, dict):
            properties = {}
        for coordinate in updates:
            self._property_update_generation[coordinate] = self._property_update_generation.get(coordinate, 0) + 1
        self.data = {
            **self.data,
            "properties": {**properties, **updates},
        }
        self.async_update_listeners()

    def _preserve_property_updates_since(
        self,
        properties: dict[tuple[int, int], Any],
        generations_at_refresh_start: dict[tuple[int, int], int],
    ) -> dict[tuple[int, int], Any]:
        """Keep newer MQTT/optimistic values over a REST read started earlier."""
        current_properties = self.data.get("properties", {}) if self.data else {}
        if not isinstance(current_properties, dict):
            return properties

        merged_properties = properties.copy()
        for coordinate, generation in self._property_update_generation.items():
            if generation > generations_at_refresh_start.get(coordinate, 0) and coordinate in current_properties:
                merged_properties[coordinate] = current_properties[coordinate]
        return merged_properties

    @property
    def device_action_in_progress(self) -> bool:
        """Return whether the device reports a known momentary action in progress."""
        if self._action_request_pending:
            return True
        properties = self.data.get("properties", {}) if self.data else {}
        if not isinstance(properties, dict):
            return False
        return self._properties_report_action_in_progress(properties)

    async def async_run_momentary_property_action(self, siid: int, piid: int) -> None:
        """Send a momentary property command and prevent overlapping actions."""
        if self.device_action_in_progress:
            raise HomeAssistantError("A MOVA device action is already in progress")

        self._action_request_pending = True
        self._action_seen_active = False
        self._action_request_started = monotonic()
        self.async_update_listeners()
        try:
            await self.client.set_property(siid, piid, 1)
        except MovaApiError:
            self._clear_pending_action()
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise HomeAssistantError(
                "The MOVA command outcome is unknown; action buttons will remain "
                "unavailable until device status confirms idle or an idle refresh "
                "clears the timeout"
            ) from err

    async def async_run_miot_action(self, siid: int, aiid: int, arguments: list[Any]) -> None:
        """Send an experimental MIoT action and serialize it with other actions."""
        action = (siid, aiid)
        is_control_action = action in _CONTROL_ACTIONS
        if self.device_action_in_progress and not is_control_action:
            raise HomeAssistantError("A MOVA device action is already in progress")

        properties = self.data.get("properties", {}) if self.data else {}
        self._action_request_pending = True
        self._action_seen_active = (
            is_control_action
            and isinstance(properties, dict)
            and self._properties_report_action_in_progress(properties)
        )
        self._action_request_started = monotonic()
        self.async_update_listeners()
        try:
            await self.client.send_action(siid, aiid, arguments)
        except MovaApiError:
            self._clear_pending_action()
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise HomeAssistantError(
                "The MOVA action outcome is unknown; action controls will remain "
                "unavailable until device status confirms idle or an idle refresh "
                "clears the timeout"
            ) from err

    async def async_factory_reset(self) -> None:
        """Send the app-reported factory reset MIoT action."""
        await self.async_run_miot_action(5, 2, [{"piid": 2, "value": 0}])

    async def async_calibrate_scale(self) -> None:
        """Send the app-reported scale calibration MIoT action."""
        await self.async_run_miot_action(5, 1, [{"piid": 1, "value": 0}])

    async def async_sync_timezone(self) -> None:
        model = self.device_info.get("model")
        serial_number = self.device_info.get("sn")
        if not isinstance(model, str) or not model:
            raise HomeAssistantError("MOVA device model is unavailable")
        if not isinstance(serial_number, str) or not serial_number:
            raise HomeAssistantError("MOVA device serial number is unavailable")
        await self.client.sync_device_timezone(self.timezone, model, serial_number)

    async def async_replace_air_filter(self) -> None:
        consumables = self.data.get("consumables") if self.data else None
        if not isinstance(consumables, list):
            raise HomeAssistantError("MOVA consumable data is unavailable")
        material = find_consumable(consumables, 2)
        if material is None or material.get("id") is None:
            raise HomeAssistantError("The air purification filter record has no replacement ID")
        remaining_days = await self.client.replace_consumable(material["id"])
        self.data = {
            **(self.data or {}),
            "consumables": [
                {**item, "remainDays": remaining_days} if item is material else item for item in consumables
            ],
        }
        self.async_update_listeners()

    async def async_set_user_device_data(self, property_name: str, value: str) -> None:
        if self._user_device_data_supported is False:
            raise HomeAssistantError("MOVA app-level device settings cannot currently be read for this account/device")
        await self.client.set_device_data(property_name, value)
        self._user_device_data_supported = True
        user_device_data = self.data.get("user_device_data", {}) if self.data else {}
        if not isinstance(user_device_data, dict):
            user_device_data = {}
        self.data = {
            **(self.data or {}),
            "user_device_data": {
                **user_device_data,
                property_name: value,
            },
        }
        self.async_update_listeners()

    async def async_set_notice_setting(self, setting: str, enabled: bool) -> None:
        notice_settings = self.data.get("notice_settings", {}) if self.data else {}
        if not isinstance(notice_settings, dict):
            notice_settings = {}
        if setting == "autoWeightFlag":
            payload = {setting: enabled}
        elif setting in _NOTICE_SETTINGS:
            payload = {key: bool(notice_settings.get(key, False)) for key in _NOTICE_SETTINGS}
            payload[setting] = enabled
        else:
            raise HomeAssistantError(f"Unsupported MOVA notification setting: {setting}")

        await self.client.set_notice_settings(payload)
        self.data = {
            **(self.data or {}),
            "notice_settings": {
                **notice_settings,
                setting: enabled,
            },
        }
        self.async_update_listeners()

    def _reconcile_pending_action(self, properties: dict[tuple[int, int], Any] | None = None) -> None:
        if not self._action_request_pending:
            return
        if properties is None:
            data_properties = self.data.get("properties", {}) if self.data else {}
            properties = data_properties if isinstance(data_properties, dict) else {}
        if self._properties_report_action_in_progress(properties):
            self._action_seen_active = True
            return
        if self._action_seen_active:
            self._clear_pending_action()
            return
        if (
            self._action_request_started is not None
            and monotonic() - self._action_request_started >= _ACTION_PENDING_TIMEOUT_SECONDS
        ):
            _LOGGER.warning(
                "MOVA action completion was not observed within %s seconds; "
                "re-enabling action buttons after an idle device refresh",
                _ACTION_PENDING_TIMEOUT_SECONDS,
            )
            self._clear_pending_action()

    @staticmethod
    def _properties_report_action_in_progress(
        properties: dict[tuple[int, int], Any],
    ) -> bool:
        return properties.get((2, 1)) in _ACTIVE_DEVICE_STATUS_VALUES or any(
            properties.get(coordinate) == 1 for coordinate in _MOMENTARY_ACTION_PROPERTIES
        )

    def _clear_pending_action(self) -> None:
        if not self._action_request_pending:
            return
        self._action_request_pending = False
        self._action_seen_active = False
        self._action_request_started = None
        self.async_update_listeners()

    async def async_shutdown(self) -> None:
        """Stop the MQTT listener and coordinator cleanly."""
        if self._mqtt_task is not None:
            self._mqtt_task.cancel()
            try:
                await self._mqtt_task
            except asyncio.CancelledError:
                pass
            self._mqtt_task = None
        await super().async_shutdown()

    def _today_str(self) -> str:
        return datetime.now(tz=ZoneInfo(self.timezone)).strftime("%Y/%m/%d")

    def _persist_refresh_token(self) -> None:
        """Save the current refresh token to config entry if it changed."""
        current = self._entry.data.get(CONF_REFRESH_TOKEN)
        if self.client.refresh_token_value and self.client.refresh_token_value != current:
            new_data = {**self._entry.data, CONF_REFRESH_TOKEN: self.client.refresh_token_value}
            self.hass.config_entries.async_update_entry(self._entry, data=new_data)

    def _build_pet_avatar_map(self) -> dict[str, str]:
        """Build a mapping of pet_id -> avatar URL from pet_info."""
        avatars: dict[str, str] = {}
        for pet in self.pet_info:
            pet_id = str(pet.get("id", ""))
            avatar = pet.get("petAvatar", "")
            if pet_id and avatar:
                avatars[pet_id] = avatar
        return avatars

    @staticmethod
    def _extract_latest_weights(
        visit_details: list[dict[str, Any]],
    ) -> dict[str, int]:
        """Get the most recent weight per pet from visit details.

        Visit details are ordered newest-first, so the first occurrence
        of each petId with a weight value is the latest.
        """
        weights: dict[str, int] = {}
        for visit in visit_details:
            pet_id = str(visit.get("petId", ""))
            weight = visit.get("weight")
            if pet_id and weight is not None and pet_id not in weights:
                weights[pet_id] = weight
        return weights

    async def _async_update_data(self) -> dict[str, Any]:
        property_generations_at_start = self._property_update_generation.copy()
        try:
            self.pet_info = await self.client.get_pet_info()

            try:
                properties = await self.client.get_properties(READABLE_PROPERTIES)
            except MovaDeviceOfflineError:
                self._set_device_reachability(False)
                current_properties = self.data.get("properties", {}) if self.data else {}
                properties = current_properties if isinstance(current_properties, dict) else {}
            except TimeoutError, MovaApiError, aiohttp.ClientError:
                self._set_device_reachability(None)
                raise
            else:
                self._set_device_reachability(
                    self._property_results_indicate_reachability(self.client.last_property_results)
                )
            properties = self._preserve_property_updates_since(properties, property_generations_at_start)
            self._reconcile_pending_action(properties)
            visit_summary = await self.client.get_visit_summary(self._today_str(), self.timezone)
            consumables = await self.client.get_consumables()
            model = self.device_info.get("model")
            if not isinstance(model, str) or not model:
                model = ""
            try:
                smoothing_gears = await self.client.get_smoothing_gears(model)
            except (TimeoutError, MovaApiError, aiohttp.ClientError) as err:
                _LOGGER.warning(
                    "Unable to fetch MOVA smoothing gears: %s",
                    type(err).__name__,
                )
                previous_smoothing_gears = self.data.get("smoothing_gears") if self.data else {}
                smoothing_gears = previous_smoothing_gears if isinstance(previous_smoothing_gears, dict) else {}
            try:
                notice_settings = await self.client.get_notice_settings()
            except (TimeoutError, MovaApiError, aiohttp.ClientError) as err:
                _LOGGER.warning(
                    "Unable to fetch MOVA notification settings: %s",
                    type(err).__name__,
                )
                previous_notice_settings = self.data.get("notice_settings") if self.data else {}
                notice_settings = previous_notice_settings if isinstance(previous_notice_settings, dict) else {}
            visit_details = await self.client.get_visit_details(self._today_str(), self.timezone, page=1, page_size=50)
            previous_user_device_data = self.data.get("user_device_data") if self.data else {}
            if self._user_device_data_supported is False:
                user_device_data = previous_user_device_data if isinstance(previous_user_device_data, dict) else {}
            else:
                try:
                    user_device_data = await self.client.get_device_data(["prop.s_auto_upgrade", "prop.s_weightUnit"])
                except MovaUnsupportedOperationError:
                    if self._user_device_data_supported is not False:
                        _LOGGER.warning(
                            "MOVA user-device settings are unsupported for this "
                            "account/device; disabling the affected entities"
                        )
                    self._user_device_data_supported = False
                    user_device_data = previous_user_device_data if isinstance(previous_user_device_data, dict) else {}
                except (TimeoutError, MovaApiError, aiohttp.ClientError) as err:
                    _LOGGER.warning(
                        "Unable to fetch MOVA user device settings: %s",
                        type(err).__name__,
                    )
                    user_device_data = previous_user_device_data if isinstance(previous_user_device_data, dict) else {}
                else:
                    self._user_device_data_supported = True
            try:
                abnormalities = await self.client.get_abnormalities(model)
            except (TimeoutError, MovaApiError, aiohttp.ClientError) as err:
                _LOGGER.warning(
                    "Unable to fetch MOVA abnormality collection: %s",
                    type(err).__name__,
                    exc_info=True,
                )
                abnormalities = self.data.get("abnormalities") if self.data else None
            else:
                _LOGGER.debug(
                    "MOVA abnormality collection received: schema=%s collection_type=%s",
                    self._describe_debug_schema(abnormalities),
                    type(abnormalities).__name__,
                )

            last_visit = visit_details[0] if visit_details else None
            latest_weights = self._extract_latest_weights(visit_details)
            pet_avatars = self._build_pet_avatar_map()

            self._persist_refresh_token()

            return {
                "properties": properties,
                "visit_summary": visit_summary,
                "consumables": consumables,
                "last_visit": last_visit,
                "visit_details": visit_details,
                "latest_weights": latest_weights,
                "pet_avatars": pet_avatars,
                "abnormalities": abnormalities,
                "user_device_data": user_device_data,
                "notice_settings": notice_settings,
                "smoothing_gears": smoothing_gears,
            }
        except MovaAuthError as err:
            raise UpdateFailed(f"Authentication failed: {err}") from err
        except MovaApiError as err:
            raise UpdateFailed(f"API error: {err}") from err

    @classmethod
    def _describe_debug_schema(cls, value: Any) -> Any:
        """Describe abnormality data without logging personal payload values."""
        if isinstance(value, dict):
            return {key: cls._describe_debug_schema(item) for key, item in value.items()}
        if isinstance(value, list):
            if not value:
                return {"type": "list", "items": None, "length": 0}
            item_schemas = [cls._describe_debug_schema(item) for item in value]
            if all(schema == item_schemas[0] for schema in item_schemas[1:]):
                return {
                    "type": "list",
                    "items": item_schemas[0],
                    "length": len(value),
                }
            return {
                "type": "list",
                "items": item_schemas,
                "length": len(value),
            }
        if value is None:
            return "null"
        return type(value).__name__
