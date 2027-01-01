"""Default-deny access boundary, browser sessions and single-worker admission control."""

import asyncio
import re
import time
from collections import OrderedDict
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, SecretStr

from app.core.access import SessionStore, verify_password
from app.infrastructure.cache.session_cache import SessionCaches
from app.infrastructure.storage.drafts import Drafts
from app.application.services.memory_extraction import extract_for_review
from app.interfaces.http.dependencies import get_provider_config_manager
from app.core.memory import normalize, safe_value, sensitive_text

COOKIE = "orion_session"
PUBLIC = {("GET", "/health"), ("GET", "/auth/session"), ("POST", "/auth/login"),
          ("POST", "/auth/logout"), ("GET", "/history"), ("POST", "/chat"),
          ("GET", "/memory"), ("PUT", "/memory"), ("POST", "/history/review"),
          ("POST", "/history/save"), ("GET", "/history/conversations")}
CONVERSATION_PATH = re.compile(r"/history/conversations/(?:default|[a-f0-9]{32})")


class Login(BaseModel):
    password: SecretStr = Field(min_length=1, max_length=512)


class MemorySettings(BaseModel):
    enabled: bool
    days: int = Field(default=1, ge=1, le=7)


class MemoryCorrection(BaseModel):
    value: str = Field(min_length=2, max_length=240)


class DraftRequest(BaseModel):
    conversation_id: str = Field(pattern=r"^(default|[a-f0-9]{32})$")


class SaveDraft(DraftRequest):
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    selected: dict[int, str] = Field(default_factory=dict, max_length=200)


class ReviewDraft(DraftRequest):
    use_local: bool = False


