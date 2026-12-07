from __future__ import annotations

from typing import Any

import probatio
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, device_registry as dr

from .const import DOMAIN
from .models import ElkRuntimeData

ACTION_TYPES = {"speak_phrase", "display_message"}

ACTION_SCHEMA = probatio.Any(
    cv.DEVICE_ACTION_BASE_SCHEMA.extend(
        {
            probatio.Required("type"): "speak_phrase",
            probatio.Required("phrase_number"): probatio.All(
                probatio.Coerce(int), probatio.Range(min=0, max=999)
            ),
        }
    ),
    cv.DEVICE_ACTION_BASE_SCHEMA.extend(
        {
            probatio.Required("type"): "display_message",
            probatio.Optional("line1", default=""): probatio.All(
                cv.string, probatio.Length(max=16), probatio.Match(r"^[ -~]*$")
            ),
        }
    ),
)


def _prefix_for_device(hass: HomeAssistant, device_id: str) -> str | None:
    """Return the prefix of the loaded entry that owns `device_id`."""
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None
    entry = hass.config_entries.async_get_entry(device.config_entry_id)
    if entry is None or entry.domain != DOMAIN:
        return None
    runtime: ElkRuntimeData | None = getattr(entry, "runtime_data", None)
    return runtime.prefix if runtime is not None else None

async def async_get_actions(
    hass: HomeAssistant, device_id: str
) -> list[dict[str, Any]]:
    """Populate the 'Add Action' dropdown in the device UI."""
    registry = dr.async_get(hass)
    device = registry.async_get(device_id)

    if device and any(entry[0] == DOMAIN for entry in device.identifiers):
        return [
            {"device_id": device_id, "domain": DOMAIN, "type": "speak_phrase"},
            {"device_id": device_id, "domain": DOMAIN, "type": "display_message"},
        ]
    return []

async def async_call_action_from_config(
    hass: HomeAssistant,
    config: dict[str, Any],
    variables: dict[str, Any],
    context: Context | None,
) -> None:
    """Execute the action against the panel that owns the device."""
    action_type = config["type"]
    prefix = _prefix_for_device(hass, config["device_id"])
    if prefix is None:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="panel_unavailable"
        )

    if action_type == "speak_phrase":
        await hass.services.async_call(
            DOMAIN,
            "speak_phrase",
            {"number": config["phrase_number"], "prefix": prefix},
            blocking=True,
            context=context,
        )
    elif action_type == "display_message":
        await hass.services.async_call(
            DOMAIN,
            "display_message",
            {"line1": config.get("line1", ""), "prefix": prefix},
            blocking=True,
            context=context,
        )
