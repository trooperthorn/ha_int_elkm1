"""Tests for __init__.py: config entry setup/unload and the options-reload listener."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from pytest_homeassistant.common import MockConfigEntry

from custom_components.elkm1 import async_migrate_entry
from custom_components.elkm1.const import (
    CONF_BAUD_RATE,
    CONF_POLL_INTERVAL,
    DOMAIN,
    MANUFACTURER,
    MODEL,
)
from custom_components.elkm1.models import ElkPanelData

FIRST_REFRESH = (
    "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator"
    ".async_config_entry_first_refresh"
)

# Logged by core 2026.12 for any dict-style use of a DeviceInfo.
DEVICE_INFO_MAPPING_DEPRECATION = "which is deprecated as device infos are dataclasses"


async def _fake_first_refresh(self) -> None:
    self.data = ElkPanelData()


async def test_setup_and_unload_entry(hass, mock_serial_entry):
    """A config entry loads successfully and unloads cleanly."""
    mock_serial_entry.add_to_hass(hass)

    with patch(
        "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_config_entry_first_refresh",
        _fake_first_refresh,
    ):
        assert await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

    assert mock_serial_entry.state is ConfigEntryState.LOADED
    assert mock_serial_entry.runtime_data.coordinator is not None

    assert await hass.config_entries.async_unload(mock_serial_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_serial_entry.state is ConfigEntryState.NOT_LOADED


async def test_options_update_reloads_entry(hass, mock_serial_entry):
    """Changing options (e.g. poll_interval) triggers a reload, not a stale coordinator."""
    mock_serial_entry.add_to_hass(hass)

    with patch(
        "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_config_entry_first_refresh",
        _fake_first_refresh,
    ):
        assert await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

        hass.config_entries.async_update_entry(
            mock_serial_entry, options={CONF_POLL_INTERVAL: 45}
        )
        await hass.async_block_till_done()

    assert mock_serial_entry.state is ConfigEntryState.LOADED


async def test_migrate_entry_already_current_is_a_no_op(hass):
    """An entry already past the current version is left alone, not re-migrated."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"serial_port": "/dev/ttyUSB0"},
        version=4,
    )
    entry.add_to_hass(hass)

    assert await async_migrate_entry(hass, entry) is False


async def test_migrate_entry_rejects_a_network_shaped_entry(hass):
    """Network/M1XEP connectivity was removed entirely (see docs/decisions.md
    2026-09-05) - a network-shaped legacy entry has no supported path
    forward and must fail migration cleanly, not be silently reinterpreted."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"host": "elk://1.2.3.4"},
        version=1,
    )
    entry.add_to_hass(hass)

    with pytest.raises(ConfigEntryError):
        await async_migrate_entry(hass, entry)
    issue = ir.async_get(hass).async_get_issue(
        DOMAIN, f"network_entry_unsupported_{entry.entry_id}"
    )
    assert issue is not None
    assert issue.translation_key == "network_entry_unsupported"


async def test_migrate_legacy_serial_entry(hass):
    """Legacy serial URLs migrate to explicit transport and stable identity."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"host": "serial:///dev/serial/by-id/elk", "prefix": "elkm1"},
        version=1,
    )
    entry.add_to_hass(hass)

    assert await async_migrate_entry(hass, entry)
    assert entry.version == 3
    assert entry.minor_version == 1
    assert entry.data["connection_type"] == "serial"
    assert entry.data["serial_port"] == "/dev/serial/by-id/elk"
    assert entry.unique_id == "serial:/dev/serial/by-id/elk"


async def test_setup_entry_over_serial_builds_a_serial_url(hass, mock_serial_entry):
    """The serial-port branch of async_setup_entry sets up cleanly."""
    mock_serial_entry.add_to_hass(hass)

    with patch(
        "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_config_entry_first_refresh",
        _fake_first_refresh,
    ):
        assert await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

    assert mock_serial_entry.state is ConfigEntryState.LOADED


