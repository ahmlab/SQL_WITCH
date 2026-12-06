"""The Sorting Sage's whim (Act 1, ORDER BY): reading the order a query asks for.

How it works: the Sage sorts everything by whatever pleases it that day, and its whim is the
ORDER BY of its own last query (the player reads it in the foe's book). A page that reaches the
Sage sorted its way (the same first column, the same direction) hits fully; any other page is
read out of order and hits for a share of its power (data/guardians/sorting_sage.json,
disorder_shield). A catalogue settles every whim: any index on the spells table, and the Sage
has nothing left to demand (its trick, data/tricks.json).

The order is read from the query itself with the SQL parser, never from the result: a page of
one row is in no order at all until the query says which.

Must not: never import pygame; never run the player's query (inspect only the text); never
raise on a query it cannot read (it is simply in no order).

STATUS: order_of, whim text, matches, catalogued.
"""

from __future__ import annotations

import sqlite3

import sqlglot
from sqlglot import exp

ANY = "any"                       # an encounter's whim: any ORDER BY at all will do


def order_of(sql: str) -> tuple[str, str] | None:
    """(column, 'ASC' or 'DESC') of the first ORDER BY key of the outermost query, or None."""
    try:
        trees = [t for t in sqlglot.parse(sql, read="sqlite") if t is not None]
    except Exception:
        return None
    for tree in trees:
        if isinstance(tree, exp.Transaction) or isinstance(tree, exp.Commit):
            continue
        order = tree.args.get("order")
        if order is None and isinstance(tree, exp.With):
            order = tree.this.args.get("order") if tree.this is not None else None
        if order is None or not order.expressions:
            return None
        key = order.expressions[0]
        column = key.this
        while isinstance(column, (exp.Collate, exp.Paren)):
            column = column.this
        if not isinstance(column, exp.Column):
            return None
        return column.name.lower(), "DESC" if key.args.get("desc") else "ASC"
    return None


def text(order: tuple[str, str] | None) -> str:
    """How a whim is written and shown: 'power DESC'. SQL stays English in every language."""
    return f"{order[0]} {order[1]}" if order else ""


def parse(whim: str) -> tuple[str, str] | None:
    """'power DESC' -> ('power', 'DESC'); 'name' -> ('name', 'ASC'); 'any' and '' -> None."""
    words = (whim or "").split()
    if not words or words[0] == ANY:
        return None
    return words[0].lower(), (words[1].upper() if len(words) > 1 else "ASC")


def matches(sql: str, whim: str) -> bool:
    """Does this query sort the way the whim asks? ('any': does it sort at all?)"""
    found = order_of(sql)
    if found is None:
        return False
    if (whim or "").strip() == ANY:
        return True
    return found == parse(whim)


def catalogued(conn: sqlite3.Connection) -> bool:
    """Is there an index on the spells table (a catalogue that answers every whim)?"""
    try:
        return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'index' AND "
                            "tbl_name = 'spells' AND sql IS NOT NULL").fetchone() is not None
    except sqlite3.Error:
        return False
