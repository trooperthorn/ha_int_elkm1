# Notices

Elk-M1 Control for Home Assistant (ha_int_elkm1)
Copyright 2026 trooperthorn

This project is licensed under the Apache License 2.0. See LICENSE.

Paths in this notice are relative to the root of the repository
https://github.com/trooperthorn/ha_int_elkm1. Identical copies of LICENSE and
of this notice are kept in `custom_components/elkm1/`, because HACS and the
Home Assistant Marketplace install only that directory, and the release
archive `elkm1.zip` is built from it. The elk-programmer wheel carries LICENSE
and this notice in its metadata.

This project contains code derived from elkm1-lib, Home Assistant Core and the
Example Home Assistant app repository, which are described below. Each file
derived from them that can hold a comment carries a header that names its
upstream source and license and states that the file was modified in this
repository. The Elk Products material described at the end of this notice is
not covered by those headers, and it is not covered by this project's license.

## elkm1-lib (MIT License)

The ELK-M1 protocol package in `custom_components/elkm1/helpers/elk/` is a port
of elkm1-lib 2.2.15 (https://github.com/gwww/elkm1, tag `2.2.15`, commit
b448a84d2f365d78edde72e4847b0b6e5e3dd57f), which is licensed under the MIT
License and carries this copyright notice:

    Copyright (c) 2018 Glenn Waters

Each module in that package derives from the `elkm1_lib` module of the same
name, except `hub.py`, which derives from `elkm1_lib/elk.py`. The read loops in
`custom_components/elkm1/helpers/transport.py` and
`custom_components/elkm1/helpers/baud_probe.py` keep a few lines of the read
loop in `elkm1_lib/connection.py`. The test
`test_tr_handler_updates_every_field` in `tests/test_elk_thermostats.py` is
adapted from `test_entry_exit_general` in `test/test_thermostat.py` of the same
release. The full MIT notice is kept in
`custom_components/elkm1/helpers/elk/LICENSE.elkm1-lib`, which ships in the
release archive beside the derived code, because the MIT License requires the
notice to travel with every copy.

## Home Assistant Core (Apache License 2.0)

Parts of the integration in `custom_components/elkm1/` derive from the Home
Assistant Core `elkm1` integration (https://github.com/home-assistant/core,
`homeassistant/components/elkm1` at release 2026.8.0, commit
4a9dce13f61d03960ad5d2710e2af9fd2a78af54), which is licensed under the Apache
License 2.0. Home Assistant Core has no NOTICE file and its LICENSE.md names no
copyright holder, so this work is credited to the Home Assistant Core
contributors, including the integration's code owners at that release, @gwww
and @bdraco.

The derived files are `__init__.py`, `binary_sensor.py`, `config_flow.py`,
`const.py`, `models.py`, `sensor.py`, `services.py`, `services.yaml`,
`strings.json`, `switch.py` and `translations/en.json`, all in
`custom_components/elkm1/`. JSON cannot hold a comment, so this notice records
that `strings.json` and `translations/en.json` derive from
`homeassistant/components/elkm1/strings.json` and were modified in this
repository.

## Example Home Assistant app repository (Apache License 2.0)

`elk_programmer_app/apparmor.txt` derives from `example/apparmor.txt` in the
Example Home Assistant app repository
(https://github.com/home-assistant/apps-example, formerly
home-assistant/addons-example, the file as of commit
86cb8368935cb20fae8651b74c9bc37d48a365ba), which is licensed under the Apache
License 2.0. Its LICENSE names no copyright holder and it has no NOTICE file,
so this work is credited to the Home Assistant project.

## Elk Products material

The material in this section comes from Elk Products, Inc. It is not licensed
under the Apache License 2.0. Elk Products, Inc. keeps whatever rights it holds
in it, and the license of this project grants none. This project reproduces it
only so that it can interoperate with Elk hardware and with Elk's own ElkRP
programming software.

### Elk logo

The images `custom_components/elkm1/brand/icon.png` and
`custom_components/elkm1/brand/logo.png` are the Elk Products logo. They were
copied unchanged from the Home Assistant brands repository
(https://github.com/home-assistant/brands, `core_integrations/elkm1`), which
grants no license for them. They are trademarks of Elk Products, Inc., and this
project uses them only to identify the panel it supports.

### Reference tables from ElkRP

The event descriptions and the voice vocabulary come from the `EventLists` and
`WordLists` tables of `Controls2.mdb`, the reference database that ships with
Elk Products' ElkRP software. They are reproduced in these files:

- `custom_components/elkm1/event_log.py` (event descriptions)
- `custom_components/elkm1/vocabulary.py` (voice vocabulary)
- `custom_components/elkm1/services.yaml` (the voice vocabulary, repeated as
  the options of the `speak_phrase` service)
- `src/elk_programmer/data/events.csv` (event descriptions)
- `src/elk_programmer/data/voice_words.csv` (voice vocabulary)
- `tests/test_event_log.py` and `tests/test_vocabulary.py`, which check
  entries of those tables
- `docs/decisions.md`, whose 2026-09-05 entry quotes rows of both tables

The Python files ship in `elkm1.zip`. The two CSV files ship in the
elk-programmer wheel and in the Elk Programmer app image.

### Identifiers, layouts and constants from ElkRP

The Elk Programmer service and its documents were written in this repository,
but they reproduce names and values taken from ElkRP and its databases: table
and column names, record field names, the names of bits in ElkRP's private
enums, record sizes and message layouts, the eight fixed key bytes ElkRP uses
to encrypt its database, its workgroup file and user name, and citations of
decompiled ElkRP source files. The code and text written in this repository
are licensed under the Apache License 2.0, but those names and values come from
Elk Products, and this section applies to them. They appear in these files:

- `src/elk_programmer/model/specs.py`
- `src/elk_programmer/model/records.py`
- `src/elk_programmer/protocol/framing.py`
- `src/elk_programmer/protocol/messages.py`
- `src/elk_programmer/protocol/panel.py`
- `src/elk_programmer/protocol/session.py`
- `src/elk_programmer/storage/elksafe.py`
- `src/elk_programmer/storage/mdb_import.py`
- `src/elk_programmer/web/static/index.html` (the default ElkRP database path)
- `tests_programmer/test_app_mode.py`, `tests_programmer/test_elksafe.py`,
  `tests_programmer/test_mdb_import.py`, `tests_programmer/test_protocol.py`
  and `tests_programmer/test_records.py`
- `docs/programmer/backlog.md`, `docs/programmer/decisions.md`,
  `docs/programmer/elkrp-feature-catalog.md`,
  `docs/programmer/live_qualification.md`, `docs/programmer/operations.md`,
  `docs/programmer/protocol.md`, `docs/programmer/records.md` and
  `docs/programmer/security.md`
- `docs/alarmo-programming-research.md`

If another file in `src/elk_programmer/`, `tests_programmer/` or
`docs/programmer/` reproduces an ElkRP name or value, this section applies to
that name or value as well.

Earlier commits of this repository also contained Elk's ELK-M1 installation
manual (L520 Rev. K). It was removed from the tree on 2026-12-07, and it was
never licensed under this project's license.

## Modifications

Every file derived from elkm1-lib, Home Assistant Core or the Example Home
Assistant app repository was modified in this repository. The modifications
are recorded in the Git history of https://github.com/trooperthorn/ha_int_elkm1,
summarized for each release in CHANGELOG.md, and explained in docs/decisions.md.
