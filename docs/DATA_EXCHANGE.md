# Data exchange

The gateway accepts single-Patient R4 collection Bundles and a subset of unconditional POST transaction Bundles used as ingestion envelopes. Global creation, updates and deletes through FHIR REST semantics are outside scope. Bundle references must resolve within the envelope. Patient-associated records bind to the submitted Patient. Source facility and resource versions are preserved as submitted. Conflicting content under an existing facility/resource ID is rejected atomically.

The queue sends one accepted clinical resource per local notification. The original source JSON and references remain intact. The simulated receiver persists a correlation ID and SHA-256 receipt. It does not materialize a second patient repository. The clinician reads the central repository subject to consent.

A single worker persists claims and results. Failed attempts can be requeued up to three transmission attempts, and an interrupted send is eligible for recovery at startup within that budget. The worker and receiver both check current authorization. Timeout leaves an ambiguous outcome, so retry uses the same delivery ID. The receiver deduplicates receipts per ID. This design does not promise exactly-once network delivery.
