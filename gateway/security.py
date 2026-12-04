import hashlib
import hmac
import secrets
import time

from typing import Annotated
from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from .db import audit, connect

ROLES = {"admin", "engineer", "clinician", "auditor", "facility"}


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    value = hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1
    )
    return f"{salt}:{value.hex()}"


DUMMY = password_hash(secrets.token_urlsafe(32))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


bearer = HTTPBearer(auto_error=False)


def principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
):
    token = credentials.credentials if credentials else ""
    if 30 <= len(token) <= 128:
        with connect() as db:
            actor = active_session(db, token)
        if actor:
            return actor
    raise HTTPException(
        401, "authentication_required", headers={"WWW-Authenticate": "Bearer"}
    )


def active_session(db, token):
    row = db.execute(
        """SELECT a.username,a.role,a.facility FROM sessions s JOIN accounts a USING(username)
           LEFT JOIN facilities f ON a.facility=f.id WHERE s.token=? AND s.expires>?
           AND a.enabled=1 AND (a.facility IS NULL OR f.enabled=1)""",
        (digest(token), time.time()),
    ).fetchone()
    return dict(row) if row else None


def require(actor, *roles):
    if actor["role"] in roles:
        return
    with connect(True) as db:
        audit(db, actor, "authorization", "denied", reason="role_forbidden")
    raise HTTPException(403, "role_forbidden")


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=1, max_length=256)


def login(body, ip):
    now = time.time()
    actor = {"username": body.username}
    token = None
    with connect(True) as db:
        db.execute("DELETE FROM login_attempts WHERE at<?", (now - 60,))
        count = db.execute(
            "SELECT count(*) FROM login_attempts WHERE ip=? AND username=?",
            (ip, body.username),
        ).fetchone()[0]
        total = db.execute(
            "SELECT count(*) FROM login_attempts WHERE ip=?", (ip,)
        ).fetchone()[0]
        if count >= 8 or total >= 60:
            audit(db, actor, "login", "denied", reason="rate_limited")
        else:
            row = db.execute(
                """SELECT a.*,f.enabled AS facility_enabled FROM accounts a
                             LEFT JOIN facilities f ON a.facility=f.id WHERE username=?""",
                (body.username,),
            ).fetchone()
            stored = row["password"] if row else DUMMY
            valid = hmac.compare_digest(
                stored, password_hash(body.password, stored.split(":")[0])
            )
            if (
                valid
                and row
                and row["enabled"]
                and (not row["facility"] or row["facility_enabled"])
            ):
                actor = {key: row[key] for key in ("username", "role", "facility")}
                token = secrets.token_urlsafe(32)
                db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
                db.execute(
                    "INSERT INTO sessions VALUES (?,?,?)",
                    (digest(token), body.username, now + 3600),
                )
                audit(db, actor, "login", "accepted")
            else:
                db.execute(
                    "INSERT INTO login_attempts VALUES (?,?,?)",
                    (now, ip, body.username),
                )
                audit(db, actor, "login", "denied", reason="invalid_credentials")
    if token:
        return {"token": token, "expires_in": 3600, "account": actor}
    if count >= 8 or total >= 60:
        raise HTTPException(429, "rate_limited", headers={"Retry-After": "60"})
    raise HTTPException(401, "invalid_credentials")
