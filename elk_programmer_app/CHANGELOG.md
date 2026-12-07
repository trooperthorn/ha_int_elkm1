# Changelog

## Unreleased

- Security hardening from the 2026-12 review:
  - Identity headers are believed only from the Supervisor's ingress proxy
    (172.30.32.2); other containers on the `hassio` network get 403 and are
    not audited. uvicorn no longer rewrites the peer from forwarded headers.
  - Writes to the `user` and `global` tables are audited as header plus
    SHA-256, so PINs and the installer code no longer reach the audit log
    or HA SOC.
  - Writes are refused unless the record was read in this session and the
    panel's CRC still matches (layer 8, previously documented but not
    enforced).
  - Lockout is per user with a global ceiling, and races are closed with a
    lock; passphrases are capped at 256 characters; rotation ends every
    session; sessions have an 8-hour absolute lifetime and background polls
    no longer keep them alive.
  - A failed connect of any kind closes the transport and restores the
    integration; concurrent connects are serialised; the RP code must be
    1-6 digits; read-only mode ignores connection overrides; a lost
    keepalive drops the session; TCP connect and core WebSocket replies
    time out.
  - Content Security Policy, no third-party fonts, escaped page values,
    typed connection settings, `Host` and WebSocket `Origin` checks, and no
    `/docs`. The AppArmor profile drops the blanket `file,` rule and denies
    every capability.

- Setting the app passphrase failed on the host with an OpenSSL memory-limit
  error: scrypt now uses 16 MiB with an explicit cap. The serial device picker
  is shown by default and the network options are optional.
- The audit log is forwarded to HA SOC's `ingest_audit` service in order,
  with resume from HA SOC's acknowledged sequence, when `forward_audit` is on.
- Every panel session is announced to the `elkm1` integration through its
  `programming_session_start` and `programming_session_end` services, so
  the session is attributed to the app and the Home Assistant user rather
  than reported as unknown.
- The Dockerfile installs the programmer wheel published by the release of
  the same version and verifies its SHA-256 against the release's
  `SHA256SUMS`; releases carry SPDX SBOMs and provenance attestations, and CI
  builds and scans the image before every merge.
- The image also pins every dependency by digest. Each release carries
  `constraints.txt`, the hash-pinned runtime dependencies of the wheel,
  listed in `SHA256SUMS`. The Dockerfile checks it and the wheel against
  `SHA256SUMS`, installs both with `pip --require-hashes` and runs
  `pip check`. CI's image scan installs the same pins from the commit under
  test.
- Serial connection to the panel from the Home Assistant host (`uart`, a
  serial device option, baud), and release of the `elkm1` integration's
  entries around a session because a serial port is exclusive. Fixes the
  local build on the base image's Python 3.12.

## 2026.09.06.1

- First skeleton: ingress-only packaging of the elk-programmer service with
  a user allow-list, app passphrase, audit log, and idle self-stop. The
  container image is not yet published and the panel protocol is not yet
  live-qualified.
