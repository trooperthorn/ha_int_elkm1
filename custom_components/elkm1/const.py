# This file is derived from homeassistant/components/elkm1/const.py in
# Home Assistant Core 2026.8.0 (https://github.com/home-assistant/core), which is
# licensed under the Apache License 2.0 and credited to the Home Assistant Core
# contributors. This file was modified in this repository.
# See LICENSE and NOTICE.md in this directory.
"""Constants for Elk-M1 integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import probatio
from homeassistant.const import ATTR_CODE, CONF_ZONE
from homeassistant.helpers import config_validation as cv

DOMAIN = "elkm1"
MANUFACTURER = "Elk Products"
MODEL = "M1 Gold / M1EZ8"
LOGIN_TIMEOUT = 20

CONF_CONNECTION_TYPE = "connection_type"
CONF_SERIAL_PORT = "serial_port"
CONF_PIN = "pin"
CONF_BAUD_RATE = "baud_rate"
CONF_DEVICE_ID = "device_id"

CONNECTION_SERIAL = "serial"

COORDINATOR_UPDATE_INTERVAL = 30

CONF_POLL_INTERVAL = "poll_interval"
# Opt-in: let an arm request with no code use the stored PIN. Never applies to
# disarm or bypass. See docs/decisions.md 2026-12-04.
CONF_ALLOW_STORED_PIN_FOR_ARM = "allow_stored_pin_for_arm"
DEFAULT_POLL_INTERVAL = COORDINATOR_UPDATE_INTERVAL
MIN_POLL_INTERVAL = 5
MAX_POLL_INTERVAL = 300

CONF_AUTO_CONFIGURE = "auto_configure"
CONF_AREA = "area"
CONF_COUNTER = "counter"
CONF_KEYPAD = "keypad"
CONF_OUTPUT = "output"
CONF_PLC = "plc"
CONF_SETTING = "setting"
CONF_TASK = "task"
CONF_THERMOSTAT = "thermostat"
CONF_TEMPERATURE_UNIT = "temperature_unit"

ELK_ELEMENTS = {
    CONF_AREA: 8,
    CONF_COUNTER: 64,
    CONF_KEYPAD: 16,
    CONF_OUTPUT: 208,
    CONF_PLC: 256,
    CONF_SETTING: 20,
    CONF_TASK: 32,
    CONF_THERMOSTAT: 16,
    CONF_ZONE: 208,
}

EVENT_ELKM1_KEYPAD_KEY_PRESSED = "elkm1.keypad_key_pressed"
EVENT_ELKM1_USER_CODE_ENTERED = "elkm1.user_code_entered"
EVENT_ELKM1_LOG_EVENT = "elkm1.log_event"
EVENT_ELKM1_PROGRAMMING_STARTED = "elkm1.programming_started"
EVENT_ELKM1_PROGRAMMING_ENDED = "elkm1.programming_ended"

ATTR_DURATION = "duration"
ATTR_KEYPAD_ID = "keypad_id"
ATTR_KEY = "key"
ATTR_KEY_NAME = "key_name"
ATTR_KEYPAD_NAME = "keypad_name"
ATTR_USER_NUMBER = "user_number"
ATTR_VALID = "valid"
ATTR_VALUE = "value"

# A service code is validated as text first so "0", signs, and more than six
# digits are rejected instead of being coerced into a frame. See
# docs/decisions.md 2026-12-04.
ELK_USER_CODE_SERVICE_SCHEMA: dict[Any, Any] = {
    probatio.Required(ATTR_CODE): probatio.All(
        cv.string, probatio.Match(r"^[0-9]{4,6}$"), probatio.Coerce(int)
    )
}

SERVICE_ALARM_BYPASS = "alarm_bypass"
SERVICE_ALARM_CLEAR_BYPASS = "alarm_clear_bypass"
SERVICE_ALARM_ARM_HOME_INSTANT = "alarm_arm_home_instant"
SERVICE_ALARM_ARM_NIGHT_INSTANT = "alarm_arm_night_instant"
SERVICE_ALARM_FORCE_ARM_AWAY = "alarm_force_arm_away"
SERVICE_ALARM_FORCE_ARM_STAY = "alarm_force_arm_stay"
SERVICE_SENSOR_COUNTER_REFRESH = "sensor_counter_refresh"
SERVICE_SENSOR_COUNTER_SET = "sensor_counter_set"
SERVICE_SENSOR_ZONE_BYPASS = "sensor_zone_bypass"
SERVICE_SENSOR_ZONE_TRIGGER = "sensor_zone_trigger"
SERVICE_SWITCH_OUTPUT_TURN_ON_FOR = "switch_output_turn_on_for"
SERVICE_PROGRAMMING_SESSION_START = "programming_session_start"
SERVICE_PROGRAMMING_SESSION_END = "programming_session_end"

COUNTER_SET_SERVICE_SCHEMA: dict[Any, Any] = {
    probatio.Required("value"): probatio.All(probatio.Coerce(int), probatio.Range(min=0, max=65535)),
}

ELK_OUTPUT_TURN_ON_FOR_SERVICE_SCHEMA: dict[Any, Any] = {
    probatio.Required(ATTR_DURATION): probatio.All(
        cv.time_period,
        probatio.Range(min=timedelta(seconds=1), max=timedelta(seconds=65535)),
    ),
}
