"""LLM client for narrative text.

The LLM may explain or summarize results, but it never produces measurements,
emission factors, or calculation results. Those come from the deterministic
services and are passed to the model as fixed facts.
"""

from collections.abc import Callable

import httpx

from gridwise.config import get_settings

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"

Narrator = Callable[[str], str]


class LlmError(RuntimeError):
    """Raised when the LLM provider cannot be reached or returns an error."""


def complete(prompt: str, *, system: str | None = None) -> str:
    settings = get_settings()
    if not settings.groq_api_key:
        raise LlmError("GRIDWISE_GROQ_API_KEY is not set")

    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    with httpx.Client(timeout=60) as client:
        response = client.post(
            GROQ_CHAT_URL,
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            json={"model": settings.groq_model, "messages": messages, "temperature": 0.2},
        )
    if response.status_code != httpx.codes.OK:
        raise LlmError(f"Groq request failed: {response.status_code} {response.text[:200]}")

    payload = response.json()
    try:
        return str(payload["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError) as exc:
        raise LlmError("Groq returned an unexpected payload") from exc


def get_narrator() -> Narrator | None:
    """FastAPI dependency: the configured narrator, or None when no key is set."""
    return complete if get_settings().groq_api_key else None
