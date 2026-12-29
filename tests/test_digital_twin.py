import json

import numpy as np
import pytest

from gradeforge.cv.pipeline import to_py
from gradeforge.digital_twin import original_point, rebuild
from gradeforge.analyze import reassess
from .test_smart_evidence_p0 import submission


def test_scalar_conversion_preserves_safety():
    assert to_py(dict(a=np.float32(3), b=[float('nan'), np.inf, np.int32(5), True],
                      img=np.zeros(2))) == dict(a=3, b=[None, None, 5, True])


@pytest.mark.parametrize('duplicate', [False, True])
def test_verified_graph_and_review(duplicate):
    result = submission(7, duplicate)
    graph = result['digital_twin']
    screens = graph["review_screens"]
    assert len(screens) == 9
    assert sum(s["status"] == "screened" for s in screens) == (3 if duplicate else 9)
    assert all(s["review_required"] for s in screens)
    assert graph['verified_originals'] == (2 if duplicate else 7)
    assert graph['absolute_scale'] is None
    assert graph['grading']['grade'] is None
    assert graph['completeness']['outcome'] == result['integrity']['outcome']
    for name, face in graph['sides'].items():
        assert len(face['coverage']) == 12
        assert face['geometry']['primary'] == result[name]['detection']['source_sha256']
        for node in face['observations']:
            assert (node['to_unit'] is not None) == (not duplicate or node['role']=='primary')
            if node['role']!='primary' and duplicate:
                assert node['limitation']
    json.dumps(graph, allow_nan=False)
    reassess(result)
    updated = result['digital_twin']
    assert updated['instance_id'] == graph['instance_id']
    assert updated['revision'] == 2
    del result['digital_twin']
    rebuild(result)
    assert result['digital_twin']['instance_id'] != graph['instance_id']


def test_coordinate_chain_and_no_extrapolation():
    row = dict(role='primary', verified_evidence=True, resolution=[101,101],
               source_to_view=[[1,0,-10],[0,1,-15],[0,0,1]], source_resolution=[201,201],
               view_to_card=np.eye(3).tolist())
    assert original_point(row, [101,101], .5, .5)['pixel'] == [60,65]
    row['role']='macro1'
    assert original_point(row, [101,101], .5, .5) is None
    row['landmark_validation']=dict(verified=True, landmarks=[
        dict(point=[x,y], error_px=.2) for x in (45,55) for y in (45,55)])
    assert original_point(row, [101,101], .5, .5)['local_registration_error_px']==.2
    assert original_point(row, [101,101], .1, .5) is None
    row['view_to_card']=np.zeros((3,3)).tolist()
    assert original_point(row, [101,101], .5, .5) is None


def test_finding_center_only_for_verified_support():
    from gradeforge.digital_twin import _project_sites
    base = dict(side="front", sha256="observed", role="primary", verified_evidence=True,
                source_resolution=[100, 200], view_to_card=np.eye(3), source_to_view=np.eye(3))
    site = dict(side="front", box=[.1, .1, .05, .15], sources=["observed", "unverified"])
    _project_sites([site], [base, dict(base, sha256="unverified", verified_evidence=False)],
                   {"front": {"geometry": {"canvas": [100, 200]}}})
    assert set(site["original_sites"]) == {"observed"}
    assert site["original_sites"]["observed"]["pixel"] == pytest.approx([12, 34.5])
