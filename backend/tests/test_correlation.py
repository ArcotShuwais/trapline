from __future__ import annotations

from sqlalchemy import select

from app.agents.correlation import build_graph
from app.models import Account, Conversation, Indicator, Message


def _setup(db, case, specs):
    """specs: list of (platform, handle, [text, ...], [(kind, value), ...])"""
    conversations = {}
    for platform, handle, texts, indicators in specs:
        account = Account(case_id=case.id, platform=platform, handle=handle, outbound_allowed=True, connector_status="connected")
        db.add(account)
        db.flush()
        conversation = Conversation(case_id=case.id, account_id=account.id, platform=platform, remote_handle=handle)
        db.add(conversation)
        db.flush()
        for text in texts:
            message = Message(
                case_id=case.id,
                conversation_id=conversation.id,
                direction="inbound",
                author_role="suspect",
                raw_text=text,
            )
            db.add(message)
            db.flush()
            for kind, value in indicators:
                db.add(
                    Indicator(
                        case_id=case.id,
                        conversation_id=conversation.id,
                        message_id=message.id,
                        kind=kind,
                        value=value,
                        normalized=value,
                        tag="observed",
                        source_quote=text,
                    )
                )
        conversations[handle] = conversation
    db.commit()
    return conversations


def test_single_shared_indicator_is_not_an_identity_claim(db, make_case):
    ctx = make_case()
    _setup(
        db,
        ctx.case,
        [
            ("telegram", "@alpha", ["Pay to demo.trap1@okaxis"], [("upi", "demo.trap1@okaxis")]),
            ("whatsapp", "+919000000011", ["Same UPI demo.trap1@okaxis"], [("upi", "demo.trap1@okaxis")]),
        ],
    )
    result = build_graph(db, ctx.case.id)
    exact = [edge for edge in result.edges if edge["type"] == "exact_identifier"]
    assert len(exact) == 1
    edge = exact[0]
    assert edge["strength"] >= 0.5
    assert edge["identity_claimed"] is False
    assert "demo.trap1@okaxis" in edge["reason"]
    assert "not proof" in edge["reason"]
    assert result.requires_human_review is True
    assert result.warnings
    assert len(result.clusters) == 1
    assert set(result.clusters[0]["accounts"]) == {"telegram:@alpha", "whatsapp:+919000000011"}


def test_more_shared_indicators_raise_strength(db, make_case):
    ctx = make_case()
    _setup(
        db,
        ctx.case,
        [
            ("telegram", "@one", ["Pay demo.trap1@okaxis or call 9000000012"], [("upi", "demo.trap1@okaxis"), ("phone", "9000000012")]),
            ("whatsapp", "+919000000012", ["UPI demo.trap1@okaxis, phone 9000000012"], [("upi", "demo.trap1@okaxis"), ("phone", "9000000012")]),
        ],
    )
    result = build_graph(db, ctx.case.id)
    exact = [edge for edge in result.edges if edge["type"] == "exact_identifier"]
    assert len(exact) == 1
    assert exact[0]["strength"] > 0.5


def test_behaviour_only_link_is_weak_and_labelled(db, make_case):
    ctx = make_case()
    words = "Hello sir, our crypto plan gives three percent daily profit, minimum deposit only."
    _setup(
        db,
        ctx.case,
        [
            ("telegram", "@beta", [words, words], []),
            ("telegram", "@gamma", [words, words], []),
        ],
    )
    result = build_graph(db, ctx.case.id)
    assert not [edge for edge in result.edges if edge["type"] == "exact_identifier"]
    behaviour = [edge for edge in result.edges if edge["type"] == "behavioural_similarity"]
    assert len(behaviour) == 1
    assert behaviour[0]["strength"] <= 0.45
    assert behaviour[0]["identity_claimed"] is False
    assert "needs officer review" in behaviour[0]["reason"]
    assert any("behaviour" in warning for warning in result.warnings)
    assert result.clusters == []


def test_links_are_stored_with_reason_and_strength(db, make_case):
    from app.models import IndicatorLink

    ctx = make_case()
    _setup(
        db,
        ctx.case,
        [
            ("telegram", "@delta", ["Pay to demo.trap1@okaxis"], [("upi", "demo.trap1@okaxis")]),
            ("telegram", "@epsilon", ["Pay to demo.trap1@okaxis"], [("upi", "demo.trap1@okaxis")]),
        ],
    )
    build_graph(db, ctx.case.id)
    stored = db.scalars(select(IndicatorLink).where(IndicatorLink.case_id == ctx.case.id)).all()
    assert len(stored) == 1
    assert stored[0].reason
    assert stored[0].strength >= 0.5
    assert stored[0].identity_claimed is False
