from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, system
from app.core.config import get_settings
from app.core.logging import configure_logging

configure_logging()
settings = get_settings()
settings.require_production_secrets()

app = FastAPI(title="VERITAS", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(system.router)
