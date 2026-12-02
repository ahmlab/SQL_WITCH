"""Sound effects and music (design doc 7.4), configured in assets/audio/sounds.json.

The game asks for sounds by event name ("hit", "mp_down", ...); sounds.json says which file
plays for each event and how loud. To use your own sound, drop the file into assets/audio/
and change its name in sounds.json: no code changes. A missing file, a missing entry or a
machine without a sound card never stops the game: that sound is simply silent.

Music plays on two reserved mixer channels: the battle theme, and the danger theme that
replaces it while Ada's HP is low. Switching fades one out and the other in; the battle theme
is paused rather than stopped, so it resumes where it was. A music entry may list several
files: the scene picks one per battle (pick_track), never with the battle's random generator.

Adaptive music (prompt 11): a piece written as stems (data/music.json, engine/music.py) plays
on six more reserved channels, one per stem, all started in the same frame and looped, so they
stay aligned. set_music_state() moves to a state: for a stem piece the stems cross-fade to the
state's gains on the next bar line; for a battle state it is the theme/danger switch above; a
state still to be composed keeps what is playing. music_context() asks the MusicDirector which
state the moment calls for (battle: HP, integrity, Fatigue; Hearth: time of day, a letter).
Memory: a stem is decoded to the mixer's format (22.05 kHz stereo, 16 bit: about 5.3 MB per
minute), so the Hearth's six 67.5 s stems hold about 36 MB while it plays; they are loaded on
first use (about half a second) and kept.

STATUS: effects, battle themes chosen from sounds.json, the danger cross-fade; F2 mutes; stems,
states and the director.
"""

from __future__ import annotations

import json
from collections import Counter, deque
from pathlib import Path

import pygame

from engine.music import MusicDirector, StemMix

AUDIO_DIR = Path(__file__).resolve().parent.parent / "assets" / "audio"
CONFIG = AUDIO_DIR / "sounds.json"
MUSIC_FADE_MS = 600          # every music change fades: no hard cuts, no clicks
THEME, DANGER = 0, 1         # the two reserved channels
STEM_CHANNELS = tuple(range(2, 8))   # six more for the stems of an adaptive piece
CHANNELS, RESERVED = 20, 2 + len(STEM_CHANNELS)
STEM_EXTENSIONS = (".ogg", ".wav")   # the engine plays whichever it finds


def pick_track(files: list[str], last: str | None, rng) -> int:
    """Which of a music entry's files to play: any of them, but not the one just played
    (a retry after a defeat should not sound the same). `rng` must be a visual-only random
    generator, never the battle's: the same seed must replay the same fight."""
    if len(files) <= 1:
        return 0
    options = [i for i, name in enumerate(files) if name != last] or list(range(len(files)))
    return rng.choice(options)


MIXER_RATE = 22050           # every sound and stem is written at this rate (tools/make_sounds)
MIXER_BUFFER = 256           # frames: 11.6 ms at 22.05 kHz, as snappy as 512 at 44.1 kHz


def init_mixer() -> bool:
    """Start the mixer if possible. Call before pygame.init() for a small, snappy buffer.
    The mixer runs at the files' own rate: SDL's resampler would treat the sample after the
    end of a loop as silence, and that half-step is a click at every seam of a stem."""
    try:
        pygame.mixer.pre_init(MIXER_RATE, -16, 2, MIXER_BUFFER)
        return True
    except pygame.error:
        return False


UI_SOUNDS = {"confirm", "next", "typing", "erase", "newline", "rune", "locked"}


