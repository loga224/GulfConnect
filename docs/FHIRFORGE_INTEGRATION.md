# FHIRForge integration

FHIRForge v1.0.0 converts supported synthetic HL7 v2 messages into FHIR R4. Export a **collection** Bundle, then submit the JSON using GulfConnect's data submission page or authenticated endpoint. GulfConnect accepts supported resource types with a single Patient, stable source identifiers and resolvable Bundle references, including URN full URLs.

FHIRForge transaction exports with conditional writes are outside the GulfConnect ingestion contract. Route submissions to a facility account matching the data source. When two files reuse a resource ID with different contents, GulfConnect rejects the second version. FHIRForge remains independently operated. GulfConnect uses no FHIRForge code or runtime dependency. [FHIRForge v1.0.0](https://github.com/loga224/FHIRForge/releases/tag/v1.0.0)


Run the following command with a synthetic export to verify ingestion over a temporary loopback gateway.

    .venv\Scripts\python.exe -m scripts.verify_fhirforge PATH_TO_ORU-R01.json
