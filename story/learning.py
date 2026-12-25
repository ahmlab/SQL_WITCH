"""The learning record: where the player stands with each technique (audit, Dec 2026).

Four levels, kept per concept in the save (state.story["learning"]), local, never sent:
  seen        a guardian used it, or the Codex page was opened (every unlocked page)
  helped      the player used it with help: a template (cloze), the Grimoire's query (F5), an
              unedited draft, a hint after a wrong answer, an answer shown
  autonomous  the player used it on a blank page with no answer shown, and it did something
  applied     autonomous in a second, different place (another puzzle or another fight):
              the idea carried over to other data. This earns the learning medal.

How it works: note(story, concept, level, place) raises a concept's level, never lowers it;
autonomous uses remember the places they happened in (story["learning_places"]); two places
make it applied. level(story, concept) reads it ("seen" when nothing better is known).

Must not: never import pygame; never send anything anywhere; never lower a level; never hold
player-visible text (the Codex shows codex.level.<level>).

STATUS: levels, places, medals; fed by battles (engine/scenes.py) and practice (magic/practice.solve).
"""

from __future__ import annotations

LEVELS = ("seen", "helped", "autonomous", "applied")
PLACES_TO_APPLY = 2
IGNORED = {"SELECT"}                 # every query has it: it says nothing about learning


def _rank(level: str) -> int:
    return LEVELS.index(level) if level in LEVELS else 0


def level(story: dict, concept: str) -> str:
    return story.get("learning", {}).get(concept, "seen")


def note(story: dict, concept: str, at: str, place: str | None = None) -> str | None:
    """Raise `concept` to level `at` (an autonomous use in `place` may make it applied).
    Returns the new level when it rose, else None."""
    if not concept or concept in IGNORED:
        return None
    record = story.setdefault("learning", {})
    before = record.get(concept, "seen")
    target = at
    if at == "autonomous" and place:
        places = story.setdefault("learning_places", {}).setdefault(concept, [])
        if place not in places:
            places.append(place)
        if len(places) >= PLACES_TO_APPLY:
            target = "applied"
    if _rank(target) > _rank(before):
        record[concept] = target
        return target
    return None


def note_all(story: dict, concepts, at: str, place: str | None = None) -> list[tuple[str, str]]:
    """note() for each concept; the (concept, level) pairs that rose."""
    risen = []
    for concept in sorted(set(concepts)):
        new = note(story, concept, at, place)
        if new:
            risen.append((concept, new))
    return risen


def medals(story: dict) -> list[str]:
    """The concepts with the learning medal (applied), in a stable order."""
    return sorted(c for c, lv in story.get("learning", {}).items() if lv == "applied")
