"""Synthetic demo data. No real phone numbers, UPI handles or accounts.

Three suspects on two platforms. Two of them share one exact UPI handle, so the
correlation map has one real exact link. The third uses the same sales wording with
no shared identifier, so it gets a weak behaviour-only link.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .agents.conversation import ConversationAgent
from .config import load_settings
from .llm.factory import build_model
from .models import Account, Case, Conversation, Scope
from .timeutil import utcnow

DEMO_REFERENCE = "TN-CYB-2026-0142"

SUSPECT_SCRIPTS: dict[str, list[str]] = {
    "telegram:@quickprofit_rahul": [
        "Hello sir, our crypto plan gives 3 percent daily. Minimum 5000 only.",
        "You can pay to demo.trap1@okaxis and send the screenshot here.",
        "Also open quick-profit-kyc.top and finish your KYC first.",
    ],
    "whatsapp:+919000000011": [
        "Sir this is the same daily profit plan. Payment to demo.trap1@okaxis only.",
        "Or call 9000000011 if you need help with the payment.",
    ],
    "telegram:@fastpay_agent": [
        "Hello sir, our crypto plan gives 3 percent daily. Minimum 5000 only.",
        "Send the payment and I will start your daily profit today.",
    ],
}


def seed_demo(db: Session) -> dict:
    existing = db.scalar(select(Case).where(Case.reference == DEMO_REFERENCE))
    if existing is not None:
        return {"seeded": False, "case_id": existing.id, "reference": existing.reference, "reason": "Demo case already exists."}

    case = Case(
        reference=DEMO_REFERENCE,
        category="investment fraud",
        subject_profile="Synthetic suspect who sells a fake crypto profit plan on Telegram and WhatsApp.",
        phone="9000000011",
        username="@quickprofit_rahul",
        url="http://quick-profit-kyc.top",
        background="Complaint says the suspect asks for a small deposit and then stops replying. All data here is synthetic.",
        prior_references="None. Demo case.",
        status="scope_approved",
        is_synthetic=True,
    )
    db.add(case)
    db.flush()

    db.add(
        Scope(
            case_id=case.id,
            objective="Find the payment handle, phone number and any link used by the suspect.",
            permitted_topics="Payment details, bank account, UPI, links, identity claims, refunds.",
            prohibited="No threats. No promises of money. No real payments. No contact outside the approved accounts.",
            max_turns=40,
            approved=True,
            approved_by="Inspector (synthetic)",
            approved_at=utcnow(),
            notes="Synthetic demo scope, approved for the hackathon finale.",
        )
    )

    accounts: dict[str, Account] = {}
    platforms = {
        "telegram:@quickprofit_rahul": ("telegram", "@quickprofit_rahul", "synthetic"),
        "whatsapp:+919000000011": ("whatsapp", "+919000000011", "synthetic"),
        "telegram:@fastpay_agent": ("telegram", "@fastpay_agent", "synthetic"),
    }
    for ref, (platform, handle, display) in platforms.items():
        account = Account(
            case_id=case.id,
            platform=platform,
            handle=handle,
            display_name=display,
            role="suspect_account",
            outbound_allowed=True,
            connector_status="connected" if platform == "telegram" else "sandbox_ready",
        )
        db.add(account)
        accounts[ref] = account
    db.flush()

    conversations: dict[str, Conversation] = {}
    for ref, account in accounts.items():
        conversation = Conversation(
            case_id=case.id,
            account_id=account.id,
            platform=account.platform,
            remote_handle=account.handle,
        )
        db.add(conversation)
        conversations[ref] = conversation
    db.commit()

    settings = load_settings()
    agent = ConversationAgent(settings, build_model(settings).model)
    turns = 0
    for ref, script in SUSPECT_SCRIPTS.items():
        conversation = conversations[ref]
        for text in script:
            agent.handle_inbound(db, conversation, text)
            turns += 1

    return {
        "seeded": True,
        "case_id": case.id,
        "reference": case.reference,
        "accounts": len(accounts),
        "conversations": len(conversations),
        "turns": turns,
        "notice": "Synthetic data only.",
    }
