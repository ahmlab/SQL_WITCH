"""Minor encounters on screen (prompt 08 §4): a short fight with a reduced HUD.

How it works: EncounterScene is a BattleScene on a minor encounter's foe (data/encounters,
ai/scripted.py): the same pipeline, the same Grimoire, but no hints, no danger music, no guide
button, and one or two rounds. Its seed comes from the run's seed, the encounter and the visit
(encounter_seed), so the same visit replays and the next one differs. When it ends, a short
line on the battlefield, then back to the road: a win pays the encounter's reward, a scatter
pays nothing, a loss costs a little Fatigue and nothing else (D12).

Must not: no rules here (the Battle has them); no literal player-visible text.

STATUS: seeded encounters, reduced HUD, the mites and the weevil drawn in HD, rewards.
"""

from __future__ import annotations

import zlib
from typing import Callable

import pygame

from ai.roster import ENCOUNTERS
from engine import gfx, render
from engine.scenes import BattleScene
from i18n import CATALOG, t
from magic.battle import Battle


def encounter_seed(run_seed: int, encounter: str, visit: int) -> int:
    """Seeded per visit: the same run, encounter and visit give the same fight."""
    return zlib.crc32(f"{run_seed}:{encounter}:{visit}".encode()) & 0x7FFFFFFF


class EncounterScene(BattleScene):
    PLACE = "encounter"
    DANGER_MUSIC = False
    HINTS = False

    def __init__(self, game, encounter: str, then: Callable[[str], None], visit: int = 0):
        e = ENCOUNTERS[encounter]
        self.encounter, self.then = e, then
        seed = encounter_seed(game.seed, encounter, visit)
        battle = Battle(seed=seed, guardian=encounter, foe_opens=False,
                        ada_runes=set(game.runes), codex=game.codex, scrolls=game.scrolls,
                        ada_name=CATALOG.player["name"], fatigue=game.fatigue,
                        inventory=game.state.inventory, max_rounds=e["rounds"],
                        rules_of=e.get("rules", {}))
        super().__init__(game, encounter, battle)
        self.beats.clear()
        self.say(t(f"encounter.{encounter}.intro"), 1800)
        self.done_at: int | None = None

    def _draw_guide_button(self, canvas) -> None:
        pass                                          # reduced HUD: no guide in a skirmish

    def draw_foe_body(self, canvas, flash: bool, fainted: bool) -> None:
        x, y = self.foe_xy()
        if fainted:
            return
        colour = render.WHITE if flash else None
        if self.encounter["id"] == "ink_mites":
            for i in range(9):                       # a little swarm of ink drops
                dx = ((i * 37) % 30) - 15 + (2 if (self.time // 200 + i) % 2 else -2)
                dy = ((i * 23) % 18) - 9 + (1 if (self.time // 150 + i) % 3 == 0 else 0)
                gfx.circle(canvas, colour or render.INK, (x + dx, y + dy), 3)
                gfx.circle(canvas, colour or render.VIOLET, (x + dx - 0.75, y + dy - 0.75), 1)
        elif self.encounter["id"] == "hiding_moth":   # a pale moth that flickers in and out
            seen = self.battle.obeyed or (self.time // 260) % 3 != 0
            if not seen and colour is None:
                return                                # hidden: only an ordered page finds it
            flap = 4 if (self.time // 120) % 2 else 1
            wing = colour or render.CREAM
            gfx.ellipse(canvas, wing, (x - 12, y - flap, 11, 2 * flap + 4))
            gfx.ellipse(canvas, wing, (x + 1, y - flap, 11, 2 * flap + 4))
            gfx.ellipse(canvas, colour or render.SAND, (x - 2, y - 4, 4, 10))
            gfx.line(canvas, render.INK, (x - 1, y - 4), (x - 4, y - 9))
            gfx.line(canvas, render.INK, (x + 1, y - 4), (x + 4, y - 9))
        elif self.encounter["id"] == "shelf_imp":     # a small imp hugging a stack of books
            bob = 1 if (self.time // 250) % 2 else 0
            for i, book in enumerate((render.WINE, render.FOREST, render.AMBER)):
                gfx.rect(canvas, colour or book, (x - 9, y + 4 - i * 4 + bob, 18 - i * 2, 4))
            gfx.circle(canvas, colour or render.RED, (x, y - 6 + bob), 6)
            gfx.polygon(canvas, colour or render.RED, [(x - 5, y - 10 + bob), (x - 7, y - 16 + bob),
                                                       (x - 2, y - 11 + bob)])
            gfx.polygon(canvas, colour or render.RED, [(x + 5, y - 10 + bob), (x + 7, y - 16 + bob),
                                                       (x + 2, y - 11 + bob)])
            gfx.circle(canvas, render.BUTTER, (x - 2, y - 7 + bob), 1)
            gfx.circle(canvas, render.BUTTER, (x + 2, y - 7 + bob), 1)
        else:                                         # a fat grain weevil
            bob = 1 if (self.time // 300) % 2 else 0
            gfx.ellipse(canvas, colour or render.BARK, (x - 16, y - 8 + bob, 32, 18))
            gfx.ellipse(canvas, colour or render.LEATHER, (x - 14, y - 7 + bob, 26, 12))
            gfx.circle(canvas, colour or render.BARK, (x - 18, y + bob), 6)
            gfx.line(canvas, render.INK, (x - 22, y - 2 + bob), (x - 30, y - 6 + bob))
            gfx.circle(canvas, render.BUTTER, (x - 20, y - 2 + bob), 1)

    def finish(self) -> None:
        if self.done_at is not None:                 # once: the road takes it from here
            return
        self.done_at = self.time
        winner = self.battle.winner
        state = self.game.state
        story = state.story.setdefault("encounters", {})
        story[self.encounter["id"]] = story.get(self.encounter["id"], 0) + 1
        if winner == "ada":
            reward = self.encounter.get("reward", {})
            if reward.get("coins"):
                from magic.battle import EXPLORATION
                purse = EXPLORATION["coins"]["start"] if state.coins is None else state.coins
                state.coins = purse + reward["coins"]
            if reward.get("items"):
                satchel = self.battle.inventory()
                for name, qty in reward["items"].items():
                    satchel[name] = satchel.get(name, 0) + qty
                state.inventory = satchel
            elif state.inventory is not None:
                state.inventory = self.battle.inventory()
            line = t("encounter.win")
        elif winner == "fled":                        # its own lesson, if it has one
            key = f"encounter.{self.encounter['id']}.fled"
            line = t(key) if CATALOG.has(key) else t("encounter.fled")
        else:
            self.game.fatigue.rise("defeat")
            line = t("encounter.lost")
        self.game.keep_fatigue()
        self.game.autosave()
        self.then(line)
