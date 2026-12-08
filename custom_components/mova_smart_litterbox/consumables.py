from typing import Any, cast

from .const import CONSUMABLE_TYPE_ALIASES


def find_consumable(consumables: Any, material_type: int) -> dict[str, Any] | None:
    if not isinstance(consumables, list):
        return None

    matching: list[dict[str, Any]] = []
    for item in consumables:
        if not isinstance(item, dict):
            continue
        raw_type = item.get("materialType")
        canonical_type = (
            CONSUMABLE_TYPE_ALIASES.get(cast(int, raw_type), raw_type)
            if isinstance(raw_type, int) and not isinstance(raw_type, bool)
            else raw_type
        )
        if canonical_type == material_type:
            matching.append(item)
    if material_type == 2:
        for item in matching:
            if item.get("materialType") == 3:
                return item
    return matching[0] if matching else None
