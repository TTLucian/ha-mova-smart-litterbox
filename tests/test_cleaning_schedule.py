import asyncio
import unittest
from datetime import time
from unittest.mock import AsyncMock, MagicMock

from homeassistant.exceptions import HomeAssistantError

from custom_components.ha_mova_smart_litterbox.button import (
    MAX_CLEANING_SCHEDULES,
    MovaAddCleaningScheduleButton,
    MovaDeleteCleaningScheduleButton,
)
from custom_components.ha_mova_smart_litterbox.cleaning_schedule import (
    encode_cleaning_schedules,
    format_cleaning_schedule,
    parse_cleaning_schedules,
)
from custom_components.ha_mova_smart_litterbox.sensor import (
    MovaCleaningScheduleInfoSensor,
)
from custom_components.ha_mova_smart_litterbox.switch import (
    MovaCleaningScheduleDaySwitch,
)
from custom_components.ha_mova_smart_litterbox.time import (
    MovaCleaningScheduleTimeEntity,
)


class CleaningScheduleTests(unittest.TestCase):
    def test_invalid_schedule_keeps_controls_readable_and_unknown(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 7): None}}
        coordinator.async_set_property = AsyncMock()

        day_switch = MovaCleaningScheduleDaySwitch(coordinator, "device-id", 6)
        time_entity = MovaCleaningScheduleTimeEntity(coordinator, "device-id")

        self.assertFalse(day_switch.available)
        self.assertIsNone(day_switch.is_on)
        self.assertFalse(time_entity.available)
        self.assertIsNone(time_entity.native_value)

    def test_verified_schedule_values_decode_and_reencode(self) -> None:
        schedules, error = parse_cleaning_schedules("FF0307C51739")

        self.assertIsNone(error)
        self.assertIsNotNone(schedules)
        assert schedules is not None
        self.assertEqual(
            [format_cleaning_schedule(item) for item in schedules],
            [
                "Every day at 03:07 (enabled)",
                "Mon/Wed/Sun at 23:57 (enabled)",
            ],
        )
        self.assertEqual(encode_cleaning_schedules(schedules), "FF0307C51739")

    def test_info_sensor_exposes_readable_and_structured_data(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 7): "FF0307C51739"}}
        sensor = MovaCleaningScheduleInfoSensor(coordinator, "device-id")

        self.assertEqual(
            sensor.native_value,
            "Every day at 03:07 (enabled); Mon/Wed/Sun at 23:57 (enabled)",
        )
        self.assertEqual(sensor.extra_state_attributes["raw_value"], "FF0307C51739")
        self.assertEqual(len(sensor.extra_state_attributes["schedules"]), 2)

    def test_time_and_day_controls_preserve_other_schedules(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 7): "FF0307C51739"}}
        coordinator.selected_cleaning_schedule_slot.return_value = 0
        coordinator.async_set_property = AsyncMock()
        time_entity = MovaCleaningScheduleTimeEntity(coordinator, "device-id")

        asyncio.run(time_entity.async_set_value(time(4, 8)))
        coordinator.async_set_property.assert_awaited_once_with(3, 7, "FF0408C51739")

        coordinator.async_set_property.reset_mock()
        day_switch = MovaCleaningScheduleDaySwitch(coordinator, "device-id", 6)
        asyncio.run(day_switch.async_turn_off())
        coordinator.async_set_property.assert_awaited_once_with(3, 7, "BF0307C51739")

    def test_add_and_delete_schedule_preserve_entries(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 7): "FF0307"}}
        coordinator.async_set_property = AsyncMock()
        add_button = MovaAddCleaningScheduleButton(coordinator, "device-id")

        asyncio.run(add_button.async_press())
        coordinator.async_set_property.assert_awaited_once_with(3, 7, "FF0307FF0900")

        coordinator.data["properties"][(3, 7)] = "FF0307FF0900"
        coordinator.async_set_property.reset_mock()
        coordinator.selected_cleaning_schedule_slot.return_value = 1
        delete_button = MovaDeleteCleaningScheduleButton(coordinator, "device-id")
        asyncio.run(delete_button.async_press())
        coordinator.async_set_property.assert_awaited_once_with(3, 7, "FF0307")

    def test_schedule_count_is_limited_to_ten(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 7): "FF0307" * MAX_CLEANING_SCHEDULES}}
        coordinator.async_set_property = AsyncMock()
        add_button = MovaAddCleaningScheduleButton(coordinator, "device-id")

        self.assertFalse(add_button.available)
        with self.assertRaisesRegex(HomeAssistantError, "more than 10"):
            asyncio.run(add_button.async_press())
        coordinator.async_set_property.assert_not_awaited()

    def test_last_schedule_can_be_deleted(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 7): "FF0307"}}
        coordinator.async_set_property = AsyncMock()
        coordinator.selected_cleaning_schedule_slot.return_value = 0
        delete_button = MovaDeleteCleaningScheduleButton(coordinator, "device-id")

        asyncio.run(delete_button.async_press())

        coordinator.async_set_property.assert_awaited_once_with(3, 7, "")
        coordinator.async_select_cleaning_schedule_slot.assert_not_called()


if __name__ == "__main__":
    unittest.main()
