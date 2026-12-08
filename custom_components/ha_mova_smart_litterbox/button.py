from datetime import time

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import MovaApiError, MovaAuthError
from .cleaning_schedule import (
    CleaningSchedule,
    encode_cleaning_schedules,
    parse_cleaning_schedules,
)
from .const import CONF_DID
from .consumables import find_consumable
from .coordinator import MovaLitterboxCoordinator
from .entity import MovaBaseEntity
from .schedule import (
    SCHEDULE_DEFINITIONS,
    ScheduleDefinition,
    ScheduleInterval,
    encode_schedule,
    parse_schedule,
)

MAX_CLEANING_SCHEDULES = 10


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
            MovaManualCleanButton(coordinator, did),
            MovaEmptyButton(coordinator, did),
            MovaLevelButton(coordinator, did),
            MovaCancelButton(coordinator, did),
            MovaPauseButton(coordinator, did),
            MovaContinueButton(coordinator, did),
            MovaAddCleaningScheduleButton(coordinator, did),
            MovaDeleteCleaningScheduleButton(coordinator, did),
            MovaManualAirPurificationButton(coordinator, did),
            MovaManualDeodorizingButton(coordinator, did),
            MovaAirFilterReplacedButton(coordinator, did),
            *(
                button
                for definition in SCHEDULE_DEFINITIONS
                for button in (
                    MovaAddScheduleIntervalButton(coordinator, did, definition),
                    MovaDeleteScheduleIntervalButton(coordinator, did, definition),
                )
            ),
        ]
    )


class MovaMomentaryPropertyButton(MovaBaseEntity, ButtonEntity):
    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
        key: str,
        name: str,
        siid: int,
        piid: int,
        icon: str,
    ) -> None:
        super().__init__(coordinator, did, key, name)
        self._siid = siid
        self._piid = piid
        self._attr_translation_key = key
        self._attr_icon = icon

    @property
    def available(self) -> bool:
        return super().available and not self.coordinator.device_action_in_progress

    async def async_press(self) -> None:
        try:
            await self.coordinator.async_run_momentary_property_action(self._siid, self._piid)
        except MovaAuthError as err:
            raise HomeAssistantError(f"Authentication failed while starting {self.name}: {err}") from err
        except MovaApiError as err:
            raise HomeAssistantError(f"Failed to start {self.name}: {err}") from err


class MovaManualAirPurificationButton(MovaMomentaryPropertyButton):
    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "manual_air_purification",
            "Start Fresh Air",
            3,
            13,
            "mdi:air-purifier",
        )


class MovaAirFilterReplacedButton(MovaBaseEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:air-filter"

    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "air_filter_replaced",
            "Air Purification Filter Replaced",
        )
        self._attr_translation_key = "air_filter_replaced"

    @property
    def available(self) -> bool:
        consumables = self.coordinator.data.get("consumables")
        material = find_consumable(consumables, 2)
        if material is None:
            return False
        return super().available and material.get("id") is not None

    async def async_press(self) -> None:
        try:
            await self.coordinator.async_replace_air_filter()
        except MovaAuthError as err:
            raise HomeAssistantError(f"Authentication failed while resetting {self.name}: {err}") from err
        except MovaApiError as err:
            raise HomeAssistantError(f"Failed to reset {self.name}: {err}") from err


class MovaMiotActionButton(MovaBaseEntity, ButtonEntity):
    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
        key: str,
        name: str,
        siid: int,
        aiid: int,
        icon: str,
    ) -> None:
        super().__init__(coordinator, did, key, name)
        self._attr_translation_key = key
        self._siid = siid
        self._aiid = aiid
        self._attr_icon = icon

    @property
    def available(self) -> bool:
        return super().available and not self.coordinator.device_action_in_progress

    async def async_press(self) -> None:
        try:
            await self.coordinator.async_run_miot_action(self._siid, self._aiid, [])
        except MovaAuthError as err:
            raise HomeAssistantError(f"Authentication failed while starting {self.name}: {err}") from err
        except MovaApiError as err:
            raise HomeAssistantError(f"Failed to start {self.name}: {err}") from err


class MovaManualCleanButton(MovaMiotActionButton):
    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "manual_clean",
            "Manual Clean",
            3,
            1,
            "mdi:broom",
        )


class MovaControlActionButton(MovaMiotActionButton):
    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
        key: str,
        name: str,
        aiid: int,
        icon: str,
        available_statuses: set[int],
    ) -> None:
        super().__init__(
            coordinator,
            did,
            key,
            name,
            3,
            aiid,
            icon,
        )
        self._available_statuses = available_statuses

    @property
    def available(self) -> bool:
        properties = self.coordinator.data.get("properties", {}) if self.coordinator.data else {}
        status = properties.get((2, 1)) if isinstance(properties, dict) else None
        return super(MovaMiotActionButton, self).available and status in self._available_statuses


class MovaCancelButton(MovaControlActionButton):
    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "cancel_action",
            "Cancel",
            4,
            "mdi:cancel",
            {1, 2, 3, 4, 5, 6},
        )


class MovaPauseButton(MovaControlActionButton):
    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "pause_action",
            "Pause",
            5,
            "mdi:pause",
            {1, 3, 5},
        )


class MovaContinueButton(MovaControlActionButton):
    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "continue_action",
            "Continue",
            6,
            "mdi:play",
            {2, 4, 6},
        )


