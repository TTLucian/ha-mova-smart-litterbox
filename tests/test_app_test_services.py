import asyncio
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import probatio
import yaml  # type: ignore[import-untyped]

from custom_components.ha_mova_smart_litterbox.api import MovaApiClient
from custom_components.ha_mova_smart_litterbox.const import (
    COUNTRY_CHOICES,
    COUNTRY_REGION_MAP,
)
from custom_components.ha_mova_smart_litterbox.coordinator import (
    MovaLitterboxCoordinator,
)
from custom_components.ha_mova_smart_litterbox.services import CONFIRM_SCHEMA


class AppTestServiceTests(unittest.TestCase):
    def test_country_choices_cover_mova_app_country_mapping(self) -> None:
        self.assertEqual(len(COUNTRY_CHOICES), 248)
        self.assertEqual(COUNTRY_REGION_MAP["PL"], "eu")
        self.assertEqual(COUNTRY_REGION_MAP["US"], "us")
        self.assertEqual(COUNTRY_REGION_MAP["CN"], "cn")
        self.assertEqual(COUNTRY_REGION_MAP["AU"], "sg")
        self.assertEqual(COUNTRY_REGION_MAP["RU"], "ru")
        self.assertEqual(COUNTRY_REGION_MAP["KR"], "kr")

    def test_services_yaml_exposes_guarded_services_in_ui(self) -> None:
        service_file = Path(__file__).parents[1] / "custom_components" / "ha_mova_smart_litterbox" / "services.yaml"
        services = yaml.safe_load(service_file.read_text())

        self.assertIn("factory_reset", services)
        self.assertIn("calibrate_scale", services)
        self.assertIn("sync_timezone", services)
        self.assertNotIn("send_miot_action", services)
        self.assertNotIn("send_app_test_request", services)
        self.assertIn(
            "boolean",
            services["factory_reset"]["fields"]["confirm"]["selector"],
        )

    def test_factory_reset_requires_true_confirmation(self) -> None:
        with self.assertRaises(probatio.Invalid):
            CONFIRM_SCHEMA(
                {
                    "entity_id": "sensor.litter_box_device_status",
                    "confirm": False,
                }
            )
        value = CONFIRM_SCHEMA(
            {
                "entity_id": "sensor.litter_box_device_status",
                "confirm": True,
            }
        )
        self.assertTrue(value["confirm"])

    def test_factory_reset_uses_reported_action_and_argument(self) -> None:
        coordinator = object.__new__(MovaLitterboxCoordinator)
        action = AsyncMock()
        with patch.object(coordinator, "async_run_miot_action", new=action):
            asyncio.run(coordinator.async_factory_reset())

        action.assert_awaited_once_with(5, 2, [{"piid": 2, "value": 0}])

    def test_scale_calibration_uses_reported_action_and_argument(self) -> None:
        coordinator = object.__new__(MovaLitterboxCoordinator)
        action = AsyncMock()
        with patch.object(coordinator, "async_run_miot_action", new=action):
            asyncio.run(coordinator.async_calibrate_scale())

        action.assert_awaited_once_with(5, 1, [{"piid": 1, "value": 0}])

    def test_timezone_sync_uses_cloud_method_and_metadata_save(self) -> None:
        client = MovaApiClient(
            MagicMock(),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        cloud_result = {"code": 0, "data": {"result": {"code": 0}}}
        with (
            patch.object(
                client,
                "send_cloud_method",
                new=AsyncMock(return_value=cloud_result),
            ) as cloud,
            patch.object(
                client,
                "_post",
                new=AsyncMock(return_value={"code": 0, "data": True}),
            ) as post,
        ):
            result = asyncio.run(
                client.sync_device_timezone(
                    "Europe/Bucharest",
                    "mova.litterbox.q2504",
                    "serial",
                )
            )

        self.assertIs(result, cloud_result)
        cloud.assert_awaited_once_with("miIO.config_tz", {"tz": "Europe/Bucharest"})
        post.assert_awaited_once_with(
            "/mova/mova-pet/mova-pet-cat-litter/deviceInfo/save",
            {
                "model": "mova.litterbox.q2504",
                "sn": "serial",
                "timeZone": "Europe/Bucharest",
            },
            log_response_body=False,
        )


if __name__ == "__main__":
    unittest.main()
