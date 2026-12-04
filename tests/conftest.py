import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

import httpx
import pytest

from gateway.db import ROOT
from gateway.demo import setup


class DemoCredentials(dict):
    def __repr__(self):
        return "<temporary synthetic demo credentials>"


@pytest.fixture
def demo(tmp_path, monkeypatch):
    location = tmp_path / "demo.sqlite3"
    monkeypatch.setenv("GULFCONNECT_DB", str(location))
    return DemoCredentials(setup())


@contextmanager
def serve(demo):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, GULFCONNECT_PORT=str(port))
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "gateway.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--no-proxy-headers",
        ],
        cwd=ROOT,
        env=env,
    )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=60
        ) as client:
            for _ in range(450):
                try:
                    if client.get("/api/health").status_code == 200:
                        break
                except httpx.TransportError:
                    time.sleep(0.05)
            else:
                pytest.fail("Gateway did not start")
            yield client, demo
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture
def live(demo):
    with serve(demo) as gateway:
        yield gateway
