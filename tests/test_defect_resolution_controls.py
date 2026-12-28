import pytest
import cv2
from .benchmark_defect_resolution import measure

@pytest.mark.parametrize("seed",[3,17])
@pytest.mark.parametrize("kind",["registration","reflective","scratch","dent"])
def test_defect_resolution_controls(kind,seed):
    cv2.setNumThreads(1)
    row=measure(kind,seed)
    assert row["front_ok"],row
    assert not row["false_positive"],row
    assert not row["false_negative"],row
