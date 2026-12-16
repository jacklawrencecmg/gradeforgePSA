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

def test_quantum_benchmark_returns_both_kernels():
    from gradeforge.quantum_research import benchmark
    rng=np.random.default_rng(123)
    x=rng.uniform(-1,1,(20,4))
    xv=rng.uniform(-1,1,(10,4))
    y=np.tile([0,1],10)
    yv=np.tile([0,1],5)
    result=benchmark(x,y,xv,yv)
    assert result["train_count"]==20 and result["test_count"]==10
    for key in ("quantum_fidelity_kernel","classical_rbf_kernel"):
        assert 0<=result[key]["brier_like_loss"]<=1
    with pytest.raises(ValueError):
        benchmark(x,y,xv[:2],yv[:2])

def test_readiness_distinguishes_artifacts_from_inference(monkeypatch,tmp_path):
    from gradeforge.vision_runtime import readiness
    monkeypatch.setenv("GRADEFORGE_VISION_MODELS",str(tmp_path))
    monkeypatch.delenv("GRADEFORGE_LOCAL_VISION",raising=False)
    r=readiness()
    assert r["enabled"] is False
    assert all(v["status"]=="missing_artifacts" for v in r["models"].values())
