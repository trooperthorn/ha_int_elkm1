"""ELK M1 protocol semantics that need care beyond a plain int/enum cast
(wire values that must stay single characters, symbol sets for alarm-state
classification)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

# ELK-M1 RS-232 ASCII Protocol v1.90, section 4.2.13.
ALARM_STATE_NO_ALARM = "0"
ALARM_STATE_ENTRANCE_DELAY = "1"
ALARM_STATE_ABORT_DELAY = "2"
ALARM_STATE_FULL_ALARM = frozenset("3456789:;<=>?@AB")
FIRE_ALARM_STATES = frozenset(("3", "A", "B"))
PANIC_ALARM_STATES = frozenset(("4", "5", "<"))
_NUMERIC_ERRORS = (TypeError, ValueError)

# ELK-M1 RS-232 ASCII Protocol v1.90, section 4.40.3.
FIRE_ZONE_DEFINITIONS = frozenset((10, 11, 12))
# Entry/exit and perimeter-instant zones count as door/window openings.
OPENING_ZONE_DEFINITIONS = frozenset((1, 2, 3))


def protocol_value(value: Any, default: str = "0") -> str:
    """Return an ELK enum's wire value without unsafe numeric coercion."""
    raw = getattr(value, "value", value)
    if isinstance(raw, str) and len(raw) == 1:
        return raw
    if isinstance(raw, (int, float)):
        return str(int(raw))
    return default


def numeric_value(value: Any, default: int = 0) -> int:
    """Return a numeric ELK enum value, rejecting symbolic protocol values."""
    raw = getattr(value, "value", value)
    try:
        return int(raw)
    except _NUMERIC_ERRORS:
        return default


def open_openings_by_area(zones: Iterable[Any]) -> dict[int, list[str]]:
    """Group the names of violated door/window zones by 0-based area index."""
    grouped: dict[int, list[str]] = {}
    for zone in zones:
        if not zone.configured:
            continue
        # ZoneLogicalStatus 2 = violated.
        if numeric_value(getattr(zone, "logical_status", 0)) != 2:
            continue
        if numeric_value(getattr(zone, "definition", 0)) not in OPENING_ZONE_DEFINITIONS:
            continue
        area = numeric_value(getattr(zone, "area", -1), -1)
        grouped.setdefault(area, []).append(zone.name)
    return grouped


def alarm_is_active(state: str) -> bool:
    """Return whether an AS alarm state is a documented full alarm."""
    return state in ALARM_STATE_FULL_ALARM


def alarm_is_fire(state: str) -> bool:
    """Return whether an AS alarm state is fire-related."""
    return state in FIRE_ALARM_STATES


def alarm_is_panic(state: str) -> bool:
    """Return whether an AS state represents a human panic category."""
    return state in PANIC_ALARM_STATES
