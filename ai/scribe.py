"""The Cursed Scribe (Act 2, UPDATE): a utility brain with softmax choice, and its style.

Mechanic (data/guardians/scribe.json): stone decrees state wrong facts, and every wrong decree
makes him stronger (his spells hit harder, the witch's hit softer). The witch must read the
archive to know what is true, then correct the decrees with UPDATE; on his turn he copies his
forgeries back from his notes (an UPDATE of his own). A single UPDATE with a subquery corrects
several rows at once, which is the lesson.

Brain: utility + softmax (Millington, "AI for Games", 5.9; the choice rule of reinforcement
learning, without the learning). Each action gets a utility from what he perceives (how many
decrees are true again, his HP, the witch's HP, his MP); the action is drawn with probability
exp(u / T) / sum exp(u / T) from the battle's rng: usually the best, sometimes not.
  rewrite   copy one forgery back (more useful the more decrees are true)
  decree    Decree of Pain (more useful the more decrees are wrong: it hits harder)
  ink       Red Ink, cheap
  seal      Wax Seal, a ward (more useful when he is hurt)
  read      look at his notes (no MP)

Must not: never import pygame; never act without a query; the Intent is gone after Express.

STATUS: utilities, softmax, legal intents, style with the UPDATE signature.
"""

from __future__ import annotations

import math
import random

from ai.base import Intent, confused
from magic.rules import BattleState

TEMPERATURE = 0.35
INTENTS = {
    "rewrite": Intent("rewrite", None, "write"),
    "decree": Intent("decree", "Ada", "attack"),
    "ink": Intent("ink", "Ada", "attack"),
    "seal": Intent("seal", None, "ward"),
    "read": Intent("read", None, "scry"),
}
COSTS = {"rewrite": 0, "decree": 6, "ink": 3, "seal": 5, "read": 0}
SQL = {
    "rewrite": ("UPDATE decrees SET value = (SELECT value FROM scribe_notes "
                "WHERE scribe_notes.id = decrees.id) WHERE id IN (SELECT d.id FROM decrees d "
                "JOIN scribe_notes n ON n.id = d.id WHERE d.value IS NOT n.value LIMIT 1)"),
    "decree": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND name = 'Decree of Pain'",
    "ink": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND name = 'Red Ink'",
    "seal": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND kind = 'ward'",
    "read": "SELECT id, value FROM scribe_notes",
}
RUNES = {"UPDATE", "WHERE", "SUBQUERY", "LIMIT", "JOIN"}
SIGNATURE = "UPDATE"


def legal_intents(state: BattleState) -> list[Intent]:
    return list(INTENTS.values())


def utilities(state: BattleState) -> dict[str, float]:
    s = state.summons
    total = max(1, s.get("decrees", 6))
    true_share = s.get("corrected", 0) / total
    wrong_share = 1 - true_share
    me, ada = state.foe, state.ada
    u = {"rewrite": 0.25 + 0.9 * true_share,
         "decree": 0.6 + 0.9 * wrong_share + (0.4 if ada.hp_ratio < 0.4 else 0),
         "ink": 0.5,
         "seal": 0.1 + (0.9 if me.hp_ratio < 0.4 else 0) - (0.5 if me.ward > 10 else 0),
         "read": 0.05}
    for action, cost in COSTS.items():
        if me.mp < cost:
            u[action] = -9.0                      # he cannot pay: never chosen
    return u


def softmax(u: dict[str, float], temperature: float = TEMPERATURE) -> dict[str, float]:
    top = max(u.values())
    weights = {a: math.exp((v - top) / temperature) for a, v in u.items()}
    total = sum(weights.values())
    return {a: w / total for a, w in weights.items()}


class ScribeBrain:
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
        self._last = {"technique": self.technique,
                      "utilities": ", ".join(f"{a} {u[a]:.2f}" for a in actions),
                      "probabilities": {a: round(p[a], 2) for a in actions}, "intent": action}
        return INTENTS[action]

    def explain(self) -> dict:
        return dict(self._last)


def render_scribe(intent: Intent, state: BattleState, turn: int) -> str:
    return SQL.get(intent.action, SQL["read"]).format(foe_id=state.foe_id)
