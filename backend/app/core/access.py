"""Local administrator provisioning and revocable SQLite-backed browser sessions."""

import getpass
import hashlib
import hmac
import secrets
from app.infrastructure.storage.conversation import ConversationStorage
from app.infrastructure.storage.database import SQLiteStorage
from app.infrastructure.storage.memory import MemoryStorage
from app.infrastructure.storage.system import SystemStorage


def password_hash(password: str, salt: str | None = None) -> str:
    """Encode a salted PBKDF2-HMAC-SHA256 verifier; never store the password."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return f"pbkdf2-sha256:600000:{salt}:{digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    """Only accept the supported verifier format."""
    parts = encoded.split(":")
    if len(parts) != 4 or len(parts[2]) != 32:
        return False
    try:
        return hmac.compare_digest(password_hash(password, parts[2]), encoded)
    except (TypeError, ValueError):
        return False


class SessionStore:
    """Compatibility facade over session, conversation, and memory storage."""

    def __init__(self, url: str):
        database = SQLiteStorage(url)
        self.path, self.connect = database.path, database.connect
        self.memory = MemoryStorage(self.connect)
        self.conversation = ConversationStorage(self.connect, self.memory)
        self.system = SystemStorage(self.connect)
        self.lookup, self.rotate = self.system.lookup, self.system.rotate
        self.history = self.conversation.history
        self.retrieve_memory = self.memory.retrieve_memory
        self.memory_settings, self.configure_memory = self.memory.memory_settings, self.memory.configure_memory
        self.memory_items, self.change_memory = self.memory.memory_items, self.memory.change_memory


if __name__ == "__main__":
    password = getpass.getpass("New administrator password (at least 16 characters): ")
    if len(password) < 16 or password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords must match and be at least 16 characters.")
    print("ADMIN_PASSWORD_HASH=" + password_hash(password))
