"""NULL, the Voice of Doubt (the finale): an N-gram player model, and its style.

Mechanic (data/guardians/null.json): NULL has hidden the truth in a column of NULLs. Each round
the witch reveals one row (COALESCE(value, echo)), best by directing the Automaton and reading
its draft. NULL cannot be hurt; it doubts. Its N-gram (ai/ngram.py), trained on the run's whole
log, predicts the technique signature she will type next; a hand-typed query it predicted is
reflected. It cannot predict a well-directed request.

Brain: the N-gram's confidence decides. Confident it knows her next move: it waits for it
(silence: a look, its reflection is set). Unsure: it strikes with Doubt, or the Blank Wave.
The prediction is put on the state (summons["predicted"]) for the battle's reflection rule.

Must not: never import pygame; never act without a query; the Intent is gone after Express.

STATUS: N-gram brain, legal intents, style.
"""

from __future__ import annotations

import random

from ai.base import Intent, confused
from ai.ngram import NGram
from magic.rules import BattleState

CONFIDENT = 0.5
INTENTS = {"doubt": Intent("doubt", "Ada", "attack"),
           "wave": Intent("wave", "Ada", "attack"),
           "silence": Intent("silence", None, "scry")}
RUNES = {"UPDATE", "WHERE", "IS NULL", "SUBQUERY"}
SIGNATURE = ""


def legal_intents(state: BattleState) -> list[Intent]:
    return list(INTENTS.values())


class NullBrain:
    technique = "N-gram player model"

    def __init__(self, history: list[str] | None = None):
        self.model = NGram(3).train(history or [])
        self.seen = 0
        self._last: dict = {}

    def observe(self, state: BattleState) -> None:
        from ai.ngram import signature
        for cast in state.ada_casts[self.seen:]:
            self.model.add(signature(cast.runes))
        self.seen = len(state.ada_casts)

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        self.observe(state)
        guess, p = self.model.predict()
        if p >= CONFIDENT and rng.random() < 0.5:
            action = "silence"                     # it knows what she will type: it waits
        else:
            action = "doubt" if state.foe.mp >= 5 and rng.random() < 0.6 else "wave"
        self._last = {"technique": self.technique, "predicts": guess, "confidence": round(p, 2),
                      "intent": action}
        self.prediction = guess
        return INTENTS[action]

    def explain(self) -> dict:
        return dict(self._last)


def render_null(intent: Intent, state: BattleState, turn: int) -> str:
    foe = state.foe_id
    if intent.action == "silence":
        return "SELECT name FROM sea WHERE value IS NULL"
    name = "Doubt" if intent.action == "doubt" else "Blank Wave"
    return f"SELECT name FROM foe_spells WHERE foe_id = {foe} AND name = '{name}'"
