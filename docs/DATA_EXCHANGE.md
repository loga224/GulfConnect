# Data exchange

The gateway accepts single-Patient R4 collection Bundles and a subset of unconditional POST transaction Bundles used as ingestion envelopes. Global creation, updates and deletes through FHIR REST semantics are outside scope. Bundle references must resolve within the envelope. Patient-associated records bind to the submitted Patient. Source facility and resource versions are preserved as submitted. Conflicting content under an existing facility/resource ID is rejected atomically.

The queue sends one accepted clinical resource per local notification. The original source JSON and references remain intact. The simulated receiver persists a correlation ID and SHA-256 receipt. It does not materialize a second patient repository. The clinician reads the central repository subject to consent.

A single worker persists claims and results. Failed attempts can be requeued up to three transmission attempts, and an interrupted send is eligible for recovery at startup within that budget. The worker and receiver both check current authorization. Timeout leaves an ambiguous outcome, so retry uses the same delivery ID. The receiver deduplicates receipts per ID. This design does not promise exactly-once network delivery.


Release audit controls check current consent when queuing and retrying, before the worker transmits, and when the receiver accepts. The receiver commits the consent decision and receipt in one transaction. Revocation can block a pending send or an uncommitted receipt. It cannot retract network bytes or an already committed receipt. On restart, a committed receipt reconciles an interrupted sender without replaying it. The three-attempt network budget otherwise applies across restarts.

The failure-mode choices include HTTP 429 and 503 as well as timeout. Both HTTP failures become visible failed deliveries and require a manual retry. Receipts represent the exact canonical R4 resource body, with request-source provenance retained by the gateway.

## Dispatch and reconciliation in RC3

The sender claims an allowed pending row inside a write transaction. That claim is the authorization and dispatch-initiation boundary. The first network byte can follow the commit. The receiver independently checks the policy before committing a receipt, so an in-flight payload can reach the receiver boundary and still be refused. Previously accepted data cannot be recalled.

Recovery and retry verify the committed receipt's delivery association, stored profile, payload digest and a nonzero attempt count. Matching evidence can settle an interrupted or ambiguous sender record without a repeat send. Conflicting evidence is retained for review and cannot promote a delivery. Only a matching durable receiver receipt establishes completion.
