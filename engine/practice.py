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

import datetime
import json
import time
from typing import Callable

import pygame

from engine import render
from engine import settings as settings_screen
from engine.grimoire import wrap
from engine.hearth import QueryDesk, draw_hearth
from i18n import t
from magic import diagnose, practice
from magic.guard import Miscast
from magic.db import DATA_DIR

def open_puzzles(state) -> list[practice.Puzzle]:
    """The puzzles the notice board offers now (the rules: magic/practice.board)."""
    return [p for p, _ in practice.board(state)]


def today() -> int:
    """The Dummy's board changes once a day (the engine reads the clock; magic never does)."""
    return int(time.strftime("%Y%m%d"))


def day_number() -> int:
    """Today as a plain day count, for the learning record (reviews are counted in days)."""
    return datetime.date.today().toordinal()


def tricks() -> list[dict]:
    with open(DATA_DIR / "tricks.json", encoding="utf-8") as f:
        return json.load(f)["tricks"]


class BoardScene:
    """The notice board. Every entry can be reached with the keyboard: the list scrolls with
    the choice and says where it is; the chosen entry shows its region, concept and state
    (new, solved, solved with help), and what it still needs when its concept comes later."""
    PLACE = "hearth"
    ROWS = 8                                     # entries on the board at once

    def __init__(self, game, back: Callable, message: str = ""):
        self.game, self.back, self.time, self.choice = game, back, 0, 0
        self.message = message
        self.top = 0
        self.review = practice.review(game.state, day_number())   # first on the board, if any
        self.next = practice.suggested(game.state)
        if self.review is None and self.next is not None:         # start on what comes next
            self.choice = [p.id for p in self.entries()].index(self.next.id)

    def listing(self) -> list[tuple[practice.Puzzle, str | None]]:
        first = [(self.review, None)] if self.review else []
        return first + practice.board(self.game.state) + [(practice.daily(today()), None)]

    def entries(self) -> list[practice.Puzzle]:
        return [p for p, _ in self.listing()]

    def enter(self): pass
    def exit(self): pass

    def update(self, dt):
        self.time += dt

    def _follow(self, count: int) -> None:
        self.choice = max(0, min(self.choice, count - 1))
        if self.choice < self.top:
            self.top = self.choice
        elif self.choice >= self.top + self.ROWS:
            self.top = self.choice - self.ROWS + 1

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
        elif event.key == pygame.K_PAGEUP:
            self.choice = max(0, self.choice - self.ROWS)
        elif event.key == pygame.K_PAGEDOWN:
            self.choice = min(len(entries) - 1, self.choice + self.ROWS)
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.game.audio.play("confirm")
            puzzle = entries[min(self.choice, len(entries) - 1)]
            here = BoardScene(self.game, self.back)
            here.choice, here.top = self.choice, self.top      # the focus stays on return
            self.game.switch(PuzzleDesk(self.game, puzzle,
                                        lambda line="": self.game.switch(here)))
        self._follow(len(entries))

    def state_of(self, puzzle: practice.Puzzle) -> str:
        story = self.game.state.story
        if puzzle.id in story.get("assisted", []) and puzzle.id not in story.get("autonomous", []):
            return "assisted"
        return "solved" if puzzle.id in story.get("solved", []) else "new"

    def draw(self, canvas):
        f = render.font()
        draw_hearth(self.game, canvas, self.time, people=False)
        box = pygame.Rect(10, 8, 300, 164)
        render.panel(canvas, box)
        f.draw(canvas, t("practice.board_title"), (box.x + 6, box.y + 4), render.VIOLET)
        listing = self.listing()
        self._follow(len(listing))
        where = t("practice.board_position", n=self.choice + 1, total=len(listing))
        f.draw(canvas, where, (box.right - 6 - f.width(where), box.y + 4), render.SLATE)
        golf = self.game.state.story.get("golf", {})
        for i, (p, needs) in enumerate(listing[self.top:self.top + self.ROWS]):
            n = self.top + i
            y = box.y + 16 + i * 10
            mark = {"solved": "*", "assisted": "+", "new": " "}[self.state_of(p)]
            label = f"{mark} [{t('practice.kind.' + p.kind)}] {t(p.title_key)}"
            if p.id in golf:
                label += f"  ({golf[p.id][0]}/{golf[p.id][1]} MP)"
            if self.review and n == 0:
                label += "  " + t("practice.review", concept=p.concept)
            elif needs:
                label += "  " + t("practice.needs", concept=needs)
            elif practice.is_warm_up(p, self.game.state.beaten):
                label += "  " + t("practice.warm_up", concept=p.concept)
            elif self.next and p.id == self.next.id:
                label += "  " + t("practice.next")
            colour = render.INK if n == self.choice else (render.GREY if needs else render.SLATE)
            if n == self.choice:
                f.draw(canvas, ">", (box.x + 3, y), render.GOLD)
            f.draw(canvas, label[:70], (box.x + 10, y), colour)
        if self.top > 0:
            f.draw(canvas, "^", (box.right - 10, box.y + 16), render.GOLD)
        if self.top + self.ROWS < len(listing):
            f.draw(canvas, "v", (box.right - 10, box.y + 16 + (self.ROWS - 1) * 10), render.GOLD)
        chosen, needs = listing[self.choice]
        region = t(f"map.region.{chosen.region}") if chosen.region != "any" else "-"
        detail = t("practice.board_detail", region=region, concept=chosen.concept,
                   state=t("practice.state." + self.state_of(chosen)))
        f.draw(canvas, detail[:72], (box.x + 6, box.y + 18 + self.ROWS * 10), render.LEATHER)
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
    """A puzzle at the desk: the player's query is judged by its result (magic/practice.py).

    Two actions for one table (audit): F5 tries a query on a fresh copy (Probar: free, no
    judgement); CTRL+ENTER hands it in (Entregar: judged on every copy of the data, with the
    first concrete difference when wrong). The prompt stays on top; feedback has its own
    strip (F4 swaps it with the table list) and F3 opens everything at full size."""

    def __init__(self, game, puzzle: practice.Puzzle, back: Callable):
        self.puzzle = puzzle
        solved = set(game.state.story.get("solved", []))
        stakes = None if puzzle.kind == "board" else game.fatigue
        times = game.state.story.get("times", {}).get(puzzle.id, 0)
        self.attempt = practice.Attempt(puzzle, stakes, solved, start=times)
        conn = puzzle.connect(puzzle.dataset(self.attempt.variant))
        draft = puzzle.template.replace(practice.BLANK, "") if puzzle.template else puzzle.draft
        super().__init__(game, puzzle.title_key, puzzle.prompt_key, conn, "", self.run, back,
                         speaker=puzzle.speaker)
        self.editor.set_text("" if puzzle.template else draft)
        self.prompt = t(puzzle.prompt_key, **puzzle.text_args)
        self.line = self.prompt
        self.feedback = ""                       # what the last try or answer said
        self.show_tables = True                  # the strip under the desk: tables or feedback
        self.expanded = False                    # F3: prompt, template and feedback, full size
        # A question over the desk: "predict" (a number, before writing) or "why" (1-3, after).
        self.asking = "predict" if puzzle.predict else None
        self.typed = ""                          # the digits of the prediction
        self.predicted: int | None = None
        self.option = 1                          # the why's highlighted answer
        self.verdict: practice.Verdict | None = None

    # ------------------------------------------------------------ the two questions

    def _handle_question(self, event) -> None:
        """Digits and ENTER answer; an empty prediction is skipped. Nothing here can cost
        anything: a wrong guess is what makes the result worth looking at."""
        if event.type == pygame.TEXTINPUT and event.text.isdigit() and event.text.isascii():
            if self.asking == "predict":
                self.typed = (self.typed + event.text)[:4]
            elif event.text in "123":
                self._explain(int(event.text))
            return
        if event.type != pygame.KEYDOWN:
            return
        enter = event.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
        if event.key == pygame.K_ESCAPE:
            self.back("")
        elif self.asking == "predict":
            if event.key == pygame.K_BACKSPACE:
                self.typed = self.typed[:-1]
            elif enter:
                self.predicted = int(self.typed) if self.typed else None
                self.asking = None
        elif event.key in (pygame.K_UP, pygame.K_DOWN):
            self.option = (self.option - 1 + (1 if event.key == pygame.K_DOWN else -1)) % 3 + 1
        elif enter:
            self._explain(self.option)

    def _explain(self, choice: int) -> None:
        p, story = self.puzzle, self.game.state.story
        from story import learning
        before = learning.level(story, p.concept)
        right = practice.explain(self.game.state, p, self.verdict, choice)
        lines = [t("practice.why_right" if right else "practice.why_wrong",
                   answer=t(f"practice.{p.id}.why.{p.why}"))]
        if learning.level(story, p.concept) == "applied" and before != "applied":
            lines.append(t("learning.medal", concept=p.concept))
        elif before != "applied" and p.proof:
            lines.append(t("learning.medal_later", concept=p.concept))
        self.asking = None
        self.game.audio.play("confirm" if right else "scry")
        self.game.autosave()
        self._feedback(" ".join(lines))

    # ------------------------------------------------------------ the two actions

    def try_sql(self, sql: str) -> None:
        """Probar: the result on a fresh copy, judged by nobody."""
        self.error = False
        self.result_top = self.result_col = 0
        try:
            self.columns, self.rows = self.attempt.try_(sql)
            self.feedback = t("practice.tried", rows=len(self.rows))
            notes = diagnose.notes(sql, self.attempt.puzzle.connect(), self.rows)
            for key, params in notes:
                self.feedback += " " + t("grimoire.note." + key.split(".", 1)[1], **params)
            self.game.audio.play("scry")
        except Miscast as miscast:
            self.columns, self.rows, self.error = [], [], True
            self.feedback = str(miscast)
            self.miscast_at = miscast.at
            self.game.audio.play("miscast")
        self.show_tables = False

    def run(self, sql):
        guess = self.puzzle.prediction(self.puzzle.dataset(self.attempt.variant))
        verdict = self.attempt.answer(sql)
        self.game.keep_fatigue()
        p, day = self.puzzle, day_number()
        if verdict.correct:
            paid = practice.solve(self.game.state, p, verdict, day) if p.kind != "board" else {}
            # The closing line tells what the first copy of the data held; on another copy the
            # rows are others, so it only says that the idea held.
            lines = [t("practice.board.done") if p.kind == "board" else t("practice.done_again")
                     if self.attempt.variant else t(f"practice.{p.id}.done")]
            if self.predicted is not None:
                lines.append(t("practice.predicted_right" if self.predicted == guess else
                               "practice.predicted_wrong", guess=self.predicted, real=guess))
            self.verdict = verdict
            self.asking = "why" if p.why else None
            if paid.get("recalled"):
                lines.append(t("learning.recalled", concept=p.concept))
            if verdict.score is not None:
                lines.append(t("practice.golf_score", rows=verdict.score[0], mp=verdict.score[1],
                               par_rows=verdict.par[0], par_mp=verdict.par[1]))
                lines.append(t("practice.golf_par", sql=p.reference))
                self.game.codex.demonstrate(p.concept, p.reference, p.speaker)
            if verdict.assisted:
                lines.append(t("practice.assisted"))
            if paid.get("learning"):
                concept, level = paid["learning"]
                lines.append(t("learning.rose", concept=concept, level=t(f"codex.level.{level}")))
            if paid.get("items") or paid.get("coins"):
                found = [f"{n} x{q}" for n, q in paid.get("items", {}).items()]
                if paid.get("coins"):
                    found.append(t("hearth.coins", coins=paid["coins"]))
                lines.append(t("practice.reward", reward=", ".join(found)))
            self.game.autosave()
            self._feedback(" ".join(lines))
            return verdict.columns, verdict.rows, self.prompt, True
        if verdict.over_par:                     # golf: the right spells, too heavy a bag
            practice.keep_score(self.game.state, p, verdict)
            self.game.autosave()
            self._feedback(t("practice.golf_heavy", rows=verdict.score[0], mp=verdict.score[1],
                             par_rows=verdict.par[0], par_mp=verdict.par[1]))
            self.error = True
            return verdict.columns, verdict.rows, self.prompt, False
        if p.kind != "board":
            practice.record(self.game.state, p, verdict, day)
        lines = [t("practice.wrong") if verdict.fatigue else t("practice.wrong_free")]
        if verdict.difference is not None:
            lines.append(t(verdict.difference.key, **verdict.difference.params))
        if verdict.hint:
            lines.append(t(verdict.hint))
        if verdict.reveal:
            lines.append(t("practice.reveal", sql=verdict.reveal))
        if verdict.variant:                      # Reintentar: the same idea on other data
            self.conn = p.connect(p.dataset(self.attempt.variant))
            lines.append(t("practice.variant"))
            self.clear_editor = True             # the answer leaves the page: write it again
        self.error = True
        self._feedback(" ".join(lines))
        return verdict.columns, verdict.rows, self.prompt, False

    def _feedback(self, text: str) -> None:
        self.feedback, self.show_tables = text, False

    # ------------------------------------------------------------ keys

    def handle(self, event):
        if event.type == pygame.KEYDOWN and self.expanded:
            self.expanded = False                # any key closes the full view
            return
        if self.asking:
            self._handle_question(event)
            return
        if settings_screen.pressed(event, "advice", self.game.settings) and not self.finished:
            sql = self.editor.text.strip()
            if sql:
                self.miscast_at = None
                self.try_sql(sql)
                self.editor.restore(sql, self.miscast_at)
            return
        super().handle(event)
        if getattr(self, "clear_editor", False):
            self.editor.clear()
            self.clear_editor = False
        if self.line != self.prompt:             # the prompt stays put; the rest is feedback
            if self.line.startswith(self.prompt):            # the Grimoire's notes
                self._feedback(self.feedback + self.line[len(self.prompt):])
            else:                                            # a miscast
                self._feedback(self.line)
            self.line = self.prompt

    def toggle_guide(self) -> None:              # F3 (the help key): everything, full size
        self.expanded = not self.expanded

    def toggle_tables(self) -> None:             # F4: the strip shows tables or feedback
        self.show_tables = not self.show_tables

    # ------------------------------------------------------------ drawing

    def draw(self, canvas):
        super().draw(canvas)
        f = render.font()
        if self.puzzle.template:                     # the carved query, above the blank
            for i, line in enumerate(wrap(self.puzzle.template, 36)[:3]):
                f.draw(canvas, line, (self.EDITOR.x, self.EDITOR.y + 46 + i * 8), render.LEATHER)
        if not self.show_tables and self.feedback:   # the strip: feedback instead of tables
            strip = pygame.Rect(4, 136, 312, 32)
            render.cover(canvas, strip, (*render.NIGHT[:3], 255))
            lines = wrap(self.feedback, 76)
            for i, line in enumerate(lines[:4]):
                f.draw(canvas, line, (6, strip.y + i * 8),
                       render.PEACH if self.error else render.BUTTER, shadow=render.INK)
            if len(lines) > 4:
                more = t("practice.more_f3")
                f.draw(canvas, more, (strip.right - f.width(more), strip.bottom - 8),
                       render.GOLD, shadow=render.INK)
        keys = t("hearth.desk_keys_done") if self.finished else t("practice.desk_keys")
        render.cover(canvas, pygame.Rect(0, 169, 320, 11), (*render.NIGHT[:3], 255))
        f.draw(canvas, keys, (6, 170), render.BUTTER, shadow=render.INK)
        if self.asking:
            self._draw_question(canvas)
        if self.expanded:
            self._draw_expanded(canvas)

    def _draw_question(self, canvas):
        """The question over the desk; the request stays readable above it."""
        f, p = render.font(), self.puzzle
        box = pygame.Rect(4, 47, 312, 121)
        render.page(canvas, box)
        why = self.asking == "why"
        f.draw(canvas, t("practice.why_title" if why else "practice.predict_title"),
               (box.x + 6, box.y + 4), render.VIOLET)
        y = box.y + 15
        if why:                                  # what the answer did stays in sight
            for line in wrap(self.feedback, 73)[:3]:
                f.draw(canvas, line, (box.x + 6, y), render.LEATHER)
                y += 8
            y += 2
        for line in wrap(t(f"practice.{p.id}.why.ask" if why else f"practice.{p.id}.predict"), 73):
            f.draw(canvas, line, (box.x + 6, y), render.INK)
            y += 9
        y += 3
        if why:
            for n in (1, 2, 3):
                colour = render.INK if n == self.option else render.SLATE
                for i, line in enumerate(wrap(t(f"practice.{p.id}.why.{n}"), 69)):
                    mark = (">" if n == self.option else " ") + f"{n} " if i == 0 else "   "
                    f.draw(canvas, mark + line, (box.x + 6, y), colour)
                    y += 9
        else:
            f.draw(canvas, "> " + self.typed + "_", (box.x + 6, y), render.WINE)
            self._draw_tables(canvas, box.x + 6, y + 10)
        f.draw(canvas, t("practice.why_keys" if why else "practice.predict_keys"),
               (box.x + 6, box.bottom - 10), render.SLATE)

    def _draw_tables(self, canvas, x: int, y: int) -> None:
        """The puzzle's small tables, whole and side by side: a guess is made by reading."""
        f = render.font()
        for name, cols in self.tables:
            rows = [cols] + [["NULL" if v is None else repr(v) if v == "" else str(v) for v in r]
                             for r in self.conn.execute(f'SELECT * FROM "{name}"')]
            widths = [max(f.width(str(r[i])) for r in rows) + 5 for i in range(len(cols))]
            f.draw(canvas, name, (x, y), render.VIOLET)
            for j, row in enumerate(rows):
                at = x
                for value, w in zip(row, widths):
                    f.draw(canvas, str(value), (at, y + 8 + j * 7),
                           render.LEATHER if j == 0 else render.INK)
                    at += w
            x += max(sum(widths), f.width(name) + 5) + 8

    def _draw_expanded(self, canvas):
        f = render.font()
        box = pygame.Rect(6, 6, 308, 168)
        render.cover(canvas, canvas.get_rect(), (*render.NIGHT[:3], 255))
        render.page(canvas, box)
        lines = wrap(f"{t(self.title_key)}: {self.prompt}", 74)
        if self.puzzle.template:
            lines += [""] + wrap(self.puzzle.template, 74)
        if self.feedback:
            lines += [""] + wrap(self.feedback, 74)
        for i, line in enumerate(lines[:19]):
            f.draw(canvas, line, (box.x + 4, box.y + 4 + i * 8), render.INK)
        f.draw(canvas, t("practice.expanded_keys"), (box.x + 4, box.bottom - 9), render.SLATE)
