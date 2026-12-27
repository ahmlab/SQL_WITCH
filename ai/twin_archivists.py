"""The Twin Archivists (Act 1, JOIN): an expectimax brain, and its style.

Mechanic (data/guardians/twin_archivists.json): one guardian in two halves. Una keeps a code for
every element (una_ledger); Ivo keeps the code that is open today (ivo_ledger), among codes that
have no partner in Una's ledger at all. Only the element both ledgers agree on, una_ledger JOIN
ivo_ledger ON the code, passes their twin ward; every other spell hits for a share of its power.
So the witch joins the two ledgers (one look, or one cast that joins her spells to both), and
when the twins renumber the open code she must join them again. Every move of theirs is itself a
JOIN of their book with twin_moves on the spell's name: the lesson, cast at her.

Brain: expectimax (Russell and Norvig, 5.5). Its own move is a max node; the witch's reply is a
chance node with two outcomes: she casts in the open element (a full-power page) or not (a
warded one). How likely she is to find it is what it perceives: if her last page was joined,
she will likely find it again, unless the open code is renumbered. Each move is scored by the
damage it deals or heals or wards, minus the damage the witch is expected to deal back, weighted
more as its HP falls. The best expected value wins (no randomness in the choice); only the new
code of a renumbering is drawn from the battle's rng.
  strike    Cross Reference (cheap)
  verdict   Twin Verdict (its strongest)
  mend      Footnote Mend, a heal
  shelf     Shared Shelf, a ward
  renumber  UPDATE ivo_ledger: a new open code (her joined page goes stale)

Must not: never import pygame; never act without a query; the Intent is gone after Express.

STATUS: expectimax over its move and her reply, legal intents, style with the JOIN signature.
"""

from __future__ import annotations

import random

from ai.base import Intent, confused
from magic.rules import BattleState

CODES = {"A1": "Fire", "B4": "Tide", "C2": "Nature", "D7": "Storm", "E3": "Earth",
         "F5": "Frost", "G8": "Wind", "H6": "Light", "J9": "Shadow"}
MOVES = {"strike": "Cross Reference", "verdict": "Twin Verdict", "mend": "Footnote Mend",
         "shelf": "Shared Shelf"}
POWER = {"strike": 19, "verdict": 36, "mend": 41, "shelf": 24, "renumber": 0}
COSTS = {"strike": 3, "verdict": 8, "mend": 7, "shelf": 5, "renumber": 3}
HER_PAGE = 60          # what a full-power page of hers is expected to do (a guess it never sees)
FIND = {"joined": 0.85, "fresh": 0.25, "unknown": 0.45}   # P(her page is in the open element)
RUNES = {"JOIN", "WHERE", "UPDATE"}
SIGNATURE = "JOIN"


def legal_intents(state: BattleState) -> list[Intent]:
    return [Intent(m, "Ada" if m in ("strike", "verdict") else None,
                   "attack" if m in ("strike", "verdict") else "write" if m == "renumber"
                   else "heal" if m == "mend" else "ward") for m in POWER]


def chance(state: BattleState, move: str) -> float:
    """P(the witch's next page passes the ward), after this move."""
    s = state.summons
    if move == "renumber":
        # A page that joins the ledgers itself follows the new code: renumbering cannot fool it.
        return FIND["joined"] if s.get("join_cast") else FIND["fresh"]
    if s.get("joined"):
        return FIND["joined"]
    return FIND["unknown"]


def values(state: BattleState) -> dict[str, float]:
    """The expected value of each move: a max node over its moves, a chance node over hers."""
    me, ada = state.foe, state.ada
    ward_share = float(state.rules.get("twin_ward", 0.3))
    fear = 1.0 + (1.5 if me.hp_ratio < 0.4 else 0.0)      # the lower its HP, the more it counts
    out = {}
    for move, power in POWER.items():
        if me.mp < COSTS[move]:
            out[move] = float("-inf")                      # it cannot pay: never chosen
            continue
        gain = {"strike": power, "verdict": power * (1.3 if ada.hp_ratio < 0.4 else 1.0),
                "mend": min(power, me.max_hp - me.hp) * (1.4 if me.hp_ratio < 0.5 else 0.3),
                "shelf": power * (0.8 if me.ward < 10 else 0.1), "renumber": 4.0}[move]
        p = chance(state, move)
        expected_hit = p * HER_PAGE + (1 - p) * HER_PAGE * ward_share
        if move == "shelf":
            expected_hit = max(0.0, expected_hit - power)
        out[move] = gain - fear * expected_hit * 0.5 - COSTS[move] * 0.5
    return out


def new_code(state: BattleState, rng: random.Random) -> str:
    """A code other than today's: drawn from the battle's rng (the only chance in its turn)."""
    today = set(state.summons.get("open", []))
    options = sorted(c for c, e in CODES.items() if e not in today)
    return rng.choice(options)


class TwinArchivistsBrain:
    technique = "expectimax"

    def __init__(self):
        self._last: dict = {}

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        v = values(state)
        move = max(sorted(v), key=lambda m: v[m])
        if state.summons.get("stale") and v["renumber"] != float("-inf"):
            move = "renumber"                  # she has answered this code twice: ask another
        params = {"code": new_code(state, rng)} if move == "renumber" else {}
        shown = {m: (round(x, 1) if x != float("-inf") else "-") for m, x in v.items()}
        self._last = {"technique": self.technique, "values": shown, "intent": move,
                      "mode": "renumbering" if move == "renumber" else "joined"}
        kind = {"strike": "attack", "verdict": "attack", "mend": "heal", "shelf": "ward",
                "renumber": "write"}[move]
        return Intent(move, "Ada" if kind == "attack" else None, kind, params)

    def explain(self) -> dict:
        return dict(self._last)


def render_twin_archivists(intent: Intent, state: BattleState, turn: int) -> str:
    """Its query: a JOIN of its book with twin_moves, or the UPDATE that renumbers the code."""
    if intent.action == "renumber":
        code = intent.params.get("code", "A1")
        return f"UPDATE ivo_ledger SET code = '{code}' WHERE note = 'today'"
    move = intent.action if intent.action in MOVES else "strike"
    return (f"SELECT f.name FROM foe_spells f JOIN twin_moves m ON m.spell = f.name "
            f"WHERE f.foe_id = {state.foe_id} AND m.move = '{move}'")
