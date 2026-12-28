import json
import sqlite3
import threading
from types import SimpleNamespace

import pytest
from gradeforge import storage, publication_gate, evidence_backend

@pytest.fixture
def review_store(tmp_path, monkeypatch):
    db = tmp_path / "review.sqlite"
    def connect():
        return sqlite3.connect(db, timeout=5)
    before = json.dumps({"gem": {}, "revision": 0})
    with connect() as c:
        c.execute("CREATE TABLE analyses(id TEXT PRIMARY KEY,result_json TEXT)")
        c.execute("INSERT INTO analyses VALUES (?,?)", ("a", before))
        c.execute("CREATE TABLE review_log(analysis_id,side,finding_id,action,reviewer,note,payload,ts)")
        c.execute("CREATE TABLE gem_snapshots(analysis_id,snapshot_json,ts,frozen)")
        c.execute("CREATE TABLE published(result_json)")
    store = SimpleNamespace(_conn=connect, dir=tmp_path, reliability=lambda: None)
    store._log = storage.Store._log.__get__(store)
    store._refresh = storage.Store._refresh.__get__(store)
    store._publish = lambda c, aid, result, token: c.execute("INSERT INTO published VALUES (?)", (json.dumps(result),))
    monkeypatch.setattr(publication_gate, "capture", lambda s: (None, ("fixture", None)))
    monkeypatch.setattr(publication_gate, "verify", lambda *a: None)
    monkeypatch.setattr(storage, "reassess", lambda *a, **kw: None)
    monkeypatch.setattr(storage.gem_model, "snapshot", lambda *a: {})
    monkeypatch.setattr(evidence_backend, "required", lambda: False)
    (tmp_path / "evidence" / "a").mkdir(parents=True)
    return store, before

def review(n):
    return ("front", "f01", "confirm", str(n), "", {})

def test_competing_reviews_only_one_commits(review_store):
    store, before = review_store
    barrier = threading.Barrier(2)
    outcomes = []
    def worker(n):
        try:
            barrier.wait(timeout=5)
            store._refresh("a", {"gem": {}, "revision": n}, before=before, review=review(n))
            outcomes.append(("committed", n))
        except RuntimeError as exc:
            outcomes.append(("stale" if "Report changed" in str(exc) else str(exc), n))
        except Exception as exc:
            outcomes.append((str(exc), n))
    threads = [threading.Thread(target=worker, args=(n,)) for n in (1,2)]
    for t in threads: t.start()
    for t in threads: t.join(10)
    assert not any(t.is_alive() for t in threads)
    assert sorted(x[0] for x in outcomes) == ["committed", "stale"]
    winner = next(n for state,n in outcomes if state == "committed")
    with store._conn() as c:
        assert json.loads(c.execute("SELECT result_json FROM analyses").fetchone()[0])["revision"] == winner
        assert c.execute("SELECT reviewer FROM review_log").fetchall() == [(str(winner),)]
        assert c.execute("SELECT COUNT(*) FROM published").fetchone()[0] == 1

def test_failed_publication_rolls_back_review_and_crop(review_store):
    store, before = review_store
    def fail(*args):
        raise ValueError("publication failure")
    store._publish = fail
    with pytest.raises(ValueError, match="publication failure"):
        store._refresh("a", {"gem": {}, "revision": 1}, before=before, review=review(1), files={"front_crop.png": b"crop"})
    with store._conn() as c:
        assert c.execute("SELECT result_json FROM analyses").fetchone()[0] == before
        assert c.execute("SELECT COUNT(*) FROM review_log").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM published").fetchone()[0] == 0
    assert not (store.dir / "evidence" / "a" / "front_crop.png").exists()
