"""Layered backgrounds from data (prompt 10 §1): planes, parallax, time of day, weather, props.

How it works: a region's scenery is a data file, data/scenery/<region>.json: its layers back to
front (a procedural generator or an image, a parallax factor, a scroll speed, an optional sway),
its animated props (frames and timing, light sources drawn additively), its weather (a particle
layer) and its framings: how the battle, dialogue, Hearth and title views place the same scenery
(the ground line and the camera). Each layer is painted once per (time of day, framing) at HD
resolution (4 real pixels per logical pixel) and cached; a frame only blits.

Rules that keep the picture clean:
- Parallax: the camera's sub-pixel position is multiplied by the layer's factor and rounded to a
  whole real pixel per layer, so a layer never shimmers; every layer is wider than the screen by
  MARGIN, and the camera is clamped so no layer ever shows a gap.
- Time of day: a palette ramp (data/scenery/palette_ramps.json) maps every palette colour to the
  colour it becomes at dawn, day, dusk or night; generators paint through the ramp, so a whole
  layer changes light without a stray colour.
- Reduced motion (screen shake off): no particles, no sway, no scrolling.
- Nothing here uses a battle's random generator: patterns and particles are pure functions of a
  seed and the time.

Must not: no rules of the game here; no player-visible text.

STATUS: layer stack, generators for the seven Act 1 regions, ramps, weather, sway, props, lights,
framings, image layers (exported placeholders or conformed art).
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import pygame

from engine import gfx, render
from engine.hd_art import _Pattern, _sky_table, disc, mix, oval, poly, vgradient

S = render.WORLD_SCALE
W, H = render.LOGICAL_W, 180
MARGIN = 48                               # logical pixels of extra width for parallax
SCENERY_DIR = Path(__file__).resolve().parent.parent / "data" / "scenery"
ASSETS = Path(__file__).resolve().parent.parent / "assets" / "scenery"
TIMES = ("dawn", "day", "dusk", "night")


def _load(name: str) -> dict:
    with open(SCENERY_DIR / name, encoding="utf-8") as f:
        return json.load(f)


RAMPS = _load("palette_ramps.json")


def palette(time: str):
    """A colour function for a time of day: palette name -> RGB in that light."""
    ramp = RAMPS.get(time, {})
    return lambda name: getattr(render, ramp.get(name, name))


def regions() -> list[str]:
    return sorted(p.stem for p in SCENERY_DIR.glob("*.json") if p.stem != "palette_ramps")


# ------------------------------------------------------------------ generators (one plane each)

def _canvas(alpha: bool = True) -> pygame.Surface:
    flags = pygame.SRCALPHA if alpha else 0
    return pygame.Surface(((W + MARGIN) * S, H * S), flags)


def gen_sky(c, g, args) -> pygame.Surface:
    """The sky: a gradient, the sky-table's faint rows and columns, stars, the moon or sun."""
    s = _canvas(alpha=False)
    w, gy = s.get_width(), g * S
    vgradient(s, (0, 0, w, gy), [(0, c("INK")), (0.4, c("NIGHT")), (0.8, c("DUSK")),
                                 (1, c(args.get("horizon", "VIOLET")))])
    s.fill(c(args.get("horizon", "VIOLET")), (0, gy, w, H * S - gy))
    _sky_table(s, gy)                          # the sky is a table: a header of column names
    rng = _Pattern(args.get("seed", 7))
    for _ in range(args.get("stars", 120)):
        x, y = rng.next() % w, rng.next() % int(gy * 0.7)
        disc(s, (c("LILAC"), c("WHITE"), c("SKY"))[rng.next() % 3], (x, y),
             (1, 1, 2, 2, 3)[rng.next() % 5], 170)
    return s


def gen_hills(c, g, args) -> pygame.Surface:
    s = _canvas()
    w = s.get_width()
    base = (g - args.get("height", 30)) * S
    amp, freq = args.get("amp", 14) * S, args.get("freq", 0.005)
    seed = args.get("seed", 3)
    pts = [(0, H * S)]
    for x in range(0, w + 8, 8):
        y = base - amp * (0.5 + 0.5 * math.sin(x * freq + seed) * math.cos(x * freq * 0.37 + seed * 2))
        pts.append((x, y))
    pts.append((w, H * S))
    pygame.draw.polygon(s, c(args.get("colour", "DUSK")), pts)
    return s


