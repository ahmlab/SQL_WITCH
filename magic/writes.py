"""The casting contract for writes (prompt 09 §1): INSERT, UPDATE and DELETE as spells.

How it works: before a write runs, capture() copies the rows of every table that has a write
effect (data/writes.json); after it runs, diff() lists what changed, row by row: inserted,
updated (in the columns that count), deleted. apply() then walks the changes in order under the
Rule of the Page: the first page_rows changes take effect (if the caster can pay each one's MP),
the rest are paid like overflowed rows and undone, and a change the caster cannot pay for is
undone too. So the database only keeps the changes that took effect, and the page echoes every
one of them (+ inserted, ~ updated, - deleted), so the rule stays visible.

Effects: summon (a row inserted into allies, copied from a real villagers row: an ally cannot be
conjured), banish (a minion row deleted), hex (a foe's weakness rewritten; a guardian with a
locked weakness refuses it), correct (a decree rewritten), clear (clutter deleted). What each
effect does to the fight is the battle's business (magic/battle.py): this module only decides
which changes stand and what they cost.

Must not: never import pygame; never consume the battle's rng; never keep a change it did not
charge for.

STATUS: capture, diff, Rule of the Page for writes, undo, summon check, echo rows.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field

from magic.db import DATA_DIR


def load() -> dict:
    with open(DATA_DIR / "writes.json", encoding="utf-8") as f:
        return json.load(f)


EFFECTS = load()["effects"]
MARK = {"insert": "+", "update": "~", "delete": "-"}


@dataclass
class Change:
    table: str
    verb: str                     # insert | update | delete
    rowid: int
    columns: list[str]
    before: tuple | None          # None for an insert
    after: tuple | None           # None for a delete
    effect: dict = field(default_factory=dict)

    @property
    def row(self) -> dict:
        values = self.after if self.after is not None else self.before
        return dict(zip(self.columns, values))

    def echo(self) -> tuple:
        values = self.after if self.after is not None else self.before
        return (MARK[self.verb], self.table, ", ".join("NULL" if v is None else str(v)
                                                       for v in values))


def _tables(conn) -> set[str]:
    try:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    except sqlite3.Error:
        return set()


def capture(conn) -> dict:
    """The rows of every table with a write effect, by rowid, before a write."""
    out = {}
    present = _tables(conn)
    for table in {e["table"] for e in EFFECTS} & present:
        try:
            cursor = conn.execute(f'SELECT rowid, * FROM "{table}"')
        except sqlite3.Error:
            continue
        columns = [d[0] for d in cursor.description][1:]
        out[table] = (columns, {r[0]: tuple(r[1:]) for r in cursor.fetchall()})
    return out


def _effect(table: str, verb: str, changed: set[str] | None) -> dict | None:
    for e in EFFECTS:
        if e["table"] == table and e["verb"] == verb:
            if verb == "update" and e.get("columns") and changed is not None and \
                    not set(e["columns"]) & changed:
                continue
            return e
    return None


def diff(conn, before: dict) -> list[Change]:
    """What a write changed in the effect tables, in a stable order (table, then rowid)."""
    after = capture(conn)
    changes = []
    for e_table in [e["table"] for e in EFFECTS]:
        if e_table in {c.table for c in changes} or e_table not in before and e_table not in after:
            continue
        cols_b, rows_b = before.get(e_table, ([], {}))
        cols_a, rows_a = after.get(e_table, (cols_b, {}))
        if cols_a != cols_b and cols_b:
            continue                         # the table was reshaped: not a write effect
        columns = cols_a or cols_b
        for rowid in sorted(set(rows_a) | set(rows_b)):
            old, new = rows_b.get(rowid), rows_a.get(rowid)
            if old == new:
                continue
            verb = "insert" if old is None else "delete" if new is None else "update"
            changed = None if verb != "update" else \
                {c for c, a, b in zip(columns, old, new) if a != b}
            effect = _effect(e_table, verb, changed)
            if effect is not None:
                changes.append(Change(e_table, verb, rowid, columns, old, new, effect))
    return changes


def undo(conn, change: Change) -> None:
    """Take one change back (the engine's own write, outside the player's query)."""
    t, cols = change.table, change.columns
    if change.verb == "insert":
        conn.execute(f'DELETE FROM "{t}" WHERE rowid = ?', (change.rowid,))
    elif change.verb == "delete":
        names = ", ".join(f'"{c}"' for c in cols)
        marks = ", ".join("?" for _ in cols)
        conn.execute(f'INSERT INTO "{t}" (rowid, {names}) VALUES (?, {marks})',
                     (change.rowid, *change.before))
    else:
        sets = ", ".join(f'"{c}" = ?' for c in cols)
        conn.execute(f'UPDATE "{t}" SET {sets} WHERE rowid = ?', (*change.before, change.rowid))


def summon_is_real(conn, change: Change) -> bool:
    """An ally must copy a real row of its source table (name, power and element)."""
    e = change.effect
    source, match = e.get("source"), e.get("match") or []
    if not source:
        return True
    row = change.row
    where = " AND ".join(f'"{c}" IS ?' for c in match)
    try:
        return conn.execute(f'SELECT 1 FROM "{source}" WHERE {where}',
                            [row.get(c) for c in match]).fetchone() is not None
    except sqlite3.Error:
        return False


@dataclass
class WriteResult:
    kept: list[Change] = field(default_factory=list)
    fizzled: list[tuple[Change, str, int]] = field(default_factory=list)   # change, reason, paid
    mp_spent: int = 0
    echo_columns: list[str] = field(default_factory=lambda: ["mark", "table", "row"])
    echo_rows: list[tuple] = field(default_factory=list)


def apply(conn, changes: list[Change], mp: int, page_rows: int,
          refuse=lambda change: None) -> WriteResult:
    """The Rule of the Page for writes. `refuse(change)` returns a reason to refuse a change
    the world will not allow (a locked weakness), or None."""
    out = WriteResult()
    seen_allies: set = set()
    for i, change in enumerate(changes):
        out.echo_rows.append(change.echo())
        cost = int(change.effect.get("mp", 0))
        paid = min(cost, mp)
        mp -= paid
        out.mp_spent += paid
        reason = None
        if i >= page_rows:
            reason = "overflow"
        elif paid < cost:
            reason = "no_mana"
        elif change.effect["effect"] == "summon":
            name = change.row.get("name")
            if not summon_is_real(conn, change):
                reason = "forged"
            elif name in seen_allies:
                reason = "duplicate"
            seen_allies.add(name)
        if reason is None:
            reason = refuse(change)
        if reason is None:
            out.kept.append(change)
        else:
            out.fizzled.append((change, reason, paid))
    for change, _, _ in reversed(out.fizzled):     # newest first: rowids stay consistent
        undo(conn, change)
    return out
