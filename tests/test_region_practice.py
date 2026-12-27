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
                   "SELECT name AS merchant FROM travellers WHERE papers = 1 AND purpose = 'trade'"],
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


# ------------------------------------------------------------------ the Scriptorium (UPDATE)

SCRIBE_TWO_WAYS = {
    "scribe_over": ["SELECT COUNT(*) FROM prices WHERE price >= 10",
                    "SELECT COUNT(*) FROM prices WHERE seller = 'Scribe'"],
    "scribe_bread": ["UPDATE prices SET price = 1 WHERE item = 'bread'",
                     "UPDATE prices SET price = price / 10 WHERE item = 'bread'"],
    "scribe_cloze": ["SET", "set"],
    "scribe_tenfold": ["UPDATE prices SET price = price / 10 WHERE seller = 'Scribe'",
                       "UPDATE prices SET price = price / 10 WHERE price >= 10"],
    "fix_decree": ["UPDATE laws SET value = (SELECT value FROM archive WHERE archive.subject = laws.subject)",
                   "UPDATE laws SET value = (SELECT a.value FROM archive a WHERE a.subject = laws.subject) "
                   "WHERE subject IN ('bread tax', 'curfew', 'Mr Oake')"],
}


@pytest.mark.parametrize("pid", sorted(SCRIBE_TWO_WAYS))
def test_the_scriptorium_puzzles_pass_by_the_world_they_leave(pid):
    puzzle = region_puzzles("scriptorium")[pid]
    solves(puzzle, SCRIBE_TWO_WAYS[pid])
    if puzzle.draft:
        assert not practice.Attempt(puzzle).answer(puzzle.draft).correct


def test_an_update_without_where_changes_every_row_and_is_wrong():
    puzzle = region_puzzles("scriptorium")["scribe_bread"]
    verdict = practice.Attempt(puzzle).answer("UPDATE prices SET price = 1")
    assert not verdict.correct and {row[1] for row in verdict.rows} == {1}


@pytest.mark.parametrize("eid", ["wrong_sign", "misnamed_imp"])
def test_the_scriptorium_encounters_need_corrections(eid):
    e = ENCOUNTERS[eid]
    assert e["concept"] == "UPDATE" and eid in worldmap.REGIONS["scriptorium"]["encounters"]
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    assert all(play(eid, competent(), s, **kw).winner == "ada" for s in range(10))
    from sim.bots import attack_only
    assert not any(play(eid, attack_only(), s, **kw).winner == "ada" for s in range(10))


def test_correcting_only_the_wrong_signs_lifts_the_imps_buff():
    e = ENCOUNTERS["wrong_sign"]
    b = Battle(seed=1, guardian="wrong_sign", foe_opens=False, max_rounds=e["rounds"],
               rules_of=e["rules"], inventory={})
    assert b.state.summons["wrong"] == 3 and b.state.foe_power == 2.5
    truth = "(SELECT value FROM archive WHERE archive.subject = decrees.subject)"
    b.ada_cast(f"UPDATE decrees SET value = {truth} WHERE value <> {truth}")
    assert b.state.summons["wrong"] == 0 and b.state.shield == 1.0


def test_the_misnamed_imp_carves_its_swaps_back():
    e = ENCOUNTERS["misnamed_imp"]
    b = Battle(seed=1, guardian="misnamed_imp", foe_opens=False, max_rounds=e["rounds"],
               rules_of=e["rules"], inventory={})
    truth = "(SELECT value FROM archive WHERE archive.subject = decrees.subject)"
    while b.whose_turn != "ada":
        b.foe_act()
    b.ada_cast(f"UPDATE decrees SET value = {truth} WHERE value <> {truth}")
    assert b.state.summons["wrong"] == 0
    while b.whose_turn == "foe" or b.foe_turns < 2:
        if b.whose_turn == "ada":
            b.ada_cast("SELECT name FROM spells WHERE kind = 'attack' LIMIT 1")
        else:
            b.foe_act()
    assert b.state.summons["wrong"] == 1


