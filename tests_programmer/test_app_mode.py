"""App mode through the HTTP surface: allow-list, passphrase, sessions, writes."""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from elk_programmer import security
from elk_programmer.model import specs
from elk_programmer.model.account import Account
from elk_programmer.protocol import messages as m
from elk_programmer.protocol.session import Session

from .fake_panel import CrcPanel

INGRESS = (security.INGRESS_PROXY, 50000)
LOCAL = "127.0.0.1:8765"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("ELK_PROGRAMMER_MODE", "app")
    monkeypatch.setenv("ELK_PROGRAMMER_DATA", str(tmp_path))
    monkeypatch.setenv("ELK_PROGRAMMER_ALLOWED_USERS", "alice-id, bob-id")
    monkeypatch.setenv("ELK_PROGRAMMER_IDLE_MINUTES", "0")
    monkeypatch.setenv("ELK_PROGRAMMER_READ_ONLY", "false")
    monkeypatch.setattr(security, "FAILURE_DELAY", 0.0)
    monkeypatch.setattr(security, "SCRYPT_N", 2**8)
    from elk_programmer.web import app as web_app

    module = importlib.reload(web_app)
    # Requests arrive from the Supervisor's ingress proxy, as they do in production.
    with TestClient(module.app, client=INGRESS) as c:
        yield c


def hdr(user: str, name: str = "") -> dict[str, str]:
    return {
        "X-Remote-User-Id": user,
        "X-Remote-User-Name": name or user,
    }


def test_unlisted_user_is_refused_everywhere(client: TestClient) -> None:
    assert client.get("/", headers=hdr("mallory")).status_code == 403
    assert client.get("/api/auth/status", headers=hdr("mallory")).status_code == 403
    assert client.get("/api/specs", headers=hdr("mallory")).status_code == 403
    assert client.get("/api/specs").status_code == 403


def test_setup_then_login_then_api(client: TestClient) -> None:
    status = client.get("/api/auth/status", headers=hdr("alice-id", "Alice")).json()
    assert status["mode"] == "app" and not status["set_up"] and not status["logged_in"]
    assert client.get("/api/specs", headers=hdr("alice-id")).status_code == 401
    r = client.post(
        "/api/auth/login", json={"passphrase": "whatever you like"}, headers=hdr("alice-id")
    )
    assert r.status_code == 409
    r = client.post(
        "/api/auth/setup",
        json={"passphrase": "correct horse battery"},
        headers=hdr("alice-id", "Alice"),
    )
    assert r.status_code == 200
    assert client.cookies.get("elk_session")
    assert client.get("/api/specs", headers=hdr("alice-id")).status_code == 200
    # Second setup is refused; the cookie does not transfer to another user.
    assert (
        client.post(
            "/api/auth/setup", json={"passphrase": "another passphrase"}, headers=hdr("bob-id")
        ).status_code
        == 400
    )
    assert client.get("/api/specs", headers=hdr("bob-id")).status_code == 401
    status = client.get("/api/auth/status", headers=hdr("alice-id")).json()
    assert status["logged_in"] and not status["can_write"] and status["audit_intact"]


