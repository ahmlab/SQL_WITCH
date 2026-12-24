"""Reading a beginner's mistake closely enough to say exactly what to change (audit P0).

A useful message answers four questions apart: could SQLite read the query, did it return the
rows the player wanted, what did the Grimoire do with them, and what did the foe block. This
module answers the first two for the slips every beginner makes, and points at the spot:

- an unclosed quote: "the quote after Tide is never closed" (the cursor goes to the end);
- a bare word where text was meant (`element = Tide`): SQLite reads Tide as a column, so the
  error is "no such column"; the Grimoire asks "do you mean the text 'Tide'?";
- a literal that matches nothing only because of its letter case (`'storm'` for 'Storm'), or a
  value that does not exist at all: the values that do exist are listed;
- a forgotten comma (`SELECT name weakness`): SQLite reads weakness as a new name for name, so
  the result has a misleading header; the Grimoire says the comma separates columns.

How it works: errors are raised by the guard as Miscast with a key, its params and `at` (the
character offset to put the cursor on). Notes on a query that ran are (key, params) pairs from
notes(); they read the database only through plain SELECTs on quoted identifiers.

Must not: never import pygame; never change the database; never use a battle's rng.

STATUS: unclosed quote, bare text, letter case, unknown value, forgotten comma.
"""

from __future__ import annotations

import re
import sqlite3

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

_COMMENTS = re.compile(r"--[^\n]*|/\*.*?\*/", re.S)


def open_quote(sql: str) -> int | None:
    """The offset of a single quote that is never closed, or None. Doubled quotes ('') inside a
    string and quotes inside comments or double-quoted identifiers do not count."""
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c == "-" and sql.startswith("--", i):
            end = sql.find("\n", i)
            i = n if end < 0 else end + 1
            continue
        if c == "/" and sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        if c in "'\"`":
            j = i + 1
            while True:
                j = sql.find(c, j)
                if j < 0:
                    return i if c == "'" else None
                if j + 1 < n and sql[j + 1] == c:        # '' is a quote inside the string
                    j += 2
                    continue
                break
            i = j + 1
            continue
        i += 1
    return None


def quoted_word(sql: str, at: int) -> str:
    """The first word written after the quote at `at` (what the player meant as text)."""
    found = re.match(r"\s*([^\s,;)]+)", sql[at + 1:])
    return found.group(1) if found else ""


_COMPARE_BARE = r"(?:=|==|<>|!=|<=|>=|<|>|\bIN\s*\(|\bLIKE|,)\s*{word}\b"


def bare_text(sql: str, missing: str) -> int | None:
    """Where `missing` (a column SQLite could not find) stands after a comparison, as if it
    were meant as text: `element = Tide`. Returns its offset, or None."""
    text = _COMMENTS.sub(lambda m: " " * len(m.group(0)), sql)
    found = re.search(_COMPARE_BARE.format(word=re.escape(missing)), text, re.I)
    if found is None:
        return None
    return found.end() - len(missing)


def missing_column(error_text: str) -> str | None:
    found = re.search(r"no such column: ([\w.]+)", error_text)
    if not found:
        return None
    return found.group(1).split(".")[-1]


# ------------------------------------------------------------------ notes on a query that ran

def _tree(sql: str):
    try:
        trees = [t for t in sqlglot.parse(sql, read="sqlite") if t is not None]
    except (ParseError, TokenError):
        return None
    return trees[0] if len(trees) == 1 else None


def _tables(conn: sqlite3.Connection) -> dict[str, list[str]]:
    out = {}
    try:
        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view')")]
        for name in names:
            out[name.lower()] = [r[1] for r in conn.execute(f'PRAGMA table_info("{name}")')]
    except sqlite3.Error:
        pass
    return out


def forgotten_comma(sql: str, conn: sqlite3.Connection) -> tuple[str, str] | None:
    """(column, alias) when a SELECT list has `a b` with b a real column and no AS written:
    the player most likely meant two columns."""
    tree = _tree(sql)
    if tree is None:
        return None
    columns = {c.lower() for cols in _tables(conn).values() for c in cols}
    for select in tree.find_all(exp.Select):
        for item in select.expressions:
            if not isinstance(item, exp.Alias) or not isinstance(item.this, exp.Column):
                continue
            alias = item.alias
            if alias.lower() not in columns:
                continue
            source = item.this.name
            if re.search(rf"\b{re.escape(source)}\s+AS\s+{re.escape(alias)}\b", sql, re.I):
                continue                                   # written on purpose
            return source, alias
    return None


def _values(conn, table: str, column: str, limit: int = 12) -> list:
    try:
        return [r[0] for r in conn.execute(
            f'SELECT DISTINCT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL '
            f'ORDER BY 1 LIMIT {limit}')]
    except sqlite3.Error:
        return []


def missed_value(sql: str, conn: sqlite3.Connection) -> tuple[str, dict] | None:
    """For a query that returned nothing: a text literal compared with = that matches no row
    of its column. ("note.case", ...) when only the letter case differs, ("note.no_value", ...)
    with the values that exist otherwise."""
    tree = _tree(sql)
    if tree is None:
        return None
    tables = _tables(conn)
    aliases = {}
    for table in tree.find_all(exp.Table):
        aliases[(table.alias or table.name).lower()] = table.name.lower()
    for eq in tree.find_all(exp.EQ):
        column, literal = eq.this, eq.expression
        if isinstance(column, exp.Literal):
            column, literal = literal, column
        if not (isinstance(column, exp.Column) and isinstance(literal, exp.Literal)
                and literal.is_string):
            continue
        name, value = column.name, literal.this
        candidates = [aliases[column.table.lower()]] if column.table and \
            column.table.lower() in aliases else list(aliases.values())
        for table in candidates:
            cols = {c.lower(): c for c in tables.get(table, [])}
            if name.lower() not in cols:
                continue
            values = _values(conn, table, cols[name.lower()])
            if not values or not all(isinstance(v, str) for v in values) or value in values:
                continue
            same = [v for v in values if v.lower() == value.lower()]
            if same:
                return "note.case", {"value": value, "right": same[0], "column": name}
            return "note.no_value", {"value": value, "column": name,
                                     "values": ", ".join(f"'{v}'" for v in values)}
    return None


def notes(sql: str, conn: sqlite3.Connection, rows) -> list[tuple[str, dict]]:
    """What the Grimoire should point out about a read that ran (possibly nothing)."""
    found = []
    comma = forgotten_comma(sql, conn)
    if comma:
        found.append(("note.comma", {"column": comma[0], "alias": comma[1]}))
    if not rows:
        missed = missed_value(sql, conn)
        if missed:
            found.append(missed)
    return found
