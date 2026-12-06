"""The Sorting Sage and the Scattered Library (Act 1, ORDER BY): whim, brain, trick,
encounters, puzzles, the road, balance."""

import random

import pytest

from ai.base import RandomBrain
from ai.roster import ENCOUNTERS, ORDER
from ai.sorting_sage import (INTENTS, WHIM, SortingSageBrain, legal_intents,
                             render_sorting_sage, softmax, utilities)
from magic import guard, practice, shelves, worldmap
from magic.battle import Battle
from sim.bots import attack_only, competent, play, win_rate

SPIKE = "SELECT name FROM spells WHERE name = 'Glacial Spike'"


# ------------------------------------------------------------------ reading the order

@pytest.mark.parametrize("sql, order", [
    ("SELECT name FROM spells ORDER BY power DESC LIMIT 2", ("power", "DESC")),
    ("SELECT name FROM spells ORDER BY power", ("power", "ASC")),
    ("SELECT s.name FROM spells s ORDER BY s.mp_cost ASC", ("mp_cost", "ASC")),
    ("SELECT name FROM spells ORDER BY name COLLATE NOCASE DESC", ("name", "DESC")),
    ("WITH a AS (SELECT * FROM spells) SELECT name FROM a ORDER BY power", ("power", "ASC")),
    ("SELECT name FROM spells", None),
    ("SELECT name FROM (SELECT name, power FROM spells ORDER BY power)", None),  # inner only
    ("SELECT name FROM spells ORDER BY 1", None),
    ("this is not sql", None),
])
def test_the_order_is_read_from_the_query_itself(sql, order):
    assert shelves.order_of(sql) == order


def test_a_whim_is_a_column_and_a_direction_and_any_takes_any_order():
    assert shelves.matches("SELECT name FROM spells ORDER BY power DESC", "power DESC")
    assert not shelves.matches("SELECT name FROM spells ORDER BY power", "power DESC")
    assert not shelves.matches("SELECT name FROM spells ORDER BY mp_cost DESC", "power DESC")
    assert shelves.matches("SELECT name FROM spells ORDER BY name", "any")
    assert not shelves.matches("SELECT name FROM spells LIMIT 1", "any")


# ------------------------------------------------------------------ the fight

def sage(seed=1, **kw) -> Battle:
    b = Battle(seed=seed, guardian="sorting_sage", **kw)
    while b.whose_turn == "foe":
        b.foe_act()
    return b


def test_the_sage_opens_and_its_whim_is_the_order_of_its_last_query():
    b = sage()
    last = b.state.foe_book[-1]
    assert "ORDER BY" in last
    assert b.state.summons["whim"] == shelves.text(shelves.order_of(last))
    assert b.state.shield == pytest.approx(0.35)


def test_a_page_in_its_order_hits_fully_and_out_of_order_hits_for_a_share():
    sorted_, unsorted = sage(seed=4), sage(seed=4)
    whim = sorted_.state.summons["whim"]
    a = sorted_.ada_cast(f"{SPIKE} ORDER BY {whim}")
    b = unsorted.ada_cast(SPIKE)
    assert a.events[0] == ("in_order", whim)
    assert b.events[0] == ("out_of_order", whim, 35)
    hit = lambda r: next(e[5] for e in r.events if e[0] == "cast")
    assert hit(b) == pytest.approx(hit(a) * 0.35, abs=1.5)
    assert sorted_.obeyed and not unsorted.obeyed and unsorted.unordered == 1


def test_a_look_or_a_heal_is_not_judged_by_order():
    b = sage()
    r = b.ada_cast("SELECT name, weakness FROM enemies")
    assert not any(e[0] in ("in_order", "out_of_order") for e in r.events)


def test_an_index_on_spells_catalogues_every_whim_and_is_a_trick():
    b = sage()
    r = b.ada_cast("CREATE INDEX shelf_order ON spells(power)")
    assert [t.id for t in r.tricks] == ["catalogue"]
    assert b.state.summons["catalogued"] and b.state.shield == 1.0
    while b.whose_turn == "foe":
        b.foe_act()
    assert b.in_order(SPIKE)                      # any page, in any order, now hits fully


# ------------------------------------------------------------------ the brain

@pytest.mark.parametrize("action", sorted(INTENTS))
def test_every_sage_query_passes_the_guard_and_writes_its_whim(action):
    b = sage()
    sql = render_sorting_sage(INTENTS[action], b.state, 1)
    guard.inspect(sql)
    assert shelves.text(shelves.order_of(sql)) == WHIM[action]
    rows = b.conn.execute(sql).fetchall()
    assert len(rows) == 1                         # one spell, chosen by the order


def test_each_whim_picks_a_different_attack():
    b = sage()
    picked = {b.conn.execute(render_sorting_sage(INTENTS[a], b.state, 1)).fetchone()[0]
              for a in ("storm", "cut", "flurry", "slam")}
    assert len(picked) == 4


