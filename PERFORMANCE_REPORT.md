# Performance report

Measured on December 4, 2026 with Windows 11 build 26300, Python 3.12.10, an Intel Core i3-12100 with four physical cores and eight logical processors, and 7.7 GiB usable RAM. Each sequential HTTP run used a fresh SQLite database and one gateway worker. Each Bundle had a Patient, Encounter, Observation, DiagnosticReport, and MedicationRequest. Each run measured forty authorized timeline reads and one loopback HTTP delivery. The workloads ran separately from browser and regression tests.

| Bundles | Accepted / failed | Startup ms | Idle / peak MiB | First request ms | First success from workload start ms | Warm ingest median / p95 ms | Retrieval median / p95 ms | Delivery HTTP ms | Bundles/s |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 100 / 0 | 785 | 54.1 / 1132.3 | 13266 | 13266 | 46.23 / 93.50 | 12.61 / 15.42 | 199.16 | 5.47 |
| 500 | 500 / 0 | 841 | 54.0 / 883.3 | 14641 | 14641 | 33.75 / 45.70 | 8.86 / 11.40 | 179.17 | 15.52 |
| 1000 | 1000 / 0 | 1196 | 53.9 / 835.9 | 23155 | 23155 | 39.70 / 52.75 | 19.92 / 23.66 | 220.96 | 15.58 |

Startup runs from process launch to the first health response. The ingestion workload starts after account login and synthetic consent setup. Its first-success timer includes initial validation. The warm ingest percentiles exclude the first request. Throughput includes the cold request and operational overhead. Delivery latency measures HTTP processing and excludes time waiting in the queue. Working set covers the gateway process.

## Cold-start analysis

A separate process probe measured **19.40 seconds** for importing the FHIRCraft R4 models. The first validation of a standalone Patient took **149 ms**, and individual validation of four other representative resource types took **3–7 ms** each. This identifies model import as the dominant observed cost. The probe measured per-resource validation, so it did not time the full Bundle validation path.

Models load on demand. The health response reports whether initialization is cold, loading, ready, or failed. Concurrent first submissions share one model initialization, and the console indicates when validation is in progress. First ingestion took **13.3 to 23.2 seconds** in these runs. The earlier 29.5-second RC1 observation and the separate 19.40-second import probe show run-to-run variation. The audit did not establish a causal improvement in model import speed.

Reproduce with `.venv\Scripts\python.exe -m scripts.benchmark 100 500 1000` while browser and regression tests are idle. Raw output is in `runtime/rc2-strict-benchmark.json`.

## RC3 rerun

The same isolated Windows workstation and workload were used after the receipt and timestamp corrections. Idle working set was 53.7 to 54.0 MiB. First-success timing tracked the first request within 0.3 ms. Delivery HTTP processing was 178.60, 347.93 and 213.60 ms for the 100-, 500- and 1,000-Bundle runs respectively.

| Bundles | Accepted / rejected | Startup ms | First ingest ms | Warm ingest median / p95 ms | Retrieval median / p95 ms | Bundles/s | Peak MiB |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 100 / 0 | 745 | 14245 | 37.98 / 55.63 | 7.90 / 8.93 | 5.40 | 1065.4 |
| 500 | 500 / 0 | 1228 | 12813 | 35.42 / 65.32 | 14.00 / 20.57 | 15.37 | 1001.7 |
| 1000 | 1000 / 0 | 1662 | 23350 | 37.44 / 48.09 | 15.05 / 20.28 | 16.18 | 875.9 |

All cold requests completed. The service health and the validator lifecycle remain distinct. The console shows submission in progress during initialization. The measured spread does not establish a speed improvement in model loading. Raw output is in `runtime/rc3-benchmark.json`.
