"""Build a fresh demo database with three realistic synthetic cases.

Everything here is invented: names, phone numbers, UPIs, bank details, wallets and
links. Nothing points at a real person or a real account. Run it with:

    python -m app.seed_full --reset

Each case gets a full transcript (suspect messages and decoy replies), evidence of
every kind, all three confidence tags, and at least two cases form a campaign group
with one exact match and one wording-only link.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import select

from .agents.conversation import ConversationAgent
from .config import load_settings
from .db import init_db, session
from .enums import KIND_ACCOUNT, KIND_EMAIL, KIND_IFSC, KIND_PHONE, KIND_UPI, KIND_URL, KIND_WALLET, TAG_INFERENCE
from .llm.factory import build_model
from .models import (
    Account,
    AiSummary,
    AuditEvent,
    Case,
    Conversation,
    ExportRecord,
    Indicator,
    IndicatorLink,
    Message,
    Scope,
)

# A shared handle seen in two accounts: this makes one exact-match edge.
SHARED_UPI = "tn.refund.help@okhdfcbank"
# A shared phone seen in two accounts of the loan case.
SHARED_LOAN_PHONE = "9000002211"
# A shared wallet address for the loan case.
SHARED_WALLET = "0x7a3f9b2c4d5e6f708192a3b4c5d6e7f809a1b2c3"
# A second wallet, only in the third case, so the tags differ.
REFUND_WALLET = "bc1qa3x9k2m7p4t8v6y1n5r0d3f9g2h7j4"

CASES: list[dict] = [
    {
        "reference": "TN-CYB-2026-0142",
        "category": "investment fraud",
        "subject_profile": (
            "Suspect runs a daily-return crypto plan from a Telegram channel and a WhatsApp "
            "broadcast list. All details below are invented for this demo."
        ),
        "phone": "9000001101",
        "username": "@profitmentor_kovai",
        "url": "http://profit-mentor-kyc.top",
        "background": (
            "Complainant R. (name withheld) paid two small amounts, got one partial return, then "
            "the suspect stopped replying. Synthetic complaint."
        ),
        "prior_references": "TN-CYB-2025-0931 (similar wording, closed)",
        "objective": "Find the payment handle, the bank details and any link used by the suspect.",
        "inference": [
            (
                KIND_WALLET,
                "0x51c8a0e4f7b2d93a6c1e5f8092b4d7a3c6e9f102",
                "Guessed from the pattern of two payment requests. Not read word for word.",
            ),
        ],
        "accounts": [
            {
                "platform": "telegram",
                "handle": "@profitmentor_kovai",
                "display": "Profit Mentor",
                "script": [
                    "Good morning sir. Our plan gives 3 percent daily. Minimum deposit 5000 only.",
                    "Send it to tn.refund.help@okhdfcbank and share the screenshot. My number is 9000001101.",
                    "For the big plan use account a/c 50100234567891, IFSC HDFC0000123, name as per PAN.",
                ],
            },
            {
                "platform": "whatsapp",
                "handle": "+919000001102",
                "display": "Plan Support",
                "script": [
                    "Sir this is the same plan. I think the handle is tn.refund.help@okhdfcbank, please confirm.",
                    "Our help desk mail is support.plan@profit-mentor-kyc.top if the app fails.",
                    "Check the plan rules at http://profit-mentor-kyc.top before you pay.",
                ],
            },
            {
                "platform": "telegram",
                "handle": "@dailypay_assist",
                "display": "Daily Pay",
                "script": [
                    "Good morning sir. Our plan gives 3 percent daily. Minimum deposit 5000 only.",
                    "Limited slots today. Send the deposit and I will start your daily return tonight.",
                    "Share the screenshot after payment and I will add your name to the list.",
                ],
            },
        ],
    },
