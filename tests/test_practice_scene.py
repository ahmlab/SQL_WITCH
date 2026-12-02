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


def test_the_board_is_empty_of_asteria_before_the_slime():
    pygame.init()
    g = Game(render.Canvas(), seed=2, audio=Silent())
    scene = BoardScene(g, lambda line="": None)
    assert [p.kind for p in scene.entries()] == ["board"]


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
    assert board.scene.finished and "SELECT name FROM spells LIMIT 1" in board.scene.line
    assert board.state.story["golf"]["asteria_golf"] == [4, 12]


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
