"""Juice (prompt 12, engine/juice.py, data/fx.json, docs/JUICE.md).

Effects are off in the rest of the suite (conftest: SQL_WITCH_FX=0); here they are on. Every
effect fires once on its event, can be skipped, is suppressed under reduced motion, keeps to the
budget, and never touches the battle's random generator.
"""

from collections import Counter

import pygame
import pytest

from engine import juice
from magic.battle import Battle
from sim.bots import first_attempt_satchel

FOUR = "SELECT name FROM spells WHERE kind = 'attack' ORDER BY mp_cost LIMIT 4"
TWELVE = "SELECT name FROM spells"


@pytest.fixture(autouse=True)
def effects_on(monkeypatch):
    monkeypatch.setenv("SQL_WITCH_FX", "1")


def ada_battle(guardian="slime", seed=1) -> Battle:
    b = Battle(seed=seed, guardian=guardian, inventory=first_attempt_satchel(guardian))
    while b.whose_turn != "ada":
        b.foe_act()
    return b


# ------------------------------------------------------------------ reading the query

def test_keywords_are_read_in_order_and_never_inside_strings():
    sql = "SELECT name FROM spells WHERE name = 'SELECT FROM' ORDER BY power DESC LIMIT 2"
    assert juice.keywords_in(sql) == ["SELECT", "FROM", "WHERE", "ORDER", "BY", "DESC", "LIMIT"]


@pytest.mark.parametrize("text, closed", [
    ("SELECT name FROM spells", True),
    ("SELECT name FROM", False),
    ("SELECT name FROM spells LIMIT 4", True),
    ("SELECT name FROM spells WHERE kind = 'attack'", True),
    ("SELECT name FROM spells WHERE kind = 'att", False),
    ("SELECT name FROM spells WHERE kind =", False),
    ("SELECT name FROM spells WHERE mp_cost <= 6", True),
    ("SELECT name", False),
])
def test_a_clause_resolves_only_when_it_is_whole(text, closed):
    assert juice.clause_closed(text) is closed


# ------------------------------------------------------------------ the sequence

def test_the_phases_come_in_order_and_a_four_row_cast_keeps_the_budget():
    report = ada_battle().ada_cast(FOUR)
    seq = juice.build(report)
    order = ["incantation", "ink", "write", "release", "overflow", "impact"]
    starts = [seq.phases[p][0] for p in order]
    assert starts == sorted(starts)
    assert seq.total_ms <= juice.settings()["budget_ms"]
    kinds = Counter(c.kind for c in seq.cues)
    assert kinds["release"] == len(report.casts) == 4
    assert kinds["keyword"] == len(juice.keywords_in(FOUR))
    assert kinds["drip"] == 0 and kinds["impact"] == 1


def test_a_twelve_row_overflow_keeps_the_budget_and_drains_what_it_cost():
    report = ada_battle().ada_cast(TWELVE)
    assert report.overflow == 8
    seq = juice.build(report)
    assert seq.total_ms <= juice.settings()["budget_ms"]
    drips = [c for c in seq.cues if c.kind == "drip"]
    assert len(drips) == 8
    assert sum(c.data["mp"] for c in drips) == sum(f.mp_paid for f in report.fizzles
                                                  if f.reason == "overflow")


def test_a_sequence_too_long_is_compressed_to_the_budget(monkeypatch):
    slow = dict(juice.settings()["cast"], incant_ms=900)
    monkeypatch.setitem(juice.settings(), "cast", slow)
    seq = juice.build(ada_battle().ada_cast(TWELVE))
    assert seq.total_ms == juice.settings()["budget_ms"]
    assert max(c.at for c in seq.cues) <= seq.total_ms


def test_no_sequence_when_effects_are_off_or_for_a_free_look(monkeypatch):
    b = ada_battle()
    look = b.ada_cast("SELECT name, weakness FROM enemies")
    assert not look.ends_turn and juice.build(look) is None
    monkeypatch.setenv("SQL_WITCH_FX", "0")
    assert juice.build(b.ada_cast(FOUR)) is None


# ------------------------------------------------------------------ on screen

def scene(guardian="slime", motion=True):
    from engine import render
    from engine.audio import Silent
    from engine.scenes import BattleScene, Game
    pygame.init()
    game = Game(render.Canvas(), seed=2, audio=Silent())
    game.settings.screen_shake = game.settings.flashes = motion
    s = BattleScene(game, guardian)
    game.switch(s)
    for _ in range(2000):
        if s.phase == "input" and not s.beats and s.beat is None:
            break
        game.update(50)
    return game, s


def play_sequence(game, s, sql, step=16, watch=None):
    fired = []
    original = s._cue

    def record(cue, quiet=False):
        fired.append((id(cue), cue.kind, quiet))
        original(cue, quiet)
    s._cue = record
    s.editor.set_text(sql)
    s.cast(sql)
    seq = s.sequence
    for _ in range(1000):
        game.update(step)
        if watch:
            watch(s)
        if s.sequence is None:
            break
    return seq, fired


def test_every_cue_fires_exactly_once_and_the_narration_waits_for_it():
    game, s = scene()
    seq, fired = play_sequence(game, s, FOUR)
    assert seq is not None and seq.done
    ids = [f[0] for f in fired]
    assert len(ids) == len(set(ids)) == len(seq.cues)
    assert Counter(k for _, k, _ in fired) == Counter(c.kind for c in seq.cues)
    played = Counter(game.audio.played)
    assert played["release"] == 4 and played["ink"] >= 4


