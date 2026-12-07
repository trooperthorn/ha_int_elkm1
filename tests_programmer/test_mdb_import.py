"""Importer tests against a fake row source; no Access driver needed."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

import pytest

from elk_programmer.model import specs
from elk_programmer.model.records import blank_record, record_to_columns
from elk_programmer.storage.mdb_import import (
    ACCOUNT_COLUMNS,
    OdbcSource,
    import_account,
    list_accounts,
)


class FakeSource:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "Accounts": [
                {
                    "Account": "Sample",
                    "Name": "Example",
                    "Notes": "",
                    "ControlType": "M1G",
                    "ControlSoftwareVersion": "5.3.18",
                    "ControlHardwareVersion": "",
                    "ControlBootVersion": "",
                    "ControlVoiceListVersion": "",
                    "ControlSerialNumber": "000000",
                    "IPAddress": "192.0.2.10",
                    "IPPort": 2601,
                    "NetNonSecure": 0,
                    "HasC1M1": 0,
                }
            ]
        }
        zone = blank_record(specs.ZONE)
        zone["ZnZoneName"] = "Garage"
        zone["ZnFunction"] = 4
        zone["ZnRCAlarm"] = 0x13
        row = {"Account": "Sample", "ZoneNum": 5, **record_to_columns(specs.ZONE, zone)}
        self.tables["ZoneDefinitions"] = [row]
        for spec in specs.ALL_SPECS:
            self.tables.setdefault(spec.table, [])

    def rows(
        self, table: str, columns: Iterable[str], where: str, params: tuple[Any, ...]
    ) -> list[Mapping[str, Any]]:
        cols = list(columns)
        out = []
        for row in self.tables[table]:
            if where and row.get("Account") != params[0]:
                continue
            out.append({c: row.get(c) for c in cols})
        return out


def test_list_and_import() -> None:
    src = FakeSource()
    assert list_accounts(src)[0]["Name"] == "Example"
    acct = import_account(src, "Sample")
    assert acct.connection.host == "192.0.2.10"
    assert acct.connection.port == 2601
    assert acct.connection.secure is True
    assert acct.identity.software_version == "5.3.18"
    assert acct.numbers("zone") == [5]
    zone = acct.record("zone", 5)
    assert zone["ZnZoneName"] == "Garage"
    assert zone["ZnFunction"] == 4
    assert zone["ZnRCAlarm"] == 0x13


def test_mdb_connection_string_values_are_escaped() -> None:
    from elk_programmer.storage.mdb_import import connection_string

    text = connection_string("C:\\x.mdb", "pw};DRIVER={evil", "C:\\w.mdw")
    # The closing brace is doubled and the whole value braced, so it stays one attribute.
    assert "PWD={pw}};DRIVER={evil};" in text
    assert "DBQ={C:\\x.mdb};SystemDB={C:\\w.mdw};" in text


class RecordingCursor:
    """Stands in for a pyodbc connection and cursor; records each query.

    Every query answers one row of zeros with the columns it selected, so the
    importer runs end to end without an Access driver.
    """

    def __init__(self) -> None:
        self.executed: list[tuple[str, tuple[Any, ...]]] = []
        self.description: list[tuple[str]] = []

    def cursor(self) -> RecordingCursor:
        return self

    def execute(self, sql: str, params: tuple[Any, ...]) -> None:
        self.executed.append((sql, params))
        selected = sql.split(" FROM ", 1)[0]
        self.description = [(name,) for name in re.findall(r"\[(\w+)\]", selected)]

    def fetchall(self) -> list[tuple[int, ...]]:
        return [tuple(0 for _ in self.description)]


def _odbc_source() -> tuple[OdbcSource, RecordingCursor]:
    source = object.__new__(OdbcSource)  # skips pyodbc.connect
    conn = RecordingCursor()
    source._conn = conn
    return source, conn


HOSTILE_NAMES = [
    "Accounts]; DROP TABLE [Accounts",
    "Accounts] UNION SELECT [Password] FROM [MSysAccounts",
    "Name], [Notes",
    "[Name",
    "Name'",
    'Name"',
    "Name;",
    "Name\n",
    "Name\x00",
    "Zone Name",
    "",
    "1Name",
    "N" * 65,
]


@pytest.mark.parametrize("table", HOSTILE_NAMES)
def test_odbc_rows_refuses_a_hostile_table(table: str) -> None:
    source, conn = _odbc_source()
    with pytest.raises(ValueError, match="not a plain table or column name") as err:
        source.rows(table, ("Account",), "", ())
    assert repr(table) in str(err.value)
    assert conn.executed == []


@pytest.mark.parametrize("column", HOSTILE_NAMES)
def test_odbc_rows_refuses_a_hostile_column(column: str) -> None:
    source, conn = _odbc_source()
    with pytest.raises(ValueError, match="not a plain table or column name") as err:
        source.rows("Accounts", ("Account", column), "", ())
    assert repr(column) in str(err.value)
    assert conn.executed == []


@pytest.mark.parametrize(
    "where",
    [
        "[Account] = 'Sample' OR 1=1",
        "[Account] = ?; DROP TABLE [Accounts]",
        "[Account] = ? OR 1=1",
        "1=1",
        "[Name] = ?",
        "[Account] = ? ",
        "[account] = ?",
    ],
)
def test_odbc_rows_refuses_a_hostile_where(where: str) -> None:
    source, conn = _odbc_source()
    with pytest.raises(ValueError, match="unsupported WHERE clause") as err:
        source.rows("Accounts", ("Account",), where, ("Sample",))
    assert repr(where) in str(err.value)
    assert conn.executed == []


def test_odbc_rows_keeps_the_bracket_quoting_and_binds_the_account() -> None:
    source, conn = _odbc_source()
    source.rows("Accounts", ("Account", "Name"), "[Account] = ?", ("x'; --",))
    assert conn.executed == [
        ("SELECT [Account], [Name] FROM [Accounts] WHERE [Account] = ?", ("x'; --",))
    ]


def _selected(sql: str) -> set[str]:
    return set(re.findall(r"\[(\w+)\]", sql.split(" FROM ", 1)[0]))


def test_odbc_rows_accepts_every_real_table_and_column() -> None:
    """The importer's own queries, over every spec, pass the check."""
    source, conn = _odbc_source()
    list_accounts(source)
    import_account(source, "Sample")
    tables = {sql.split(" FROM [", 1)[1].split("]", 1)[0] for sql, _ in conn.executed}
    assert tables == {"Accounts", *(spec.table for spec in specs.ALL_SPECS)}
    expected = set(ACCOUNT_COLUMNS)
    for spec in specs.ALL_SPECS:
        if spec.key:
            expected.add(spec.key)
        for f in (*spec.fields, *spec.extra):
            expected.update(f.column_names())
    assert expected <= set().union(*(_selected(sql) for sql, _ in conn.executed))
    assert all(params == ("Sample",) for sql, params in conn.executed if "WHERE" in sql)
