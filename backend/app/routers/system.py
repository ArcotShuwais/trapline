"""Health check and the synthetic demo seed."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import __version__
from ..config import Settings, load_settings
from ..db import get_db
from ..connectors.status import all_statuses
from ..deps import get_bundle
from ..llm.factory import ModelBundle
from ..seed import seed_demo

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health(settings: Settings = Depends(load_settings), bundle: ModelBundle = Depends(get_bundle)) -> dict:
    return {
        "status": "ok",
        "version": __version__,
        "llm_mode": bundle.mode,
        "llm_detail": bundle.detail,
        "llm_degraded": bundle.degraded,
        "llm_last_error": bundle.last_error,
        "database": "postgres" if settings.db_url.startswith("postgres") else "sqlite",
        "data_dir": str(settings.data_dir),
        "blocklist_online": settings.blocklist_online,
        "telegram_token_present": bool(settings.telegram_bot_token),
        "connectors": {status.slug: status.state for status in all_statuses(settings)},
        "reply_max_words": settings.reply_max_words,
        "context_window": settings.context_window,
    }


@router.post("/admin/seed")
def seed(db: Session = Depends(get_db)) -> dict:
    return seed_demo(db)
