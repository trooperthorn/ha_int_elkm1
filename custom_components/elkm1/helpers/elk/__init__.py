# This package is a port of elkm1-lib 2.2.15 (https://github.com/gwww/elkm1),
# which is licensed under the MIT License and carries the notice
# "Copyright (c) 2018 Glenn Waters". This file is derived from
# elkm1_lib/__init__.py, and each module in the package names the elkm1_lib
# file it derives from. The full MIT notice is in LICENSE.elkm1-lib in this
# directory. The package was modified in this repository, and the
# modifications are licensed under the Apache License 2.0. See LICENSE and
# NOTICE.md in custom_components/elkm1/.
"""ELK-M1 protocol implementation owned by this integration directly.

Replaces the third-party `elkm1-lib` dependency; see docs/decisions.md
(2026-09-05) for why, and docs/protocol.md / docs/protocol_coverage.md for
what was verified against the manufacturer's primary-source PDF and real
hardware while rewriting it.
"""

from __future__ import annotations

from .hub import Elk

__all__ = ["Elk"]