async def test_on_baud_detected_persists_a_changed_baud_rate(hass, mock_serial_entry):
    """The on_baud_detected callback passed to the coordinator updates the config entry."""
    mock_serial_entry.add_to_hass(hass)
    captured_kwargs: dict = {}

    real_init = None

    def _capturing_init(self, hass_, conf, **kwargs):
        nonlocal captured_kwargs
        captured_kwargs = kwargs
        real_init(self, hass_, conf, **kwargs)

    from custom_components.elkm1.coordinator import ElkDataUpdateCoordinator

    real_init = ElkDataUpdateCoordinator.__init__

    with (
        patch.object(ElkDataUpdateCoordinator, "__init__", _capturing_init),
        patch(
            "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_config_entry_first_refresh",
            _fake_first_refresh,
        ),
    ):
        assert await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

        on_baud_detected = captured_kwargs["on_baud_detected"]
        on_baud_detected(115200)
        await hass.async_block_till_done()

    assert mock_serial_entry.data[CONF_BAUD_RATE] == 115200


async def test_setup_entry_raises_config_entry_not_ready_on_first_refresh_failure(
    hass, mock_serial_entry
):
    """A generic failure during first refresh disconnects and surfaces as ConfigEntryNotReady."""
    mock_serial_entry.add_to_hass(hass)

    async def _failing_first_refresh(self) -> None:
        raise RuntimeError("connect failed")

    disconnect_mock = AsyncMock()

    with (
        patch(
            "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_config_entry_first_refresh",
            _failing_first_refresh,
        ),
        patch(
            "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_disconnect",
            disconnect_mock,
        ),
    ):
        assert not await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

    assert mock_serial_entry.state is ConfigEntryState.SETUP_RETRY
    disconnect_mock.assert_awaited_once()


