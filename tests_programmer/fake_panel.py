"""A scripted RP panel for tests: answers reads, CRC queries, and writes from a record store."""

from __future__ import annotations

import asyncio

from elk_programmer.protocol import messages as m
from elk_programmer.protocol.framing import Decoder, Kind, crc16, encode_frame


class CrcPanel:
    """Holds records keyed by (read opcode, sub, item); silent for anything it lacks.

    A CRC query (``7E <record> <item>``) answers with the CRC of the stored
    payload, or with ``crc_override`` when a test wants the panel's copy to
    look changed. A write stores the new payload and acknowledges with the
    write opcode, as the panel does.
    """

    def __init__(self, records: dict[tuple[int, int, int], bytes] | None = None) -> None:
        self.records = dict(records or {})
        self.crc_override: dict[tuple[int, int], int] = {}
        self.decoder = Decoder()
        self._inbox: asyncio.Queue[bytes] = asyncio.Queue()
        self.writes: list[bytes] = []
        self.crc_queries = 0
        self.closed = False

    async def write(self, data: bytes) -> None:
        for ev in self.decoder.feed(data):
            if ev.kind is not Kind.MESSAGE:
                continue
            op, sub, hi, lo = ev.body[:4]
            item = (hi << 8) | lo
            if op == m.GROUP_CRC:
                self.crc_queries += 1
                stored = next(
                    (v for (o, _s, i), v in self.records.items() if o == sub and i == item), None
                )
                if stored is None:
                    continue
                crc = self.crc_override.get((sub, item), crc16(stored))
                await self._inbox.put(
                    encode_frame(bytes([op, sub, hi, lo, (crc >> 8) & 0xFF, crc & 0xFF]))
                )
            elif op & m.WRITE_BIT and op != m.SYSTEM:
                self.writes.append(ev.body)
                self.records[(op & ~m.WRITE_BIT, sub, item)] = ev.body[4:]
                await self._inbox.put(encode_frame(bytes([op, sub, hi, lo])))
            elif op == m.SYSTEM:
                # Disconnect and keepalive: answer with the system opcode.
                await self._inbox.put(encode_frame(bytes([op, sub, hi, lo])))
            elif (op, sub, item) in self.records:
                await self._inbox.put(
                    encode_frame(bytes([op, sub, hi, lo]) + self.records[(op, sub, item)])
                )

    async def read(self, timeout: float) -> bytes:
        try:
            return await asyncio.wait_for(self._inbox.get(), timeout)
        except TimeoutError:
            return b""

    async def close(self) -> None:
        self.closed = True
