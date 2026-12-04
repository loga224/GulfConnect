import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from tempfile import TemporaryDirectory, TemporaryFile

import httpx
import psutil

from gateway.db import ROOT
from gateway.demo import setup


@contextmanager
def instance():
    with TemporaryDirectory(prefix="gulfconnect-") as folder:
        prior = os.environ.get("GULFCONNECT_DB")
        os.environ["GULFCONNECT_DB"] = os.path.join(folder, "isolated.sqlite3")
        try:
            credentials = setup()
        finally:
            if prior is None:
                os.environ.pop("GULFCONNECT_DB")
            else:
                os.environ["GULFCONNECT_DB"] = prior
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = dict(
            os.environ,
            GULFCONNECT_DB=os.path.join(folder, "isolated.sqlite3"),
            GULFCONNECT_PORT=str(port),
        )
        url = f"http://127.0.0.1:{port}"
        with TemporaryFile(mode="w+b") as log:
            start = time.perf_counter()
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
                    "--no-access-log",
                ],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=log,
            )
            try:
                with httpx.Client(base_url=url, trust_env=False, timeout=60) as client:
                    while time.perf_counter() - start < 90 and process.poll() is None:
                        try:
                            if client.get("/api/health").status_code == 200:
                                break
                        except httpx.TransportError:
                            time.sleep(0.05)
                    else:
                        log.seek(0)
                        detail = log.read().decode(errors="replace")
                        raise RuntimeError(
                            f"Gateway readiness failed (exit {process.poll()}): {detail}"
                        )
                    workers = psutil.Process(process.pid).children(recursive=True)
                    service = workers[-1] if workers else psutil.Process(process.pid)
                    yield (
                        service,
                        client,
                        credentials,
                        url,
                        (time.perf_counter() - start) * 1000,
                    )
            finally:
                workers = (
                    psutil.Process(process.pid).children(recursive=True)
                    if process.poll() is None
                    else []
                )
                for worker in workers:
                    try:
                        worker.terminate()
                    except psutil.NoSuchProcess:
                        pass
                process.terminate()
                process.wait(timeout=10)
                psutil.wait_procs(workers, timeout=5)
