"""Shared string constants. Plain strings keep the database readable and portable."""

from __future__ import annotations

# Decoy conversation states, in order.
HOOK = "hook"
STALL = "stall"
FEIGN_ISSUE = "feign_issue"
BAIT_PAYMENT = "bait_payment"
COOLDOWN = "cooldown"

STATE_ORDER = [HOOK, STALL, FEIGN_ISSUE, BAIT_PAYMENT, COOLDOWN]

STATE_LABELS = {
    HOOK: "Hook - open the conversation",
    STALL: "Stall - slow the exchange down",
    FEIGN_ISSUE: "Feign issue - pretend a payment problem",
    BAIT_PAYMENT: "Bait payment info - ask for the payment handle",
    COOLDOWN: "Cool-down - end politely and go quiet",
}

# Conversation status (who is in control).
STATUS_ACTIVE = "active"
STATUS_PAUSED = "paused"
STATUS_TAKEN_OVER = "taken_over"
STATUS_STOPPED = "stopped"

# Confidence tags on an indicator. These words are shown to the officer.
TAG_OBSERVED = "observed"      # seen word for word in the suspect's message
TAG_UNCLAIMED = "unclaimed"    # suspect stated it with doubt, or as someone else's claim
TAG_INFERENCE = "inference"    # produced by an agent, not read from a message

TAG_LABELS = {
    TAG_OBSERVED: "Observed identifier",
    TAG_UNCLAIMED: "Unverified claim",
    TAG_INFERENCE: "AI inference",
}

# Indicator kinds.
KIND_UPI = "upi"
KIND_PHONE = "phone"
KIND_IFSC = "ifsc"
KIND_ACCOUNT = "account"
KIND_EMAIL = "email"
KIND_WALLET = "wallet"
KIND_URL = "url"

INDICATOR_KINDS = [
    KIND_UPI,
    KIND_PHONE,
    KIND_IFSC,
    KIND_ACCOUNT,
    KIND_EMAIL,
    KIND_WALLET,
    KIND_URL,
]

# Correlation link kinds. TrapLine never says two accounts are the same person.
LINK_EXACT = "exact_identifier"
LINK_BEHAVIOURAL = "behavioural_similarity"

LINK_LABELS = {
    LINK_EXACT: "Same exact identifier seen",
    LINK_BEHAVIOURAL: "Similar behaviour only",
}