# ------------------------------------------------------------------ Hoardmoor (DELETE)

HOARD_TWO_WAYS = {
    "hoard_keepsakes": ["SELECT COUNT(*) FROM attic WHERE keepsake = 1",
                        "SELECT SUM(keepsake) FROM attic"],
    "hoard_broken": ["DELETE FROM attic WHERE broken = 1 AND keepsake = 0",
                     "DELETE FROM attic WHERE item IN ('broken chair', 'cracked lantern', 'wobbly table')"],
    "hoard_cloze": ["DELETE", "delete"],
    "hoard_heavy": ["DELETE FROM attic WHERE keepsake = 0 AND bulk > (SELECT AVG(bulk) FROM attic)",
                    "DELETE FROM attic WHERE bulk >= 3"],
    "clear_clutter": ["DELETE FROM attic WHERE id NOT IN (SELECT MIN(id) FROM attic GROUP BY item)",
                      "DELETE FROM attic WHERE id IN (7, 9, 12)"],
}


@pytest.mark.parametrize("pid", sorted(HOARD_TWO_WAYS))
def test_the_hoardmoor_puzzles_pass_by_the_world_they_leave(pid):
    puzzle = region_puzzles("hoardmoor")[pid]
    solves(puzzle, HOARD_TWO_WAYS[pid])
    if puzzle.draft:
        assert not practice.Attempt(puzzle).answer(puzzle.draft).correct


def test_a_delete_that_takes_a_keepsake_is_wrong():
    puzzle = region_puzzles("hoardmoor")["hoard_broken"]
    verdict = practice.Attempt(puzzle).answer("DELETE FROM attic WHERE broken = 1")
    assert not verdict.correct and "Tilly's rag doll" not in {row[1] for row in verdict.rows}


@pytest.mark.parametrize("eid", ["dust_bunnies", "duplicate_ghost"])
def test_the_hoardmoor_encounters_need_a_careful_delete(eid):
    e = ENCOUNTERS[eid]
    assert e["concept"] == "DELETE" and eid in worldmap.REGIONS["hoardmoor"]["encounters"]
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    assert all(play(eid, competent(), s, **kw).winner == "ada" for s in range(10))
    from sim.bots import attack_only
    assert not any(play(eid, attack_only(), s, **kw).winner == "ada" for s in range(10))


def test_a_careless_delete_breaks_the_witchs_heart():
    e = ENCOUNTERS["dust_bunnies"]
    kw = dict(seed=1, guardian="dust_bunnies", foe_opens=False, max_rounds=e["rounds"],
              rules_of=e["rules"], inventory={})
    careful, careless = Battle(**kw), Battle(**kw)
    careful.ada_cast("DELETE FROM clutter WHERE keepsake = 0")
    careless.ada_cast("DELETE FROM clutter")
    # the page holds four rows: one junk row is left for next turn, and the letters stay
    assert careful.state.summons["clutter"] == 2 and careful.state.summons["careful"]
    assert "Nell's letters" in careful.state.summons["items"]
    assert "Nell's letters" not in careless.state.summons["items"]
    assert careless.state.ada.hp < careful.state.ada.hp


def test_the_duplicate_ghost_copies_junk_back():
    e = ENCOUNTERS["duplicate_ghost"]
    b = Battle(seed=1, guardian="duplicate_ghost", foe_opens=False, max_rounds=e["rounds"],
               rules_of=e["rules"], inventory={})
    before = b.state.summons["clutter"]
    while b.foe_turns < 1:
        if b.whose_turn == "ada":
            b.ada_cast("SELECT name FROM spells WHERE kind = 'attack' LIMIT 1")
        else:
            b.foe_act()
    assert b.state.summons["clutter"] == before + 1


# ------------------------------------------------------------------ the Drafting Halls (CREATE VIEW)

