import sqlite3
from contextlib import contextmanager
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from gradeforge import duplicate_admin, duplicate_review

@pytest.fixture
def setup(tmp_path):
    class Store:
        @contextmanager
        def _conn(self):
            with sqlite3.connect(tmp_path/"db.sqlite") as c:
                c.row_factory=sqlite3.Row
                yield c
        def image_path(self,aid,side):return None
    class Accounts:
        def from_request(self,request):
            uid=request.headers.get("x-fixture-user")
            return {"id":uid,"is_admin":uid!="nonadmin"} if uid else None
    store=Store()
    with store._conn() as c:
        duplicate_review.initialize(c)
        key=duplicate_review.open_case(c,"a","b","reporter",{"side":"front"})
    app=FastAPI()
    duplicate_admin.register(app,store,Accounts())
    return TestClient(app),key

@pytest.mark.parametrize("user,code",[(None,401),("nonadmin",403)])
def test_access(setup,user,code):
    client,key=setup
    headers={"x-fixture-user":user} if user else {}
    for suffix in ("","/"+key,"/"+key+"/image/reference"):
        assert client.get("/api/admin/duplicates"+suffix,headers=headers).status_code==code

def test_review(setup):
    client,key=setup
    url="/api/admin/duplicates/"+key
    headers={"x-fixture-user":"reviewer","origin":"http://testserver"}
    assert client.get(url,headers=headers).json()["quarantine"]=={"a":True,"b":True}
    assert client.get(url+"/image/reference",headers=headers).status_code==404
    body={"decision":"unresolved","reason":"insufficient evidence"}
    assert client.post(url+"/review",json=body,headers={"x-fixture-user":"reviewer"}).status_code==403
    assert client.post(url+"/review",json=body,headers=dict(headers,**{"x-fixture-user":"reporter"})).status_code==422
    assert client.post(url+"/review",json={"decision":"distinct","reason":"fixture"},headers=headers).status_code==404
    assert client.post(url+"/review",json=body,headers=headers).status_code==200
    assert client.post(url+"/review",json=body,headers=headers).status_code==422
    assert client.get(url,headers=headers).json()["quarantine"]=={"a":True,"b":True}
