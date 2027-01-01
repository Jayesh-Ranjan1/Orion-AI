"""Manage opaque browser sessions and role boundaries."""

import hashlib
import secrets
import time
from contextlib import closing


class SystemStorage:
    def __init__(self, connect):
        self.connect = connect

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
