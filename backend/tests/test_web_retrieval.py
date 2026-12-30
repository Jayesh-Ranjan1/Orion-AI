"""Exercise opt-in retrieval and index lookup without live services."""

import asyncio
from timeit import timeit

import httpx
import pytest

from app.core.model_router.local_registry import CODE, GEMMA, LocalModelIndex, LocalPolicy
from app.infrastructure.llm.providers.ollama_provider import OllamaProvider
from app.infrastructure.web_search import SearchHit, SearXNG, WebSearch, explicit_query, factual_query, source_url
from app.main import create_app
from test_access import browser


class StubSearch:
    calls = 0
    offline = False

    async def search(self, query):
        self.calls += 1
        if self.offline:
            raise httpx.ConnectError("offline")
        return [SearchHit("Apollo landing", "https://www.nasa.gov/apollo", "Apollo landed in 1969.", True)]


def test_retrieval_citations_cache_and_visitor_permissions(monkeypatch):
    app = create_app()
    search = StubSearch()
    app.state.web_search = WebSearch((search,), "www.nasa.gov")

    async def forbid(self):
        pytest.fail("Retrieval must not query model inventory")

    monkeypatch.setattr(OllamaProvider, "inventory", forbid)
    a, b = browser(app), browser(app)
    payload = {"message": "Search the web for Apollo landing"}
    assert a.post("/chat", json={**payload, "provider": "gemini"}).status_code == 422
    for client, method in [(a, "WEB_SEARCH"), (a, "CACHE"), (b, "WEB_SEARCH")]:
        body = client.post("/chat", json=payload).json()
        report = body["orion_insight"]
        assert "1969" in body["response"]
        assert report["web_sources"][0]["url"] == "https://www.nasa.gov/apollo"
        assert report["execution_method"] == method and report["response_source"] == "WEB_SEARCH"
        assert not report["used_llm"] and report["actual_tokens"]["eval_count"] == 0
    assert search.calls == 2


def test_offline_falls_back_to_local_model(monkeypatch):
    monkeypatch.setenv("VISITOR_MODEL", GEMMA)
    app = create_app()
    search = StubSearch()
    search.offline = True
    app.state.web_search = WebSearch((search,))

    async def models(self):
        return {GEMMA: {}}

    async def generate(self, message):
        assert self._model == GEMMA
        return "Local fallback."

    monkeypatch.setattr(OllamaProvider, "inventory", models)
    monkeypatch.setattr(OllamaProvider, "generate_response", generate)
    report = browser(app).post("/chat", json={"message": "Who discovered penicillin?"}).json()["orion_insight"]
    assert report["provider"] == "Ollama" and report["execution_method"] == "LLM"
    assert not report["web_sources"] and search.calls == 1
    assert report["retrieval_latency_ms"] >= 0 and report["inference_latency_ms"] >= 0
    assert report["execution_timeline"][0]["status"] == "FAILED"


@pytest.mark.parametrize("question", ["What is CPU?", "What is RAM?", "Who discovered penicillin?",
                                      "What is the capital of Japan?"])
def test_automatic_fact_classifier(question):
    assert factual_query(question) == question


@pytest.mark.parametrize("question", ["What is my password?", "What is this function?",
                                      "Write a poem about Japan", "Debug my Python code"])
def test_automatic_lookup_excludes_unsuitable_questions(question):
    assert factual_query(question) is None


def test_cre_and_attributed_automatic_retrieval():
    app = create_app()
    search = StubSearch()
    app.state.web_search = WebSearch((search,), "www.nasa.gov")
    client = browser(app)
    math = client.post("/chat", json={"message": "What is 2+2?"}).json()["orion_insight"]
    assert math["execution_method"] == "CRE" and search.calls == 0
    assert math["execution_id"] and math["execution_timeline"]
    report = client.post("/chat", json={"message": "When was the Apollo landing?"}).json()["orion_insight"]
    assert report["provider"] == "Web Search" and report["execution_method"] == "WEB_SEARCH"
    assert report["actual_tokens"] == {"prompt_eval_count": 0, "eval_count": 0}
    assert report["execution_id"] and report["execution_timeline"][0]["component"] == "Web Search"
    assert report["retrieved_at"] and report["retrieval_latency_ms"] >= 0
    assert report["inference_latency_ms"] is None
    repeat = client.post("/chat", json={"message": "When was the Apollo landing?"}).json()["orion_insight"]
    assert repeat["retrieved_at"] == report["retrieved_at"] and search.calls == 1


@pytest.mark.parametrize("url", ["javascript:alert(1)", "https://127.0.0.1/a",
                                "https://localhost/a", "https://example.com@localhost/a"])
def test_unsafe_urls(url):
    assert not source_url(url)


def test_trust_and_privacy():
    with pytest.raises(ValueError):
        SearXNG("http://example.com")
    assert explicit_query("Search the web for my password") is None
    hit = SearchHit("Apollo landing", "https://example.com/", "Apollo landing excerpt", True)
    result = WebSearch(())._rank("Apollo landing", [hit])
    assert result and result.sources == (hit,) and hit.snippet not in result.text


def test_searxng_json_transport(monkeypatch):
    def reply(request):
        assert str(request.url) == "http://127.0.0.1:8080/search"
        assert request.method == "POST" and b"format=json" in request.content
        assert "cookie" not in request.headers and "authorization" not in request.headers
        return httpx.Response(200, json={
            "answers": [{"answer": "Unattributed answer"}],
            "results": [{"url": "https://www.nasa.gov/apollo", "title": "Apollo",
                         "content": "<b>Apollo</b> landed in 1969."},
                        {"url": "https://127.0.0.1/private", "title": "Blocked"}],
        })

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(reply), **kw))
    hits = asyncio.run(SearXNG("http://127.0.0.1:8080").search("Apollo"))
    assert hits == [SearchHit("Apollo", "https://www.nasa.gov/apollo", "Apollo landed in 1969.")]


def test_routing_only_benchmark():
    policy = LocalPolicy()
    index = LocalModelIndex()
    for size in (4, 25, 100, 500):
        models = {GEMMA: {}, CODE: {}, **{str(i): {} for i in range(size - 2)}}
        index.build(policy, models)
        assert index.lookup("coding", True) == policy.select("coding", models, True)
        n = 100_000
        before = timeit(lambda: policy.select("coding", models, True), number=n) * 1e6 / n
        after = timeit(lambda: index.lookup("coding", True), number=n) * 1e6 / n
        print(f"{size} models: prior {before:.3f} us, indexed {after:.3f} us")
