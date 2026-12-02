"""Check a region's scenery before it goes in: python tools/import_scenery.py [REGION ...]

For every data/scenery/<region>.json it checks the detail budget of the art bible (at most four
planes plus one foreground, at most six animated props), that every generator, prop and weather
kind exists, that parallax factors are sane, that the views have their framings, that the region
has exactly three accent colours from the palette, and, for every image layer, that its file
exists at the layer size ((320 + MARGIN) x 180, times 4) and passes the conform check (palette
plus the accents only, hard alpha). Prop frame counts must match what the prop draws. Exit code 1
with the problems listed when anything fails.

STATUS: budgets, kinds, sizes, palette compliance, frame counts.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from engine import layers, render  # noqa: E402

MAX_PLANES, MAX_FRONT, MAX_PROPS = 4, 1, 6
WEATHER = {"rain", "snow", "ash", "leaves", "embers", "fireflies"}
VIEWS = {"battle", "dialogue", "hearth"}
PROP_FRAMES = {"moon": 1, "lantern": 3, "torch": 4}


def validate(data: dict) -> list[str]:
    from tools.art.conform import check
    problems = []
    region = data.get("region", "?")
    names = {n for n in dir(render) if n.isupper() and isinstance(getattr(render, n), tuple)
             and getattr(render, n) in render.PALETTE}
    accents = data.get("accents", [])
    if len(accents) != 3 or not set(accents) <= names:
        problems.append(f"{region}: needs exactly three accent colours from the palette")
    planes = [l for l in data.get("layers", []) if not l.get("sway")]
    front = [l for l in data.get("layers", []) if l.get("sway")]
    if len(planes) > MAX_PLANES:
        problems.append(f"{region}: {len(planes)} planes (at most {MAX_PLANES})")
    if len(front) > MAX_FRONT:
        problems.append(f"{region}: {len(front)} foreground layers (at most {MAX_FRONT})")
    size = ((layers.W + layers.MARGIN) * layers.S, layers.H * layers.S)
    for layer in data.get("layers", []):
        lid = f"{region}/{layer.get('id')}"
        if not 0 <= layer.get("parallax", 0) <= 1.5:
            problems.append(f"{lid}: parallax {layer.get('parallax')} outside 0..1.5")
        kind = layer.get("kind")
        if kind == "generator":
            if layer.get("generator") not in layers.GENERATORS:
                problems.append(f"{lid}: unknown generator {layer.get('generator')!r}")
        elif kind == "image":
            path = layers.ASSETS / layer.get("path", "")
            if not path.exists():
                problems.append(f"{lid}: missing image {path.name}")
                continue
            image = pygame.image.load(str(path))
            if image.get_size() != size:
                problems.append(f"{lid}: size {image.get_size()} (a layer is {size})")
            problems += [f"{lid}: {p}" for p in check(image, accents)]
        else:
            problems.append(f"{lid}: unknown kind {kind!r}")
    props = data.get("props", [])
    if len(props) > MAX_PROPS:
        problems.append(f"{region}: {len(props)} props (at most {MAX_PROPS})")
    for prop in props:
        kind = prop.get("kind")
        if kind not in PROP_FRAMES:
            problems.append(f"{region}/{prop.get('id')}: unknown prop {kind!r}")
        elif len(layers.prop_frames(kind, layers.palette("night"))) != PROP_FRAMES[kind]:
            problems.append(f"{region}/{prop.get('id')}: frame count")
    weather = data.get("weather")
    if weather and weather.get("kind") not in WEATHER:
        problems.append(f"{region}: unknown weather {weather.get('kind')!r}")
    if not VIEWS <= set(data.get("framings", {})):
        problems.append(f"{region}: framings must cover {sorted(VIEWS)}")
    return problems


def main(argv=None) -> int:
    pygame.init()
    regions = (argv or sys.argv[1:]) or layers.regions()
    problems = []
    for region in regions:
        with open(layers.SCENERY_DIR / f"{region}.json", encoding="utf-8") as f:
            problems += validate(json.load(f))
    for p in problems:
        print(p)
    print("scenery: ok" if not problems else f"scenery: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
