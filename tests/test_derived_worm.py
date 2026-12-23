import sqlite3
import hashlib
import pytest
from gradeforge import derived_evidence as de

@pytest.fixture
def remote(monkeypatch):
    objects={}
    class Backend:
        def put(self,data):
            sha=hashlib.sha256(data).hexdigest()
            objects[sha]=data
            return {"sha256":sha,"version_id":sha,"bytes":len(data)}
        def read(self,meta):
            data=objects[meta["version_id"]]
            if hashlib.sha256(data).hexdigest()!=meta["sha256"]:raise ValueError("Corrupt object")
            return data
    monkeypatch.setattr(de,"backend",lambda write=False:Backend())
    return objects

@pytest.mark.parametrize("name",["rect/front","crop/front_defect.png","crop/back_registration.png","report/sha"])
def test_seal_read_and_no_replacement(remote,name):
    with sqlite3.connect(":memory:") as c:
        assert de.seal(c,"abc",name,b"image")==b"image"
        assert de.read(c,"abc",name)==b"image"
        assert de.seal(c,"abc",name,b"image")==b"image"
        with pytest.raises(ValueError):de.seal(c,"abc",name,b"other")
        with pytest.raises(sqlite3.IntegrityError):c.execute("DELETE FROM derived_evidence")
        with pytest.raises(sqlite3.IntegrityError):c.execute("UPDATE derived_evidence SET sha='bad'")
        with pytest.raises(sqlite3.IntegrityError):c.execute("INSERT OR REPLACE INTO derived_evidence SELECT * FROM derived_evidence")

def test_corruption(remote):
    with sqlite3.connect(":memory:") as c:
        de.seal(c,"abc","rect/front",b"image")
        remote[hashlib.sha256(b"image").hexdigest()]=b"bad"
        with pytest.raises(ValueError):de.read(c,"abc","rect/front")

def test_no_fallback(remote,monkeypatch):
    with sqlite3.connect(":memory:") as c:
        de.seal(c,"abc","rect/front",b"image")
        monkeypatch.setattr(de,"backend",lambda write=False:None)
        with pytest.raises(ValueError):de.read(c,"abc","rect/front")
