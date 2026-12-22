import json
import numpy as np
import pytest
from gradeforge.ordinal import GRADES, agreement, calibration, evaluate


def test_metrics_and_calibration_denominators():
    m=agreement([9,10,8,8],[10,10,9,8])
    assert m["ten_precision"]["rate"]==.5
    assert m["ten_false_positive_rate"]["n"]==3
    assert m["ten_recall"]["rate"]==1
    p=np.eye(len(GRADES))
    assert calibration(list(GRADES),p)["brier"]==0
    with pytest.raises(ValueError):
        calibration(list(GRADES),p*.8)


def test_offline_partition_control_and_abstention():
    # Arithmetic fixture only. No images or real-world accuracy estimates.
    rows=[dict(physical_card=str(i),photos=[str(i)],grader="PSA",consent=True,card_match_verified=True,
        professionally_verified=True,frozen_before_submission=True,partition=["train","calibration","test"][i//40],
        predicted=8,actual=7+i%3,evidence_score=70) for i in range(120)]
    assert evaluate(rows[:81])["status"]=="insufficient_evidence"
    outcome=evaluate(rows)
    assert outcome["coverage"]==1 and not outcome["promoted"]
    with pytest.raises(ValueError):
        evaluate([dict(r,synthetic=True) for r in rows])
    rows[-1]["photos"]=rows[0]["photos"]
    with pytest.raises(ValueError):
        evaluate(rows)


def test_feedback_owner_and_withdrawal(tmp_path):
    from fastapi.testclient import TestClient
    from gradeforge.app import create_app
    from gradeforge.config import Settings
    from gradeforge.learning import dashboard
    from gradeforge.storage import Store
    from tests.synth import comprehensive_photos
    app=create_app(tmp_path,Settings(paywall=False,trust_proxy=True))
    owner=TestClient(app,base_url="https://example.org")
    other=TestClient(app,base_url="https://example.org")
    photo=comprehensive_photos()["front_full"]
    result=owner.post("/api/analyze",files={"front":("front.jpg",photo,"image/jpeg")})
    assert result.status_code==200
    aid=result.json()["id"]
    path=f"/api/history/{aid}/psa-feedback"
    body=dict(grade=8.5,consent=False,certificate="12345678")
    assert other.post(path,json=body).status_code==404
    assert owner.post(path,json=dict(body,grade=9.5)).status_code==422
    response=owner.post(path,json=body)
    assert response.status_code==200 and "12345678" not in response.text
    assert response.json()["verification"]=="user_reported"
    assert owner.post(path,json=body).status_code==409
    store=Store(tmp_path)
    assert dashboard(store)["consented"]==0
    body.update(consent=True,revision=response.json()["revision"])
    assert owner.post(path,json=body).status_code==200
    assert dashboard(store)["consented"]==1
    assert not store.training_rows()[0]
    assert owner.get("/api/admin/precision").status_code==403
    assert other.post(path+"/withdraw").status_code==404
    assert owner.post(path+"/withdraw").status_code==200
    assert not owner.get(path).json()["recorded"]
    assert dashboard(store)["consented"]==0
    assert owner.get("/api/history/"+aid).status_code==200
    assert len(owner.get("/api/precision/v2/registry").json()["diagnostics"])==24


def test_same_catalog_schema_backup_restore_and_hosted_gate(tmp_path):
    from gradeforge.storage import Store
    from gradeforge.intelligence.catalog import migrate
    import sqlite3
    store=Store(tmp_path)
    with store._conn() as c:
        c.execute("DROP TABLE ci_visual_vectors")
        c.execute("INSERT INTO analyses VALUES ('original',1,'existing','{}')")
    migrate(store.db)
    migrate(store.db)
    backup,=(tmp_path/"backups").glob("*.sqlite3")
    with sqlite3.connect(backup) as src,sqlite3.connect(":memory:") as target:
        src.backup(target)
        assert target.execute("PRAGMA integrity_check").fetchone()==("ok",)
        assert target.execute("SELECT id FROM analyses").fetchone()==("original",)
    with store._conn() as c:
        assert not c.execute("PRAGMA foreign_key_check").fetchall()
    store.registry_only=True
    assert not store.train_model()["trained"]
    (tmp_path/"models"/"gem_model.json").write_text(json.dumps({"trained":True}))
    assert store.load_model() is None


def test_reject_disguised_document(client):
    response=client.post("/api/photo/validate",files={"photo":("x.jpg",b"text","text/html")})
    assert response.status_code==415


def test_frozen_intervals_disjoint_holdout_and_unseen_materials():
    rows = [dict(physical_card=f"fixture-{i}", photos=[str(i)], grader="PSA",
                 consent=True, card_match_verified=True, professionally_verified=True,
                 frozen_before_submission=True, predicted=8, actual=8, evidence_score=70,
                 partition=("train", "calibration", "test")[i//30],
                 material="paper" if i<60 else "chrome") for i in range(90)]
    rows[58]["actual"] = 7
    rows[59]["actual"] = 5
    rows[60]["actual"] = 6
    rows[61]["predicted"] = None
    rows[62]["predicted"] = 10
    result = evaluate(rows)
    assert result["frozen_intervals"]["radius"] == 0
    assert result["frozen_intervals"]["coverage"]["k"] == 27
    assert result["held_out_abstentions"] == result["unsupported_bins"] == 1
    assert result["input_shift"]["material"]["unseen_in_training"] == 30
    assert result["input_shift"]["material"]["total_variation"] == 1
    assert result["snapshot_sha256"] == evaluate(reversed(rows))["snapshot_sha256"]
    assert "fixture-" not in json.dumps(result,allow_nan=False)
    rows[0]["model_version"] = "other"
    with pytest.raises(ValueError):
        evaluate(rows)