def gen_pines(c, g, args) -> pygame.Surface:
    s = _canvas()
    rng = _Pattern(args.get("seed", 11))
    dark, light = c(args.get("dark", "NIGHT")), c(args.get("light", "TEAL"))
    x, w = -20, s.get_width()
    while x < w + 20:
        h = (22 + rng.next() % 16) * S * args.get("scale", 1.0)
        tw = h * 0.42
        base = g * S
        pygame.draw.rect(s, c("BARK"), (x - 3, base - h * 0.12, 6, h * 0.14))
        for tier in range(4):
            ty = base - h * (0.15 + tier * 0.22)
            ww = tw * (1 - tier * 0.2)
            poly(s, mix(dark, light, 0.25 + tier * 0.15), [(x - ww / 2, ty), (x, ty - h * 0.32),
                                                          (x + ww / 2, ty)])
        x += tw * (0.55 + (rng.next() % 30) / 100)
    return s


def gen_houses(c, g, args) -> pygame.Surface:
    """Asteria's cottages: walls, thatched roofs, lit windows."""
    s = _canvas()
    rng = _Pattern(args.get("seed", 5))
    x, w = 6 * S, s.get_width()
    while x < w:
        hw, hh = (24 + rng.next() % 12) * S, (14 + rng.next() % 6) * S
        base = g * S
        pygame.draw.rect(s, c(args.get("wall", "CLAY")), (x, base - hh, hw, hh))
        poly(s, c(args.get("roof", "AMBER")), [(x - 3 * S, base - hh), (x + hw / 2, base - hh - 10 * S),
                                               (x + hw + 3 * S, base - hh)])
        for wx in range(int(x + 4 * S), int(x + hw - 6 * S), 9 * S):
            pygame.draw.rect(s, c("BUTTER"), (wx, base - hh + 4 * S, 4 * S, 4 * S))
        x += hw + (8 + rng.next() % 30) * S
    return s


def gen_walls(c, g, args) -> pygame.Surface:
    """Castle walls with battlements (the Keep, the Barracks)."""
    s = _canvas()
    w, base = s.get_width(), g * S
    top = base - min(args.get("height", 40), g - 10) * S
    stone = c(args.get("stone", "SLATE"))
    pygame.draw.rect(s, stone, (0, top, w, base - top))
    for x in range(0, w, 14 * S):
        pygame.draw.rect(s, stone, (x, top - 6 * S, 8 * S, 6 * S))
    seam = mix(stone, c("INK"), 0.35)
    for row, y in enumerate(range(int(top), int(base), 6 * S)):
        pygame.draw.line(s, seam, (0, y), (w, y), 1)
        for x in range((row % 2) * 6 * S, w, 12 * S):
            pygame.draw.line(s, seam, (x, y), (x, y + 6 * S), 1)
    return s


