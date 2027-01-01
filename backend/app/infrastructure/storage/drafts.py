"""Bounded review snapshots; approved history is read from SQLite."""

from collections import OrderedDict
from dataclasses import dataclass, field
from time import monotonic
from uuid import uuid4

from app.core.memory import extract, value_identity


@dataclass
class Draft:
    turns: list[tuple[int, str]]
    revision: str = field(default_factory=lambda: uuid4().hex)
    touched: float = field(default_factory=monotonic)
    reviewed_points: list[dict] | None = None
    extraction: dict | None = None

    def candidates(self):
        seen = set()
        points = []
        for turn, (_, prompt) in enumerate(self.turns):
            for kind, value, _ in extract(prompt):
                key = (kind, value_identity(value))
                if key not in seen:
                    points.append(dict(id=len(points), turn=turn, kind=kind, value=value, source="rules"))
                    seen.add(key)
        return points

class Drafts:
    """Separate unapproved review snapshots by authenticated owner and conversation."""

    def __init__(self):
        self.entries = OrderedDict()

    def get(self, owner, conversation):
        now = monotonic()
        while self.entries and next(iter(self.entries.values())).touched < now - 1800:
            self.entries.popitem(last=False)
        key = (owner, conversation)
        draft = self.entries.pop(key, None)
        if draft is not None:
            draft.touched = now
            self.entries[key] = draft
        return draft

    def open(self, owner, conversation, turns):
        current = self.get(owner, conversation)
        if current and current.turns[-1][0] == turns[-1][0]:
            return current
        draft = Draft(turns)
        self.entries[(owner, conversation)] = draft
        while len(self.entries) > 32:
            self.entries.popitem(last=False)
        return draft

    def discard(self, owner, conversation=None):
        for key in list(self.entries):
            if key[0] == owner and (conversation is None or key[1] == conversation):
                self.entries.pop(key)
