# Unofficial regional simulators

| Profile | Loopback handler | Illustrative rule |
|---|---|---|
| NABIDH-inspired | `/simulators/nabidh/{delivery}` | Supports encounters, diagnoses, procedures and allergies. Encounter deliveries need a period. |
| Malaffi-inspired | `/simulators/malaffi/{delivery}` | Accepts observations and diagnostic reports with a populated LOINC Coding. |
| Riayati-inspired | `/simulators/riayati/{delivery}` | Supports encounters, observations, diagnostic reports, medication requests and service requests with `meta.source`. |

The facility's assigned profile selects the destination. Administrators configure each adapter's failure mode and timeout and can disable a facility's outbound routing. The fixed host and named paths prevent arbitrary outbound URLs. All profile rules in this table are GulfConnect demonstration rules. Official references are listed in [standards references](STANDARDS_REFERENCES.md).


Administrators can narrow the supported resource list per profile and set source-to-recipient routing rules in the exchange console. A route must be enabled before delivery can proceed.
