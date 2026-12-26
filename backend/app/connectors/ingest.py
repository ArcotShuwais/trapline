"""One road for every inbound platform message.

Telegram, WhatsApp and Messenger all land here, so the decoy reply, the evidence
extraction and the stage tags are exactly the same as in the dashboard demo.
"""

from __future__ import annotations

from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.conversation import (
    ConversationAgent,
    ConversationStopped,
    OutboundNotPermitted,
    ScopeNotApproved,
)
from ..config import Settings
from ..llm.factory import build_model
from ..models import Account, AuditEvent, Conversation
from .base import ConnectorError, IngestOutcome, redact

Sender = Callable[[str, Conversation], None]


def _variants(value: str) -> set[str]:
    """Every way an officer may have written the same account.

    "@Demo_suspect", "demo_suspect"; "+919000000011", "919000000011" and
    "9000000011" all point at the same account.
    """
    cleaned = (value or "").strip().lstrip("@").lower()
    variants = {cleaned} if cleaned else set()
    digits = "".join(ch for ch in cleaned if ch.isdigit())
    if digits:
        variants.add(digits)
        variants.add(digits[-10:])
    return variants


def find_conversation(db: Session, platform: str, sender_id: str, alias: str = "") -> Conversation | None:
    """Find the case chat that belongs to this platform account.

    The platform account id is stored in the conversation's remote handle, or in the
    account handle with an @ in front. Both are checked, so an officer can paste
    either form when the case is opened.
    """
    wanted = _variants(sender_id)
    if alias:
        wanted |= _variants(alias)
    if not wanted:
        return None

    rows = db.scalars(
        select(Conversation).where(Conversation.platform == platform).order_by(Conversation.created_at)
    ).all()
    for conversation in rows:
        if _variants(conversation.remote_handle) & wanted:
            return conversation
        account = db.get(Account, conversation.account_id)
        if account is not None and _variants(account.handle) & wanted:
            return conversation
    return None


def handle_platform_message(
    db: Session,
    settings: Settings,
    *,
    platform: str,
    sender_id: str,
    text: str,
    external_id: str = "",
    alias: str = "",
    sender: Sender | None = None,
) -> IngestOutcome:
    """Store the message, make the decoy reply, and send it back out.

    Every failure ends as a plain sentence for the officer. The message itself is
    stored before any reply is attempted, so evidence is never lost.
    """
    conversation = find_conversation(db, platform, sender_id, alias)
    if conversation is None:
        return IngestOutcome(
            status="not_linked",
            platform=platform,
            sender=sender_id,
            notice=(
                f"No case has this {platform} account linked yet. Open the case, add the account with "
                f"handle {sender_id}, then send the message again."
            ),
        )

    agent = ConversationAgent(settings, build_model(settings).model)
    try:
        turn = agent.handle_inbound(db, conversation, text, external_id)
    except ScopeNotApproved as exc:
        return _blocked(platform, sender_id, conversation.id, str(exc))
    except OutboundNotPermitted as exc:
        return _blocked(platform, sender_id, conversation.id, str(exc))
    except ConversationStopped as exc:
        return _blocked(platform, sender_id, conversation.id, str(exc))

    indicators = turn.indicators
    if not turn.reply:
        return IngestOutcome(
            status="stored",
            platform=platform,
            sender=sender_id,
            conversation_id=conversation.id,
            notice=turn.notice or "The message is stored. No reply was sent.",
            indicators=indicators,
        )

    if sender is None:
        return IngestOutcome(
            status="send_failed",
            platform=platform,
            sender=sender_id,
            conversation_id=conversation.id,
            reply=turn.reply,
            notice="The reply is saved, but no sender is set for this platform.",
            indicators=indicators,
        )

    try:
        sender(turn.reply, conversation)
    except ConnectorError as exc:
        _audit(db, conversation.case_id, platform, "send_failed", str(exc))
        return IngestOutcome(
            status="send_failed",
            platform=platform,
            sender=sender_id,
            conversation_id=conversation.id,
            reply=turn.reply,
            notice=f"The reply is saved, but {platform} did not accept it: {redact(exc.message)}",
            indicators=indicators,
        )

    _audit(db, conversation.case_id, platform, "reply_sent", "")
    return IngestOutcome(
        status="replied",
        platform=platform,
        sender=sender_id,
        conversation_id=conversation.id,
        reply=turn.reply,
        notice="The suspect message is stored and the decoy reply was sent.",
        indicators=indicators,
    )


def _blocked(platform: str, sender_id: str, conversation_id: str, message: str) -> IngestOutcome:
    return IngestOutcome(
        status="blocked",
        platform=platform,
        sender=sender_id,
        conversation_id=conversation_id,
        notice=message,
    )


def _audit(db: Session, case_id: str, platform: str, action: str, detail: str) -> None:
    db.add(AuditEvent(case_id=case_id, actor=f"{platform}_connector", action=action, detail={"detail": detail}))
    db.commit()
