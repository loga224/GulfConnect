import asyncio
import os
import sqlite3
from contextlib import asynccontextmanager, suppress
from datetime import timezone
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, BaseModel, Field

from . import clinical, exchange
from .db import ROOT, audit, connect, initialize, rows
from .policy import decision, enrolled, members
from .security import (
    Login,
    active_session,
    digest,
    login,
    password_hash,
    principal,
    require,
)

PORT = int(os.environ.get("GULFCONNECT_PORT", "8765"))


@asynccontextmanager
async def lifespan(app):
    initialize()
    with connect(True) as db:
        exchange.recover_interrupted(db)
    task = asyncio.create_task(exchange.worker(PORT))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="GulfConnect",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
)
Actor = Annotated[dict, Depends(principal)]
Profile = Literal["nabidh", "malaffi", "riayati"]
Id = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")]
Label = Annotated[str, Field(min_length=1, max_length=160)]


class Facility(BaseModel):
    id: Id
    name: Label
    emirate: Label
    kind: Label
    organization: Id
    profile: Profile


class FacilityUpdate(BaseModel):
    enabled: bool
    route_enabled: bool
    profile: Profile


class Account(BaseModel):
    username: Id
    role: Literal["admin", "engineer", "clinician", "auditor", "facility"]
    facility: Id | None = None


class AccountUpdate(Account):
    enabled: bool = True


class Link(BaseModel):
    source: Id
    target: Id
    reason: Annotated[str, Field(min_length=8, max_length=240)]


class Consent(BaseModel):
    patient: Id
    source: Id
    recipient: Id
    category: Id | Literal["*"]
    purpose: Literal["treatment"] = "treatment"
    state: Literal["permitted", "denied", "restricted", "expired", "revoked"]
    starts: AwareDatetime | None = None
    ends: AwareDatetime | None = None


class Route(BaseModel):
    recipient: Id
    type: Id
    resource: Id


class RoutePolicy(BaseModel):
    source: Id
    recipient: Id
    enabled: bool


class AdapterUpdate(BaseModel):
    mode: Literal["healthy", "unavailable", "rate_limited", "timeout"]
    timeout: float = Field(ge=0.2, le=5, allow_inf_nan=False)
    resources: list[Id] | None = Field(default=None, min_length=1, max_length=10)


@app.middleware("http")
async def protect(request, call_next):
    if request.headers.get("host", "").split(":")[0] not in {
        "localhost",
        "127.0.0.1",
        "testserver",
    }:
        return JSONResponse({"detail": "invalid_host"}, 400)
    if request.method in {"POST", "PUT", "PATCH"}:
        length = request.headers.get("content-length")
        if (
            length is None
            or not length.isdecimal()
            or len(length) > 8
            or int(length) > 1_048_576
        ):
            return JSONResponse({"detail": "invalid_or_oversize_content_length"}, 413)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 1_048_576:
                return JSONResponse({"detail": "request_too_large"}, 413)
            body.extend(chunk)
        request._body = bytes(body)
    response = await call_next(request)
    response.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
        }
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        {
            "detail": [
                {"field": ".".join(map(str, e["loc"])), "code": e["type"]}
                for e in exc.errors()
            ]
        },
        422,
    )


@app.exception_handler(sqlite3.IntegrityError)
async def conflict(request, exc):
    return JSONResponse({"detail": "duplicate_or_unknown_reference"}, 409)


@app.get("/docs", include_in_schema=False)
def docs():
    return HTMLResponse("""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <title>GulfConnect API</title><link rel="stylesheet" href="/api-docs/swagger-ui.css">
    <script defer src="/api-docs/swagger-ui-bundle.js"></script>
    <script defer src="/swagger-init.js"></script></head><body><div id="swagger-ui"></div></body></html>""")


@app.get("/api/health")
def health():
    with connect() as db:
        db.execute("SELECT 1").fetchone()
    return {
        "status": "ready",
        "profile": "synthetic-local",
        "fhir": "R4 exchange subset",
        "validation": clinical.validation_state(),
    }


@app.post("/api/login")
def sign_in(body: Login, request: Request):
    return login(body, request.client.host)


