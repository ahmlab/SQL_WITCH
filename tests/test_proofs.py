"""Each guardian's proof (docs/PRACTICE.md): new data, a prediction, a why; the learning medal
comes from solving it alone, never from winning a fight. And the record: attempts, the error
solved, and remembering on another day."""

import pygame
import pytest

from magic import practice
from save.state import GameState
from story import learning

GUARDIANS = [c for c in practice.concepts() if c["id"] != "SELECT"]
PROOFS = {c["id"]: [p for p in practice.load(c["region"]) if p.proof] for c in GUARDIANS}
EVERY = [p for r in practice.regions() for p in practice.load(r)]


@pytest.mark.parametrize("concept", sorted(PROOFS))
def test_every_guardian_has_one_proof_with_other_data_and_a_why(concept):
    assert len(PROOFS[concept]) == 1
    proof = PROOFS[concept][0]
    assert proof.concept == concept and not proof.before
    assert proof.variants and proof.why in (1, 2, 3)
    assert practice.Attempt(proof).answer(proof.answer_sql).correct


@pytest.mark.parametrize("pid", [p.id for p in EVERY if p.predict])
def test_every_prediction_has_a_number_on_every_copy(pid):
    p = practice.find(pid)
    for i in range(len(p.variants) + 1):
        assert isinstance(p.prediction(p.dataset(i)), int)


def test_the_proof_opens_after_the_guardian_not_before():
    from magic import worldmap
    ids = lambda beaten: [p.id for p, _ in practice.available(beaten, ["keep"])]
    assert "proof_where" not in ids(["slime"])
    assert "proof_where" in ids(["slime", "knight"])


WRONG = {                                      # the habits each proof is there to catch
    "proof_limit": "SELECT name FROM sacks LIMIT 5",
    "proof_where": "SELECT name FROM spellbook WHERE element = 'Frost'",
    "proof_order": "SELECT item, price FROM stall ORDER BY price LIMIT 3",
    "proof_join": "SELECT DISTINCT p.name, p.village FROM senders p JOIN parcels c ON c.sender_id = p.id",
    "proof_group": "SELECT company FROM tents GROUP BY company HAVING COUNT(*) > 3",
    "proof_subquery": "SELECT house FROM lamps WHERE lit = 0 AND oil < (SELECT AVG(oil) FROM lamps)",
    "proof_insert": "INSERT INTO village (name, trade) SELECT name, trade FROM newcomers",
    "proof_update": "UPDATE tolls SET coins = coins * 2",
    "proof_delete": "DELETE FROM drawer WHERE kind = 'bill'",
    "proof_view": "CREATE TABLE free_beds AS SELECT bed, ward FROM beds WHERE taken = 0",
    "proof_transaction": "UPDATE purses SET coins = coins - 6 WHERE name = 'Bo'",
    "proof_review": "SELECT customer, qty FROM requests WHERE part = 'gear' AND done = 0 AND qty > 10 "
                    "ORDER BY qty DESC, id LIMIT 2",
    "proof_null": "SELECT id, COALESCE(nickname, name) FROM lodgers",
}


@pytest.mark.parametrize("pid", sorted(WRONG))
def test_the_usual_mistake_does_not_pass_a_proof(pid):
    assert not practice.Attempt(practice.find(pid)).answer(WRONG[pid]).correct


def test_an_insert_must_be_safe_to_repeat():
    verdict = practice.Attempt(practice.find("proof_insert")).answer(
        "INSERT INTO village (name, trade) VALUES ('Fern', 'weaver'), ('Gil', 'cooper')")
    assert not verdict.correct
    assert verdict.difference.key == "practice.diff.repeat"


def test_any_rows_of_the_pool_are_right_when_no_order_was_asked():
    farm = practice.find("asteria_farm")
    for sql in ("SELECT field, crop FROM ledger LIMIT 2",
                "SELECT crop, field FROM ledger WHERE crop = 'barley' LIMIT 2"):
        assert practice.Attempt(farm).answer(sql).correct, sql
    assert not practice.Attempt(farm).answer("SELECT field, crop FROM ledger LIMIT 3").correct
    assert not practice.Attempt(farm).answer("SELECT field, farmer FROM ledger LIMIT 2").correct


