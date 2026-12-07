# Security

## Trust boundaries

| Boundary | Who is on each side | Control |
| --- | --- | --- |
| Browser to service | the operator's browser and this process on the same machine | the service binds to 127.0.0.1 only; there is no authentication, so anything that can reach localhost can operate the open account and any open panel session. Enforced by the bind address. Requests whose `Host` is not `127.0.0.1` or `localhost` are refused (DNS rebinding), and the trace WebSocket refuses a browser `Origin` from another site (WebSocket hijacking). In app mode see app.md for the ingress controls. |
| Service to panel | this process and the Elk-M1 over TCP or RS-232 | the panel authenticates the session with the RP access code; the non-secure network port carries it in clear. Enforced by the panel. |
| Service to ElkRP database | this process and a Jet file | read only connection; the file's password is a shared secret embedded in ElkRP and offers no real protection. Advisory. |
| Account files | this process and the file system | plain JSON; user codes are stored as the panel stores them. Protect the directory with file system permissions. Advisory. |

## Secrets

- The RP access code is accepted per login request, used to build one
  message, and discarded. It is not written to the account file, the trace,
  or the log.
- The database password is accepted per import request and discarded.
- The trace records every frame in both directions. The login frame carries
  the RP access code digits; the session's in-memory trace holds them, but
  the trace pane, the trace WebSocket, and the trace API show the login
  frame with every byte after the header replaced by `?`, so the code is
  masked wherever the trace leaves the process. The trace is bounded (the
  newest 5000 frames) and is not written to disk by the service.
- The ElkRP database path and password are passed to the ODBC driver as
  braced values, so a `;` or `}` in either cannot add attributes to the
  connection string.
- User PINs are panel programming and appear in the user code records, the
  account file, and the wire frames, exactly as in ElkRP. They are not
  written to the audit log: a write to the `user` or `global` table is
  recorded as its header and a SHA-256 of the payload. Account files are
  saved through a temporary file and renamed, so a crash never leaves a
  truncated account.

## ElkRP's own database protection, and what it is worth

ElkRP's account database is guarded three ways, none of which protects
anything from someone who has the database file:

- Jet user-level security: a workgroup file `SOps2.mdw` next to the
  database, user name `ElkRP`, and a password. All three are the same in
  every copy of ElkRP (`Module1.cs 1583`, `2754`) and the password is public.
- RC4 over the user code rows, the globals row (which holds the Installer
  Program Code), and the serial number, MAC address, cloud id, and RP access
  code columns of the account row (`ElkSafe2`, `cr.cs`; `Account_Details.cs
  3710-3764`). The key is eight fixed bytes mixed with the account id and,
  for user rows, the code number (`M1Fns.cs 11731-11760`). Fixed bytes shared
  by every installation are obfuscation, not encryption.
- Report output masks the serial number and RP code with asterisks unless
  the operator has the view permission; the data underneath is the same.

This application reproduces the RC4 so existing databases can be read. It
decrypts user codes and globals into the account, because they are the
panel's programming, and the serial number into the panel identity. It does
not read the RP access code or MAC address columns at all: the RP code is a
credential this application only ever accepts per login.

## Supply chain of the app

The app container is built on the Home Assistant host, so what reaches it is
what can be verified:

- The release workflow builds the programmer wheel from the tagged commit,
  generates an SPDX SBOM for it, records its SHA-256 in `SHA256SUMS`, and
  attests both build provenance and the SBOM with GitHub's attestation
  service. The same is done for the HACS archive of the integration.
- The app Dockerfile downloads the wheel for its own version from that
  release and refuses to install it unless the checksum matches
  `SHA256SUMS`. It never installs from a moving git ref in production;
  the git path exists only so CI can scan a pull request's image.
- Before every merge, CI builds that image, checks the runtime it contains
  (the interpreter version, the package import, no git left behind), and
  fails on HIGH or CRITICAL vulnerabilities in its installed packages.
  `run.sh` is checked with ShellCheck. Bandit runs over the service source
  as well as the integration.

What this does not cover, said plainly: the wheel's Python dependencies are
resolved at image build time on the host from PyPI and the Home Assistant
wheel index at whatever versions satisfy the ranges, so the SBOM describes
the programmer package, not the container that ends up running. Pinning
those dependencies is in the backlog. Verification of the attestations at
build time on the host is also not done; the checksum file is trusted over
TLS from GitHub, which is the same trust the git path had.

## Capabilities and multicast, reviewed for Supervisor 2026.12

Reviewed on 2026-12-07 against two Supervisor changes announced on the
developer blog: apps lose four default Linux capabilities (2026-11-06), and
the multicast plugin is deprecated (2026-11-17). Result: no change to
`config.yaml`. The app needs none of the four capabilities, so nothing goes
into `privileged:`, and it neither discovers nor announces anything on the
LAN, so `host_network` stays off.

### Capabilities

Supervisor 2026.12 stops granting `NET_RAW`, `MKNOD`, `AUDIT_WRITE` and
`SETFCAP` to app containers on new installations; existing installations
keep the old set until Supervisor 2027.05 at the latest. A capability is
only restored by listing it in `privileged:`.

