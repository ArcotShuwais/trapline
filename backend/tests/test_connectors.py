"""Connector tests. A fake Telegram API and a fake Graph API, so no internet is used."""

from __future__ import annotations

import json

import httpx
import pytest
from sqlalchemy import select

from app.config import load_settings
from app.connectors import meta, telegram
from app.connectors.base import ConnectorError
from app.models import Account, Conversation, Message

TELEGRAM_TOKEN = "123456:FAKE-telegram-token"
GRAPH_TOKEN = "FAKE-graph-token"
VERIFY_TOKEN = "trap-line-verify"


@pytest.fixture(autouse=True)
def clean_hooks():
    yield
    telegram.set_transport(None)
    meta.set_transport(None)


def _telegram_transport(sent: list[dict], reject_token: bool = False, updates: list[dict] | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if reject_token:
            return httpx.Response(401, json={"ok": False, "error_code": 401, "description": "Unauthorized"})
        if url.endswith("/getMe"):
            return httpx.Response(200, json={"ok": True, "result": {"id": 1, "username": "trap_line_demo_bot"}})
        if url.endswith("/sendMessage"):
            body = json.loads(request.content.decode())
            sent.append(body)
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 99}})
        if url.endswith("/getUpdates"):
            return httpx.Response(200, json={"ok": True, "result": updates or []})
        return httpx.Response(404, json={"ok": False, "error_code": 404, "description": "Not Found"})

    return httpx.MockTransport(handler)


def _graph_transport(sent: list[dict]):
    def handler(request: httpx.Request) -> httpx.Response:
        sent.append({"url": str(request.url), "body": json.loads(request.content.decode())})
        return httpx.Response(200, json={"messages": [{"id": "wamid.fake"}]})

    return httpx.MockTransport(handler)


def _telegram_settings(monkeypatch, token: str | None):
    if token is None:
        monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    else:
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", token)
    monkeypatch.setenv("TRAPLINE_TELEGRAM_POLL", "0")
    return load_settings()


@pytest.fixture()
def telegram_settings(monkeypatch):
    return _telegram_settings(monkeypatch, TELEGRAM_TOKEN)


# ------------------------------------------------------------------ Telegram


def test_telegram_round_trip_replies_and_stores_evidence(db, make_case, telegram_settings):
    ctx = make_case(platform="telegram", handle="@555001")
    telegram.set_transport(_telegram_transport([]))
    runtime = telegram.TelegramRuntime()
    status = runtime.check(telegram_settings)
    assert status.state == "connected"
    assert "@trap_line_demo_bot" in status.headline

    sent: list[dict] = []
    transport = _telegram_transport(sent)
    telegram.set_transport(transport)
    api = telegram.TelegramAPI(TELEGRAM_TOKEN)

    update = {
        "update_id": 10,
        "message": {
            "message_id": 7,
            "chat": {"id": 555001, "username": "quickprofit_rahul"},
            "text": "Pay 5000 to demo.trap1@okaxis and open quick-profit-kyc.top",
        },
    }
    outcomes = runtime.ingest_updates(telegram_settings, [update], api)

    assert len(outcomes) == 1
    assert outcomes[0].status == "replied"
    assert outcomes[0].conversation_id == ctx.conversation.id
    assert outcomes[0].reply
    assert sent and sent[0]["chat_id"] == 555001
    assert sent[0]["text"] == outcomes[0].reply

    kinds = {item["kind"] for item in outcomes[0].indicators}
    assert {"upi", "url"} <= kinds
    assert all(item["tag"] == "observed" for item in outcomes[0].indicators)

    inbound = db.scalars(
        select(Message).where(
            Message.conversation_id == ctx.conversation.id,
            Message.direction == "inbound",
        )
    ).all()
    assert inbound and inbound[0].raw_text.startswith("Pay 5000")
    assert inbound[0].external_id == "7"

    outbound = db.scalars(
        select(Message).where(
            Message.conversation_id == ctx.conversation.id,
            Message.direction == "outbound",
        )
    ).all()
    assert outbound and outbound[0].author_role == "ai"

    # The same evidence flows into the map and the exports.
    from app.agents.correlation import build_graph

    graph = build_graph(db, ctx.case.id, persist=False)
    assert any(node["kind"] == "indicator" for node in graph.nodes)


def test_telegram_missing_token_says_what_is_missing(settings):
    runtime = telegram.TelegramRuntime()
    status = runtime.status(settings)
    assert status.state == "missing_token"
    assert "TELEGRAM_BOT_TOKEN" in status.detail
    assert runtime.start(settings) is False


def test_telegram_wrong_token_is_reported_without_crashing(telegram_settings):
    telegram.set_transport(_telegram_transport([], reject_token=True))
    runtime = telegram.TelegramRuntime()
    status = runtime.check(telegram_settings)
    assert status.state == "invalid_token"
    assert "rejected" in status.headline.lower()
    payload = json.dumps(status.to_dict())
    assert TELEGRAM_TOKEN not in payload
    assert "hidden" not in payload


def test_telegram_unlinked_chat_is_not_an_error(db, telegram_settings):
    telegram.set_transport(_telegram_transport([]))
    runtime = telegram.TelegramRuntime()
    api = telegram.TelegramAPI(TELEGRAM_TOKEN)
    update = {"update_id": 3, "message": {"message_id": 1, "chat": {"id": 999}, "text": "hello"}}
    outcomes = runtime.ingest_updates(telegram_settings, [update], api)
    assert outcomes[0].status == "not_linked"
    assert "not linked" in outcomes[0].notice or "No case has this" in outcomes[0].notice
    assert db.scalars(select(Conversation)).all() == []


