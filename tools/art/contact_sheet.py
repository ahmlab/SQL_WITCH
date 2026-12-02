"""A portrait contact sheet per character: python tools/art/contact_sheet.py [OUT.png]

Every option of every look row (outfit, hair, hat, accessory) in every emotion, side by side, so a
reviewer sees at a glance whether generated (or hand-made) portraits are consistent (prompt 10
§3). Colours are the default look's.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402


def sheet(character: str = "witch", cell: int = 96) -> pygame.Surface:
    from engine.animation import Character, default_look, spec
    data = spec(character)
    rows = [(layer, option) for layer in ("outfit", "hair", "hat", "accessory")
            for option in data["options"][layer]]
    emotions = data["emotions"]
    out = pygame.Surface((cell * len(emotions), cell * len(rows)))
    out.fill((0x1a, 0x14, 0x23))
    for r, (layer, option) in enumerate(rows):
        look = dict(default_look(character), **{layer: option})
        who = Character(look, character)
        for e, emotion in enumerate(emotions):
            image = pygame.transform.smoothscale(who.portrait(emotion), (cell - 4, cell - 4))
            out.blit(image, (e * cell + 2, r * cell + 2))
    return out


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((1, 1))
    out = sys.argv[1] if len(sys.argv) > 1 else "contact_sheet.png"
    pygame.image.save(sheet(), out)
    print(f"wrote {out}")
