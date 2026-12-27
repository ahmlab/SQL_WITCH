"""The learning record: where the player stands with each technique (audit, Dec 2026).

Four levels, kept per concept in the save (state.story["learning"]), local, never sent:
  seen        a guardian used it, or the Codex page was opened (every unlocked page)
  helped      the player used it with help: a template (cloze), the Grimoire's query (F5), an
              unedited draft, a hint after a wrong answer, an answer shown
  autonomous  the player used it on a blank page with no answer shown, and it did something
  applied     the player solved the guardian's proof alone (new data, data/puzzles "proof")
              and said why it works at the first go. This earns the learning medal; winning a
              fight never does, because a fight can be won another way.

Beside the level, one record per concept (story["learning_record"]): answers handed in
(tries), answers right (solved), the last mistake she got past (fixed, a practice.diff key),
the last day it was solved alone (day) and how many times it was remembered on another day
(recalls). A technique is due for review data/learning.json days after `day`.

How it works: note(story, concept, level) raises a level, never lowers it. attempt() feeds the
record; days are plain numbers the caller passes (the engine reads the clock, nothing here).

Must not: never import pygame; never read the clock; never send anything anywhere; never lower
a level; never hold player-visible text (the Codex shows codex.level.<level>).

STATUS: levels, medals by proof, attempts, errors solved, review days; fed by battles
(engine/scenes.py) and practice (magic/practice.py).
"""

from __future__ import annotations

import json
from functools import lru_cache

from magic.db import DATA_DIR

LEVELS = ("seen", "helped", "autonomous", "applied")
IGNORED = {"SELECT"}                 # every query has it: it says nothing about learning


@lru_cache(maxsize=1)
def review_days() -> list[int]:
    with open(DATA_DIR / "learning.json", encoding="utf-8") as f:
        return json.load(f)["review_days"]


def _rank(level: str) -> int:
    return LEVELS.index(level) if level in LEVELS else 0


def level(story: dict, concept: str) -> str:
    return story.get("learning", {}).get(concept, "seen")


def note(story: dict, concept: str, at: str) -> str | None:
    """Raise `concept` to level `at`. Returns the new level when it rose, else None."""
    if not concept or concept in IGNORED:
        return None
    levels = story.setdefault("learning", {})
    if _rank(at) > _rank(levels.get(concept, "seen")):
        levels[concept] = at
        return at
    return None


def note_all(story: dict, concepts, at: str) -> list[tuple[str, str]]:
    """note() for each concept; the (concept, level) pairs that rose."""
    risen = [(concept, note(story, concept, at)) for concept in sorted(set(concepts))]
    return [(concept, new) for concept, new in risen if new]


def medals(story: dict) -> list[str]:
    """The concepts with the learning medal (applied), in a stable order."""
    return sorted(c for c, lv in story.get("learning", {}).items() if lv == "applied")


# ------------------------------------------------------------------ attempts and days

def record(story: dict, concept: str) -> dict:
    """What is remembered about a concept: tries, solved, fixed, day, recalls."""
    return dict({"tries": 0, "solved": 0, "fixed": None, "day": None, "recalls": 0},
                **story.get("learning_record", {}).get(concept, {}))


def attempt(story: dict, concept: str, right: bool, alone: bool = False,
            fixed: str | None = None, day: int = 0) -> bool:
    """One answer handed in. `alone`: right with no help; `fixed`: the mistake of the wrong
    answer just before. True when she remembered it on another day, once it was due."""
    if not concept or concept in IGNORED:
        return False
    now = record(story, concept)
    now["tries"] += 1
    recalled = False
    if right:
        now["solved"] += 1
        now["fixed"] = fixed or now["fixed"]
        if alone:
            recalled = _due(now, day)
            now["recalls"] += recalled
            if recalled or now["day"] is None:
                now["day"] = day
    story.setdefault("learning_record", {})[concept] = now
    return recalled


def _due(entry: dict, day: int) -> bool:
    if entry["day"] is None:
        return False
    days = review_days()
    return day - entry["day"] >= days[min(entry["recalls"], len(days) - 1)]


def due(story: dict, day: int) -> list[str]:
    """The concepts worth asking again today, the longest forgotten first."""
    waiting = [(record(story, c)["day"], c) for c in story.get("learning_record", {})
               if _due(record(story, c), day)]
    return [c for _, c in sorted(waiting)]
