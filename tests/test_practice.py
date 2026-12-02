"""The practice loop (prompt 08 §4): puzzles by result, cloze, golf, the board, encounters,
the concept map."""

import copy
import json

import pytest

from magic import practice
from magic.battle import Battle
from magic.fatigue import TUNING, Fatigue
from magic.guard import Miscast
from save.state import GameState

TWO_WAYS = {
    "asteria_paths": ["SELECT name FROM paths LIMIT 1", "SELECT name FROM paths WHERE safe = 1"],
    "asteria_gate": ["SELECT COUNT(*) FROM ledger", "SELECT MAX(id) FROM ledger"],
    "asteria_cloze": ["LIMIT", "WHERE id <="],
    "asteria_wenna": ["SELECT field FROM ledger WHERE farmer = 'Wenna Barley'",
                      "SELECT field, farmer FROM ledger LIMIT 1 OFFSET 211"],
    "asteria_golf": ["SELECT name FROM spells LIMIT 1",
                     "SELECT name FROM spells WHERE element = 'Fire'"],
    "asteria_nell": ["SELECT * FROM orders LIMIT 4", "SELECT id FROM orders WHERE id < 5"],
    "asteria_tobias": ["SELECT field, crop, harvest FROM ledger LIMIT 5",
                       "SELECT field FROM ledger WHERE id <= 5"],
    "asteria_below": ["SELECT name FROM villagers WHERE harvest < (SELECT AVG(harvest) FROM villagers)",
                      "SELECT name FROM villagers WHERE harvest < 57"],
}


def puzzles():
    return {p.id: p for p in practice.load("asteria")}


def test_region_one_has_one_of_each_kind_and_three_quests():
    kinds = [p.kind for p in puzzles().values()]
    for kind in ("scrying", "riddle", "cloze", "request", "golf"):
        assert kind in kinds
    assert kinds.count("quest") == 3


@pytest.mark.parametrize("pid", sorted(TWO_WAYS))
def test_every_puzzle_passes_by_result_with_two_different_queries(pid):
    puzzle = puzzles()[pid]
    for answer in TWO_WAYS[pid]:
        assert practice.Attempt(puzzle).answer(answer).correct, answer


def test_a_wrong_answer_costs_fatigue_climbs_the_hints_and_never_blocks():
    puzzle = puzzles()["asteria_wenna"]
    fatigue = Fatigue(0.2)
    attempt = practice.Attempt(puzzle, fatigue)
    first = attempt.answer("SELECT field FROM ledger LIMIT 4")
    assert not first.correct and first.hint == "practice.asteria_wenna.hint.1"
    assert fatigue.value == pytest.approx(0.2 + TUNING["rise"]["wrong_answer"])
    attempt.answer("SELECT field FROM ledger LIMIT 5")
    third = attempt.answer("SELECT field FROM ledger LIMIT 6")
    assert third.reveal == puzzle.reference                # the way through is shown
    assert attempt.answer(third.reveal).correct            # and it works


def test_the_whole_table_is_not_the_answer_to_a_set():
    assert not practice.Attempt(puzzles()["asteria_wenna"]).answer(
        "SELECT field FROM ledger").correct


def test_a_miscast_is_free_and_writes_are_refused():
    fatigue = Fatigue(0.2)
    attempt = practice.Attempt(puzzles()["asteria_gate"], fatigue)
    with pytest.raises(Miscast):
        attempt.answer("SELEC nonsense")
    with pytest.raises(Miscast):
        attempt.answer("DELETE FROM ledger")
    assert fatigue.value == 0.2 and attempt.wrong == 0


def test_query_golf_scores_by_rows_and_mp_never_by_time():
    puzzle = puzzles()["asteria_golf"]
    tight = practice.Attempt(puzzle).answer("SELECT name FROM spells LIMIT 1")
    loose = practice.Attempt(puzzle).answer("SELECT name FROM spells LIMIT 4")
    assert tight.correct and loose.correct
    assert tight.score == (1, 3) and tight.par == (1, 3) and tight.under_par
    assert loose.score == (4, 12) and not loose.under_par
    import inspect
    assert "time" not in inspect.getsource(practice.golf_score)


