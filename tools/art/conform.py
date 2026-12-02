"""Force an image into the game's look (prompt 10 §3): python tools/art/conform.py IN OUT --size W H [--accents A B C]

How it works: the image (a generated background plane, portrait or prop, made 4-8x larger than
it will be shown) is downscaled with area filtering to its target size, every pixel is snapped to
the nearest colour of the 32-colour palette plus the region's three accents, and alpha is made
hard (a pixel is fully there or fully gone: no anti-aliased fringes). An optional outline in INK
follows the shape's edge. check() rejects any image with a stray colour or a soft edge. The
output gets a sidecar JSON that copies the source's (prompt, seed, model) and says what was done.

Must not: never change the source file; never let a non-palette colour through.

STATUS: downscale, quantise, hard alpha, outline, check, sidecar.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pygame

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from engine import render  # noqa: E402
from tools.art.sidecar import read as read_sidecar, write as write_sidecar  # noqa: E402


def allowed(accents=()) -> np.ndarray:
    colours = list(render.PALETTE) + [getattr(render, a) for a in accents]
    return np.array(sorted(set(colours)), dtype=np.int32)


def quantise(image: pygame.Surface, colours: np.ndarray, alpha_cut: int = 128) -> pygame.Surface:
    rgb = pygame.surfarray.array3d(image).astype(np.int32)
    try:
        alpha = pygame.surfarray.array_alpha(image)
    except ValueError:
        alpha = np.full(rgb.shape[:2], 255, dtype=np.uint8)
    flat = rgb.reshape(-1, 3)
    best = np.zeros(len(flat), dtype=np.int32)
    best_d = np.full(len(flat), np.iinfo(np.int64).max, dtype=np.int64)
    for i, colour in enumerate(colours):                     # nearest palette colour
        d = ((flat - colour) ** 2).sum(axis=1)
        closer = d < best_d
        best[closer], best_d[closer] = i, d[closer]
    out_rgb = colours[best].reshape(rgb.shape).astype(np.uint8)
    out = pygame.Surface(image.get_size(), pygame.SRCALPHA)
    pygame.surfarray.blit_array(out, out_rgb)
    hard = np.where(alpha >= alpha_cut, 255, 0).astype(np.uint8)
    pygame.surfarray.pixels_alpha(out)[:] = hard
    return out


def outline(image: pygame.Surface, colour=render.INK) -> pygame.Surface:
    """A one-pixel INK outline around the opaque shape (props and portraits)."""
    alpha = pygame.surfarray.array_alpha(image) > 0
    edge = np.zeros_like(alpha)
    edge[1:, :] |= alpha[:-1, :]
    edge[:-1, :] |= alpha[1:, :]
    edge[:, 1:] |= alpha[:, :-1]
    edge[:, :-1] |= alpha[:, 1:]
    edge &= ~alpha
    out = image.copy()
    px = pygame.surfarray.pixels3d(out)
    pa = pygame.surfarray.pixels_alpha(out)
    px[edge] = colour
    pa[edge] = 255
    del px, pa
    return out


def conform(image: pygame.Surface, size: tuple[int, int], accents=(), with_outline=False):
    small = pygame.transform.smoothscale(image.convert_alpha() if pygame.display.get_surface()
                                         else image, size)
    out = quantise(small, allowed(accents))
    return outline(out) if with_outline else out


def check(image: pygame.Surface, accents=()) -> list[str]:
    """Problems that make an image unfit: colours outside the palette, soft alpha edges."""
    colours = {tuple(c) for c in allowed(accents)}
    rgb = pygame.surfarray.array3d(image).reshape(-1, 3)
    try:
        alpha = pygame.surfarray.array_alpha(image).reshape(-1)
    except ValueError:
        alpha = np.full(len(rgb), 255)
    opaque = rgb[alpha > 0]
    stray = {tuple(c) for c in np.unique(opaque, axis=0)} - colours if len(opaque) else set()
    problems = []
    if stray:
        problems.append(f"{len(stray)} colour(s) outside the palette, e.g. {sorted(stray)[0]}")
    soft = int(((alpha > 0) & (alpha < 255)).sum())
    if soft:
        problems.append(f"{soft} semi-transparent pixel(s): anti-aliased fringes")
    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--size", type=int, nargs=2, required=True)
    parser.add_argument("--accents", nargs="*", default=[])
    parser.add_argument("--outline", action="store_true")
    args = parser.parse_args(argv)
    pygame.init()
    image = pygame.image.load(str(args.source))
    out = conform(image, tuple(args.size), args.accents, args.outline)
    problems = check(out, args.accents)
    if problems:
        print("rejected:", "; ".join(problems))
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(out, str(args.out))
    source = read_sidecar(args.source) or {}
    write_sidecar(args.out, source.get("prompt", ""), source.get("seed"), source.get("model", ""),
                  conformed_from=str(args.source), size=list(args.size), accents=args.accents)
    print(f"conformed {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
