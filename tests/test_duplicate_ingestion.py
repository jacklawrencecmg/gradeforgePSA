import sqlite3
import json
import cv2
import numpy as np
import pytest
from gradeforge import duplicate_ingestion as ingestion
from gradeforge import duplicate_review as review

@pytest.mark.parametrize("mode,expected",[
    ("missing","missing_rectified_image"),("invalid","invalid_rectified_image"),
    ("failure","registration_unverified"),("exception","comparison_error"),
    ("success","registered_review_required")])
def test_candidate_quarantine(tmp_path,monkeypatch,mode,expected):
    p=tmp_path/"rect.png"
    cv2.imwrite(str(p),np.zeros((32,32,3),np.uint8))
    if mode=="invalid":p.write_bytes(b"invalid")
    class Store:
        def image_bytes(self,aid,side):
            return None if mode=="missing" else p.read_bytes()
    def compare(*args):
        if mode=="exception":raise RuntimeError("fixture")
        return dict(registered=mode=="success",fingerprint_distance=0)
    monkeypatch.setattr(review,"compare_images",compare)
    with sqlite3.connect(":memory:") as c:
        review.initialize(c)
        key=ingestion.persist_candidate(c,Store(),"a","a1","b","b1","front","actor")
        payload=json.loads(c.execute("SELECT evidence FROM duplicate_cases WHERE id=?",(key,)).fetchone()[0])
        assert payload["status"]==expected
        assert payload["physical_identity"]=="undetermined"
        assert payload["defect_status"]=="unavailable"
        assert payload["defect_matches"] is None
        assert review.quarantined(c,"a") and review.quarantined(c,"b")
        assert c.execute("SELECT COUNT(*) FROM duplicate_cases").fetchone()[0]==2
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("UPDATE duplicate_cases SET evidence='{}' WHERE id=?",(key,))
        review.review(c,key,"independent","distinct","fixture review")
        assert review.quarantined(c,"a") # baseline case still unresolved
