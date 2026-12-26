"""Information Extraction Agent. Regex only, free, no model call.

Every hit keeps the message it came from and one of three confidence tags:
observed, unclaimed (an unverified claim) or inference (made by an agent).
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from ..enums import (
    KIND_ACCOUNT,
    KIND_EMAIL,
    KIND_IFSC,
    KIND_PHONE,
    KIND_UPI,
    KIND_URL,
    KIND_WALLET,
    TAG_INFERENCE,
    TAG_OBSERVED,
    TAG_UNCLAIMED,
)

EMAIL_RE = re.compile(r"(?i)\b[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}\b")
URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"')\]]+")
BARE_DOMAIN_RE = re.compile(
    r"(?i)(?<![@\w.\-])[a-z0-9][a-z0-9\-]{0,62}\."
    r"(?:com|net|org|in|xyz|top|shop|live|site|online|info|club|icu|app|link|vip|co|me)"
    r"(?::\d{2,5})?(?:/[^\s<>\"')\]]*)?"
)
WALLET_RE = re.compile(r"\b(?:0x[a-fA-F0-9]{40}|bc1[a-zA-HJ-NP-Z0-9]{25,39}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b")
IFSC_RE = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
UPI_RE = re.compile(r"(?i)(?<![\w.@\-])[a-z0-9][a-z0-9._\-]{1,63}@[a-z][a-z0-9]{1,30}(?![\w\-])")
PHONE_RE = re.compile(r"(?<![\d])(?:\+?91[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5}(?![\d])")
ACCOUNT_RE = re.compile(r"(?i)(?:a/c|a\.c\.|acct|account|acc)\D{0,25}(\d{9,18})(?!\d)")

HEDGE_RE = re.compile(
    r"(?i)\b(maybe|might|perhaps|someone said|they said|not sure|i think|i guess|probably|"
    r"as far as i know|not certain|i heard|somebody told)\b"
)

_TRAILING = ".,;:!?)]}'\""


@dataclass(frozen=True)
class IndicatorHit:
    kind: str
    value: str
    normalized: str
    tag: str
    source_quote: str
    start: int
    end: int


def normalize(kind: str, value: str) -> str:
    value = value.strip()
    if kind == KIND_URL:
        url = value.lower()
        url = re.sub(r"^https?://", "", url)
        url = re.sub(r"^www\.", "", url)
        return url.rstrip("/")
    if kind == KIND_EMAIL:
        return value.lower()
    if kind == KIND_UPI:
        return value.lower()
    if kind == KIND_PHONE:
        digits = re.sub(r"\D", "", value)
        if len(digits) > 10 and digits.startswith("91"):
            digits = digits[2:]
        return digits[-10:] if len(digits) > 10 else digits
    if kind == KIND_IFSC:
        return value.upper()
    if kind == KIND_ACCOUNT:
        return re.sub(r"\D", "", value)
    return value


def _sentence_at(text: str, pos: int) -> str:
    for match in re.finditer(r"[^.!?\n]+[.!?]*", text):
        if match.start() <= pos < max(match.end(), match.start() + 1):
            return match.group(0).strip()
    return text.strip()


def _clean(raw: str) -> tuple[str, int]:
    """Strip trailing punctuation and return (value, chars removed)."""
    value = raw
    removed = 0
    while value and value[-1] in _TRAILING:
        value = value[:-1]
        removed += 1
    return value, removed


def extract(text: str) -> list[IndicatorHit]:
    """Find every indicator in one message. Overlaps are resolved by priority."""
    candidates: list[tuple[int, int, int, str, str]] = []  # priority, start, end, kind, value

    patterns = [
        (0, KIND_EMAIL, EMAIL_RE, 0),
        (1, KIND_URL, URL_RE, 0),
        (1, KIND_URL, BARE_DOMAIN_RE, 0),
        (2, KIND_WALLET, WALLET_RE, 0),
        (3, KIND_IFSC, IFSC_RE, 0),
        (4, KIND_ACCOUNT, ACCOUNT_RE, 1),
        (5, KIND_UPI, UPI_RE, 0),
        (6, KIND_PHONE, PHONE_RE, 0),
    ]

    for priority, kind, regex, group in patterns:
        for match in regex.finditer(text):
            value = match.group(group)
            if not value:
                continue
            start, end = match.span(group)
            value, extra = _clean(value)
            end -= extra
            if len(value) < 3:
                continue
            candidates.append((priority, start, end, kind, value))

    candidates.sort(key=lambda item: (item[0], item[1]))

    taken: list[tuple[int, int]] = []
    hits: list[IndicatorHit] = []
    seen: set[tuple[str, str]] = set()

    for _priority, start, end, kind, value in candidates:
        if any(start < t_end and end > t_start for t_start, t_end in taken):
            continue
        normalized = normalize(kind, value)
        key = (kind, normalized)
        if not normalized or key in seen:
            continue
        seen.add(key)
        taken.append((start, end))
        quote = _sentence_at(text, start)
        tag = TAG_UNCLAIMED if HEDGE_RE.search(quote) else TAG_OBSERVED
        hits.append(IndicatorHit(kind, value, normalized, tag, quote, start, end))

    hits.sort(key=lambda hit: hit.start)
    return hits


def inference_hit(kind: str, value: str, quote: str) -> IndicatorHit:
    """Build an indicator that an agent inferred rather than read from a message."""
    return IndicatorHit(kind, value, normalize(kind, value), TAG_INFERENCE, quote, -1, -1)