@app.get("/api/me")
def me(actor: Actor):
    return actor


@app.post("/api/logout")
def sign_out(actor: Actor, request: Request):
    with connect(True) as db:
        db.execute(
            "DELETE FROM sessions WHERE token=?",
            (digest(request.headers["authorization"].split(" ", 1)[1]),),
        )
        audit(db, actor, "logout", "accepted")
    return {"status": "signed_out"}


@app.get("/api/facilities")
def facilities(actor: Actor):
    with connect() as db:
        return rows(
            db,
            """SELECT f.*,EXISTS(SELECT 1 FROM deliveries d JOIN receipts r ON d.id=r.delivery
                       WHERE (d.source=f.id OR d.recipient=f.id) AND r.stamp>=datetime('now','-1 day'))
                       AND f.enabled AS connected, EXISTS(SELECT 1 FROM trusted t WHERE t.facility=f.id) AS shared_identity_trusted FROM facilities f ORDER BY name""",
        )


@app.post("/api/facilities", status_code=201)
def register(body: Facility, actor: Actor):
    require(actor, "admin")
    with connect(True) as db:
        db.execute(
            "INSERT INTO facilities(id,name,emirate,kind,organization,profile) VALUES (?,?,?,?,?,?)",
            tuple(body.model_dump().values()),
        )
        audit(db, actor, "facility_create", "accepted", body.id)
    return body


@app.put("/api/facilities/{facility}")
def facility_settings(facility: Id, body: FacilityUpdate, actor: Actor):
    require(actor, "admin")
    with connect(True) as db:
        result = db.execute(
            "UPDATE facilities SET enabled=?,route_enabled=?,profile=? WHERE id=?",
            (body.enabled, body.route_enabled, body.profile, facility),
        )
        if not result.rowcount:
            raise HTTPException(404, "facility_not_found")
        if not body.enabled:
            db.execute(
                "DELETE FROM sessions WHERE username IN (SELECT username FROM accounts WHERE facility=?)",
                (facility,),
            )
        audit(db, actor, "facility_update", "accepted", facility)
    return body


@app.put("/api/facilities/{facility}/shared-identity/{enabled}")
def trust(facility: Id, enabled: bool, actor: Actor):
    require(actor, "admin")
    with connect(True) as db:
        if not db.execute(
            "SELECT 1 FROM facilities WHERE id=?", (facility,)
        ).fetchone():
            raise HTTPException(404, "facility_not_found")
        if enabled:
            db.execute(
                "INSERT OR IGNORE INTO trusted VALUES (?,?)",
                (facility, clinical.SHARED),
            )
        else:
            db.execute(
                "DELETE FROM trusted WHERE facility=? AND system=?",
                (facility, clinical.SHARED),
            )
        audit(db, actor, "trusted_authority", "accepted", facility, str(enabled))
    return {"enabled": enabled}


@app.get("/api/accounts")
def accounts(actor: Actor):
    require(actor, "admin")
    with connect() as db:
        return rows(
            db, "SELECT username,role,facility,enabled FROM accounts ORDER BY username"
        )


@app.post("/api/accounts")
def account(body: Account, actor: Actor):
    import secrets

    require(actor, "admin")
    if (body.role in {"engineer", "clinician", "facility"} and not body.facility) or (
        body.role == "admin" and body.facility
    ):
        raise HTTPException(422, "facility_required")
    password = secrets.token_urlsafe(24)
    with connect(True) as db:
        db.execute(
            "INSERT INTO accounts(username,password,role,facility) VALUES (?,?,?,?)",
            (body.username, password_hash(password), body.role, body.facility),
        )
        audit(db, actor, "account_create", "accepted", body.username)
    return {"username": body.username, "password": password}


