"""The licence and notice files that must travel with every install.

HACS and the Marketplace install only custom_components/elkm1, and the release
archive is built from that directory alone, so the Apache-2.0 LICENSE, the
NOTICE.md that credits the upstream sources and carves out the Elk Products
material, and elkm1-lib's MIT notice must all live inside it. These tests fail
if a copy drifts from the root file or if the built archive leaves one out.
See docs/decisions.md 2026-12-07.
"""

from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components" / "elkm1"
REQUIRED_IN_ARCHIVE = ("LICENSE", "NOTICE.md", "helpers/elk/LICENSE.elkm1-lib")


def _load_builder():
    scripts = ROOT / "scripts"
    sys.path.insert(0, str(scripts))
    try:
        spec = importlib.util.spec_from_file_location(
            "build_release_artifacts", scripts / "build_release_artifacts.py"
        )
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(scripts))


def test_integration_copies_match_the_root_files():
    for name in ("LICENSE", "NOTICE.md"):
        assert (INTEGRATION / name).read_bytes() == (ROOT / name).read_bytes(), name


def test_root_license_is_apache_2_0():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.lstrip().startswith("Apache License")
    assert "Version 2.0, January 2004" in text


def test_elkm1_lib_notice_keeps_the_upstream_copyright_line():
    text = (INTEGRATION / "helpers" / "elk" / "LICENSE.elkm1-lib").read_text(encoding="utf-8")
    assert text.startswith("MIT License\n")
    assert "Copyright (c) 2018 Glenn Waters" in text


def test_release_archive_contains_the_licence_and_notice_files(tmp_path):
    builder = _load_builder()
    archive = tmp_path / "elkm1.zip"
    builder.build_archive(ROOT, archive)
    with zipfile.ZipFile(archive) as zipped:
        names = set(zipped.namelist())
        for name in REQUIRED_IN_ARCHIVE:
            assert name in names, name
        assert zipped.read("LICENSE") == (ROOT / "LICENSE").read_bytes()
        assert zipped.read("NOTICE.md") == (ROOT / "NOTICE.md").read_bytes()
