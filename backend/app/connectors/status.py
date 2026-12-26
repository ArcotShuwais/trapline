"""The connector list the dashboard shows. Every line is written for an officer."""

from __future__ import annotations

from ..config import Settings
from .base import STATE_PENDING, ConnectorStatus
from .meta import meta_status
from .telegram import RUNTIME as TELEGRAM


def instagram_status() -> ConnectorStatus:
    return ConnectorStatus(
        slug="instagram",
        label="Instagram",
        state=STATE_PENDING,
        headline="Pending platform approval",
        detail=(
            "Instagram messages need a reviewed Meta app and a linked business account. TrapLine has "
            "a placeholder for this only. Nothing is connected, nothing is read and nothing is sent."
        ),
        needs=("Meta app review",),
    )


def x_status() -> ConnectorStatus:
    return ConnectorStatus(
        slug="x",
        label="X (Twitter)",
        state=STATE_PENDING,
        headline="Pending platform approval",
        detail=(
            "X direct messages need a paid API plan, and TrapLine does not use paid services. There is a "
            "placeholder only. Nothing is connected and nothing is sent."
        ),
        needs=("Platform approval", "No paid plan used"),
    )


def all_statuses(settings: Settings) -> list[ConnectorStatus]:
    return [TELEGRAM.status(settings), *meta_status(settings), instagram_status(), x_status()]
