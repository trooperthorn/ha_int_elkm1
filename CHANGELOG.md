# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Licensing

- The project is now licensed under the Apache License 2.0 instead of MIT. Releases up
  to v2026.12.07.2 remain under MIT.
- `NOTICE.md` credits elkm1-lib (MIT), Home Assistant Core and the Example Home
  Assistant app repository (both Apache-2.0), and carves out the Elk logo and the
  ElkRP-derived tables and identifiers, which are Elk Products material and not covered
  by the license. Derived files carry a header naming their upstream source.
- `elkm1.zip` now ships `LICENSE`, `NOTICE.md` and elkm1-lib's MIT notice
  (`helpers/elk/LICENSE.elkm1-lib`), and the programmer wheel ships `LICENSE` and
  `NOTICE.md`.

### Security

- A missing code no longer falls back to the stored PIN. Disarm and bypass always need
  the caller's code; arming can use the stored PIN only with the new opt-in option.
- Codes and the stored PIN must be 4 to 6 digits.
- Keypad message text is limited to printable ASCII, closing a CR/LF injection of a
  second panel command; every outbound frame is checked the same way.
- User codes are masked in all frame logging.
- `set_time` and the programming-session services are admin-only.
- The ElkRP database importer refuses a table or column name that is not a plain
  identifier, and any filter other than the account match, before it builds a query.
- The Security workflow's bandit is pinned to 1.9.4. On Python 3.14, 1.8.6 hit an
  exception on all but 3 of the files it was given and still passed, so the gate
  scanned almost nothing.
- `SECURITY.md` describes the integration as it is now: serial only, codes of 4 to 6
  digits, no disarm or bypass without the caller's code, and the opt-in stored-PIN
  arming with its trade-off. It no longer asks reporters to remove M1XEP credentials,
  and it points to `docs/programmer/security.md` for the Elk Programmer app.

### Fixes

- Queued commands are dropped on disconnect and after 6 s, so a timed-out command is
  never sent late.
- The reconnect loop survives unexpected errors; a cancelled baud probe closes the port.
- Programming history loads before any panel status can overwrite it.
- A detected baud change no longer reloads the integration.
- Services skip unloaded entries and route a prefix-less call to the only panel; device
  actions target their own panel.
- Arming an area already armed in another mode reports "disarm first".
- Diagnostics redact the adapter path and programming-session identity.
- The arm-request switch's unique ID uses the config entry ID, so two panels with the
  same prefix each get one; existing switches are migrated in place.
- `binary_sensor` declares `PARALLEL_UPDATES = 1`, since its zone bypass service writes
  to the panel.

### Performance

- Element updates are coalesced: a connect or resync that reports hundreds of zones
  and names publishes one snapshot per 0.1 s window instead of one per element. Area
  changes (arming, alarms, entry and exit timers) still publish at once.
- Per-area open door and window zones are computed once per snapshot instead of by
  each area sensor scanning every zone on every write.
- The recorder skips the changing list attributes `open_entities`, `open_zones` and
  `system_trouble_status_parsed`.

### Supply chain

- Each release now also carries `constraints.txt`, the hash-pinned runtime
  dependencies of the programmer wheel, listed in `SHA256SUMS`. The app image
  checks it against `SHA256SUMS` and installs the wheel and its dependencies
  in pip hash-checking mode, so every file installed into the app is pinned by
  digest.
- The release workflow builds with a read-only token. A separate publish job
  holds the write, attestation and OIDC permissions and runs no repository
  code. The build tools (`build`, `setuptools`) are installed hash-checked
  from `requirements-build.txt`, and setuptools is pinned exactly in
  `pyproject.toml`.
- `requirements-programmer.txt` is pinned exactly. Read-only CI checkouts no
  longer keep the token. Prepare-release treats only a 404 as "no release".
  Dependabot also watches the app's base image.

### Changed

- Home Assistant 2026.12.0 is the minimum version. The test suite runs on
  `pytest-homeassistant` 2026.12.0 and core 2026.12.0, on Python 3.14.2 or later.
- The panel device is registered from its `DeviceInfo` instead of unpacking it as a
  dict, which core 2026.12 reports as deprecated and 2027.12 stops accepting. A panel
  version that is not known yet no longer clears the version shown on the device.
- Changing the entity ID of the remote programming sensor applies in place instead of
  removing and re-adding the entity, ahead of core 2027.11 removing the re-add path.
