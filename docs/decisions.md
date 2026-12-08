# Decisions

## 2026-12-07, licensed under Apache-2.0 with the Elk Products material carved out

Sean decided on 2026-12-07 to move the repository from MIT to the Apache License 2.0,
with trooperthorn as the copyright holder in `NOTICE.md` and a Credits section in the
README. The integration carries code derived from the Home Assistant Core `elkm1`
integration, which is itself Apache-2.0. Releases up to v2026.12.07.2 stay under MIT;
the next release is the first under Apache-2.0.

`NOTICE.md` credits each upstream with its license and the version used: elkm1-lib 2.2.15
(MIT, Glenn Waters), the source of `helpers/elk/`; Home Assistant Core 2026.8.0
(Apache-2.0); and the Example Home Assistant app repository (Apache-2.0), the source of
the app's AppArmor profile. Every derived file that can hold a comment now starts with a
header naming its upstream file and license, because Apache-2.0 section 4 asks for a
notice in each modified file. The elkm1-lib port had shipped since 2026-09-05 without
Glenn Waters' MIT notice, which the MIT License requires in every copy, so the notice is
now kept verbatim in `helpers/elk/LICENSE.elkm1-lib` beside the code it covers.

HACS and the Marketplace install only `custom_components/elkm1`, and `elkm1.zip` is built
from that directory alone, so a copy of `LICENSE` and of `NOTICE.md` lives there too.
`tests/test_release_licensing.py` fails if a copy drifts from the root file or if the
built archive is missing `LICENSE`, `NOTICE.md` or `helpers/elk/LICENSE.elkm1-lib`. The
programmer wheel lists both files in `license-files`, and the app image gets them through
the wheel.

Some material is not Sean's to license. The Elk logo in `brand/` was copied unchanged
from the Home Assistant brands repository, which grants no license; the event and voice
tables come from ElkRP's `Controls2.mdb` (see the 2026-09-05 entry below); and the
programmer reproduces ElkRP's field names, bit names, record layouts and fixed key bytes.
`NOTICE.md` carves all of it out of the Apache grant as Elk Products material used for
interoperability, the logo as Elk's trademark used only for identification, and names
every file that contains it, the integration, the programmer, their tests and the
documents alike.

Rejected: adding `LICENSE` and `NOTICE.md` to the archive at build time instead of
committing copies under `custom_components/elkm1`, because an install from the tagged tree
rather than from `elkm1.zip` would then arrive without them.

## 2026-12-07, the vendor installation manual is cited, not committed

