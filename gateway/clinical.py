import hashlib
import re
import time
from datetime import date
from decimal import Decimal, InvalidOperation
from threading import Lock
from uuid import uuid4

import simplejson as json
from pydantic import ValidationError

from .db import audit, connect
from .security import active_session

FIELDS = {
    "Encounter": "subject",
    "Observation": "subject",
    "DiagnosticReport": "subject",
    "Condition": "subject",
    "AllergyIntolerance": "patient",
    "MedicationRequest": "subject",
    "Procedure": "subject",
    "ServiceRequest": "subject",
}
TYPES = set(FIELDS) | {"Patient", "Organization", "Practitioner"}
LOCAL = "https://gulfconnect.example/id/mrn"
SHARED = "https://gulfconnect.example/id/synthetic-national"


_model_lock = Lock()
_bundle_model = None
_validation_state = "cold"


def validation_state():
    return _validation_state


def bundle_model():
    global _bundle_model, _validation_state
    with _model_lock:
        if _bundle_model is None:
            _validation_state = "loading"
            try:
                from fhircraft import R4

                _bundle_model = R4.Bundle
            except Exception:
                _validation_state = "failed"
                raise
            _validation_state = "ready"
        return _bundle_model


class SubmissionSessionInvalid(Exception):
    pass


class ClinicalDecimal(Decimal):
    def __str__(self):
        return format(self, "f")


class Rejection(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), use_decimal=True)


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Rejection("duplicate JSON property")
        result[key] = value
    return result


def nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from nodes(child)


def check_numeric(value):
    if isinstance(value, Decimal):
        decimal = value.as_tuple()
        if (
            not value.is_finite()
            or len(decimal.digits) > 100
            or abs(decimal.exponent) > 100
            or abs(value.adjusted()) > 100
        ):
            raise Rejection("Clinical decimal exceeds supported precision or scale")
    elif type(value) is int and value.bit_length() > 333:
        raise Rejection("Clinical integer exceeds supported range")
    elif isinstance(value, list):
        for item in value:
            check_numeric(item)


