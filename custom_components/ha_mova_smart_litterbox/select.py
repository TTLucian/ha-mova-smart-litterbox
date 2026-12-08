import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import MovaApiError, MovaAuthError
from .cleaning_schedule import parse_cleaning_schedules
from .const import CLEANING_MODES, CONF_DID, LEVELING_ANGLES, LITTER_TYPES
from .coordinator import MovaLitterboxCoordinator
from .entity import MovaBaseEntity
from .schedule import SCHEDULE_DEFINITIONS, ScheduleDefinition
from .schedule_entity import MovaScheduleEntity

_LOGGER = logging.getLogger(__name__)

CLEANING_MODE_VALUE_TO_LABEL = CLEANING_MODES
CLEANING_MODE_LABEL_TO_VALUE = {v: k for k, v in CLEANING_MODES.items()}
AIR_PURIFICATION_MODES = {
    "Quick": 6,
    "Standard": 18,
    "Long": 36,
}
AIR_PURIFICATION_MODE_VALUE_TO_LABEL = {value: label for label, value in AIR_PURIFICATION_MODES.items()}
LEVELING_ANGLE_LABEL_TO_VALUE = {label: value for value, label in LEVELING_ANGLES.items()}
LITTER_TYPE_LABEL_TO_VALUE = {label: value for value, label in LITTER_TYPES.items()}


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
            MovaCleaningModeSelect(coordinator, did),
            MovaAirPurificationModeSelect(coordinator, did),
            MovaLitterTypeSelect(coordinator, did),
            MovaLevelingAngleSelect(coordinator, did),
            MovaCleaningScheduleSlotSelect(coordinator, did),
            *(MovaScheduleSlotSelect(coordinator, did, definition) for definition in SCHEDULE_DEFINITIONS),
        ]
    )


class MovaCleaningModeSelect(MovaBaseEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:broom"

    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
    ) -> None:
        super().__init__(coordinator, did, "cleaning_mode", "Cleaning Mode")
        self._attr_translation_key = "cleaning_mode"
        self._attr_options = list(CLEANING_MODES.values())

    @property
    def current_option(self) -> str | None:
        props = self.coordinator.data.get("properties", {})
        value = props.get((3, 1))
        if value is None:
            return None
        return CLEANING_MODE_VALUE_TO_LABEL.get(value)

    async def async_select_option(self, option: str) -> None:
        value = CLEANING_MODE_LABEL_TO_VALUE.get(option)
        if value is None:
            _LOGGER.warning("Unknown cleaning mode option: %s", option)
            return
        try:
            await self.coordinator.async_set_property(3, 1, value)
        except MovaAuthError as err:
            raise HomeAssistantError(f"Authentication failed while setting cleaning mode: {err}") from err
        except MovaApiError as err:
            raise HomeAssistantError(f"Failed to set cleaning mode: {err}") from err


class MovaAirPurificationModeSelect(MovaBaseEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:air-purifier"

    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
    ) -> None:
        super().__init__(
            coordinator,
            did,
            "air_purification_mode",
            "Ventilation Duration",
        )
        self._attr_translation_key = "air_purification_mode"
        self._attr_options = list(AIR_PURIFICATION_MODES)

    @property
    def current_option(self) -> str | None:
        properties = self.coordinator.data.get("properties", {})
        value = properties.get((3, 17))
        return AIR_PURIFICATION_MODE_VALUE_TO_LABEL.get(value)

    async def async_select_option(self, option: str) -> None:
        value = AIR_PURIFICATION_MODES.get(option)
        if value is None:
            raise HomeAssistantError(f"Unsupported air purification mode option: {option}")
        try:
            await self.coordinator.async_set_property(3, 17, value)
        except MovaAuthError as err:
            raise HomeAssistantError(f"Authentication failed while setting air purification mode: {err}") from err
        except MovaApiError as err:
            raise HomeAssistantError(f"Failed to set air purification mode: {err}") from err


