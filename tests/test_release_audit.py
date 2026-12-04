import asyncio
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Event

import pytest
from fastapi.testclient import TestClient

from conftest import serve
from gateway import clinical, exchange
from gateway.clinical import canonical
from gateway.db import connect
from gateway.demo import bundle
from gateway.main import app
from test_gateway import consent, link, poll, queue, seed_keys, sign_in, submit


def account(client, admin, username, role, facility=None):
    response = client.post(
        "/api/accounts",
        headers=admin,
        json={
            "username": username,
            "role": role,
            "facility": facility,
        },
    )
    assert response.status_code == 200
    return sign_in(client, {username: response.json()["password"]}, username)


def test_sessions_and_api_role_matrix(demo):
    with TestClient(app) as client:
        admin = sign_in(client, demo, "administrator")
        engineer = sign_in(client, demo, "engineer-dubai")
        clinician = sign_in(client, demo, "clinician-abudhabi")
        auditor = sign_in(client, demo, "auditor")
        facility = sign_in(client, demo, "api-dubai")
        target = seed_keys()["abudhabi", "synth-1-abudhabi"]
        # Each row covers actors permitted to enter the specific read operation.
        matrix = {
            "/api/me": {"admin", "engineer", "clinician", "auditor", "facility"},
            "/api/facilities": {
                "admin",
                "engineer",
                "clinician",
                "auditor",
                "facility",
            },
            "/api/accounts": {"admin"},
            "/api/submissions": {"admin", "engineer", "auditor"},
            "/api/demo-bundle": {"engineer"},
            "/api/patients": {"admin", "engineer", "clinician"},
            "/api/identity-candidates": {"admin"},
            f"/api/patients/{target}/identity": {"admin"},
            f"/api/patients/{target}/records": {"clinician"},
            "/api/consents": {"admin", "auditor"},
            "/api/profiles": {"admin", "engineer", "auditor"},
            "/api/routes": {"admin", "engineer", "auditor"},
            "/api/deliveries": {"admin", "engineer", "auditor"},
            "/api/audit": {"admin", "auditor"},
            "/api/dashboard": {"admin", "engineer", "auditor"},
        }
        actors = dict(
            admin=admin,
            engineer=engineer,
            clinician=clinician,
            auditor=auditor,
            facility=facility,
        )
        for path, permitted in matrix.items():
            assert client.get(path).status_code == 401
            for role, auth in actors.items():
                status = client.get(path, headers=auth).status_code
                if role in permitted:
                    assert status == 200, (role, path, status)
                elif path.endswith(("/records", "/identity")) and role in {
                    "facility",
                    "engineer",
                }:
                    assert status in {403, 404}, (role, path, status)
                else:
                    assert status == 403, (role, path, status)
        assert client.delete("/api/audit", headers=auditor).status_code in {404, 405}
        assert submit(client, auditor, bundle(90)).status_code == 403
        assert (
            client.get(
                "/api/me", headers={"Authorization": facility["Authorization"] + "x"}
            ).status_code
            == 401
        )
        assert all(
            "password" not in item
            for item in client.get("/api/accounts", headers=admin).json()
        )
        with connect() as db:
            stored = db.execute(
                "SELECT password FROM accounts WHERE username='api-dubai'"
            ).fetchone()[0]
            assert len(stored.split(":")[0]) == 32 and demo["api-dubai"] not in stored
            assert db.execute(
                "SELECT 1 FROM sessions WHERE token=?",
                (sha256(facility["Authorization"].split()[1].encode()).hexdigest(),),
            ).fetchone()
        for enabled in (False, True):
            assert (
                client.put(
                    "/api/facilities/dubai",
                    headers=admin,
                    json={
                        "enabled": enabled,
                        "profile": "nabidh",
                        "route_enabled": True,
                    },
                ).status_code
                == 200
            )
            assert client.get("/api/me", headers=facility).status_code == 401
        assert (
            client.get(
                "/api/me", headers=sign_in(client, demo, "api-dubai")
            ).status_code
            == 200
        )
        assert (
            client.put(
                "/api/accounts/engineer-dubai",
                headers=admin,
                json={
                    "username": "engineer-dubai",
                    "facility": "dubai",
                    "role": "engineer",
                    "enabled": False,
                },
            ).status_code
            == 200
        )
        assert client.get("/api/me", headers=engineer).status_code == 401
        assert (
            client.post(
                "/api/login",
                json={"username": "engineer-dubai", "password": demo["engineer-dubai"]},
            ).status_code
            == 401
        )