def test_solving_pays_once_and_golf_keeps_the_best():
    state = GameState(coins=0, inventory={})
    puzzle = puzzles()["asteria_golf"]
    loose = practice.Attempt(puzzle).answer("SELECT name FROM spells LIMIT 4")
    assert practice.solve(state, puzzle, loose) == {"coins": 5}
    tight = practice.Attempt(puzzle, solved=set(state.story["solved"])).answer(
        "SELECT name FROM spells LIMIT 1")
    assert practice.solve(state, puzzle, tight) == {}
    assert state.coins == 5 and state.story["golf"]["asteria_golf"] == [1, 3]
    quest = puzzles()["asteria_below"]
    practice.solve(state, quest, practice.Attempt(quest).answer(TWO_WAYS["asteria_below"][0]))
    assert state.inventory["Rust Salts"] == 1


def test_the_dummy_board_is_seeded_and_has_no_stakes():
    a, b = practice.daily(20261202), practice.daily(20261202)
    assert a.tables == b.tables and a.reference == b.reference
    assert any(practice.daily(day).tables != a.tables for day in range(20261203, 20261210))
    fatigue = Fatigue(0.3)
    attempt = practice.Attempt(a, fatigue)
    attempt.answer("SELECT name FROM crates WHERE weight < 0")
    assert fatigue.value == 0.3
    assert practice.Attempt(a).answer(a.reference).correct


# ------------------------------------------------------------------ minor encounters

def fight(eid, sql, seed):
    from ai.roster import ENCOUNTERS
    e = ENCOUNTERS[eid]
    b = Battle(seed=seed, guardian=eid, foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"])
    while b.whose_turn != "over":
        if b.whose_turn == "ada":
            b.ada_cast(sql)
        else:
            b.foe_act()
    return b


@pytest.mark.parametrize("eid", ["ink_mites", "grain_weevil"])
def test_minor_encounters_are_short_and_need_their_concept(eid):
    for seed in range(5):
        assert fight(eid, "SELECT name FROM spells LIMIT 4", seed).winner == "ada"
        lost = fight(eid, "SELECT name FROM spells", seed)
        assert lost.winner in ("fled", "foe") and lost.state.turn <= 3


def test_minor_encounters_are_seeded_and_tagged():
    from ai.roster import ENCOUNTERS
    log = lambda s: fight("ink_mites", "SELECT name FROM spells LIMIT 4", s).conn.execute(
        "SELECT sql, rows_cast FROM query_log").fetchall()
    assert log(3) == log(3)
    concepts = {c["id"] for c in json.load(open(practice.DATA_DIR / "concepts.json"))["concepts"]}
    for e in ENCOUNTERS.values():
        assert e["concept"] in concepts


def test_overflow_rules_fire_on_the_page():
    b = fight("ink_mites", "SELECT name FROM spells", 1)
    assert b.winner == "fled" and b.state.foe.hp == b.state.foe.max_hp   # it drank it all


# ------------------------------------------------------------------ the concept map

def test_the_concept_map_is_complete():
    from tools.check_concepts import validate
    assert validate() == []


def test_the_concept_check_catches_a_concept_with_no_recurrence():
    from tools.check_concepts import validate
    data = json.load(open(practice.DATA_DIR / "concepts.json"))
    broken = copy.deepcopy(data)
    broken["concepts"][1]["encounters"] = ["ink_mites"]
    assert any("two minor encounters" in p for p in validate(broken))
    broken = copy.deepcopy(data)
    broken["concepts"][1]["puzzle"] = "no_such_puzzle"
    assert any("not in the data" in p for p in validate(broken))
    broken = copy.deepcopy(data)
    broken["concepts"][1]["later_guardian"] = "planned:someone"
    assert any("only planned" in p for p in validate(broken))
