from homeassistant.const import Platform

DOMAIN = "ha_mova_smart_litterbox"

PASSWORD_SALT = "RAylYC%fmSKp7%Tq"
SIGN_SALT = "gigxlmqwZ]7oWZUF"

BASE_URLS = {
    "eu": "https://eu.iot.mova-tech.com:13267",
    "cn": "https://cn.iot.mova-tech.com:13267",
    "us": "https://us.iot.mova-tech.com:13267",
    "sg": "https://sg.iot.mova-tech.com:13267",
    "in": "https://in.iot.mova-tech.com:13267",
    "ru": "https://ru.iot.mova-tech.com:13267",
    "kr": "https://kr.iot.mova-tech.com:13267",
}

EU_COUNTRY_CODES = frozenset(
    {
        "AD",
        "AL",
        "AT",
        "AX",
        "BA",
        "BE",
        "BG",
        "BY",
        "CH",
        "CY",
        "CZ",
        "DE",
        "DK",
        "EA",
        "EE",
        "ES",
        "FI",
        "FO",
        "FR",
        "GB",
        "GF",
        "GG",
        "GI",
        "GR",
        "HR",
        "HU",
        "IE",
        "IM",
        "IS",
        "IT",
        "JE",
        "LI",
        "LT",
        "LU",
        "LV",
        "MC",
        "MD",
        "ME",
        "MF",
        "MK",
        "MT",
        "NL",
        "NO",
        "PL",
        "PT",
        "RO",
        "RS",
        "SE",
        "SI",
        "SJ",
        "SK",
        "SM",
        "UA",
        "VA",
        "XK",
    }
)
US_COUNTRY_CODES = frozenset(
    {
        "AG",
        "AI",
        "AR",
        "AW",
        "BB",
        "BL",
        "BM",
        "BO",
        "BQ",
        "BR",
        "BS",
        "BZ",
        "CA",
        "CL",
        "CO",
        "CR",
        "CW",
        "DM",
        "DO",
        "EC",
        "FK",
        "GD",
        "GL",
        "GP",
        "GS",
        "GT",
        "GY",
        "HN",
        "HT",
        "JM",
        "KN",
        "KY",
        "LC",
        "MQ",
        "MS",
        "MX",
        "NI",
        "PA",
        "PE",
        "PM",
        "PR",
        "PY",
        "SR",
        "SV",
        "TC",
        "TT",
        "UM",
        "US",
        "UY",
        "VC",
        "VE",
        "VG",
        "VI",
    }
)
SG_COUNTRY_CODES = frozenset(
    {
        "AC",
        "AE",
        "AF",
        "AM",
        "AO",
        "AS",
        "AU",
        "AZ",
        "BD",
        "BF",
        "BH",
        "BI",
        "BJ",
        "BN",
        "BT",
        "BV",
        "BW",
        "CC",
        "CD",
        "CF",
        "CG",
        "CI",
        "CK",
        "CM",
        "CV",
        "CX",
        "DG",
        "DJ",
        "DZ",
        "EG",
        "EH",
        "ER",
        "ET",
        "FJ",
        "FM",
        "GA",
        "GE",
        "GH",
        "GM",
        "GN",
        "GQ",
        "GU",
        "GW",
        "HK",
        "IC",
        "ID",
        "IL",
        "IN",
        "IO",
        "IQ",
        "JO",
        "JP",
        "KE",
        "KG",
        "KH",
        "KI",
        "KM",
        "KW",
        "KZ",
        "LA",
        "LB",
        "LK",
        "LR",
        "LS",
        "LY",
        "MA",
        "MG",
        "MH",
        "ML",
        "MM",
        "MN",
        "MO",
        "MP",
        "MR",
        "MU",
        "MV",
        "MW",
        "MY",
        "MZ",
        "NA",
        "NC",
        "NE",
        "NF",
        "NG",
        "NP",
        "NR",
        "NU",
        "NZ",
        "OM",
        "PF",
        "PG",
        "PH",
        "PK",
        "PN",
        "PS",
        "PW",
        "QA",
        "RE",
        "RW",
        "SA",
        "SB",
        "SC",
        "SD",
        "SG",
        "SH",
        "SL",
        "SN",
        "SO",
        "SS",
        "ST",
        "SZ",
        "TA",
        "TD",
        "TF",
        "TG",
        "TH",
        "TJ",
        "TK",
        "TL",
        "TM",
        "TN",
        "TO",
        "TR",
        "TV",
        "TW",
        "TZ",
        "UG",
        "UZ",
        "VN",
        "VU",
        "WF",
        "WS",
        "YE",
        "YT",
        "ZA",
        "ZM",
        "ZW",
    }
)

