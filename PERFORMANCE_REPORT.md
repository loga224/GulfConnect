# Performance report

Measured on December 4, 2026 with Windows 11 build 26300, Python 3.12.10, 8 logical processors and 7.7 GiB physical RAM. Each sequential HTTP run used a fresh SQLite database and one gateway worker. Each submitted Bundle had a Patient, Encounter, Observation, DiagnosticReport, and MedicationRequest. Each run measured forty authorized timeline reads and one loopback HTTP delivery. No other active QA workloads were running.

| Bundles | Accepted / failed | Startup ms | Idle / peak MiB | First request ms | First success from workload start ms | Warm ingest median / p95 ms | Retrieval median / p95 ms | Delivery HTTP ms | Bundles/s |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 100 / 0 | 785 | 54.1 / 1132.3 | 13266 | 13266 | 46.23 / 93.50 | 12.61 / 15.42 | 199.16 | 5.47 |
| 500 | 500 / 0 | 841 | 54.0 / 883.3 | 14641 | 14641 | 33.75 / 45.70 | 8.86 / 11.40 | 179.17 | 15.52 |
| 1000 | 1000 / 0 | 1196 | 53.9 / 835.9 | 23155 | 23155 | 39.70 / 52.75 | 19.92 / 23.66 | 220.96 | 15.58 |

Startup runs from process launch to the first health response. The ingestion workload starts after account login and synthetic consent setup. Its first-success timer includes initial validation. Only the warm ingest percentiles exclude the first request. Throughput includes the cold request and operational overhead. Delivery latency measures HTTP processing and excludes time waiting in the queue. Working set covers the actual gateway process.

## Cold-start analysis

A separate process probe measured **19.40 seconds** for importing the FHIRCraft R4 models. In that probe, initial validation of a standalone Patient took **149 ms**, and individual validation of the four other representative resource types took **3–7 ms** each. These timings isolate model import as the dominant observed cost. The probe measured per-resource validation and therefore did not time the full Bundle validation path.

The gateway keeps its validator lazy. The health response reports whether model initialization is cold, loading, ready, or failed. A lock ensures concurrent first submissions share one initialization, and the console visibly indicates validation is in progress. RC2 still has a cold cost of roughly 13–14 seconds in the three benchmark runs. The earlier 29.5-second RC1 observation and the separate 19.40-second import probe show run-to-run variation. This audit did not establish a causal improvement in model import speed.

To reproduce, run `.venv\Scripts\python.exe -m scripts.benchmark 100 500 1000` in isolation from browser and test workloads. Raw output from this run is in the ignored `runtime/rc2-strict-benchmark.json`.
