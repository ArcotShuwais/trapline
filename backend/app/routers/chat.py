"""Live conversation turns and the officer controls."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..agents.conversation import (
    ConversationAgent,
    ConversationStopped,
    OutboundNotPermitted,
    ScopeNotApproved,
)
from ..db import get_db
from ..deps import get_agent
from ..enums import STATUS_ACTIVE, STATUS_PAUSED, STATUS_STOPPED, STATUS_TAKEN_OVER
from ..models import Conversation
from ..schemas import InboundMessage, OfficerMessage, StatusChange, conversation_dict, message_dict

router = APIRouter(prefix="/api/conversations", tags=["chat"])


def _get(db: Session, conversation_id: str) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(404, "Conversation not found.")
    return conversation


@router.post("/{conversation_id}/inbound")
def inbound(
    conversation_id: str,
    body: InboundMessage,
    db: Session = Depends(get_db),
    agent: ConversationAgent = Depends(get_agent),
) -> dict:
    conversation = _get(db, conversation_id)
    try:
        result = agent.handle_inbound(db, conversation, body.text, body.external_id)
    except ScopeNotApproved as exc:
        raise HTTPException(409, str(exc)) from exc
    except OutboundNotPermitted as exc:
        raise HTTPException(409, str(exc)) from exc
    except ConversationStopped as exc:
        raise HTTPException(409, str(exc)) from exc
    payload = result.to_dict()
    payload["conversation"] = conversation_dict(conversation)
    return payload


@router.post("/{conversation_id}/officer-message")
def officer_message(
    conversation_id: str,
    body: OfficerMessage,
    db: Session = Depends(get_db),
    agent: ConversationAgent = Depends(get_agent),
) -> dict:
    conversation = _get(db, conversation_id)
    try:
        message = agent.officer_message(db, conversation, body.text)
    except ConversationStopped as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"message": message_dict(message), "conversation": conversation_dict(conversation)}


def _control(conversation_id: str, status: str, reason: str, db: Session, agent: ConversationAgent) -> dict:
    conversation = _get(db, conversation_id)
    try:
        agent.set_status(db, conversation, status, reason)
    except ConversationStopped as exc:
        raise HTTPException(409, str(exc)) from exc
    return conversation_dict(conversation)


@router.post("/{conversation_id}/pause")
def pause(conversation_id: str, body: StatusChange | None = None, db: Session = Depends(get_db), agent: ConversationAgent = Depends(get_agent)) -> dict:
    reason = body.reason if body else "Paused by the officer."
    return _control(conversation_id, STATUS_PAUSED, reason or "Paused by the officer.", db, agent)


@router.post("/{conversation_id}/resume")
def resume(conversation_id: str, db: Session = Depends(get_db), agent: ConversationAgent = Depends(get_agent)) -> dict:
    return _control(conversation_id, STATUS_ACTIVE, "", db, agent)


@router.post("/{conversation_id}/takeover")
def takeover(conversation_id: str, db: Session = Depends(get_db), agent: ConversationAgent = Depends(get_agent)) -> dict:
    return _control(conversation_id, STATUS_TAKEN_OVER, "Officer took manual control.", db, agent)


@router.post("/{conversation_id}/release")
def release(conversation_id: str, db: Session = Depends(get_db), agent: ConversationAgent = Depends(get_agent)) -> dict:
    return _control(conversation_id, STATUS_ACTIVE, "", db, agent)


@router.post("/{conversation_id}/stop")
def stop(conversation_id: str, body: StatusChange | None = None, db: Session = Depends(get_db), agent: ConversationAgent = Depends(get_agent)) -> dict:
    reason = body.reason if body else "Stopped by the officer."
    return _control(conversation_id, STATUS_STOPPED, reason or "Stopped by the officer.", db, agent)