def test_facility_namespaces_and_concurrent_links(demo):
    authorities = [
        "http://localhost/mrn",
        "http://127.0.0.1/mrn",
        "http://[::1]/mrn",
        "http://192.168.1.1/mrn",
        "https://fictional.example/mrn",
        "urn:oid:1.2.3.4",
        "urn:uuid:23c19c87-351e-4172-b5cd-8685bcf09b8c",
        "urn:demo:namespace",
    ]
    with TestClient(app) as client:
        left = sign_in(client, demo, "api-dubai")
        right = sign_in(client, demo, "api-abudhabi")
        admin = sign_in(client, demo, "administrator")
        for index, system in enumerate(authorities, 200):
            for facility, auth in (("dubai", left), ("abudhabi", right)):
                payload = bundle(index, facility, clinical=False)
                payload["entry"][0]["resource"]["identifier"][0]["system"] = system
                assert submit(client, auth, payload).status_code == 200
            patients = seed_keys()
            assert (
                patients["dubai", f"synth-{index}-dubai"]
                != patients["abudhabi", f"synth-{index}-abudhabi"]
            )
            assert (
                client.get(
                    f"/api/patients/{patients['dubai', f'synth-{index}-dubai']}/records",
                    headers=right,
                ).status_code
                == 404
            )
        payload = bundle(210, clinical=False)
        payload["entry"][0]["resource"]["identifier"][0].pop("system")
        assert submit(client, left, payload).status_code == 422
        patients = seed_keys()
        source, target = (
            patients["dubai", "synth-200-dubai"],
            patients["abudhabi", "synth-200-abudhabi"],
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(
                pool.map(lambda _: link(client, admin, source, target), range(2))
            )
        assert sorted(r.status_code for r in responses) == [200, 409]
        info = client.get(f"/api/patients/{target}/identity", headers=admin).json()
        assert {item["facility"] for item in info} == {"dubai", "abudhabi"}


def test_pending_revocation_and_recipient_metadata(demo, monkeypatch):
    async def defer_worker(_port):
        await asyncio.Event().wait()

    monkeypatch.setattr(exchange, "worker", defer_worker)
    keys = seed_keys()
    source, target = (
        keys["dubai", "synth-1-dubai"],
        keys["abudhabi", "synth-1-abudhabi"],
    )
    with TestClient(app) as client:
        admin = sign_in(client, demo, "administrator")
        engineer = sign_in(client, demo, "engineer-dubai")
        recipient = account(client, admin, "audit-engineer-ad", "engineer", "abudhabi")
        clinician = sign_in(client, demo, "clinician-abudhabi")
        assert link(client, admin, source, target).status_code == 200
        assert consent(client, admin, target).status_code == 200
        timeline = f"/api/patients/{target}/records"
        assert any(
            r["facility"] == "dubai"
            for r in client.get(timeline, headers=clinician).json()
        )
        assert (
            client.get(timeline + "?purpose=research", headers=clinician).json() == []
        )
        delivery = queue(client, engineer, "abudhabi", "Observation", "synth-1-glucose")
        assert poll(client, engineer, delivery, "pending")["attempts"] == 0
        assert consent(client, admin, target, "revoked").status_code == 200
        assert delivery not in client.get("/api/deliveries", headers=recipient).text
        recent = client.get("/api/dashboard", headers=recipient).json()["recent"]
        assert all(r["id"] != delivery for r in recent)
        retry = f"/api/deliveries/{delivery}/retry"
        assert client.post(retry, headers=recipient, json={}).status_code == 404
        assert all(
            r["facility"] != "dubai"
            for r in client.get(timeline, headers=clinician).json()
        )
    with serve(demo) as (client, _):
        denied = poll(client, engineer, delivery, "denied")
        assert denied["attempts"] == 0 and denied["receipt"] is None
        assert (
            client.post(retry, headers=engineer, json={}).json()["status"] == "denied"
        )
        assert poll(client, engineer, delivery, "denied")["attempts"] == 0
        assert any(
            a["reason"] == "consent_revoked"
            for a in client.get("/api/audit?q=" + delivery, headers=admin).json()
        )


@pytest.mark.parametrize(
    "literal", ["13.400", "-0.000000000000000001", "9007199254740993"]
)
def test_exact_numeric_storage_and_read(demo, literal):
    with TestClient(app) as client:
        facility = sign_in(client, demo, "api-dubai")
        assert (
            submit(
                client, facility, canonical(bundle(301)).replace("98.125", literal)
            ).status_code
            == 200
        )
        patient = seed_keys()["dubai", "synth-301-dubai"]
        rows = client.get(f"/api/patients/{patient}/records", headers=facility).json()
        assert any('"value":' + literal in row["payload_json"] for row in rows)


def test_invalid_envelope_and_atomic_rejection(demo):
    with TestClient(app) as client:
        facility = sign_in(client, demo, "api-dubai")
        malformed = bundle(302)
        malformed["type"] = []
        extra = bundle(302)
        extra["entry"].extend(bundle(303, clinical=False)["entry"])
        quoted = bundle(302)
        quoted["entry"][2]["resource"]["valueQuantity"]["value"] = "13.400"
        for payload in (
            quoted,
            malformed,
            extra,
            canonical(bundle(302)).replace("98.125", "1e101"),
        ):
            assert submit(client, facility, payload).status_code == 422
        assert ("dubai", "synth-302-dubai") not in seed_keys()
        assert ("dubai", "synth-303-dubai") not in seed_keys()


def test_receipt_matches_exact_persisted_payload(live):
    client, demo = live
    admin = sign_in(client, demo, "administrator")
    engineer = sign_in(client, demo, "engineer-dubai")
    facility = sign_in(client, demo, "api-dubai")
    recipient = sign_in(client, demo, "api-abudhabi")
    assert (
        submit(
            client, facility, canonical(bundle(304)).replace("98.125", "13.400")
        ).status_code
        == 200
    )
    assert (
        submit(client, recipient, bundle(304, "abudhabi", True, False)).status_code
        == 200
    )
    keys = seed_keys()
    source, target = (
        keys["dubai", "synth-304-dubai"],
        keys["abudhabi", "synth-304-abudhabi"],
    )
    assert link(client, admin, source, target).status_code == 200
    assert consent(client, admin, target).status_code == 200
    delivery = queue(client, engineer, "abudhabi", "Observation", "synth-304-glucose")
    result = poll(client, admin, delivery, "delivered")
    rows = client.get(f"/api/patients/{target}/records", headers=recipient).json()
    payload = next(
        row["payload_json"] for row in rows if row["id"] == "synth-304-glucose"
    )
    assert '"value":13.400' in payload
    assert sha256(payload.encode()).hexdigest() in result["receipt"]


def test_rate_limited_recovery_and_retry_exhaustion(demo):
    keys = seed_keys()
    source, target = (
        keys["dubai", "synth-1-dubai"],
        keys["abudhabi", "synth-1-abudhabi"],
    )
    with serve(demo) as (client, _):
        admin = sign_in(client, demo, "administrator")
        engineer = sign_in(client, demo, "engineer-dubai")
        assert link(client, admin, source, target).status_code == 200
        assert consent(client, admin, target).status_code == 200
        assert (
            client.put(
                "/api/profiles/malaffi",
                headers=admin,
                json={
                    "mode": "unavailable",
                    "timeout": 2,
                },
            ).status_code
            == 200
        )
        delivery = queue(client, engineer, "abudhabi", "Observation", "synth-1-glucose")
        first = poll(client, engineer, delivery, "failed")
        assert first["attempts"] == 1 and "503" in first["detail"]
    with serve(demo) as (client, _):
        assert (
            client.put(
                "/api/profiles/malaffi",
                headers=admin,
                json={
                    "mode": "rate_limited",
                    "timeout": 2,
                },
            ).status_code
            == 200
        )
        url = f"/api/deliveries/{delivery}/retry"
        assert client.post(url, headers=engineer, json={}).status_code == 202
        second = poll(client, engineer, delivery, "failed")
        assert second["attempts"] == 2 and "429" in second["detail"]
        assert (
            client.put(
                "/api/profiles/malaffi",
                headers=admin,
                json={
                    "mode": "healthy",
                    "timeout": 2,
                },
            ).status_code
            == 200
        )
        assert client.post(url, headers=engineer, json={}).status_code == 202
        final = poll(client, engineer, delivery, "delivered")
        assert final["attempts"] == 3 and final["receipt"]
        assert client.post(url, headers=engineer, json={}).status_code == 409
        with connect(True) as db:
            db.execute(
                """INSERT INTO deliveries(id,source,recipient,type,resource,profile,actor,status,attempts)
                   VALUES ('exhausted-fixture','dubai','abudhabi','Encounter','synth-1-encounter',
                   'malaffi','engineer-dubai','failed',3)"""
            )
        assert (
            client.post(
                "/api/deliveries/exhausted-fixture/retry", headers=engineer, json={}
            ).status_code
            == 409
        )


def test_revocation_during_ingest_blocks_commit(demo, monkeypatch):
    begin, resume = Event(), Event()
    original = clinical.parse

    def delayed(raw):
        begin.set()
        assert resume.wait(5)
        return original(raw)

    with TestClient(app) as client:
        admin = sign_in(client, demo, "administrator")
        facility = sign_in(client, demo, "api-dubai")
        monkeypatch.setattr(clinical, "parse", delayed)
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(submit, client, facility, bundle(310))
            try:
                assert begin.wait(5)
                assert (
                    client.put(
                        "/api/facilities/dubai",
                        headers=admin,
                        json={
                            "enabled": False,
                            "profile": "nabidh",
                            "route_enabled": True,
                        },
                    ).status_code
                    == 200
                )
            finally:
                resume.set()
            assert result.result().status_code == 401
        assert ("dubai", "synth-310-dubai") not in seed_keys()


def test_protected_mutation_matrix(demo):
    with TestClient(app) as client:
        users = {
            role: sign_in(client, demo, username)
            for role, username in {
                "engineer": "engineer-dubai",
                "clinician": "clinician-abudhabi",
                "auditor": "auditor",
                "facility": "api-dubai",
            }.items()
        }
        cases = [
            (
                "POST",
                "/api/facilities",
                {
                    "id": "verification",
                    "name": "Verification",
                    "emirate": "Dubai",
                    "kind": "Hospital",
                    "organization": "VERIFY",
                    "profile": "nabidh",
                },
                set(),
            ),
            (
                "PUT",
                "/api/facilities/dubai",
                {"enabled": True, "profile": "nabidh", "route_enabled": True},
                set(),
            ),
            ("PUT", "/api/facilities/dubai/shared-identity/true", {}, set()),
            (
                "POST",
                "/api/accounts",
                {"username": "verification", "role": "auditor"},
                set(),
            ),
            (
                "PUT",
                "/api/accounts/auditor",
                {"username": "auditor", "role": "auditor", "enabled": True},
                set(),
            ),
            (
                "POST",
                "/api/identity-links",
                {
                    "source": "known",
                    "target": "other",
                    "reason": "Reviewed synthetic enrollment",
                },
                set(),
            ),
            (
                "POST",
                "/api/consents",
                {
                    "patient": "known",
                    "source": "dubai",
                    "recipient": "abudhabi",
                    "category": "*",
                    "state": "revoked",
                },
                set(),
            ),
            ("PUT", "/api/profiles/nabidh", {"mode": "healthy", "timeout": 2}, set()),
            (
                "PUT",
                "/api/routes",
                {"source": "dubai", "recipient": "abudhabi", "enabled": True},
                set(),
            ),
            (
                "POST",
                "/api/deliveries",
                {"recipient": "abudhabi", "type": "Observation", "resource": "known"},
                {"engineer"},
            ),
            ("POST", "/api/deliveries/known/retry", {}, {"engineer"}),
            ("POST", "/api/submissions", bundle(311), {"engineer", "facility"}),
        ]
        for method, path, payload, permitted in cases:
            for role, auth in users.items():
                if role not in permitted:
                    response = client.request(method, path, headers=auth, json=payload)
                    assert response.status_code == 403, (
                        role,
                        path,
                        response.status_code,
                    )


@pytest.mark.parametrize(
    ("sender_state", "receipt_profile", "match_digest", "expected"),
    [
        ("sending", "riayati", True, "failed"),
        ("sending", "malaffi", False, "failed"),
        ("failed", "malaffi", True, "delivered"),
    ],
)
def test_reconciliation_checks_durable_evidence(
    demo, sender_state, receipt_profile, match_digest, expected
):
    from gateway.exchange import recover_interrupted

    with connect(True) as db:
        db.execute(
            """INSERT INTO deliveries(id,source,recipient,type,resource,profile,actor,status,attempts)
               VALUES ('review-fixture','dubai','abudhabi','Observation','synth-1-glucose',
               'malaffi','engineer-dubai',?,3)""",
            (sender_state,),
        )
        payload = db.execute(
            "SELECT payload FROM resources WHERE facility='dubai' AND type='Observation' AND id='synth-1-glucose'"
        ).fetchone()[0]
        digest = (
            sha256(payload.encode()).hexdigest()
            if match_digest
            else sha256(b"other synthetic observation").hexdigest()
        )
        db.execute(
            "INSERT INTO receipts(delivery,profile,digest) VALUES ('review-fixture',?,?)",
            (receipt_profile, digest),
        )
        recover_interrupted(db)
        row = db.execute(
            "SELECT status,attempts,receipt FROM deliveries WHERE id='review-fixture'"
        ).fetchone()
        assert row["status"] == expected
        assert row["attempts"] == 3
        assert bool(row["receipt"]) == (expected == "delivered")


@pytest.mark.parametrize("before_claim", [True, False])
def test_revocation_at_dispatch_boundary(demo, monkeypatch, before_claim):
    import httpx

    keys = seed_keys()
    source = keys["dubai", "synth-1-dubai"]
    target = keys["abudhabi", "synth-1-abudhabi"]

    async def defer_worker(_port):
        await asyncio.Event().wait()

    monkeypatch.setattr(exchange, "worker", defer_worker)
    with TestClient(app) as client:
        admin = sign_in(client, demo, "administrator")
        engineer = sign_in(client, demo, "engineer-dubai")
        assert link(client, admin, source, target).status_code == 200
        assert consent(client, admin, target).status_code == 200
        delivery = queue(client, engineer, "abudhabi", "Observation", "synth-1-glucose")
        if before_claim:
            assert consent(client, admin, target, "revoked").status_code == 200

    real_client = httpx.AsyncClient
    observed = []
    receiver = httpx.ASGITransport(app=app)

    class ObservedTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            observed.append(await request.aread())
            with connect(True) as db:
                db.execute(
                    """INSERT INTO consents(patient,source,recipient,category,purpose,state,actor)
                       VALUES (?,'dubai','abudhabi','*','treatment','revoked','administrator')""",
                    (target,),
                )
            return await receiver.handle_async_request(request)

    monkeypatch.setattr(
        exchange.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=ObservedTransport(), **kwargs),
    )
    asyncio.run(exchange.run(delivery, 8765))
    with connect() as db:
        state = db.execute(
            "SELECT status,attempts,receipt FROM deliveries WHERE id=?", (delivery,)
        ).fetchone()
        assert (
            db.execute(
                "SELECT 1 FROM receipts WHERE delivery=?", (delivery,)
            ).fetchone()
            is None
        )
    assert state["status"] == "denied" and state["receipt"] is None
    assert state["attempts"] == (0 if before_claim else 1)
    assert len(observed) == (0 if before_claim else 1)
    if observed:
        assert b'"value":98.125' in observed[0]


