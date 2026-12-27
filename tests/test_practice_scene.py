"""The notice board and the puzzle desk on screen (prompt 08 §4)."""

import pygame
import pytest

from engine import render
from engine.audio import Silent
from engine.hearth import HearthScene
from engine.practice import BoardScene, PuzzleDesk
from engine.scenes import DialogueScene, Game


def key(game, k, mod=0):
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod))


def type_text(game, text):
    for ch in text:
        game.handle(pygame.event.Event(pygame.TEXTINPUT, text=ch))


@pytest.fixture
def board():
    pygame.init()
    g = Game(render.Canvas(), seed=2, audio=Silent())
    g.state.beaten, g.state.coins, g.state.inventory = ["slime"], 0, {}
    g.fatigue.value = 0.2
    g.switch(BoardScene(g, lambda line="": None))
    return g


def open_puzzle(game, pid):
    ids = [p.id for p in game.scene.entries()]
    game.scene.choice = ids.index(pid)
    key(game, pygame.K_RETURN)
    assert isinstance(game.scene, PuzzleDesk)


def test_the_board_lists_the_cleared_regions_puzzles_and_the_daily_board(board):
    ids = [p.id for p in board.scene.entries()]
    assert "asteria_wenna" in ids and ids[-1].startswith("board_")
    board.draw()


def test_before_the_slime_the_board_offers_only_its_two_warm_ups():
    # Audit: nothing before the first guardian, then eight at once, some needing WHERE and
    # subqueries. Now two short LIMIT warm-ups come first; the rest after the Slime.
    pygame.init()
    g = Game(render.Canvas(), seed=2, audio=Silent())
    scene = BoardScene(g, lambda line="": None)
    assert [p.id for p in scene.entries()][:-1] == ["asteria_paths", "asteria_cloze"]
    assert scene.entries()[-1].kind == "board"


def test_after_the_slime_later_concepts_are_marked_with_what_they_need(board):
    listing = dict((p.id, needs) for p, needs in board.scene.listing())
    assert listing["asteria_wenna"] == "WHERE" and listing["asteria_below"] == "SUBQUERY"
    assert listing["asteria_tobias"] is None
    assert "keep_wheat" in listing and "keep_count" not in listing      # the next warm-ups


ACT1 = ["slime", "knight", "sorting_sage", "twin_archivists", "count_aggregor", "nested_lich"]


def warm_ups(beaten, picks=None):
    """The warm-ups on the board, by region, for a save that has beaten these guardians."""
    from magic import practice
    from save.state import GameState
    state = GameState()
    state.beaten, state.at = list(beaten), "hearth"
    state.story["visited"] = ["glade", "crossroads"]
    if picks:
        state.story["picks"] = {"act2": picks}
    return [(p, needs) for p, needs in practice.board(state) if practice.is_warm_up(p, beaten)]


@pytest.mark.parametrize("beaten", [ACT1[:n] for n in range(7)])
def test_a_warm_up_never_needs_the_idea_it_introduces(beaten):
    found = warm_ups(beaten)
    assert found and all(needs is None for _, needs in found)


def test_act_2_opens_the_warm_ups_of_every_town_she_can_walk_to():
    towns = {p.region for p, _ in warm_ups(ACT1)}
    assert towns == {"gravesend", "scriptorium", "hoardmoor", "drafting_halls"}


def test_act_2_opens_only_the_towns_she_picked():
    found = warm_ups(ACT1 + ["hoarder"], ["hoardmoor", "scriptorium"])
    assert {p.region for p, _ in found} == {"scriptorium"}


def test_the_clocktower_waits_for_the_four_towns():
    town = ["gravedigger", "scribe", "hoarder", "architect"]
    assert {p.region for p, _ in warm_ups(ACT1 + town)} == {"clocktower"}
    assert "clocktower" not in {p.region for p, _ in warm_ups(ACT1 + town[1:])}


