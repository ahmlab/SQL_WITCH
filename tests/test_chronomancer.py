"""The Chronomancer (prompt 09, transactions and backups): MCTS, time lock, paradox, balance."""

import random

import pytest

from ai.base import RandomBrain
from ai.chronomancer import ChronomancerBrain, Model, legal_intents, search
from magic import guard
from magic.battle import Battle
from sim.bots import competent, play, win_rate

RESTORE = ("BEGIN; DELETE FROM clock; INSERT INTO clock SELECT hour, event FROM {table}; "
           "COMMIT;")


def test_a_hearth_backup_is_the_state_he_never_saw():
    with_backup = Battle(seed=1, guardian="chronomancer", backups={"before": "-- dump"})
    without = Battle(seed=1, guardian="chronomancer")
    assert with_backup.truth_table == "hearth_backup" and without.truth_table == "almanac"
    assert with_backup.state.summons["wrong"] == 4


def test_while_the_clock_lies_spells_do_nothing():
    b = Battle(seed=1, guardian="chronomancer", foe_opens=False)
    hp = b.state.foe.hp
    b.ada_cast("SELECT name FROM spells WHERE name = 'Thunderclap'")
    assert b.state.shield == 0.0 and b.state.foe.hp == hp


def test_restoring_the_backup_in_one_transaction_is_a_paradox():
    b = Battle(seed=1, guardian="chronomancer", foe_opens=False, backups={"x": "-- dump"})
    hp, mp = b.state.foe.hp, b.state.ada.mp
    r = b.ada_cast(RESTORE.format(table="hearth_backup"))
    assert r.kind == "transaction"
    assert any(e[0] == "paradox" for e in r.events)
    assert b.state.foe.hp < hp and b.state.ada.mp <= mp - b.fight_rules["paradox_mp"]
    assert b.state.summons["wrong"] == 0 and b.state.shield == 1.0


def test_an_unfinished_transaction_restores_nothing():
    from magic.guard import Miscast
    b = Battle(seed=1, guardian="chronomancer", foe_opens=False)
    hp = b.state.foe.hp
    with pytest.raises(Miscast):              # several statements need one BEGIN ... COMMIT
        b.ada_cast("BEGIN; DELETE FROM clock; INSERT INTO clock SELECT hour, event FROM almanac;")
    b.perceive_summons()
    assert b.state.summons["wrong"] == 4 and b.state.foe.hp == hp


def test_his_rewrite_is_a_transaction_and_he_corrupts_copies_he_watched():
    b = Battle(seed=1, guardian="chronomancer", foe_opens=False)
    b.ada_cast("CREATE TABLE my_clock AS SELECT * FROM almanac")
    from ai.chronomancer import INTENTS, render_chronomancer
    b.perceive_summons()
    sql = render_chronomancer(INTENTS["rewrite"], b.state, 1)
    assert sql.startswith("BEGIN;") and '"my_clock"' in sql
    assert guard.inspect(sql).kind == "transaction"


def test_mcts_prefers_rewriting_a_true_clock_to_resting():
    model = Model(400, 400, 45, 120, 120, 80, wrong=0, hours=8, paradox=0.12, paradox_mp=15)
    picks = [search(model, random.Random(s), 300)[0] for s in range(8)]
    assert picks.count("rest") <= 2


def test_the_brain_is_legal_and_varies_with_the_seed():
    legal = {i.action for i in legal_intents(None)}
    seen = set()
    for seed in range(16):
        b = Battle(seed=seed, guardian="chronomancer")
        intent = ChronomancerBrain(60).decide(b.state, random.Random(seed))
        assert intent.action in legal
        seen.add(intent.action)
    assert len(seen) >= 2


@pytest.mark.parametrize("damage", ["clock", "almanac", "foe_spells"])
def test_the_brain_survives_a_damaged_world(damage):
    b = Battle(seed=2, guardian="chronomancer")
    b.conn.execute(f"DROP TABLE {damage}")
    if damage == "foe_spells":
        b.state.missing = ("foe_spells",)
    b.perceive_summons()
    assert b.foe_act().sql


def test_a_trigger_on_the_clock_is_a_trick():
    b = Battle(seed=2, guardian="chronomancer", foe_opens=False)
    b.ada_cast("CREATE TRIGGER freeze BEFORE UPDATE ON clock BEGIN SELECT RAISE(IGNORE); END")
    from ai.chronomancer import INTENTS

    class Rewriter:
        def decide(self, state, rng):
            return INTENTS["rewrite"]

        def explain(self):
            return {}
    b.brain = Rewriter()
    b.foe_act()
    assert any(r["trick"] == "frozen_clock" for r in b.rewards)


def test_the_brain_beats_a_random_brain():
    def wins(make):
        return sum(play("chronomancer", competent(), seed, brain=make()).winner == "foe"
                   for seed in range(30))
    assert wins(ChronomancerBrain) > wins(lambda: RandomBrain(legal_intents))


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    """The full evidence: 200 first attempts (python -m pytest --runslow)."""
    assert 0.60 <= win_rate("chronomancer", "competent", range(200)) <= 0.75
    assert win_rate("chronomancer", "attack_only", range(100)) < 0.40


def test_the_concept_is_required_and_the_fight_is_winnable():
    """A quick look at the same thing on every run (40 fights): the band test is slow."""
    assert 0.45 <= win_rate("chronomancer", "competent", range(40)) <= 0.9
    assert win_rate("chronomancer", "attack_only", range(20)) < 0.40
