# API

Run the gateway and open `/docs` for interactive Swagger or `/openapi.json` for machine-readable schemas. Use the generated credentials with `POST /api/login`. Pass the returned token as `Authorization: Bearer <token>`. Local API and UI share one origin.

| Operation | Route |
|---|---|
| Authenticate and revoke the current session | `POST /api/login`, `POST /api/logout` |
| Register and administer facilities | `GET /api/facilities`, `POST /api/facilities`, `PUT /api/facilities/{id}` |
| Ingest and review a Bundle | `POST /api/submissions`, `GET /api/submissions` |
| Patient search, review and retrieve | `GET /api/patients?q=...`, `GET /api/patients/{id}/identity`, `GET /api/patients/{id}/records`, `POST /api/identity-links` |
| Consent decisions and history | `GET /api/consents`, `POST /api/consents` |
| Queue and retry a delivery | `POST /api/deliveries`, `POST /api/deliveries/{id}/retry` |
| Operational views | `GET /api/dashboard`, `GET /api/audit`, `GET /api/health` |

Use JSON request bodies with a content length of at most 1 MiB. Supply the FHIR Bundle itself as the submission body. An ingest rejection responds with HTTP 422 and a persisted submission ID. Duplicate normalized Bundles return the original ID. HTTP 401 indicates an invalid session and 403 indicates a role restriction. Patient IDs outside the actor's enrollment return the same 404 response as unknown IDs. Timeline responses omit withheld records and retain exact serialized numbers in `payload_json`.

Import the [Postman collection](../postman/GulfConnect.postman_collection.json) and set local variables in Postman. Keep credential values local.
