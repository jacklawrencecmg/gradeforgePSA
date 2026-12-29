import sqlite3

import numpy as np
from fastapi.testclient import TestClient

from gradeforge.app import create_app
from gradeforge.config import Settings
from gradeforge.digital_twin import _decision, _review_screens
from gradeforge.intelligence.references import ArtworkIndex, VECTOR_VERSION, compare


def test_profiles_must_be_explicitly_enabled(tmp_path, monkeypatch):
    monkeypatch.setenv("GRADEFORGE_ADAPTIVE_PROFILES", "true")
    monkeypatch.setenv("GRADEFORGE_SMART_CAPTURE", "true")
    settings = Settings.from_env()
    settings.paywall = False
    with TestClient(create_app(tmp_path,settings)) as c:
        assert c.get("/api/smart").json()["adaptive_profiles"] is True
        settings.smart_capture=False
        assert "adaptive_profiles" not in c.get("/api/smart").json()


def test_internal_estimate_cannot_escape_the_evidence_gate():
    result={"analysis_confidence":{"grade_available":False},
            "gem":{"most_likely":{"grade":8,"basis":"rules"}}}
    assert _decision(result)["grade"] is None
    result["analysis_confidence"]["grade_available"]=True
    assert _decision(result)["grade"] == 8


def test_repeated_exposures_cannot_clear_review():
    base=dict(role="primary",side="front",container="front_full",verified_evidence=True,sha256="a")
    second=dict(base,role="light1",container="angled_1",sha256="b",landmark_validation={"verified":True})
    f=dict(id="front_finish",side="front",assessment_scope="human_review",
           photo_screen=dict(method="surface_gloss_variation",observation="candidate",sources=["front_full","angled_1"]))
    data=dict(analysis_confidence=dict(features=[f]),photo_analysis=dict(photos=[base,second]))
    assert _review_screens(data)[0]["status"]=="screened"
    for change in [dict(sha256="a"),dict(duplicate_of="primary"),dict(verified_evidence=False),
                   dict(side="back"),dict(landmark_validation={})]:
        data["photo_analysis"]["photos"]=[base,dict(second,**change)]
        screen,=_review_screens(data)
        assert screen["review_required"] and not screen["sources"] and screen["status"]=="unavailable"


def test_no_match_from_unlicensed_or_corrupted_vectors(tmp_path):
    path=tmp_path/"visual.db"
    v=np.zeros(63,dtype="<f4")
    v[0]=1
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE ci_visual_vectors(variant,vector,method,side,usage,rights,source)")
        for key,vec,rights in [("good",v,"licensed"),("bad",v*4,"licensed"),("revoked",v,"expired")]:
            db.execute("INSERT INTO ci_visual_vectors VALUES(?,?,?,'front','identity',?,1)",
                       ("v:"+key,vec.tobytes(),VECTOR_VERSION,rights))
        db.commit()
        index=ArtworkIndex(db,"v")
        assert compare(path,"v:revoked","front",v) is None
        assert compare(path,"v:bad","front",v) is None
        assert compare(path,"v:good","front",v)["max_cosine"] == 1
        assert index.nearest("front",v)=={"v:good":1}
        assert not index.nearest("back",v)
        assert not index.nearest("front",v[:-1])
