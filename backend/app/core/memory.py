"""Deterministic extraction and bounded retrieval for a single session conversation."""

import re
import unicodedata


_PATTERNS = (
    ("fact", r"(?:fact|project fact):"),
    ("requirement", r"requirement:"),
    ("decision", r"decision:"),
    ("technical", r"(?:technical(?: note)?|implementation):"),
    ("preference", r"preference:"),
    ("completed", r"(?:completed:|done:)"),
    ("pending", r"(?:pending|todo):"),
    ("deadline", r"deadline:"),
)
_NATURAL = (
    ("decision", r"(?:i|we) (?:decided|agreed|chose) (?:to |on )?(?P<value>.+)"),
    ("preference", r"(?:i|we) (?:prefer|would rather) (?P<value>.+)"),
    ("completed", r"(?:i|we) (?:finished|completed) (?P<value>.+)"),
    ("deadline", r"(?:[\w -]+ (?:is|are) due (?:by |on )?.+|"
                 r"(?:i|we) (?:need to|have to|must) .+ (?:by|before) .+)"),
    ("pending", r"(?:i|we) (?:need to|have to|still need to) (?P<value>.+)"),
    ("requirement", r"(?:we|the project|the app) must .+"),
    ("technical", r"(?:the|our) (?:app|backend|frontend|service|database|project) runs on .+"),
)
_FACT = re.compile(r"(?:my |our |the )?(?P<key>[\w][\w -]{1,45}?) (?:is|are) (?P<value>.+)", re.I)
_UNCERTAIN = re.compile(r"\b(maybe|probably|might|unless|suppose|imagine|hypothetically|if|whether|"
                        r"not sure|don't know|do not know)\b", re.I)
_NONFACT = re.compile(r"^(?:it|there|this|that|he|she|they|what|who|where|when)\b|\bdue\b", re.I)
_STOP = set("what which did about that this from with have does tell said know please earlier "
            "the was were are has had for and but you our can what how why".split())
_SYNONYMS = {
    term: group[0]
    for group in (("color", "colour"), ("deadline", "due"), ("repository", "repo"),
                  ("documentation", "docs"), ("database", "db"), ("project", "initiative"))
    for term in group
}
_SECRET = re.compile(r"\b(pass(?:word|phrase|wd)|secret|credential|api[ _-]?key|bearer|token|"
                     r"authorization|cookie|private[ _-]?key)\b|[@\x00-\x1f]|[\w-]{28,}|\d{7,}", re.I)


def safe_value(value: str) -> bool:
    """Reject credential-shaped and oversized values before storing or reusing them."""
    return 2 <= len(value) <= 240 and not sensitive_text(value)


def sensitive_text(value: str) -> bool:
    """Recognize common credential forms before caching or extracting text."""
    return bool(_SECRET.search(unicodedata.normalize("NFKC", value)))


def normalize(value: str) -> str:
    return " ".join(value.casefold().split()).rstrip(".!?")


def value_identity(value: str) -> str:
    """Use exact text for storage identity, never the search normalization."""
    return value


def sentences(prompt: str) -> list[str]:
    """Split user text without changing the original wording or punctuation."""
    return [part.strip() for part in re.split(r"\r?\n|(?<=[.!?])\s+(?=[A-Z])", prompt)
            if part.strip()]


def is_candidate(text: str) -> bool:
    """Avoid turning questions, hypotheticals and known secret patterns into memory."""
    return safe_value(text) and "?" not in text and not _UNCERTAIN.search(text)


def _natural_point(text: str) -> tuple[str, str] | None:
    statement = text.rstrip(".!")
    for kind, pattern in _NATURAL:
        match = re.fullmatch(pattern, statement, re.I)
        if match:
            return kind, match.groupdict().get("value", statement)
    match = _FACT.fullmatch(statement)
    if match and not _NONFACT.search(match["key"]) and not match["value"].lower().startswith(("not ", "no ")):
        if re.search(r"\b(and|but|or)\b", match["value"], re.I):
            return None
        return "fact", f"{match['key']} = {match['value']}"
    return None


def extract(prompt: str) -> list[tuple[str, str, str]]:
    """Extract explicit user statements in labeled or common conversational forms."""
    items = []
    for line in sentences(prompt)[:20]:
        if not is_candidate(line):
            continue
        for kind, pattern in _PATTERNS:
            match = re.match(pattern, line, re.I)
            if match:
                value = line[match.end():].strip()
                if safe_value(value) and normalize(value):
                    items.append((kind, value, normalize(value)))
                break
        else:
            if point := _natural_point(line):
                kind, value = point
                if safe_value(value) and normalize(value):
                    items.append((kind, value, normalize(value)))
    return items


def terms(text: str) -> set[str]:
    """Return useful lexical terms for a small, local relevance calculation."""
    words = re.findall(r"\b[^\W_]+\b", unicodedata.normalize("NFKC", text).casefold())
    return {_SYNONYMS.get(word, word) for word in words
            if (len(word) >= 3 or word in _SYNONYMS) and word not in _STOP and not word.isdecimal()}


def topic(value: str) -> str:
    """Identify explicitly named fields for conservative conflict reporting."""
    match = re.match(r"^([\w -]{2,60}?)\s*(?:=|:|\bis\b)\s*\S", value, re.I)
    return canonical_topic(match[1]) if match else ""


def canonical_topic(value: str) -> str:
    return " ".join(_SYNONYMS.get(word, word)
                    for word in unicodedata.normalize("NFKC", value).casefold().split())


def fact_query(message: str) -> str:
    match = re.fullmatch(r"what is (?:the |my )?([a-z][a-z -]{1,59})\?", message.strip(), re.I)
    return canonical_topic(match[1]) if match else ""


def fact_value(statement: str) -> str:
    match = re.match(r"^[\w -]{2,60}?\s*(?:=|:|\bis\b)\s*(\S.*)$", statement, re.I)
    return match[1] if match else statement


def project_term(message: str) -> str:
    """Fence retrieval to a named project when the user explicitly names one."""
    match = re.search(r"\b(?:project|initiative) [\"']?([\w-]+)", message, re.I)
    if not match:
        return ""
    words = terms(match[1])
    return next(iter(words)) if len(words) == 1 else ""
