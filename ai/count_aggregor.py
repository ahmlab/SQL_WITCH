"""Count Aggregor (Act 1, GROUP BY / HAVING): a behaviour-tree brain, and its style.

Mechanic (data/guardians/count_aggregor.json): he counts forever and never says the total. His
soldiers are rows of muster, one per soldier, by company. A company with at least quorum soldiers
raises a banner; each banner shields him, and when he calls the roll his query is a GROUP BY with
HAVING COUNT(*) >= quorum, joined to company_spells, so every banner standing casts its
company's spell at the witch. The lesson is in his own query: GROUP BY turns many rows into one
per company, HAVING keeps the groups that are big enough. The witch counts the same way and
sends one soldier home (DELETE FROM muster) from each company standing exactly at quorum: the
cheapest banners to bring down. He recruits from reserves to raise them again.

Brain (ai/bt.py), a Selector tried in order each turn:
  mend      his HP is low and he can pay: Roll Call (with a chance, so he is not a clock)
  recruit   few banners stand and a company can be raised from reserves: one recruit, to the
            company one short of quorum (a new banner) or, if none, to one standing exactly at
            quorum (so one deserter no longer brings it down)
  muster    two banners or more and two MP for each: the roll call, one spell a banner
  tally     Final Tally, his own blow
  count     otherwise he counts his companies again, and says nothing
Perception: his HP and MP, and the counts the battle puts on the state (companies, banners,
reserves by company). He reads nothing else.

Must not: never import pygame; never act without a query; the Intent is gone after Express.

STATUS: behaviour tree, legal intents, style with the GROUP BY ... HAVING signature.
"""

from __future__ import annotations

import random

from ai.base import Intent, confused
from ai.bt import Action, Chance, Condition, Selector, Sequence, Tick
from magic.rules import BattleState

INTENTS = {
    "mend": Intent("mend", None, "heal"),
    "recruit": Intent("recruit", None, "write"),
    "muster": Intent("muster", "Ada", "attack"),
    "tally": Intent("tally", "Ada", "attack"),
    "count": Intent("count", None, "scry"),
}
COSTS = {"mend": 7, "tally": 6, "recruit": 0, "count": 0}
BANNER_MP = 2                     # what each banner's spell costs him at the roll call
WANT_BANNERS = 3                  # below this he recruits, when a company can be raised
WORTH_CALLING = 2                 # one banner alone hits softer than his own Final Tally
SQL = {
    "mend": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND kind = 'heal'",
    "tally": "SELECT name FROM foe_spells WHERE foe_id = {foe_id} AND name = 'Final Tally'",
    "muster": ("SELECT s.spell FROM muster m JOIN company_spells s ON s.company = m.company "
               "GROUP BY m.company HAVING COUNT(*) >= {quorum}"),
    "recruit": ("INSERT INTO muster (name, company) SELECT name, company FROM reserves "
                "WHERE company = '{company}' AND name NOT IN (SELECT name FROM muster) LIMIT 1"),
    "count": "SELECT company, COUNT(*) FROM muster GROUP BY company",
}
RUNES = {"GROUP BY", "HAVING", "JOIN", "INSERT"}
SIGNATURE = "GROUP BY"


def legal_intents(state: BattleState) -> list[Intent]:
    return list(INTENTS.values())


def raise_target(board: dict) -> str | None:
    """The company a recruit helps most: one short of quorum (a new banner), else one standing
    exactly at quorum (a cushion); only companies with reserves left. Alphabetical on ties."""
    quorum, companies, spare = board["quorum"], board["companies"], board["spare"]
    for want in (quorum - 1, quorum):
        for company in sorted(spare):
            if spare[company] > 0 and companies.get(company, 0) == want:
                return company
    return None


def _can(cost_of: str):
    return lambda b: b["mp"] >= COSTS[cost_of]


TREE = Selector(
    "root",
    Sequence("mend", Condition("low_hp", lambda b: b["hp"] < 0.35), Condition("mp", _can("mend")),
             Chance("chance", 0.6), Action("mend", INTENTS["mend"])),
    Sequence("recruit", Condition("few_banners", lambda b: b["banners"] < WANT_BANNERS),
             Condition("raisable", lambda b: raise_target(b) is not None), Chance("chance", 0.4),
             Action("recruit", INTENTS["recruit"])),
    Sequence("muster", Condition("banners", lambda b: b["banners"] >= WORTH_CALLING),
             Condition("mp", lambda b: b["mp"] >= BANNER_MP * b["banners"]),
             Action("muster", INTENTS["muster"])),
    Sequence("tally", Condition("mp", _can("tally")), Action("tally", INTENTS["tally"])),
    Action("count", INTENTS["count"]),
)


class CountAggregorBrain:
    technique = "behaviour tree"

    def __init__(self):
        self._last: dict = {}

    def decide(self, state: BattleState, rng: random.Random) -> Intent:
        if state.foe_forgets or {"foe_spells", "enemies"} & set(state.missing):
            self._last = {"technique": self.technique, "intent": "confused"}
            return confused()
        s = state.summons
        board = {"hp": state.foe.hp_ratio, "mp": state.foe.mp, "banners": s.get("banners", 0),
                 "companies": dict(s.get("companies", {})), "spare": dict(s.get("spare", {})),
                 "quorum": s.get("quorum", 3)}
        tick = Tick(board, rng)
        TREE.run(tick)
        intent = tick.intent or INTENTS["count"]
        if intent.action == "recruit":
            intent = Intent("recruit", None, "write", {"company": raise_target(board)})
        self._last = {"technique": self.technique, "mode": intent.action,
                      "sees": {k: board[k] for k in ("hp", "mp", "banners")},
                      "steps": " ".join(tick.trace), "intent": intent.action}
        return intent

    def explain(self) -> dict:
        return dict(self._last)


def render_count_aggregor(intent: Intent, state: BattleState, turn: int) -> str:
    sql = SQL.get(intent.action, SQL["count"])
    return sql.format(foe_id=state.foe_id, quorum=state.rules.get("quorum", 3),
                      company=intent.params.get("company", "Drums"))