def gen_shelves(c, g, args) -> pygame.Surface:
    """The Library: tall shelves of books in no order."""
    s = _canvas()
    rng = _Pattern(args.get("seed", 9))
    w, base = s.get_width(), g * S
    colours = [c(n) for n in ("WINE", "NAVY", "FOREST", "AMBER", "LEATHER", "RUST")]
    tall = min(70, g - 6)                          # the shelves fit the sky the framing leaves
    shelves = max(2, tall // 13)
    for x in range(0, w, 40 * S):
        pygame.draw.rect(s, c("BARK"), (x, base - tall * S, 36 * S, tall * S))
        for shelf in range(shelves):
            y = base - (tall - 4) * S + shelf * 13 * S
            bx = x + 2 * S
            while bx < x + 34 * S:
                bw = (2 + rng.next() % 3) * S
                bh = (8 + rng.next() % 4) * S
                pygame.draw.rect(s, colours[rng.next() % len(colours)], (bx, y + 12 * S - bh, bw, bh))
                bx += bw + S
    return s


def gen_arches(c, g, args) -> pygame.Surface:
    """Arches (the Twin Archives, the Crypt)."""
    s = _canvas()
    w, base = s.get_width(), g * S
    stone = c(args.get("stone", "SLATE"))
    inner = c(args.get("inner", "INK"))
    tall = min(60, g - 6)
    k = tall / 60
    for x in range(0, w, 50 * S):
        pygame.draw.rect(s, stone, (x, base - tall * S, 46 * S, tall * S))
        pygame.draw.rect(s, inner, (x + 8 * S, base - 44 * k * S, 30 * S, 44 * k * S))
        pygame.draw.ellipse(s, inner, (x + 8 * S, base - 58 * k * S, 30 * S, 28 * k * S))
    return s


def gen_tents(c, g, args) -> pygame.Surface:
    """The Barracks: rows of tents and banners."""
    s = _canvas()
    w, base = s.get_width(), g * S
    for i, x in enumerate(range(0, w, 34 * S)):
        poly(s, c(args.get("cloth", "SAND")), [(x, base), (x + 14 * S, base - 20 * S), (x + 28 * S, base)])
        pygame.draw.line(s, c("BARK"), (x + 14 * S, base - 20 * S), (x + 14 * S, base - 32 * S), S)
        poly(s, c(args.get("banner", "RED")), [(x + 14 * S, base - 32 * S), (x + 24 * S, base - 29 * S),
                                               (x + 14 * S, base - 26 * S)])
    return s


def gen_stones(c, g, args) -> pygame.Surface:
    """Standing stones and graves (the Crypt)."""
    s = _canvas()
    rng = _Pattern(args.get("seed", 13))
    w, base = s.get_width(), g * S
    x = 4 * S
    while x < w:
        hh = (8 + rng.next() % 14) * S
        pygame.draw.rect(s, c(args.get("stone", "GREY")), (x, base - hh, 9 * S, hh))
        pygame.draw.ellipse(s, c(args.get("stone", "GREY")), (x, base - hh - 4 * S, 9 * S, 8 * S))
        x += (14 + rng.next() % 18) * S
    return s


def gen_fields(c, g, args) -> pygame.Surface:
    """Asteria's fields: stripes of crops towards the horizon."""
    s = _canvas()
    w = s.get_width()
    colours = [c(n) for n in args.get("crops", ["GOLD", "GRASS", "AMBER"])]
    for i, y in enumerate(range(g * S, H * S, 5 * S)):
        pygame.draw.rect(s, colours[i % len(colours)], (0, y, w, 5 * S))
    return s


def gen_meadow(c, g, args) -> pygame.Surface:
    """The ground: a gradient, its edge, grass blades and a few flowers."""
    s = _canvas()
    w, gy = s.get_width(), g * S
    top, bottom = c(args.get("top", "FOREST")), c(args.get("bottom", "FOREST"))
    vgradient(s, (0, gy, w, H * S - gy), [(0, top), (0.12, mix(top, c("GRASS"), 0.35)),
                                          (1, mix(bottom, c("INK"), 0.35))])
    pygame.draw.line(s, mix(c("GRASS"), c("MINT"), 0.4), (0, gy), (w, gy), 3)
    rng = _Pattern(args.get("seed", 3))
    for _ in range(args.get("blades", 700)):
        x = rng.next() % w
        y = gy + 6 + rng.next() % max(1, H * S - gy - 6)
        h = 6 + rng.next() % 10
        pygame.draw.line(s, mix(top, c("GRASS"), (rng.next() % 100) / 100), (x, y),
                         (x + (rng.next() % 7) - 3, y - h), 2)
    for _ in range(args.get("flowers", 30)):
        x, y = rng.next() % w, gy + 20 + rng.next() % max(1, H * S - gy - 30)
        colour = (c("BUTTER"), c("LILAC"), c("PEACH"), c("WHITE"))[rng.next() % 4]
        for a in range(5):
            disc(s, colour, (x + 4 * math.cos(a * 1.26), y + 4 * math.sin(a * 1.26)), 2)
    return s


def gen_grass_front(c, g, args) -> pygame.Surface:
    """Foreground silhouettes: tall dark tufts at the bottom edge (they sway)."""
    s = _canvas()
    rng = _Pattern(args.get("seed", 17))
    w = s.get_width()
    for _ in range(args.get("tufts", 40)):
        x = rng.next() % w
        h = (6 + rng.next() % 8) * S
        poly(s, c(args.get("colour", "INK")), [(x - 3 * S, H * S), (x + 3 * S, H * S), (x, H * S - h)])
    return s


GENERATORS = {"sky": gen_sky, "hills": gen_hills, "pines": gen_pines, "houses": gen_houses,
              "walls": gen_walls, "shelves": gen_shelves, "arches": gen_arches,
              "tents": gen_tents, "stones": gen_stones, "fields": gen_fields,
              "meadow": gen_meadow, "grass_front": gen_grass_front}


# ------------------------------------------------------------------ props and lights

def prop_frames(kind: str, c) -> list[pygame.Surface]:
    if kind == "moon":
        s = pygame.Surface((32 * S, 32 * S), pygame.SRCALPHA)
        m = 16 * S
        for r, a in ((15 * S, 18), (11 * S, 30), (8 * S, 45)):
            disc(s, c("BUTTER"), (m, m), r, a)
        disc(s, c("BUTTER"), (m, m), 6.5 * S)
        disc(s, c("NIGHT"), (m + 3.5 * S, m - 2 * S), 5.75 * S)
        return [s]
    if kind == "lantern":
        frames = []
        for f in range(3):
            s = pygame.Surface((8 * S, 12 * S), pygame.SRCALPHA)
            pygame.draw.rect(s, c("BARK"), (S * 2, 0, S * 4, S))
            pygame.draw.rect(s, c("GOLD" if f != 1 else "BUTTER"), (S * 2, S * 2, S * 4, S * 6))
            pygame.draw.rect(s, c("INK"), (S * 2, S * 2, S * 4, S * 6), S // 2)
            frames.append(s)
        return frames
    if kind == "torch":
        from engine.hd_art import flame
        return [flame(f) for f in range(4)]
    raise ValueError(f"unknown prop {kind!r}")


@lru_cache(maxsize=16)
def _glow(radius: int, colour: tuple) -> pygame.Surface:
    s = pygame.Surface((radius * 2 * S, radius * 2 * S))
    for i in range(radius * S, 0, -S):
        k = 1 - i / (radius * S)
        pygame.draw.circle(s, tuple(round(v * k * 0.35) for v in colour), (radius * S, radius * S), i)
    return s


# ------------------------------------------------------------------ particles (weather)

def particles(kind: str, count: int, time: int, seed: int = 1) -> list[tuple]:
    """Weather as (x, y, size, colour name) in logical pixels: a pure function of the time."""
    rng = _Pattern(seed)
    out = []
    for i in range(count):
        base_x, base_y, speed = rng.next() % W, rng.next() % H, 20 + rng.next() % 30
        t = time / 1000
        if kind == "rain":
            out.append(((base_x - t * speed * 0.4) % W, (base_y + t * speed * 4) % H, 3, "SKY"))
        elif kind == "snow":
            out.append(((base_x + 6 * math.sin(t + i)) % W, (base_y + t * speed * 0.6) % H, 1, "WHITE"))
        elif kind == "ash":
            out.append(((base_x + t * 4) % W, (base_y + t * speed * 0.3) % H, 1, "GREY"))
        elif kind == "leaves":
            out.append(((base_x + t * speed) % W, (base_y + t * speed * 0.5 + 4 * math.sin(t * 2 + i)) % H,
                        2, ("GOLD", "AMBER", "RUST")[i % 3]))
        elif kind == "embers":
            out.append(((base_x + 5 * math.sin(t + i)) % W, (base_y - t * speed * 0.8) % H, 1,
                        ("GOLD", "AMBER")[i % 2]))
        elif kind == "fireflies":
            if (int(t * 2) + i) % 3:                  # they blink
                out.append(((base_x + 8 * math.sin(t * 0.7 + i)) % W,
                            (base_y * 0.5 + 60 + 5 * math.cos(t + i * 1.7)) % H, 1, "BUTTER"))
    return out


# ------------------------------------------------------------------ the scenery

class Scenery:
    def __init__(self, region: str):
        self.region = region
        self.data = _load(f"{region}.json")

    def framing(self, view: str) -> dict:
        frames = self.data["framings"]
        return dict(frames.get(view) or frames["battle"])

    def max_camera(self) -> float:
        most = max((l.get("parallax", 0) for l in self.data["layers"]), default=0)
        return MARGIN / most if most else 0.0

    @staticmethod
    def offset(camera: float, parallax: float) -> int:
        """Real pixels a layer moves for a camera position: rounded per layer (no shimmer)."""
        return -int(round(camera * parallax * S))

    def layer_surface(self, spec: dict, time: str, ground: int) -> pygame.Surface:
        return _layer(self.region, spec["id"], time, ground)

    def draw(self, canvas, view: str = "battle", time_ms: int = 0, time: str = "night",
             motion: bool = True, camera: float | None = None) -> None:
        frame = self.framing(view)
        ground = frame.get("ground_y", 60)
        cam = max(0.0, min(self.max_camera(), frame.get("camera", 0) if camera is None else camera))
        hd = getattr(canvas, "scale", 1) >= S
        for spec in self.data["layers"]:
            image = self.layer_surface(spec, time, ground)
            x = self.offset(cam, spec.get("parallax", 0))
            if motion and spec.get("scroll"):
                x = -int(time_ms * spec["scroll"] * S / 1000) % image.get_width() - image.get_width()
            if motion and spec.get("sway"):
                x += int(round(math.sin(time_ms / 900) * spec["sway"] * S))
            if hd:
                pygame.Surface.blit(canvas, image, (x, 0))
                if spec.get("scroll") and motion:
                    pygame.Surface.blit(canvas, image, (x + image.get_width(), 0))
            else:
                small = pygame.transform.scale(image, (image.get_width() // S, H))
                canvas.blit(small, (x // S, 0))
        c = palette(time)
        for prop in self.data.get("props", []):
            frames = prop_frames(prop["kind"], c)
            image = frames[(time_ms // prop.get("ms", 200)) % len(frames)] if motion else frames[0]
            px, py = prop["at"]
            if hd:
                gfx.blit_hd(canvas, image, (px, py))
                if prop.get("light"):
                    r = prop["light"]
                    glow = _glow(r, c(prop.get("colour", "GOLD")))
                    cx = (px + image.get_width() / (2 * S) - r) * S
                    cy = (py + image.get_height() / (2 * S) - r) * S
                    pygame.Surface.blit(canvas, glow, (round(cx), round(cy)), None,
                                        pygame.BLEND_RGB_ADD)
        weather = self.data.get("weather")
        if weather and motion and frame.get("weather", True):
            for x, y, size, colour in particles(weather["kind"], weather.get("count", 30), time_ms,
                                                weather.get("seed", 1)):
                if weather["kind"] == "rain":
                    gfx.line(canvas, c(colour), (x, y), (x - 1, y + size))
                else:
                    gfx.circle(canvas, c(colour), (x, y), size * 0.5)


@lru_cache(maxsize=64)
def _layer(region: str, layer_id: str, time: str, ground: int) -> pygame.Surface:
    data = _load(f"{region}.json")
    spec = next(l for l in data["layers"] if l["id"] == layer_id)
    c = palette(time)
    if spec.get("kind") == "image":
        image = pygame.image.load(str(ASSETS / spec["path"]))
        return image.convert_alpha() if pygame.display.get_surface() else image
    return GENERATORS[spec["generator"]](c, ground, spec.get("args", {}))


@lru_cache(maxsize=16)
def scenery(region: str) -> Scenery:
    return Scenery(region)
