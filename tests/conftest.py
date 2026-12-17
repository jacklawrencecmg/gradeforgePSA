"""Test configuration: override paywall for general API tests."""
import pytest
from fastapi.testclient import TestClient

from gradeforge.app import create_app
from gradeforge.config import Settings


@pytest.fixture()
def client(tmp_path):
    """Provides a TestClient with paywall disabled so tests can run unauthenticated."""
    return TestClient(create_app(tmp_path, Settings(paywall=False)))


@pytest.fixture(scope="module")
def app_url(tmp_path_factory):
    """Real app for browser regressions, with an isolated store and an ephemeral loopback port."""
    import socket
    import threading
    import time
    import uvicorn

    app = create_app(tmp_path_factory.mktemp("browser-store"), Settings(paywall=False))
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", ws="none"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    pytest.fail("Test API did not start")
                time.sleep(.02)
            yield f"http://127.0.0.1:{sock.getsockname()[1]}/app"
        finally:
            server.should_exit = True
            thread.join(timeout=10)
