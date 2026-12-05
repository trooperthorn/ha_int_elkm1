"""Utility functions for Elk-M1 integration."""

from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# ELK user codes are 4 or 6 digits (Global option). ASCII digits only, so
# Unicode digits, signs, underscores, and whitespace never reach a frame.
USER_CODE_PATTERN = re.compile(r"[0-9]{4,6}")


def is_valid_user_code(code: str) -> bool:
    """Return True when `code` is 4 to 6 ASCII digits."""
    return USER_CODE_PATTERN.fullmatch(code) is not None


def parse_user_code(code: str | int | None) -> int | None:
    """Return a caller-supplied user code as an int, or None when none was given.

    Raises ServiceValidationError for anything that is not 4 to 6 ASCII
    digits; the code itself is never put in the error.
    """
    if code is None or code == "":
        return None
    if isinstance(code, int) and not isinstance(code, bool):
        if 0 < code <= 999999:
            return code
    elif isinstance(code, str) and is_valid_user_code(code):
        return int(code)
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_pin")


def arm_request_unique_id(entry_id: str) -> str:
    """Return the arm-request switch's unique_id for a config entry."""
    return f"{entry_id}_arm_request"


async def async_migrate_arm_request_unique_id(
    hass: HomeAssistant, entry_id: str, prefix: str
) -> None:
    """Move the arm-request switch off its prefix-based unique_id.

    The old id was built from the prefix alone, so two panels sharing a
    prefix collided and the second switch was dropped.
    """
    legacy = f"elkm1_{prefix}_arm_request".lower()
    new = arm_request_unique_id(entry_id)

    @callback
    def _migrate(entity: er.RegistryEntry) -> dict[str, Any] | None:
        if entity.domain == "switch" and entity.unique_id == legacy:
            return {"new_unique_id": new}
        return None

    await er.async_migrate_entries(hass, entry_id, _migrate)


def deprecate_entity(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    platform: str,
    unique_id: str,
    new_unique_id: str,
    new_translation_key: str,
    old_entity_id: str,
    new_entity_id: str,
) -> bool:
    """Handle entity deprecation, migration, or cleanup safely.

    Returns True to allow entity creation, or False to skip.
    """
    try:
        entity_id = entity_registry.async_get_entity_id(platform, "elkm1", unique_id)
        if entity_id:
            entry = entity_registry.async_get(entity_id)
            if entry and entry.entity_id != new_entity_id and not entity_registry.async_get(new_entity_id):
                _LOGGER.info(
                    "Migrating legacy Elk-M1 entity %s to new structure",
                    entry.entity_id,
                )
                entity_registry.async_update_entity(
                    entity_id, new_unique_id=new_unique_id
                )
    except Exception as err:
        _LOGGER.debug("Error during entity deprecation check for %s: %s", unique_id, err)

    return True
