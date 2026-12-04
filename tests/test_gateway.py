import time

import pytest
from conftest import serve
from fastapi.testclient import TestClient

from gateway.clinical import LOCAL, SHARED, canonical
from gateway.db import connect
from gateway.demo import bundle
from gateway.main import app


class AuthorizationHeader(dict):
    def __repr__(self):
        return "<temporary authorization header>"


def sign_in(client, credentials, username):
    response = client.post(
        "/api/login", json={"username": username, "password": credentials[username]}
    )
    assert response.status_code == 200, response.text
    return AuthorizationHeader(Authorization="Bearer " + response.json()["token"])


def seed_keys():
    with connect() as db:
        return {
            (r["facility"], r["source_id"]): r["patient"]
            for r in db.execute("SELECT * FROM source_patients")
        }


def submit(client, auth, payload):
    if not isinstance(payload, str):
        payload = canonical(payload)
    return client.post("/api/submissions", headers=auth, content=payload)


def link(client, auth, source, target):
    return client.post(
        "/api/identity-links",
        headers=auth,
        json={
            "source": source,
            "target": target,
            "reason": "Reviewed synthetic enrollment",
        },
    )


def consent(
    client,
    auth,
    patient,
    state="permitted",
    source="dubai",
    recipient="abudhabi",
    category="*",
    **extra,
):
    return client.post(
        "/api/consents",
        headers=auth,
        json=dict(
            patient=patient,
            state=state,
            source=source,
            recipient=recipient,
            category=category,
            **extra,
        ),
    )


def test_authentication_and_isolation(demo):
    with TestClient(app) as client:
        assert client.get("/api/dashboard").status_code == 401
        assert (
            client.post(
                "/api/login", json={"username": "administrator", "password": "invalid"}
            ).status_code
            == 401
        )
        clinician = sign_in(client, demo, "clinician-abudhabi")
        admin = sign_in(client, demo, "administrator")
        auditor = sign_in(client, demo, "auditor")
        assert client.get("/api/accounts", headers=clinician).status_code == 403
        assert (
            client.put(
                "/api/facilities/north",
                headers=auditor,
                json={"enabled": False, "profile": "riayati", "route_enabled": True},
            ).status_code
            == 403
        )
        keys = seed_keys()
        assert (
            client.get(
                f"/api/patients/{keys['dubai', 'synth-1-dubai']}/records",
                headers=clinician,
            ).status_code
            == 404
        )
        for facility in ("dubai", "abudhabi", "north"):
            auth = sign_in(client, demo, "api-" + facility)
            assert client.get("/api/me", headers=auth).json()["facility"] == facility
        with connect(True) as db:
            db.execute("UPDATE sessions SET expires=0 WHERE username='administrator'")
        assert client.get("/api/me", headers=admin).status_code == 401
        assert client.post("/api/logout", headers=clinician, json={}).status_code == 200
        assert client.get("/api/me", headers=clinician).status_code == 401


def test_validation_provenance_and_precision(demo):
    with TestClient(app) as client:
        auth = sign_in(client, demo, "api-dubai")
        payload = bundle(20)
        raw = canonical(payload).replace("98.125", "98.125000000000000001")
        first = submit(client, auth, raw)
        assert first.status_code == 200, first.text
        assert submit(client, auth, raw).json()["status"] == "duplicate"
        assert submit(client, auth, raw.replace("98.125", "97.125")).status_code == 422
        broken = bundle(21)
        broken["entry"][2]["resource"]["subject"]["reference"] = "Patient/unknown"
        assert "Unresolved" in submit(client, auth, broken).text
        missing = bundle(22)
        missing["entry"][2]["resource"].pop("status")
        assert submit(client, auth, missing).status_code == 422
        explicit_null = bundle(24)
        explicit_null["entry"][0]["resource"]["name"] = None
        assert submit(client, auth, explicit_null).status_code == 422
        assert ("dubai", "synth-24-dubai") not in seed_keys()
        impersonation = bundle(23)
        impersonation["entry"].append(
            {
                "resource": {
                    "resourceType": "Organization",
                    "id": "forged",
                    "identifier": [{"value": "SYNTH-ORG-north"}],
                }
            }
        )
        assert "provenance" in submit(client, auth, impersonation).text
        assert ("dubai", "synth-23-dubai") not in seed_keys()
        key = seed_keys()["dubai", "synth-20-dubai"]
        returned = client.get(f"/api/patients/{key}/records", headers=auth)
        assert "98.125000000000000001" in returned.text
        assert {r["facility"] for r in returned.json()} == {"dubai"}