DRAFT_TWO_WAYS = {
    "draft_signed": ["SELECT COUNT(*) FROM plans WHERE approved = 1",
                     "SELECT SUM(approved) FROM plans"],
    "draft_approved": ["CREATE VIEW approved_rooms AS SELECT room, floor FROM plans WHERE approved = 1",
                       "CREATE VIEW approved_rooms AS SELECT * FROM plans WHERE approved <> 0"],
    "draft_cloze": ["VIEW", "view"],
    "draft_big": ["CREATE VIEW big_rooms AS SELECT room FROM plans WHERE area > (SELECT AVG(area) FROM plans)",
                  "CREATE VIEW big_rooms AS SELECT room, area FROM plans"
                  " WHERE area > (SELECT SUM(area) * 1.0 / COUNT(*) FROM plans)"],
    "better_view": ["CREATE VIEW floor_area AS SELECT floor, SUM(area) FROM plans GROUP BY floor",
                    "CREATE VIEW floor_area AS SELECT floor, SUM(area) AS total FROM plans "
                    "GROUP BY floor ORDER BY floor DESC"],
}


@pytest.mark.parametrize("pid", sorted(DRAFT_TWO_WAYS))
def test_the_drafting_halls_puzzles_pass_by_the_view_they_leave(pid):
    puzzle = region_puzzles("drafting_halls")[pid]
    solves(puzzle, DRAFT_TWO_WAYS[pid])
    if puzzle.draft:                     # a plain SELECT leaves no view behind
        assert not practice.Attempt(puzzle).answer(puzzle.draft).correct


def test_a_view_with_another_name_is_not_the_view_asked_for():
    puzzle = region_puzzles("drafting_halls")["draft_approved"]
    verdict = practice.Attempt(puzzle).answer(
        "CREATE VIEW signed AS SELECT room, floor FROM plans WHERE approved = 1")
    assert not verdict.correct and verdict.rows == []


@pytest.mark.parametrize("eid", ["brick_golem", "loose_stone"])
def test_the_drafting_halls_encounters_need_a_better_view(eid):
    e = ENCOUNTERS[eid]
    assert e["concept"] == "CREATE VIEW" and eid in worldmap.REGIONS["drafting_halls"]["encounters"]
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    assert all(play(eid, competent(), s, **kw).winner == "ada" for s in range(10))
    from sim.bots import attack_only
    assert sum(play(eid, attack_only(), s, **kw).winner == "ada" for s in range(10)) <= 1


def test_her_own_wall_view_lifts_the_golems_shield():
    e = ENCOUNTERS["brick_golem"]
    b = Battle(seed=1, guardian="brick_golem", foe_opens=False, max_rounds=e["rounds"],
               rules_of=e["rules"], inventory={})
    assert b.state.summons["rows"] == 8
    b.ada_cast("BEGIN; DROP VIEW wall; CREATE VIEW wall AS SELECT name, strength FROM bricks "
               "WHERE strength > 10; COMMIT;")
    assert b.state.summons["rows"] == 2 and b.state.shield > 0.6


def test_a_unique_rule_stops_the_loose_stone_building():
    e = ENCOUNTERS["loose_stone"]
    kw = dict(seed=1, guardian="loose_stone", foe_opens=False, max_rounds=e["rounds"],
              rules_of=e["rules"], inventory={})
    free, ruled = Battle(**kw), Battle(**kw)
    free.ada_cast("SELECT name FROM spells WHERE kind = 'attack' LIMIT 1")
    ruled.ada_cast("CREATE UNIQUE INDEX one_stone ON bricks(name)")
    free.foe_act()
    turn = ruled.foe_act()
    assert free.state.summons["rows"] == 8 and free.builds == 1
    assert ruled.state.summons["rows"] == 6 and ruled.builds == 0
    assert ("tripped", ruled.state.foe.name) in turn.report.events


# ------------------------------------------------------------------ the Clocktower (TRANSACTION)

TRANSFER = ("BEGIN; UPDATE accounts SET coins = coins - 5 WHERE name = 'Bo'; "
            "UPDATE accounts SET coins = coins + 5 WHERE name = 'Esme'; COMMIT;")