def test_numeric_rejection_and_supported_scientific_notation(demo):
    with TestClient(app) as client:
        auth = sign_in(client, demo, "api-dubai")
        base = canonical(bundle(312))
        for token in ("NaN", "Infinity", "1e101", "1e-101"):
            assert (
                submit(client, auth, base.replace("98.125", token)).status_code == 422
            )
        assert ("dubai", "synth-312-dubai") not in seed_keys()
        assert (
            submit(client, auth, base.replace("98.125", "1.25e-6")).status_code == 200
        )
        patient = seed_keys()["dubai", "synth-312-dubai"]
        timeline = client.get(f"/api/patients/{patient}/records", headers=auth).json()
        assert any('"value":0.00000125' in row["payload_json"] for row in timeline)


def test_adverse_bundle_envelopes_are_atomic(demo):
    from copy import deepcopy

    with TestClient(app) as client:
        facility = sign_in(client, demo, "api-dubai")
        base = bundle(313)
        duplicate_url = deepcopy(base)
        duplicate_url["entry"][1]["fullUrl"] = duplicate_url["entry"][0]["fullUrl"]
        invalid_date = deepcopy(base)
        invalid_date["entry"][2]["resource"]["effectiveDateTime"] = (
            "2030-02-31T12:00:00Z"
        )
        missing_target = deepcopy(base)
        missing_target["entry"][2]["resource"]["subject"] = {
            "reference": "Patient/not-in-this-bundle"
        }
        cases = [
            "{",
            '{"resourceType":"Bundle","type":"collection","type":"collection"}',
            duplicate_url,
            invalid_date,
            missing_target,
        ]
        for case in cases:
            assert submit(client, facility, case).status_code == 422
        assert ("dubai", "synth-313-dubai") not in seed_keys()


