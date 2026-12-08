"""MOVA MQTT listener and development diagnostics."""

import asyncio
import json
import logging
import secrets
import ssl
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import aiomqtt

from .const import BASE_URLS, PROPERTY_DEFINITIONS

_LOGGER = logging.getLogger(__name__)
_MQTT_PORT = 19974
_TLS_TIMEOUT_SECONDS = 8
_MQTT_TIMEOUT_SECONDS = 10
_RECONNECT_DELAY_SECONDS = 5
_MAX_RECONNECT_DELAY_SECONDS = 60
_MQTT_ROOT_CA = Path(__file__).with_name("mqtt_root_ca.pem")
_MAX_LOGGED_PROPERTY_IDS = 20
PropertyUpdates = dict[tuple[int, int], Any]


@dataclass(frozen=True)
class _MqttEndpoint:
    host: str
    port: int


@dataclass(frozen=True)
class _MqttMessageSummary:
    method: str
    message_id: int | str | None = None
    property_count: int | None = None
    property_ids: tuple[str, ...] = ()
    property_keys: tuple[str, ...] = ()
    event_siid: int | None = None
    event_eiid: int | None = None
    event_argument_count: int | None = None
    event_argument_piids: tuple[int, ...] = ()
    event_arguments_truncated: bool = False


def _parse_endpoint(value: Any, region: str) -> _MqttEndpoint | None:
    if not isinstance(value, str) or not value:
        return None

    try:
        parsed = urlsplit(f"//{value}")
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        return None

    expected_suffix = f".mt.{region.lower()}.iot.mova-tech.com"
    if (
        host is None
        or port != _MQTT_PORT
        or not host.lower().endswith(expected_suffix)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        return None

    return _MqttEndpoint(host=host, port=port)


def _message_summary(payload: bytes) -> _MqttMessageSummary:
    try:
        message = json.loads(payload)
    except UnicodeDecodeError, json.JSONDecodeError:
        return _MqttMessageSummary(method="non_json")

    data = message.get("data") if isinstance(message, dict) else None
    if not isinstance(data, dict):
        return _MqttMessageSummary(method="unknown")

    message_id = data.get("id", message.get("id"))
    if not isinstance(message_id, (int, str)) or isinstance(message_id, bool):
        message_id = None
    method = data.get("method")
    params = data.get("params")
    if method == "properties_changed":
        property_count = len(params) if isinstance(params, list) else None
        property_ids_list = []
        property_keys_list = []
        if isinstance(params, list):
            for item in params[:_MAX_LOGGED_PROPERTY_IDS]:
                if (
                    not isinstance(item, dict)
                    or not isinstance(item.get("siid"), int)
                    or isinstance(item.get("siid"), bool)
                    or not isinstance(item.get("piid"), int)
                    or isinstance(item.get("piid"), bool)
                ):
                    continue
                siid, piid = item["siid"], item["piid"]
                property_ids_list.append(f"{siid}.{piid}")
                definition = PROPERTY_DEFINITIONS.get((siid, piid))
                property_keys_list.append(definition[0] if definition else "unmapped")
        property_ids = tuple(property_ids_list)
        if property_count is not None and property_count > _MAX_LOGGED_PROPERTY_IDS:
            property_ids += ("...",)
        return _MqttMessageSummary(
            method="properties_changed",
            message_id=message_id,
            property_count=property_count,
            property_ids=property_ids,
            property_keys=tuple(property_keys_list),
        )

    if method == "event_occured":
        event_params = params if isinstance(params, dict) else {}
        arguments = event_params.get("arguments")
        argument_count = len(arguments) if isinstance(arguments, list) else None
        argument_piids = (
            tuple(
                argument["piid"]
                for argument in arguments[:_MAX_LOGGED_PROPERTY_IDS]
                if isinstance(argument, dict)
                and isinstance(argument.get("piid"), int)
                and not isinstance(argument.get("piid"), bool)
            )
            if isinstance(arguments, list)
            else ()
        )
        event_siid = event_params.get("siid")
        event_eiid = event_params.get("eiid")
        return _MqttMessageSummary(
            method="event_occured",
            message_id=message_id,
            event_siid=(event_siid if isinstance(event_siid, int) and not isinstance(event_siid, bool) else None),
            event_eiid=(event_eiid if isinstance(event_eiid, int) and not isinstance(event_eiid, bool) else None),
            event_argument_count=argument_count,
            event_argument_piids=argument_piids,
            event_arguments_truncated=(argument_count is not None and argument_count > _MAX_LOGGED_PROPERTY_IDS),
        )

    return _MqttMessageSummary(method="other", message_id=message_id)


def _property_updates(payload: bytes, expected_did: str) -> PropertyUpdates:
    try:
        message = json.loads(payload)
    except UnicodeDecodeError, json.JSONDecodeError:
        return {}

    if not isinstance(message, dict):
        return {}

    data = message.get("data")
    if not isinstance(data, dict) or data.get("method") != "properties_changed":
        return {}

    message_did = data.get("did")
    if message_did is None:
        message_did = message.get("did")
    if message_did is not None and str(message_did) != expected_did:
        return {}

    params = data.get("params")
    if not isinstance(params, list):
        return {}

    updates: PropertyUpdates = {}
    for item in params:
        if not isinstance(item, dict):
            continue
        siid = item.get("siid")
        piid = item.get("piid")
        if (
            not isinstance(siid, int)
            or isinstance(siid, bool)
            or not isinstance(piid, int)
            or isinstance(piid, bool)
            or (siid, piid) not in PROPERTY_DEFINITIONS
            or "value" not in item
        ):
            continue

        value = item["value"]
        if value is not None and not isinstance(value, (str, int, float, bool)):
            continue
        if item.get("code", 0) != 0:
            continue
        updates[(siid, piid)] = value
    return updates


def create_mqtt_ssl_context() -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cafile=str(_MQTT_ROOT_CA))
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    return context


