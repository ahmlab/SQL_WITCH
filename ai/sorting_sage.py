"""The Sorting Sage (Act 1, ORDER BY): a utility brain with softmax choice, and its style.

Mechanic (data/guardians/sorting_sage.json, magic/shelves.py): the Sage sorts everything by
whatever pleases it that day, and its whim is the ORDER BY of its own last query. A page that
reaches it sorted its way hits fully; any other page is read out of order and hits for a share
of its power. So the witch reads its book, and ends her query with the same ORDER BY: the
column and the direction. Every whim of the Sage's also picks a different spell from its own
book (power DESC its strongest, power ASC its weakest, mp_cost ASC its cheapest, name ASC the
first in the alphabet): the order of a query decides which row LIMIT keeps, which is the lesson.

Brain: utility + softmax (Millington, "AI for Games", 5.9), like the Cursed Scribe's. Each
action gets a utility from what it perceives (its HP and MP, the witch's HP, its current whim,
whether her last page obeyed that whim); the action is drawn with probability
exp(u / T) / sum exp(u / T) from the battle's rng. When she obeys a whim the Sage grows bored
of it: actions in the same order lose utility, so it changes its mind, and she must read again.
  storm     Index Storm, ORDER BY power DESC (its strongest; the more useful the lower her HP)
  cut       Paper Cut, ORDER BY power ASC
  flurry    Footnote Flurry, ORDER BY mp_cost ASC (cheap)
  slam      Bookend Slam, ORDER BY name ASC
  hush      Hush, a ward, ORDER BY name DESC (more useful when it is hurt)
  rebind    Rebinding, a heal, ORDER BY mp_cost DESC (when it is badly hurt)

Must not: never import pygame; never act without a query; the Intent is gone after Express.

STATUS: utilities, softmax, whims, style with the ORDER BY signature.
"""

from __future__ import annotations

import math
import random

from ai.base import Intent, confused
from magic.rules import BattleState

TEMPERATURE = 0.3
BORED = 0.9            # how much an obeyed whim loses: she caught it, so it changes its mind
INTENTS = {
    "storm": Intent("storm", "Ada", "attack"),
    "cut": Intent("cut", "Ada", "attack"),
    "flurry": Intent("flurry", "Ada", "attack"),
    "slam": Intent("slam", "Ada", "attack"),
    "hush": Intent("hush", None, "ward"),
    "rebind": Intent("rebind", None, "heal"),
}
WHIM = {"storm": "power DESC", "cut": "power ASC", "flurry": "mp_cost ASC", "slam": "name ASC",
        "hush": "name DESC", "rebind": "mp_cost DESC"}
KIND = {"storm": "attack", "cut": "attack", "flurry": "attack", "slam": "attack",
        "hush": "ward", "rebind": "heal"}
COSTS = {"storm": 9, "cut": 3, "flurry": 2, "slam": 6, "hush": 4, "rebind": 7}
RUNES = {"ORDER BY", "WHERE", "LIMIT"}
SIGNATURE = "ORDER BY"


def legal_intents(state: BattleState) -> list[Intent]:
    return list(INTENTS.values())


def utilities(state: BattleState) -> dict[str, float]:
    me, ada = state.foe, state.ada
    s = state.summons
    u = {"storm": 0.55 + (0.6 if ada.hp_ratio < 0.4 else 0),
         "cut": 0.45,
         "flurry": 0.45 + (0.4 if me.mp < 12 else 0),
         "slam": 0.55,
         "hush": 0.05 + (0.7 if me.hp_ratio < 0.5 else 0) - (0.6 if me.ward > 10 else 0),
         "rebind": -0.2 + (1.1 if me.hp_ratio < 0.3 else 0)}
    if s.get("obeyed"):
        for action, whim in WHIM.items():
            if whim == s.get("whim"):
                u[action] -= BORED              # caught: it changes its mind
    for action, cost in COSTS.items():
        if me.mp < cost:
            u[action] = -9.0                    # it cannot pay: never chosen
    return u


def softmax(u: dict[str, float], temperature: float = TEMPERATURE) -> dict[str, float]:
    top = max(u.values())
    weights = {a: math.exp((v - top) / temperature) for a, v in u.items()}
    total = sum(weights.values())
    return {a: w / total for a, w in weights.items()}


class SortingSageBrain:
    technique = "utility + softmax"

    def __init__(self):
        self._last: dict = {}

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        u = utilities(state)
        p = softmax(u)
        actions = sorted(p)
        action = rng.choices(actions, [p[a] for a in actions])[0]
        self._last = {"technique": self.technique, "mode": WHIM[action],
                      "utilities": ", ".join(f"{a} {u[a]:.2f}" for a in actions),
                      "probabilities": {a: round(p[a], 2) for a in actions}, "intent": action}
        return INTENTS[action]

    def explain(self) -> dict:
        return dict(self._last)


def render_sorting_sage(intent: Intent, state: BattleState, turn: int) -> str:
    """Its query: one row of its own book, chosen by the order it likes today."""
    action = intent.action if intent.action in WHIM else "slam"
    return (f"SELECT name FROM foe_spells WHERE foe_id = {state.foe_id} "
            f"AND kind = '{KIND[action]}' ORDER BY {WHIM[action]} LIMIT 1")
