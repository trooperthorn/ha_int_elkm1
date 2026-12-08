# The read loop in _entry_read_stream keeps a few lines of the read loop in
# elkm1_lib/connection.py of elkm1-lib 2.2.15 (https://github.com/gwww/elkm1),
# which is licensed under the MIT License and carries the notice "Copyright (c)
# 2018 Glenn Waters". The full MIT notice is in helpers/elk/LICENSE.elkm1-lib.
# Those lines were modified in this repository, and the modifications are
# licensed under the Apache License 2.0. See LICENSE and NOTICE.md in
# custom_components/elkm1/.
"""Entry-owned transport lifecycle for Elk-M1 connections.

Drives `helpers/elk/connection.py`'s `Connection` directly - no more
monkey-patching another package's bound methods, since this repo now owns
`Connection` itself (see docs/decisions.md 2026-09-05).
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from typing import Any

from .baud_probe import BaudProbeError, open_probed_serial, probe_baud
from .elk import Elk
from .elk.connection import Connection
from .elk.message import decode, kc_detail_decode, redact_frame
from .elk.util import parse_url
from .framing import MAX_FRAME_CHARS, extract_frames

_LOGGER = logging.getLogger(__name__)

INITIAL_RETRY_DELAY = 1
MAX_RETRY_DELAY = 60


class ConnectionTimeoutError(Exception):
    """A validation connection never received an ELK response."""


async def _entry_read_stream(connection: Connection, reader: asyncio.StreamReader) -> None:
    """Read, validate, correlate, and dispatch every manufacturer-valid frame."""
    read_buffer = ""
    while True:
        data = await reader.read(500)
        if not data:
            break
        read_buffer += data.decode("ISO-8859-1")
        frames, read_buffer = extract_frames(read_buffer)
        if len(read_buffer) > MAX_FRAME_CHARS:
            _LOGGER.error("Discarding overlength unterminated ELK-M1 input")
            read_buffer = ""

        for line in frames:
            if len(line) > MAX_FRAME_CHARS:
                _LOGGER.error("Discarding overlength ELK-M1 frame")
                continue
            _LOGGER.debug("ELK-M1 received frame '%s'", redact_frame(line))
            try:
                decoded = decode(line)
            except (ValueError, AttributeError) as err:
                _LOGGER.error("Invalid ELK-M1 message '%s': %s", redact_frame(line), err)
                if "Bad checksum" in str(err):
                    # Diagnostic for the 2026-09 RR-checksum investigation
                    # (docs/decisions.md): every frame from the same read(),
                    # so a mis-split between adjacent frames is visible.
                    # Debug level and redacted: frames can carry user codes.
                    _LOGGER.debug(
                        "Bad-checksum diagnostic: %d frame(s) this read, hex=%s",
                        len(frames),
                        [redact_frame(f).encode("ISO-8859-1").hex() for f in frames],
                    )
                continue

            if decoded is None:
                continue

            # Publish the full v1.90 KC fields before the plain KC callback,
            # so the key event is complete by the time it's read.
            if detail := kc_detail_decode(line):
                connection._notifier.notify("KC_DETAIL", detail)

            command, payload = decoded
            if command == connection.awaiting_response_command:
                # Correlation happens only after full length/checksum/decode success.
                connection.response_received.set()
            connection._notifier.notify(command, payload)


async def _entry_connect(connection: Connection) -> None:
    """Own one entry's open, stream supervision, and reconnect loop."""
    _LOGGER.info("Connecting to ElkM1 at %s", connection.url)
    dest = parse_url(connection.url)
    cached_baud: int | None = connection.cached_baud

    while True:
        retry_delay = connection.retry_delay
        try:
            async with asyncio.timeout(30):
                baud, reader, connection.writer = await open_probed_serial(dest, cached_baud)
                connection.cached_baud = baud
                cached_baud = baud
                if connection.on_baud_detected:
                    connection.on_baud_detected(baud)
        except asyncio.CancelledError:
            raise
        except Exception as err:
            # Any failure, including one this loop did not anticipate (a
            # serialx error outside OSError, or an exception raised by the
            # on_baud_detected callback), backs off and retries; it must never
            # end the reconnect loop for good.
            if not isinstance(err, (TimeoutError, ValueError, OSError, BaudProbeError)):
                _LOGGER.exception("Unexpected error connecting to ElkM1")
            next_delay = min(MAX_RETRY_DELAY, retry_delay * 2)
            connection.retry_delay = next_delay
            if connection.on_failure:
                connection.on_failure(_failure_category(err), str(err))
            _LOGGER.warning(
                "Error connecting to ElkM1 (%s). Retrying in %d seconds", err, retry_delay
            )
            await asyncio.sleep(retry_delay)
            continue

        stream_tasks = {
            asyncio.create_task(_entry_read_stream(connection, reader), name="elkm1-read-stream"),
            asyncio.create_task(connection._write_stream(), name="elkm1-write-stream"),
        }
        connection.tasks.update(stream_tasks)
        if connection.on_transport_connected:
            connection.on_transport_connected()
        connection._notifier.notify("connected", {})

        failure: BaseException | None = None
        try:
            done, _pending = await asyncio.wait(stream_tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if not task.cancelled() and (task_error := task.exception()) is not None:
                    failure = task_error
                    break
            if failure is None:
                failure = ConnectionError("ELK transport stream closed")
        except asyncio.CancelledError:
            await _async_close_transport(connection, stream_tasks)
            raise

        await _async_close_transport(connection, stream_tasks)
        connection._notifier.notify("disconnected", {})
        if connection.on_failure:
            connection.on_failure(_failure_category(failure), str(failure))
        connection.retry_delay = min(MAX_RETRY_DELAY, connection.retry_delay * 2)
        await asyncio.sleep(connection.retry_delay)


async def _async_close_transport(connection: Connection, tasks: set[asyncio.Task[Any]]) -> None:
    """Cancel and await all streams, then close and await the writer."""
    current = asyncio.current_task()
    for task in tasks:
        if task is not current and not task.done():
            task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    connection.tasks.difference_update(tasks)

    writer = connection.writer
    connection.writer = None
    connection.reset_queue()
    if writer is not None:
        writer.close()
        wait_closed = getattr(writer, "wait_closed", None)
        if wait_closed is not None:
            with suppress(OSError, ConnectionError):
                await wait_closed()


def _failure_category(err: BaseException) -> str:
    """Return a stable diagnostics category for a transport failure."""
    if isinstance(err, BaudProbeError):
        return "serial_probe"
    if isinstance(err, TimeoutError):
        return "timeout"
    if isinstance(err, OSError):
        return "transport"
    return "configuration"


class ElkConnectionManager:
    """Own exactly one connection task and all transport shutdown work."""

    def __init__(
        self,
        elk: Elk,
        *,
        cached_baud: int | None = None,
        on_baud_detected: Any = None,
    ) -> None:
        self.elk = elk
        self.connection = elk.connection
        self._connect_task: asyncio.Task[None] | None = None
        self._ever_connected = False
        self.transport_state = "stopped"
        self.login_state = "unknown"
        self.reconnect_count = 0
        self.last_failure_category: str | None = None
        self.last_failure: str | None = None
        self.detected_baud = cached_baud

        self.connection.retry_delay = INITIAL_RETRY_DELAY
        self.connection.on_failure = self._on_failure
        self.connection.on_transport_connected = self._on_transport_connected
        if cached_baud is not None:
            self.connection.cached_baud = cached_baud
        self.connection.on_baud_detected = self._wrap_baud_callback(on_baud_detected)

    def _wrap_baud_callback(self, callback: Any) -> Any:
        def _detected(baud: int) -> None:
            self.detected_baud = baud
            if callback is not None:
                callback(baud)

        return _detected

    def _on_transport_connected(self) -> None:
        if self._ever_connected:
            self.reconnect_count += 1
        self._ever_connected = True
        self.transport_state = "connected"

    def _on_failure(self, category: str, message: str) -> None:
        self.transport_state = "reconnecting"
        self.last_failure_category = category
        self.last_failure = message

    def mark_disconnected(self) -> None:
        """Record a library disconnect notification."""
        if self.transport_state != "stopped":
            self.transport_state = "reconnecting"

    def mark_login(self, succeeded: bool) -> None:
        """Record login state and reset backoff only after accepted login."""
        self.login_state = "authenticated" if succeeded else "rejected"
        if succeeded:
            self.connection.retry_delay = INITIAL_RETRY_DELAY
            self.last_failure_category = None
            self.last_failure = None
        else:
            self.last_failure_category = "authentication"
            self.last_failure = "ELK-M1 rejected the connection"

    def start(self) -> asyncio.Task[None]:
        """Start or return the owned connection task."""
        if self._connect_task is None or self._connect_task.done():
            self.transport_state = "connecting"
            self._connect_task = asyncio.create_task(
                _entry_connect(self.connection), name="elkm1-connect"
            )
        return self._connect_task

    async def async_stop(self) -> None:
        """Cancel the owned task, disconnect, and await all stream cleanup."""
        self.transport_state = "stopped"
        connect_task = self._connect_task
        self._connect_task = None
        if connect_task is not None and not connect_task.done():
            connect_task.cancel()
            with suppress(asyncio.CancelledError):
                await connect_task

        connection_tasks = set(self.connection.tasks)
        if self.connection.writer is not None or connection_tasks:
            writer = self.connection.writer
            self.connection.disconnect()
            if connection_tasks:
                await asyncio.gather(*connection_tasks, return_exceptions=True)
            if writer is not None:
                wait_closed = getattr(writer, "wait_closed", None)
                if wait_closed is not None:
                    with suppress(OSError, ConnectionError):
                        await wait_closed()


async def validate_serial_port(port: str, cached_baud: int | None = None) -> int:
    """Verify a selected serial port and return its detected ELK baud."""
    return await probe_baud(port, cached_baud)
