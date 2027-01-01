"""Extract, retain, and retrieve session-scoped user memory."""

import secrets
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass

from app.core.memory import safe_value, terms, topic, fact_query, fact_value, project_term, value_identity
from app.infrastructure.storage.retrieval import index_point, search_points


@dataclass(frozen=True)
class MemoryContext:
    points: list[dict]
    recent: list[dict]
    stored_points: int


@dataclass(frozen=True)
class FactMatch:
    value: str | None
    points: list[dict]
    stored_points: int


class MemoryStorage:
    def __init__(self, connect):
        self.connect = connect

    def save_selected(self, db, owner, now, selected):
        db.execute("INSERT OR IGNORE INTO conversation_memory VALUES(?,?,?,?)",
                   (owner, now, 1, secrets.token_hex(16)))
        policy = self._memory_policy(db, owner)
        self._expire_memory(db, owner, policy[1], now)
        for turn, kind, value in selected:
            if not safe_value(value):
                continue
            point, stored = db.execute("""INSERT INTO memory_point(owner,kind,value,normalized,topic,turn,updated)
                              VALUES(?,?,?,?,?,?,?)
                              ON CONFLICT(owner,kind,normalized) DO UPDATE SET
                              updated=excluded.updated RETURNING id,value""",
                           (owner, kind, value, value_identity(value), topic(value), turn, now)).fetchone()
            index_point(db, owner, point, stored)

    def exact_fact(self, owner, message) -> FactMatch | None:
        key = fact_query(message)
        if not key:
            return None
        with closing(self.connect()) as db, db:
            policy = self._memory_policy(db, owner)
            if not policy:
                return None
            self._expire_memory(db, owner, policy[1], round(time.time()*1000))
            rows = db.execute("""SELECT id,kind,value,topic,turn,updated FROM memory_point
                                 WHERE owner=? AND kind='fact' AND topic=? ORDER BY updated DESC,id DESC""",
                              (owner, key)).fetchall()
            if not rows or any(not safe_value(row[2]) for row in rows):
                return None
            count = db.execute("SELECT count(*) FROM memory_point WHERE owner=?", (owner,)).fetchone()[0]
            values = {fact_value(row[2]) for row in rows}
            if len(values) != 1:
                return FactMatch(None, [self._item(db, owner, row) for row in rows[:4]], count)
            item = self._item(db, owner, rows[0])
            return FactMatch(fact_value(item["value"]), [item], count)

    def direct_fact(self, owner, message):
        """Compatibility helper for callers that only want unambiguous values."""
        match = self.exact_fact(owner, message)
        if match is not None and match.value is not None:
            return match.value, match.points[0], match.stored_points
        return None

    def _item(self, db, owner, row):
        point, kind, value, key, turn, updated = row
        conflict = bool(key and any(fact_value(existing) != fact_value(value)
                        for (existing,) in db.execute("""SELECT value FROM memory_point WHERE
                           owner=? AND kind=? AND topic=? AND id<>?""", (owner, kind, key, point))))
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
                                     (value, value_identity(value), topic(value), now, owner, point))
            except sqlite3.IntegrityError:
                return None
            if not updated.rowcount:
                return False
            index_point(db, owner, point, value)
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

    def retrieve_memory(self, owner, prompt) -> MemoryContext | None:
        """Return relevant user points and limited recent user context for local inference."""
        now = round(time.time()*1000)
        with closing(self.connect()) as db, db:
            policy = self._memory_policy(db, owner)
            if not policy:
                return None
            _, days, _ = policy
            self._expire_memory(db, owner, days, now)
            query = terms(prompt)
            rows = search_points(db, owner, query, fact_query(prompt), project_term(prompt))
            result = [self._item(db, owner, row) for row in rows if safe_value(row[2])]
            count = db.execute("SELECT count(*) FROM memory_point WHERE owner=?", (owner,)).fetchone()[0]
        return MemoryContext(result, [], count)
