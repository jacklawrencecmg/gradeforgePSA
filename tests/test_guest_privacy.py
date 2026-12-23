import sqlite3

from fastapi.testclient import TestClient

from gradeforge.app import create_app
from gradeforge.config import Settings
from gradeforge.intelligence.api import COOKIE
from .test_validation_and_api import jpg


def test_guest_history_isolation_and_safe_upgrade(tmp_path):
    app = create_app(tmp_path, Settings(paywall=False, trust_proxy=True))
    owner = TestClient(app, base_url="https://example.org")
    other = TestClient(app, base_url="https://example.org")
    response = owner.post("/api/analyze", files={"front":("front.jpg",jpg(),"image/jpeg")})
    assert response.status_code == 200
    aid = response.json()["id"]
    root = "/api/history/" + aid
    assert owner.get("/api/history").json()["items"][0]["id"] == aid
    assert other.get("/api/history").json()["items"] == []
    for suffix in ("", "/audit", "/image/front", "/original/front/primary", "/report.pdf"):
        assert owner.get(root+suffix).status_code == 200
        assert other.get(root+suffix).status_code == 404
    assert other.get(root+"/market").status_code == 404
    assert other.get(root+"/evidence/any.png").status_code == 404
    assert other.get("/api/valuation/"+aid).status_code == 404
    assert other.post(root+"/outcome", json={"psa_grade":9}).status_code == 404
    assert other.post(root+"/identity",json={"revision":1}).status_code == 403
    assert owner.post(root+"/outcome",headers={"Origin":"https://elsewhere.example"},
                      json={"psa_grade":9}).status_code == 403
    for path in ("/api/gem/training.csv", "/api/dataset/cards", "/api/storage/status"):
        assert other.get(path).status_code == 403
    assert other.post("/api/storage/cleanup").status_code == 403
    # Existing 0.7 editor proof survives a restart. A legacy record without
    # proof stays intact but cannot be claimed by supplying an ID.
    restored = TestClient(create_app(tmp_path, Settings(paywall=False)), base_url="https://example.org")
    restored.cookies.set(COOKIE,owner.cookies.get(COOKIE))
    assert restored.get(root).status_code == 200
    with sqlite3.connect(tmp_path/"gradeforge.sqlite3") as db:
        db.execute("DELETE FROM ci_editors WHERE analysis_id=?",(aid,))
        assert db.execute("SELECT count(*) FROM analyses WHERE id=?",(aid,)).fetchone()[0]==1
    assert restored.get(root).status_code == 404
    assert restored.get("/api/history").json()["items"] == []


def test_failed_storage_transaction_cleans_all_new_assets(tmp_path):
    import numpy as np
    import pytest
    from gradeforge.storage import Store
    store = Store(tmp_path)
    art = {"front":dict(rect=np.zeros((30,30,3),np.uint8), originals={"primary":b"sample"},
                        evidence={"detail.png":b"sample"})}
    with pytest.raises(TypeError):
        from gradeforge.publication_gate import capture
        _, authorization = capture(store)
        store.save("sample",{"cannot_encode":object()},art,authorization=authorization)
    assert all(not list((tmp_path/d).iterdir()) for d in ("images","evidence","originals"))
    assert store.history()==[]
    assert store.db.stat().st_mode & 0o077 == 0


def test_hosted_upload_size_guards(tmp_path):
    browser = TestClient(create_app(tmp_path,Settings(paywall=False,trust_proxy=True)))
    assert browser.post("/api/photo/validate", content=iter([b"sample"])).status_code==411
    assert browser.post("/api/card/identify", headers={"Content-Length":str(300*1024**2)}).status_code==413