COUNTRY_REGION_MAP = {
    **{code: "eu" for code in EU_COUNTRY_CODES},
    **{code: "us" for code in US_COUNTRY_CODES},
    **{code: "sg" for code in SG_COUNTRY_CODES},
    "CN": "cn",
    "RU": "ru",
    "KR": "kr",
}
COUNTRY_CHOICES = {code: code for code in sorted(COUNTRY_REGION_MAP)}

DEFAULT_COUNTRY = "PL"
DEFAULT_REGION = "eu"

AUTH_HEADER_BASIC = "Basic bW92YV9hcHA6VjdLb0NoTFc4dkhBQ3FHYg=="
TENANT_ID = "000002"

ENDPOINT_AUTH_TOKEN = "/dreame-auth/oauth/token"
ENDPOINT_DEVICE_LIST = "/dreame-user-iot/iotuserbind/device/listV4"
ENDPOINT_MQTT_DOMAIN_LIST = "/dreame-user-iot/iotmqttdomain/v2/list"
ENDPOINT_SEND_COMMAND = "/dreame-iot-com-20000/device/sendCommand"
ENDPOINT_DEVICE_INFO = "/mova/mova-pet/mova-pet-cat-litter/deviceInfo/query"
ENDPOINT_PET_INFO = "/mova/mova-pet/mova-pet-cat-litter/userPet/info"
ENDPOINT_VISIT_SUMMARY = "/mova/mova-pet/mova-pet-cat-litter/visitToilet/currentInfo"
ENDPOINT_VISIT_DETAIL = "/mova/mova-pet/mova-pet-cat-litter/visitToilet/detail"
ENDPOINT_CONSUMABLES = "/mova/mova-pet/mova-pet-cat-litter/consumeMaterial/getMaterialRemainDays"
ENDPOINT_CONSUMABLE_SAVE = "/mova/mova-pet/mova-pet-cat-litter/consumeMaterial/save"
ENDPOINT_NOTICE_SWITCH_QUERY = "/mova/mova-pet/mova-pet-cat-litter/noticeSwitch/query"
ENDPOINT_NOTICE_SWITCH_SAVE = "/mova/mova-pet/mova-pet-cat-litter/noticeSwitch/save"
ENDPOINT_SMOOTH_GEAR_QUERY = "/mova/mova-pet/mova-pet-cat-litter/catLitter/smoothGear/queryList"
ENDPOINT_ABNORMALITIES = "/mova/mova-pet/mova-pet-cat-litter/userPet/getAbnormalCollection"
ENDPOINT_DEVICE_INFO_SAVE = "/mova/mova-pet/mova-pet-cat-litter/deviceInfo/save"
ENDPOINT_GET_DEVICE_DATA = "/dreame-user-iot/iotuserdata/getDeviceData"
ENDPOINT_SET_DEVICE_DATA = "/dreame-user-iot/iotuserdata/setDeviceData"
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_COUNTRY = "country"
CONF_DID = "did"
CONF_UID = "uid"
CONF_REGION = "region"
CONF_REFRESH_TOKEN = "refresh_token"

SCAN_INTERVAL_SECONDS = 60

DEVICE_STATUS_MAP = {
    0: "idle",
    1: "cleaning",
    2: "cleaning pause",
    3: "emptying",
    4: "emptying pause",
    5: "leveling",
    6: "leveling pause",
    7: "cleaning cancel",
    8: "emptying cancel",
    9: "leveling cancel",
    10: "error",
    11: "error",
    12: "error",
    13: "error",
    14: "error",
    15: "error",
    16: "error",
    17: "ventilating",
    18: "safety escape mode",
}

WARNING_CODE_MAP = {
    1: "Anti-pinch protection triggered",
    2: "Motor jammed",
    4: "Weighing protection in progress",
    8: "Ball bin is not installed",
    16: "Waste bin full",
    32: "Waste bin is not installed",
    64: "Pet toileting data needs attention",
    128: "Radar protection in progress",
    256: "Air purification filter needs replacement",
    512: "Deodorizing liquid low",
    1024: "IR detector blocked",
    2048: "Uneven litter surface detected",
    4096: "IR anti-pinch protection triggered",
    8192: "Check whether a pet entered the waste bin",
    16384: "Litter replenishment suggested",
}

ADDITIONAL_WARNING_CODE_MAP = {
    1: "Anti-pinch protection stopped operation",
    2: "Additional warning 2",
    4: "Additional warning 4",
}

FAULT_CODE_MAP = {
    1: "Motor error",
    2: "Hall sensor error",
    4: "RTC error",
    8: "Time error",
    16: "Weighing error",
    32: "TOF error",
    64: "Display panel error",
}

ACTION_COMPLETE_MAP = {
    -1: "none",
    0: "none",
    1: "empty complete",
    2: "level complete",
    3: "reset complete",
    4: "clean complete",
}

CLEANING_MODES = {
    0: "Auto",
    1: "Scheduled",
    2: "Manual",
}

