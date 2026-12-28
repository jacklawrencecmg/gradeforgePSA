"""Regression coverage for perimeter benchmark coordinate evidence."""
import pytest
from .benchmark_perimeter import CASES, SITES, accuracy_gate, summarize


def complete_rows():
    return [
        dict(seed=seed, slot=slot, case=case, expected=spec[-1],
             accepted=spec[-1], false_accept=False, false_reject=False,
             errors_mm=[0.1] if spec[-1] else None)
        for seed in (3, 17) for slot in SITES for case, spec in CASES.items()
    ]


def test_complete_valid_evidence_passes():
    rows = complete_rows()
    assert accuracy_gate(rows)["passed"]
    assert summarize(rows)["metrics_complete"]


@pytest.mark.parametrize("invalid", [
    None, [], [0.1, float("nan")], [float("inf")], [-0.1],
    [True], ["0.1"], 0.1, {"value": 0.1},
])
def test_invalid_coordinate_evidence_fails_closed(invalid):
    rows = complete_rows()
    rows[0]["errors_mm"] = invalid
    report = summarize(rows)
    assert report["invalid_coordinate_rows"] == 1
    assert not report["metrics_complete"]
    gate = accuracy_gate(rows)
    assert not gate["passed"]
    assert any("Missing or invalid coordinate evidence" in f for f in gate["failures"])
