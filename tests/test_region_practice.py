"""Practice for the regions that had none: the Keep (WHERE) and, region by region, Acts 2-3
(writes, checked by the world they leave: the "after" goal)."""

import pytest

from ai.roster import ENCOUNTERS
from magic import practice, worldmap
from magic.battle import Battle
from magic.guard import Miscast
from sim.bots import competent, play


def fight(eid, sql, seed, **extra):
    e = ENCOUNTERS[eid]
    b = Battle(seed=seed, guardian=eid, foe_opens=False, max_rounds=e["rounds"],
               rules_of=e["rules"], inventory={}, **extra)
    while b.whose_turn != "over":
        if b.whose_turn == "ada":
            b.ada_cast(sql)
        else:
            b.foe_act()
    return b


def region_puzzles(region):
    return {p.id: p for p in practice.load(region)}


def solves(puzzle, answers):
    for answer in answers:
        assert practice.Attempt(puzzle).answer(answer).correct, answer


# ------------------------------------------------------------------ the "after" goal

def write_puzzle():
    return practice.Puzzle(
        "t_write", "request", "UPDATE", "test",
        {"t": {"columns": ["id", "n"], "rows": [[1, 0], [2, 0], [3, 7]]}},
        {"type": "after", "check": "SELECT id, n FROM t"},
        "UPDATE t SET n = 5 WHERE n = 0")


def test_a_write_puzzle_is_judged_by_the_world_it_leaves():
    puzzle = write_puzzle()
    solves(puzzle, ["UPDATE t SET n = 5 WHERE n = 0",
                    "UPDATE t SET n = 5 WHERE id < 3",
                    "BEGIN; UPDATE t SET n = 5 WHERE id = 1; UPDATE t SET n = 5 WHERE id = 2; COMMIT;"])
    for wrong in ("UPDATE t SET n = 5", "SELECT id, 5 FROM t WHERE n = 0", "DROP TABLE t",
                  "DELETE FROM t WHERE n = 0"):
        verdict = practice.Attempt(puzzle).answer(wrong)
        assert not verdict.correct, wrong


def test_a_write_puzzle_shows_the_world_after_and_each_answer_starts_fresh():
    puzzle = write_puzzle()
    verdict = practice.Attempt(puzzle).answer("UPDATE t SET n = 9 WHERE id = 3")
    assert not verdict.correct and verdict.columns == ["id", "n"]
    assert sorted(verdict.rows) == [(1, 0), (2, 0), (3, 9)]
    again = practice.Attempt(puzzle).answer("UPDATE t SET n = 5 WHERE n = 0")
    assert again.correct and sorted(again.rows) == [(1, 5), (2, 5), (3, 7)]


def test_a_write_puzzle_keeps_the_guard():
    attempt = practice.Attempt(write_puzzle())
    for refused in ("ATTACH DATABASE 'x.db' AS x", "UPDATE t SET n = 1; UPDATE t SET n = 2",
                    "VACUUM"):
        with pytest.raises(Miscast):
            attempt.answer(refused)
    assert attempt.wrong == 0


def test_a_read_puzzle_still_refuses_writes():
    keep = region_puzzles("keep")["keep_count"]
    with pytest.raises(Miscast):
        practice.Attempt(keep).answer("DELETE FROM travellers WHERE papers = 0")


# ------------------------------------------------------------------ the Keep (WHERE)

KEEP_TWO_WAYS = {
    "keep_count": ["SELECT COUNT(*) FROM travellers WHERE papers = 1",
                   "SELECT SUM(papers) FROM travellers"],
    "keep_trade": ["SELECT name FROM travellers WHERE purpose = 'trade' AND papers = 1",
                   "SELECT name, home FROM travellers WHERE papers = 1 AND purpose = 'trade'"],
    "keep_cloze": ["WHERE", "where"],
    "keep_refuge": ["SELECT name FROM travellers WHERE papers = 1 OR purpose = 'refuge'",
                    "SELECT name FROM travellers WHERE NOT (papers = 0 AND purpose <> 'refuge')"],
    "keep_outside": ["SELECT name FROM travellers WHERE papers = 0 AND purpose <> 'refuge'",
                     "SELECT name FROM travellers WHERE papers = 0 AND purpose IN ('trade', 'family', 'study')"],
}


@pytest.mark.parametrize("pid", sorted(KEEP_TWO_WAYS))
def test_the_keep_puzzles_pass_by_result(pid):
    puzzle = region_puzzles("keep")[pid]
    solves(puzzle, KEEP_TWO_WAYS[pid])
    if puzzle.draft:                     # the draft is a start, never the answer
        assert not practice.Attempt(puzzle).answer(puzzle.draft).correct


