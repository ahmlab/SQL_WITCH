"""Layered backgrounds and the art pipeline (prompt 10)."""

import copy
import json
import random

import numpy as np
import pygame
import pytest

from engine import layers, render
from tools.art import consistency, sidecar
from tools.art.conform import allowed, check, conform, quantise
from tools.import_scenery import validate


@pytest.fixture(autouse=True)
def display():
    pygame.init()
    if not pygame.display.get_surface():
        pygame.display.set_mode((1, 1))


def frame(region="glade", **kw) -> pygame.Surface:
    canvas = render.Canvas()
    layers.Scenery(region).draw(canvas, **kw)
    return canvas


def test_layer_composition_is_deterministic():
    a = pygame.image.tobytes(frame(time_ms=1234, time="night"), "RGB")
    b = pygame.image.tobytes(frame(time_ms=1234, time="night"), "RGB")
    assert a == b


@pytest.mark.parametrize("region", layers.regions())
def test_parallax_rounding_never_leaves_a_gap(region):
    sc = layers.Scenery(region)
    width = (layers.W + layers.MARGIN) * layers.S
    for camera in np.linspace(0, sc.max_camera(), 37):
        for spec in sc.data["layers"]:
            x = sc.offset(camera, spec.get("parallax", 0))
            assert x <= 0 and x + width >= layers.W * layers.S       # the screen is covered
            assert isinstance(x, int)                                  # whole real pixels


def test_the_camera_is_clamped_to_the_margin():
    sc = layers.Scenery("glade")
    sc.draw(render.Canvas(), camera=10_000)                            # never raises, never gaps


def test_every_time_of_day_ramp_maps_every_palette_colour_into_the_palette():
    names = {n for n in dir(render) if n.isupper() and isinstance(getattr(render, n), tuple)
             and getattr(render, n) in render.PALETTE}
    assert len(names) == 32
    for time in layers.TIMES:
        ramp = layers.RAMPS[time]
        assert set(ramp) == names and set(ramp.values()) <= names
    assert all(k == v for k, v in layers.RAMPS["night"].items())


def test_day_and_night_look_different():
    assert pygame.image.tobytes(frame(time="day"), "RGB") != \
        pygame.image.tobytes(frame(time="night"), "RGB")


def test_reduced_motion_disables_particles_and_sway():
    still = [pygame.image.tobytes(frame(time_ms=t, motion=False), "RGB") for t in (0, 700, 2100)]
    assert still[0] == still[1] == still[2]
    moving = [pygame.image.tobytes(frame(time_ms=t, motion=True), "RGB") for t in (0, 2100)]
    assert moving[0] != moving[1]


def test_particles_are_a_pure_function_of_the_time():
    assert layers.particles("rain", 10, 500, 3) == layers.particles("rain", 10, 500, 3)
    for kind in ("rain", "snow", "ash", "leaves", "embers", "fireflies"):
        for x, y, size, colour in layers.particles(kind, 12, 900):
            assert 0 <= x <= layers.W and 0 <= y <= layers.H and colour in dir(render)


@pytest.mark.parametrize("region", ["glade", "asteria", "keep", "library", "archives",
                                    "barracks", "crypt"])
def test_every_act1_region_loads_from_data_with_placeholders(region):
    sc = layers.Scenery(region)
    assert sc.data["weather"]["kind"] and {"battle", "dialogue", "hearth"} <= set(sc.data["framings"])
    for view in ("battle", "dialogue", "hearth"):
        for time in ("day", "night"):
            sc.draw(render.Canvas(), view=view, time=time)
    assert validate(sc.data) == []


def test_the_validator_rejects_a_bad_layer(tmp_path):
    data = json.load(open(layers.SCENERY_DIR / "glade.json"))
    bad = copy.deepcopy(data)
    bad["layers"].append({"id": "extra", "kind": "generator", "generator": "nope", "parallax": 3})
    problems = validate(bad)
    assert any("unknown generator" in p for p in problems)
    assert any("parallax" in p for p in problems)
    assert any("planes" in p for p in problems)
    noisy = pygame.Surface(((layers.W + layers.MARGIN) * layers.S, layers.H * layers.S))
    noisy.fill((1, 2, 3))
    (layers.ASSETS / "_test").mkdir(exist_ok=True)
    pygame.image.save(noisy, str(layers.ASSETS / "_test" / "bad.png"))
    try:
        bad = copy.deepcopy(data)
        bad["layers"][1] = {"id": "far", "kind": "image", "path": "_test/bad.png", "parallax": 0.2}
        assert any("outside the palette" in p for p in validate(bad))
    finally:
        (layers.ASSETS / "_test" / "bad.png").unlink()
        (layers.ASSETS / "_test").rmdir()


def test_the_conform_step_produces_only_palette_colours_and_hard_edges():
    rng = random.Random(4)
    src = pygame.Surface((256, 144), pygame.SRCALPHA)
    for _ in range(300):
        src.fill((rng.randrange(256), rng.randrange(256), rng.randrange(256), rng.randrange(256)),
                 (rng.randrange(256), rng.randrange(144), 12, 9))
    out = conform(src, (64, 36), accents=["FOREST", "TEAL", "BUTTER"], with_outline=True)
    assert out.get_size() == (64, 36) and check(out, ["FOREST", "TEAL", "BUTTER"]) == []
    assert check(src) != []                                  # the raw image would be rejected


def test_the_consistency_check_flags_an_off_style_fixture():
    anchors = [frame(region, time="night") for region in ("glade", "keep", "crypt")]
    rng = random.Random(1)
    loud = pygame.Surface((320, 180))
    for x in range(0, 320, 4):
        for y in range(0, 180, 4):
            loud.fill(render.PALETTE[rng.randrange(32)], (x, y, 4, 4))
    calm = frame("archives", time="night")
    flagged_loud, flagged_calm = consistency.flags(anchors, [loud, calm])
    assert flagged_loud and not flagged_calm


def test_a_sidecar_exists_for_every_generated_file():
    assert sidecar.missing(layers.ASSETS) == []
    for path in layers.ASSETS.rglob("*.png"):
        data = sidecar.read(path)
        assert {"prompt", "seed", "model"} <= set(data)


def test_the_portrait_contact_sheet_builds():
    from tools.art.contact_sheet import sheet
    image = sheet(cell=24)
    assert image.get_width() > 0 and image.get_height() > image.get_width()
