"""Purpose: configure and expose the FastAPI application instance."""

import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from starlette.requests import Request
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.interfaces.http.access import install_access

from app.core.config import get_settings
from app.core.errors import ApplicationError, LLMConfigurationError, LLMProviderError
from app.core.logging import configure_logging
from app.interfaces.http.endpoints import register_endpoints
from app.core.model_router.local_registry import LocalModelIndex
from app.infrastructure.web_search import SearXNG, WebSearch

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create the FastAPI app and attach the Sprint 2 endpoints."""
    configure_logging()
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Orion AI backend with Decision Engine routing and isolated LLM integration.",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    register_exception_handlers(app)
    register_endpoints(app)
    install_access(app, settings)
    app.state.local_model_index = LocalModelIndex()
    app.state.web_search = None
    if settings.searxng_url:
        try:
            app.state.web_search = WebSearch((SearXNG(settings.searxng_url),), settings.web_trusted_domains)
        except ValueError:
            logger.warning("Web retrieval disabled: configure a literal loopback SearXNG origin.")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"])

    return app


def register_exception_handlers(app: FastAPI) -> None:
    """Register application-level exception handlers."""

    @app.exception_handler(LLMConfigurationError)
    async def handle_llm_configuration_error(
        request: Request,
        exc: LLMConfigurationError,
    ) -> JSONResponse:
        logger.error("LLM configuration error on %s: %s", request.url.path, exc)
        return JSONResponse(
            status_code=503,
            content={"detail": "LLM provider is not configured. Please check provider settings."},
        )

    @app.exception_handler(LLMProviderError)
    async def handle_llm_provider_error(
        request: Request,
        exc: LLMProviderError,
    ) -> JSONResponse:
        logger.exception("LLM provider error on %s", request.url.path)
        return JSONResponse(
            status_code=502,
            content={"detail": "LLM provider is temporarily unavailable. Please try again later."},
        )

    @app.exception_handler(ApplicationError)
    async def handle_application_error(
        request: Request,
        exc: ApplicationError,
    ) -> JSONResponse:
        logger.error("Application error on %s: %s", request.url.path, exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "The request could not be completed."},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "Unexpected error on %s.",
            request.url.path,
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        return JSONResponse(status_code=500, content={"detail": "Internal server error."})


app = create_app()
