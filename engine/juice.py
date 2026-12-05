"""Juice (prompt 12, docs/JUICE.md): writing a query feels like casting a spell.

How it works: a cast becomes a short timeline of cues (CastSequence), built from the
CastReport the battle already resolved, in five phases: the incantation (the query's keywords
light up in order, each with a note), the ink (the result's rows write themselves), the release
(every row that cast lifts off the page and flies to the witch's hand), the overflow (unread rows
drip away as grey ink while the MP they cost drains, one falling note each) and the impact (the
hits the narration already plays). Writes get their own beat between ink and release: an
inserted row slides onto the page, an updated one flips like a tile, a deleted one burns.
The scene fires each cue at its time; any key skips the rest. Overlays are the visual moments
that are not particles: a write's row band, the Invitation's ring around the page, the Rewind's
page flipping backwards, a Scroll's seal, the backspace smudge, the Codex pulse.

Every number is in data/fx.json. A sequence longer than budget_ms is compressed to fit.

Must not: never decide anything about the fight (the report is already resolved: a cue only
shows it); never use the battle's random generator (cues have no randomness; particles use the
game's visual one); nothing moves under reduced motion and nothing flashes with flashes off
(the scene checks both); nothing here runs when effects are off (SQL_WITCH_FX=0: the tests and
the simulator).

STATUS: settings, keyword and clause reading, cast sequence, overlays.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache

import pygame

from engine import gfx, render
from magic.db import DATA_DIR

TABLE_WORDS = {"FROM", "JOIN", "INTO", "UPDATE", "TABLE"}
CONDITION_WORDS = {"WHERE", "AND", "OR", "ON", "HAVING", "SET", "WHEN"}
OPERATORS = {"=", "<", ">", "<=", ">=", "<>", "!=", "IS", "LIKE", "IN"}
TOKEN = re.compile(r"'(?:[^']|'')*'?|\"[^\"]*\"?|--[^\n]*|\w+|<=|>=|<>|!=|\S")


@lru_cache(maxsize=1)
def settings() -> dict:
    return json.loads((DATA_DIR / "fx.json").read_text(encoding="utf-8"))


def on() -> bool:
    """Effects run in play; the tests and the simulator turn them off (SQL_WITCH_FX=0)."""
    return os.environ.get("SQL_WITCH_FX", "1") != "0"


def keyword_words() -> set[str]:
    from engine.textinput import KEYWORD_WORDS
    return KEYWORD_WORDS


def keywords_in(sql: str) -> list[str]:
    """The query's keywords in the order they are written (not inside strings or comments)."""
    words = keyword_words()
    return [tok.upper() for tok in TOKEN.findall(sql)
            if tok[0].isalpha() and tok.upper() in words]


def _value(token: str) -> bool:
    """A finished value: a name, a number, or a string with its closing quote."""
    if token.startswith("'"):
        return len(token) > 1 and token.endswith("'") and not token.endswith("''") or \
            token == "''"
    return bool(re.fullmatch(r"\w+", token)) and token.upper() not in keyword_words()


def clause_closed(text_before: str) -> bool:
    """Did the last word just finish a clause? `FROM spells`, `LIMIT 4`, `WHERE kind = 'x'`:
    the sentence of the spell is complete, and the page plays a short resolve."""
    tokens = [t for t in TOKEN.findall(text_before) if not t.startswith("--")]
    if len(tokens) < 2:
        return False
    last, prev = tokens[-1], tokens[-2].upper()
    if prev in TABLE_WORDS and _value(last) and not last.startswith("'"):
        return True
    if prev == "LIMIT" and last.isdigit():
        return True
    if len(tokens) >= 4 and tokens[-4].upper() in CONDITION_WORDS and \
            tokens[-2].upper() in OPERATORS and _value(last):
        return True
    return False


# ------------------------------------------------------------------ the cast sequence

@dataclass
class Cue:
    at: int                       # ms after the cast
    kind: str                     # keyword | ink | write | release | drip | impact
    data: dict = field(default_factory=dict)


