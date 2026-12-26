"""Conversation Management Agent.

Rule triage first, then one short reply from the reply model. Holds the 5-state decoy
loop, the sliding 6-message window, the 30-word cap, and the pause, takeover and stop
controls. No reply is sent until the officer approves the case scope.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..blocklist import check_url
from ..config import Settings
from ..enums import (
    BAIT_PAYMENT,
    COOLDOWN,
    FEIGN_ISSUE,
    HOOK,
    KIND_URL,
    STALL,
    STATE_ORDER,
    STATUS_ACTIVE,
    STATUS_PAUSED,
    STATUS_STOPPED,
    STATUS_TAKEN_OVER,
)
from ..llm.base import ReplyModel
from ..models import Account, AiSummary, AuditEvent, Case, Conversation, Indicator, Message, Scope
from ..timeutil import utcnow
from .extraction import extract

SYSTEM_PROMPT = (
    "You are a decoy chat assistant for a Tamil Nadu Police cyber crime investigation. "
    "You write as a cooperative but careful member of the public. You never say you are police, "
    "never threaten, never promise money and never agree to pay. Keep every reply to 1 or 2 short "
    "sentences and at most 30 words. Ask one question at a time. Stay inside the officer's approved scope."
)

STATE_INSTRUCTIONS = {
    HOOK: "Goal: get the suspect to describe the offer or the deal. Sound interested but careful.",
    STALL: "Goal: slow the exchange down. Say you are busy or the app is slow. Do not agree to pay yet.",
    FEIGN_ISSUE: "Goal: act blocked by a payment problem. Ask what you should do next.",
    BAIT_PAYMENT: "Goal: ask for the exact payment handle, account name or link so it can be checked.",
    COOLDOWN: "Goal: end politely and go quiet. Say you will reply later.",
}

# Seconds the decoy waits before sending. Looks like a person, not a bot.
DELAY_RANGES = {
    HOOK: (4, 9),
    STALL: (18, 45),
    FEIGN_ISSUE: (30, 75),
    BAIT_PAYMENT: (15, 40),
    COOLDOWN: (60, 150),
}

# Suspect replies needed before the decoy moves to the next state.
TURNS_PER_STATE = {HOOK: 1, STALL: 1, FEIGN_ISSUE: 1, BAIT_PAYMENT: 1, COOLDOWN: 10**6}

PAYMENT_PRESSURE_RE = re.compile(
    r"(?i)\b(pay|paid|payment|send|transfer|deposit|upi|gpay|phonepe|paytm|amount|fee|advance|"
    r"invest|profit|refund|commission)\b"
)
NEGATION_RE = re.compile(
    r"(?i)\b(i have no|i don't have|i do not have|no account|never paid|not my|no upi|"
    r"nothing yet|i never|no money)\b"
)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


class ScopeNotApproved(Exception):
    """The officer has not approved the engagement scope yet."""


class OutboundNotPermitted(Exception):
    """The platform does not allow outbound messages for this account."""


class ConversationStopped(Exception):
    """The conversation is stopped. No AI reply is sent."""


@dataclass
class TurnResult:
    conversation_id: str
    state: str
    previous_state: str
    next_state: str
    intent: str
    inbound_id: str
    reply_id: str | None = None
    reply: str | None = None
    delay_seconds: float = 0.0
    indicators: list[dict] = field(default_factory=list)
    needs_human: bool = False
    notice: str = ""

    def to_dict(self) -> dict:
        return {
            "conversation_id": self.conversation_id,
            "state": self.state,
            "previous_state": self.previous_state,
            "next_state": self.next_state,
            "intent": self.intent,
            "inbound_id": self.inbound_id,
            "reply_id": self.reply_id,
            "reply": self.reply,
            "send_after_seconds": self.delay_seconds,
            "indicators": self.indicators,
            "needs_human": self.needs_human,
            "notice": self.notice,
        }


def classify_intent(text: str) -> str:
    if PAYMENT_PRESSURE_RE.search(text):
        return "payment_pressure"
    if extract(text):
        return "shared_details"
    if "?" in text:
        return "question"
    if len(text.split()) <= 3:
        return "short"
    return "statement"


def advance_state(state: str) -> str:
    try:
        index = STATE_ORDER.index(state)
    except ValueError:
        return HOOK
    return STATE_ORDER[min(index + 1, len(STATE_ORDER) - 1)]


def reply_delay(state: str, salt: str) -> float:
    low, high = DELAY_RANGES.get(state, (5, 15))
    digest = hashlib.sha256(f"{state}:{salt}".encode("utf-8")).hexdigest()
    return float(low + int(digest[:8], 16) % (high - low + 1))


def enforce_reply_limits(text: str, max_words: int, max_sentences: int) -> str:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return ""
    parts = [part for part in SENTENCE_SPLIT_RE.split(cleaned) if part.strip()]
    cleaned = " ".join(parts[:max_sentences])
    words = cleaned.split()
    if len(words) > max_words:
        cleaned = " ".join(words[:max_words]).rstrip(",;:-") + "."
    return cleaned


def detect_contradiction(prior_suspect_texts: Sequence[str], new_text: str) -> bool:
    """True when the suspect denied something earlier and now gives that detail."""
    if not any(NEGATION_RE.search(text) for text in prior_suspect_texts):
        return False
    return bool(extract(new_text))


def _one_line(text: str, limit: int = 18) -> str:
    words = text.split()
    head = " ".join(words[:limit])
    return head + (" ..." if len(words) > limit else "")


class ConversationAgent:
    def __init__(self, settings: Settings, model: ReplyModel) -> None:
        self.settings = settings
        self.model = model

    # ---------------- controls ----------------

    def set_status(self, db: Session, conversation: Conversation, status: str, reason: str = "") -> Conversation:
        if conversation.status == STATUS_STOPPED and status != STATUS_STOPPED:
            raise ConversationStopped("This conversation is stopped and cannot be restarted.")
        conversation.status = status
        conversation.updated_at = utcnow()
        if status == STATUS_PAUSED and reason:
            conversation.flag_reason = reason
        if status == STATUS_ACTIVE:
            conversation.flag_reason = ""
            conversation.needs_human = False
        self._audit(db, conversation.case_id, "officer", f"status_{status}", {"reason": reason})
        db.commit()
        return conversation

    def officer_message(self, db: Session, conversation: Conversation, text: str) -> Message:
        if conversation.status == STATUS_STOPPED:
            raise ConversationStopped("This conversation is stopped.")
        conversation.status = STATUS_TAKEN_OVER
        conversation.updated_at = utcnow()
        message = Message(
            case_id=conversation.case_id,
            conversation_id=conversation.id,
            direction="outbound",
            author_role="officer",
            raw_text=text,
            state_at=conversation.state,
            turn_index=conversation.turn_count,
        )
        db.add(message)
        self._audit(db, conversation.case_id, "officer", "manual_message", {"conversation_id": conversation.id})
        db.commit()
        db.refresh(message)
        return message

    # ---------------- main turn ----------------

    def handle_inbound(
        self,
        db: Session,
        conversation: Conversation,
        text: str,
        external_id: str = "",
    ) -> TurnResult:
        case = db.get(Case, conversation.case_id)
        if case is None:
            raise ValueError("Conversation has no case.")
        scope = db.scalar(select(Scope).where(Scope.case_id == case.id))
        if scope is None or not scope.approved:
            raise ScopeNotApproved(
                "The officer must approve the engagement scope before TrapLine replies."
            )
        account = db.get(Account, conversation.account_id)
        if account is not None and not account.outbound_allowed:
            raise OutboundNotPermitted(
                f"{conversation.platform} does not allow outbound messages yet for this account."
            )
        if conversation.status == STATUS_STOPPED:
            raise ConversationStopped("This conversation is stopped. No AI reply is sent.")

        now = utcnow()
        previous_state = conversation.state or HOOK
        turn_index = (conversation.turn_count or 0) + 1

        inbound = Message(
            case_id=case.id,
            conversation_id=conversation.id,
            direction="inbound",
            author_role="suspect",
            raw_text=text,
            external_id=external_id,
            state_at=previous_state,
            turn_index=turn_index,
            created_at=now,
        )
        db.add(inbound)
        db.flush()

        stored = self._store_indicators(db, case, conversation, inbound, text)
        history = self._window(db, conversation.id)
        intent = classify_intent(text)
        prior_suspect = [
            m.raw_text
            for m in history
            if m.author_role == "suspect" and m.id != inbound.id
        ]

        conversation.turn_count = turn_index
        conversation.updated_at = now

        if detect_contradiction(prior_suspect, text):
            conversation.needs_human = True
            conversation.status = STATUS_PAUSED
            conversation.flag_reason = (
                "The suspect said one thing earlier and the opposite now. Officer review needed before the next reply."
            )
            self._audit(
                db,
                case.id,
                "conversation_agent",
                "escalated_contradiction",
                {"conversation_id": conversation.id, "message_id": inbound.id},
            )
            db.commit()
            return TurnResult(
                conversation_id=conversation.id,
                state=previous_state,
                previous_state=previous_state,
                next_state=previous_state,
                intent=intent,
                inbound_id=inbound.id,
                indicators=[self._indicator_dict(i) for i in stored],
                needs_human=True,
                notice="Paused. The suspect contradicted an earlier statement. Officer review needed.",
            )

        if (conversation.status or STATUS_ACTIVE) in {STATUS_PAUSED, STATUS_TAKEN_OVER}:
            db.commit()
            return TurnResult(
                conversation_id=conversation.id,
                state=previous_state,
                previous_state=previous_state,
                next_state=previous_state,
                intent=intent,
                inbound_id=inbound.id,
                indicators=[self._indicator_dict(i) for i in stored],
                notice="The message is stored. No AI reply while the officer has control.",
            )

        if scope.max_turns and turn_index > scope.max_turns:
            conversation.status = STATUS_PAUSED
            conversation.needs_human = True
            conversation.flag_reason = "Turn limit from the approved scope is reached."
            self._audit(db, case.id, "conversation_agent", "paused_turn_limit", {"conversation_id": conversation.id})
            db.commit()
            return TurnResult(
                conversation_id=conversation.id,
                state=previous_state,
                previous_state=previous_state,
                next_state=previous_state,
                intent=intent,
                inbound_id=inbound.id,
                indicators=[self._indicator_dict(i) for i in stored],
                needs_human=True,
                notice="Paused. The approved turn limit is reached.",
            )

        # Reply for the state we are in, then move the state on.
        system = f"{SYSTEM_PROMPT}\nCurrent stage: {STATE_INSTRUCTIONS.get(previous_state, '')}"
        raw_reply = self.model.reply(
            system=system,
            messages=[{"role": "user" if m.author_role == "suspect" else "assistant", "content": m.raw_text} for m in history],
            state=previous_state,
            intent=intent,
            indicators=[i.normalized for i in stored],
            salt=f"{conversation.id}:{turn_index}",
        )
        reply_text = enforce_reply_limits(raw_reply, self.settings.reply_max_words, self.settings.reply_max_sentences)
        delay = reply_delay(previous_state, f"{conversation.id}:{turn_index}")

        outbound = Message(
            case_id=case.id,
            conversation_id=conversation.id,
            direction="outbound",
            author_role="ai",
            raw_text=reply_text,
            state_at=previous_state,
            turn_index=turn_index,
            delay_seconds=delay,
            created_at=now,
        )
        db.add(outbound)
        db.flush()

        db.add(
            AiSummary(
                case_id=case.id,
                conversation_id=conversation.id,
                message_id=inbound.id,
                summary=_one_line(text),
                model_name=getattr(self.model, "name", "mock"),
            )
        )

        turns_in_state = (conversation.turns_in_state or 0) + 1
        if turns_in_state >= TURNS_PER_STATE.get(previous_state, 1):
            conversation.state = advance_state(previous_state)
            conversation.turns_in_state = 0
        else:
            conversation.turns_in_state = turns_in_state
        conversation.updated_at = now

        self._audit(
            db,
            case.id,
            "conversation_agent",
            "ai_reply",
            {
                "conversation_id": conversation.id,
                "state": previous_state,
                "next_state": conversation.state,
                "intent": intent,
                "delay_seconds": delay,
            },
        )
        db.commit()

        return TurnResult(
            conversation_id=conversation.id,
            state=previous_state,
            previous_state=previous_state,
            next_state=conversation.state,
            intent=intent,
            inbound_id=inbound.id,
            reply_id=outbound.id,
            reply=reply_text,
            delay_seconds=delay,
            indicators=[self._indicator_dict(i) for i in stored],
        )

    # ---------------- helpers ----------------

    def _store_indicators(self, db: Session, case: Case, conversation: Conversation, message: Message, text: str) -> list[Indicator]:
        stored: list[Indicator] = []
        for hit in extract(text):
            status, source, checked = "not_checked", "", None
            if hit.kind == KIND_URL:
                result = check_url(hit.normalized, self.settings)
                status, source, checked = result.status, result.source, utcnow()
            indicator = Indicator(
                case_id=case.id,
                conversation_id=conversation.id,
                message_id=message.id,
                kind=hit.kind,
                value=hit.value,
                normalized=hit.normalized,
                tag=hit.tag,
                source_quote=hit.source_quote,
                blocklist_status=status,
                blocklist_source=source,
                checked_at=checked,
            )
            db.add(indicator)
            stored.append(indicator)
        if stored:
            db.flush()
        return stored

    def _window(self, db: Session, conversation_id: str) -> list[Message]:
        rows = db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.seq.desc())
            .limit(self.settings.context_window)
        ).all()
        return list(reversed(rows))

    @staticmethod
    def _indicator_dict(indicator: Indicator) -> dict:
        return {
            "id": indicator.id,
            "kind": indicator.kind,
            "value": indicator.value,
            "normalized": indicator.normalized,
            "tag": indicator.tag,
            "message_id": indicator.message_id,
            "blocklist_status": indicator.blocklist_status,
        }

    def _audit(self, db: Session, case_id: str, actor: str, action: str, detail: dict) -> None:
        db.add(AuditEvent(case_id=case_id, actor=actor, action=action, detail=detail))
