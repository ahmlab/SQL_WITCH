"""The tactical rematch from the map table (docs/WORLD_MAP.md): R over a cleared region fights
its guardian again at full strength, and the story stays where it was."""

import pygame
import pytest

from engine import render
from engine.audio import Silent
from engine.scenes import BattleScene, Game, ResultScene
from engine.worldmap import MapScene


@pytest.fixture
def table():
    pygame.init()
    game = Game(render.Canvas(), seed=2, audio=Silent())
    state = game.state
    state.beaten, state.at, state.region = ["slime", "knight"], "sorting_sage", "keep"
    state.coins, state.inventory = 10, {"Healing Herb": 1}
    state.story["visited"] = ["glade", "asteria", "keep"]
    game.back = []
    game.switch(MapScene(game, mode="travel", back=lambda *a: game.back.append(a)))
    return game


def press(game, key):
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0))


def test_r_starts_a_tactical_fight_and_the_story_does_not_move(table):
    assert table.scene.target == "keep"
    table.draw()
    press(table, pygame.K_r)
    scene = table.scene
    assert isinstance(scene, BattleScene) and scene.key == "knight"
    assert scene.battle.state.rules.get("tactical")
    assert table.state.at == "sorting_sage"
    table.draw()


@pytest.mark.parametrize("winner", ["ada", "foe"])
def test_a_rematch_pays_nothing_costs_nothing_and_returns_to_the_table(table, winner):
    press(table, pygame.K_r)
    table.scene.battle.winner = winner
    table.scene.finish()
    result = table.scene
    assert isinstance(result, ResultScene) and result.drops == {} and result.coins == 0
    table.draw()
    press(table, pygame.K_RETURN)
    assert isinstance(table.scene, MapScene) and table.scene.mode == "travel"
    state = table.state
    assert (state.at, state.coins, state.inventory) == ("sorting_sage", 10, {"Healing Herb": 1})
    assert state.beaten == ["slime", "knight"] and not state.retries


def test_a_place_with_no_guardian_offers_no_rematch(table):
    table.scene.choice = table.scene.options.index("glade")
    press(table, pygame.K_r)
    assert isinstance(table.scene, MapScene)
    table.draw()


def test_the_road_offers_no_rematch(table):
    table.switch(MapScene(table, "sorting_sage"))
    press(table, pygame.K_r)
    assert isinstance(table.scene, MapScene)


@pytest.mark.parametrize("locale", ["en", "es", "zh-Hans", "zh-Hant"])
def test_the_rematch_line_fits_the_maps_panel(locale):
    from i18n import CATALOG, t
    from i18n.width import wrap
    before = CATALOG.locale
    try:
        CATALOG.set_locale(locale)
        assert len(wrap(t("map.rematch"), 74)) == 1
    finally:
        CATALOG.set_locale(before)


def test_a_rematch_leaves_the_fatigue_as_it_was(table):
    before = table.fatigue.value
    press(table, pygame.K_r)
    table.fatigue.value = 0.95                              # a long fight tires
    table.scene.battle.winner = "ada"
    table.scene.finish()
    press(table, pygame.K_RETURN)
    assert table.fatigue.value == before and table.state.fatigue == before
