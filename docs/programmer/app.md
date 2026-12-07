# Running as a Home Assistant app

This document is the design for packaging the programmer as a Home Assistant
app (formerly add-on) on the host that reaches the panel, and for the
controls that keep a panel programmer from being reachable by anyone who
happens to have a Home Assistant login. The packaging lives in the separate
repository `elk_programmer_app/`; the behaviour lives in this service
under "app mode". Every control below is labelled enforced or advisory and
says which party enforces it.

## Why an app and not part of the integration

The `ha_int_elkm1` integration operates a configured panel: it runs inside
the core process as long as its entry is loaded, its services are callable by
any admin and any automation, and its config entry would be the only place to
keep a credential. A programmer needs the opposite properties: it should not
exist as a process most of the time, it needs a page, it must hold no
credential at rest, and a bug in it must not take the alarm entities with it.
An app is a separate container with its own AppArmor profile that is started
when needed and stopped when done.

## Layers, outside in

| Layer | Control | Enforced by | Status |
| --- | --- | --- | --- |
| 1 | The app is stopped by default (`boot: manual`) and stops itself after an idle period through the Supervisor's `addons/self/stop` endpoint, which needs no API grant | Supervisor | enforced |
| 2 | No `ports` mapping and no `host_network`; the only way in is ingress | Supervisor | enforced |
| 3 | Only the Home Assistant host can reach the M1XEP's ports | the network firewall, outside this design | operator's responsibility |
| 4 | Ingress requires a Home Assistant login; the sidebar entry is admin-only (`panel_admin: true`) | Supervisor and core | enforced for the login; whether a non-admin who knows the ingress URL is refused is unverified, so layer 5 does not rely on it |
| 5 | Allow-list of Home Assistant user ids, checked on every request against the `X-Remote-User-Id` header the Supervisor adds under ingress. The header is believed only on connections whose TCP peer is the Supervisor's ingress proxy (172.30.32.2); any other container on the `hassio` network can reach port 8099 and set the header itself, so its requests are refused with 403 and not audited. The service runs without proxy-header rewriting so the peer address cannot be forged | this service | enforced |
| 6 | The app passphrase, required to read anything. Memory-hard hash (scrypt from the standard library) stored under `/data`, never in `options.json`, never in a backup of the options | this service | enforced |
| 7 | Step-up for writes: the passphrase again, then the panel's RP access code to open the session. The RP code is used for one login frame and discarded | this service and the panel | enforced |
| 8 | Every write shows the exact frame and requires confirmation; before a write the panel's CRC for the record must equal the CRC of the copy received in this session. The session keeps the CRC of every record it reads or receives; a write of a record not read in this session, or one whose panel CRC no longer matches, is refused with 409 and audited as `record_send_refused`. After a write the written copy becomes the reference | this service, using the panel's own CRC command | enforced |
| 9 | Anti-takeover, the installer code, defaulting, flash mode, and firmware commands are not exposed | this service | enforced by omission |
| 10 | Hash-chained audit log under `/data` with the Home Assistant user id from the ingress header, every session event, every frame written (code-bearing frames as header and SHA-256 only) | this service | enforced (tamper-evident, not tamper-proof) |
| 11 | The integration records the session: a binary sensor, two events, and a claim service the app calls so the session is attributed to the app and the user | `ha_int_elkm1` | advisory (anyone who can call the service can claim to be the app) |

What none of this defends against: root on the Home Assistant host. Anything
running there can read the container's storage and the passphrase hash. The
passphrase is a shared secret; the audit log ties each use to an HA user id,
which is where per-person attribution comes from.

## The passphrase

- No default. A user not on the allow-list gets 403 for every request. An
  allow-listed user gets 401 for every API call until logged in, so until a
  passphrase is set only the setup call (and the status and version calls)
  succeed. The setup call is refused once a hash exists.
- Hash: `hashlib.scrypt` with n=2^14, r=8, p=1 (16 MiB, under OpenSSL's
  32 MiB default cap), a 16-byte random salt, stored as JSON in
  `/data/passphrase.json`. The file is created with mode 0600 in the same
  call that creates it (`O_CREAT|O_EXCL`), then renamed into place.
