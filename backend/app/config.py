"""Runtime settings. Every value is optional: TrapLine boots with no env at all."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _flag(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _num(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    db_url: str
    llm_mode: str
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    blocklist_online: bool
    blocklist_timeout: float
    reply_max_words: int
    reply_max_sentences: int
    context_window: int
    telegram_bot_token: str
    telegram_poll: bool
    meta_verify_token: str
    whatsapp_token: str
    whatsapp_phone_number_id: str
    messenger_page_token: str
    web_agent_enabled: bool
    web_agent_max_steps: int
    web_agent_page_timeout: float

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.exports_dir.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    data_dir = Path(os.environ.get("TRAPLINE_DATA_DIR") or (PROJECT_ROOT / "data")).resolve()
    base_url = os.environ.get("FREE_MODEL_BASE_URL", "").strip()
    mode = os.environ.get("TRAPLINE_LLM_MODE", "").strip().lower()
    if not mode:
        mode = "openai_compat" if base_url else "mock"
    db_url = os.environ.get("DATABASE_URL", "").strip() or f"sqlite:///{data_dir / 'trapline.db'}"
    return Settings(
        data_dir=data_dir,
        db_url=db_url,
        llm_mode=mode,
        llm_base_url=base_url,
        llm_api_key=os.environ.get("FREE_MODEL_API_KEY", "").strip(),
        llm_model=os.environ.get("FREE_MODEL_NAME", "qwen2.5:7b").strip(),
        blocklist_online=_flag("TRAPLINE_BLOCKLIST_ONLINE", "0"),
        blocklist_timeout=_num("TRAPLINE_BLOCKLIST_TIMEOUT", 2.0),
        reply_max_words=int(_num("TRAPLINE_REPLY_MAX_WORDS", 30)),
        reply_max_sentences=int(_num("TRAPLINE_REPLY_MAX_SENTENCES", 2)),
        context_window=int(_num("TRAPLINE_CONTEXT_WINDOW", 6)),
        telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_poll=_flag("TRAPLINE_TELEGRAM_POLL", "1"),
        meta_verify_token=os.environ.get("META_VERIFY_TOKEN", "").strip(),
        whatsapp_token=os.environ.get("WHATSAPP_TOKEN", "").strip(),
        whatsapp_phone_number_id=os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
        messenger_page_token=os.environ.get("MESSENGER_PAGE_TOKEN", "").strip(),
        web_agent_enabled=_flag("TRAPLINE_WEB_AGENT", "0"),
        web_agent_max_steps=int(_num("TRAPLINE_WEB_MAX_STEPS", 6)),
        web_agent_page_timeout=_num("TRAPLINE_WEB_TIMEOUT", 20.0),
    )
