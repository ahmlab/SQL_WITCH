"""The Grimoire's advice (magic/advisor.py, data/advice.json, docs/ADVICE.md).

The advice must be literal and true: the query it offers passes the guard, casts exactly the
spells it promises with no overflow and no empty purse, and fixes the mechanic it names.
"""

import json

import pytest

from i18n import CATALOG
from magic import advisor, guard
from magic.advisor import advise, facts, fill, rules
from magic.battle import Battle
from magic.db import DATA_DIR
from magic.guard import Miscast
from sim.bots import competent, first_attempt_satchel

NOTHING = "SELECT name FROM spells WHERE name = 'nothing'"


def battle(guardian: str, seed: int = 0, tactical: bool = False) -> Battle:
    return Battle(seed=seed, guardian=guardian, inventory=first_attempt_satchel(guardian),
                  tactical=tactical)


def to_ada(b: Battle) -> Battle:
    while b.whose_turn == "foe":
        b.foe_act()
    return b


def follow(b: Battle, steps: int = 400, check=None) -> Battle:
    """Play the fight by the advice alone (the competent bot only where advice has no query)."""
    bot = competent()
    bot.known["seen"] = True
    for _ in range(steps):
        if b.whose_turn == "over":
            break
        if b.whose_turn != "ada":
            b.foe_act()
            continue
        a = advise(b)
        sql = a.sql if a and a.sql else bot(b)
        promised = facts(b) if a and a.rule in ("attack", "finish") else None
        try:
            report = b.ada_cast(sql)
        except Miscast:
            b.ada_cast(NOTHING)
            continue
        if check and promised:
            check(promised, report)
    return b


# ------------------------------------------------------------------ the rules themselves

def test_every_rule_names_existing_text_and_a_query_the_guard_accepts_shape():
    seen = set()
    for rule in rules():
        assert rule["id"] not in seen, rule["id"]
        seen.add(rule["id"])
        assert "sql" in rule or "key" in rule, rule["id"]
        for k in (rule["say"], rule.get("why")):
            if k and "{" not in k:
                assert CATALOG.raw(k), f"{rule['id']}: {k} is not in the catalog"
    assert rules()[-1]["when"] == "true", "the last rule always holds"


def test_the_attack_reasons_exist_in_every_locale():
    keys = ["advice.attack", "advice.attack_weak", "advice.attack_weak_many",
            "advice.attack_mixed", "advice.finish", "advice.heal_danger",
            "advice.heal_item_danger"]
    keys += [f"advice.why.filter_{k}" for k in ("one", "in", "all", "not_in", "join")]
    keys += [f"advice.why.order_{k}" for k in ("power", "cost", "join")]
    for locale in ("en", "es", "zh-Hans", "zh-Hant"):
        data = json.loads((DATA_DIR / "i18n" / f"{locale}.json").read_text(encoding="utf-8"))
        for key in keys:
            node = data.get(key)                         # translations are flat
            if node is None:                             # English is nested
                node = data
                for part in key.split("."):
                    node = node.get(part) if isinstance(node, dict) else None
            assert isinstance(node, str) and node, f"{locale}: {key}"


def test_fill_quotes_text_for_sql_and_raw_inserts_as_is():
    f = {"item": "Ada's Tea", "n": 3, "table": "almanac"}
    assert fill("WHERE name = {item} LIMIT {n}", f) == "WHERE name = 'Ada''s Tea' LIMIT 3"
    assert fill("FROM {table!raw}", f) == "FROM almanac"
    with pytest.raises(KeyError):
        fill("{missing}", f)


def test_no_advice_outside_her_turn():
    b = battle("slime")
    if b.whose_turn == "ada":
        b.ada_cast("SELECT name FROM spells WHERE name = 'Ember'")
    assert b.whose_turn != "ada" and advise(b) is None


# ------------------------------------------------------------------ situations

def test_the_first_advice_is_a_free_look_at_the_enemy():
    b = to_ada(battle("slime"))
    a = advise(b)
    assert a.rule == "look_enemies" and "FROM enemies" in a.sql
    report = b.ada_cast(a.sql)
    assert report.scry and b.whose_turn == "ada"        # a look does not end the turn
    assert advise(b).rule in ("attack", "finish")


def test_low_hp_advises_the_strongest_heal_she_can_pay_for():
    b = to_ada(battle("knight", tactical=True))          # heals: the full advice
    b.ada_cast(advise(b).sql)                            # the look
    b.state.ada.hp = 10
    a = advise(b)
    assert a.rule == "heal_spell"
    rows = b.conn.execute(a.sql).fetchall()
    assert len(rows) == 1
    kind, cost = b.conn.execute("SELECT kind, mp_cost FROM spells WHERE name = ?",
                                rows[0]).fetchone()
    assert kind == "heal" and cost <= b.state.ada.mp


