"""NULL's lines, built from the player's real run (prompt 09 §3, docs/story/05_automaton_and_null.md).

How it works: lines() reads the save's log (GameState.log: one record per cast) and returns
NULL's taunts as (i18n key, arguments) pairs, every number taken from the log: how often a
technique was written, the favourite query, the overflows, the miscasts, the tables never opened.
A test checks every number against a fixture log. Playtime and Fatigue are never used (the team
asked which statistics are off-limits; those two are, until they say otherwise).

Must not: never import pygame; never invent a number.

STATUS: technique count, favourite query, overflows, miscasts, unopened tables.
"""

from __future__ import annotations

from collections import Counter

KNOWN_TABLES = ("spells", "items", "enemies", "foe_spells", "type_chart", "witch", "query_log")


def lines(log: list[dict]) -> list[tuple[str, dict]]:
    casts = [r for r in log if not r.get("miscast")]
    out: list[tuple[str, dict]] = []
    techniques = Counter(t for r in casts for t in r.get("techniques", []))
    if techniques:
        tech, n = max(sorted(techniques.items()), key=lambda kv: kv[1])
        out.append(("null.line.technique", {"technique": tech, "count": n}))
    queries = Counter(r["sql"] for r in casts if r.get("sql"))
    if queries:
        sql, n = max(sorted(queries.items()), key=lambda kv: kv[1])
        if n > 1:
            out.append(("null.line.favourite", {"sql": sql, "count": n}))
    overflows = sum(1 for r in casts if r.get("overflow", 0) > 0)
    if overflows:
        out.append(("null.line.overflows", {"count": overflows}))
    miscasts = sum(1 for r in log if r.get("miscast"))
    if miscasts:
        out.append(("null.line.miscasts", {"count": miscasts}))
    opened = {t for r in casts for t in r.get("tables", [])}
    never = [t for t in KNOWN_TABLES if t not in opened]
    if never and casts:                      # with no run yet there is nothing to reproach
        out.append(("null.line.never_opened", {"table": never[0]}))
    out.append(("null.line.machine", {"count": len(casts)}))
    return out
