# Architecture

The FastAPI modular monolith serves the React console and uses SQLite with foreign keys, parameterized queries and explicit transactions. Python 3.12, fhircraft R4, Pydantic, simplejson and HTTPX handle validation, decimal-preserving storage and delivery. The in-process queue worker contacts the same Uvicorn instance through loopback HTTP. Launch one worker per database.

```mermaid
flowchart LR
    UI[React console] --> API[FastAPI]
    A[Facility API client] --> API
    API --> I[Bundle validation and identity]
    API --> P[Consent and access policy]
    API --> D[(SQLite)]
    I --> D
    P --> D
    D --> W[Delivery worker]
    W -->|Authenticated loopback HTTP| S[Regional simulators]
    S --> P
    S --> D
```

```mermaid
sequenceDiagram
    participant A as Source facility
    participant G as GulfConnect
    participant R as Reviewer
    participant B as Recipient clinician
    A->>G: Submit authenticated R4 Bundle
    G->>G: Validate, resolve identity and store atomically
    R->>G: Approve identity cross-reference
    B->>G: Search and request timeline
    G-->>B: Audit denial and omit withheld records
    R->>G: Record purpose-bound consent
    B->>G: Request timeline
    G-->>B: Audit decision and return permitted records with provenance
```
