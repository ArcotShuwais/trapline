"""Meta webhook connector for WhatsApp Cloud API and Messenger test mode.

Meta calls one URL. The GET request proves we own the URL (verify token), the POST
request carries messages. Both are handled without a crash on a bad payload, and
both say plainly when a token is missing or wrong.
"""

from __future__ import annotations

import json
from typing import Any, Callable

import httpx

from ..config import Settings
from .base import (
    STATE_MISSING_TOKEN,
    STATE_READY,
    ConnectorError,
    ConnectorStatus,
    InboundEvent,
    IngestOutcome,
    redact,
)

WHATSAPP_URL = "https://graph.facebook.com/v21.0/{phone_number_id}/messages"
MESSENGER_URL = "https://graph.facebook.com/v21.0/me/messages"
GRAPH_TIMEOUT = 20.0

# Test hook: a fake transport replaces the real network. Never set in production.
_transport: httpx.BaseTransport | None = None


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Point the connector at a fake Graph API. Used by the tests only."""
    global _transport
    _transport = transport


def _client() -> httpx.Client:
    if _transport is not None:
        return httpx.Client(transport=_transport, timeout=GRAPH_TIMEOUT)
    return httpx.Client(timeout=GRAPH_TIMEOUT)


def verify_challenge(mode: str, token: str, challenge: str, settings: Settings) -> str:
    """Answer Meta's GET check. Returns the challenge string when the token matches."""
    if not settings.meta_verify_token:
        raise ConnectorError(
            503,
            "META_VERIFY_TOKEN is not set. Save it in the project secrets, then add the same "
            "value in the Meta app webhook settings.",
        )
    if mode != "subscribe":
        raise ConnectorError(400, "The webhook check needs hub.mode=subscribe.")
    if token != settings.meta_verify_token:
        raise ConnectorError(403, "The verify token does not match META_VERIFY_TOKEN.")
    return challenge


