"""Browsing agent. Opens one seller page in a headless browser and tries to talk.

Rules:
  - generic discovery only: chat openers by role and label, forms by input plus
    submit, mailto and tel links. No rule is written for a named shop.
  - a CAPTCHA, a login wall, no contact route, or a timeout stops the run with a
    plain sentence. TrapLine never tries to defeat a CAPTCHA.
  - TrapLine never opens a link the seller sends. It records the link as evidence.
  - a hard step cap and a page timeout are always set, so a demo can never hang.
  - the agent is off unless TRAPLINE_WEB_AGENT=1.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import threading
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..blocklist import check_url
from ..config import Settings
from ..enums import HOOK, KIND_URL
from ..models import Account, AuditEvent, Case, Conversation, Indicator, Message
from ..timeutil import to_utc_str, utcnow
from .extraction import extract

# Playwright turns these into JavaScript patterns: letters only, no inline flags.
CHAT_OPENER_RE = re.compile(r"\b(chat|message|whatsapp|enquir|talk to|contact seller|ask)\b", re.IGNORECASE)
SEND_RE = re.compile(r"\b(send|submit|start|continue|go)\b", re.IGNORECASE)
CAPTCHA_MARKERS = ("captcha", "recaptcha", "hcaptcha", "not a robot", "verify you are human")
LOGIN_MARKERS = ("password", "sign in", "log in", "login")

DECOY_NAME = "Ravi Kumar"
DECOY_CONTACT = "decoy.test@example.com"

REASON_OFF = (
    "The web agent is off. Turn it on with TRAPLINE_WEB_AGENT=1, then start ./scripts/dev.sh "
    "again. The rest of the demo does not need a browser."
)
REASON_CAPTCHA = (
    "The page shows a CAPTCHA. TrapLine does not solve CAPTCHAs, so it stopped. "
    "A person must look at this shop."
)
REASON_LOGIN = (
    "The page asks for a login. TrapLine has no account on this shop, so it stopped. "
    "A person must look at this shop."
)
REASON_NO_ROUTE = (
    "No way to contact the seller was found on this page: no chat button, no form, "
    "and no email or phone link. TrapLine stopped."
)
REASON_LINK_ONLY = (
    "The page only gives an email or phone link. TrapLine does not send email and does not call, "
    "so it stopped with the contact saved as evidence."
)


def _reason_timeout(seconds: float) -> str:
    return f"The page did not answer in {int(seconds)} seconds. TrapLine stopped and saved nothing more."


@dataclass
class WebStep:
    number: int
    action: str
    detail: str
    at: str = field(default_factory=lambda: to_utc_str(utcnow()))

    def to_dict(self) -> dict:
        return {"number": self.number, "action": self.action, "detail": self.detail, "at": self.at}


@dataclass
class WebRun:
    id: str
    case_id: str
    url: str
    status: str = "running"  # running | replied | halted
    reason: str = ""
    steps: list[WebStep] = field(default_factory=list)
    indicators: list[dict] = field(default_factory=list)
    conversation_id: str = ""
    started_at: str = field(default_factory=lambda: to_utc_str(utcnow()))
    finished_at: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "case_id": self.case_id,
            "url": self.url,
            "status": self.status,
            "reason": self.reason,
            "steps": [step.to_dict() for step in self.steps],
            "indicators": self.indicators,
            "conversation_id": self.conversation_id,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "step_count": len(self.steps),
        }


class RunStore:
    """Runs live in memory, so the panel can poll them while they work."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, WebRun] = {}
        self._order: list[str] = []

    def new(self, case_id: str, url: str) -> WebRun:
        run = WebRun(id=uuid.uuid4().hex[:12], case_id=case_id, url=url)
        with self._lock:
            self._runs[run.id] = run
            self._order.append(run.id)
            if len(self._order) > 40:
                self._runs.pop(self._order.pop(0), None)
        return run

    def get(self, run_id: str) -> WebRun | None:
        with self._lock:
            return self._runs.get(run_id)

    def latest(self, case_id: str) -> WebRun | None:
        with self._lock:
            for run_id in reversed(self._order):
                run = self._runs.get(run_id)
                if run is not None and run.case_id == case_id:
                    return run
        return None

    def reset(self) -> None:  # tests only
        with self._lock:
            self._runs.clear()
            self._order.clear()


RUNS = RunStore()


