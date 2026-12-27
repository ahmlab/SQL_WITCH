"""The world map on screen (prompt 08 §5): regions as nodes, the walk, signposts, fast travel.

How it works: MapScene draws Codd as a parchment map: roads between regions (data/regions.json),
each region a node in its palette (cleared, open, or not yet reachable; unbuilt regions are
drawn faint), the party on the current node. In "walk" mode (leaving the Hearth) the next
region of the story is chosen and ENTER sets out: the party walks the road with the walk
animation, the road's signposts appear on the way, and a minor encounter may jump out
(magic/worldmap.encounter_on_road, seeded per visit). On arrival: the guardian's arrival scene,
or, for a region already cleared, that region's Hearth. In "travel" mode (the Hearth's map
table) only cleared regions can be picked, and travel is instant: fast travel. Time of day
moves on with each walk, and the map's light follows it and the party's Fatigue.

Must not: no rules here (magic/worldmap.py has them); no literal player-visible text.

In "travel" mode R fights the guardian of a cleared region again (the tactical rematch):
nothing is paid or lost, and the story stays where it was.

STATUS: map, rematch, walk with signposts and encounters, arrival, fast travel, time of day, Fatigue tint.
"""

from __future__ import annotations

import pygame

from engine import gfx, render
from engine.grimoire import wrap
from i18n import t
from magic import worldmap

TIMES = ("dawn", "day", "dusk", "night")
TINTS = {"dawn": (*render.PEACH, 40), "day": (0, 0, 0, 0), "dusk": (*render.DUSK, 60),
         "night": (*render.NIGHT, 110)}
WALK_MS = 2600


def colour(name: str):
    return getattr(render, name, render.INK)


