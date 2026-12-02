"""The Gravedigger (Act 2, INSERT): a behaviour-tree brain and its SQL style (prompt 09).

Mechanic (data/guardians/gravedigger.json): he raises the dead. Each raise is an
INSERT INTO minions ... SELECT ... FROM graves; every minion shields him (spells do less) and
hits the witch at the end of the round. The lesson is the same verb: the witch wins by
inserting allies into `allies` from `villagers` rows (INSERT ... SELECT), who banish a minion
each round and then strike him. Attacking alone loses: the shield grows faster than the damage.

Brain (ai/bt.py): a Selector of four branches, tried in order each turn:
  mend      his HP is low and he can pay: Last Rites (with a chance, so he is not a clock)
  raise     fewer minions than his limit and graves left to raise: raise two
  punish    the witch has allies: Shovel Swing (hit the one who brought them)
  dig       otherwise: Grave Dust
Perception: his own HP and MP, the minions standing, the graves left, the witch's allies (the
battle puts the counts on the state before he decides; he cannot read anything else).

Must not: never import pygame; never act without a query; the Intent is gone after Express.

STATUS: behaviour tree, legal intents, style with the INSERT ... SELECT signature.
"""

from __future__ import annotations

import random

from ai.base import Intent, confused
from ai.bt import Action, Chance, Condition, Selector, Sequence, Tick
from magic.rules import BattleState

MAX_MINIONS = 5
RAISE_ROWS = 3

INTENTS = {
    "mend": Intent("mend", None, "heal"),
    "raise": Intent("raise", None, "summon"),
    "punish": Intent("punish", "Ada", "attack"),
    "dig": Intent("dig", "Ada", "attack"),
    "rest": Intent("rest", None, "scry"),
}
COSTS = {"mend": 8, "punish": 6, "dig": 3, "raise": 0, "rest": 0}

SQL = {
    "raise": ("INSERT INTO minions (name, power, element) SELECT name, power, element "
              "FROM graves WHERE name NOT IN (SELECT name FROM minions) LIMIT {rows}"),
    "mend": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND kind = 'heal'",
    "punish": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND name = 'Shovel Swing'",
    "dig": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND name = 'Grave Dust'",
    "rest": "SELECT name, power FROM minions",
}
RUNES = {"INSERT", "WHERE", "LIMIT", "SUBQUERY"}
SIGNATURE = "INSERT"


def legal_intents(state: BattleState) -> list[Intent]:
    return list(INTENTS.values())


def _can(cost_of: str):
    return lambda b: b["mp"] >= COSTS[cost_of]


TREE = Selector(
    "root",
    Sequence("mend", Condition("low_hp", lambda b: b["hp"] < 0.35), Condition("mp", _can("mend")),
             Chance("chance", 0.6), Action("mend", INTENTS["mend"])),
    Sequence("raise", Condition("room", lambda b: b["minions"] < MAX_MINIONS),
             Condition("graves", lambda b: b["graves_left"] > 0), Chance("chance", 0.85),
             Action("raise", INTENTS["raise"])),
    Sequence("punish", Condition("allies", lambda b: b["allies"] > 0), Condition("mp", _can("punish")),
             Action("punish", INTENTS["punish"])),
    Sequence("dig", Condition("mp", _can("dig")), Action("dig", INTENTS["dig"])),
    Action("rest", INTENTS["rest"]),
)


class GravediggerBrain:
    technique = "behaviour tree"

    def __init__(self):
        self._last: dict = {}

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        board = {"hp": state.foe.hp_ratio, "mp": state.foe.mp,
                 "minions": state.summons.get("minions", 0),
                 "graves_left": state.summons.get("graves_left", 0),
                 "allies": len(state.allies)}
        tick = Tick(board, rng)
        TREE.run(tick)
        intent = tick.intent or INTENTS["rest"]
        self._last = {"technique": self.technique, "sees": board,
                      "steps": " ".join(tick.trace), "intent": intent.action}
        return intent

    def explain(self) -> dict:
        return dict(self._last)


def render_gravedigger(intent: Intent, state: BattleState, turn: int) -> str:
    sql = SQL.get(intent.action, SQL["rest"])
    return sql.format(foe_id=state.foe_id, rows=RAISE_ROWS)
