from homeassistant.exceptions import HomeAssistantError

from .api import MovaApiError, MovaAuthError
from .cleaning_schedule import (
    CleaningSchedule,
    encode_cleaning_schedules,
    parse_cleaning_schedules,
)
from .entity import MovaBaseEntity


class MovaCleaningScheduleEntity(MovaBaseEntity):
    @property
    def available(self) -> bool:
        raw_value = self.coordinator.data.get("properties", {}).get((3, 7))
        _, error = parse_cleaning_schedules(raw_value)
        return super().available and error is None

    def _schedules(self) -> list[CleaningSchedule]:
        raw_value = self.coordinator.data.get("properties", {}).get((3, 7))
        schedules, error = parse_cleaning_schedules(raw_value)
        if error is not None or schedules is None:
            raise HomeAssistantError(f"Cannot edit cleaning schedule: {error}")
        return schedules

    def _selected_schedule(self) -> CleaningSchedule | None:
        raw_value = self.coordinator.data.get("properties", {}).get((3, 7))
        schedules, error = parse_cleaning_schedules(raw_value)
        if error is not None or schedules is None:
            return None
        if not schedules:
            return None
        index = self.coordinator.selected_cleaning_schedule_slot(len(schedules))
        return schedules[index]

    async def _write_selected_schedule(self, schedule: CleaningSchedule) -> None:
        schedules = self._schedules()
        if not schedules:
            raise HomeAssistantError("No cleaning schedule intervals exist; add one first")
        index = self.coordinator.selected_cleaning_schedule_slot(len(schedules))
        schedules[index] = schedule
        try:
            await self.coordinator.async_set_property(3, 7, encode_cleaning_schedules(schedules))
        except MovaAuthError as err:
            raise HomeAssistantError(f"Authentication failed while setting cleaning schedule: {err}") from err
        except MovaApiError as err:
            raise HomeAssistantError(f"Failed to set cleaning schedule: {err}") from err
