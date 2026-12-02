"""Export every region's procedural placeholder planes as PNG layers: python tools/art/export_placeholders.py

Each plane of data/scenery/<region>.json is painted at its generation size (4x the 320x180 target
plus the parallax margin, night light) and saved as assets/scenery/<region>/<layer>.png with a
sidecar JSON (tools/art/sidecar.py). They double as the layout masks the per-layer generation
step is asked to respect (docs/ART_PIPELINE.md, docs/ART_PROMPTS.md).

STATUS: export with sidecars, for every Act 1 region.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from engine import layers  # noqa: E402
from tools.art.sidecar import write  # noqa: E402


def export(region: str, out_dir: Path = layers.ASSETS) -> list[Path]:
    scenery = layers.Scenery(region)
    ground = scenery.framing("battle")["ground_y"]
    paths = []
    for spec in scenery.data["layers"]:
        if spec.get("kind") != "generator":
            continue
        image = layers.GENERATORS[spec["generator"]](layers.palette("night"), ground,
                                                     spec.get("args", {}))
        path = out_dir / region / f"{spec['id']}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(image, str(path))
        write(path, f"procedural placeholder: {spec['generator']} for {region}",
              spec.get("args", {}).get("seed"), f"engine/layers.py:{spec['generator']}",
              template="placeholder", ground_y=ground, size=list(image.get_size()))
        paths.append(path)
    return paths


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((1, 1))
    for region in layers.regions():
        for path in export(region):
            print(path.relative_to(ROOT))
