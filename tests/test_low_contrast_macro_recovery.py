import json
import cv2
import numpy as np
import pytest
from .benchmark_perimeter import measure, valid_coordinate_errors, LIMITS
from .synth import textured_side
from gradeforge.cv.register import artwork_features, orb_features

@pytest.fixture(scope="module",params=[3,17])
def source(request):
    cv2.setNumThreads(1)
    card,mask=textured_side(request.param)
    return card,mask,dict(sift=artwork_features(card),orb=orb_features(card)),request.param

@pytest.mark.parametrize("slot",["corner_tl","corner_tr","edge_top"])
@pytest.mark.parametrize("case",["low_contrast","wrong_card","wrong_slot","clipped"])
def test_macro_recovery(source,slot,case,record_property):
    card,mask,features,seed=source
    row=measure(card,mask,features,slot,case,seed)
    diagnostic=json.dumps(row,default=lambda x:x.tolist(),sort_keys=True)
    record_property("registration_diagnostics",diagnostic)
    assert row["accepted"] is (case=="low_contrast"),diagnostic
    if case=="low_contrast":
        errors=row["errors_mm"]
        assert valid_coordinate_errors(errors),row
        assert np.mean(errors)<=LIMITS["mean_error_mm"],row
        assert np.percentile(errors,95)<=LIMITS["p95_error_mm"],row
        assert max(errors)<=LIMITS["max_error_mm"],row
        assert row["perimeter_validation"]["verified"],row
