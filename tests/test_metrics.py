"""The school metrics for every guardian (prompt 09 §4)."""

from collections import Counter

import pytest

from sim.metrics import entropy, mutual_information, observe, report


def test_entropy_and_mutual_information():
    assert entropy(Counter({"a": 1})) == 0.0
    assert entropy(Counter({"a": 1, "b": 1})) == pytest.approx(1.0)
    same = [("x", "a"), ("y", "b")] * 10
    independent = [("x", "a"), ("x", "b"), ("y", "a"), ("y", "b")] * 5
    assert mutual_information(same) == pytest.approx(1.0)
    assert mutual_information(independent) == pytest.approx(0.0)


@pytest.mark.parametrize("guardian", ["gravedigger", "scribe", "hoarder"])
def test_every_brain_is_less_predictable_than_a_clock(guardian):
    row = observe(guardian, "competent", range(6))
    assert row["entropy"] > 0.3 and row["rounds"] > 2


def test_the_report_has_a_row_per_guardian():
    rows = report(["slime"], fights=4)
    assert set(rows[0]) == {"guardian", "competent", "attack_only", "rounds", "entropy", "mi"}


# ------------------------------------------------------------------ audit: honest numbers

def test_wasted_mana_free_looks_and_techniques_are_recorded_honestly():
    from magic import guard
    from magic.battle import Battle
    from save.stats import cast_record, casting
    battle = Battle(seed=7, foe_opens=False)
    report = battle.ada_cast("SELECT name FROM spells")       # more rows than the page
    record = cast_record(report, report.sql, "slime", 1, 1.0, [], 0)
    assert report.fizzles and record["mp_wasted"] == sum(f.mp_paid for f in report.fizzles) > 0
    looks = [{"scry": True, "free": True}] * 3 + [{"scry": True, "free": False}]
    totals = casting(looks)
    assert totals["looks"] == 4 and totals["free_looks"] == 3
    assert "IS NULL" not in guard.inspect("SELECT name FROM spells WHERE element IS 'Storm'")
    assert "IS NULL" in guard.inspect("SELECT name FROM spells WHERE element IS NULL")
    assert "IS NULL" in guard.inspect("SELECT name FROM spells WHERE element IS NOT NULL")
    found = guard.inspect("INSERT INTO allies (name) SELECT name FROM villagers WHERE job = 'x'"
                          " LIMIT 2")
    assert {"INSERT", "WHERE", "LIMIT"} <= set(found)