# ------------------------------------------------------------------ the medal

def solve(state, pid, sql, day=1, start=0):
    p = practice.find(pid)
    attempt = practice.Attempt(p, start=start)
    verdict = attempt.answer(sql)
    assert verdict.correct
    return p, verdict, practice.solve(state, p, verdict, day)


def test_two_fights_or_two_puzzles_no_longer_earn_the_medal():
    story = {}
    learning.note(story, "WHERE", "autonomous")
    learning.note(story, "WHERE", "autonomous")
    assert learning.level(story, "WHERE") == "autonomous" and not learning.medals(story)


def test_the_medal_needs_the_proof_alone_and_the_right_why():
    state = GameState()
    p, verdict, _ = solve(state, "proof_where", practice.find("proof_where").reference)
    assert learning.medals(state.story) == []                    # solved, not yet explained
    wrong = p.why % 3 + 1
    assert not practice.explain(state, p, verdict, wrong)
    assert learning.medals(state.story) == []
    p, verdict, _ = solve(state, "proof_where", p.reference)
    assert practice.explain(state, p, verdict, p.why)
    assert learning.medals(state.story) == ["WHERE"]


def test_an_answer_shown_today_is_still_help_after_leaving_the_desk():
    state = GameState()
    p = practice.find("proof_where")
    attempt = practice.Attempt(p)
    for _ in range(p.reveal_after):
        verdict = attempt.answer("SELECT name FROM spellbook WHERE power < 0")
        practice.record(state, p, verdict, 10)
    assert verdict.reveal
    _, verdict, _ = solve(state, p.id, p.reference, day=10)      # a new desk, the same day
    assert verdict.assisted and practice.explain(state, p, verdict, p.why)
    assert learning.medals(state.story) == []
    _, verdict, _ = solve(state, p.id, p.reference, day=11)      # the next day it is hers
    practice.explain(state, p, verdict, p.why)
    assert learning.medals(state.story) == ["WHERE"]


# ------------------------------------------------------------------ the record

def test_the_record_keeps_attempts_and_the_error_solved():
    state = GameState()
    p = practice.find("keep_trade")
    attempt = practice.Attempt(p)
    verdict = attempt.answer("SELECT name FROM travellers WHERE purpose = 'trade'")
    practice.record(state, p, verdict, 1)
    practice.solve(state, p, attempt.answer(p.reference), 1)
    entry = learning.record(state.story, "WHERE")
    assert entry["tries"] == 2 and entry["solved"] == 1
    assert entry["fixed"] == verdict.difference.key


def test_a_review_is_due_another_day_and_remembering_spaces_it_out():
    state = GameState()
    solve(state, "keep_trade", practice.find("keep_trade").reference, day=100)
    assert learning.due(state.story, 100) == []
    assert learning.due(state.story, 101) == ["WHERE"]
    solve(state, "keep_trade", practice.find("keep_trade").reference, day=101)
    assert learning.record(state.story, "WHERE")["recalls"] == 1
    assert learning.due(state.story, 102) == []                  # the next one waits longer
    assert learning.due(state.story, 104) == ["WHERE"]


def test_the_board_offers_the_review_first():
    state = GameState()
    state.beaten = ["slime", "knight"]
    solve(state, "proof_where", practice.find("proof_where").reference, day=100)
    assert practice.review(state, 100) is None
    assert practice.review(state, 101).id == "proof_where"


def test_the_board_suggests_what_to_do_next():
    state = GameState()
    state.beaten = ["slime"]
    first = practice.suggested(state)
    assert first.id == "asteria_farm"
    for p, _ in practice.board(state):
        if p.region == "asteria":
            state.story.setdefault("solved", []).append(p.id)
    assert practice.suggested(state).id == "keep_quotes"


# ------------------------------------------------------------------ on screen

@pytest.fixture
def desk():
    from engine import render
    from engine.audio import Silent
    from engine.practice import PuzzleDesk
    from engine.scenes import Game
    pygame.init()
    game = Game(render.Canvas(), seed=2, audio=Silent())
    game.state.beaten = ["slime", "knight"]
    game.switch(PuzzleDesk(game, practice.find("proof_where"), lambda line="": None))
    return game


