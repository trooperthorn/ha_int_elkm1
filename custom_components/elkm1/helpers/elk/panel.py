# This file is derived from elkm1_lib/panel.py in elkm1-lib 2.2.15
# (https://github.com/gwww/elkm1), which is licensed under the MIT License and
# carries the notice "Copyright (c) 2018 Glenn Waters". The full MIT notice is in
# LICENSE.elkm1-lib in this directory. This file was modified in this
# repository, and the modifications are licensed under the Apache License 2.0.
# See LICENSE and NOTICE.md in custom_components/elkm1/.
"""The overall panel: version, RTC, trouble status, ElkRP status, voice output."""

from __future__ import annotations

import datetime as dt
import time
from typing import TYPE_CHECKING, Any

from .const import ElkRPStatus
from .elements import Element
from .message import lw_encode, rw_encode, sp_encode, ss_encode, sw_encode, vn_encode
from .notify import Notifier

if TYPE_CHECKING:
    from .connection import Connection


class Panel(Element):
    """The panel itself (index 0; there is only ever one)."""

    def __init__(self, connection: Connection, notifier: Notifier) -> None:
        super().__init__(0, connection, notifier)
        self.real_time_clock: str | None = None
        self.elkm1_version: str | None = None
        self.xep_version: str | None = None
        self.remote_programming_status: ElkRPStatus | int = 0
        self.system_trouble_status = ""
        self.temperature_units: str | None = None
        self.user_code_length: int | None = None
        self._configured = True
        self.setattr("name", "ElkM1", True)

        notifier.attach("VN", self._vn_handler)
        notifier.attach("XK", self._xk_handler)
        notifier.attach("RR", self._xk_handler)  # RR/XK carry the same RTC field.
        notifier.attach("RP", self._rp_handler)
        notifier.attach("SS", self._ss_handler)
        notifier.attach("UA", self._ua_handler)

    def sync(self) -> None:
        """Request version, temperature, and trouble status."""
        self._connection.send(vn_encode())
        self._connection.send(lw_encode())
        self._connection.send(ss_encode())
        # UA is not requested here - it's used as this integration's "sync complete" marker.

    def speak_word(self, word: int) -> None:
        """Speak a single word through the panel's voice/siren output."""
        self._connection.send(sw_encode(word))

    def speak_phrase(self, phrase: int) -> None:
        """Speak a phrase through the panel's voice/siren output."""
        self._connection.send(sp_encode(phrase))

    def set_time(self, datetime: dt.datetime | None = None) -> None:
        """Write the panel's real-time clock (defaults to the host's local time)."""
        if datetime is None:
            struct_time = time.localtime()
            datetime = dt.datetime(*struct_time[:6])
        self._connection.send(rw_encode(datetime))

    def _vn_handler(self, elkm1_version: str, xep_version: str) -> None:
        self.setattr("elkm1_version", elkm1_version, False)
        self.setattr("xep_version", xep_version, True)

    def _xk_handler(self, real_time_clock: str) -> None:
        self.setattr("real_time_clock", real_time_clock, True)

    def _ss_handler(self, system_trouble_status: str) -> None:
        def _get_status(index: int, trouble: str, zone_encoded: bool = False) -> None:
            if system_trouble_status[index] != "0":
                if zone_encoded:
                    zone = ord(system_trouble_status[index]) - 0x30
                    statuses.append(f"{trouble} zone {zone}")
                else:
                    statuses.append(trouble)

        statuses: list[str] = []
        _get_status(0, "AC Fail")
        _get_status(1, "Box Tamper", True)
        _get_status(2, "Fail To Communicate")
        _get_status(3, "EEProm Memory Error")
        _get_status(4, "Low Battery Control")
        _get_status(5, "Transmitter Low Battery", True)
        _get_status(6, "Over Current")
        _get_status(7, "Telephone Fault")
        _get_status(9, "Output 2")
        _get_status(10, "Missing Keypad")
        _get_status(11, "Zone Expander")
        _get_status(12, "Output Expander")
        _get_status(14, "ELKRP Remote Access")
        _get_status(16, "Common Area Not Armed")
        _get_status(17, "Flash Memory Error")
        _get_status(18, "Security Alert", True)
        _get_status(19, "Serial Port Expander")
        _get_status(20, "Lost Transmitter", True)
        _get_status(21, "GE Smoke CleanMe")
        _get_status(22, "Ethernet")
        _get_status(31, "Display Message In Keypad Line 1")
        _get_status(32, "Display Message In Keypad Line 2")
        _get_status(33, "Fire", True)
        self.setattr("system_trouble_status", ", ".join(statuses), True)

    def _rp_handler(self, remote_programming_status: ElkRPStatus) -> None:
        if remote_programming_status == ElkRPStatus.DISCONNECTED:
            self._connection.resume()
        else:
            self._connection.pause()
        self.setattr("remote_programming_status", remote_programming_status, True)

    def _ua_handler(self, **kwargs: Any) -> None:
        self.setattr("user_code_length", kwargs["user_code_length"], False)
        self.setattr("temperature_units", kwargs["temperature_units"], True)