| Capability | Needed | Evidence |
| --- | --- | --- |
| `NET_RAW` | no | The service opens TCP stream sockets only. uvicorn listens on `0.0.0.0:8099` for ingress (`run.sh` line 43). `hass.py` reaches core through the Supervisor proxy over HTTP and WebSocket (lines 27, 28 and 111), and `web/app.py` asks the Supervisor to stop the app (line 254). A network panel session opens a TCP connection with `asyncio.open_connection` (`protocol/session.py` lines 71 to 75), and a serial session opens the device node through serialx (lines 102 to 108). Nothing in `src/elk_programmer` opens a raw or packet socket or sends ICMP. |
| `MKNOD` | no | `uart: true` has the Supervisor map the serial device nodes in; the app creates none. |
| `AUDIT_WRITE` | no | Nothing in the app's start path (`run.sh`, then the service) runs `sshd` or uses PAM; the Dockerfile adds only `python3` and `py3-pip` to the base image. |
| `SETFCAP` | no | Every package is installed when the image is built (`Dockerfile` lines 35 to 66), and nothing installs a package or sets a file capability at run time. |

The AppArmor profile already denies every capability (`apparmor.txt`
line 10, `deny capability,`), so while the profile is loaded none of the four
is usable whatever the container's bounding set holds. The Supervisor change
takes away nothing the profile allows.

### Multicast

Supervisor 2026.12 no longer installs the multicast plugin on new
installations, and Supervisor 2027.02 disables it on every installation. The
plugin copies IPv4 mDNS from the LAN onto the internal `hassio` network, which
matters only to an app that listens for mDNS itself. This app does not: it
has no `ports` and no `host_network`, it is reached only through ingress, it
reaches core through the Supervisor proxy, and it reaches the panel through a
serial device or the `host` and `port` options. The post states that `.local`
names resolve through the DNS plugin, not the multicast plugin.

### Not verified

This is a reading of the code and configuration; the app has not run with
the new defaults. To check on the live install, which needs Supervisor
2026.09.3 or newer and `ha` CLI 5.1.0 or newer:

1. The two feature flags apply to the whole installation. Every app whose
   container is created while they are on, by a restart or an update, gets
   the reduced set, not only this one.
2. Turn both on:
   `ha supervisor options --feature-flag app_drop_net_raw=true --feature-flag app_reduced_capabilities=true`
3. Restart the Elk Programmer app; the restart recreates the container,
   which is when capabilities are fixed. Open it from the sidebar and run a
   read-only session over the connection in use.
4. Look for `Operation not permitted` in the app log, and for AppArmor
   denials naming `elk_programmer` in the host log (`ha host logs`).
5. Optional, with a shell inside the app's container:
   `grep CapBnd /proc/self/status` prints `00000000000405fb` with both flags
   on (Docker's default is `00000000a80425fb`).
6. To go back, set both flags to `false` with the same command and restart
   the app. `ha supervisor info` shows the flags. A backup restored onto a new
   installation does not carry the flags and runs with the new defaults.

For multicast, with Supervisor 2026.10.0 or newer and `ha` 5.6.0 or newer:
`ha multicast options --enabled=false`, run a session as in step 3, then
`ha multicast options --enabled` to restore it. Disabling removes the plugin's
container and image; enabling pulls the image again.

A host name in the `host` option is a separate open question: the profile
allows `network tcp,` only, and a DNS lookup normally uses UDP, so a name may
not resolve while the profile is enforced. An IP address avoids it.

Revisit when Supervisor applies the reduced set to every installation
(2027.05 at the latest), when the multicast plugin is disabled everywhere
(Supervisor 2027.02), or if the app gains raw sockets, discovery, or a run
time package install.

## What is not implemented on purpose

- The secure-network login variant appends 16 bytes of AES ciphertext under
  a key embedded in every copy of ElkRP (`M1Fns.cs 12379-12401`). A key that
  every installer's laptop shares is not a secret. On a trusted network
  segment the non-secure port is no worse; on an untrusted one, neither is
  acceptable and a VPN or the serial port is the answer.
- The legacy AES transport (`NetAES.cs`) derives its key from the MAC
  address and passphrase, and the ElkLink and M1Cloud relays authenticate to
  Elk's hosted services with credentials also embedded in ElkRP. None are
  implemented.
- Defaulting the control (`7F 00 AA 55`), entering flash mode, firmware
  programming, and the manufacturing commands are not exposed. Each is
  irreversible or can leave the panel unbootable.
- Changing the RP access code is not exposed until the login path has been
  qualified live; a wrong write here locks the installer out of remote
  programming and ElkRP itself warns of a factory charge to recover.

## Writes

Every write is shown as the exact frame before it is sent and requires a
confirmation. A write is refused unless the record was read from the panel
in this session and the panel's CRC for it still equals the CRC of that
copy, so a write never overwrites a change made at a keypad or by another
programmer since the read. The service refuses to send any table whose wire mapping has
not been traced to the source. The anti-takeover flag is deliberately not
writable from this application: once set it cannot be cleared even by a
factory default, and the only reason to set it is to lock out other
installers.
