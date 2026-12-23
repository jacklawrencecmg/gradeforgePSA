from types import SimpleNamespace
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from gradeforge import ordinal_api

@pytest.mark.parametrize("user,status",[(None,401),({"is_admin":False},403)])
def test_ordinal_routes_require_admin(monkeypatch,user,status):
    monkeypatch.setattr(ordinal_api,"OrdinalRegistry",lambda ds:object())
    app=FastAPI()
    ordinal_api.register(app,object(),SimpleNamespace(from_request=lambda r:user))
    client=TestClient(app)
    assert client.get("/api/admin/ordinal/summary").status_code==status
    assert client.post("/api/admin/ordinal/snapshots").status_code==status

@pytest.mark.parametrize("origin",[None,"https://evil.example"])
def test_ordinal_mutation_requires_origin(monkeypatch,origin):
    monkeypatch.setattr(ordinal_api,"OrdinalRegistry",lambda ds:object())
    app=FastAPI()
    ordinal_api.register(app,object(),SimpleNamespace(from_request=lambda r:{"is_admin":True}))
    client=TestClient(app)
    assert client.post("/api/admin/ordinal/snapshots",headers={"origin":origin} if origin else {}).status_code==403

def test_no_account_service_denies_access(monkeypatch):
    monkeypatch.setattr(ordinal_api,"OrdinalRegistry",lambda ds:object())
    app=FastAPI()
    ordinal_api.register(app,object(),None)
    assert TestClient(app).get("/api/admin/ordinal/summary").status_code==401