async def test_setup_without_a_serial_port_is_not_ready(hass):
    """An entry with no serial port is retried, with a translated reason."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"connection_type": "serial", "prefix": ""},
        version=3,
        minor_version=1,
    )
    entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.error_reason_translation_key == "serial_port_missing"


async def test_setup_entry_reraises_config_entry_auth_failed_unchanged(
    hass, mock_serial_entry
):
    """ConfigEntryAuthFailed must propagate as-is, not get wrapped as ConfigEntryNotReady."""
    from homeassistant.exceptions import ConfigEntryAuthFailed

    mock_serial_entry.add_to_hass(hass)

    async def _auth_failing_first_refresh(self) -> None:
        raise ConfigEntryAuthFailed("bad pin")

    with patch(
        "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_config_entry_first_refresh",
        _auth_failing_first_refresh,
    ):
        assert not await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

    assert mock_serial_entry.state is ConfigEntryState.SETUP_ERROR


async def test_background_verify_logs_a_warning_on_a_non_fatal_error(
    hass, mock_serial_entry, caplog
):
    """verify_panel_configuration failing must be logged, not crash the setup."""
    mock_serial_entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_config_entry_first_refresh",
            _fake_first_refresh,
        ),
        patch(
            "custom_components.elkm1.verify_panel_configuration",
            AsyncMock(side_effect=RuntimeError("panel not ready")),
        ),
    ):
        assert await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

    assert "Panel verification encountered non-fatal error" in caplog.text


async def test_baud_data_change_does_not_reload_but_option_change_does(
    hass, mock_serial_entry
):
    """A detected baud written to entry.data must not reload the integration."""
    mock_serial_entry.add_to_hass(hass)

    with patch(
        "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_config_entry_first_refresh",
        _fake_first_refresh,
    ):
        assert await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

        with patch.object(
            hass.config_entries, "async_reload", AsyncMock(return_value=True)
        ) as reload:
            hass.config_entries.async_update_entry(
                mock_serial_entry, data={**mock_serial_entry.data, CONF_BAUD_RATE: 9600}
            )
            await hass.async_block_till_done()
            reload.assert_not_awaited()

            hass.config_entries.async_update_entry(
                mock_serial_entry, options={CONF_POLL_INTERVAL: 45}
            )
            await hass.async_block_till_done()
            reload.assert_awaited_once_with(mock_serial_entry.entry_id)


async def test_setup_loads_programming_history_before_entries(hass):
    """async_setup loads the tracker so an early RP status cannot overwrite history."""
    from custom_components.elkm1 import async_setup
    from custom_components.elkm1.programming import async_get_tracker

    tracker = async_get_tracker(hass)
    with (
        patch.object(tracker, "async_load", AsyncMock()) as load,
        patch("custom_components.elkm1.async_setup_services", AsyncMock()),
    ):
        assert await async_setup(hass, {})

    load.assert_awaited_once()


async def test_stored_pin_arming_option_reaches_the_coordinator(hass, mock_serial_entry):
    from custom_components.elkm1.const import CONF_ALLOW_STORED_PIN_FOR_ARM

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=dict(mock_serial_entry.data),
        options={CONF_ALLOW_STORED_PIN_FOR_ARM: True},
        unique_id="serial:/dev/ttyUSB7",
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_config_entry_first_refresh",
        _fake_first_refresh,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.runtime_data.coordinator._allow_stored_pin_for_arm is True


async def test_arm_request_switch_unique_id_moves_to_the_entry_id(hass, mock_serial_entry):
    """The prefix-based id collided across panels; setup migrates it in place."""
    from homeassistant.helpers import entity_registry as er

    mock_serial_entry.add_to_hass(hass)
    prefix = mock_serial_entry.data.get("prefix", "")
    registry = er.async_get(hass)
    legacy = registry.async_get_or_create(
        "switch",
        DOMAIN,
        f"elkm1_{prefix}_arm_request".lower(),
        config_entry=mock_serial_entry,
    )

    with patch(
        "custom_components.elkm1.coordinator.ElkDataUpdateCoordinator.async_config_entry_first_refresh",
        _fake_first_refresh,
    ):
        assert await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

    migrated = registry.async_get(legacy.entity_id)
    assert migrated is not None
    assert migrated.unique_id == f"{mock_serial_entry.entry_id}_arm_request"


async def test_setup_registers_the_panel_device_from_a_device_info(
    hass, mock_serial_entry, caplog
):
    """The panel device is registered from a DeviceInfo, without dict-style use."""
    mock_serial_entry.add_to_hass(hass)

    async def _first_refresh_with_version(self) -> None:
        self.data = ElkPanelData(panel_version="5.3.10")

    with patch(FIRST_REFRESH, _first_refresh_with_version):
        assert await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

    assert DEVICE_INFO_MAPPING_DEPRECATION not in caplog.text
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, mock_serial_entry.entry_id), mock_serial_entry.entry_id
    )
    assert device is not None
    assert device.name == "Elk-M1"
    assert device.manufacturer == MANUFACTURER
    assert device.model == MODEL
    assert device.sw_version == "5.3.10"


async def test_unknown_panel_version_keeps_the_registered_sw_version(
    hass, mock_serial_entry
):
    """A panel version that is not known yet leaves the device's sw_version as it is."""
    mock_serial_entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    registry.async_get_or_create_from_info(
        config_entry_id=mock_serial_entry.entry_id,
        device_info=DeviceInfo(
            identifiers={(DOMAIN, mock_serial_entry.entry_id)}, sw_version="5.2.0"
        ),
    )

    with patch(FIRST_REFRESH, _fake_first_refresh):
        assert await hass.config_entries.async_setup(mock_serial_entry.entry_id)
        await hass.async_block_till_done()

    device = registry.async_get_device_by_identifier(
        (DOMAIN, mock_serial_entry.entry_id), mock_serial_entry.entry_id
    )
    assert device is not None
    assert device.sw_version == "5.2.0"
