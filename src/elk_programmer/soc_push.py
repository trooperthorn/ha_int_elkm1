"""Forward the app's audit chain to HA SOC's ``ha_soc.ingest_audit`` service.

Every line of ``audit.jsonl`` is one record whose hash commits to the line
before it. HA SOC verifies that chain on receipt and keeps the last record
it accepted per source, so this client only has to send what HA SOC has
not yet acknowledged, in order, and resume from where HA SOC says it is.
The line number is the sequence number; it is transport ordering, not part
of the hash. The per-source secret is generated once, kept under the data
directory with restrictive permissions, and pinned by HA SOC on the first
accepted call. See docs/programmer/app.md, "Audit forwarding to HA SOC".
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
from pathlib import Path
from typing import Any

from .hass import HomeAssistant, HomeAssistantError
from .security import write_secret_file

_LOGGER = logging.getLogger(__name__)

SOURCE = "elk_programmer"
BATCH_MAX = 200
SECRET_BYTES = 32


class SocPusher:
    """Sends unacknowledged audit lines to HA SOC; safe to call often."""

    def __init__(self, hass: HomeAssistant, data_dir: Path, audit_path: Path) -> None:
        self._hass = hass
        self._audit_path = audit_path
        self._state_path = data_dir / "soc_push.json"
        self._secret_path = data_dir / "soc_secret"
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[dict[str, Any]] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self.last_seq = 0
        self.last_error: str | None = None
        # Byte offset in the audit file just past line ``_pos_seq``, a line HA SOC
        # has acknowledged; the next read starts there instead of at line one.
        self._pos = 0
        self._pos_seq = 0
        self._secret: str | None = None
        self._load()

    def _load(self) -> None:
        try:
            data = json.loads(self._state_path.read_text(encoding="utf-8"))
            self.last_seq = int(data.get("last_seq", 0))
        except (OSError, ValueError):
            self.last_seq = 0

    def _save(self) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        self._state_path.write_text(json.dumps({"last_seq": self.last_seq}), encoding="utf-8")

    def secret(self) -> str:
        if self._secret is not None:
            return self._secret
        if not self._secret_path.is_file():
            write_secret_file(self._secret_path, secrets.token_hex(SECRET_BYTES))
        self._secret = self._secret_path.read_text(encoding="utf-8").strip()
        return self._secret

    def _pending(self) -> list[dict[str, Any]]:
        """Records after ``last_seq`` with their line numbers as ``seq``.

        Reading resumes from the remembered byte offset of the last
        acknowledged line, so each push costs only the new lines rather than
        a re-read of the whole log. The offset is dropped and the file read
        from the start when HA SOC moves its head backwards (a gap) or the
        file is shorter than the offset.
        """
        if not self._audit_path.is_file():
            return []
        if self._pos_seq > self.last_seq or self._audit_path.stat().st_size < self._pos:
            self._pos = self._pos_seq = 0
        out: list[dict[str, Any]] = []
        with self._audit_path.open("rb") as fh:
            fh.seek(self._pos)
            seq = self._pos_seq
            while True:
                raw = fh.readline()
                if not raw.endswith(b"\n"):
                    break  # end of file, or a line still being written
                seq += 1
                if seq <= self.last_seq:
                    self._pos, self._pos_seq = fh.tell(), seq
                    continue
                line = raw.decode("utf-8")
                if not line.strip():
                    continue
                entry = json.loads(line)
                out.append(
                    {
                        "seq": seq,
                        "time": entry["time"],
                        "event": entry["event"],
                        "user_id": entry.get("user_id") or None,
                        "user_name": entry.get("user_name") or None,
                        "details": entry.get("details") or {},
                        "previous": entry.get("previous", ""),
                        "hash": entry["hash"],
                    }
                )
                if len(out) >= BATCH_MAX:
                    break
        return out

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def attach(self, loop: asyncio.AbstractEventLoop) -> None:
        """Remember the event loop; audit records are written from worker threads too."""
        self._loop = loop

    def schedule(self) -> None:
        """Start a push unless one is already running; safe from any thread, never blocks.

        The audit log calls this after every record, and many records come
        from synchronous endpoints that run on a worker thread, so the task
        is created on the loop thread through call_soon_threadsafe. Before
        the loop is attached (startup) the record waits for the catch-up push.
        """
        if self._loop is None or self._loop.is_closed():
            return
        self._loop.call_soon_threadsafe(self._start_on_loop)

    def _start_on_loop(self) -> None:
        if self.running:
            return
        self._task = asyncio.get_running_loop().create_task(self.push())

    async def push(self) -> dict[str, Any]:
        """Send pending records until HA SOC is caught up or refuses."""
        async with self._lock:
            sent_total = 0
            while True:
                batch = self._pending()
                if not batch:
                    self.last_error = None
                    return {"sent": sent_total, "last_seq": self.last_seq, "error": None}
                try:
                    reply = await self._hass.call_service(
                        "ha_soc",
                        "ingest_audit",
                        {"source": SOURCE, "secret": self.secret(), "records": batch},
                        return_response=True,
                    )
                except HomeAssistantError as err:
                    self.last_error = str(err)
                    _LOGGER.warning("audit forwarding to HA SOC failed: %s", err)
                    return {"sent": sent_total, "last_seq": self.last_seq, "error": str(err)}
                response = (reply or {}).get("service_response", reply) or {}
                accepted = int(response.get("accepted") or 0)
                acked = response.get("last_seq")
                sent_total += accepted
                if isinstance(acked, int) and acked > self.last_seq:
                    self.last_seq = acked
                    self._save()
                rejected = response.get("rejected")
                if rejected == "gap" and isinstance(acked, int):
                    # HA SOC holds fewer records than we do; resume from its head.
                    if acked < self.last_seq:
                        self.last_seq = acked
                        self._save()
                    continue
                if rejected:
                    self.last_error = str(rejected)
                    _LOGGER.error("HA SOC refused audit records: %s", rejected)
                    return {"sent": sent_total, "last_seq": self.last_seq, "error": str(rejected)}
                if accepted == 0:
                    return {"sent": sent_total, "last_seq": self.last_seq, "error": None}
