"""Adaptive music: stems, states and the rules that choose them (prompt 11, data/music.json).

How it works: a piece is a set of stems of one length (drone, rhythm, lead, counter, bells,
choir), all started on the same tick and looped forever on their own mixer channels; because
they are equally long they wrap together and stay sample-aligned for as long as they play. A
music *state* is a gain per stem. StemMix keeps one clock for the whole piece and turns a change
of state into a cross-fade that starts on the next bar line (the piece declares its bar length),
so a stem never swells in the middle of a phrase. MusicDirector reads data/music.json: each
context (battle, hearth) has rules with an `enter` and a `leave` condition written in the
dialogue-script language (story/script.evaluate); the state that was entered is kept until its
`leave` holds, so a fight hovering at a threshold does not flap between two states.

This module is pure: engine/audio.py turns its numbers into channel volumes. It only reads the
clock it is given.

Must not: never import pygame (tests drive it with simulated time); never decide anything from
the battle's random generator; never hold player-visible text.

STATUS: StemMix (bar-aligned cross-fades, one clock), MusicDirector (rules with hysteresis).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from story.script import evaluate

MUSIC_FILE = Path(__file__).resolve().parent.parent / "data" / "music.json"


def load(path: Path = MUSIC_FILE) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@dataclass
class Fade:
    start: float                 # ms on the piece's clock
    end: float
    before: dict[str, float]
    after: dict[str, float]


class StemMix:
    """The gains of one piece's stems over time, on a single clock (milliseconds)."""

    def __init__(self, stems: list[str], bar_ms: float, bars: int,
                 gains: dict[str, float] | None = None):
        self.stems = list(stems)
        self.bar_ms = float(bar_ms)
        self.length_ms = self.bar_ms * bars
        self.clock = 0.0
        self._gains = {s: float((gains or {}).get(s, 0.0)) for s in self.stems}
        self.fade: Fade | None = None

    # ------------------------------------------------------------ time

    def advance(self, dt: float) -> None:
        self.clock += dt
        if self.fade is not None and self.clock >= self.fade.end:
            self._gains, self.fade = dict(self.fade.after), None

    def position(self) -> float:
        """Where every stem is in its loop (they are all at the same place)."""
        return self.clock % self.length_ms

    def next_bar(self) -> float:
        """The next bar line on the clock (now, if the clock is exactly on one)."""
        bars = math.ceil(round(self.clock / self.bar_ms, 9))
        return bars * self.bar_ms

    # ------------------------------------------------------------ gains

    def gains(self) -> dict[str, float]:
        """Each stem's gain now."""
        f = self.fade
        if f is None or self.clock <= f.start:
            return dict(f.before if f else self._gains)
        k = min(1.0, (self.clock - f.start) / (f.end - f.start)) if f.end > f.start else 1.0
        return {s: f.before[s] + (f.after[s] - f.before[s]) * k for s in self.stems}

    def target(self) -> dict[str, float]:
        return dict(self.fade.after if self.fade else self._gains)

    def set_target(self, gains: dict[str, float], fade_ms: float) -> None:
        """Cross-fade to new gains: the fade starts on the next bar line and lasts fade_ms.
        A change asked for during a fade starts from where the gains are at that bar."""
        after = {s: float(gains.get(s, 0.0)) for s in self.stems}
        if after == self.target():
            return
        start = self.next_bar()
        before = self._at(start)
        self.fade = Fade(start, start + max(0.0, fade_ms), before, after)
        if fade_ms <= 0 and start <= self.clock:
            self._gains, self.fade = after, None

    def _at(self, when: float) -> dict[str, float]:
        saved = self.clock
        self.clock = when
        try:
            return self.gains()
        finally:
            self.clock = saved


class MusicDirector:
    """Chooses a state for each context from data/music.json, with hysteresis."""

    def __init__(self, data: dict | None = None):
        self.data = data if data is not None else load()
        self.current: dict[str, str] = {}             # context -> state it is in

    @property
    def states(self) -> dict[str, dict]:
        return self.data["states"]

    def piece(self, state: str) -> dict | None:
        name = self.states.get(state, {}).get("piece")
        return self.data["pieces"].get(name) if name else None

    def decide(self, context: str, variables: dict) -> str:
        """The state a context should be in, given what the game knows now."""
        spec = self.data["contexts"][context]
        now = self.current.get(context, spec["default"])
        chosen = spec["default"]
        for rule in spec["rules"]:
            if rule["state"] == now and not evaluate(rule["leave"], variables):
                chosen = now                          # still inside: wait for its way out
                break
            if rule["state"] != now and evaluate(rule["enter"], variables):
                chosen = rule["state"]
                break
        self.current[context] = chosen
        return chosen

    def reset(self, context: str) -> None:
        self.current.pop(context, None)
