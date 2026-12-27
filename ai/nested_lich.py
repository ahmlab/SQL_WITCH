"""The Nested Lich (Act 1, subqueries): a Monte Carlo tree search brain, and its style.

Mechanic (data/guardians/nested_lich.json): the Crypt's welfare rules are nested ("help those
poorer than the average of those helped last year") and the Lich feeds on the confusion. Its
rule, one row of lich_rule, says which of her spells reach it: those whose measure (power or
mp_cost) is below, or above, the average measure of one element's spells. That is a value
inside a value: WHERE mp_cost < (SELECT AVG(mp_cost) FROM spells WHERE element = 'Fire'). Any
other spell hits for a share of its power. When she keeps its rule, it rewrites it (an UPDATE)
to the rule that would have kept out the very spells she just cast; she must read it again.
Its own queries choose a spell by a value inside a value too: power above, or below, the
average of its book.

Brain: Monte Carlo tree search with UCB1 (Browne et al. 2012), over a small model of the fight:
its HP, its MP, her HP, and how likely her next page keeps its rule (likely if her last page
did and the rule stands, unlikely just after a rewrite). Each turn it runs ITERATIONS
simulations from the battle's rng: select by UCB1, expand one move, roll out randomly to
HORIZON plies, back up the result (the damage it deals minus the damage it takes, and a win or a
loss). The most visited move is chosen. The rule it writes is decided, not searched: the one
that lets through the fewest of her last page's spells.
  siphon    Soul Siphon: its strongest (power above the average of its book)
  lattice   Bone Lattice
  whisper   Grave Whisper: its weakest (power below the average), cheap
  rewrite   UPDATE lich_rule: a new rule against her last page
  mend      Phylactery Mend, a heal
  veil      Nested Veil, a ward

Must not: never import pygame; never act without a query; the Intent is gone after Express.

STATUS: MCTS over a small model of the fight, legal intents, style with the SUBQUERY signature.
"""

from __future__ import annotations

import math
import random

from ai.base import Intent, confused
from magic.rules import BattleState

POWER = {"siphon": 30, "lattice": 20, "whisper": 12, "mend": 40, "veil": 25, "rewrite": 0}
COSTS = {"siphon": 8, "lattice": 5, "whisper": 3, "mend": 8, "veil": 5, "rewrite": 4}
KIND = {"siphon": "attack", "lattice": "attack", "whisper": "attack", "mend": "heal",
        "veil": "ward", "rewrite": "write"}
HER_PAGE = 60          # a full-power page of hers, as it guesses
HER_HP = 120
KEEP = {"kept": 0.8, "fresh": 0.2, "unknown": 0.4}   # P(her next page keeps the rule)
ITERATIONS = 80
HORIZON = 4
UCB_C = 1.4
REGEN = 6              # its MP back each round, in the model
SCALE = 100            # how many HP of difference make a clear lead, in the score
DEFAULT_RULE = "mp_cost below Fire"
RUNES = {"SUBQUERY", "WHERE", "UPDATE", "ORDER BY"}
SIGNATURE = "SUBQUERY"


def legal_intents(state: BattleState) -> list[Intent]:
    return [Intent(m, "Ada" if KIND[m] == "attack" else None, KIND[m]) for m in POWER]


# ------------------------------------------------------------------ the model

class Model:
    """A tiny copy of the fight the search plays forward: no tables, no rows, only numbers."""
    __slots__ = ("me", "mp", "max_hp", "her", "keep", "ward", "share", "start")

    def __init__(self, me, mp, max_hp, her, keep, ward, share, start=None):
        self.me, self.mp, self.max_hp, self.her = me, mp, max_hp, her
        self.keep, self.ward, self.share = keep, ward, share
        self.start = start or (me, her)

    def copy(self) -> "Model":
        return Model(self.me, self.mp, self.max_hp, self.her, self.keep, self.ward, self.share,
                     self.start)

    def moves(self) -> list[str]:
        return [m for m in sorted(POWER) if self.mp >= COSTS[m]] or ["whisper"]

    def over(self) -> bool:
        return self.me <= 0 or self.her <= 0

    def play(self, move: str, rng: random.Random) -> None:
        """Its move, then her reply (a chance node: she keeps the rule or not)."""
        self.mp = min(70, self.mp - COSTS.get(move, 0) + REGEN)
        if KIND[move] == "attack":
            self.her -= POWER[move]
        elif move == "mend":
            self.me = min(self.max_hp, self.me + POWER["mend"])
        elif move == "veil":
            self.ward = POWER["veil"]
        if move == "rewrite":
            self.keep = KEEP["fresh"]
        if self.her <= 0:
            return
        hit = HER_PAGE if rng.random() < self.keep else HER_PAGE * self.share
        self.me -= max(0.0, hit - self.ward)
        self.ward = 0
        # After a rewrite she reads again: a turn unsure, then she keeps the new rule too.
        self.keep = KEEP["kept"] if self.keep >= KEEP["unknown"] else KEEP["unknown"]

    def score(self) -> float:
        """Its point of view, in [0, 1]: a win is 1, a loss 0, otherwise the damage it dealt
        minus the damage it took, point for point."""
        if self.her <= 0:
            return 1.0
        if self.me <= 0:
            return 0.0
        dealt, taken = self.start[1] - self.her, self.start[0] - self.me
        return 0.5 + 0.5 * math.tanh((dealt - taken) / SCALE)


