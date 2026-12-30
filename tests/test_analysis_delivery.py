"""Regression controls for blocking report persistence and interrupted delivery."""

from gradeforge.storage import Store
from tests.synth import encode, make_card, photograph


def test_photo_submission_has_no_event_loop_storage(client, monkeypatch):
    import asyncio
    observed = {}

    for method in ("claim_attempt", "load_model", "reliability", "save", "get_public"):
        def observe(*args, original=getattr(Store, method), name=method, **kwargs):
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                blocked = False
            else:
                blocked = True
            observed[name] = observed.get(name, False) or blocked
            return original(*args, **kwargs)
        monkeypatch.setattr(Store, method, observe)

    data = encode(photograph(*make_card()))
    def submit():
        response = client.post("/api/analyze", files={"front": ("photo.jpg", data, "image/jpeg")},
                               headers={"Idempotency-Key": "a"*32})
        assert response.status_code == 200
        return response.json()["id"]

    headers = {"Idempotency-Key": "a"*32}
    endpoint = "/api/analyze/result"
    assert client.get(endpoint, headers=headers).status_code == 404
    first = submit()
    assert client.get(endpoint, headers=headers).json()["id"] == first == submit()
    assert client.get(endpoint, headers={"Idempotency-Key": "b"*32}).status_code == 404
    client.cookies.clear()
    assert client.get(endpoint, headers=headers).status_code == 404
    assert observed == dict.fromkeys(("claim_attempt", "load_model", "reliability", "save", "get_public"), False)


def test_clients_reused_only_within_operation_and_role(monkeypatch):
    import pytest
    from gradeforge import evidence_backend as eb
    monkeypatch.setattr(eb, "required", lambda: True)
    calls = []
    def connect(write):
        calls.append(write)
        return object()
    monkeypatch.setattr(eb, "_connect", connect)

    def save():
        reader = eb.backend()
        writer = eb.backend(write=True)
        assert reader is not writer
        for _ in range(24):
            assert eb.backend() is reader
            assert eb.backend(write=True) is writer
        raise ValueError("aborted publication")

    with pytest.raises(ValueError, match="aborted publication"):
        eb.evidence_task(save)
    assert calls == [False, True]
    assert eb.backend() is not eb.backend()
    assert len(calls) == 4


def test_preflight_capacity_survives_slow_workers_and_releases(client, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event, Barrier
    from gradeforge.cv import pipeline

    release = Event()
    started = Barrier(3)

    def slow(*args, **kwargs):
        if not release.is_set():
            started.wait(timeout=10)
            assert release.wait(10)
        return {"ok": False, "reason": "Needs an outline."}, None

    monkeypatch.setattr(pipeline, "analyze_side", slow)

    def check():
        return client.post("/api/photo/capture-check", data={"slot": "front_full"},
                           files={"photo": ("photo.jpg", b"test", "image/jpeg")})

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(check) for _ in range(2)]
        try:
            started.wait(timeout=10)
            assert check().status_code == 429
            assert client.get("/api/health").status_code == 200
        finally:
            release.set()
        assert all(task.result().status_code == 200 for task in pending)
    assert check().status_code == 200