def test_a_hit_that_could_knock_her_down_advises_a_heal():
    b = to_ada(battle("knight", tactical=True))          # heals: the full advice
    b.ada_cast(advise(b).sql)
    b.foe_hits = [40]
    b.state.ada.hp = 45                                  # 60% but one hit (up to 47) away
    assert facts(b)["danger"] == 47
    assert advise(b).rule == "heal_danger"


def test_a_heal_that_would_not_survive_the_next_hit_is_not_advised():
    b = to_ada(battle("knight", tactical=True))
    b.ada_cast(advise(b).sql)
    b.foe_hits = [200]
    b.state.ada.hp = 45
    assert not facts(b)["heal_saves"] and advise(b).rule != "heal_danger"


def test_a_volley_that_surely_finishes_the_foe_beats_any_heal():
    b = to_ada(battle("knight"))
    b.ada_cast(advise(b).sql)
    b.state.ada.hp = 5
    b.state.foe.hp = 20
    a = advise(b)
    assert a.rule == "finish" and facts(b)["sure"] >= 20
    b.ada_cast(a.sql)
    assert b.winner == "ada"


def test_an_aegis_advises_the_cleansing_item_and_a_broken_world_the_rewind():
    b = to_ada(battle("knight"))
    b.state.foe.aegis = 2
    a = advise(b)
    assert a.rule == "cleanse" and "FROM items" in a.sql
    b.state.integrity = "damaged"
    a = advise(b)
    assert a.rule == "rewind" and a.sql is None and a.key == "rewind"


def test_every_offered_query_passes_the_guard():
    for g in ("slime", "knight", "scribe", "hoarder", "gravedigger", "chronomancer",
              "architect"):
        b = to_ada(battle(g, seed=1))
        for _ in range(12):
            if b.whose_turn == "over":
                break
            if b.whose_turn != "ada":
                b.foe_act()
                continue
            a = advise(b)
            assert a is not None
            if a.sql:
                guard.inspect(a.sql)
                b.ada_cast(a.sql)
            else:
                b.ada_cast(NOTHING)


# ------------------------------------------------------------------ the promise holds

@pytest.mark.parametrize("guardian", ["slime", "knight", "hoarder"])
def test_the_attack_casts_exactly_the_promised_spells_with_no_overflow_or_empty_purse(guardian):
    checked = []

    def check(promised, report):
        assert not [f for f in report.fizzles if f.reason in ("overflow", "no_mana")], \
            report.sql
        cast = sorted(c.spell for c in report.casts)
        assert cast == sorted(promised["spells"].split(", ")), report.sql
        assert report.mp_spent == promised["cost"]
        checked.append(report.sql)

    for seed in range(6):                                # fights are short: variety.json
        follow(battle(guardian, seed), check=check)
    assert len(checked) >= 6


def test_mechanic_advice_fixes_the_mechanic():
    b = to_ada(battle("hoarder"))
    b.ada_cast(advise(b).sql)
    junk = lambda: b.conn.execute("SELECT COUNT(*) FROM clutter WHERE keepsake = 0").fetchone()[0]
    before = junk()
    a = advise(b)
    assert a.rule in ("clutter", "clutter_some")
    b.ada_cast(a.sql)
    assert junk() < before

    b = to_ada(battle("scribe"))
    for _ in range(4):
        a = advise(b)
        if a.rule.startswith("decrees"):
            break
        b.ada_cast(a.sql)
        to_ada(b)
    before = b.state.summons.get("wrong", 0)
    b.ada_cast(a.sql)
    b.perceive_summons()
    assert b.state.summons.get("wrong", 0) < before

    b = to_ada(battle("gravedigger"))
    for _ in range(6):
        a = advise(b)
        if a.rule == "summon":
            break
        b.ada_cast(a.sql)
        to_ada(b)
    assert a.rule == "summon"
    before = len(b.state.allies)
    b.ada_cast(a.sql)
    assert len(b.state.allies) > before


@pytest.mark.parametrize("guardian, band", [("slime", 0.7), ("knight", 0.55),
                                            ("sorting_sage", 0.7), ("twin_archivists", 0.7), ("count_aggregor", 0.7), ("nested_lich", 0.7),
                                            ("scribe", 0.7),
                                            ("hoarder", 0.7)])
def test_following_the_advice_wins_most_fights(guardian, band):
    seeds = range(24)
    wins = sum(follow(battle(guardian, s)).winner == "ada" for s in seeds)
    assert wins / len(seeds) >= band


# ------------------------------------------------------------------ on screen

def _scene(guardian="slime"):
    import pygame
    from engine import render
    from engine.audio import Silent
    from engine.scenes import BattleScene, Game
    pygame.init()
    game = Game(render.Canvas(), seed=2, audio=Silent())
    scene = BattleScene(game, guardian)
    game.switch(scene)
    while scene.phase != "input":
        game.update(50)
    return pygame, game, scene


