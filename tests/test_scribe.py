"""The Cursed Scribe (prompt 09, UPDATE): brain, style, mechanic, balance."""

import random

import pytest

from ai.base import RandomBrain
from ai.scribe import INTENTS, ScribeBrain, legal_intents, softmax, utilities
from magic import guard
from magic.battle import Battle
from sim.bots import competent, play, win_rate

FIX = ("UPDATE decrees SET value = (SELECT value FROM archive WHERE archive.subject = "
       "decrees.subject) WHERE value IS NOT (SELECT value FROM archive WHERE "
       "archive.subject = decrees.subject)")


def test_wrong_decrees_make_him_stronger_and_corrections_weaken_him():
    b = Battle(seed=1, guardian="scribe", foe_opens=False)
    assert b.state.summons["wrong"] == 6 and b.state.shield < 0.5 and b.state.foe_power > 2
    b.ada_cast(FIX)
    assert b.state.summons["wrong"] == 2                  # the page holds four corrections
    assert b.state.shield > 0.6


def test_a_correction_costs_mp_per_row_and_the_page_caps_it():
    b = Battle(seed=1, guardian="scribe", foe_opens=False)
    r = b.ada_cast(FIX)
    assert r.overflow == 2 and len(r.rows) == 6
    assert all(row[0] == "~" for row in r.rows)


def test_his_weakness_is_carved_in_stone():
    b = Battle(seed=1, guardian="scribe", foe_opens=False)
    r = b.ada_cast("UPDATE enemies SET weakness = 'Fire' WHERE id = 21")
    assert r.fizzles[0].reason == "locked" and b.state.foe.hex is None


def test_he_rewrites_a_corrected_decree_from_his_notes():
    b = Battle(seed=1, guardian="scribe", foe_opens=False)
    b.ada_cast(FIX)
    wrong = b.state.summons["wrong"]
    class Rewriter:                      # a brain that always chooses to rewrite
        def decide(self, state, rng):
            return INTENTS["rewrite"]

        def explain(self):
            return {}
    b.brain = Rewriter()
    turn = b.foe_act()
    assert turn.sql.startswith("UPDATE decrees") and b.state.summons["wrong"] == wrong + 1


def test_softmax_prefers_the_best_but_not_always():
    b = Battle(seed=1, guardian="scribe")
    u = utilities(b.state)
    p = softmax(u)
    best = max(u, key=u.get)
    assert p[best] == max(p.values()) and p[best] < 1.0
    seen = {ScribeBrain().decide(b.state, random.Random(seed)).action for seed in range(60)}
    assert len(seen) >= 2 and seen <= {i.action for i in legal_intents(None)}


def test_rewriting_becomes_likelier_as_decrees_are_corrected():
    b = Battle(seed=1, guardian="scribe")
    before = softmax(utilities(b.state))["rewrite"]
    b.state.summons = {"decrees": 6, "wrong": 0, "corrected": 6}
    assert softmax(utilities(b.state))["rewrite"] > before


@pytest.mark.parametrize("damage", ["decrees", "archive", "scribe_notes", "foe_spells"])
def test_the_brain_survives_a_damaged_world(damage):
    b = Battle(seed=2, guardian="scribe")
    b.conn.execute(f"DROP TABLE {damage}")
    if damage == "foe_spells":
        b.state.missing = ("foe_spells",)
    b.perceive_summons()
    assert b.foe_act().sql


def test_burning_his_notes_is_a_trick():
    b = Battle(seed=2, guardian="scribe", foe_opens=False)
    b.ada_cast("DELETE FROM scribe_notes")
    for _ in range(12):
        if b.whose_turn == "foe":
            b.foe_act()
        elif b.whose_turn == "ada":
            b.ada_cast("SELECT name FROM decrees")
        if any(r["trick"] == "burn_notes" for r in b.rewards) or b.whose_turn == "over":
            break
    assert any(r["trick"] == "burn_notes" for r in b.rewards)


def test_the_brain_beats_a_random_brain():
    def wins(make):
        return sum(play("scribe", competent(), seed, brain=make()).winner == "foe"
                   for seed in range(40))
    assert wins(ScribeBrain) > wins(lambda: RandomBrain(legal_intents))


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    """The full evidence: 200 first attempts (python -m pytest --runslow)."""
    assert 0.60 <= win_rate("scribe", "competent", range(200)) <= 0.75
    assert win_rate("scribe", "attack_only", range(100)) < 0.40


def test_the_concept_is_required_and_the_fight_is_winnable():
    """A quick look at the same thing on every run (40 fights): the band test is slow."""
    assert 0.45 <= win_rate("scribe", "competent", range(40)) <= 0.9
    assert win_rate("scribe", "attack_only", range(20)) < 0.40
