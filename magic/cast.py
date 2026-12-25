"""The page split and the Casting Contract: turns a query result into spells (design doc 3.2-3.4).

Player and foe queries take exactly the same path:
guard.inspect() -> guard.run_query() -> split_page() -> casting contract -> resolve -> query_log.
Power, cost and element always come from the tables, never from the query, so the only way
to hurt someone is to make a real query return a real spell name.

Since sandbox v2 the player may change those tables (plan §4.1). The contract reads them
defensively: a missing table means an empty spellbook, a row whose numbers make no sense is
ignored, costs and powers are never negative (no MP from a spell that costs -100). A query that
changes the world (write, schema, transaction) and casts nothing is an action, not a free look:
it ends the turn.

STATUS: page split, casting contract, Rule of the Page, scrying, writes, rage, query_log.
"""

from __future__ import annotations

import random
import sqlite3
from dataclasses import dataclass, field

from i18n import t
from magic import guard, rules, writes
from magic.rules import BattleState, Combatant

# Tuning constants from design doc 3.3. Change them here, never inline.
PAGE_ROWS = 4            # how many rows the right page can show
PAGE_WIDTH = 36          # how many characters fit across the right page
SCRY_PER_TURN = 3        # free looks before Ada must commit
COLUMN_GAP = 1           # characters between two columns when the table is printed


# ------------------------------------------------------------------ the page

@dataclass
class Page:
    """How a result fits on the Grimoire's right page."""
    visible_rows: list[tuple]
    hidden_rows: list[tuple]
    visible_columns: list[int]     # indexes of the columns that fit entirely
    widths: list[int]              # printed width of every column, in characters


def cell_text(value) -> str:
    """How a cell is printed. The renderer and the width rule must agree on this."""
    return "NULL" if value is None else str(value)


def column_widths(columns: list[str], rows: list[tuple]) -> list[int]:
    # Every row counts, not only the visible ones: the table is printed whole, then clipped.
    widths = [len(name) for name in columns]
    for row in rows:
        for i, value in enumerate(row):
            widths[i] = max(widths[i], len(cell_text(value)))
    return widths


def split_page(columns: list[str], rows: list[tuple], page_rows: int = PAGE_ROWS) -> Page:
    """Cut a result at page_rows rows (PAGE_ROWS for a rested caster) and PAGE_WIDTH
    characters. Fatigue shrinks the page and Focus widens it (magic/fatigue.py)."""
    widths = column_widths(columns, rows)
    visible_columns, x = [], 0
    for i, width in enumerate(widths):
        if x + width > PAGE_WIDTH:
            break                  # this column is clipped, and so is everything to its right
        visible_columns.append(i)
        x += width + COLUMN_GAP
    return Page(visible_rows=list(rows[:page_rows]), hidden_rows=list(rows[page_rows:]),
                visible_columns=visible_columns, widths=widths)


# ------------------------------------------------------------------ the catalogues

@dataclass(frozen=True)
class Spell:
    name: str
    element: str
    power: int
    mp_cost: int
    kind: str              # attack | area | heal | ward | relevance | dispel


@dataclass(frozen=True)
class Item:
    name: str
    kind: str              # hp | mp | ward | cleanse | scry | snapshot (data/items.csv)
    amount: int
    qty: int


