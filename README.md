# Elk-M1 Control for Home Assistant

<!-- ha-marketplace:exclude-start -->
![GitHub Release](https://img.shields.io/github/v/release/trooperthorn/ha_int_elkm1?style=for-the-badge)
![Home Assistant](https://img.shields.io/badge/Home_Assistant-2026.12.0-blue.svg?style=for-the-badge)
![License](https://img.shields.io/github/license/trooperthorn/ha_int_elkm1?style=for-the-badge)
<!-- ha-marketplace:exclude-end -->

A Home Assistant custom integration for **Elk-M1 Gold** and **M1EZ8** security/automation
control panels, connected over a direct serial/USB cable.

*This is a community-developed integration and is not officially affiliated with Elk
Products, Inc.*

## Security Advisory

**Serial/USB is the only supported connection method.** Network connectivity through an
M1XEP Ethernet module was removed entirely (2026-09-05, not merely undocumented) as a
deliberate security decision. If you were previously connected over the network, that
config entry has no supported upgrade path - reconnect the panel via serial/USB and set
the integration up again. Full reasoning and the exact code removed: `docs/decisions.md`
(2026-09-05).

**What the network path did wrong:**

* The config flow's `TLS_VERSIONS` mapping offered four schemes in code (`elks`/
  `elksv1_0` both pinned to **TLS 1.0**, `elksv1_2`, `elksv1_3`), but the setup UI only
  ever exposed two secure choices - `"secure"` and `"TLS 1.2"` - and `"secure"` (TLS 1.0)
  was the **default**. A brand-new install on the standard secure port landed on TLS 1.0
  unless the person setting it up happened to notice and manually pick TLS 1.2 instead.
  TLS 1.3 was fully implemented in code but had no path to select it anywhere in the UI.
  TLS 1.0 has been deprecated industry-wide since 2018 (dropped from PCI-DSS compliance
  that year) and carries known weaknesses (BEAST, downgrade-class attacks).
* Worse, every scheme - including the better-labeled "TLS 1.2" option - built its SSL
  context with `ssl_context.set_ciphers("DEFAULT:@SECLEVEL=0")` and
  `ssl_context.options |= OP_LEGACY_SERVER_CONNECT`, regardless of chosen version.
  `SECLEVEL=0` disables OpenSSL's minimum-security-level enforcement, the floor that
  normally blocks weak/export-grade ciphers and undersized keys.
  `OP_LEGACY_SERVER_CONNECT` re-enables insecure TLS renegotiation - the behavior class
  CVE-2009-3555 was about - which modern OpenSSL disables by default. Combined with no
  certificate verification at all (`check_hostname=False`, `verify_mode=CERT_NONE`,
  expected for a local embedded device's self-signed cert but compounding the above),
  picking "TLS 1.2" did not actually get a modern-security connection: it got TLS 1.2
  layered on the same weakened cipher floor and legacy renegotiation as the TLS 1.0 path.
* Whether real M1XEP firmware in the field *required* TLS 1.0 to function at all, versus
  that default simply never having been revisited, was not verifiable from any source
  available to this repository (neither its own docs nor the manufacturer's RS-232
  protocol spec cover the M1XEP's TLS implementation - only the ASCII command protocol
  layered on top of it).

Given that unresolved uncertainty, and that serial/USB has no network attack surface at
all, the network transport - TLS handling, UDP discovery, credential exchange, and the
config-flow steps built around it - was removed entirely rather than patched to a safer
default.

## Architecture

The integration owns the Elk-M1 ASCII protocol directly (`custom_components/elkm1/helpers/elk/`)
- message encoding/decoding and the panel's typed subsystem objects (areas, zones,
outputs, tasks, thermostats, lights, counters, keypads). Each config entry owns a
single native `asyncio` connection/reconnect task, so serial connections can be
opened with automatic baud-rate detection (the protocol has no way to query or negotiate
baud rate on the wire; a Global Programming setting fixes it at 9600-115200, so on
connect the integration sweeps the standard rates and locks onto whichever one gets a
valid reply, caching it on the config entry for future reconnects).

Data flows push-first: the panel broadcasts state changes once its Global Programming
"Xmit ... Changes" settings are enabled, and the coordinator reacts to those broadcasts
immediately rather than polling. A configurable poll interval (Settings for the config
entry) is a fallback for panels that have broadcasts disabled, not the primary data path.

## Requirements

* Home Assistant 2026.12.0 or newer, which runs on Python 3.14.2 or newer.
* An Elk-M1 Security Panel connected via a direct serial/USB cable to the panel's own
  DB-9 port.

Serial uses `serialx` (pinned in `manifest.json`), Home Assistant's own maintained
replacement for `pyserial-asyncio`, which cannot be installed on current Home Assistant
versions.

## Installation

<!-- ha-marketplace:exclude-start -->
### Marketplace

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=trooperthorn&repository=ha_int_elkm1&category=integration)

1. Open the link above. If the Marketplace (**Settings > Marketplace**) does not list this
   repository yet, it offers to add it as a custom repository, which needs a GitHub
   connection.
2. Install **Elk-M1 Security**. If an `elkm1` integration, this one or the built-in one,
   was already loaded, a repair asks you to restart Home Assistant.

The Marketplace replaces HACS from Home Assistant 2026.11, which blocks the HACS custom
integration, so HACS cannot install this release.

### Manual
1. Download the latest release from this repository.
2. Copy `custom_components/elkm1` into your Home Assistant `custom_components` directory.
3. Restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

### Setup
1. In Home Assistant, go to **Settings > Devices & Services > Add Integration** and
   search for **Elk-M1**.
2. Pick the serial port from Home Assistant's serial-port selector, an optional prefix
   (only needed if you have more than one panel), and an optional PIN (see "PIN and
   password fields" below). Only the selected port is probed - generic USB chip VID/PID
   pairs are intentionally not advertised as ELK devices, since they identify the
   bridge chip, not the panel; choose the adapter explicitly.
3. The selected port is probed with an ELK `vn` request while sweeping baud rates
   automatically, then **ELK options > Complete**.

Afterward, **Settings > Devices & Services > Elk-M1 > Configure** lets you change the
poll-interval fallback and the stored-PIN arming option, and **Reconfigure** lets you change the connection itself
without deleting and re-adding the integration.

### PIN and password fields

The panel PIN you enter during setup or reconfigure is masked on screen and is never
displayed in the clear, including when reopening the form to change it later (it shows
as a password field, pre-filled but hidden, rather than plain text). It must be 4 to 6
digits, or left blank. It is stored in Home Assistant's own config-entry storage like any
other integration credential, and is redacted from any diagnostics download.

Every disarm, arm, and bypass needs a code from the caller by default. The stored PIN is
used only when you turn on **Arm with the stored PIN when no code is entered** under
**Configure**, and then only to arm: disarm and bypass always require the caller's own
code, and a malformed code is rejected before anything is sent to the panel. Turn the
option on only if an unattended automation has to arm the system, and remember that it
lets anyone who can control the alarm entity arm it without a code. See
`docs/decisions.md` (2026-12-04) for the reasoning.

## What it creates

Platform | What
---|---
`alarm_control_panel` | One entity per configured area (1-8), with arm-away/home/night/vacation/custom-bypass and disarm. Panic trigger is intentionally unavailable because ELK protocol v1.90 defines no third-party panic command.
`binary_sensor` | One entity per configured zone (door/window/motion/smoke/CO/freeze/gas/heat/water, mapped from the panel's zone-definition field), one read-only bypass-status entity per configured zone, one per system trouble condition (disabled by default), and one aggregate "any door/window open" sensor per area.
`sensor` | Panel status/trouble summary, an active-zones count, and per-zone temperature/voltage sensors for zones defined as such.
`switch` | Physical outputs 1-208 (65-208 disabled by default, and only created if the panel has actually named that output), thermostat emergency-heat, and a proxy switch for pre-arm automation blueprints. Zone bypass is intentionally not a switch - see Services below.
`climate` | Elk-connected thermostats, if the panel has any.
`light` | PLC/X10 lighting outputs.
`number` | RAM counters and EEPROM custom values that have a panel-assigned name.
`time` | Time-of-day-typed custom values.
`scene` | Elk tasks (fire-and-forget activations).

Every entity that receives a panel-assigned name (zones, outputs, tasks, thermostats,
lights, counters) picks it up automatically - no manual naming required, though names
may arrive slightly after entity creation on first sync.

## Cross-integration support

See [`docs/cross_integration.md`](docs/cross_integration.md) for the full picture.
Briefly: **Alarmo** and **Better Thermostat** get real code-level support (an
Alarmo-auto-setup helper service, a one-way state-mirror blueprint that keeps Alarmo in
sync with the physical panel's arm/disarm/alarm state with no artificial delay, and a
per-area door/window aggregate sensor built specifically to feed any climate
integration's window-pause logic, not just Elk's own thermostats). **Davis Weather**,
**Unifi Protect**, **Browser Mod**, and **ESP32 Bluetooth Proxy** have no direct data
link to the panel, so support there means standards-compliant entities plus ready-made
[Blueprints](blueprints/automation/) rather than integration code.

## Services

Domain-level (`elkm1.*`), routed to a specific panel via an optional `prefix` field
when more than one is configured:

* `elkm1.speak_word` / `elkm1.speak_phrase` - speak a vocabulary word/phrase through
  the panel's voice driver.
* `elkm1.set_time` - write the panel's real-time clock.
* `elkm1.display_message` - show a message on an area's keypads.
* `elkm1.get_security_summary` - returns faulted-zone data to an automation/script.
* `elkm1.alarmo_auto_setup` - scans for this integration's zone `binary_sensor`
  entities and posts a notification listing them, for quick setup in Alarmo's
  **Sensors** tab.

Entity-level, targeting specific entities:

* Standard `alarm_control_panel.*` services (`alarm_disarm`, `alarm_arm_away`,
  `alarm_arm_home`, `alarm_arm_night`, `alarm_arm_vacation`,
  `alarm_arm_custom_bypass`, `alarm_trigger`), plus this integration's
  `elkm1.alarm_bypass` / `elkm1.alarm_clear_bypass` (toggle bypass for all zones in an
  area), `elkm1.alarm_arm_home_instant` / `elkm1.alarm_arm_night_instant`
  (Elk's no-entry-delay arm variants), and `elkm1.alarm_force_arm_away` /
  `elkm1.alarm_force_arm_stay` (M1 5.3.0+; overrides a violated zone that allows it - a
  zone with bypass disabled in its own zone options, e.g. a main entry/exit door by
  design, is excluded from force-arm the same way it is excluded from a normal bypass).
* `elkm1.sensor_zone_bypass` (requires a `code`) on a zone's own `binary_sensor` entity
  (most zones) or `sensor` entity (temperature/analog zones) - the only way to bypass or
  clear the bypass on an individual zone. There is deliberately no bypass switch: a
  switch has no way to require a code, so anyone with dashboard/automation access could
  otherwise silently bypass a zone using the panel's stored PIN with no confirmation at
  all. See `docs/decisions.md`.
* `elkm1.sensor_zone_trigger` on a zone's `sensor` entity (temperature/analog zones).
* `elkm1.sensor_counter_refresh` / `elkm1.sensor_counter_set` on counter `number`
  entities.
* `elkm1.switch_output_turn_on_for` on output `switch` entities, to turn one on for a
  specified duration.

## Removing the integration

**Settings > Devices & Services > Elk-M1 > ...(menu) > Delete** removes the config
entry, its entities, and its device registry entries; nothing is left behind on the
panel itself (this integration never writes persistent configuration to the panel). If
installed from the Marketplace, uninstall it there afterward to stop tracking updates; a
manual install can be removed by deleting `custom_components/elkm1` and restarting.

## Troubleshooting

Enable debug logging for the integration (**Settings > Devices & Services > Elk-M1 >
...(menu) > Enable debug logging**, or `logger.set_level` for
`custom_components.elkm1` in `configuration.yaml`) to see connection attempts, baud
detection, and raw protocol traffic. The `diagnostics` download (from the integration's
device page) includes a redacted snapshot of the panel's current state - useful when
filing an issue.

## Contributing

`requirements-dev.txt` has the pinned dev dependencies. `ruff check .` and
`mypy --config-file mypy.ini` are the project's lint/type checks; `pytest` runs the test
suite in `tests/`. `custom_components/elkm1/quality_scale.yaml` tracks this
integration's status against Home Assistant's quality scale honestly - rules are marked
`todo` with a real reason rather than `done` until actually verified.

Design rationale, protocol facts, and the release path live under `docs/`; start at
[`docs/README.md`](docs/README.md).

Hardware release qualification is deliberately separate from mocked CI. See
[`docs/live_qualification.md`](docs/live_qualification.md); a passing config-flow test
does not prove a live serial panel connection.

## Credits

This project is licensed under the Apache License 2.0. See [LICENSE](LICENSE) for the
terms and [NOTICE.md](NOTICE.md) for every upstream source. Copies of both ship with the
integration in `custom_components/elkm1/`, because HACS and the Marketplace install only
that directory.

The ELK-M1 protocol package in `custom_components/elkm1/helpers/elk/` is a port of
Glenn Waters' [elkm1-lib](https://github.com/gwww/elkm1) 2.2.15 (MIT). Its MIT notice
ships beside that code in `LICENSE.elkm1-lib`.

Parts of the integration, including its setup, config flow, sensor, switch and binary
sensor platforms, services, constants and strings, are derived from the Home Assistant
Core `elkm1` integration (Apache-2.0) by the Home Assistant Core contributors and its
code owners @gwww and @bdraco.

The programmer app's AppArmor profile is derived from the
[Example Home Assistant app repository](https://github.com/home-assistant/apps-example)
(Apache-2.0).

Some material comes from Elk Products, Inc. and is not covered by this project's license:
the Elk Products logo in `custom_components/elkm1/brand/`, which is Elk's trademark and is
used only to identify the supported panel; the event descriptions and voice vocabulary
taken from the reference tables of Elk's ElkRP software; and the ElkRP names, record
layouts and key bytes that the Elk Programmer reproduces. They are used only so that this
project can work with Elk hardware and with ElkRP. NOTICE.md lists every file that
contains them.
