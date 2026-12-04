# Development status

**Local release candidate** · 2026-12-04

The gateway implements three independent facility credentials, authenticated R4 ingestion, patient identity review, consent-controlled retrieval, a durable local exchange queue and a responsive operations console. The simulated cross-facility workflow uses synthetic data and actual loopback HTTP.

## Verification

| Check | Observed result |
|---|---|
| Pytest | 7 passed. Covered authentication, object-level access, facility provenance, identifier trust, ambiguous and invalid submissions, decimal fidelity, consent lifecycle, all three HTTP receivers, retry, restart recovery and request limits. |
| Playwright on Microsoft Edge | Desktop and 390 px mobile workflow passed. Covered login, facility registry, identity link review, patient search, timeline, consent grant and revocation, JSON submission, file upload, delivery receipt, theme and logout. |
| Windows setup and launch | Setup generated seven scoped accounts against an isolated database. Launch served the console and local Swagger assets. Seeded medication delivery succeeded, and the observation was denied by policy. |
| HL7 Validator CLI 7.0.9, FHIR 4.0.1 | Two Bundles, zero errors and eight warnings. The warnings covered optional narratives, an Observation performer recommendation and UCUM verification with the terminology server disabled. |
| FHIRForge v1.0.0 | The synthetic ORU-R01 collection was accepted over HTTP. The gateway reported coding systems outside its local demonstration subset. |
| Dependencies | npm audit and pip-audit reported zero known vulnerabilities after updating the frontend build dependencies. |

The dependency audits and authorization tests provide local release evidence. An independent security assessment and production controls remain beyond the local candidate.

Run the versioned [HL7 validator](https://github.com/hapifhir/org.hl7.fhir.core/releases/tag/7.0.9) against the same fixtures with the following command after placing its jar at `runtime/validator.jar`.

```powershell
java -Xmx1500m -jar runtime/validator.jar fixtures/lab-bundle.json fixtures/patient-enrollment.json -version 4.0.1 -tx n/a -output runtime/fhir-validation.json
```

## Performance

Single Uvicorn worker on Windows 11 (build 26300), Python 3.12.10, 8 logical CPUs and 7.7 GiB RAM. Each run used an isolated SQLite database and sequential HTTP submissions of five-resource Bundles. Startup measures process creation through the first healthy response. Memory measures the gateway process. Retrieval values summarize 40 timeline reads. Delivery measures one HTTP attempt per run and excludes queue wait time. Throughput includes the first validation in each run.

| Bundles | Startup (s) | Idle / peak (MiB) | First ingest (s) | Ingest median / p95 (ms) | Retrieval median / p95 (ms) | Delivery HTTP (ms) | Bundles/s |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 1.52 | 53.9 / 870.7 | 25.28 | 36.99 / 110.82 | 9.05 / 22.42 | 351.17 | 3.36 |
| 500 | 1.86 | 53.8 / 827.6 | 22.63 | 40.75 / 134.77 | 13.71 / 38.00 | 213.41 | 9.87 |
| 1000 | 1.95 | 53.5 / 1014.3 | 29.53 | 43.54 / 106.76 | 18.63 / 20.92 | 228.36 | 12.27 |

R4 validation models load on first ingest. That first request accounts for the gap between launch and ingestion readiness, and it took 22.6 to 29.5 seconds in these runs. The measurements reflect single-client synthetic traffic on one workstation.

[Standards and applicability](docs/STANDARDS_REFERENCES.md) · [Demo walkthrough](docs/DEMO.md) · [Known limitations](docs/LIMITATIONS.md)
