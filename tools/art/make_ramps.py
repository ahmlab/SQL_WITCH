"""Write data/scenery/palette_ramps.json: how every palette colour looks at each time of day.

    python tools/art/make_ramps.py

How it works: for each time of day (dawn, day, dusk, night) every one of the 32 palette colours
is mixed towards that time's light by its strength and snapped to the nearest palette colour,
so a ramp always maps the palette onto itself (no stray colours). Night is the identity: the
game's art is painted at night. The output is data: a person can edit any single mapping by hand.

STATUS: ramps for dawn, day, dusk, night.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from engine import render  # noqa: E402

LIGHT = {"dawn": ((0xf2, 0xc8, 0xa5), 0.35), "day": ((0xfb, 0xf7, 0xef), 0.45),
         "dusk": ((0x8c, 0x2a, 0x3a), 0.3), "night": ((0, 0, 0), 0.0)}


def names() -> dict[str, tuple]:
    return {n: getattr(render, n) for n in dir(render)
            if n.isupper() and isinstance(getattr(render, n), tuple) and len(getattr(render, n)) == 3
            and getattr(render, n) in render.PALETTE}


def nearest(rgb, palette: dict[str, tuple]) -> str:
    return min(palette, key=lambda n: sum((a - b) ** 2 for a, b in zip(palette[n], rgb)))


# The sky's dark colours become the time's sky, by hand: a plain mix would turn day into grey.
SKY = {"dawn": {"INK": "DUSK", "NIGHT": "VIOLET", "DUSK": "LAVENDER", "VIOLET": "CLAY",
                "LAVENDER": "PEACH", "LILAC": "PEACH", "NAVY": "VIOLET", "SLATE": "LAVENDER"},
       "day": {"INK": "NAVY", "NIGHT": "BLUE", "DUSK": "SKY", "VIOLET": "SKY", "LAVENDER": "SKY",
               "LILAC": "WHITE", "NAVY": "BLUE", "SLATE": "GREY", "TEAL": "AQUA",
               "FOREST": "FOREST", "BARK": "LEATHER"},
       "dusk": {"INK": "NIGHT", "NIGHT": "WINE", "DUSK": "WINE", "VIOLET": "RUST",
                "LAVENDER": "BRICK", "LILAC": "CLAY", "NAVY": "DUSK", "SLATE": "DUSK"},
       "night": {}}


def build() -> dict:
    palette = names()
    out = {"_comment": "Time-of-day palette ramps (prompt 10, engine/layers.py). For each time, every palette colour (by name, engine/render.py) maps to the palette colour it becomes in that light. Written by tools/art/make_ramps.py; edit any mapping by hand. Night is the identity: the art is painted at night."}
    for time, (light, k) in LIGHT.items():
        ramp = {}
        for name, rgb in palette.items():
            mixed = tuple(round(c + (l - c) * k) for c, l in zip(rgb, light))
            ramp[name] = name if k == 0 else nearest(mixed, palette)
        ramp.update(SKY[time])
        out[time] = ramp
    return out


if __name__ == "__main__":
    path = ROOT / "data" / "scenery" / "palette_ramps.json"
    path.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8")
    print(f"wrote {path}")
