import pytest

from gridwise import llm
from gridwise.config import Settings
from gridwise.llm import LlmError, complete


def test_complete_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "get_settings", lambda: Settings(groq_api_key=None))

    with pytest.raises(LlmError, match="not set"):
        complete("hello")
