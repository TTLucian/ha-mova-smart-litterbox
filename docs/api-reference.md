# MOVA Litter Box Cloud API Reference

Reverse-engineered from the MOVAhome Android app (`com.dreame.movahome`).

## Server

Base URL: `https://{region}.iot.mova-tech.com:13267`

Known regions: `eu`, `cn`, `us`, `sg`, `in`, `ru`, `kr`

## Authentication

### Credentials

| Parameter | Value |
|-----------|-------|
| Basic Auth | `mova_app:V7KoChLW8vHACqGb` |
| Tenant ID | `000002` |
| Password salt | `RAylYC%fmSKp7%Tq` |
| Request sign salt | `gigxlmqwZ]7oWZUF` |

Both salts are hardcoded in `libdreame-lib.so` (offsets `0xa51e2` and `0xa51d1`).

### Password Hashing

```
hash = MD5(plaintext_password + "RAylYC%fmSKp7%Tq")
```

### Request Signing

```
sign = MD5(sorted_key=value_pairs + "gigxlmqwZ]7oWZUF")
```

Sort body parameters alphabetically by key (excluding `sign`), concatenate as `key1=value1&key2=value2&...`, append the salt, MD5 the result.

### Login

```
POST /dreame-auth/oauth/token
Content-Type: application/x-www-form-urlencoded
Authorization: Basic bW92YV9hcHA6VjdLb0NoTFc4dkhBQ3FHYg==
tenant-id: 000002

grant_type=password&scope=all&platform=ANDROID&type=account&username={email}&password={hash}&country={country}&lang=en
```

Response:
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "expires_in": 7200,
  "uid": "{uid}",
  "region": "eu",
  "country": "PL"
}
```

Access token expires in 2 hours. Refresh token lasts ~90 days.

### Token Refresh

```
POST /dreame-auth/oauth/token
Content-Type: application/x-www-form-urlencoded

grant_type=refresh_token&refresh_token={token}
```

### Request Headers

All authenticated requests need:

```
authorization: Basic bW92YV9hcHA6VjdLb0NoTFc4dkhBQ3FHYg==
dreame-auth: {access_token}
tenant-id: 000002
content-type: application/json; charset=utf-8
```

## Device Control (MIoT Protocol)

### Get Properties

```
POST /dreame-iot-com-20000/device/sendCommand