@app.put("/api/accounts/{username}")
def account_permissions(username: Id, body: AccountUpdate, actor: Actor):
    require(actor, "admin")
    if (
        username != body.username
        or username == actor["username"]
        or (body.role in {"engineer", "clinician", "facility"} and not body.facility)
        or (body.role == "admin" and body.facility)
    ):
        raise HTTPException(422, "invalid_account_update")
    with connect(True) as db:
        if not db.execute(
            "UPDATE accounts SET role=?,facility=?,enabled=? WHERE username=?",
            (body.role, body.facility, body.enabled, username),
        ).rowcount:
            raise HTTPException(404, "account_not_found")
        db.execute("DELETE FROM sessions WHERE username=?", (username,))
        audit(db, actor, "account_permissions", "accepted", username)
    return body


@app.post(
    "/api/submissions",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/fhir+json": {
                    "schema": {
                        "type": "object",
                        "required": ["resourceType", "type", "entry"],
                    }
                }
            },
        }
    },
)
async def ingest(request: Request, actor: Actor):
    require(actor, "engineer", "facility")
    raw = await request.body()
    token = request.headers["authorization"].split(None, 1)[1]
    try:
        result = await asyncio.to_thread(clinical.submit, actor, raw, token)
    except clinical.SubmissionSessionInvalid:
        raise HTTPException(401, "authentication_required") from None
    return JSONResponse(result, 422 if result["status"] == "rejected" else 200)


@app.get("/api/demo-bundle")
def generated_bundle(actor: Actor):
    from .demo import bundle

    require(actor, "engineer")
    index = 1000000 + uuid4().int % 900000000
    return Response(
        clinical.canonical(bundle(index, actor["facility"])),
        media_type="application/fhir+json",
    )


@app.get("/api/submissions")
def quality(actor: Actor, outcome: str = Query("", max_length=40)):
    require(actor, "admin", "engineer", "auditor")
    with connect() as db:
        return rows(
            db,
            """SELECT * FROM submissions WHERE (? IS NULL OR facility=?) AND (?='' OR status=?)
                       ORDER BY rowid DESC LIMIT 200""",
            (actor["facility"], actor["facility"], outcome, outcome),
        )


@app.get("/api/patients")
def patients(actor: Actor, q: str = Query("", max_length=120)):
    require(actor, "admin", "engineer", "clinician")
    with connect(True) as db:
        if actor["facility"] is None:
            results = rows(
                db,
                """SELECT p.id,p.name,p.birth,p.linked_to FROM patients p
                           WHERE instr(lower(p.name),lower(?))>0 OR EXISTS (
                           SELECT 1 FROM identities i WHERE i.patient=p.id AND instr(lower(i.value),lower(?))>0)
                           ORDER BY p.name LIMIT 100""",
                (q, q),
            )
        else:
            results = rows(
                db,
                """WITH RECURSIVE local_records(id,name,birth,matched) AS (
                SELECT r.patient,COALESCE(json_extract(r.payload,'$.name[0].text'),
                    NULLIF(trim(COALESCE(json_extract(r.payload,'$.name[0].given[0]'),'') || ' ' ||
                        COALESCE(json_extract(r.payload,'$.name[0].family'),'')),''),'Unnamed patient'),
                    json_extract(r.payload,'$.birthDate'),
                    instr(lower(COALESCE(json_extract(r.payload,'$.name'),' ')),lower(?))>0 OR EXISTS (
                      SELECT 1 FROM identities i WHERE i.facility=r.facility AND i.patient=r.patient
                        AND instr(lower(i.value),lower(?))>0)
                FROM resources r WHERE r.facility=? AND r.type='Patient'
                UNION SELECT p.linked_to,l.name,l.birth,l.matched FROM local_records l
                    JOIN patients p ON p.id=l.id WHERE p.linked_to IS NOT NULL)
                SELECT l.id,min(l.name) AS name,min(l.birth) AS birth,NULL AS linked_to
                FROM local_records l JOIN patients p USING(id) WHERE p.linked_to IS NULL AND (l.matched=1 OR instr(lower(l.name),lower(?))>0)
                GROUP BY l.id ORDER BY name LIMIT 100""",
                (q, q, actor["facility"], q),
            )
        audit(db, actor, "patient_search", "accepted")
    return results


