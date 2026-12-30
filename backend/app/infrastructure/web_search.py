"""Bounded, opt-in factual retrieval through an operator-owned search service."""

import asyncio
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from ipaddress import ip_address
import json
import re
from time import monotonic
from typing import Protocol
from urllib.parse import urlsplit

import httpx


@dataclass(frozen=True)
class SearchHit:
    title: str
    url: str
    snippet: str
    direct: bool = False


class SearchProvider(Protocol):
    async def search(self, query: str) -> list[SearchHit]: ...


def source_url(value: str) -> bool:
    """Accept ordinary public HTTPS links only; never fetch them server-side."""
    if len(value) > 2048 or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        return False
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        if url.scheme != "https" or url.username is not None or url.password is not None or url.port not in (443, None):
            return False
        try:
            return ip_address(host).is_global
        except ValueError:
            return bool(re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,63}", host)) and not host.endswith(
                (".local", ".localhost", ".internal", ".test", ".onion", ".invalid"))
    except ValueError:
        return False


def _plain(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(re.sub(r"<[^>]*>", "", unescape(value[:4096])).split())[:limit]


class SearXNG:
    """Use SearXNG JSON without browser credentials, redirects or proxy environment."""

    def __init__(self, base_url: str) -> None:
        url = urlsplit(base_url)
        if (url.scheme != "http" or url.hostname not in {"127.0.0.1", "::1"}
                or url.username is not None or url.password is not None
                or url.query or url.fragment or url.path not in ("", "/")):
            raise ValueError("SearXNG requires a literal loopback HTTP origin.")
        _ = url.port
        self.endpoint = base_url.rstrip("/") + "/search"

    async def search(self, query: str) -> list[SearchHit]:
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=3) as client:
            async with client.stream("POST", self.endpoint, data={
                "q": query, "format": "json", "categories": "general", "safesearch": "2",
            }) as response:
                response.raise_for_status()
                payload = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=8192):
                    payload.extend(chunk)
                    if len(payload) > 512_000:
                        return []
        data = json.loads(payload)
        if not isinstance(data, dict):
            return []
        hits = []
        for key in ("answers", "results"):
            rows = data.get(key)
            for row in rows[:20] if isinstance(rows, list) else []:
                if not isinstance(row, dict):
                    continue
                url = row.get("url")
                if isinstance(url, str) and source_url(url):
                    hits.append(SearchHit(_plain(row.get("title"), 160) or urlsplit(url).hostname,
                                          url, _plain(row.get("answer" if key == "answers" else "content"), 260),
                                          key == "answers"))
        return hits


@dataclass(frozen=True)
class Retrieval:
    text: str
    sources: tuple[SearchHit, ...]
    cached: bool = False
    retrieved_at: str = ""


class WebSearch:
    """Rank attributed candidates and hold a small, session-scoped retrieval cache."""

    def __init__(self, providers: tuple[SearchProvider, ...], trusted_domains: str = "") -> None:
        self.providers = providers
        self.trusted = frozenset(domain.strip().lower() for domain in trusted_domains.split(",") if domain.strip())
        self.cache: OrderedDict[tuple[str, str], tuple[float, Retrieval]] = OrderedDict()

    async def retrieve(self, query: str, scope: str) -> Retrieval | None:
        key = (scope, query)
        cached = self.cache.pop(key, None)
        if cached and cached[0] > monotonic():
            self.cache[key] = cached
            return Retrieval(cached[1].text, cached[1].sources, True, cached[1].retrieved_at)
        try:
            async with asyncio.timeout(4):
                for provider in self.providers:
                    try:
                        hits = await provider.search(query)
                    except (httpx.HTTPError, ValueError):
                        continue
                    result = self._rank(query, hits)
                    if result:
                        result = Retrieval(result.text, result.sources, retrieved_at=datetime.now(UTC).isoformat())
                        self.cache[key] = (monotonic() + 300, result)
                        while len(self.cache) > 128:
                            self.cache.popitem(last=False)
                        return result
        except TimeoutError:
            pass
        return None

    def _rank(self, query: str, hits: list[SearchHit]) -> Retrieval | None:
        terms = set(re.findall(r"\b[a-z0-9]{3,}\b", query.lower())) - {
            "what", "when", "where", "which", "who", "the", "did", "was", "are", "does", "for", "and",
        }
        relevant = []
        seen = set()
        for hit in hits[:40]:
            if not source_url(hit.url) or hit.url in seen:
                continue
            words = set(re.findall(r"\b[a-z0-9]{3,}\b", f"{hit.title} {hit.snippet}".lower()))
            if not terms or len(terms & words) * 2 < len(terms):
                continue
            seen.add(hit.url)
            relevant.append(hit)
            host = urlsplit(hit.url).hostname
            if hit.snippet and host in self.trusted:
                return Retrieval("Source excerpt: " + hit.snippet, (hit,))
        return Retrieval("Relevant web results are in the Mission Report.", tuple(relevant[:3])) if relevant else None


def explicit_query(prompt: str) -> str | None:
    """Only send short, explicitly requested queries, never conversation history."""
    match = re.fullmatch(r"(?:search the web for|look up online)\s*:?\s+([^\r\n]{3,180})", prompt.strip(), re.I)
    if not match:
        return None
    return _public_query(match[1].strip())


def factual_query(prompt: str) -> str | None:
    """Recognize standalone public fact questions, not arbitrary conversation."""
    prompt = prompt.strip()
    match = re.fullmatch(
        r"(?:what (?:is|are|was)|who (?:is|was|discovered|invented|founded)|"
        r"when (?:was|did)|where is) ([\w '-]{2,100})\??", prompt, re.I,
    )
    if not match or len(prompt.split()) > 12 or re.search(
        r"\b(i|my|me|our|your|you|we|this|that|and|then|here|nearby|"
        r"code|debug|write|poem|function|regex|api|address|phone|email|"
        r"salary|medical|diagnosis|account|private)\b|\d", match[1], re.I,
    ):
        return None
    return _public_query(prompt)


def _public_query(query: str) -> str | None:
    if not re.fullmatch(r"[\w .,?'()/-]+", query) or re.search(
        r"\b(password|secret|token|api[ -]?key|bearer)\b|[\w-]{24,}|\d{7,}", query, re.I
    ):
        return None
    return query
