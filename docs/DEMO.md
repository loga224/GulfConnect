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
