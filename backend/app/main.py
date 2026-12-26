"""TrapLine API. Start with: uvicorn app.main:app --port 8000"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .config import load_settings
from .db import init_db
from .connectors.telegram import RUNTIME as TELEGRAM
from .routers import cases, chat, connectors, intel, shops, system, web_agent


def create_app() -> FastAPI:
    settings = load_settings()
    application = FastAPI(
        title="TrapLine API",
        version=__version__,
        description="Agentic decoy honeypot for cyber crime investigators. Synthetic demo data only.",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.on_event("startup")
    def _startup() -> None:  # pragma: no cover - uvicorn hook
        settings.ensure_dirs()
        init_db()
        # The Telegram reader starts only when a token is present. No token, no thread.
        if settings.telegram_bot_token and settings.telegram_poll:
            TELEGRAM.start(settings)

    @application.on_event("shutdown")
    def _shutdown() -> None:  # pragma: no cover - uvicorn hook
        TELEGRAM.stop()

    application.include_router(system.router)
    application.include_router(cases.router)
    application.include_router(chat.router)
    application.include_router(intel.router)
    application.include_router(connectors.router)
    application.include_router(shops.router)
    application.include_router(web_agent.router)

    @application.get("/")
    def root() -> dict:
        return {
            "name": "TrapLine API",
            "version": __version__,
            "docs": "/docs",
            "mode": settings.llm_mode,
            "notice": "Synthetic demo data only. No real victim, suspect or account data.",
        }

    return application


app = create_app()