def _text_of(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("text", "body", "title"):
            found = value.get(key)
            if isinstance(found, str):
                return found.strip()
    if isinstance(value, str):
        return value.strip()
    return ""


def parse_webhook(payload: Any) -> list[InboundEvent]:
    """Read WhatsApp Cloud API and Messenger payloads.

    A payload that is not one of the two shapes raises a 400 with a plain message.
    A payload with no text message returns an empty list: Meta sends status events
    too, and those are not errors.
    """
    if not isinstance(payload, dict):
        raise ConnectorError(400, "The webhook body must be a JSON object.")
    kind = payload.get("object")
    entries = payload.get("entry")
    if not isinstance(entries, list):
        raise ConnectorError(400, "The webhook body has no entry list. This is not a Meta message.")

    events: list[InboundEvent] = []

    if kind == "whatsapp_business_account":
        for entry in entries:
            changes = entry.get("changes") if isinstance(entry, dict) else None
            if not isinstance(changes, list):
                continue
            for change in changes:
                value = change.get("value") if isinstance(change, dict) else None
                if not isinstance(value, dict):
                    continue
                messages = value.get("messages")
                if not isinstance(messages, list):
                    continue
                for message in messages:
                    if not isinstance(message, dict):
                        continue
                    sender = message.get("from")
                    text = _text_of(message.get("text")) or _text_of(message.get("button"))
                    if not text or not isinstance(sender, str):
                        continue
                    events.append(
                        InboundEvent(
                            platform="whatsapp",
                            sender_id=sender,
                            text=text,
                            external_id=str(message.get("id") or ""),
                        )
                    )
        return events

    if kind == "page":
        for entry in entries:
            items = entry.get("messaging") if isinstance(entry, dict) else None
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                message = item.get("message")
                if not isinstance(message, dict):
                    continue
                sender = item.get("sender")
                sender_id = sender.get("id") if isinstance(sender, dict) else None
                text = _text_of(message.get("text"))
                if not text or not isinstance(sender_id, str):
                    continue
                events.append(
                    InboundEvent(
                        platform="messenger",
                        sender_id=sender_id,
                        text=text,
                        external_id=str(message.get("mid") or ""),
                    )
                )
        return events

    raise ConnectorError(
        400,
        "The webhook body is not a WhatsApp or Messenger message. TrapLine ignored it.",
    )


def _post(url: str, payload: dict, token: str) -> None:
    try:
        with _client() as client:
            response = client.post(url, json=payload, headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as exc:
        raise ConnectorError(503, "Meta cannot be reached from this machine.") from exc
    if response.status_code >= 400:
        try:
            body = response.json()
            detail = body.get("error", {}).get("message") or ""
        except (json.JSONDecodeError, ValueError):
            detail = ""
        raise ConnectorError(
            502,
            redact(f"Meta rejected the message: {detail or 'check the token and the account id.'}", token),
        )


def send_whatsapp(settings: Settings, to: str, text: str) -> None:
    if not settings.whatsapp_token:
        raise ConnectorError(503, "WHATSAPP_TOKEN is not set, so no reply can be sent.")
    if not settings.whatsapp_phone_number_id:
        raise ConnectorError(503, "WHATSAPP_PHONE_NUMBER_ID is not set, so no reply can be sent.")
    _post(
        WHATSAPP_URL.format(phone_number_id=settings.whatsapp_phone_number_id),
        {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": text[:4000]},
        },
        settings.whatsapp_token,
    )


def send_messenger(settings: Settings, recipient_id: str, text: str) -> None:
    if not settings.messenger_page_token:
        raise ConnectorError(503, "MESSENGER_PAGE_TOKEN is not set, so no reply can be sent.")
    _post(
        MESSENGER_URL,
        {"recipient": {"id": recipient_id}, "message": {"text": text[:2000]}},
        settings.messenger_page_token,
    )


def sender_for(settings: Settings, platform: str) -> Callable[[str, Any], None]:
    def send(text: str, conversation: Any) -> None:
        target = conversation.remote_handle or ""
        if platform == "whatsapp":
            # The Cloud API wants the number as digits only, with no plus sign.
            send_whatsapp(settings, "".join(ch for ch in target if ch.isdigit()), text)
        elif platform == "messenger":
            send_messenger(settings, target, text)
        else:
            raise ConnectorError(400, f"{platform} has no sender.")

    return send


def meta_status(settings: Settings) -> list[ConnectorStatus]:
    """WhatsApp and Messenger status in plain words."""
    ready_detail = (
        "The webhook is ready. Add this address in the Meta app: {base}/api/connectors/meta/webhook, "
        "with META_VERIFY_TOKEN as the verify token. Until the platform sends a message, nothing is connected."
    )
    whatsapp_missing = []
    if not settings.whatsapp_token:
        whatsapp_missing.append("WHATSAPP_TOKEN")
    if not settings.whatsapp_phone_number_id:
        whatsapp_missing.append("WHATSAPP_PHONE_NUMBER_ID")
    if not settings.meta_verify_token:
        whatsapp_missing.append("META_VERIFY_TOKEN")

    if whatsapp_missing:
        whatsapp = ConnectorStatus(
            slug="whatsapp",
            label="WhatsApp Cloud API",
            state=STATE_MISSING_TOKEN,
            headline="Not connected",
            detail=(
                "Meta needs three settings before WhatsApp messages can arrive: "
                + ", ".join(whatsapp_missing)
                + ". Save them in the project secrets, then restart. The callback URL is "
                "/api/connectors/meta/webhook."
            ),
            needs=tuple(whatsapp_missing),
        )
    else:
        whatsapp = ConnectorStatus(
            slug="whatsapp",
            label="WhatsApp Cloud API",
            state=STATE_READY,
            headline="Ready for the Meta webhook",
            detail=ready_detail.format(base="https://<your-public-tunnel>"),
            can_receive=True,
            can_send=True,
        )

    messenger_missing = []
    if not settings.messenger_page_token:
        messenger_missing.append("MESSENGER_PAGE_TOKEN")
    if not settings.meta_verify_token:
        messenger_missing.append("META_VERIFY_TOKEN")
    if messenger_missing:
        messenger = ConnectorStatus(
            slug="messenger",
            label="Messenger (test mode)",
            state=STATE_MISSING_TOKEN,
            headline="Not connected",
            detail=(
                "Meta needs "
                + ", ".join(messenger_missing)
                + " before Messenger test messages can arrive. Get the page token from the Meta app, "
                "save it in the project secrets, then restart."
            ),
            needs=tuple(messenger_missing),
        )
    else:
        messenger = ConnectorStatus(
            slug="messenger",
            label="Messenger (test mode)",
            state=STATE_READY,
            headline="Ready for the Meta webhook",
            detail=ready_detail.format(base="https://<your-public-tunnel>"),
            can_receive=True,
            can_send=True,
        )

    return [whatsapp, messenger]


def outcomes_for(events: list[InboundEvent], settings: Settings) -> list[IngestOutcome]:
    """Handle every parsed event against the case database."""
    from ..db import session
    from .ingest import handle_platform_message

    results: list[IngestOutcome] = []
    for event in events:
        db = session()
        try:
            results.append(
                handle_platform_message(
                    db,
                    settings,
                    platform=event.platform,
                    sender_id=event.sender_id,
                    text=event.text,
                    external_id=event.external_id,
                    sender=sender_for(settings, event.platform),
                )
            )
        finally:
            db.close()
    return results
