"""Passphrase, sessions, lockout, and the audit chain."""

from __future__ import annotations

import contextlib
import json
import os
import stat
import threading
from pathlib import Path

import pytest

from elk_programmer import security
from elk_programmer.security import (
    AccessControl,
    AuditLog,
    AuthError,
    BadPassphrase,
    LockedOut,
    NotSetUp,
)


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture(autouse=True)
def no_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(security, "FAILURE_DELAY", 0.0)
    monkeypatch.setattr(security, "SCRYPT_N", 2**8)


@pytest.fixture
def ac(tmp_path: Path) -> AccessControl:
    control = AccessControl(tmp_path, frozenset({"u1", "u2"}))
    control.clock = Clock()
    return control


def test_setup_login_step_up_logout(ac: AccessControl) -> None:
    assert not ac.passphrase.is_set()
    with pytest.raises(NotSetUp):
        ac.login("u1", "One", "anything-at-all")
    with pytest.raises(ValueError):
        ac.setup("u1", "One", "short")
    ac.setup("u1", "One", "correct horse battery")
    with pytest.raises(AuthError):
        ac.setup("u1", "One", "correct horse battery")
    s = ac.login("u1", "One", "correct horse battery")
    assert ac.resolve(s.token, "u1") is s
    assert ac.resolve(s.token, "u2") is None
    assert not s.can_write(ac.clock())
    ac.step_up(s, "correct horse battery")
    assert s.can_write(ac.clock())
    ac.logout(s)
    assert ac.resolve(s.token, "u1") is None
    events = [
        json.loads(line)["event"] for line in (ac.data_dir / "audit.jsonl").read_text().splitlines()
    ]
    assert events == [
        "login_failed",
        "setup",
        "login",
        "session_user_mismatch",
        "step_up",
        "logout",
    ]


def test_session_expiry_and_idle(ac: AccessControl) -> None:
    ac.setup("u1", "One", "correct horse battery")
    s = ac.login("u1", "One", "correct horse battery")
    clock = ac.clock
    assert isinstance(clock, Clock)
    clock.now += security.SESSION_TTL - 1
    assert ac.resolve(s.token, "u1") is s
    assert ac.idle_seconds() == 0
    clock.now += security.SESSION_TTL + 1
    assert ac.resolve(s.token, "u1") is None
    assert ac.idle_seconds() == float("inf")


def test_lockout_after_failures(ac: AccessControl) -> None:
    ac.setup("u1", "One", "correct horse battery")
    for _ in range(security.LOCKOUT_FAILURES - 1):
        with pytest.raises(BadPassphrase):
            ac.login("u1", "One", "wrong wrong wrong")
    with pytest.raises(LockedOut):
        ac.login("u1", "One", "wrong wrong wrong")
    with pytest.raises(LockedOut):
        ac.login("u1", "One", "correct horse battery")
    clock = ac.clock
    assert isinstance(clock, Clock)
    clock.now += security.LOCKOUT_SECONDS + 1
    assert ac.login("u1", "One", "correct horse battery").user_id == "u1"


def test_rotate_requires_current(ac: AccessControl) -> None:
    ac.setup("u1", "One", "correct horse battery")
    s = ac.login("u1", "One", "correct horse battery")
    with pytest.raises(BadPassphrase):
        ac.rotate(s, "not the current one", "another good passphrase")
    ac.rotate(s, "correct horse battery", "another good passphrase")
    assert ac.passphrase.check("another good passphrase")


