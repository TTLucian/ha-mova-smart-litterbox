from dataclasses import dataclass
from datetime import time
from typing import Any


@dataclass(frozen=True)
class ScheduleInterval:
    enabled: bool
    start: time
    end: time


@dataclass(frozen=True)
class ScheduleDefinition:
    siid: int
    piid: int
    key: str
    name: str
    experimental: bool = False
    max_intervals: int = 10

    @property
    def coordinate(self) -> tuple[int, int]:
        return (self.siid, self.piid)


SCHEDULE_DEFINITIONS = (
    ScheduleDefinition(3, 6, "dnd_schedule", "DND Schedule"),
    ScheduleDefinition(
        3,
        20,
        "dnd_fresh_air_schedule",
        "DND Fresh Air Schedule",
        max_intervals=3,
    ),
)


def parse_schedule(
    value: Any,
) -> tuple[list[ScheduleInterval] | None, str | None]:
    if not isinstance(value, str):
        return None, "Schedule value is not a hex string"
    if not value:
        return [], None
    if len(value) % 10:
        return None, "Schedule hex must contain complete five-byte intervals"
    if any(character not in "0123456789abcdefABCDEF" for character in value):
        return None, "Schedule contains non-hex characters"

    intervals: list[ScheduleInterval] = []
    for offset in range(0, len(value), 10):
        slot = value[offset : offset + 10]
        enabled_flag = slot[0:2].upper()
        if enabled_flag not in {"FF", "7F"}:
            return None, f"Unsupported enabled flag {enabled_flag}"
        start_hour, start_minute, end_hour, end_minute = (int(slot[index : index + 2], 16) for index in (2, 4, 6, 8))
        if start_hour > 23 or end_hour > 23:
            return None, "Schedule hour must be between 00 and 23"
        if start_minute > 59 or end_minute > 59:
            return None, "Schedule minute must be between 00 and 59"
        intervals.append(
            ScheduleInterval(
                enabled=enabled_flag == "FF",
                start=time(start_hour, start_minute),
                end=time(end_hour, end_minute),
            )
        )
    return intervals, None


def encode_schedule(intervals: list[ScheduleInterval]) -> str:
    return "".join(
        f"{'FF' if interval.enabled else '7F'}"
        f"{interval.start.hour:02X}{interval.start.minute:02X}"
        f"{interval.end.hour:02X}{interval.end.minute:02X}"
        for interval in intervals
    )


def format_schedule(value: Any) -> tuple[str | None, str | None]:
    intervals, error = parse_schedule(value)
    if error is not None or intervals is None:
        return None, error
    if not intervals:
        return "No intervals", None
    display = [
        f"{'Enabled' if interval.enabled else 'Disabled'} {interval.start:%H:%M}-{interval.end:%H:%M}"
        for interval in intervals
    ]
    return "; ".join(display), None


def schedule_value_error(value: str, *, allow_empty: bool = False) -> str | None:
    if not value and not allow_empty:
        return "enter at least one five-byte interval"
    _, error = parse_schedule(value)
    return error