class MovaEmptyButton(MovaMiotActionButton):
    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "empty",
            "Empty",
            3,
            2,
            "mdi:delete-empty-outline",
        )


class MovaLevelButton(MovaMiotActionButton):
    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "level",
            "Level",
            3,
            3,
            "mdi:format-horizontal-align-center",
        )


class MovaManualDeodorizingButton(MovaMomentaryPropertyButton):
    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "manual_deodorizing",
            "Start Deodorizing",
            3,
            14,
            "mdi:spray",
        )


class MovaAddCleaningScheduleButton(MovaBaseEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:calendar-plus"

    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(coordinator, did, "add_cleaning_schedule", "Add Cleaning Schedule")
        self._attr_translation_key = "add_cleaning_schedule"

    @property
    def available(self) -> bool:
        schedules, error = parse_cleaning_schedules(
            self.coordinator.data.get("properties", {}).get((3, 7)) if self.coordinator.data else None
        )
        return super().available and error is None and len(schedules or []) < MAX_CLEANING_SCHEDULES

    async def async_press(self) -> None:
        raw_value = self.coordinator.data.get("properties", {}).get((3, 7), "")
        schedules, error = parse_cleaning_schedules(raw_value)
        if error is not None or schedules is None:
            raise HomeAssistantError(f"Cannot add cleaning schedule: {error}")
        if len(schedules) >= MAX_CLEANING_SCHEDULES:
            raise HomeAssistantError(f"Cannot add more than {MAX_CLEANING_SCHEDULES} cleaning schedules")
        schedules.append(CleaningSchedule(True, frozenset(range(7)), time(9, 0)))
        await self.coordinator.async_set_property(3, 7, encode_cleaning_schedules(schedules))
        self.coordinator.async_select_cleaning_schedule_slot(len(schedules) - 1)


class MovaDeleteCleaningScheduleButton(MovaBaseEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:calendar-remove"

    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "delete_cleaning_schedule",
            "Delete Cleaning Schedule",
        )
        self._attr_translation_key = "delete_cleaning_schedule"

    @property
    def available(self) -> bool:
        schedules, error = parse_cleaning_schedules(
            self.coordinator.data.get("properties", {}).get((3, 7)) if self.coordinator.data else None
        )
        return super().available and error is None and bool(schedules)

    async def async_press(self) -> None:
        raw_value = self.coordinator.data.get("properties", {}).get((3, 7))
        schedules, error = parse_cleaning_schedules(raw_value)
        if error is not None or schedules is None or not schedules:
            raise HomeAssistantError("No cleaning schedule interval is selected")
        index = self.coordinator.selected_cleaning_schedule_slot(len(schedules))
        schedules.pop(index)
        await self.coordinator.async_set_property(3, 7, encode_cleaning_schedules(schedules))
        if schedules:
            self.coordinator.async_select_cleaning_schedule_slot(min(index, len(schedules) - 1))


class MovaAddScheduleIntervalButton(MovaBaseEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:calendar-plus"

    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
        definition: ScheduleDefinition,
    ) -> None:
        self._definition = definition
        super().__init__(
            coordinator,
            did,
            f"add_{definition.key}_interval",
            f"Add {definition.name} Interval",
        )
        self._attr_translation_key = f"add_{definition.key}_interval"

    @property
    def available(self) -> bool:
        intervals, error = parse_schedule(self.coordinator.data.get("properties", {}).get(self._definition.coordinate))
        return super().available and error is None and len(intervals or []) < self._definition.max_intervals

    async def async_press(self) -> None:
        intervals, error = parse_schedule(self.coordinator.data.get("properties", {}).get(self._definition.coordinate))
        if error is not None or intervals is None:
            raise HomeAssistantError(f"Cannot add {self._definition.name} interval: {error}")
        if len(intervals) >= self._definition.max_intervals:
            raise HomeAssistantError(
                f"Cannot add more than {self._definition.max_intervals} {self._definition.name} intervals"
            )
        intervals.append(ScheduleInterval(True, time(0, 0), time(8, 0)))
        await self.coordinator.async_set_property(*self._definition.coordinate, encode_schedule(intervals))
        self.coordinator.async_select_schedule_slot(self._definition.coordinate, len(intervals) - 1)


class MovaDeleteScheduleIntervalButton(MovaBaseEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:calendar-remove"

    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
        definition: ScheduleDefinition,
    ) -> None:
        self._definition = definition
        super().__init__(
            coordinator,
            did,
            f"delete_{definition.key}_interval",
            f"Delete {definition.name} Interval",
        )
        self._attr_translation_key = f"delete_{definition.key}_interval"

    @property
    def available(self) -> bool:
        intervals, error = parse_schedule(self.coordinator.data.get("properties", {}).get(self._definition.coordinate))
        return super().available and error is None and bool(intervals)

    async def async_press(self) -> None:
        intervals, error = parse_schedule(self.coordinator.data.get("properties", {}).get(self._definition.coordinate))
        if error is not None or intervals is None or not intervals:
            raise HomeAssistantError(f"No {self._definition.name} interval is selected")
        index = self.coordinator.selected_schedule_slot(self._definition.coordinate, len(intervals))
        intervals.pop(index)
        await self.coordinator.async_set_property(*self._definition.coordinate, encode_schedule(intervals))
        if intervals:
            self.coordinator.async_select_schedule_slot(
                self._definition.coordinate,
                min(index, len(intervals) - 1),
            )
