from typing import Any

from .const import (
    ACTION_COMPLETE_MAP,
    ADDITIONAL_WARNING_CODE_MAP,
    FAULT_CODE_MAP,
    WARNING_CODE_MAP,
)


def decode_bitmask(value: Any, code_map: dict[int, str]) -> list[dict[str, int | str]]:
    if isinstance(value, bool) or not isinstance(value, int):
        return []
    return [{"code": code, "name": name} for code, name in code_map.items() if value & code]


def describe_alert_value(coordinate: tuple[int, int], value: Any) -> str | int | float | None:
    if value is None:
        return None
    if coordinate == (2, 9):
        if isinstance(value, int) and not isinstance(value, bool):
            return ACTION_COMPLETE_MAP.get(value, str(value))
        return str(value)
    if coordinate == (2, 10):
        if value in (0, "0"):
            return "normal"
        if value in (1, "1"):
            return "do not disturb"
        return str(value)
    if coordinate in {(2, 2), (2, 3), (2, 4)}:
        code_map = WARNING_CODE_MAP
    elif coordinate in {(2, 6), (2, 7), (2, 8)}:
        code_map = FAULT_CODE_MAP
    elif coordinate == (2, 11):
        code_map = ADDITIONAL_WARNING_CODE_MAP
    else:
        return value if isinstance(value, (str, int, float)) else str(value)

    codes = decode_bitmask(value, code_map)
    if codes:
        return "; ".join(str(item["name"]) for item in codes)
    if value == 0:
        return "none"
    return str(value)


def alert_attributes(coordinate: tuple[int, int], value: Any) -> dict[str, Any]:
    if coordinate in {(2, 2), (2, 3), (2, 4)}:
        code_map = WARNING_CODE_MAP
    elif coordinate in {(2, 6), (2, 7), (2, 8)}:
        code_map = FAULT_CODE_MAP
    elif coordinate == (2, 11):
        code_map = ADDITIONAL_WARNING_CODE_MAP
    else:
        return {}

    return {
        "raw_value": value,
        "active_codes": [item["code"] for item in decode_bitmask(value, code_map)],
        "active_alerts": [item["name"] for item in decode_bitmask(value, code_map)],
    }
