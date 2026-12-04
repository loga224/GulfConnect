# GulfConnect

**Connecting Healthcare Systems. Enabling Secure Clinical Data Exchange.**

GulfConnect is a local healthcare information exchange portfolio project for synthetic clinical data. It demonstrates facility authentication, FHIR R4 Bundle ingestion, patient identity review, consent-aware retrieval and loopback HTTP delivery across three unofficial regional simulators.

## Run on Windows

Install Python 3.12, Node.js 22.12 or newer, and Git. Open PowerShell in the repository root.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\launch.ps1
```

Setup prints generated local passwords once. Save them privately. Open **http://127.0.0.1:8765/** and sign in as `administrator`, `engineer-dubai`, `clinician-abudhabi` or `auditor`. Facility API clients are `api-dubai`, `api-abudhabi` and `api-north`.

[Walk through the cross-facility scenario](docs/DEMO.md) · [Inspect the architecture](docs/ARCHITECTURE.md) · [Review the UAE sources](docs/STANDARDS_REFERENCES.md) · [Check engineering status](DEVELOPMENT_STATUS.md)

## Verify locally

```powershell
.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend exec -- playwright install chromium
.venv\Scripts\python.exe -m scripts.browser
.venv\Scripts\python.exe -m scripts.benchmark 100 500 1000
npm.cmd --prefix frontend audit
```

The test and benchmark harnesses create isolated temporary SQLite databases. Run the benchmark separately. The bundle fixtures and [FHIRForge instructions](docs/FHIRFORGE_INTEGRATION.md) show supported data inputs. Swagger is served locally at `/docs`.

GulfConnect is licensed under MIT. It targets local synthetic demonstrations and makes no official UAE conformance or certification claims. See [limitations](docs/LIMITATIONS.md).


## Release audit

The [audit report](AUDIT_REPORT.md) covers requirement status, fixes and remaining gaps for the local release candidate. Check `/api/health` for service availability and the validator lifecycle. A cold process starts serving the console while its R4 validation models remain unloaded. The first clinical submission initializes the models.

## Final acceptance and interview

See the [interview guide](INTERVIEW_GUIDE.md) for the five-minute demonstration, implementation questions, and portfolio descriptions. The exact-candidate test evidence is kept with the local release acceptance record.