- Length: 12 to 256 characters. Longer input is refused before hashing.
- Sessions: a random 32-byte token in an `HttpOnly`, `SameSite=Strict`
  cookie, bound to the ingress user id that logged in, expiring after 15
  minutes without a request and 8 hours after login however active. The
  page's background polls (`/api/panel/status`, `/api/auth/status`) do not
  count as activity, so an open tab nobody uses still lets the session and
  the app's idle stop expire. A token presented with a different user id is
  refused and logged.
- Step-up: enabling writes re-checks the passphrase and marks the session
  write-capable for 15 minutes. Write endpoints refuse sessions without it.
- Lockout: after five failures by one user the service refuses that user's
  passphrase checks for 15 minutes and logs the user id; other users are not
  affected. Twenty failures across all users lock everyone out for 15
  minutes. The check, the hash comparison, and the count run under one lock,
  and each failure is delayed by one second, so concurrent requests cannot
  race the counter.
- Rotation: requires the current passphrase, and ends every session and
  write grant, the rotating one included. Recovery: none from inside Home
  Assistant; delete `/data/passphrase.json` from the host console, which
  requires host access and leaves a visible gap in the audit chain.

## The audit log

`/data/audit.jsonl`, one JSON object per line: timestamp, HA user id and
name, event, details, the SHA-256 of the previous line, and the SHA-256 of
this line's content plus the previous hash. The first line hashes over an
empty previous value. A verifier walks the chain and reports the first break.
Events: setup, login, login_failed, lockout, logout, rotate, step_up,
panel_connect, panel_login_failed, panel_disconnect, panel_lost,
receive_started, receive_finished, record_read, record_sent,
record_send_refused, record_send_failed, record_verify, idle_stop.
`record_sent` carries the frame in hex, except for the `user` and `global`
tables, which hold user codes and the installer code: for those it carries
the four-byte message header and the SHA-256 of the payload, enough to show
which record was written and to match it against a known copy without
putting a PIN in the log or in HA SOC. The RP access code is never written
to the log; the trace pane and the trace API show the login frame with its
digits replaced by `?`.

Records are appended under a lock, so concurrent requests cannot both chain
to the same previous hash. The chain check behind the status page is cached
against the file's size and modification time and redone whenever the file
changes.

## Web surface

- Content Security Policy on every response: scripts and styles only from
  the service itself (no inline script), no framing by other origins, no
  plugins. The page loads no third-party fonts or scripts.
- `/docs`, `/redoc`, and `/openapi.json` are disabled.
- Standalone mode answers only `Host: 127.0.0.1` or `localhost`
  (`ELK_PROGRAMMER_ALLOWED_HOSTS` to change), which defeats DNS rebinding
  against the localhost bind. Under ingress the Host is whatever name the
  user reaches Home Assistant by, so the default there is any host and the
  ingress source check of layer 5 is the control.
- The trace WebSocket refuses a browser `Origin` that is not the request's
  own host (or `X-Forwarded-Host`), in both modes; extra origins can be
  listed in `ELK_PROGRAMMER_ALLOWED_ORIGINS`.
- Every request body is a typed model: connection settings are a
  `Literal` method, integer port and baud, and bounded strings, both from
  the API and from account files; table names must be known tables and
  record numbers must be in range. Every value the page inserts as HTML is
  escaped.
- In app mode with `read_only` on, a connect request's host, port, serial
  device, and baud are ignored and the app's own options are used.
- A connect that fails for any reason closes the transport, re-enables the
  integration, and ends the claim; connects and disconnects are serialised.
  Opening the TCP connection and each WebSocket reply from core time out
  after 10 seconds. A keepalive failure drops the session and hands the
  panel back the same way.

## Audit forwarding to HA SOC

With `forward_audit` on, every line of the app's audit log is pushed to
`ha_soc.ingest_audit` through the core proxy, in order, in batches of up to
200, with the line number as the sequence number. HA SOC verifies the hash
chain on receipt and answers with the last sequence it accepted, which the app
keeps under `/data/soc_push.json` so a restart resumes where HA SOC is rather
than where the app thinks it was. A `gap` answer means HA SOC holds less than
the app believed and the app resends from HA SOC's head; any other refusal
stops forwarding and is reported by `/api/audit/forwarding` and the log,
because a chain HA SOC will not accept is something a person must look at.
The per-source secret is generated once under `/data/soc_secret` (mode 0600)
and pinned by HA SOC on the first accepted call; it never leaves the host.

## Coexistence with the integration

