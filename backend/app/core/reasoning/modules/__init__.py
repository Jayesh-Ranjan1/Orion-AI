"""Purpose: expose available Computational Reasoning Engine modules."""

from app.core.reasoning.modules.algebra import AlgebraModule
from app.core.reasoning.modules.arithmetic import ArithmeticModule
from app.core.reasoning.modules.linear_algebra import LinearAlgebraModule
from app.core.reasoning.modules.scientific import ScientificModule


def available_modules() -> list[ArithmeticModule | ScientificModule | AlgebraModule | LinearAlgebraModule]:
    """Return module instances that should be auto-registered by default."""
    return [ArithmeticModule(), ScientificModule(), AlgebraModule(), LinearAlgebraModule()]


__all__ = ["AlgebraModule", "ArithmeticModule", "LinearAlgebraModule", "ScientificModule", "available_modules"]