def test_link_and_consent_lifecycle(demo):
    keys = seed_keys()
    source, target = (
        keys["dubai", "synth-1-dubai"],
        keys["abudhabi", "synth-1-abudhabi"],
    )
    assert source != target != keys["north", "synth-11-north"]
    with TestClient(app) as client:
        admin = sign_in(client, demo, "administrator")
        clinician = sign_in(client, demo, "clinician-abudhabi")
        assert link(client, clinician, source, target).status_code == 403
        assert link(client, admin, source, target).status_code == 200
        records = f"/api/patients/{target}/records"
        assert {
            r["facility"] for r in client.get(records, headers=clinician).json()
        } == {"abudhabi"}
        assert consent(client, clinician, target).status_code == 403
        assert (
            consent(
                client, admin, target, "restricted", category="Observation"
            ).status_code
            == 200
        )
        shared = [
            r
            for r in client.get(records, headers=clinician).json()
            if r["facility"] == "dubai"
        ]
        assert [r["type"] for r in shared] == ["Observation"]
        assert (
            consent(client, admin, target, ends="2020-01-01T00:00:00Z").status_code
            == 200
        )
        assert {
            r["facility"] for r in client.get(records, headers=clinician).json()
        } == {"abudhabi"}
        assert consent(client, admin, target).status_code == 200
        assert {
            r["facility"] for r in client.get(records, headers=clinician).json()
        } == {"abudhabi", "dubai"}
        assert consent(client, admin, target, "revoked").status_code == 200
    with TestClient(app) as client:
        clinician = sign_in(client, demo, "clinician-abudhabi")
        assert {
            r["facility"] for r in client.get(records, headers=clinician).json()
        } == {"abudhabi"}
        missing = client.get(
            f"/api/patients/{keys['north', 'synth-11-north']}/records",
            headers=clinician,
        )
        assert missing.status_code == 404


def test_configured_trust_and_ambiguity(demo):
    with TestClient(app) as client:
        admin = sign_in(client, demo, "administrator")
        left = sign_in(client, demo, "api-dubai")
        right = sign_in(client, demo, "api-abudhabi")
        for facility in ("dubai", "abudhabi"):
            assert (
                client.put(
                    f"/api/facilities/{facility}/shared-identity/true",
                    headers=admin,
                    json={},
                ).status_code
                == 200
            )
        assert submit(client, left, bundle(31, clinical=False)).status_code == 200
        assert (
            submit(client, right, bundle(31, "abudhabi", True, False)).status_code
            == 200
        )
        keys = seed_keys()
        assert keys["dubai", "synth-31-dubai"] == keys["abudhabi", "synth-31-abudhabi"]
        mixed = bundle(32, "abudhabi", True, False)
        mixed["entry"][0]["resource"]["identifier"] = [
            {"system": LOCAL, "value": "SYNTH-ALT-0001"},
            {"system": SHARED, "value": "SYNTH-NATIONAL-0031"},
        ]
        assert "Ambiguous" in submit(client, right, mixed).text


def poll(client, auth, key, status):
    for _ in range(90):
        row = next(
            r
            for r in client.get("/api/deliveries", headers=auth).json()
            if r["id"] == key
        )
        if row["status"] == status:
            return row
        time.sleep(0.1)
    pytest.fail(f"Expected {status}, got {row['status']}: {row['detail']}")


def queue(client, auth, recipient, kind, resource):
    response = client.post(
        "/api/deliveries",
        headers=auth,
        json={"recipient": recipient, "type": kind, "resource": resource},
    )
    assert response.status_code == 202, response.text
    return response.json()["id"]


