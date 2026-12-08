# This file is derived from elkm1_lib/tasks.py in elkm1-lib 2.2.15
# (https://github.com/gwww/elkm1), which is licensed under the MIT License and
# carries the notice "Copyright (c) 2018 Glenn Waters". The full MIT notice is in
# LICENSE.elkm1-lib in this directory. This file was modified in this
# repository, and the modifications are licensed under the Apache License 2.0.
# See LICENSE and NOTICE.md in custom_components/elkm1/.
"""Automation task element and collection."""

from __future__ import annotations

from time import time
from typing import TYPE_CHECKING

from .const import Max, TextDescriptions
from .elements import Element, Elements
from .message import tn_encode
from .notify import Notifier

if TYPE_CHECKING:
    from .connection import Connection


class Task(Element):
    """One automation task."""

    def __init__(self, index: int, connection: Connection, notifier: Notifier) -> None:
        super().__init__(index, connection, notifier)
        self.last_change: float | None = None

    def activate(self) -> None:
        """Activate this task."""
        self._connection.send(tn_encode(self._index))


class Tasks(Elements[Task]):
    """All tasks."""

    def __init__(self, connection: Connection, notifier: Notifier) -> None:
        super().__init__(connection, notifier, Task, Max.TASKS.value)
        notifier.attach("TC", self._tc_handler)

    def sync(self) -> None:
        """Request names for every task."""
        self.get_descriptions(TextDescriptions.TASK.value)

    def _tc_handler(self, task: int) -> None:
        self.elements[task].setattr("last_change", time(), True)
