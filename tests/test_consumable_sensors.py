import unittest
from unittest.mock import MagicMock

from custom_components.ha_mova_smart_litterbox.sensor import (
    MovaConsumableSensor,
    MovaDeodorizingLiquidSensor,
)


class ConsumableSensorTests(unittest.TestCase):
    def test_deodorizing_liquid_zero_is_sufficient(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"consumables": [{"materialType": 1, "remainDays": 0}]}
        sensor = MovaDeodorizingLiquidSensor(coordinator, "device-id")

        self.assertEqual(sensor.native_value, "Sufficient")
        self.assertEqual(sensor.extra_state_attributes, {"remaining_days": 0})
        self.assertEqual(sensor._attr_unique_id, "device-id_deodorizing_liquid")

    def test_air_filter_uses_readable_name_and_canonical_id(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {
            "consumables": [
                {"id": "legacy-filter", "materialType": 2, "remainDays": 12},
                {"id": "filter-record", "materialType": 3, "remainDays": 164},
            ]
        }
        sensor = MovaConsumableSensor(coordinator, "device-id", 2)

        self.assertEqual(sensor.native_value, 164)
        self.assertEqual(sensor._attr_name, "Air Purification Filter Remaining Days")
        self.assertEqual(sensor._attr_unique_id, "device-id_air_purification_filter")


if __name__ == "__main__":
    unittest.main()
