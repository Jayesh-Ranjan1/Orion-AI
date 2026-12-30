"""Purpose: manage pluggable Computational Reasoning Engine modules."""

from collections.abc import Iterable
from typing import Any

from app.core.reasoning.interfaces import ReasoningModule
from app.core.reasoning.modules import available_modules
from app.core.reasoning.task import ReasoningTask


class ReasoningModuleRegistry:
    """Registry that discovers, stores, and locates reasoning modules."""

    def __init__(self, modules: Iterable[ReasoningModule] | None = None) -> None:
        """Create a registry and register either supplied or default modules."""
        self._modules: dict[str, ReasoningModule] = {}
        for module in modules if modules is not None else available_modules():
            self.register(module)

    def register(self, module: ReasoningModule) -> None:
        """Register a module by stable name."""
        module_name = module.name()
        if module_name in self._modules:
            raise ValueError(f"Reasoning module already registered: {module_name}")
        self._modules[module_name] = module

    def get(self, module_name: str) -> ReasoningModule | None:
        """Return a registered module by name when present."""
        return self._modules.get(module_name)

    def module_names(self) -> list[str]:
        """Return registered module names in deterministic order."""
        return sorted(self._modules)

    def find_module(self, task: ReasoningTask) -> ReasoningModule | None:
        """Return the first module that can execute the task locally."""
        for module in self._modules.values():
            if module.can_handle(task):
                return module
        return None

    def health(self) -> dict[str, Any]:
        """Return health information for all registered modules."""
        return {name: module.health() for name, module in self._modules.items()}

    def metadata(self) -> dict[str, Any]:
        """Return descriptive metadata for all registered modules."""
        return {name: module.metadata() for name, module in self._modules.items()}

    @classmethod
    def create_default(cls) -> "ReasoningModuleRegistry":
        """Create the default registry with auto-discovered modules."""
        return cls()
