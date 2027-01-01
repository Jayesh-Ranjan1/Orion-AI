"""Durable, session-scoped conversation history and transcript metadata."""

import json
import time
from contextlib import closing

from app.core.memory import extract, sensitive_text


def title_from_prompt(prompt: str) -> str:
    """Produce a short, deterministic title without copying likely credentials."""
    summary = " ".join(prompt.split())
    if not summary or sensitive_text(summary):
        return "New conversation"
    title = " ".join(summary.split()[:9])
    return title if len(title) <= 64 else title[:61].rstrip() + "..."


class ConversationStorage:
    def __init__(self, connect, memory):
        self.connect = connect
        self.memory = memory

    def append(self, owner, conversation, prompt, result) -> bool:
        """Store an original turn and report together; never reopen a deleted thread."""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM browser_session WHERE id=? AND expires>?",
                              (owner, int(time.time()))).fetchone():
                return False
            now = round(time.time() * 1000)
            db.execute("""INSERT OR IGNORE INTO conversation(owner,id,title,created,updated)
                          VALUES(?,?,?,?,?)""", (owner, conversation, title_from_prompt(prompt), now, now))
            updated = db.execute("""UPDATE conversation SET updated=max(updated+1,?)
                                    WHERE owner=? AND id=? AND deleted=0""", (now, owner, conversation))
            if not updated.rowcount:
                return False
            db.execute("""INSERT INTO chat_turn(owner,created,prompt,result,conversation_id)
                          VALUES(?,?,?,?,?)""",
                       (owner, now, prompt, result.model_dump_json(exclude_none=True), conversation))
            return True

    def history(self, owner, conversation=None):
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT t.id,t.created,t.prompt,t.result,t.conversation_id FROM chat_turn t
                                 JOIN conversation c ON c.owner=t.owner AND c.id=t.conversation_id
                                 WHERE t.owner=? AND c.deleted=0 AND (? IS NULL OR t.conversation_id=?)
                                 ORDER BY t.id""", (owner, conversation, conversation))
            return [dict(id=i, createdAt=created, prompt=p, conversation_id=cid, **json.loads(r))
                    for i, created, p, r, cid in rows]

    def recents(self, owner, before, before_id):
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT id,title,created,updated FROM conversation
                                 WHERE owner=? AND deleted=0 AND (updated,id)<(?,?)
                                 ORDER BY updated DESC,id DESC LIMIT 50""", (owner, before, before_id))
            return [dict(id=i, title=t, created_at=c, updated_at=u) for i, t, c, u in rows]

    def rename(self, owner, conversation, title):
        with closing(self.connect()) as db, db:
            return bool(db.execute("UPDATE conversation SET title=?,updated=max(updated+1,?) "
                                   "WHERE owner=? AND id=? AND deleted=0",
                                   (title, round(time.time()*1000), owner, conversation)).rowcount)

    def delete(self, owner, conversation):
        """Remove history, leaving only blank anchors for approved vault points."""
        with closing(self.connect()) as db, db:
            deleted = db.execute("UPDATE conversation SET title='',deleted=1 WHERE owner=? AND id=? AND deleted=0",
                                 (owner, conversation))
            if not deleted.rowcount:
                return False
            db.execute("""DELETE FROM chat_turn WHERE owner=? AND conversation_id=?
                          AND NOT EXISTS (SELECT 1 FROM memory_point WHERE turn=chat_turn.id)""",
                       (owner, conversation))
            db.execute("UPDATE chat_turn SET prompt='',result='{}' WHERE owner=? AND conversation_id=?",
                       (owner, conversation))
            return True

    def context_candidates(self, owner, conversation, *, include_assistant=False):
        """Read a bounded tail of full excerpts without loading report metadata."""
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT id,prompt,
                                 CASE WHEN ? THEN json_extract(result,'$.response') ELSE NULL END
                                 FROM chat_turn WHERE owner=? AND conversation_id=? AND prompt<>''
                                 ORDER BY id DESC LIMIT 100""", (include_assistant, owner, conversation)).fetchall()
        candidates = []
        for turn, text, answer in reversed(rows):
            # Approved facts enter via the vault only; context may include code and line breaks.
            if _context_safe(text) and not extract(text):
                candidates.append(dict(turn_id=turn, kind="prior_user", value=text))
                if isinstance(answer, str) and _context_safe(answer):
                    candidates.append(dict(turn_id=turn, kind="prior_assistant", value=answer))
        return candidates

    def review_source(self, owner, conversation):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            if not db.execute("SELECT 1 FROM conversation WHERE owner=? AND id=? AND deleted=0",
                              (owner, conversation)).fetchone():
                return None
            # Review a bounded tail without loading response or report payloads.
            rows = db.execute("""SELECT id,prompt FROM chat_turn WHERE owner=? AND conversation_id=?
                                 ORDER BY id DESC LIMIT 100""", (owner, conversation)).fetchall()
            return list(reversed(rows))

    def approve(self, owner, conversation, latest_turn, selected):
        """Check the reviewed snapshot and write only explicitly selected points."""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("""SELECT max(t.id) FROM chat_turn t JOIN conversation c
                                    ON c.owner=t.owner AND c.id=t.conversation_id WHERE
                                    t.owner=? AND t.conversation_id=? AND c.deleted=0""",
                                 (owner, conversation)).fetchone()[0]
            if current != latest_turn:
                return False
            self.memory.save_selected(db, owner, round(time.time()*1000), selected)
            return True


def _context_safe(value: str) -> bool:
    return bool(value) and len(value.encode()) <= 4000 and not sensitive_text(
        value.replace("\n", " ").replace("\r", " ").replace("\t", " "))
