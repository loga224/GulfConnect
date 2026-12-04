# Test report

## Workflows

| Scenario | Verification |
|---|---|
| A. Cross-facility exchange | Authenticated enrollment and encounter/lab ingestion, reviewed link, consent, clinician retrieval, browser timeline and audit. |
| B. Identity isolation | Equal local MRNs remain isolated across facilities under loopback, private, public-looking, OID and UUID systems. |
| C. Revocation | Latest consent blocks later clinical reads, queue processing and retry. A persisted pending record was observed after restart with zero transmission attempts. |
| D. Unauthorized access | Read and mutation matrices exercise all roles. Direct clinical access, identity linking and consent changes are refused for restricted actors. |
| E. Recovery | Real loopback HTTP delivers after failure and restart. Additional coverage checks 429, 503, timeout, validation errors, receipt durability and retry limits. |

Browser coverage uses two checked-in Playwright scenarios in Edge. The workflow covers desktop and 390 px mobile. A separate 820 px tablet scenario covers read-only navigation and audit export. Local validators, APIs and queue state are used during these runs.

## Official HL7 validator

HL7 Validator CLI 7.0.9, FHIR 4.0.1, `-tx n/a`. Inputs were submitted through actual HTTP APIs. The external exports were generated from the published [FHIRForge v1.0.0 release](https://github.com/loga224/FHIRForge/releases/tag/v1.0.0).

| Bundle | Errors | Warnings |
|---|---:|---:|
| ADT A01 | 0 | 3 |
| ORM O01 | 0 | 4 |
| ORU R01 | 0 | 7 |
| Gateway-generated encounter and lab Bundle | 0 | 7 |
| **Total** | **0** | **21** |

The warnings comprised 17 narrative recommendations, 2 missing Observation performer recommendations, and 2 unavailable UCUM checks for `g/dL` and `mg/dL`. These are base R4 validation results. Terminology and regional implementation-guide conformance were not measured. Local profile checks were exercised separately against the three simulators.

Raw QA logs and validator output are kept under the ignored `runtime/` directory.

## RC3 verification additions

Tests cover ambiguous and mismatched durable receipts, a deterministic dispatch/revocation race, impossible calendar dates and adverse Bundle envelopes, independent three-facility identity after restart, and numeric range, representation and scientific notation. The two browser scenarios also check that the previous clinical view disappears on logout and stays absent when signing in as a different role in the same application instance.
