"""Web agent tests. A real headless browser drives the local test shops.

The shops are served by the TrapLine API itself, so no internet is used.
"""

from __future__ import annotations

import socket
import threading
import time

import pytest
import uvicorn
from sqlalchemy import select

from app.agents import web
from app.agents.web import RUNS, run_web_agent
from app.config import load_settings
from app.models import Account, Conversation, Message

OPENER = "Hello sir, is this plan still open? Please share the payment details."


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture()
def live_server(settings):
    from app.main import create_app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(150):
        if server.started:
            break
        time.sleep(0.1)
    assert server.started, "the test server did not start"
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture(scope="module")
def browser_ready():
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            browser.close()
    except Exception as exc:  # a machine without a browser skips, it does not fail
        pytest.skip(f"no headless browser on this machine: {type(exc).__name__}")


@pytest.fixture()
def web_settings(settings, monkeypatch):
    monkeypatch.setenv("TRAPLINE_WEB_AGENT", "1")
    monkeypatch.setenv("TRAPLINE_WEB_MAX_STEPS", "8")
    monkeypatch.setenv("TRAPLINE_WEB_TIMEOUT", "20")
    return load_settings()


@pytest.fixture(autouse=True)
def clean_runs():
    RUNS.reset()
    yield
    RUNS.reset()


def test_shop_a_form_sends_opener_and_reads_reply(db, make_case, live_server, web_settings, browser_ready):
    ctx = make_case(platform="telegram", handle="@web-a")
    run = run_web_agent(db, web_settings, ctx.case.id, f"{live_server}/shops/a", OPENER)

    assert run.status == "replied", run.reason
    actions = [step.action for step in run.steps]
    assert "open" in actions and "form" in actions and "reply" in actions
    assert any("demo.seller@okaxis" in indicator["value"] for indicator in run.indicators)

    web_conversation = db.scalar(
        select(Conversation).where(Conversation.case_id == ctx.case.id, Conversation.platform == "web")
    )
    assert web_conversation is not None
    messages = db.scalars(select(Message).where(Message.conversation_id == web_conversation.id)).all()
    assert any(message.direction == "outbound" and message.raw_text == OPENER for message in messages)
    assert any(message.direction == "inbound" and "demo.seller@okaxis" in message.raw_text for message in messages)


def test_shop_b_chat_widget_sends_opener_and_never_opens_seller_link(
    db, make_case, live_server, web_settings, browser_ready
):
    ctx = make_case(platform="telegram", handle="@web-b")
    run = run_web_agent(db, web_settings, ctx.case.id, f"{live_server}/shops/b", OPENER)

    assert run.status == "replied", run.reason
    actions = [step.action for step in run.steps]
    assert "chat" in actions and "reply" in actions
    # The seller link is recorded, and the browser never goes there.
    assert actions.count("open") == 1
    assert any(step.action == "hold" for step in run.steps)
    kinds = {indicator["kind"] for indicator in run.indicators}
    assert "url" in kinds
    assert any("fake-shop-check.top" in indicator["value"] for indicator in run.indicators)
    assert any("9000000043" in indicator["value"] for indicator in run.indicators)
    assert not any("fake-shop-check" in step.detail for step in run.steps if step.action == "open")

    web_conversation = db.scalar(
        select(Conversation).where(Conversation.case_id == ctx.case.id, Conversation.platform == "web")
    )
    reply = db.scalar(
        select(Message).where(
            Message.conversation_id == web_conversation.id,
            Message.direction == "inbound",
        )
    )
    assert reply is not None and "demo.shopb@okaxis" in reply.raw_text


def test_captcha_page_halts_with_plain_reason(db, make_case, live_server, web_settings, browser_ready):
    ctx = make_case(platform="telegram", handle="@web-c")
    run = run_web_agent(db, web_settings, ctx.case.id, f"{live_server}/shops/captcha", OPENER)
    assert run.status == "halted"
    assert "CAPTCHA" in run.reason
    assert "does not solve" in run.reason
    assert run.finished_at


def test_login_wall_halts_with_plain_reason(db, make_case, live_server, web_settings, browser_ready):
    ctx = make_case(platform="telegram", handle="@web-d")
    run = run_web_agent(db, web_settings, ctx.case.id, f"{live_server}/shops/login", OPENER)
    assert run.status == "halted"
    assert "login" in run.reason.lower()
    assert "no account" in run.reason.lower()


def test_page_without_contact_route_halts_with_plain_reason(db, make_case, live_server, web_settings, browser_ready):
    ctx = make_case(platform="telegram", handle="@web-e")
    run = run_web_agent(db, web_settings, ctx.case.id, f"{live_server}/shops/nocontact", OPENER)
    assert run.status == "halted"
    assert "No way to contact" in run.reason


def test_agent_is_off_by_default(db, make_case, settings):
    ctx = make_case(platform="telegram", handle="@web-f")
    run = run_web_agent(db, settings, ctx.case.id, "http://127.0.0.1:9/shops/a", OPENER)
    assert run.status == "halted"
    assert "TRAPLINE_WEB_AGENT=1" in run.reason


def test_web_conversation_carries_the_shop_account(db, make_case, live_server, web_settings, browser_ready):
    ctx = make_case(platform="telegram", handle="@web-g")
    run_web_agent(db, web_settings, ctx.case.id, f"{live_server}/shops/a", OPENER)
    accounts = db.scalars(select(Account).where(Account.case_id == ctx.case.id)).all()
    assert any(account.platform == "web" and account.connector_status == "web_agent" for account in accounts)


def test_status_endpoint_is_honest_when_off(settings):
    from app.agents.web import web_agent_status

    body = web_agent_status(settings)
    assert body["enabled"] is False
    assert "TRAPLINE_WEB_AGENT=1" in body["notice"]
    assert body["max_steps"] >= 1
    assert body["page_timeout_seconds"] > 0
    assert web.RUNS is RUNS
