from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import pytest
from gradeforge.evidence_objects import put,verify,path

def test_concurrent_identical_objects(tmp_path):
    store=SimpleNamespace(dir=tmp_path)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(lambda _:put(store,b"photo"),range(32)))
    assert all(r==results[0] for r in results)
    assert len(list((tmp_path/"evidence_objects").iterdir()))==1
    assert verify(store,results[0]["sha256"],5).read_bytes()==b"photo"

@pytest.mark.parametrize("mutation",["bytes","permissions","missing","symlink"])
def test_tampering(tmp_path,mutation):
    store=SimpleNamespace(dir=tmp_path)
    meta=put(store,b"photo")
    p=path(store,meta["sha256"])
    if mutation=="bytes":
        p.chmod(0o600)
        p.write_bytes(b"other")
        p.chmod(0o400)
    elif mutation=="permissions":p.chmod(0o600)
    elif mutation=="missing":p.unlink()
    else:
        p.unlink()
        target=tmp_path/"target"
        target.write_bytes(b"photo")
        p.symlink_to(target)
    with pytest.raises((ValueError,OSError)):verify(store,meta["sha256"],5)
    if mutation!="missing":
        with pytest.raises((ValueError,OSError)):put(store,b"photo")

def test_distinct_bytes_distinct_objects(tmp_path):
    store=SimpleNamespace(dir=tmp_path)
    assert put(store,b"a")!=put(store,b"b")


def test_reader_during_publication(tmp_path, monkeypatch):
    import os
    import hashlib
    import threading
    store = SimpleNamespace(dir=tmp_path)
    linked, release, reading = (threading.Event() for _ in range(3))
    link = os.link

    def publish(*args, **kwargs):
        link(*args, **kwargs)
        linked.set()
        assert release.wait(5)

    def read():
        reading.set()
        return verify(store, hashlib.sha256(b"photo").hexdigest(), 5)

    monkeypatch.setattr(os, "link", publish)
    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = pool.submit(put, store, b"photo")
        assert linked.wait(5)
        reader = pool.submit(read)
        try:
            assert reading.wait(5)
            with pytest.raises(TimeoutError):
                reader.result(timeout=0.2)
        finally:
            release.set()
        writer.result()
        p = reader.result()
    assert p.read_bytes() == b"photo"
    link(p, tmp_path / "unexpected")
    with pytest.raises(ValueError, match="write-once"):
        read()
