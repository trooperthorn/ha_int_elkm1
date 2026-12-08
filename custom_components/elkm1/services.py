# This file is derived from homeassistant/components/elkm1/services.py in
# Home Assistant Core 2026.8.0 (https://github.com/home-assistant/core), which is
# licensed under the Apache License 2.0 and credited to the Home Assistant Core
# contributors. This file was modified in this repository.
# See LICENSE and NOTICE.md in this directory.
"""Support the ElkM1 Gold and ElkM1 EZ8 alarm/integration panels."""

from __future__ import annotations

from typing import Any

import probatio
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, service
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.util import dt as dt_util

from .const import (
    COUNTER_SET_SERVICE_SCHEMA,
    DOMAIN,
    ELK_OUTPUT_TURN_ON_FOR_SERVICE_SCHEMA,
    ELK_USER_CODE_SERVICE_SCHEMA,
    SERVICE_ALARM_ARM_HOME_INSTANT,
    SERVICE_ALARM_ARM_NIGHT_INSTANT,
    SERVICE_ALARM_BYPASS,
    SERVICE_ALARM_CLEAR_BYPASS,
    SERVICE_ALARM_FORCE_ARM_AWAY,
    SERVICE_ALARM_FORCE_ARM_STAY,
    SERVICE_PROGRAMMING_SESSION_END,
    SERVICE_PROGRAMMING_SESSION_START,
    SERVICE_SENSOR_COUNTER_REFRESH,
    SERVICE_SENSOR_COUNTER_SET,
    SERVICE_SENSOR_ZONE_BYPASS,
    SERVICE_SENSOR_ZONE_TRIGGER,
    SERVICE_SWITCH_OUTPUT_TURN_ON_FOR,
)
from .coordinator import ElkDataUpdateCoordinator
from .models import ElkRuntimeData
from .programming import async_get_tracker

_PRINTABLE_ASCII = r"^[\x20-\x7e]*$"

SPEAK_SERVICE_SCHEMA = probatio.Schema(
    {
        probatio.Required("number"): probatio.All(probatio.Coerce(int), probatio.Range(min=0, max=999)),
        probatio.Optional("prefix", default=""): cv.string,
    }
)

SET_TIME_SERVICE_SCHEMA = probatio.Schema(
    {
        probatio.Optional("prefix", default=""): cv.string,
    }
)

DISPLAY_MESSAGE_SERVICE_SCHEMA = probatio.Schema(
    {
        probatio.Optional("prefix", default=""): cv.string,
        probatio.Optional("area", default=1): probatio.All(probatio.Coerce(int), probatio.Range(min=1, max=8)),
        # Printable ASCII only: CR/LF would inject a second panel command.
        probatio.Optional("line1", default=""): probatio.All(
            cv.string, probatio.Length(max=16), probatio.Match(_PRINTABLE_ASCII)
        ),
        probatio.Optional("line2", default=""): probatio.All(
            cv.string, probatio.Length(max=16), probatio.Match(_PRINTABLE_ASCII)
        ),
        probatio.Optional("beep", default=False): cv.boolean,
        probatio.Optional("clear", default=1): probatio.All(probatio.Coerce(int), probatio.Range(min=0, max=2)),
        probatio.Optional("timeout", default=0): probatio.All(probatio.Coerce(int), probatio.Range(min=0, max=65535)),
    }
)

# The Elk Programmer app calls these with the Supervisor's admin token and
# names the person in `user` (the call's own context is the Supervisor), so
# the field stays caller-supplied but bounded; the services are admin-only.
PROGRAMMING_SESSION_SCHEMA = probatio.Schema(
    {
        probatio.Required("source"): probatio.All(cv.string, probatio.Length(min=1, max=64)),
        probatio.Optional("user", default=""): probatio.All(cv.string, probatio.Length(max=64)),
        probatio.Optional("purpose", default="unspecified"): probatio.All(
            cv.string, probatio.Length(max=128)
        ),
    }
)

SECURITY_SUMMARY_SCHEMA = probatio.Schema(
    {
        probatio.Optional("prefix", default=""): cv.string,
    }
)


def _find_coordinator_by_prefix(
    hass: HomeAssistant, prefix: str
) -> ElkDataUpdateCoordinator | None:
    """Return the loaded entry's coordinator for `prefix`.

    Only loaded entries are searched (an unloaded entry has no runtime_data).
    A call that names no prefix goes to the only panel when there is one.
    """
    loaded: list[ElkRuntimeData] = [
        entry.runtime_data for entry in hass.config_entries.async_loaded_entries(DOMAIN)
    ]
    for elk_data in loaded:
        if elk_data.prefix == prefix:
            return elk_data.coordinator
    if not prefix and len(loaded) == 1:
        return loaded[0].coordinator
    return None


def _get_coordinator(service: ServiceCall) -> ElkDataUpdateCoordinator:
    """Get the coordinator from a service call."""
    prefix = service.data.get("prefix", "")
    coordinator = _find_coordinator_by_prefix(service.hass, prefix)
    if coordinator is None:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="unknown_prefix",
            translation_placeholders={"prefix": prefix},
        )
    return coordinator


async def _async_speak_word_service(service: ServiceCall) -> None:
    """Speak a word via helpers.elk's own Panel.speak_word() helper."""
    coordinator = _get_coordinator(service)
    number = service.data["number"]
    await coordinator.speak_word(number)


async def _async_speak_phrase_service(service: ServiceCall) -> None:
    """Speak a phrase via helpers.elk's own Panel.speak_phrase() helper."""
    coordinator = _get_coordinator(service)
    number = service.data["number"]
    await coordinator.speak_phrase(number)