def add_step(run: WebRun | None, action: str, detail: str) -> None:
    if run is None:
        return
    run.steps.append(WebStep(number=len(run.steps) + 1, action=action, detail=detail))


def web_agent_status(settings: Settings) -> dict:
    ready = True
    detail = "Headless browser library found."
    try:  # no browser launch here: this must be cheap and must never hang
        import playwright.sync_api  # noqa: F401
    except Exception:
        ready = False
        detail = "The headless browser library is not installed on this machine."
    return {
        "enabled": settings.web_agent_enabled,
        "max_steps": settings.web_agent_max_steps,
        "page_timeout_seconds": settings.web_agent_page_timeout,
        "browser_ready": ready,
        "browser_detail": detail,
        "notice": (
            "Off by default. Turn it on with TRAPLINE_WEB_AGENT=1. TrapLine never solves a CAPTCHA, "
            "never logs in, and never opens a link the seller sends."
        ),
    }


# ------------------------------------------------------------------ evidence


def _indicator_rows(text: str, page_url: str) -> list[dict]:
    rows = []
    for hit in extract(text):
        rows.append(
            {
                "kind": hit.kind,
                "value": hit.value,
                "normalized": hit.normalized,
                "tag": hit.tag,
                "source_quote": hit.source_quote or page_url,
            }
        )
    return rows


def _store_indicators(
    db: Session,
    settings: Settings,
    case: Case,
    conversation: Conversation,
    message: Message | None,
    rows: list[dict],
) -> list[dict]:
    stored: list[dict] = []
    for row in rows:
        status, source, checked = "not_checked", "", None
        if row["kind"] == KIND_URL:
            result = check_url(row["normalized"], settings)
            status, source, checked = result.status, result.source, utcnow()
        indicator = Indicator(
            case_id=case.id,
            conversation_id=conversation.id,
            message_id=message.id if message is not None else None,
            kind=row["kind"],
            value=row["value"],
            normalized=row["normalized"],
            tag=row["tag"],
            source_quote=row["source_quote"],
            blocklist_status=status,
            blocklist_source=source,
            checked_at=checked,
        )
        db.add(indicator)
        db.flush()
        stored.append(
            {
                "id": indicator.id,
                "kind": indicator.kind,
                "value": indicator.value,
                "tag": indicator.tag,
                "blocklist_status": indicator.blocklist_status,
            }
        )
    return stored


def _web_conversation(db: Session, case_id: str, host: str) -> tuple[Case, Conversation]:
    case = db.get(Case, case_id)
    if case is None:
        raise ValueError("Case not found.")
    conversation = db.scalar(
        select(Conversation).where(Conversation.case_id == case_id, Conversation.platform == "web")
    )
    if conversation is None:
        account = Account(
            case_id=case_id,
            platform="web",
            handle=host,
            display_name=f"Test shop {host}",
            role="suspect_account",
            outbound_allowed=True,
            connector_status="web_agent",
            notes="Opened by the browsing agent. Synthetic test shop.",
        )
        db.add(account)
        db.flush()
        conversation = Conversation(
            case_id=case_id,
            account_id=account.id,
            platform="web",
            remote_handle=host,
        )
        db.add(conversation)
        db.commit()
    return case, conversation


def _record_message(
    db: Session,
    case: Case,
    conversation: Conversation,
    direction: str,
    role: str,
    text: str,
) -> Message:
    message = Message(
        case_id=case.id,
        conversation_id=conversation.id,
        direction=direction,
        author_role=role,
        raw_text=text,
        state_at=conversation.state or HOOK,
        turn_index=conversation.turn_count,
    )
    db.add(message)
    conversation.updated_at = utcnow()
    db.commit()
    db.refresh(message)
    return message


# ------------------------------------------------------------------ run


def halt(
    db: Session | None,
    run: WebRun | None,
    reason: str,
    page_text: str = "",
    page_url: str = "",
    case_id: str = "",
    settings: Settings | None = None,
    host: str = "",
) -> None:
    add_step(run, "halt", reason)
    if run is not None:
        run.status = "halted"
        run.reason = reason
        run.finished_at = to_utc_str(utcnow())
    if db is not None and settings is not None and page_text:
        try:
            case, conversation = _web_conversation(db, case_id, host)
            rows = _indicator_rows(page_text, page_url)
            found = _store_indicators(db, settings, case, conversation, None, rows)
            if run is not None:
                run.indicators = found
                run.conversation_id = conversation.id
            db.add(
                AuditEvent(
                    case_id=case.id,
                    actor="web_agent",
                    action="halted",
                    detail={"reason": reason, "url": page_url},
                )
            )
            db.commit()
        except Exception:
            db.rollback()


