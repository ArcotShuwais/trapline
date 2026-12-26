"""Pick the reply model from settings. No key is ever required to boot."""

from __future__ import annotations

from dataclasses import dataclass

from ..config import Settings
from .base import ModelError, ReplyModel
from .mock import MockModel
from .openai_compat import FallbackModel, OpenAICompatModel


@dataclass
class ModelBundle:
    model: ReplyModel
    mode: str
    detail: str

    @property
    def degraded(self) -> bool:
        return bool(getattr(self.model, "degraded", False))

    @property
    def last_error(self) -> str:
        return str(getattr(self.model, "last_error", ""))


def build_model(settings: Settings) -> ModelBundle:
    mock = MockModel()
    if settings.llm_mode == "openai_compat":
        if not settings.llm_base_url:
            return ModelBundle(
                model=mock,
                mode="mock",
                detail="FREE_MODEL_BASE_URL is empty, so TrapLine uses the offline mock reply model.",
            )
        primary = OpenAICompatModel(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            api_key=settings.llm_api_key,
        )
        wrapped = FallbackModel(primary, mock)
        return ModelBundle(
            model=wrapped,
            mode="openai_compat",
            detail=f"{primary.name} at {settings.llm_base_url} (falls back to mock if it fails)",
        )
    if settings.llm_mode != "mock":
        return ModelBundle(
            model=mock,
            mode="mock",
            detail=f"Unknown mode {settings.llm_mode!r}, so TrapLine uses the offline mock reply model.",
        )
    return ModelBundle(
        model=mock,
        mode="mock",
        detail="Deterministic offline mock. No key and no network needed.",
    )
