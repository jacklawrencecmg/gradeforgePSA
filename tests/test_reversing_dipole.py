"""Synthetic optical controls; not physical validation."""
from types import SimpleNamespace
import numpy as np
import pytest
from gradeforge.cv.surface import reversing_dipole_witness

@pytest.mark.parametrize("mode,expected", [
    ("negative_residual", False), ("nan_sensitive", False),
    ("negative_noise", False), ("infinite_mask", False), ("nan_noise", False),
    ("reversal", True), ("same_sign", False), ("displaced", False),
    ("single_highlight", False), ("one_lobe", False), ("invalid", False),
    ("registration", False), ("sensitive", False), ("two_views", False),
    ("nonquiet_reference", False), ("nonfinite", False),
])
def test_spatial_dipole_witness(mode, expected):
    a = np.zeros((40, 40), dtype=float)
    a[:, :20] = 12
    a[:, 20:] = -12
    b = -a.copy()
    ref = np.zeros_like(a)
    valid = [np.ones_like(a) for _ in range(3)]
    residual = .01
    sensitive = 0.
    noise = .7
    if mode == "negative_residual": residual = -1
    if mode == "nan_sensitive": sensitive = np.nan
    if mode == "negative_noise": noise = -1
    if mode == "nan_noise": noise = np.nan
    if mode == "infinite_mask": valid[0][:] = np.inf
    if mode == "same_sign": b = a.copy()
    if mode == "displaced": b = np.rot90(b).copy()
    if mode == "single_highlight": b[:] = 0
    if mode == "one_lobe": a[:, 20:] = 0; b[:, 20:] = 0
    if mode == "invalid": valid[2][:, :20] = 0
    if mode == "registration": residual = .5
    if mode == "sensitive": sensitive = .1
    if mode == "nonquiet_reference": ref[:] = 12
    if mode == "nonfinite": b[0, 0] = np.nan
    stack = SimpleNamespace(count=3, roles=["primary", "light1", "light2"],
                            dev=[ref, a, b], valid=valid, max_residual_px=residual)
    if mode == "two_views":
        stack.count = 2
        stack.roles = stack.roles[:2]
        stack.dev = stack.dev[:2]
        stack.valid = stack.valid[:2]
    ys, xs = np.indices(a.shape)
    result = reversing_dipole_witness(stack, ys.ravel(), xs.ravel(), noise, sensitive)
    assert result["verified"] is expected
    if expected:
        assert result["pairs"][0]["reversal_fraction"] == 1.
        assert result["pairs"][0]["positive_to_negative"] == .5
        assert result["pairs"][0]["negative_to_positive"] == .5