CLOCK_TWO_WAYS = {
    "clock_wrong": ["SELECT COUNT(*) FROM clock c JOIN almanac a ON a.hour = c.hour WHERE c.event <> a.event",
                    "SELECT COUNT(*) FROM clock WHERE event = 'it never happened'"],
    "clock_transfer": [TRANSFER,
                       "UPDATE accounts SET coins = coins + CASE name WHEN 'Bo' THEN -5 "
                       "WHEN 'Esme' THEN 5 ELSE 0 END"],
    "clock_cloze": ["BEGIN", "begin transaction"],
    "clock_mend": ["BEGIN; DELETE FROM clock; INSERT INTO clock SELECT hour, event FROM almanac; COMMIT;",
                   "UPDATE clock SET event = (SELECT event FROM almanac WHERE almanac.hour = clock.hour)"],
    "savepoint_lock": [
        "BEGIN; UPDATE clock SET event = (SELECT event FROM almanac WHERE almanac.hour = clock.hour); "
        "UPDATE accounts SET coins = coins - 4 WHERE name = 'Bo'; "
        "UPDATE accounts SET coins = coins + 4 WHERE name = 'tower fund'; COMMIT;",
        "BEGIN; DELETE FROM clock; INSERT INTO clock SELECT * FROM almanac; SAVEPOINT pay; "
        "UPDATE accounts SET coins = coins - 40 WHERE name = 'Bo'; ROLLBACK TO pay; "
        "UPDATE accounts SET coins = coins - 4 WHERE name = 'Bo'; "
        "UPDATE accounts SET coins = coins + 4 WHERE name = 'tower fund'; COMMIT;"],
}


@pytest.mark.parametrize("pid", sorted(CLOCK_TWO_WAYS))
def test_the_clocktower_puzzles_pass_by_the_world_they_leave(pid):
    puzzle = region_puzzles("clocktower")[pid]
    solves(puzzle, CLOCK_TWO_WAYS[pid])
    if puzzle.draft:
        assert not practice.Attempt(puzzle).answer(puzzle.draft).correct


def test_a_transfer_that_fails_halfway_changes_nothing():
    puzzle = region_puzzles("clocktower")["clock_transfer"]
    with pytest.raises(Miscast):              # the block fails, so it is rolled back: free
        practice.Attempt(puzzle).answer(
            "BEGIN; UPDATE accounts SET coins = coins - 5 WHERE name = 'Bo'; "
            "UPDATE accounts SET purse = coins + 5 WHERE name = 'Esme'; COMMIT;")
    half = practice.Attempt(puzzle).answer("UPDATE accounts SET coins = coins - 5 WHERE name = 'Bo'")
    assert not half.correct and sum(coins for _, coins in half.rows) == 30   # 5 coins vanished


@pytest.mark.parametrize("eid", ["clock_gremlin", "half_written"])
def test_the_clocktower_encounters_are_out_of_reach_until_the_clock_is_true(eid):
    e = ENCOUNTERS[eid]
    assert e["concept"] == "TRANSACTION" and eid in worldmap.REGIONS["clocktower"]["encounters"]
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    assert all(play(eid, competent(), s, **kw).winner == "ada" for s in range(10))
    lost = fight(eid, "SELECT name FROM spells WHERE kind = 'attack' LIMIT 4", 1)
    assert lost.winner in ("fled", "foe") and lost.state.foe.hp == lost.state.foe.max_hp


def test_setting_the_clock_right_strikes_the_gremlin_with_a_paradox():
    e = ENCOUNTERS["clock_gremlin"]
    b = Battle(seed=1, guardian="clock_gremlin", foe_opens=False, max_rounds=e["rounds"],
               rules_of=e["rules"], inventory={})
    assert b.truth_table == "almanac" and b.state.summons["wrong"] == 2 and b.state.shield == 0.0
    report = b.ada_cast("BEGIN; DELETE FROM clock; INSERT INTO clock SELECT hour, event FROM "
                        "almanac; COMMIT;")
    assert b.state.summons["wrong"] == 0 and b.state.shield == 1.0
    assert any(ev[0] == "paradox" for ev in report.events)
    assert b.state.foe.hp == b.state.foe.max_hp - 50


