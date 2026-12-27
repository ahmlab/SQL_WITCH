"""The Grimoire's advice: what suits the witch right now, said plainly, with the exact query.

How it works: facts() reads the battle the way the Grimoire can (the tables, the witch's HP and
MP, the page she can read, the guardian's book and its last query, the world's integrity, the
guardian's mechanics), and data/advice.json lists rules in order of urgency: the world is
broken, an Aegis stands, a big spell was announced, HP is low, MP is short, the foe has not been
looked at yet, a guardian's mechanic (minions, wrong decrees, clutter, a lying clock, a
fortress), then the best attack. The first rule whose condition holds is the advice: a reason
("Sir Wherewell is weak to Storm..."), how the query works (WHERE keeps..., LIMIT stops...), and
the query itself, ready to be written into the editor. The player still reads it and casts it:
the Grimoire never casts for her.

The attack query is built, not guessed: for each element ranked by the type chart it tries a
plain query (WHERE element, kind, ORDER BY power, LIMIT the page) and keeps the one whose rows,
paid in order, fit her MP and her page and do the most damage; it runs that SELECT on the battle
database (a read changes nothing) to be sure it casts exactly the spells it names. Every query it
offers passes guard.inspect first.

Must not: never import pygame; never touch the battle's rng; never cast; never read the
guardian's brain (only its book, as the player can); never hold player-visible text (i18n keys).

STATUS: facts, data-driven rules, a verified attack query (single element, several, or all
that are not resisted), writes sized to the page and the MP, guard-checked queries.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache

from magic import guard
from magic.db import DATA_DIR
from magic.rules import ROLL_LOW, SUPER_EFFECTIVE
from story.script import evaluate

ADVICE_FILE = DATA_DIR / "advice.json"
ATTACK_KINDS = ("attack", "area")


@lru_cache(maxsize=1)
def rules() -> list[dict]:
    with open(ADVICE_FILE, encoding="utf-8") as f:
        return json.load(f)["rules"]


@dataclass
class Advice:
    rule: str                        # which rule of data/advice.json
    say: str                         # i18n key of the reason
    why: str | None                  # i18n key of how the query works
    args: dict = field(default_factory=dict)   # placeholders for both keys
    sql: str | None = None           # the query to cast
    key: str | None = None           # or a key binding to press (rewind, automaton)


def sql_text(value) -> str:
    """A value as an SQL literal: text quoted (apostrophes doubled), numbers as they are."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


_PLACE = re.compile(r"\{(\w+)(!raw)?\}")


def fill(template: str, facts: dict) -> str:
    """{fact} becomes an SQL literal; {fact!raw} goes in as it is (identifiers, whole queries)."""
    return _PLACE.sub(lambda m: str(facts[m.group(1)]) if m.group(2)
                      else sql_text(facts[m.group(1)]), template)


# ------------------------------------------------------------------ reading the battle

def _rows(conn, sql: str, args=()) -> list[tuple]:
    try:
        return conn.execute(sql, args).fetchall()
    except Exception:                 # the player may have dropped or reshaped a table
        return []


def _chart(conn) -> dict:
    return {(a, d): m for a, d, m in _rows(conn, "SELECT attack, defend, multiplier FROM type_chart")}


def _first_item(conn, kind: str) -> str | None:
    found = _rows(conn, "SELECT name FROM items WHERE kind = ? AND qty > 0 ORDER BY amount DESC",
                  (kind,))
    return found[0][0] if found else None


def _telegraphed(battle) -> bool:
    from ai.pressure import PRESSURE
    spec = PRESSURE.get(battle.guardian.key, {})
    book = battle.state.foe_book
    return bool(book) and spec.get("kind") == "big_turn" and \
        book[-1] == spec.get("telegraph_sql", "").format(foe_id=battle.state.foe_id)


