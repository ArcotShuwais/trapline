from __future__ import annotations

from dataclasses import replace

from sqlalchemy import select

from app.agents.extraction import extract, inference_hit
from app.blocklist import check_url, offline_check
from app.models import Indicator, Message


def test_extracts_every_kind():
    text = (
        "Pay to demo.trap1@okaxis. Call 9000000011, mail ravi@example.com, "
        "IFSC HDFC0001234, account number 123456789012, "
        "wallet 0x1234567890abcdef1234567890abcdef12345678, "
        "site http://quick-profit-kyc.top/login"
    )
    hits = {hit.kind: hit.normalized for hit in extract(text)}
    assert hits["upi"] == "demo.trap1@okaxis"
    assert hits["phone"] == "9000000011"
    assert hits["email"] == "ravi@example.com"
    assert hits["ifsc"] == "HDFC0001234"
    assert hits["account"] == "123456789012"
    assert hits["wallet"] == "0x1234567890abcdef1234567890abcdef12345678"
    assert hits["url"] == "quick-profit-kyc.top/login"


def test_email_is_not_read_as_a_upi():
    hits = extract("Mail me at ravi@example.com only.")
    kinds = {hit.kind for hit in hits}
    assert kinds == {"email"}


def test_tags_split_observed_from_unverified_claim():
    text = "The account is demo.trap1@okaxis. Maybe my friend gave demo.trap2@okaxis, I am not sure."
    tags = {hit.normalized: hit.tag for hit in extract(text)}
    assert tags["demo.trap1@okaxis"] == "observed"
    assert tags["demo.trap2@okaxis"] == "unclaimed"


def test_inference_hit_is_tagged():
    hit = inference_hit("upi", "demo.trap9@okaxis", "correlation guess")
    assert hit.tag == "inference"


def test_indicator_keeps_source_message(db, agent, make_case):
    ctx = make_case()
    raw = "Pay to demo.trap1@okaxis and call 9000000011."
    agent.handle_inbound(db, ctx.conversation, raw)
    message = db.scalars(
        select(Message).where(Message.conversation_id == ctx.conversation.id, Message.direction == "inbound")
    ).all()[0]
    indicators = db.scalars(select(Indicator).where(Indicator.message_id == message.id)).all()
    assert {indicator.kind for indicator in indicators} == {"upi", "phone"}
    assert all(indicator.tag == "observed" for indicator in indicators)
    assert message.raw_text == raw


def test_url_gets_an_offline_blocklist_verdict(db, agent, make_case):
    ctx = make_case()
    agent.handle_inbound(db, ctx.conversation, "Open quick-profit-kyc.top and finish KYC.")
    indicator = db.scalars(
        select(Indicator).where(Indicator.case_id == ctx.case.id, Indicator.kind == "url")
    ).all()[0]
    assert indicator.blocklist_status == "listed_offline_heuristic"
    assert indicator.checked_at is not None


def test_offline_check_signals(settings):
    assert offline_check("bit.ly/abc").status == "listed_offline_heuristic"
    assert offline_check("quick-profit-kyc.top").status == "listed_offline_heuristic"
    assert offline_check("shop.example.com").status == "unknown_offline"
    assert check_url("shop.example.com", settings).status == "unknown_offline"


def test_online_failure_falls_back_quietly(settings, monkeypatch):
    online = replace(settings, blocklist_online=True, blocklist_timeout=0.1)

    def boom(*args, **kwargs):
        raise RuntimeError("no network")

    monkeypatch.setattr("httpx.post", boom)
    result = check_url("bit.ly/abc", online)
    assert result.listed is True
    assert "online check failed" in result.source
