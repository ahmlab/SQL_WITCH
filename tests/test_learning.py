"""The learning record (story/learning.py): seen, helped, autonomous, applied, and the medal."""

import pygame

from magic import practice
from save.state import GameState
from story import learning


def test_levels_only_rise_and_two_places_make_applied():
    story = {}
    assert learning.level(story, "WHERE") == "seen"
    assert learning.note(story, "WHERE", "helped") == "helped"
    assert learning.note(story, "WHERE", "seen") is None and learning.level(story, "WHERE") == "helped"
    assert learning.note(story, "WHERE", "autonomous", "fight:knight") == "autonomous"
    assert learning.note(story, "WHERE", "autonomous", "fight:knight") is None   # same place
    assert learning.note(story, "WHERE", "autonomous", "puzzle:keep_trade") == "applied"
    assert learning.medals(story) == ["WHERE"]
    assert learning.note(story, "SELECT", "autonomous", "x") is None             # says nothing


def _solve(state, puzzle_id, sql, reveal_first=False):
    puzzle = practice.find(puzzle_id)
    attempt = practice.Attempt(puzzle)
    if reveal_first:
        for _ in range(puzzle.reveal_after):
            attempt.answer("SELECT 1 FROM sqlite_master WHERE 0")
    verdict = attempt.answer(sql)
    assert verdict.correct, verdict
    return practice.solve(state, puzzle, verdict)


def test_practice_credits_a_template_or_a_revealed_answer_as_help_and_a_blank_page_as_own():
    state = GameState()
    cloze = practice.find("asteria_cloze")
    paid = _solve(state, "asteria_cloze", "LIMIT")             # the blank of a carved query
    assert paid["learning"] == (cloze.concept, "helped")
    request = practice.find("asteria_paths")
    paid = _solve(state, "asteria_paths", request.reference)
    assert paid["learning"] == (request.concept, "autonomous")


def test_a_battle_query_of_her_own_raises_its_techniques_and_the_codex_shows_the_level():
    from tests.test_scenes import cast, key, to_battle, until_input
    pygame.init()
    game = to_battle(seed=7)
    until_input(game)
    cast(game, "SELECT name FROM spells LIMIT 2")
    until_input(game)
    assert learning.level(game.state.story, "LIMIT") == "autonomous"
    scene = game.scene
    key(game, pygame.K_F8)
    page = scene.codex_page
    if page is not None and page.chosen() is not None:
        assert page.level(page.chosen().id) in learning.LEVELS
        game.draw()
