# GulfConnect v1.0.0 — Healthcare Information Exchange Gateway

GulfConnect is a local synthetic-data portfolio application demonstrating healthcare interoperability workflows relevant to the UAE.

## Release highlights

- FHIR R4 Bundle ingestion, structural and reference validation, atomic rejection, and clinical decimal fidelity.
- Facility authentication, backend role authorization, and facility-scoped patient identifiers.
- Reviewed patient cross-references and consent-controlled cross-facility retrieval with source provenance.
- Three unofficial NABIDH-, Malaffi-, and Riayati-inspired simulators with genuine loopback HTTP delivery.
- Auditable delivery attempts, digest-checked receipts, bounded retries, and recovery of interrupted or ambiguous send states.
- A responsive management console with clinical timelines, routing, validation, audit logs, and JSON exports.
- Compatibility with representative FHIRForge v1.0.0 ADT A01, ORM O01, and ORU R01 collection Bundles.

## Verification

The application candidate passed 26 backend cases and two Playwright scenarios. Official HL7 Validator CLI 7.0.9 reported zero base R4 errors and 21 warnings across four representative Bundles. Runtime terminology verification was limited. [Acceptance evidence](../FINAL_ACCEPTANCE_REPORT.md)

All 1,600 benchmark Bundles were accepted across three isolated workloads. In the 1,000-Bundle run, the median warm ingestion latency was 37.4 ms, median retrieval latency was 15.1 ms, and the first ingestion took 23.3 seconds. The tests ran on Windows 11 with an Intel Core i3-12100 and 7.7 GiB usable RAM. [Performance report](../PERFORMANCE_REPORT.md)

## Scope

Single-worker, local, synthetic operation. The simulators define illustrative rules. They provide no live HIE connectivity or official certification. Terminology and implementation-guide conformance remain outside the verified scope. Consent revocation blocks future unauthorized operation and cannot recall already transmitted data. [Known limits](LIMITATIONS.md)

[Get started](../README.md#windows-quick-start) · [Demo](DEMO.md) · [MIT license](../LICENSE)