@pytest.mark.parametrize("eid", ["gate_mimic", "refugee_ghosts"])
def test_the_keep_encounters_start_behind_a_ward(eid):
    e = ENCOUNTERS[eid]
    assert e["concept"] == "WHERE" and eid in worldmap.REGIONS["keep"]["encounters"]
    b = Battle(seed=1, guardian=eid, foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"])
    assert b.state.foe.relevance and not b.state.summons
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    assert all(play(eid, competent(), s, **kw).winner == "ada" for s in range(10))


@pytest.mark.parametrize("eid,filtered", [
    ("gate_mimic", "SELECT name FROM spells WHERE (element = 'Nature' OR element = 'Frost') "
                   "AND kind = 'attack'"),
    ("refugee_ghosts", "SELECT name FROM spells WHERE element = 'Light' AND kind <> 'heal' "
                       "AND kind <> 'ward'"),
])
def test_only_a_filtered_page_gets_through(eid, filtered):
    for seed in range(5):
        lost = fight(eid, "SELECT name FROM spells LIMIT 4", seed)
        assert lost.winner in ("fled", "foe") and lost.state.foe.hp == lost.state.foe.max_hp
        assert fight(eid, filtered, seed).winner == "ada"


def test_the_ghosts_punish_a_page_of_light_that_spills_over():
    b = fight("refugee_ghosts", "SELECT name FROM spells WHERE element = 'Light'", 1)
    clean = fight("refugee_ghosts", "SELECT name FROM spells WHERE element = 'Light' "
                                    "AND kind = 'attack'", 1)
    assert b.state.ada.hp < clean.state.ada.hp


# ------------------------------------------------------------------ Gravesend (INSERT)

GRAVE_TWO_WAYS = {
    "grave_unnamed": ["SELECT COUNT(*) FROM stones WHERE name NOT IN (SELECT name FROM register)",
                      "SELECT COUNT(*) FROM stones s LEFT JOIN register r ON r.name = s.name "
                      "WHERE r.status IS NULL"],
    "grave_newborn": ["INSERT INTO register (name, born, status) VALUES ('Wren Hale', 1312, 'living')",
                      "INSERT INTO register (status, name, born) VALUES ('living', 'Wren Hale', 1312)"],
    "grave_cloze": ["INSERT", "insert"],
    "grave_choir": ["INSERT INTO choir (name) SELECT name FROM register WHERE status = 'living' AND born < 1290",
                    "INSERT INTO choir SELECT name FROM register WHERE born < 1290 AND status <> 'dead'"],
    "raise_record": ["INSERT INTO register (name, status) SELECT name, 'dead' FROM stones "
                     "WHERE name NOT IN (SELECT name FROM register)",
                     "INSERT INTO register (name, born, status) SELECT name, NULL, 'dead' FROM stones "
                     "WHERE plot > 2"],
}


@pytest.mark.parametrize("pid", sorted(GRAVE_TWO_WAYS))
def test_the_gravesend_puzzles_pass_by_the_world_they_leave(pid):
    puzzle = region_puzzles("gravesend")[pid]
    solves(puzzle, GRAVE_TWO_WAYS[pid])
    if puzzle.draft:
        assert not practice.Attempt(puzzle).answer(puzzle.draft).correct


def test_a_choir_typed_by_hand_with_one_name_too_many_is_wrong():
    puzzle = region_puzzles("gravesend")["grave_choir"]
    assert not practice.Attempt(puzzle).answer(
        "INSERT INTO choir SELECT name FROM register WHERE status = 'living'").correct
    assert not practice.Attempt(puzzle).answer(
        "INSERT INTO register (name, status) VALUES ('Nobody', 'living')").correct


@pytest.mark.parametrize("eid", ["empty_cradle", "missing_ledger"])
def test_the_gravesend_encounters_need_allies(eid):
    e = ENCOUNTERS[eid]
    assert e["concept"] == "INSERT" and eid in worldmap.REGIONS["gravesend"]["encounters"]
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    assert all(play(eid, competent(), s, **kw).winner == "ada" for s in range(10))
    from sim.bots import attack_only
    assert sum(play(eid, attack_only(), s, **kw).winner == "ada" for s in range(10)) <= 2


def test_the_cradle_shades_shield_it_until_allies_send_them_home():
    e = ENCOUNTERS["empty_cradle"]
    b = Battle(seed=1, guardian="empty_cradle", foe_opens=False, max_rounds=e["rounds"],
               rules_of=e["rules"], inventory={})
    assert b.state.summons["minions"] == 3 and b.state.shield < 0.4
    report = b.ada_cast("INSERT INTO allies (name, power, element) SELECT name, power, element "
                        "FROM villagers")
    assert len(b.state.allies) == 4 and report.kind == "write"
    b.foe_act()                                   # the round ends: each ally banishes a shade
    assert b.state.summons["minions"] == 0 and b.state.shield == 1.0


def test_the_gravesend_encounters_draw_and_narrate():
    import pygame
    from engine import render
    from engine.audio import Silent
    from engine.encounter import EncounterScene
    from engine.scenes import Game
    pygame.init()
    g = Game(render.Canvas(), seed=2, audio=Silent())
    said = []
    g.switch(EncounterScene(g, "empty_cradle", said.append))
    sql = "INSERT INTO allies (name, power, element) SELECT name, power, element FROM villagers"
    for _ in range(60 * 60):
        g.update(16)
        g.draw()
        scene = g.scene
        if not isinstance(scene, EncounterScene):
            break
        if scene.phase == "input":
            for ch in sql:
                g.handle(pygame.event.Event(pygame.TEXTINPUT, text=ch))
            g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=pygame.KMOD_LCTRL))
            sql = "SELECT name FROM spells WHERE element = 'Light' AND kind = 'attack' LIMIT 4"
    assert said and g.state.story["encounters"]["empty_cradle"] == 1
