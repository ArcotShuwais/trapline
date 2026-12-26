"""Request bodies and JSON shapes for the API."""

from __future__ import annotations

from pydantic import BaseModel, Field

from .enums import STATE_LABELS, TAG_LABELS
from .models import Account, Case, Conversation, ExportRecord, Indicator, IndicatorLink, Message, Scope
from .timeutil import to_utc_str


class CaseCreate(BaseModel):
    reference: str | None = None
    category: str = "other"
    subject_profile: str = ""
    phone: str = ""
    username: str = ""
    url: str = ""
    background: str = ""
    prior_references: str = ""
    is_synthetic: bool = True


class ScopeUpsert(BaseModel):
    objective: str
    permitted_topics: str = ""
    prohibited: str = (
        "No threats. No promises of money. No real payments. No contact outside the approved accounts."
    )
    max_turns: int = Field(default=40, ge=1, le=500)
    approved: bool = False
    approved_by: str = ""
    notes: str = ""


class AccountCreate(BaseModel):
    platform: str
    handle: str
    display_name: str = ""
    role: str = "suspect_account"
    outbound_allowed: bool = False
    connector_status: str = "not_connected"
    notes: str = ""


class ConversationCreate(BaseModel):
    account_id: str
    remote_handle: str = ""


class InboundMessage(BaseModel):
    text: str = Field(min_length=1)
    external_id: str = ""


class OfficerMessage(BaseModel):
    text: str = Field(min_length=1)


class StatusChange(BaseModel):
    reason: str = ""


# ------------------------------------------------------------------ serializers


def case_dict(case: Case) -> dict:
    return {
        "id": case.id,
        "reference": case.reference,
        "category": case.category,
        "subject_profile": case.subject_profile,
        "phone": case.phone,
        "username": case.username,
        "url": case.url,
        "background": case.background,
        "prior_references": case.prior_references,
        "status": case.status,
        "is_synthetic": case.is_synthetic,
        "created_at": to_utc_str(case.created_at),
    }


def scope_dict(scope: Scope | None) -> dict | None:
    if scope is None:
        return None
    return {
        "objective": scope.objective,
        "permitted_topics": scope.permitted_topics,
        "prohibited": scope.prohibited,
        "max_turns": scope.max_turns,
        "approved": scope.approved,
        "approved_by": scope.approved_by,
        "approved_at": to_utc_str(scope.approved_at),
        "notes": scope.notes,
    }


def account_dict(account: Account) -> dict:
    return {
        "id": account.id,
        "platform": account.platform,
        "handle": account.handle,
        "display_name": account.display_name,
        "role": account.role,
        "outbound_allowed": account.outbound_allowed,
        "connector_status": account.connector_status,
        "notes": account.notes,
        "created_at": to_utc_str(account.created_at),
    }


def conversation_dict(conversation: Conversation) -> dict:
    return {
        "id": conversation.id,
        "case_id": conversation.case_id,
        "account_id": conversation.account_id,
        "platform": conversation.platform,
        "remote_handle": conversation.remote_handle,
        "state": conversation.state,
        "state_label": STATE_LABELS.get(conversation.state, conversation.state),
        "status": conversation.status,
        "turn_count": conversation.turn_count,
        "needs_human": conversation.needs_human,
        "flag_reason": conversation.flag_reason,
        "created_at": to_utc_str(conversation.created_at),
        "updated_at": to_utc_str(conversation.updated_at),
    }


def message_dict(message: Message) -> dict:
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "direction": message.direction,
        "author_role": message.author_role,
        "raw_text": message.raw_text,
        "state_at": message.state_at,
        "turn_index": message.turn_index,
        "delay_seconds": message.delay_seconds,
        "created_at": to_utc_str(message.created_at),
    }


def indicator_dict(indicator: Indicator) -> dict:
    return {
        "id": indicator.id,
        "kind": indicator.kind,
        "value": indicator.value,
        "normalized": indicator.normalized,
        "tag": indicator.tag,
        "tag_label": TAG_LABELS.get(indicator.tag, indicator.tag),
        "message_id": indicator.message_id,
        "conversation_id": indicator.conversation_id,
        "source_quote": indicator.source_quote,
        "blocklist_status": indicator.blocklist_status,
        "blocklist_source": indicator.blocklist_source,
        "created_at": to_utc_str(indicator.created_at),
    }


def link_dict(link: IndicatorLink) -> dict:
    return {
        "id": link.id,
        "kind": link.kind,
        "left": link.left_ref,
        "right": link.right_ref,
        "indicator_key": link.indicator_key,
        "reason": link.reason,
        "strength": link.strength,
        "identity_claimed": link.identity_claimed,
        "created_at": to_utc_str(link.created_at),
    }


def export_dict(record: ExportRecord) -> dict:
    return {
        "id": record.id,
        "case_id": record.case_id,
        "fmt": record.fmt,
        "filename": record.filename,
        "content_sha256": record.content_sha256,
        "file_sha256": record.file_sha256,
        "byte_size": record.byte_size,
        "generated_at": to_utc_str(record.generated_at),
    }
