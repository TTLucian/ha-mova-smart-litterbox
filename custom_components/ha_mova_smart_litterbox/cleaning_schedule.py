from dataclasses import dataclass, replace
from datetime import time
from typing import Any

DAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


@dataclass(frozen=True)
class CleaningSchedule:
    enabled: bool
    weekdays: frozenset[int]
    at: time


def parse_cleaning_schedules(
    value: Any,
) -> tuple[list[CleaningSchedule] | None, str | None]:
    if not isinstance(value, str):
        return None, "Cleaning schedule value is not a hex string"
    if not value:
        return [], None
    if len(value) % 6:
        return None, "Cleaning schedule must contain complete three-byte entries"
    if any(character not in "0123456789abcdefABCDEF" for character in value):
        return None, "Cleaning schedule contains non-hex characters"

    schedules: list[CleaningSchedule] = []
    for offset in range(0, len(value), 6):
        entry = value[offset : offset + 6]
        day_flags = int(entry[0:2], 16)
        hour = int(entry[2:4], 16)
        minute = int(entry[4:6], 16)
        if hour > 23:
            return None, "Cleaning schedule hour must be between 00 and 23"
        if minute > 59:
            return None, "Cleaning schedule minute must be between 00 and 59"
        schedules.append(
            CleaningSchedule(
                enabled=bool(day_flags & 0x80),
                weekdays=frozenset(day_index for day_index in range(7) if day_flags & (1 << day_index)),
                at=time(hour, minute),
            )
        )
    return schedules, None


def encode_cleaning_schedules(schedules: list[CleaningSchedule]) -> str:
    encoded: list[str] = []
    for schedule in schedules:
        flags = (0x80 if schedule.enabled else 0) | sum(1 << day_index for day_index in schedule.weekdays)
        encoded.append(f"{flags:02X}{schedule.at.hour:02X}{schedule.at.minute:02X}")
    return "".join(encoded)


def format_cleaning_schedule(schedule: CleaningSchedule) -> str:
    if len(schedule.weekdays) == 7:
        days = "Every day"
    elif not schedule.weekdays:
        days = "No days selected"
    else:
        days = "/".join(DAYS[index][:3] for index in sorted(schedule.weekdays))
    return f"{days} at {schedule.at:%H:%M} ({'enabled' if schedule.enabled else 'disabled'})"


def with_weekday(schedule: CleaningSchedule, weekday: int, selected: bool) -> CleaningSchedule:
    weekdays = set(schedule.weekdays)
    if selected:
        weekdays.add(weekday)
    else:
        weekdays.discard(weekday)
    return replace(schedule, weekdays=frozenset(weekdays))
