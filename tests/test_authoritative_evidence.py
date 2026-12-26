import sqlite3
from types import SimpleNamespace
import pytest
from gradeforge.evidence_manifest import seal_images,inventory,verify_images,original_object

@pytest.fixture
def sealed(tmp_path):
    store=SimpleNamespace(dir=tmp_path)
    folder=tmp_path/"originals"/"abc"
    folder.mkdir(parents=True)
    (folder/"front_primary.bin").write_bytes(b"front")
    (folder/"back_primary.bin").write_bytes(b"back")
    with sqlite3.connect(tmp_path/"db.sqlite") as c:
        expected=inventory(store,"abc")
        seal_images(c,store,"abc",expected)
        yield c,store,folder,expected

@pytest.mark.parametrize("mutation",["delete","replace","extra"])
def test_staging_not_authoritative(sealed,mutation):
    c,store,folder,expected=sealed
    p=folder/"front_primary.bin"
    if mutation=="delete":p.unlink()
    elif mutation=="replace":p.write_bytes(b"substitute")
    else:(folder/"extra.bin").write_bytes(b"extra")
    assert verify_images(c,store,"abc")==expected
    assert original_object(c,store,"abc","front_primary.bin").read_bytes()==b"front"

def test_no_fallback_to_staging(sealed):
    c,store,folder,expected=sealed
    p=original_object(c,store,"abc","front_primary.bin")
    p.unlink()
    assert (folder/"front_primary.bin").exists()
    with pytest.raises((OSError,ValueError)):original_object(c,store,"abc","front_primary.bin")

def test_unsealed_rejected(sealed):
    c,store,folder,expected=sealed
    with pytest.raises(ValueError):original_object(c,store,"other","front_primary.bin")

def test_unknown_slot(sealed):
    c,store,folder,expected=sealed
    assert original_object(c,store,"abc","front_macro1.bin") is None
