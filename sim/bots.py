"""Simulated players (prompt 08 §3, design doc 9.1): they write SQL, the real Battle runs it.

How it works: a bot is called on the protagonist's turn and returns one query. It reads only
what a player could read: the tables (it looks at enemies once to learn the weakness), its own
HP and MP, the guardian's last query in its book. Its queries go through the same pipeline as a
player's. Four levels:

- novice: never limits its query; overflows every turn (the school build's first mistake).
- attack_only: precise and efficient (it learns the weakness, names exactly the spells it can
  pay for) but it only attacks: no heals, no wards, no items. Pressure guardians beat it.
- competent: attacks the same way, and also reads the guardian's book: a telegraphed big spell
  gets a ward first, an Aegis gets the cleansing item, low HP gets a heal, low MP an Ether.
- expert: competent, plus it heals earlier and keeps its streak clean for Focus.

Must not: never import pygame; never touch the battle's rng (bots are deterministic: the seed
alone makes a fight differ); never read the guardian's brain (only its book).

STATUS: four bots, a fight loop, satchel for a first attempt at each guardian.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ai.pressure import PRESSURE
from magic.battle import Battle
from magic.guard import Miscast
from magic.rules import SUPER_EFFECTIVE


def quote(names) -> str:
    return ", ".join("'" + n.replace("'", "''") + "'" for n in names)


@dataclass
class Bot:
    name: str = "bot"
    heals: bool = False             # uses heals, wards and items
    reads_book: bool = False        # reacts to the guardian's telegraph and Aegis
    heal_below: float = 0.35
    limits: bool = True             # names only what it can pay for
    writes: bool = False            # brings allies with INSERT ... SELECT (Act 2)
    known: dict = field(default_factory=dict)

    # ------------------------------------------------------------ what it can read

    def _rows(self, battle: Battle, sql: str) -> list[tuple]:
        try:
            return battle.conn.execute(sql).fetchall()
        except Exception:
            return []

    def spells(self, battle: Battle) -> list[tuple]:
        return self._rows(battle, "SELECT name, element, power, mp_cost, kind FROM spells")

    def items(self, battle: Battle) -> dict[str, tuple]:
        return {r[0]: r for r in self._rows(battle, "SELECT name, kind, amount, qty FROM items")
                if r[3] and r[3] > 0}

    def chart(self, battle: Battle) -> dict:
        return dict(((a, d), m) for a, d, m in
                    self._rows(battle, "SELECT attack, defend, multiplier FROM type_chart"))

    def telegraphed(self, battle: Battle) -> bool:
        spec = PRESSURE.get(battle.guardian.key, {})
        book = battle.state.foe_book
        return bool(book) and spec.get("kind") == "big_turn" and \
            book[-1] == spec.get("telegraph_sql", "").format(foe_id=battle.state.foe_id)

    # ------------------------------------------------------------ the turn

    def __call__(self, battle: Battle) -> str:
        state = battle.state
        if "seen" not in self.known:
            self.known["seen"] = True
            return "SELECT name, element, weakness FROM enemies"      # a free look first
        ada, foe = state.ada, state.foe
        if not self.limits:
            return "SELECT name FROM spells"
        if self.writes:
            move = self.write(battle)
            if move:
                return move
        if self.heals:
            move = self.defend(battle)
            if move:
                return move
        return self.attack(battle) or "SELECT * FROM witch"

    def write(self, battle: Battle) -> str | None:
        """Act 2: summon allies from villagers when minions outnumber them."""
        rules_ = battle.guardian.rules
        state = battle.state
        if getattr(battle, "trial", False):
            # A reader asks for the draft and reads it against the request before casting.
            if state.ada.hp_ratio < self.heal_below:
                return None                              # mend first (defend() does)
            draft = battle.ask()
            # A competent reader misses the subtlest slip (> for >=); an expert misses none.
            missed = draft.slip == "off_by_one" and self.heal_below < 0.5
            return draft.intended if draft.slip and not missed else draft.sql
        if "banner_shield" in rules_:
            # Count Aggregor: count the companies (GROUP BY company), and bring down the cheapest
            # banners: a company of n soldiers falls after n - quorum + 1 deserters. As many as
            # the page and her MP allow (2 MP a row), keeping enough MP to attack after.
            q = rules_.get("quorum", 3)
            counts = self._rows(battle, "SELECT company, COUNT(*) FROM muster GROUP BY company "
                                        f"HAVING COUNT(*) >= {q} ORDER BY COUNT(*), company")
            if len(counts) < 2:
                return None
            budget = min(battle.page_rows(), (state.ada.mp - 8) // 2)
            names = []
            for company, n in counts:
                need = n - q + 1
                if len(names) + need > budget:
                    break
                names += [r[0] for r in self._rows(
                    battle, f"SELECT name FROM muster WHERE company = {quote([company])} "
                            f"ORDER BY name LIMIT {need}")]
            if names:
                return f"DELETE FROM muster WHERE name IN ({quote(names)})"
            return None
        if "fortress_shield" in rules_:
            s = state.summons
            rebuilds = bool(self._rows(battle, "SELECT 1 FROM sqlite_master WHERE name = 'quarry'"))
            if rebuilds and not s.get("locked"):
                return ("BEGIN; DELETE FROM bricks WHERE rowid NOT IN (SELECT MIN(rowid) FROM "
                        "bricks GROUP BY name); CREATE UNIQUE INDEX one_stone ON bricks(name); "
                        "COMMIT;")
            if s.get("rows", 0) > 2:
                view = rules_.get("fortress_view", "fortress")
                return (f"BEGIN; DROP VIEW IF EXISTS {view}; CREATE VIEW {view} AS SELECT name, "
                        f"strength FROM bricks WHERE strength > 10; COMMIT;")
            return None
        if rules_.get("time_lock"):
            truth = getattr(battle, "truth_table", "almanac")
            if state.summons.get("wrong", 0) and state.ada.mp >= rules_.get("paradox_mp", 0):
                return (f"BEGIN; DELETE FROM clock; INSERT INTO clock SELECT hour, event "
                        f"FROM {truth}; COMMIT;")
            return None
        if "clutter_shield" in rules_:
            junk = self._rows(battle, "SELECT COUNT(*) FROM clutter WHERE keepsake = 0")
            junk = junk[0][0] if junk else 0
            rows = min(junk, battle.page_rows())
            if junk >= 3 and state.ada.mp >= 2 * rows:
                return "DELETE FROM clutter WHERE keepsake = 0"
            return None
        if "decree_buff" in rules_:
            wrong = state.summons.get("wrong", 0)
            rows = min(wrong, battle.page_rows())
            if wrong >= 2 and state.ada.mp >= 2 * rows:
                truth = "(SELECT value FROM archive WHERE archive.subject = decrees.subject)"
                return f"UPDATE decrees SET value = {truth} WHERE value IS NOT {truth}"
            return None
        if not rules_.get("allies_fight"):
            return None
        left = self._rows(battle, "SELECT COUNT(*) FROM villagers WHERE name NOT IN "
                                  "(SELECT name FROM allies)")
        left = left[0][0] if left else 0
        minions = state.summons.get("minions", 0)
        if left and state.ada.mp >= 8 and (minions > len(state.allies) or len(state.allies) < 2):
            rows = min(2, left, battle.page_rows())
            return ("INSERT INTO allies (name, power, element) SELECT name, power, element "
                    "FROM villagers WHERE name NOT IN (SELECT name FROM allies) "
                    f"ORDER BY power DESC LIMIT {rows}")
        return None

    def defend(self, battle: Battle) -> str | None:
        ada, foe = battle.state.ada, battle.state.foe
        items = self.items(battle)
        by_kind = {}
        for name, kind, amount, qty in items.values():
            by_kind.setdefault(kind, name)
        spells = {}
        for r in sorted(self.spells(battle), key=lambda r: -r[2]):
            if r[3] <= ada.mp:
                spells.setdefault(r[4], r)                 # the strongest one it can pay for
        if self.reads_book and foe.aegis and "cleanse" in by_kind:
            return f"SELECT name FROM items WHERE name = {quote([by_kind['cleanse']])}"
        if self.reads_book and self.telegraphed(battle) and ada.ward < 15:
            if "ward" in by_kind:
                return f"SELECT name FROM items WHERE name = {quote([by_kind['ward']])}"
            if "ward" in spells:
                return f"SELECT name FROM spells WHERE name = {quote([spells['ward'][0]])}"
        if ada.hp_ratio < self.heal_below:
            if "heal" in spells:
                return f"SELECT name FROM spells WHERE name = {quote([spells['heal'][0]])}"
            if "hp" in by_kind:
                return f"SELECT name FROM items WHERE name = {quote([by_kind['hp']])}"
        if ada.mp < 5 and "mp" in by_kind:
            return f"SELECT name FROM items WHERE name = {quote([by_kind['mp']])}"
        if self.reads_book and foe.aegis:
            return "SELECT name, hp FROM enemies"                     # wait it out: a look
        return None

    def attack(self, battle: Battle) -> str | None:
        state = battle.state
        ada, foe = state.ada, state.foe
        sorting = "disorder_shield" in battle.fight_rules    # a sorted page lifts that shield
        if state.shield == 0 and self.reads_book and not sorting:
            return None                     # out of reach: a reader does not waste MP on it
        chart = self.chart(battle)
        options = []
        for name, element, power, cost, kind in self.spells(battle):
            if kind not in ("attack", "area"):
                continue
            mult = chart.get((element, foe.element or "Void"), 1.0)
            if foe.relevance and mult < SUPER_EFFECTIVE:
                continue                               # it would bounce off
            options.append((power * mult, cost, name, element))
        if self.reads_book and "twin_ward" in battle.fight_rules:
            # The Twin Archivists: a reader joins the two ledgers and keeps the open element.
            open_ = {r[0] for r in self._rows(battle, "SELECT u.element FROM una_ledger u "
                                                      "JOIN ivo_ledger i ON i.code = u.code")}
            options = [o for o in options if o[3] in open_] or options
        rule = None
        if self.reads_book and "lich_ward" in battle.fight_rules:
            # The Nested Lich: a reader reads its rule and keeps the spells it lets through.
            rows = self._rows(battle, "SELECT measure, compare, element FROM lich_rule LIMIT 1")
            if rows and rows[0][0] in ("power", "mp_cost") and rows[0][1] in ("below", "above"):
                m, c, e = rows[0]
                rule = (f"{m} {'<' if c == 'below' else '>'} "
                        f"(SELECT AVG({m}) FROM spells WHERE element = {quote([e])})")
                allowed = {r[0] for r in self._rows(battle, f"SELECT name FROM spells WHERE {rule}")}
                options = [o for o in options if o[2] in allowed] or options
        options = [o[:3] for o in options]
        options.sort(key=lambda o: (-o[0] / max(1, o[1]), -o[0]))
        def page(options):
            chosen, mp = [], ada.mp
            for value, cost, name in sorted(options, key=lambda o: -o[0]):
                if cost <= mp and len(chosen) < battle.page_rows():
                    chosen.append(name)
                    mp -= cost
            return chosen
        chosen = page(options)
        if self.reads_book and battle.read_page(chosen):
            # It has read this page: a reader writes another one, without its strongest spell.
            chosen = page([o for o in options if o[2] != chosen[0]]) or chosen
        if not chosen:
            return None
        sql = f"SELECT name FROM spells WHERE name IN ({quote(chosen)})"
        if rule:
            sql += f" AND {rule}"
        if self.reads_book and "twin_ward" in battle.fight_rules:
            sql = ("SELECT s.name FROM spells s JOIN una_ledger u ON u.element = s.element "
                   f"JOIN ivo_ledger i ON i.code = u.code WHERE s.name IN ({quote(chosen)})")
        if self.reads_book and "disorder_shield" in battle.fight_rules and \
                not state.summons.get("catalogued"):
            whim = state.summons.get("whim", "any")
            # The Sorting Sage: a reader ends the page in the order of the Sage's last query.
            sql += f" ORDER BY {'name' if whim == 'any' else whim}"
        return sql


def novice() -> Bot:
    return Bot("novice", limits=False)


def attack_only() -> Bot:
    return Bot("attack_only")


def competent() -> Bot:
    return Bot("competent", heals=True, reads_book=True, writes=True)


def expert() -> Bot:
    return Bot("expert", heals=True, reads_book=True, heal_below=0.5, writes=True)


BOTS = {"novice": novice, "attack_only": attack_only, "competent": competent, "expert": expert}


# ------------------------------------------------------------------ fights

def first_attempt_satchel(guardian: str) -> dict[str, int]:
    """What a player carries into a guardian's first attempt (magic.battle.earned_satchel)."""
    from magic.battle import earned_satchel
    return earned_satchel(guardian)


def play(guardian: str, bot: Bot, seed: int, max_steps: int = 400, **battle_kwargs) -> Battle:
    """One fight to the end. A query the guard refuses is a wasted turn for the bot."""
    battle_kwargs.setdefault("inventory", first_attempt_satchel(guardian))
    battle = Battle(seed=seed, guardian=guardian, **battle_kwargs)
    for _ in range(max_steps):
        if battle.whose_turn == "over":
            break
        if battle.whose_turn == "ada":
            try:
                battle.ada_cast(bot(battle))
            except Miscast:
                battle.ada_cast("SELECT name FROM spells WHERE name = 'nothing'")
        else:
            battle.foe_act()
    return battle


def win_rate(guardian: str, level: str, seeds=range(200), **battle_kwargs) -> float:
    wins = sum(play(guardian, BOTS[level](), seed, **battle_kwargs).winner == "ada"
               for seed in seeds)
    return wins / len(seeds)
