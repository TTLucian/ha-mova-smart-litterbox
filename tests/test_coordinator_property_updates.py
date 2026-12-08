import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.ha_mova_smart_litterbox.coordinator import (
    MovaLitterboxCoordinator,
)


class CoordinatorPropertyUpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coordinator = MovaLitterboxCoordinator.__new__(MovaLitterboxCoordinator)
        self.set_property = AsyncMock(return_value={})
        client = MagicMock()
        client.set_property = self.set_property
        self.coordinator.client = client
        self.coordinator.data = {"properties": {(3, 15): 1}}
        self.coordinator._property_update_generation = {}
        self.coordinator._action_request_pending = False
        self.coordinator._action_seen_active = False
        self.coordinator._action_request_started = None
        listener_patcher = patch.object(MovaLitterboxCoordinator, "async_update_listeners", autospec=True)
        self.update_listeners = listener_patcher.start()
        self.addCleanup(listener_patcher.stop)

    def test_successful_write_updates_coordinator_optimistically(self) -> None:
        asyncio.run(self.coordinator.async_set_property(3, 15, 0))

        self.set_property.assert_awaited_once_with(3, 15, 0)
        self.assertEqual(self.coordinator.data["properties"][(3, 15)], 0)
        self.update_listeners.assert_called_once()

    def test_failed_write_does_not_change_coordinator_state(self) -> None:
        self.set_property.side_effect = RuntimeError("write rejected")

        with self.assertRaisesRegex(RuntimeError, "write rejected"):
            asyncio.run(self.coordinator.async_set_property(3, 15, 0))

        self.assertEqual(self.coordinator.data["properties"][(3, 15)], 1)
        self.update_listeners.assert_not_called()

    def test_refresh_started_before_write_preserves_newer_value(self) -> None:
        generations_at_start = self.coordinator._property_update_generation.copy()
        asyncio.run(self.coordinator.async_set_property(3, 15, 0))

        properties = self.coordinator._preserve_property_updates_since({(3, 15): 1}, generations_at_start)

        self.assertEqual(properties[(3, 15)], 0)

    def test_refresh_started_after_write_can_confirm_device_value(self) -> None:
        asyncio.run(self.coordinator.async_set_property(3, 15, 0))
        generations_at_start = self.coordinator._property_update_generation.copy()

        properties = self.coordinator._preserve_property_updates_since({(3, 15): 1}, generations_at_start)

        self.assertEqual(properties[(3, 15)], 1)

    def test_mqtt_value_overrides_optimistic_value(self) -> None:
        asyncio.run(self.coordinator.async_set_property(3, 15, 0))

        self.coordinator.async_apply_mqtt_properties({(3, 15): 1})

        self.assertEqual(self.coordinator.data["properties"][(3, 15)], 1)
        self.assertEqual(self.coordinator._property_update_generation[(3, 15)], 2)


if __name__ == "__main__":
    unittest.main()