def test_an_obeyed_whim_bores_it_so_it_changes_its_mind():
    b = sage()
    b.state.summons = dict(b.state.summons, whim="power DESC", obeyed=False)
    before = softmax(utilities(b.state))["storm"]
    b.state.summons["obeyed"] = True
    assert softmax(utilities(b.state))["storm"] < before


def test_softmax_prefers_the_best_but_not_always():
    b = sage()
    p = softmax(utilities(b.state))
    assert abs(sum(p.values()) - 1) < 1e-9 and max(p.values()) < 1.0
    seen = {SortingSageBrain().decide(b.state, random.Random(s)).action for s in range(60)}
    assert len(seen) >= 3 and seen <= {i.action for i in legal_intents(None)}


def test_it_never_chooses_what_it_cannot_pay_for():
    b = sage()
    b.state.foe.mp = 3
    u = utilities(b.state)
    assert u["storm"] < -5 and u["rebind"] < -5 and u["cut"] > -5


def test_the_brain_beats_a_random_brain():
    def wins(make):
        return sum(play("sorting_sage", competent(), seed, brain=make()).winner == "foe"
                   for seed in range(30))
    assert wins(SortingSageBrain) >= wins(lambda: RandomBrain(legal_intents))


# ------------------------------------------------------------------ balance

def test_the_concept_is_required_and_the_fight_is_winnable():
    """A quick look (40 fights): the band test with 200 is slow."""
    assert 0.5 <= win_rate("sorting_sage", "competent", range(40)) <= 0.9
    assert win_rate("sorting_sage", "attack_only", range(20)) < 0.40


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    assert 0.60 <= win_rate("sorting_sage", "competent", range(200)) <= 0.75
    assert win_rate("sorting_sage", "attack_only", range(100)) < 0.40


# ------------------------------------------------------------------ the road and its practice

def test_the_library_is_on_the_road_after_the_keep():
    assert ORDER.index("sorting_sage") == ORDER.index("knight") + 1
    assert worldmap.REGIONS["library"]["built"]
    from save.state import GameState
    state = GameState(at="sorting_sage")
    state.beaten = ["slime", "knight"]
    assert worldmap.next_region(state) == "library"


@pytest.mark.parametrize("encounter, sorted_sql", [
    ("hiding_moth", "SELECT name FROM spells WHERE name = 'Glacial Spike' ORDER BY power"),
    ("shelf_imp", "SELECT name FROM spells WHERE name = 'Glacial Spike' ORDER BY name"),
])
def test_the_librarys_encounters_need_a_sorted_page(encounter, sorted_sql):
    e = ENCOUNTERS[encounter]
    assert e["concept"] == "ORDER BY"

    def first_hit(sql):
        b = Battle(seed=1, guardian=encounter, foe_opens=False, max_rounds=e["rounds"],
                   rules_of=e["rules"], inventory={})
        r = b.ada_cast(sql)
        return next(ev[5] for ev in r.events if ev[0] == "cast")
    assert first_hit(sorted_sql) > first_hit(SPIKE)
    won = sum(play(encounter, competent(), s, foe_opens=False, max_rounds=e["rounds"],
                   rules_of=e["rules"], inventory={}).winner == "ada" for s in range(10))
    fled = sum(play(encounter, attack_only(), s, foe_opens=False, max_rounds=e["rounds"],
                    rules_of=e["rules"], inventory={}).winner == "fled" for s in range(10))
    assert won == 10 and fled == 10


def test_the_librarys_puzzles_judge_the_order_not_just_the_rows():
    puzzles = {p.id: p for p in practice.load("library")}
    assert "library_shelves" in puzzles
    for p in puzzles.values():
        cols, rows = p.expected()
        assert practice.judge(p, cols, rows)
    cats = puzzles["library_cats"]
    conn = cats.connect()
    wrong = conn.execute("SELECT name FROM cats ORDER BY age").fetchall()     # youngest first
    right = conn.execute("SELECT name FROM cats ORDER BY age DESC").fetchall()
    assert not practice.judge(cats, ["name"], wrong)
    assert practice.judge(cats, ["name"], right)


def test_the_story_has_the_sages_scenes_and_sams_third_letter():
    from story.script import get
    nodes = get("act1").nodes
    assert {"sorting_sage_intro", "sorting_sage_victory", "sorting_sage_defeat"} <= set(nodes)
    from story.scenes import legacy
    assert legacy()["sorting_sage_victory"]
    assert "letter_3" in get("letters").nodes


def test_the_advice_sorts_its_attack_the_sages_way():
    from magic.advisor import advise
    from sim.bots import first_attempt_satchel
    b = sage(seed=3, inventory=first_attempt_satchel("sorting_sage"))
    b.ada_cast("SELECT name, weakness FROM enemies")
    a = advise(b)
    assert a.rule == "attack" and a.sql.endswith(f"ORDER BY {b.state.summons['whim']}")
    assert b.in_order(a.sql)
