# This file is derived from elkm1_lib/util.py in elkm1-lib 2.2.15
# (https://github.com/gwww/elkm1), which is licensed under the MIT License and
# carries the notice "Copyright (c) 2018 Glenn Waters". The full MIT notice is in
# LICENSE.elkm1-lib in this directory. This file was modified in this
# repository, and the modifications are licensed under the Apache License 2.0.
# See LICENSE and NOTICE.md in custom_components/elkm1/.
"""Small URL utility shared by the connection and transport modules."""

from __future__ import annotations


def parse_url(url: str) -> str:
    """Return the serial port path from a `serial://` connection URL."""
    scheme, dest = url.split("://")
    if scheme != "serial":
        raise ValueError(f"Invalid scheme '{scheme}'")
    return dest
