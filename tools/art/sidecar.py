"""Every generated asset records how to make it again (prompt 10 §3): a sidecar JSON.

The sidecar sits next to the image (forest.png -> forest.json) and holds the prompt, the seed,
the model (or the procedural generator), the prompt template version, and what the conform
step did. missing() lists the images in a folder that have no sidecar: the build fails on any.

STATUS: write, read, missing.
"""

from __future__ import annotations

import json
from pathlib import Path


def path_of(image: Path) -> Path:
    return Path(image).with_suffix(".json")


def write(image: Path, prompt: str, seed, model: str, **more) -> Path:
    data = {"prompt": prompt, "seed": seed, "model": model, **more}
    out = path_of(image)
    out.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def read(image: Path) -> dict | None:
    p = path_of(image)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def missing(folder: Path) -> list[Path]:
    return sorted(p for p in Path(folder).rglob("*.png") if not path_of(p).exists())