class MapScene:
    PLACE = "map"

    def __init__(self, game, after: str | None = None, mode: str = "walk", back=None,
                 message: str = ""):
        self.game, self.mode, self.back, self.time = game, mode, back, 0
        state = game.state
        self.here = state.region if state.region in worldmap.REGIONS else worldmap.DATA["start"]
        if mode == "walk":
            target = worldmap.region_of(after) if after else None
            if target is None or not worldmap.can_walk(state, target):
                target = worldmap.next_region(state)
            self.options = [r for r in worldmap.ORDER if worldmap.can_walk(state, r)
                            and r not in worldmap.cleared(state)]
        else:
            target = self.here
            self.options = [r for r in worldmap.ORDER if worldmap.can_fast_travel(state, r)]
        self.choice = self.options.index(target) if target in self.options else 0
        self.walking: dict | None = None
        self.message = message

    @property
    def target(self) -> str | None:
        return self.options[self.choice] if self.options else None

    # ------------------------------------------------------------ time and travel

    def time_of_day(self) -> str:
        return TIMES[self.game.state.story.get("hour", 1) % len(TIMES)]

    def set_out(self) -> None:
        to = self.target
        if to is None:
            return
        state = self.game.state
        if self.mode == "travel":                        # fast travel: no road, no Fatigue
            worldmap.arrive(state, to)
            self.game.autosave()
            from engine.hearth import HearthScene
            self.game.switch(HearthScene(self.game, None))
            return
        origin = worldmap.road_from(to, state)
        visits = state.story.setdefault("walks", {})
        visit = visits.get(f"{origin}>{to}", 0)
        visits[f"{origin}>{to}"] = visit + 1
        self.walking = {"from": origin, "to": to, "ms": 0, "visit": visit,
                        "encounter": worldmap.encounter_on_road(self.game.seed, origin, visit),
                        "met": False}
        self.game.fatigue.rise("region")
        self.game.keep_fatigue()
        self.game.audio.play("confirm")

    def rematch_guardian(self) -> str | None:
        """The guardian of the chosen region, when the map table may call it back."""
        guardian = worldmap.REGIONS[self.target]["guardian"] if self.target else None
        return guardian if self.mode == "travel" and guardian in self.game.state.beaten else None

    def rematch(self) -> None:
        """The tactical fight again: its full rules, no reward, and back to this table."""
        guardian = self.rematch_guardian()
        if guardian is None:
            return
        from engine.scenes import BattleScene
        game, back, choice = self.game, self.back, self.choice

        def again() -> None:
            scene = MapScene(game, mode="travel", back=back)
            scene.choice = choice
            game.switch(scene)
        game.audio.play("confirm")
        game.switch(BattleScene(game, guardian, back=again))

    def _meet(self) -> None:
        from engine.encounter import EncounterScene
        walking = self.walking
        walking["met"] = True
        scene = self

        def back(line: str) -> None:
            scene.message = line
            scene.game.switch(scene)
        self.game.switch(EncounterScene(self.game, walking["encounter"], back, walking["visit"]))

    def _arrive(self) -> None:
        to = self.walking["to"]
        state = self.game.state
        first = to not in state.story.get("visited", [])
        worldmap.arrive(state, to)
        state.story["hour"] = state.story.get("hour", 1) + 1
        self.game.autosave()
        guardian = worldmap.REGIONS[to]["guardian"]
        from engine.scenes import DialogueScene
        if guardian and guardian not in state.beaten:
            self.game.switch(DialogueScene(self.game, f"{guardian}_intro", guardian))
            return
        from engine.hearth import HearthScene
        # A place with no guardian may have its own scene, the first time (the Crossroads): a
        # node named after the region in its act's script.
        script = f"act{worldmap.REGIONS[to].get('act', 1)}"
        if first and worldmap.has_scene(to, script):
            self.game.switch(DialogueScene(self.game, to, "", script=script,
                                           then=lambda: self.game.switch(
                                               HearthScene(self.game, None))))
            return
        self.game.switch(HearthScene(self.game, None))

    # ------------------------------------------------------------ the scene

    def enter(self): pass
    def exit(self): pass

    def update(self, dt):
        self.time += dt
        if self.walking is None:
            return
        self.walking["ms"] += dt
        if self.walking["encounter"] and not self.walking["met"] and \
                self.walking["ms"] >= WALK_MS * 0.55:
            self._meet()
        elif self.walking["ms"] >= WALK_MS:
            self._arrive()

    def handle(self, event):
        if event.type != pygame.KEYDOWN or self.walking is not None:
            return
        if event.key in (pygame.K_LEFT, pygame.K_UP) and self.options:
            self.choice = (self.choice - 1) % len(self.options)
        elif event.key in (pygame.K_RIGHT, pygame.K_DOWN) and self.options:
            self.choice = (self.choice + 1) % len(self.options)
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if self.options:
                self.set_out()
            elif self.mode == "walk":                    # the end of this build's map
                from engine.scenes import TitleScene
                self.game.switch(TitleScene(self.game))
            elif self.back is not None:
                self.back()
        elif event.key == pygame.K_r:
            self.rematch()
        elif event.key == pygame.K_ESCAPE and self.back is not None:
            self.back()

    # ------------------------------------------------------------ drawing

    def _draw_terrain(self, canvas) -> None:
        """Ink doodles on the parchment: the Glade's pines, Asteria's wheat, the Keep's walls,
        the sea in the east. Fixed positions: drawn the same every frame."""
        for x, y in ((14, 118), (22, 150), (40, 146), (48, 124), (12, 138)):     # pines
            gfx.polygon(canvas, render.FOREST, [(x - 4, y + 4), (x + 4, y + 4), (x, y - 6)])
        for i in range(7):                                                     # wheat
            x = 54 + i * 4
            gfx.line(canvas, render.GOLD, (x, 128), (x + 1, 121))
        gfx.rect(canvas, render.SLATE, (92, 70, 24, 8))                        # the keep
        for i in range(4):
            gfx.rect(canvas, render.SLATE, (92 + i * 7, 66, 3, 4))
        for i in range(6):                                                     # the Null Sea
            y = 120 + i * 3
            gfx.line(canvas, render.SKY, (282, y), (288, y - 1))
            gfx.line(canvas, render.SKY, (288, y - 1), (294, y))

    def _xy(self, rid: str) -> tuple[int, int]:
        return tuple(worldmap.REGIONS[rid]["at"])

    def party_xy(self) -> tuple[float, float]:
        if self.walking is None:
            return self._xy(self.here)
        (x0, y0), (x1, y1) = self._xy(self.walking["from"]), self._xy(self.walking["to"])
        k = min(1.0, self.walking["ms"] / WALK_MS)
        return x0 + (x1 - x0) * k, y0 + (y1 - y0) * k

    def draw(self, canvas):
        f = render.font()
        state = self.game.state
        canvas.fill(render.SAND)
        gfx.rect(canvas, render.CREAM, (4, 4, 312, 172))
        gfx.rect(canvas, render.LEATHER, (4, 4, 312, 172), 1)
        self._draw_terrain(canvas)
        done, open_ = worldmap.cleared(state), worldmap.unlocked(state)
        for r in worldmap.DATA["regions"]:                 # the roads
            for req in r["requires"]:
                a, b = self._xy(req), self._xy(r["id"])
                road = render.LEATHER if r["id"] in open_ else render.PARCHMENT
                steps = 14
                for i in range(0, steps, 2):              # a dashed road
                    p = (a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
                    q = (a[0] + (b[0] - a[0]) * (i + 1) / steps, a[1] + (b[1] - a[1]) * (i + 1) / steps)
                    gfx.line(canvas, road, p, q)
        for r in worldmap.DATA["regions"]:                 # the regions
            x, y = r["at"]
            main, accent = (colour(c) for c in r["palette"])
            if not r["built"]:
                main = accent = render.PARCHMENT
            gfx.circle(canvas, render.INK, (x, y), 6)
            gfx.circle(canvas, main, (x, y), 5)
            if r["id"] in done:
                gfx.circle(canvas, render.GOLD, (x, y), 2)
            elif r["id"] in open_ and r["built"]:
                gfx.circle(canvas, accent, (x, y), 2)
            if r["id"] == self.target:
                beat = 1 + (self.time // 300) % 2
                gfx.circle(canvas, render.VIOLET, (x, y), 8 + beat, 1)
        px, py = self.party_xy()
        self._draw_party(canvas, px, py)
        tint = TINTS[self.time_of_day()]
        fatigue = self.game.fatigue.value
        if tint[3] or fatigue > 0.4:                      # time of day, and tired eyes
            alpha = min(200, tint[3] + int(max(0.0, fatigue - 0.4) * 120))
            # (a cover sits over all pixel art: it stops above the panel, which stays clear)
            render.cover(canvas, pygame.Rect(4, 4, 312, 134), (*tint[:3], alpha) if tint[3]
                         else (*render.SLATE, alpha))
        self._draw_panel(canvas)

    def _draw_party(self, canvas, x, y):
        """The protagonist with the walk animation (half size on the map), Marta behind."""
        from engine.hearth import companion_character
        people = [(self.game.character(), (x, y))]
        if self.game.state.beaten:
            people.append((companion_character("marta"), (x - 8, y + 1)))
        heading = "walk_right"
        if self.walking is not None:
            (x0, y0), (x1, y1) = self._xy(self.walking["from"]), self._xy(self.walking["to"])
            if abs(y1 - y0) > abs(x1 - x0):
                heading = "walk_down" if y1 > y0 else "walk_up"
            else:
                heading = "walk_right" if x1 >= x0 else "walk_left"
        for who, (px, py) in reversed(people):
            who.animator.play(heading if self.walking is not None else "idle")
            who.animator.update(16)
            frame = who.frame()
            small = pygame.transform.smoothscale_by(frame, 0.5)
            w, h = small.get_width() / who.hd, small.get_height() / who.hd
            if getattr(canvas, "scale", 1) >= render.WORLD_SCALE:
                gfx.blit_hd(canvas, small, (px - w / 2, py - h))
            else:
                gfx.circle(canvas, render.VIOLET, (px, py - 6), 3)

    def _draw_panel(self, canvas):
        f = render.font()
        box = pygame.Rect(8, 140, 304, 32)
        render.panel(canvas, box)
        title = t("map.title_travel") if self.mode == "travel" else t("map.title")
        f.draw(canvas, title, (box.x + 4, box.y + 3), render.VIOLET)
        when = t(f"map.time.{self.time_of_day()}")
        f.draw(canvas, when, (box.right - 4 - f.width(when), box.y + 3), render.SLATE)
        if self.walking is not None:
            signs = worldmap.REGIONS[self.walking["to"]].get("signs") or []
            k = self.walking["ms"] / WALK_MS
            line = t(signs[min(len(signs) - 1, int(k * len(signs)))]) if signs else \
                t("map.walking", region=t(f"map.region.{self.walking['to']}"))
        elif self.message:
            line = self.message
        elif self.target is None:
            line = t("map.end_of_build") if self.mode == "walk" else t("map.nowhere")
        else:
            line = t("map.go", region=t(f"map.region.{self.target}"))
            if self.rematch_guardian():
                line += "\n" + t("map.rematch")
        for i, part in enumerate(wrap(line, 74)[:2]):
            f.draw(canvas, part, (box.x + 4, box.y + 12 + i * 9), render.INK)
        for r in worldmap.DATA["regions"]:
            if r["id"] in (self.here, self.target) and self.walking is None:
                x, y = r["at"]
                name = t(f"map.region.{r['id']}")
                f.draw(canvas, name, (min(312 - f.width(name), max(6, x - f.width(name) // 2)),
                                      y + 7), render.INK)
