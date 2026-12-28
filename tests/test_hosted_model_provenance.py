"""Synthetic metadata controls only; no grading accuracy claims."""
import json
import pytest
from gradeforge.storage import Store
from gradeforge import gem_model


@pytest.mark.parametrize("fault", ["missing_registry", "synthetic", "missing_origin", "old_features", "no_holdout"])
def test_hosted_model_rejects_unproven_champion(tmp_path, fault):
    store = Store(tmp_path)
    store.registry_only = True
    model = dict(trained=True, validated=True, synthetic=False,
                 feature_version=gem_model.FEATURE_VERSION,
                 reference_label="held-out test predictions",
                 version="fixture", snapshot_id="fixture")
    if fault == "synthetic":
        model["synthetic"] = True
    elif fault == "missing_origin":
        del model["synthetic"]
    elif fault == "old_features":
        model["feature_version"] -= 1
    elif fault == "no_holdout":
        model["reference_label"] = "cross-validated predictions"
    path = store.dir / "models" / "champion.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(model))
    assert store.load_model() is None