def test_any_key_skips_the_sequence_and_what_is_left_happens_without_show():
    game, s = scene()
    fired = []
    original = s._cue
    s._cue = lambda cue, quiet=False: (fired.append((cue.kind, quiet)), original(cue, quiet))
    s.editor.set_text(TWELVE)
    s.cast(TWELVE)
    report = s.grimoire.report
    lost = sum(f.mp_paid for f in report.fizzles if f.reason == "overflow")
    for _ in range(5):
        game.update(16)
    before = Counter(game.audio.played)
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode=" "))
    assert s.sequence is None and s.sequence_beat is None
    assert any(quiet for _, quiet in fired)
    assert Counter(game.audio.played) - before == Counter()     # skipped cues are silent
    # The drips drained what the overflow cost; the narration's MP beat shows the rest.
    assert s.shown["ada"][1] == report.mp_before - lost
    assert not s.fx.projectiles


def test_reduced_motion_suppresses_every_moving_effect():
    game, s = scene(motion=False)
    seen = Counter()

    def watch(scene_):
        seen["sparks"] += len(scene_.fx.sparks)
        seen["projectiles"] += len(scene_.fx.projectiles)
        seen["moving"] += sum(k in juice.Overlays.MOVING for k in scene_.overlays.kinds())
        seen["hitstop"] += scene_.hitstop > 0
    play_sequence(game, s, TWELVE, watch=watch)
    for _ in range(200):                     # and the hits that follow
        game.update(16)
        watch(s)
    assert all(v == 0 for v in seen.values()), seen
    assert s.flash["foe"] == 0


def test_the_sequence_never_touches_the_battle_rng():
    game, s = scene()
    s.editor.set_text(FOUR)
    s.cast(FOUR)
    state = s.battle.rng.getstate()
    for _ in range(1000):
        game.update(16)
        if s.sequence is None:
            break
    assert s.battle.rng.getstate() == state


def test_writes_get_their_own_beat():
    game, s = scene("hoarder")
    sql = "DELETE FROM clutter WHERE keepsake = 0"
    seen = set()

    def watch(scene_):
        seen.update((o.kind, o.data.get("verb")) for o in scene_.overlays.items)
    seq, fired = play_sequence(game, s, sql, watch=watch)
    assert ("band", "delete") in seen
    assert "write_delete" in game.audio.played


def test_the_codex_pulses_once_per_technique_per_run():
    game, s = scene()
    play_sequence(game, s, FOUR)
    assert "pulse" in s.overlays.kinds()
    assert {"LIMIT", "WHERE"} <= game.techniques_used
    pulses = len([o for o in s.overlays.items if o.kind == "pulse"])
    s._codex_pulse(s.battle.ada_cast(FOUR) if s.battle.whose_turn == "ada" else s.grimoire.report)
    assert len([o for o in s.overlays.items if o.kind == "pulse"]) == pulses


def test_super_effective_is_bigger_and_chimes_and_immune_shows_a_zero():
    game, s = scene()
    s._hit("foe", 40, False, "Ember", 2.0)()
    assert s.popups[-1].scale == juice.settings()["impact"]["super_scale"]
    s._hit("foe", 0, False, "Ember", 0.0)()
    assert s.popups[-1].text == "0"
    s._hit("foe", 30, True, "Ember", 1.0)()
    assert s.hitstop == juice.settings()["impact"]["hitstop_ms"]


def test_rewind_flips_the_page_and_a_scroll_is_sealed():
    game, s = scene()
    s.cast("SELECT name FROM spells WHERE name = 'Ember'")
    s.skip_sequence()
    for _ in range(2000):
        game.update(50)
        if s.phase == "input" and not s.beats and s.beat is None:
            break
    s.toggle_rewind()
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode=""))
    assert "rewind" in game.audio.played and "flip" in s.overlays.kinds()
    for _ in range(2000):
        game.update(50)
        if s.phase == "input" and not s.beats and s.beat is None:
            break
    s.last_cast = FOUR
    s.battle.spellbook.can_save = lambda sql: True
    s.battle.spellbook.save = lambda sql: "scroll_one"
    s.save_scroll()
    assert "seal" in game.audio.played and "seal" in s.overlays.kinds()


def test_keystrokes_leave_wet_ink_lean_the_quill_and_resolve_clauses():
    game, s = scene()
    s.editor.set_text("")

    def type_text(text):
        for ch in text:
            game.handle(pygame.event.Event(pygame.TEXTINPUT, text=ch))
    type_text("SELECT name FROM spells")
    assert s.editor.wet is not None and s.editor.tilt[0] == 1
    assert s.fx.sparks                                   # splash and sparks
    type_text(" ")
    assert "resolve" in game.audio.played
    game.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_BACKSPACE, mod=0, unicode=""))
    assert s.editor.tilt[0] == -1 and "smudge" in s.overlays.kinds()


def test_the_hearth_fire_crackles_now_and_then():
    from engine.audio import Silent
    from engine import render
    from engine.hearth import HearthScene
    from engine.scenes import Game
    pygame.init()
    game = Game(render.Canvas(), seed=3, audio=Silent())
    hearth = HearthScene(game)
    for _ in range(400):                                 # 20 seconds
        hearth.update(50)
    assert Counter(game.audio.played)["crackle"] >= 5


def test_the_tutorial_fades_its_typing_smudges_too():
    from engine import render
    from engine.audio import Silent
    from engine.scenes import Game
    from engine.tutorial_scene import TutorialScene
    pygame.init()
    game = Game(render.Canvas(), seed=2, audio=Silent())
    tut = TutorialScene(game)
    game.switch(tut)
    tut.overlays.add("smudge", tut.time, 100, (10, 120, 4, 6))
    for _ in range(10):
        game.update(50)
    game.draw()
    assert "smudge" not in tut.overlays.kinds()