class MovaMqttClient:
    """Connect to MOVA MQTT and deliver property updates for this device."""

    def __init__(
        self,
        *,
        uid: str | None,
        get_access_token: Callable[[], Awaitable[str | None]],
        did: str | None,
        master_uid: str | None,
        model: str | None,
        region: str,
        region_url: Any,
        bind_domain: str | None,
        ssl_context: ssl.SSLContext,
        on_properties_changed: Callable[[PropertyUpdates], None],
        on_connection_changed: Callable[[bool], None] | None = None,
        on_message_received: Callable[[], None] | None = None,
    ) -> None:
        self._uid = uid
        self._get_access_token = get_access_token
        self._did = did
        self._master_uid = master_uid
        self._model = model
        self._region = region
        self._region_url = region_url
        self._bind_domain = bind_domain
        self._ssl_context = ssl_context
        self._on_properties_changed = on_properties_changed
        self._on_connection_changed = on_connection_changed
        self._on_message_received = on_message_received

    async def async_run(self) -> None:
        if self._region not in BASE_URLS:
            _LOGGER.debug("MOVA MQTT probe skipped: unsupported account region")
            return

        if not all(
            (
                self._uid,
                self._did,
                self._master_uid,
                self._model,
                self._region,
            )
        ):
            _LOGGER.debug("MOVA MQTT probe skipped: required account/device metadata missing")
            return

        topic_segments = (
            self._did,
            self._master_uid,
            self._model,
            self._region,
        )
        if any(not segment or any(char in segment for char in "/+#") for segment in topic_segments):
            _LOGGER.debug("MOVA MQTT probe skipped: invalid device topic metadata")
            return

        self._notify_connection_changed(False)
        candidates = [
            _MqttEndpoint(
                host=f"app.mt.{self._region}.iot.mova-tech.com",
                port=_MQTT_PORT,
            ),
            _parse_endpoint(self._bind_domain, self._region),
            _parse_endpoint(self._region_url, self._region),
        ]
        endpoints = list(dict.fromkeys(item for item in candidates if item is not None))
        _LOGGER.debug(
            "MOVA MQTT broker candidates: %s",
            tuple(f"{endpoint.host}:{endpoint.port}" for endpoint in endpoints),
        )
        topic = f"/status/{self._did}/{self._master_uid}/{self._model}/{self._region}/"
        reconnect_delay = _RECONNECT_DELAY_SECONDS
        while True:
            access_token = await self._get_access_token()
            if not access_token:
                _LOGGER.debug("MOVA MQTT listener waiting for a valid access token")
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, _MAX_RECONNECT_DELAY_SECONDS)
                continue

            verified_endpoints: list[_MqttEndpoint] = []
            for endpoint in endpoints:
                if await self._verify_tls(endpoint):
                    verified_endpoints.append(endpoint)

            if not verified_endpoints:
                _LOGGER.debug("MOVA MQTT listener found no TLS-verified broker endpoint")
            else:
                for endpoint in verified_endpoints:
                    try:
                        await self._listen(endpoint, topic, access_token)
                    except (TimeoutError, aiomqtt.MqttError, OSError, ssl.SSLError) as err:
                        _LOGGER.debug(
                            "MOVA MQTT connection failed: host=%s port=%s error=%s detail=%s",
                            endpoint.host,
                            endpoint.port,
                            type(err).__name__,
                            err,
                        )
                    else:
                        break

            await asyncio.sleep(reconnect_delay)
            reconnect_delay = min(reconnect_delay * 2, _MAX_RECONNECT_DELAY_SECONDS)

    async def _verify_tls(self, endpoint: _MqttEndpoint) -> bool:
        writer: asyncio.StreamWriter | None = None
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(
                    endpoint.host,
                    endpoint.port,
                    ssl=self._ssl_context,
                    server_hostname=endpoint.host,
                ),
                timeout=_TLS_TIMEOUT_SECONDS,
            )
        except (TimeoutError, OSError, ssl.SSLError) as err:
            error = err.verify_message if isinstance(err, ssl.SSLCertVerificationError) else type(err).__name__
            _LOGGER.debug(
                "MOVA MQTT TLS verification failed: host=%s port=%s error=%s",
                endpoint.host,
                endpoint.port,
                error,
            )
            return False
        finally:
            if writer is not None:
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass

        _LOGGER.debug(
            "MOVA MQTT TLS certificate verified: host=%s port=%s",
            endpoint.host,
            endpoint.port,
        )
        return True

    async def _listen(self, endpoint: _MqttEndpoint, topic: str, access_token: str) -> None:
        client_id = f"p_{self._master_uid}_{secrets.token_hex(4)}_{endpoint.host.split('.', 1)[0]}"
        async with aiomqtt.Client(
            hostname=endpoint.host,
            port=endpoint.port,
            identifier=client_id,
            username=self._uid,
            password=access_token,
            tls_context=self._ssl_context,
            timeout=_MQTT_TIMEOUT_SECONDS,
            keepalive=30,
        ) as client:
            self._notify_connection_changed(True)
            try:
                _LOGGER.debug(
                    "MOVA MQTT connected: host=%s port=%s",
                    endpoint.host,
                    endpoint.port,
                )
                await client.subscribe(topic, qos=0)
                _LOGGER.debug(
                    "MOVA MQTT subscribed: host=%s port=%s qos=0",
                    endpoint.host,
                    endpoint.port,
                )
                async for message in client.messages:
                    summary = _message_summary(message.payload)
                    property_updates = _property_updates(message.payload, str(self._did))
                    if property_updates:
                        self._on_properties_changed(property_updates)
                    if self._on_message_received is not None:
                        self._on_message_received()
                    _LOGGER.debug(
                        "MOVA MQTT message received: qos=%s retain=%s mid=%s mova_message_id=%s payload_bytes=%s method=%s property_count=%s property_ids=%s property_keys=%s event_siid=%s event_eiid=%s event_argument_count=%s event_argument_piids=%s event_arguments_truncated=%s",
                        message.qos,
                        message.retain,
                        message.mid,
                        summary.message_id,
                        len(message.payload),
                        summary.method,
                        summary.property_count if summary.property_count is not None else "unknown",
                        summary.property_ids,
                        summary.property_keys,
                        summary.event_siid,
                        summary.event_eiid,
                        summary.event_argument_count if summary.event_argument_count is not None else "unknown",
                        summary.event_argument_piids,
                        summary.event_arguments_truncated,
                    )
                _LOGGER.debug(
                    "MOVA MQTT message stream ended: host=%s port=%s",
                    endpoint.host,
                    endpoint.port,
                )
            finally:
                self._notify_connection_changed(False)

    def _notify_connection_changed(self, connected: bool) -> None:
        if self._on_connection_changed is not None:
            self._on_connection_changed(connected)