class RenameConversation(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class Limits:
    """Bound pending work and short-window rates independently of session rotation."""

    def __init__(self, settings):
        self.settings = settings
        self.windows = OrderedDict()
        self.slots = asyncio.Semaphore(1)
        self.pending = 0

    def allow(self, key, maximum):
        now = time.monotonic()
        while self.windows and next(iter(self.windows.values()))[0] <= now:
            self.windows.popitem(last=False)
        if key not in self.windows:
            if len(self.windows) >= 4096:
                return False
            self.windows[key] = [now + 60, 0]
        self.windows[key][1] += 1
        return self.windows[key][1] <= maximum

    @asynccontextmanager
    async def admit(self):
        if self.pending >= 1 + self.settings.chat_queue_size:
            raise HTTPException(429, "Orion is busy. Please retry shortly.")
        self.pending += 1
        try:
            async with asyncio.timeout(self.settings.chat_timeout_seconds), self.slots:
                yield
        except TimeoutError:
            raise HTTPException(504, "This mission timed out.") from None
        finally:
            self.pending -= 1


def install_access(app: FastAPI, settings):
    store = SessionStore(settings.database_url)
    limits = Limits(settings)
    app.state.sessions, app.state.limits = store, limits
    app.state.settings = settings
    app.state.session_caches = SessionCaches(settings.cache_ttl_seconds)
    app.state.drafts = Drafts()

    def rotate(request, admin):
        old = request.state.identity
        token, identity, ttl = store.rotate(old[0] if old else None, admin)
        if old:
            app.state.session_caches.discard(old[0], bool(old[1]))
            app.state.drafts.discard(old[0])
        request.state.identity = identity
        request.state.new_cookie = (token, ttl)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Invalid request fields."}, status_code=422)

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        path, method = request.url.path, request.method
        peer = request.client.host if request.client else "unknown"
        if path == "/auth/login" and method == "POST" and not limits.allow(("login", peer), 5):
            return JSONResponse({"detail": "Retry login in one minute."}, 429)
        identity = store.lookup(request.cookies.get(COOKIE, ""))
        request.state.identity = identity
        admin = bool(identity and identity[1])
        memory_route = ((method == "GET" and path == "/memory/items")
                        or (method in {"PUT", "DELETE"} and path.startswith("/memory/items/")
                            and path.removeprefix("/memory/items/").isascii()
                            and path.removeprefix("/memory/items/").isdigit()))
        conversation_route = method in {"GET", "PUT", "DELETE"} and CONVERSATION_PATH.fullmatch(path)
        if (method, path) not in PUBLIC and not memory_route and not conversation_route and not admin:
            return JSONResponse({"detail": "Administrator sign-in required."}, 403)
        if method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("x-orion-request") != "1":
                return JSONResponse({"detail": "Missing same-origin request header."}, 403)
            if path == "/chat" and request.query_params:
                return JSONResponse({"detail": "Chat overrides are not accepted."}, 422)
            # Reject oversized and unbounded/chunked uploads before JSON parsing.
            size = request.headers.get("content-length", "0" if method == "DELETE" else "")
            if "transfer-encoding" in request.headers:
                return JSONResponse({"detail": "Chunked bodies are not accepted."}, 413)
            if not size.isascii() or not size.isdigit() or len(size) > 6 or int(size) > 98304:
                return JSONResponse({"detail": "Request body too large or length missing."}, 413)
        if path == "/chat" and not limits.allow(("chat", peer), settings.chat_requests_per_minute):
            return JSONResponse({"detail": "Please retry shortly."}, 429)
        if not identity and (memory_route or path.startswith("/history") or path in ("/auth/session", "/chat", "/memory")):
            if not limits.allow(("sessions", peer), 60):
                return JSONResponse({"detail": "Please retry shortly."}, 429)
            rotate(request, False)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        cookie = getattr(request.state, "new_cookie", None)
        if cookie:
            response.set_cookie(COOKIE, cookie[0], max_age=cookie[1], httponly=True,
                                secure=settings.session_cookie_secure, samesite="strict", path="/")
        return response

    @app.get("/auth/session")
    async def session(request: Request):
        return {"role": "admin" if request.state.identity[1] else "visitor"}

    @app.post("/auth/login")
    async def login(request: Request, credentials: Login):
        verifier = settings.admin_password_hash
        if not verifier or not await asyncio.to_thread(verify_password, credentials.password.get_secret_value(),
                                                       verifier.get_secret_value()):
            raise HTTPException(401, "Sign-in failed.")
        rotate(request, True)
        return {"role": "admin"}

    @app.post("/auth/logout")
    async def logout(request: Request):
        rotate(request, False)
        return {"role": "visitor"}

    @app.get("/history")
    async def history(request: Request):
        return store.history(request.state.identity[0])

    @app.get("/history/conversations")
    async def recent_conversations(request: Request, before: int = 2**63 - 1, before_id: str = "~"):
        return store.conversation.recents(request.state.identity[0], max(0, min(before, 2**63 - 1)), before_id)

    @app.get("/history/conversations/{conversation_id}")
    async def open_conversation(request: Request, conversation_id: str):
        result = store.history(request.state.identity[0], conversation_id)
        if not result:
            raise HTTPException(404, "Conversation not found.")
        return result

    @app.put("/history/conversations/{conversation_id}")
    async def rename_conversation(request: Request, conversation_id: str, data: RenameConversation):
        title = " ".join(data.title.split())
        if not title or sensitive_text(title):
            raise HTTPException(422, "Use a short title without credentials.")
        if not store.conversation.rename(request.state.identity[0], conversation_id, title):
            raise HTTPException(404, "Conversation not found.")
        return {"renamed": True}

    @app.delete("/history/conversations/{conversation_id}")
    async def delete_conversation(request: Request, conversation_id: str):
        owner, admin = request.state.identity
        async with limits.admit():
            if not store.conversation.delete(owner, conversation_id):
                raise HTTPException(404, "Conversation not found.")
            app.state.drafts.discard(owner, conversation_id)
            await app.state.session_caches.get(owner, bool(admin)).clear()
            search = getattr(app.state, "web_search", None)
            if search:
                for key in list(search.cache):
                    if key[0] == f"{owner}:{conversation_id}":
                        search.cache.pop(key, None)
        return {"deleted": True, "memory_retained": True}

    @app.post("/history/review")
    async def review_draft(request: Request, data: ReviewDraft):
        owner, admin = request.state.identity
        turns = store.conversation.review_source(owner, data.conversation_id)
        if not turns:
            raise HTTPException(404, "No saved turns to review.")
        draft = app.state.drafts.open(owner, data.conversation_id, turns)
        revision = draft.revision
        if data.use_local:
            peer = request.client.host if request.client else "unknown"
            if not limits.allow(("memory-extraction", peer), 6):
                raise HTTPException(429, "Too many extraction requests. Retry shortly.")
            async with limits.admit():
                points, metrics = await extract_for_review(
                    draft, get_provider_config_manager(), settings, app.state.local_model_index, not admin,
                    use_local=True,
                )
                current = store.conversation.review_source(owner, data.conversation_id)
                if not current or current[-1][0] != turns[-1][0] or app.state.drafts.get(owner, data.conversation_id) is not draft:
                    raise HTTPException(409, "The conversation changed. Open the review again.")
                draft.reviewed_points, draft.extraction = points, metrics
        else:
            points, metrics = await extract_for_review(
                draft, None, None, None, not admin, use_local=False,
            )
            draft.reviewed_points, draft.extraction = points, metrics
        return {"revision": revision, "points": points, "turn_count": len(draft.turns), "extraction": metrics}

    @app.post("/history/save")
    async def save_draft(request: Request, data: SaveDraft):
        owner = request.state.identity[0]
        draft = app.state.drafts.get(owner, data.conversation_id)
        if not draft or draft.revision != data.revision:
            raise HTTPException(409, "The review changed or expired. Open it again.")
        if draft.reviewed_points is None:
            raise HTTPException(409, "Review the draft before saving.")
        candidates = {point["id"]: point for point in draft.reviewed_points}
        selected = []
        for point_id, edited in data.selected.items():
            point = candidates.get(point_id)
            value = edited.strip()
            if not point or not safe_value(value) or not normalize(value):
                raise HTTPException(422, "Select valid memory points without credentials.")
            selected.append((draft.turns[point["turn"]][0], point["kind"], value))
        if not selected:
            raise HTTPException(422, "Select at least one memory point.")
        if not store.conversation.approve(owner, data.conversation_id, draft.turns[-1][0], selected):
            raise HTTPException(409, "The conversation changed. Open the review again.")
        app.state.drafts.discard(owner, data.conversation_id)
        return {"saved": True}

    @app.get("/memory")
    async def memory_settings(request: Request):
        return store.memory_settings(request.state.identity[0])

    @app.put("/memory")
    async def configure_memory(request: Request, config: MemorySettings):
        owner = request.state.identity[0]
        store.configure_memory(owner, config.enabled, config.days)
        return store.memory_settings(owner)

    @app.get("/memory/items")
    async def memory_items(request: Request, before: int = 2**63 - 1):
        return store.memory_items(request.state.identity[0], max(0, min(before, 2**63 - 1)))

    @app.put("/memory/items/{point}")
    async def correct_memory(request: Request, point: int, correction: MemoryCorrection):
        value = correction.value.strip()
        if not safe_value(value) or not normalize(value):
            raise HTTPException(422, "Memory requires a short statement without credentials.")
        changed = store.change_memory(request.state.identity[0], point, value) if 0 < point < 2**63 else False
        if changed is None:
            raise HTTPException(409, "That memory point already exists.")
        if not changed:
            raise HTTPException(404, "Memory point not found.")
        return {"updated": True}

    @app.delete("/memory/items/{point}")
    async def delete_memory(request: Request, point: int):
        if not 0 < point < 2**63 or not store.change_memory(request.state.identity[0], point):
            raise HTTPException(404, "Memory point not found.")
        return {"deleted": True}
