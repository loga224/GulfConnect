# Security review

GulfConnect is a loopback-only synthetic-data demonstration. Verification used temporary local databases and generated credentials.

- **Authentication** uses salted scrypt verifiers, SHA-256 bearer-token digests, one-hour sessions, logout invalidation and login throttling. Disabling a facility removes its sessions. Permission updates invalidate the affected account's sessions. Clinical writes and timeline reads recheck the session inside their database transaction.
- **Authorization** uses backend role and object checks. A submitted Bundle cannot choose its source facility. Facility searches use local display data. Scoped delivery monitoring shows the source outbox and only completed inbound deliveries. Audit export follows the authenticated auditor or admin API response.
- **Data handling** uses bounded request streams and parameterized queries. Clinical JSON renders as text. Resource downloads use the exact persisted JSON representation. The application has a same-origin default, a restrictive CSP and no cookie-based application session.
- **Routing** uses a configured local server port, literal IPv4 loopback, fixed profile paths, disabled redirects and disabled proxy environment handling. There is no user-supplied destination URL field. A sender's claim and a receiver's acceptance are separate checks. The receiver checks current consent and persists its receipt in the same database transaction.
- **Evidence hygiene** excludes databases, build artifacts, package installs, and secrets from Git. Playwright traces are off by default, and temporary pytest credential fixtures have a redacted representation. The tracked-file pattern scan and dependency audits reported no matches or findings in their inspected inputs.

The receiver cannot recall data already transmitted or accepted. Authorization is evaluated for each complete resource, including references or narratives stored in that resource. This release uses one worker and ordinary SQLite audit records. External penetration testing, tamper-evident auditing, full clinical redaction, production TLS and compliance certification are outside scope.

## RC3 boundary evidence

For a valid session, source facility, identity, and consent remain separate checks. A revoked grant before the transactional sender claim produced no outbound transport call. In the controlled in-flight case, the synthetic request body reached the ASGI receiver boundary after a previously authorized claim and a subsequent revocation. The receiver blocked acceptance and persisted no receipt. The controlled race used ASGI transport instrumentation, separately from the genuine loopback HTTP tests. Some precondition failures use HTTP errors without a separate dedicated audit event.
