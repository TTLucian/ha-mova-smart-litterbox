# MOVA Smart Litterbox - Home Assistant Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

Custom [Home Assistant](https://www.home-assistant.io/) integration for the MOVA MeowgicPod LB10 Prime self-cleaning smart litter box.

Reverse-engineered from the MOVAhome Android app.

## Supported Devices

| Model                      | Identifier              |
| -------------------------- | ----------------------- |
| MOVA MeowgicPod LB10 Prime | `mova.litterbox.q2504w` |

## Features

**Sensors:**

- Total visits today, yesterday comparison
- Average visit duration
- Per-pet: visit count (today + yesterday), weight (from scale), last visit details
- Pet photos as entity pictures
- Deodorizing liquid status and air-purification filter remaining days
- Device status, error code, and human-readable device time
- Firmware version, serial number
- MQTT broker connection and MOVA device reachability diagnostics

**Controls:**

- Cleaning mode (auto / scheduled / manual)
- Cleaning schedule interval, weekday, time, enabled, add, and delete controls
- Litter Type select (clay / tofu)
- Air Purification Mode select (quick / standard / long)
- Experimental Leveling Angle select (far left through far right)
- Delay cleaning (0-30 minutes)
- Deodorizing spray duration (seconds)
- Buttons: Manual Clean, Empty, Level, Cancel, Pause, Continue, Manual Air Purification, Manual Deodorizing
- DND and DND Fresh Air schedule interval/time/enabled controls
- Auto firmware update switch and Weight Unit select
- Experimental manual MIoT action service for testing candidate service/action IDs
- Switches: soft stool mode, DND mode, child mode, key light, key tone, auto air purification, deodorizing auto spray, plus experimental controls for unknown integer properties
- Diagnostic sensors for unknown properties, including live MQTT updates; an experimental text control is available for property 3.7

## Diagnostics

Home Assistant's **Download diagnostics** includes the device model and firmware, queried property values and result codes, and field/type schemas for pet, visit, and consumable responses. Credentials and personal payload values are omitted or redacted; device identifiers, serial numbers, custom names, pet identifiers, and the DND schedule are masked.

The integration also probes MOVA's raw abnormality collection during each refresh. The response schema is included in diagnostics and DEBUG logs, but payload values are deliberately not logged by that schema message. If the endpoint fails, the coordinator keeps using the previously received collection and the rest of the refresh continues.

## API Debug Logging

To see the requests sent to MOVA and the responses it returns, enable debug logging for the integration's logger in `configuration.yaml`:

```yaml
logger:
  default: warning
  logs:
    custom_components.ha_mova_smart_litterbox: debug
```

Restart Home Assistant after changing the logger configuration. The logs include the HTTP method, endpoint, request ID/MIoT operation summary, sanitized request parameters/body, response status, duration, result IDs/result codes, and sanitized JSON response. MQTT logs include the broker message ID and MOVA's internal message ID for correlation. Schedule values for properties `3.6` and `3.20` are redacted from API request/response logs. The integration discovers and connects to MQTT during setup, independently of DEBUG logging, and applies recognized device-property updates to Home Assistant entities as they arrive. The MQTT listener verifies the broker against the bundled MOVA/Dreame CA, checks the hostname, and never publishes. Certificate loading runs in Home Assistant's executor to avoid blocking its event loop. After a property write is accepted by the API, the integration updates the local entity state optimistically; MQTT or the regular 60-second REST poll reconciles it with device state. REST reads already in flight cannot overwrite a newer write or MQTT update. A device-side rejection that is not returned by the API may not be visible until MQTT or the next poll. **Manual Air Purification** and **Manual Deodorizing** are momentary buttons; they are unavailable while the device reports a known active action, to avoid overlapping commands. Set deodorizing duration with **Deodorizing Spray Duration**. REST polling remains enabled every 60 seconds as a backup and for pet, visit, and consumable data that has not been observed on MQTT. During development, MQTT DEBUG logs include candidate and verified brokers, the exact subscription topic, message topic/QoS/retain/message ID/size, parsed property coordinates and mapped keys, event service/event/argument IDs, and raw payload. Payloads may contain personal data, including account/device identifiers or pet and visit details. Keep debug logs private, redact them before sharing, and disable debug logging after troubleshooting. Raw MQTT payload and topic logging must be removed or redacted before release. MQTT account credentials are never logged. The full device-list response is omitted from logs. Authorization headers are not logged. Passwords, tokens, account/device/pet identifiers, names, photos, serial numbers, and the serial-number and DND-schedule property values are redacted from HTTP diagnostics. Other HTTP response values (which may include visit or pet data) can still be personal.
Two diagnostic binary sensors distinguish separate connectivity signals: **MOVA MQTT Broker Connection** reports whether Home Assistant's MQTT listener is connected to the broker; its `last_message_received` attribute shows the last message on this device's topic. **MOVA Device Reachability** reports whether the last REST property probe received a device response. It turns off for MOVA's device timeout/offline results (`80001` or all property results `-4003`), turns on when property results indicate a response, and is unknown if the probe cannot determine device reachability. MQTT broker connectivity alone does not mean the litterbox is online, and a quiet device topic does not by itself mean it is disconnected.

## Installation

### HACS (recommended)

1. Open HACS in Home Assistant
2. Click the three dots in the top right > Custom repositories
3. Add `https://github.com/TTLucian/ha-mova-smart-litterbox` as an Integration
4. Install "MOVA Smart Litterbox"
5. Restart Home Assistant

### Manual

Copy `custom_components/ha_mova_smart_litterbox/` to your Home Assistant `custom_components/` directory and restart.

## Configuration

Add via **Settings > Devices & Services > Add Integration > MOVA Smart Litterbox**.

> **Breaking rename:** Existing installations of the old
> `mova_litterbox` integration must remove that config entry before adding
> `ha_mova_smart_litterbox`. Home Assistant does not support changing an
> integration config entry's domain in place. The device's entity unique IDs
> are unchanged, so automations can usually be repaired by selecting the newly
> created entities.

| Field    | Description                                      |
| -------- | ------------------------------------------------ |
| Email    | Your MOVAhome account email                      |
| Password | Your MOVAhome account password                   |
| Country  | Your country (used for initial region detection) |

If your MOVAhome account uses Google sign-in, you must also set an email/password in the MOVAhome app under account settings.

## Device Property Reference

The litter box uses the MIoT protocol with service IDs (siid) and property IDs (piid), routed through Dreame's cloud.

### Service 1: Device Info

| piid | Name             | Type   | R/W |
| ---- | ---------------- | ------ | --- |
| 4    | Firmware version | string | R   |
| 5    | Serial number    | string | R   |

### Service 2: Device Status

| piid | Name          | Type | R/W | Values |
| ---- | ------------- | ---- | --- | ------ |
| 1    | Device status | int  | R   | 0 idle; 1 cleaning; 2 cleaning paused; 3 emptying; 4 emptying paused; 5 leveling; 6 leveling paused; 7 canceling cleaning; 8 canceling emptying; 9 canceling leveling; 10-16 error; 17 ventilating; 18 safety escape mode |
| 2    | Error code    | int  | R   | 0 = no error; 4 = drum movement blocked (observed; exact mechanism unknown) |
| 5    | Device time   | int  | R   | Exposed as `HH:MM`; raw epoch and full UTC timestamp are retained as attributes |
| 6    | Unknown       | int  | R   |        |
| 9    | Unknown       | int  | R   |        |
| 10   | Unknown       | int  | R   |        |
| 11   | Additional warning mask | int | R | Raw bitmask; individual flags not yet mapped |

### Service 3: Settings

| piid | Name                       | Type   | R/W | Values                              |
| ---- | -------------------------- | ------ | --- | ----------------------------------- |
| 1    | Cleaning mode              | int    | RW  | 0 = auto, 1 = scheduled, 2 = manual |
| 2    | Unknown                    | int    | R   |                                     |
| 4    | Soft stool mode            | int    | RW  | 0 = off, 1 = on                     |
| 5    | DND mode                   | int    | RW  | 0 = off, 1 = on                     |
| 6    | DND schedule               | hex    | RW  | See format below                    |
| 7    | Unknown                    | string | R   |                                     |
| 8    | Child mode                 | int    | RW  | 0 = off, 1 = on                     |
| 9    | Key light                  | int    | RW  | 0 = off, 1 = on                     |
| 10   | Key tone                   | int    | RW  | 0 = off, 1 = on                     |
| 11   | Delay cleaning             | int    | RW  | 0-30 minutes                        |
| 12   | Litter Type                | int    | RW  | 0 = clay, 1 = tofu                  |
| 13   | Manual Air Purification    | int    | RW  | Momentary action                    |
| 14   | Manual Deodorizing         | int    | RW  | Momentary action                    |
| 15   | Auto air purification      | int    | RW  | 0 = off, 1 = on                     |
| 16   | Deodorizing auto spray     | int    | RW  | 0 = off, 1 = on                     |
| 17   | Air Purification Mode      | int    | RW  | 6 = quick, 18 = standard, 36 = long |
| 18   | Deodorizing spray duration | int    | RW  | Seconds                             |
| 19   | DND Fresh Air              | int    | R*  | 0 = off, 1 = on (observed)          |
| 20   | DND Fresh Air schedule     | hex    | RW  | See format below                    |
| 21   | Leveling Angle             | int    | R*  | 3000, 2000, 700, 0, -700, -2000, -3000 |

### Consumables

The consumables response reports material types `1`, `2`, and `3`. On this model, type `1` is exposed as **Deodorizing Liquid** and the app currently shows its raw `0` value as **Sufficient**. Types `2` and `3` report the same remaining-day value and represent the same **Air Purification Filter**; type `3` is treated as an alias and only one filter entity is exposed. The endpoint/payload used by the app's **Refilled** action has not been identified, so it remains a developer-test candidate rather than a normal button.

### Cleaning Schedule

Property `3.7` stores concatenated three-byte schedule entries:

```text
[enabled + weekday bits] [hour as hex] [minute as hex]
```

Bits 0-6 represent Monday-Sunday and bit 7 enables the entry. Multiple entries are concatenated, for example `FF0307C51739` means every day at 03:07 plus Monday/Wednesday/Sunday at 23:57. Home Assistant exposes a read-only **Cleaning Schedule Info** summary, an interval selector, Monday-Sunday switches, a time control, an enabled switch, and Add/Delete buttons. The raw **Cleaning Schedule Hex** text entity remains available for advanced configuration.

### Diagnostic and Experimental Property Controls

The integration exposes diagnostic properties `2.6`, `2.9`, `2.10`, `3.2`, and `3.7`, and the raw **Additional Warning Mask** (`2.11`). **Air Purification Mode** (`3.17`) is a writable select with Quick, Standard, and Long options, corresponding to values `6`, `18`, and `36`. Property `3.12` is exposed as **Litter Type**, with `0` = Clay litter and `1` = Tofu litter. Property `3.19` is mapped to **DND Fresh Air** instead of an unknown-property sensor.

Property `3.21` is polled as **Leveling Angle**. An experimental **Leveling Angle Test** select maps `3000` = Far left, `2000` = Left, `700` = Slightly left, `0` = Level, `-700` = Slightly right, `-2000` = Right, and `-3000` = Far right. The mapping is a candidate for the app's smoothing settings and still requires device verification.

Experimental switches are provided for integer properties `3.2` and `3.19`; they send `0` or `1`. The `3.19` switch is named **DND Fresh Air Test**. Writes are checked for device-level result codes. `R*` means an experimental write control exists, but device acceptance is not confirmed.

### DND Schedule Encoding

The DND schedule (piid 3.6) and observed DND Fresh Air schedule (piid 3.20) are hex strings. Each time slot is 5 bytes:

```
[enabled] [start_hour] [start_min] [end_hour] [end_min]
```

`enabled`: `FF` = on, `7F` = off. Multiple entries are concatenated. For example, `FF173B0901` means enabled from 23:59 to 09:01; `7F00000800` means disabled from 00:00 to 08:00.

This observed byte order differs from an earlier description that placed `enabled` last. The earlier example `FF0600080CFF13000700FF16000100` decodes consistently with the flag first: enabled 06:00-08:12, enabled 19:00-07:00, and enabled 22:00-01:00. With `enabled` last, its first hour would be `FF` (255), which is not a valid time.

Property `3.20` is the writable **DND Fresh Air Schedule** and uses the same five-byte slot layout.

The **DND Schedule Info** and **DND Fresh Air Schedule Info** sensors are read-only summaries that show decoded intervals (for example, `Enabled 14:03-22:38`) and retain the original value in the `raw_value` state attribute. Each schedule has configuration controls: an interval selector, start/end Time entities, an enabled switch, and a raw **Hex** text entity. Editing a selected interval preserves every other interval. These interval switches affect the selected schedule slot only; **Do Not Disturb** (`3.5`) independently enables or disables the DND feature. Malformed slot data is shown as `Invalid schedule`, with the raw value and parse error available as attributes.

**DND Schedule Hex** and **DND Fresh Air Schedule Hex** are configuration text entities for properties `3.6` and `3.20`. Use them to add/remove intervals; the structured controls edit existing slots. Inputs are validated before sending. Both schedule properties are writable and the decoded Info sensors remain read-only.

Observed schedule samples:

| Property | Value | Interpretation |
| -------- | ----- | -------------- |
| `3.6` | `7F00000800` | Disabled, 00:00-08:00 |
| `3.6` | `7F173B0901` | Disabled, 23:59-09:01 |
| `3.6` | `FF173B0901` | Enabled, 23:59-09:01 |
| `3.6` | `FF00000800` | Enabled, 00:00-08:00 |
| `3.20` | `FF0E031200` | Enabled, 14:03-18:00 |
| `3.20` | `FF0E03120A` | Enabled, 14:03-18:10 |
| `3.20` | `FF0E031626` | Enabled, 14:03-22:38 |
| `3.20` | `7F0E031626` | Disabled, 14:03-22:38 |

Properties `3.6` and `3.20` are writable. Their decoded Info sensors are read-only.

### Observed App Actions and Unmapped Values

The app exposes controls whose command/property definitions are not available in the API reference. The table records observed outcomes; it does not imply the integration can invoke these app-only commands.

| App action or property | Observed device value | Current interpretation |
| ---------------------- | --------------------- | ---------------------- |
| Air Purification       | `3.13 = 1`            | Manual air purification; exposed as a button |
| Manual Clean           | Action `3.1`, no args | Starts cleaning; exposed as a button |
| Empty                  | Action `3.2`, no args | Starts emptying; exposed as a button |
| Main Level             | Action `3.3`, no args | Starts the main-screen Level action; exposed as a button |
| Smoothing              | Actions `3.7`-`3.12`, no args | Six directional/strength level commands observed; exact mapping to app choices is unconfirmed |
| `2.1` status           | `0`-`18` | Full observed/borrowed status labels are listed in Service 2; status 14 remains `error` |
| `2.2` error code       | `4` | Drum movement blocked; observed cause, exact mechanism unknown |
| `3.17`                 | `6`, `18`, `36`        | Air purification quick, standard, long; writable select exposed |
| `3.19`                 | `0`, `1`               | DND Fresh Air off, on |
| `3.20`                 | Hex schedule           | Observed DND Fresh Air schedule; see encoding above |
| `3.21`                 | Signed angle value     | Experimental leveling/smoothing angle |

### Confirmed Device Actions

Clean (`3.1`), Empty (`3.2`), and Level (`3.3`) are exposed as buttons and require no arguments. Cancel (`3.4`), Pause (`3.5`), and Continue (`3.6`) use state-specific availability.

| Action family | `siid` | `aiid` | `arguments` | Notes |
| ------------- | ------ | ------ | ----------- | ----- |
| Clean         | 3      | 1      | `[]` | Confirmed; button exposed |
| Empty         | 3      | 2      | `[]` | Confirmed; button exposed |
| Main Level    | 3      | 3      | `[]` | Confirmed; button exposed |
| Cancel | 3 | 4 | `[]` | Confirmed; available while cleaning, emptying, leveling, or paused |
| Pause | 3 | 5 | `[]` | Confirmed; available while cleaning, emptying, or leveling |
| Continue | 3 | 6 | `[]` | Confirmed; available only while an operation is paused |
| Smoothing     | 3      | 7-12   | `[]` | Level motion observed; exact direction/strength mapping unknown |

### App Settings

**Auto firmware update** and **Weight Unit** are not MIoT properties. The app stores them in MOVA's user-device data service:

- `prop.s_auto_upgrade`: `"1"` or `"0"`
- `prop.s_weightUnit`: `"kg"` or `"pound"`

The integration reads these through `/dreame-user-iot/iotuserdata/getDeviceData` and exposes them as read-only sensors.

The app schema provides a credible **Factory Reset** action: SIID `5`, AIID `2`, with `[{\"piid\": 2, \"value\": 0}]`. It is exposed only as the guarded `ha_mova_smart_litterbox.factory_reset` service, never as a normal button. It requires `confirm: true` and is destructive.

The **Refilled** action has no identified network reset endpoint, so it is not exposed.

## API Documentation

For full REST API details including authentication, endpoints, and visit data fields, see [docs/api-reference.md](docs/api-reference.md).

## Contributing

Contributions welcome. The meanings of properties `2.6`, `2.9`, `2.10`, `3.2`, and `3.7`, and the writability of experimental properties, remain unconfirmed. If you identify what they control in the MOVAhome app, please open an issue or PR.

## Disclaimer

This is an unofficial community project. It is not affiliated with, endorsed by, or supported by MOVA, Dreame Technology, or any of their subsidiaries. All product names, trademarks, and registered trademarks are property of their respective owners.

This integration was built for personal use and interoperability purposes under the principle that device owners should be able to access their own data and control their own devices. Use at your own risk.

## License

MIT