async def _async_set_time_service(service: ServiceCall) -> None:
    """Write the panel's real-time clock via helpers.elk's own Panel.set_time() helper."""
    coordinator = _get_coordinator(service)
    await coordinator.set_panel_time(dt_util.now())


async def _async_display_message_service(service: ServiceCall) -> None:
    """Display a message on an area's keypads via helpers.elk's own Area.display_message()."""
    coordinator = _get_coordinator(service)
    await coordinator.display_message(
        area_index=service.data["area"] - 1,
        line1=service.data["line1"],
        line2=service.data["line2"],
        beep=service.data["beep"],
        clear=service.data["clear"],
        timeout=service.data["timeout"],
    )


async def _async_programming_session_start(service: ServiceCall) -> None:
    """The Elk Programmer app announces a session before it logs in to the panel."""
    await async_get_tracker(service.hass).async_claim(
        service.data["source"], service.data["user"], service.data["purpose"]
    )


async def _async_programming_session_end(service: ServiceCall) -> None:
    """The app reports that its session closed."""
    await async_get_tracker(service.hass).async_end(service.data["source"], service.data["user"])


async def _async_get_security_summary(service: ServiceCall) -> ServiceResponse:
    """Return live security data to an automation or script."""
    coordinator = _get_coordinator(service)

    faulted_indices = coordinator.data.zones_faulted if coordinator.data else []

    # Zones are 1-indexed to the user, 0-indexed in the list.
    faulted_zones = [idx + 1 for idx in faulted_indices]

    areas = coordinator.data.areas.values() if coordinator.data else []
    # AS arm-up state is authoritative: 1 = ready, 2 = can be force armed.
    ready_to_arm = bool(coordinator.data) and all(area.arm_up_state in (1, 2) for area in areas)

    return {
        "total_faulted": len(faulted_zones),
        "is_ready_to_arm": ready_to_arm,
        "faulted_zone_numbers": faulted_zones,  # type: ignore[dict-item]
    }


ENTITY_SERVICES: tuple[tuple[str, str, dict[Any, Any] | None, str], ...] = (
    (
        "alarm_control_panel",
        SERVICE_ALARM_BYPASS,
        ELK_USER_CODE_SERVICE_SCHEMA,
        "async_alarm_bypass",
    ),
    (
        "alarm_control_panel",
        SERVICE_ALARM_CLEAR_BYPASS,
        ELK_USER_CODE_SERVICE_SCHEMA,
        "async_alarm_clear_bypass",
    ),
    (
        "alarm_control_panel",
        SERVICE_ALARM_ARM_HOME_INSTANT,
        ELK_USER_CODE_SERVICE_SCHEMA,
        "async_alarm_arm_home_instant",
    ),
    (
        "alarm_control_panel",
        SERVICE_ALARM_ARM_NIGHT_INSTANT,
        ELK_USER_CODE_SERVICE_SCHEMA,
        "async_alarm_arm_night_instant",
    ),
    (
        "alarm_control_panel",
        SERVICE_ALARM_FORCE_ARM_AWAY,
        ELK_USER_CODE_SERVICE_SCHEMA,
        "async_alarm_force_arm_away",
    ),
    (
        "alarm_control_panel",
        SERVICE_ALARM_FORCE_ARM_STAY,
        ELK_USER_CODE_SERVICE_SCHEMA,
        "async_alarm_force_arm_stay",
    ),
    ("number", SERVICE_SENSOR_COUNTER_REFRESH, None, "async_counter_refresh"),
    ("number", SERVICE_SENSOR_COUNTER_SET, COUNTER_SET_SERVICE_SCHEMA, "async_counter_set"),
    ("sensor", SERVICE_SENSOR_ZONE_BYPASS, ELK_USER_CODE_SERVICE_SCHEMA, "async_zone_bypass"),
    ("sensor", SERVICE_SENSOR_ZONE_TRIGGER, None, "async_zone_trigger"),
    (
        "binary_sensor",
        SERVICE_SENSOR_ZONE_BYPASS,
        ELK_USER_CODE_SERVICE_SCHEMA,
        "async_zone_bypass",
    ),
    (
        "switch",
        SERVICE_SWITCH_OUTPUT_TURN_ON_FOR,
        ELK_OUTPUT_TURN_ON_FOR_SERVICE_SCHEMA,
        "async_switch_output_turn_on_for",
    ),
)


async def async_setup_services(hass: HomeAssistant) -> None:
    """Create ElkM1 services, entity services included."""
    for entity_domain, name, schema, func in ENTITY_SERVICES:
        service.async_register_platform_entity_service(
            hass,
            DOMAIN,
            name,
            entity_domain=entity_domain,
            schema=schema,
            func=func,
        )
    hass.services.async_register(
        DOMAIN, "speak_word", _async_speak_word_service, SPEAK_SERVICE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, "speak_phrase", _async_speak_phrase_service, SPEAK_SERVICE_SCHEMA
    )
    # Admin-only: these write the panel clock or the programming audit trail
    # (a claim clears the "unattributed programming session" repair issue).
    async_register_admin_service(
        hass, DOMAIN, "set_time", _async_set_time_service, SET_TIME_SERVICE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "display_message",
        _async_display_message_service,
        DISPLAY_MESSAGE_SERVICE_SCHEMA,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_PROGRAMMING_SESSION_START,
        _async_programming_session_start,
        PROGRAMMING_SESSION_SCHEMA,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_PROGRAMMING_SESSION_END,
        _async_programming_session_end,
        PROGRAMMING_SESSION_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        "get_security_summary",
        _async_get_security_summary,
        SECURITY_SUMMARY_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
