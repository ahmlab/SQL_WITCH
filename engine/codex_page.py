"""The Codex page (F8): every technique the player has used or seen, readable to the last word.

How it works: a list on the left (the newest page is chosen when it opens), the chosen page on
the right at full length: what the technique does, the guardian's query that showed it, the
player's own first query with it, the note on other dialects. UP/DOWN choose, PAGE UP/DOWN move
a screen at a time, typing filters the list by a word (BACKSPACE removes letters), ESC or F8
closes. The audit of December 2026 found seven of sixteen pages visible and any key closing it.

Must not: no rules here; no literal player-visible text; it changes nothing in the world.

STATUS: list, filter, newest first chosen, full page with both queries, keyboard only.
"""

from __future__ import annotations

import pygame

from engine import render
from engine.grimoire import wrap
from i18n import t

LIST_ROWS = 15
LIST = pygame.Rect(12, 22, 96, 140)
PAGE = pygame.Rect(114, 22, 194, 140)


class CodexPage:
    def __init__(self, codex, close_keys: tuple[int, ...] = (pygame.K_F8,), level=None,
                 record=None):
        self.codex = codex
        self.level = level                    # concept -> learning level (story/learning.py)
        self.record = record                  # concept -> its attempts, error solved, recalls
        self.close_keys = close_keys
        self.query = ""                       # the filter word being typed
        pages = codex.unlocked()
        newest = list(codex.pages)[-1] if codex.pages else None   # unlocked last
        ids = [p.id for p in pages]
        self.choice = ids.index(newest) if newest in ids else 0
        self.top = max(0, self.choice - LIST_ROWS + 1)
        self.scroll = 0                       # lines scrolled on the chosen page

    def pages(self) -> list:
        word = self.query.lower()
        pages = self.codex.unlocked()
        if not word:
            return pages
        return [p for p in pages if word in p.title.lower() or word in p.text.lower()
                or word in p.id.lower()]

    def chosen(self):
        pages = self.pages()
        return pages[min(self.choice, len(pages) - 1)] if pages else None

    def _move(self, step: int) -> None:
        count = len(self.pages())
        if not count:
            return
        self.choice = max(0, min(count - 1, self.choice + step))
        if self.choice < self.top:
            self.top = self.choice
        elif self.choice >= self.top + LIST_ROWS:
            self.top = self.choice - LIST_ROWS + 1
        self.scroll = 0

    def handle(self, event) -> bool:
        """False when the page closes."""
        if event.type == pygame.TEXTINPUT:
            if event.text.isprintable():
                self.query += event.text
                self.choice = self.top = self.scroll = 0
            return True
        if event.type != pygame.KEYDOWN:
            return True
        key = event.key
        if key == pygame.K_ESCAPE or key in self.close_keys:
            return False
        if key == pygame.K_UP:
            self._move(-1)
        elif key == pygame.K_DOWN:
            self._move(1)
        elif key == pygame.K_PAGEUP:
            self._move(-LIST_ROWS)
        elif key == pygame.K_PAGEDOWN:
            self._move(LIST_ROWS)
        elif key == pygame.K_RIGHT:              # read further down a long page
            self.scroll += 4
        elif key == pygame.K_LEFT:
            self.scroll = max(0, self.scroll - 4)
        elif key == pygame.K_BACKSPACE:
            self.query = self.query[:-1]
            self.choice = self.top = self.scroll = 0
        return True

    def lines(self, page) -> list[tuple[str, tuple]]:
        """The chosen page, every word of it, as (line, colour)."""
        out = [(line, render.LILAC) for line in wrap(page.text, 46)]
        if page.example:
            out += [("", render.LILAC), (t("codex.screen.shown"), render.GOLD)]
            out += [(line, render.SKY) for line in wrap(page.example, 46)]
        if page.first_query:
            out += [("", render.LILAC), (t("codex.screen.yours"), render.GOLD)]
            out += [(line, render.MINT) for line in wrap(page.first_query, 46)]
        level = self.level
        if callable(level):
            out += [("", render.LILAC), (t("codex.screen.level",
                                           level=t(f"codex.level.{level(page.id)}")), render.GOLD)]
        entry = self.record(page.id) if callable(self.record) else None
        if entry and entry["tries"]:
            said = [t("codex.screen.record", tries=entry["tries"], solved=entry["solved"])]
            if entry["fixed"]:
                said.append(t("codex.screen.fixed", mistake=t(
                    "codex.fixed." + entry["fixed"].rsplit(".", 1)[1])))
            if entry["recalls"]:
                said.append(t("codex.screen.recalls", count=entry["recalls"]))
            out += [(line, render.PEACH) for text in said for line in wrap(text, 46)]
        dialects = page.dialects
        if dialects and not dialects.startswith("codex."):
            out += [("", render.LILAC)] + [(line, render.GREY) for line in wrap(dialects, 46)]
        return out

    def draw(self, canvas) -> None:
        f = render.font()
        box = pygame.Rect(8, 6, 304, 168)
        render.cover(canvas, box, (*render.INK, 245))
        pages = self.pages()
        title = t("codex.screen.title")
        f.draw(canvas, title, (box.x + 6, box.y + 5), render.BUTTER)
        count = t("codex.screen.count", shown=len(pages), total=len(self.codex.pages))
        f.draw(canvas, count, (box.right - 6 - f.width(count), box.y + 5), render.GREY)
        if self.query:
            f.draw(canvas, t("codex.screen.filter", word=self.query),
                   (box.x + 6 + f.width(title) + 8, box.y + 5), render.GOLD)
        if not self.codex.pages:
            f.draw(canvas, t("codex.screen.empty"), (box.x + 6, box.y + 18), render.GREY)
        for i, page in enumerate(pages[self.top:self.top + LIST_ROWS]):
            n = self.top + i
            y = LIST.y + i * 9
            if n == self.choice:
                f.draw(canvas, ">", (LIST.x - 4, y), render.GOLD)
            f.draw(canvas, page.title[:15], (LIST.x + 2, y),
                   render.BUTTER if n == self.choice else render.LILAC)
            if self.level and self.level(page.id) == "applied":
                f.draw(canvas, "*", (LIST.x - 9, y), render.GOLD)   # the learning medal
        page = self.chosen()
        if page is not None:
            f.draw(canvas, page.title, (PAGE.x, PAGE.y - 9), render.GOLD)
            lines = self.lines(page)
            self.scroll = min(self.scroll, max(0, len(lines) - LIST_ROWS))
            for i, (line, colour) in enumerate(lines[self.scroll:self.scroll + LIST_ROWS]):
                f.draw(canvas, line, (PAGE.x, PAGE.y + 2 + i * 9), colour)
        f.draw(canvas, t("codex.screen.keys"), (box.x + 6, box.bottom - 9), render.GREY)
