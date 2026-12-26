"""The reply model interface. Three modes use the same small interface."""

from __future__ import annotations

from typing import Protocol, Sequence


class ModelError(RuntimeError):
    """The reply model could not answer. The caller reports this to the officer."""


class ReplyModel(Protocol):
    name: str

    def reply(
        self,
        *,
        system: str,
        messages: Sequence[dict],
        state: str,
        intent: str,
        indicators: Sequence[str],
        salt: str,
    ) -> str:
        """Return decoy reply text. Length limits are enforced by the caller."""
        ...
