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
    "asteria_gate": ["SELECT COUNT(*) FROM ledger", "SELECT COUNT(field) FROM ledger"],
    "asteria_cloze": ["LIMIT", "WHERE id <="],
    "asteria_wenna": ["SELECT field FROM ledger WHERE farmer = 'Wenna Barley'",
                      "SELECT field FROM ledger WHERE farmer LIKE 'Wenna%'"],
    "asteria_golf": ["SELECT name FROM spells LIMIT 1",
                     "SELECT name FROM spells WHERE name = 'Ember'"],
    "asteria_nell": ["SELECT * FROM orders LIMIT 4", "SELECT id FROM orders WHERE id < 5"],
    "asteria_tobias": ["SELECT field, crop, harvest FROM ledger LIMIT 5",
                       "SELECT field, crop, harvest FROM ledger WHERE id <= 5"],
    "asteria_below": ["SELECT name FROM villagers WHERE harvest < (SELECT AVG(harvest) FROM villagers)",
                      "SELECT name FROM villagers WHERE harvest * (SELECT COUNT(*) FROM villagers)"
                      " < (SELECT SUM(harvest) FROM villagers)"],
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
    assert tight.correct and not loose.correct and loose.over_par    # golf is about the bag
    assert tight.score == (1, 3) and tight.par == (1, 3) and tight.under_par
    assert loose.score == (4, 12) and not loose.under_par and loose.fatigue == 0
    import inspect
    assert "time" not in inspect.getsource(practice.golf_score)


def test_solving_pays_once_and_golf_keeps_the_best():
    state = GameState(coins=0, inventory={})
    puzzle = puzzles()["asteria_golf"]
    loose = practice.Attempt(puzzle).answer("SELECT name FROM spells LIMIT 4")
    practice.keep_score(state, puzzle, loose)                 # over par: kept, not paid
    assert state.story["golf"]["asteria_golf"] == [4, 12] and state.coins == 0
    tight = practice.Attempt(puzzle).answer("SELECT name FROM spells LIMIT 1")
    paid = practice.solve(state, puzzle, tight)
    assert paid["coins"] == 5 and paid["learning"] == ("LIMIT", "autonomous")   # its own way
    again = practice.Attempt(puzzle, solved=set(state.story["solved"])).answer(
        "SELECT name FROM spells LIMIT 1")
    assert practice.solve(state, puzzle, again) == {}             # paid once, learnt once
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


# ------------------------------------------------------------------ audit: the judge is exact

@pytest.mark.parametrize("pid, answer, why", [
    ("archive_sender", "SELECT name FROM people", "practice.diff.rows"),          # seven names
    ("archive_sender", "SELECT name FROM people LIMIT 1", "practice.diff.by_chance"),
    ("crypt_line", "SELECT 35", "practice.diff.by_chance"),                       # typed
    ("crypt_inner", "SELECT name FROM households WHERE income < 35", "practice.diff.by_chance"),
    ("barracks_memorial", "SELECT COUNT(*) AS came_home FROM roll WHERE home = 1 GROUP BY company"
     " ORDER BY company", "practice.diff.columns"),                              # no company
    ("barracks_memorial", "SELECT company, COUNT(*) FROM roll WHERE home = 1 GROUP BY company"
     " ORDER BY company", "practice.diff.name"),                                 # alias asked
    ("asteria_tobias", "SELECT field FROM ledger LIMIT 5", "practice.diff.columns"),
    ("draft_approved", "CREATE TABLE approved_rooms AS SELECT room, floor FROM plans"
     " WHERE approved = 1", "practice.diff.object"),                             # not a view
])
def test_accidental_answers_from_the_audit_are_refused_with_the_first_difference(pid, answer, why):
    verdict = practice.Attempt(practice.find(pid)).answer(answer)
    assert not verdict.correct and verdict.difference.key == why


@pytest.mark.parametrize("pid, answer", [
    ("keep_trade", "SELECT name AS merchant FROM travellers WHERE purpose = 'trade' AND papers = 1"),
    ("crypt_inner", "SELECT name FROM households WHERE income < (SELECT AVG(income) FROM households"
     " WHERE helped = 1)"),
    ("barracks_memorial", "SELECT company, COUNT(name) AS came_home FROM roll WHERE home = 1"
     " GROUP BY company ORDER BY company"),
])
def test_equivalent_answers_pass_on_every_copy_of_the_data(pid, answer):
    assert practice.Attempt(practice.find(pid)).answer(answer).correct


def test_no_untouched_draft_solves_its_own_puzzle():
    for region in practice.regions():
        for p in practice.load(region):
            if p.draft:
                try:
                    assert not practice.Attempt(p).answer(p.draft).correct, p.id
                except Miscast:                    # a broken draft to mend (keep_quotes)
                    pass


def test_the_order_counts_when_it_is_the_goal():
    p = practice.find("library_cats")
    right = "SELECT name FROM cats ORDER BY age DESC"
    assert practice.Attempt(p).answer(right).correct
    verdict = practice.Attempt(p).answer("SELECT name FROM cats ORDER BY age")
    assert verdict.difference.key == "practice.diff.order"


def test_trying_is_free_and_judges_nothing():
    fatigue = Fatigue(0.2)
    attempt = practice.Attempt(practice.find("asteria_below"), fatigue)
    columns, rows = attempt.try_("SELECT AVG(harvest) FROM villagers")
    assert rows == [(57.5,)] and fatigue.value == 0.2 and attempt.wrong == 0


def test_after_the_reveal_the_desk_moves_to_other_data_and_a_success_is_assisted():
    state = GameState(coins=0, inventory={})
    p = practice.find("crypt_inner")
    attempt = practice.Attempt(p)
    for _ in range(p.reveal_after):
        verdict = attempt.answer("SELECT name FROM households")
    assert verdict.reveal and verdict.variant and attempt.variant == 1
    done = attempt.answer(p.reference)
    assert done.correct and done.assisted
    practice.solve(state, p, done)
    assert state.story["assisted"] == ["crypt_inner"]
