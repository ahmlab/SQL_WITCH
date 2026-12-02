"""The Architect (Act 2, views and constraints): an expectimax brain, and its style.

Mechanic (data/guardians/architect.json): his fortress is a VIEW over `bricks`, and every row it
shows shields him. Each build is one transaction: INSERT two stones of the same name from his
quarry, DROP the fortress view, CREATE it again. The witch wins with a constraint he trips on
(a UNIQUE index on bricks(name): his paired INSERT fails, the whole transaction fails, nothing
is rebuilt) and a better view of her own (her fortress view, which then stands).

Brain: expectimax (Michie, 1966; Russell & Norvig, ch. 5.5): a max node for his move, then a
chance node for the witch's reply (attack, heal, or reshape the fortress, with probabilities
from what he has seen her do), two plies deep, over a small model of the fight. He picks the
move with the best expected value; ties break with the battle's rng.
  build    lay two stones and rebuild the fortress view
  plumb    Plumb Line, cheap
  masonry  Falling Masonry
  scaffold Scaffold, a ward
  survey   look at his fortress (regain MP)

Must not: never import pygame; never act without a query; the Intent is gone after Express.

STATUS: model, expectimax, legal intents, style with the CREATE VIEW signature.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace

from ai.base import Intent, confused
from magic.rules import BattleState

INTENTS = {
    "build": Intent("build", None, "write"),
    "plumb": Intent("plumb", "Ada", "attack"),
    "masonry": Intent("masonry", "Ada", "attack"),
    "scaffold": Intent("scaffold", None, "ward"),
    "survey": Intent("survey", None, "scry"),
}
COSTS = {"build": 0, "plumb": 3, "masonry": 6, "scaffold": 5, "survey": 0}
POWER = {"plumb": 23, "masonry": 40, "scaffold": 28}
RUNES = {"INSERT", "CREATE VIEW", "DROP", "TRANSACTION", "LIMIT"}
SIGNATURE = "CREATE VIEW"


def legal_intents(state: BattleState) -> list[Intent]:
    return list(INTENTS.values())


@dataclass(frozen=True)
class Model:
    hp: int
    max_hp: int
    mp: int
    ward: int
    ada_hp: int
    ada_max: int
    rows: int           # rows the fortress shows
    locked: bool        # a UNIQUE index stops his builds
    per: float          # shield per row

    def moves(self):
        return [m for m in INTENTS if self.mp >= COSTS[m]]

    def mine(self, move: str) -> "Model":
        s = self
        if move == "build":
            s = s if s.locked else replace(s, rows=s.rows + 2)
        elif move in ("plumb", "masonry"):
            s = replace(s, mp=s.mp - COSTS[move], ada_hp=max(0, s.ada_hp - POWER[move]))
        elif move == "scaffold":
            s = replace(s, mp=s.mp - COSTS[move], ward=s.ward + POWER["scaffold"])
        else:
            s = replace(s, mp=s.mp + 5)
        return s

    def replies(self, p_reshape: float) -> list[tuple[float, "Model"]]:
        shield = 1 / (1 + self.per * self.rows)
        hit = max(0, round(60 * shield) - self.ward)
        attack = replace(self, hp=max(0, self.hp - hit), ward=max(0, self.ward - 60))
        heal = replace(self, ada_hp=min(self.ada_max, self.ada_hp + 35))
        reshape = replace(self, rows=0, locked=True)
        p_heal = 0.25 if self.ada_hp < self.ada_max * 0.5 else 0.1
        p_attack = max(0.0, 1 - p_heal - p_reshape)
        return [(p_attack, attack), (p_heal, heal), (p_reshape, reshape)]

    def value(self) -> float:
        if self.hp <= 0:
            return 0.0
        if self.ada_hp <= 0:
            return 1.0
        return 0.5 + 0.5 * (self.hp / self.max_hp - self.ada_hp / self.ada_max)


def expectimax(model: Model, depth: int, p_reshape: float) -> float:
    if depth == 0 or model.hp <= 0 or model.ada_hp <= 0:
        return model.value()
    best = 0.0
    for move in model.moves():
        after = model.mine(move)
        value = sum(p * expectimax(m, depth - 1, p_reshape) for p, m in after.replies(p_reshape))
        best = max(best, value)
    return best


def choose(model: Model, rng: random.Random, p_reshape: float, depth: int = 2):
    scores = {}
    for move in model.moves():
        after = model.mine(move)
        scores[move] = sum(p * expectimax(m, depth - 1, p_reshape)
                           for p, m in after.replies(p_reshape))
    top = max(scores.values())
    best = [m for m in sorted(scores) if scores[m] >= top - 1e-9]
    return rng.choice(best), scores


class ArchitectBrain:
    technique = "expectimax"

    def __init__(self):
        self._last: dict = {}

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        s = state.summons
        model = Model(state.foe.hp, state.foe.max_hp, state.foe.mp, state.foe.ward, state.ada.hp,
                      state.ada.max_hp, s.get("rows", 0), s.get("locked", False),
                      state.rules.get("fortress_shield", 0.15))
        p_reshape = 0.35 if s.get("reshaped") else 0.1        # what he has seen her do
        move, scores = choose(model, rng, p_reshape)
        if not s.get("builds") and not s.get("locked"):
            move = "build"                 # he opens by raising his fortress: the lesson first
        self._last = {"technique": self.technique,
                      "expected": {m: round(v, 3) for m, v in scores.items()}, "intent": move}
        return INTENTS[move]

    def explain(self) -> dict:
        return dict(self._last)


def render_architect(intent: Intent, state: BattleState, turn: int) -> str:
    foe = state.foe_id
    if intent.action == "build":
        offset = (state.summons.get("builds", 0) * 2) % 12
        view = state.rules.get("fortress_view", "fortress")
        return ("BEGIN; INSERT INTO bricks (name, strength) SELECT name, strength FROM quarry "
                f"LIMIT 2 OFFSET {offset}; DROP VIEW IF EXISTS {view}; "
                f"CREATE VIEW {view} AS SELECT name, strength FROM bricks; COMMIT;")
    return {"plumb": f"SELECT name FROM foe_spells WHERE foe_id = {foe} AND name = 'Plumb Line'",
            "masonry": f"SELECT name FROM foe_spells WHERE foe_id = {foe} AND name = 'Falling Masonry'",
            "scaffold": f"SELECT name FROM foe_spells WHERE foe_id = {foe} AND kind = 'ward'",
            }.get(intent.action, "SELECT name, strength FROM fortress")
