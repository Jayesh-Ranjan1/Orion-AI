"""Local administrator provisioning and revocable SQLite-backed browser sessions."""

import getpass
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from sqlalchemy.engine import make_url
from app.core.memory import extract, normalize, safe_value, terms, topic


def password_hash(password: str, salt: str | None = None) -> str:
    """Encode a salted PBKDF2-HMAC-SHA256 verifier; never store the password."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return f"pbkdf2-sha256:600000:{salt}:{digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    """Only accept the supported verifier format."""
    parts = encoded.split(":")
    if len(parts) != 4 or len(parts[2]) != 32:
        return False
    try:
        return hmac.compare_digest(password_hash(password, parts[2]), encoded)
    except (TypeError, ValueError):
        return False


class SessionStore:
    """Own session identities and history; raw bearer tokens never enter SQLite."""

    def __init__(self, url: str):
        parsed = make_url(url)
        if parsed.get_backend_name() != "sqlite" or not parsed.database:
            raise ValueError("A file-backed SQLite database is required.")
        self.path = Path(parsed.database)

    def connect(self):
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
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
        """)
        return db

    def lookup(self, token: str):
        if len(token) != 43:
            return None
        sid = hashlib.sha256(token.encode()).hexdigest()
        with closing(self.connect()) as db:
            return db.execute("SELECT id,admin FROM browser_session WHERE id=? AND expires>?",
                              (sid, int(time.time()))).fetchone()

    def rotate(self, previous, admin: bool):
        token = secrets.token_urlsafe(32)
        sid = hashlib.sha256(token.encode()).hexdigest()
        ttl = 8 * 3600 if admin else 7 * 86400
        now = int(time.time())
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM browser_session WHERE expires<=? OR id=?", (now, previous))
            db.execute("INSERT INTO browser_session VALUES(?,?,?)", (sid, admin, now + ttl))
        return token, (sid, admin), ttl

    def append(self, owner, prompt, result):
        with closing(self.connect()) as db, db:
            now = round(time.time()*1000)
            cursor = db.execute("""INSERT INTO chat_turn(owner,created,prompt,result)
                       SELECT id,?,?,? FROM browser_session WHERE id=? AND expires>?""",
                       (now, prompt, result.model_dump_json(exclude_none=True), owner, int(time.time())))
            policy = self._memory_policy(db, owner)
            if cursor.rowcount and policy:
                self._expire_memory(db, owner, policy[1], now)
                for kind, value, normalized in extract(prompt):
                    point, stored = db.execute("""INSERT INTO memory_point(owner,kind,value,normalized,topic,turn,updated)
                                  VALUES(?,?,?,?,?,?,?)
                                  ON CONFLICT(owner,kind,normalized) DO UPDATE SET
                                  updated=excluded.updated RETURNING id,value""",
                               (owner, kind, value, normalized, topic(value), cursor.lastrowid, now)).fetchone()
                    self._index_point(db, owner, point, stored)

    def _index_point(self, db, owner, point, value):
        db.execute("DELETE FROM memory_term WHERE point=?", (point,))
        db.executemany("INSERT INTO memory_term VALUES(?,?,?)",
                       ((point, owner, term) for term in terms(value)))
        db.execute("INSERT OR IGNORE INTO memory_indexed VALUES(?)", (point,))

    def _item(self, db, owner, row):
        point, kind, value, key, turn, updated = row
        conflict = bool(key and db.execute("""SELECT 1 FROM memory_point WHERE
                           owner=? AND kind=? AND topic=? AND id<>? LIMIT 1""",
                           (owner, kind, key, point)).fetchone())
        return dict(id=point, kind=kind, value=value, turn_id=turn, updated_at=updated,
                    conflict=conflict, source="user")

    def memory_items(self, owner, before):
        with closing(self.connect()) as db, db:
            policy = self._memory_policy(db, owner)
            if not policy:
                return []
            self._expire_memory(db, owner, policy[1], round(time.time()*1000))
            rows = db.execute("""SELECT id,kind,value,topic,turn,updated FROM memory_point
                                 WHERE owner=? AND id<? ORDER BY id DESC LIMIT 50""", (owner, before)).fetchall()
            return [self._item(db, owner, row) for row in rows]

    def change_memory(self, owner, point, value=None):
        with closing(self.connect()) as db, db:
            policy = self._memory_policy(db, owner)
            if not policy:
                return False
            now = round(time.time()*1000)
            self._expire_memory(db, owner, policy[1], now)
            if value is None:
                return bool(db.execute("DELETE FROM memory_point WHERE owner=? AND id=?", (owner, point)).rowcount)
            try:
                updated = db.execute("""UPDATE memory_point SET value=?,normalized=?,topic=?,updated=?
                                        WHERE owner=? AND id=?""",
                                     (value, normalize(value), topic(value), now, owner, point))
            except sqlite3.IntegrityError:
                return None
            if not updated.rowcount:
                return False
            self._index_point(db, owner, point, value)
            return True

    def _memory_policy(self, db, owner):
        return db.execute("SELECT enabled_at,days,revision FROM conversation_memory WHERE owner=?", (owner,)).fetchone()

    def _expire_memory(self, db, owner, days, now):
        db.execute("DELETE FROM memory_point WHERE owner=? AND updated<?", (owner, now - days * 86400000))

    def memory_settings(self, owner):
        """Return only the authenticated session's opt-in and retention state."""
        with closing(self.connect()) as db:
            policy = self._memory_policy(db, owner)
        return {"enabled": bool(policy), "days": policy[1] if policy else 1}

    def configure_memory(self, owner, enabled, days):
        """Disable and delete derived points, or enable prospectively."""
        with closing(self.connect()) as db, db:
            if not enabled:
                db.execute("DELETE FROM conversation_memory WHERE owner=?", (owner,))
            else:
                db.execute("""INSERT INTO conversation_memory VALUES(?,?,?,?)
                              ON CONFLICT(owner) DO UPDATE SET days=excluded.days""",
                           (owner, round(time.time()*1000), days, secrets.token_hex(16)))
                self._expire_memory(db, owner, days, round(time.time()*1000))

    def retrieve_memory(self, owner, prompt):
        """Return relevant user points and limited recent user context for local inference."""
        now = round(time.time()*1000)
        with closing(self.connect()) as db, db:
            policy = self._memory_policy(db, owner)
            if not policy:
                return None
            enabled_at, days, revision = policy
            self._expire_memory(db, owner, days, now)
            query = terms(prompt)
            # Backfill the term index once for points created before this version.
            for point, value in db.execute("""SELECT id,value FROM memory_point WHERE owner=?
                                               AND id NOT IN (SELECT point FROM memory_indexed)""", (owner,)).fetchall():
                self._index_point(db, owner, point, value)
            result = []
            if query:
                keys = sorted(query, key=lambda key: (-len(key), key))[:32]
                marks = ",".join("?" for _ in keys)
                rows = db.execute(f"""SELECT p.id,p.kind,p.value,p.topic,p.turn,p.updated
                                     FROM memory_term t JOIN memory_point p ON p.id=t.point
                                     WHERE t.owner=? AND p.owner=? AND t.term IN ({marks})
                                     GROUP BY p.id ORDER BY count(*) DESC,p.updated DESC,p.id DESC LIMIT 4""",
                                  (owner, owner, *keys)).fetchall()
                result = [self._item(db, owner, row) for row in rows if safe_value(row[2])]
            recent = []
            if query:
                cutoff = max(enabled_at, now - days * 86400000)
                for turn, text in db.execute("""SELECT id,prompt FROM chat_turn WHERE owner=? AND created>=?
                                               ORDER BY id DESC LIMIT 3""", (owner, cutoff)):
                    if safe_value(text) and not extract(text) and query & terms(text):
                        recent.append({"turn_id": turn, "value": text})
                        break
        return revision, result, recent

    def history(self, owner):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT id,created,prompt,result FROM chat_turn WHERE owner=? ORDER BY id", (owner,))
            return [dict(id=i, createdAt=t, prompt=p, **json.loads(r)) for i, t, p, r in rows]


if __name__ == "__main__":
    password = getpass.getpass("New administrator password (at least 16 characters): ")
    if len(password) < 16 or password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords must match and be at least 16 characters.")
    print("ADMIN_PASSWORD_HASH=" + password_hash(password))
