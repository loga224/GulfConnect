import asyncio
import hashlib
import hmac
import secrets
import time

import httpx
from fastapi import HTTPException

from .clinical import canonical, json
from .db import audit, connect
from .policy import decision

PROFILES = {
    "nabidh": ("Encounter", "Condition", "Procedure", "AllergyIntolerance"),
    "malaffi": ("Observation", "DiagnosticReport"),
    "riayati": (
        "Encounter",
        "Observation",
        "DiagnosticReport",
        "MedicationRequest",
        "ServiceRequest",
    ),
}
KEY = secrets.token_urlsafe(32)
MAX_ATTEMPTS = 3


def details(db, delivery):
    return db.execute(
        """SELECT d.*, r.patient,r.payload, a.mode,a.timeout,a.resource_types,
                       f.enabled AS source_enabled,g.enabled AS recipient_enabled,
                       g.profile AS receiver_profile, f.route_enabled, u.enabled AS account_enabled,
                       u.role, u.facility AS actor_facility
                       FROM deliveries d JOIN resources r ON (r.facility,r.type,r.id)=(d.source,d.type,d.resource)
                       JOIN adapters a ON a.id=d.profile JOIN facilities f ON f.id=d.source
                       JOIN facilities g ON g.id=d.recipient JOIN accounts u ON u.username=d.actor
                       WHERE d.id=?""",
        (delivery,),
    ).fetchone()


def allowed(db, row):
    if not (
        row["source_enabled"]
        and row["recipient_enabled"]
        and row["route_enabled"]
        and row["account_enabled"]
        and row["role"] in {"engineer", "admin"}
        and row["actor_facility"] == row["source"]
        and row["receiver_profile"] == row["profile"]
    ):
        return False, "route_not_authorized", None
    route = db.execute(
        "SELECT enabled FROM routes WHERE source=? AND recipient=?",
        (row["source"], row["recipient"]),
    ).fetchone()
    if not route or not route[0]:
        return False, "destination_not_enabled", None
    return decision(
        db, row["patient"], row["source"], row["recipient"], row["type"], "treatment"
    )


async def receive(profile, delivery, signature, payload):
    if profile not in PROFILES or not hmac.compare_digest(
        (signature or "").encode(), KEY.encode()
    ):
        raise HTTPException(401, "simulator_authentication_required")
    fingerprint = hashlib.sha256(payload).hexdigest()
    with connect() as db:
        row = details(db, delivery)
        if (
            not row
            or row["status"] != "sending"
            or row["profile"] != profile
            or row["payload"].encode() != payload
        ):
            raise HTTPException(422, "unknown_or_conflicting_delivery")
        mode = row["mode"]
    if mode == "timeout":
        await asyncio.sleep(8)
        raise HTTPException(504, "simulated_timeout")
    with connect(True) as db:
        row = details(db, delivery)
        if not row or row["status"] != "sending":
            raise HTTPException(409, "delivery_not_in_progress")
        access, reason, policy = allowed(db, row)
        actor = {"username": row["actor"], "facility": row["source"]}
        audit(
            db,
            actor,
            "simulator_access",
            "accepted" if access else "denied",
            delivery,
            reason,
            policy,
            delivery,
        )
        existing = db.execute(
            "SELECT * FROM receipts WHERE delivery=?", (delivery,)
        ).fetchone()
        if not access:
            error = (403, reason)
        elif existing:
            return {
                "receipt": delivery,
                "profile": profile,
                "digest": existing["digest"],
                "received": existing["stamp"],
            }
        elif mode == "unavailable":
            error = (503, "simulated_unavailable")
        elif mode == "rate_limited":
            error = (429, "simulated_rate_limited")
        else:
            resource = json.loads(payload)
            category = row["type"]
            codings = (resource.get("code") or {}).get("coding", [])
            supported = (
                json.loads(row["resource_types"])
                if row["resource_types"]
                else PROFILES[profile]
            )
            checks = (
                category in supported
                and (
                    profile != "malaffi"
                    or any(
                        c.get("system") == "http://loinc.org" and c.get("code")
                        for c in codings
                    )
                )
                and (
                    profile != "nabidh"
                    or category != "Encounter"
                    or bool(resource.get("period"))
                )
                and (
                    profile != "riayati" or bool(resource.get("meta", {}).get("source"))
                )
            )
            if checks:
                db.execute(
                    "INSERT INTO receipts(delivery,profile,digest) VALUES (?,?,?)",
                    (delivery, profile, fingerprint),
                )
                stamp = db.execute(
                    "SELECT stamp FROM receipts WHERE delivery=?", (delivery,)
                ).fetchone()[0]
                return {
                    "receipt": delivery,
                    "profile": profile,
                    "digest": fingerprint,
                    "received": stamp,
                }
            error = (422, "illustrative_profile_rule_failed")
    raise HTTPException(*error)


