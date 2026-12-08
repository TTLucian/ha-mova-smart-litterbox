import base64
import hashlib
import json
import logging
import time
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import aiohttp
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .const import (
    AUTH_HEADER_BASIC,
    BASE_URLS,
    DEFAULT_REGION,
    ENDPOINT_ABNORMALITIES,
    ENDPOINT_AUTH_TOKEN,
    ENDPOINT_CONSUMABLE_SAVE,
    ENDPOINT_CONSUMABLES,
    ENDPOINT_DEVICE_INFO,
    ENDPOINT_DEVICE_INFO_SAVE,
    ENDPOINT_DEVICE_LIST,
    ENDPOINT_GET_DEVICE_DATA,
    ENDPOINT_MQTT_DOMAIN_LIST,
    ENDPOINT_NOTICE_SWITCH_QUERY,
    ENDPOINT_NOTICE_SWITCH_SAVE,
    ENDPOINT_PET_INFO,
    ENDPOINT_SEND_COMMAND,
    ENDPOINT_SET_DEVICE_DATA,
    ENDPOINT_SMOOTH_GEAR_QUERY,
    ENDPOINT_VISIT_DETAIL,
    ENDPOINT_VISIT_SUMMARY,
    PASSWORD_SALT,
    SIGN_SALT,
    TENANT_ID,
)

_LOGGER = logging.getLogger(__name__)
_MAX_PROPERTIES_PER_REQUEST = 20
_APP_VERSION_META = "cv=a_10609651"
_P_TAG_KEY = b"gigxlmqwZ]7oWZUF"

_REDACTED = "<redacted>"
_SENSITIVE_LOG_FIELDS = {
    "accesstoken",
    "accountid",
    "authorization",
    "avatar",
    "birthdate",
    "customname",
    "deviceid",
    "did",
    "dreameauth",
    "email",
    "homeid",
    "id",
    "mac",
    "masteruid",
    "mobile",
    "name",
    "nickname",
    "openid",
    "password",
    "petavatar",
    "petid",
    "petname",
    "phone",
    "refreshtoken",
    "serialno",
    "serialnumber",
    "sign",
    "sn",
    "token",
    "uid",
    "userid",
    "username",
}
_REDACTED_PROPERTY_IDS = {(1, 5), (3, 6), (3, 7), (3, 20)}


def _redact_log_data(value: Any) -> Any:
    if isinstance(value, dict):
        siid = value.get("siid")
        piid = value.get("piid")
        if isinstance(siid, (int, str)) and isinstance(piid, (int, str)):
            try:
                property_id = (int(siid), int(piid))
            except ValueError:
                property_id = None
        else:
            property_id = None
        redacted = {}
        for key, item in value.items():
            normalized_key = str(key).replace("-", "").replace("_", "").lower()
            if normalized_key in _SENSITIVE_LOG_FIELDS or (
                normalized_key == "value" and property_id in _REDACTED_PROPERTY_IDS
            ):
                redacted[key] = _REDACTED
            else:
                redacted[key] = _redact_log_data(item)
        return redacted
    if isinstance(value, list):
        return [_redact_log_data(item) for item in value]
    return value


