# Local demonstration

1. Run setup and launch from the repository root. Save the generated passwords.
2. Sign in as `administrator` and inspect **Healthcare facilities** and **Patient identity**. The two Demo Example0001 entries model distinct local enrollments from Dubai and Abu Dhabi. Open their identifiers to confirm which is which. The Northern Emirates also has a different patient with Dubai's MRN value.
3. Approve an identity link between the Dubai and Abu Dhabi entries. Enter a review rationale. Either record can be the target. Copy the target ID for consent.
4. Sign in as `clinician-abudhabi`. Search for `SYNTH-ALT-0001` and open the timeline. The Abu Dhabi Patient record is visible. Dubai data is withheld.
5. As `administrator`, create a **permitted** consent for that patient ID, source `dubai`, recipient `abudhabi` and category `*`. Sign in as the clinician again and verify the Dubai encounter, laboratory observation and other records appear with source attribution.
6. Sign in as `engineer-dubai` and queue an `Observation` with source resource ID `synth-1-glucose` and recipient `abudhabi`. Refresh the queue and open its persisted Malaffi-inspired receipt. To demonstrate a failure before a first send, set that simulator to **unavailable**, queue the delivery, then restore **healthy** and retry.
7. As administrator, save a **revoked** consent for the same scope. Sign in as the clinician again and verify the Dubai records are withheld. Inspect the audit event history and the rejected submission in **Data quality**.

The initial dataset loads three fictional hospitals, thirteen source patient enrollments, at least ten distinct synthetic people, lab and medication events, an invalid submission and a denied consent example. The worker sends a permitted medication notification to the Riayati-inspired simulator and records a denial for a separate observation when the demo first starts. The workflow above produces additional store, retrieval, denial and delivery evidence. Ingest another synthetic Bundle using the generator on the submission page.

To rebuild the default demo database, stop the gateway and run `.venv\Scripts\python.exe -m gateway.demo --reset`. Follow the typed confirmation prompt. Newly generated account passwords replace the prior demo credentials.

For a timed interview version of this walkthrough, see the [five-minute demo](../INTERVIEW_GUIDE.md). Use a fresh synthetic database so the expected identity links and consent transitions are available to demonstrate.

## Live intake before the five-minute walkthrough

To start with empty clinical data, choose a new demo database in the same PowerShell session. Run setup first to install prerequisites. Use a separate PowerShell window with the same database path for the server and choose another port if you already have the demo running.

```powershell
$env:GULFCONNECT_DB = Join-Path (Get-Location) 'runtime/portfolio-demo.sqlite3'
.venv\Scripts\python.exe -m gateway.demo --empty
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\launch.ps1
```

Keep the generated passwords off screen. In Postman or local Swagger at http://127.0.0.1:8765/docs, call `POST /api/login` as `api-dubai` and use its bearer token for `POST /api/submissions` with [lab-bundle.json](../fixtures/lab-bundle.json). Repeat with `api-abudhabi` and [patient-enrollment.json](../fixtures/patient-enrollment.json). Expect HTTP 200 with `accepted` for each new submission. Then follow steps 2–7 above to link, grant, retrieve, deliver, inspect the receipt, revoke and review the audit trail. The first validation can take about 23 seconds on the benchmark machine. Revocation affects future unauthorized operations and cannot recall bytes already transmitted.

For the FHIRForge demonstration, export a synthetic ADT, ORM or ORU collection Bundle and submit it under a facility account. Use a fresh environment or distinct resource IDs to avoid intentional duplicate detection. [FHIRForge integration](FHIRFORGE_INTEGRATION.md)