# ------------------------------------------------------------------ the Foundry (reading drafts)

FOUNDRY_TWO_WAYS = {
    "foundry_ready": ["SELECT COUNT(*) FROM orders WHERE ready = 1", "SELECT SUM(ready) FROM orders"],
    "read_the_draft": ["SELECT customer FROM orders WHERE part = 'gear' AND qty >= 10",
                       "SELECT customer FROM orders WHERE part = 'gear' AND qty > 9"],
    "foundry_cloze": ["qty", "qty * 1"],
    "foundry_join": ["SELECT c.name FROM customers c JOIN orders o ON o.customer = c.name "
                     "WHERE c.town = 'Gravesend' AND o.ready = 0",
                     "SELECT name FROM customers WHERE town = 'Gravesend' AND name IN "
                     "(SELECT customer FROM orders WHERE ready = 0)"],
    "foundry_limit": ["SELECT customer, qty FROM orders ORDER BY qty DESC LIMIT 3",
                      "SELECT customer FROM orders WHERE qty >= 25 ORDER BY qty DESC"],
}


@pytest.mark.parametrize("pid", sorted(FOUNDRY_TWO_WAYS))
def test_the_foundry_puzzles_start_from_a_draft_with_one_slip(pid):
    puzzle = region_puzzles("foundry")[pid]
    solves(puzzle, FOUNDRY_TWO_WAYS[pid])
    if puzzle.draft:                     # the Automaton's draft, cast as it is, is wrong
        assert not practice.Attempt(puzzle).answer(puzzle.draft).correct


def test_every_foundry_draft_is_one_slip_away_from_the_answer():
    import difflib
    for p in region_puzzles("foundry").values():
        if p.draft:
            changed = [d for d in difflib.ndiff(p.draft.split(), p.reference.split())
                       if d[0] in "+-"]
            assert 1 <= len(changed) <= 6, (p.id, changed)


@pytest.mark.parametrize("eid", ["hasty_golem", "copy_sprite"])
def test_the_foundry_encounters_are_won_by_reading_drafts(eid):
    e = ENCOUNTERS[eid]
    assert e["concept"] == "AUTOMATON" and eid in worldmap.REGIONS["foundry"]["encounters"]
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    assert sum(play(eid, competent(), s, **kw).winner == "ada" for s in range(10)) >= 9
    lost = fight(eid, "SELECT name FROM spells WHERE kind = 'attack' LIMIT 4", 1)
    assert lost.winner in ("fled", "foe") and lost.state.foe.hp == lost.state.foe.max_hp


def test_a_corrected_draft_wins_the_golems_trial():
    e = ENCOUNTERS["hasty_golem"]
    b = Battle(seed=3, guardian="hasty_golem", foe_opens=False, max_rounds=e["rounds"],
               rules_of=e["rules"], inventory={})
    while b.whose_turn != "ada":
        b.foe_act()
    draft = b.ask()
    assert draft.slip                          # its drafts always carry a slip here
    report = b.ada_cast(draft.intended)
    assert ("trial_won", "corrections") in report.events and b.winner == "ada"


# ------------------------------------------------------------------ the Null Sea (IS NULL)

NULL_TWO_WAYS = {
    "null_count": ["SELECT COUNT(*) FROM census WHERE name IS NULL",
                   "SELECT COUNT(*) - COUNT(name) FROM census"],
    "null_ages": ["SELECT id FROM census WHERE age IS NULL",
                  "SELECT id FROM census WHERE COALESCE(age, -1) = -1"],
    "null_cloze": ["NULL", "null"],
    "null_known": ["SELECT COUNT(age) FROM census", "SELECT COUNT(*) FROM census WHERE age IS NOT NULL"],
    "coalesce_tide": ["UPDATE census SET name = COALESCE(name, nickname)",
                      "UPDATE census SET name = nickname WHERE name IS NULL"],
}


@pytest.mark.parametrize("pid", sorted(NULL_TWO_WAYS))
def test_the_null_sea_puzzles_pass_by_result(pid):
    puzzle = region_puzzles("null_sea")[pid]
    solves(puzzle, NULL_TWO_WAYS[pid])
    if puzzle.draft:
        assert not practice.Attempt(puzzle).answer(puzzle.draft).correct


