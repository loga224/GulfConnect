import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = """
CREATE TABLE IF NOT EXISTS facilities(id TEXT PRIMARY KEY, name TEXT NOT NULL, emirate TEXT NOT NULL,
 kind TEXT NOT NULL, organization TEXT UNIQUE NOT NULL, profile TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
 created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, route_enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS accounts(username TEXT PRIMARY KEY, password TEXT NOT NULL, role TEXT NOT NULL,
 facility TEXT REFERENCES facilities(id), enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, username TEXT REFERENCES accounts(username), expires REAL);
CREATE TABLE IF NOT EXISTS login_attempts(at REAL NOT NULL, ip TEXT NOT NULL, username TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS patients(id TEXT PRIMARY KEY, name TEXT NOT NULL, birth TEXT, linked_to TEXT REFERENCES patients(id));
CREATE TABLE IF NOT EXISTS identities(facility TEXT REFERENCES facilities(id), system TEXT, value TEXT,
 patient TEXT REFERENCES patients(id), PRIMARY KEY(facility, system, value));
CREATE TABLE IF NOT EXISTS trusted(facility TEXT REFERENCES facilities(id), system TEXT,
 PRIMARY KEY(facility, system));
CREATE TABLE IF NOT EXISTS submissions(id TEXT PRIMARY KEY, facility TEXT REFERENCES facilities(id), digest TEXT,
 status TEXT NOT NULL, detail TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, latency REAL);
CREATE INDEX IF NOT EXISTS submission_digest ON submissions(facility,digest,status);
CREATE TABLE IF NOT EXISTS resources(facility TEXT REFERENCES facilities(id), type TEXT, id TEXT,
 patient TEXT REFERENCES patients(id), payload TEXT NOT NULL, submission TEXT REFERENCES submissions(id),
 event TEXT, PRIMARY KEY(facility,type,id));
CREATE INDEX IF NOT EXISTS resource_patient ON resources(patient);
CREATE TABLE IF NOT EXISTS source_patients(facility TEXT REFERENCES facilities(id), source_id TEXT, patient TEXT REFERENCES patients(id), PRIMARY KEY(facility,source_id));
CREATE TABLE IF NOT EXISTS consents(version INTEGER PRIMARY KEY AUTOINCREMENT, patient TEXT REFERENCES patients(id),
 source TEXT REFERENCES facilities(id), recipient TEXT REFERENCES facilities(id), category TEXT NOT NULL,
 purpose TEXT NOT NULL, state TEXT NOT NULL, starts TEXT, ends TEXT, actor TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS adapters(id TEXT PRIMARY KEY, mode TEXT NOT NULL DEFAULT 'healthy', timeout REAL NOT NULL DEFAULT 2, resource_types TEXT);
CREATE TABLE IF NOT EXISTS routes(source TEXT REFERENCES facilities(id), recipient TEXT REFERENCES facilities(id),
 enabled INTEGER NOT NULL, PRIMARY KEY(source,recipient));
CREATE TABLE IF NOT EXISTS deliveries(id TEXT PRIMARY KEY, source TEXT REFERENCES facilities(id), recipient TEXT REFERENCES facilities(id),
 type TEXT, resource TEXT, profile TEXT REFERENCES adapters(id), actor TEXT REFERENCES accounts(username),
 status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0, detail TEXT, receipt TEXT,
 latency REAL, created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(source,recipient,type,resource,profile));
CREATE TABLE IF NOT EXISTS receipts(delivery TEXT PRIMARY KEY REFERENCES deliveries(id), profile TEXT, digest TEXT,
 stamp TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, stamp TEXT DEFAULT CURRENT_TIMESTAMP,
 actor TEXT, facility TEXT, action TEXT NOT NULL, outcome TEXT NOT NULL, target TEXT, reason TEXT, policy INTEGER, correlation TEXT);
"""


@contextmanager
def connect(write=False):
    path = Path(os.environ.get("GULFCONNECT_DB", ROOT / "runtime" / "demo.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def initialize():
    with connect(True) as db:
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        if "correlation" not in {
            column["name"] for column in db.execute("PRAGMA table_info(audit)")
        }:
            db.execute("ALTER TABLE audit ADD COLUMN correlation TEXT")
        if "resource_types" not in {
            column["name"] for column in db.execute("PRAGMA table_info(adapters)")
        }:
            db.execute("ALTER TABLE adapters ADD COLUMN resource_types TEXT")
        for profile in ("nabidh", "malaffi", "riayati"):
            db.execute("INSERT OR IGNORE INTO adapters(id) VALUES (?)", (profile,))


def rows(db, query, params=()):
    return [dict(row) for row in db.execute(query, params)]


def audit(
    db, actor, action, outcome, target=None, reason=None, policy=None, correlation=None
):
    db.execute(
        """INSERT INTO audit(actor,facility,action,outcome,target,reason,policy,correlation)
               VALUES (?,?,?,?,?,?,?,?)""",
        (
            actor.get("username"),
            actor.get("facility"),
            action,
            outcome,
            target,
            reason,
            policy,
            correlation or str(uuid4()),
        ),
    )
