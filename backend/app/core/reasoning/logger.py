"""Purpose: provide dedicated logging helpers for computational reasoning."""

import logging

from app.core.reasoning.result import ReasoningResult
from app.core.reasoning.task import ReasoningTask

logger = logging.getLogger("app.core.reasoning")


def log_reasoning_execution(task: ReasoningTask, result: ReasoningResult) -> None:
    """Log CRE execution metadata without exposing unnecessary prompt data."""
    logger.info(
        "Reasoning task completed task_id=%s intent=%s module=%s duration_ms=%s success=%s requires_llm=%s",
        task.id,
        task.intent,
        result.module,
        result.processing_time_ms,
        result.success,
        result.requires_llm,
    )