The repository root carried `ELK_M1_Installation&Programming_Manual.pdf`, ELK Products'
*M1G Installation and Programming* manual (document L520 Rev. K, 8/26/16, current with
firmware 5.3.10). The manual reserves all rights and forbids reproducing it without ELK's
written permission, so a public repository that redistributes it is a copyright problem.
No code, test, or build step reads it, and it added 2.4 MB to every clone. It is removed.
`protocol.md`, `alarmo-programming-research.md`, and the 2026-09-05 vocabulary entry below
now cite it by title and revision and link to ELK's
[M1 Gold Installation Manual](https://www.elkproducts.com/elkdoc/m1-gold-installation-manual/)
page. On 2026-12-07 the file behind that page was byte-identical to the copy that was
removed (its MD5 matched the ETag ELK's storage reports), so the page numbers the docs
cite still hold for the download. `.gitignore` now ignores every PDF, whatever the case of
its extension: the repository has no PDF of its own, and every PDF its docs name is a
vendor document that should be linked rather than copied.

The removal changes the current tree only. Earlier commits and release tags still contain
the file; purging it would rewrite published history, which is a separate decision.

## 2026-12-07, the manifest lists `serial` as its only connectivity

Core 2026.12 manifests can declare `categories` (developer blog 2026-10-20) and
`connectivity` (developer blog 2026-12-03), and the Marketplace shows both. The categories
copy core's `elkm1` manifest: `security_safety.alarm_systems` for the panel, and
`hubs_protocols.smart_home_hubs` for the outputs, lights, thermostats and tasks it drives.
Connectivity follows "How to choose" in the contributors docs
(`core/integrations/connectivity.mdx`), which asks for every way the integration reaches
its devices. This integration reaches one device, the panel, over RS-232 through a serial
or USB-serial cable: `helpers/elk/util.py` accepts only `serial://` URLs, and the setup
flow asks only for a port. The value is `serial`.

Rejected: `network`, which core's manifest lists for the M1XEP path. This repository
removed that path on 2026-09-05 (see "network/M1XEP connectivity removed entirely"), so
the value would advertise a connection the integration cannot make. Also rejected: `x10`
and `insteon`, under the docs' rule that a bridge lists the protocol of the devices behind
it. The panel drives its powerline lighting itself, the integration sends the same `pc`
command whatever sits behind the panel and cannot tell which, and core's manifest lists
neither.

## 2026-12-06, an unanswered status refresh is unreachable; a partly answered one is an error

Core 2026.12 adds `UpdateFailedUnreachable`, which the coordinator logs once at info level
instead of error (developer blog 2026-11-13). The poll path raises it when the panel
cannot be reached: the transport is down, a status request cannot be written, or the
refresh times out with no reply to any of `AS`, `AZ`, `CS`, `SS` and `LW`. A refresh that
times out after the panel answered some of them stays `UpdateFailed`: the panel was
reachable, so the failure is worth an error. A refresh refused because ElkRP holds the
panel also stays `UpdateFailed`: the panel reported the ElkRP session in its own `RP`
message, and the connection refuses our writes until it ends, so the panel is reachable
but busy. A refresh starved by the integration's own send queue, as in the 2026-09-05
`MESSAGE_RESPONSE_TIME` incident, also gets no reply and is reported as unreachable; since
that fix a lost reply holds the queue for at most 1.5 s, well inside the 12 s refresh
timeout. The connect timeout in `_async_setup` also raises `UpdateFailedUnreachable`; it
only runs in the first refresh, where `async_setup_entry` turns any failure into
`ConfigEntryNotReady`. A transport disconnect still goes through `async_set_update_error`,
which core logs at error level whatever the exception class, so that path keeps
`UpdateFailed`.

Rejected: treating every refresh timeout as unreachable, which would log a panel that
answers but drops replies at info level, where it is easy to miss.

## 2026-12-04: The programmer app trusts identity headers only from the ingress proxy

The app's allow-list read `X-Remote-User-Id` from any request. The header is
added by the Supervisor's ingress proxy, but port 8099 is reachable by every
container on the `hassio` network, and any of them could send the header
with an allow-listed id: race the passphrase setup, drive another user's
lockout, or guess the passphrase as that user. In app mode the service now
serves a request, HTTP or WebSocket, only when its TCP peer is
`172.30.32.2`, the Supervisor's fixed ingress address
(`elk_programmer.security.INGRESS_PROXY`); anything else gets 403 and is not
audited, so the refusals cannot be used to fill the log. The peer must be the
real socket address, so uvicorn runs with `--no-proxy-headers` and
`main()` with `proxy_headers=False`; with proxy headers on, a forwarded
`X-Forwarded-For` from a trusted address would replace it.

Rejected: a shared secret between the Supervisor and the app (ingress offers
none), and checking `X-Ingress-Path` (any client can send that header too).
The fixed address is the Supervisor's documented ingress source; if it ever
moves, the app refuses everything rather than trusting a forged header,
which is the safe failure.

## 2026-11-23: Test harness is `pytest-homeassistant`, tracking core 2026.11.0

Core 2026.11 requires `httpx2` and aliases `httpx` to it on first import of
`homeassistant`. `pytest-homeassistant-custom-component` never released for
2026.11 (its last release, 0.13.375, pins core 2026.10.4, and its README now
calls the package broken and points to core's own package), and its plugin
loaded against core 2026.11.0 fails at startup with "httpx was already
imported". The suite now uses `pytest-homeassistant==2026.11.0`, which
`home-assistant/core` publishes from `packages/pytest-homeassistant` at the
same version as the core it is cut from. Imports moved from
`pytest_homeassistant_custom_component` to `pytest_homeassistant`, the
`pytest_plugins` line and the `enable_custom_integrations` wrapper in
`tests/conftest.py` went away because the new plugin loads itself and enables
custom integrations by default, and `pytest.ini` gained `-p no:respx` and
`asyncio_default_fixture_loop_scope = function` as the package README
prescribes. No test was removed or relaxed. The harness pin and the core pin
now move together; the CI version guard stays a literal.

Rejected: leaving the old harness unpinned (no release supports 2026.11), and
dropping the harness the way `ha-homekit-pro` does (that suite uses no `hass`
fixture; this one does in about twenty files).

## 2026-10-08: Minimum Home Assistant is 2026.10.0, schemas use probatio

Core 2026.10 types flow, service and websocket schemas as probatio, so the voluptuous
schemas failed mypy (developer blog 2026-09-30, "Probatio is our validation engine").
The integration now imports `probatio` directly, as core does; runtime behavior is
unchanged because core has validated with probatio since 2026.9. The suite runs on core
2026.10.0 and `hacs.json` follows the tested core. A network-shaped legacy entry now
fails migration with a translated `ConfigEntryError` and an error-level repair issue
that says what to do, instead of a bare `False` that left an unexplained migration error
(developer blog 2026-09-17). `BinarySensorDeviceClass` is imported from
`binary_sensor.const`, which exports it explicitly. The climate entity keeps its current
property names until core 2026.11 ships the `native_` names (developer blog 2026-10-08).
Rejected: aliasing `probatio as vol`, which core's lint config bans.

## 2026-09-07, the coordinator forces a transport reconnect after repeated silent poll timeouts

Live incident: the status-refresh poll (`AS`/`AZ`/`CS`/`SS`/`LW`) timed out once,
after which the panel answered nothing at all - not that poll, not any push
broadcast, not even a from-scratch config-flow baud probe on the same port
minutes later. The read/write stream tasks never raised (no OSError, no EOF),
so `_entry_connect`'s own backoff-and-retry loop had nothing to react to and
never re-opened the port; the entry sat "unavailable" indefinitely with no
further log activity, surviving for hours until the port was manually
power-cycled. `_async_update_data` now counts consecutive poll timeouts and,
at `POLL_TIMEOUT_RECONNECT_THRESHOLD` (2, ~60s of total silence), closes and
reopens the transport itself instead of waiting on a stream that has gone
quiet without failing. Rejected: lowering `POLL_RESPONSE_TIMEOUT` instead -
that would make transient panel slowness noisier without addressing a
transport that never signals failure at all. Unverified: whether the silence
in this incident was a dead/reseated USB-serial adapter or the panel itself -
the from-scratch baud probe getting no reply either points at the transport
layer or the panel, not at anything in this integration's connection state.

## 2026-09-06, the app installs a checksummed wheel from the release, not a git ref

The Supervisor builds the app on the host, and its build context is the app
folder alone, so the service cannot be copied in. Installing from `git+...@main`
worked but meant the app's contents depended on whatever main was at install
time and had no artifact to attest. The release now builds a wheel, attests it,
and lists it in `SHA256SUMS`; the Dockerfile downloads the wheel for its own
version and verifies the checksum before installing. Rejected: publishing a
multi-arch image with cosign, which is stronger but is a second pipeline to
operate; it stays in the backlog. Rejected: installing from the release tag
over git, which pins the commit but leaves nothing for `gh attestation verify`.

Dated decisions with the alternative rejected and why. Entries marked "recorded" were
carried out of code comments on 2026-09-03; the decision itself predates that date.

## 2026-09-05, zone bypass moved off `switch` entirely; unconfigured outputs past 64 no longer get entities

Two findings from reviewing the switch platform after live-hardware testing, both raised
by Sean directly.

**Outputs 65-208 were registered unconditionally.** `switch.py`'s `async_setup_entry` added
every output past index 64 as a disabled-by-default entity regardless of whether the panel
had ever named it, unlike every other element (zones, thermostats, tasks, outputs 1-64
themselves), which only get an entity once `.configured` is true. That range is rare
hardware - almost no real panel populates it - so on a typical install this created 144
disabled, meaningless entities. `helpers/elk/outputs.py`'s `Outputs.sync()` already runs
the same `get_descriptions()`/`.configured` machinery for the full 1-208 range, so there was
no technical reason for the special case. Fixed by routing the full `outputs` list through
`async_add_dynamic_entities`, the same as every other element; the disabled-by-default flag
for index >= 64 stays, since that range is still unusual hardware worth extra caution even
when genuinely configured.

**The zone-bypass switch was a real security gap, not just a style question.**
`ElkZoneBypassSwitch.async_turn_on`/`async_turn_off` called `coordinator.bypass_zone(zone)`
with no code, which falls back to the PIN stored in the config entry. Home Assistant's
`switch` entity model has no way to require a code before `turn_on`/`turn_off` runs -
unlike `alarm_control_panel`, whose Lovelace card can prompt a human for one before
arm/disarm even reaches the entity. That meant any user with dashboard access, any
automation, or a compromised Home Assistant instance could silently bypass a zone's alarm
supervision with a single, unconfirmed toggle - a materially weaker boundary than every
other security-relevant action this integration exposes, all of which require a real code
threaded from the caller (`alarm_control_panel.*`, `elkm1.alarm_bypass`/
`alarm_clear_bypass`, the existing `elkm1.sensor_zone_bypass` service on `sensor` zones).

Considered and rejected: leaving it as a switch and just documenting the risk. A
dashboard toggle with no prompt is exactly the failure mode - documentation does not
change what a compromised automation or a careless tap can do.

Fix: removed `ElkZoneBypassSwitch` entirely. Added `ElkZoneBypassBinarySensor`
(`binary_sensor.py`) as a read-only replacement showing the same bypass status with no
write capability at all, and extended the existing code-required `elkm1.sensor_zone_bypass`
service (already registered on `sensor` for temperature/analog zones, schema already
requires `code`) to also register on `binary_sensor`, via a new `async_zone_bypass` method
on `ElkBinarySensor`. Bypassing or clearing a zone's bypass now requires that service call
on every zone type, with no switch-based path at all. This is a breaking change for any
existing automation or dashboard referencing `switch.elk_m1_*_bypass` - the entity domain
changes to `binary_sensor` and it can no longer be toggled directly, only observed; the
replacement action is the service call with an explicit `code`.

## 2026-09-05, `MESSAGE_RESPONSE_TIME` lowered from 5.0s to 1.5s after a live-hardware incident

`scripts/live_full_verification.py`'s guided write-command pass against the real panel hit
two real command-confirmation failures in one run: `set_panel_time` timed out waiting for
`RR`, and moments later the periodic status refresh timed out waiting for all of
`AS`/`AZ`/`CS`/`SS`/`LW` at once (`coordinator.py`'s `POLL_RESPONSE_TIMEOUT`, 12s). The wire
log showed the actual cause: one `RR` reply arrived corrupted (`Invalid ELK-M1 message ...:
Bad checksum`) - genuine, occasional real-world serial noise on the bench USB-serial link,
correctly detected and rejected by `helpers/framing.py`'s checksum check rather than
accepted as valid data.

The bug was in the blast radius of that one lost reply, not the corruption itself.
`helpers/elk/connection.py`'s `Connection._write_stream()` drains its outbound queue one
item at a time, and for any item expecting a reply, blocks the *entire* queue - not just
that one command - for up to `MESSAGE_RESPONSE_TIME` before giving up and moving to the
next queued item. With `set_time`'s `rw` write queued directly ahead of the periodic poll's
five status requests, one lost `RR` reply could stall the send of `AS`/`AZ`/`CS`/`SS`/`LW`
long enough to blow through their own 12-second aggregate timeout, even though most or all
of them would likely have succeeded if sent promptly. At the old 5.0s ceiling, a queue with
six items ahead of each other (one write plus a five-command poll burst) had a worst case of
30 seconds of pure per-item stalling from lost replies alone - comfortably capable of
producing exactly the spurious "timed out waiting for: AS, AZ, CS, LW, SS" this run hit.

Considered and rejected: removing the per-item wait entirely. The panel is documented
elsewhere in this repo as having "one serialized command buffer with no flow control;
writes must not overlap" - some pacing gap between writes is a real, physical constraint,
not just defensive caution, and the coordinator's own `async_confirm_command`/
`async_queue_command` already do their own separate, type-and-predicate-matched
confirmation independently of this connection-level gate, so removing the gate risks
reintroducing whatever overlap problem it was added to prevent, for no benefit this
incident's root cause actually required.

Fix: lowered `MESSAGE_RESPONSE_TIME` to 1.5s - real round trips measured across every live
run this session were 50-350ms (a full five-command poll cycle completed in 1.74s per
`docs/live_qualification.md`'s sixth entry), so 1.5s leaves several times that margin for
jitter on a single command while capping the worst-case pileup from repeated lost replies to
a fraction of what the 5.0s default produced. `coordinator.py`'s `POLL_RESPONSE_TIMEOUT`
(12s) was left unchanged - it now has more comfortable headroom under the new ceiling, not
less. Not yet re-verified live (the panel is not readily available for repeated bench
testing); `tests/test_elk_connection.py` gained a direct assertion pinning the ceiling to a
low value and a regression test confirming the drain loop still sends a second queued item
after an earlier one's reply never arrives, rather than stalling indefinitely.

## 2026-09-05, Gold quality-scale: `translation_key` naming stops at entities whose name embeds live panel data

Working through the Gold-tier `entity-translations` rule, most fixed-English entity names
(the panel sensor, active-zones summary, per-area alarm partitions, the arm-request proxy
switch, per-area openings sensors, and all 23 named trouble binary sensors) converted
cleanly to `_attr_translation_key` plus `strings.json`'s new `entity` section, including two
that need a per-entity placeholder (`Area {area_num}`, `Area {area_num} Openings}`) filled
in once at `__init__` time via `self._attr_translation_placeholders = {...}`.

Two entities - `ElkZoneBypassSwitch` and `ElkThermostatEMHeat` - were rejected for this
treatment after hitting a real constraint verified against HA core
(`homeassistant/helpers/entity.py`): `Entity.translation_placeholders` is `@final` and a
`@cached_property`, computed once and then frozen in the instance's `__dict__` for the
entity's lifetime. Both of these entities embed a panel-reported name mid-string ("Front
Door Bypass", "Upstairs Emergency Heat") that is documented elsewhere in this repo as
arriving *after* entity creation (the panel sends zone/thermostat names asynchronously).
Setting `_attr_translation_placeholders` once at `__init__` would freeze the name at
whatever placeholder was available at construction time (almost always the "Zone N" /
"Thermostat N" index fallback), permanently hiding the real panel name once it arrives -
a real regression from the existing live `name` property override these two entities
already had. Kept the live `name` override for these two instead of forcing a mechanism
that cannot represent dynamically-arriving data; `_attr_icon` also had to stay literal on
`ElkZoneBypassSwitch` for the same reason (icon-translations keys by `translation_key`,
which this entity intentionally does not set).

For `repair-issues`, `helpers/panel_settings.py`'s `verify_panel_configuration()` (Global
Programming broadcast-category confirmation) now raises a Repair issue via
`ir.async_create_issue` (deleted via `ir.async_delete_issue` once every required category is
confirmed) instead of only logging a warning, since it is user-actionable (enable the
setting on the panel) and was already the kind of thing a user could miss in the log.
Scoped `issue_id` per config entry (`outdated_panel_broadcasts_<entry_id>`) to keep the
already-supported multi-panel case from colliding on one shared issue.

## 2026-09-05, `vocabulary.py` and a new `event_log.py` sourced from Elk's own ElkRP tool

Sean provided a copy of ElkRP (Elk's own Windows programming application) for analysis.
Decompiling its managed .NET assemblies (via `ilspycmd`) and reading the static reference
database it ships with (`Controls2.mdb`) turned up two authoritative data sources this
repository previously had to guess at or leave incomplete:

- `WordLists` (PanelType='M1G', WordListVer='0.8', 478 rows) is Elk's own voice-vocabulary
  table - the same data ElkRP itself uses to build `sw`/`sp` word lists. It confirmed IDs
  21-473 in the existing `ELK_VOICE_VOCABULARY` table already matched word-for-word, but
  found the "say toggle" phrase IDs were wrong: this repo had them as positive
  495/496/505-512, sourced from a reading of the installation manual's ambiguous Appendix C;
  the real IDs are negative (-503 through -512), and four more (-2/-3/-4/-5, the "insert
  condition"/"insert time"/"inverted condition"/"say number" template tokens) were missing
  entirely. Fixed by replacing the wrong entries and adding the missing ones, sourced
  directly from ElkRP's own table rather than the manual. This also resolved a real
  ambiguity this repo's earlier docstring speculated about: IDs 2/3/4 ("custom 2/3/4") and
  -2/-3/-4 (the template tokens) are genuinely different, non-overlapping IDs in the real
  table, not one ID space the manual failed to disambiguate.
- `EventLists` (PanelType='M1G', ListVer='5.3.0', the newest available, 1358 rows) maps
  every numeric event code the `LD` (system log) message's `event` field can carry (e.g.
  `1001 = FIRE ALARM`, `4176 = ZONE 176 STATE`, `7208 = OUTPUT 208 STATE`) to the
  description ElkRP itself shows. `ld_decode` previously left this field a bare,
  undescribed integer, and nothing in `coordinator.py` consumed the `LD` broadcast's
  content at all (only counted it for diagnostics). Added `event_log.py` with the full
  table plus `describe_elk_event()`, and a new `_handle_log_event` coordinator handler
  (mirroring the existing pattern used by `_handle_timer_event`/`_handle_alarm_memory`)
  that fires a new `elkm1.log_event` HA bus event with the area, raw event code,
  human-readable description, log number/index, and timestamp - the same shape those
  existing handlers already use. New `EVENT_ELKM1_LOG_EVENT` constant in `const.py`.

Both tables were extracted read-only via a local Access connection (using ElkRP's own
hardcoded, shared - not per-install secret - database-open credential, embedded in every
shipped copy of the app) and are not runtime dependencies; they're compiled once into
Python source the same way `ELK_VOICE_VOCABULARY` already was. See the full survey (every
managed assembly decompiled, every form's purpose cataloged, compared against this
repository's coverage) delivered to Sean separately as `ElkRP_Feature_Catalog.md` - most of
ElkRP's functionality (full EEPROM panel programming, the panel's own WhenThen rules
engine, M1XEP/central-station/M1Cloud provisioning) rides on a separate, undocumented
binary protocol this repository correctly does not attempt to speak; these two data tables
were the only pieces that meaningfully improved data this repo already surfaces over the
documented ASCII protocol.

## 2026-09-05, removed the `elkm1-lib` PyPI dependency; own the protocol directly

`manifest.json` no longer requires `elkm1-lib` (was pinned 2.2.15); the ELK-M1 RS-232
ASCII protocol implementation it used to provide (message encode/decode, the `Elk` hub
and its typed element collections, the connection/write-queue state, UDP discovery) now
lives in this repository's own `helpers/elk/` sub-package. The only remaining runtime
dependency is `serialx==1.9.0`.

Sean's call, made after this session had already found and worked around several real
gaps in the pinned version: no encoder for `kc` (Request Keypad Status), `rr` (RTC read),
`st` (direct temperature request), or indexed `ld` (log request); `cw`/`rw`/`tr`/`ts`
encoders that declared no reply code even though the spec documents one for each,
patched at the transport layer with a `RESPONSE_COMMAND_OVERRIDES` table; no native
handling of the `PC` "all lights" aggregate form or the full v1.90 `KC` field set, both
already reimplemented as post-hoc patches in `helpers/transport.py`; the `AS` reply's
M1-4.11+ exit/entrance-timer sub-field silently dropped; and `helpers/transport.py`
already reaching into five-plus private (`_`-prefixed) attributes of `Connection` and
monkey-patching three of its bound methods via `MethodType` - in practice, the library
was already only half in control of its own connection lifecycle. Rejected: continuing
to patch around a dependency this integration had already outgrown. Every gap above was
fixed natively during the port rather than carried forward as another workaround:
`kc`/`rr`/`st`/indexed-`ld` encoders now exist and are verified against both the
primary-source PDF and real hardware; `cw_encode`/`rw_encode`/`tr_encode`/`ts_encode`
declare their real reply codes directly, retiring `RESPONSE_COMMAND_OVERRIDES`;
`decode()` handles the `PC` aggregate form and the full `KC` field set natively (the
latter still split into a separate `kc_detail_decode()` to avoid a `Notifier.notify()`
keyword-argument mismatch crash - see the file's own docstring); `as_decode` now parses
the M1-4.11+ trailing field into `timer_seconds`; and `Connection` is `helpers/transport.py`'s
own class with public state, so there is no more monkey-patching or reaching into another
package's private attributes.

Verification: every encode/decode function ported was checked against the manufacturer's
own `ELK-M1_RS232_PROTOCOL.Ver+1.90.pdf` worked examples and, for `vn`/`as`/`ss`/`kc`/
`rr`/`st`/`ld`/`ic`/`xk`/`ua`/`zs`, against real captured hardware data from this same
session (see `docs/live_qualification.md`). The port itself surfaced two further bugs
that a byte-for-byte comparison against the old dependency's actual behavior would not
have caught, because they were never exercised until the full test gate ran against the
new code: `_pc_all_decode` had its house/unit/aggregate-code field offsets wrong (fixed
by re-deriving them from the same wire example used by
`tests/test_transport.py::test_read_stream_decodes_all_lights_and_complete_keypad_status`),
and `kc_detail_decode` did not catch its own `ValueError` on a malformed supplemental
keypad field, which would have taken down the entire read loop on one corrupt frame
instead of just discarding that frame's supplemental detail (fixed by wrapping it in its
own `try`/`except`). Full `ruff`/`mypy`/`pytest` gate green (211 tests) after the fix.

## 2026-09-05, `Users.username()`'s reserved-code special names were unreachable dead code

Found while adding `tests/test_elk_users.py` during the elkm1-lib removal's test-coverage
follow-up (see the earlier 2026-09-05 removal entry). `username()` checked
`0 <= user_number < self.max_elements` (203) *before* its special-case branches for the
reserved raw codes 201 ("Program Code"), 202 ("ELK RP Code"), and 203 ("Quick Arm", no code
- spec section 4.16, M1 Ver. 4.4.2+): since the `Users` collection is sized to
`Max.USERS.value` (203) elements, that range check alone already covers every 0-based index
from 0 to 202, so the special-case comparisons (written against the raw 1-based values
201/202/203) could only ever be reached by an out-of-range input that does not correspond
to any code the panel actually sends - `coordinator.py`'s only caller passes
`ic_decode`'s already-0-based `user` field (`int(msg[16:19]) - 1`), so a real Program/ElkRP/
Quick-arm event would report `changed_by` as a generic `User-201`/`User-202`/`User-203`
placeholder instead of the intended label. Fixed by checking the special cases first,
using their 0-based equivalents (200/201/202) to match how every other index in this
codebase is already 0-based. Regression tests:
`tests/test_elk_users.py::test_username_returns_special_names_for_the_reserved_range` and
`test_username_does_not_return_a_placeholder_name_for_the_reserved_indices`.

## 2026-09-05, `number.py` guards `.value is None` for counters and custom values

Found by actually running this integration's real `async_setup_entry` against real
hardware (see `docs/live_qualification.md`'s fourth follow-up entry) rather than a
standalone protocol script: `elkm1_lib.counters.Counter.value` and
`elkm1_lib.settings.Setting.value` both default to `None` until a `CV`/`CR` message
populates them, but `native_value` called `float(obj.value)` unconditionally whenever the
object existed, crashing on every fresh setup with a `TypeError`. Fixed both properties to
check for `None` explicitly. Checked every other `int(obj.value)`/`float(obj.` call in
every platform file for the same mistake before stopping - the rest either wrap a
default-`0` attribute or are an unrelated, already-guarded enum-unwrapping helper, not
the same bug.

## 2026-09-05, `vocabulary.py` replaced from a document now known to be stale; unresolved

`ELK_VOICE_VOCABULARY` was rewritten from Appendix C ("Voice Message Vocabulary *RP only*")
of ELK Products' *M1G Installation and Programming* manual, document L520 Rev. K (8/26/16),
published by ELK as the
[M1 Gold Installation Manual](https://www.elkproducts.com/elkdoc/m1-gold-installation-manual/),
after finding the previous table did not
match that document at all (different words at nearly every ID, e.g. ID 108 was
`"alarm"` there vs. `"center"` in Appendix C). That manual's own title page states it is
"Current with Firmware 5.3.10"; Sean's live panel is 5.3.18. Sean had previously tested
real word playback against the *old* table and reports numbers and room names sounded
correct - which conflicts with Appendix C's numbering (old table: `1`-`9` = one-nine
directly; Appendix C: `22`-`30` = one-nine, offset by 21). The two cannot both be right for
the same panel.

Rejected for now: reverting to the old table (it was independently confirmed fabricated,
not sourced from any document found this session, so "sounded right" for simple low-number
IDs doesn't establish it's correct for the other ~460 entries) and re-deriving a third
table without live evidence (guessing again would repeat the same mistake this entry is
about). Decision: leave `vocabulary.py` as the Appendix-C-derived table for now: Sean will
re-test actual word/phrase playback against the real panel after the current release and
report back exactly which IDs produced which spoken words, so the table can be corrected
from first-hand evidence rather than a manual already 8 patch versions stale. Recorded in
`docs/backlog.md` as an open item - do not treat this table as verified until that
retest happens.

See also the `_handle_voice_message` finding in `docs/backlog.md`: even a fully correct
vocabulary table would not make the inbound voice-translation feature reachable, because
that is a separate, deeper problem (the callback can never receive word data at all).

## 2026-09-05, thermostat (`ts`/`tr`) live qualification is will-not-test

Sean's bench setup has no Elk-connected thermostat and will not get one. Rejected: leaving
this open as a pending/unverified live-qualification item indefinitely, which would read as
an oversight rather than a scope decision. `climate.py`'s `ElkThermostat` entity stays
covered by simulated tests only; see `docs/live_qualification.md`'s 2026-09-05 follow-up
entry.

## 2026-09-05, `hacs.json`'s `hacs` minimum-version key is kept

Verified against `~/repos/hacs-documentation/source/docs/publish/start.md`, which lists
`hacs` (string, optional) as "The minimum required HACS version" - still a documented,
valid key as of HACS 2.0.5. The scanner's `hacs-min-version-key` finding is a review
prompt ("confirm it is still documented"), not a removal instruction; this closes that
review. The pinned floor (`1.32.0`) stays: nothing this integration ships (no local
`brand/icon.png`, no HACS-2.x-only feature) requires a newer minimum, and lowering the
floor's precision would only add a maintenance burden with no functional benefit.

## 2026-09-04, `IC` wired for `changed_by`; Alarmo sync is one-way

`coordinator.py` now attaches an `IC` handler and resolves the reporting user's name via
`elk.users.username()` (already synced by the library through `sd`/`TextDescriptions.USER`,
previously never read by this repository), feeding the standard `changed_by` attribute and a
new `last_user_time`. `const.py`'s `ATTR_CHANGED_BY_KEYPAD`/`ATTR_CHANGED_BY_ID`/
`ATTR_CHANGED_BY_TIME` were removed rather than reused: they were unused scaffolding for the
same feature, and every other key in `extra_state_attributes` is already a bare string
literal, not an `ATTR_*` import. Rejected: leaving `last_user`/`last_user_name` hardcoded to
`None`/`"Unknown"` on every snapshot, which is what the code did before this change - accurate
data was available from the library and simply never read.

`blueprints/automation/alarmo_state_sync.yaml` mirrors ELK-M1's alarm state into Alarmo
one-way (ELK-M1 -> Alarmo) using `skip_delay: true` and `force: true` on the Alarmo side.
Rejected: a bidirectional sync (Alarmo arming the physical panel back), which would need a
loop-prevention design this session did not verify is safe against Alarmo's own independent
sensor-driven arming logic; rejected forwarding the transient `arming`/`pending` states, since
ELK-M1's exit/entry delay has already completed in hardware by the time a stable armed state
is reported, and letting Alarmo run its own delay on top of that would desync the mirror from
the panel's actual state, which matters more on a security system than a forced/instant arm.

## 2026-09-03, entity services registered from `async_setup`

All nine entity services are registered in `services.py` through
`service.async_register_platform_entity_service`, following the 2025-09-25 developer blog.
Rejected: keeping `platform.async_register_entity_service` in each platform's
`async_setup_entry`, which is deprecated and makes a service's existence depend on that
platform having loaded.

## 2026-09-03, serial stack is serialx

`helpers/baud_probe.py` opens ports with `serialx.open_serial_connection` and the manifest
requires `serialx==1.9.0` (developer blog 2026-04-27). Rejected: keeping `pyserial` and
`pyserial-asyncio-fast` pinned in the manifest next to a library that already drags one of
them in. `elkm1-lib` still declares `pyserial-asyncio-fast`; that is upstream's to change.

## 2026-09-03, release path is the shared baseline

The bot-commits-to-main release flow was replaced by the trooperthorn baseline: `Release`
publishes the version already on `main`, and `Prepare release` opens a bump PR through a
GitHub App that auto-merges after the full gate. Rejected: the previous flow, where the
release job pushed a `[skip release]` commit straight to `main`, which cannot coexist with
branch protection and let unreviewed bytes reach the default branch. The tag prefix stays
`v` to match every existing tag.

## Recorded, perimeter-instant zones map to `opening`, not `window`

The protocol carries the arming response, not the sensor type; claiming `window` would
overstate what the panel says. Rejected: mapping definition 3 to `window`.

## Recorded, emergency heat is a switch, not an hvac mode

Rejected: an `EMERGENCY_HEAT` hvac mode, which would put two competing controls on one
setting.

## Recorded, baud detection reuses the shared encoder and decoder

Rejected: a hand-written `vn` frame, which would re-derive checksum and framing that
`helpers/elk/message.py` already implements correctly (originally `elkm1_lib.message`;
see the 2026-09-05 entry above on removing that dependency).

## Recorded, a winning baud probe hands back its open connection

Rejected: closing and reopening the port before use, which wastes a round trip and, on some
USB-serial adapters, trips DTR-reset or settling quirks (unverified, from field experience).

## Recorded, failed alarm panel commands raise

Rejected: logging and swallowing failures, which made Home Assistant traces report success
on commands the panel rejected.

## Recorded, Alarmo auto-setup matches zones by unique_id

Rejected: matching the substring "zone" in the entity_id, which real installs never have
because entity ids come from panel zone names. The service also stopped using
`hass.components`, which core removed and which crashed every call path.

## Recorded, outputs 65 to 208 are created disabled

Rejected: creating them enabled, which adds 144 generically named entities to every panel.

## Recorded, unnamed counters and custom values are not created

Rejected: creating all 64 counter and 20 custom-value slots on every install.

## 2026-09-05, area entities are keyed by real area index, not `range(num_areas)`

Live testing on Sean's panel (only Area 1 configured with real zones) surfaced a bug: a
panel can leave a middle area unprogrammed while a later one is real (this panel has no
Area 2, but does have Areas 1 and 3-8). `coordinator.py`'s `_build_normalized_data` already
keys `ElkPanelData.areas` by each area's real `.index`, but `alarm_control_panel.py` and
`binary_sensor.py`'s `async_setup_entry` created entities with `range(num_areas)`, which
assumes the configured areas are exactly indices `0` through `num_areas - 1` with no gaps.
Both now iterate `sorted(coordinator.data.areas)` instead. Rejected: leaving it as
`range(num_areas)`, which would silently create an entity for an unconfigured gap (with no
real state behind it) while never creating one for a real area past the gap - not just
mislabeled, but a missing entity for a real, physically-armable area.

This same investigation also closed out an apparent arm/disarm confirmation bug: arming
Area 2 and Area 8 both timed out waiting for an `AS` reply in live testing, which looked
like a `COMMAND_RESPONSE_TIMEOUT`/exit-delay problem. Sean confirmed neither area has any
zone assigned to it - not a code bug, just testing areas that don't functionally exist.
`_execute_arm_cmd`, `al_encode`, and `as_decode` were all re-verified correct for any valid
area index during this investigation and needed no change.

## 2026-09-05, arm-with-bypass added to unblock live arm/disarm testing under bench conditions

Sean's bench setup has every zone in the only real area (Area 1) intentionally disconnected
for testing, which the arm/disarm live-verification step correctly refused to arm through
(arming with a violated zone risks an immediate real alarm). `scripts/live_full_verification.py`
now offers to bypass the violated zones first (`bypass_area`, the same `zb999` mechanism the
alarm panel's own bypass service already used), arm-away, then disarm and clear the bypass to
restore state - letting the arm/disarm round trip be exercised on the one area that matters
without needing to reconnect any physical wiring.

`coordinator.py` also gained `async_alarm_force_arm_away`/`async_alarm_force_arm_stay` (the
protocol's `a9`/`a:` force-arm commands, valid on M1 firmware 5.3.0+; Sean's panel is 5.3.18).
Force-arm needed its own confirmation mapping (`_FORCE_ARM_CONFIRMS_AS`): `a9`/`a:` are
send-only command codes with no matching value in the `AS` reply's armed-status field, so the
existing generic `expected = level.value` comparison would never match and would always time
out even on a successful force-arm. Confirmation now waits for the resulting plain
`ARMED_AWAY`/`ARMED_STAY` status instead. Rejected: exposing force-arm as a set-up path in
`_step_arm_disarm` in place of bypass-then-arm, since bypass reuses an already-tested,
already-HA-exposed mechanism and is closer to how an installer would actually override a
violated zone from a keypad.

## 2026-09-05, arm/disarm and bypass diagnostics moved into the integration's debug logging

Sean's live bench testing found Area 1 could not reach "ready to arm" while Front Door
(zone 1) stays disconnected, and confirmed the reason is intentional: bypass is disabled
in that zone's own options, along with every other door, by design (doors are the
egress). That is a real panel policy, not a bug - `_execute_arm_cmd`, `al_encode`,
`as_decode`, `zb_encode`, and every confirmation predicate involved were all re-verified
correct during this investigation. Since Front Door can only be reconnected at the real
install, not the bench, further arm/disarm testing needs to happen against the production
connection - which the bench-only `scripts/live_full_verification.py` (a synthetic
`pytest_homeassistant_custom_component` harness copied into a temp dir) cannot do.

`coordinator.py`'s `async_confirm_command` (the shared choke point for every
confirmed write - arm/disarm, zone/area bypass, thermostat emheat) now logs at DEBUG:
the command being sent and what it's waiting for, confirmation success, and a timeout
with the exact wait duration. `_execute_arm_cmd` additionally logs the target area's
`alarm_state`/`armed_status`/`arm_up_state` immediately before sending and again after
confirmation or timeout - the same snapshot the bench script's `_log_area_status` helper
produced by hand. `bypass_zone` logs a zone's `logical_status` before and after its
toggle; `bypass_area` logs it for every zone that was violated before the `zb999` call,
specifically to catch the Front-Door case: a confirmed `True` only proves the panel
processed the broadcast, not that every zone actually cleared, and the per-zone log line
is what makes that distinction visible without hand-instrumenting a script. Enabling
debug logging for this integration in Settings > Devices & Services now reproduces
everything the bench script showed manually, against the real, currently-connected
panel, with no synthetic harness involved.

`alarm_control_panel.py` gained `async_alarm_force_arm_away`/`_stay` entity methods and
two new services, `elkm1.alarm_force_arm_away`/`elkm1.alarm_force_arm_stay`, so force-arm
(added to `coordinator.py` for the bench script) is reachable from a running install, not
just from the script. Rejected: leaving force-arm coordinator-only, since a capability
that only script code can reach isn't something Sean can exercise against his actual
panel while zones stay disconnected for other reasons in the future.

## 2026-09-05, `PORT_SETTLE_DELAY` added to the baud probe

A real production incident right after moving the panel from bench testing back to its
install: the config flow's serial probe (`helpers/baud_probe.py`'s `open_probed_serial`)
tried all nine standard baud rates and got no `VN` reply on any of them
(`BaudProbeError`), immediately after the panel was physically reconnected. A full Home
Assistant restart resolved it on the next attempt with no other change. Sean confirmed no
other `elkm1` config entry existed for that port at the time, ruling out two processes
contending for the same serial device. That leaves the USB-serial DTR-reset/settling
quirk already noted (unverified until now) in `docs/design.md`'s "Unverified" section as
the likely cause: `open_serial_connection` toggles DTR on every open, some RS-232
UART bridges treat that as a reset and need a moment to recover, and the probe sweep
opens and closes the port up to nine times back-to-back with no pause at all - easily
enough to blow through every rate before the hardware settled once, while a full restart's
extra elapsed boot time gave it enough time by chance.

`_try_baud` now awaits `PORT_SETTLE_DELAY` (0.5s) immediately after opening the port and
before sending the `vn` probe command, on every attempt in the sweep. Rejected: a settle
delay only before the first attempt, since every attempt re-opens the port at a new baud
rate and re-triggers the same DTR toggle, not just the first one. Rejected: leaving this
undiagnosed since the restart "fixed" it - a five-minute mitigation that costs half a
second per baud attempt is worth having even though the root cause can't be proven with
certainty from a single field incident (see the "Unverified" note this leaves behind).

## 2026-09-05, network/M1XEP connectivity removed entirely; PIN and password fields masked

A security review of the config flow found the M1XEP network path defaulted new setups
to TLS 1.0 (`"secure"`, the first and default option in `SECURE_PROTOCOLS`) - deprecated
industry-wide since 2018, with no PCI-DSS compliant use left. Worse, every `elks*` scheme
including the better-labeled "TLS 1.2" option ran `ssl_context.set_ciphers("DEFAULT:@SECLEVEL=0")`
and set `OP_LEGACY_SERVER_CONNECT`, disabling OpenSSL's cipher-strength floor and allowing
legacy insecure renegotiation for every connection regardless of chosen version - both
apparently required just to interoperate with the M1XEP's own TLS stack, not something a
user's protocol choice could opt out of. TLS 1.3 was implemented in code but never
reachable through the config flow UI at all. Sean's decision, given serial/USB has no
network attack surface whatsoever: remove network connectivity entirely rather than
demote the default, since no user of this repository was known to be using it (confirmed
before removal, not assumed) and a "make it safer but keep it" fix would still leave a
weaker transport as a standing option for anyone who selected it anyway.

Removed entirely: `discovery.py`, `helpers/elk/discovery.py` (UDP M1XEP discovery),
`helpers/elk/util.py`'s `TLS_VERSIONS`/`ssl_context_for_scheme`/`url_scheme_is_secure`
(that module is now nine lines - a single `serial://` URL parser), the config flow's
network/manual-network/discovery-confirm/reauth steps and `validate_input`/
`validate_network_connection`, `helpers/elk/hub.py`'s credential-send-on-connect branch,
`helpers/elk/connection.py`'s `send_raw`/raw-write plumbing (only ever used to send
network login credentials with no checksum), and the heartbeat supervisor (`_entry_heartbeat`,
`Connection.heartbeat_event`/`heartbeat_timeout`, `DEFAULT_HEARTBEAT_TIMEOUT`/
`HEARTBEAT_MARGIN`) - a network-only keepalive with no serial equivalent, since a broken
serial/USB cable fails a read or write immediately rather than going silently half-open.
`manifest.json` lost its `network` dependency and `dhcp` discovery trigger.
`ConfigFlow.VERSION` moved to 3; `async_migrate_entry` now fails migration cleanly
(returns `False`) for a network-shaped legacy entry instead of reinterpreting it, since
there is no supported path forward for one.

Rejected: keeping network connectivity behind a Repairs warning or a "legacy/insecure"
label instead of deleting it, which was the initial, narrower plan (see the TLS 1.0
settle-on-1.2 discussion above this entry) - superseded once Sean set the actual policy:
serial-only, full stop, for security reasons, not TLS hygiene.

While already investigating the PIN field for this review: `config_flow.py`'s PIN and
password fields were plain `vol.Optional(..., default=...): str` schema entries, rendering
as an ordinary visible text box - and the reconfigure form pre-filled the *current* stored
PIN into that plaintext box by default every time it was reopened. Both now use a
`selector.TextSelector` with `TextSelectorType.PASSWORD`, masking the field on screen
without changing what is actually stored. This is unrelated to the config-stored PIN's
role as an automation fallback when a service call omits `code` (see the earlier
discussion this session, reflected in the README's new "PIN and password fields"
section) - masking only changes whether the value is ever shown in the clear, not who
can trigger an arm/disarm without typing it.

## 2026-09-06, `serialx` is declared as a range, not an exact pin

Home Assistant installs a custom integration's requirements with its own
`package_constraints.txt` passed as a pip constraint (`homeassistant/requirements.py`,
`homeassistant/util/package.py`). Core 2026.9.0 constrained `serialx==1.9.0`; core
2026.9.1 moved that to `serialx==1.10.0`. With the manifest pinned to `1.9.0` exactly,
the two pins could never both hold, pip reported "you require serialx==1.9.0 and
serialx==1.10.0", and the integration failed to set up on every host that took the
2026.9.1 point release. The manifest now declares `serialx>=1.9.0,<2`, so core's
constraint picks the version and a core point release cannot strand the integration.
hassfest only demands exact pins for core integrations (`script/hassfest/requirements.py`,
the `integration.core` branch), so a range is valid for a custom one. The integration
imports `serialx` directly and never the `serial` or `serial_asyncio` compatibility
names, which serialx 1.10.0 moved into the separate `serialx-compat` package, so the
range is safe across that change. The developer pins (`requirements-dev.txt`) stay
exact and track core's current constraint so local runs match the host.

Rejected: bumping the exact pin to `1.10.0`, which would break again on the next core
point release and would refuse to install on a host still on 2026.9.0.

## 2026-12-04, codes are required; the stored PIN arms only, and only when opted in

A security review found that a missing code, or a code of `0`, silently fell back to the
PIN stored in the config entry for every disarm, arm, and bypass path
(`coordinator._execute_arm_cmd`, `bypass_zone`, `bypass_area`, `clear_bypass_area`).
Core's `alarm_disarm` never requires a code, so any user, dashboard card, or automation
able to call it disarmed the panel without knowing the code. That contradicted the
reasoning recorded 2026-09-05 for keeping zone bypass off a switch.

Now `coordinator._resolve_code` returns the caller's code when one is given and refuses
otherwise (`code_required`). The one exception is the new option
`allow_stored_pin_for_arm` (default off): with it on, an arm request with no code uses
the stored PIN. Disarm and bypass never fall back. Codes are validated as 4 to 6 ASCII
digits before conversion (`util.parse_user_code`, the service schema, and the config
flow), so `0`, signs, more than six digits, and Unicode digits never reach a frame. A
stored PIN that fails that check is ignored with a warning that does not include it. The
check for "already at this level" still runs first, so a no-op needs no code.

Arming while the area is already armed in another mode now raises `disarm_first`. The
panel ignores that command, which used to surface as a misleading "not confirmed"
timeout.

Rejected: removing the stored PIN entirely, which breaks unattended arming automations
that have no way to hold a secret; keeping the fallback but rejecting only `0`, which
leaves code-less disarm open.

## 2026-12-04, panel frames are printable ASCII, and logs never carry user codes

`display_message` text went into the `dm` frame unchecked. A CR in `line1` ended the
frame early, and 16 characters is enough for a second, correctly checksummed command
(a disarm or a zone trigger), which bypassed the entity permission and code checks.
Non-ASCII characters also corrupted the length and checksum. `Connection.send` now
rejects any frame outside 0x20 to 0x7E, `dm_encode` rejects such text, the service and
device-action schemas reject it up front, and frames are written as ASCII.

Outbound `a`/`zb`/`ua` frames carry the user code, and inbound `IC` echoes the digits of
an invalid attempt (often a near miss of a real code). They were logged, two of them at
ERROR level whenever a checksum failed. `message.redact_frame` masks those fields at
every log site, decode errors no longer embed the frame, and the bad-checksum hex dump
moved to debug and is redacted.

## 2026-12-04, queued commands do not outlive a disconnect or their caller

Unwritten commands stayed queued across a disconnect and were written after the
reconnect, so a disarm the user had been told did not confirm could still reach the
panel later. `Connection.reset_queue` now runs on every transport close, and a
non-priority command not written within `QUEUED_WRITE_TTL` (6 s, the coordinator's
`COMMAND_RESPONSE_TIMEOUT`) is dropped. Priority entries (the panel-driven `sd`/`cv`/`tr`
request chains) are written next, so they never age out and a name sync is never cut
short. A user command can still wait behind a name sync; it now fails honestly instead
of running late.

Also from the same review: the reconnect loop backs off on any exception instead of
ending for good; a cancelled baud probe closes the port; the programming tracker loads
in `async_setup`, so an early `RP` status can no longer overwrite stored history; a
detected baud written to `entry.data` no longer reloads the integration (only option
changes do); `set_time` and the programming-session services are admin-only (the Elk
Programmer app calls them with the Supervisor's admin token, so `user` stays
caller-supplied but is length-bounded); domain services search only loaded entries and
route a prefix-less call to the only panel; device actions resolve their panel from
`device_id`; diagnostics redact `device_id` and the programming session's user and
source. Entity services are not wrapped in `verify_domain_control`: core already checks
control permission on each target entity.

## 2026-12-04, the coordinator coalesces snapshots, except for areas

Every element callback used to rebuild the full `ElkPanelData` snapshot and
notify every entity. A connect or resync reports each zone, output and name
in turn, so a large panel did hundreds of rebuilds, each fanning out to
hundreds of entities. Element callbacks now schedule one push per 0.1 s
window. Area callbacks, and the handlers for IC, RP, SS and login, publish at
once and absorb any pending push, so the alarm entity and code attribution
see no added delay. A disconnect or shutdown cancels a pending push, since a
late push would mark the coordinator successful after the panel went away.
The extra `async_update_listeners()` on every SD reply is gone; element names
already arrive through the element callbacks, and the SD handler only joins
the coalesced push so the last user's name refreshes.

## 2026-12-07, the ElkRP import query's `nosec B608` is backed by a check that runs

bandit 1.9.4, which scans every file here on Python 3.14 (1.8.6 skipped 65
of 68 with an exception and still passed), flags the importer's one query,
`SELECT [cols] FROM [table] WHERE ...` in `storage/mdb_import.py`, as B608.
It was not exploitable: the table and column names come from
`ACCOUNT_COLUMNS` and the record specs, the filter is either empty or
`[Account] = ?`, and the account id is a bound parameter. But nothing in
`OdbcSource.rows` enforced that, so a later caller could have passed a name or
filter built from input. `_select_sql` now refuses, with a `ValueError`
naming the value, any table or column name outside `[A-Za-z][A-Za-z0-9]{0,63}`
(every real name is ASCII letters and digits, so `]`, `[`, `;`, quotes, spaces
and control characters cannot close the bracket quoting) and any filter outside
the explicit set `""` and `[Account] = ?`. The `nosec` covers only B608, only
on the line that builds the string, and its comment names the two checks.
Tests feed hostile names and filters through `OdbcSource.rows` and run the
real importer over every spec table and column.

Rejected: a bare `# nosec B608`, which records only that the query was safe
when it was written, and `-s B608` in the workflow, which would also hide any
new query.
