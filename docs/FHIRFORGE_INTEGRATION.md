# FHIRForge integration

FHIRForge v1.0.0 converts supported synthetic HL7 v2 messages into FHIR R4. Export a **collection** Bundle, then submit the JSON using GulfConnect's data submission page or authenticated endpoint. GulfConnect accepts supported resource types with a single Patient, stable source identifiers and resolvable Bundle references, including URN full URLs.

FHIRForge transaction exports with conditional writes are outside the GulfConnect ingestion contract. Route submissions to a facility account matching the data source. When two files reuse a resource ID with different contents, GulfConnect rejects the second version. FHIRForge remains independently operated. GulfConnect uses no FHIRForge code or runtime dependency. [FHIRForge v1.0.0](https://github.com/loga224/FHIRForge/releases/tag/v1.0.0)


Run the following command with a synthetic export to verify ingestion over a temporary loopback gateway.

    .venv\Scripts\python.exe -m scripts.verify_fhirforge PATH_TO_ORU-R01.json


Release audit evidence covers ADT A01, ORM O01 and ORU R01 collection exports from v1.0.0 commit `92e2d93999687a7e5fd831c8b6aa99754762b6d0`. Supply all three exports to `scripts.verify_fhirforge` to submit each through a separate facility and verify duplicate detection. `--validator-output` saves the original uploads and a gateway-generated Bundle for the official validator.

The RC3 review also enrolled a separate alias for the synthetic ORU patient, reviewed the link, granted Observation consent, compared the returned resource with the original ORU export, and received a matching digest from the local Malaffi-inspired receiver.
