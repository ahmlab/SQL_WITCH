"""Adaptive music (prompt 11): stems, states, the director, leitmotifs and the MIDI hand-over."""

import json
import math
import random

import pytest

pygame = pytest.importorskip("pygame")

from engine import render
from engine.audio import STEM_CHANNELS, Audio, Silent
from engine.music import MusicDirector, StemMix, load
from engine.scenes import DANGER_OFF_ABOVE, BattleScene, Game
from story.script import evaluate
from tools import make_music, midi
from tools.make_music import FORBIDDEN, MIDI_DIR, STEM_PIECES, STEMS_DIR, builders

DATA = load()
HEARTH = DATA["pieces"]["hearth_evening"]


@pytest.fixture(scope="module", autouse=True)
def pygame_up():
    pygame.init()
    pygame.display.set_mode((320, 180))
    yield
    pygame.quit()


def samples(path) -> list[float]:
    """A stem as the mixer decodes it, one channel, at the file's own rate (22.05 kHz): with a
    44.1 kHz mixer every other frame is an original sample."""
    import numpy as np
    sound = pygame.mixer.Sound(str(path))
    frames = np.frombuffer(sound.get_raw(), dtype=np.int16).reshape(-1, 2)[:, 0]
    step = max(1, pygame.mixer.get_init()[0] // make_music.RATE)
    return frames[::step].astype(float) / 32768


def stem_file(piece: dict, stem: str):
    for ext in (".ogg", ".wav"):
        path = make_music.OUT / piece["folder"] / f"{stem}{ext}"
        if path.exists():
            return path
    raise AssertionError(f"no file for stem {stem} in {piece['folder']}")


def mixer_up() -> bool:
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        return True
    except pygame.error:
        return False


# ------------------------------------------------------------------ the data

def test_every_state_names_a_real_piece_and_every_stem_of_it():
    for name, spec in DATA["states"].items():
        assert spec.get("compose") or "theme" in spec or "sting" in spec or "piece" in spec, name
        if "piece" in spec:
            piece = DATA["pieces"][spec["piece"]]
            assert set(spec["gains"]) == set(piece["stems"]), name
            assert all(0.0 <= g <= 1.0 for g in spec["gains"].values()), name


def test_every_context_rule_is_readable_and_leads_to_a_state():
    variables = {"hp": 0.5, "integrity": "intact", "fatigue": "rested", "time": "day",
                 "reading": False}
    for context in DATA["contexts"].values():
        assert context["default"] in DATA["states"]
        for rule in context["rules"]:
            assert rule["state"] in DATA["states"]
            evaluate(rule["enter"], variables)
            evaluate(rule["leave"], variables)


def test_the_states_the_story_needs_are_all_declared():
    wanted = {"explore", "battle_calm", "battle_tense", "battle_danger", "battle_victory_sting",
              "hearth_evening", "hearth_night", "letter", "revelation", "finale_direct",
              "finale_doubt"}
    assert wanted <= set(DATA["states"])


def test_the_danger_rule_matches_the_red_hp_bar():
    rule = DATA["contexts"]["battle"]["rules"][0]
    assert rule["state"] == "battle_danger"
    assert evaluate(rule["enter"], {"hp": render.HP_DANGER - 0.001})
    assert not evaluate(rule["enter"], {"hp": render.HP_DANGER})
    assert evaluate(rule["leave"], {"hp": DANGER_OFF_ABOVE + 0.001})
    assert not evaluate(rule["leave"], {"hp": DANGER_OFF_ABOVE})


# ------------------------------------------------------------------ StemMix: one clock, bar lines

def test_stems_stay_sample_aligned_after_ten_minutes_of_play():
    """Every stem has the same number of samples, so looping wraps them together: after ten
    minutes of uneven frames, each stem's sample index is the same number."""
    assert mixer_up()
    lengths = {stem: len(pygame.mixer.Sound(str(stem_file(HEARTH, stem))).get_raw())
               for stem in HEARTH["stems"]}
    assert len(set(lengths.values())) == 1
    frames = next(iter(lengths.values())) // 4
    rate = pygame.mixer.get_init()[0]
    assert frames == round(HEARTH["bars"] * HEARTH["bar_ms"] / 1000 * rate)
    mix = StemMix(HEARTH["stems"], HEARTH["bar_ms"], HEARTH["bars"])
    rng, elapsed = random.Random(4), 0
    while elapsed < 10 * 60 * 1000:
        dt = rng.choice((16, 16, 17, 33, 50))
        mix.advance(dt)
        elapsed += dt
    assert mix.clock == elapsed
    index = {stem: (elapsed * rate // 1000) % (lengths[stem] // 4) for stem in HEARTH["stems"]}
    assert len(set(index.values())) == 1
    assert math.isclose(mix.position(), elapsed % mix.length_ms)


def test_a_cross_fade_starts_on_the_next_bar_line():
    mix = StemMix(HEARTH["stems"], HEARTH["bar_ms"], HEARTH["bars"],
                  DATA["states"]["hearth_evening"]["gains"])
    rng = random.Random(9)
    for _ in range(40):
        mix.advance(rng.randint(1, 5000))
        mix.set_target({s: rng.random() for s in HEARTH["stems"]}, 2250)
        f = mix.fade
        assert f.start >= mix.clock
        assert f.start - mix.clock < HEARTH["bar_ms"]
        assert math.isclose(f.start / HEARTH["bar_ms"], round(f.start / HEARTH["bar_ms"]))
        before = mix.gains()
        mix.advance(f.start - mix.clock)               # nothing moves before the bar line
        assert mix.gains() == pytest.approx(before)


def test_gains_glide_without_jumps_and_arrive():
    mix = StemMix(["a", "b"], 1000, 8, {"a": 1.0, "b": 0.0})
    mix.advance(500)
    mix.set_target({"a": 0.0, "b": 1.0}, 2000)
    last = mix.gains()
    for _ in range(300):
        mix.advance(10)
        now = mix.gains()
        assert all(abs(now[s] - last[s]) <= 10 / 2000 + 1e-9 for s in now)
        last = now
    assert mix.gains() == {"a": 0.0, "b": 1.0} and mix.fade is None


# ------------------------------------------------------------------ the director

def test_a_scripted_battle_goes_calm_tense_danger_and_back():
    director = MusicDirector(DATA)
    seen = []
    for hp in (1.0, 0.8, 0.45, 0.3, 0.2, 0.3, 0.34, 0.4, 0.55, 0.7, 0.9):
        seen.append(director.decide("battle", {"hp": hp, "integrity": "intact",
                                               "fatigue": "rested"}))
    assert seen == ["battle_calm", "battle_calm", "battle_tense", "battle_tense",
                    "battle_danger", "battle_danger", "battle_danger", "battle_tense",
                    "battle_tense", "battle_calm", "battle_calm"]


def test_a_damaged_world_or_a_spent_witch_makes_the_battle_tense():
    for integrity, fatigue in (("damaged", "rested"), ("broken", "rested"), ("intact", "spent")):
        director = MusicDirector(DATA)
        assert director.decide("battle", {"hp": 0.9, "integrity": integrity,
                                          "fatigue": fatigue}) == "battle_tense"


def test_the_battle_scene_follows_the_rules_through_the_real_pipeline():
    game = Game(pygame.Surface((320, 180)), seed=3, audio=Silent())
    scene = BattleScene(game, "slime")
    game.switch(scene)
    ada = scene.battle.state.ada

    def hp(ratio):
        ada.hp = round(ada.max_hp * ratio)
        scene.shown["ada"][0] = ada.hp
        scene.bars["ada"][0] = float(ada.hp)
        for _ in range(3):
            scene.update(16)
    for ratio in (0.9, 0.4, 0.2, 0.45, 0.8):
        hp(ratio)
    states = [e.split()[1] for e in game.audio.music_log if e.startswith("state ")]
    assert states == ["battle_calm", "battle_tense", "battle_danger", "battle_tense",
                      "battle_calm"]
    assert [e for e in game.audio.music_log if e.startswith("danger")] == \
        ["danger on", "danger off"]


def test_the_hearth_plays_evening_night_and_the_letter():
    from engine.hearth import HearthScene, hearth_music
    game = Game(pygame.Surface((320, 180)), seed=3, audio=Silent())
    game.state.story["hour"] = 1                                  # day
    game.switch(HearthScene(game, None, greeted=True))
    assert game.audio.state == "hearth_evening" and game.audio.stem_piece == "hearth_evening"
    hearth_music(game, reading=True)
    assert game.audio.state == "letter"
    game.state.story["hour"] = 3                                  # night
    hearth_music(game)
    assert game.audio.state == "hearth_night"
    assert game.audio.mix.fade.start % HEARTH["bar_ms"] == 0


def test_a_music_direction_in_a_script_sets_a_state_or_plays_a_theme():
    audio = Silent()
    audio.direct("hearth_evening")
    audio.direct("letter")
    assert audio.state == "letter" and audio.stem_piece == "hearth_evening"
    audio.direct("knight")                                    # an older [music knight]
    assert audio.music == "knight" and audio.stem_piece is None


def test_a_state_still_to_compose_keeps_what_plays():
    audio = Silent()
    audio.set_music_state("hearth_evening")
    audio.set_music_state("revelation")
    assert audio.stem_piece == "hearth_evening" and audio.state == "revelation"


def test_a_battle_theme_stops_the_stems():
    audio = Silent()
    audio.set_music_state("hearth_evening")
    audio.play_music("slime")
    assert audio.stem_piece is None and audio.mix is None


def test_the_real_mixer_plays_every_stem_and_follows_the_state():
    audio = Audio()
    if not audio.enabled:
        pytest.skip("no mixer")
    audio.set_music_state("hearth_evening")
    channels = [pygame.mixer.Channel(i) for i in STEM_CHANNELS]
    assert all(c.get_busy() for c in channels)
    audio.update(3000)
    want = DATA["states"]["hearth_evening"]["gains"]
    for stem, channel in audio._stem_channels.items():
        assert channel.get_volume() == pytest.approx(want[stem], abs=0.01)
    audio.set_music_state("hearth_night")
    for _ in range(int((HEARTH["bar_ms"] + 4600) / 50)):
        audio.update(50)
    night = DATA["states"]["hearth_night"]["gains"]
    for stem, channel in audio._stem_channels.items():
        assert channel.get_volume() == pytest.approx(night[stem], abs=0.01)
    audio.stop_music()
    assert audio.stem_piece is None


# ------------------------------------------------------------------ the files

def test_no_clicks_at_the_loop_seam_of_any_stem():
    assert mixer_up()
    import numpy as np
    for stem in HEARTH["stems"]:
        x = samples(stem_file(HEARTH, stem))
        steps = np.abs(np.diff(x))
        seam = abs(x[0] - x[-1])
        assert seam <= max(np.percentile(steps, 99), 0.002), stem
        assert seam < 0.02, stem


def test_stem_pieces_are_as_loud_as_the_mixed_tracks():
    """Within 2 dB: the stems together, against every mixed theme (all at full gain)."""
    assert mixer_up()
    import numpy as np
    total = sum(samples(stem_file(HEARTH, s)) for s in HEARTH["stems"])
    stems_db = 20 * math.log10(float(np.sqrt((total ** 2).mean())))
    for name, (_, filename) in make_music.TRACKS.items():
        x = samples(make_music.OUT / filename)
        db = 20 * math.log10(float(np.sqrt((x ** 2).mean())))
        assert abs(db - stems_db) <= 2.0, name


def test_every_piece_avoids_the_forbidden_pitch_classes():
    for name, build in builders().items():
        assert not {p % 12 for p in build().pitches()} & FORBIDDEN, name


def test_the_stem_pieces_quote_their_leitmotifs():
    arr = STEM_PIECES["hearth_evening"]()
    lead = sorted((n[1], n[3]) for n in arr.notes if n[0] in ("recorder", "fiddle"))
    line = [m for _, m in lead]
    for name in ("marta", "sam"):
        events, _ = make_music.parse(make_music.motif(name),
                                     len(make_music.motif(name).split("|")[0].split()))
        want = [e[2] for e in events]
        assert any(line[i:i + len(want)] == want for i in range(len(line))), name


def test_the_leitmotifs_are_short_and_avoid_the_forbidden_notes():
    with open(make_music.MOTIFS_FILE, encoding="utf-8") as f:
        motifs = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    assert {"marta", "ottokar", "juno", "sam", "automaton", "null"} <= set(motifs)
    for name, spec in motifs.items():
        notes = [tok for tok in spec["notes"].replace("|", " ").split() if tok not in "-."]
        assert 2 <= len(notes) <= 8, name
        assert not {make_music.pitch(n) % 12 for n in notes} & FORBIDDEN, name
        assert spec["meaning"] and spec["key"]


def test_the_stem_folder_holds_exactly_the_declared_stems():
    folder = STEMS_DIR / "hearth_evening"
    assert sorted(p.stem for p in folder.iterdir()) == sorted(HEARTH["stems"])


def test_the_piece_data_matches_the_score():
    arr = STEM_PIECES["hearth_evening"]()
    assert arr.bars == HEARTH["bars"]
    assert math.isclose(arr.slots * arr.eighth * 1000, HEARTH["bar_ms"])
    assert 60 <= arr.seconds <= 80
    assert list(make_music.STEMS) == HEARTH["stems"]


@pytest.mark.slow
def test_the_stems_on_disk_are_what_the_generator_writes():
    """Ogg Vorbis is lossy: the decoded stems must still match the render closely."""
    assert mixer_up()
    import numpy as np
    rendered = make_music.render_stems(STEM_PIECES["hearth_evening"]())
    for stem, want in rendered.items():
        got = samples(stem_file(HEARTH, stem))
        want = np.array(want)
        assert len(got) == len(want)
        noise = float(np.sqrt(((got - want) ** 2).mean()))
        signal = float(np.sqrt((want ** 2).mean()))
        assert 20 * math.log10(signal / noise) > 15, stem       # a stale file is ~0 dB


# ------------------------------------------------------------------ MIDI

def test_vlq_round_trips():
    for n in (0, 1, 127, 128, 255, 16383, 16384, 0x0FFFFFFF):
        assert midi._read_vlq(midi.vlq(n), 0) == (n, len(midi.vlq(n)))


@pytest.mark.parametrize("name", sorted(builders()))
def test_every_piece_exports_a_well_formed_type_0_midi_file(name):
    arr = builders()[name]()
    data = (MIDI_DIR / f"{name}.mid").read_bytes()
    assert data == midi.encode(arr)                      # the file is what the generator writes
    song = midi.read(data)
    assert (song["format"], song["tracks"], song["division"]) == (0, 1, midi.TPQ)
    metas = {m[1] for _, m in song["events"] if m[0] == 0xFF}
    assert {0x03, 0x51, 0x58, 0x2F} <= metas              # name, tempo, metre, end
    held: dict[tuple[int, int], int] = {}
    notes = 0
    for tick, msg in song["events"]:
        kind, ch = msg[0] & 0xF0, msg[0] & 0x0F
        if kind == 0x90 and msg[2] > 0:
            held[(ch, msg[1])] = held.get((ch, msg[1]), 0) + 1
            notes += 1
        elif kind == 0x80:
            held[(ch, msg[1])] -= 1
    assert notes == len(arr.notes) + len(arr.hits)
    assert all(v == 0 for v in held.values())             # every note is let go
    end = song["events"][-1][0]
    assert end == arr.bars * arr.slots * midi.TICKS_PER_EIGHTH
    tempo = next(m for _, m in song["events"] if m[:2] == b"\xff\x51")
    assert int.from_bytes(tempo[3:6], "big") == round(arr.eighth * 2 * 1e6)
