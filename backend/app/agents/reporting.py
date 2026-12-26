"""Profiling and Reporting Agent.

Builds a case file in PDF (paper look), CSV (indicator list) and XLSX (all tables).
Raw messages and AI summaries are exported as separate sections and separate sheets.
Each export gets two hashes: a content hash printed inside the document, and a file
hash stored with the record so the officer can prove the file did not change.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..enums import LINK_LABELS, STATE_LABELS, TAG_LABELS
from ..models import (
    Account,
    AiSummary,
    AuditEvent,
    Case,
    Conversation,
    ExportRecord,
    Indicator,
    IndicatorLink,
    Message,
    Scope,
)
from ..timeutil import to_utc_str, utc_stamp, utcnow
from .render import ExportError, write_csv, write_pdf, write_xlsx

__all__ = ["ExportError", "build_payload", "content_hash", "export_case", "verify_export"]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_payload(db: Session, case_id: str) -> dict:
    case = db.get(Case, case_id)
    if case is None:
        raise ExportError("Case not found.")
    scope = db.scalar(select(Scope).where(Scope.case_id == case_id))
    accounts = db.scalars(select(Account).where(Account.case_id == case_id)).all()
    conversations = db.scalars(select(Conversation).where(Conversation.case_id == case_id)).all()
    messages = db.scalars(select(Message).where(Message.case_id == case_id).order_by(Message.seq)).all()
    summaries = db.scalars(select(AiSummary).where(AiSummary.case_id == case_id)).all()
    indicators = db.scalars(select(Indicator).where(Indicator.case_id == case_id).order_by(Indicator.created_at)).all()
    links = db.scalars(select(IndicatorLink).where(IndicatorLink.case_id == case_id)).all()
    audit = db.scalars(select(AuditEvent).where(AuditEvent.case_id == case_id).order_by(AuditEvent.created_at)).all()

    return {
        "generated_at": to_utc_str(utcnow()),
        "notice": "Synthetic demo data. No real victim, suspect or account data.",
        "case": {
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
        },
        "scope": None
        if scope is None
        else {
            "objective": scope.objective,
            "permitted_topics": scope.permitted_topics,
            "prohibited": scope.prohibited,
            "max_turns": scope.max_turns,
            "approved": scope.approved,
            "approved_by": scope.approved_by,
            "approved_at": to_utc_str(scope.approved_at),
        },
        "accounts": [
            {
                "platform": account.platform,
                "handle": account.handle,
                "display_name": account.display_name,
                "role": account.role,
                "outbound_allowed": account.outbound_allowed,
                "connector_status": account.connector_status,
            }
            for account in accounts
        ],
        "conversations": [
            {
                "id": conversation.id,
                "platform": conversation.platform,
                "remote_handle": conversation.remote_handle,
                "state": conversation.state,
                "state_label": STATE_LABELS.get(conversation.state, conversation.state),
                "status": conversation.status,
                "turn_count": conversation.turn_count,
                "needs_human": conversation.needs_human,
                "flag_reason": conversation.flag_reason,
                "created_at": to_utc_str(conversation.created_at),
            }
            for conversation in conversations
        ],
        "raw_messages": [
            {
                "conversation_id": message.conversation_id,
                "direction": message.direction,
                "author_role": message.author_role,
                "raw_text": message.raw_text,
                "state_at": message.state_at,
                "delay_seconds": message.delay_seconds,
                "created_at": to_utc_str(message.created_at),
            }
            for message in messages
        ],
        "ai_summaries": [
            {
                "message_id": summary.message_id,
                "summary": summary.summary,
                "model_name": summary.model_name,
                "created_at": to_utc_str(summary.created_at),
            }
            for summary in summaries
        ],
        "indicators": [
            {
                "kind": indicator.kind,
                "value": indicator.value,
                "normalized": indicator.normalized,
                "tag": indicator.tag,
                "tag_label": TAG_LABELS.get(indicator.tag, indicator.tag),
                "message_id": indicator.message_id or "",
                "source_quote": indicator.source_quote,
                "blocklist_status": indicator.blocklist_status,
                "blocklist_source": indicator.blocklist_source,
                "created_at": to_utc_str(indicator.created_at),
            }
            for indicator in indicators
        ],
        "links": [
            {
                "kind": link.kind,
                "kind_label": LINK_LABELS.get(link.kind, link.kind),
                "left": link.left_ref,
                "right": link.right_ref,
                "indicator_key": link.indicator_key,
                "reason": link.reason,
                "strength": link.strength,
                "identity_claimed": link.identity_claimed,
                "created_at": to_utc_str(link.created_at),
            }
            for link in links
        ],
        "audit": [
            {
                "actor": event.actor,
                "action": event.action,
                "detail": event.detail,
                "created_at": to_utc_str(event.created_at),
            }
            for event in audit
        ],
    }


def content_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return _sha256_bytes(canonical.encode("utf-8"))


def export_case(db: Session, settings: Settings, case_id: str, fmt: str) -> ExportRecord:
    fmt = fmt.lower()
    if fmt not in {"pdf", "csv", "xlsx"}:
        raise ExportError(f"Unknown export format {fmt!r}. Use pdf, csv or xlsx.")

    settings.ensure_dirs()
    payload = build_payload(db, case_id)
    sha = content_hash(payload)
    stamp = utc_stamp()
    filename = f"{payload['case']['reference']}-{stamp}.{fmt}"
    path = settings.exports_dir / filename

    if fmt == "csv":
        write_csv(payload, path)
    elif fmt == "xlsx":
        write_xlsx(payload, sha, path)
    else:
        write_pdf(payload, sha, path)

    record = ExportRecord(
        case_id=case_id,
        fmt=fmt,
        filename=filename,
        content_sha256=sha,
        file_sha256=_sha256_file(path),
        byte_size=path.stat().st_size,
        generated_at=utcnow(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def verify_export(db: Session, settings: Settings, export_id: str) -> dict:
    record = db.get(ExportRecord, export_id)
    if record is None:
        raise ExportError("Export not found.")
    path = settings.exports_dir / record.filename
    if not path.exists():
        return {"ok": False, "reason": "File is missing from disk.", "expected": record.file_sha256, "actual": ""}
    actual = _sha256_file(path)
    return {
        "ok": actual == record.file_sha256,
        "filename": record.filename,
        "expected": record.file_sha256,
        "actual": actual,
        "content_sha256": record.content_sha256,
    }
