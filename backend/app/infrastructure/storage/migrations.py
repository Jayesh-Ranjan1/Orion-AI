"""Versioned, additive SQLite migrations."""

import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from app.infrastructure.storage.retrieval import index_point
from app.core.memory import topic

BASE_SCHEMA = """
            CREATE TABLE IF NOT EXISTS browser_session(
                id TEXT PRIMARY KEY, admin INTEGER NOT NULL, expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS chat_turn(
                id INTEGER PRIMARY KEY, owner TEXT NOT NULL REFERENCES browser_session(id) ON DELETE CASCADE,
                created INTEGER NOT NULL, prompt TEXT NOT NULL, result TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS chat_owner ON chat_turn(owner,id);
            CREATE TABLE IF NOT EXISTS conversation_memory(
                owner TEXT PRIMARY KEY REFERENCES browser_session(id) ON DELETE CASCADE,
                enabled_at INTEGER NOT NULL, days INTEGER NOT NULL, revision TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS memory_point(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner TEXT NOT NULL REFERENCES conversation_memory(owner) ON DELETE CASCADE,
                kind TEXT NOT NULL, value TEXT NOT NULL, normalized TEXT NOT NULL, topic TEXT NOT NULL,
                turn INTEGER NOT NULL REFERENCES chat_turn(id) ON DELETE CASCADE, updated INTEGER NOT NULL,
                UNIQUE(owner,kind,normalized));
            CREATE INDEX IF NOT EXISTS memory_recent ON memory_point(owner,updated DESC);
            CREATE INDEX IF NOT EXISTS memory_topic ON memory_point(owner,kind,topic);
            CREATE TABLE IF NOT EXISTS memory_term(
                point INTEGER NOT NULL REFERENCES memory_point(id) ON DELETE CASCADE,
                owner TEXT NOT NULL, term TEXT NOT NULL, PRIMARY KEY(point,term));
            CREATE INDEX IF NOT EXISTS memory_term_lookup ON memory_term(owner,term,point);
            CREATE TABLE IF NOT EXISTS memory_indexed(
                point INTEGER PRIMARY KEY REFERENCES memory_point(id) ON DELETE CASCADE);
        """


SCHEMA_VERSION = 4


def _legacy_schema(db: sqlite3.Connection) -> None:
    # executescript commits an open transaction, so execute statements separately.
    for statement in BASE_SCHEMA.split(";"):
        if statement.strip():
            db.execute(statement)


def _storage_indexes(db: sqlite3.Connection) -> None:
    db.execute("CREATE INDEX IF NOT EXISTS chat_owner_created ON chat_turn(owner,created DESC,id DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS memory_owner_id ON memory_point(owner,id DESC)")
    rows = db.execute("""SELECT id,owner,value FROM memory_point
                         WHERE id NOT IN (SELECT point FROM memory_indexed) ORDER BY id""")
    while batch := rows.fetchmany(256):
        for point, owner, value in batch:
            index_point(db, owner, point, value)


def _snapshot(path: Path, version: int) -> Path:
    backup = path.with_name(f"{path.name}.pre-v{version}-{uuid4().hex[:12]}.sqlite3")
    # Use SQLite's backup API so committed WAL pages are included. Exclusive
    # creation prevents overwriting an earlier backup.
    with backup.open("xb"):
        pass
    with closing(sqlite3.connect(path)) as reader, closing(sqlite3.connect(backup)) as target:
        reader.backup(target)
    return backup


def _conversations(db: sqlite3.Connection) -> None:
    db.execute("""CREATE TABLE conversation(
        owner TEXT NOT NULL REFERENCES browser_session(id) ON DELETE CASCADE,
        id TEXT NOT NULL, title TEXT NOT NULL, created INTEGER NOT NULL,
        updated INTEGER NOT NULL, deleted INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(owner,id))""")
    db.execute("ALTER TABLE chat_turn ADD COLUMN conversation_id TEXT NOT NULL DEFAULT 'default'")
    db.execute("""INSERT INTO conversation(owner,id,title,created,updated)
                  SELECT owner,'default','Earlier conversation',min(created),max(created)
                  FROM chat_turn GROUP BY owner""")
    db.execute("CREATE INDEX conversation_recent ON conversation(owner,deleted,updated DESC,id)")
    db.execute("CREATE INDEX chat_conversation ON chat_turn(owner,conversation_id,id)")
    db.execute("CREATE INDEX memory_source_turn ON memory_point(turn)")
    rows = db.execute("SELECT id,owner,value FROM memory_point ORDER BY id")
    while batch := rows.fetchmany(256):
        for point, owner, value in batch:
            db.execute("UPDATE memory_point SET topic=? WHERE id=?", (topic(value), point))
            index_point(db, owner, point, value)


def _case_sensitive_identity(db: sqlite3.Connection) -> None:
    # The existing UNIQUE key uses SQLite BINARY collation. Re-key existing
    # rows only; do not derive new memory from old conversation history.
    db.execute("UPDATE memory_point SET normalized=value COLLATE BINARY WHERE normalized<>value COLLATE BINARY")


def migrate(db: sqlite3.Connection, path: Path) -> None:
    """Upgrade in place, keeping a pre-upgrade copy of existing durable data."""
    def version() -> int:
        return db.execute("PRAGMA user_version").fetchone()[0]

    if version() == SCHEMA_VERSION:
        return

    db.execute("BEGIN IMMEDIATE")
    with db:
        existing = version()
        if existing > SCHEMA_VERSION:
            raise RuntimeError("SQLite schema is newer than this Orion build.")
        if existing == SCHEMA_VERSION:
            return
        if db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='browser_session'").fetchone():
            _snapshot(path, SCHEMA_VERSION)
        upgrades = (_legacy_schema, _storage_indexes, _conversations, _case_sensitive_identity)
        for target, upgrade in enumerate(upgrades, start=1):
            if existing < target:
                upgrade(db)
                db.execute(f"PRAGMA user_version={target}")
