"""The world map (prompt 08 §5): unlock order, Act 2 picks, fast travel, the walk, the save."""

import pygame
import pytest

from engine import render
from engine.audio import Silent
from engine.encounter import EncounterScene
from engine.hearth import HearthScene
from engine.scenes import BattleScene, DialogueScene, Game
from engine.worldmap import WALK_MS, MapScene
from magic import worldmap
from save.state import GameState


def state(*beaten, at="slime"):
    return GameState(at=at, beaten=list(beaten))


def test_regions_unlock_in_order():
    assert worldmap.unlocked(state(at="tutorial")) == {"glade"}
    assert worldmap.unlocked(state()) == {"glade", "asteria"}
    assert "keep" in worldmap.unlocked(state("slime")) and \
        "library" not in worldmap.unlocked(state("slime"))
    assert worldmap.next_region(state()) == "asteria"
    assert worldmap.next_region(state("slime")) == "keep"


def test_act2_picks_two_then_the_other_two_then_the_clocktower():
    s = state("slime", "knight", "sorting_sage", "twin_archivists", "count_aggregor", "nested_lich")
    s.story["visited"] = ["crossroads"]
    four = {"gravesend", "scriptorium", "hoardmoor", "drafting_halls"}
    assert four <= worldmap.unlocked(s)
    worldmap.pick(s, "scriptorium")
    worldmap.pick(s, "hoardmoor")
    assert worldmap.unlocked(s) & four == {"scriptorium", "hoardmoor"}
    s.beaten += ["scribe", "hoarder"]
    assert four <= worldmap.unlocked(s) and "clocktower" not in worldmap.unlocked(s)
    s.beaten += ["gravedigger", "architect"]
    assert "clocktower" in worldmap.unlocked(s)


def test_fast_travel_only_to_cleared_regions():
    s = state("slime")
    assert worldmap.can_fast_travel(s, "asteria")
    assert not worldmap.can_fast_travel(s, "keep")
    assert not worldmap.can_walk(s, "library")


def test_the_save_records_the_position():
    s = state("slime")
    worldmap.arrive(s, "keep")
    back = GameState.from_dict(s.to_dict())
    assert back.region == "keep" and back.position == worldmap.REGIONS["keep"]["at"]


def test_the_road_encounter_is_seeded_per_visit():
    assert worldmap.encounter_on_road(5, "asteria", 2) == worldmap.encounter_on_road(5, "asteria", 2)
    met = {worldmap.encounter_on_road(5, "asteria", v) for v in range(30)}
    assert {"ink_mites", "grain_weevil"} <= met and None in met
    assert worldmap.encounter_on_road(5, "keep", 0) is None        # no table on that road


# ------------------------------------------------------------------ on screen

def key(game, k):
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0))


@pytest.fixture
def game():
    pygame.init()
    g = Game(render.Canvas(), seed=2, audio=Silent())
    g.state.beaten = ["slime"]
    worldmap.arrive(g.state, "asteria")
    return g


def walk(game):
    for _ in range(int(WALK_MS / 16) + 20):
        if not isinstance(game.scene, MapScene):
            return
        game.update(16)


def test_the_walk_goes_to_the_next_guardian_and_tires_a_little(game):
    game.switch(MapScene(game, "knight"))
    game.draw()
    assert game.scene.target == "keep"
    before = game.fatigue.value
    game.scene.walking = None
    game.scene.set_out()
    game.scene.walking["encounter"] = None                 # the road is quiet this time
    walk(game)
    assert isinstance(game.scene, DialogueScene) and game.scene.guardian == "knight"
    assert game.state.region == "keep" and game.fatigue.value > before


def test_a_road_encounter_interrupts_the_walk_and_then_it_goes_on(game):
    game.switch(MapScene(game, "knight"))
    game.scene.set_out()
    game.scene.walking["encounter"] = "ink_mites"
    walk(game)
    assert isinstance(game.scene, EncounterScene)
    game.scene.finish()                                    # back to the road
    assert isinstance(game.scene, MapScene) and game.scene.message
    walk(game)
    assert isinstance(game.scene, DialogueScene)


def test_the_map_table_fast_travels_to_a_cleared_region(game):
    worldmap.arrive(game.state, "keep")
    game.switch(MapScene(game, mode="travel", back=lambda: None))
    assert game.scene.options == ["glade", "asteria"]
    game.scene.choice = 1
    key(game, pygame.K_RETURN)
    assert isinstance(game.scene, HearthScene) or isinstance(game.scene, DialogueScene)
    assert game.state.region == "asteria"


def test_after_the_last_built_guardian_the_road_ends_at_the_title(game):
    from ai.roster import ORDER
    game.state.beaten = list(ORDER)
    game.state.story["visited"] = ["crossroads"]          # the one place with no guardian
    game.switch(MapScene(game, None))
    assert game.scene.target is None
    game.draw()
    key(game, pygame.K_RETURN)
    from engine.scenes import TitleScene
    assert isinstance(game.scene, TitleScene)