- A panel that cannot be reached during a status refresh (no transport, a request that
  cannot be written, or no reply at all) is logged once at info level instead of as an
  error. A refresh the panel answered only in part, or one refused while ElkRP holds the
  panel, is still logged as an error. These refresh errors and the missing serial port
  check now have translated messages.
- The manifest declares its Marketplace categories (alarm systems, smart home hubs) and
  its connectivity (`serial`). The README installs through the Marketplace instead of
  HACS, which Home Assistant blocks from 2026.11, and hides its GitHub-only badges and
  install steps from the Marketplace page.
- The repository no longer carries a copy of ELK's copyrighted installation manual. The
  docs cite it as L520 Rev. K and link to ELK's own download page, and `.gitignore` keeps
  vendor PDFs out.

## [2026.09.02.1]

Safety hardening against the manufacturer-published ELK-M1 RS-232 ASCII Protocol v1.90.

### Security and alarm-state corrections

- Disabled Home Assistant panic triggering: lowercase `ap` is not a protocol command and
  uppercase `AP` is explicitly reserved for M1-to-M1XEP use, not third parties.
- Preserved all `AS` alarm-state wire symbols (`0`-`9`, `:`-`B`) without integer coercion;
  full alarm, abort delay, fire, panic category, force-arm, and exit states now follow the
  published state tables.
- Split area bypass (`zb999`) from clear-all bypass (`zb000`) and require the corresponding
  checksum-valid `ZB` response.
- Interpreted both `EE` timers using the message's Entrance/Exit type and populated the
  reported entry/exit seconds.
- Derived fire, AC-power, and control-battery health from `AS`/`AZ`/`SS` rather than
  hard-coded or off-by-one zone definitions. Unknown trouble state is no longer reported
  healthy, and zone/device numbers embedded in `SS` are preserved.

### Transport and protocol corrections

- Accepted CR/LF, CR-only, and LF-only frames; correlated responses only after complete
  length/checksum validation; bounded unterminated input.
- Baud probing now includes 14400 and all Global G34 legacy rates, removes undocumented
  57600, and ignores unrelated valid asynchronous traffic until `VN` or timeout.
- Added the documented `CR`, `RR`, and `TR` completion metadata omitted by
  `elkm1-lib 2.2.15`; disconnected and ELKRP-paused writes now fail explicitly instead of
  being silently discarded.
- Added bounded AS/AZ/CS/SS/LW refresh requests in place of merely rebuilding stale cached
  state. Periodic `ZS` remains intentionally excluded per the protocol.
- Decoded unit `00` all-lights broadcasts and the complete `KC` function-key LED,
  bypass-code, and beep/chime payload.
- Corrected PLC state `1` to mean full-on and exposed unnamed outputs 65-208 disabled by
  default, matching the panel's wire capability and text-description limit.

### Validation

- Added manufacturer-derived alarm-state, timer, bypass, trouble, lighting, framing,
  checksum, asynchronous-probe, response-correlation, and supplemental-payload tests.

## [2026.08.20]

A complete rework aimed at genuinely exceeding Home Assistant's Platinum quality
bar - the previous release self-declared `quality_scale: platinum` while the
integration did not actually work (platform modules the manifest referenced didn't
exist, the coordinator's update method wasn't wired into `DataUpdateCoordinator`, and
a bug in `__init__.py` masked every real connection failure behind a `NameError`).

### Added
- Host-side baud-rate auto-detection for serial connections (the protocol has no way
  to query/negotiate baud rate on the wire): sweeps standard rates, confirms with a
  real `vn` round-trip, and caches the winning rate on the config entry.
- `climate`, `light`, `number`, `time`, and `scene` platforms (previously referenced
  in `manifest.json` but never implemented, so the integration failed to load).
- Granular system-trouble `binary_sensor` entities (one per condition, disabled by
  default) instead of one coarse trouble flag; per-zone voltage/temperature sensors;
  zone bypass as a `switch`.
- A per-area "any door/window open" aggregate `binary_sensor` - the primary,
  hardware-independent integration point for Better Thermostat (or any climate
  integration), since it doesn't require the panel to have Elk-connected thermostats.
- Options flow (poll-interval fallback), reconfigure flow (network + serial), and
  reauth flow, triggered by a real login-rejection event from the panel rather than a
  generic connection timeout.
- USB discovery (known serial adapter VID:PIDs) alongside the existing DHCP discovery
  for M1XEP network modules.
