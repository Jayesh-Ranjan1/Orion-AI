"""Configurable local routing defaults, not benchmark scores or measured RAM needs."""

from pathlib import Path
import json
from time import monotonic
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.model_router.models import TaskType
from app.core.errors import LLMProviderDiagnosticError

GEMMA = "gemma3:1b"
LLAMA = "llama3.2:3b"
GRANITE = "granite3.3:2b"
CODE = "granite-code:3b"
DEFAULTS = {
    "lightweight": GEMMA, "general_knowledge": LLAMA, "reasoning": LLAMA,
    "creative_writing": LLAMA, "summarization": GRANITE, "structured_generation": GRANITE,
    "coding": CODE, "debugging": CODE,
}


class LocalPolicy(BaseModel):
    """Only assigned or explicitly designated fallback models may run in AUTO."""

    model_config = ConfigDict(extra="forbid")
    preferences: dict[Literal["lightweight", "general_knowledge", "reasoning", "creative_writing",
                              "summarization", "structured_generation", "coding", "debugging"], str] = Field(
                                  default_factory=lambda: DEFAULTS.copy())
    visitor_models: list[str] = Field(default_factory=lambda: sorted(set(DEFAULTS.values())), max_length=128)
    fallback: str = Field(default="", max_length=256)
    max_model_gib: int = Field(default=6, ge=1, le=12)

    @classmethod
    def read(cls, path: Path, legacy: str) -> "LocalPolicy":
        if path.exists():
            return cls.model_validate_json(path.read_text(encoding="utf-8"))
        policy = cls(fallback=legacy)
        if legacy and legacy not in policy.visitor_models:
            policy.visitor_models.append(legacy)
        return policy

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.model_dump(), indent=2), encoding="utf-8")
        tmp.replace(path)

    def select(self, category: str, inventory: dict[str, dict], visitor: bool) -> tuple[str, str, bool]:
        """Pick once; an explicit local fallback cannot bypass approval or size limits."""
        if category not in DEFAULTS:
            return "", "No local model capability has been configured for this task category.", False
        for model, fallback in ((self.preferences.get(category, ""), False), (self.fallback, True)):
            if model not in inventory or (visitor and model not in self.visitor_models):
                continue
            size = inventory[model].get("size")
            if size is not None and size > self.max_model_gib * 1024**3:
                continue
            reason = "Configured local fallback." if fallback else f"Local preference for {category.replace('_', ' ')}."
            return model, reason, fallback
        return "", "No eligible installed model. Ask the administrator to review local routing preferences.", False

    def catalog(self, inventory: dict) -> dict:
        """Describe installed and configured identifiers without inventing unknown capabilities."""
        names = set(inventory) | set(self.preferences.values()) | set(self.visitor_models) | {self.fallback}
        return {name: {
            **inventory.get(name, {}), "installed": name in inventory, "provider": "Ollama",
            "location": "local", "visitor_eligible": name in self.visitor_models,
            "assigned_tasks": [key for key, value in self.preferences.items() if value == name],
            "capabilities": inventory.get(name, {}).get("capabilities", []),
        } for name in sorted(names - {""})}


def local_category(kind: TaskType, prompt: str) -> str:
    if kind is TaskType.UNKNOWN:
        return "general_knowledge"
    if kind is TaskType.GENERAL_KNOWLEDGE and len(prompt.split()) <= 9:
        return "lightweight"
    return kind.value


class LocalModelIndex:
    """Cache one discovery snapshot and its bounded role/category selection table."""

    def __init__(self, ttl: float = 10) -> None:
        self.ttl = ttl
        self.url = ""
        self.expires = 0.0
        self.inventory: dict[str, dict] = {}
        self.policy_key = ""
        self.choices: dict[tuple[bool, str], tuple[str, str, bool]] = {}

    def invalidate(self) -> None:
        self.expires = 0

    def build(self, policy: LocalPolicy, inventory: dict[str, dict]) -> None:
        self.choices = {(role, category): policy.select(category, inventory, role)
                        for role in (False, True) for category in DEFAULTS}

    def lookup(self, category: str, visitor: bool) -> tuple[str, str, bool]:
        return self.choices.get((visitor, category),
                                ("", "No local model capability has been configured for this task category.", False))

    async def select(self, url, discover, policy, category, visitor):
        if self.url != url or monotonic() >= self.expires:
            self.expires = 0
            try:
                inventory = await discover()
            except LLMProviderDiagnosticError:
                self.invalidate()
                raise
            self.inventory = inventory
            self.url = url
            self.expires = monotonic() + self.ttl
            self.policy_key = ""
        key = policy.model_dump_json()
        if key != self.policy_key:
            self.build(policy, self.inventory)
            self.policy_key = key
        model, reason, fallback = self.lookup(category, visitor)
        return model, reason, fallback, self.inventory.get(model, {}).get("digest")