CONSUMABLE_TYPE_MAP = {
    1: "Deodorizing Liquid",
    2: "Air Purification Filter",
}

CONSUMABLE_TYPE_ALIASES = {
    3: 2,
}

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.TEXT,
    Platform.TIME,
]

# MIoT property definitions: (siid, piid) -> (key, description, writable)
PROPERTY_DEFINITIONS = {
    # Service 1: Device Info
    (1, 4): ("firmware_version", "Firmware Version", False),
    (1, 5): ("serial_number", "Serial Number", False),
    # Service 2: Device Status
    (2, 1): ("device_status", "Device Status", False),
    (2, 2): ("warning_mask", "Warning Mask", False),
    (2, 3): ("warning_code", "Warning Code", False),
    (2, 4): ("cleared_warning_code", "Cleared Warning Code", False),
    (2, 5): ("timestamp", "Timestamp", False),
    (2, 6): ("fault_mask", "Fault Mask", False),
    (2, 7): ("fault_code", "Fault Code", False),
    (2, 8): ("cleared_fault_code", "Cleared Fault Code", False),
    (2, 9): ("action_complete", "Action Complete", False),
    (2, 10): ("disturbance_state", "Disturbance State", False),
    (2, 11): ("additional_warning_mask", "Additional Warning Mask", False),
    # Service 3: Settings
    (3, 1): ("cleaning_mode", "Cleaning Mode", True),
    (3, 2): ("deep_clean_mode", "Deep Clean Mode", False),
    (3, 4): ("soft_stool_mode", "Soft Stool Mode", True),
    (3, 5): ("dnd_mode", "Do Not Disturb", True),
    (3, 6): ("dnd_schedule", "DND Schedule", True),
    (3, 7): ("cleaning_schedule", "Cleaning Schedule", True),
    (3, 8): ("child_mode", "Child Mode", True),
    (3, 9): ("key_light", "Key Light", True),
    (3, 10): ("key_tone", "Key Tone", True),
    (3, 11): ("delay_cleaning", "Delay Cleaning", True),
    (3, 12): ("litter_type", "Litter Type", True),
    (3, 13): ("fresh_air_open", "Fresh Air", True),
    (3, 14): ("deodorizing_liquid_open", "Deodorizing Liquid", True),
    (3, 15): (
        "auto_open_after_cleaning",
        "Auto Fresh Air After Cleaning",
        True,
    ),
    (3, 16): (
        "auto_spray_after_cleaning",
        "Auto Spray After Cleaning",
        True,
    ),
    (3, 17): ("ventilation_duration", "Ventilation Duration", True),
    (3, 18): ("spraying_duration", "Spraying Duration", True),
    (3, 19): ("fresh_air_night_mode", "DND Fresh Air Mode", True),
    (3, 20): ("fresh_air_night_schedule", "DND Fresh Air Schedule", True),
    (3, 21): ("smoothing_angle", "Smoothing Angle", True),
}

LEVELING_ANGLES = {
    3000: "Far left",
    2000: "Left",
    700: "Slightly left",
    0: "Level",
    -700: "Slightly right",
    -2000: "Right",
    -3000: "Far right",
}

READABLE_PROPERTIES = list(PROPERTY_DEFINITIONS.keys())
WRITABLE_PROPERTIES = [k for k, v in PROPERTY_DEFINITIONS.items() if v[2]]

UNKNOWN_PROPERTY_COORDINATES = [
    (2, 3),
    (2, 4),
    (2, 6),
    (2, 7),
    (2, 8),
    (2, 9),
    (2, 10),
    (2, 11),
    (3, 2),
]

LITTER_TYPES = {
    0: "Clay litter",
    1: "Tofu litter",
}

# Experimental controls; writes may be rejected because these are not confirmed writable.
EXPERIMENTAL_SWITCH_PROPERTIES = [(3, 2)]
EXPERIMENTAL_TEXT_PROPERTIES: list[tuple[int, int]] = []

# Switches: writable boolean properties (0/1 toggle)
SWITCH_PROPERTIES = [
    (3, 4),  # soft_stool_mode
    (3, 5),  # dnd_mode
    (3, 8),  # child_mode
    (3, 9),  # key_light
    (3, 10),  # key_tone
    (3, 15),  # auto_air_purification
    (3, 16),  # deodorizing_auto_spray
    (3, 19),  # fresh_air_night_mode
]

SWITCH_ICONS = {
    (3, 4): "mdi:stomach",
    (3, 5): "mdi:moon-waning-crescent",
    (3, 8): "mdi:account-child",
    (3, 9): "mdi:lightbulb-outline",
    (3, 10): "mdi:volume-high",
    (3, 15): "mdi:air-purifier",
    (3, 16): "mdi:spray",
    (3, 19): "mdi:air-filter",
}