class CastSequence:
    """The cues of one cast, in time order. due(elapsed) hands out the ones whose time came;
    skip() hands out all the rest at once (the scene then applies them without show)."""

    def __init__(self, cues: list[Cue], total_ms: int, phases: dict, ink_start: int,
                 ink_row_ms: int):
        self.cues = sorted(cues, key=lambda c: c.at)
        self.total_ms = total_ms
        self.phases = phases                   # phase -> (start, end), for the tests and docs
        self.ink_start, self.ink_row_ms = ink_start, ink_row_ms
        self.fired = 0
        self.skipped = False

    @property
    def done(self) -> bool:
        return self.fired >= len(self.cues)

    def due(self, elapsed: int) -> list[Cue]:
        out = []
        while self.fired < len(self.cues) and self.cues[self.fired].at <= elapsed:
            out.append(self.cues[self.fired])
            self.fired += 1
        return out

    def skip(self) -> list[Cue]:
        self.skipped = True
        rest, self.fired = self.cues[self.fired:], len(self.cues)
        return rest


def build(report) -> CastSequence | None:
    """The sequence for one of the witch's casts, or None (effects off, or a free look)."""
    if not on() or report is None or not report.ends_turn:
        return None
    c = settings()["cast"]
    cues: list[Cue] = []
    phases: dict[str, tuple[int, int]] = {}
    t = 0

    words = keywords_in(report.sql)[:c["incant_max"]]
    for i, word in enumerate(words):
        cues.append(Cue(t + i * c["incant_ms"], "keyword", {"index": i, "word": word}))
    phases["incantation"] = (t, t + len(words) * c["incant_ms"])
    t = phases["incantation"][1]

    ink_start = t
    inked = min(len(report.rows), report.page_rows + 1)    # the cut row is half inked
    for row in range(inked):
        cues.append(Cue(t + row * c["ink_row_ms"], "ink", {"row": row}))
    phases["ink"] = (t, t + inked * c["ink_row_ms"])
    t = phases["ink"][1]

    kept = list(getattr(report.writes, "kept", None) or [])[:report.page_rows]
    for i, change in enumerate(kept):
        cues.append(Cue(t + i * c["write_row_ms"], "write",
                        {"row": i, "verb": change.verb, "table": change.table}))
    phases["write"] = (t, t + len(kept) * c["write_row_ms"])
    t = phases["write"][1]

    casts = sorted(report.casts, key=lambda cast: cast.row)
    for i, cast in enumerate(casts):
        cues.append(Cue(t + i * c["release_ms"], "release",
                        {"row": cast.row, "element": cast.element, "spell": cast.spell,
                         "first": i == 0}))
    release_end = t + (len(casts) - 1) * c["release_ms"] + c["flight_ms"] if casts else t
    phases["release"] = (t, release_end)
    t = release_end

    overflow = [f for f in report.fizzles if f.reason == "overflow"][:c["drip_max"]]
    for i, fizzle in enumerate(overflow):
        cues.append(Cue(t + i * c["drip_ms"], "drip",
                        {"index": i, "mp": fizzle.mp_paid, "row": fizzle.row}))
    phases["overflow"] = (t, t + len(overflow) * c["drip_ms"])
    t = phases["overflow"][1]

    cues.append(Cue(t, "impact", {}))
    phases["impact"] = (t, t + c["impact_ms"])
    total = t + c["impact_ms"]

    budget = settings()["budget_ms"]
    ink_row = c["ink_row_ms"]
    if total > budget:                       # too long: everything plays faster, in order
        k = budget / total
        for cue in cues:
            cue.at = int(cue.at * k)
        phases = {p: (int(a * k), int(b * k)) for p, (a, b) in phases.items()}
        ink_start, ink_row, total = int(ink_start * k), max(1, int(ink_row * k)), budget
    return CastSequence(cues, total, phases, ink_start, ink_row)


# ------------------------------------------------------------------ overlays

