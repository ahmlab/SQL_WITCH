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
