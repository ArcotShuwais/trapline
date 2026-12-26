"""Connector API: status list, Telegram check, Meta webhook (GET and POST).

No token value is ever returned here. Only the name of a missing setting is shown.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse

from ..config import Settings, load_settings
from ..connectors.base import STATE_CONNECTED, ConnectorError
from ..connectors.meta import outcomes_for, parse_webhook, verify_challenge
from ..connectors.status import all_statuses
from ..connectors.telegram import RUNTIME as TELEGRAM

router = APIRouter(prefix="/api/connectors", tags=["connectors"])


@router.get("")
def list_connectors(settings: Settings = Depends(load_settings)) -> dict:
    return {
        "connectors": [status.to_dict() for status in all_statuses(settings)],
        "telegram_polling": bool(settings.telegram_bot_token) and settings.telegram_poll,
        "notice": (
            "Saved tokens are never shown here. Only the name of a missing setting is listed. "
            "With no tokens TrapLine runs exactly as before."
        ),
    }


@router.post("/telegram/check")
def telegram_check(settings: Settings = Depends(load_settings)) -> dict:
    status = TELEGRAM.check(settings)
    if status.state == STATE_CONNECTED and settings.telegram_poll:
        TELEGRAM.start(settings)
    return status.to_dict()


@router.get("/meta/webhook", response_class=PlainTextResponse)
def meta_webhook_check(request: Request, settings: Settings = Depends(load_settings)) -> PlainTextResponse:
    params = request.query_params
    try:
        challenge = verify_challenge(
            params.get("hub.mode", ""),
            params.get("hub.verify_token", ""),
            params.get("hub.challenge", ""),
            settings,
        )
    except ConnectorError as exc:
        raise HTTPException(exc.status_code, detail=exc.message) from exc
    return PlainTextResponse(challenge)


@router.post("/meta/webhook")
async def meta_webhook(request: Request, settings: Settings = Depends(load_settings)) -> dict:
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(400, "The webhook body is not valid JSON. TrapLine ignored it.") from exc

    try:
        events = parse_webhook(payload)
    except ConnectorError as exc:
        raise HTTPException(exc.status_code, detail=exc.message) from exc

    if not events:
        return {
            "received": 0,
            "results": [],
            "notice": "This webhook call had no text message. Delivery and read receipts are ignored.",
        }

    outcomes = outcomes_for(events, settings)
    return {
        "received": len(events),
        "results": [outcome.to_dict() for outcome in outcomes],
        "notice": "Synthetic test data only. Replies go back through the same Meta webhook.",
    }
