# Security Policy

## Reporting a vulnerability

Do not open a public issue containing exploit details, credentials, private
addresses, or logs. Use GitHub's private vulnerability-reporting feature for
this repository. If private reporting is unavailable, open a minimal issue
asking the maintainer to establish a private channel; omit technical details.

Include the affected version/commit, prerequisites, impact, a minimal
reproduction, and suggested remediation. Remove PIN codes, user codes, the
panel's RP access code, serial adapter paths (a `/dev/serial/by-id` path
contains the adapter's serial number), and private network details.

## Response targets

These are project targets, not an SLA: acknowledge critical/high reports in
three business days, establish severity and containment in seven, and publish
a coordinated fix as soon as safely validated. Lower-severity issues are
prioritized by exploitability and impact.

## Supported version

Only the latest published release and the default branch receive security
fixes. Operators should update Home Assistant and this integration promptly
and retain a tested rollback/backup.

## Scope

This policy covers both components that ship from this repository:

- The Home Assistant integration in `custom_components/elkm1`. Its security
  boundaries are described in the rest of this file.
- The Elk Programmer app in `elk_programmer_app`, built from
  `src/elk_programmer`. It is a separate service with its own boundaries: a
  web interface, the panel's RP access code, ElkRP database import, and
  account files on disk. Unlike the integration, it can reach the panel over
  TCP through an M1XEP as well as over RS-232. Its boundaries are documented
  in [docs/programmer/security.md](docs/programmer/security.md).

## Security boundaries of the integration

### Transport

The integration reaches the panel only over RS-232, through a serial or
USB-serial cable. Network connectivity through the M1XEP was removed on
2026-09-05 as a security decision, recorded in `docs/decisions.md`. The only
connection setup offers is a serial port, and the connection layer accepts
only `serial://` URLs. A config entry left over from a network setup is not
migrated; instead it raises a repair issue that asks for the entry to be
removed and added again over serial.

The RS-232 ASCII protocol has no authentication and no encryption. Anything
that can use the panel's serial port, including anything that controls the
Home Assistant host the cable is attached to, has the same authority over the
panel as this integration. Arm, disarm, and bypass commands carry a user code
that the panel checks; other commands, such as turning an output on or
running a task, carry none. The integration does not harden the panel, the
cable, or the Home Assistant host.

### User codes

- Every arm, disarm, bypass, and clear-bypass request needs a user code from
  the caller. A request without one is refused with a `code_required` error
  and nothing is sent to the panel. The only exception is the stored-PIN
  arming option described below. An arm or disarm request for the level an
  area is already at sends nothing, so it succeeds without a code.
- Codes must be 4 to 6 ASCII digits. Alarm entity actions, the integration's
  services, and the PIN field in setup and reconfigure all check this before
  a code is converted to a number, so `0`, signs, more than six digits, and
  non-ASCII digits never reach a panel frame. The error for a rejected code
  does not repeat the code.

### The stored PIN

The PIN entered at setup is optional, and by default it is never sent to the
panel. The option `allow_stored_pin_for_arm`, shown under **Configure** as
**Arm with the stored PIN when no code is entered**, is off by default. When
it is on, an arm request that has no code uses the stored PIN. Disarm,
bypass, and clear-bypass never fall back to it.

`docs/decisions.md` (2026-12-04) records the trade-off. The option exists so
that an unattended automation can arm the system without holding a secret.
While it is on, anyone who can control the alarm entity can arm it without a
code. Removing the stored PIN entirely was rejected because it would break
those automations. A stored PIN that is not 4 to 6 digits is ignored,
with a warning that does not include it.

The stored PIN lives in the config entry, which Home Assistant keeps
unencrypted in its `.storage` directory, so anyone who can read the Home
Assistant configuration directory can read it. The setup and reconfigure
forms show it masked. The reconfigure form is pre-filled with the current
value, hidden, so an administrator who opens that form receives it.
Diagnostics downloads redact the PIN, codes, and the serial adapter path.

### Panel frames and logs

Keypad message text that is not printable ASCII is rejected before it is
sent, and every outbound frame is checked again for printable ASCII (0x20 to
0x7E) before it is written. A CR or LF in caller-supplied text therefore
cannot end a frame early and smuggle in a second panel command. User-code
digits are masked in every frame the integration logs, including the digits
of an invalid code that the panel echoes back.

### Administrative services

`elkm1.set_time` and the programming-session services are registered as
admin-only, because they write the panel clock or the programming audit
trail.