def _number(value) -> int | None:
    """A table cell as a whole, non-negative number, or None if it is not a number at all."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(0, int(value))


def spellbook(conn, state: BattleState, caster: str) -> dict[str, Spell]:
    """The spells this caster knows, read from the canonical table (contract clause 4).
    A dropped or broken table is an empty book; a row without real numbers is not a spell."""
    try:
        if caster == "ada":
            rows = conn.execute("SELECT name, element, power, mp_cost, kind FROM spells").fetchall()
        else:
            rows = conn.execute("SELECT name, element, power, mp_cost, kind FROM foe_spells "
                                "WHERE foe_id = ?", (state.foe_id,)).fetchall()
    except sqlite3.Error:
        return {}
    book = {}
    for name, element, power, cost, kind in rows:
        power, cost = _number(power), _number(cost)
        if isinstance(name, str) and power is not None and cost is not None:
            book[name] = Spell(name, element, power, cost, kind)
    return book


def satchel(conn, caster: str) -> dict[str, Item]:
    """Items belong to Ada; foes have none in this build."""
    if caster != "ada":
        return {}
    try:
        rows = conn.execute("SELECT name, kind, amount, qty FROM items").fetchall()
    except sqlite3.Error:
        return {}
    out = {}
    for name, kind, amount, qty in rows:
        amount, qty = _number(amount), _number(qty)
        if isinstance(name, str) and amount is not None and qty is not None:
            out[name] = Item(name, kind, amount, qty)
    return out


# ------------------------------------------------------------------ the report

@dataclass
class Cast:
    """One row that took effect."""
    row: int
    spell: str             # spell or item name
    target: str            # combatant name
    kind: str              # attack | area | heal | ward | relevance | dispel | item
    damage: int = 0
    crit: bool = False
    effective: float = 1.0 # type-chart multiplier: 2.0 is super effective
    amount: int = 0        # HP healed, ward gained or MP restored, ward dispelled
    element: str | None = None
    deflected: bool = False


@dataclass
class Fizzle:
    """One castable row that did nothing."""
    row: int
    name: str
    reason: str            # overflow | no_mana | duplicate | empty
    mp_paid: int


@dataclass
class CastReport:
    sql: str
    caster: str                        # "ada" or "foe"
    columns: list[str]
    rows: list[tuple]
    visible: int                       # rows printed on the page
    visible_columns: list[int]
    runes: set[str]                    # technique signature from the rune gate
    casts: list[Cast] = field(default_factory=list)
    fizzles: list[Fizzle] = field(default_factory=list)
    overflow: int = 0                  # castable rows nobody could read
    mp_before: int = 0
    mp_spent: int = 0
    scry: bool = False
    ends_turn: bool = True
    lesson: float | None = None        # the lesson duel's shield share on this cast (1.0: full)
    events: list[tuple] = field(default_factory=list)
    kind: str = "read"                 # read | write | schema | transaction (guard.inspect)
    statements: tuple = ()             # the guard's reading of each statement
    outcome: object = None             # guard.Outcome: rolled back, committed, rows changed
    # Filled in by the battle once the world has been assessed (magic/world.py):
    reactions: list = field(default_factory=list)
    tricks: list = field(default_factory=list)
    codex: list = field(default_factory=list)        # techniques whose page just unlocked
    integrity: str = "intact"
    page_rows: int = PAGE_ROWS         # the page this cast was read on (Fatigue, Focus)
    insight: list = field(default_factory=list)      # tables looked at for the first time
    writes: object = None              # magic.writes.WriteResult: what a write changed

    @property
    def mp_after(self) -> int:
        return self.mp_before - self.mp_spent

    def status_line(self) -> str:
        """The line under the Grimoire page: '11 rows | 4 cast | 7 lost | MP 30 -> 0'."""
        return t("grimoire.status", rows=len(self.rows), cast=len(self.casts), lost=self.overflow,
                 before=self.mp_before, after=self.mp_after)


def effect_word(multiplier: float) -> str:
    """The words after a hit's damage ("super effective!"), or nothing for a normal hit."""
    if multiplier > 1:
        return t("battle.effect.super")
    if multiplier < 1:
        return t("battle.effect.weak")
    return ""


# ------------------------------------------------------------------ the contract

@dataclass
class _Row:
    """What the contract found in one result row, before MP is paid."""
    index: int
    name: str
    column: int
    spell: Spell | None
    item: Item | None
    target: str | None     # side named in the row ("ada" / "foe"), if any


def _read_row(index: int, row: tuple, book: dict, items: dict,
              names: dict[str, str]) -> _Row | None:
    """Clauses 2 and 3: the first spell or item name casts, a combatant name targets."""
    action, target = None, None
    for column, value in enumerate(row):
        if not isinstance(value, str):
            continue
        if action is None and (value in book or value in items):
            action = (value, column)
        elif target is None and value in names:
            target = names[value]
    if action is None:
        return None                    # clause 5: information only
    name, column = action
    return _Row(index, name, column, book.get(name), items.get(name), target)


SELF_KINDS = ("heal", "ward", "relevance", "aegis")


def _default_target(kind: str, caster: str) -> str:
    # Attacks and dispels go to the other side; heals and wards go to the caster (clause 3).
    return caster if kind in SELF_KINDS else ("foe" if caster == "ada" else "ada")


# Items aimed at the other side by default: a cleansing salt is thrown at a foe's Aegis.
FOE_ITEMS = ("cleanse",)


def _cost(plan: _Row) -> int:
    return plan.spell.mp_cost if plan.spell else 0


