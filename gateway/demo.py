import argparse
import secrets
from uuid import uuid4

from .clinical import LOCAL, SHARED, canonical, submit
from .db import ROOT, audit, connect, initialize
from .security import password_hash

FACILITIES = [
    ("dubai", "Dubai", "nabidh"),
    ("abudhabi", "Abu Dhabi", "malaffi"),
    ("north", "Northern Emirates", "riayati"),
]
ACCOUNTS = [
    ("administrator", "admin", None),
    ("auditor", "auditor", None),
    ("engineer-dubai", "engineer", "dubai"),
    ("clinician-abudhabi", "clinician", "abudhabi"),
    *[(f"api-{facility}", "facility", facility) for facility, _, _ in FACILITIES],
]


def bundle(index=1, facility="dubai", paired=False, clinical=True):
    key = f"synth-{index}"
    patient_id = f"{key}-{facility}"
    reference = {"reference": f"Patient/{patient_id}"}
    prefix = "ALT" if paired else "MRN"
    items = [
        {
            "resourceType": "Patient",
            "id": patient_id,
            "identifier": [
                {"system": LOCAL, "value": f"SYNTH-{prefix}-{index:04}"},
                {"system": SHARED, "value": f"SYNTH-NATIONAL-{index:04}"},
            ],
            "name": [{"family": f"Example{index:04}", "given": ["Demo"]}],
            "birthDate": "1988-03-15",
        }
    ]
    if clinical:
        meta = {"source": f"https://gulfconnect.example/facilities/{facility}"}
        stamp = "2025-10-15T10:00:00+04:00"
        coding = {"coding": [{"system": "http://loinc.org", "code": "2345-7"}]}
        observation = f"{key}-glucose"
        items.extend(
            [
                {
                    "resourceType": "Encounter",
                    "id": f"{key}-encounter",
                    "meta": meta,
                    "status": "finished",
                    "class": {
                        "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                        "code": "AMB",
                    },
                    "subject": reference,
                    "period": {"start": stamp},
                },
                {
                    "resourceType": "Observation",
                    "id": observation,
                    "meta": meta,
                    "status": "final",
                    "subject": reference,
                    "code": coding,
                    "effectiveDateTime": stamp,
                    "valueQuantity": {
                        "value": 98.125,
                        "unit": "mg/dL",
                        "system": "http://unitsofmeasure.org",
                        "code": "mg/dL",
                    },
                },
                {
                    "resourceType": "DiagnosticReport",
                    "id": f"{key}-report",
                    "meta": meta,
                    "status": "final",
                    "code": {"text": "Synthetic laboratory panel"},
                    "subject": reference,
                    "effectiveDateTime": stamp,
                    "result": [{"reference": f"Observation/{observation}"}],
                },
                {
                    "resourceType": "MedicationRequest",
                    "id": f"{key}-medication",
                    "meta": meta,
                    "status": "active",
                    "intent": "order",
                    "medicationCodeableConcept": {
                        "text": "Fictional demonstration medication"
                    },
                    "subject": reference,
                    "authoredOn": stamp,
                },
            ]
        )
    return {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": [
            {
                "fullUrl": f"https://gulfconnect.example/fhir/{r['resourceType']}/{r['id']}",
                "resource": r,
            }
            for r in items
        ],
    }


