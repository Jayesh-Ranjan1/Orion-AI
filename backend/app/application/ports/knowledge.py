"""Reserved boundary for curated knowledge, independent of chat and memory."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class KnowledgeRecord:
    """A curated fact or excerpt with explicit provenance and review time."""

    id: str
    text: str
    source: str
    reviewed_at: str


class KnowledgeStorage(Protocol):
    """Read-only retrieval contract. Chat outputs never write to this port."""

    def search(self, query: str, *, limit: int = 5) -> list[KnowledgeRecord]:
        """Find reviewed records relevant to the query."""
        ...
