from homeassistant.exceptions import HomeAssistantError

from .api import MovaApiError, MovaAuthError
from .coordinator import MovaLitterboxCoordinator
from .entity import MovaBaseEntity
from .schedule import (
    ScheduleDefinition,
    ScheduleInterval,
    encode_schedule,
    parse_schedule,
)


class MovaScheduleEntity(MovaBaseEntity):
    def __init__(
        self,
        coordinator: MovaLitterboxCoordinator,
        did: str,
        definition: ScheduleDefinition,
        key: str,
        name: str,
    ) -> None:
        if definition.experimental:
            name = f"{name} (Test)"
        super().__init__(coordinator, did, key, name)
        self._schedule_definition = definition

    def _schedule_intervals(self) -> list[ScheduleInterval] | None:
        properties = self.coordinator.data.get("properties", {})
        raw_value = properties.get(self._schedule_definition.coordinate)
        intervals, error = parse_schedule(raw_value)
        if error is not None:
            return None
        return intervals

    def _selected_interval(self) -> ScheduleInterval | None:
        intervals = self._schedule_intervals()
        if not intervals:
            return None
        index = self.coordinator.selected_schedule_slot(self._schedule_definition.coordinate, len(intervals))
        return intervals[index]

    async def _write_selected_interval(self, interval: ScheduleInterval) -> None:
        properties = self.coordinator.data.get("properties", {})
        raw_value = properties.get(self._schedule_definition.coordinate)
        intervals, error = parse_schedule(raw_value)
        if error is not None or intervals is None:
            raise HomeAssistantError(f"Cannot edit {self._schedule_definition.name}: {error or 'invalid schedule'}")
        if not intervals:
            raise HomeAssistantError(
                f"{self._schedule_definition.name} has no intervals; add one with the schedule Add button"
            )

        index = self.coordinator.selected_schedule_slot(self._schedule_definition.coordinate, len(intervals))
        intervals[index] = interval
        try:
            await self.coordinator.async_set_property(
                *self._schedule_definition.coordinate,
                encode_schedule(intervals),
            )
        except MovaAuthError as err:
            raise HomeAssistantError(
                f"Authentication failed while setting {self._schedule_definition.name}: {err}"
            ) from err
        except MovaApiError as err:
            raise HomeAssistantError(f"Failed to set {self._schedule_definition.name}: {err}") from err
