import pytest
from gradeforge.cv.uncertainty import interval, annotate_finding
from gradeforge.gem import _finding_status, FINDING_CAPS


@pytest.mark.parametrize("value,error,expected",[(4.7,1.,False),(4.9,1.,True),(5.1,1.,True),(5.3,1.,False),(5.,0.,False)])
def test_scratch_boundary(value,error,expected):
    f=dict(category="surface_relief_line",measurements={"length_mm":value},
           severity="minor" if value<5 else "moderate")
    annotate_finding(f,error,10.)
    assert ("severity_interval" in f) is expected
    assert f["measurement_intervals"]["length_mm"]["upper"]==pytest.approx(value+2*error/10)


@pytest.mark.parametrize("category,key,value,extra",[
    ("edge_notch","depth_mm",.39,{}),
    ("edge_whitening","length_mm",2.99,{"band_fraction":.1}),
    ("corner_fray","notch_mm",.49,{})])
def test_perimeter_boundary(category,key,value,extra):
    f=dict(category=category,measurements={key:value,**extra},severity="minor")
    annotate_finding(f,.1,10.)
    assert f["severity_interval"]==["minor","moderate"]


def test_grade_caps_span_severity():
    f=dict(id="f001",side="front",category="surface_relief_line",target="artwork",
           box=[100,100,80,5],measurements={"length_mm":4.9},severity="minor",
           classification="physical_probable_relief",status="candidate")
    annotate_finding(f,1.,10.)
    _,_,caps,_,_=_finding_status([f])
    options=[FINDING_CAPS["candidate"][s] for s in ("minor","moderate")]
    assert caps==(min(x[0] for x in options),max(x[1] for x in options))


def test_invalid_and_nonnegative_intervals():
    assert interval(.1,2.,10.)["lower"]==0
    assert interval(1.,float("nan"),10.) is None
    assert interval(1.,1.,0.) is None
    assert interval(1.,-1.,10.) is None