def reconcile_receipt(db, row, latency=None):
    delivery = row["id"]
    stored = db.execute(
        "SELECT profile,digest,stamp FROM receipts WHERE delivery=?", (delivery,)
    ).fetchone()
    if stored is None:
        return False
    payload = row["payload"]
    valid = (
        row["attempts"] > 0
        and payload is not None
        and stored["profile"] == row["profile"]
        and stored["digest"] == hashlib.sha256(payload.encode()).hexdigest()
    )
    status = "delivered" if valid else "failed"
    detail = (
        None if valid else "Persisted receipt does not match delivery; review required"
    )
    receipt = (
        canonical(
            {
                "receipt": delivery,
                "profile": stored["profile"],
                "digest": stored["digest"],
                "received": stored["stamp"],
            }
        )
        if valid
        else None
    )
    if (row["status"], row["detail"], row["receipt"]) != (status, detail, receipt):
        db.execute(
            """UPDATE deliveries SET status=?,receipt=?,detail=?,latency=COALESCE(?,latency)
               WHERE id=?""",
            (status, receipt, detail, latency, delivery),
        )
        audit(
            db,
            {"username": row["actor"], "facility": row["source"]},
            "delivery_reconciled" if latency is None else "delivery_attempt",
            status,
            delivery,
            detail,
            correlation=delivery,
        )
    return True


def recover_interrupted(db):
    previous = db.execute(
        """SELECT d.*,p.payload FROM deliveries d JOIN receipts r ON r.delivery=d.id
           LEFT JOIN resources p ON (p.facility,p.type,p.id)=(d.source,d.type,d.resource)
           WHERE d.status<>'delivered'"""
    ).fetchall()
    for row in previous:
        reconcile_receipt(db, row)
    db.execute(
        "UPDATE deliveries SET status='pending' WHERE status='sending' AND attempts<?",
        (MAX_ATTEMPTS,),
    )
    db.execute(
        "UPDATE deliveries SET status='failed', detail='Interrupted delivery exhausted attempt budget' WHERE status='sending'"
    )


async def run(delivery, port):
    with connect(True) as db:
        row = details(db, delivery)
        if not row or row["status"] != "pending":
            return
        if reconcile_receipt(db, row):
            return
        actor = {"username": row["actor"], "facility": row["source"]}
        access, reason, policy = allowed(db, row)
        audit(
            db,
            actor,
            "delivery_access",
            "accepted" if access else "denied",
            delivery,
            reason,
            policy,
            delivery,
        )
        if not access:
            db.execute(
                "UPDATE deliveries SET status='denied',detail=? WHERE id=?",
                (reason, delivery),
            )
            return
        db.execute(
            "UPDATE deliveries SET status='sending',attempts=attempts+1 WHERE id=?",
            (delivery,),
        )
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            trust_env=False, follow_redirects=False, timeout=row["timeout"]
        ) as client:
            response = await client.post(
                f"http://127.0.0.1:{port}/simulators/{row['profile']}/{delivery}",
                content=row["payload"].encode(),
                headers={"X-Simulator-Key": KEY},
            )
            status, detail = "failed", f"Simulator HTTP {response.status_code}"
            if response.status_code in {200, 403, 422, 503, 504}:
                body = response.json()
                if isinstance(body, dict):
                    if response.status_code == 200:
                        expected = hashlib.sha256(row["payload"].encode()).hexdigest()
                        if (
                            body.get("receipt"),
                            body.get("profile"),
                            body.get("digest"),
                        ) == (delivery, row["profile"], expected) and isinstance(
                            body.get("received"), str
                        ):
                            status, detail = (
                                "failed",
                                "Simulator acknowledgment has no matching persisted receipt",
                            )
                        else:
                            detail = "Invalid simulator receipt"
                    elif isinstance(body.get("detail"), str) and body["detail"] in {
                        "route_not_authorized",
                        "destination_not_enabled",
                        "purpose_not_allowed",
                        "patient_out_of_scope",
                        "facility_disabled",
                        "consent_missing",
                        "consent_denied",
                        "consent_expired",
                        "consent_revoked",
                        "consent_outside_validity",
                        "category_restricted",
                        "illustrative_profile_rule_failed",
                        "simulated_unavailable",
                        "simulated_timeout",
                    }:
                        detail += " ? " + body["detail"]
                        if response.status_code == 403:
                            status = "denied"
    except (httpx.HTTPError, ValueError):
        status, detail = "failed", "Transport failure or ambiguous remote outcome"
    latency = (time.perf_counter() - start) * 1000
    with connect(True) as db:
        current = details(db, delivery)
        if current and reconcile_receipt(db, current, latency):
            return
        db.execute(
            "UPDATE deliveries SET status=?,detail=?,receipt=NULL,latency=? WHERE id=?",
            (status, detail, latency, delivery),
        )
        audit(
            db,
            actor,
            "delivery_attempt",
            status,
            delivery,
            detail,
            correlation=delivery,
        )


async def worker(port):
    while True:
        with connect() as db:
            pending = [
                row[0]
                for row in db.execute(
                    "SELECT id FROM deliveries WHERE status='pending' ORDER BY created LIMIT 10"
                )
            ]
        for delivery in pending:
            await run(delivery, port)
        await asyncio.sleep(0.5)
