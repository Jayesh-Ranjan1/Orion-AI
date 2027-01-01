"""Open one SQLite database shared by all durable Orion storage layers."""

from pathlib import Path
import sqlite3
from threading import Lock

from sqlalchemy.engine import make_url

from app.infrastructure.storage.migrations import migrate


class SQLiteStorage:
    """Bootstrap the schema once per application instance, not per request."""

    def __init__(self, url: str):
        parsed = make_url(url)
        if parsed.get_backend_name() != "sqlite" or not parsed.database or parsed.database == ":memory:":
            raise ValueError("A file-backed SQLite database is required.")
        self.path = Path(parsed.database).resolve()
        self._ready = False
        self._lock = Lock()

    def connect(self) -> sqlite3.Connection:
        """Open an independent connection with foreign-key enforcement."""
        db = sqlite3.connect(self.path)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            if not self._ready:
                with self._lock:
                    if not self._ready:
                        migrate(db, self.path)
                        self._ready = True
        except BaseException:
            db.close()
            raise
        return db
