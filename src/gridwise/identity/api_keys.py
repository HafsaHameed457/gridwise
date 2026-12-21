import hashlib
import secrets

KEY_PREFIX = "gw"


def hash_api_key(plaintext: str) -> str:
    """Hash an API key for storage.

    Keys are high-entropy random tokens, so SHA-256 is sufficient.
    """
    return hashlib.sha256(plaintext.encode()).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Create a new API key.

    Returns (plaintext, prefix, hash). The plaintext is shown once and never stored.
    """
    plaintext = f"{KEY_PREFIX}_{secrets.token_urlsafe(32)}"
    return plaintext, plaintext[:12], hash_api_key(plaintext)