@app.get("/api/identity-candidates")
def identity_candidates(actor: Actor):
    require(actor, "admin")
    with connect() as db:
        return rows(
            db,
            """SELECT a.patient AS source, b.patient AS target, a.facility AS source_facility,
                       b.facility AS target_facility, p.name, p.birth
                       FROM identities a JOIN identities b ON a.system=b.system AND a.value=b.value AND a.facility<b.facility
                       JOIN patients p ON p.id=a.patient JOIN patients q ON q.id=b.patient
                       WHERE a.patient != b.patient AND p.linked_to IS NULL AND q.linked_to IS NULL
                       GROUP BY a.patient,b.patient,a.facility,b.facility ORDER BY p.name LIMIT 100""",
        )


@app.get("/api/patients/{patient}/identity")
def identity(patient: Id, actor: Actor):
    require(actor, "admin", "engineer")
    with connect(True) as db:
        lineage = members(db, patient)
        visible = bool(lineage) and (
            actor["role"] == "admin" or enrolled(db, patient, actor["facility"])
        )
        audit(db, actor, "identity_view", "accepted" if visible else "denied", patient)
        result = []
        if visible:
            for key in lineage:
                result.extend(
                    rows(
                        db,
                        "SELECT * FROM identities WHERE patient=? AND (? IS NULL OR facility=?)",
                        (key, actor["facility"], actor["facility"]),
                    )
                )
    if not visible:
        raise HTTPException(404, "patient_not_available")
    return result


@app.post("/api/identity-links")
def link(body: Link, actor: Actor):
    require(actor, "admin")
    with connect(True) as db:
        source, target = clinical.root(db, body.source), clinical.root(db, body.target)
        if source == target or not members(db, source) or not members(db, target):
            raise HTTPException(409, "invalid_identity_link")
        births = {
            db.execute("SELECT birth FROM patients WHERE id=?", (key,)).fetchone()[0]
            for key in (source, target)
        } - {None}
        if len(births) > 1:
            raise HTTPException(409, "identity_birth_date_conflict")
        if births:
            db.execute(
                "UPDATE patients SET birth=COALESCE(birth,?) WHERE id=?",
                (next(iter(births)), target),
            )
        for key in [*members(db, source), *members(db, target)]:
            if db.execute("SELECT 1 FROM consents WHERE patient=?", (key,)).fetchone():
                raise HTTPException(
                    409, "link_review_requires_patients_without_consent_history"
                )
        db.execute("UPDATE patients SET linked_to=? WHERE id=?", (target, source))
        audit(
            db, actor, "identity_link", "accepted", source, f"{target} | {body.reason}"
        )
    return {"source": source, "target": target}


def clinical_summary(payload):
    concept = payload.get("code") or payload.get("medicationCodeableConcept") or {}
    coding = next(iter(concept.get("coding", [])), {})
    label = concept.get("text") or coding.get("display") or coding.get("code")
    quantity = payload.get("valueQuantity", {})
    value = quantity.get("value")
    if value is not None:
        result = f"{value} {quantity.get('unit') or quantity.get('code') or ''}".strip()
        return f"{label} · {result}" if label else result
    return label or payload.get("status")


@app.get("/api/patients/{patient}/records")
def timeline(
    patient: Id,
    request: Request,
    actor: Actor,
    purpose: str = Query("treatment", max_length=40),
):
    require(actor, "clinician", "facility")
    granted = []
    correlation = str(uuid4())
    with connect(True) as db:
        if (
            active_session(db, request.headers["authorization"].split(None, 1)[1])
            != actor
        ):
            raise HTTPException(401, "authentication_required")
        visible = enrolled(db, patient, actor["facility"])
        if not visible:
            audit(
                db,
                actor,
                "record_access",
                "denied",
                patient,
                "patient_out_of_scope",
                correlation=correlation,
            )
        else:
            keys = members(db, patient)
            placeholders = ",".join("?" for _ in keys)
            records = rows(
                db,
                f"""SELECT r.*,f.name AS source_name,s.created AS received
                            FROM resources r JOIN facilities f ON f.id=r.facility JOIN submissions s ON s.id=r.submission
                            WHERE r.patient IN ({placeholders}) ORDER BY COALESCE(julianday(r.event),julianday(s.created)) DESC""",
                keys,
            )
            for r in records:
                ok, reason, policy = decision(
                    db, patient, r["facility"], actor["facility"], r["type"], purpose
                )
                target = "/".join((patient, r["facility"], r["type"], r["id"]))
                audit(
                    db,
                    actor,
                    "record_access",
                    "accepted" if ok else "denied",
                    target,
                    reason,
                    policy,
                    correlation,
                )
                if ok:
                    r["payload_json"] = r["payload"]
                    r["payload"] = clinical.json.loads(
                        r["payload"], parse_float=clinical.ClinicalDecimal
                    )
                    r["summary"] = clinical_summary(r["payload"])
                    granted.append(r)
    if not visible:
        raise HTTPException(404, "patient_not_available")
    return Response(clinical.canonical(granted), media_type="application/json")


