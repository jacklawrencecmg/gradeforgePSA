import hashlib
import sqlite3
from types import SimpleNamespace
import pytest
from gradeforge import evidence_manifest as em, evidence_backend as eb

def test_memory_only(tmp_path,monkeypatch):
    store=SimpleNamespace(dir=tmp_path)
    data=b"original"
    meta={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}
    sealed=dict(meta,bucket="test",version_id="v1",retain_until="2099-01-01T00:00:00+00:00")
    class Writer:
        def put(self,value):
            assert value==data
            return sealed
    class Reader:
        def read(self,value):
            assert value==sealed
            return data
    monkeypatch.setattr(eb,"required",lambda:True)
    monkeypatch.setattr(eb,"backend",lambda write=False:Writer() if write else Reader())
    with sqlite3.connect(":memory:") as c:
        em.seal_images(c,store,"abc",{"front_primary.bin":meta},{"front_primary.bin":data})
        assert em.original_bytes(c,store,"abc","front_primary.bin")==data
        assert em.original_bytes(c,store,"abc","back_primary.bin") is None
        with pytest.raises(ValueError,match="paths prohibited"):
            em.original_object(c,store,"abc","front_primary.bin")
        assert not list(tmp_path.iterdir())
        def unavailable(write=False):raise RuntimeError("remote unavailable")
        monkeypatch.setattr(eb,"backend",unavailable)
        with pytest.raises(RuntimeError,match="remote unavailable"):
            em.original_bytes(c,store,"abc","front_primary.bin")

def test_production_rejects_staging(tmp_path,monkeypatch):
    monkeypatch.setattr(eb,"required",lambda:True)
    with sqlite3.connect(":memory:") as c:
        with pytest.raises(ValueError,match="In-memory"):
            em.seal_images(c,SimpleNamespace(dir=tmp_path),"abc",{})
