"""Session behaviour against a scripted fake panel: retries, ACKs, hang-ups."""

from __future__ import annotations

import asyncio

import pytest

from elk_programmer.protocol import messages as m, session as session_mod
from elk_programmer.protocol.framing import encode_frame
from elk_programmer.protocol.session import Disconnected, Session, Timeout, WrongReply


class FakePanel:
    """Replies are queued per request; ``None`` means stay silent once."""

    def __init__(self) -> None:
        self.sent: list[bytes] = []
        self.replies: list[bytes | None] = []
        self._inbox: asyncio.Queue[bytes] = asyncio.Queue()
        self.closed = False

    async def write(self, data: bytes) -> None:
        self.sent.append(data)
        if self.replies:
            reply = self.replies.pop(0)
            if reply is not None:
                await self._inbox.put(reply)

    async def read(self, timeout: float) -> bytes:
        try:
            return await asyncio.wait_for(self._inbox.get(), timeout)
        except TimeoutError:
            return b""

    async def close(self) -> None:
        self.closed = True


def framed(body: bytes) -> bytes:
    return encode_frame(body)


async def test_login_parses_reply_and_starts_keepalive() -> None:
    panel = FakePanel()
    reply = bytearray(43)
    reply[0] = 0x7F
    reply[4:7] = bytes([5, 3, 18])
    panel.replies = [framed(bytes(reply))]
    session = Session(panel)
    info = await session.login("246801")
    assert info.firmware == "5.3.18"
    assert panel.sent[0] == framed(m.login("246801").body)
    assert session._keepalive is not None
    session._keepalive.cancel()


async def test_retry_then_success_and_timeout() -> None:
    panel = FakePanel()
    body = bytes([0x03, 0, 0, 1]) + bytes(range(24))
    panel.replies = [None, framed(body)]
    session = Session(panel)
    req = m.Request(m.read_record(m.Record.AREA, 1).body, expect=0x03, attempts=2, timeout_ms=50)
    assert await session.send_receive(req) == body
    assert len(panel.sent) == 2
    panel.replies = [None, None]
    with pytest.raises(Timeout):
        await session.send_receive(req)


async def test_read_record_slices_payload_and_checks_size() -> None:
    panel = FakePanel()
    body = bytes([0x05, 0, 0, 7]) + bytes(32)
    panel.replies = [framed(body)]
    session = Session(panel)
    assert await session.read_record(m.Record.ZONE, 7, 32) == bytes(32)
    panel.replies = [framed(bytes([0x05, 0, 0, 7]) + bytes(10))] * 4
    with pytest.raises(WrongReply):
        await session.read_record(m.Record.ZONE, 7, 32)


async def test_wrong_opcode_ack_and_panel_disconnect() -> None:
    panel = FakePanel()
    session = Session(panel)
    req = m.Request(bytes([0x03, 0, 0, 1]), expect=0x03, attempts=1, timeout_ms=50)
    panel.replies = [framed(bytes([0x04, 0, 0, 1]))]
    with pytest.raises(WrongReply):
        await session.send_receive(req)
    ack_req = m.Request(bytes([0xFF, 0, 0, 0x0C, 1]), expect=m.ACK_RESULT, attempts=1)
    panel.replies = [bytes([0x10, 0x06])]
    assert await session.send_receive(ack_req) == b""
    panel.replies = [framed(bytes([0x7F, 0x01, 0x00, 0xA5]))]
    with pytest.raises(Disconnected):
        await session.send_receive(req)
    assert [t.direction for t in session.trace][:2] == ["tx", "rx"]


async def test_close_sends_disconnect_and_closes_transport() -> None:
    panel = FakePanel()
    session = Session(panel)
    panel.replies = [framed(bytes([0x7F, 0, 0, 0xA5]))]
    await session.close()
    assert panel.sent[-1] == framed(m.disconnect().body)
    assert panel.closed


class BrokenPanel(FakePanel):
    """Every write fails the way a reset TCP connection does."""

    async def write(self, data: bytes) -> None:
        raise ConnectionResetError("reset by peer")


async def test_tcp_read_raises_disconnected_at_eof() -> None:
    """P-M2: at EOF StreamReader.read returns b"" at once; the session must not spin on it."""
    reader = asyncio.StreamReader()
    reader.feed_eof()
    transport = session_mod.TcpTransport(reader, None)  # type: ignore[arg-type]
    with pytest.raises(Disconnected):
        await transport.read(5.0)

    class EofTransport:
        writes = 0

        async def write(self, data: bytes) -> None:
            self.writes += 1

        read = transport.read

        async def close(self) -> None:
            pass

    session = Session(EofTransport())
    req = m.Request(bytes([0x03, 0, 0, 1]), expect=0x03, attempts=3, timeout_ms=5000)
    loop = asyncio.get_running_loop()
    started = loop.time()
    with pytest.raises(Disconnected):
        await session.send_receive(req)
    # Raised on the first attempt, not after three 5-second waits of busy looping.
    assert loop.time() - started < 1.0


async def test_open_connection_has_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """P-M8: a panel address that never answers cannot hang the connect forever."""

    async def never(*args: object, **kwargs: object) -> None:
        await asyncio.sleep(3600)

    monkeypatch.setattr(session_mod.asyncio, "open_connection", never)
    monkeypatch.setattr(session_mod, "CONNECT_TIMEOUT", 0.05)
    with pytest.raises(TimeoutError):
        await session_mod.TcpTransport.connect("192.0.2.1", 2101)


async def test_empty_frame_is_a_wrong_reply_not_an_index_error() -> None:
    panel = FakePanel()
    session = Session(panel)
    # DLE STX DLE ETX and the CRC of nothing (zero): a valid frame with an empty body.
    panel.replies = [bytes([0x10, 0x02, 0x10, 0x03, 0x00, 0x00])]
    req = m.Request(bytes([0x03, 0, 0, 1]), expect=0x03, attempts=1, timeout_ms=200)
    with pytest.raises(WrongReply, match="empty"):
        await session.send_receive(req)


async def test_trace_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session_mod, "TRACE_MAX", 10)
    panel = FakePanel()
    session = Session(panel)
    req = m.Request(bytes([0x03, 0, 0, 1]), expect=0x03, attempts=1, timeout_ms=10)
    for _ in range(30):
        with pytest.raises(Timeout):
            await session.send_receive(req)
    assert len(session.trace) == 10


async def test_close_closes_the_transport_even_when_the_disconnect_fails() -> None:
    panel = BrokenPanel()
    session = Session(panel)
    await session.close()
    assert panel.closed


async def test_keepalive_failure_reports_the_session_lost(monkeypatch: pytest.MonkeyPatch) -> None:
    """A dead keepalive closes the transport and tells the owner to drop the session."""
    monkeypatch.setattr(session_mod, "KEEPALIVE_TICK", 0.01)
    monkeypatch.setattr(session_mod, "KEEPALIVE_INTERVAL", 0.0)
    panel = BrokenPanel()
    lost: list[Session] = []
    session = Session(panel, on_lost=lost.append)
    await asyncio.wait_for(session._keepalive_loop(), 2.0)
    assert lost == [session]
    assert panel.closed
