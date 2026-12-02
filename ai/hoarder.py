"""The Hoarder (Act 2, DELETE): a state machine with a small planner, and its style.

Mechanic (data/guardians/hoarder.json): he fills `clutter` with rows from his heap, and every
row absorbs the witch's spells. She must DELETE the clutter, but with a precise WHERE: some rows
are keepsakes (Tilly's rag doll, Mab's ring), and deleting one breaks her heart. A DELETE
without a WHERE is a tragedy (the page saves her from the worst: only four rows go).

Brain: a finite-state machine (hoarding, guarding, lashing, sulking) written as a match, plus a
planner that decides *what* to hoard: it scores the heap's rows on what the witch has been doing.
If she deletes precisely (only junk goes), he hides keepsakes among the junk so a careless
DELETE costs her; if she is careless, he piles bulky junk. Then the style writes his choice as
INSERT INTO clutter ... SELECT ... FROM heap WHERE item IN (...).
  hoarding  add two rows (the planner's choice)
  guarding  Pile Up, a ward (when she has cleared a lot)
  lashing   Junk Slide (when the room is full: it hits harder with every row)
  sulking   Dust Cloud, cheap (low MP)

Must not: never import pygame; never act without a query; the Intent is gone after Express.

STATUS: FSM, hoard planner, legal intents, style with the INSERT ... SELECT and DELETE lesson.
"""

from __future__ import annotations

import random

from ai.base import Intent, confused
from magic.rules import BattleState

FULL = 8                     # clutter rows at which he starts lashing out
HOARD_ROWS = 2
INTENTS = {
    "hoard": Intent("hoard", None, "write"),
    "guard": Intent("guard", None, "ward"),
    "lash": Intent("lash", "Ada", "attack"),
    "sulk": Intent("sulk", "Ada", "attack"),
    "rest": Intent("rest", None, "scry"),
}
SQL = {
    "hoard": ("INSERT INTO clutter (item, owner, keepsake, bulk) SELECT item, owner, keepsake, "
              "bulk FROM heap WHERE item IN ({items})"),
    "guard": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND kind = 'ward'",
    "lash": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND name = 'Junk Slide'",
    "sulk": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND name = 'Dust Cloud'",
    "rest": "SELECT item, owner FROM clutter",
}
RUNES = {"INSERT", "WHERE", "DELETE", "LIMIT"}
SIGNATURE = "INSERT"         # his own book shows INSERT; the lesson he forces is DELETE


def legal_intents(state: BattleState) -> list[Intent]:
    return list(INTENTS.values())


def plan_hoard(heap: list[dict], in_room: set[str], careful: bool, rows: int = HOARD_ROWS) -> list[str]:
    """What to hoard: the heap's rows not in the room yet, scored on the witch's habits."""
    def score(r):
        if careful:                       # she deletes precisely: hide treasures in the junk
            return (r["keepsake"] * 3 + r["bulk"], r["item"])
        return (r["bulk"], r["item"])     # she is careless: pile on the bulk
    free = [r for r in heap if r["item"] not in in_room]
    return [r["item"] for r in sorted(free, key=score, reverse=True)[:rows]]


class HoarderBrain:
    technique = "FSM + hoard planner"

    def __init__(self):
        self.mode = "hoarding"
        self._last: dict = {}
        self.plan: list[str] = []

    def next_mode(self, state: BattleState, rng: random.Random) -> str:
        s = state.summons
        rows, cleared = s.get("clutter", 0), s.get("cleared_last", 0)
        match self.mode:
            case _ if state.foe.mp < 3:
                return "sulking"
            case "hoarding" if rows >= FULL:
                return "lashing"
            case "hoarding" if cleared >= 3:
                return "guarding" if rng.random() < 0.5 else "hoarding"
            case "guarding":
                return "hoarding"
            case "lashing" if rows < FULL - 2:
                return "hoarding"
            case "sulking" if state.foe.mp >= 6:
                return "hoarding"
            case _:
                return self.mode if rng.random() < 0.8 else "lashing"

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        before = self.mode
        self.mode = self.next_mode(state, rng)
        s = state.summons
        action = {"hoarding": "hoard", "guarding": "guard", "lashing": "lash",
                  "sulking": "sulk"}[self.mode]
        if action == "hoard":
            self.plan = plan_hoard(s.get("heap", []), set(s.get("items", [])),
                                   s.get("careful", False))
            # Nothing left to hoard: he still rummages in his heap (a look at an empty heap).
        self._last = {"technique": self.technique, "mode": f"{before} -> {self.mode}",
                      "plan": ", ".join(self.plan) if action == "hoard" else "-",
                      "intent": action}
        return Intent(action, INTENTS[action].target, INTENTS[action].kind,
                      {"items": list(self.plan)} if action == "hoard" else {})

    def explain(self) -> dict:
        return dict(self._last)


def render_hoarder(intent: Intent, state: BattleState, turn: int) -> str:
    if intent.action == "hoard":
        items = ", ".join("'" + i.replace("'", "''") + "'" for i in intent.params.get("items", []))
        if items:
            return SQL["hoard"].format(items=items)
        return "SELECT item, bulk FROM heap"             # rummaging in an empty heap
    return SQL.get(intent.action, SQL["rest"]).format(foe_id=state.foe_id)
