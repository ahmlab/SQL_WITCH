"""The guardians of this build, in the order Ada meets them (design doc 5.2).

Each Guardian bundles what a battle needs: which foe row, Ada's level for the fight, the
brain, the SQL style, the runes the guardian can write and the one it teaches.
Never imports pygame.

STATUS: the Asterisk Slime, Sir Wherewell, the Sorting Sage, the tutorial's Training Dummy,
minor encounters, the guardians defined in data/guardians.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable

from ai.dummy import DummyBrain, render_dummy
from ai.fsm import SlimeBrain
from ai.knight import ACTION_SPELLS, KnightBrain
from ai.pressure import PRESSURE, PressureBrain, pressure_style
from ai.scripted import ScriptBrain, encounters, scripted_style
from ai.styles import (KNIGHT_RUNES, KNIGHT_SIGNATURE, SLIME_RUNES, SLIME_SIGNATURE,
                       render_knight, render_slime)


@dataclass(frozen=True)
class Guardian:
    key: str
    foe_id: int
    level: int                                   # Ada's level in this fight (data/levels.csv)
    runes: frozenset[str]                        # what the guardian can write
    signature: str                               # the rune the Invitation hands to Ada
    ada_runes: frozenset[str]                    # what Ada already knows when it starts
    style: Callable
    make_brain: Callable                         # (sqlite connection) -> brain
    script: str = "intro"                        # where its arrival scene is (data/story)
    tables: dict = field(default_factory=dict)   # its fight's own tables (data/guardians)
    rules: dict = field(default_factory=dict)    # its fight's own rules (data/guardians)
    weakness_locked: bool = False                # a hex on its weakness is refused
    concept: str = ""
    truth: dict | None = None                    # what a time-locked fight's backup holds
    views: dict = field(default_factory=dict)    # its fight's own views (name -> SELECT)
    tasks: list = field(default_factory=list)    # the Automaton's trial: one request a round
    other_rows: list = field(default_factory=list)   # SQL that makes a copy with other data: a
                                                 # trial's answer must be right there too


def _slime_brain(conn) -> SlimeBrain:
    cheapest = conn.execute("SELECT MIN(mp_cost) FROM foe_spells WHERE foe_id = 1").fetchone()[0]
    return SlimeBrain({"splat": cheapest, "careful": cheapest})


def _knight_brain(conn) -> KnightBrain:
    costs = {}
    for action, spell in ACTION_SPELLS.items():
        row = conn.execute("SELECT mp_cost FROM foe_spells WHERE foe_id = 2 AND name = ?",
                           (spell,)).fetchone()
        if row:
            costs[action] = row[0]
    return KnightBrain(costs)


def _pressured(guardian: Guardian) -> Guardian:
    """Wrap a guardian's brain and style with its pressure move, if data/pressure.json has
    one for it (prompt 08 §3)."""
    spec = PRESSURE.get(guardian.key)
    if spec is None:
        return guardian
    make = guardian.make_brain
    return replace(guardian, style=pressure_style(spec, guardian.style),
                   make_brain=lambda conn: PressureBrain(make(conn), spec))


GUARDIANS = {
    "slime": Guardian("slime", 1, 1, frozenset(SLIME_RUNES), SLIME_SIGNATURE, frozenset(),
                      render_slime, _slime_brain),
    "knight": Guardian("knight", 2, 2, frozenset(KNIGHT_RUNES), KNIGHT_SIGNATURE,
                       frozenset({"LIMIT"}), render_knight, _knight_brain),
    # The tutorial's partner. It teaches no rune (an empty signature never matches a query's
    # runes), so Ada leaves the tutorial knowing exactly what she knew before.
    "dummy": Guardian("dummy", 3, 1, frozenset(), "", frozenset(), render_dummy,
                      lambda conn: DummyBrain()),
}
GUARDIANS = {key: _pressured(g) for key, g in GUARDIANS.items()}


def _duels() -> dict:
    """The lesson duels' own rules (data/duels.json): the first two fights' page and shields."""
    import json
    from magic.db import DATA_DIR
    with open(DATA_DIR / "duels.json", encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


DUELS = _duels()
GUARDIANS.update({key: replace(GUARDIANS[key], rules=dict(rules))
                  for key, rules in DUELS.items()})


FIGHT_RULES = ("page_cycle", "fit_shield", "tactical_hp", "disorder_shield", "whim", "twin_ward", "banner_shield", "quorum",
               "lich_ward", "relevance_ward", "shield_per_minion", "minions_strike",
               "allies_fight", "decree_buff", "clutter_shield", "keepsake_penalty",
               "clutter_power", "fortress_shield", "fortress_view", "time_lock",
               "paradox_damage", "paradox_mp", "rewrite_rows", "backup_table",
               "fallback_table", "trial", "corrections_to_win", "by_hand_to_win",
               "doubt_drift")    # encounter rules the battle reads as fight rules


def _encounter(e: dict) -> Guardian:
    pattern = e["pattern"]
    # A rule that shapes the whole fight (a moth that hides from an unsorted page) is a fight
    # rule, like a guardian's; the page rules (overflow_heals, ...) stay encounter rules.
    fight = {k: v for k, v in e.get("rules", {}).items() if k in FIGHT_RULES}
    return Guardian(e["id"], e["foe_id"], e.get("level", 1), frozenset(), "", frozenset(),
                    scripted_style(pattern), lambda conn: ScriptBrain(pattern),
                    tables=e.get("tables", {}), rules=fight, views=e.get("views", {}),
                    truth=e.get("truth"), tasks=e.get("tasks", []), other_rows=e.get("other_rows", []))


def _act2() -> dict[str, Guardian]:
    """Guardians defined in data/guardians/*.json, with their brain and style from ai/."""
    import json
    from ai import (architect, automaton, chronomancer, count_aggregor, gravedigger, hoarder,
                    nested_lich, null, scribe, sorting_sage, twin_archivists)
    from magic.db import DATA_DIR
    minds = {"gravedigger": (lambda conn: gravedigger.GravediggerBrain(),
                             gravedigger.render_gravedigger, gravedigger.RUNES,
                             gravedigger.SIGNATURE),
             "scribe": (lambda conn: scribe.ScribeBrain(), scribe.render_scribe, scribe.RUNES,
                        scribe.SIGNATURE),
             "hoarder": (lambda conn: hoarder.HoarderBrain(), hoarder.render_hoarder,
                         hoarder.RUNES, hoarder.SIGNATURE),
             "chronomancer": (lambda conn: chronomancer.ChronomancerBrain(),
                              chronomancer.render_chronomancer, chronomancer.RUNES,
                              chronomancer.SIGNATURE),
             "architect": (lambda conn: architect.ArchitectBrain(), architect.render_architect,
                           architect.RUNES, architect.SIGNATURE),
             "automaton": (lambda conn: automaton.AutomatonBrain(), automaton.render_automaton,
                           automaton.RUNES, automaton.SIGNATURE),
             "null": (lambda conn: null.NullBrain(), null.render_null, null.RUNES,
                      null.SIGNATURE),
             "sorting_sage": (lambda conn: sorting_sage.SortingSageBrain(),
                              sorting_sage.render_sorting_sage, sorting_sage.RUNES,
                              sorting_sage.SIGNATURE),
             "twin_archivists": (lambda conn: twin_archivists.TwinArchivistsBrain(),
                                 twin_archivists.render_twin_archivists, twin_archivists.RUNES,
                                 twin_archivists.SIGNATURE),
             "count_aggregor": (lambda conn: count_aggregor.CountAggregorBrain(),
                                count_aggregor.render_count_aggregor, count_aggregor.RUNES,
                                count_aggregor.SIGNATURE),
             "nested_lich": (lambda conn: nested_lich.NestedLichBrain(),
                             nested_lich.render_nested_lich, nested_lich.RUNES,
                             nested_lich.SIGNATURE)}
    out = {}
    for path in sorted((DATA_DIR / "guardians").glob("*.json")):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        make, style, runes, signature = minds[d["key"]]
        out[d["key"]] = Guardian(d["key"], d["foe_id"], d["level"], frozenset(runes), signature,
                                 frozenset(d.get("ada_runes", [])), style, make,
                                 d.get("script", "intro"), d.get("tables", {}), d.get("rules", {}),
                                 d.get("weakness_locked", False), d.get("concept", ""),
                                 d.get("truth"), d.get("views", {}), d.get("tasks", []),
                                 d.get("other_rows", []))
    return out


DATA_GUARDIANS = _act2()
GUARDIANS.update(DATA_GUARDIANS)
ENCOUNTERS = encounters()                    # minor encounters fight like guardians
GUARDIANS.update({key: _encounter(e) for key, e in ENCOUNTERS.items()})
# The story's fights, in map order (the dummy is not one of them). Act 2's four middle regions
# are picked in any order (data/regions.json: two, then the other two); the map decides which
# comes next, so ORDER is the order of the save and the level shown, not a fixed road there.
ORDER = ["slime", "knight", "sorting_sage", "twin_archivists", "count_aggregor",
         "nested_lich", "gravedigger", "scribe", "hoarder", "architect", "chronomancer",
         "automaton", "null"]
ACT2 = [key for key in DATA_GUARDIANS if key not in ORDER]   # playable with --start only


def next_guardian(key: str, beaten=()) -> str | None:
    """The story's next fight after `key`: the first unbeaten guardian of its branch group
    (data/regions.json: Act 2's four towns, picked in any order), else the first unbeaten one
    after it in ORDER, or None at the end of the road. Earlier guardians outside the group
    count as done (a story begun with --start skips them)."""
    done = set(beaten) | {key}
    group = BRANCHES.get(key, ())
    waiting = [g for g in ORDER if g in group and g not in done]
    if waiting:
        return waiting[0]
    return next((g for g in ORDER[ORDER.index(key) + 1:] if g not in done), None)


def _branches() -> dict[str, tuple[str, ...]]:
    """Each guardian of a branch group, with every guardian of its group."""
    import json
    from magic.db import DATA_DIR
    with open(DATA_DIR / "regions.json", encoding="utf-8") as f:
        regions = json.load(f)["regions"]
    groups: dict[str, list[str]] = {}
    for r in regions:
        if r.get("group") and r.get("guardian"):
            groups.setdefault(r["group"], []).append(r["guardian"])
    return {g: tuple(members) for members in groups.values() for g in members}


BRANCHES = _branches()
