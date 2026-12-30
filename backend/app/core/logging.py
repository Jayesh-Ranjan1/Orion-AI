"""Purpose: configure application logging in one place."""

import logging


def configure_logging() -> None:
    """Configure basic structured-enough logging for the backend service."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