def _fill_form(page, opener: str) -> tuple[bool, str]:
    """Fill the first form that has a text box, then submit it. Generic only."""
    forms = page.locator("form")
    for index in range(min(forms.count(), 5)):
        form = forms.nth(index)
        boxes = form.locator("textarea, input[type=text], input[type=email], input[type=tel]")
        if boxes.count() == 0:
            continue
        for box_index in range(boxes.count()):
            box = boxes.nth(box_index)
            try:
                label = " ".join(
                    filter(
                        None,
                        [
                            box.get_attribute("name") or "",
                            box.get_attribute("id") or "",
                            box.get_attribute("placeholder") or "",
                            box.get_attribute("type") or "",
                        ],
                    )
                ).lower()
            except Exception:
                label = ""
            if "name" in label:
                value = DECOY_NAME
            elif any(word in label for word in ("mail", "contact", "phone", "mobile", "number")):
                value = DECOY_CONTACT
            elif box.evaluate("el => el.tagName.toLowerCase()") == "textarea":
                value = opener
            elif any(word in label for word in ("message", "text", "comment", "enquiry", "query")):
                value = opener
            else:
                value = DECOY_CONTACT
            box.fill(value)
        submit = form.locator("button[type=submit], input[type=submit], button")
        if submit.count() == 0:
            continue
        before = page.inner_text("body")
        submit.first.click()
        return True, before
    return False, ""


def _click_chat_and_send(page, opener: str) -> tuple[bool, str]:
    """Open a chat widget by role and label, type the opener, press send.

    Returns the page text as it was just before the send, so the answer can be told
    apart from the widget simply opening.
    """
    for role in ("button", "link"):
        openers = page.get_by_role(role, name=CHAT_OPENER_RE)
        if openers.count() == 0:
            continue
        try:
            openers.first.click(timeout=4000)
        except Exception:
            continue
        page.wait_for_timeout(400)
        boxes = page.locator("textarea, input[type=text]")
        if boxes.count() == 0:
            continue
        box = boxes.last
        box.fill(opener)
        before = page.inner_text("body")
        senders = page.get_by_role("button", name=SEND_RE)
        if senders.count() > 0:
            senders.last.click()
        else:
            box.press("Enter")
        return True, before
    return False, ""


