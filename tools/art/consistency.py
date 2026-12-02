"""Does an image belong with the style anchors? python tools/art/consistency.py ANCHOR_DIR IMAGE...

How it works: every image is reduced to two measures: its palette histogram (the share of each
palette colour, after snapping to the palette) and its edge density (how often a pixel differs
from its right or lower neighbour: busy art has many edges). The anchor set's measures give a
mean and a spread; an image whose histogram is far from the anchors' (L1 distance above
HIST_LIMIT) or whose edge density is more than EDGE_Z spreads away is flagged for regeneration.

STATUS: histogram, edge density, flags with reasons.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pygame

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.art.conform import allowed, quantise  # noqa: E402

HIST_LIMIT = 1.2                  # regions differ in their accents; noise is far beyond
EDGE_Z = 2.5
SAMPLE = (320, 180)


def measures(image: pygame.Surface) -> tuple[np.ndarray, float]:
    small = pygame.transform.smoothscale(image.convert_alpha() if pygame.display.get_surface()
                                         else image, SAMPLE)
    colours = allowed()
    q = pygame.surfarray.array3d(quantise(small, colours)).astype(np.int32)
    index = {tuple(c): i for i, c in enumerate(colours)}
    flat = [index[tuple(p)] for p in q.reshape(-1, 3)]
    hist = np.bincount(flat, minlength=len(colours)) / len(flat)
    diff = (q[1:, :, :] != q[:-1, :, :]).any(axis=2).mean() + (q[:, 1:, :] != q[:, :-1, :]).any(axis=2).mean()
    return hist, float(diff / 2)


def flags(anchors: list[pygame.Surface], images: list[pygame.Surface]) -> list[list[str]]:
    a = [measures(i) for i in anchors]
    mean_hist = np.mean([h for h, _ in a], axis=0)
    edges = np.array([e for _, e in a])
    mu, sd = edges.mean(), max(edges.std(), 0.02)
    out = []
    for image in images:
        hist, edge = measures(image)
        reasons = []
        if np.abs(hist - mean_hist).sum() > HIST_LIMIT:
            reasons.append("palette: far from the anchors")
        if abs(edge - mu) / sd > EDGE_Z:
            reasons.append("detail: edge density off the anchors")
        out.append(reasons)
    return out


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    pygame.init()
    anchors = [pygame.image.load(str(p)) for p in sorted(Path(argv[0]).glob("*.png"))]
    paths = [Path(p) for p in argv[1:]]
    bad = 0
    for path, reasons in zip(paths, flags(anchors, [pygame.image.load(str(p)) for p in paths])):
        print(f"{path}: {'ok' if not reasons else '; '.join(reasons)}")
        bad += bool(reasons)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