class Audio:
    def __init__(self, config_path: Path = CONFIG, enabled: bool = True):
        self.config = self._read_config(config_path)
        self.folder = Path(config_path).parent
        self.enabled = enabled and self._mixer_ready()
        self.muted = False
        self._sounds: dict[str, pygame.mixer.Sound | None] = {}
        self._warned: set[str] = set()
        self.played: deque[str] = deque(maxlen=64)     # what was asked for, even when silent
        self.counts: Counter[str] = Counter()           # how often, since the start
        self.music: str | None = None                   # the music entry asked for ("slime")
        self.music_file: str | None = None              # the file picked for it
        self.danger = False                             # the danger theme is on
        self.music_log: list[str] = []                  # every music request, even when silent
        # Each channel's fade: [volume now, volume wanted, what to do once silent].
        self._fades = {THEME: [0.0, 0.0, None], DANGER: [0.0, 0.0, None]}
        self._channels: tuple | None = None
        # The player's volume sliders (settings), on top of sounds.json: master, music,
        # effects (spells, hits) and ui (keys, menus, voices). set_levels() applies them live.
        self.levels = {"master": 1.0, "music": 1.0, "effects": 1.0, "ui": 1.0}
        self._base: dict[str, tuple[float, str]] = {}   # cached sound -> (volume, category)
        # Adaptive music: the director (data/music.json), the stem piece playing and its mix.
        self.director = MusicDirector()
        self.state: str | None = None                   # the music state asked for last
        self.stem_piece: str | None = None
        self.mix: StemMix | None = None
        self._stem_channels: dict[str, object] = {}
        self._stems_out = 0.0                           # stems fading out: volume now

    @staticmethod
    def _read_config(path: Path) -> dict:
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError) as error:
            print(f"[audio] cannot read {path}: {error}. Playing without sound.")
            return {}

    @staticmethod
    def _mixer_ready() -> bool:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            return True
        except pygame.error:
            return False                 # no sound card (or a CI machine): stay silent

    def _volume(self, entry: dict, category: str = "effects") -> float:
        return float(entry.get("volume", 1.0)) * float(self.config.get("master_volume", 1.0)) \
            * self.levels["master"] * self.levels[category]

    @staticmethod
    def category(name: str) -> str:
        return "ui" if name in UI_SOUNDS or name.startswith("voice_") else "effects"

    def set_levels(self, **levels: float) -> None:
        """Change the volume sliders (0 to 1): every loaded sound follows at once."""
        for key, value in levels.items():
            if key in self.levels:
                self.levels[key] = max(0.0, min(1.0, float(value)))
        for key, sound in self._sounds.items():
            if sound is not None and key in self._base:
                volume, category = self._base[key]
                sound.set_volume(self._volume({"volume": volume}, category))

    def _path(self, entry: dict | None, name: str) -> Path | None:
        if not entry or "file" not in entry:
            return None
        path = self.folder / entry["file"]
        if not path.exists():
            if name not in self._warned:                     # say it once, not every hit
                self._warned.add(name)
                print(f"[audio] '{name}': {path.name} not found in {self.folder}.")
            return None
        return path

    def _load(self, name: str, variant: int = 0) -> pygame.mixer.Sound | None:
        entry = self.config.get("effects", {}).get(name)
        files = entry.get("files") if entry else None
        if files:                                   # several files: pick one by variant
            entry = dict(entry, file=files[variant % len(files)])
            key = f"{name}#{variant % len(files)}"
        else:
            key = name
        if key not in self._sounds:
            path = self._path(entry, name)
            sound = None
            if path is not None:
                try:
                    sound = pygame.mixer.Sound(str(path))
                    self._base[key] = (float(entry.get("volume", 1.0)), self.category(name))
                    sound.set_volume(self._volume(entry, self.category(name)))
                except pygame.error as error:
                    print(f"[audio] '{name}': cannot play {path.name} ({error}).")
            self._sounds[key] = sound
        return self._sounds[key]

    # ------------------------------------------------------------ what scenes call

    def play(self, name: str, variant: int = 0) -> None:
        """Play an effect. An event with a "files" list (like typing) uses file `variant`."""
        self.played.append(name)
        self.counts[name] += 1
        if not self.enabled or self.muted:
            return
        sound = self._load(name, variant)
        if sound is not None:
            sound.play()

    # ------------------------------------------------------------ music

    def music_files(self, name: str) -> list[str]:
        """The files a music entry may play ("file" or a "files" list)."""
        entry = self.config.get("music", {}).get(name) or {}
        return list(entry.get("files") or ([entry["file"]] if "file" in entry else []))

    def _music_sound(self, name: str, filename: str) -> pygame.mixer.Sound | None:
        key = f"music:{filename}"
        if key not in self._sounds:
            entry = dict(self.config.get("music", {}).get(name) or {}, file=filename)
            path, sound = self._path(entry, name), None
            if path is not None:
                try:
                    sound = pygame.mixer.Sound(str(path))
                    self._base[key] = (float(entry.get("volume", 1.0)), "music")
                    sound.set_volume(self._volume(entry, "music"))
                except pygame.error as error:
                    print(f"[audio] music '{name}': cannot play {path.name} ({error}).")
            self._sounds[key] = sound
        return self._sounds[key]

    def _channel(self, which: int):
        if self._channels is None:
            pygame.mixer.set_num_channels(CHANNELS)
            pygame.mixer.set_reserved(RESERVED)       # effects never take the music's channels
            self._channels = tuple(pygame.mixer.Channel(i) for i in range(RESERVED))
        return self._channels[which]

    def _fade(self, which: int, wanted: float, then: str | None = None) -> None:
        self._fades[which][1:] = [wanted, then]

    def play_music(self, name: str, choice: int = 0) -> str | None:
        """Start a music entry from its first bar (file `choice` of its list). Returns the file."""
        if self.stem_piece is not None:
            self.stop_stems()
        files = self.music_files(name)
        filename = files[choice % len(files)] if files else None
        self.music, self.music_file, self.danger = name, filename, False
        self.music_log.append(f"play {name} {filename}")
        if not self.enabled or filename is None:
            return filename
        sound = self._music_sound(name, filename)
        self._channel(DANGER).stop()
        self._fades[DANGER] = [0.0, 0.0, None]
        if sound is not None:
            self._fades[THEME] = [0.0, 1.0, None]
            self._channel(THEME).set_volume(0.0)
            self._channel(THEME).play(sound, loops=-1)
        return filename

    def set_danger(self, on: bool) -> None:
        """Cross-fade to the danger theme (on) or back to the battle theme (off), which picks
        up where it was paused. Asking twice for the same thing does nothing: staying low
        never restarts the danger theme."""
        if on == self.danger or self.music is None:
            return
        self.danger = on
        self.music_log.append("danger on" if on else "danger off")
        if not self.enabled:
            return
        danger_files = self.music_files("danger")
        if not danger_files:
            return
        theme, danger = self._channel(THEME), self._channel(DANGER)
        if on:
            self._fade(THEME, 0.0, "pause")
            if not danger.get_busy():
                sound = self._music_sound("danger", danger_files[0])
                if sound is not None:
                    self._fades[DANGER][0] = 0.0
                    danger.set_volume(0.0)
                    danger.play(sound, loops=-1)
            self._fade(DANGER, 1.0)
        else:
            self._fade(DANGER, 0.0, "stop")
            theme.unpause()
            self._fade(THEME, 1.0)

    def update(self, dt: int) -> None:
        """Move the music fades on by dt milliseconds (Game.update calls this every frame)."""
        self._update_stems(dt)
        if not self.enabled or self._channels is None:
            return
        step = dt / MUSIC_FADE_MS
        for which, fade in self._fades.items():
            now, wanted, then = fade
            if now == wanted:
                continue
            now = min(wanted, now + step) if wanted > now else max(wanted, now - step)
            fade[0] = now
            channel = self._channel(which)
            channel.set_volume(0.0 if self.muted else now)
            if now == 0.0 and then == "pause":
                channel.pause()
            elif now == 0.0 and then == "stop":
                channel.stop()

    def stop_music(self, fade_ms: int = 500) -> None:
        self.music, self.music_file, self.danger = None, None, False
        self.state = None
        self.music_log.append("stop")
        self.stop_stems(fade_ms)
        if self.enabled and pygame.mixer.get_init() and self._channels is not None:
            for which in (THEME, DANGER):
                channel = self._channel(which)
                channel.unpause()
                channel.fadeout(fade_ms)
                self._fades[which] = [0.0, 0.0, None]

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        if self.enabled and pygame.mixer.get_init() and self._channels is not None:
            for which, fade in self._fades.items():
                self._channel(which).set_volume(0.0 if self.muted else fade[0])
            self._update_stems(0)
        return self.muted

    # ------------------------------------------------------------ adaptive music (stems)

    def _stem_sound(self, piece: dict, stem: str):
        key = f"stem:{piece['folder']}/{stem}"
        if key not in self._sounds:
            sound = None
            for ext in STEM_EXTENSIONS:
                path = self.folder / piece["folder"] / f"{stem}{ext}"
                if path.exists():
                    try:
                        sound = pygame.mixer.Sound(str(path))
                        self._base[key] = (float(piece.get("volume", 1.0)), "music")
                        sound.set_volume(self._volume({"volume": piece.get("volume", 1.0)},
                                                      "music"))
                    except pygame.error as error:
                        print(f"[audio] stem {path.name}: cannot play ({error}).")
                    break
            else:
                if key not in self._warned:
                    self._warned.add(key)
                    print(f"[audio] stem '{stem}' of {piece['folder']} not found.")
            self._sounds[key] = sound
        return self._sounds[key]

    def play_stems(self, name: str, gains: dict[str, float], fade_ms: float = 0.0) -> None:
        """Start a stem piece from its first bar: every stem on its own channel, all in the
        same frame (loaded first, so starting them is quick), each at its state's gain."""
        piece = self.director.data["pieces"][name]
        self.stop_music(fade_ms=MUSIC_FADE_MS)
        self.music_log.append(f"stems {name}")
        self.stem_piece = name
        self.mix = StemMix(piece["stems"], piece["bar_ms"], piece["bars"])
        self.mix.set_target(gains, fade_ms)            # clock 0 is a bar line: fades in now
        self._stems_out = 0.0
        self._stem_channels = {}
        if not self.enabled:
            return
        sounds = {stem: self._stem_sound(piece, stem) for stem in piece["stems"]}
        self._channel(THEME)                           # make sure the channels are reserved
        start = self.mix.gains()
        for i, stem in enumerate(piece["stems"]):
            channel = pygame.mixer.Channel(STEM_CHANNELS[i])
            channel.stop()
            self._stem_channels[stem] = channel
        for stem, channel in self._stem_channels.items():   # the same frame, back to back
            if sounds[stem] is not None:
                channel.set_volume(0.0 if self.muted else start[stem])
                channel.play(sounds[stem], loops=-1)

    def stop_stems(self, fade_ms: int = MUSIC_FADE_MS) -> None:
        if self.stem_piece is None:
            return
        self.music_log.append("stems stop")
        self.stem_piece, self.mix = None, None
        for channel in self._stem_channels.values():
            channel.fadeout(fade_ms)
        self._stem_channels = {}

    def _update_stems(self, dt: float) -> None:
        if self.mix is None:
            return
        self.mix.advance(dt)
        if not self.enabled or not self._stem_channels:
            return
        gains = self.mix.gains()
        for stem, channel in self._stem_channels.items():
            channel.set_volume(0.0 if self.muted else gains[stem])

    def set_music_state(self, state: str) -> None:
        """Move to a music state of data/music.json (see the module notes)."""
        spec = self.director.states.get(state)
        if spec is None or state == self.state:
            return
        self.music_log.append(f"state {state}")
        if spec.get("compose"):
            self.state = state
            return                                     # not written yet: keep what plays
        if "theme" in spec:
            self.set_danger(spec["theme"] == "danger")
        elif "sting" in spec:
            self.stop_stems()
            self.play(spec["sting"])
        elif "piece" in spec:
            fade = float(spec.get("fade_ms", MUSIC_FADE_MS))
            if self.stem_piece != spec["piece"]:
                self.play_stems(spec["piece"], spec["gains"], fade)
            else:
                self.mix.set_target(spec["gains"], fade)
        self.state = state

    def direct(self, name: str) -> None:
        """A script's [music name] direction: a music state of data/music.json ([music letter])
        or, for older scripts, a theme of sounds.json ([music knight])."""
        if name in self.director.states:
            self.set_music_state(name)
        else:
            self.play_music(name)

    def music_context(self, context: str, variables: dict) -> str:
        """Let the director choose the state for a context, and move to it."""
        state = self.director.decide(context, variables)
        self.set_music_state(state)
        return state


class Silent(Audio):
    """For tests and tools: remembers what was played, never touches the sound card."""

    def __init__(self, config_path: Path = CONFIG):
        super().__init__(config_path, enabled=False)
