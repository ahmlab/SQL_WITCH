"""The Architect (prompt 09, views and constraints): expectimax, the fortress view, the trip."""

import random

import pytest

from ai.architect import ArchitectBrain, Model, choose, legal_intents
from ai.base import RandomBrain
from magic import guard
from magic.battle import Battle
from sim.bots import competent, play, win_rate

UNIQUE = ("BEGIN; DELETE FROM bricks WHERE rowid NOT IN (SELECT MIN(rowid) FROM bricks GROUP BY "
          "name); CREATE UNIQUE INDEX one_stone ON bricks(name); COMMIT;")
BETTER_VIEW = ("BEGIN; DROP VIEW IF EXISTS fortress; CREATE VIEW fortress AS SELECT name, "
               "strength FROM bricks WHERE strength > 10; COMMIT;")


def test_his_fortress_is_a_view_and_every_row_shields_him():
    b = Battle(seed=1, guardian="architect")
    assert b.conn.execute("SELECT type FROM sqlite_master WHERE name = 'fortress'").fetchone() == ("view",)
    assert b.state.summons["rows"] == 6 and b.state.shield < 0.4


def test_he_opens_by_building_in_one_transaction_with_the_create_view_signature():
    b = Battle(seed=1, guardian="architect")
    turn = b.foe_act()
    assert turn.sql.startswith("BEGIN;") and "CREATE VIEW fortress" in turn.sql
    assert {"CREATE VIEW", "TRANSACTION"} <= set(guard.inspect(turn.sql))
    assert b.state.summons["rows"] == 8 and turn.invitation == "CREATE VIEW"


def test_a_unique_rule_makes_him_trip_and_a_better_view_then_stands():
    b = Battle(seed=1, guardian="architect")
    b.foe_act()                                            # two copies laid
    b.ada_cast(UNIQUE)
    assert b.state.summons["locked"] and b.state.summons["rows"] == 6
    b.brain = _Builder()
    turn = b.foe_act()
    assert turn.confused and any(e[0] == "tripped" for e in turn.report.events)
    b.ada_cast(BETTER_VIEW)
    b.foe_act()
    assert b.state.summons["rows"] == 1 and b.state.shield > 0.7


class _Builder:
    def decide(self, state, rng):
        from ai.architect import INTENTS
        return INTENTS["build"]

    def explain(self):
        return {}


def test_without_the_rule_he_simply_rebuilds_over_her_view():
    b = Battle(seed=1, guardian="architect", foe_opens=False)
    b.ada_cast(BETTER_VIEW)
    b.brain = _Builder()
    b.foe_act()
    assert b.state.summons["rows"] == 8


def test_expectimax_weighs_her_replies():
    calm = Model(560, 560, 45, 0, 120, 120, rows=2, locked=False, per=0.3)
    move, scores = choose(calm, random.Random(1), p_reshape=0.1)
    assert move in scores and set(scores) <= {i.action for i in legal_intents(None)}
    assert len({round(v, 6) for v in scores.values()}) > 1


def test_the_brain_varies_with_the_seed():
    seen = set()
    for seed in range(30):
        b = Battle(seed=seed, guardian="architect")
        b.builds = 1
        b.perceive_summons()
        b.state.foe.mp = seed % 12
        seen.add(ArchitectBrain().decide(b.state, random.Random(seed)).action)
    assert len(seen) >= 2


@pytest.mark.parametrize("damage", ["bricks", "quarry", "foe_spells"])
def test_the_brain_survives_a_damaged_world(damage):
    b = Battle(seed=2, guardian="architect")
    b.conn.execute(f"DROP TABLE {damage}")
    if damage == "foe_spells":
        b.state.missing = ("foe_spells",)
    b.perceive_summons()
    assert b.foe_act().sql


def test_moving_his_quarry_is_a_trick():
    b = Battle(seed=2, guardian="architect", foe_opens=False)
    b.ada_cast("ALTER TABLE quarry RENAME TO museum")
    b.brain = _Builder()
    b.foe_act()
    assert any(r["trick"] == "no_quarry" for r in b.rewards)


def test_the_brain_beats_a_random_brain():
    def wins(make):
        return sum(play("architect", competent(), seed, brain=make()).winner == "foe"
                   for seed in range(40))
    assert wins(ArchitectBrain) > wins(lambda: RandomBrain(legal_intents))


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    """The full evidence: 200 first attempts (python -m pytest --runslow)."""
    assert 0.60 <= win_rate("architect", "competent", range(200)) <= 0.75
    assert win_rate("architect", "attack_only", range(100)) < 0.40


def test_the_concept_is_required_and_the_fight_is_winnable():
    assert 0.45 <= win_rate("architect", "competent", range(40)) <= 0.9
    assert win_rate("architect", "attack_only", range(20)) < 0.40
