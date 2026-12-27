"""The result card: what a cast did, said in four plain answers (audit, Dec 2026).

How it works: card(report, state) reads a CastReport and answers, in order, the questions a
beginner asks after a cast that "worked" but did not hurt: how many rows the query found and how
many the page holds; what the Grimoire cast and for how much; what the foe blocked or resisted,
and why (a Ward of Relevance, an element it resists, a shield); and the one thing to look at
next (the weakness column, the page, the MP). It returns (i18n key, params) pairs; the battle
scene draws them as a card that stays until the player edits the query again.

forecast(battle, sql) is the bar before a cast: the rows it would bring, the MP they cost, and
the damage the type chart promises, without casting anything (a read of the battle database).

Must not: never import pygame; never touch the battle's rng; never change the database; never
hold player-visible text (only i18n keys).

STATUS: rows/page, cast and damage, blocked, resisted, shielded, overflow, no mana, next look;
a forecast for read queries.
"""

from __future__ import annotations

from magic.rules import SUPER_EFFECTIVE

MAX_LINES = 3


def card(report, state) -> list[tuple[str, dict]]:
    """Up to three lines that explain the cast, most useful first."""
    if report.kind == "miscast" or report.scry and not report.casts:
        return []
    foe = state.foe
    lines: list[tuple[str, dict]] = []
    hits = [c for c in report.casts if c.target == foe.name and c.kind in ("attack", "area")]
    blocked = [c for c in hits if c.deflected or (c.damage == 0 and c.effective >= 1.0)]
    resisted = [c for c in hits if 0 < c.effective < 1.0]
    landed = [c for c in hits if c.damage > 0]
    lines.append(("result.card.found", {"rows": len(report.rows), "page": report.page_rows}))
    if landed:
        best = max(landed, key=lambda c: c.damage)
        lines.append(("result.card.landed", {"count": len(landed), "damage": sum(c.damage for c in landed),
                                             "spell": best.spell, "most": best.damage}))
    if blocked:
        c = blocked[0]
        key = "result.card.relevance" if foe.relevance else "result.card.blocked"
        lines.append((key, {"foe": foe.name, "spell": c.spell, "element": c.element or "-"}))
    elif resisted:
        c = resisted[0]
        lines.append(("result.card.resisted", {"foe": foe.name, "spell": c.spell,
                                               "element": c.element or "-"}))
    if report.lesson is not None and report.lesson < 1.0 and hits:
        lines.append(("result.card.shielded", {"rows": len(report.rows), "page": report.page_rows}))
    if report.overflow:
        lines.append(("result.card.overflow", {"count": report.overflow, "page": report.page_rows}))
    dry = [f for f in report.fizzles if f.reason == "no_mana"]
    if dry:
        lines.append(("result.card.no_mana", {"count": len(dry)}))
    if (blocked or resisted) and not any(c.effective >= SUPER_EFFECTIVE for c in hits):
        lines.append(("result.card.look_weakness", {}))
    return lines[:MAX_LINES] if len(lines) <= MAX_LINES else [lines[0]] + lines[-(MAX_LINES - 1):]


def forecast(battle, sql: str) -> dict | None:
    """What a read query would do if cast now, or None when it is not a plain read: rows, the
    MP they cost in order, how many fit the page and the purse, and the damage expected."""
    from magic import guard
    try:
        if guard.inspect(sql).kind != "read":
            return None
        with guard.sandbox(battle.conn):
            rows = battle.conn.execute(sql).fetchall()
    except Exception:
        return None
    state = battle.state
    page, mp = battle.page_rows(), state.ada.mp
    defend = state.foe.element or "Void"
    chart = {(a, d): m for a, d, m in
             battle.conn.execute("SELECT attack, defend, multiplier FROM type_chart")}
    cost = damage = fits = 0
    for row in rows[:page]:
        found = battle.conn.execute("SELECT element, power, mp_cost, kind FROM spells "
                                    "WHERE name = ?", (row[0],)).fetchone() \
            if row and isinstance(row[0], str) else None
        if found is None:
            continue
        element, power, price, kind = found
        if cost + price > mp:
            break
        cost += price
        fits += 1
        if kind in ("attack", "area"):
            damage += power * chart.get((element, defend), 1.0)
    return {"rows": len(rows), "page": page, "fits": fits, "mp": cost, "damage": round(damage),
            "spill": max(0, len(rows) - page)}
