"""Shared shapes for the platform connectors.

A connector status is always written for a police officer: a short headline, one
plain sentence, and the exact name of any setting that is missing. Token values are
never part of a status.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Connector states. Plain strings keep the JSON readable.
STATE_CONNECTED = "connected"
STATE_READY = "ready"          # tokens present, waiting for the platform to call us
STATE_MISSING_TOKEN = "missing_token"
STATE_INVALID_TOKEN = "invalid_token"
STATE_UNREACHABLE = "unreachable"
STATE_PENDING = "pending_approval"
STATE_IDLE = "not_started"

STATE_PLAIN = {
    STATE_CONNECTED: "Connected",
    STATE_READY: "Ready",
    STATE_MISSING_TOKEN: "Not connected",
    STATE_INVALID_TOKEN: "Token rejected",
    STATE_UNREACHABLE: "Cannot reach platform",
    STATE_PENDING: "Pending platform approval",
    STATE_IDLE: "Off",
}


@dataclass(frozen=True)
class ConnectorStatus:
    slug: str
    label: str
    state: str
    headline: str
    detail: str
    can_receive: bool = False
    can_send: bool = False
    needs: tuple[str, ...] = ()

    @property
    def connected(self) -> bool:
        return self.state in {STATE_CONNECTED, STATE_READY}

    def to_dict(self) -> dict:
        return {
            "slug": self.slug,
            "label": self.label,
            "state": self.state,
            "state_label": STATE_PLAIN.get(self.state, self.state),
            "headline": self.headline,
            "detail": self.detail,
            "can_receive": self.can_receive,
            "can_send": self.can_send,
            "needs": list(self.needs),
            "connected": self.connected,
        }


class ConnectorError(Exception):
    """An error with a status code and a message that is safe to show an officer."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class TelegramAuthError(ConnectorError):
    def __init__(self, message: str = "Telegram did not accept the bot token.") -> None:
        super().__init__(401, message)


class TelegramUnavailable(ConnectorError):
    def __init__(self, message: str = "Telegram cannot be reached from this machine.") -> None:
        super().__init__(503, message)


@dataclass
class InboundEvent:
    """One message that arrived from a platform."""

    platform: str
    sender_id: str
    text: str
    external_id: str = ""


@dataclass
class IngestOutcome:
    """What happened to one inbound message."""

    status: str  # replied | stored | not_linked | blocked | send_failed
    platform: str
    sender: str
    conversation_id: str = ""
    reply: str = ""
    notice: str = ""
    indicators: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "platform": self.platform,
            "sender": self.sender,
            "conversation_id": self.conversation_id,
            "reply": self.reply,
            "notice": self.notice,
            "indicators": self.indicators,
        }


def redact(text: str, *secrets: str) -> str:
    """Remove any secret from a string before it is logged or returned."""
    cleaned = text
    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, "<hidden>")
    return cleaned
