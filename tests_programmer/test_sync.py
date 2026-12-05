"""Bulk receive against a scripted panel that answers some items and not others."""

from __future__ import annotations

import asyncio

import pytest

from elk_programmer.model import specs
from elk_programmer.model.account import Account
from elk_programmer.model.records import encode_record
from elk_programmer.protocol import messages as m
from elk_programmer.protocol.framing import Decoder, Kind, crc16, encode_frame
from elk_programmer.protocol.session import Session, WriteRefused
from elk_programmer.protocol.sync import read_record, receive_all, send_record

from .fake_panel import CrcPanel


class ScriptedPanel:
    """Answers reads for the records it holds; silent for anything else."""

    def __init__(self, records: dict[tuple[int, int, int], bytes]) -> None:
        self.records = records
        self.decoder = Decoder()
        self._inbox: asyncio.Queue[bytes] = asyncio.Queue()
        self.writes: list[bytes] = []

    async def write(self, data: bytes) -> None:
        for ev in self.decoder.feed(data):
            if ev.kind is not Kind.MESSAGE:
                continue
            op, sub, hi, lo = ev.body[:4]
            item = (hi << 8) | lo
            if op & 0x80:
                self.writes.append(ev.body)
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
        pass


async def test_receive_all_merges_and_reports() -> None:
    area = {**{f.name: 0 for f in specs.AREA.fields}, "PName": "House", "PExit1": 60}
    zone = {
        **{f.name: 0 for f in specs.ZONE.fields},
        "ZnZoneName": "Front Door",
        "ZnFunction": 1,
        "ZnVoice": [0] * 6,
    }
    panel = ScriptedPanel(
        {
            (0x03, 0, 1): encode_record(specs.AREA, area),
            (0x05, 0, 1): encode_record(specs.ZONE, zone),
            (0x05, 0, 2): encode_record(specs.ZONE, {**zone, "ZnZoneName": "Garage"}),
        }
    )
    session = Session(panel)
    acct = Account.blank()
    acct.record("zone", 1)["ZnZoneName"] = "Old name"
    seen: list[str] = []
    report = await receive_all(
        session,
        acct,
        progress=lambda t, i, n, msg: seen.append(msg),
        tables=("area", "zone"),
        limits={"area": 2, "zone": 3},
    )
    assert report.read == {"area": 1, "zone": 2}
    assert report.unanswered == {"area": [2], "zone": [3]}
    assert report.changed == {"area": [1], "zone": [1, 2]}
    assert acct.record("area", 1)["PName"] == "House"
    assert acct.record("zone", 1)["ZnZoneName"] == "Front Door"
    assert acct.record("zone", 2)["ZnZoneName"] == "Garage"
    assert "Areas 2: no reply" in seen


async def test_send_record_writes_encoded_bytes() -> None:
    panel = CrcPanel({(m.Record.AREA, 0, 1): bytes(specs.AREA.size)})
    session = Session(panel)
    acct = Account.blank()
    await read_record(session, "area", 1)
    acct.record("area", 1)["PName"] = "House"
    reply = await send_record(session, acct, "area", 1)
    assert reply[:4] == bytes.fromhex("83000001")
    assert panel.writes[0][4:] == encode_record(specs.AREA, acct.record("area", 1))
    assert m.Record.AREA | 0x80 == 0x83


async def test_send_refused_until_the_record_was_read_in_this_session() -> None:
    """P-M10: a write needs a copy received in this session to compare against."""
    panel = CrcPanel({(m.Record.AREA, 0, 1): bytes(specs.AREA.size)})
    session = Session(panel)
    with pytest.raises(WriteRefused, match="not been read"):
        await send_record(session, Account.blank(), "area", 1)
    assert panel.writes == [] and panel.crc_queries == 0


async def test_send_refused_when_the_panel_copy_changed_since_receive() -> None:
    """P-M10: the panel's CRC must equal the CRC of the copy received in this session."""
    area = bytes(specs.AREA.size)
    panel = CrcPanel({(m.Record.AREA, 0, 1): area})
    session = Session(panel)
    acct = Account.blank()
    await receive_all(session, acct, tables=("area",), limits={"area": 1})
    assert session.received_crcs[("area", 1)] == crc16(area)
    # Someone changes the record at a keypad after the receive.
    panel.crc_override[(m.Record.AREA, 1)] = crc16(area) ^ 0xFFFF
    with pytest.raises(WriteRefused, match="changed on the panel"):
        await send_record(session, acct, "area", 1)
    assert panel.writes == []
    # Read again, and the write goes; the written copy becomes the new reference.
    del panel.crc_override[(m.Record.AREA, 1)]
    await read_record(session, "area", 1)
    acct.record("area", 1)["PName"] = "House"
    await send_record(session, acct, "area", 1)
    payload = encode_record(specs.AREA, acct.record("area", 1))
    assert panel.writes[-1][4:] == payload
    assert session.received_crcs[("area", 1)] == crc16(payload)
    # A second write right away passes, because the panel now holds what was sent.
    await send_record(session, acct, "area", 1)
    assert len(panel.writes) == 2
