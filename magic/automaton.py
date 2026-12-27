"""The Automaton: a query generator that drifts (prompt 09 §3, docs/story/05_automaton_and_null.md).

How it works: the player asks for a *request*: a shape (filter, sort, join, aggregate, write)
and its parts (a table, a column, a value, an order, a limit). draft() fills the shape's
template from the database's real schema and returns a syntactically perfect query. With
probability drift_rate the draft carries exactly one semantic slip, always readable against the
request: the wrong column, the wrong table, an off-by-one comparison, a missing join condition,
a LIMIT that cuts the row that mattered. A more complete request leaves less to guess, so it
drifts less. The draft goes into the editor for editing; casting it unedited is allowed.

judge() compares what was cast with the last draft: an edited cast that reaches the intended
result is a correction (the drift rate falls a step); a drifted draft cast as it was is blind
trust (the rate rises a little); a clean draft cast as it was is just trust. The rate and the
counts live in the save (state.story["automaton"]).

Must not: never import pygame; never call a network or a model; never produce SQL the guard
refuses (every template is checked by guard.inspect in the tests); never use a clock.

STATUS: requests, templates for seven shapes, ten slips, specificity, judge, the saved rate.
"""

from __future__ import annotations

import json
import random
import re
import sqlite3
from dataclasses import dataclass, field

from magic.db import DATA_DIR

SHAPES = ("filter", "sort", "join", "aggregate", "write", "reveal", "missing")
MENU = ("filter", "sort", "join", "aggregate", "write", "missing")   # what the ally page offers
SLIPS = ("wrong_column", "wrong_table", "off_by_one", "missing_join", "limit_cut", "no_coalesce",
         "wrong_key", "swapped", "equals_null", "null_for_empty")


def tuning() -> dict:
    with open(DATA_DIR / "automaton.json", encoding="utf-8") as f:
        return json.load(f)


TUNING = tuning()


@dataclass
class Request:
    shape: str
    table: str
    column: str | None = None          # what to filter, sort or group by
    value: object = None               # what to compare with
    op: str = "="                      # =, >, >=, <, <=
    order: str = "ASC"
    limit: int | None = None
    select: list[str] = field(default_factory=lambda: ["name"])
    join: dict | None = None           # {"table", "on": [left, right], "column", "op", "value"}
    source: str | None = None          # write: the table the rows come from
    fallback: str | None = None        # reveal: the column that remembers what NULL hid

    @property
    def specificity(self) -> float:
        """How much of the request the player spelled out (0..1)."""
        given = [self.column is not None, self.value is not None, self.limit is not None,
                 self.select != ["name"], self.join is not None or self.shape != "join"]
        return sum(given) / len(given)


@dataclass
class Draft:
    sql: str                           # what the Automaton wrote
    intended: str                      # what the request meant
    slip: str | None = None            # the slip it made, if any
    note: dict = field(default_factory=dict)   # what the slip changed (for the Grimoire)
    request: object = None             # the request it answered


def _lit(value) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def render(r: Request) -> str:
    """The query a request means (no slip)."""
    cols = ", ".join(r.select)
    if r.shape == "filter":
        return f"SELECT {cols} FROM {r.table} WHERE {r.column} {r.op} {_lit(r.value)}" + \
            (f" LIMIT {r.limit}" if r.limit else "")
    if r.shape == "sort":
        where = f" WHERE {r.join['column']} {r.join.get('op', '=')} {_lit(r.join['value'])}" \
            if r.join and "table" not in r.join else ""
        return f"SELECT {cols} FROM {r.table}{where} ORDER BY {r.column} {r.order}" + \
            (f" LIMIT {r.limit}" if r.limit else "")
    if r.shape == "aggregate":
        if r.column:
            return f"SELECT {r.column}, COUNT(*) FROM {r.table} GROUP BY {r.column}"
        return f"SELECT COUNT(*) FROM {r.table}"
    if r.shape == "join":
        j = r.join
        left, right = j["on"]
        sel = ", ".join(f"a.{c}" for c in r.select)
        return (f"SELECT {sel} FROM {r.table} a JOIN {j['table']} b ON b.{right} = a.{left} "
                f"WHERE b.{j['column']} {j.get('op', '=')} {_lit(j['value'])}") + \
            (f" LIMIT {r.limit}" if r.limit else "")
    if r.shape == "reveal":
        return (f"SELECT id, COALESCE({r.column}, {r.fallback}) AS {r.column} FROM {r.table}"
                + (f" WHERE id = {_lit(r.value)}" if r.value is not None else ""))
    if r.shape == "missing":
        return f"SELECT {cols} FROM {r.table} WHERE {r.column} IS NULL"
    if r.shape == "write":
        return (f"INSERT INTO {r.table} ({cols}) SELECT {cols} FROM {r.source} "
                f"WHERE {r.column} {r.op} {_lit(r.value)}") + (f" LIMIT {r.limit}" if r.limit else "")
    raise ValueError(f"unknown shape {r.shape!r}")