@dataclass
class Overlay:
    kind: str                     # band | ring | flip | seal | smudge | pulse
    start: int
    ms: int
    rect: tuple = (0, 0, 0, 0)
    colour: tuple = render.GOLD
    data: dict = field(default_factory=dict)

    def progress(self, now: int) -> float:
        return min(1.0, max(0.0, (now - self.start) / max(1, self.ms)))


class Overlays:
    """Timed shapes over the scene. `motion` false: only the still ones are kept (a seal at its
    final size, a smudge); everything that moves is never added."""

    MOVING = {"band", "ring", "flip"}

    def __init__(self):
        self.items: list[Overlay] = []
        self.motion = True

    def add(self, kind: str, now: int, ms: int, rect=(0, 0, 0, 0), colour=render.GOLD,
            **data) -> Overlay | None:
        if not on() or (kind in self.MOVING and not self.motion):
            return None
        item = Overlay(kind, now, ms, tuple(rect), colour, data)
        self.items.append(item)
        return item

    def update(self, now: int) -> None:
        self.items = [o for o in self.items if now - o.start < o.ms]

    def clear(self) -> None:
        self.items = []

    def kinds(self) -> list[str]:
        return [o.kind for o in self.items]

    def draw(self, canvas, now: int) -> None:
        for o in self.items:
            p = o.progress(now)
            x, y, w, h = o.rect
            if o.kind == "band":                       # a write: insert, update, delete
                verb = o.data.get("verb")
                if verb == "insert":                   # slides in from the page's edge
                    left = x + round(w * (1 - p))
                    gfx.rect(canvas, o.colour, (left, y, x + w - left, h))
                elif verb == "update":                 # flips like a tile: thin, then whole
                    squeeze = abs(1 - 2 * p)
                    tall = max(1, round(h * squeeze))
                    gfx.rect(canvas, o.colour, (x, y + (h - tall) // 2, w, tall))
                else:                                  # burns away from the right
                    gone = round(w * p)
                    if w - gone > 0:
                        gfx.rect(canvas, o.colour, (x, y, w - gone, h))
                    gfx.rect(canvas, render.GOLD, (x + w - gone - 1, y, 1, h))
            elif o.kind == "ring":                     # the Invitation rings the page
                grow = round(6 * p)
                alpha = round(220 * (1 - p))
                ring = pygame.Rect(o.rect).inflate(2 * grow + 4, 2 * grow + 4)
                for side in ((ring.x, ring.y, ring.w, 1), (ring.x, ring.bottom - 1, ring.w, 1),
                             (ring.x, ring.y, 1, ring.h), (ring.right - 1, ring.y, 1, ring.h)):
                    render.cover(canvas, pygame.Rect(side), (*o.colour, alpha))
            elif o.kind == "flip":                     # the Rewind: the page turns back
                edge = x + w - round(w * p)
                render.cover(canvas, pygame.Rect(edge, y, max(1, round(w * p * 0.25)), h),
                             (*render.PARCHMENT, 230))
                gfx.rect(canvas, render.SAND, (edge, y, 1, h))
            elif o.kind == "seal":                     # a Scroll is stamped
                settle = o.data.get("still") and 1.0 or min(1.0, p * 3)
                radius = round(10 - 5 * settle)
                gfx.circle(canvas, render.WINE, (x, y), radius)
                gfx.circle(canvas, render.RED, (x, y), max(1, radius - 2))
                if settle >= 1.0:
                    render.font().draw(canvas, "S", (x - 1, y - 2), render.BUTTER)
            elif o.kind == "smudge":                   # backspace smears the wet ink
                alpha = round(150 * (1 - p))
                render.cover(canvas, pygame.Rect(x, y, w, h), (*render.SAND, alpha))
            elif o.kind == "pulse":                    # a technique's first use in this run
                beat = abs(((now - o.start) % 500) - 250) / 250 if self.motion else 1.0
                box = pygame.Rect(o.rect)
                gfx.rect(canvas, render.INK, box)
                gfx.rect(canvas, render.GOLD if beat > 0.5 else render.AMBER, box, 1)
                render.font().draw(canvas, o.data.get("text", ""), (box.x + 2, box.y + 2),
                                   render.BUTTER)
