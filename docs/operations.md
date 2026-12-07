# Operations

Configuration knobs, the test gate, and the release path. Protocol and device
facts live in `protocol.md`; design rationale lives in `design.md`.

## Test gate

The gate is the same on a workstation and in CI: `ruff check .`, `mypy
--config-file mypy.ini custom_components/elkm1`, `pytest -ra --strict-markers
tests/`, then `python scripts/build_release_artifacts.py --validate-only`.
Pins live in `requirements-dev.txt` and `requirements-core.txt`. The Home
Assistant test harness is `pytest-homeassistant`, published from
`home-assistant/core` (`packages/pytest-homeassistant`). Each harness release
pins the exact core release it was cut from, so the harness pin in
`requirements-dev.txt` and the `homeassistant` pin in `requirements-core.txt`
carry the same version and are bumped together. The core pin is still
installed second from its own file, and the CI job checks the installed core
version against a literal, so a harness bump that silently moves the core is
caught. The same step fails on Python older than 3.14.2, which core 2026.12
requires (`REQUIRED_PYTHON_VER` in `homeassistant/const.py`) and the harness
requires too (`requires-python` in its `pyproject.toml`). `pytest.ini` passes
`-p no:respx`: core aliases `httpx` to `httpx2` when `homeassistant` is first
imported and refuses to if `httpx` is already loaded, which the separate respx
pytest plugin would do. The harness's own HTTP mocks still use respx. The
harness enables custom integrations by default, so `tests/conftest.py` needs
no `pytest_plugins` line or `enable_custom_integrations` wrapper. The harness
imports `fcntl`, so on Windows the suite runs under WSL.

## Live hardware debug check

`scripts/live_debug_check.py` runs the real integration - config entry setup,
the coordinator, entity-registry forwarding, clean unload - against a real
panel, for debugging a connectivity problem or as a release-qualification
step. It is not part of the CI gate (it touches a real serial connection)
and is read-only by design: no arm/disarm/output/bypass/write
command is ever sent. Unlike the full pytest suite, only the harness's
`common.py` helpers are needed, not `plugins.py` (which imports `fcntl`), so
this one script runs natively on Windows against a COM port with no WSL
detour: `python scripts/live_debug_check.py --port COM3 -v`. See
`docs/live_qualification.md`'s sixth 2026-09-05 entry for what it verified
and why the harness needs a couple of workarounds (a domain collision with a
built-in core `elkm1` integration; a `ContextVar`-only deprecation notice
that only misfires because this script's call stack isn't a real
integration-loader frame).

## Release path

A merge to `main` is the only release path. Nobody edits the manifest
version or pushes a tag by hand.

1. `Release` runs on every push to `main`. It calls the Test and Validate
   workflows, then reads the version from `custom_components/elkm1/manifest.json`
   through `.release.json`. If a published release for that version already
   exists it stops. Otherwise it creates the `v<version>` tag on the exact
   commit, drafts a release with generated notes, and publishes it. HACS
   installs the tagged tree, so no archive or checksum is attached.
2. `Prepare release` runs after every successful `Release` on `main`. When the
   manifest version equals the latest published release and
   `custom_components/elkm1` changed since that tag, it runs
   `scripts/set_version.py --next-from-tags`, pushes the bump to
   `automation/calver-release` with a GitHub App token, opens a PR, and arms
   squash auto-merge. The merge triggers `Release` again, which publishes the
   new version. Docs, tests, and workflow changes do not bump the version.
3. Without the GitHub App credentials the second step fails at its credential
   check and nothing else happens. The repository still releases: run
   `python scripts/set_version.py --next-from-tags` on a branch, open the PR,
   and the merge publishes.

`.release.json` is the single statement of what ships: the tag prefix (`v`,
matching every existing tag), the time zone the CalVer date is taken in, the
release-bearing path, and the version field. `scripts/set_version.py` is the
only writer of that field; `scripts/release_config.py` and
`scripts/build_release_artifacts.py --validate-only` are the independent
reader the workflows use, so a writer defect cannot validate itself.

Versions are `YYYY.MM.DD.N` in `America/Chicago`. `set_version.py` counts
existing tags for the day to pick `N`.

### GitHub App for zero-touch version PRs