The panel arbitrates: while an RP session is open it answers ASCII polls with
its "remote programming connected" status, and the integration decodes that
into a pause that rejects every command with an explicit error until the
"disconnected" broadcast, then resyncs on the installer-mode-exited
broadcast. That is the backstop.

The app calls the integration's `elkm1.programming_session_start` service
before anything else in a connect (before the entry is disabled on serial)
and `elkm1.programming_session_end` after the integration is restored, on
every exit path: disconnect, failed transport, failed login, failed release,
and idle stop. It passes its slug `elk_programmer`, the HA user id from the
ingress header, and the purpose. A failed claim is audited and the session
goes ahead, because the claim is tracking, not authorization; the
integration then reports the session as unattributed. The integration correlates the claim with the
panel's RP broadcast and exposes:

- `binary_sensor.<panel>_remote_programming`, on between the RP-connected
  reply and the RP-disconnected broadcast, with `last_started`, `last_ended`,
  `session_count`, and `source` (the claimed slug, or `unattributed` when the
  panel reported a session no one claimed).
- Events `elkm1.programming_started` and `elkm1.programming_ended` with the
  same fields plus `attributed`, and the panel's own log entry number for
  events 1363 and 1364 when the transmit-log option is on.
- A Repair issue when a claim has no RP broadcast within its window, or an
  RP session has no claim.

Calling the integration's services from the app needs `homeassistant_api:
true`, the one API grant the app takes. It uses that grant for nothing else;
in particular it does not disable the config entry, because the pause the
panel itself imposes is sufficient and keeps the alarm entities present.

## Serial: the port is exclusive

The panel is reached over RS-232 from the Home Assistant host; the M1XEP is
gone. That changes the coexistence story: a serial port can be opened by one
process, so while the integration holds it the app cannot open it, and the
panel's "remote programming connected" status never reaches the integration
because it is not listening. The explicit hand-off is therefore mandatory
for serial:

1. Before opening the port the app lists the `elkm1` config entries through
   the core REST proxy, writes their ids to `session_open.json` under `/data`,
   and disables each through the WebSocket `config_entries/disable` command
   (core exposes disabling only there). Disabling closes the port.
2. After the session ends, on an explicit disconnect, on a failed login, and
   on the idle stop, the app re-enables the entries and removes the marker.
   Re-enabling runs the integration's normal setup and full sync, so
   whatever was programmed is read back.
3. If the app dies in between, the marker survives and the next start
   restores the entries first and audits `integration_restored_after_restart`.
   The integration side of the tracking design should raise a Repair issue
   when its entry is disabled without an active claim.

During a session the alarm entities are absent rather than unavailable and
automation commands fail. That is the window ElkRP imposed, made visible.
The `release_integration` option controls this and must stay on for serial.

The container sees the host's serial devices through `uart: true`, the
`serial_port` option (schema `device(subsystem=tty)`, by-id path preferred)
selects one, and the AppArmor profile allows `/dev/ttyUSB*`, `/dev/ttyACM*`,
and `/dev/serial/**`. The service does not sweep baud rates; the `baud`
option must match the panel's Port 0 rate (G34, factory 115200).

## What the app needs from the Supervisor

`config.yaml`: `boot: manual`, `startup: application`, `ingress: true` on
port 8099, `panel_admin: true`, `homeassistant_api: true`, `init: false`,
a custom `apparmor.txt`, `map: []`, `uart: true`, no `ports`, no
`host_network`. Options: `connection`, `serial_port`, `baud`, `host`, `port`,
`release_integration`, `allowed_users` (list of HA user ids),
`idle_minutes`, `read_only`.
Nothing secret is an option. With ingress and a custom AppArmor profile the
Supervisor's rating is the maximum; the more important property is that every
grant it omits is one it does not need. The AppArmor profile has no blanket
`file,` rule: it lists the paths the container reads, executes, and writes,
and denies every capability.

## Unverified

- The network path (an M1XEP's non-secure port) is unverified and now
  secondary; the production panel is on serial.
- The narrowed AppArmor profile (explicit paths, `deny capability`) has not
  yet been started under a Supervisor; check the app starts and the log
  shows no AppArmor denials before relying on it.
- Whether ingress refuses a non-admin user who knows the URL. Layer 5 makes
  this moot for access control; it still matters for the sidebar UX.
- The RP-connected reply timing over the network: whether the integration's
  next poll sees it immediately or after one queued command. Relevant only to
  the window before the integration pauses.
