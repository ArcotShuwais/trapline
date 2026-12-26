"""Deterministic mock model. Needs no key and no network, so the demo always runs.

The mock is not a chat bot. It picks a short reply that fits the current decoy state
and the intent of the last message, and it varies the wording by conversation and
turn. A real model (Ollama, vLLM or a free-tier key) replaces it through the same
interface and sees the full 6-message window plus the state instruction.
"""

from __future__ import annotations

import hashlib
from typing import Sequence

_BY_STATE: dict[str, list[str]] = {
    "hook": [
        "Hello, is this the seller from the offer I saw? Please tell me the details.",
        "Hi, I saw your listing yesterday. Can you explain how this works?",
        "Hello, I want to check one thing before I pay. What do you need from me?",
    ],
    "stall": [
        "Ok. My bank app is very slow today, please wait a little.",
        "I am at work now. I will check and come back to you.",
        "Sorry, I did not get the last part. Can you say it again?",
    ],
    "feign_issue": [
        "I am trying to pay but the screen shows an error. What should I do?",
        "My UPI is not working after the update. Can you help me?",
        "The payment failed two times already. Is there another way?",
    ],
    "bait_payment": [
        "Ok, I will try again. Please send the account details once more.",
        "Which UPI should I use? I want to avoid a mistake.",
        "Please confirm the name on the account, so I send it to the right place.",
    ],
    "cooldown": [
        "Ok, I have noted it. I will check and reply after some time.",
        "Thank you. I need some time to arrange this, I will message you later.",
        "Let me check with my brother first. I will come back to you.",
    ],
}

_BY_INTENT: dict[tuple[str, str], list[str]] = {
    ("stall", "payment_pressure"): [
        "Please give me ten minutes, my network is very bad here.",
        "I am trying, but the amount is not going through. Wait please.",
    ],
    ("feign_issue", "payment_pressure"): [
        "It is still failing. Maybe my limit is blocked. What else can I do?",
        "The app says the request timed out. Should I try a different way?",
    ],
    ("bait_payment", "payment_pressure"): [
        "Before I send, please confirm the exact account name and number.",
        "Send the details again in one message, so I copy them correctly.",
    ],
    ("hook", "link_shared"): [
        "I got the link you sent. Is this the only page I should use?",
        "The page opened, but it asks for a login. Is that normal?",
    ],
    ("stall", "question"): [
        "I am not sure. Please explain once more in simple words.",
        "Sorry, I am new to this. How exactly does it work?",
    ],
}


def _pick(options: Sequence[str], salt: str) -> str:
    digest = hashlib.sha256(salt.encode("utf-8")).hexdigest()
    return options[int(digest[:8], 16) % len(options)]


class MockModel:
    name = "mock-deterministic"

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
        options = _BY_INTENT.get((state, intent))
        if not options:
            options = _BY_STATE.get(state) or _BY_STATE["hook"]
        return _pick(options, f"{state}:{intent}:{salt}")
