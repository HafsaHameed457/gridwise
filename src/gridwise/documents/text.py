import re

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokens, shared by embedding and lexical scoring."""
    return _TOKEN.findall(text.lower())
