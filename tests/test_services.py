"""Tests for services.py's domain-level services (speak_word, speak_phrase,
set_time, display_message, get_security_summary), routed to a coordinator
by prefix.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import probatio
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from pytest_homeassistant.common import MockConfigEntry, MockUser

from custom_components.elkm1.const import DOMAIN
from custom_components.elkm1.models import AreaData, ElkPanelData, ElkRuntimeData
from custom_components.elkm1.services import async_setup_services


@pytest.fixture
async def registered_coordinator(hass, mock_serial_entry):
    """A config entry with runtime_data wired up, and services registered."""
    mock_serial_entry.add_to_hass(hass)
    coordinator = MagicMock()
    coordinator.speak_word = AsyncMock()
    coordinator.speak_phrase = AsyncMock()
    coordinator.set_panel_time = AsyncMock()
    coordinator.display_message = AsyncMock()
    coordinator.data = ElkPanelData(zones_faulted=[0, 3], areas={0: AreaData(arm_up_state=0)})

    mock_serial_entry.runtime_data = ElkRuntimeData(
        prefix="",
        mac=mock_serial_entry.unique_id,
        auto_configure=True,
        config=dict(mock_serial_entry.data),
        coordinator=coordinator,
    )
    mock_serial_entry.mock_state(hass, ConfigEntryState.LOADED)

    await async_setup_services(hass)
    yield coordinator
    # No platforms were forwarded; drop the mocked state so teardown does not unload.
    mock_serial_entry.mock_state(hass, ConfigEntryState.NOT_LOADED)


async def test_speak_word_routes_to_coordinator(hass, registered_coordinator):
    await hass.services.async_call(DOMAIN, "speak_word", {"number": 42}, blocking=True)
    registered_coordinator.speak_word.assert_called_once_with(42)


async def test_speak_phrase_routes_to_coordinator(hass, registered_coordinator):
    await hass.services.async_call(DOMAIN, "speak_phrase", {"number": 99}, blocking=True)
    registered_coordinator.speak_phrase.assert_called_once_with(99)


async def test_set_time_routes_to_coordinator(hass, registered_coordinator):
    await hass.services.async_call(DOMAIN, "set_time", {}, blocking=True)
    registered_coordinator.set_panel_time.assert_called_once()


async def test_display_message_passes_all_fields(hass, registered_coordinator):
    await hass.services.async_call(
        DOMAIN,
        "display_message",
        {
            "area": 2,
            "line1": "Hello",
            "line2": "World",
            "beep": True,
            "clear": 1,
            "timeout": 30,
        },
        blocking=True,
    )
    registered_coordinator.display_message.assert_called_once_with(
        area_index=1,  # area is 1-indexed in the service, 0-indexed internally
        line1="Hello",
        line2="World",
        beep=True,
        clear=1,
        timeout=30,
    )


async def test_get_security_summary_reports_faulted_zones(hass, registered_coordinator):
    result = await hass.services.async_call(
        DOMAIN, "get_security_summary", {}, blocking=True, return_response=True
    )
    assert result["total_faulted"] == 2
    assert result["is_ready_to_arm"] is False
    assert result["faulted_zone_numbers"] == [1, 4]


async def test_unknown_prefix_raises_homeassistant_error(hass, registered_coordinator):
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, "speak_word", {"number": 1, "prefix": "nonexistent"}, blocking=True
        )


async def test_entity_services_register_without_platform_setup(hass) -> None:
    """Every entity service exists after async_setup_services alone."""
    await async_setup_services(hass)

    for name in (
        "alarm_bypass",
        "alarm_clear_bypass",
        "alarm_arm_home_instant",
        "alarm_arm_night_instant",
        "alarm_force_arm_away",
        "alarm_force_arm_stay",
        "sensor_counter_refresh",
        "sensor_counter_set",
        "sensor_zone_bypass",
        "sensor_zone_trigger",
        "switch_output_turn_on_for",
    ):
        assert hass.services.has_service(DOMAIN, name), name


async def test_unloaded_entry_is_skipped_not_an_attribute_error(hass, registered_coordinator):
    """An entry that is not loaded has no runtime_data; lookups must skip it."""
    MockConfigEntry(domain=DOMAIN, data={"prefix": "other"}).add_to_hass(hass)

    await hass.services.async_call(DOMAIN, "speak_word", {"number": 3}, blocking=True)

    registered_coordinator.speak_word.assert_called_once_with(3)


async def test_missing_prefix_routes_to_the_only_loaded_panel(hass, mock_serial_entry):
    """The config flow stores prefix "elkm1"; a call with no prefix still works."""
    mock_serial_entry.add_to_hass(hass)
    coordinator = MagicMock(speak_word=AsyncMock())
    mock_serial_entry.runtime_data = ElkRuntimeData(
        prefix="elkm1", mac=None, auto_configure=False, config={}, coordinator=coordinator
    )
    mock_serial_entry.mock_state(hass, ConfigEntryState.LOADED)
    await async_setup_services(hass)

    await hass.services.async_call(DOMAIN, "speak_word", {"number": 7}, blocking=True)

    coordinator.speak_word.assert_called_once_with(7)
    mock_serial_entry.mock_state(hass, ConfigEntryState.NOT_LOADED)


@pytest.mark.parametrize("text", ["\r09zt00100", "a\nb", "caf\u00e9"])
async def test_display_message_rejects_control_and_non_ascii_text(
    hass, registered_coordinator, text
):
    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(
            DOMAIN, "display_message", {"line1": text}, blocking=True
        )
    registered_coordinator.display_message.assert_not_called()


@pytest.mark.parametrize(
    ("service", "data"),
    [
        ("set_time", {}),
        ("programming_session_start", {"source": "elk_programmer"}),
        ("programming_session_end", {"source": "elk_programmer"}),
    ],
)
async def test_admin_only_services_reject_non_admin_users(
    hass, registered_coordinator, hass_read_only_user: MockUser, service, data
):
    from homeassistant.core import Context

    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            service,
            data,
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )
    registered_coordinator.set_panel_time.assert_not_called()


async def test_programming_session_fields_are_bounded(hass, registered_coordinator):
    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(
            DOMAIN,
            "programming_session_start",
            {"source": "x" * 65},
            blocking=True,
        )
