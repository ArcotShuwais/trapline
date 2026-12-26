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
    {
        "reference": "TN-CYB-2026-0151",
        "category": "loan app fraud",
        "subject_profile": (
            "Suspect offers instant personal loans, then asks for a processing fee to a private "
            "account and a wallet. Invented for this demo."
        ),
        "phone": "9000002211",
        "username": "@loan_support_tn",
        "url": "http://quick-loan-approve.site",
        "background": (
            "Complainant received a loan offer on WhatsApp and paid a fee. No loan was given. "
            "Synthetic complaint."
        ),
        "prior_references": "None",
        "objective": "Find the fee account, the wallet and the phone number used by the suspect.",
        "inference": [
            (
                KIND_ACCOUNT,
                "998877665544",
                "Guessed as a second collection account from the same IFSC branch. Not confirmed.",
            ),
        ],
        "accounts": [
            {
                "platform": "whatsapp",
                "handle": "+919000002211",
                "display": "Loan Support",
                "script": [
                    "Your loan of 50000 is approved. Maybe the processing fee is 1499 to loan.help@okaxis.",
                    "Alternative: send USDT to the wallet 0x7a3f9b2c4d5e6f708192a3b4c5d6e7f809a1b2c3.",
                    "Or transfer to a/c 44556677889901, IFSC ICIC0000456, then send proof to 9000002211.",
                ],
            },
            {
                "platform": "telegram",
                "handle": "@loan_support_tn",
                "display": "Loan Desk",
                "script": [
                    "Loan fee is 1499 only, someone said it is refundable. Many customers are paying today.",
                    "Call 9000002211 or mail loan.desk@quick-loan-approve.site if the page fails.",
                    "Open http://quick-loan-approve.site/apply and the wallet 0x7a3f9b2c4d5e6f708192a3b4c5d6e7f809a1b2c3 is shown there.",
                ],
            },
        ],
    },
    {
        "reference": "TN-CYB-2026-0157",
        "category": "refund scam",
        "subject_profile": (
            "Suspect claims to be a refund officer for a payment app and asks for a small "
            "'clearance' payment. Invented for this demo."
        ),
        "phone": "9000003301",
        "username": "@refund.officer.tn",
        "url": "http://refund-clearance.online",
        "background": "Complainant was told to pay 299 to get a refund of 4200. Synthetic complaint.",
        "prior_references": "TN-CYB-2026-0098 (same wording, open)",
        "objective": "Find the clearance payment handle and the refund link used by the suspect.",
        "inference": [
            (
                KIND_URL,
                "refund-clearance-support.online",
                "Likely a second page of the same site. Guessed from the first link, not confirmed.",
            ),
        ],
        "accounts": [
            {
                "platform": "telegram",
                "handle": "@refund.officer.tn",
                "display": "Refund Officer",
                "script": [
                    "Hello sir, your refund of 4200 is blocked. Maybe the clearance 299 to refund.cell@okicici is right.",
                    "Pay to refund.cell@okicici and then open http://refund-clearance.online with the reference.",
                    "If the page fails, mail refund.cell@refund-clearance.online or call 9000003301.",
                    "For USDT send to " + REFUND_WALLET + ". Bank transfer: a/c 77889900112233, IFSC SBIN0004567.",
                ],
            }
        ],
    },
]

DECOY_OPENERS = [
    "Hello sir, I saw your offer. Can you tell me the full process before I pay?",
    "Good morning. Is the plan still open today? Please share the payment details.",
    "Hi, I am interested but the app failed for me. What should I do now?",
]


def _wipe(db) -> None:
    """Remove every demo row, so the script can run on any database."""
    for model in (
        IndicatorLink,
        Indicator,
        AiSummary,
        Message,
        Conversation,
        Account,
        Scope,
        ExportRecord,
        AuditEvent,
        Case,
    ):
        for row in db.scalars(select(model)).all():
            db.delete(row)
    db.commit()


def seed(db) -> dict:
    settings = load_settings()
    agent = ConversationAgent(settings, build_model(settings).model)
    summary = {"cases": [], "turns": 0, "indicators": 0}

    for entry in CASES:
        case = Case(
            reference=entry["reference"],
            category=entry["category"],
            subject_profile=entry["subject_profile"],
            phone=entry["phone"],
            username=entry["username"],
            url=entry["url"],
            background=entry["background"],
            prior_references=entry["prior_references"],
            status="scope_approved",
            is_synthetic=True,
        )
        db.add(case)
        db.flush()
        db.add(
            Scope(
                case_id=case.id,
                objective=entry["objective"],
                permitted_topics="Payment details, bank account, UPI, links, identity claims, refunds.",
                prohibited="No threats. No promises of money. No real payments. No contact outside approved accounts.",
                max_turns=40,
                approved=True,
                approved_by="Inspector S. (synthetic)",
                approved_at=case.created_at,
                notes="Synthetic demo scope.",
            )
        )

        for index, account_entry in enumerate(entry["accounts"]):
            account = Account(
                case_id=case.id,
                platform=account_entry["platform"],
                handle=account_entry["handle"],
                display_name=account_entry["display"],
                role="suspect_account",
                outbound_allowed=True,
                connector_status="connected",
            )
            db.add(account)
            db.flush()
            conversation = Conversation(
                case_id=case.id,
                account_id=account.id,
                platform=account_entry["platform"],
                remote_handle=account_entry["handle"],
            )
            db.add(conversation)
            db.commit()

            for text in account_entry["script"]:
                agent.handle_inbound(db, conversation, text)
                summary["turns"] += 1
            if index == 0:
                db.refresh(conversation)

        for kind, value, quote in entry["inference"]:
            db.add(
                Indicator(
                    case_id=case.id,
                    conversation_id=None,
                    message_id=None,
                    kind=kind,
                    value=value,
                    normalized=value.lower(),
                    tag=TAG_INFERENCE,
                    source_quote=quote,
                )
            )
        db.commit()

        kinds = {
            row.kind for row in db.scalars(select(Indicator).where(Indicator.case_id == case.id)).all()
        }
        tags = {
            row.tag for row in db.scalars(select(Indicator).where(Indicator.case_id == case.id)).all()
        }
        count = len(db.scalars(select(Indicator).where(Indicator.case_id == case.id)).all())
        summary["indicators"] += count
        summary["cases"].append(
            {
                "reference": case.reference,
                "id": case.id,
                "category": case.category,
                "indicators": count,
                "kinds": sorted(kinds),
                "tags": sorted(tags),
            }
        )

    db.commit()
    return summary


def main() -> None:  # pragma: no cover - script entry point
    parser = argparse.ArgumentParser(description="Fill TrapLine with three synthetic demo cases.")
    parser.add_argument("--reset", action="store_true", help="Remove existing rows first.")
    args = parser.parse_args()

    settings = load_settings()
    settings.ensure_dirs()
    init_db()
    db = session()
    try:
        if args.reset:
            _wipe(db)
        existing = db.scalars(select(Case)).all()
        if existing:
            print(f"There are already {len(existing)} case(s). Use --reset to replace them.")
            return
        result = seed(db)
    finally:
        db.close()

    print(f"Seeded {len(result['cases'])} cases, {result['turns']} turns, {result['indicators']} indicators.")
    for item in result["cases"]:
        print(f"  {item['reference']}  {item['category']}")
        print(f"    kinds: {', '.join(item['kinds'])}")
        print(f"    tags : {', '.join(item['tags'])}")
    print("Open the dashboard and press Refresh. All data is synthetic.")


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
