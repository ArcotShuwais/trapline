"""Small dependency helpers. Settings and the model are read per request, so tests
can change the environment between calls."""

from __future__ import annotations

from .agents.conversation import ConversationAgent
from .config import Settings, load_settings
from .db import get_db
from .llm.factory import ModelBundle, build_model

__all__ = ["get_db", "get_settings", "get_bundle", "get_agent"]


def get_settings() -> Settings:
    return load_settings()


def get_bundle() -> ModelBundle:
    return build_model(load_settings())


def get_agent() -> ConversationAgent:
    settings = load_settings()
    return ConversationAgent(settings, build_model(settings).model)
