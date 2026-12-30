"""Purpose: load backend environment variables from the local .env file."""

from pathlib import Path

from dotenv import load_dotenv


def load_environment() -> None:
    """Load environment variables from backend/.env when it exists."""
    env_path = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(env_path)