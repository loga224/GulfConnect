import argparse
import json
import platform
import statistics
import time

import psutil

from gateway.clinical import canonical
from gateway.demo import bundle
from scripts.harness import instance


def authorize(client, credentials, username):
    result = client.post(
        "/api/login", json={"username": username, "password": credentials[username]}
    )
    result.raise_for_status()
    return {"Authorization": "Bearer " + result.json()["token"]}


def percentile(samples):
    values = sorted(samples)
    return {
        "median_ms": round(statistics.median(values), 2),
        "p95_ms": round(values[int(0.95 * (len(values) - 1))], 2),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sizes", type=int, nargs="*", default=[100, 500, 1000])
    args = parser.parse_args()
    results = []
    for size in args.sizes:
        with instance() as (child, client, credentials, _, startup):
            process = psutil.Process(child.pid)
            idle = process.memory_info().rss
            admin = authorize(client, credentials, "administrator")
            engineer = authorize(client, credentials, "engineer-dubai")
            clinician = authorize(client, credentials, "clinician-abudhabi")
            patients = client.get("/api/patients?q=Example0001", headers=admin).json()
            source, target = patients[0]["id"], patients[1]["id"]
            client.post(
                "/api/identity-links",
                headers=admin,
                json={
                    "source": source,
                    "target": target,
                    "reason": "Synthetic benchmark link",
                },
            ).raise_for_status()
            client.post(
                "/api/consents",
                headers=admin,
                json={
                    "patient": target,
                    "source": "dubai",
                    "recipient": "abudhabi",
                    "category": "*",
                    "state": "permitted",
                },
            ).raise_for_status()
            if size < 2:
                parser.error("Each workload must contain at least two Bundles")
            ingest, reads, maximum = [], [], idle
            failed = 0
            first_success = None
            first_request_ms = None
            started = time.perf_counter()
            for index in range(10000, 10000 + size):
                content = canonical(bundle(index)).encode()
                before = time.perf_counter()
                response = client.post(
                    "/api/submissions", content=content, headers=engineer
                )
                finished = time.perf_counter()
                if first_request_ms is None:
                    first_request_ms = (finished - before) * 1000
                if response.is_success and response.json().get("status") == "accepted":
                    if first_success is None:
                        first_success = (finished - started) * 1000
                    ingest.append((finished - before) * 1000)
                else:
                    failed += 1
                maximum = max(maximum, process.memory_info().rss)
            throughput = len(ingest) / (time.perf_counter() - started)
            for _ in range(40):
                before = time.perf_counter()
                response = client.get(
                    f"/api/patients/{target}/records", headers=clinician
                )
                response.raise_for_status()
                assert any(r["facility"] == "dubai" for r in response.json())
                reads.append((time.perf_counter() - before) * 1000)
            response = client.post(
                "/api/deliveries",
                headers=engineer,
                json={
                    "recipient": "abudhabi",
                    "type": "Observation",
                    "resource": "synth-1-glucose",
                },
            )
            response.raise_for_status()
            key = response.json()["id"]
            for _ in range(50):
                row = next(
                    r
                    for r in client.get("/api/deliveries", headers=admin).json()
                    if r["id"] == key
                )
                if row["status"] == "delivered":
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError(row)
            memory = process.memory_info()
            results.append(
                {
                    "bundles": size,
                    "startup_ms": round(startup, 2),
                    "idle_working_set_mib": round(idle / 2**20, 2),
                    "peak_working_set_mib": round(
                        max(getattr(memory, "peak_wset", 0), memory.rss, maximum)
                        / 2**20,
                        2,
                    ),
                    "accepted": len(ingest),
                    "failed": failed,
                    "first_success_after_workload_start_ms": round(first_success, 2)
                    if first_success is not None
                    else None,
                    "first_ingest_ms": round(first_request_ms, 2),
                    "warm_ingest": percentile(ingest[1:]) if len(ingest) > 1 else None,
                    "retrieval": percentile(reads),
                    "delivery_http_ms": round(row["latency"], 2),
                    "submissions_per_sec": round(throughput, 2),
                }
            )
    print(
        json.dumps(
            {
                "os": platform.platform(),
                "python": platform.python_version(),
                "logical_cpus": psutil.cpu_count(),
                "ram_gib": round(psutil.virtual_memory().total / 2**30, 1),
                "workloads": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
