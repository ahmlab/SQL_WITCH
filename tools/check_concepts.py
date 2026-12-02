"""Check the concept map (plan §5.4): python tools/check_concepts.py

Every concept in data/concepts.json must list its recurrences: the guardian that teaches it,
two minor encounters, a puzzle, a later guardian, and a real-world counterpart in the catalog.
For a concept marked built, every one of them must exist in the data; a minor encounter must
also exercise a concept already taught on or before its road (the encounter table respects the
map). Exit code 1 and a list of problems when anything is missing: CI fails the build.

STATUS: recurrences, existence for built concepts, encounter concepts, counterparts.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def validate(concepts: dict | None = None) -> list[str]:
    from ai.roster import GUARDIANS
    from ai.scripted import encounters
    from i18n.catalog import CATALOG, SOURCE
    from magic import practice
    if concepts is None:
        with open(ROOT / "data" / "concepts.json", encoding="utf-8") as f:
            concepts = json.load(f)
    found = encounters()
    puzzles = {p.id: p for region in practice.regions() for p in practice.load(region)}
    english = CATALOG.messages(SOURCE)
    problems = []
    order = [c["id"] for c in concepts["concepts"]]
    regions = [c["region"] for c in concepts["concepts"]]
    for c in concepts["concepts"]:
        cid, built = c["id"], c.get("status") == "built"
        refs = {"guardian": [c.get("guardian")], "encounters": list(c.get("encounters") or []),
                "puzzle": [c.get("puzzle")], "later_guardian": [c.get("later_guardian")]}
        if len([e for e in refs["encounters"] if e]) < 2:
            problems.append(f"{cid}: needs two minor encounters")
        for kind, names in refs.items():
            for name in names:
                if not name:
                    problems.append(f"{cid}: no {kind}")
                    continue
                if name.startswith("planned:"):
                    if built:
                        problems.append(f"{cid}: built, but its {kind} {name} is only planned")
                    continue
                exists = name in found if kind == "encounters" else \
                    name in puzzles if kind == "puzzle" else name in GUARDIANS
                if not exists:
                    problems.append(f"{cid}: its {kind} {name!r} is not in the data")
        if f"codex.counterpart.{cid}" not in english:
            problems.append(f"{cid}: no real-world counterpart (codex.counterpart.{cid})")
    for eid, e in found.items():
        if e["concept"] not in order:
            problems.append(f"encounter {eid}: unknown concept {e['concept']!r}")
            continue
        taught = regions[order.index(e["concept"])]
        if e["region"] in regions and regions.index(e["region"]) < regions.index(taught):
            problems.append(f"encounter {eid}: {e['concept']} is not taught yet in {e['region']}")
    for pid, p in puzzles.items():
        if p.concept not in order:
            problems.append(f"puzzle {pid}: unknown concept {p.concept!r}")
    return problems


def main() -> int:
    problems = validate()
    for problem in problems:
        print(problem)
    print("concept map: ok" if not problems else f"concept map: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
