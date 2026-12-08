from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .alerts import decode_bitmask
from .const import (
    ADDITIONAL_WARNING_CODE_MAP,
    CONF_DID,
    FAULT_CODE_MAP,
    WARNING_CODE_MAP,
)
from .coordinator import MovaLitterboxCoordinator
from .entity import MovaBaseEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    del hass
    coordinator: MovaLitterboxCoordinator = entry.runtime_data
    did = entry.data[CONF_DID]
    async_add_entities(
        [
            MovaMqttConnectionSensor(coordinator, did),
            MovaDeviceReachabilitySensor(coordinator, did),
            MovaActiveWarningSensor(coordinator, did),
            MovaActiveFaultSensor(coordinator, did),
        ]
    )


class MovaMqttConnectionSensor(MovaBaseEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(coordinator, did, "mqtt_broker_connection", "MOVA MQTT Broker Connection")
        self._attr_translation_key = "mqtt_broker_connection"

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.mqtt_connected

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        last_message = self.coordinator.mqtt_last_message
        if last_message is None:
            return {}
        return {"last_message_received": last_message.isoformat()}


class MovaDeviceReachabilitySensor(MovaBaseEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(coordinator, did, "device_reachability", "MOVA Device Reachability")
        self._attr_translation_key = "device_reachability"

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.device_reachable

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        checked_at = self.coordinator.device_reachability_checked_at
        if checked_at is None:
            return {}
        return {"last_checked": checked_at.isoformat()}


class MovaActiveWarningSensor(MovaBaseEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:alert-circle-outline"

    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(coordinator, did, "active_warning", "Active Warning")
        self._attr_translation_key = "active_warning"

    @property
    def is_on(self) -> bool:
        properties = self.coordinator.data.get("properties", {})
        return bool(
            decode_bitmask(properties.get((2, 2)), WARNING_CODE_MAP)
            or decode_bitmask(properties.get((2, 11)), ADDITIONAL_WARNING_CODE_MAP)
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        properties = self.coordinator.data.get("properties", {})
        alerts = decode_bitmask(properties.get((2, 2)), WARNING_CODE_MAP)
        alerts += decode_bitmask(properties.get((2, 11)), ADDITIONAL_WARNING_CODE_MAP)
        return {
            "alerts": [item["name"] for item in alerts],
            "codes": [item["code"] for item in alerts],
        }


class MovaActiveFaultSensor(MovaBaseEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:alert-octagon-outline"

    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(coordinator, did, "active_fault", "Active Fault")
        self._attr_translation_key = "active_fault"

    @property
    def is_on(self) -> bool:
        properties = self.coordinator.data.get("properties", {})
        return bool(decode_bitmask(properties.get((2, 6)), FAULT_CODE_MAP))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        faults = decode_bitmask(
            self.coordinator.data.get("properties", {}).get((2, 6)),
            FAULT_CODE_MAP,
        )
        return {
            "faults": [item["name"] for item in faults],
            "codes": [item["code"] for item in faults],
        }
