# This file is derived from elkm1_lib/thermostats.py in elkm1-lib 2.2.15
# (https://github.com/gwww/elkm1), which is licensed under the MIT License and
# carries the notice "Copyright (c) 2018 Glenn Waters". The full MIT notice is in
# LICENSE.elkm1-lib in this directory. This file was modified in this
# repository, and the modifications are licensed under the Apache License 2.0.
# See LICENSE and NOTICE.md in custom_components/elkm1/.
"""Thermostat element and collection."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .const import Max, TextDescriptions, ThermostatFan, ThermostatMode, ThermostatSetting
from .elements import Element, Elements
from .message import tr_encode, ts_encode
from .notify import Notifier

if TYPE_CHECKING:
    from .connection import Connection

SETTING_TYPING: dict[ThermostatSetting, type] = {
    ThermostatSetting.MODE: ThermostatMode,
    ThermostatSetting.HOLD: bool,
    ThermostatSetting.FAN: ThermostatFan,
    ThermostatSetting.GET_TEMPERATURE: int,
    ThermostatSetting.COOL_SETPOINT: int,
    ThermostatSetting.HEAT_SETPOINT: int,
}


class Thermostat(Element):
    """One thermostat."""

    def __init__(self, index: int, connection: Connection, notifier: Notifier) -> None:
        super().__init__(index, connection, notifier)
        self.mode: ThermostatMode | None = None
        self.hold = False
        self.fan: ThermostatFan | None = None
        self.current_temp = 0
        self.heat_setpoint = 0
        self.cool_setpoint = 0
        self.humidity = 0

    def set(
        self, element_to_set: ThermostatSetting, val: bool | int | ThermostatMode | ThermostatFan
    ) -> None:
        """Set one thermostat element (mode, hold, fan, or a setpoint)."""
        if type(val) is not SETTING_TYPING[element_to_set]:
            raise ValueError("Wrong type for thermostat setting.")
        if isinstance(val, bool):
            setting = 1 if val else 0
        elif isinstance(val, ThermostatFan | ThermostatMode):
            setting = val.value
        else:
            setting = val

        self._connection.send(ts_encode(self.index, setting, element_to_set))

    def _configured_was_set(self) -> None:
        self._connection.send(tr_encode(self.index), priority_send=True)


class Thermostats(Elements[Thermostat]):
    """All thermostats."""

    def __init__(self, connection: Connection, notifier: Notifier) -> None:
        super().__init__(connection, notifier, Thermostat, Max.THERMOSTATS.value)
        notifier.attach("ST", self._st_handler)
        notifier.attach("TR", self._tr_handler)

    def sync(self) -> None:
        """Request names for every thermostat."""
        self.get_descriptions(TextDescriptions.THERMOSTAT.value)

    def _st_handler(self, group: int, device: int, temperature: int) -> None:
        if group == 2:
            self.elements[device].setattr("current_temp", temperature, True)

    def _tr_handler(
        self,
        thermostat_index: int,
        mode: ThermostatMode,
        hold: bool,
        fan: ThermostatFan,
        current_temp: int,
        heat_setpoint: int,
        cool_setpoint: int,
        humidity: int,
    ) -> None:
        thermostat = self.elements[thermostat_index]
        thermostat.setattr("mode", mode, False)
        thermostat.setattr("hold", hold, False)
        thermostat.setattr("fan", fan, False)
        thermostat.setattr("current_temp", current_temp, False)
        thermostat.setattr("heat_setpoint", heat_setpoint, False)
        thermostat.setattr("cool_setpoint", cool_setpoint, False)
        thermostat.setattr("humidity", humidity, True)