def test_f5_opens_the_advice_and_f5_again_writes_the_query_into_the_editor():
    pygame, game, scene = _scene()
    press = lambda key: game.handle(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0,
                                                       unicode=""))
    press(pygame.K_F5)
    assert scene.advice_open and scene.advice.sql
    game.draw()
    press(pygame.K_F5)
    assert not scene.advice_open
    assert " ".join(scene.editor.text.split()) == " ".join(scene.advice.sql.split())
    press(pygame.K_F5)
    assert scene.advice_open
    press(pygame.K_ESCAPE)
    assert not scene.advice_open


def test_outside_her_turn_the_grimoire_says_not_now():
    pygame, game, scene = _scene()
    scene.phase = "resolve"
    scene.open_advice()
    assert not scene.advice_open


def test_the_hint_ladders_last_rung_writes_the_advice_on_an_empty_page():
    from story.hints import ADVICE_STEP, HintDirector
    pygame, game, scene = _scene()
    director = HintDirector("slime")
    hint = director._advise("stuck", advise(scene.battle))
    assert hint.node.startswith(ADVICE_STEP) and hint.markup
    scene.editor.set_text("")
    scene.speak_hint(hint)
    assert scene.editor.text.strip() and scene.advice is hint.advice
    # Over a half-written query it does not overwrite: it points at F5 instead.
    scene.editor.set_text("SELECT na")
    scene.speak_hint(hint)
    assert scene.editor.text == "SELECT na"


def test_every_hint_topic_with_a_mechanic_ends_on_the_advice_rung():
    data = json.loads((DATA_DIR / "hints.json").read_text(encoding="utf-8"))
    ends = [t["id"] for t in data["topics"] if t["steps"] and t["steps"][-1] == "@advice"]
    for topic in ("stuck", "enemies", "decrees", "clutter", "summon", "heal", "ether"):
        assert topic in ends


def test_the_query_on_the_page_wraps_at_spaces_only():
    from engine.scenes import sql_lines
    sql = ("SELECT s.name FROM spells s JOIN type_chart c ON c.attack = s.element AND "
           "c.defend = 'Nature' ORDER BY s.power * c.multiplier DESC LIMIT 4")
    lines = sql_lines(sql, 30)
    assert " ".join(lines) == sql
    assert all(len(line) <= 30 for line in lines)
    assert any(line.startswith("c.multiplier") or "c.multiplier" in line for line in lines)


def test_the_lesson_duels_advice_speaks_only_the_words_she_has_seen():
    # Audit: F5 in the first fight offered aliases, two tables, JOIN and ORDER BY.
    for guardian, allowed in (("slime", {"LIMIT"}), ("knight", {"LIMIT", "WHERE"})):
        b = to_ada(battle(guardian, 7))
        for _ in range(8):
            if b.whose_turn == "over":
                break
            a = advise(b)
            if a is not None and a.sql:
                assert set(guard.inspect(a.sql)) <= allowed, a.sql
                b.ada_cast(a.sql)
            else:
                b.ada_cast(NOTHING)
            to_ada(b)
    full = to_ada(battle("knight", 7, tactical=True))
    full.ada_cast(advise(full).sql)
    to_ada(full)
    assert "ORDER BY" in guard.inspect(advise(full).sql)       # the rematch: every word


def test_in_the_slime_duel_the_advice_fills_the_page_exactly():
    b = to_ada(battle("slime", 3))
    b.ada_cast(advise(b).sql)                                # the look
    for _ in range(3):
        to_ada(b)
        if b.whose_turn == "over":
            break
        a = advise(b)
        assert a.sql.endswith(f"LIMIT {b.page_rows()}")
        assert b.ada_cast(a.sql).lesson == 1.0


def test_a_page_cast_three_times_running_is_braced_for_and_the_advice_varies_it():
    # Audit: 56 of 71 queries against the twins were the same JOIN.
    b = to_ada(battle("sorting_sage", 1))
    b.ada_cast(advise(b).sql)                                # the look
    cast = []
    for _ in range(6):
        to_ada(b)
        if b.whose_turn == "over":
            break
        a = advise(b)
        assert not b.read_before(a.sql)                      # never a page it braced for
        cast.append(a.sql)
        b.ada_cast(a.sql)
    assert len(cast) >= 3


def test_the_same_page_three_times_running_hits_softer_and_says_so():
    from magic.battle import VARIETY
    b = to_ada(battle("sorting_sage", 1))
    sql = "SELECT name FROM spells WHERE kind = 'attack' ORDER BY power DESC LIMIT 1"
    for _ in range(VARIETY["repeat_after"]):
        b.ada_cast(sql)
        to_ada(b)
    report = b.ada_cast(sql)
    assert ("read_before", VARIETY["repeat_after"]) in report.events
    to_ada(b)
    other = b.ada_cast(sql.replace("LIMIT 1", "LIMIT 2"))
    assert not [e for e in other.events if e[0] == "read_before"]