def _apply_spell(plan: _Row, me: Combatant, target: Combatant, chart: dict,
                 rng: random.Random, report: CastReport, rage: float = 1.0) -> None:
    spell = plan.spell
    if spell.kind in ("attack", "area"):
        # An enraged foe (the player wrecked her own side of the world) hits harder.
        hit = rules.damage(round(spell.power * rage), spell.element, target, chart, rng)
        already_down = not target.alive
        rules.apply_hit(target, hit)
        report.casts.append(Cast(plan.index, spell.name, target.name, spell.kind,
                                 damage=hit.amount, crit=hit.crit, effective=hit.multiplier,
                                 element=spell.element, deflected=hit.deflected))
        report.events.append(("cast", plan.index, me.name, spell.name, target.name,
                              hit.amount, hit.crit, hit.multiplier))
        if hit.aegis:
            report.events.append(("aegis_holds", plan.index, spell.name, target.name))
        elif hit.deflected:
            report.events.append(("deflect", plan.index, spell.name, target.name))
        if hit.shatters:
            report.events.append(("shatter", target.name))
        if already_down:
            # It fell to an earlier row of the same cast: the spell still lands (and was paid
            # for), but a target faints only once. The scene lets the guardian beg for mercy.
            report.events.append(("overkill", target.name, plan.index))
        elif not target.alive:
            report.events.append(("faint", target.name))
    elif spell.kind == "heal":
        amount = rules.heal(target, spell.power)
        report.casts.append(Cast(plan.index, spell.name, target.name, "heal", amount=amount,
                                 element=spell.element))
        report.events.append(("heal", plan.index, spell.name, target.name, amount))
    elif spell.kind == "ward":
        amount = rules.add_ward(target, spell.power)
        report.casts.append(Cast(plan.index, spell.name, target.name, "ward", amount=amount,
                                 element=spell.element))
        report.events.append(("ward", plan.index, spell.name, target.name, amount))
    elif spell.kind == "relevance":
        target.relevance = True
        report.casts.append(Cast(plan.index, spell.name, target.name, "relevance",
                                 element=spell.element))
        report.events.append(("relevance", plan.index, spell.name, target.name))
    elif spell.kind == "aegis":
        target.aegis = max(target.aegis, spell.power)
        report.casts.append(Cast(plan.index, spell.name, target.name, "aegis",
                                 amount=spell.power, element=spell.element))
        report.events.append(("aegis", plan.index, spell.name, target.name, spell.power))
    elif spell.kind == "dispel":
        removed, target.ward = target.ward, 0
        report.casts.append(Cast(plan.index, spell.name, target.name, "dispel", amount=removed,
                                 element=spell.element))
        report.events.append(("dispel", plan.index, spell.name, target.name, removed))


def _use_item(conn, state: BattleState, plan: _Row, target: Combatant,
              report: CastReport) -> None:
    """An item from the satchel (prompt 08 §3). Kinds, in data/items.csv: hp, mp, ward,
    cleanse (on a foe: strips its Aegis and ward; on the witch: clears exhaustion), scry
    (more free looks next turn), snapshot (the next Rewind costs no turn)."""
    item = plan.item
    match item.kind:
        case "mp":
            amount = rules.restore_mp(target, item.amount)
        case "ward":
            amount = rules.add_ward(target, item.amount)
        case "cleanse":
            amount = target.aegis + target.ward
            target.aegis = target.ward = 0
            target.exhausted = False
        case "scry":
            amount = item.amount
            state.extra_looks += item.amount
        case "snapshot":
            amount = item.amount
            state.free_rewinds += item.amount
        case _:
            amount = rules.heal(target, item.amount)
    conn.execute("UPDATE items SET qty = qty - 1 WHERE name = ?", (item.name,))
    report.casts.append(Cast(plan.index, item.name, target.name, "item", amount=amount))
    report.events.append(("item", plan.index, item.name, target.name, item.kind, amount))


def _fizzle(report: CastReport, plan: _Row, reason: str, paid: int) -> None:
    report.fizzles.append(Fizzle(plan.index, plan.name, reason, paid))
    report.events.append(("fizzle", plan.index, plan.name, reason))


