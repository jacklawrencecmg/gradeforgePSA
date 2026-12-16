"""Optional model runtime gating and deterministic quantum simulation."""
import numpy as np
import pytest
from gradeforge.vision_runtime import inspect_models
from gradeforge.quantum_research import feature_state, quantum_kernel

def test_optional_models_disabled_by_default(monkeypatch):
    monkeypatch.delenv("GRADEFORGE_LOCAL_VISION",raising=False)
    assert inspect_models(None,None) is None

def test_missing_weights_are_not_success(monkeypatch,tmp_path):
    monkeypatch.setenv("GRADEFORGE_LOCAL_VISION","1")
    monkeypatch.setenv("GRADEFORGE_VISION_MODELS",str(tmp_path))
    img=np.full((64,64,3),120,np.uint8)
    out=inspect_models(img,np.ones((64,64),np.uint8))
    assert set(out["models"])=={"dinov3","sam3","patchcore","efficientad","card_cnn"}
    assert all(x["status"]=="unavailable" for x in out["models"].values())

def test_quantum_fidelity_is_normalized_and_data_dependent():
    a=[0.,0.,0.,0.]
    b=[.3,-.4,.8,.1]
    assert np.isclose(np.linalg.norm(feature_state(b)),1)
    assert np.isclose(quantum_kernel(a,a),1)
    assert quantum_kernel(a,b)<.99
    assert np.isclose(quantum_kernel(a,b),quantum_kernel(b,a))
    with pytest.raises(ValueError):
        feature_state([1,2,3,4])