def test_telegram_scope_gate_blocks_a_reply(db, make_case, telegram_settings):
    ctx = make_case(platform="telegram", handle="@555002", approved=False)
    sent: list[dict] = []
    telegram.set_transport(_telegram_transport(sent))
    runtime = telegram.TelegramRuntime()
    api = telegram.TelegramAPI(TELEGRAM_TOKEN)
    update = {"update_id": 11, "message": {"message_id": 8, "chat": {"id": 555002}, "text": "Pay now"}}
    outcomes = runtime.ingest_updates(telegram_settings, [update], api)
    assert outcomes[0].status == "blocked"
    assert "approve" in outcomes[0].notice.lower()
    assert sent == []
    inbound = db.scalars(select(Message).where(Message.conversation_id == ctx.conversation.id)).all()
    assert inbound == []


# ------------------------------------------------------------------ Meta


def _meta_settings(monkeypatch):
    monkeypatch.setenv("META_VERIFY_TOKEN", VERIFY_TOKEN)
    monkeypatch.setenv("WHATSAPP_TOKEN", GRAPH_TOKEN)
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "1234567890")
    monkeypatch.setenv("MESSENGER_PAGE_TOKEN", GRAPH_TOKEN)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    return load_settings()


def test_meta_webhook_check_needs_the_right_verify_token(settings, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as client:
        missing = client.get(
            "/api/connectors/meta/webhook",
            params={"hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "42"},
        )
        assert missing.status_code == 503
        assert "META_VERIFY_TOKEN" in missing.json()["detail"]

        monkeypatch.setenv("META_VERIFY_TOKEN", VERIFY_TOKEN)
        wrong = client.get(
            "/api/connectors/meta/webhook",
            params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "42"},
        )
        assert wrong.status_code == 403

        good = client.get(
            "/api/connectors/meta/webhook",
            params={"hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "42"},
        )
        assert good.status_code == 200
        assert good.text == "42"


def test_meta_webhook_bad_payload_is_ignored_not_fatal(settings, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.setenv("META_VERIFY_TOKEN", VERIFY_TOKEN)
    with TestClient(create_app()) as client:
        junk = client.post("/api/connectors/meta/webhook", content=b"not json at all")
        assert junk.status_code == 400
        assert "not valid JSON" in junk.json()["detail"]

        wrong_shape = client.post("/api/connectors/meta/webhook", json={"hello": "world"})
        assert wrong_shape.status_code == 400
        assert "not a Meta message" in wrong_shape.json()["detail"]

        receipts_only = client.post("/api/connectors/meta/webhook", json={"object": "page", "entry": []})
        assert receipts_only.status_code == 200
        assert receipts_only.json()["received"] == 0


def test_meta_whatsapp_round_trip_sends_a_reply(db, make_case, monkeypatch):
    ctx = make_case(platform="whatsapp", handle="+919000000011")
    settings = _meta_settings(monkeypatch)
    sent: list[dict] = []
    meta.set_transport(_graph_transport(sent))

    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messaging_product": "whatsapp",
                            "messages": [
                                {
                                    "from": "919000000011",
                                    "id": "wamid.in.1",
                                    "type": "text",
                                    "text": {"body": "Payment to demo.trap1@okaxis only."},
                                }
                            ],
                        }
                    }
                ]
            }
        ],
    }

    events = meta.parse_webhook(payload)
    assert len(events) == 1
    outcomes = meta.outcomes_for(events, settings)

    assert outcomes[0].status == "replied"
    assert outcomes[0].conversation_id == ctx.conversation.id
    assert sent and "1234567890/messages" in sent[0]["url"]
    assert sent[0]["body"]["messaging_product"] == "whatsapp"
    assert sent[0]["body"]["to"] == "919000000011"
    assert sent[0]["body"]["text"]["body"] == outcomes[0].reply


def test_meta_messenger_parse_and_missing_token(settings, monkeypatch):
    payload = {
        "object": "page",
        "entry": [{"messaging": [{"sender": {"id": "psid-1"}, "message": {"mid": "m1", "text": "hi sir"}}]}],
    }
    events = meta.parse_webhook(payload)
    assert events[0].platform == "messenger"
    assert events[0].sender_id == "psid-1"

    statuses = {status.slug: status for status in meta.meta_status(settings)}
    assert statuses["messenger"].state == "missing_token"
    assert "MESSENGER_PAGE_TOKEN" in statuses["messenger"].detail
    assert statuses["whatsapp"].state == "missing_token"
    with pytest.raises(ConnectorError):
        meta.send_messenger(settings, "psid-1", "hello")


def test_connector_list_shows_pending_platforms_and_no_tokens(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as client:
        body = client.get("/api/connectors").json()

    statuses = {item["slug"]: item for item in body["connectors"]}
    assert statuses["telegram"]["state"] == "missing_token"
    assert statuses["instagram"]["headline"] == "Pending platform approval"
    assert statuses["x"]["headline"] == "Pending platform approval"
    assert statuses["instagram"]["connected"] is False
    assert statuses["x"]["connected"] is False
    for platform in ("instagram", "x"):
        assert "Nothing is connected" in statuses[platform]["detail"]

    dumped = json.dumps(body)
    assert TELEGRAM_TOKEN not in dumped
    assert GRAPH_TOKEN not in dumped


def test_accounts_table_is_untouched_by_connector_states(db, make_case):
    ctx = make_case(platform="telegram", handle="@555010")
    rows = db.scalars(select(Account).where(Account.case_id == ctx.case.id)).all()
    assert rows and rows[0].connector_status == "connected"
