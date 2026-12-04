# GulfConnect

A local healthcare information exchange gateway for demonstrating secure, cross-facility clinical workflows with synthetic FHIR R4 data. Built as a UAE-focused healthcare interoperability portfolio project.

## The problem

A clinician at one facility may need clinical information held by another. The same patient can have different local identifiers, and matching an identity does not authorize access to that patient's records. GulfConnect models those as separate decisions, preserves record provenance, and shows how consent, routing, and delivery affect the exchange.

## What it demonstrates

- Authenticated FHIR R4 Bundle intake with validation, duplicate detection, and atomic rejection.
- Facility-scoped patient identity, reviewed cross-references, and source-attributed clinical timelines.
- Backend role enforcement, versioned consent, and audited access decisions.
- Durable loopback delivery with regional routing, bounded retry, and receipt reconciliation.
- A responsive React console with validation results, routing, audit exports, and lossless clinical JSON downloads.

![GulfConnect exchange overview](docs/screenshots/01-overview.png)

## Architecture

```mermaid
flowchart LR
    UI[React and TypeScript console] --> API[FastAPI gateway]
    Source[Facility API client] --> API
    API --> FHIR[FHIR R4 validation and identity]
    API --> Policy[Consent and access policy]
    FHIR --> DB[(SQLite)]
    Policy --> DB
    DB --> Worker[Delivery worker]
    Worker -->|Authenticated loopback HTTP| Sims[Unofficial regional simulators]
    Sims --> Policy
    Sims --> DB
```

The modular monolith uses Python 3.12, FastAPI, Pydantic, FHIRCraft R4, SQLite, HTTPX and Uvicorn. The frontend uses React, TypeScript and Vite. Pytest and Playwright exercise the API and browser workflows. [Architecture details](docs/ARCHITECTURE.md)

## Cross-facility workflow

```mermaid
sequenceDiagram
    participant D as Dubai facility
    participant G as GulfConnect
    participant R as Identity and consent reviewer
    participant A as Abu Dhabi clinician
    participant S as Local simulator
    D->>G: Submit authenticated R4 Bundle
    R->>G: Review and link the two local enrollments
    A->>G: Request clinical timeline
    G-->>A: Withhold cross-facility records
    R->>G: Grant scoped consent
    A->>G: Request timeline again
    G-->>A: Return permitted records with source attribution
    D->>G: An authorized engineer queues delivery
    G->>S: Recheck policy and send over loopback HTTP
    S-->>G: Persist verified receipt
    R->>G: Revoke consent
    G-->>A: Withhold records on subsequent requests
```

Accounts use salted scrypt password verifiers and expiring bearer sessions. The API derives facility ownership from the authenticated principal. Local patient identifiers are scoped by facility and assigning system. Shared identities require explicit trust configuration or a reviewed link. Consent is evaluated for the patient, source, recipient, purpose, category, and validity period. The gateway checks delivery policy again at dispatch and before recording a receiver receipt. Revocation cannot recall data already transmitted. [Access model](ACCESS_CONTROL_MATRIX.md) · [Patient identity](docs/PATIENT_IDENTITY.md) · [Delivery boundaries](docs/DATA_EXCHANGE.md)

![Source-attributed clinical records](docs/screenshots/05-shared-records.png)

## UAE interoperability context

| Unofficial simulator | Inspiration | GulfConnect demonstration rule |
|---|---|---|
| NABIDH-inspired | Dubai | Checks the Encounter period for supported encounter deliveries. |
| Malaffi-inspired | Abu Dhabi | Checks for populated LOINC coding in supported lab resources. |
| Riayati-inspired | UAE national exchange | Checks source metadata for supported resources. |

All three are local loopback receivers. Their rules and routes are illustrative GulfConnect policies. The portfolio does not connect to live UAE healthcare networks or claim official certification, regulatory compliance, terminology completeness, or implementation-guide conformance. [Official references and applicability](docs/STANDARDS_REFERENCES.md) · [Simulator rules](docs/REGIONAL_PROFILES.md)

![Regional simulator configuration](docs/screenshots/09-regional-simulators.png)

## Windows quick start

Install Python 3.12, Node.js 22.12 or newer, and Git. From the repository root in PowerShell:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\launch.ps1
```

Setup generates passwords for the local demo accounts and prints them once. Save them privately. Open **http://127.0.0.1:8765/**. Use `administrator` for facility, identity and consent configuration, `engineer-dubai` for submission and delivery, `clinician-abudhabi` for clinical retrieval, and `auditor` for read-only audit review. Facility clients authenticate as `api-dubai`, `api-abudhabi`, and `api-north`.

[Five-minute demo and interview guide](INTERVIEW_GUIDE.md) · [Repeatable demo steps](docs/DEMO.md) · [API guide](docs/API.md) · [Postman collection](postman/GulfConnect.postman_collection.json)

Interactive Swagger is served locally at `/docs` and the schema at `/openapi.json`.

## FHIRForge integration

FHIRForge v1.0.0 is an optional upstream producer for supported HL7 v2 messages. GulfConnect independently accepts the resulting single-patient R4 collection Bundles. Verified examples cover ADT A01, ORM O01 and ORU R01. [Integration walkthrough](docs/FHIRFORGE_INTEGRATION.md)

## Verified results

- **26 pytest cases** and **two Playwright scenarios**.
- **Zero base FHIR R4 errors** across four representative Bundles, with **21 documented validator warnings**.
- **Three functional regional demonstration simulators** exercised over genuine loopback HTTP.
- **1,600 accepted benchmark Bundles** across isolated runs of 100, 500 and 1,000. At 1,000 Bundles, median warm ingestion was **37.4 ms**, median retrieval **15.1 ms**, and first ingestion **23.3 s**.

Measurements were taken on Windows 11 with Python 3.12.10, an Intel Core i3-12100, and 7.7 GiB usable RAM. Each run used one worker and a fresh SQLite database. First ingestion includes lazy model initialization. [Performance methodology](PERFORMANCE_REPORT.md) · [Final acceptance](FINAL_ACCEPTANCE_REPORT.md)

```powershell
.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend exec -- playwright install chromium
.venv\Scripts\python.exe -m scripts.browser
npm.cmd --prefix frontend run build
```

## Security and limits

This single-worker demo is designed for a trusted workstation and synthetic data. Tokens are held in browser memory, outbound destinations are fixed loopback routes, and identity links alone grant no access to clinical records. Full terminology services, clinical correction, identity unlinking, production security assurance, and exactly-once network delivery are outside scope. [Security review](SECURITY_REVIEW.md) · [Known limits](docs/LIMITATIONS.md)

[All screenshots](docs/screenshots/README.md) · [Release notes](docs/RELEASE-v1.0.0.md) · [MIT license](LICENSE)
