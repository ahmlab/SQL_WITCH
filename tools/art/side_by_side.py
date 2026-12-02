"""Generated vs conformed, next to each other: python tools/art/side_by_side.py SOURCE CONFORMED OUT

The source is scaled to the conformed image's height (smooth), the conformed one is enlarged with
hard edges (as the game shows it): a reviewer sees what the conform step kept and lost.
"""

from __future__ import annotations

import sys

import pygame


def side_by_side(source: pygame.Surface, conformed: pygame.Surface, height: int = 360):
    k = height / conformed.get_height()
    a = pygame.transform.smoothscale(source, (round(source.get_width() * height / source.get_height()), height))
    b = pygame.transform.scale(conformed, (round(conformed.get_width() * k), height))
    out = pygame.Surface((a.get_width() + b.get_width() + 8, height))
    out.fill((0x1a, 0x14, 0x23))
    out.blit(a, (0, 0))
    out.blit(b, (a.get_width() + 8, 0))
    return out


if __name__ == "__main__":
    pygame.init()
    src, conf, out = sys.argv[1:4]
    pygame.image.save(side_by_side(pygame.image.load(src), pygame.image.load(conf)), out)
