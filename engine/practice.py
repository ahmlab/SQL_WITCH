"""The practice loop on screen (prompt 08 §4): the notice board and the puzzle desk.

How it works: BoardScene lists what the regions already cleared offer (data/puzzles: scrying,
riddles, carved stones, requests, query golf, quests), the Training Dummy's daily board (seeded
by today's date, no stakes) and the trickster goals of data/tricks.json, hidden as ??? until the
player finds them in a fight. PuzzleDesk is a QueryDesk (engine/hearth.py) whose answers are
judged by magic/practice.py: right, wrong (a little Fatigue, the next hint), the reference once
earned, the golf score against the companion's par. Rules live in magic/practice.py.

Must not: no rules here; no literal player-visible text; nothing changes without a query.

STATUS: board, puzzle desk (cloze, hints, reveal, golf, rewards), trickster entries.
"""

from __future__ import annotations

import json
import time
from typing import Callable

import pygame

from engine import render
from engine.grimoire import wrap
from engine.hearth import QueryDesk, draw_hearth
from i18n import t
from magic import practice
from magic.db import DATA_DIR

def _region_guardians() -> dict[str, str]:
    with open(DATA_DIR / "concepts.json", encoding="utf-8") as f:
        return {c["region"]: c["guardian"] for c in json.load(f)["concepts"]}


def open_puzzles(state) -> list[practice.Puzzle]:
    """The puzzles of every region whose guardian is beaten (the practice comes after)."""
    beaten = set(state.beaten)
    guardians = _region_guardians()
    return [p for region in practice.regions() if guardians.get(region) in beaten
            for p in practice.load(region)]


def today() -> int:
    """The Dummy's board changes once a day (the engine reads the clock; magic never does)."""
    return int(time.strftime("%Y%m%d"))


def tricks() -> list[dict]:
    with open(DATA_DIR / "tricks.json", encoding="utf-8") as f:
        return json.load(f)["tricks"]


class BoardScene:
    PLACE = "hearth"

    def __init__(self, game, back: Callable, message: str = ""):
        self.game, self.back, self.time, self.choice = game, back, 0, 0
        self.message = message

    def entries(self) -> list[practice.Puzzle]:
        return open_puzzles(self.game.state) + [practice.daily(today())]

    def enter(self): pass
    def exit(self): pass

    def update(self, dt):
        self.time += dt

    def handle(self, event):
        if event.type != pygame.KEYDOWN:
            return
        entries = self.entries()
        if event.key == pygame.K_ESCAPE:
            self.back("")
        elif event.key == pygame.K_UP:
            self.choice = (self.choice - 1) % len(entries)
        elif event.key == pygame.K_DOWN:
            self.choice = (self.choice + 1) % len(entries)
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.game.audio.play("confirm")
            puzzle = entries[min(self.choice, len(entries) - 1)]
            here = BoardScene(self.game, self.back)
            here.choice = self.choice
            self.game.switch(PuzzleDesk(self.game, puzzle,
                                        lambda line="": self.game.switch(here)))

    def draw(self, canvas):
        f = render.font()
        draw_hearth(self.game, canvas, self.time, people=False)
        box = pygame.Rect(10, 8, 300, 164)
        render.panel(canvas, box)
        f.draw(canvas, t("practice.board_title"), (box.x + 6, box.y + 4), render.VIOLET)
        solved = set(self.game.state.story.get("solved", []))
        golf = self.game.state.story.get("golf", {})
        for i, p in enumerate(self.entries()[:9]):
            y = box.y + 16 + i * 10
            mark = "*" if p.id in solved else " "
            label = f"{mark} [{t('practice.kind.' + p.kind)}] {t(p.title_key)}"
            if p.id in golf:
                label += f"  ({golf[p.id][0]}/{golf[p.id][1]} MP)"
            colour = render.INK if i == self.choice else render.SLATE
            if i == self.choice:
                f.draw(canvas, ">", (box.x + 3, y), render.GOLD)
            f.draw(canvas, label, (box.x + 10, y), colour)
        y = box.bottom - 46
        found = set(self.game.state.story.get("tricks_found", []))
        every = tricks()
        f.draw(canvas, t("practice.tricks_count", found=len(found & {x["id"] for x in every}),
                         total=len(every)), (box.x + 6, y), render.VIOLET)
        shown = [x for x in every if x["id"] in found] + [x for x in every if x["id"] not in found]
        for j, trick in enumerate(shown[:3]):           # the found ones first, then the hidden
            line = t(trick["line_key"]) if trick["id"] in found else t("practice.trick_hidden")
            f.draw(canvas, wrap(line, 70)[0], (box.x + 10, y + 9 + j * 9),
                   render.GOLD if trick["id"] in found else render.SAND)
        f.draw(canvas, t("practice.board_keys"), (box.x + 6, box.bottom - 9), render.SLATE)


class PuzzleDesk(QueryDesk):
    """A puzzle at the desk: the player's query is judged by its result (magic/practice.py)."""

    def __init__(self, game, puzzle: practice.Puzzle, back: Callable):
        self.puzzle = puzzle
        solved = set(game.state.story.get("solved", []))
        stakes = None if puzzle.kind == "board" else game.fatigue
        self.attempt = practice.Attempt(puzzle, stakes, solved)
        conn = puzzle.connect()
        draft = puzzle.template.replace(practice.BLANK, "") if puzzle.template else puzzle.draft
        super().__init__(game, puzzle.title_key, puzzle.prompt_key, conn, "", self.run, back,
                         speaker=puzzle.speaker)
        self.editor.set_text("" if puzzle.template else draft)
        self.line = t(puzzle.prompt_key, **puzzle.text_args)

    def run(self, sql):
        verdict = self.attempt.answer(sql)
        self.game.keep_fatigue()
        p = self.puzzle
        if verdict.correct:
            paid = practice.solve(self.game.state, p, verdict) if p.kind != "board" else {}
            lines = [t(f"practice.{p.id}.done") if p.kind != "board" else t("practice.board.done")]
            if verdict.score is not None and not verdict.under_par:
                lines = []                      # the companion's "done" is for making par
                lines.append(t("practice.golf_score", rows=verdict.score[0], mp=verdict.score[1],
                               par_rows=verdict.par[0], par_mp=verdict.par[1]))
                lines.append(t("practice.golf_par" if verdict.under_par else "practice.golf_over",
                               sql=p.reference))
                self.game.codex.demonstrate(p.concept, p.reference, p.speaker)
            if paid:
                found = [f"{n} x{q}" for n, q in paid.get("items", {}).items()]
                if paid.get("coins"):
                    found.append(t("hearth.coins", coins=paid["coins"]))
                lines.append(t("practice.reward", reward=", ".join(found)))
            self.game.autosave()
            return verdict.columns, verdict.rows, " ".join(lines), True
        lines = [t("practice.wrong") if verdict.fatigue else t("practice.wrong_free")]
        if verdict.hint:
            lines.append(t(verdict.hint))
        if verdict.reveal:
            lines.append(t("practice.reveal", sql=verdict.reveal))
        self.error = True
        return verdict.columns, verdict.rows, " ".join(lines), False

    def draw(self, canvas):
        super().draw(canvas)
        if self.puzzle.template:                     # the carved query, above the blank
            f = render.font()
            for i, line in enumerate(wrap(self.puzzle.template, 36)[:2]):
                f.draw(canvas, line, (self.EDITOR.x, self.EDITOR.y + 50 + i * 9), render.LEATHER)