def _miot_request_summary(body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        return {"kind": "non_object"}
    data = body.get("data")
    if not isinstance(data, dict):
        return {
            "kind": "http",
            "request_id": body.get("id")
            if isinstance(body.get("id"), (int, str)) and not isinstance(body.get("id"), bool)
            else None,
        }
    method = data.get("method")
    params = data.get("params")
    property_ids: list[str] = []
    action_id: str | None = None
    if isinstance(params, list):
        for item in params:
            if not isinstance(item, dict):
                continue
            siid = item.get("siid")
            piid = item.get("piid")
            if isinstance(siid, int) and isinstance(piid, int):
                property_ids.append(f"{siid}.{piid}")
    elif isinstance(params, dict):
        siid = params.get("siid")
        aiid = params.get("aiid")
        if isinstance(siid, int) and isinstance(aiid, int):
            action_id = f"{siid}.{aiid}"
    return {
        "kind": "miot",
        "request_id": data.get("id")
        if isinstance(data.get("id"), (int, str)) and not isinstance(data.get("id"), bool)
        else None,
        "method": method,
        "property_ids": property_ids,
        "action_id": action_id,
        "argument_count": (
            len(params.get("in", [])) if isinstance(params, dict) and isinstance(params.get("in", []), list) else None
        ),
    }


def _api_response_summary(body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        return {"kind": "non_object"}
    data = body.get("data")
    result = data.get("result") if isinstance(data, dict) else None
    items = result if isinstance(result, list) else [result]
    result_codes: list[Any] = []
    result_ids: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if "code" in item:
            result_codes.append(item["code"])
        siid = item.get("siid")
        piid = item.get("piid")
        aiid = item.get("aiid")
        if isinstance(siid, int) and isinstance(piid, int):
            result_ids.append(f"{siid}.{piid}")
        elif isinstance(siid, int) and isinstance(aiid, int):
            result_ids.append(f"{siid}.{aiid}")
    return {
        "response_code": body.get("code"),
        "success": body.get("success"),
        "message": body.get("msg"),
        "result_count": len(result_ids) or len(result_codes),
        "result_codes": result_codes,
        "result_ids": result_ids,
    }


def _property_coordinate(value: Any) -> tuple[int, int] | None:
    if not isinstance(value, dict):
        return None
    siid = value.get("siid")
    piid = value.get("piid")
    if not isinstance(siid, int) or isinstance(siid, bool) or not isinstance(piid, int) or isinstance(piid, bool):
        return None
    return siid, piid


class MovaApiError(Exception):
    pass


class MovaAuthError(MovaApiError):
    pass


class MovaDeviceOfflineError(MovaApiError):
    pass


class MovaUnsupportedOperationError(MovaApiError):
    pass


class MovaApiClient:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
        country: str,
        region: str | None = None,
    ) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._country = country
        self._region = region or DEFAULT_REGION
        self._base_url = BASE_URLS.get(self._region, BASE_URLS[DEFAULT_REGION])
        self._access_token: str | None = None
        self._refresh_token_value: str | None = None
        self._token_expires_at: float = 0
        self._uid: str | None = None
        self._did: str | None = None
        self._request_id = 0
        self._last_property_results: list[dict[str, Any]] = []

    @property
    def uid(self) -> str | None:
        return self._uid

    @property
    def access_token(self) -> str | None:
        return self._access_token

    @property
    def did(self) -> str | None:
        return self._did

    @did.setter
    def did(self, value: str) -> None:
        self._did = value

    @property
    def region(self) -> str:
        return self._region

    @property
    def refresh_token_value(self) -> str | None:
        return self._refresh_token_value

    @property
    def last_property_results(self) -> list[dict[str, Any]]:
        return [result.copy() for result in self._last_property_results]

    @staticmethod
    def _hash_password(password: str) -> str:
        return hashlib.md5((password + PASSWORD_SALT).encode()).hexdigest()

    @staticmethod
    def _canonical_sign_value(value: Any) -> str:
        if isinstance(value, dict):
            items = []
            for key in sorted(value):
                items.append(f"{key}={MovaApiClient._canonical_sign_value(value[key])}")
            return f"[{'&'.join(items)}]"
        if isinstance(value, list):
            return json.dumps(
                value,
                ensure_ascii=False,
                separators=(",", ":"),
            )
        if isinstance(value, bool):
            return str(value).lower()
        if value is None:
            return "null"
        return str(value)

    @classmethod
    def _sign_params(cls, params: dict[str, Any], timestamp: int | None = None) -> str:
        sorted_keys = sorted(k for k in params if k not in ("sign", "timestamp"))
        param_string = "&".join(f"{key}={cls._canonical_sign_value(params[key])}" for key in sorted_keys)
        if timestamp is not None:
            param_string += str(timestamp)
        return hashlib.md5((param_string + SIGN_SALT).encode()).hexdigest()

    def _auth_headers(self) -> dict[str, str]:
        return {
            "authorization": AUTH_HEADER_BASIC,
            "tenant-id": TENANT_ID,
            "content-type": "application/x-www-form-urlencoded",
        }

    def _log_request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None = None,
        json_body: Any = None,
        data: str | None = None,
    ) -> str:
        parsed_url = urlsplit(url)
        endpoint = f"{parsed_url.netloc}{parsed_url.path}"
        if not _LOGGER.isEnabledFor(logging.DEBUG):
            return endpoint

        query = dict(parse_qsl(parsed_url.query))
        if params:
            query.update(params)
        if data is not None:
            body: Any = dict(parse_qsl(data))
        else:
            body = json_body

        _LOGGER.debug(
            "MOVA API request: method=%s endpoint=%s summary=%s params=%s body=%s",
            method,
            endpoint,
            _miot_request_summary(body),
            _redact_log_data(query),
            _redact_log_data(body),
        )
        return endpoint

    @staticmethod
    def _log_response(
        method: str,
        endpoint: str,
        status: int,
        duration_ms: float,
        body: Any,
        *,
        parse_error: bool = False,
        include_body: bool = True,
        content_type: str | None = None,
        content_length: int | None = None,
    ) -> None:
        if not _LOGGER.isEnabledFor(logging.DEBUG):
            return

        if parse_error:
            _LOGGER.debug(
                "MOVA API response: method=%s endpoint=%s status=%s "
                "duration_ms=%.0f non_json_content_type=%s content_length=%s",
                method,
                endpoint,
                status,
                duration_ms,
                content_type,
                content_length,
            )
            return

        if not include_body:
            _LOGGER.debug(
                "MOVA API response: method=%s endpoint=%s status=%s duration_ms=%.0f body=<omitted>",
                method,
                endpoint,
                status,
                duration_ms,
            )
            return

        _LOGGER.debug(
            "MOVA API response: method=%s endpoint=%s status=%s duration_ms=%.0f summary=%s body=%s",
            method,
            endpoint,
            status,
            duration_ms,
            _api_response_summary(body),
            _redact_log_data(body),
        )

    async def _request_json(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        timeout: aiohttp.ClientTimeout,
        params: dict[str, str] | None = None,
        json_body: Any = None,
        data: str | None = None,
        log_response_body: bool = True,
    ) -> tuple[int, Any | None]:
        endpoint = self._log_request(
            method,
            url,
            params=params,
            json_body=json_body,
            data=data,
        )
        started = time.monotonic()
        try:
            async with self._session.request(
                method,
                url,
                params=params,
                json=json_body,
                data=data,
                headers=headers,
                timeout=timeout,
            ) as response:
                try:
                    body = await response.json()
                except aiohttp.ContentTypeError, json.JSONDecodeError:
                    self._log_response(
                        method,
                        endpoint,
                        response.status,
                        (time.monotonic() - started) * 1000,
                        None,
                        parse_error=True,
                        content_type=response.content_type,
                        content_length=response.content_length,
                    )
                    return response.status, None

                self._log_response(
                    method,
                    endpoint,
                    response.status,
                    (time.monotonic() - started) * 1000,
                    body,
                    include_body=log_response_body,
                )
                return response.status, body
        except (TimeoutError, aiohttp.ClientError) as err:
            _LOGGER.debug(
                "MOVA API request failed: method=%s endpoint=%s duration_ms=%.0f error=%s",
                method,
                endpoint,
                (time.monotonic() - started) * 1000,
                type(err).__name__,
            )
            raise

    @staticmethod
    def _extract_uid_from_jwt(token: str) -> str | None:
        try:
            payload_b64 = token.split(".")[1]
            padding = 4 - len(payload_b64) % 4
            if padding != 4:
                payload_b64 += "=" * padding
            payload = json.loads(base64.urlsafe_b64decode(payload_b64))
            return payload.get("uid") or payload.get("user_name") or payload.get("sub")
        except IndexError, ValueError, json.JSONDecodeError:
            return None

    def _apply_token_response(self, body: dict[str, Any]) -> None:
        self._access_token = body["access_token"]
        self._refresh_token_value = body.get("refresh_token", self._refresh_token_value)
        self._token_expires_at = time.time() + body.get("expires_in", 7200) - 60

        uid = body.get("uid") or self._extract_uid_from_jwt(self._access_token)
        if uid:
            self._uid = str(uid)

        new_region = body.get("region")
        if new_region and new_region in BASE_URLS:
            self._region = new_region
            self._base_url = BASE_URLS[self._region]

    async def login(self) -> dict[str, Any]:
        """Log in with email and hashed password."""
        url = f"{self._base_url}{ENDPOINT_AUTH_TOKEN}"
        hashed = self._hash_password(self._password)
        data = (
            f"grant_type=password&scope=all&platform=ANDROID&type=account"
            f"&username={self._email}&password={hashed}"
            f"&country={self._country}&lang=en"
        )
        timeout = aiohttp.ClientTimeout(total=15)
        status, response_body = await self._request_json(
            "POST",
            url,
            data=data,
            headers=self._auth_headers(),
            timeout=timeout,
        )
        body = response_body if isinstance(response_body, dict) else {}
        if status == 400:
            error = body.get("error", "")
            description = body.get("error_description", "Login failed")
            if error == "invalid_user":
                raise MovaAuthError("Invalid email or password")
            if error == "limit_attempts_unauthorized":
                raise MovaAuthError("Account temporarily locked due to too many failed attempts")
            raise MovaAuthError(description)
        if status != 200:
            raise MovaApiError(f"Login failed with status {status}")
        if not isinstance(response_body, dict):
            raise MovaApiError("Login returned an unexpected response format")

        self._apply_token_response(body)
        return body

    async def _refresh_access_token(self) -> dict[str, Any]:
        if not self._refresh_token_value:
            raise MovaAuthError("No refresh token available")

        url = f"{self._base_url}{ENDPOINT_AUTH_TOKEN}"
        data = f"grant_type=refresh_token&refresh_token={self._refresh_token_value}"
        timeout = aiohttp.ClientTimeout(total=15)
        status, response_body = await self._request_json(
            "POST",
            url,
            data=data,
            headers=self._auth_headers(),
            timeout=timeout,
        )
        body = response_body if isinstance(response_body, dict) else {}
        if status == 400:
            error = body.get("error_description", "Refresh token expired or invalid")
            raise MovaAuthError(error)
        if status != 200:
            raise MovaApiError(f"Token refresh failed with status {status}")
        if not isinstance(response_body, dict):
            raise MovaApiError("Token refresh returned an unexpected response format")

        self._apply_token_response(body)
        return body

    async def ensure_token(self) -> None:
        """Ensure we have a valid access token. Try refresh first, fall back to login."""
        if self._access_token and time.time() < self._token_expires_at:
            return

        if self._refresh_token_value:
            try:
                await self._refresh_access_token()
                return
            except MovaAuthError:
                _LOGGER.debug("Refresh token failed, falling back to login")

        await self.login()

    async def get_device_list(self, *, log_response_body: bool = True) -> list[dict[str, Any]]:
        await self.ensure_token()
        url = f"{self._base_url}{ENDPOINT_DEVICE_LIST}"
        body = {
            "current": 1,
            "size": 200,
            "lang": "en",
            "sharedStatus": 1,
            "timestamp": self._timestamp(),
        }
        timeout = aiohttp.ClientTimeout(total=15)
        status, result = await self._request_json(
            "POST",
            url,
            json_body=body,
            headers=self._headers(),
            timeout=timeout,
            log_response_body=log_response_body,
        )
        if status == 401:
            raise MovaAuthError("Authentication failed")
        if status != 200:
            raise MovaApiError(f"Device list request failed with status {status}")
        if not isinstance(result, dict):
            raise MovaApiError("Device list returned an unexpected response format")

        data = result.get("data", result)
        if isinstance(data, dict):
            page = data.get("page", data)
            if isinstance(page, dict):
                return page.get("records", [])
        return data if isinstance(data, list) else []

    async def get_device_mqtt_metadata(self) -> dict[str, str] | None:
        """Return the configured device fields required to build its MQTT topic."""
        did = self._did
        if did is None:
            return None

        devices = await self.get_device_list(log_response_body=False)
        device = next(
            (item for item in devices if str(item.get("did", "")) == did),
            None,
        )
        if device is None:
            return None

        metadata: dict[str, str] = {}
        for field in ("model", "bindDomain", "masterUid"):
            value = device.get(field)
            if isinstance(value, str):
                metadata[field] = value
        return metadata

    async def get_mqtt_domain_list(self) -> dict[str, Any]:
        """Fetch regional MQTT broker discovery metadata."""
        return await self._get(
            ENDPOINT_MQTT_DOMAIN_LIST,
            {"region": self._region, "qrCodePair": "false"},
        )

    def _next_request_id(self) -> int:
        self._request_id += 1
        return self._request_id

    def _headers(self) -> dict[str, str]:
        headers = {
            "authorization": AUTH_HEADER_BASIC,
            "dreame-auth": self._access_token or "",
            "tenant-id": TENANT_ID,
            "content-type": "application/json; charset=utf-8",
            "dreame-meta": _APP_VERSION_META,
            "dreame-psd": "new",
        }
        if self._uid:
            timestamp = self._timestamp()
            domain = ""
            plaintext = f"{self._uid}:{timestamp}%{domain}".encode()
            encrypted = AESGCM(_P_TAG_KEY).encrypt(_P_TAG_KEY, plaintext, None).hex()
            headers["p-tag"] = f"{encrypted}:{base64.b64encode(str(timestamp).encode()).decode()}"
        return headers

    def _timestamp(self) -> int:
        return int(time.time() * 1000)

    def _base_body(self) -> dict[str, Any]:
        return {
            "did": self._did,
            "uid": self._uid,
            "timestamp": self._timestamp(),
        }

    def _signed_body(self, body: dict[str, Any]) -> dict[str, Any]:
        timestamp = self._timestamp()
        signed = {**body, "timestamp": timestamp}
        signed["sign"] = self._sign_params(body, timestamp)
        return signed

    async def _post(self, endpoint: str, body: Any, *, log_response_body: bool = True) -> dict[str, Any]:
        await self.ensure_token()
        url = f"{self._base_url}{endpoint}"
        timeout = aiohttp.ClientTimeout(total=15)
        status, result = await self._request_json(
            "POST",
            url,
            json_body=body,
            headers=self._headers(),
            timeout=timeout,
            log_response_body=log_response_body,
        )
        if status == 401:
            raise MovaAuthError("Authentication failed, token may be expired")
        if status != 200:
            raise MovaApiError(f"API request failed with status {status}")
        if not isinstance(result, dict):
            raise MovaApiError("API returned an unexpected response format")
        return result

    async def _get(
        self,
        endpoint: str,
        params: dict[str, str],
        *,
        log_response_body: bool = True,
    ) -> dict[str, Any]:
        await self.ensure_token()
        url = f"{self._base_url}{endpoint}"
        timeout = aiohttp.ClientTimeout(total=15)
        status, result = await self._request_json(
            "GET",
            url,
            params=params,
            headers=self._headers(),
            timeout=timeout,
            log_response_body=log_response_body,
        )
        if status == 401:
            raise MovaAuthError("Authentication failed, token may be expired")
        if status != 200:
            raise MovaApiError(f"API request failed with status {status}")
        if not isinstance(result, dict):
            raise MovaApiError("API returned an unexpected response format")
        return result

    async def get_device_info(self) -> dict[str, Any]:
        body = self._base_body()
        result = await self._post(ENDPOINT_DEVICE_INFO, body, log_response_body=False)
        return result.get("data", result)

    async def get_pet_info(self) -> list[dict[str, Any]]:
        body = self._base_body()
        body["deviceFlag"] = 0
        result = await self._post(ENDPOINT_PET_INFO, body, log_response_body=False)
        data = result.get("data", result)
        if isinstance(data, dict):
            data = data.get("petInfos", [])
        if not isinstance(data, list):
            raise MovaApiError("Unexpected pet info response format")

        pet_info: list[dict[str, Any]] = []
        for item in data:
            if not isinstance(item, dict):
                raise MovaApiError("Unexpected pet info response format")
            pet_info.append(item)
        return pet_info

    async def get_abnormalities(self, model: str) -> Any:
        """Fetch the raw abnormality collection for schema discovery."""
        result = await self._post(
            ENDPOINT_ABNORMALITIES,
            {
                "did": self._did,
                "model": model,
                "timestamp": self._timestamp(),
            },
            log_response_body=False,
        )
        if result.get("code") not in (None, 0):
            raise MovaApiError(f"Abnormality request failed with result code {result.get('code')!r}")
        return result.get("data")

    async def get_device_data(self, properties: list[str]) -> dict[str, Any]:
        result = await self._post(
            ENDPOINT_GET_DEVICE_DATA,
            [{"did": self._did, "props": properties}],
        )
        if result.get("code") == 10001:
            result = await self._post(
                ENDPOINT_GET_DEVICE_DATA,
                self._signed_body({"did": self._did, "props": properties}),
            )
        if result.get("code") not in (None, 0):
            if result.get("code") == 10001:
                raise MovaUnsupportedOperationError("MOVA rejected the user-device data write request")
            raise MovaApiError(f"Device data request failed with result code {result.get('code')!r}")
        data = result.get("data")
        if not isinstance(data, dict):
            return {}
        device_data = data.get(str(self._did), data)
        return device_data if isinstance(device_data, dict) else {}

    async def set_device_data(self, property_name: str, value: str) -> dict[str, Any]:
        result = await self._post(
            ENDPOINT_SET_DEVICE_DATA,
            [{"did": self._did, "props": {property_name: value}}],
        )
        if result.get("code") == 10001:
            batch = {
                "did": self._did,
                "props": {property_name: value},
            }
            result = await self._post(
                ENDPOINT_SET_DEVICE_DATA,
                self._signed_body({"data": [batch]}),
            )
            if result.get("code") == 10001:
                result = await self._post(
                    ENDPOINT_SET_DEVICE_DATA,
                    self._signed_body(
                        {
                            "data": json.dumps(
                                [batch],
                                ensure_ascii=False,
                                separators=(",", ":"),
                            )
                        }
                    ),
                )
        if result.get("code") not in (None, 0):
            if result.get("code") == 10001:
                raise MovaUnsupportedOperationError("MOVA user-device data is not supported for this account/device")
            raise MovaApiError(f"Device data update failed with result code {result.get('code')!r}")
        return result

    async def get_properties(self, params: list[tuple[int, int]]) -> dict[tuple[int, int], Any]:
        """Fetch device properties via MIoT-style command.

        params: list of (siid, piid) tuples
        Returns: dict mapping (siid, piid) -> value
        """
        self._last_property_results = []
        properties: dict[tuple[int, int], Any] = {}
        saw_offline_batch = False
        saw_non_offline_result = False

        for offset in range(0, len(params), _MAX_PROPERTIES_PER_REQUEST):
            batch = params[offset : offset + _MAX_PROPERTIES_PER_REQUEST]
            request_id = self._next_request_id()
            body = {
                "data": {
                    "did": self._did,
                    "from": "",
                    "id": request_id,
                    "method": "get_properties",
                    "params": [{"did": self._did, "siid": siid, "piid": piid} for siid, piid in batch],
                },
                "did": self._did,
                "id": request_id,
                "timestamp": self._timestamp(),
            }
            result = await self._post(ENDPOINT_SEND_COMMAND, body)
            if result.get("code") == 80001:
                raise MovaDeviceOfflineError("MOVA device did not respond to the property probe")

            result_data = result.get("data", result)
            if isinstance(result_data, dict):
                result_params = result_data.get("result", [])
            elif isinstance(result_data, list):
                result_params = result_data
            else:
                result_params = []
            if not isinstance(result_params, list):
                result_params = []

            batch_offline = bool(result_params) and all(
                isinstance(prop, dict) and prop.get("code") == -4003 for prop in result_params
            )
            saw_offline_batch = saw_offline_batch or batch_offline
            for prop in result_params:
                key = _property_coordinate(prop)
                if key is None or not isinstance(prop, dict):
                    continue
                properties[key] = prop.get("value")
                self._last_property_results.append(
                    {
                        "siid": key[0],
                        "piid": key[1],
                        "code": prop.get("code"),
                        "value": prop.get("value"),
                    }
                )
                if prop.get("code") != -4003:
                    saw_non_offline_result = True

        if saw_offline_batch and not saw_non_offline_result:
            raise MovaDeviceOfflineError("MOVA device reports itself as offline")
        return properties

    async def set_property(self, siid: int, piid: int, value: Any) -> dict[str, Any]:
        request_id = self._next_request_id()
        body = {
            "data": {
                "did": self._did,
                "from": "",
                "id": request_id,
                "method": "set_properties",
                "params": [
                    {
                        "did": self._did,
                        "siid": siid,
                        "piid": piid,
                        "value": value,
                    }
                ],
            },
            "did": self._did,
            "id": request_id,
            "timestamp": self._timestamp(),
        }
        result = await self._post(ENDPOINT_SEND_COMMAND, body)
        result_data = result.get("data", result)
        if isinstance(result_data, dict):
            property_results = result_data.get("result")
        elif isinstance(result_data, list):
            property_results = result_data
        else:
            property_results = None

        if not isinstance(property_results, list):
            raise MovaApiError(f"Property write {siid}.{piid} returned no result")

        matching_results = [
            item
            for item in property_results
            if isinstance(item, dict) and item.get("siid") == siid and item.get("piid") == piid
        ]
        if not matching_results:
            raise MovaApiError(f"Property write {siid}.{piid} was not acknowledged")

        for item in matching_results:
            code = item.get("code")
            if code != 0:
                raise MovaApiError(f"Device rejected property write {siid}.{piid} with result code {code!r}")
        return result

    async def send_action(self, siid: int, aiid: int, arguments: list[Any]) -> dict[str, Any]:
        """Send an experimental MIoT action request.

        The action request envelope follows the MIoT ``action`` shape, but
        action identifiers and argument schemas are device-specific.
        """
        request_id = self._next_request_id()
        body = {
            "data": {
                "did": self._did,
                "from": "",
                "id": request_id,
                "method": "action",
                "params": {
                    "did": self._did,
                    "siid": siid,
                    "aiid": aiid,
                    "in": arguments,
                },
            },
            "did": self._did,
            "id": request_id,
            "timestamp": self._timestamp(),
        }
        result = await self._post(ENDPOINT_SEND_COMMAND, body)
        response_code = result.get("code")
        if response_code is not None and response_code != 0:
            raise MovaApiError(f"Action {siid}.{aiid} failed with response code {response_code!r}")

        result_data = result.get("data", result)
        if isinstance(result_data, dict):
            action_result = result_data.get("result")
        elif isinstance(result_data, list):
            action_result = result_data
        else:
            action_result = None

        if isinstance(action_result, dict):
            matching_results = [action_result]
        elif isinstance(action_result, list):
            matching_results = [
                item
                for item in action_result
                if isinstance(item, dict) and item.get("siid") == siid and item.get("aiid") == aiid
            ]
            if not matching_results and len(action_result) == 1:
                only_result = action_result[0]
                if isinstance(only_result, dict) and "code" in only_result:
                    matching_results = [only_result]
        else:
            matching_results = []

        if not matching_results:
            raise MovaApiError(f"Action {siid}.{aiid} returned no result acknowledgement")

        for item in matching_results:
            code = item.get("code")
            if code != 0:
                raise MovaApiError(f"Device rejected action {siid}.{aiid} with result code {code!r}")
        return result

    async def get_visit_summary(self, date: str, timezone: str) -> dict[str, Any]:
        """Fetch today's visit summary.

        date: format "YYYY/MM/DD"
        timezone: e.g. "Europe/Warsaw"
        """
        did = self._did
        uid = self._uid
        if not isinstance(did, str) or not did or not isinstance(uid, str) or not uid:
            raise MovaApiError("Device and user IDs are required to fetch the visit summary")

        params: dict[str, str] = {
            "date": date,
            "zone": timezone,
            "did": did,
            "uid": uid,
        }
        result = await self._get(ENDPOINT_VISIT_SUMMARY, params, log_response_body=False)
        return result.get("data", result)

    async def get_visit_details(
        self,
        date: str,
        timezone: str,
        page: int = 1,
        page_size: int = 20,
    ) -> list[dict[str, Any]]:
        body = {
            "all": True,
            "date": date,
            "did": self._did,
            "filterType": 0,
            "pageNo": page,
            "pageSize": page_size,
            "petId": "",
            "uid": self._uid,
            "unknown": False,
            "zone": timezone,
            "timestamp": self._timestamp(),
        }
        result = await self._post(ENDPOINT_VISIT_DETAIL, body, log_response_body=False)
        data = result.get("data", result)
        if isinstance(data, dict):
            details = data.get(
                "toiletDetailInfoRespList",
                data.get("records", data.get("list", [])),
            )
        else:
            details = data
        if not isinstance(details, list):
            raise MovaApiError("Unexpected visit details response format")

        visit_details: list[dict[str, Any]] = []
        for item in details:
            if not isinstance(item, dict):
                raise MovaApiError("Unexpected visit details response format")
            visit_details.append(item)
        return visit_details

    async def get_consumables(self) -> list[dict[str, Any]]:
        url_endpoint = f"{ENDPOINT_CONSUMABLES}?did={self._did}"
        body = self._base_body()
        result = await self._post(url_endpoint, body, log_response_body=False)
        data = result.get("data", result)
        if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
            raise MovaApiError("Unexpected consumables response format")
        return data

    async def get_notice_settings(self) -> dict[str, Any]:
        result = await self._post(
            ENDPOINT_NOTICE_SWITCH_QUERY,
            {},
            log_response_body=False,
        )
        if result.get("code") not in (None, 0):
            raise MovaApiError(f"Notification settings request failed with result code {result.get('code')!r}")
        data = result.get("data", result)
        if not isinstance(data, dict):
            raise MovaApiError("Notification settings returned an unexpected response format")
        _LOGGER.debug(
            "MOVA notification settings received: normal_visits=%s "
            "abnormal_visits=%s consumables=%s auto_pet_weight=%s",
            data.get("normalVisitFlag"),
            data.get("abNormalVisitFlag"),
            data.get("materialFlag"),
            data.get("autoWeightFlag"),
        )
        return data

    async def set_notice_settings(self, settings: dict[str, bool]) -> dict[str, Any]:
        try:
            result = await self._post(
                ENDPOINT_NOTICE_SWITCH_SAVE,
                settings,
                log_response_body=False,
            )
        except MovaApiError as err:
            if "status 500" not in str(err):
                raise
            try:
                result = await self._post(
                    ENDPOINT_NOTICE_SWITCH_SAVE,
                    self._signed_body(settings),
                    log_response_body=False,
                )
            except MovaApiError as signed_err:
                if "status 500" in str(signed_err):
                    raise MovaUnsupportedOperationError("MOVA rejected the notification write request") from signed_err
                raise
        if result.get("code") not in (None, 0):
            raise MovaApiError(f"Notification settings update failed with result code {result.get('code')!r}")
        return result

    async def send_cloud_method(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        request_id = self._next_request_id()
        result = await self._post(
            ENDPOINT_SEND_COMMAND,
            {
                "data": {
                    "did": self._did,
                    "from": "",
                    "id": request_id,
                    "method": method,
                    "params": params,
                },
                "did": self._did,
                "id": request_id,
                "timestamp": self._timestamp(),
            },
        )
        result_data = result.get("data", result)
        method_result = result_data.get("result") if isinstance(result_data, dict) else result_data
        response_code = method_result.get("code") if isinstance(method_result, dict) else result.get("code")
        if response_code not in (None, 0):
            raise MovaApiError(f"Cloud method {method} failed with result code {response_code!r}")
        return result

    async def sync_device_timezone(self, timezone: str, model: str, serial_number: str) -> dict[str, Any]:
        result = await self.send_cloud_method("miIO.config_tz", {"tz": timezone})
        save_result = await self._post(
            ENDPOINT_DEVICE_INFO_SAVE,
            {
                "model": model,
                "sn": serial_number,
                "timeZone": timezone,
            },
            log_response_body=False,
        )
        if save_result.get("code") not in (None, 0):
            raise MovaApiError(f"Device timezone metadata update failed with result code {save_result.get('code')!r}")
        return result

    async def replace_consumable(self, material_id: str | int) -> Any:
        if isinstance(material_id, bool) or not isinstance(material_id, (str, int)):
            raise MovaApiError("A valid consumable material ID is required")
        result = await self._post(ENDPOINT_CONSUMABLE_SAVE, {"id": material_id})
        data = result.get("data", result)
        response_code = result.get("code")
        if response_code is not None and response_code != 0:
            raise MovaApiError(f"Consumable replacement failed with response code {response_code!r}")
        if isinstance(data, bool) or not isinstance(data, (int, float)):
            raise MovaApiError("Consumable replacement returned an unexpected response format")
        return data

    async def get_smoothing_gears(self, model: str) -> dict[int, int]:
        result = await self._post(
            ENDPOINT_SMOOTH_GEAR_QUERY,
            {"model": model},
            log_response_body=False,
        )
        if result.get("code") not in (None, 0):
            raise MovaApiError(f"Smoothing gear request failed with result code {result.get('code')!r}")
        data = result.get("data")
        if not isinstance(data, dict):
            raise MovaApiError("Smoothing gear request returned an unexpected response format")
        records = data.get("catLitterSmoothGearRespList", [])
        if not isinstance(records, list):
            raise MovaApiError("Smoothing gear response list has an unexpected format")
        values: dict[int, int] = {}
        for item in records:
            if not isinstance(item, dict):
                continue
            gear = item.get("smoothGear")
            value = item.get("smoothValue")
            if (
                not isinstance(gear, (str, int))
                or isinstance(gear, bool)
                or not isinstance(value, (str, int))
                or isinstance(value, bool)
            ):
                continue
            parsed_gear = int(gear)
            parsed_value = int(value)
            values[parsed_gear] = parsed_value
        return values
