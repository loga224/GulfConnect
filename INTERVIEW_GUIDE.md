# GulfConnect interview guide

## Five-minute live demonstration

Prepare a fresh synthetic demo database, launch the gateway, and sign in to separate browser profiles for the administrator, engineer and clinician. Keep the setup credentials off screen. Use the demo patient with Dubai and Abu Dhabi enrollments and the preloaded observation `synth-1-glucose`.

| Time | Action | Evidence to show |
|---|---|---|
| 0:00–0:50 | Open the facility registry and the two Example0001 enrollments. Link them as administrator. | Different source MRNs, one reviewed identity relationship, original provenance. |
| 0:50–1:40 | Search as the Abu Dhabi clinician, then grant Dubai-to-Abu Dhabi Observation consent and refresh the timeline. | The local record is available first. The Dubai lab appears only after consent. |
| 1:40–2:50 | Queue the observation as the Dubai engineer. Open the Malaffi-inspired simulator receipt. | Real loopback HTTP status, destination profile, delivery ID, and payload digest. |
| 2:50–4:00 | Revoke the same scope and refresh the clinician timeline. Filter the audit log for access and consent. | Subsequent access is withheld. The historical receipt still exists. |
| 4:00–5:00 | Explain the rejection and restart evidence. Open the test and performance reports. | Atomic FHIR rejection, receipt reconciliation, and the difference between service startup and cold model loading. |

Use the exact setup and user-switch sequence in the [demo walkthrough](docs/DEMO.md). If a first ingestion is part of the live demo, account for cold validation model initialization.

## Fifteen implementation questions

1. Where does the gateway derive the source facility, and at what point is it rechecked for ingestion?
2. How do scrypt password verifiers differ from the SHA-256 digests used for random bearer tokens?
3. Why does disabling and re-enabling a facility leave its prior tokens invalid?
4. How do the Bundle transaction, reference checks and duplicate detection interact on a rejected submission?
5. How does the application preserve 13.400 across storage, the API, and browser download?
6. Why does validating with a coercing model alone accept some invalid JSON primitives?
7. Why can two identical MRNs remain distinct, and how is a trusted shared identifier configured?
8. What happens to source identity and provenance when two reviewed links form a transitive group?
9. How does the consent engine select a policy version when a broad grant and a category decision coexist?
10. Where exactly does dispatch initiation occur, and what can happen when revocation commits after that point?
11. What does delivery receipt reconciliation verify before accepting historical completion?
12. How do the outbox attempt budget, timeout and retry ownership work together?
13. How does the router restrict outbound HTTP destinations and redirects?
14. Which data comes from FHIRForge, and which parts of the exchange are the gateway's responsibility?
15. What does the official R4 validator establish for the tested fixtures, and what remains outside that evidence?

## Concepts to own

Explain the separate roles of authentication, facility scope, enrolled identity and consent. Be able to trace a Bundle from raw JSON, through structural and reference validation, to SQLite and an authorized longitudinal resource. Know the difference between a browser's numeric display and lossless JSON, dispatch initiation and network transmission, and durable receipt evidence and end-to-end delivery guarantees. Understand why model initialization dominates the first submission and how the readiness state exposes it.

## Resume entry

**GulfConnect | Healthcare interoperability portfolio project** — Built and tested a local FastAPI, SQLite and React gateway for synthetic FHIR R4 exchange. Implemented facility-scoped identity, consent-controlled retrieval, auditable loopback delivery and restart reconciliation. Validated sample clinical Bundles with the official HL7 validator and verified FHIRForge export compatibility.

## GitHub description

Synthetic FHIR R4 health information exchange with facility-scoped identity, consent-based access, audited delivery, and three unofficial UAE-inspired loopback simulators.

FHIRForge v1.0.0 is an optional upstream producer that transforms supported HL7 v2 messages into FHIR R4 collection Bundles. GulfConnect runs independently and handles ingestion, authorization, identity review, consent, and exchange. The three regional simulators use GulfConnect-defined routes and rules on loopback. Actual UAE HIE integration requires separately verified contracts, onboarding, credentials, and conformance evidence. [FHIRForge v1.0.0](https://github.com/loga224/FHIRForge/releases/tag/v1.0.0) · [Regional reference mapping](docs/STANDARDS_REFERENCES.md)
