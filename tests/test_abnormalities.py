import asyncio
import unittest
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp

from custom_components.ha_mova_smart_litterbox.api import MovaApiClient, MovaApiError
from custom_components.ha_mova_smart_litterbox.const import ENDPOINT_ABNORMALITIES


class AbnormalityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = MovaApiClient(
            cast(aiohttp.ClientSession, MagicMock()),
            email="user@example.invalid",
            password="password",
            country="PL",
            region="eu",
        )
        self.client.did = "device-id"

    def test_abnormality_request_returns_raw_data(self) -> None:
        data = [{"kind": "sample", "value": 4}]
        with (
            patch.object(
                self.client,
                "_post",
                new=AsyncMock(return_value={"code": 0, "data": data}),
            ) as post,
            patch.object(self.client, "_timestamp", return_value=123),
        ):
            result = asyncio.run(self.client.get_abnormalities("mova.litterbox.q2504"))

        self.assertIs(result, data)
        post.assert_awaited_once_with(
            ENDPOINT_ABNORMALITIES,
            {
                "did": "device-id",
                "model": "mova.litterbox.q2504",
                "timestamp": 123,
            },
            log_response_body=False,
        )

    def test_abnormality_request_surfaces_api_error(self) -> None:
        with (
            patch.object(
                self.client,
                "_post",
                new=AsyncMock(return_value={"code": 12345, "data": None}),
            ),
            self.assertRaisesRegex(MovaApiError, "12345"),
        ):
            asyncio.run(self.client.get_abnormalities("mova.litterbox.q2504"))


if __name__ == "__main__":
    unittest.main()
