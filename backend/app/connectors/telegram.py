"""Telegram bot connector. Bot API, long polling, no public URL needed.

The token is read from the environment at boot. It is never logged, never returned
by the API and never written to the database. When the token is missing the app
still starts and the connector list says exactly what is missing.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any, Callable

import httpx

from ..config import Settings
from ..enums import STATUS_ACTIVE
from .base import (
    STATE_CONNECTED,
    STATE_IDLE,
    STATE_INVALID_TOKEN,
    STATE_MISSING_TOKEN,
    STATE_UNREACHABLE,
    ConnectorStatus,
    IngestOutcome,
    IngestOutcome as _Outcome,  # keep the public name stable
    TelegramAuthError,
    TelegramUnavailable,
    redact,
)

API_BASE = "https://api.telegram.org"
DEFAULT_TIMEOUT = 35.0
POLL_LIMIT = 20

log = logging.getLogger("trapline.telegram")

# Test hook: a fake transport replaces the real network. Never set in production.
_transport: httpx.BaseTransport | None = None


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Point the connector at a fake API. Used by the tests only."""
    global _transport
    _transport = transport


def _client(timeout: float = DEFAULT_TIMEOUT) -> httpx.Client:
    if _transport is not None:
        return httpx.Client(transport=_transport, timeout=timeout)
    return httpx.Client(timeout=timeout)


class TelegramAPI:
    """Thin wrapper on the Bot API. Every failure becomes a plain error."""

    def __init__(self, token: str, timeout: float = DEFAULT_TIMEOUT) -> None:
        self._token = token
        self.timeout = timeout

    @property
    def has_token(self) -> bool:
        return bool(self._token)

    def _call(self, method: str, payload: dict | None = None, timeout: float | None = None) -> Any:
        url = f"{API_BASE}/bot{self._token}/{method}"
        try:
            with _client(timeout or self.timeout) as client:
                response = client.post(url, json=payload or {})
        except httpx.HTTPError as exc:
            raise TelegramUnavailable(
                "Telegram cannot be reached from this machine. Check the internet connection."
            ) from exc
        if response.status_code in {401, 404}:
            raise TelegramAuthError()
        try:
            body = response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise TelegramUnavailable("Telegram sent an answer that could not be read.") from exc
        if not body.get("ok"):
            code = body.get("error_code") or response.status_code
            if code in {401, 404}:
                raise TelegramAuthError()
            description = redact(str(body.get("description") or "unknown error"), self._token)
            raise TelegramUnavailable(f"Telegram reported an error: {description}")
        return body.get("result")

    def get_me(self) -> dict:
        result = self._call("getMe", {}, timeout=15.0)
        return result if isinstance(result, dict) else {}

    def get_updates(self, offset: int | None = None, timeout: int = 25) -> list[dict]:
        payload: dict = {"timeout": timeout, "allowed_updates": ["message", "edited_message"]}
        if offset is not None:
            payload["offset"] = offset
        result = self._call("getUpdates", payload, timeout=timeout + 10)
        return result if isinstance(result, list) else []

    def send_message(self, chat_id: str | int, text: str) -> dict:
        result = self._call("sendMessage", {"chat_id": chat_id, "text": text[:4000]})
        return result if isinstance(result, dict) else {}

    def __repr__(self) -> str:  # keep the token out of any traceback or log line
        return f"<TelegramAPI token={'set' if self._token else 'missing'}>"


