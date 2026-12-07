"""The world map's rules (prompt 08 §5): which regions are open, cleared, reachable.

How it works: data/regions.json lists the regions as nodes, each with the regions it requires.
A region is cleared when its guardian is beaten (the Glade, once the tutorial is behind; a
region with no guardian, once the party has been there). It is unlocked when everything it
requires is cleared and, for Act 2's branch, when the party's picks allow it: from the
Crossroads the party picks two of the four regions in any order; the other two open once those
are cleared. A walk goes from a cleared region to an unlocked one along a road; fast travel,
from the Hearth's map table, goes only to cleared regions. The save keeps the region and the
position on the map (state.region, state.position).

Must not: never import pygame; never read the clock; never use a battle's rng (the walk's
encounter roll uses its own seeded generator, passed by the caller).

STATUS: regions, cleared, unlocked (with the Act 2 picks), roads, signs, travel, the
encounter roll.
"""

from __future__ import annotations

import json
import random
import zlib

from magic.db import DATA_DIR


def load() -> dict:
    with open(DATA_DIR / "regions.json", encoding="utf-8") as f:
        return json.load(f)


DATA = load()
REGIONS = {r["id"]: r for r in DATA["regions"]}
ORDER = [r["id"] for r in DATA["regions"]]


def region_of(guardian: str | None) -> str | None:
    return next((r["id"] for r in DATA["regions"] if r["guardian"] == guardian), None)


def cleared(state) -> set[str]:
    beaten = set(state.beaten)
    visited = set(state.story.get("visited", []))
    out = set()
    for r in DATA["regions"]:
        g = r["guardian"]
        if r["id"] == DATA["start"]:
            if state.at != "tutorial" or beaten:
                out.add(r["id"])
        elif (g is not None and g in beaten) or (g is None and r["id"] in visited):
            out.add(r["id"])
    return out


def unlocked(state) -> set[str]:
    done = cleared(state)
    picks = state.story.get("picks", {})
    out = set()
    for r in DATA["regions"]:
        if not all(req in done for req in r["requires"]):
            continue
        group = r.get("group")
        if group:
            chosen = picks.get(group, [])
            need = DATA["groups"][group]["pick"]
            if r["id"] not in chosen and len(chosen) >= need and \
                    not all(c in done for c in chosen):
                continue                        # the other branch waits for these picks
        out.add(r["id"])
    return out


def pick(state, region: str) -> None:
    """Choosing a branch region counts as one of the group's picks."""
    group = REGIONS[region].get("group")
    if not group:
        return
    chosen = state.story.setdefault("picks", {}).setdefault(group, [])
    if region not in chosen and len(chosen) < DATA["groups"][group]["pick"]:
        chosen.append(region)


def can_walk(state, to: str) -> bool:
    return to in unlocked(state) and REGIONS[to]["built"]


def can_fast_travel(state, to: str) -> bool:
    return to in cleared(state) and REGIONS[to]["built"]


def road_from(to: str, state) -> str:
    """Where a walk to `to` sets out from: the cleared region it requires nearest the end of
    the map order (for the Glade, itself)."""
    done = cleared(state)
    starts = [req for req in REGIONS[to]["requires"] if req in done] or [state.region or DATA["start"]]
    return max(starts, key=ORDER.index)


def arrive(state, region: str) -> None:
    """The party is there: the save records where."""
    state.region = region
    state.position = list(REGIONS[region]["at"])
    visited = state.story.setdefault("visited", [])
    if region not in visited:
        visited.append(region)
    pick(state, region)


def has_scene(region: str, script: str) -> bool:
    """Does the act's script have a scene named after this region (the Crossroads)?"""
    from story.script import get
    try:
        return region in get(script).nodes
    except (FileNotFoundError, OSError):
        return False


def next_region(state) -> str | None:
    """The first unlocked, built, uncleared region in map order: where the story goes on."""
    done = cleared(state)
    for rid in ORDER:
        if rid in unlocked(state) and rid not in done and REGIONS[rid]["built"]:
            return rid
    return None


def encounter_on_road(run_seed: int, origin: str, visit: int) -> str | None:
    """The minor encounter met on the road out of `origin` on this visit, or None."""
    table = REGIONS[origin].get("encounters") or []
    if not table:
        return None
    rng = random.Random(zlib.crc32(f"road:{run_seed}:{origin}:{visit}".encode()))
    if rng.random() >= DATA["encounter_chance"]:
        return None
    return rng.choice(table)