{
  "data": {
    "did": "{device_did}",
    "from": "",
    "id": 1,
    "method": "get_properties",
    "params": [
      {"did": "{device_did}", "siid": 3, "piid": 1}
    ]
  },
  "did": "{device_did}",
  "id": 1,
  "timestamp": 1774199293273
}
```

Response:
```json
{
  "code": 0,
  "data": {
    "result": [
      {"siid": 3, "piid": 1, "code": 0, "value": 0}
    ]
  }
}
```

Result codes: `0` = success, `-4001` = property doesn't exist, `-4003` = device offline.

### Set Properties

Same endpoint, method `set_properties`:
```json
{
  "data": {
    "method": "set_properties",
    "params": [
      {"did": "{device_did}", "siid": 3, "piid": 1, "value": 1}
    ]
  }
}
```

## Pet & Health Endpoints

All under base path `/mova/mova-pet/mova-pet-cat-litter/`.

### Device Info

```
POST /deviceInfo/query
{"did": "{device_did}", "uid": "{uid}", "sign": "...", "timestamp": ...}
```

Returns: `model`, `customName`, `mac`, `sn`, `curVersion`, `timeZone`

### Pet Info

```
POST /userPet/info
{"deviceFlag": 0, "did": "{device_did}", "uid": "{uid}", "sign": "...", "timestamp": ...}
```

Returns `petInfos` array:
```json
{
  "id": 1002,
  "nickName": "Whiskers",
  "varietyName": "Maine Coon",
  "sex": 0,
  "sterilization": 2,
  "birthDate": "2016-03-19",
  "weight": 6100,
  "petAvatar": "https://..."
}
```

### Visit Summary

```
GET /visitToilet/currentInfo?date={date}&zone={timezone}&did={device_did}&uid={uid}
```

Returns:
```json
{
  "toiletsCount": 7,
  "durationAvg": 84048.0,
  "toiletDifferenceCount": 3,
  "currentCountList": [
    {"petId": 1001, "petName": "Mittens", "toiletsCount": 5}
  ],
  "yesterdayCountList": [
    {"petId": 1001, "petName": "Mittens", "toiletsCount": 4}
  ]
}
```

Note: `durationAvg` is in milliseconds.

### Visit Details (paginated)

```
POST /visitToilet/detail
{
  "all": true,
  "date": "{date}",
  "did": "{device_did}",
  "filterType": 0,
  "pageNo": 1,
  "pageSize": 20,
  "petId": "",
  "uid": "{uid}",
  "unknown": false,
  "zone": "{timezone}"
}
```

Returns `toiletDetailInfoRespList` array:
```json
{
  "id": 3702168,
  "petId": 1002,
  "nickName": "Whiskers",
  "weight": 6117,
  "timeDuration": 105251,
  "startTimestamp": "{datetime}",
  "eventType": 1,
  "operationType": 0,
  "pissOrPoop": 2
}
```

| Field | Values |
|-------|--------|
| `eventType` | 1 = cat visit, 2 = cleaning cycle, 10 = other |
| `operationType` | 0 = normal, 2 = system |
| `pissOrPoop` | 0 = unknown, 2 = poop |
| `weight` | Grams |
| `timeDuration` | Milliseconds |

### Consumables

```
POST /consumeMaterial/getMaterialRemainDays?did={device_did}
{"did": "{device_did}", "uid": "{uid}", "sign": "...", "timestamp": ...}
```

Returns array of `{materialType, remainDays}`. Known types: 1, 2, 3 (exact mapping TBD).
For the `q2504` model, `materialType: 1` is exposed as Deodorizing Liquid; raw `remainDays: 0` corresponds to the app state Sufficient. `materialType: 2` is the Air Purification Filter remaining-day value. `materialType: 3` is treated as a duplicate alias of type 2 because it reports the same value, so only one filter entity is created. The app's Refilled action has not been captured, so no normal refill control is exposed.

The app schema provides a destructive factory-reset action at `siid 5`, `aiid 2`, with input `[{"piid": 2, "value": 0}]`. It is available only through the guarded `ha_mova_smart_litterbox.factory_reset` service and requires `confirm: true`. Auto firmware update and weight units are user-device data settings, not MIoT properties. The app reads/writes them through `/dreame-user-iot/iotuserdata/getDeviceData` and `/dreame-user-iot/iotuserdata/setDeviceData`: `prop.s_auto_upgrade` uses `"1"`/`"0"`, and `prop.s_weightUnit` uses `"kg"`/`"pound"`. They are exposed as normal configuration entities. The app's Refilled flow performs no network reset request; it is a user acknowledgement while the physical device state clears the warning.

### Other Endpoints

| Endpoint | Description |
|----------|-------------|
| `POST /visitToilet/info` | Visit details filtered by pet IDs |
| `POST /visitToilet/queryToiletStatus` | Per-pet toilet health status |
| `POST /visitToilet/abnormal` | Abnormal visit alerts |
| `POST /userPet/getAbnormalCollection` | Health abnormalities |
| `POST /noticeSwitch/query` | Notification preferences |
| `POST /userPet/getAbnormalCollection` | Raw pet/device abnormality collection |

## Device List

```
POST /dreame-user-iot/iotuserbind/device/listV4
{
  "current": 1,
  "size": 200,
  "lang": "en",
  "sharedStatus": 1,
  "sign": "...",
  "timestamp": ...
}
```

Returns `data.page.records` array with device objects including `did`, `model`, `mac`, `ver`, `customName`, `bindDomain`.

## MQTT live property updates

Real-time updates use MQTT over TLS. The MOVA app selects `app.mt.<region>.iot.mova-tech.com:19974`; regional discovery and the device list may return another MOVA hostname, such as the device's `bindDomain`.

EU endpoint: `20000.mt.eu.iot.mova-tech.com:19974`

Regional endpoint discovery: `GET /dreame-user-iot/iotmqttdomain/v2/list?region=eu&qrCodePair=false`. The response's `data.regionUrl` contains the broker host and port. The device-list response may also include the selected device's `bindDomain`.

The integration discovers broker endpoints during setup, validates TLS with the bundled MOVA/Dreame root CA and hostname verification, then authenticates with the MOVA account UID and current access token. Certificate loading is run in Home Assistant's executor so it does not block the event loop. It subscribes only to `/status/<did>/<masterUid>/<model>/<region>/` for the configured device, applies recognized `properties_changed` values to coordinator state immediately, and reconnects with backoff if the connection ends. Property `3.13` is mapped to a **Manual Air Purification** momentary button; the app's Air Purification action has been observed to toggle this property. It has not been confirmed to invoke manual litter cleaning. Property `3.14` is mapped to **Manual Deodorizing**. The observed device status values `1` and `5`, and active values of either button property, temporarily make the action buttons unavailable; they become available again when telemetry returns to idle. The deodorizing spray duration is controlled separately by property `3.18`. MQTT is receive-only; it does not publish commands.

Diagnostic sensors expose the raw values for `2.6`, `2.9`, `2.10`, and `3.2`, plus `2.11` as **Additional Warning Mask**. Property `2.11` is treated as a raw integer bitmask; individual warning flags are not mapped yet. Property `3.7` is the writable Cleaning Schedule, encoded as concatenated three-byte entries `[enabled+weekday bits][hour hex][minute hex]`; bits 0-6 are Monday-Sunday and bit 7 enables the entry. Property `3.12` is the **Litter Type** select, with `0` = Clay litter and `1` = Tofu litter. Property `3.17` is mapped to the writable **Air Purification Mode** select with Quick, Standard, and Long options, sending `6`, `18`, and `36`; write acceptance has been confirmed. Property `3.19` is mapped to **DND Fresh Air** (`0` = off, `1` = on) and exposed as the experimental **DND Fresh Air Test** switch, which writes integer `0`/`1`. Property `3.21` is polled as an experimental **Leveling Angle** property. Its test select maps `3000` Far left, `2000` Left, `700` Slightly left, `0` Level, `-700` Slightly right, `-2000` Right, and `-3000` Far right; the mapping and writability require device verification. The API checks per-property result codes and reports rejected writes as errors.

### Observed app actions and undocumented values

The app exposes actions whose command definitions are not present in the available API schema. The following are observed results, not proof of the underlying command, and do not mean the integration can invoke the app-only actions:

| App action or property | Observed value | Current interpretation |
| ---------------------- | -------------- | ---------------------- |
| Air Purification       | `3.13 = 1`     | Manual air purification; exposed as a button |
| Manual Clean           | Action `3.1`, no args | Confirmed; starts cleaning |
| Empty                  | Action `3.2`, no args | Confirmed; starts emptying |
| Main Level             | Action `3.3`, no args | Confirmed; starts the main-screen Level action |
| Smoothing              | Actions `3.7`-`3.12`, no args | Level movement observed; exact direction/strength mapping is unconfirmed |

Property `2.1` maps `0` = idle, `1` = cleaning, `2` = cleaning paused, `3` = emptying, `4` = emptying paused, `5` = leveling, `6` = leveling paused, `7` = canceling cleaning, `8` = canceling emptying, `9` = canceling leveling, `10`-`16` = error, `17` = ventilating, and `18` = safety escape mode. Some additional state labels remain to be observed directly on the device. Error code `2.2 = 4` is exposed as `drum movement blocked`, based on an observed blocked drum; the exact physical cause/mechanism is not confirmed.

Confirmed no-argument actions are exposed as buttons: `3.1` Manual Clean, `3.2` Empty, `3.3` Level, `3.4` Cancel, `3.5` Pause, and `3.6` Continue. Cancel is available during active or paused operation, Pause only during cleaning/emptying/leveling states, and Continue only during paused states. Actions `3.7`-`3.12` produce Level movement, but the mapping to the six Smoothing Settings is unconfirmed.

Property `3.17` has reported `6` = Air Purification - quick, `18` = standard, and `36` = long; the integration exposes the writable Air Purification Mode select. Property `3.19` has reported `0` = DND Fresh Air off and `1` = on; its experimental test switch remains unverified. Property `3.20` (**DND Fresh Air Schedule**) has been observed as the DND Fresh Air schedule. Both schedule sensors decode five-byte slots formatted `[enabled][start_hour][start_min][end_hour][end_min]`; `FF` means enabled and `7F` disabled. This flag-first order differs from an earlier description that placed `enabled` last, but it matches that description's example: `FF0600080CFF13000700FF16000100` decodes to enabled 06:00-08:12, 19:00-07:00, and 22:00-01:00. Each schedule has an interval selector, start/end Time entities, and a slot-enabled switch. Editing a selected slot preserves all other slots. The DND feature switch (`3.5`) is independent of the schedule-slot enabled switch. Raw hex editors can add or remove slots. Property `3.6` write acceptance is confirmed. Property `3.20` is writable, and both schedule properties provide configuration controls plus read-only decoded Info sensors. The `3.20` meaning and encoding are observational, not confirmed by a published API schema.

After a property write is accepted by the API, its Home Assistant state is updated optimistically. MQTT updates and the regular 60-second REST refresh reconcile that state with device telemetry; a REST refresh already in flight cannot overwrite a newer write or MQTT update. A device-side rejection not reported by the API may remain optimistic until telemetry reports the actual value. The Device Time sensor converts the device's Unix timestamp to a UTC `HH:MM` state and retains the original number in `raw_timestamp` plus the full value in `utc_timestamp`. The existing 60-second REST coordinator refresh remains enabled as a backup and for data not observed on MQTT, including pet, visit, and consumable information. The MQTT listener runs as a Home Assistant background task and does not hold up startup.

Each coordinator refresh also requests `/mova/mova-pet/mova-pet-cat-litter/userPet/getAbnormalCollection` with `{did, model, timestamp}`. The raw `data` response is stored in coordinator state for schema discovery. DEBUG logs report only collection type and recursive keys/types/list lengths, while Download Diagnostics includes the schema under `payload_schemas.abnormalities`; personal payload values are not exposed by this probe's schema logging. Endpoint failure is isolated from the rest of the refresh and retains the previous value.

The **MOVA MQTT Broker Connection** diagnostic binary sensor reports the Home Assistant listener's connection to the MOVA broker and includes the last message time as an attribute; it does not assert that the litterbox itself is connected. **MOVA Device Reachability** is based on the REST MIoT property probe: an acknowledged property response means reachable, while MOVA timeout `80001` or device-offline property results `-4003` mean unreachable. Other failed or inconclusive probes produce an unknown state. A successful REST probe is a cloud reachability check, not direct proof of the device's MQTT session.

At DEBUG level, MQTT logs include candidate/verified brokers, the exact subscription topic, message topic/QoS/retain/message ID/size, parsed property coordinates and mapped keys, event service/event/argument IDs, and raw payload. Payloads and topics may contain personal identifiers or pet/visit data; redact them before sharing. MQTT credentials are never logged. Raw payload and topic logging must be removed or redacted before release. The app-selected host and the API's `bindDomain` may differ, so the integration tries only verified MOVA regional endpoints.
