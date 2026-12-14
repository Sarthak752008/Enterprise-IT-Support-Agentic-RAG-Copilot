"""FastAPI application entrypoint with security middleware and safe exception handling."""

from contextlib import asynccontextmanager
import threading

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.approvals import router as approvals_router
from app.api.routes.auth import router as auth_router
from app.api.routes.chat import router as chat_router
from app.api.routes.health import router as health_router
from app.api.routes.knowledge import router as knowledge_router
from app.api.routes.observability import router as observability_router
from app.api.routes.tickets import router as tickets_router
from app.api.routes.users import router as users_router
from app.core.config import get_settings
from app.core.middleware import SecurityAndCorrelationMiddleware, get_request_id
from app.agents.checkpointer import SQLAlchemyCheckpointSaver
from app.database.session import engine
from app.rag.embeddings import EmbeddingLoadError, get_default_embedding_provider
from app.rag.reranker import get_default_reranker


@asynccontextmanager
async def _lifespan(app_instance: FastAPI):
    settings = get_settings()
    checkpointer = SQLAlchemyCheckpointSaver(engine)
    app_instance.state.checkpointer = checkpointer
    if settings.app_env != "test":
        def _prewarm_embeddings() -> None:
            try:
                get_default_embedding_provider().embed_query("warmup")
            except EmbeddingLoadError:
                pass

        threading.Thread(target=_prewarm_embeddings, name="embedding-warmup", daemon=True).start()
        get_default_reranker().start_warmup()
    try:
        yield
    finally:
        checkpointer.close()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=_lifespan,
    )

    app.add_middleware(SecurityAndCorrelationMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url, "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID", "X-Admin-API-Key"],
    )

    @app.exception_handler(Exception)
    async def _safe_unhandled_exception(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={
                "detail": "An unexpected internal error occurred.",
                "request_id": get_request_id(),
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _safe_chat_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        if not request.url.path.startswith(f"{settings.api_v1_prefix}/chat/"):
            return await request_validation_exception_handler(request, exc)
        return JSONResponse(
            status_code=422,
            content={
                "detail": [{key: error[key] for key in ("loc", "msg", "type")} for error in exc.errors()],
                "request_id": get_request_id(),
            },
        )

    app.include_router(health_router, prefix=settings.api_v1_prefix)
    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(users_router, prefix=settings.api_v1_prefix)
    app.include_router(knowledge_router, prefix=settings.api_v1_prefix)
    app.include_router(chat_router, prefix=settings.api_v1_prefix)
    app.include_router(tickets_router, prefix=settings.api_v1_prefix)
    app.include_router(approvals_router, prefix=settings.api_v1_prefix)
    app.include_router(observability_router, prefix=settings.api_v1_prefix)

    @app.get("/", tags=["root"])
    async def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "status": "running",
            "docs": "/docs",
            "health": f"{settings.api_v1_prefix}/health",
        }

    return app


app = create_app()