class TelegramRuntime:
    """Live state of the Telegram connector and the long-polling loop."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._status: ConnectorStatus | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._bot_name = ""
        self._last_error = ""

    # ---------------- status ----------------

    def _off_status(self, settings: Settings) -> ConnectorStatus:
        return ConnectorStatus(
            slug="telegram",
            label="Telegram",
            state=STATE_MISSING_TOKEN,
            headline="Not connected",
            detail=(
                "No Telegram bot token was found. Save TELEGRAM_BOT_TOKEN in the project secrets, "
                "then restart with ./scripts/dev.sh. The rest of the demo works without it."
            ),
            needs=("TELEGRAM_BOT_TOKEN",),
        )

    def status(self, settings: Settings | None = None) -> ConnectorStatus:
        if settings is None:
            from ..config import load_settings

            settings = load_settings()
        if not settings.telegram_bot_token:
            return self._off_status(settings)
        with self._lock:
            if self._status is not None:
                return self._status
        return ConnectorStatus(
            slug="telegram",
            label="Telegram",
            state=STATE_IDLE,
            headline="Token saved, connector off",
            detail=(
                "The bot token is saved but the reader is not running. Press Check again, or restart "
                "with ./scripts/dev.sh."
            ),
            needs=(),
        )

    def _set(self, status: ConnectorStatus) -> ConnectorStatus:
        with self._lock:
            self._status = status
        return status

    def check(self, settings: Settings, api: TelegramAPI | None = None) -> ConnectorStatus:
        """Ask Telegram who the bot is. Sets the status from the answer."""
        if not settings.telegram_bot_token:
            return self._set(self._off_status(settings))
        api = api or TelegramAPI(settings.telegram_bot_token)
        try:
            me = api.get_me()
        except TelegramAuthError:
            return self._set(
                ConnectorStatus(
                    slug="telegram",
                    label="Telegram",
                    state=STATE_INVALID_TOKEN,
                    headline="Telegram rejected the token",
                    detail=(
                        "The saved bot token is wrong or was revoked. Open @BotFather in Telegram, "
                        "copy the token again, save it as TELEGRAM_BOT_TOKEN and restart."
                    ),
                    needs=("TELEGRAM_BOT_TOKEN",),
                )
            )
        except TelegramUnavailable as exc:
            return self._set(
                ConnectorStatus(
                    slug="telegram",
                    label="Telegram",
                    state=STATE_UNREACHABLE,
                    headline="Telegram is not reachable",
                    detail=(
                        f"{exc.message} The token is saved. Messages will arrive again when the "
                        "connection returns."
                    ),
                    needs=(),
                )
            )
        username = str(me.get("username") or "")
        self._bot_name = username
        return self._set(
            ConnectorStatus(
                slug="telegram",
                label="Telegram",
                state=STATE_CONNECTED,
                headline=f"Connected as @{username}" if username else "Connected",
                detail=(
                    "The bot reads new messages from chats that are linked to a case, turns them into "
                    "suspect messages, and sends the decoy reply back through the same bot."
                ),
                can_receive=True,
                can_send=True,
            )
        )

    # ---------------- polling ----------------

    def ingest_updates(self, settings: Settings, updates: list[dict], api: TelegramAPI | None = None) -> list[IngestOutcome]:
        """Turn Telegram updates into case messages. Safe on junk updates."""
        from ..db import session
        from .ingest import handle_platform_message

        api = api or TelegramAPI(settings.telegram_bot_token)
        outcomes: list[IngestOutcome] = []
        for update in updates:
            if not isinstance(update, dict):
                continue
            message = update.get("message") or update.get("edited_message") or {}
            if not isinstance(message, dict):
                continue
            text = (message.get("text") or "").strip()
            chat = message.get("chat") or {}
            chat_id = chat.get("id")
            if not text or chat_id is None:
                continue
            username = str(chat.get("username") or "").lower()
            external_id = str(message.get("message_id") or "")
            db = session()
            try:
                outcome = handle_platform_message(
                    db,
                    settings,
                    platform="telegram",
                    sender_id=str(chat_id),
                    alias=username,
                    text=text,
                    external_id=external_id,
                    sender=lambda payload, _conversation: api.send_message(chat_id, payload),
                )
            except Exception as exc:  # never let one bad message stop the loop
                log.warning("telegram message not handled: %s", redact(str(exc), settings.telegram_bot_token))
                outcome = _Outcome(
                    status="error",
                    platform="telegram",
                    sender=str(chat_id),
                    notice=f"The message was not handled: {type(exc).__name__}.",
                )
            finally:
                db.close()
            outcomes.append(outcome)
        return outcomes

    def start(self, settings: Settings) -> bool:
        """Start the long-polling thread when a token is present. Returns True if started."""
        if not settings.telegram_bot_token:
            return False
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return True
            self._stop.clear()
            thread = threading.Thread(target=self._run, args=(settings,), name="telegram-poller", daemon=True)
            self._thread = thread
        thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _run(self, settings: Settings) -> None:
        api = TelegramAPI(settings.telegram_bot_token)
        try:
            self.check(settings, api)
        except Exception as exc:  # pragma: no cover - defensive
            log.warning("telegram check failed: %s", type(exc).__name__)
        offset: int | None = None
        while not self._stop.is_set():
            try:
                updates = api.get_updates(offset=offset, timeout=25)
            except TelegramAuthError:
                self.check(settings, api)
                return
            except TelegramUnavailable as exc:
                self._last_error = exc.message
                self._set(
                    ConnectorStatus(
                        slug="telegram",
                        label="Telegram",
                        state=STATE_UNREACHABLE,
                        headline="Telegram is not reachable",
                        detail=f"{exc.message} TrapLine will try again in 30 seconds.",
                        needs=(),
                    )
                )
                self._stop.wait(30)
                continue
            except Exception as exc:  # pragma: no cover - defensive
                log.warning("telegram poll failed: %s", type(exc).__name__)
                self._stop.wait(15)
                continue
            for update in updates:
                if isinstance(update, dict) and isinstance(update.get("update_id"), int):
                    offset = int(update["update_id"]) + 1
            if updates:
                try:
                    self.ingest_updates(settings, updates, api)
                except Exception as exc:  # pragma: no cover - defensive
                    log.warning("telegram ingest failed: %s", type(exc).__name__)
            if not updates:
                self._stop.wait(0.5)


RUNTIME = TelegramRuntime()


def telegram_status(settings: Settings) -> ConnectorStatus:
    return RUNTIME.status(settings)


def is_outbound_ready(settings: Settings) -> bool:
    return bool(settings.telegram_bot_token) and RUNTIME.status(settings).state == STATE_CONNECTED
