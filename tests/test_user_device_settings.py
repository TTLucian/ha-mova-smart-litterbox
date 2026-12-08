import asyncio
import hashlib
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.ha_mova_smart_litterbox.api import (
    MovaApiClient,
    MovaApiError,
    MovaUnsupportedOperationError,
)
from custom_components.ha_mova_smart_litterbox.const import SIGN_SALT
from custom_components.ha_mova_smart_litterbox.coordinator import (
    MovaLitterboxCoordinator,
)
from custom_components.ha_mova_smart_litterbox.sensor import (
    MovaAutoFirmwareUpdateSensor,
    MovaNoticeSettingSensor,
    MovaWeightUnitSensor,
)


class UserDeviceSettingsTests(unittest.TestCase):
    def test_smoothing_gears_request_shape_matches_app(self) -> None:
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
            new=AsyncMock(
                return_value={
                    "code": 0,
                    "data": {
                        "catLitterSmoothGearRespList": [
                            {"smoothGear": "1", "smoothValue": 725},
                            {"smoothGear": "-3", "smoothValue": -3100},
                        ]
                    },
                }
            ),
        ) as post:
            result = asyncio.run(client.get_smoothing_gears("mova.litterbox.q2504"))

        post.assert_awaited_once_with(
            "/mova/mova-pet/mova-pet-cat-litter/catLitter/smoothGear/queryList",
            {"model": "mova.litterbox.q2504"},
            log_response_body=False,
        )
        self.assertEqual(result, {1: 725, -3: -3100})

    def test_auto_firmware_update_is_a_read_only_sensor(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"user_device_data": {"prop.s_auto_upgrade": "0"}}
        sensor = MovaAutoFirmwareUpdateSensor(coordinator, "device-id")

        self.assertEqual(sensor.native_value, "Off")
        self.assertEqual(sensor._attr_unique_id, "device-id_auto_firmware_update")

    def test_weight_unit_is_a_read_only_sensor(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"user_device_data": {"prop.s_weightUnit": "pound"}}
        sensor = MovaWeightUnitSensor(coordinator, "device-id")

        self.assertEqual(sensor.native_value, "Pounds")
        self.assertEqual(sensor._attr_unique_id, "device-id_weight_unit")
        self.assertIsNone(getattr(sensor, "_attr_entity_category", None))

    def test_user_device_data_request_shape_matches_app(self) -> None:
        client = MovaApiClient(
            MagicMock(),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        client.did = "device-id"
        response = {
            "code": 0,
            "data": {"device-id": {"prop.s_weightUnit": "kg"}},
        }

        with patch.object(client, "_post", new=AsyncMock(return_value=response)) as post:
            result = asyncio.run(client.get_device_data(["prop.s_weightUnit"]))

        post.assert_awaited_once_with(
            "/dreame-user-iot/iotuserdata/getDeviceData",
            [{"did": "device-id", "props": ["prop.s_weightUnit"]}],
        )
        self.assertEqual(result, {"prop.s_weightUnit": "kg"})

    def test_user_device_data_retries_signed_object_after_10001(self) -> None:
        client = MovaApiClient(
            MagicMock(),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        client.did = "device-id"
        post = AsyncMock(
            side_effect=[
                {"code": 10001, "msg": "unreadable"},
                {
                    "code": 0,
                    "data": {"device-id": {"prop.s_weightUnit": "kg"}},
                },
            ]
        )

        with (
            patch.object(client, "_post", new=post),
            patch.object(client, "_timestamp", return_value=123456),
        ):
            result = asyncio.run(client.get_device_data(["prop.s_weightUnit"]))

        self.assertEqual(result, {"prop.s_weightUnit": "kg"})
        fallback = post.await_args_list[1].args
        self.assertEqual(fallback[0], "/dreame-user-iot/iotuserdata/getDeviceData")
        self.assertEqual(fallback[1]["did"], "device-id")
        self.assertEqual(fallback[1]["props"], ["prop.s_weightUnit"])
        self.assertEqual(fallback[1]["timestamp"], 123456)
        self.assertIsInstance(fallback[1]["sign"], str)

        self.assertEqual(result, {"prop.s_weightUnit": "kg"})

    def test_user_device_data_signed_set_uses_app_batch_wrapper(self) -> None:
        client = MovaApiClient(
            MagicMock(),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        client.did = "device-id"
        post = AsyncMock(
            side_effect=[
                {"code": 10001},
                {"code": 0, "data": True},
            ]
        )
        with (
            patch.object(client, "_post", new=post),
            patch.object(client, "_timestamp", return_value=123456),
        ):
            asyncio.run(client.set_device_data("prop.s_auto_upgrade", "0"))

        fallback = post.await_args_list[1].args
        self.assertEqual(
            fallback[1]["data"],
            [{"did": "device-id", "props": {"prop.s_auto_upgrade": "0"}}],
        )
        self.assertEqual(fallback[1]["timestamp"], 123456)
        self.assertIsInstance(fallback[1]["sign"], str)

    def test_user_device_data_retries_json_string_bridge_payload(self) -> None:
        client = MovaApiClient(
            MagicMock(),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        client.did = "device-id"
        post = AsyncMock(
            side_effect=[
                {"code": 10001},
                {"code": 10001},
                {"code": 0, "data": True},
            ]
        )
        with (
            patch.object(client, "_post", new=post),
            patch.object(client, "_timestamp", return_value=123456),
        ):
            asyncio.run(client.set_device_data("prop.s_weightUnit", "kg"))

        fallback = post.await_args_list[2].args
        self.assertEqual(
            fallback[1]["data"],
            '[{"did":"device-id","props":{"prop.s_weightUnit":"kg"}}]',
        )

    def test_app_signing_canonicalizes_nested_json_and_raw_timestamp(self) -> None:
        client = MovaApiClient(
            MagicMock(),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        body = {
            "data": [
                {
                    "props": {"prop.s_weightUnit": "kg"},
                    "did": "device-id",
                }
            ]
        }
        with patch.object(client, "_timestamp", return_value=123456):
            signed = client._signed_body(body)

        canonical = 'data=[{"props":{"prop.s_weightUnit":"kg"},"did":"device-id"}]123456'
        expected = hashlib.md5((canonical + SIGN_SALT).encode()).hexdigest()
        self.assertEqual(signed["sign"], expected)

    def test_user_device_data_10001_is_classified_as_unsupported(self) -> None:
        client = MovaApiClient(
            MagicMock(),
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
                new=AsyncMock(return_value={"code": 10001}),
            ),
            self.assertRaises(MovaUnsupportedOperationError),
        ):
            asyncio.run(client.get_device_data(["prop.s_weightUnit"]))

    def test_notice_settings_match_app_query_and_save_payloads(self) -> None:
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
            new=AsyncMock(
                return_value={
                    "code": 0,
                    "data": {
                        "normalVisitFlag": True,
                        "abNormalVisitFlag": False,
                        "materialFlag": True,
                        "autoWeightFlag": False,
                    },
                }
            ),
        ) as post:
            result = asyncio.run(client.get_notice_settings())

        post.assert_awaited_once_with(
            "/mova/mova-pet/mova-pet-cat-litter/noticeSwitch/query",
            {},
            log_response_body=False,
        )
        self.assertTrue(result["materialFlag"])

        with patch.object(
            client,
            "_post",
            new=AsyncMock(return_value={"code": 0}),
        ) as post:
            asyncio.run(client.set_notice_settings({"autoWeightFlag": True}))

        post.assert_awaited_once_with(
            "/mova/mova-pet/mova-pet-cat-litter/noticeSwitch/save",
            {"autoWeightFlag": True},
            log_response_body=False,
        )

    def test_notice_save_retries_signed_payload_after_http_500(self) -> None:
        client = MovaApiClient(
            MagicMock(),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        post = AsyncMock(
            side_effect=[
                MovaApiError("API request failed with status 500"),
                {"code": 0},
            ]
        )
        with (
            patch.object(client, "_post", new=post),
            patch.object(client, "_timestamp", return_value=123456),
        ):
            asyncio.run(client.set_notice_settings({"autoWeightFlag": True}))

        fallback = post.await_args_list[1].args
        self.assertEqual(fallback[1]["autoWeightFlag"], True)
        self.assertEqual(fallback[1]["timestamp"], 123456)
        self.assertIsInstance(fallback[1]["sign"], str)

    def test_notice_save_marks_repeated_http_500_as_unsupported(self) -> None:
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
                new=AsyncMock(side_effect=MovaApiError("API request failed with status 500")),
            ),
            self.assertRaises(MovaUnsupportedOperationError),
        ):
            asyncio.run(client.set_notice_settings({"autoWeightFlag": True}))

    def test_notification_sensors_are_disabled_by_default(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {
            "notice_settings": {
                "normalVisitFlag": True,
                "abNormalVisitFlag": True,
                "materialFlag": True,
                "autoWeightFlag": False,
            }
        }
        for setting in (
            "normalVisitFlag",
            "abNormalVisitFlag",
            "materialFlag",
            "autoWeightFlag",
        ):
            with self.subTest(setting=setting):
                sensor = MovaNoticeSettingSensor(coordinator, "device-id", setting, setting)
                self.assertFalse(sensor._attr_entity_registry_enabled_default)

    def test_common_notice_write_preserves_other_app_flags(self) -> None:
        coordinator = object.__new__(MovaLitterboxCoordinator)
        coordinator.data = {
            "notice_settings": {
                "normalVisitFlag": True,
                "abNormalVisitFlag": False,
                "materialFlag": False,
                "autoWeightFlag": True,
            }
        }
        coordinator.client = MagicMock()
        coordinator.client.set_notice_settings = AsyncMock(return_value={"code": 0})

        with patch.object(coordinator, "async_update_listeners"):
            asyncio.run(coordinator.async_set_notice_setting("materialFlag", True))

        coordinator.client.set_notice_settings.assert_awaited_once_with(
            {
                "normalVisitFlag": True,
                "abNormalVisitFlag": False,
                "materialFlag": True,
            }
        )
        self.assertTrue(coordinator.data["notice_settings"]["autoWeightFlag"])


if __name__ == "__main__":
    unittest.main()
