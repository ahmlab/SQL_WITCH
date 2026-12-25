"""NULL, the Voice of Doubt (prompt 09 §3): lines from the log, the N-gram, reflection, balance."""

import random

import pytest

from ai.ngram import NGram, signature
from ai.null import NullBrain, legal_intents
from magic.battle import Battle
from sim.bots import competent, play, win_rate
from story.null_lines import lines

FIXTURE = (
    [{"sql": "SELECT name FROM spells WHERE element = 'Fire' LIMIT 1", "techniques": ["LIMIT", "WHERE"],
      "tables": ["spells"], "overflow": 0}] * 4
    + [{"sql": "SELECT name FROM spells", "techniques": [], "tables": ["spells"], "overflow": 8}] * 3
    + [{"sql": "SELECT * FROM enemies", "techniques": [], "tables": ["enemies"], "overflow": 0}]
    + [{"sql": "SELEC x", "miscast": True}] * 2
)


def test_nulls_lines_reference_true_counts_from_the_log():
    said = dict(lines(FIXTURE))
    assert said["null.line.technique"] == {"technique": "LIMIT", "count": 4}
    assert said["null.line.favourite"]["count"] == 4
    assert said["null.line.overflows"] == {"count": 3}
    assert said["null.line.miscasts"] == {"count": 2}
    assert said["null.line.never_opened"] == {"table": "items"}
    assert said["null.line.machine"] == {"count": 8}


def test_an_empty_run_gives_no_invented_numbers():
    assert lines([]) == [("null.line.machine", {"count": 0})]


def test_the_ngram_predicts_a_habit_and_backs_off():
    model = NGram(3).train(["WHERE", "LIMIT+WHERE", "WHERE", "LIMIT+WHERE", "WHERE"])
    guess, p = model.predict()
    assert guess == "LIMIT+WHERE" and p == 1.0
    assert NGram(3).predict() == (None, 0.0)
    assert signature([]) == "SELECT" and signature(["WHERE", "LIMIT"]) == "LIMIT+WHERE"


def test_nulls_model_learns_the_whole_run():
    b = Battle(seed=1, guardian="null", run_log=FIXTURE)
    guess, _ = b.brain.model.predict()
    assert guess in ("LIMIT+WHERE", "SELECT")
    assert b.null_lines == lines(FIXTURE)


def test_a_corrected_draft_reveals_a_row_and_three_win():
    b = Battle(seed=4, guardian="null", foe_opens=False, run_log=FIXTURE)
    for _ in range(80):
        if b.whose_turn == "over":
            break
        if b.whose_turn == "foe":
            b.foe_act()
            continue
        b.state.ada.hp = b.state.ada.max_hp
        d = b.ask()
        b.ada_cast(d.intended if d.slip else d.sql)
    assert b.winner == "ada" and b.trial_corrections >= 3


def test_a_typed_habit_it_predicted_is_reflected():
    b = Battle(seed=4, guardian="null", foe_opens=False, run_log=FIXTURE)
    b.brain.prediction = "COALESCE+WHERE"               # it learnt that she types this
    hp = b.state.ada.hp
    r = b.ada_cast("SELECT id, COALESCE(value, echo) AS value FROM sea WHERE id = 1")
    assert any(e[0] == "reflected" for e in r.events) and b.state.ada.hp < hp
    assert b.by_hand == 0


def test_an_unpredicted_hand_answer_counts():
    b = Battle(seed=4, guardian="null", foe_opens=False, run_log=FIXTURE)
    b.brain.prediction = "LIMIT+WHERE"
    b.ada_cast("SELECT id, COALESCE(value, echo) AS value FROM sea WHERE id = 1")
    assert b.by_hand == 1


def test_the_reveal_drafts_slip_in_readable_ways():
    from magic.automaton import Request, draft
    b = Battle(seed=1, guardian="null")
    r = Request("reveal", "sea", "value", 1, select=["id", "value"], fallback="echo")
    kinds = {draft(r, b.conn, random.Random(s), 1.0).slip for s in range(60)}
    assert {"no_coalesce", "wrong_key", "wrong_column"} <= kinds


def test_the_brain_is_legal_and_varies():
    legal = {i.action for i in legal_intents(None)}
    seen = set()
    for seed in range(30):
        b = Battle(seed=seed, guardian="null", run_log=FIXTURE[: seed % 8])
        seen.add(b.brain.decide(b.state, random.Random(seed)).action)
    assert seen <= legal and len(seen) >= 2


@pytest.mark.parametrize("damage", ["sea", "foe_spells"])
def test_the_brain_survives_a_damaged_world(damage):
    b = Battle(seed=2, guardian="null")
    b.conn.execute(f"DROP TABLE {damage}")
    if damage == "foe_spells":
        b.state.missing = ("foe_spells",)
    assert b.foe_act().sql


def test_filling_the_whole_sea_is_a_trick():
    b = Battle(seed=2, guardian="null", foe_opens=False)
    # The sea mixes NULL, '' and a NULL whose echo is NULL too: value = echo would erase
    # 'read' and leave 'rest' empty. Only a COALESCE with a last word fills every blank.
    assert b.conn.execute("SELECT COUNT(*) FROM sea WHERE echo IS NULL").fetchone()[0] == 2
    b.ada_cast("UPDATE sea SET value = COALESCE(value, echo, 'unknown')")

    class Waits:
        def decide(self, state, rng):
            from ai.null import INTENTS
            return INTENTS["silence"]

        def explain(self):
            return {}
    b.brain = Waits()
    b.foe_act()
    assert any(r["trick"] == "no_doubt" for r in b.rewards)


def test_the_brain_beats_a_random_brain():
    from ai.base import RandomBrain
    def wins(make):
        return sum(play("null", competent(), seed, brain=make()).winner == "foe"
                   for seed in range(40))
    assert wins(NullBrain) > wins(lambda: RandomBrain(legal_intents))


@pytest.mark.slow
def test_competent_is_in_the_band_and_attack_only_loses():
    """The full evidence: 200 first attempts (python -m pytest --runslow)."""
    assert 0.60 <= win_rate("null", "competent", range(200)) <= 0.75
    assert win_rate("null", "attack_only", range(100)) < 0.40


def test_the_concept_is_required_and_the_fight_is_winnable():
    assert 0.45 <= win_rate("null", "competent", range(40)) <= 0.9
    assert win_rate("null", "attack_only", range(20)) < 0.40


def test_the_sea_mixes_null_empty_text_a_value_and_a_double_null():
    b = Battle(seed=2, guardian="null", foe_opens=False)
    rows = dict(b.conn.execute("SELECT id, COALESCE(value, echo) FROM sea").fetchall())
    assert rows[1] == "known" and rows[2] == "" and rows[4] == "read" and rows[5] is None
