"""The casting contract for writes (prompt 09 §1): effects by what changed, MP by rows, the page."""

import random

import pytest

from magic import guard, writes
from magic.battle import Battle
from magic.cast import load_state, resolve
from magic.db import build_db
from magic.practice import add_tables
from ai.roster import GUARDIANS

SUMMON = ("INSERT INTO allies (name, power, element) SELECT name, power, element FROM villagers "
          "LIMIT {n}")


def world(mp=60):
    conn = guard.harden(build_db(level=4, foe_ids=[20]))      # as every battle's is
    add_tables(conn, GUARDIANS["gravedigger"].tables)
    state = load_state(conn, foe_id=20)
    state.ada.mp = mp
    return conn, state


def cost(effect):
    return next(e["mp"] for e in writes.EFFECTS if e["effect"] == effect)


def test_an_insert_into_allies_summons_and_costs_per_row():
    conn, state = world()
    r = resolve(conn, state, SUMMON.format(n=2), "ada", random.Random(1))
    assert [a["name"] for a in state.allies] == ["Maud", "Percy"]
    assert r.mp_spent == 2 * cost("summon")
    assert r.rows == [("+", "allies", "Maud, 14, Light"), ("+", "allies", "Percy, 10, Arcane")]


def test_only_the_page_takes_effect_the_rest_is_paid_and_undone():
    conn, state = world()
    r = resolve(conn, state, SUMMON.format(n=6), "ada", random.Random(1), page_rows=4)
    assert len(state.allies) == 4 and r.overflow == 2
    assert r.mp_spent == 6 * cost("summon")
    assert conn.execute("SELECT COUNT(*) FROM allies").fetchone()[0] == 4
    assert len(r.rows) == 6                                   # every change is echoed


def test_a_write_she_cannot_pay_for_is_undone():
    conn, state = world(mp=5)
    r = resolve(conn, state, SUMMON.format(n=2), "ada", random.Random(1))
    assert len(state.allies) == 1 and [f.reason for f in r.fizzles] == ["no_mana"]
    assert conn.execute("SELECT COUNT(*) FROM allies").fetchone()[0] == 1


def test_a_conjured_ally_is_refused_and_undone():
    conn, state = world()
    r = resolve(conn, state, "INSERT INTO allies VALUES ('Maud', 999, 'Light')", "ada",
                random.Random(1))
    assert state.allies == [] and r.fizzles[0].reason == "forged"
    assert conn.execute("SELECT COUNT(*) FROM allies").fetchone()[0] == 0


def test_the_same_villager_cannot_be_summoned_twice():
    conn, state = world()
    resolve(conn, state, SUMMON.format(n=1), "ada", random.Random(1))
    r = resolve(conn, state, SUMMON.format(n=1), "ada", random.Random(1))
    assert len(state.allies) == 1 and r.fizzles[0].reason == "duplicate"


def test_deleting_minions_banishes_them():
    conn, state = world()
    conn.execute("INSERT INTO minions SELECT name, power, element FROM graves LIMIT 3")
    weak = conn.execute("SELECT COUNT(*) FROM minions WHERE power < 12").fetchone()[0]
    r = resolve(conn, state, "DELETE FROM minions WHERE power < 12", "ada", random.Random(1))
    effects = [e[2] for e in r.events if e[0] == "write_effect"]
    assert effects == ["banish"] * weak and r.mp_spent == weak * cost("banish")


def test_updating_a_weakness_is_a_hex_and_a_locked_guardian_refuses_it():
    conn, state = world()
    sql = "UPDATE enemies SET weakness = 'Fire' WHERE id = 20"
    r = resolve(conn, state, sql, "ada", random.Random(1))
    assert state.foe.hex == "Fire" and r.mp_spent == cost("hex")
    conn, state = world()
    state.weakness_locked = True
    r = resolve(conn, state, sql, "ada", random.Random(1))
    assert state.foe.hex is None and r.fizzles[0].reason == "locked"
    assert conn.execute("SELECT weakness FROM enemies WHERE id = 20").fetchone()[0] == "Light"


def test_a_hex_makes_its_element_super_effective():
    from magic import rules
    conn, state = world()
    chart = rules.load_type_chart(conn)
    before = rules.effectiveness("Fire", state.foe, chart)
    resolve(conn, state, "UPDATE enemies SET weakness = 'Fire' WHERE id = 20", "ada",
            random.Random(1))
    assert before < 2 and rules.effectiveness("Fire", state.foe, chart) == 2.0


def test_a_transaction_block_is_one_cast_with_one_cost():
    conn, state = world()
    sql = ("BEGIN; INSERT INTO allies (name, power, element) SELECT name, power, element "
           "FROM villagers LIMIT 1; INSERT INTO allies (name, power, element) SELECT name, power,"
           " element FROM villagers WHERE name = 'Rook'; COMMIT;")
    r = resolve(conn, state, sql, "ada", random.Random(1))
    assert r.kind == "transaction" and len(state.allies) == 2
    assert r.mp_spent == 2 * cost("summon")


def test_a_write_with_no_effect_table_keeps_the_old_contract():
    conn, state = world()
    r = resolve(conn, state, "CREATE TABLE notes (x)", "ada", random.Random(1))
    assert r.writes is None and r.mp_spent == 0


def test_writes_go_through_the_same_battle_pipeline_and_snapshots():
    b = Battle(seed=1, guardian="gravedigger", foe_opens=False)
    snaps = len(b.world.snapshots)
    b.ada_cast(SUMMON.format(n=2))
    assert len(b.world.snapshots) == snaps + 1 and len(b.state.allies) == 2
