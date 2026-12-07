"""Tests for device automation actions (speak_phrase, display_message)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import probatio
import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.elkm1.const import DOMAIN
from custom_components.elkm1.device_action import (
    ACTION_SCHEMA,
    async_call_action_from_config,
    async_get_actions,
)


async def test_async_get_actions_returns_both_actions_for_an_elkm1_device(hass) -> None:
    device_id = "device-1"
    with patch(
        "custom_components.elkm1.device_action.dr.async_get"
    ) as mock_async_get:
        registry = MagicMock()
        registry.async_get.return_value = MagicMock(identifiers={(DOMAIN, "aa:bb:cc")})
        mock_async_get.return_value = registry

        actions = await async_get_actions(hass, device_id)

    assert actions == [
        {"device_id": device_id, "domain": DOMAIN, "type": "speak_phrase"},
        {"device_id": device_id, "domain": DOMAIN, "type": "display_message"},
    ]


async def test_async_get_actions_returns_empty_for_unknown_device(hass) -> None:
    with patch(
        "custom_components.elkm1.device_action.dr.async_get"
    ) as mock_async_get:
        registry = MagicMock()
        registry.async_get.return_value = None
        mock_async_get.return_value = registry

        actions = await async_get_actions(hass, "missing-device")

    assert actions == []


async def test_async_get_actions_returns_empty_for_device_of_another_domain(hass) -> None:
    with patch(
        "custom_components.elkm1.device_action.dr.async_get"
    ) as mock_async_get:
        registry = MagicMock()
        registry.async_get.return_value = MagicMock(identifiers={("other_domain", "1")})
        mock_async_get.return_value = registry

        actions = await async_get_actions(hass, "device-1")

    assert actions == []


def _owned_device(hass, prefix: str = "panel"):
    """Patch the registry so device-1 belongs to a loaded entry with `prefix`."""
    entry = MagicMock(domain=DOMAIN, runtime_data=MagicMock(prefix=prefix))
    registry = MagicMock()
    registry.async_get.return_value = MagicMock(config_entry_id="entry-1")
    return (
        patch("custom_components.elkm1.device_action.dr.async_get", return_value=registry),
        patch.object(hass.config_entries, "async_get_entry", return_value=entry),
    )


async def test_async_call_action_from_config_speak_phrase(hass) -> None:
    config = {"type": "speak_phrase", "phrase_number": 5, "device_id": "device-1"}
    reg_patch, entry_patch = _owned_device(hass)

    with reg_patch, entry_patch, patch(
        "homeassistant.core.ServiceRegistry.async_call", AsyncMock()
    ) as mock_call:
        await async_call_action_from_config(hass, config, {}, None)

    mock_call.assert_awaited_once_with(
        DOMAIN, "speak_phrase", {"number": 5, "prefix": "panel"}, blocking=True, context=None
    )


async def test_async_call_action_from_config_display_message(hass) -> None:
    config = {"type": "display_message", "line1": "Hello", "device_id": "device-1"}
    reg_patch, entry_patch = _owned_device(hass, "elkm1")

    with reg_patch, entry_patch, patch(
        "homeassistant.core.ServiceRegistry.async_call", AsyncMock()
    ) as mock_call:
        await async_call_action_from_config(hass, config, {}, None)

    mock_call.assert_awaited_once_with(
        DOMAIN,
        "display_message",
        {"line1": "Hello", "prefix": "elkm1"},
        blocking=True,
        context=None,
    )


async def test_action_for_unknown_device_raises(hass) -> None:
    registry = MagicMock()
    registry.async_get.return_value = None
    with (
        patch("custom_components.elkm1.device_action.dr.async_get", return_value=registry),
        pytest.raises(HomeAssistantError),
    ):
        await async_call_action_from_config(
            hass, {"type": "speak_phrase", "phrase_number": 1, "device_id": "gone"}, {}, None
        )


def test_action_schema_requires_a_phrase_number_and_rejects_control_text() -> None:
    base = {"domain": DOMAIN, "device_id": "device-1"}
    with pytest.raises(probatio.Invalid):
        ACTION_SCHEMA({**base, "type": "speak_phrase"})
    with pytest.raises(probatio.Invalid):
        ACTION_SCHEMA({**base, "type": "display_message", "line1": "a\rb"})
    assert ACTION_SCHEMA({**base, "type": "display_message"})["line1"] == ""
