# Access control

Passwords use scrypt with random salts. Locally generated bearer tokens expire after one hour, are stored only as SHA-256 digests, and can be invalidated through logout. The console keeps tokens in memory. Login failures are rate limited by local address and account. Facility or account disabling invalidates access on subsequent authentication checks.

Administrators configure facilities, accounts, trusted identity and consent. Engineers submit and queue within their authenticated facility. Clinicians retrieve timelines for enrolled patients. Auditors read operational and audit information without write permission. Facility API clients ingest under their own facility and can retrieve a known in-scope patient. The account directory and consent history are role restricted.

Cross-facility access requires patient enrollment and the latest matching decision for patient, source, recipient, treatment purpose and resource category. Category-specific and wildcard decisions use newest-version precedence. An expired decision fails closed. Consent events are illustrative administrative changes with a durable version history. Local reads remain available under the actor's facility authorizations. There is no break-glass access.


Facility disablement revokes existing tokens. Re-enable and authenticate again to establish a fresh session. Scoped operators see their own outbox and delivered inbound records. See the [release authorization matrix](../ACCESS_CONTROL_MATRIX.md).