def test_audit_chain_detects_tampering(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    log.record("a", "u", "U")
    log.record("b", "u", "U", frame="83 00 00 01")
    log.record("c", "u", "U")
    assert log.verify() == (True, 3)
    lines = (tmp_path / "audit.jsonl").read_text().splitlines()
    tampered = json.loads(lines[1])
    tampered["details"]["frame"] = "85 00 00 01"
    lines[1] = json.dumps(tampered, sort_keys=True)
    (tmp_path / "audit.jsonl").write_text("\n".join(lines) + "\n")
    assert AuditLog(tmp_path / "audit.jsonl").verify() == (False, 2)
    # A fresh instance continues the chain from the last line on disk.
    again = AuditLog(tmp_path / "audit.jsonl")
    again.record("d", "u", "U")
    assert again.verify() == (False, 2)


def test_production_scrypt_parameters_fit_the_openssl_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real parameters must compute; OpenSSL refuses anything at or above 32 MiB by default."""
    monkeypatch.setattr(security, "SCRYPT_N", 2**14)
    store = security.PassphraseStore(tmp_path / "p.json")
    store.set("correct horse battery staple")
    assert store.check("correct horse battery staple")
    assert 128 * security.SCRYPT_N * security.SCRYPT_R < security.SCRYPT_MAXMEM


def test_lockout_is_per_user_with_a_global_ceiling(
    ac: AccessControl, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P-M3: one user's failures lock out that user, not everyone; many users together do."""
    ac.setup("u1", "One", "correct horse battery")
    for _ in range(security.LOCKOUT_FAILURES):
        with pytest.raises((BadPassphrase, LockedOut)):
            ac.login("u2", "Two", "wrong wrong wrong")
    with pytest.raises(LockedOut):
        ac.login("u2", "Two", "correct horse battery")
    assert ac.login("u1", "One", "correct horse battery").user_id == "u1"

    ceiling = 7
    monkeypatch.setattr(ac.global_lockout, "limit", ceiling)
    ac.global_lockout.failures = 0
    raised: list[type[Exception]] = []
    for i in range(ceiling):
        try:
            ac.login(f"guess-{i}", "", "wrong wrong wrong")
        except AuthError as err:
            raised.append(type(err))
    assert raised[-1] is LockedOut
    with pytest.raises(LockedOut, match="all users"):
        ac.login("u1", "One", "correct horse battery")


def test_concurrent_guesses_cannot_outrun_the_counter(ac: AccessControl) -> None:
    """P-M3: check, verify, and count happen under one lock."""
    ac.setup("u1", "One", "correct horse battery")
    barrier = threading.Barrier(16)

    def guess() -> None:
        barrier.wait()
        with contextlib.suppress(AuthError):
            ac.login("u2", "Two", "wrong wrong wrong")

    threads = [threading.Thread(target=guess) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    events = [
        json.loads(line)["event"] for line in (ac.data_dir / "audit.jsonl").read_text().splitlines()
    ]
    # Exactly the lockout threshold was checked against the hash; the rest were refused unchecked.
    assert events.count("login_failed") == security.LOCKOUT_FAILURES
    assert events.count("lockout") == 1
    assert AuditLog(ac.data_dir / "audit.jsonl").verify()[0]


def test_passphrase_length_is_capped(ac: AccessControl) -> None:
    with pytest.raises(ValueError, match="at most"):
        ac.setup("u1", "One", "x" * (security.PASSPHRASE_MAX + 1))
    ac.setup("u1", "One", "correct horse battery")
    with pytest.raises(BadPassphrase):
        ac.login("u1", "One", "x" * 10_000_000)


def test_rotation_ends_every_session_and_write_grant(ac: AccessControl) -> None:
    ac.setup("u1", "One", "correct horse battery")
    mine = ac.login("u1", "One", "correct horse battery")
    other = ac.login("u2", "Two", "correct horse battery")
    ac.step_up(other, "correct horse battery")
    ac.rotate(mine, "correct horse battery", "another good passphrase")
    assert ac.resolve(mine.token, "u1") is None
    assert ac.resolve(other.token, "u2") is None
    assert ac.sessions == {}


def test_passive_resolve_does_not_extend_the_session(ac: AccessControl) -> None:
    """P-M4: background polls must not keep a session (and the app) alive."""
    ac.setup("u1", "One", "correct horse battery")
    s = ac.login("u1", "One", "correct horse battery")
    clock = ac.clock
    assert isinstance(clock, Clock)
    for _ in range(10):
        clock.now += security.SESSION_TTL / 4
        if ac.resolve(s.token, "u1", touch=False) is None:
            break
    assert ac.resolve(s.token, "u1") is None
    assert ac.idle_seconds() == float("inf")


def test_session_has_an_absolute_lifetime(ac: AccessControl) -> None:
    ac.setup("u1", "One", "correct horse battery")
    s = ac.login("u1", "One", "correct horse battery")
    clock = ac.clock
    assert isinstance(clock, Clock)
    step = security.SESSION_TTL / 2
    for _ in range(int(security.SESSION_MAX_AGE / step) - 1):
        clock.now += step
        assert ac.resolve(s.token, "u1") is s
    clock.now += step * 2
    assert ac.resolve(s.token, "u1") is None


def test_audit_chain_survives_concurrent_writers(tmp_path: Path) -> None:
    """P-M7: the hash chain is extended under a lock."""
    log = AuditLog(tmp_path / "audit.jsonl")

    def write(n: int) -> None:
        for i in range(50):
            log.record("e", f"t{n}", "", i=i)

    threads = [threading.Thread(target=write, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert log.verify() == (True, 400)


def test_verify_is_cached_until_the_file_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    log.record("a", "u", "U")
    walks = 0
    real = log._walk

    def counting() -> tuple[bool, int]:
        nonlocal walks
        walks += 1
        return real()

    monkeypatch.setattr(log, "_walk", counting)
    assert log.verify() == (True, 1)
    assert log.verify() == (True, 1)
    assert walks == 1
    log.record("b", "u", "U")
    assert log.verify() == (True, 2)
    assert walks == 2


def test_secret_file_is_created_private(tmp_path: Path) -> None:
    target = tmp_path / "sub" / "secret.json"
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "secret.json.tmp").write_text("stale")
    security.write_secret_file(target, "value")
    assert target.read_text() == "value"
    assert not (tmp_path / "sub" / "secret.json.tmp").exists()
    if os.name == "posix":
        assert stat.S_IMODE(target.stat().st_mode) == 0o600
