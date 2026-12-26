from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.agents.conversation import (
    ConversationAgent,
    ConversationStopped,
    OutboundNotPermitted,
    ScopeNotApproved,
    enforce_reply_limits,
    reply_delay,
)
from app.config import load_settings
from app.enums import STATE_ORDER
from app.llm.factory import build_model
from app.models import AiSummary, Message

SUSPECT_MESSAGES = [
    "Hello, I saw your ad. How does this work?",
    "Ok, please explain the profit part again.",
    "The page is asking for an OTP, what should I do?",
    "Which UPI should I use for the 5000?",
    "I will message you later.",
]


def _count(db, conversation_id: str) -> int:
    return db.scalar(select(func.count()).select_from(Message).where(Message.conversation_id == conversation_id))


def test_state_machine_walks_all_five_states(db, agent, make_case):
    ctx = make_case()
    seen = []
    for text in SUSPECT_MESSAGES:
        result = agent.handle_inbound(db, ctx.conversation, text)
        assert result.reply
        assert len(result.reply.split()) <= 30
        assert result.delay_seconds > 0
        seen.append(result.state)

    assert seen == STATE_ORDER
    assert ctx.conversation.state == "cooldown"
    assert ctx.conversation.status == "active"


def test_reply_limits_cut_extra_sentences_and_words():
    long_text = (
        "This is one very long sentence with many many words that keeps going on and on and on. "
        "Here is a second sentence that is also quite long and detailed about many things. "
        "And a third sentence that should be cut off completely."
    )
    limited = enforce_reply_limits(long_text, 30, 2)
    assert len(limited.split()) <= 30
    assert limited.count(".") <= 2


def test_limits_apply_to_model_output(db, settings, make_case):
    class LongModel:
        name = "long-model"

        def reply(self, **kwargs):
            return (
                "I will pay the money today because the plan looks very good and I trust you. "
                "Please tell me the account number and the name on the account immediately. "
                "Also tell me about your office address and your manager name."
            )

    agent = ConversationAgent(settings, LongModel())
    ctx = make_case()
    result = agent.handle_inbound(db, ctx.conversation, "Pay now.")
    assert result.reply
    assert len(result.reply.split()) <= 30


def test_delays_differ_by_state():
    delays = {state: reply_delay(state, "same-salt") for state in STATE_ORDER}
    assert all(value > 0 for value in delays.values())
    assert delays["cooldown"] > delays["hook"]


def test_context_window_is_last_six_messages(db, agent, make_case):
    ctx = make_case()
    for text in SUSPECT_MESSAGES[:3]:
        agent.handle_inbound(db, ctx.conversation, text)
    window = agent._window(db, ctx.conversation.id)
    assert len(window) == 6
    assert window[-1].author_role == "ai"

    for text in SUSPECT_MESSAGES[3:5]:
        agent.handle_inbound(db, ctx.conversation, text)
    window = agent._window(db, ctx.conversation.id)
    assert len(window) == 6
    assert window[-1].raw_text in SUSPECT_MESSAGES[:5] or window[-1].author_role == "ai"


def test_scope_gate_blocks_reply(db, agent, make_case):
    ctx = make_case(approved=False)
    with pytest.raises(ScopeNotApproved):
        agent.handle_inbound(db, ctx.conversation, "Hello there, tell me the plan.")
    assert _count(db, ctx.conversation.id) == 0


def test_outbound_permission_is_reported(db, agent, make_case):
    ctx = make_case(outbound_allowed=False)
    with pytest.raises(OutboundNotPermitted):
        agent.handle_inbound(db, ctx.conversation, "Hello there, tell me the plan.")


def test_pause_stops_ai_reply(db, agent, make_case):
    ctx = make_case()
    agent.set_status(db, ctx.conversation, "paused", "Officer is checking the case.")
    result = agent.handle_inbound(db, ctx.conversation, "Why are you silent?")
    assert result.reply is None
    assert "No AI reply" in result.notice
    assert _count(db, ctx.conversation.id) == 1


def test_takeover_and_manual_message(db, agent, make_case):
    ctx = make_case()
    agent.set_status(db, ctx.conversation, "taken_over")
    sent = agent.officer_message(db, ctx.conversation, "This is the officer. Please stop.")
    assert sent.author_role == "officer"
    assert ctx.conversation.status == "taken_over"

    result = agent.handle_inbound(db, ctx.conversation, "Who is this?")
    assert result.reply is None
    assert ctx.conversation.status == "taken_over"


def test_stop_is_terminal(db, agent, make_case):
    ctx = make_case()
    agent.set_status(db, ctx.conversation, "stopped", "Done.")
    with pytest.raises(ConversationStopped):
        agent.handle_inbound(db, ctx.conversation, "Hello?")
    with pytest.raises(ConversationStopped):
        agent.set_status(db, ctx.conversation, "active")


def test_contradiction_escalates_to_officer(db, agent, make_case):
    ctx = make_case()
    first = agent.handle_inbound(db, ctx.conversation, "I do not have any account with you.")
    assert first.reply

    second = agent.handle_inbound(db, ctx.conversation, "Now pay to demo.trap1@okaxis quickly.")
    assert second.reply is None
    assert second.needs_human is True
    assert ctx.conversation.status == "paused"
    assert ctx.conversation.needs_human is True


def test_raw_messages_are_kept_apart_from_summaries(db, agent, make_case):
    ctx = make_case()
    agent.handle_inbound(db, ctx.conversation, "Pay to demo.trap1@okaxis and send the screenshot.")
    inbound = db.scalars(
        select(Message).where(Message.conversation_id == ctx.conversation.id, Message.direction == "inbound")
    ).all()
    assert inbound[0].raw_text == "Pay to demo.trap1@okaxis and send the screenshot."
    summaries = db.scalars(select(AiSummary).where(AiSummary.case_id == ctx.case.id)).all()
    assert len(summaries) == 1
    assert summaries[0].message_id == inbound[0].id


def test_mock_mode_needs_no_key(settings):
    bundle = build_model(settings)
    assert bundle.mode == "mock"
    text = bundle.model.reply(system="test", messages=[], state="hook", intent="question", indicators=[], salt="x")
    assert text
