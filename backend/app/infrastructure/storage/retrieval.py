"""Maintain and query the existing session-scoped SQLite term index."""

from sqlite3 import Connection

from app.core.memory import terms


def index_point(db: Connection, owner: str, point: int, value: str) -> None:
    db.execute("DELETE FROM memory_term WHERE point=?", (point,))
    db.executemany("INSERT INTO memory_term VALUES(?,?,?)",
                   ((point, owner, term) for term in terms(value)))
    db.execute("INSERT OR IGNORE INTO memory_indexed VALUES(?)", (point,))


def search_points(db: Connection, owner: str, query: set[str], exact_topic: str = "",
                  project: str = "") -> list[tuple]:
    if not query:
        return []
    keys = sorted(query, key=lambda key: (-len(key), key))[:32]
    marks = ",".join("?" for _ in keys)
    return db.execute(f"""SELECT p.id,p.kind,p.value,p.topic,p.turn,p.updated
                          FROM memory_term t JOIN memory_point p ON p.id=t.point
                          WHERE t.owner=? AND p.owner=? AND t.term IN ({marks})
                            AND (?='' OR EXISTS (
                                SELECT 1 FROM memory_term entity WHERE entity.point=p.id AND entity.term=?))
                          GROUP BY p.id
                          HAVING count(*)>=?
                          ORDER BY (p.topic=? AND p.topic<>'') DESC,count(*) DESC,p.updated DESC,p.id DESC LIMIT 4""",
                      (owner, owner, *keys, project, project, 1 if len(keys) < 3 else 2, exact_topic)).fetchall()