def run_web_agent(
    db: Session,
    settings: Settings,
    case_id: str,
    url: str,
    opener: str,
    run: WebRun | None = None,
) -> WebRun:
    """Run one visit. Always returns the run, halted with a plain reason on any stop."""
    run = run or RUNS.new(case_id, url)
    host = re.sub(r"^https?://", "", url).split("/")[0]

    if not settings.web_agent_enabled:
        halt(db, run, REASON_OFF)
        return run

    try:
        from playwright.sync_api import sync_playwright
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
    except Exception:
        halt(db, run, "The headless browser library is not installed on this machine. TrapLine stopped.")
        return run

    timeout_ms = int(settings.web_agent_page_timeout * 1000)
    max_steps = max(1, int(settings.web_agent_max_steps))
    page_text = ""

    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(headless=True)
        except Exception:
            halt(db, run, "The headless browser could not start on this machine. TrapLine stopped.")
            return run
        try:
            page = browser.new_page(viewport={"width": 1100, "height": 800})
            page.set_default_timeout(timeout_ms)
            add_step(run, "open", url)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            except PlaywrightTimeout:
                halt(db, run, _reason_timeout(settings.web_agent_page_timeout))
                return run
            except Exception as exc:
                halt(db, run, f"The page could not be opened ({type(exc).__name__}). TrapLine stopped.")
                return run

            page_text = page.inner_text("body")[:6000]
            add_step(run, "read", f"{len(page_text)} characters of page text")

            lowered = page_text.lower()
            if any(marker in lowered for marker in CAPTCHA_MARKERS) or (
                page.locator("[class*=captcha], [id*=captcha], .g-recaptcha").count() > 0
            ):
                halt(db, run, REASON_CAPTCHA, page_text, url, case_id, settings, host)
                return run

            if page.locator('input[type="password"]').count() > 0 or (
                "sign in" in lowered and "password" in lowered
            ):
                halt(db, run, REASON_LOGIN, page_text, url, case_id, settings, host)
                return run

            if len(run.steps) >= max_steps:
                halt(
                    db,
                    run,
                    f"The step limit is reached ({max_steps} steps). TrapLine stopped.",
                    page_text,
                    url,
                    case_id,
                    settings,
                    host,
                )
                return run

            before = page_text
            sent_with = ""
            chat_sent, chat_before = _click_chat_and_send(page, opener)
            if chat_sent:
                sent_with = "chat"
                before = chat_before
                add_step(run, "chat", "Opened the chat widget and sent the opener.")
            else:
                form_sent, form_before = _fill_form(page, opener)
                if form_sent:
                    sent_with = "form"
                    before = form_before
                    add_step(run, "form", "Filled the enquiry form and pressed send.")
            if not sent_with:
                links = page.locator('a[href^="mailto:"], a[href^="tel:"]')
                if links.count() > 0:
                    hrefs = [links.nth(i).get_attribute("href") or "" for i in range(min(links.count(), 5))]
                    halt(
                        db,
                        run,
                        REASON_LINK_ONLY + " Contact: " + ", ".join(hrefs),
                        page_text,
                        url,
                        case_id,
                        settings,
                        host,
                    )
                else:
                    halt(db, run, REASON_NO_ROUTE, page_text, url, case_id, settings, host)
                return run

            # Read the answer. Bounded: never more than a few seconds of waiting.
            reply = ""
            for _ in range(25):
                page.wait_for_timeout(200)
                after = page.inner_text("body")
                if after != before:
                    reply = after[len(before):] if after.startswith(before) else after
                    break
            reply = " ".join(reply.split())[:800]
            if not reply:
                halt(
                    db,
                    run,
                    "The message was sent, but no answer came back in time. TrapLine stopped.",
                    page_text,
                    url,
                    case_id,
                    settings,
                    host,
                )
                return run
            add_step(run, "reply", f"A reply was read through the {sent_with}. Links in it are not opened.")

            case, conversation = _web_conversation(db, case_id, host)
            outbound = _record_message(db, case, conversation, "outbound", "ai", opener)
            inbound = _record_message(db, case, conversation, "inbound", "suspect", reply)

            rows = _indicator_rows(reply, url)
            reply_urls = [row["value"] for row in rows if row["kind"] == KIND_URL]
            if reply_urls:
                add_step(run, "hold", "Recorded link(s) without opening: " + ", ".join(reply_urls[:3]))
            page_rows = _indicator_rows(page_text, url)
            combined: list[dict] = []
            seen: set[tuple[str, str]] = set()
            for row in rows + page_rows:
                key = (row["kind"], row["normalized"])
                if key in seen:
                    continue
                seen.add(key)
                combined.append(row)
            stored = _store_indicators(db, settings, case, conversation, inbound, combined)
            conversation.turn_count = (conversation.turn_count or 0) + 1
            conversation.updated_at = utcnow()
            db.add(
                AuditEvent(
                    case_id=case.id,
                    actor="web_agent",
                    action="reply_read",
                    detail={"url": url, "steps": len(run.steps), "outbound_id": outbound.id},
                )
            )
            db.commit()

            if run is not None:
                run.indicators = stored
                run.conversation_id = conversation.id
                run.status = "replied"
                run.reason = ""
                run.finished_at = to_utc_str(utcnow())
            return run
        finally:
            browser.close()


def start_run(settings: Settings, case_id: str, url: str, opener: str) -> WebRun:
    """Start a run in a thread and return at once, so the panel can watch the steps."""
    run = RUNS.new(case_id, url)

    def worker() -> None:
        from ..db import session

        db = session()
        try:
            run_web_agent(db, settings, case_id, url, opener, run)
        except Exception as exc:  # never leave a run stuck in "running"
            add_step(run, "halt", f"The run stopped because of an error ({type(exc).__name__}).")
            run.status = "halted"
            run.reason = "The run stopped because of an unexpected error. Nothing more was done."
            run.finished_at = to_utc_str(utcnow())
        finally:
            db.close()

    threading.Thread(target=worker, name="web-agent", daemon=True).start()
    return run
