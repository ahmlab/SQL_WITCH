"""The Chronomancer (Act 2, transactions and backups): Monte Carlo tree search, and its style.

Mechanic (data/guardians/chronomancer.json): every turn he rewrites the town's history in
`clock`, in one transaction block, and he rewrites any copy of the clock the witch made during
the fight (he watches). While the clock lies he is out of time's reach: spells do nothing. The
truth survives only in a state he never saw: her world backup from the Hearth. When her cast
leaves the clock exactly as the backup says (BEGIN; DELETE ...; INSERT ... SELECT ...; COMMIT;
or one UPDATE with a subquery), the paradox strikes him. Attacking alone can never win.

Brain: Monte Carlo tree search (UCT; Browne et al., "A Survey of MCTS Methods", 2012) over
snapshots of a small model of the fight: his HP and MP, the witch's HP and MP, how many hours
lie. Each turn he grows a tree of ITERATIONS playouts DEPTH rounds deep, the witch modelled by a
simple policy (restore when she can, otherwise strike when the clock is true), and picks the
most visited move. The battle's rng drives the playouts: unpredictable, reproducible by seed.
  rewrite   rewrite two hours (and her copies) in one transaction
  tick      Tick, cheap
  tock      Tock
  mend      Borrowed Hour (heal)
  rest      read the clock (regain MP)

Must not: never import pygame; never act without a query; the Intent is gone after Express.

STATUS: model, UCT, playouts, legal intents, style with the transaction signature.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace

from ai.base import Intent, confused
from magic.rules import BattleState

ITERATIONS = 200
DEPTH = 4
EXPLORE = 1.2
LIE = "it never happened"
INTENTS = {
    "rewrite": Intent("rewrite", None, "write"),
    "tick": Intent("tick", "Ada", "attack"),
    "tock": Intent("tock", "Ada", "attack"),
    "mend": Intent("mend", None, "heal"),
    "rest": Intent("rest", None, "scry"),
}
COSTS = {"rewrite": 0, "tick": 3, "tock": 6, "mend": 6, "rest": 0}
POWER = {"tick": 22, "tock": 39, "mend": 26}
RUNES = {"UPDATE", "WHERE", "TRANSACTION", "LIMIT", "SUBQUERY"}
SIGNATURE = "TRANSACTION"


def legal_intents(state: BattleState) -> list[Intent]:
    return list(INTENTS.values())


@dataclass(frozen=True)
class Model:
    """A snapshot of the fight as he imagines it."""
    hp: int
    max_hp: int
    mp: int
    ada_hp: int
    ada_max: int
    ada_mp: int
    wrong: int
    hours: int
    paradox: float
    paradox_mp: int

    def moves(self) -> list[str]:
        return [m for m in INTENTS if self.mp >= COSTS[m]]

    def after(self, move: str, rng: random.Random) -> "Model":
        s = self
        if move == "rewrite":
            s = replace(s, wrong=min(s.hours, s.wrong + 2))
        elif move in ("tick", "tock"):
            s = replace(s, mp=s.mp - COSTS[move], ada_hp=max(0, s.ada_hp - POWER[move]))
        elif move == "mend":
            s = replace(s, mp=s.mp - COSTS[move], hp=min(s.max_hp, s.hp + POWER["mend"]))
        else:
            s = replace(s, mp=s.mp + 5)
        if s.ada_hp <= 0:
            return s
        # The witch, as he models her: restore when she can, strike a true clock, else mend.
        if s.wrong and s.ada_mp >= s.paradox_mp and rng.random() < 0.7:
            s = replace(s, wrong=0, ada_mp=s.ada_mp - s.paradox_mp,
                        hp=max(0, s.hp - round(s.max_hp * s.paradox)))
        elif not s.wrong:
            s = replace(s, hp=max(0, s.hp - 45), ada_mp=max(0, s.ada_mp - 12))
        else:
            s = replace(s, ada_hp=min(s.ada_max, s.ada_hp + 20))
        return replace(s, mp=s.mp + 5, ada_mp=s.ada_mp + 10)

    def value(self) -> float:
        if self.hp <= 0:
            return 0.0
        if self.ada_hp <= 0:
            return 1.0
        return 0.5 + 0.5 * (self.hp / self.max_hp - self.ada_hp / self.ada_max)


class _Node:
    def __init__(self, model: Model, move: str | None = None, parent=None):
        self.model, self.move, self.parent = model, move, parent
        self.children: list[_Node] = []
        self.untried = model.moves()
        self.visits, self.total = 0, 0.0

    def ucb(self, child: "_Node") -> float:
        return child.total / child.visits + EXPLORE * math.sqrt(math.log(self.visits) / child.visits)


def search(root_model: Model, rng: random.Random, iterations: int = ITERATIONS) -> tuple[str, dict]:
    root = _Node(root_model)
    for _ in range(iterations):
        node, depth = root, 0
        while not node.untried and node.children and depth < DEPTH:       # select
            node = max(node.children, key=node.ucb)
            depth += 1
        if node.untried and depth < DEPTH:                                  # expand
            move = node.untried.pop(rng.randrange(len(node.untried)))
            child = _Node(node.model.after(move, rng), move, node)
            node.children.append(child)
            node, depth = child, depth + 1
        model = node.model                                                  # playout
        while depth < DEPTH and model.hp > 0 and model.ada_hp > 0:
            model = model.after(rng.choice(model.moves()), rng)
            depth += 1
        reward = model.value()
        while node is not None:                                             # back up
            node.visits += 1
            node.total += reward
            node = node.parent
    best = max(root.children, key=lambda c: c.visits)
    return best.move, {c.move: c.visits for c in root.children}


class ChronomancerBrain:
    technique = "Monte Carlo tree search over snapshots"

    def __init__(self, iterations: int = ITERATIONS):
        self.iterations = iterations
        self._last: dict = {}

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        s, r = state.summons, state.rules
        model = Model(state.foe.hp, state.foe.max_hp, state.foe.mp, state.ada.hp,
                      state.ada.max_hp, state.ada.mp, s.get("wrong", 0), s.get("hours", 8),
                      r.get("paradox_damage", 0.25), r.get("paradox_mp", 10))
        move, visits = search(model, rng, self.iterations)
        self._last = {"technique": self.technique, "visits": visits, "intent": move}
        return INTENTS[move]

    def explain(self) -> dict:
        return dict(self._last)


def render_chronomancer(intent: Intent, state: BattleState, turn: int) -> str:
    foe = state.foe_id
    if intent.action == "rewrite":
        rows = state.rules.get("rewrite_rows", 2)
        parts = [f"UPDATE clock SET event = '{LIE}' WHERE hour IN (SELECT hour FROM clock "
                 f"WHERE event <> '{LIE}' ORDER BY hour LIMIT {rows})"]
        for table in state.summons.get("watched", []):       # her copies: he watched her
            parts.append(f'UPDATE "{table}" SET event = \'{LIE}\'')
        return "BEGIN; " + "; ".join(parts) + "; COMMIT;"
    return {"tick": f"SELECT name FROM foe_spells WHERE foe_id = {foe} AND name = 'Tick'",
            "tock": f"SELECT name FROM foe_spells WHERE foe_id = {foe} AND name = 'Tock'",
            "mend": f"SELECT name FROM foe_spells WHERE foe_id = {foe} AND kind = 'heal'",
            }.get(intent.action, "SELECT hour, event FROM clock")