def test_the_board_scrolls_to_every_entry_and_keeps_the_focus(board):
    count = len(board.scene.entries())
    board.scene.choice = 0
    for _ in range(count - 1):
        key(board, pygame.K_DOWN)
    assert board.scene.choice == count - 1 and board.scene.top == count - BoardScene.ROWS
    board.draw()


def test_a_right_answer_pays_and_is_marked(board):
    open_puzzle(board, "asteria_nell")
    board.scene.editor.set_text("SELECT * FROM orders LIMIT 4")
    key(board, pygame.K_RETURN, pygame.KMOD_LCTRL)
    assert board.scene.finished and board.state.coins == 8
    board.draw()
    key(board, pygame.K_RETURN)
    assert isinstance(board.scene, BoardScene)
    assert "asteria_nell" in board.state.story["solved"]
    board.draw()


def test_a_wrong_answer_shows_a_hint_and_tires(board):
    open_puzzle(board, "asteria_wenna")
    board.scene.editor.set_text("SELECT field FROM ledger LIMIT 4")
    key(board, pygame.K_RETURN, pygame.KMOD_LCTRL)
    assert board.scene.error and not board.scene.finished
    assert board.fatigue.value > 0.2
    board.draw()


def test_a_cloze_takes_only_the_missing_word(board):
    open_puzzle(board, "asteria_cloze")
    type_text(board, "LIMIT")
    key(board, pygame.K_RETURN, pygame.KMOD_LCTRL)
    assert board.scene.finished
    board.draw()


def test_golf_shows_the_companions_query_and_the_par(board):
    open_puzzle(board, "asteria_golf")
    board.scene.editor.set_text("SELECT name FROM spells LIMIT 4")
    key(board, pygame.K_RETURN, pygame.KMOD_LCTRL)
    assert not board.scene.finished and "Par" in board.scene.feedback      # a heavy bag
    assert board.state.story["golf"]["asteria_golf"] == [4, 12]
    board.scene.editor.set_text("SELECT name FROM spells LIMIT 1")
    key(board, pygame.K_RETURN, pygame.KMOD_LCTRL)
    assert board.scene.finished and "SELECT name FROM spells LIMIT 1" in board.scene.feedback
    assert board.state.story["golf"]["asteria_golf"] == [1, 3]


def test_f5_tries_for_free_and_the_prompt_stays(board):
    open_puzzle(board, "asteria_below")
    prompt = board.scene.line
    board.scene.editor.set_text("SELECT AVG(harvest) FROM villagers")
    key(board, pygame.K_F5)
    assert board.scene.rows == [(57.5,)] and not board.scene.error
    assert board.fatigue.value == 0.2 and board.scene.line == prompt
    assert board.scene.editor.text == "SELECT AVG(harvest) FROM villagers"
    board.draw()
    key(board, pygame.K_F3)                       # the full view, then any key closes it
    assert board.scene.expanded
    board.draw()
    key(board, pygame.K_SPACE)
    assert not board.scene.expanded


def test_a_long_result_scrolls_and_says_where_it_is(board):
    open_puzzle(board, "asteria_wenna")
    board.scene.editor.set_text("SELECT field FROM ledger LIMIT 20")
    key(board, pygame.K_F5)
    key(board, pygame.K_PAGEDOWN)
    assert board.scene.result_top == 6
    board.draw()


def test_the_hearth_has_a_notice_board():
    pygame.init()
    g = Game(render.Canvas(), seed=2, audio=Silent())
    g.state.beaten = ["slime"]
    g.switch(HearthScene(g, "knight"))
    for _ in range(40):
        if not isinstance(g.scene, DialogueScene):
            break
        key(g, pygame.K_RETURN)
    labels = [label for label, _ in g.scene.items()]
    g.scene.choice = labels.index("Notice board")
    key(g, pygame.K_RETURN)
    assert isinstance(g.scene, BoardScene)
    key(g, pygame.K_ESCAPE)
    assert isinstance(g.scene, HearthScene)
