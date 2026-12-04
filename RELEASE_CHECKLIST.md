# Local release checklist

- [x] Preserve the baseline commit and verify a restorable Git bundle.
- [x] Review source, configuration, database schema, UI, tests and documentation.
- [x] Exercise the three regional simulators over loopback HTTP.
- [x] Validate accepted gateway and FHIRForge Bundles with the official R4 CLI.
- [x] Run dependency and tracked-file hygiene checks.
- [ ] Verify installation, production build and tests from a fresh detached checkout of the candidate.
- [ ] Confirm the original working tree remains clean after verification.

The exact-commit checkout results are recorded separately in `runtime/rc2-final-checkout.log`. Publish only after owner approval.