def press(game, *keys, text=""):
    for ch in text:
        game.handle(pygame.event.Event(pygame.TEXTINPUT, text=ch))
    for k, mod in keys:
        game.handle(pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod))


def test_the_desk_asks_for_a_prediction_then_judges_then_asks_why(desk):
    scene, p = desk.scene, desk.scene.puzzle
    assert scene.asking == "predict"
    desk.draw()
    press(desk, (pygame.K_RETURN, 0), text=str(p.prediction()))
    assert scene.asking is None
    scene.editor.set_text(p.reference)
    press(desk, (pygame.K_RETURN, pygame.KMOD_LCTRL))
    assert scene.finished and scene.asking == "why"
    desk.draw()
    press(desk, text=str(p.why))
    assert scene.asking is None and learning.medals(desk.state.story) == ["WHERE"]
    desk.draw()


def test_a_prediction_can_be_skipped_and_a_wrong_one_costs_nothing(desk):
    tired = desk.fatigue.value
    press(desk, (pygame.K_RETURN, 0), text="99")
    assert desk.scene.asking is None and desk.fatigue.value == tired
    from engine.practice import PuzzleDesk
    desk.switch(PuzzleDesk(desk, practice.find("proof_where"), lambda line="": None))
    press(desk, (pygame.K_RETURN, 0))
    assert desk.scene.asking is None and desk.scene.predicted is None


@pytest.mark.parametrize("locale", ["en", "es", "zh-Hans", "zh-Hant"])
def test_every_question_fits_its_panel(locale):
    from engine.grimoire import wrap
    from i18n import CATALOG, t
    before = CATALOG.locale
    CATALOG.set_locale(locale)
    try:
        for p in EVERY:
            if p.predict:                       # question, table of up to 8 rows, answer line
                assert len(wrap(t(f"practice.{p.id}.predict"), 73)) <= 2, p.id
            if p.why:
                lines = wrap(t(f"practice.{p.id}.why.ask"), 73)
                lines += [x for n in (1, 2, 3) for x in wrap(t(f"practice.{p.id}.why.{n}"), 69)]
                assert len(lines) <= 7, p.id
            assert len(wrap(f"{p.speaker}: " + t(p.prompt_key), 74)) <= 3 or not \
                (p.proof or p.prior or p.path), p.id
    finally:
        CATALOG.set_locale(before)


def test_the_tables_of_a_prediction_can_be_read_before_guessing():
    for p in EVERY:
        if p.predict:
            for name, spec in p.tables.items():
                assert "rows" in spec and len(spec["rows"]) <= 8, (p.id, name)


def test_a_question_never_quotes_numbers_that_change_with_the_copy():
    """Each go may open on another copy of the data, so a number in a question must hold there."""
    import re
    from i18n import t
    words = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
    for p in EVERY:
        if not p.predict:
            continue
        said = t(f"practice.{p.id}.predict").lower()
        quoted = {words[w] for w in re.findall(r"[a-z]+", said) if w in words}
        if not quoted or not p.variants:
            continue
        for i in range(1, len(p.variants) + 1):
            conn = p.connect(p.dataset(i))
            sizes = {conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
                     for name in p.tables}
            asked = {int(n) for n in re.findall(r"\b\d+\b", p.reference)}
            asked.add(p.goal.get("count"))                  # "the cart takes three"
            assert quoted <= sizes | asked, (p.id, quoted, sizes)


def test_on_another_copy_the_desk_does_not_tell_the_first_copys_story(desk):
    from engine.practice import PuzzleDesk
    from i18n import t
    p = practice.find("proof_where")
    desk.state.story["times"] = {p.id: 1}
    desk.switch(PuzzleDesk(desk, p, lambda line="": None))
    press(desk, (pygame.K_RETURN, 0))
    desk.scene.editor.set_text(p.reference)
    press(desk, (pygame.K_RETURN, pygame.KMOD_LCTRL))
    assert desk.scene.finished and len(desk.scene.rows) == 3
    assert t(f"practice.{p.id}.done") not in desk.scene.feedback
    assert t("practice.done_again") in desk.scene.feedback