def setup(with_data=True, exchange_examples=False):
    initialize()
    generated = {}
    with connect(True) as db:
        for key, emirate, profile in FACILITIES:
            db.execute(
                """INSERT OR IGNORE INTO facilities(id,name,emirate,kind,organization,profile)
                          VALUES (?,?,?,'Hospital',?,?)""",
                (
                    key,
                    f"GulfConnect Demo Hospital {emirate}",
                    emirate,
                    f"SYNTH-ORG-{key}",
                    profile,
                ),
            )
        for source, _, _ in FACILITIES:
            for recipient, _, _ in FACILITIES:
                if source != recipient:
                    db.execute(
                        "INSERT OR IGNORE INTO routes VALUES (?,?,1)",
                        (source, recipient),
                    )
        for username, role, facility in ACCOUNTS:
            if not db.execute(
                "SELECT 1 FROM accounts WHERE username=?", (username,)
            ).fetchone():
                password = secrets.token_urlsafe(24)
                db.execute(
                    "INSERT INTO accounts(username,password,role,facility) VALUES (?,?,?,?)",
                    (username, password_hash(password), role, facility),
                )
                generated[username] = password
    if with_data and generated:
        for index in range(1, 11):
            source = "dubai" if index <= 4 else "abudhabi" if index <= 7 else "north"
            submit(
                {"username": f"api-{source}", "facility": source},
                canonical(bundle(index, source)).encode(),
            )
        submit(
            {"username": "api-abudhabi", "facility": "abudhabi"},
            canonical(bundle(1, "abudhabi", True, False)).encode(),
        )
        unrelated = bundle(11, "north", clinical=False)
        unrelated["entry"][0]["resource"]["identifier"][0]["value"] = "SYNTH-MRN-0001"
        submit(
            {"username": "api-north", "facility": "north"},
            canonical(unrelated).encode(),
        )
        submit(
            {"username": "api-north", "facility": "north"},
            canonical(bundle(2, "north", True, False)).encode(),
        )
        invalid = bundle(12)
        invalid["entry"][2]["resource"].pop("status")
        submit(
            {"username": "api-dubai", "facility": "dubai"}, canonical(invalid).encode()
        )
        with connect(True) as db:
            patient = db.execute(
                "SELECT patient FROM source_patients WHERE facility='dubai' AND source_id='synth-2-dubai'"
            ).fetchone()[0]
            other = db.execute(
                "SELECT patient FROM source_patients WHERE facility='north' AND source_id='synth-2-north'"
            ).fetchone()[0]
            db.execute("UPDATE patients SET linked_to=? WHERE id=?", (patient, other))
            audit(
                db,
                {"username": "administrator", "facility": None},
                "identity_link",
                "accepted",
                other,
                "Seeded reviewed synthetic linkage",
            )
            db.execute(
                "INSERT INTO consents(patient,source,recipient,category,purpose,state,actor) VALUES (?,'dubai','north','Observation','treatment','denied','administrator')",
                (patient,),
            )
            if exchange_examples:
                db.execute(
                    """INSERT INTO consents(patient,source,recipient,category,purpose,state,actor)
                           VALUES (?,'dubai','north','MedicationRequest','treatment','permitted','administrator')""",
                    (patient,),
                )
                for kind, key in (
                    ("MedicationRequest", "synth-2-medication"),
                    ("Observation", "synth-2-glucose"),
                ):
                    correlation = str(uuid4())
                    db.execute(
                        """INSERT INTO deliveries(id,source,recipient,type,resource,profile,actor)
                               VALUES (?,'dubai','north',?,?,'riayati','engineer-dubai')""",
                        (correlation, kind, key),
                    )
                    audit(
                        db,
                        {"username": "engineer-dubai", "facility": "dubai"},
                        "route_queued",
                        "accepted",
                        correlation,
                        "Seeded synthetic delivery scenario",
                        correlation=correlation,
                    )
            audit(
                db,
                {"username": "administrator", "facility": None},
                "seed_demo",
                "accepted",
            )
    return generated


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--empty", action="store_true")
    args = parser.parse_args()
    if args.reset:
        import os

        if os.environ.get("GULFCONNECT_DB"):
            parser.error(
                "Reset is available only for the default GulfConnect demo database."
            )
        target = ROOT / "runtime" / "demo.sqlite3"
        if target.resolve().parent != ROOT.resolve() / "runtime":
            parser.error(
                "The demo database must resolve inside the GulfConnect runtime directory."
            )
        if (
            input(
                "Stop GulfConnect first. Type RESET GULFCONNECT to remove the local demo database: "
            )
            != "RESET GULFCONNECT"
        ):
            parser.error("Reset cancelled.")
        target.unlink(missing_ok=True)
    credentials = setup(not args.empty, exchange_examples=not args.empty)
    if not credentials:
        print("Demo accounts already exist. Use your previously generated passwords.")
    for username, password in credentials.items():
        print(f"{username}: {password}")


if __name__ == "__main__":
    main()