def test_transitive_links_preserve_scope_and_provenance_after_restart(demo):
    with TestClient(app) as client:
        admin = sign_in(client, demo, "administrator")
        for facility in ("dubai", "abudhabi", "north"):
            auth = sign_in(client, demo, f"api-{facility}")
            assert (
                submit(
                    client, auth, bundle(314, facility, clinical=facility == "dubai")
                ).status_code
                == 200
            )
        sources = seed_keys()
        first, second, third = (
            sources[facility, f"synth-314-{facility}"]
            for facility in ("dubai", "abudhabi", "north")
        )
        assert len({first, second, third}) == 3
        assert link(client, admin, first, second).status_code == 200
        assert link(client, admin, second, third).status_code == 200
        assert link(client, admin, third, first).status_code == 409
    with serve(demo) as (client, _):
        admin = sign_in(client, demo, "administrator")
        clinician = sign_in(client, demo, "clinician-abudhabi")
        linked = client.get(f"/api/patients/{third}/identity", headers=admin).json()
        assert {row["facility"] for row in linked} == {"dubai", "abudhabi", "north"}
        timeline = f"/api/patients/{third}/records"
        assert {
            r["facility"] for r in client.get(timeline, headers=clinician).json()
        } == {"abudhabi"}
        assert consent(client, admin, third, category="Observation").status_code == 200
        assert [
            (r["type"], r["facility"])
            for r in client.get(timeline, headers=clinician).json()
            if r["facility"] != "abudhabi"
        ] == [("Observation", "dubai")]
