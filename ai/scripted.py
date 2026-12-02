"""Scripted foes for minor encounters (prompt 08 §4): a fixed list of queries, one per turn.

How it works: an encounter's data (data/encounters/*.json) lists the SQL its foe casts, in
order; ScriptBrain decides "the next line" and the style writes that line, so the foe takes
real turns through the same pipeline as every guardian. Minor encounters are short lessons,
not opponents to outthink: their danger is in the rules the data gives them (overflow heals
them, overflow hurts the witch), which reward the technique they are built around.

Must not: never import pygame; never touch the battle's rng (a scripted foe has no dice).

STATUS: ScriptBrain, its style, encounter loading.
"""

from __future__ import annotations

import json
import random

from ai.base import Intent, confused
from magic.db import DATA_DIR
from magic.rules import BattleState

ENCOUNTER_DIR = DATA_DIR / "encounters"


class ScriptBrain:
    technique = "scripted (a minor encounter)"

    def __init__(self, pattern: list[str]):
        self.pattern = pattern
        self.turn = 0
        self._last: dict = {}

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        line = self.turn % len(self.pattern)
        self.turn += 1
        self._last = {"technique": self.technique, "intent": f"line {line + 1}"}
        return Intent("line", "Ada", "attack", {"line": line})

    def explain(self) -> dict:
        return dict(self._last)


def scripted_style(pattern: list[str]):
    def render(intent: Intent, state: BattleState, turn: int) -> str:
        return pattern[intent.params.get("line", 0) % len(pattern)].format(foe_id=state.foe_id)
    return render


def encounters() -> dict[str, dict]:
    """Every minor encounter, by id, with its region."""
    out = {}
    for path in sorted(ENCOUNTER_DIR.glob("*.json")):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for e in data["encounters"]:
            out[e["id"]] = dict(e, region=data["region"])
    return out