`Prepare release` needs a GitHub App with repository permissions Contents:
Read and write and Pull requests: Read and write, installed on this
repository, plus the repository variable `RELEASE_AUTOMATION_CLIENT_ID` and
the Actions secret `RELEASE_AUTOMATION_PRIVATE_KEY`. The same App can be
installed on every trooperthorn Home Assistant repository; each repository
holds its own copy of the variable and secret. The App token is created only
after the workflow has proved a bump is needed, expires on its own, and is
scoped to this repository. The workflow's own `GITHUB_TOKEN` stays read-only.

### Branch and protection settings

`main` is the only long-lived branch. Work happens on short-lived branches
that end in a squash-merged PR and are deleted on merge. Branch protection
requires the job display names `pytest (Python 3.14)`, `HACS validation`,
`hassfest (manifest sanity)`, `CodeQL (python)`, and `Python static security
checks`, with strict up-to-date checks, enforced for administrators, no force
pushes, no deletions, and no required approvals, because a single maintainer
cannot approve their own PR and the automation must not need a bypass.

## Release artifacts

A merge to main publishes one release carrying both products: `elkm1.zip`,
the deterministic HACS archive of the integration (HACS installs it because
`hacs.json` sets `zip_release`), and the programmer wheel the app installs by
version. Each has an SPDX SBOM, a line in `SHA256SUMS`, and provenance and
SBOM attestations. The release workflow's summary prints the verification
commands; the short form is `gh attestation verify <asset> -R trooperthorn/ha_int_elkm1`.

The release also carries `constraints.txt`, the wheel's runtime dependencies
pinned by version and SHA-256, and it has its own line in `SHA256SUMS`. The
app's Dockerfile downloads the wheel, `constraints.txt` and `SHA256SUMS` for
its version and checks the first two against the third. It then installs with
`pip --require-hashes -r constraints.txt` plus a one-line requirement that
carries the wheel's hash from `SHA256SUMS`, and runs `pip check`. It uses
`-r`, not `-c`, because pip 25.1 (tested) rejects hashes given only in a
constraints file. The CI image scan (`ELK_PROGRAMMER_SOURCE=git`) installs the
same `constraints.txt` from the commit under test, so Grype sees the
dependency set a release would ship.

The release runs as two jobs. `build` has a read-only token: it runs the
repository's scripts, builds the archive and the wheel, writes the SBOMs and
`SHA256SUMS`, and uploads `dist/` as a workflow artifact. `publish` holds
`contents`, `attestations` and `id-token` write. It has no checkout: it
downloads `dist/`, re-checks it against `SHA256SUMS`, attests, then tags,
drafts, uploads and publishes.

### Pinned build and runtime files

| File | Generated from | Used by |
|---|---|---|
| `constraints.txt` | `constraints.in` | release asset; app image install; CI image scan |
| `requirements-build.txt` | `requirements-build.in` | `release.yml` wheel build (`--require-hashes`, `--no-isolation`) |
| `requirements-programmer.txt` | hand-pinned | programmer CI job |

Both `.txt` files are pip-compile output, which Dependabot's `pip` ecosystem
keeps current. Regenerate them on Linux with Python 3.14, because that is what
the runner and the app image use and pip-compile resolves platform markers for
the machine it runs on. The exact command is in each `.in` file's header:

```bash
pip-compile --allow-unsafe --generate-hashes --no-emit-index-url --strip-extras \
  --output-file=constraints.txt constraints.in
```

When `[project].dependencies` in `pyproject.toml` changes, update
`constraints.in` to match, regenerate `constraints.txt`, and keep the runtime
pins in `requirements-programmer.txt` equal to it, so CI tests the versions
that ship. The setuptools pin in `pyproject.toml` `[build-system]` and the one
in `requirements-build.in` move together; Dependabot's `build-toolchain` group
bumps them in one PR.

## Runtime knobs

The options flow allows a poll interval up to 300 seconds. After connecting, the
integration waits five seconds and then logs which Global Programming broadcast settings
it has confirmed active; an "unconfirmed" setting may only mean that nothing of that
type has changed yet, so check the panel before assuming it is off.

Diagnostics exports redact the pin and serial port (`diagnostics.py`'s `TO_REDACT`).

## Line endings

`.gitattributes` pins every text file to LF. Windows checkouts with
`core.autocrlf` used to produce CRLF working copies that broke tools reading
the tree from WSL; the rule now travels with the clone.
