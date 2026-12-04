# Changelog

## 0.1.0-rc.3

- Verify durable receipt evidence before reconciling sender state and prevent a confirmed receipt from causing a repeat send.
- Reject impossible calendar dates in supported FHIR temporal fields before persistence.
- Expand adversarial acceptance checks and add the technical interview guide.

## 0.1.0-rc.2

- Invalidate facility sessions on disablement and recheck clinical sessions at the database boundary.
- Enforce consent at queue, retry, send and receipt boundaries. Scope inbound operational metadata to completed deliveries.
- Confirm payload digests, reconcile interrupted receipts and cover 429, 503 and bounded retry.
- Preserve fixed-point clinical quantities across the API and resource download, and reject incorrectly quoted numeric primitives.
- Expand role, identity, clinical integrity and browser regression coverage and add release audit reports.

## 0.1.0 — Local candidate

- Added a synthetic facility registry and facility-scoped authentication.
- Added R4 Bundle ingestion, patient identity review and governed longitudinal retrieval.
- Added loopback regional simulators, durable receipts, retry controls and audit reporting.
- Added a React console, Windows setup, fixture generation and verification workflows.