def test_equals_null_finds_nothing_and_is_null_finds_the_blanks():
    puzzle = region_puzzles("null_sea")["null_count"]
    assert practice.Attempt(puzzle).answer("SELECT COUNT(*) FROM census WHERE name = NULL").rows == [(0,)]
    assert practice.Attempt(puzzle).answer("SELECT COUNT(*) FROM census WHERE name IS NULL").rows == [(3,)]


def test_a_coalesce_that_overwrites_known_names_is_wrong():
    puzzle = region_puzzles("null_sea")["coalesce_tide"]
    assert not practice.Attempt(puzzle).answer(
        "UPDATE census SET name = COALESCE(nickname, name)").correct


@pytest.mark.parametrize("eid", ["blank_wave", "missing_name"])
def test_the_null_sea_encounters_are_won_by_revealing(eid):
    e = ENCOUNTERS[eid]
    assert e["concept"] == "IS NULL" and eid in worldmap.REGIONS["null_sea"]["encounters"]
    kw = dict(foe_opens=False, max_rounds=e["rounds"], rules_of=e["rules"], inventory={})
    assert sum(play(eid, competent(), s, **kw).winner == "ada" for s in range(10)) >= 9
    b = fight(eid, "SELECT id, COALESCE(value, echo) FROM sea WHERE id = 1", 1)
    assert b.by_hand >= 1                 # the first reveal, typed by hand, counts


def test_every_new_region_has_practice_and_encounters():
    from magic.worldmap import REGIONS
    for region in ("keep", "gravesend", "scriptorium", "hoardmoor", "drafting_halls",
                   "clocktower", "foundry", "null_sea"):
        assert len([p for p in practice.load(region) if not p.proof and not p.prior]) >= 5, region
        assert len(REGIONS[region]["encounters"]) == 2, region
        for eid in REGIONS[region]["encounters"]:
            assert ENCOUNTERS[eid]


NEW_ENCOUNTERS = ["gate_mimic", "refugee_ghosts", "empty_cradle", "missing_ledger", "wrong_sign",
                  "misnamed_imp", "dust_bunnies", "duplicate_ghost", "brick_golem", "loose_stone",
                  "clock_gremlin", "half_written", "hasty_golem", "copy_sprite", "blank_wave",
                  "missing_name"]


@pytest.mark.parametrize("eid", NEW_ENCOUNTERS)
def test_every_new_encounter_plays_on_screen(eid):
    import pygame
    from engine import render
    from engine.audio import Silent
    from engine.encounter import EncounterScene
    from engine.scenes import Game
    pygame.init()
    g = Game(render.Canvas(), seed=4, audio=Silent())
    said = []
    g.switch(EncounterScene(g, eid, said.append))
    cast = 0
    for frame in range(60 * 90):
        g.update(16)
        if frame % 40 == 0:              # drawing every frame is slow; a few frames prove it
            g.draw()
        scene = g.scene
        if not isinstance(scene, EncounterScene):
            break
        if scene.phase == "input":
            cast += 1
            for ch in "SELECT name FROM spells WHERE kind = 'attack' LIMIT 2":
                g.handle(pygame.event.Event(pygame.TEXTINPUT, text=ch))
            g.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=pygame.KMOD_LCTRL))
    assert cast >= 1 and said and g.state.story["encounters"][eid] == 1


def test_the_grimoire_suggests_a_better_wall_for_a_golem_that_never_rebuilds():
    from magic import advisor
    for eid, expected in (("brick_golem", "CREATE VIEW wall"), ("loose_stone", "CREATE UNIQUE INDEX")):
        e = ENCOUNTERS[eid]
        b = Battle(seed=1, guardian=eid, foe_opens=False, max_rounds=e["rounds"],
                   rules_of=e["rules"], inventory={})
        b.looked.add("enemies")
        assert expected in advisor.advise(b).sql, eid
