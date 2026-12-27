"""Small helper for the one live Telegram test.

Three steps, one command each:

    python scripts/telegram_test.py check          # is the bot token good?
    python scripts/telegram_test.py link --chat-id 123456789
    python scripts/telegram_test.py watch          # show the live chat as it arrives

The token is read from TELEGRAM_BOT_TOKEN. It is never printed.
No webhook is needed: TrapLine reads new messages with long polling.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = (os.environ.get("TRAPLINE_API") or "http://127.0.0.1:8000").rstrip("/")
TELEGRAM = "https://api.telegram.org"
MARKER = "Telegram live test"


def say(text: str = "") -> None:
    print(text, flush=True)


def token() -> str:
    value = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not value:
        say("TELEGRAM_BOT_TOKEN is not set in this shell.")
        say("")
        say("Do this:")
        say("  1. Save it in Freebuff: Settings -> Project settings -> Secrets,")
        say("     name TELEGRAM_BOT_TOKEN, value from @BotFather.")
        say("  2. Start the app again with ./scripts/dev.sh, in the same shell.")
        say("  3. Run this command again.")
        raise SystemExit(2)
    return value


# ------------------------------------------------------------------ API calls


def api_call(path: str, method: str = "GET", body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        f"{API}/api{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            text = response.read().decode()
            return json.loads(text) if text else None
    except urllib.error.HTTPError as exc:
        text = exc.read().decode(errors="replace")
        try:
            detail = json.loads(text).get("detail") or text
        except (ValueError, AttributeError):
            detail = text
        say(f"The app answered with an error ({exc.code}): {detail}")
        raise SystemExit(1)
    except urllib.error.URLError as exc:
        say(f"The app is not answering at {API} ({exc.reason}).")
        say("Start it first with ./scripts/dev.sh and try again.")
        raise SystemExit(2)


def telegram_get_me(bot_token: str) -> dict:
    url = f"{TELEGRAM}/bot{bot_token}/getMe"
    request = urllib.request.Request(url, data=b"{}", method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        text = exc.read().decode(errors="replace")
        description = ""
        try:
            description = json.loads(text).get("description") or ""
        except ValueError:
            description = text[:200]
        if exc.code in {401, 404}:
            say("Telegram rejected the token.")
            say(f"  Telegram said: {description or 'Unauthorized'}")
            say("")
            say("Do this: open @BotFather in Telegram, copy the token again, save it as")
            say("TELEGRAM_BOT_TOKEN, then start ./scripts/dev.sh again.")
            raise SystemExit(1)
        say(f"Telegram answered with an error ({exc.code}): {description}")
        raise SystemExit(1)
    except urllib.error.URLError as exc:
        say(f"Telegram cannot be reached from this machine ({exc.reason}).")
        say("Check the internet connection and run this command again.")
        raise SystemExit(1)


# ------------------------------------------------------------------ commands


def command_check(_args: argparse.Namespace) -> int:
    bot_token = token()
    body = telegram_get_me(bot_token)
    result = body.get("result") or {}
    if not body.get("ok"):
        say(f"Telegram did not accept the call: {body.get('description') or 'unknown error'}")
        return 1
    username = result.get("username") or ""
    name = result.get("first_name") or ""
    say("Token is good.")
    say(f"  Bot name : {name or '-'}")
    say(f"  Username : @{username}" if username else "  Username : -")
    say(f"  Bot id   : {result.get('id')}")
    say("")
    say("No webhook is needed. TrapLine reads new messages with long polling.")
    say("Next: press Check Telegram on the Cases screen, then run")
    say("  python scripts/telegram_test.py link --chat-id <your chat id>")
    return 0


def _live_case() -> dict:
    for item in api_call("/cases") or []:
        if item.get("category") == MARKER:
            return item
    case = api_call(
        "/cases",
        "POST",
        {
            "category": MARKER,
            "subject_profile": "Synthetic chat used once to prove the live Telegram path.",
            "background": "Created by scripts/telegram_test.py. All details are fake.",
            "is_synthetic": True,
        },
    )
    return case


def command_link(args: argparse.Namespace) -> int:
    chat_id = str(args.chat_id).strip()
    if not chat_id:
        say("Give the chat id, for example: --chat-id 123456789")
        return 2
    token()  # fail early when the token is missing

    case = _live_case()
    say(f"Case: {case['reference']}")

    api_call(
        f"/cases/{case['id']}/scope",
        "PUT",
        {
            "objective": "Find the payment handle, phone and link used by the suspect.",
            "permitted_topics": "Payment details, bank account, UPI, links, identity claims, refunds.",
            "prohibited": "No threats. No promises of money. No real payments.",
            "max_turns": 40,
            "approved": True,
            "approved_by": "Investigating Officer",
        },
    )

    accounts = api_call(f"/cases/{case['id']}/accounts") or []
    account = next((item for item in accounts if item["handle"] == chat_id), None)
    if account is None:
        account = api_call(
            f"/cases/{case['id']}/accounts",
            "POST",
            {
                "platform": "telegram",
                "handle": chat_id,
                "display_name": "Telegram chat",
                "role": "suspect_account",
                "outbound_allowed": True,
                "connector_status": "connected",
                "notes": "Linked by scripts/telegram_test.py.",
            },
        )
        say("Account added to the case.")
    else:
        say("Account was already on the case.")

    conversations = api_call(f"/cases/{case['id']}/conversations") or []
    if not any(item["account_id"] == account["id"] for item in conversations):
        api_call(
            f"/cases/{case['id']}/conversations",
            "POST",
            {"account_id": account["id"], "remote_handle": chat_id},
        )
        say("Chat linked to the account.")

    say("")
    say("Now open Telegram from that chat and send one message with a payment detail,")
    say("for example: Pay 5000 to demo.test@okaxis or open demo-check.top")
    say("Then run:")
    say("  python scripts/telegram_test.py watch")
    return 0


def command_watch(args: argparse.Namespace) -> int:
    case_id = args.case_id
    case = None
    if case_id:
        case = api_call(f"/cases/{case_id}")
    else:
        case = _live_case()
    if not case:
        say("No live test case yet. Run link first.")
        return 2
    say(f"Watching {case['reference']} for {args.seconds} seconds. Ctrl+C stops early.")
    seen: set[str] = set()
    inbound = 0
    outbound = 0
    deadline = time.time() + args.seconds
    try:
        while time.time() < deadline:
            conversations = api_call(f"/cases/{case['id']}/conversations") or []
            for conversation in conversations:
                if conversation["platform"] != "telegram":
                    continue
                full = api_call(f"/conversations/{conversation['id']}") or {}
                for message in full.get("messages") or []:
                    if message["id"] in seen:
                        continue
                    seen.add(message["id"])
                    who = {
                        "suspect": "SUSPECT",
                        "ai": "DECOY",
                        "officer": "OFFICER",
                    }.get(message["author_role"], message["author_role"].upper())
                    say(f"{who:8} {message['raw_text']}")
                    if message["direction"] == "inbound":
                        inbound += 1
                    else:
                        outbound += 1
            if inbound and outbound:
                say("")
                say("The live path works: the suspect message is stored and the decoy replied.")
                return 0
            time.sleep(3)
    except KeyboardInterrupt:
        say("")
    say("")
    if not inbound:
        say("No suspect message arrived.")
        say("Check that you sent it from the linked chat, and that the bot reader is on:")
        say("press Check Telegram on the Cases screen.")
        return 1
    if not outbound:
        say("The suspect message is stored, but no reply was sent.")
        say("The scope must be approved and the account must allow sending.")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One live Telegram test for TrapLine.")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="check the bot token with getMe")
    check.set_defaults(func=command_check)

    link = sub.add_parser("link", help="link a Telegram chat id to a case")
    link.add_argument("--chat-id", required=True, help="the chat id the bot sees, for example 123456789")
    link.set_defaults(func=command_link)

    watch = sub.add_parser("watch", help="print the live chat as it arrives")
    watch.add_argument("--case-id", default="", help="case id; default is the live test case")
    watch.add_argument("--seconds", type=int, default=120, help="how long to wait (default 120)")
    watch.set_defaults(func=command_watch)

    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
