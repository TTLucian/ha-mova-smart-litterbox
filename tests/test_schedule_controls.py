import asyncio
import unittest
from datetime import time
from unittest.mock import AsyncMock, MagicMock

from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

from custom_components.ha_mova_smart_litterbox.button import (
    MovaAddScheduleIntervalButton,
    MovaDeleteScheduleIntervalButton,
)
from custom_components.ha_mova_smart_litterbox.schedule import SCHEDULE_DEFINITIONS
from custom_components.ha_mova_smart_litterbox.select import MovaScheduleSlotSelect
from custom_components.ha_mova_smart_litterbox.switch import MovaScheduleEnabledSwitch
from custom_components.ha_mova_smart_litterbox.time import MovaScheduleTimeEntity


class ScheduleControlTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coordinator = MagicMock()
        self.coordinator.data = {"properties": {(3, 6): "FF0600080C7F173B0901"}}
        self.coordinator.selected_schedule_slot.return_value = 1
        self.coordinator.async_set_property = AsyncMock()
        self.did = "device-id"
        self.dnd_schedule = SCHEDULE_DEFINITIONS[0]

    def test_schedule_slot_select_lists_and_selects_existing_intervals(self) -> None:
        select = MovaScheduleSlotSelect(self.coordinator, self.did, self.dnd_schedule)

        self.assertEqual(select.options, ["Interval 1", "Interval 2"])
        self.assertEqual(select.current_option, "Interval 2")
        self.assertEqual(select._attr_name, "DND Schedule Interval")

        asyncio.run(select.async_select_option("Interval 1"))

        self.coordinator.async_select_schedule_slot.assert_called_once_with((3, 6), 0)
        self.coordinator.async_set_property.assert_not_awaited()

    def test_start_time_write_preserves_other_interval_and_fields(self) -> None:
        entity = MovaScheduleTimeEntity(self.coordinator, self.did, self.dnd_schedule, "start")

        self.assertEqual(entity.native_value, time(23, 59))
        asyncio.run(entity.async_set_value(time(10, 30)))

        self.coordinator.async_set_property.assert_awaited_once_with(3, 6, "FF0600080C7F0A1E0901")

    def test_enabled_switch_updates_only_selected_interval_flag(self) -> None:
        entity = MovaScheduleEnabledSwitch(self.coordinator, self.did, self.dnd_schedule)

        self.assertFalse(entity.is_on)
        asyncio.run(entity.async_turn_on())

        self.coordinator.async_set_property.assert_awaited_once_with(3, 6, "FF0600080CFF173B0901")

    def test_no_intervals_requires_raw_editor_to_create_a_slot(self) -> None:
        self.coordinator.data["properties"][(3, 6)] = ""
        entity = MovaScheduleTimeEntity(self.coordinator, self.did, self.dnd_schedule, "start")

        self.assertIsNone(entity.native_value)
        with self.assertRaisesRegex(HomeAssistantError, "No interval"):
            asyncio.run(entity.async_set_value(time(14, 0)))

        self.coordinator.async_set_property.assert_not_awaited()

    def test_fresh_air_schedule_controls_use_app_name(self) -> None:
        definition = SCHEDULE_DEFINITIONS[1]
        self.coordinator.data["properties"][(3, 20)] = "FF0E031626"
        self.coordinator.selected_schedule_slot.return_value = 0
        entity = MovaScheduleTimeEntity(self.coordinator, self.did, definition, "end")

        self.assertEqual(entity._attr_name, "DND Fresh Air Schedule End Time")
        asyncio.run(entity.async_set_value(time(22, 39)))

        self.coordinator.async_set_property.assert_awaited_once_with(3, 20, "FF0E031627")

    def test_dnd_add_interval_selects_new_slot(self) -> None:
        definition = SCHEDULE_DEFINITIONS[0]
        button = MovaAddScheduleIntervalButton(self.coordinator, self.did, definition)
        self.assertEqual(button._attr_entity_category, EntityCategory.CONFIG)

        asyncio.run(button.async_press())

        self.coordinator.async_set_property.assert_awaited_once_with(3, 6, "FF0600080C7F173B0901FF00000800")
        self.coordinator.async_select_schedule_slot.assert_called_once_with((3, 6), 2)

    def test_fresh_air_dnd_supports_max_three_intervals(self) -> None:
        definition = SCHEDULE_DEFINITIONS[1]
        self.coordinator.data["properties"][(3, 20)] = "FF00000800" * 3
        add_button = MovaAddScheduleIntervalButton(self.coordinator, self.did, definition)

        self.assertFalse(add_button.available)
        with self.assertRaisesRegex(HomeAssistantError, "more than 3"):
            asyncio.run(add_button.async_press())

    def test_delete_fresh_air_dnd_interval_preserves_others(self) -> None:
        definition = SCHEDULE_DEFINITIONS[1]
        self.coordinator.data["properties"][(3, 20)] = "FF00000800FF0A000C00"
        self.coordinator.selected_schedule_slot.return_value = 0
        button = MovaDeleteScheduleIntervalButton(self.coordinator, self.did, definition)

        asyncio.run(button.async_press())

        self.coordinator.async_set_property.assert_awaited_once_with(3, 20, "FF0A000C00")
        self.coordinator.async_select_schedule_slot.assert_called_once_with((3, 20), 0)


if __name__ == "__main__":
    unittest.main()