def test_http_exchange_and_revoked_retry(live):
    client, demo = live
    admin = sign_in(client, demo, "administrator")
    engineer = sign_in(client, demo, "engineer-dubai")
    abudhabi = sign_in(client, demo, "api-abudhabi")
    north = sign_in(client, demo, "api-north")
    assert submit(client, north, bundle(1, "north", True, False)).status_code == 200
    keys = seed_keys()
    source, target = (
        keys["dubai", "synth-1-dubai"],
        keys["abudhabi", "synth-1-abudhabi"],
    )
    assert link(client, admin, source, target).status_code == 200
    assert (
        link(client, admin, keys["north", "synth-1-north"], target).status_code == 200
    )
    assert consent(client, admin, target).status_code == 200
    assert consent(client, admin, target, recipient="north").status_code == 200
    row = poll(
        client,
        admin,
        queue(client, engineer, "north", "MedicationRequest", "synth-1-medication"),
        "delivered",
    )
    assert row["receipt"] and row["profile"] == "riayati"
    result = client.put(
        "/api/profiles/malaffi",
        headers=admin,
        json={"mode": "timeout", "timeout": 0.25},
    )
    assert result.status_code == 200
    key = queue(client, engineer, "abudhabi", "Observation", "synth-1-glucose")
    assert poll(client, admin, key, "failed")["attempts"] == 1
    assert (
        client.put(
            "/api/profiles/malaffi",
            headers=admin,
            json={"mode": "healthy", "timeout": 2},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/deliveries/{key}/retry", headers=engineer, json={}
        ).status_code
        == 202
    )
    assert poll(client, admin, key, "delivered")["attempts"] == 2
    assert queue(client, engineer, "abudhabi", "Observation", "synth-1-glucose") == key
    wrong = queue(
        client, engineer, "abudhabi", "MedicationRequest", "synth-1-medication"
    )
    assert "illustrative_profile" in poll(client, admin, wrong, "failed")["detail"]
    assert consent(client, admin, target, "revoked").status_code == 200
    assert (
        client.post(
            f"/api/deliveries/{wrong}/retry", headers=engineer, json={}
        ).status_code
        == 202
    )
    assert poll(client, admin, wrong, "denied")["detail"] == "consent_revoked"
    assert submit(client, abudhabi, bundle(41, "abudhabi")).status_code == 200
    assert (
        submit(
            client, sign_in(client, demo, "api-dubai"), bundle(41, "dubai", True, False)
        ).status_code
        == 200
    )
    keys = seed_keys()
    patient = keys["abudhabi", "synth-41-abudhabi"]
    assert (
        link(client, admin, keys["dubai", "synth-41-dubai"], patient).status_code == 200
    )
    assert (
        consent(
            client, admin, patient, source="abudhabi", recipient="dubai"
        ).status_code
        == 200
    )
    account = client.post(
        "/api/accounts",
        headers=admin,
        json={"username": "engineer-ad", "role": "engineer", "facility": "abudhabi"},
    ).json()
    other = sign_in(client, {"engineer-ad": account["password"]}, "engineer-ad")
    nabidh = poll(
        client,
        admin,
        queue(client, other, "dubai", "Encounter", "synth-41-encounter"),
        "delivered",
    )
    assert nabidh["profile"] == "nabidh" and nabidh["receipt"]
    assert (
        client.get("/api/dashboard", headers=admin).json()["counts"]["Delivered"] == 3
    )


def test_restart_recovers_interrupted_http_delivery(demo):
    source, target = [
        seed_keys()[f, s]
        for f, s in (("dubai", "synth-1-dubai"), ("abudhabi", "synth-1-abudhabi"))
    ]
    with TestClient(app) as client:
        admin = sign_in(client, demo, "administrator")
        assert link(client, admin, source, target).status_code == 200
        assert consent(client, admin, target).status_code == 200
    with connect(True) as db:
        db.execute("""INSERT INTO deliveries(id,source,recipient,type,resource,profile,actor,status,attempts)
                   VALUES ('restart-fixture','dubai','abudhabi','Observation','synth-1-glucose',
                   'malaffi','engineer-dubai','sending',1)""")
        db.execute("""INSERT INTO deliveries(id,source,recipient,type,resource,profile,actor,status,attempts)
                     VALUES ('ack-before-restart','dubai','abudhabi','DiagnosticReport','synth-1-report',
                     'malaffi','engineer-dubai','sending',3)""")
        payload = db.execute("""SELECT payload FROM resources
                              WHERE facility='dubai' AND type='DiagnosticReport' AND id='synth-1-report'""").fetchone()[
            0
        ]
        from hashlib import sha256

        db.execute(
            "INSERT INTO receipts(delivery,profile,digest) VALUES ('ack-before-restart','malaffi',?)",
            (sha256(payload.encode()).hexdigest(),),
        )
    with serve(demo) as (client, credentials):
        admin = sign_in(client, credentials, "administrator")
        result = poll(client, admin, "restart-fixture", "delivered")
        assert result["attempts"] == 2 and "restart-fixture" in result["receipt"]
        confirmed = poll(client, admin, "ack-before-restart", "delivered")
        assert (
            confirmed["attempts"] == 3 and "ack-before-restart" in confirmed["receipt"]
        )
        with connect() as db:
            assert (
                db.execute(
                    "SELECT count(*) FROM receipts WHERE delivery='restart-fixture'"
                ).fetchone()[0]
                == 1
            )


def test_rate_limit_and_request_boundaries(demo):
    with TestClient(app) as client:
        for _ in range(8):
            assert (
                client.post(
                    "/api/login",
                    json={"username": "administrator", "password": "wrong"},
                ).status_code
                == 401
            )
        assert (
            client.post(
                "/api/login",
                json={"username": "administrator", "password": demo["administrator"]},
            ).status_code
            == 429
        )
        api = sign_in(client, demo, "api-dubai")
        assert (
            client.post(
                "/api/submissions", headers=api, content=b" " * 1048577
            ).status_code
            == 413
        )
        assert (
            client.get("/api/health", headers={"Host": "outside.example"}).status_code
            == 400
        )
        assert (
            client.post(
                "/simulators/malaffi/unauthenticated", content=b"{}"
            ).status_code
            == 401
        )
