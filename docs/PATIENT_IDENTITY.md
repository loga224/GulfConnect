# Patient identity

An identity key comprises the authenticated facility, assigning system and identifier value. Each submitted source Patient ID remains bound to its original registry patient. Multiple matching identities are rejected when they resolve to different roots. Name similarity never changes identity.

Administrators can review candidate identifiers and approve an audited directed cross-reference. Records remain under their original source facility and resource identifiers. The console shows source identifiers and points linked identities to their target. Facility-scoped searches use local demographics and identifiers. A reviewed link cannot be applied to an identity group with existing consent history in this release.

The synthetic shared namespace is `https://gulfconnect.example/id/synthetic-national`. Automatic matching requires both facilities to be explicitly trusted for that namespace. Trust configuration affects future submissions. Identifier values begin with `SYNTH-`. No government identifier validation is performed.

RC3 acceptance verified a three-facility transitive chain after a process restart. A repeated link to the same group was rejected. Local enrollments and resource source facilities remained intact, and cross-facility clinical content stayed withheld until consent.
