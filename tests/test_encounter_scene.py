"""Minor encounters on screen (prompt 08 §4)."""

import pygame

from engine import render
from engine.audio import Silent
from engine.encounter import EncounterScene, encounter_seed
from engine.scenes import Game


def play(game, sql):
    for _ in range(60 * 120):
        game.update(16)
        scene = game.scene
        if not isinstance(scene, EncounterScene):
            return
        if scene.phase == "input":
            for ch in sql:
                game.handle(pygame.event.Event(pygame.TEXTINPUT, text=ch))
            game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN,
                                           mod=pygame.KMOD_LCTRL))


def test_seeds_differ_per_visit_and_repeat_per_visit():
    assert encounter_seed(1, "ink_mites", 0) == encounter_seed(1, "ink_mites", 0)
    assert encounter_seed(1, "ink_mites", 0) != encounter_seed(1, "ink_mites", 1)


def test_a_precise_witch_clears_the_mites_and_is_paid():
    pygame.init()
    g = Game(render.Canvas(), seed=2, audio=Silent())
    g.state.coins = 0
    said = []
    g.switch(EncounterScene(g, "ink_mites", said.append))
    g.draw()
    play(g, "SELECT name FROM spells LIMIT 4")
    assert said and g.state.coins == 3
    assert g.state.story["encounters"]["ink_mites"] == 1


def test_an_overflowing_witch_sees_them_scatter_and_loses_nothing():
    pygame.init()
    g = Game(render.Canvas(), seed=2, audio=Silent())
    g.state.coins = 0
    said = []
    g.switch(EncounterScene(g, "ink_mites", said.append))
    play(g, "SELECT name FROM spells")
    assert said and g.state.coins == 0


def test_the_weevil_draws():
    pygame.init()
    g = Game(render.Canvas(), seed=2, audio=Silent())
    g.switch(EncounterScene(g, "grain_weevil", lambda line: None))
    g.update(16)
    g.draw()
