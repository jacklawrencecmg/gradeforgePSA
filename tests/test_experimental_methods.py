"""Execution, repeatability, and evidence gates for research diagnostics."""
import copy
import json

import numpy as np
import pytest

from gradeforge.cv.pipeline import to_py
from gradeforge.gem import (
    _experimental_diagnostics, analyze_gem, next_gen_analyzer, quantum_analyzer, quantum_ml_engine,
)
from .gem_fixtures import finding, result, side


def observations(count):
    rows = []
    for i in range(count):
        row = finding("front", "edge_whitening" if i % 2 else "corner_chip", "corner_tl",
                      severity="moderate" if i % 3 else "minor", area_mm2=.3 * i, strength=.25 + i)
        row["box"] = [10 + i, 20 + i ** 2, 10, 12]
        rows.append(row)
    return rows


@pytest.mark.parametrize("count,measured", [(0, 0), (1, 15), (2, 23), (3, 25), (14, 25)])
def test_research_diagnostics_require_support_and_are_repeatable(count, measured):
    rows = observations(count)
    original = copy.deepcopy(rows)
    report = _experimental_diagnostics(rows)
    assert report["registered_methods"] == len(report["methods"]) == 25
    assert report["evaluated_methods"] == measured
    assert all(v["status"] != "failed" for v in report["methods"].values())
    assert not report["calibrated"] and not report["used_for_grading"]
    assert (report["consensus_grade"] is None) == (count < 3)
    assert report == _experimental_diagnostics(rows)
    assert original == rows
    json.dumps(to_py(report), allow_nan=False)


def test_all_25_declared_methods_return_actual_outputs(monkeypatch):
    calls = set()
    for engine, names, expected in [
        (next_gen_analyzer, next_gen_analyzer.techniques, 7),
        (quantum_analyzer, quantum_analyzer.techniques, 8),
        (quantum_ml_engine, quantum_ml_engine.quantum_methods, 10),
    ]:
        assert len(set(names)) == expected
        for name in names:
            def observed(*args, method=getattr(engine, name), **kwargs):
                value = method(*args, **kwargs)
                calls.add(method.__name__)
                return value
            monkeypatch.setattr(engine, name, observed)
    output = _experimental_diagnostics(observations(12))
    assert output["evaluated_methods"] == len(calls) == 25
    assert all(v["status"] == "evaluated" for v in output["methods"].values())


def test_transformations_respond_to_different_findings():
    rows = observations(10)
    repeated = [rows[0]] * len(rows)
    q = quantum_ml_engine
    assert q.quantum_support_vector_machines(rows)["qsvm_confidence"] < q.quantum_support_vector_machines(repeated)["qsvm_confidence"]
    assert q.quantum_clustering(rows)["num_clusters"] <= len(rows)
    assert q.quantum_pca(rows)["qpca_variance"] == pytest.approx(1)
    assert q.quantum_feature_mapping(rows[:1]) != q.quantum_feature_mapping(rows[1:2])
    assert quantum_analyzer.grovers_algorithm(rows[:1]) != quantum_analyzer.grovers_algorithm(rows[:3])
    assert np.isclose(quantum_analyzer.amplitude_encoding(rows)["amplitude_sum"], 1)
    assert next_gen_analyzer.wavelet_decomposition(rows[:2])["high_frequency_noise"] > 0


def test_research_failure_cannot_change_grading_or_suppress_other_groups(monkeypatch):
    def fail(_):
        raise ValueError("insufficient signal")
    rows = observations(5)
    rows[-1]["status"] = "rejected"
    baseline = analyze_gem(result(front=side(findings=rows)))
    monkeypatch.setattr(quantum_analyzer, "quantum_interference", fail)
    after = analyze_gem(result(front=side(findings=rows)))
    report = after.pop("advanced_ai_fusion")
    assert report["finding_count"] == 4
    assert report["evaluated_methods"] == 17
    assert report["methods"]["interference"]["status"] == "failed"
    assert report["consensus_grade"] is None
    baseline.pop("advanced_ai_fusion")
    assert after == baseline
