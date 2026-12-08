import unittest
from unittest.mock import MagicMock

from custom_components.ha_mova_smart_litterbox.sensor import (
    MovaDeviceStatusSensor,
    MovaErrorCodeSensor,
)


class DeviceStatusSensorTests(unittest.TestCase):
    def test_observed_device_statuses_have_human_readable_values(self) -> None:
        expected = {
            0: "idle",
            1: "cleaning",
            2: "cleaning pause",
            3: "emptying",
            4: "emptying pause",
            5: "leveling",
            6: "leveling pause",
            7: "cleaning cancel",
            8: "emptying cancel",
            9: "leveling cancel",
            10: "error",
            11: "error",
            12: "error",
            13: "error",
            14: "error",
            15: "error",
            16: "error",
            17: "ventilating",
            18: "safety escape mode",
        }

        for value, label in expected.items():
            with self.subTest(value=value):
                coordinator = MagicMock()
                coordinator.data = {"properties": {(2, 1): value}}
                sensor = MovaDeviceStatusSensor(coordinator, "device-id")

                self.assertEqual(sensor.native_value, label)

    def test_unmapped_status_is_left_as_its_raw_value(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(2, 1): 19}}
        sensor = MovaDeviceStatusSensor(coordinator, "device-id")

        self.assertEqual(sensor.native_value, "19")

    def test_warning_mask_code_is_human_readable(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(2, 2): 4}}
        sensor = MovaErrorCodeSensor(coordinator, "device-id")

        self.assertEqual(sensor.native_value, "Weighing protection in progress")
        self.assertEqual(sensor.extra_state_attributes["active_codes"], [4])


if __name__ == "__main__":
    unittest.main()
