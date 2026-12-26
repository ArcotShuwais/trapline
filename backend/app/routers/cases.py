"""Cases, scope approval, accounts and conversations."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Account, Case, Conversation, Message, Scope
from ..schemas import (
    AccountCreate,
    CaseCreate,
    ConversationCreate,
    ScopeUpsert,
    account_dict,
    case_dict,
    conversation_dict,
    message_dict,
    scope_dict,
)
from ..timeutil import to_utc_str, utcnow

router = APIRouter(prefix="/api", tags=["cases"])


def _activity(db: Session, case_id: str) -> dict:
    """Last activity and conversation count, for the case list."""
    row = db.execute(
        select(func.max(Conversation.updated_at), func.count(Conversation.id)).where(
            Conversation.case_id == case_id
        )
    ).one()
    return {"last_activity_at": to_utc_str(row[0]), "conversation_count": int(row[1] or 0)}


def _next_reference(db: Session) -> str:
    year = utcnow().year
    while True:
        count = db.scalar(select(func.count()).select_from(Case)) or 0
        reference = f"TN-CYB-{year}-{count + 1:04d}"
        exists = db.scalar(select(Case).where(Case.reference == reference))
        if not exists:
            return reference


@router.post("/cases", status_code=201)
def create_case(body: CaseCreate, db: Session = Depends(get_db)) -> dict:
    reference = (body.reference or "").strip() or _next_reference(db)
    if db.scalar(select(Case).where(Case.reference == reference)):
        raise HTTPException(409, f"Case reference {reference} already exists.")
    case = Case(
        reference=reference,
        category=body.category,
        subject_profile=body.subject_profile,
        phone=body.phone,
        username=body.username,
        url=body.url,
        background=body.background,
        prior_references=body.prior_references,
        is_synthetic=body.is_synthetic,
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return case_dict(case)


@router.get("/cases")
def list_cases(db: Session = Depends(get_db)) -> list[dict]:
    cases = db.scalars(select(Case).order_by(Case.created_at.desc())).all()
    payloads = []
    for case in cases:
        payload = case_dict(case)
        payload.update(_activity(db, case.id))
        payloads.append(payload)
    return payloads


@router.get("/cases/{case_id}")
def get_case(case_id: str, db: Session = Depends(get_db)) -> dict:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(404, "Case not found.")
    scope = db.scalar(select(Scope).where(Scope.case_id == case_id))
    payload = case_dict(case)
    payload.update(_activity(db, case_id))
    payload["scope"] = scope_dict(scope)
    return payload


@router.put("/cases/{case_id}/scope")
def upsert_scope(case_id: str, body: ScopeUpsert, db: Session = Depends(get_db)) -> dict:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(404, "Case not found.")
    scope = db.scalar(select(Scope).where(Scope.case_id == case_id))
    if scope is None:
        scope = Scope(case_id=case_id)
        db.add(scope)
    scope.objective = body.objective
    scope.permitted_topics = body.permitted_topics
    scope.prohibited = body.prohibited
    scope.max_turns = body.max_turns
    scope.approved = body.approved
    scope.approved_by = body.approved_by
    scope.notes = body.notes
    scope.approved_at = utcnow() if body.approved else None
    case.status = "scope_approved" if body.approved else "draft"
    db.commit()
    db.refresh(scope)
    return scope_dict(scope) or {}


@router.get("/cases/{case_id}/scope")
def get_scope(case_id: str, db: Session = Depends(get_db)) -> dict | None:
    return scope_dict(db.scalar(select(Scope).where(Scope.case_id == case_id)))


@router.post("/cases/{case_id}/accounts", status_code=201)
def add_account(case_id: str, body: AccountCreate, db: Session = Depends(get_db)) -> dict:
    if db.get(Case, case_id) is None:
        raise HTTPException(404, "Case not found.")
    account = Account(case_id=case_id, **body.model_dump())
    db.add(account)
    db.commit()
    db.refresh(account)
    return account_dict(account)


@router.get("/cases/{case_id}/accounts")
def list_accounts(case_id: str, db: Session = Depends(get_db)) -> list[dict]:
    accounts = db.scalars(select(Account).where(Account.case_id == case_id)).all()
    return [account_dict(account) for account in accounts]


@router.post("/cases/{case_id}/conversations", status_code=201)
def start_conversation(case_id: str, body: ConversationCreate, db: Session = Depends(get_db)) -> dict:
    account = db.get(Account, body.account_id)
    if account is None or account.case_id != case_id:
        raise HTTPException(404, "Account not found in this case.")
    conversation = Conversation(
        case_id=case_id,
        account_id=account.id,
        platform=account.platform,
        remote_handle=body.remote_handle or account.handle,
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation_dict(conversation)


@router.get("/cases/{case_id}/conversations")
def list_conversations(case_id: str, db: Session = Depends(get_db)) -> list[dict]:
    conversations = db.scalars(
        select(Conversation).where(Conversation.case_id == case_id).order_by(Conversation.created_at)
    ).all()
    return [conversation_dict(conversation) for conversation in conversations]


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, db: Session = Depends(get_db)) -> dict:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(404, "Conversation not found.")
    messages = db.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.seq)
    ).all()
    payload = conversation_dict(conversation)
    payload["messages"] = [message_dict(message) for message in messages]
    return payload
