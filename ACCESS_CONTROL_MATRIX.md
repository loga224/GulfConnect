# Access control matrix

✓ denotes the operation is available subject to the stated scope. A dash indicates rejection or an unavailable resource. An invalid session returns 401. Forbidden roles return 403. Unavailable patient or retry IDs return 404 in scoped lookup paths.

| Operation | System admin | Engineer | Clinician | Auditor | Facility API client |
|---|---|---|---|---|---|
| Current session, logout, facility directory | ✓ | ✓ | ✓ | ✓ | ✓ |
| Facility, shared authority, and account changes | ✓ | — | — | — | — |
| Account directory | ✓ | — | — | — | — |
| Submit Bundle | — | Own facility | — | — | Own facility |
| Generate synthetic Bundle | — | Own facility | — | — | — |
| Submission list | Global | Own facility | — | Global or bound facility | — |
| Patient search | Global | Own local demographics and identifiers | Own local demographics and identifiers | — | — |
| Patient identity detail | Global | Own identities only | — | — | — |
| Candidate links and identity linking | ✓ | — | — | — | — |
| Timeline and returned resource JSON | — | — | Enrolled + policy | — | Enrolled + policy |
| Consent history | Global | — | — | Global or participating bound facility | — |
| Consent creation, replacement and revocation | ✓ | — | — | — | — |
| Profile configuration and route rules | ✓ | Read profiles and own rules | — | Read profiles and permitted rules | — |
| Queue delivery | — | Own resource + destination policy | — | — | — |
| Inspect deliveries and dashboard | Global | Own outbox + delivered inbox | — | Global or corresponding bound scope | — |
| Retry delivery | Global subject to source actor and policy | Own outbox subject to policy | — | — | — |
| Inspect and export audit | Global | — | — | Global or bound facility | — |

Public endpoints are health, OpenAPI, and login. A separate ephemeral simulator credential is required for receiver endpoints. Grants apply to complete authorized resources, including any identifiers present within them. Historical receipts remain operational records after revocation. Failed and denied deliveries are visible to their source and authorized administrators or auditors, with no inbound visibility for an unrelated recipient facility.

The read matrix and mutation-denial matrix are exercised in `tests/test_release_audit.py`. Context and condition checks are exercised by the retrieval, consent, and delivery scenarios.

A retry can reconcile an already committed matching receipt for an authorized operator. This records a historical outcome and does not initiate transmission. A mismatched receipt remains failed for review.
