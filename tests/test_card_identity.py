import sqlite3
import pytest
from PIL import Image
from gradeforge import card_identity as identity
from gradeforge import ordinal_leakage as ledger

@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as c:
        identity.initialize(c)
        ledger.initialize(c)
        yield c

def test_rotated_image_fingerprints(tmp_path):
    im=Image.new("L",(90,120))
    im.putdata([(x*3+y*7)%256 for y in range(120) for x in range(90)])
    a=tmp_path/"a.png";b=tmp_path/"b.png"
    im.save(a);im.rotate(90,expand=True).save(b)
    assert set(identity.fingerprints(a))==set(identity.fingerprints(b))

@pytest.mark.parametrize("distance,expected",[(0,True),(4,True),(5,False),(64,False)])
def test_hamming_boundary(distance,expected):
    assert identity.similar("0",format((1<<distance)-1,"x")) is expected

def test_duplicate_screen(db):
    identity.screen(db,"a","a1","front",["0000000000000000"])
    with pytest.raises(ValueError,match="Potential duplicate"):
        identity.screen(db,"b","b1","front",["0000000000000001"])
    identity.screen(db,"a","a2","front",["0000000000000001"])

def test_cert_history(db):
    identity.reserve_cert(db,"a","01234567")
    identity.reserve_cert(db,"a","12345678")
    with pytest.raises(ValueError):
        identity.reserve_cert(db,"b","1234567")
    with pytest.raises(ValueError):
        identity.reserve_cert(db,"b","12345678")

@pytest.mark.parametrize("cert",["abc","123","1234567890123"])
def test_invalid_cert(db,cert):
    with pytest.raises(ValueError):identity.reserve_cert(db,"a",cert)

@pytest.mark.parametrize("first,second",[("binary:v1","ordinal-v2"),("ordinal-v1","binary:v2"),("prospective:p1","binary:v2")])
def test_cross_registry_leakage(db,first,second):
    rows=[dict(card_uid="a",analysis_id="b",group_key="c")]
    ledger.reserve(db,rows,"validation",first)
    with pytest.raises(ValueError):ledger.reserve(db,rows,"development",second)
