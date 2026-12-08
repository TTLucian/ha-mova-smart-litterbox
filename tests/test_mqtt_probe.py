import asyncio
import ssl
import unittest
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock, call, patch

from homeassistant.exceptions import HomeAssistantError

from custom_components.ha_mova_smart_litterbox.button import (
    MovaCancelButton,
    MovaContinueButton,
    MovaEmptyButton,
    MovaLevelButton,
    MovaManualAirPurificationButton,
    MovaManualCleanButton,
    MovaManualDeodorizingButton,
    MovaPauseButton,
)
from custom_components.ha_mova_smart_litterbox.coordinator import (
    MovaLitterboxCoordinator,
)
from custom_components.ha_mova_smart_litterbox.mqtt import (
    MovaMqttClient,
    _message_summary,
    _MqttEndpoint,
    _parse_endpoint,
    _property_updates,
    create_mqtt_ssl_context,
)


class MqttProbeTests(unittest.TestCase):
    def test_parse_endpoint_accepts_mova_broker_for_configured_region(self) -> None:
        self.assertEqual(
            _parse_endpoint("20000.mt.eu.iot.mova-tech.com:19974", "eu"),
            _MqttEndpoint("20000.mt.eu.iot.mova-tech.com", 19974),
        )

    def test_parse_endpoint_rejects_untrusted_endpoints(self) -> None:
        for value in (
            "attacker.example:19974",
            "20000.mt.us.iot.mova-tech.com:19974",
            "20000.mt.eu.iot.mova-tech.com:1883",
            "user@20000.mt.eu.iot.mova-tech.com:19974",
            "20000.mt.eu.iot.mova-tech.com:19974/status/#",
        ):
            with self.subTest(value=value):
                self.assertIsNone(_parse_endpoint(value, "eu"))

    def test_message_summary_omits_payload_values(self) -> None:
        payload = b'{"data":{"method":"properties_changed","params":[{"siid":3,"piid":13,"value":"private"}]}}'

        summary = _message_summary(payload)
        self.assertEqual(summary.method, "properties_changed")
        self.assertIsNone(summary.message_id)
        self.assertEqual(summary.property_count, 1)
        self.assertEqual(summary.property_ids, ("3.13",))
        self.assertEqual(summary.property_keys, ("fresh_air_open",))
        self.assertNotIn("private", repr(summary))

    def test_message_summary_keeps_unknown_property_name_generic(self) -> None:
        payload = b'{"data":{"method":"properties_changed","params":[{"siid":3,"piid":14,"value":1}]}}'

        summary = _message_summary(payload)
        self.assertEqual(summary.property_ids, ("3.14",))
        self.assertEqual(summary.property_keys, ("deodorizing_liquid_open",))

    def test_message_summary_handles_non_json_payload(self) -> None:
        summary = _message_summary(b"\xff")
        self.assertEqual(summary.method, "non_json")

    def test_property_updates_accept_only_known_properties_for_this_device(self) -> None:
        payload = (
            b'{"did":"device-id","data":{"id":148,"did":"device-id",'
            b'"method":"properties_changed","params":['
            b'{"siid":3,"piid":13,"value":1},'
            b'{"siid":3,"piid":15,"value":1,"code":1},'
            b'{"siid":2,"piid":9,"value":2},'
            b'{"siid":3,"piid":14,"value":{"unexpected":"shape"}}]}}'
        )

        self.assertEqual(
            _property_updates(payload, "device-id"),
            {(3, 13): 1, (2, 9): 2},
        )
        self.assertEqual(_property_updates(payload, "another-device"), {})

    def test_coordinator_merges_mqtt_properties_and_notifies_entities(self) -> None:
        coordinator = object.__new__(MovaLitterboxCoordinator)
        coordinator.data = {
            "properties": {(3, 13): 0},
            "visit_summary": {"toiletsCount": 2},
        }
        coordinator._property_update_generation = {}
        coordinator._action_request_pending = False
        coordinator._action_seen_active = False
        coordinator._action_request_started = None
        with patch.object(coordinator, "async_update_listeners", autospec=True) as update_listeners:
            coordinator.async_apply_mqtt_properties({(3, 13): 1, (2, 1): 5})

        self.assertEqual(
            coordinator.data,
            {
                "properties": {(3, 13): 1, (2, 1): 5},
                "visit_summary": {"toiletsCount": 2},
            },
        )
        update_listeners.assert_called_once_with()

    def test_action_buttons_stay_unavailable_until_device_returns_idle(self) -> None:
        coordinator = object.__new__(MovaLitterboxCoordinator)
        coordinator.data = {"properties": {(2, 1): 0, (3, 13): 0, (3, 14): 0}}
        coordinator._property_update_generation = {}
        coordinator._action_request_pending = False
        coordinator._action_seen_active = False
        coordinator._action_request_started = None
        client = MagicMock()
        client.set_property = AsyncMock(return_value={})
        coordinator.client = client

        with patch.object(coordinator, "async_update_listeners", autospec=True):
            asyncio.run(coordinator.async_run_momentary_property_action(3, 13))
            self.assertTrue(coordinator.device_action_in_progress)

            with self.assertRaises(HomeAssistantError):
                asyncio.run(coordinator.async_run_momentary_property_action(3, 14))

            coordinator.async_apply_mqtt_properties({(2, 1): 1, (3, 13): 1})
            coordinator.async_apply_mqtt_properties({(3, 13): 0})
            self.assertTrue(coordinator.device_action_in_progress)

            coordinator.async_apply_mqtt_properties({(2, 1): 0})
            self.assertFalse(coordinator.device_action_in_progress)

        client.set_property.assert_awaited_once_with(3, 13, 1)

    def test_action_timeout_keeps_buttons_locked_until_device_reports_idle(self) -> None:
        coordinator = object.__new__(MovaLitterboxCoordinator)
        coordinator.data = {"properties": {(2, 1): 0, (3, 13): 0, (3, 14): 0}}
        coordinator._property_update_generation = {}
        coordinator._action_request_pending = False
        coordinator._action_seen_active = False
        coordinator._action_request_started = None
        coordinator.client = MagicMock()
        coordinator.client.set_property = AsyncMock(side_effect=asyncio.TimeoutError)

        with patch.object(coordinator, "async_update_listeners", autospec=True):
            with self.assertRaisesRegex(HomeAssistantError, "outcome is unknown"):
                asyncio.run(coordinator.async_run_momentary_property_action(3, 13))

            self.assertTrue(coordinator.device_action_in_progress)
            coordinator.async_apply_mqtt_properties({(2, 1): 0, (3, 13): 0})
            self.assertTrue(coordinator.device_action_in_progress)

            coordinator.async_apply_mqtt_properties({(2, 1): 1, (3, 13): 1})
            self.assertTrue(coordinator.device_action_in_progress)
            coordinator.async_apply_mqtt_properties({(2, 1): 0, (3, 13): 0})
            self.assertFalse(coordinator.device_action_in_progress)

    def test_message_summary_extracts_event_identifiers_and_argument_ids(self) -> None:
        payload = (
            b'{"data":{"method":"event_occured","params":{"siid":4,"eiid":6,'
            b'"arguments":[{"piid":2,"value":1796135941},'
            b'{"piid":4,"value":1},{"piid":5,"value":7200}]}}}'
        )

        summary = _message_summary(payload)
        self.assertEqual(summary.method, "event_occured")
        self.assertEqual(summary.event_siid, 4)
        self.assertEqual(summary.event_eiid, 6)
        self.assertEqual(summary.event_argument_count, 3)
        self.assertEqual(summary.event_argument_piids, (2, 4, 5))
        self.assertFalse(summary.event_arguments_truncated)
        self.assertNotIn("1796135941", repr(summary))

    def test_tls_context_requires_ca_and_hostname_validation(self) -> None:
        context = create_mqtt_ssl_context()

        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        self.assertTrue(context.get_ca_certs())

    def test_subscribes_only_to_the_configured_device_status_topic(self) -> None:
        probe = MovaMqttClient(
            uid="account-uid",
            get_access_token=AsyncMock(return_value="private-token"),
            did="device-id",
            master_uid="master-uid",
            model="mova.litterbox.q2504",
            region="eu",
            region_url="20000.mt.eu.iot.mova-tech.com:19974",
            bind_domain="20000.mt.eu.iot.mova-tech.com:19974",
            ssl_context=create_mqtt_ssl_context(),
            on_properties_changed=MagicMock(),
        )
        endpoint = _MqttEndpoint("app.mt.eu.iot.mova-tech.com", 19974)
        with (
            patch.object(probe, "_verify_tls", new=AsyncMock(return_value=True)),
            patch.object(
                probe,
                "_listen",
                new=AsyncMock(side_effect=asyncio.CancelledError),
            ) as listen,
            self.assertRaises(asyncio.CancelledError),
        ):
            asyncio.run(probe.async_run())

        listen.assert_awaited_once_with(
            endpoint,
            "/status/device-id/master-uid/mova.litterbox.q2504/eu/",
            "private-token",
        )

    def test_tls_failure_prevents_mqtt_authentication_and_subscription(self) -> None:
        probe = MovaMqttClient(
            uid="account-uid",
            get_access_token=AsyncMock(return_value="private-token"),
            did="device-id",
            master_uid="master-uid",
            model="mova.litterbox.q2504",
            region="eu",
            region_url="20000.mt.eu.iot.mova-tech.com:19974",
            bind_domain="20000.mt.eu.iot.mova-tech.com:19974",
            ssl_context=create_mqtt_ssl_context(),
            on_properties_changed=MagicMock(),
        )
        with (
            patch.object(probe, "_verify_tls", new=AsyncMock(return_value=False)),
            patch.object(probe, "_listen", new=AsyncMock()) as listen,
            patch(
                "custom_components.ha_mova_smart_litterbox.mqtt.asyncio.sleep",
                new=AsyncMock(side_effect=asyncio.CancelledError),
            ),
            self.assertRaises(asyncio.CancelledError),
        ):
            asyncio.run(probe.async_run())

        listen.assert_not_awaited()

    def test_reconnects_after_mqtt_connection_failure(self) -> None:
        get_access_token = AsyncMock(return_value="private-token")
        probe = MovaMqttClient(
            uid="account-uid",
            get_access_token=get_access_token,
            did="device-id",
            master_uid="master-uid",
            model="mova.litterbox.q2504",
            region="eu",
            region_url="20000.mt.eu.iot.mova-tech.com:19974",
            bind_domain="20000.mt.eu.iot.mova-tech.com:19974",
            ssl_context=create_mqtt_ssl_context(),
            on_properties_changed=MagicMock(),
        )
        endpoint = _MqttEndpoint("app.mt.eu.iot.mova-tech.com", 19974)
        with (
            patch.object(
                probe,
                "_verify_tls",
                new=AsyncMock(side_effect=[True, False, True, False]),
            ),
            patch.object(
                probe,
                "_listen",
                new=AsyncMock(side_effect=[OSError("connection dropped"), asyncio.CancelledError]),
            ) as listen,
            patch(
                "custom_components.ha_mova_smart_litterbox.mqtt.asyncio.sleep",
                new=AsyncMock(),
            ),
            self.assertRaises(asyncio.CancelledError),
        ):
            asyncio.run(probe.async_run())

        self.assertEqual(listen.await_args_list[0].args[0], endpoint)
        self.assertEqual(listen.await_args_list[1].args[0], endpoint)
        self.assertEqual(get_access_token.await_count, 2)

    def test_message_log_includes_transport_metadata_without_raw_payload(self) -> None:
        on_properties_changed = MagicMock()
        on_connection_changed = MagicMock()
        on_message_received = MagicMock()
        probe = MovaMqttClient(
            uid="account-uid",
            get_access_token=AsyncMock(return_value="private-token"),
            did="device-id",
            master_uid="master-uid",
            model="mova.litterbox.q2504",
            region="eu",
            region_url="20000.mt.eu.iot.mova-tech.com:19974",
            bind_domain="20000.mt.eu.iot.mova-tech.com:19974",
            ssl_context=create_mqtt_ssl_context(),
            on_properties_changed=on_properties_changed,
            on_connection_changed=on_connection_changed,
            on_message_received=on_message_received,
        )
        endpoint = _MqttEndpoint("app.mt.eu.iot.mova-tech.com", 19974)
        topic = "/status/device-id/master-uid/mova.litterbox.q2504/eu/"
        payload = (
            b'{"did":"device-id","data":{"id":148,"did":"device-id",'
            b'"method":"properties_changed",'
            b'"params":[{"siid":3,"piid":13,"value":7}]}}'
        )
        message = SimpleNamespace(
            topic=topic,
            qos=1,
            retain=True,
            mid=42,
            payload=payload,
        )

        async def messages():
            yield message

        client = MagicMock()
        client.__aenter__ = AsyncMock(return_value=client)
        client.__aexit__ = AsyncMock(return_value=None)
        client.subscribe = AsyncMock()
        client.messages = messages()
        with (
            patch(
                "custom_components.ha_mova_smart_litterbox.mqtt.aiomqtt.Client",
                return_value=client,
            ) as mqtt_client,
            self.assertLogs(
                "custom_components.ha_mova_smart_litterbox.mqtt",
                level="DEBUG",
            ) as logs,
        ):
            asyncio.run(probe._listen(endpoint, topic, "private-token"))

        output = "\n".join(logs.output)
        self.assertEqual(mqtt_client.call_args.kwargs["password"], "private-token")
        self.assertNotIn(f"topic={topic}", output)
        self.assertIn("qos=1 retain=True mid=42", output)
        self.assertIn("mova_message_id=148", output)
        self.assertIn("property_ids=('3.13',)", output)
        self.assertNotIn(payload.decode(), output)
        self.assertNotIn("device-id", output)
        on_properties_changed.assert_called_once_with({(3, 13): 7})
        self.assertEqual(
            on_connection_changed.call_args_list,
            [call(True), call(False)],
        )
        on_message_received.assert_called_once_with()

    def test_manual_deodorizing_button_starts_the_momentary_action(self) -> None:
        coordinator = MagicMock()
        coordinator.async_run_momentary_property_action = AsyncMock()
        button = MovaManualDeodorizingButton(cast(MovaLitterboxCoordinator, coordinator), "device-id")

        asyncio.run(button.async_press())

        coordinator.async_run_momentary_property_action.assert_awaited_once_with(3, 14)

    def test_verified_miot_action_buttons_send_the_discovered_actions(self) -> None:
        for button_type, expected_aiid, expected_name in (
            (MovaManualCleanButton, 1, "Manual Clean"),
            (MovaEmptyButton, 2, "Empty"),
            (MovaLevelButton, 3, "Level"),
        ):
            with self.subTest(name=expected_name):
                coordinator = MagicMock()
                coordinator.async_run_miot_action = AsyncMock()
                button = button_type(cast(MovaLitterboxCoordinator, coordinator), "device-id")

                asyncio.run(button.async_press())

                coordinator.async_run_miot_action.assert_awaited_once_with(3, expected_aiid, [])
                self.assertEqual(button._attr_name, expected_name)

    def test_control_action_buttons_bypass_busy_state(self) -> None:
        for button_type, aiid, key, name in (
            (MovaCancelButton, 4, "cancel_action", "Cancel"),
            (MovaPauseButton, 5, "pause_action", "Pause"),
            (MovaContinueButton, 6, "continue_action", "Continue"),
        ):
            with self.subTest(name=name):
                coordinator = MagicMock()
                coordinator.last_update_success = True
                coordinator.device_action_in_progress = True
                coordinator.data = {"properties": {(2, 1): 2 if aiid == 6 else 1}}
                coordinator.async_run_miot_action = AsyncMock()
                button = button_type(
                    cast(MovaLitterboxCoordinator, coordinator),
                    "device-id",
                )

                self.assertTrue(button.available)
                asyncio.run(button.async_press())

                coordinator.async_run_miot_action.assert_awaited_once_with(3, aiid, [])
                self.assertEqual(button._attr_name, name)
                self.assertEqual(
                    button._attr_translation_key,
                    key,
                )

    def test_control_buttons_are_available_only_in_matching_states(self) -> None:
        cases = (
            (MovaCancelButton, {1, 2, 3, 4, 5, 6}),
            (MovaPauseButton, {1, 3, 5}),
            (MovaContinueButton, {2, 4, 6}),
        )
        for button_type, available_statuses in cases:
            for status in range(8):
                with self.subTest(button=button_type.__name__, status=status):
                    coordinator = MagicMock()
                    coordinator.last_update_success = True
                    coordinator.data = {"properties": {(2, 1): status}}
                    button = button_type(
                        cast(MovaLitterboxCoordinator, coordinator),
                        "device-id",
                    )

                    self.assertEqual(button.available, status in available_statuses)

    def test_manual_air_purification_button_starts_its_miot_action(self) -> None:
        coordinator = MagicMock()
        coordinator.async_run_momentary_property_action = AsyncMock()
        button = MovaManualAirPurificationButton(cast(MovaLitterboxCoordinator, coordinator), "device-id")

        asyncio.run(button.async_press())

        coordinator.async_run_momentary_property_action.assert_awaited_once_with(3, 13)
        self.assertEqual(button._attr_name, "Start Fresh Air")
        self.assertEqual(button._attr_unique_id, "device-id_manual_air_purification")

    def test_action_button_is_unavailable_while_device_action_is_active(self) -> None:
        coordinator = MagicMock()
        coordinator.last_update_success = True
        coordinator.device_action_in_progress = True
        button = MovaManualDeodorizingButton(cast(MovaLitterboxCoordinator, coordinator), "device-id")

        self.assertFalse(button.available)

        coordinator.device_action_in_progress = False
        self.assertTrue(button.available)


if __name__ == "__main__":
    unittest.main()
