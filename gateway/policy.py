from datetime import datetime, timezone

from .clinical import root


def members(db, patient):
    return [
        r[0]
        for r in db.execute(
            """WITH RECURSIVE lineage(id) AS (
        SELECT id FROM patients WHERE id=? UNION ALL
        SELECT p.id FROM patients p JOIN lineage l ON p.linked_to=l.id)
        SELECT id FROM lineage""",
            (root(db, patient),),
        )
    ]


def enrolled(db, patient, facility):
    return any(
        db.execute(
            "SELECT 1 FROM identities WHERE patient=? AND facility=?", (key, facility)
        ).fetchone()
        for key in members(db, patient)
    )


def decision(db, patient, source, recipient, category, purpose):
    if purpose != "treatment":
        return False, "purpose_not_allowed", None
    if not enrolled(db, patient, recipient):
        return False, "patient_out_of_scope", None
    if db.execute(
        "SELECT count(*) FROM facilities WHERE id IN (?,?) AND enabled=1",
        (source, recipient),
    ).fetchone()[0] != len({source, recipient}):
        return False, "facility_disabled", None
    if source == recipient:
        return True, "source_local", None
    policy = db.execute(
        """SELECT * FROM consents WHERE patient=? AND source=? AND recipient=?
                         AND purpose=? AND category IN (?, '*') ORDER BY version DESC LIMIT 1""",
        (root(db, patient), source, recipient, purpose, category),
    ).fetchone()
    if not policy:
        return False, "consent_missing", None
    version, state = policy["version"], policy["state"]
    now = datetime.now(timezone.utc).isoformat()
    if state not in {"permitted", "restricted"}:
        return False, f"consent_{state}", version
    if (policy["starts"] and policy["starts"] > now) or (
        policy["ends"] and policy["ends"] <= now
    ):
        return False, "consent_outside_validity", version
    if state == "restricted" and policy["category"] != category:
        return False, "category_restricted", version
    return True, "consent_permitted", version