def resolve(conn, state: BattleState, sql: str, caster: str, rng: random.Random,
            chart: dict | None = None, page_rows: int = PAGE_ROWS) -> CastReport:
    """Run one query for 'ada' or 'foe' and apply the Casting Contract.

    page_rows: the rows the caster can read (the player's Fatigue and Focus; foes read 4).
    Raises guard.Miscast for a rejected query; nothing changes in that case.
    """
    me = state.side(caster)
    runes = guard.inspect(sql)
    outcome = guard.Outcome()
    before = writes.capture(conn) if runes.kind in ("write", "transaction") else None
    columns, rows = guard.run_query(conn, sql, outcome=outcome)
    changes = writes.diff(conn, before) if before is not None else []
    page = split_page(columns, rows, page_rows)
    chart = chart if chart is not None else rules.load_type_chart(conn)

    report = CastReport(sql=sql, caster=caster, columns=columns, rows=rows,
                        visible=len(page.visible_rows), visible_columns=page.visible_columns,
                        runes=runes, mp_before=me.mp, kind=runes.kind,
                        statements=runes.statements, outcome=outcome, page_rows=page_rows)
    if caster == "foe":
        state.foe_book.append(sql)

    book, items = spellbook(conn, state, caster), satchel(conn, caster)
    names = {state.ada.name: "ada", state.foe.name: "foe"}
    plans = [p for i, row in enumerate(rows) if (p := _read_row(i, row, book, items, names))]

    if changes:
        # A write has effects by what it changed (prompt 09): the Rule of the Page for writes.
        _write(conn, state, caster, changes, before, report)
    elif not plans and report.kind == "read":
        _scry(state, caster, report)
    elif not plans:
        # It changed the world: an action, not a look. It ends the turn.
        report.events.append(("write", runes.kind))
    else:
        _cast(conn, state, caster, plans, page, chart, rng, report)

    _log(conn, state, me, report)
    sync_state(conn, state)
    return report


def _write(conn, state, caster, changes, before, report) -> None:
    me = state.side(caster)

    def refuse(change):
        if change.effect["effect"] == "hex" and state.weakness_locked:
            return "locked"
        if change.effect["effect"] == "summon":
            existing = {dict(zip(cols, row)).get("name")
                        for t, (cols, rows) in before.items() if t == change.table
                        for row in rows.values()}
            if change.row.get("name") in existing:
                return "duplicate"
        return None

    result = writes.apply(conn, changes, me.mp, report.page_rows, refuse)
    me.mp -= result.mp_spent
    report.mp_spent += result.mp_spent
    report.writes = result
    report.columns, report.rows = result.echo_columns, result.echo_rows
    report.visible = min(len(report.rows), report.page_rows)
    report.visible_columns = list(range(len(report.columns)))
    for i, change in enumerate(changes):
        fizzle = next((f for f in result.fizzled if f[0] is change), None)
        label = f"{writes.MARK[change.verb]}{change.table}"
        if fizzle:
            _, reason, paid = fizzle
            report.fizzles.append(Fizzle(i, label, reason, paid))
            report.events.append(("fizzle", i, label, reason))
            if reason == "overflow":
                report.overflow += 1
            continue
        effect = change.effect["effect"]
        row = change.row
        if effect == "summon":
            ally = {"name": row.get("name"), "power": _number(row.get("power")) or 0,
                    "element": row.get("element")}
            state.allies.append(ally)
        elif effect == "hex" and row.get("id") == state.foe_id:
            state.foe.weakness = state.foe.hex = row.get("weakness")
        elif effect == "clear" and row.get("keepsake"):
            # Someone's treasure: it is gone, and it hurts (data/guardians/hoarder.json).
            hurt = min(me.hp - 1, int(state.rules.get("keepsake_penalty", 0))) if me.hp > 1 else 0
            me.hp -= max(0, hurt)
            report.events.append(("keepsake_lost", row.get("item"), row.get("owner"), hurt))
        report.casts.append(Cast(i, str(row.get("name", change.table)), me.name, effect))
        report.events.append(("write_effect", i, effect, change.table, row))
    if any(s.verb == "delete" and "where" not in report.sql.lower() for s in report.statements):
        report.events.append(("delete_without_where",))   # a tragedy, even when the page saves her
    report.events.append(("mp", me.name, report.mp_before, me.mp))
    if report.overflow:
        report.events.append(("overflow", report.overflow))


def _scry(state: BattleState, caster: str, report: CastReport) -> None:
    """Clause 5 / design doc 3.4: a result with nothing castable is a free look."""
    report.scry = True
    if caster == "ada" and state.scries_used < SCRY_PER_TURN:
        state.scries_used += 1
        report.ends_turn = False
    # A foe's query always ends its turn; Ada's fourth look is spent as her cast.
    report.events.append(("scry", len(report.rows), report.ends_turn))


