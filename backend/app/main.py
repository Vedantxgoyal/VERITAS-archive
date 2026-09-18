from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, metrics, system
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.middleware import REQUEST_ID_HEADER, request_context_middleware
from app.core.redis import close_redis_client
from app.core.telemetry import configure_telemetry, shutdown_telemetry
from app.db.session import engine

configure_logging()
settings = get_settings()
settings.require_production_secrets()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    yield
    shutdown_telemetry(tracer_provider)
    await close_redis_client()
    await engine.dispose()


app = FastAPI(
    title="VERITAS",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.middleware("http")(request_context_middleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER],
    expose_headers=[REQUEST_ID_HEADER],
)

app.include_router(auth.router)
app.include_router(system.router)
app.include_router(metrics.router)

tracer_provider = configure_telemetry(app, engine)
