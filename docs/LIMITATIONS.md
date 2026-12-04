# Limitations

- GulfConnect runs on a single trusted workstation with a single server process, SQLite and synthetic data. Internet-facing use would require separate deployment, TLS, identity management, tenancy, governance and reviewed security controls.
- The exchange supports a bounded R4 validation profile. Terminology values are preserved. Complete SNOMED CT, ICD-10, LOINC or UCUM validation, official implementation guides, patient-link reversal, resource updates and historical corrections remain outside scope.
- Simulator payloads represent clinical notifications with a durable receipt. Real-world reconciliation, asynchronous network acknowledgments, multi-worker ownership, retention policies and tamper-evident audit storage remain outside scope.
- Session tokens are held in memory in the console and sign-in is required after a full page reload. The API uses bearer tokens rather than ambient cookies.
- Timeline admission is based on facility enrollment and treatment purpose. Patient-team assignments, emergency overrides and real-world consent laws remain outside scope. This project makes no regulatory compliance or certification claims.

Consent gates the sender claim and the receiver receipt independently. A request whose claim preceded a later revocation can reach the receiver after that revocation. A rejected receipt alone cannot establish that no payload arrived. A damaged or contradictory receipt remains failed for manual review.