def _cast(conn, state, caster, plans, page, chart, rng, report) -> None:
    """The Rule of the Page: pay for every castable row, act only on the readable ones."""
    me = state.side(caster)
    seen = set()
    for plan in plans:
        cost = _cost(plan)
        paid = min(cost, me.mp)
        me.mp -= paid
        report.mp_spent += paid
        readable = plan.index < report.page_rows and plan.column in page.visible_columns
        kind = plan.spell.kind if plan.spell else (
            "attack" if plan.item.kind in FOE_ITEMS else "heal")
        target_side = plan.target or _default_target(kind, caster)
        pair = (plan.name, target_side)

        if not readable:
            report.overflow += 1
            _fizzle(report, plan, "overflow", paid)
        elif paid < cost:
            _fizzle(report, plan, "no_mana", paid)    # MP ran dry: the rest fizzle
        elif pair in seen:
            _fizzle(report, plan, "duplicate", paid)  # clause 6, still costs MP
        elif plan.item and plan.item.qty - _used(report, plan.name) <= 0:
            _fizzle(report, plan, "empty", paid)
        elif plan.item:
            _use_item(conn, state, plan, state.side(target_side), report)
        else:
            rage = RAGE_MULT if (caster == "foe" and state.foe_rage) else 1.0
            if target_side == "foe" and caster == "ada":
                rage *= state.shield              # minions or wrong decrees shield the foe
                if state.open_elements is not None and \
                        plan.spell.element not in state.open_elements:
                    rage *= state.rules.get("twin_ward", 1.0)   # not what the ledgers agree on
                if state.open_spells is not None and plan.spell.name not in state.open_spells:
                    rage *= state.rules.get("lich_ward", 1.0)   # outside the Lich's rule
            elif caster == "foe":
                rage *= state.foe_power           # wrong decrees make the Scribe hit harder
            _apply_spell(plan, me, state.side(target_side), chart, rng, report, rage)
        if readable:
            seen.add(pair)

    report.events.append(("mp", me.name, report.mp_before, me.mp))
    if report.overflow:
        report.events.append(("overflow", report.overflow))
        if me.mp == 0:
            # Its own overflow drained it dry: wide open until it acts again (design doc 5.3).
            me.exhausted = True
            report.events.append(("exhausted", me.name))


def _used(report: CastReport, name: str) -> int:
    """How many of an item this same query already used (the catalogue was read before)."""
    return sum(1 for c in report.casts if c.kind == "item" and c.spell == name)


# ------------------------------------------------------------------ the world's memory

def _log(conn, state: BattleState, me: Combatant, report: CastReport) -> None:
    try:
        conn.execute(
            "INSERT INTO query_log (turn, caster, sql, clauses, rows_out, rows_cast, seed) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (state.turn, me.name, report.sql, ",".join(sorted(report.runes)), len(report.rows),
             len(report.casts), state.rng_seed))
    except sqlite3.Error:
        pass                       # the player dropped or reshaped the log: the world goes on


def sync_state(conn, state: BattleState) -> None:
    """Copy HP, MP and wards back into the tables, so the next query reads the truth.
    The battle state is the authority: a player who writes UPDATE witch SET hp = 999 sees the
    world correct it after the query. Missing tables or columns are skipped, never fatal."""
    ada, foe = state.ada, state.foe
    for sql, values in (("UPDATE witch SET hp = ?, mp = ?, ward = ? WHERE name = ?",
                         (ada.hp, ada.mp, ada.ward, ada.name)),
                        ("UPDATE enemies SET hp = ?, mp = ? WHERE id = ?",
                         (foe.hp, foe.mp, state.foe_id))):
        try:
            conn.execute(sql, values)
        except sqlite3.Error:
            pass
    if conn.in_transaction:
        conn.commit()


def load_state(conn, foe_id: int = 1, seed: int = 0) -> BattleState:
    """Build the battle state from a fresh database (magic.db.build_db)."""
    name, hp, max_hp, mp, max_mp, regen, speed, element, ward = conn.execute(
        "SELECT name, hp, max_hp, mp, max_mp, mp_regen, speed, element, ward FROM witch"
    ).fetchone()
    ada = Combatant(name, hp, max_hp, mp, max_mp, regen, speed, element, None, ward or 0)
    fname, fhp, fmax_hp, fmp, fmax_mp, felement, fweak, fspeed = conn.execute(
        "SELECT name, hp, max_hp, mp, max_mp, element, weakness, speed FROM enemies "
        "WHERE id = ?", (foe_id,)).fetchone()
    # A NULL hp is hidden from queries but tracked by the engine (design doc, Appendix B).
    foe = Combatant(fname, fhp if fhp is not None else fmax_hp, fmax_hp, fmp, fmax_mp,
                    rules.FOE_MP_REGEN, fspeed, felement, fweak)
    return BattleState(ada=ada, foe=foe, rng_seed=seed, foe_id=foe_id)


# How much harder an enraged foe hits: data/world.json, rage_multiplier.
def _rage_multiplier() -> float:
    import json
    from magic.db import DATA_DIR
    with open(DATA_DIR / "world.json", encoding="utf-8") as f:
        return float(json.load(f).get("rage_multiplier", 1.5))


RAGE_MULT = _rage_multiplier()