@app.get("/api/consents")
def consents(actor: Actor):
    require(actor, "admin", "auditor")
    with connect() as db:
        return rows(
            db,
            "SELECT * FROM consents WHERE (? IS NULL OR source=? OR recipient=?) ORDER BY version DESC LIMIT 300",
            (actor["facility"], actor["facility"], actor["facility"]),
        )


@app.post("/api/consents")
def consent(body: Consent, actor: Actor):
    require(actor, "admin")
    if (
        body.source == body.recipient
        or body.category not in clinical.TYPES | {"*"}
        or (body.state == "restricted" and body.category == "*")
        or (body.starts and body.ends and body.starts >= body.ends)
    ):
        raise HTTPException(422, "invalid_consent_scope")
    starts = body.starts.astimezone(timezone.utc).isoformat() if body.starts else None
    ends = body.ends.astimezone(timezone.utc).isoformat() if body.ends else None
    with connect(True) as db:
        patient = clinical.root(db, body.patient)
        if not enrolled(db, patient, body.source) or not enrolled(
            db, patient, body.recipient
        ):
            raise HTTPException(422, "both_facilities_must_have_patient_identity")
        version = db.execute(
            """INSERT INTO consents(patient,source,recipient,category,purpose,state,starts,ends,actor)
                            VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                patient,
                body.source,
                body.recipient,
                body.category,
                body.purpose,
                body.state,
                starts,
                ends,
                actor["username"],
            ),
        ).lastrowid
        audit(db, actor, "consent_change", "accepted", patient, body.state, version)
    return {"version": version, "state": body.state}


@app.get("/api/profiles")
def profiles(actor: Actor):
    require(actor, "admin", "engineer", "auditor")
    rules = {
        "nabidh": "Encounter requires period",
        "malaffi": "LOINC coding required",
        "riayati": "Resource meta.source required",
    }
    with connect() as db:
        return [
            dict(
                row,
                endpoint="/simulators/" + row["id"],
                rule=rules[row["id"]],
                resources=clinical.json.loads(row["resource_types"])
                if row["resource_types"]
                else exchange.PROFILES[row["id"]],
            )
            for row in rows(db, "SELECT * FROM adapters ORDER BY id")
        ]


@app.put("/api/profiles/{profile}")
def profile_settings(profile: Profile, body: AdapterUpdate, actor: Actor):
    require(actor, "admin")
    with connect(True) as db:
        if body.resources and (
            not set(body.resources) <= set(exchange.PROFILES[profile])
            or len(set(body.resources)) != len(body.resources)
        ):
            raise HTTPException(422, "resource_scope_outside_profile")
        resource_types = clinical.canonical(body.resources) if body.resources else None
        db.execute(
            "UPDATE adapters SET mode=?,timeout=?,resource_types=COALESCE(?,resource_types) WHERE id=?",
            (body.mode, body.timeout, resource_types, profile),
        )
        audit(db, actor, "profile_update", "accepted", profile)
    return body


@app.get("/api/routes")
def route_policies(actor: Actor):
    require(actor, "admin", "engineer", "auditor")
    with connect() as db:
        return rows(
            db,
            "SELECT * FROM routes WHERE (? IS NULL OR source=?) ORDER BY source,recipient",
            (actor["facility"], actor["facility"]),
        )


@app.put("/api/routes")
def configure_route(body: RoutePolicy, actor: Actor):
    require(actor, "admin")
    if body.source == body.recipient:
        raise HTTPException(422, "cross_facility_destination_required")
    with connect(True) as db:
        db.execute(
            """INSERT INTO routes VALUES (?,?,?) ON CONFLICT(source,recipient)
                   DO UPDATE SET enabled=excluded.enabled""",
            (body.source, body.recipient, body.enabled),
        )
        audit(
            db,
            actor,
            "routing_policy",
            "accepted",
            body.source + "/" + body.recipient,
            str(body.enabled),
        )
    return body


@app.get("/api/deliveries")
def deliveries(actor: Actor, outcome: str = Query("", max_length=40)):
    require(actor, "admin", "engineer", "auditor")
    with connect() as db:
        return rows(
            db,
            """SELECT * FROM deliveries WHERE (? IS NULL OR source=? OR (recipient=? AND status='delivered')) AND (?='' OR status=?)
                       ORDER BY rowid DESC LIMIT 200""",
            (actor["facility"], actor["facility"], actor["facility"], outcome, outcome),
        )


@app.post("/api/deliveries", status_code=202)
def route(body: Route, actor: Actor):
    require(actor, "engineer", "admin")
    facility = actor["facility"]
    key = str(uuid4())
    with connect(True) as db:
        resource = db.execute(
            "SELECT patient FROM resources WHERE (facility,type,id)=(?,?,?)",
            (facility, body.type, body.resource),
        ).fetchone()
        recipient = db.execute(
            "SELECT profile FROM facilities WHERE id=?", (body.recipient,)
        ).fetchone()
        if (
            not resource
            or not resource[0]
            or not recipient
            or body.type not in clinical.FIELDS
            or facility == body.recipient
        ):
            raise HTTPException(422, "invalid_route_scope")
        existing = db.execute(
            "SELECT id,status FROM deliveries WHERE (source,recipient,type,resource,profile)=(?,?,?,?,?)",
            (facility, body.recipient, body.type, body.resource, recipient[0]),
        ).fetchone()
        if existing:
            return dict(existing)
        db.execute(
            "INSERT INTO deliveries(id,source,recipient,type,resource,profile,actor) VALUES (?,?,?,?,?,?,?)",
            (
                key,
                facility,
                body.recipient,
                body.type,
                body.resource,
                recipient[0],
                actor["username"],
            ),
        )
        row = exchange.details(db, key)
        allowed, reason, version = exchange.allowed(db, row)
        status = "pending" if allowed else "denied"
        if not allowed:
            db.execute(
                "UPDATE deliveries SET status='denied',detail=? WHERE id=?",
                (reason, key),
            )
        audit(
            db,
            actor,
            "route_queued",
            "accepted" if allowed else "denied",
            key,
            reason,
            version,
            key,
        )
    return {"id": key, "status": status}


@app.post("/api/deliveries/{delivery}/retry", status_code=202)
def retry(delivery: Id, actor: Actor):
    require(actor, "admin", "engineer")
    with connect(True) as db:
        row = exchange.details(db, delivery)
        if not row or (actor["role"] != "admin" and actor["facility"] != row["source"]):
            raise HTTPException(404, "delivery_not_available")
        if row["status"] != "delivered" and exchange.reconcile_receipt(db, row):
            current = exchange.details(db, delivery)
            return {"id": delivery, "status": current["status"]}
        if (
            row["status"] not in {"failed", "denied"}
            or row["attempts"] >= exchange.MAX_ATTEMPTS
        ):
            raise HTTPException(409, "delivery_not_retryable")
        allowed, reason, version = exchange.allowed(db, row)
        status = "pending" if allowed else "denied"
        db.execute(
            "UPDATE deliveries SET status=?,detail=? WHERE id=?",
            (status, None if allowed else reason, delivery),
        )
        audit(
            db,
            actor,
            "delivery_retry",
            "accepted" if allowed else "denied",
            delivery,
            reason,
            version,
            delivery,
        )
    return {"id": delivery, "status": status}


@app.post("/simulators/{profile}/{delivery}")
async def simulator(profile: Profile, delivery: Id, request: Request):
    return await exchange.receive(
        profile, delivery, request.headers.get("x-simulator-key"), await request.body()
    )


@app.get("/api/audit")
def audit_log(
    actor: Actor,
    q: str = Query("", max_length=120),
    outcome: str = Query("", max_length=40),
):
    require(actor, "admin", "auditor")
    with connect() as db:
        return rows(
            db,
            """SELECT * FROM audit WHERE (? IS NULL OR facility=?) AND
                       (?='' OR outcome=?) AND instr(lower(action || ' ' || coalesce(actor,'') || ' ' ||
                       coalesce(target,'') || ' ' || coalesce(reason,'')),lower(?))>0
                       ORDER BY id DESC LIMIT 500""",
            (actor["facility"], actor["facility"], outcome, outcome, q),
        )


@app.get("/api/dashboard")
def dashboard(actor: Actor):
    require(actor, "admin", "engineer", "auditor")
    with connect() as db:
        facility = actor["facility"]
        queries = {
            "Facilities": ("facilities", "1", ()),
            "Connected facilities": (
                "facilities f",
                "enabled=1 AND EXISTS(SELECT 1 FROM deliveries d JOIN receipts r ON r.delivery=d.id WHERE (d.source=f.id OR d.recipient=f.id) AND r.stamp>=datetime('now','-1 day'))",
                (),
            ),
            "Patients": (
                "patients",
                """linked_to IS NULL AND (? IS NULL OR id IN (WITH RECURSIVE scope(id) AS (
                    SELECT patient FROM identities WHERE facility=?
                    UNION SELECT p.linked_to FROM patients p JOIN scope s USING(id) WHERE p.linked_to IS NOT NULL
                ) SELECT id FROM scope))""",
                (facility, facility),
            ),
            "Clinical resources": (
                "resources",
                "patient IS NOT NULL AND type!='Patient' AND (? IS NULL OR facility=?)",
                (facility, facility),
            ),
        }
        for label, status in [("Submissions", None), ("Rejected", "rejected")]:
            queries[label] = (
                "submissions",
                "(? IS NULL OR facility=?) AND (? IS NULL OR status=?)",
                (facility, facility, status, status),
            )
        for label, status in [
            ("Delivered", "delivered"),
            ("Failed", "failed"),
            ("Pending", "pending"),
        ]:
            queries[label] = (
                "deliveries",
                "(? IS NULL OR source=? OR (recipient=? AND status='delivered')) AND status=?",
                (facility, facility, facility, status),
            )
        for label, status in [
            ("Authorized reads", "accepted"),
            ("Denied reads", "denied"),
        ]:
            queries[label] = (
                "audit",
                "(? IS NULL OR facility=?) AND action='record_access' AND outcome=?",
                (facility, facility, status),
            )
        counts = {
            label: db.execute(
                f"SELECT count(*) FROM {table} WHERE {where}", params
            ).fetchone()[0]
            for label, (table, where, params) in queries.items()
        }
        volume = rows(
            db,
            "SELECT profile,count(*) AS count FROM deliveries WHERE (? IS NULL OR source=? OR (recipient=? AND status='delivered')) GROUP BY profile",
            (facility, facility, facility),
        )
        latency = db.execute(
            "SELECT avg(latency) FROM submissions WHERE (? IS NULL OR facility=?)",
            (facility, facility),
        ).fetchone()[0]
        recent = rows(
            db,
            "SELECT id,profile,status,created FROM deliveries WHERE (? IS NULL OR source=? OR (recipient=? AND status='delivered')) ORDER BY rowid DESC LIMIT 8",
            (facility, facility, facility),
        )
        distribution = rows(
            db,
            """SELECT state,count(*) AS count FROM consents WHERE version IN (
            SELECT max(version) FROM consents WHERE (? IS NULL OR source=? OR recipient=?)
            GROUP BY patient,source,recipient,purpose,category) GROUP BY state""",
            (facility, facility, facility),
        )
    return {
        "counts": counts,
        "volume": volume,
        "latency": latency,
        "recent": recent,
        "consent": distribution,
    }


dist = ROOT / "frontend" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
