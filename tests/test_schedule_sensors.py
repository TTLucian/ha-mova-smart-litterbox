import unittest
from unittest.mock import MagicMock

from custom_components.ha_mova_smart_litterbox.sensor import (
    MovaDndFreshAirScheduleSensor,
    MovaDndScheduleSensor,
    MovaTimestampSensor,
)


class ScheduleSensorTests(unittest.TestCase):
    def test_fresh_air_schedule_formats_and_preserves_raw_value(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 20): "FF0E031626"}}
        sensor = MovaDndFreshAirScheduleSensor(coordinator, "device-id")

        self.assertEqual(sensor.native_value, "Enabled 14:03-22:38")
        self.assertEqual(sensor.extra_state_attributes, {"raw_value": "FF0E031626"})
        self.assertEqual(sensor._attr_name, "DND Fresh Air Schedule Info")
        self.assertEqual(sensor._attr_unique_id, "device-id_dnd_fresh_air_schedule_info")

    def test_dnd_schedule_formats_multiple_enabled_and_disabled_slots(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 6): "FF173B09017F00000800"}}
        sensor = MovaDndScheduleSensor(coordinator, "device-id")

        self.assertEqual(
            sensor.native_value,
            "Enabled 23:59-09:01; Disabled 00:00-08:00",
        )

    def test_malformed_schedule_is_explicit_and_keeps_raw_value(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 6): "FF0E00"}}
        sensor = MovaDndScheduleSensor(coordinator, "device-id")

        self.assertEqual(sensor.native_value, "Invalid schedule")
        self.assertEqual(
            sensor.extra_state_attributes,
            {
                "raw_value": "FF0E00",
                "schedule_parse_error": ("Schedule hex must contain complete five-byte intervals"),
            },
        )

    def test_device_timestamp_is_human_readable_and_keeps_raw_value(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(2, 5): 1796222463}}
        sensor = MovaTimestampSensor(coordinator, "device-id")

        self.assertEqual(sensor.native_value, "14:41")
        self.assertEqual(
            sensor.extra_state_attributes,
            {
                "raw_timestamp": 1796222463,
                "utc_timestamp": "2026-12-02T14:41:03+00:00",
            },
        )


if __name__ == "__main__":
    unittest.main()
