"""Additive, transactional Knowledge Web schema in the existing brain database."""
import sqlite3
from uuid import uuid4

from cassini.knowledge_types import KnowledgeError

# Each entry is one SQL statement. executescript would commit an open transaction.
CORE = (
    """CREATE TABLE kw_meta(singleton INTEGER PRIMARY KEY CHECK(singleton=1),
       version INTEGER NOT NULL, node TEXT NOT NULL)""",
    """CREATE TABLE kw_entity(id TEXT PRIMARY KEY, kind TEXT NOT NULL, project TEXT NOT NULL,
       visibility TEXT NOT NULL CHECK(visibility IN ('private','reference','shareable')),
       origin TEXT NOT NULL, created TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=1),
       receipt TEXT NOT NULL UNIQUE, UNIQUE(id,project),
       FOREIGN KEY(id,revision) REFERENCES kw_revision(entity,seq) DEFERRABLE INITIALLY DEFERRED)""",
    """CREATE TABLE kw_revision(entity TEXT NOT NULL REFERENCES kw_entity(id),
       seq INTEGER NOT NULL CHECK(seq>=1), text TEXT NOT NULL, data TEXT NOT NULL,
       source_id TEXT, source_revision INTEGER,
       basis TEXT NOT NULL CHECK(basis IN ('observed','inferred')),
       lifecycle TEXT NOT NULL CHECK(lifecycle IN ('current','retracted','superseded')),
       reason TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY(entity,seq),
       CHECK((source_id IS NULL)=(source_revision IS NULL)),
       FOREIGN KEY(source_id,source_revision) REFERENCES kw_revision(entity,seq))""",
    "CREATE INDEX kw_scope ON kw_entity(project,kind,id)",
    "CREATE VIRTUAL TABLE kw_fts USING fts5(text, tokenize='porter unicode61')",
    """CREATE TABLE kw_edge(id TEXT PRIMARY KEY, project TEXT NOT NULL,
       source TEXT NOT NULL, relation TEXT NOT NULL, target TEXT NOT NULL,
       sr INTEGER NOT NULL, tr INTEGER NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL,
       UNIQUE(source,sr,relation,target,tr), CHECK(source!=target),
       FOREIGN KEY(source,project) REFERENCES kw_entity(id,project),
       FOREIGN KEY(target,project) REFERENCES kw_entity(id,project),
       FOREIGN KEY(source,sr) REFERENCES kw_revision(entity,seq),
       FOREIGN KEY(target,tr) REFERENCES kw_revision(entity,seq))""",
    "CREATE INDEX kw_out ON kw_edge(source,sr,relation,id)",
    "CREATE INDEX kw_in ON kw_edge(target,tr,relation,id)",
    """CREATE TABLE kw_resolution(edge TEXT PRIMARY KEY REFERENCES kw_edge(id),
       reason TEXT NOT NULL, at TEXT NOT NULL)""",
    """CREATE TABLE kw_validation(id INTEGER PRIMARY KEY, entity TEXT NOT NULL, rev INTEGER NOT NULL,
       status TEXT NOT NULL CHECK(status IN ('supported','validated','demonstrated')), evidence TEXT NOT NULL,
       er INTEGER NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL,
       FOREIGN KEY(entity,rev) REFERENCES kw_revision(entity,seq),
       FOREIGN KEY(evidence,er) REFERENCES kw_revision(entity,seq),
       UNIQUE(entity,rev,status,evidence,er,reason))""",
    "CREATE INDEX kw_validation_history ON kw_validation(entity,rev,id)",
)

# A validation cites a specific version of evidence. When that evidence is
# corrected the stamp remains in history and ceases to establish current status.
CURRENT_COLUMNS = """ e.id,e.kind,e.project,e.visibility,e.origin,e.revision,r.text,r.data,
    r.source_id,r.source_revision,COALESCE((
      SELECT v.status FROM kw_validation v JOIN kw_entity ev ON ev.id=v.evidence AND ev.revision=v.er
      JOIN kw_revision proof ON proof.entity=ev.id AND proof.seq=ev.revision
      JOIN kw_entity src ON src.id=proof.source_id AND src.revision=proof.source_revision
      WHERE v.entity=e.id AND v.rev=e.revision ORDER BY v.id DESC LIMIT 1), r.basis) AS status,
    r.lifecycle,r.reason,r.at,e.created"""
CURRENT_FROM = "FROM kw_entity e JOIN kw_revision r ON r.entity=e.id AND r.seq=e.revision"
CURRENT = f"SELECT {CURRENT_COLUMNS} {CURRENT_FROM}"


def migrate(db: sqlite3.Connection) -> str:
    has_meta = db.execute("SELECT 1 FROM sqlite_master WHERE name='kw_meta'").fetchone()
    if not has_meta:
        for statement in CORE:
            db.execute(statement)
        db.execute("CREATE VIEW kw_current AS " + CURRENT)
        db.execute("INSERT INTO kw_meta VALUES(1,2,?)", (uuid4().hex,))
    row = db.execute("SELECT version,node FROM kw_meta WHERE singleton=1").fetchone()
    if row is None or row[0] not in (1, 2):
        raise KnowledgeError("Unsupported Knowledge Web schema.")
    if row[0] == 1:
        db.execute("DROP VIEW kw_current")
        db.execute("CREATE VIEW kw_current AS " + CURRENT)
        db.execute("UPDATE kw_meta SET version=2 WHERE singleton=1")
    db.execute("SELECT id,revision FROM kw_current LIMIT 0")
    return row[1]
