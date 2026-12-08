from dataclasses import replace
from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .cleaning_schedule_entity import MovaCleaningScheduleEntity
from .const import CONF_DID
from .coordinator import MovaLitterboxCoordinator
from .schedule import SCHEDULE_DEFINITIONS, ScheduleDefinition
from .schedule_entity import MovaScheduleEntity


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
            MovaScheduleTimeEntity(coordinator, did, definition, field)
            for definition in SCHEDULE_DEFINITIONS
            for field in ("start", "end")
        ]
        + [MovaCleaningScheduleTimeEntity(coordinator, did)]
    )


class MovaScheduleTimeEntity(MovaScheduleEntity, TimeEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:clock-time-four-outline"

    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
        definition: ScheduleDefinition,
        field: str,
    ) -> None:
        label = "Start Time" if field == "start" else "End Time"
        super().__init__(
            coordinator,
            did,
            definition,
            f"{definition.key}_{field}_time",
            f"{definition.name} {label}",
        )
        self._attr_translation_key = f"{definition.key}_{field}_time"
        self._field = field

    @property
    def native_value(self) -> time | None:
        interval = self._selected_interval()
        if interval is None:
            return None
        return interval.start if self._field == "start" else interval.end

    async def async_set_value(self, value: time) -> None:
        if value.second or value.microsecond:
            raise HomeAssistantError("Schedule times must use whole minutes")
        interval = self._selected_interval()
        if interval is None:
            raise HomeAssistantError(f"No interval is available for {self._schedule_definition.name}")
        updated_interval = replace(interval, start=value) if self._field == "start" else replace(interval, end=value)
        await self._write_selected_interval(updated_interval)


class MovaCleaningScheduleTimeEntity(MovaCleaningScheduleEntity, TimeEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:clock-time-four-outline"

    def __init__(self, coordinator: MovaLitterboxCoordinator, did: str) -> None:
        super().__init__(
            coordinator,
            did,
            "cleaning_schedule_time",
            "Cleaning Schedule Time",
        )
        self._attr_translation_key = "cleaning_schedule_time"

    @property
    def native_value(self) -> time | None:
        schedule = self._selected_schedule()
        return schedule.at if schedule is not None else None

    async def async_set_value(self, value: time) -> None:
        if value.second or value.microsecond:
            raise HomeAssistantError("Cleaning schedule times must use whole minutes")
        schedule = self._selected_schedule()
        if schedule is None:
            raise HomeAssistantError("Add a cleaning schedule interval first")
        await self._write_selected_schedule(replace(schedule, at=value))
