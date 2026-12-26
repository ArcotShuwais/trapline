from __future__ import annotations

from dataclasses import dataclass
import itertools

import pytest

from app import db as db_module
from app.agents.conversation import ConversationAgent
from app.config import load_settings
from app.llm.factory import build_model
from app.models import Account, Case, Conversation, Scope
from app.timeutil import utcnow


@dataclass
class Ctx:
    case: Case
    account: Account
    conversation: Conversation
    scope: Scope


@pytest.fixture()
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAPLINE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TRAPLINE_LLM_MODE", "mock")
    monkeypatch.setenv("TRAPLINE_BLOCKLIST_ONLINE", "0")
    for name in ("DATABASE_URL", "FREE_MODEL_BASE_URL", "FREE_MODEL_API_KEY", "TELEGRAM_BOT_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    current = load_settings()
    current.ensure_dirs()
    return current


@pytest.fixture()
def database(settings):
    engine = db_module.init_db(f"sqlite:///{settings.data_dir / 'trapline.db'}")
    yield engine
    engine.dispose()


@pytest.fixture()
def db(database):
    session = db_module.session()
    yield session
    session.close()


@pytest.fixture()
def agent(settings):
    return ConversationAgent(settings, build_model(settings).model)


@pytest.fixture()
def make_case(db):
    counter = itertools.count(1)

    def factory(
        *,
        approved: bool = True,
        platform: str = "telegram",
        handle: str | None = None,
        outbound_allowed: bool = True,
        reference: str | None = None,
    ) -> Ctx:
        number = next(counter)
        case = Case(
            reference=reference or f"TN-CYB-2026-9{number:03d}",
            category="investment fraud",
            subject_profile="Synthetic suspect for tests.",
        )
        db.add(case)
        db.flush()
        scope = Scope(
            case_id=case.id,
            objective="Test the decoy loop.",
            approved=approved,
            approved_by="Inspector" if approved else "",
            approved_at=utcnow() if approved else None,
        )
        db.add(scope)
        db.flush()
        account = Account(
            case_id=case.id,
            platform=platform,
            handle=handle or f"@demo_suspect_{number}",
            outbound_allowed=outbound_allowed,
            connector_status="connected",
        )
        db.add(account)
        db.flush()
        conversation = Conversation(
            case_id=case.id,
            account_id=account.id,
            platform=platform,
            remote_handle=account.handle,
        )
        db.add(conversation)
        db.commit()
        return Ctx(case=case, account=account, conversation=conversation, scope=scope)

    return factory