def _columns(conn, table: str) -> list[str]:
    try:
        return [row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')]
    except sqlite3.Error:
        return []


def _tables(conn) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table', 'view') ORDER BY name")]


def applicable(r: Request, conn) -> list[str]:
    if r.shape == "reveal":                    # NULL's sea: forget COALESCE, turn it round
        return ["no_coalesce", "swapped", "wrong_column"] + \
            (["wrong_key"] if r.value is not None else [])
    if r.shape == "missing":                   # = NULL is never true: the oldest slip of all
        return ["equals_null", "wrong_column"]
    if r.shape == "filter" and r.value == "":  # an empty text is a value; NULL is none
        return ["null_for_empty", "wrong_column"]
    out = []
    cols = _columns(conn, r.table)
    if r.column and len([c for c in cols if c != r.column and c not in r.select]) >= 1:
        out.append("wrong_column")
    needed = set(r.select) | ({r.column} if r.column else set()) | \
        ({r.join["on"][0]} if r.join and "on" in r.join else set())
    if r.shape != "write" and any(t != r.table and needed <= set(_columns(conn, t))
                                  for t in _tables(conn)):
        out.append("wrong_table")
    if r.op in (">", ">=", "<", "<=") or (r.join and r.join.get("op") in (">", ">=", "<", "<=")):
        out.append("off_by_one")
    if r.shape == "join":
        out.append("missing_join")
    if r.limit and r.limit > 1:
        out.append("limit_cut")
    return out


FLIP = {">": ">=", ">=": ">", "<": "<=", "<=": "<"}


def slip(r: Request, kind: str, conn, rng: random.Random) -> tuple[Request, dict]:
    """The request with one slip in it, and a note of what changed."""
    import copy
    s = copy.deepcopy(r)
    if kind == "wrong_column" and r.shape == "reveal":
        others = [c for c in _columns(conn, r.table) if c not in (r.column, r.fallback, "id")]
        s.fallback = rng.choice(others)
        return s, {"asked": r.fallback, "wrote": s.fallback}
    if kind == "swapped":
        s.column, s.fallback = r.fallback, r.column
        return s, {"asked": f"{r.column}, {r.fallback}", "wrote": f"{r.fallback}, {r.column}"}
    if kind == "null_for_empty":
        s.shape = "missing"
        return s, {"asked": "= ''", "wrote": "IS NULL"}
    if kind == "wrong_key":
        s.value = r.value + 1
        return s, {"asked": f"id = {r.value}", "wrote": f"id = {s.value}"}
    if kind == "wrong_column":
        others = [c for c in _columns(conn, r.table) if c != r.column and c not in r.select]
        s.column = rng.choice(others)
        return s, {"asked": r.column, "wrote": s.column}
    if kind == "wrong_table":
        needed = set(r.select) | ({r.column} if r.column else set()) | \
            ({r.join["on"][0]} if r.join and "on" in r.join else set())
        others = [t for t in _tables(conn) if t != r.table and needed <= set(_columns(conn, t))]
        s.table = rng.choice(others)
        return s, {"asked": r.table, "wrote": s.table}
    if kind == "off_by_one":
        if r.op in FLIP:
            s.op = FLIP[r.op]
            return s, {"asked": r.op, "wrote": s.op}
        s.join = dict(r.join, op=FLIP[r.join["op"]])
        return s, {"asked": r.join["op"], "wrote": s.join["op"]}
    if kind == "limit_cut":
        s.limit = r.limit - 1
        return s, {"asked": f"LIMIT {r.limit}", "wrote": f"LIMIT {s.limit}"}
    raise ValueError(kind)


def draft(r: Request, conn, rng: random.Random, drift_rate: float) -> Draft:
    intended = render(r)
    # A complete request leaves less to guess: the drift falls with its specificity.
    p = drift_rate * (1 - TUNING["specificity_discount"] * r.specificity)
    kinds = applicable(r, conn)
    if not kinds or rng.random() >= p:
        return Draft(intended, intended)
    kind = rng.choice(kinds)
    if kind == "no_coalesce":
        sql = re.sub(r"COALESCE\((\w+), \w+\) AS \w+", r"\1", intended)
        return Draft(sql, intended, kind, {"asked": "COALESCE", "wrote": "(nothing)"})
    if kind == "equals_null":
        return Draft(intended.replace("IS NULL", "= NULL"), intended, kind,
                     {"asked": "IS NULL", "wrote": "= NULL"})
    if kind == "missing_join":
        sql = re.sub(r" ON b\.\w+ = a\.\w+", "", intended)
        return Draft(sql, intended, kind, {"asked": "ON ...", "wrote": "(nothing)"})
    slipped, note = slip(r, kind, conn, rng)
    return Draft(render(slipped), intended, kind, note)


def normal(sql: str) -> str:
    return " ".join(sql.replace(";", " ").split()).lower()


def _rows(conn, sql: str, ordered: bool = False):
    """The rows a query returns, as comparable text. When the request asks for an order, the
    order is part of the answer (audit: 116, 118, 119 is not "highest first")."""
    from magic.guard import sandbox
    try:
        with sandbox(conn):                    # her query: the guard's limits hold here too
            rows = list(map(repr, conn.execute(sql).fetchall()))
    except (sqlite3.Error, sqlite3.Warning):
        return None
    return rows if ordered else sorted(rows)


def _ordered(sql: str) -> bool:
    return re.search(r"\bORDER\s+BY\b", sql, re.I) is not None


def judge(d: Draft | None, cast_sql: str, conn) -> str:
    """'correction', 'blind', 'trusted', 'edited' or 'by_hand' for a cast after a draft.
    Reads only (it never runs a write: a write is judged by its text)."""
    if d is None:
        return "by_hand"
    unedited = normal(cast_sql) == normal(d.sql)
    if unedited:
        if d.slip and cast_sql.lstrip().upper().startswith("SELECT"):
            # A slip that changes nothing on these rows (no COALESCE on a row that is not
            # NULL) is not trusting blindly: the result is what was asked.
            ordered = _ordered(d.intended)
            want, got = _rows(conn, d.intended, ordered), _rows(conn, cast_sql, ordered)
            if want is not None and want == got:
                return "trusted"
        return "blind" if d.slip else "trusted"
    if not d.slip:
        return "edited"
    if cast_sql.lstrip().upper().startswith("SELECT"):
        ordered = _ordered(d.intended)
        want, got = _rows(conn, d.intended, ordered), _rows(conn, cast_sql, ordered)
        return "correction" if want is not None and want == got else "edited"
    return "correction" if normal(cast_sql) == normal(d.intended) else "edited"


def update_rate(rate: float, verdict: str) -> float:
    t = TUNING
    if verdict == "correction":
        rate -= t["correction_step"]
    elif verdict == "blind":
        rate += t["blind_step"]
    return round(min(t["max_rate"], max(t["min_rate"], rate)), 3)


def saved(story: dict) -> dict:
    """The Automaton's record in the save: its drift rate, corrections, whether it joined."""
    return story.setdefault("automaton", {"drift": TUNING["trial_rate"], "corrections": 0,
                                          "blind": 0, "joined": False})
