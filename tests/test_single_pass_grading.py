"""Ensure model attachment never reruns inspection or overrides missing evidence."""
import pytest
from gradeforge import gem, gem_model
from gradeforge.analyze import evaluate_gem
from gradeforge.cv.pipeline import to_py
from .gem_fixtures import result, side


@pytest.mark.parametrize("validated,measurable", [(False, True), (True, True), (True, False)])
def test_single_pass_matches_two_pass_model_attachment(monkeypatch, validated, measurable):
    # Only an in-memory stub. No synthetic model is trained, stored or activated.
    model = dict(trained=True, validated=validated, version="test", threshold=.7,
                 n_train=0, criteria_results={}, trained_at=None)
    data = result(front=side(measurable=measurable))
    diagnostics = []
    predictions = []

    def predict(model, features):
        predictions.append(features)
        return {"p_psa10": .4}

    def diagnostics_for(findings):
        diagnostics.append(findings)
        return {"used_for_grading": False}

    monkeypatch.setattr(gem_model, "predict", predict)
    monkeypatch.setattr(gem, "_experimental_diagnostics", diagnostics_for)
    baseline = gem.analyze_gem(data)
    features = gem_model.extract_features(baseline, data) if validated else None
    expected = gem.analyze_gem(data, model=gem_model.model_public(model, features))
    diagnostics.clear()
    predictions.clear()
    actual = evaluate_gem(data, model=model)
    assert actual == to_py(expected)
    assert actual["most_likely"]["grade"] == (9 if validated and measurable else None)
    assert predictions == ([features] if validated else [])
    assert len(diagnostics) == 1