def check_calendar(value, field):
    if not isinstance(value, str) or not (
        field.endswith(("Date", "DateTime", "Instant"))
        or field
        in {
            "date",
            "issued",
            "authoredOn",
            "lastUpdated",
            "timestamp",
            "start",
            "end",
            "created",
            "creation",
            "when",
        }
    ):
        return
    parts = re.match(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?(?:T|$)", value)
    if parts is None:
        return  # The resource model checks FHIR lexical form.
    year, month, day = parts.groups()
    try:
        date(int(year), int(month or 1), int(day or 1))
    except ValueError as exc:
        raise Rejection("Clinical timestamp has an invalid calendar date") from exc


def check_primitive_types(source, validated):
    """Prevent model coercion from accepting a non-FHIR JSON primitive."""
    if isinstance(source, dict) and isinstance(validated, dict):
        for key, value in source.items():
            if key in validated:
                check_primitive_types(value, validated[key])
    elif isinstance(source, list) and isinstance(validated, list):
        for value, typed in zip(source, validated):
            check_primitive_types(value, typed)
    elif type(validated) in {bool, int}:
        if type(source) is not type(validated):
            raise Rejection("FHIR boolean or integer has an invalid JSON type")
    elif isinstance(validated, (Decimal, float)):
        if type(source) is not int and not isinstance(source, Decimal):
            raise Rejection("FHIR decimal must be a JSON number")


def parse(raw):
    try:
        bundle = json.loads(
            raw.decode(), parse_float=ClinicalDecimal, object_pairs_hook=unique
        )
    except (ValueError, RecursionError, InvalidOperation) as exc:
        raise Rejection("Invalid JSON") from exc
    if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle":
        raise Rejection("FHIR Bundle required")
    entries = bundle.get("entry")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 100:
        raise Rejection("Expected 1–100 Bundle entries")
    if bundle.get("type") not in ("collection", "transaction"):
        raise Rejection("Unsupported Bundle type")
    aliases = {}
    for entry in entries:
        resource = entry.get("resource") if isinstance(entry, dict) else None
        if not isinstance(resource, dict):
            raise Rejection("Missing entry resource")
        kind, key = resource.get("resourceType"), resource.get("id")
        if not isinstance(kind, str) or kind not in TYPES:
            raise Rejection("Unsupported resource type")
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", key):
            raise Rejection("Invalid resource id")
        reference = f"{kind}/{key}"
        full = entry.get("fullUrl", reference)
        if not isinstance(full, str) or reference in aliases or full in aliases:
            raise Rejection("Ambiguous reference")
        aliases[reference] = aliases[full] = reference
        if bundle["type"] == "transaction" and entry.get("request") != {
            "method": "POST",
            "url": kind,
        }:
            raise Rejection("Only unconditional POST transaction entries are supported")
        if bundle["type"] == "collection" and "request" in entry:
            raise Rejection("Unexpected resource request")
    try:
        for node in nodes(bundle):
            for field, value in node.items():
                check_numeric(value)
                check_calendar(value, field)
            if any(value is None for value in node.values()):
                raise Rejection("FHIR properties cannot contain JSON null")
            if (
                node.get("contained")
                or node.get("modifierExtension")
                or node.get("implicitRules")
            ):
                raise Rejection("Unsupported modifier or contained resource")
            if (
                isinstance(node.get("reference"), str)
                and node["reference"] not in aliases
            ):
                raise Rejection("Unresolved resource reference")
        model = bundle_model().model_validate(bundle)
        check_primitive_types(bundle, model.model_dump(mode="python", by_alias=True))
    except ValidationError as exc:
        issues = [
            ".".join(
                map(str, e["loc"][:-1] if e["type"] == "extra_forbidden" else e["loc"])
            )
            + " ("
            + e["type"]
            + ")"
            for e in exc.errors()[:8]
        ]
        raise Rejection("Resource structure: " + ", ".join(issues)) from exc
    except RecursionError as exc:
        raise Rejection("Excessive resource nesting") from exc
    return bundle, aliases


def root(db, patient):
    while patient:
        row = db.execute(
            "SELECT linked_to FROM patients WHERE id=?", (patient,)
        ).fetchone()
        if not row or not row[0]:
            return patient
        patient = row[0]
    return None


def identity(db, facility, resource):
    pairs = set()
    candidates = set()
    for item in resource.get("identifier", []):
        system, value = item.get("system"), item.get("value")
        if not isinstance(system, str) or not re.fullmatch(
            r"(https?://[^/\s]+\S*|urn:[^\s]+)", system
        ):
            raise Rejection("Invalid patient identifier system")
        if not isinstance(value, str) or not value.strip() or len(value) > 160:
            raise Rejection("Invalid identifier value")
        if system == SHARED and not re.fullmatch(r"SYNTH-[A-Z0-9-]{1,50}", value):
            raise Rejection("Invalid synthetic identifier")
        pairs.add((system, value))
        matches = db.execute(
            "SELECT patient FROM identities WHERE facility=? AND system=? AND value=?",
            (facility, system, value),
        )
        candidates.update(root(db, r[0]) for r in matches)
        if (
            system == SHARED
            and db.execute(
                "SELECT 1 FROM trusted WHERE facility=? AND system=?",
                (facility, system),
            ).fetchone()
        ):
            matches = db.execute(
                """SELECT i.patient FROM identities i JOIN trusted t USING(facility,system)
                                 WHERE i.system=? AND i.value=?""",
                (system, value),
            )
            candidates.update(root(db, r[0]) for r in matches)
    if not any(s != SHARED for s, _ in pairs):
        raise Rejection("Source-local patient identifier required")
    prior = db.execute(
        "SELECT patient FROM source_patients WHERE facility=? AND source_id=?",
        (facility, resource["id"]),
    ).fetchone()
    if len(candidates) > 1 or (prior and candidates != {root(db, prior[0])}):
        raise Rejection("Ambiguous patient identity")
    birth = resource.get("birthDate")
    if candidates:
        patient = next(iter(candidates))
        existing = db.execute(
            "SELECT birth FROM patients WHERE id=?", (patient,)
        ).fetchone()[0]
        if birth and existing and existing != birth:
            raise Rejection("Conflicting patient birth date")
        if birth and not existing:
            db.execute("UPDATE patients SET birth=? WHERE id=?", (birth, patient))
    else:
        patient = str(uuid4())
        name = next(iter(resource.get("name", [])), {})
        label = (
            name.get("text")
            or " ".join([*name.get("given", []), name.get("family", "")]).strip()
        )
        db.execute(
            "INSERT INTO patients(id,name,birth) VALUES (?,?,?)",
            (patient, label or "Unnamed patient", birth),
        )
    for system, value in pairs:
        db.execute(
            "INSERT OR IGNORE INTO identities VALUES (?,?,?,?)",
            (facility, system, value, patient),
        )
    db.execute(
        "INSERT OR IGNORE INTO source_patients VALUES (?,?,?)",
        (facility, resource["id"], patient),
    )
    return patient


def persist(db, facility, submission, bundle, aliases):
    resources = [e["resource"] for e in bundle["entry"]]
    patients = [r for r in resources if r["resourceType"] == "Patient"]
    if len(patients) != 1:
        raise Rejection("Exactly one Patient is required")
    patient = identity(db, facility, patients[0])
    patient_ref = "Patient/" + patients[0]["id"]
    for r in resources:
        kind, key = r["resourceType"], r["id"]
        if (
            kind in FIELDS
            and aliases.get((r.get(FIELDS[kind]) or {}).get("reference")) != patient_ref
        ):
            raise Rejection("Clinical resource requires the Bundle Patient")
        if kind == "Organization":
            org = db.execute(
                "SELECT organization FROM facilities WHERE id=?", (facility,)
            ).fetchone()[0]
            if not any(i.get("value") == org for i in r.get("identifier", [])):
                raise Rejection("Organization provenance mismatch")
        if kind == "DiagnosticReport":
            if any(
                not aliases.get(ref.get("reference"), "").startswith("Observation/")
                for ref in r.get("result", [])
            ):
                raise Rejection("DiagnosticReport result must reference an Observation")
        event = (
            r.get("effectiveDateTime")
            or r.get("performedDateTime")
            or r.get("recordedDate")
            or r.get("authoredOn")
            or r.get("onsetDateTime")
            or (r.get("period") or r.get("effectivePeriod") or {}).get("start")
        )
        payload = canonical(r)
        prior = db.execute(
            "SELECT payload FROM resources WHERE facility=? AND type=? AND id=?",
            (facility, kind, key),
        ).fetchone()
        if prior and prior[0] != payload:
            raise Rejection("Conflicting existing resource")
        if not prior:
            owner = patient if kind in FIELDS or kind == "Patient" else None
            db.execute(
                "INSERT INTO resources VALUES (?,?,?,?,?,?,?)",
                (facility, kind, key, owner, payload, submission, event),
            )


LOCAL_CODES = {
    "http://loinc.org": {"2345-7"},
    "http://unitsofmeasure.org": {"mg/dL"},
    "http://terminology.hl7.org/CodeSystem/v3-ActCode": {"AMB"},
}


def terminology_note(bundle):
    unverified = set()
    for node in nodes(bundle["entry"]):
        system, code = node.get("system"), node.get("code")
        if (
            isinstance(system, str)
            and isinstance(code, str)
            and code not in LOCAL_CODES.get(system, ())
        ):
            unverified.add(system)
    if unverified:
        return f"{len(unverified)} coding system(s) contain codes outside the local demonstration subset"
    return None


def submit(actor, raw, token=None):
    started = time.perf_counter()
    key = str(uuid4())
    fingerprint = hashlib.sha256(raw).hexdigest()
    facility = actor["facility"]
    try:
        bundle, aliases = parse(raw)
        fingerprint = hashlib.sha256(canonical(bundle).encode()).hexdigest()
        parse_error = None
    except Rejection as exc:
        parse_error = str(exc)
    with connect(True) as db:
        if token is not None and active_session(db, token) != actor:
            raise SubmissionSessionInvalid
        db.execute("SAVEPOINT ingestion")
        try:
            if parse_error:
                raise Rejection(parse_error)
            duplicate = db.execute(
                "SELECT id FROM submissions WHERE facility=? AND digest=? AND status='accepted'",
                (facility, fingerprint),
            ).fetchone()
            if duplicate:
                audit(db, actor, "submission", "duplicate", duplicate[0])
                return {
                    "id": duplicate[0],
                    "status": "duplicate",
                    "digest": fingerprint,
                }
            db.execute(
                "INSERT INTO submissions(id,facility,digest,status) VALUES (?,?,?,'accepted')",
                (key, facility, fingerprint),
            )
            persist(db, facility, key, bundle, aliases)
            status, detail = "accepted", terminology_note(bundle)
        except Rejection as exc:
            db.execute("ROLLBACK TO ingestion")
            status, detail = "rejected", str(exc)
            db.execute(
                "INSERT INTO submissions(id,facility,digest,status,detail) VALUES (?,?,?,?,?)",
                (key, facility, fingerprint, status, detail),
            )
        db.execute("RELEASE ingestion")
        db.execute(
            "UPDATE submissions SET latency=?,detail=? WHERE id=?",
            ((time.perf_counter() - started) * 1000, detail, key),
        )
        audit(db, actor, "submission", status, key, detail, correlation=key)
    return {"id": key, "status": status, "detail": detail, "digest": fingerprint}
