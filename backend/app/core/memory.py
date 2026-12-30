"""Deterministic extraction and bounded retrieval for a single session conversation."""

import re


_PATTERNS = (
    ("fact", r"(?:fact|project fact):"),
    ("requirement", r"(?:requirement:|we must\b|the project must\b)"),
    ("decision", r"(?:decision:|we decided\b)"),
    ("technical", r"(?:technical(?: note)?|implementation):"),
    ("preference", r"(?:preference:|i prefer\b)"),
    ("completed", r"(?:completed:|done:)"),
    ("pending", r"(?:pending:|todo:)"),
)
_STOP = set("what which did about that this from with have does tell said know please earlier".split())
_SECRET = re.compile(r"\b(pass(?:word|phrase|wd)|secret|credential|api[ _-]?key|bearer|token|"
                     r"authorization|cookie|private[ _-]?key)\b|[@\x00-\x1f]|[\w-]{28,}|\d{7,}", re.I)


def safe_value(value: str) -> bool:
    """Reject credential-shaped and oversized values before storing or reusing them."""
    return 2 <= len(value) <= 240 and not _SECRET.search(value)


def normalize(value: str) -> str:
    return " ".join(value.casefold().split()).rstrip(".!?")


def extract(prompt: str) -> list[tuple[str, str, str]]:
    """Only promote explicitly stated user information; never process model output."""
    items = []
    for line in prompt.splitlines()[:20]:
        line = line.strip()
        if line.endswith("?") or _SECRET.search(line):
            continue
        for kind, pattern in _PATTERNS:
            match = re.match(pattern, line, re.I)
            if match:
                value = line[match.end():].strip()
                if safe_value(value) and normalize(value):
                    items.append((kind, value, normalize(value)))
                break
    return items


def terms(text: str) -> set[str]:
    """Return useful lexical terms for a small, local relevance calculation."""
    return set(re.findall(r"\b[^\W\d_]{3,}\b", text.casefold())) - _STOP


def topic(value: str) -> str:
    """Identify explicitly named fields for conservative conflict reporting."""
    match = re.match(r"^([\w -]{2,60}?)\s*(?:=|:|\bis\b)\s*\S", value, re.I)
    return " ".join(match[1].casefold().split()) if match else ""
