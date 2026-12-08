import asyncio
import unittest
from datetime import UTC, datetime
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp

from custom_components.ha_mova_smart_litterbox.api import (
    MovaApiClient,
    MovaDeviceOfflineError,
)
from custom_components.ha_mova_smart_litterbox.binary_sensor import (
    MovaDeviceReachabilitySensor,
    MovaMqttConnectionSensor,
)
from custom_components.ha_mova_smart_litterbox.coordinator import (
    MovaLitterboxCoordinator,
)


class ConnectivitySensorTests(unittest.TestCase):
    def test_mqtt_sensor_reports_listener_connection_and_last_message(self) -> None:
        coordinator = MagicMock()
        coordinator.last_update_success = False
        coordinator.mqtt_connected = True
        coordinator.mqtt_last_message = datetime(2026, 12, 2, tzinfo=UTC)
        sensor = MovaMqttConnectionSensor(cast(MovaLitterboxCoordinator, coordinator), "device-id")

        self.assertTrue(sensor.available)
        self.assertTrue(sensor.is_on)
        self.assertEqual(
            sensor.extra_state_attributes["last_message_received"],
            "2026-12-02T00:00:00+00:00",
        )

    def test_device_reachability_sensor_can_report_unknown_or_offline(self) -> None:
        coordinator = MagicMock()
        coordinator.last_update_success = False
        coordinator.device_reachable = False
        coordinator.device_reachability_checked_at = datetime(2026, 12, 2, tzinfo=UTC)
        sensor = MovaDeviceReachabilitySensor(cast(MovaLitterboxCoordinator, coordinator), "device-id")

        self.assertTrue(sensor.available)
        self.assertFalse(sensor.is_on)
        self.assertEqual(
            sensor.extra_state_attributes["last_checked"],
            "2026-12-02T00:00:00+00:00",
        )

        coordinator.device_reachable = None
        self.assertIsNone(sensor.is_on)

    def test_device_probe_classifies_property_result_codes(self) -> None:
        self.assertIsNone(MovaLitterboxCoordinator._property_results_indicate_reachability([]))
        self.assertFalse(
            MovaLitterboxCoordinator._property_results_indicate_reachability([{"code": -4003}, {"code": -4003}])
        )
        self.assertTrue(
            MovaLitterboxCoordinator._property_results_indicate_reachability([{"code": 0}, {"code": -4003}])
        )

    def test_property_probe_maps_timeout_to_device_offline(self) -> None:
        client = MovaApiClient(
            cast(aiohttp.ClientSession, MagicMock()),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        client.did = "device-id"

        with (
            patch.object(
                client,
                "_post",
                new=AsyncMock(return_value={"code": 80001, "success": False, "data": None}),
            ),
            self.assertRaises(MovaDeviceOfflineError),
        ):
            asyncio.run(client.get_properties([(2, 1)]))

    def test_property_probe_maps_device_offline_result_to_device_offline(self) -> None:
        client = MovaApiClient(
            cast(aiohttp.ClientSession, MagicMock()),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        client.did = "device-id"
        response = {
            "code": 0,
            "data": {"result": [{"siid": 2, "piid": 1, "code": -4003}]},
        }

        with (
            patch.object(client, "_post", new=AsyncMock(return_value=response)),
            self.assertRaises(MovaDeviceOfflineError),
        ):
            asyncio.run(client.get_properties([(2, 1)]))

    def test_property_probe_batches_and_merges_all_results(self) -> None:
        client = MovaApiClient(
            cast(aiohttp.ClientSession, MagicMock()),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        client.did = "device-id"
        params = [(3, piid) for piid in range(1, 23)]

        async def response(_endpoint: str, body):
            requested = body["data"]["params"]
            return {
                "code": 0,
                "data": {"result": [{**item, "code": 0, "value": item["piid"]} for item in requested]},
            }

        post = AsyncMock(side_effect=response)
        with patch.object(client, "_post", new=post):
            result = asyncio.run(client.get_properties(params))

        self.assertEqual(post.await_count, 2)
        self.assertEqual(len(result), 22)
        self.assertEqual(result[(3, 22)], 22)
        self.assertEqual(
            len(client.last_property_results),
            22,
        )


if __name__ == "__main__":
    unittest.main()