- Real entity services that were declared in `services.yaml` but never registered
  anywhere (`alarm_bypass`, `alarm_clear_bypass`, `alarm_arm_home_instant`,
  `alarm_arm_night_instant`, `sensor_counter_refresh`, `sensor_counter_set`), plus a
  working `display_message` service.
- `docs/cross_integration.md` and `blueprints/automation/pause_climate_on_opening.yaml`,
  honestly tiering cross-integration support: Alarmo and Better Thermostat get real
  code-level integration; Davis Weather, Unifi Protect, Browser Mod, and ESP32
  Bluetooth Proxy get standards-compliant entities plus blueprints, not new
  integration code.
- A real test suite (68 tests) replacing two near-placeholder files, one of which had
  a permanently-failing test.
- An honest `quality_scale.yaml`, ruff configuration (`pyproject.toml`), and a
  genuinely `strict = true` `mypy.ini` scoped to the package.

### Changed
- Replaced the transport layer's connection-opening logic with native `asyncio`
  (`helpers/transport.py`), keeping `elkm1-lib` for protocol message encode/decode and
  the panel's typed subsystem objects rather than reimplementing the protocol.
- Coordinator waits for the panel's actual `"login"` event instead of a raw socket
  "connected" event before considering setup complete.
- Corrected zone `device_class` mapping: the Elk zone-definition field encodes the
  panel's arming response (entry/exit delay, perimeter-instant, interior), not
  physical sensor type - entry/exit is now mapped to `door` (was incorrectly split
  door/motion across its two values), and perimeter-instant to the generic `opening`
  class instead of overclaiming `window`.
- `alarm_control_panel.py`'s command methods now raise `HomeAssistantError` on
  failure instead of only logging it, so a failed arm/disarm/bypass command is
  visible to the user instead of looking like success.
- `alarmo_integration.py`'s zone-entity matching now uses `unique_id` instead of an
  `entity_id` substring check that real (panel-named) installations never matched.

### Fixed
- Zone (and output/thermostat/light/task/counter/custom-value) entities could fail to
  appear at all: `elkm1_lib` only marks an element `.configured` once the panel's
  reply to a per-index name request for it has arrived, and that sync is a fully
  sequential, one-index-at-a-time exchange (up to 208 round-trips for zones alone)
  that routinely outlasts the coordinator's setup, which only waits for the panel's
  login to be confirmed. Every platform that filters entity creation on `.configured`
  was doing so in a single pass at startup, so any element not yet synced at that
  moment was silently dropped for good - on a real panel, this could mean **no**
  zone `binary_sensor` entities (door/window/motion/etc.) appeared at all. Fixed via
  a new `entity.async_add_dynamic_entities()` helper: platforms now keep adding
  entities as elements individually become configured, woken by a new coordinator
  handler for the panel's `"SD"` name-reply message.
- `hass.components.persistent_notification` (removed from Home Assistant core) was
  called unconditionally by the Alarmo auto-setup service - every invocation crashed.
- `async_setup_services()` was called without `await` in `async_setup()`, silently
  never running.
- `ZoneLogicalStatus` checks for a nonexistent value 5 ("violated-and-bypassed") -
  the real enum only has 4 members (normal/trouble/violated/bypassed); bypass is its
  own status, not a flag on top of violated.
- `zone.bypassed` was read via `getattr(zone, "bypassed", False)`, which always
  silently returned `False` since `Zone` has no such attribute.
- `unbypass_zone()` sent a nonexistent "zu" command; the protocol's `zb` bypass
  command is a single toggle with no separate unbypass variant.
- The panel clock-set service sent "cs" (Control-output Status request in the real
  protocol, not a clock command); now uses `elkm1_lib`'s own `Panel.set_time()`.
- `device_action.py`'s `display_message`/`speak_phrase` actions called services with
  parameter names that didn't match the registered schema.
- `PARALLEL_UPDATES = 1` was missing from `alarm_control_panel`, `switch`, and
  `sensor` (which has write-capable entity services) despite the panel having a
  single serialized command buffer.
- Removed `manifest.json`'s `quality_scale: platinum` self-declaration - the honest
  `quality_scale.yaml` produced by this rework doesn't fully satisfy even Bronze yet
  (external `brands` submission, and full config-flow test coverage, remain open).

## [2.0.0] - 2026-01-15

### Added
- Event firing for zone changes
- 25+ alarm panel attributes
- Alarmo auto-setup service
- Binary sensor platform for zones
- Switch platform for relays
- USB port auto-detection

### Changed
- Improved connection stability
- Enhanced error handling

### Fixed
- Silent connection loss
- Zone synchronization