def facts(battle) -> dict:
    """What the Grimoire knows now, as plain names for the rules' conditions and templates."""
    state, conn = battle.state, battle.conn
    ada, foe = state.ada, state.foe
    rules_ = getattr(battle, "fight_rules", {}) or {}
    spells = _rows(conn, "SELECT name, element, power, mp_cost, kind FROM spells")
    affordable = [s for s in spells if isinstance(s[3], int) and s[3] <= ada.mp]
    attacks = [s for s in spells if s[4] in ATTACK_KINDS and isinstance(s[3], int)]
    from magic.cast import SCRY_PER_TURN
    f = {
        "turn": state.turn, "hp": ada.hp_ratio, "hp_pct": round(ada.hp_ratio * 100),
        "hp_points": ada.hp,
        # The hardest hit the foe landed in its last three turns, as the player saw it, divided
        # by the lowest damage roll: if that hit was a low roll, the next one can be this big.
        "danger": round(max(getattr(battle, "foe_hits", [])[-3:], default=0) / ROLL_LOW),
        "mp": ada.mp, "max_mp": ada.max_mp, "rows": battle.page_rows(), "ward": ada.ward,
        "foe": foe.name, "foe_hp": foe.hp, "foe_element": foe.element or "Void",
        "aegis": bool(foe.aegis),
        # A sorting foe's shield is lifted by a page in its order, and the advice is sorted.
        "shield": 1.0 if _whim(battle) else state.shield,
        "integrity": state.integrity, "integrity_name": state.integrity,
        "seen_enemies": "enemies" in getattr(battle, "looked", set()),
        "looks_left": max(0, SCRY_PER_TURN - state.scries_used),
        "telegraphed": _telegraphed(battle),
        "cleanse_item": _first_item(conn, "cleanse"), "ward_item": _first_item(conn, "ward"),
        "heal_item": _first_item(conn, "hp"), "ether_item": _first_item(conn, "mp"),
        "heal_spell": next((s[0] for s in sorted(affordable, key=lambda s: -s[2])
                            if s[4] == "heal"), None),
        "best_heal": max((s[2] for s in affordable if s[4] == "heal"), default=0),
        "ward_spell": next((s[0] for s in sorted(affordable, key=lambda s: -s[2])
                            if s[4] == "ward"), None),
        "cheapest_attack": min((s[3] for s in attacks), default=0),
        "minions": state.summons.get("minions", 0), "allies": len(state.allies),
        "allies_fight": bool(rules_.get("allies_fight")),
        "wrong": state.summons.get("wrong", 0), "clutter": state.summons.get("clutter", 0),
        "fortress": state.summons.get("rows", 0), "locked": bool(state.summons.get("locked")),
        "fortress_view": rules_.get("fortress_view", "fortress"),
        # A UNIQUE rule only helps against a foe that rebuilds from a quarry (the Architect,
        # the Loose Stone); a wall that never rebuilds needs only a better view.
        "rebuilds": bool(_rows(conn, "SELECT 1 FROM sqlite_master WHERE name = 'quarry'")),
        "scribe": "decree_buff" in rules_, "hoarder": "clutter_shield" in rules_,
        "chronomancer": bool(rules_.get("time_lock")),
        "architect": "fortress_shield" in rules_,
        "trial": bool(getattr(battle, "trial", False)),
        "truth_table": getattr(battle, "truth_table", None),
    }
    junk = _rows(conn, "SELECT COUNT(*) FROM clutter WHERE keepsake = 0")
    f["junk"] = junk[0][0] if junk else 0
    # A heal is worth the turn only if the next hit would no longer knock her down.
    f["heal_saves"] = min(ada.max_hp, ada.hp + f["best_heal"]) > f["danger"]
    f["fortress_open"] = f["locked"] or not f["rebuilds"]
    # A write pays for every row it changes but only the page's rows take effect: never ask
    # for more rows than the page holds or the MP pays for (data/writes.json: 2 MP a row).
    f["clear_rows"] = max(0, min(f["rows"], f["junk"], ada.mp // 2))
    f["fix_rows"] = max(0, min(f["rows"], f["wrong"], ada.mp // 2))
    f.update(_banners(battle, f))
    left = _rows(conn, "SELECT COUNT(*) FROM villagers WHERE name NOT IN (SELECT name FROM allies)")
    f["villagers_left"] = left[0][0] if left else 0
    f["summon_rows"] = max(1, min(2, f["villagers_left"], f["rows"]))
    f.update(attack(battle, spells))
    # The least the attack can do (the lowest roll, through the minions' shield and the foe's
    # ward): when that is enough, finishing the fight beats any heal.
    shield = 1.0 if f.get("attack_sql") and _whim(battle) else state.shield   # sorted its way
    f["sure"] = max(0, round(f.get("damage", 0) * ROLL_LOW * shield) - foe.ward) \
        if f.get("attack_sql") else 0
    f["finishes"] = bool(f["sure"]) and f["sure"] >= foe.hp and not foe.aegis
    return f


# ------------------------------------------------------------------ the attack

def _cast_by(conn, sql: str) -> list[tuple]:
    """The spell rows a SELECT returns, in order: (name, element, power, mp_cost)."""
    out = []
    for row in _rows(conn, sql):
        found = _rows(conn, "SELECT name, element, power, mp_cost FROM spells WHERE name = ?",
                      (row[0],)) if row and isinstance(row[0], str) else []
        out.append(found[0] if found else None)
    return out


def _element_sets(elements: list[str], mult: dict, relevance: bool) -> list[tuple[str, list]]:
    """The element filters worth trying: each element alone, all the super-effective ones,
    every element that is not resisted (no filter at all, if none is), and the type chart
    joined in, so that the order counts super-effective power twice."""
    usable = [e for e in elements if mult[e] > 0 and (not relevance or mult[e] >= SUPER_EFFECTIVE)]
    sets = [("one", [e]) for e in usable]
    strong = [e for e in usable if mult[e] >= SUPER_EFFECTIVE]
    if len(strong) > 1:
        sets.append(("in", strong))
    if not relevance:
        resisted = [e for e in elements if mult[e] < 1.0]
        sets.append(("not_in", resisted) if resisted else ("all", []))
    sets.append(("join", [SUPER_EFFECTIVE if relevance else 1.0]))
    return sets


def _attack_sql(kind: str, elements: list, cap: int, order: str, limit: int,
                defend: str = "", extra: str = "") -> str:
    # extra: one more condition (the Nested Lich's rule, a subquery), checked by the query itself.
    if kind == "join":
        order = "s.power * c.multiplier DESC" if order == "power DESC" else "s.mp_cost"
        return (f"SELECT s.name FROM spells s JOIN type_chart c ON c.attack = s.element AND "
                f"c.defend = {sql_text(defend)} WHERE s.kind = 'attack' AND s.mp_cost <= {cap} "
                f"AND c.multiplier >= {elements[0]:g}{' AND s.' + extra if extra else ''} "
                f"ORDER BY {order} LIMIT {limit}")
    if kind == "one":
        where = f"element = {sql_text(elements[0])} AND "
    elif kind == "in":
        where = f"element IN ({', '.join(sql_text(e) for e in elements)}) AND "
    elif kind == "not_in":
        where = (f"element <> {sql_text(elements[0])} AND " if len(elements) == 1 else
                 f"element NOT IN ({', '.join(sql_text(e) for e in elements)}) AND ")
    else:
        where = ""
    return (f"SELECT name FROM spells WHERE {where}kind = 'attack' AND mp_cost <= {cap}"
            f"{' AND ' + extra if extra else ''} ORDER BY {order} LIMIT {limit}")


JOIN_WORTH = 1.1      # the JOIN is offered only when it hits this much harder than a plain query


def _fresh(battle, rows) -> float:
    """The share of damage a page of these spells keeps against a guardian that has read it
    already (data/variety.json): the advice then prefers another page that hits as hard."""
    read = getattr(battle, "read_page", None)
    if read is None or not read(r[0] for r in rows):
        return 1.0
    from magic.battle import VARIETY
    return float(VARIETY["share"])


def vary(battle, sql: str) -> str:
    """A page the guardian has read already (data/variety.json) is changed before it is
    offered: one spell fewer, or the strongest one left out; the change that hits hardest."""
    from magic.explain import forecast
    read = getattr(battle, "read_before", None)
    if read is None or not read(sql):
        return sql
    options = []
    m = re.search(r"LIMIT (\d+)\s*$", sql)
    if m and int(m.group(1)) > 1:
        options.append(sql[:m.start()] + f"LIMIT {int(m.group(1)) - 1}")
    column = "s.name" if sql.startswith("SELECT s.name") else "name"
    for spell in sorted(battle.page_spells(sql)):
        extra = f"{column} <> {sql_text(spell)} "
        cut = re.search(r"(GROUP BY|ORDER BY|LIMIT) ", sql)
        head, tail = (sql[:cut.start()], sql[cut.start():]) if cut else (sql + " ", "")
        options.append((head + ("AND " if " WHERE " in head else "WHERE ") + extra + tail).strip())
    best, damage = sql, 0
    for option in options:
        try:
            guard.inspect(option)
        except guard.Miscast:
            continue
        seen = forecast(battle, option)
        if seen and not seen["spill"] and seen["damage"] > damage and not read(option):
            best, damage = option, seen["damage"]
    return best


def vocabulary(battle) -> set[str] | None:
    """The techniques the advice may use, or None for any. In a lesson duel (data/duels.json,
    not the tactical rematch) the Grimoire speaks only what the witch has seen: the runes she
    came in with and the guardian's own lesson (audit: F5 in the Slime fight offered aliases,
    two tables, JOIN and ORDER BY)."""
    from ai.roster import DUELS
    key = getattr(getattr(battle, "guardian", None), "key", None)
    if key not in DUELS or battle.state.rules.get("tactical"):
        return None
    return set(getattr(battle, "vocabulary", set()))


def _plain_attack(battle, spells: list, words: set[str]) -> dict:
    """The attack in the words she knows: SELECT name FROM spells, then WHERE element = ...
    and LIMIT n if she knows them, the most damage whose rows fit her MP and her page (in
    the Slime's duel, a page filled exactly comes first: it drops the shield)."""
    state, conn = battle.state, battle.conn
    chart = _chart(conn)
    defend = state.foe.element or "Void"
    page, mp = battle.page_rows(), state.ada.mp
    mult = lambda e: chart.get((e, defend), 1.0)
    elements = sorted({s[1] for s in spells if s[4] == "attack"}, key=lambda e: (-mult(e), e))
    if state.foe.relevance:
        elements = [e for e in elements if mult(e) >= SUPER_EFFECTIVE] or elements
    wheres = [f"WHERE element = {sql_text(e)} AND kind = 'attack' " for e in elements] \
        if "WHERE" in words else [""]
    limits = range(page, 0, -1) if "LIMIT" in words else [None]
    fit = "fit_shield" in (getattr(battle, "fight_rules", {}) or {})
    best = None
    for where in wheres:
        for limit in limits:
            sql = f"SELECT name FROM spells {where}" + (f"LIMIT {limit}" if limit else "")
            sql = sql.strip()
            rows = _cast_by(conn, sql)
            if not rows or None in rows or len(rows) > page or sum(r[3] for r in rows) > mp:
                continue
            if limit and len(rows) < limit:    # LIMIT says exactly what comes back
                sql = f"SELECT name FROM spells {where}LIMIT {len(rows)}"
            damage = sum(r[2] * mult(r[1]) for r in rows)
            score = (fit and len(rows) == page, damage)
            if best is None or score > best[0]:
                best = (score, sql, rows, damage)
            break                              # the largest LIMIT that fits, for this filter
    if best is None:
        return {"attack_sql": None, "super_effective": False}
    _, sql, rows, damage = best
    strong = [e for e in elements if mult(e) >= SUPER_EFFECTIVE]
    used = sorted({r[1] for r in rows})
    say = ("advice.attack_weak" if len(used) == 1 else "advice.attack_weak_many") \
        if strong and all(e in strong for e in used) else "advice.attack"
    parts = (["advice.why.plain_where"] if "WHERE" in sql else []) + \
        (["advice.why.plain_fit" if fit else "advice.why.plain_limit"] if "LIMIT" in sql else [])
    return {"rule": "-", "attack_sql": sql, "attack_say": say,
            "attack_why": "+".join(parts) or "advice.why.plain_all", "whim": "-", "open": "-",
            "element": ", ".join(used), "weak_list": ", ".join(strong) or "-",
            "resisted": ", ".join(e for e in elements if mult(e) < 1.0) or "-",
            "super_effective": bool(strong), "foe_defend": defend,
            "spells": ", ".join(r[0] for r in rows), "count": len(rows), "cap": mp,
            "cost": sum(r[3] for r in rows), "damage": round(damage)}


def attack(battle, spells=None) -> dict:
    """The best plain attack query for her MP and her page, verified against the tables."""
    state, conn = battle.state, battle.conn
    ada, foe = state.ada, state.foe
    chart = _chart(conn)
    page, mp = battle.page_rows(), ada.mp
    spells = spells if spells is not None else \
        _rows(conn, "SELECT name, element, power, mp_cost, kind FROM spells")
    words = vocabulary(battle)
    if words is not None:
        return _plain_attack(battle, spells, words)
    defend = foe.element or "Void"
    open_ = _open_elements(battle)
    if open_:
        # The Twin Archivists: only the element both ledgers agree on passes their ward.
        spells = [s for s in spells if s[1] in open_] or spells
    rule = _lich_rule(battle)
    if rule:
        # The Nested Lich: only the spells its rule lets through reach it at full power.
        spells = [s for s in spells if s[0] in battle.state.open_spells] or spells
    elements = sorted({s[1] for s in spells if s[4] == "attack"},
                      key=lambda e: (-chart.get((e, defend), 1.0), e))
    mult = {e: chart.get((e, defend), 1.0) for e in elements}
    # The price cap: her MP (anything she can pay), or a lower one so that several spells fit
    # together (three spells of at most 13 MP fit 40 MP where the strongest three do not).
    costs = sorted({s[3] for s in spells if s[4] == "attack" and isinstance(s[3], int)
                    and s[3] <= mp}, reverse=True)
    caps = [mp] + [c for c in costs if c < mp]
    best: dict[bool, tuple] = {}
    sets = _element_sets(elements, mult, foe.relevance)
    if open_:                          # every query must name the open element(s) itself
        sets = [(k, c) for k, c in sets if k in ("one", "in")] or \
            [("in" if len(elements) > 1 else "one", elements)]
    for kind, chosen in sets:
        joined = kind == "join"
        for order in ("power DESC", "mp_cost"):
            for cap in caps:
                for limit in range(page, 0, -1):
                    sql = _attack_sql(kind, chosen, cap, order, limit, defend, rule)
                    rows = _cast_by(conn, sql)
                    if not rows or None in rows:
                        continue
                    if sum(r[3] for r in rows) > mp or len(rows) > page:
                        continue               # it would run dry or spill: try fewer rows
                    if len(rows) < limit:      # LIMIT says exactly what comes back
                        sql = _attack_sql(kind, chosen, cap, order, len(rows), defend, rule)
                    damage = sum(r[2] * mult.get(r[1], 1.0) for r in rows) * _fresh(battle, rows)
                    if joined not in best or damage > best[joined][0] + 1e-9:
                        best[joined] = (damage, sql, kind, chosen, order, rows, cap)
                    break                      # the largest LIMIT that fits, for this cap
    if not best:
        return {"attack_sql": None, "super_effective": False}
    plain = best.get(False)
    chosen_best = best[True] if True in best and (
        plain is None or best[True][0] > plain[0] * JOIN_WORTH) else plain
    damage, sql, kind, chosen, order, rows, cap = chosen_best
    strong = [e for e in elements if mult[e] >= SUPER_EFFECTIVE]
    used = sorted({r[1] for r in rows})
    if not strong or not any(e in strong for e in used):
        say = "advice.attack"
    elif all(e in strong for e in used):
        say = "advice.attack_weak" if len(used) == 1 else "advice.attack_weak_many"
    else:
        say = "advice.attack_mixed"
    why = f"advice.why.filter_{kind}+advice.why.order_" + (
        "join" if kind == "join" and order == "power DESC" else
        "power" if order == "power DESC" else "cost")
    whim = _whim(battle)
    if whim:
        # The Sorting Sage reads a page only in its own order: the same spells, sorted its way.
        sql = (f"SELECT name FROM spells WHERE name IN ({', '.join(sql_text(r[0]) for r in rows)}) "
               f"ORDER BY {whim}")
        why = "advice.why.whim+" + why
    if open_ and all(r[1] in open_ for r in rows):
        # The same spells, chosen by joining her book to both ledgers: it follows a renumbering.
        sql = (f"SELECT s.name FROM spells s JOIN una_ledger u ON u.element = s.element "
               f"JOIN ivo_ledger i ON i.code = u.code WHERE s.kind = 'attack' "
               f"AND s.mp_cost <= {cap} ORDER BY s.power DESC LIMIT {len(rows)}")
        if [r[0] for r in _cast_by(conn, sql)] != [r[0] for r in rows]:
            sql = (f"SELECT s.name FROM spells s JOIN una_ledger u ON u.element = s.element "
                   f"JOIN ivo_ledger i ON i.code = u.code WHERE s.name IN "
                   f"({', '.join(sql_text(r[0]) for r in rows)})")
        why = "advice.why.twins+" + why
    if rule:
        why = "advice.why.lich+" + why
    return {"rule": rule or "-", "attack_sql": sql, "attack_say": say, "attack_why": why, "whim": whim or "-", "open": ", ".join(open_) or "-",
            "element": ", ".join(used), "weak_list": ", ".join(strong) or "-",
            "resisted": ", ".join(e for e in elements if mult[e] < 1.0) or "-",
            "super_effective": bool(strong), "foe_defend": defend,
            "spells": ", ".join(r[0] for r in rows), "count": len(rows), "cap": cap,
            "cost": sum(r[3] for r in rows), "damage": round(damage)}


def _banners(battle, f: dict) -> dict:
    """Count Aggregor's banners: how many deserters bring down the cheapest ones. Every
    company standing exactly at quorum falls after one (edge_rows of them, as many as the page
    and her MP allow while keeping enough to attack); otherwise the smallest banner company
    falls after need_rows."""
    rules_ = getattr(battle, "fight_rules", {}) or {}
    s = battle.state.summons
    out = {"aggregor": "banner_shield" in rules_, "banners": s.get("banners", 0),
           "quorum": rules_.get("quorum", 3), "edge_rows": 0, "need_rows": 0, "company": None,
           "fall": 0, "soldiers": None,
           "deserted": s.get("deserted", 0)}
    if not out["aggregor"]:
        return out
    budget = max(0, min(f["rows"], (f["mp"] - max(1, f["cheapest_attack"])) // 2))
    out["edge_rows"] = min(budget, s.get("edge", 0))
    standing = sorted((n, c) for c, n in s.get("companies", {}).items() if n >= out["quorum"])
    if standing:
        n, company = standing[0]
        need = n - out["quorum"] + 1
        if need <= budget:
            out["need_rows"], out["company"] = need, company
    names = []                                 # the cheapest banners she can bring down at once
    for n, company in standing:
        need = n - out["quorum"] + 1
        if len(names) + need > budget:
            break
        names += [r[0] for r in _rows(battle.conn, "SELECT name FROM muster WHERE company = "
                                      f"{sql_text(company)} ORDER BY name LIMIT {need}")]
        out["fall"] += 1
    out["soldiers"] = ", ".join(sql_text(n) for n in names) or None
    return out


def _lich_rule(battle) -> str:
    """The Nested Lich's rule as a condition on her spells, a subquery inside a WHERE
    (power < (SELECT AVG(power) FROM spells WHERE element = 'Fire')), or "" without one."""
    if battle.state.open_spells is None or not hasattr(battle, "lich_rule"):
        return ""
    rule = battle.lich_rule()
    if not rule:
        return ""
    measure, compare, element = rule
    op = "<" if compare == "below" else ">"
    return f"{measure} {op} (SELECT AVG({measure}) FROM spells WHERE element = {sql_text(element)})"


def _open_elements(battle) -> list[str]:
    """The elements the twins' ledgers agree on (una_ledger JOIN ivo_ledger), or [] when the
    foe keeps no ledgers."""
    if "twin_ward" not in (getattr(battle, "fight_rules", {}) or {}):
        return []
    return list(battle.state.open_elements or ())


def _whim(battle) -> str | None:
    """The order a sorting foe wants its page in (its whim), or None when order does not
    matter (another foe, or a catalogue already answers every whim)."""
    rules_ = getattr(battle, "fight_rules", {}) or {}
    state = battle.state
    if "disorder_shield" not in rules_ or state.summons.get("catalogued"):
        return None
    whim = state.summons.get("whim") or rules_.get("whim", "any")
    return "power DESC" if whim == "any" else whim


# ------------------------------------------------------------------ the advice

def advise(battle) -> Advice | None:
    """The first rule of data/advice.json that holds, with its query filled in and checked."""
    if battle.whose_turn != "ada":
        return None
    f = facts(battle)
    words = vocabulary(battle)
    names = {k: (v if v is not None else False) for k, v in f.items()}
    for rule in rules():
        try:
            if not evaluate(rule["when"], names):
                continue
            sql = fill(rule["sql"], f) if "sql" in rule else None
        except (KeyError, TypeError, ValueError):
            continue                           # a fact it needs is missing here: next rule
        if sql is not None:
            try:
                used = guard.inspect(sql)
            except guard.Miscast:
                continue                       # never offer a query the guard refuses
            if words is not None and not set(used) <= words:
                continue                       # words she has not seen yet: not in this duel
            sql = vary(battle, sql)
        args = {k: v for k, v in f.items() if isinstance(v, (str, int, float)) and
                not isinstance(v, bool)}
        # The attack names its own reason and explanation ({attack_say}, {attack_why}).
        say, why = (fill(k.replace("}", "!raw}"), f) if k and "{" in k else k
                    for k in (rule["say"], rule.get("why")))
        return Advice(rule["id"], say, why, args, sql, rule.get("key"))
    return None
