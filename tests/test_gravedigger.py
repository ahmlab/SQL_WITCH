"""The Gravedigger (prompt 09, INSERT): brain, style, mechanic, balance."""

import copy
import random

import pytest

from ai.base import RandomBrain
from ai.gravedigger import INTENTS, GravediggerBrain, legal_intents, render_gravedigger
from magic import guard
from magic.battle import Battle
from sim.bots import attack_only, competent, play, win_rate


def state_of(**summons):
    b = Battle(seed=1, guardian="gravedigger")
    b.state.summons = {"minions": 0, "graves_left": 8, **summons}
    return b.state


def test_the_brain_only_returns_legal_intents_and_varies_with_the_seed():
    legal = {i.action for i in legal_intents(None)}
    seen = set()
    for seed in range(40):
        s = state_of(minions=seed % 6)
        if seed % 3 == 0:
            s.allies = [{"name": "Maud", "power": 14, "element": "Light"}]
        if seed % 4 == 0:
            s.foe.hp = s.foe.max_hp // 5
        intent = GravediggerBrain().decide(s, random.Random(seed))
        assert intent.action in legal
        seen.add(intent.action)
    assert len(seen) >= 3


def test_it_raises_when_there_is_room_and_punishes_allies():
    s = state_of(minions=0)
    picks = {GravediggerBrain().decide(s, random.Random(i)).action for i in range(20)}
    assert "raise" in picks
    s = state_of(minions=5)
    s.allies = [{"name": "Maud", "power": 14, "element": "Light"}]
    assert GravediggerBrain().decide(s, random.Random(1)).action == "punish"


@pytest.mark.parametrize("damage", ["minions", "foe_spells", "graves", "forgets"])
def test_the_brain_survives_a_damaged_world(damage):
    b = Battle(seed=2, guardian="gravedigger")
    if damage == "forgets":
        b.state.foe_forgets = True
    else:
        b.conn.execute(f"DROP TABLE {damage}")
        b.state.missing = (damage,)
    turn = b.foe_act()                       # never raises: confused or a miscast look
    assert turn.sql


def test_its_style_writes_insert_select_from_graves_and_shows_it_first():
    b = Battle(seed=3, guardian="gravedigger")
    turn = b.foe_act()
    assert turn.sql.startswith("INSERT INTO minions") and "FROM graves" in turn.sql
    assert "INSERT" in guard.inspect(turn.sql)
    assert turn.invitation == "INSERT"
    assert b.state.summons["minions"] == 2 or b.state.summons["minions"] == 3


def test_minions_shield_him_and_strike_at_the_round_end():
    b = Battle(seed=3, guardian="gravedigger")
    b.foe_act()
    assert b.state.shield < 1.0
    hp = b.state.ada.hp
    b.ada_cast("SELECT name FROM spells WHERE name = 'Light Ray'")
    assert any(e[0] == "minion_strikes" for e in b.last_round.events)
    assert b.state.ada.hp < hp


def test_allies_banish_minions_then_strike_him():
    b = Battle(seed=3, guardian="gravedigger")
    b.foe_act()
    b.ada_cast("INSERT INTO allies (name, power, element) SELECT name, power, element "
               "FROM villagers ORDER BY power DESC LIMIT 3")
    kinds = [e[0] for e in b.last_round.events]
    assert "ally_banishes" in kinds


def test_the_brain_beats_a_random_brain():
    def wins(make):
        return sum(play("gravedigger", competent(), seed, brain=make()).winner == "foe"
                   for seed in range(40))
    assert wins(GravediggerBrain) > wins(lambda: RandomBrain(legal_intents))


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    """The full evidence: 200 first attempts (python -m pytest --runslow)."""
    assert 0.60 <= win_rate("gravedigger", "competent", range(200)) <= 0.75
    assert win_rate("gravedigger", "attack_only", range(100)) < 0.40


def test_the_concept_is_required_and_the_fight_is_winnable():
    """A quick look at the same thing on every run (40 fights): the band test is slow."""
    assert 0.45 <= win_rate("gravedigger", "competent", range(40)) <= 0.9
    assert win_rate("gravedigger", "attack_only", range(20)) < 0.40