def test_writes_need_step_up_and_read_only_wins(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.post(
        "/api/auth/setup", json={"passphrase": "correct horse battery"}, headers=hdr("alice-id")
    )
    body = {"spec": "area", "number": 1, "dry_run": False}
    assert client.post("/api/panel/write", json=body, headers=hdr("alice-id")).status_code == 403
    assert (
        client.post(
            "/api/panel/write", json={**body, "dry_run": True}, headers=hdr("alice-id")
        ).status_code
        == 200
    )
    r = client.post(
        "/api/auth/step_up", json={"passphrase": "wrong passphrase!"}, headers=hdr("alice-id")
    )
    assert r.status_code == 401
    r = client.post(
        "/api/auth/step_up", json={"passphrase": "correct horse battery"}, headers=hdr("alice-id")
    )
    assert r.status_code == 200
    # Stepped up but no panel session: the write is refused for that reason, not for auth.
    assert client.post("/api/panel/write", json=body, headers=hdr("alice-id")).status_code == 409
    from elk_programmer.web import app as web_app

    monkeypatch.setattr(web_app.settings, "read_only", True)
    assert client.post("/api/panel/write", json=body, headers=hdr("alice-id")).status_code == 403
    audit = client.get("/api/audit", headers=hdr("alice-id")).json()
    assert audit["intact"]
    assert [e["event"] for e in audit["entries"]][:4] == [
        "setup",
        "login",
        "login_failed",
        "step_up",
    ]


def test_lockout_over_http(client: TestClient) -> None:
    client.post(
        "/api/auth/setup", json={"passphrase": "correct horse battery"}, headers=hdr("alice-id")
    )
    client.post("/api/auth/logout", headers=hdr("alice-id"))
    for _ in range(security.LOCKOUT_FAILURES - 1):
        assert (
            client.post(
                "/api/auth/login", json={"passphrase": "nope nope nope"}, headers=hdr("bob-id")
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/auth/login", json={"passphrase": "nope nope nope"}, headers=hdr("bob-id")
        ).status_code
        == 429
    )
    assert (
        client.post(
            "/api/auth/login", json={"passphrase": "correct horse battery"}, headers=hdr("bob-id")
        ).status_code
        == 429
    )
    # The lockout is bob's alone: alice, who did nothing wrong, still gets in.
    assert (
        client.post(
            "/api/auth/login", json={"passphrase": "correct horse battery"}, headers=hdr("alice-id")
        ).status_code
        == 200
    )


# --- Hardening (security/programmer-app-hardening) -------------------------------------


def _setup(client: TestClient, user: str = "alice-id") -> None:
    r = client.post(
        "/api/auth/setup", json={"passphrase": "correct horse battery"}, headers=hdr(user)
    )
    assert r.status_code == 200, r.text


def _audit_events(tmp_path: Path) -> list[dict[str, Any]]:
    path = tmp_path / "audit.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _web() -> Any:
    from elk_programmer.web import app as web_app

    return web_app


def test_forged_identity_from_another_container_is_refused_unaudited(
    client: TestClient, tmp_path: Path
) -> None:
    """P-H1: X-Remote-User-Id is believed only from the ingress proxy's address."""
    module = _web()
    _setup(client)
    before = len(_audit_events(tmp_path))
    with TestClient(module.app, client=("172.30.33.7", 40000)) as other:
        for path in ("/", "/api/auth/status", "/api/specs"):
            assert other.get(path, headers=hdr("alice-id")).status_code == 403
        r = other.post(
            "/api/auth/login",
            json={"passphrase": "correct horse battery"},
            headers=hdr("alice-id"),
        )
        assert r.status_code == 403
        # Not even a lockout can be driven from outside ingress.
        for _ in range(security.LOCKOUT_FAILURES + 1):
            other.post("/api/auth/login", json={"passphrase": "x" * 12}, headers=hdr("bob-id"))
        with (
            pytest.raises(WebSocketDisconnect) as closed,
            other.websocket_connect("/ws/trace", headers=hdr("alice-id")) as ws,
        ):
            ws.receive_text()
        assert closed.value.code == 4403
    # Nothing from the forged requests reached the audit log.
    assert len(_audit_events(tmp_path)) == before
    assert (
        client.post(
            "/api/auth/login", json={"passphrase": "correct horse battery"}, headers=hdr("bob-id")
        ).status_code
        == 200
    )


def test_trace_socket_checks_origin_in_app_mode(client: TestClient) -> None:
    """P-M6: a page on another site cannot open the trace socket with the user's cookie."""
    _setup(client)
    with (
        pytest.raises(WebSocketDisconnect) as closed,
        client.websocket_connect(
            "/ws/trace", headers={**hdr("alice-id"), "Origin": "https://evil.example"}
        ) as ws,
    ):
        ws.receive_text()
    assert closed.value.code == 4403
    with client.websocket_connect(
        "/ws/trace",
        headers={**hdr("alice-id"), "Origin": "https://ha.example:8123", "Host": "ha.example:8123"},
    ):
        pass


def test_passphrase_over_the_cap_is_rejected_before_hashing(client: TestClient) -> None:
    r = client.post(
        "/api/auth/setup",
        json={"passphrase": "x" * (security.PASSPHRASE_MAX + 1)},
        headers=hdr("alice-id"),
    )
    assert r.status_code == 422


def test_status_polls_do_not_keep_the_session_alive(client: TestClient) -> None:
    """P-M4: the page's background polls must not refresh the idle timer."""
    module = _web()
    _setup(client)
    clock = [module.state.access.clock()]
    module.state.access.clock = lambda: clock[0]
    for _ in range(8):
        clock[0] += security.SESSION_TTL / 4
        client.get("/api/panel/status", headers=hdr("alice-id"))
        client.get("/api/auth/status", headers=hdr("alice-id"))
    assert client.get("/api/specs", headers=hdr("alice-id")).status_code == 401


def test_rotation_logs_everyone_out(client: TestClient) -> None:
    _setup(client)
    r = client.post(
        "/api/auth/rotate",
        json={"current": "correct horse battery", "new": "another good passphrase"},
        headers=hdr("alice-id"),
    )
    assert r.status_code == 200
    assert client.get("/api/specs", headers=hdr("alice-id")).status_code == 401


def test_record_sent_keeps_codes_out_of_the_audit_log(client: TestClient, tmp_path: Path) -> None:
    """P-H2: a user-code write is audited as header plus SHA-256, never the frame."""
    module = _web()
    _setup(client)
    client.post(
        "/api/auth/step_up", json={"passphrase": "correct horse battery"}, headers=hdr("alice-id")
    )
    panel = CrcPanel({(m.Record.USER_CODE, 0, 5): bytes(specs.USER.size)})
    module.state.session = Session(panel)
    assert (
        client.post(
            "/api/panel/read", json={"spec": "user", "number": 5}, headers=hdr("alice-id")
        ).status_code
        == 200
    )
    client.put("/api/records/user/5", json={"UCode": "135792"}, headers=hdr("alice-id"))
    r = client.post(
        "/api/panel/write",
        json={"spec": "user", "number": 5, "dry_run": False},
        headers=hdr("alice-id"),
    )
    assert r.status_code == 200, r.text
    payload = panel.writes[-1][4:]
    sent = [e for e in _audit_events(tmp_path) if e["event"] == "record_sent"][-1]
    assert "frame" not in sent["details"]
    assert sent["details"]["header"] == f"{m.Record.USER_CODE | m.WRITE_BIT:02x} 00 00 05"
    assert sent["details"]["payload_sha256"] == hashlib.sha256(payload).hexdigest()
    text = (tmp_path / "audit.jsonl").read_text(encoding="utf-8")
    assert payload.hex() not in text and payload.hex(" ") not in text
    # A table without codes still records the whole frame.
    module.state.session = None


def test_write_without_a_received_copy_is_refused(client: TestClient) -> None:
    """P-M10 over HTTP: no write until the record has been read in this session."""
    module = _web()
    _setup(client)
    client.post(
        "/api/auth/step_up", json={"passphrase": "correct horse battery"}, headers=hdr("alice-id")
    )
    panel = CrcPanel({(m.Record.AREA, 0, 1): bytes(specs.AREA.size)})
    module.state.session = Session(panel)
    r = client.post(
        "/api/panel/write",
        json={"spec": "area", "number": 1, "dry_run": False},
        headers=hdr("alice-id"),
    )
    assert r.status_code == 409 and "read" in r.json()["detail"]
    assert panel.writes == []
    module.state.session = None


def test_rp_code_must_be_one_to_six_ascii_digits(client: TestClient) -> None:
    _setup(client)
    for bad in ("", "12a4", "1234567", "١٢٣٤", "12 34"):
        r = client.post(
            "/api/panel/connect",
            json={"method": "network", "host": "192.0.2.1", "rp_code": bad},
            headers=hdr("alice-id"),
        )
        assert r.status_code == 422, bad


def test_read_only_app_ignores_connection_overrides(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P-M9: a read-only app only reaches the panel its options name."""
    module = _web()
    _setup(client)
    monkeypatch.setattr(module.settings, "read_only", True)
    monkeypatch.setattr(module.settings, "default_method", "network")
    monkeypatch.setattr(module.settings, "default_host", "192.0.2.10")
    monkeypatch.setattr(module.settings, "default_port", 2101)
    seen: list[tuple[str, int]] = []

    async def fake_connect(host: str, port: int) -> CrcPanel:
        seen.append((host, port))
        return CrcPanel()

    monkeypatch.setattr(module.TcpTransport, "connect", fake_connect)
    r = client.post(
        "/api/panel/connect",
        json={"method": "network", "host": "10.9.9.9", "port": 22, "rp_code": "1234"},
        headers=hdr("alice-id"),
    )
    assert r.status_code == 200, r.text
    assert seen == [("192.0.2.10", 2101)]
    client.post("/api/panel/disconnect", headers=hdr("alice-id"))


def test_connect_failure_of_any_kind_cleans_up(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P-M1: an unexpected error still closes the transport and hands the panel back."""
    module = _web()
    _setup(client)
    calls: list[str] = []

    async def restore(user_id: str, user_name: str) -> None:
        calls.append("restore")

    async def end(user_id: str, user_name: str) -> None:
        calls.append("end_claim")

    class Exploding(CrcPanel):
        async def write(self, data: bytes) -> None:
            raise RuntimeError("driver bug")

    transport = Exploding()

    async def fake_connect(host: str, port: int) -> CrcPanel:
        return transport

    monkeypatch.setattr(module, "_restore_integration", restore)
    monkeypatch.setattr(module, "_end_claim", end)
    monkeypatch.setattr(module.TcpTransport, "connect", fake_connect)
    with TestClient(module.app, client=INGRESS, raise_server_exceptions=False) as c:
        c.cookies.update(client.cookies)
        r = c.post(
            "/api/panel/connect",
            json={"method": "network", "host": "192.0.2.1", "rp_code": "1234"},
            headers=hdr("alice-id"),
        )
    assert r.status_code == 500
    assert transport.closed
    assert calls == ["restore", "end_claim"]
    assert module.state.session is None


def test_account_connection_is_typed(client: TestClient) -> None:
    """P-M5: no arbitrary attributes, no markup where numbers belong."""
    _setup(client)
    base = {"name": "A", "notes": "", "connection": {"method": "network", "host": "h"}}
    for bad in (
        {"port": "<img src=x onerror=alert(1)>"},
        {"baud": "115200<script>"},
        {"method": "telnet"},
        {"__class__": "x"},
        {"__dict__": {}},
    ):
        body = {**base, "connection": {**base["connection"], **bad}}
        assert client.put("/api/account", json=body, headers=hdr("alice-id")).status_code == 422
    secure = {**base, "connection": {**base["connection"], "secure": True}}
    assert client.put("/api/account", json=secure, headers=hdr("alice-id")).status_code == 200
    ok = {**base, "connection": {**base["connection"], "port": 2601, "baud": 9600}}
    r = client.put("/api/account", json=ok, headers=hdr("alice-id"))
    assert r.status_code == 200
    assert r.json()["connection"]["port"] == 2601
    # Fields the page does not send keep their values.
    assert r.json()["connection"]["secure"] is True


def test_account_file_with_markup_in_the_connection_is_refused(tmp_path: Path) -> None:
    acct = Account.blank("x")
    doc = json.loads(acct.to_json())
    doc["connection"]["port"] = '"><script>alert(1)</script>'
    with pytest.raises(ValidationError):
        Account.from_json(json.dumps(doc))
    doc["connection"]["port"] = 2101
    doc["connection"]["evil"] = 1
    with pytest.raises(ValidationError):
        Account.from_json(json.dumps(doc))


def test_page_carries_a_csp_and_no_inline_script(client: TestClient) -> None:
    r = client.get("/", headers=hdr("alice-id"))
    assert r.status_code == 200
    csp = r.headers["content-security-policy"]
    assert (
        "script-src 'self'" in csp
        and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    )
    assert "<script>" not in r.text and "fonts.googleapis.com" not in r.text
    js = client.get("/static/app.js", headers=hdr("alice-id")).text
    assert "${c.port}" not in js and "${esc(c.port)}" in js
    assert "${esc(c.baud)}" in js


def test_specs_numbers_and_limits_are_validated(client: TestClient) -> None:
    _setup(client)
    h = hdr("alice-id")
    assert client.get("/api/records/nope/1", headers=h).status_code == 404
    assert client.get("/api/records/area/0", headers=h).status_code == 400
    assert client.get("/api/records/area/9", headers=h).status_code == 400
    assert client.get("/api/records/area/8", headers=h).status_code == 200
    assert client.delete("/api/records/nope/1", headers=h).status_code == 404
    assert (
        client.post("/api/panel/read", json={"spec": "nope", "number": 1}, headers=h).status_code
        == 404
    )
    assert client.get("/api/explain/nope/x/1", headers=h).status_code == 404
    assert client.get("/api/explain/area/nope/1", headers=h).status_code == 404
    assert client.get("/api/audit?limit=0", headers=h).status_code == 422
    assert client.get("/api/audit?limit=1001", headers=h).status_code == 422
    assert len(client.get("/api/audit?limit=1", headers=h).json()["entries"]) == 1


def test_open_account_is_post_and_docs_are_off(client: TestClient) -> None:
    _setup(client)
    h = hdr("alice-id")
    assert client.get("/api/accounts/open/x.json", headers=h).status_code == 405
    assert client.post("/api/accounts/open/x.json", headers=h).status_code == 404
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path, headers=h).status_code == 404


# --- Standalone mode ----------------------------------------------------------------


@pytest.fixture
def standalone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setenv("ELK_PROGRAMMER_MODE", "standalone")
    monkeypatch.setenv("ELK_PROGRAMMER_DATA", str(tmp_path))
    monkeypatch.setenv("ELK_PROGRAMMER_READ_ONLY", "false")
    monkeypatch.delenv("ELK_PROGRAMMER_ALLOWED_HOSTS", raising=False)
    module = importlib.reload(_web())
    yield module
    module.state.session = None


def test_standalone_refuses_foreign_host_headers(standalone: Any) -> None:
    """P-M6: DNS rebinding sends the attacker's host name; only local names are answered."""
    with TestClient(standalone.app, base_url="http://127.0.0.1:8765") as c:
        assert c.get("/api/version").status_code == 200
        assert c.get("/api/version", headers={"Host": "localhost:8765"}).status_code == 200
        assert c.get("/api/version", headers={"Host": "rebind.evil.example"}).status_code == 400


def test_standalone_trace_socket_refuses_other_origins(standalone: Any) -> None:
    with TestClient(standalone.app, base_url="http://127.0.0.1:8765") as c:
        with (
            pytest.raises(WebSocketDisconnect) as closed,
            c.websocket_connect(
                "/ws/trace", headers={"Host": LOCAL, "Origin": "https://evil.example"}
            ) as ws,
        ):
            ws.receive_text()
        assert closed.value.code == 4403
        with c.websocket_connect("/ws/trace", headers={"Host": LOCAL, "Origin": f"http://{LOCAL}"}):
            pass
        # A rebinding page's socket arrives with its own host name and is refused outright.
        with (
            pytest.raises(WebSocketDenialResponse),
            c.websocket_connect(
                "/ws/trace",
                headers={"Host": "rebind.evil.example", "Origin": "http://rebind.evil.example"},
            ),
        ):
            pass


async def test_concurrent_connects_open_one_transport(
    standalone: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P-M1: the second connect waits for the first and finds it connected."""
    opened: list[CrcPanel] = []

    async def slow_connect(host: str, port: int) -> CrcPanel:
        await asyncio.sleep(0.05)
        panel = CrcPanel()
        opened.append(panel)
        return panel

    monkeypatch.setattr(standalone.TcpTransport, "connect", slow_connect)
    transport = httpx.ASGITransport(app=standalone.app, client=("127.0.0.1", 50000))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as c:
        body = {"method": "network", "host": "192.0.2.1", "rp_code": "1234"}
        first, second = await asyncio.gather(
            c.post("/api/panel/connect", json=body), c.post("/api/panel/connect", json=body)
        )
        assert sorted([first.status_code, second.status_code]) == [200, 409]
        assert len(opened) == 1
        await c.post("/api/panel/disconnect")
    assert opened[0].closed


async def test_lost_keepalive_clears_the_session(standalone: Any) -> None:
    """A session whose keepalive failed is dropped, so the next connect is not refused."""
    session = Session(CrcPanel())
    standalone.state.session = session
    standalone.state.on_session_lost(session)
    assert standalone.state.session is None
    await asyncio.sleep(0)
