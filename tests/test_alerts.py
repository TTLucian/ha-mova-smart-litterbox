import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.ha_mova_smart_litterbox.alerts import (
    decode_bitmask,
    describe_alert_value,
)
from custom_components.ha_mova_smart_litterbox.api import MovaApiClient, MovaApiError
from custom_components.ha_mova_smart_litterbox.binary_sensor import (
    MovaActiveFaultSensor,
    MovaActiveWarningSensor,
)
from custom_components.ha_mova_smart_litterbox.button import MovaAirFilterReplacedButton
from custom_components.ha_mova_smart_litterbox.const import (
    READABLE_PROPERTIES,
    WARNING_CODE_MAP,
)
from custom_components.ha_mova_smart_litterbox.coordinator import (
    MovaLitterboxCoordinator,
)


class AlertTests(unittest.TestCase):
    def test_missing_status_properties_are_polled_and_named(self) -> None:
        self.assertTrue({(2, 3), (2, 4), (2, 7), (2, 8)}.issubset(READABLE_PROPERTIES))

    def test_warning_mask_decodes_multiple_known_bits(self) -> None:
        self.assertEqual(
            decode_bitmask(256 | 512 | 4096, WARNING_CODE_MAP),
            [
                {
                    "code": 256,
                    "name": "Air purification filter needs replacement",
                },
                {"code": 512, "name": "Deodorizing liquid low"},
                {
                    "code": 4096,
                    "name": "IR anti-pinch protection triggered",
                },
            ],
        )

    def test_fault_mask_and_action_complete_are_readable(self) -> None:
        self.assertEqual(
            describe_alert_value((2, 6), 1 | 16),
            "Motor error; Weighing error",
        )
        self.assertEqual(
            describe_alert_value((2, 9), 4),
            "clean complete",
        )

    def test_active_problem_sensors_use_masks(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(2, 2): 1024, (2, 6): 1, (2, 11): 0}}

        warning = MovaActiveWarningSensor(coordinator, "device-id")
        fault = MovaActiveFaultSensor(coordinator, "device-id")

        self.assertTrue(warning.is_on)
        self.assertTrue(fault.is_on)
        self.assertEqual(
            warning.extra_state_attributes,
            {"alerts": ["IR detector blocked"], "codes": [1024]},
        )
        self.assertEqual(
            fault.extra_state_attributes,
            {"faults": ["Motor error"], "codes": [1]},
        )

    def test_filter_replacement_uses_type_three_record_id(self) -> None:
        coordinator = object.__new__(MovaLitterboxCoordinator)
        coordinator.data = {
            "consumables": [
                {"id": 16, "materialType": 2, "remainDays": 10},
                {"id": 17, "materialType": 3, "remainDays": 0},
                {"id": 18, "materialType": 1, "remainDays": 0},
            ]
        }
        coordinator.client = MagicMock()
        coordinator.client.replace_consumable = AsyncMock(return_value=180)

        with patch.object(coordinator, "async_update_listeners") as listeners:
            asyncio.run(coordinator.async_replace_air_filter())

        coordinator.client.replace_consumable.assert_awaited_once_with(17)
        listeners.assert_called_once_with()
        self.assertEqual(coordinator.data["consumables"][0]["remainDays"], 10)
        self.assertEqual(coordinator.data["consumables"][1]["remainDays"], 180)

    def test_filter_button_requires_a_real_material_id(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"consumables": [{"materialType": 3, "remainDays": 0}]}
        button = MovaAirFilterReplacedButton(coordinator, "device-id")

        self.assertFalse(button.available)

    def test_replace_consumable_sends_exact_app_payload(self) -> None:
        client = MovaApiClient(
            MagicMock(),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        with patch.object(
            client,
            "_post",
            new=AsyncMock(return_value={"code": 0, "data": 180}),
        ) as post:
            result = asyncio.run(client.replace_consumable(42))

        post.assert_awaited_once_with(
            "/mova/mova-pet/mova-pet-cat-litter/consumeMaterial/save",
            {"id": 42},
        )
        self.assertEqual(result, 180)

    def test_replace_consumable_rejects_failed_response(self) -> None:
        client = MovaApiClient(
            MagicMock(),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        with (
            patch.object(
                client,
                "_post",
                new=AsyncMock(return_value={"code": 500, "msg": "failed"}),
            ),
            self.assertRaisesRegex(MovaApiError, "response code 500"),
        ):
            asyncio.run(client.replace_consumable(42))


if __name__ == "__main__":
    unittest.main()