class MovaLevelingAngleSelect(MovaBaseEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:angle-acute"

    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
    ) -> None:
        super().__init__(
            coordinator,
            did,
            "leveling_angle",
            "Smoothing Angle",
        )
        self._attr_translation_key = "leveling_angle"

    @property
    def options(self) -> list[str]:
        return list(self._option_values())

    @property
    def current_option(self) -> str | None:
        properties = self.coordinator.data.get("properties", {})
        value = properties.get((3, 21))
        options = self._option_values()
        for label, angle in options.items():
            if angle == value:
                return label
        return LEVELING_ANGLES.get(value)

    async def async_select_option(self, option: str) -> None:
        value = self._option_values().get(option)
        if value is None:
            raise HomeAssistantError(f"Unsupported leveling angle option: {option}")
        try:
            await self.coordinator.async_set_property(3, 21, value)
        except MovaAuthError as err:
            raise HomeAssistantError(f"Authentication failed while setting smoothing angle: {err}") from err
        except MovaApiError as err:
            raise HomeAssistantError(f"Failed to set smoothing angle: {err}") from err

    def _option_values(self) -> dict[str, int]:
        values = LEVELING_ANGLE_LABEL_TO_VALUE.copy()
        gears = self.coordinator.data.get("smoothing_gears", {})
        if not isinstance(gears, dict):
            return values
        label_by_gear = {
            3: "Far left",
            2: "Left",
            1: "Slightly left",
            -1: "Slightly right",
            -2: "Right",
            -3: "Far right",
        }
        for gear, label in label_by_gear.items():
            value = gears.get(gear)
            if isinstance(value, int) and not isinstance(value, bool):
                values[label] = value
        return values


class MovaCleaningScheduleSlotSelect(MovaBaseEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:calendar-multiple"

    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "cleaning_schedule_interval",
            "Cleaning Schedule Interval",
        )
        self._attr_translation_key = "cleaning_schedule_interval"

    @property
    def options(self) -> list[str]:
        schedules, error = parse_cleaning_schedules(self.coordinator.data.get("properties", {}).get((3, 7)))
        if error is not None or not schedules:
            return []
        return [f"Schedule {index + 1}" for index in range(len(schedules))]

    @property
    def current_option(self) -> str | None:
        options = self.options
        if not options:
            return None
        index = self.coordinator.selected_cleaning_schedule_slot(len(options))
        return options[index]

    async def async_select_option(self, option: str) -> None:
        try:
            index = self.options.index(option)
        except ValueError as err:
            raise HomeAssistantError(f"Invalid cleaning schedule interval: {option}") from err
        self.coordinator.async_select_cleaning_schedule_slot(index)


class MovaLitterTypeSelect(MovaBaseEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:shaker-outline"

    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
    ) -> None:
        super().__init__(coordinator, did, "litter_type", "Litter Type")
        self._attr_translation_key = "litter_type"
        self._attr_options = list(LITTER_TYPE_LABEL_TO_VALUE)

    @property
    def current_option(self) -> str | None:
        properties = self.coordinator.data.get("properties", {})
        return LITTER_TYPES.get(properties.get((3, 12)))

    async def async_select_option(self, option: str) -> None:
        value = LITTER_TYPE_LABEL_TO_VALUE.get(option)
        if value is None:
            raise HomeAssistantError(f"Unsupported litter type option: {option}")
        try:
            await self.coordinator.async_set_property(3, 12, value)
        except MovaAuthError as err:
            raise HomeAssistantError(f"Authentication failed while setting litter type: {err}") from err
        except MovaApiError as err:
            raise HomeAssistantError(f"Failed to set litter type: {err}") from err


class MovaScheduleSlotSelect(MovaScheduleEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:format-list-numbered"

    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
        definition: ScheduleDefinition,
    ) -> None:
        super().__init__(
            coordinator,
            did,
            definition,
            f"{definition.key}_interval",
            f"{definition.name} Interval",
        )
        self._attr_translation_key = f"{definition.key}_interval"

    @property
    def options(self) -> list[str]:
        intervals = self._schedule_intervals()
        if not intervals:
            return []
        return [f"Interval {index + 1}" for index in range(len(intervals))]

    @property
    def current_option(self) -> str | None:
        options = self.options
        if not options:
            return None
        index = self.coordinator.selected_schedule_slot(self._schedule_definition.coordinate, len(options))
        return options[index]

    async def async_select_option(self, option: str) -> None:
        try:
            index = self.options.index(option)
        except ValueError as err:
            raise HomeAssistantError(f"Invalid interval for {self._schedule_definition.name}: {option}") from err
        self.coordinator.async_select_schedule_slot(self._schedule_definition.coordinate, index)
