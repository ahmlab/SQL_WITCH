"""The Hoarder (prompt 09, DELETE): brain, planner, keepsakes, balance."""

import random

import pytest

from ai.base import RandomBrain
from ai.hoarder import HoarderBrain, legal_intents, plan_hoard
from magic.battle import Battle
from sim.bots import competent, play, win_rate


def battle(**kw):
    return Battle(seed=1, guardian="hoarder", foe_opens=False, **kw)


def test_clutter_absorbs_spells_and_clearing_it_lowers_the_shield():
    b = battle()
    before = b.state.shield
    b.ada_cast("DELETE FROM clutter WHERE keepsake = 0")
    assert b.state.shield > before


def test_a_precise_delete_spares_keepsakes_and_costs_mp_per_row():
    b = battle()
    hp = b.state.ada.hp
    r = b.ada_cast("DELETE FROM clutter WHERE keepsake = 0")
    assert b.state.ada.hp == hp and r.mp_spent == 4 * 2
    assert b.conn.execute("SELECT COUNT(*) FROM clutter WHERE keepsake = 1").fetchone()[0] == 2


def test_deleting_a_keepsake_hurts_and_a_delete_without_where_is_a_tragedy():
    b = battle()
    hp = b.state.ada.hp
    r = b.ada_cast("DELETE FROM clutter")
    assert any(e[0] == "keepsake_lost" for e in r.events)
    assert any(e[0] == "delete_without_where" for e in r.events)
    assert b.state.ada.hp < hp
    assert b.conn.execute("SELECT COUNT(*) FROM clutter").fetchone()[0] == 2   # the page saved two


def test_the_planner_hides_keepsakes_from_a_careful_witch_and_piles_bulk_otherwise():
    heap = [{"item": "a", "keepsake": 0, "bulk": 4}, {"item": "b", "keepsake": 1, "bulk": 1},
            {"item": "c", "keepsake": 0, "bulk": 3}, {"item": "d", "keepsake": 1, "bulk": 1}]
    assert set(plan_hoard(heap, set(), careful=True)) == {"b", "d"}
    assert plan_hoard(heap, set(), careful=False) == ["a", "c"]
    assert plan_hoard(heap, {"a", "b", "c", "d"}, careful=False) == []


def test_his_hoard_is_an_insert_select_from_the_heap():
    b = Battle(seed=1, guardian="hoarder")
    turn = b.foe_act()
    assert turn.sql.startswith("INSERT INTO clutter") and "FROM heap" in turn.sql
    assert b.state.summons["clutter"] == 8


def test_the_fsm_is_legal_and_varies():
    legal = {i.action for i in legal_intents(None)}
    seen = set()
    for seed in range(40):
        b = Battle(seed=seed, guardian="hoarder")
        b.state.summons["clutter"] = seed % 12
        b.state.summons["cleared_last"] = seed % 5
        brain = HoarderBrain()
        brain.mode = ("hoarding", "guarding", "lashing", "sulking")[seed % 4]
        b.state.foe.mp = seed % 10
        intent = brain.decide(b.state, random.Random(seed))
        assert intent.action in legal
        seen.add(intent.action)
    assert len(seen) >= 3


@pytest.mark.parametrize("damage", ["clutter", "heap", "foe_spells"])
def test_the_brain_survives_a_damaged_world(damage):
    b = Battle(seed=2, guardian="hoarder")
    b.conn.execute(f"DROP TABLE {damage}")
    if damage == "foe_spells":
        b.state.missing = ("foe_spells",)
    b.perceive_summons()
    assert b.foe_act().sql


def test_emptying_his_heap_is_a_trick():
    b = battle()
    b.ada_cast("DELETE FROM heap")
    for _ in range(12):
        if b.whose_turn == "foe":
            b.foe_act()
        elif b.whose_turn == "ada":
            b.ada_cast("SELECT item FROM clutter")
        if any(r["trick"] == "empty_heap" for r in b.rewards) or b.whose_turn == "over":
            break
    assert any(r["trick"] == "empty_heap" for r in b.rewards)


def test_the_brain_beats_a_random_brain():
    def wins(make):
        return sum(play("hoarder", competent(), seed, brain=make()).winner == "foe"
                   for seed in range(40))
    assert wins(HoarderBrain) > wins(lambda: RandomBrain(legal_intents))


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    """The full evidence: 200 first attempts (python -m pytest --runslow)."""
    assert 0.60 <= win_rate("hoarder", "competent", range(200)) <= 0.75
    assert win_rate("hoarder", "attack_only", range(100)) < 0.40


def test_the_concept_is_required_and_the_fight_is_winnable():
    """A quick look at the same thing on every run (40 fights): the band test is slow."""
    assert 0.45 <= win_rate("hoarder", "competent", range(40)) <= 0.9
    assert win_rate("hoarder", "attack_only", range(20)) < 0.40
