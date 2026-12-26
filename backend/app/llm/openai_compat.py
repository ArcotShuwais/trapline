"""Any OpenAI-compatible chat endpoint: Ollama, vLLM or a free-tier cloud key."""

from __future__ import annotations

from typing import Sequence

import httpx

from .base import ModelError


class OpenAICompatModel:
    def __init__(self, base_url: str, model: str, api_key: str = "", timeout: float = 20.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.name = f"openai_compat:{model}"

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
        url = f"{self.base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, *messages],
            "temperature": 0.6,
            "max_tokens": 160,
        }
        try:
            response = httpx.post(url, json=payload, headers=headers, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
        except Exception as exc:  # network, auth, bad JSON, all reported the same way
            raise ModelError(f"Reply model call failed: {exc}") from exc
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelError("Reply model returned an unexpected shape.") from exc
        if not isinstance(text, str) or not text.strip():
            raise ModelError("Reply model returned empty text.")
        return text.strip()


class FallbackModel:
    """Tries the real model, falls back to the mock, and records that it did."""

    def __init__(self, primary, fallback) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = primary.name
        self.degraded = False
        self.last_error = ""

    def reply(self, **kwargs) -> str:
        try:
            text = self.primary.reply(**kwargs)
            self.degraded = False
            self.last_error = ""
            return text
        except ModelError as exc:
            self.degraded = True
            self.last_error = str(exc)
            return self.fallback.reply(**kwargs)
