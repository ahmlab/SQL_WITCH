"""The Automaton as a foe (Act 3, its trial): the drifting generator, turned on itself.

Mechanic (data/guardians/automaton.json): it cannot be hurt. Every round the witch has a task;
she may ask it for a draft (F9) or write by hand. The trial is won by catching its drift
(three corrected drafts), or slowly, by hand. On its own turn it drafts its attack with the
same generator, and its own drift shows: an off-by-one comparison that selects nothing, a turn
spent staring at an empty page. "I am very fast. I am sometimes very fast in the wrong direction."

Brain: the generator itself (magic/automaton.py): a request for its strongest spell, drafted
with its own drift rate from the battle's rng. The draft is the Intent's SQL; after Express only
the query counts, like every guardian's.

Must not: never import pygame; never act without a query; never produce forbidden SQL.

STATUS: brain, style, legal intents.
"""

from __future__ import annotations

import random

from ai.base import Intent, confused
from magic.rules import BattleState

INTENTS = {"strike": Intent("strike", "Ada", "attack"),
           "drift": Intent("drift", "Ada", "attack"),
           "steam": Intent("steam", "Ada", "attack")}
RUNES = {"WHERE", "LIMIT", "ORDER BY", "JOIN"}
SIGNATURE = ""


def legal_intents(state: BattleState) -> list[Intent]:
    return list(INTENTS.values())


class AutomatonBrain:
    technique = "the drifting generator"

    def __init__(self, drift: float = 0.3):
        self.drift = drift
        self._last: dict = {}

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        drifted = rng.random() < state.rules.get("own_drift", self.drift)
        action = "drift" if drifted else ("strike" if state.foe.mp >= 4 else "steam")
        self._last = {"technique": self.technique, "drift": drifted, "intent": action}
        return INTENTS[action]

    def explain(self) -> dict:
        return dict(self._last)


def render_automaton(intent: Intent, state: BattleState, turn: int) -> str:
    foe, top = state.foe_id, state.rules.get("strike_power", 22)
    if intent.action == "drift":           # it asked for power >= top and wrote power > top
        return f"SELECT name FROM foe_spells WHERE foe_id = {foe} AND power > {top} LIMIT 1"
    if intent.action == "steam":
        return f"SELECT name FROM foe_spells WHERE foe_id = {foe} AND power < {top} LIMIT 1"
    return f"SELECT name FROM foe_spells WHERE foe_id = {foe} AND power >= {top} LIMIT 1"
