"""The whole story road (Acts 1-3): every region built, every guardian on it, a complete
playthrough by the map's own rules, the Crossroads scene, the ending."""

import pygame
import pytest

from ai.roster import GUARDIANS, ORDER, next_guardian
from magic import worldmap
from save.state import GameState
from sim.bots import expert, play


def test_every_story_guardian_has_a_built_region_and_its_scenes():
    from story.scenes import legacy
    lines = legacy()
    for key in ORDER:
        region = worldmap.region_of(key)
        assert region and worldmap.REGIONS[region]["built"], key
        assert key in GUARDIANS
        if key not in ("slime", "knight"):          # the first two live in the intro script
            assert f"{key}_victory" in lines and f"{key}_defeat" in lines, key


def test_next_guardian_skips_what_is_beaten_and_ends_with_none():
    assert next_guardian("nested_lich") == "gravedigger"
    assert next_guardian("gravedigger", ["scribe"]) == "hoarder"
    assert next_guardian("architect", ORDER[:6] + ["hoarder"]) == "gravedigger"
    assert next_guardian("null", ORDER) is None


def test_a_complete_playthrough_reaches_the_end_of_the_road():
    """From the tutorial to NULL by the map's rules (the first walkable region each time, the
    Act 2 picks included), each guardian beaten by the expert bot within a few tries."""
    state = GameState(at="tutorial")
    state.beaten = []
    worldmap.arrive(state, worldmap.DATA["start"])
    state.at = ORDER[0]
    seen = []
    for _ in range(40):
        region = worldmap.next_region(state)
        if region is None:
            break
        assert worldmap.can_walk(state, region)
        worldmap.arrive(state, region)
        seen.append(region)
        guardian = worldmap.REGIONS[region]["guardian"]
        if guardian is None:
            continue                                  # the Crossroads: a scene, no fight
        assert guardian == state.at or state.at in ORDER
        won = any(play(guardian, expert(), seed).winner == "ada" for seed in range(6))
        assert won, guardian
        state.beaten.append(guardian)
        state.at = next_guardian(guardian, state.beaten) or "end"
    assert set(state.beaten) == set(ORDER) and state.at == "end"
    assert seen.index("crossroads") < seen.index("gravesend")
    assert seen[-3:] == ["clocktower", "foundry", "null_sea"]
    assert set(state.story["picks"]["act2"]) <= {"gravesend", "scriptorium", "hoardmoor",
                                                 "drafting_halls"}


# ------------------------------------------------------------------ on screen

def _game():
    from engine import render
    from engine.audio import Silent
    from engine.scenes import Game
    pygame.init()
    return Game(render.Canvas(), seed=2, audio=Silent())


def _enter(game):
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="\r"))
    game.handle(pygame.event.Event(pygame.KEYUP, key=pygame.K_RETURN, mod=0, unicode="\r"))


def _walk(game):
    """Set out and arrive, with no minor encounter on the road."""
    from engine.worldmap import MapScene
    _enter(game)                                       # set out
    game.scene.walking["encounter"] = None
    for _ in range(400):
        if not isinstance(game.scene, MapScene):
            return
        game.update(50)


def test_the_crossroads_plays_its_scene_once_then_the_hearth():
    from engine.hearth import HearthScene
    from engine.scenes import DialogueScene
    from engine.worldmap import MapScene
    game = _game()
    game.state.beaten = ORDER[:6]
    worldmap.arrive(game.state, "crypt")
    game.switch(MapScene(game, "gravedigger"))
    assert game.scene.target == "crossroads"
    _walk(game)
    assert isinstance(game.scene, DialogueScene) and game.scene.key == "crossroads"
    for _ in range(40):
        if not isinstance(game.scene, DialogueScene):
            break
        _enter(game)
        _enter(game)
    assert isinstance(game.scene, HearthScene)
    assert "crossroads" in worldmap.cleared(game.state)
    assert set(worldmap.unlocked(game.state)) >= {"gravesend", "scriptorium", "hoardmoor",
                                                  "drafting_halls"}


@pytest.mark.parametrize("choice, node", [(0, "ending_home"), (1, "ending_stay")])
def test_after_null_the_ending_asks_home_or_stay_and_then_the_title(choice, node):
    from engine.scenes import DialogueScene, ResultScene, TitleScene
    from magic.battle import Battle
    game = _game()
    game.state.beaten = ORDER[:-1]
    battle = Battle(seed=1, guardian="null")
    battle.winner = "ada"
    game.switch(ResultScene(game, battle))
    _enter(game)
    scene = game.scene
    assert isinstance(scene, DialogueScene) and scene.key == "null_after"
    for _ in range(20):
        if scene.choice is not None and scene.index == len(scene.lines) - 1:
            break
        _enter(game)
    scene._choose(choice)
    assert any(node in line["key"] for line in scene.lines)
    for _ in range(40):
        if not isinstance(game.scene, DialogueScene):
            break
        _enter(game)
        _enter(game)
    assert isinstance(game.scene, TitleScene)