class Node:
    __slots__ = ("move", "parent", "children", "visits", "total", "untried")

    def __init__(self, move, parent, untried):
        self.move, self.parent, self.untried = move, parent, list(untried)
        self.children: list[Node] = []
        self.visits, self.total = 0, 0.0

    def ucb(self, child: "Node") -> float:
        return child.total / child.visits + UCB_C * math.sqrt(math.log(self.visits) / child.visits)


def search(root_model: Model, rng: random.Random, iterations: int = ITERATIONS) -> Node:
    root = Node(None, None, root_model.moves())
    for _ in range(iterations):
        node, model, depth = root, root_model.copy(), 0
        while not node.untried and node.children and not model.over():       # select
            node = max(node.children, key=node.ucb)
            model.play(node.move, rng)
            depth += 1
        if node.untried and not model.over():                                 # expand
            move = node.untried.pop(rng.randrange(len(node.untried)))
            model.play(move, rng)
            depth += 1
            child = Node(move, node, model.moves())
            node.children.append(child)
            node = child
        while depth < HORIZON and not model.over():                           # roll out
            model.play(rng.choice(model.moves()), rng)
            depth += 1
        value = model.score()
        while node is not None:                                               # back up
            node.visits += 1
            node.total += value
            node = node.parent
    return root


def model_of(state: BattleState) -> Model:
    s = state.summons
    if not s.get("ruled", True):
        keep = 1.0                                  # no rule: every page of hers reaches it
    elif s.get("kept"):
        keep = KEEP["kept"]
    else:
        keep = KEEP["unknown"]
    return Model(state.foe.hp, state.foe.mp, state.foe.max_hp, state.ada.hp, keep,
                 state.foe.ward, float(state.rules.get("lich_ward", 0.25)))


def new_rule(state: BattleState) -> str:
    """The rule that would have let through the fewest of her last page's spells (then the
    first in order); its current rule only when nothing beats it."""
    fit = state.summons.get("fit") or {}
    current = state.summons.get("rule", DEFAULT_RULE)
    options = sorted((n, r) for r, n in fit.items() if r != current)
    return options[0][1] if options else DEFAULT_RULE


class NestedLichBrain:
    technique = "Monte Carlo tree search"

    def __init__(self):
        self._last: dict = {}

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        root = search(model_of(state), rng)
        moves = {c.move: c for c in root.children}
        if not state.summons.get("ruled", True):
            moves.pop("rewrite", None)              # it has no rule left to rewrite
        if not state.summons.get("fit"):
            moves.pop("rewrite", None)              # nothing of hers to write against yet
        move = max(sorted(moves), key=lambda m: moves[m].visits) if moves else "whisper"
        if state.summons.get("stale") and "rewrite" in moves:
            move = "rewrite"                        # she has kept this rule twice: a new one
        params = {"rule": new_rule(state)} if move == "rewrite" else {}
        self._last = {"technique": self.technique, "mode": move,
                      "visits": {m: c.visits for m, c in sorted(moves.items())},
                      "values": {m: round(c.total / c.visits, 2) for m, c in sorted(moves.items())},
                      "intent": move}
        return Intent(move, "Ada" if KIND[move] == "attack" else None, KIND[move], params)

    def explain(self) -> dict:
        return dict(self._last)


def render_nested_lich(intent: Intent, state: BattleState, turn: int) -> str:
    """Its query: a value inside a value, or the UPDATE that rewrites its rule."""
    action = intent.action if intent.action in POWER else "whisper"
    book = f"FROM foe_spells WHERE foe_id = {state.foe_id}"
    average = f"(SELECT AVG(power) {book} AND kind = 'attack')"
    if action == "rewrite":
        measure, compare, element = intent.params.get("rule", DEFAULT_RULE).split()
        return (f"UPDATE lich_rule SET measure = '{measure}', compare = '{compare}', "
                f"element = '{element}'")
    if action == "siphon":
        return f"SELECT name {book} AND kind = 'attack' AND power > {average} ORDER BY power DESC LIMIT 1"
    if action == "whisper":
        return f"SELECT name {book} AND kind = 'attack' AND power < {average} ORDER BY power LIMIT 1"
    if action == "lattice":
        return (f"SELECT name {book} AND kind = 'attack' AND power < "
                f"(SELECT MAX(power) {book} AND kind = 'attack') ORDER BY power DESC LIMIT 1")
    return f"SELECT name {book} AND kind = '{KIND[action]}'"
