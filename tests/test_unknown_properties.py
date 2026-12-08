import asyncio
import unittest
from typing import cast
from unittest.mock import AsyncMock, MagicMock, call, patch

import aiohttp
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

from custom_components.ha_mova_smart_litterbox.api import (
    MovaApiClient,
    MovaApiError,
    _redact_log_data,
)
from custom_components.ha_mova_smart_litterbox.const import UNKNOWN_PROPERTY_COORDINATES
from custom_components.ha_mova_smart_litterbox.schedule import SCHEDULE_DEFINITIONS
from custom_components.ha_mova_smart_litterbox.select import (
    MovaAirPurificationModeSelect,
    MovaLevelingAngleSelect,
    MovaLitterTypeSelect,
)
from custom_components.ha_mova_smart_litterbox.sensor import MovaUnknownPropertySensor
from custom_components.ha_mova_smart_litterbox.switch import MovaSettingSwitch
from custom_components.ha_mova_smart_litterbox.text import (
    MovaScheduleRawText,
    MovaUnknownPropertyText,
)


class UnknownPropertyTests(unittest.TestCase):
    def test_schedule_values_are_redacted_from_api_debug_payloads(self) -> None:
        self.assertEqual(
            _redact_log_data({"siid": 3, "piid": 20, "value": "FF0E031626"})["value"],
            "<redacted>",
        )

    def test_unknown_property_sensor_exposes_raw_value(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(2, 9): 2}}
        sensor = MovaUnknownPropertySensor(coordinator, "device-id", 2, 9)

        self.assertEqual(sensor.native_value, "level complete")
        self.assertEqual(sensor._attr_name, "Action Complete")

    def test_additional_warning_mask_exposes_raw_value(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(2, 11): 0}}
        sensor = MovaUnknownPropertySensor(coordinator, "device-id", 2, 11)

        self.assertEqual(sensor.native_value, "none")
        self.assertEqual(
            sensor.extra_state_attributes,
            {"raw_value": 0, "active_codes": [], "active_alerts": []},
        )
        self.assertEqual(sensor._attr_name, "Additional Warning Mask")
        self.assertEqual(sensor._attr_unique_id, "device-id_additional_warning_mask")

    def test_litter_type_select_writes_clay_or_tofu_value(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 12): 0}}
        coordinator.async_set_property = AsyncMock()
        select = MovaLitterTypeSelect(coordinator, "device-id")

        self.assertEqual(select._attr_entity_category, EntityCategory.CONFIG)
        self.assertEqual(select.current_option, "Clay litter")
        self.assertEqual(select.options, ["Clay litter", "Tofu litter"])
        asyncio.run(select.async_select_option("Tofu litter"))

        coordinator.async_set_property.assert_awaited_once_with(3, 12, 1)
        self.assertEqual(select._attr_name, "Litter Type")
        self.assertEqual(select._attr_unique_id, "device-id_litter_type")

    def test_dnd_fresh_air_is_a_test_switch_not_an_unknown_sensor(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 19): 0}}
        coordinator.async_set_property = AsyncMock()
        switch = MovaSettingSwitch(coordinator, "device-id", 3, 19)

        self.assertEqual(switch._attr_entity_category, EntityCategory.CONFIG)
        self.assertNotIn((3, 19), UNKNOWN_PROPERTY_COORDINATES)
        self.assertFalse(switch.is_on)
        self.assertEqual(switch._attr_name, "DND Fresh Air Mode")
        self.assertEqual(switch._attr_unique_id, "device-id_fresh_air_night_mode")

        asyncio.run(switch.async_turn_on())
        self.assertFalse(switch.is_on)
        coordinator.data["properties"][(3, 19)] = 1
        self.assertTrue(switch.is_on)
        asyncio.run(switch.async_turn_off())

        self.assertEqual(
            coordinator.async_set_property.await_args_list,
            [
                call(3, 19, 1),
                call(3, 19, 0),
            ],
        )

    def test_air_purification_mode_test_select_writes_observed_values(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 17): 18}}
        coordinator.async_set_property = AsyncMock()
        select = MovaAirPurificationModeSelect(coordinator, "device-id")

        self.assertEqual(select.current_option, "Standard")
        self.assertEqual(select.options, ["Quick", "Standard", "Long"])
        self.assertEqual(select._attr_name, "Ventilation Duration")
        self.assertEqual(select._attr_unique_id, "device-id_air_purification_mode")
        self.assertEqual(select._attr_icon, "mdi:air-purifier")

        asyncio.run(select.async_select_option("Long"))

        coordinator.async_set_property.assert_awaited_once_with(3, 17, 36)

    def test_air_purification_mode_test_select_rejects_unknown_option(self) -> None:
        coordinator = MagicMock()
        coordinator.async_set_property = AsyncMock()
        select = MovaAirPurificationModeSelect(coordinator, "device-id")

        with self.assertRaisesRegex(HomeAssistantError, "Unsupported"):
            asyncio.run(select.async_select_option("Turbo"))

        coordinator.async_set_property.assert_not_awaited()

    def test_leveling_angle_test_select_writes_proposed_value(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 21): 0}}
        coordinator.async_set_property = AsyncMock()
        select = MovaLevelingAngleSelect(coordinator, "device-id")

        self.assertEqual(select.current_option, "Level")
        self.assertEqual(
            select.options,
            [
                "Far left",
                "Left",
                "Slightly left",
                "Level",
                "Slightly right",
                "Right",
                "Far right",
            ],
        )
        self.assertEqual(select._attr_name, "Smoothing Angle")
        self.assertEqual(select._attr_unique_id, "device-id_leveling_angle")

        asyncio.run(select.async_select_option("Slightly right"))

        coordinator.async_set_property.assert_awaited_once_with(3, 21, -700)

    def test_leveling_angle_select_uses_device_calibrated_gears(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {
            "properties": {(3, 21): -815},
            "smoothing_gears": {-1: -815, -2: -2110, -3: -3090},
        }
        coordinator.async_set_property = AsyncMock()
        select = MovaLevelingAngleSelect(coordinator, "device-id")

        self.assertEqual(select.current_option, "Slightly right")
        asyncio.run(select.async_select_option("Right"))
        coordinator.async_set_property.assert_awaited_once_with(3, 21, -2110)

    def test_leveling_angle_is_polled_as_known_property(self) -> None:
        coordinator = MagicMock()
        coordinator.data = {"properties": {(3, 21): 3000}}
        select = MovaLevelingAngleSelect(coordinator, "device-id")

        self.assertEqual(select.current_option, "Far left")

    def test_unknown_string_text_control_writes_a_string(self) -> None:
        coordinator = MagicMock()
        coordinator.async_set_property = AsyncMock()
        coordinator.data = {"properties": {(3, 7): "current"}}
        entity = MovaUnknownPropertyText(coordinator, "device-id", 3, 7)

        self.assertEqual(entity.native_value, "current")
        asyncio.run(entity.async_set_value("candidate"))

        coordinator.async_set_property.assert_awaited_once_with(3, 7, "candidate")

    def test_dnd_schedule_test_text_writes_valid_schedule_string(self) -> None:
        coordinator = MagicMock()
        coordinator.async_set_property = AsyncMock()
        coordinator.data = {"properties": {(3, 6): "FF00000800"}}
        entity = MovaScheduleRawText(coordinator, "device-id", SCHEDULE_DEFINITIONS[0])

        self.assertEqual(entity.native_value, "FF00000800")
        self.assertEqual(entity._attr_name, "DND Schedule Hex")
        self.assertEqual(entity._attr_unique_id, "device-id_dnd_schedule_hex")
        asyncio.run(entity.async_set_value("FF0E0316267F00000800"))

        coordinator.async_set_property.assert_awaited_once_with(3, 6, "FF0E0316267F00000800")

    def test_dnd_schedule_test_text_rejects_malformed_values(self) -> None:
        invalid_values = (
            "",
            "FF0E00",
            "GG0E031626",
            "000E031626",
            "FF18003100",
            "FF0E3C3100",
        )
        for value in invalid_values:
            with self.subTest(value=value):
                coordinator = MagicMock()
                coordinator.async_set_property = AsyncMock()
                entity = MovaScheduleRawText(coordinator, "device-id", SCHEDULE_DEFINITIONS[0])

                with self.assertRaisesRegex(HomeAssistantError, "Invalid schedule"):
                    asyncio.run(entity.async_set_value(value))

                coordinator.async_set_property.assert_not_awaited()

    def test_set_property_surfaces_device_rejection_code(self) -> None:
        client = MovaApiClient(
            cast(aiohttp.ClientSession, MagicMock()),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        client.did = "device-id"
        rejected_response = {
            "code": 0,
            "success": True,
            "data": {"result": [{"siid": 3, "piid": 2, "code": -4001}]},
        }

        with (
            patch.object(client, "_post", new=AsyncMock(return_value=rejected_response)),
            self.assertRaisesRegex(MovaApiError, "3.2.*-4001"),
        ):
            asyncio.run(client.set_property(3, 2, 1))

    def test_set_property_accepts_successful_device_result(self) -> None:
        client = MovaApiClient(
            cast(aiohttp.ClientSession, MagicMock()),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        client.did = "device-id"
        successful_response = {
            "code": 0,
            "success": True,
            "data": {"result": [{"siid": 3, "piid": 12, "code": 0}]},
        }

        with patch.object(client, "_post", new=AsyncMock(return_value=successful_response)):
            result = asyncio.run(client.set_property(3, 12, 1))

        self.assertEqual(result, successful_response)


if __name__ == "__main__":
    unittest.main()
