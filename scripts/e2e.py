"""Full click-through of the TrapLine dashboard, in a real headless browser.

Run it against a running app with seeded data:

    TRAPLINE_DATA_DIR=... python scripts/e2e.py

It prints one PASS or FAIL line per check and exits non-zero if anything fails.
Every route is opened with a hard reload, so each screen starts from a clean mount.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

DASH = os.environ.get("TRAPLINE_DASH", "http://127.0.0.1:3000")
API = os.environ.get("TRAPLINE_API", "http://127.0.0.1:8000")
DATA = Path(os.environ.get("TRAPLINE_DATA_DIR", "data"))

results: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    results.append((name, bool(condition), detail))
    print(("PASS  " if condition else "FAIL  ") + name + (f"  [{detail}]" if detail else ""))


def api_get(path: str):
    with urllib.request.urlopen(f"{API}/api{path}", timeout=30) as response:
        return json.loads(response.read().decode())


def api_get_optional(path: str):
    try:
        return api_get(path)
    except urllib.error.HTTPError:
        return None


def run_id(payload) -> str | None:
    run = (payload or {}).get("run") or {}
    return run.get("id")


def main() -> int:
    cases = api_get("/cases")
    by_ref = {item["reference"]: item for item in cases}
    cluster_case = by_ref.get("TN-CYB-2026-0142", {})
    stop_case = by_ref.get("TN-CYB-2026-0157", {})
    check("seed produced three cases", len(cases) >= 3, f"{len(cases)} cases")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(20000)

        def open_route(path: str, marker: str | None = None) -> None:
            page.goto(f"{DASH}/#{path}")
            page.reload(wait_until="networkidle")
            if marker:
                page.wait_for_selector(f"text={marker}", timeout=20000)

        # ---------------- cases screen ----------------
        open_route("/cases", "Cases")
        page.wait_for_selector("table.tbl")
        check("cases table lists the seed", page.locator("table.tbl tbody tr").count() >= 3)

        # ---------------- create a case ----------------
        page.get_by_role("button", name="New case").first.click()
        page.fill("#nc-cat", "cheating case")
        page.fill("#nc-prof", "Synthetic walk-through case created by the bug pass.")
        page.get_by_role("button", name="Open this case").click()
        page.wait_for_selector(".banner.amber", timeout=20000)
        check("new case opens on its detail screen", "TN-CYB-" in page.inner_text(".topbar"))
        check(
            "new case shows the amber scope gate",
            "Replies are blocked until you approve the scope" in page.inner_text("body"),
        )

        # ---------------- approve the scope ----------------
        page.get_by_role("button", name="Approve", exact=True).click()
        page.get_by_role("button", name="Approve this scope").click()
        page.wait_for_selector(".banner.cyan", timeout=20000)
        check("scope approval clears the gate", "Scope approved" in page.inner_text(".banner.cyan"))

        # ---------------- officer controls on the seeded cluster case ----------------
        open_route(f"/case/{cluster_case['id']}", cluster_case["reference"])
        page.wait_for_selector("#suspect-msg")
        page.get_by_role("button", name="Pause", exact=True).click()
        page.wait_for_timeout(900)
        check("pause button reports the new state", "paused" in page.inner_text("body").lower())
        page.get_by_role("button", name="Resume", exact=True).click()
        page.wait_for_timeout(600)
        page.get_by_role("button", name="Take over", exact=True).click()
        page.wait_for_timeout(900)
        check("take over reveals the officer input", page.locator("#officer-msg").count() == 1)
        page.fill("#officer-msg", "Officer here. Please send the account name too.")
        page.get_by_role("button", name="Send", exact=True).click()
        page.wait_for_timeout(900)
        check("officer message is accepted", "saved in the case file" in page.inner_text("body"))

        # A suspect turn through the demo box, after switching back to AI control.
        page.get_by_role("button", name="Resume", exact=True).click()
        page.wait_for_timeout(700)
        page.fill("#suspect-msg", "Send 5000 to bugpass.check@okaxis and try http://bugpass-check.top")
        page.get_by_role("button", name="Add message", exact=True).click()
        page.wait_for_timeout(1400)
        check("demo suspect turn is stored", "AI reply ready" in page.inner_text("body"))
        check("new evidence chip appears with a tag", page.locator(".chip").count() > 0)

        # ---------------- stop, on the third case ----------------
        open_route(f"/case/{stop_case['id']}", stop_case["reference"])
        page.wait_for_selector("#suspect-msg")
        page.wait_for_timeout(600)
        page.get_by_role("button", name="Stop for good").click()
        page.wait_for_timeout(1500)
        conversations = api_get(f"/cases/{stop_case['id']}/conversations")
        statuses = [item["status"] for item in conversations]
        check("stop for good is accepted", "stopped" in statuses, str(statuses))
        check("the screen shows the stopped state", "opped" in page.inner_text("body"))

        # ---------------- monitor ----------------
        open_route(f"/case/{cluster_case['id']}/monitor")
        page.wait_for_selector(".loop-cell")
        check("monitor shows five stages", page.locator(".loop-cell").count() == 5)
        page.wait_for_selector(".msg", timeout=20000)
        check("monitor shows the live chat", page.locator(".msg").count() >= 1)

        # ---------------- graph ----------------
        open_route(f"/case/{cluster_case['id']}/graph")
        page.wait_for_selector("svg .edge-hit")
        page.wait_for_timeout(900)
        rows = page.locator("table.tbl tbody tr")
        check("graph lists at least two links", rows.count() >= 2, f"{rows.count()} rows")
        selected_panel = page.locator(".panel").nth(1)
        rows.first.click()
        selected_ok = False
        try:
            page.wait_for_selector("text=Why the link exists", timeout=10000)
            selected_ok = True
        except Exception:
            pass
        panel_text = selected_panel.inner_text()
        check("clicking a link row shows its reason and strength", selected_ok and "Strength" in panel_text)
        lowered = panel_text.lower()
        check("the selected line names the shared identifier", "shared:" in lowered or "no shared identifier" in lowered)
        check("the identity warning is always shown", "Not proof of the same person" in page.inner_text("body"))
        check("the campaign group panel is filled", "CAMPAIGN GROUP" in page.inner_text("body").upper())

        # The demo clicks the line on the map, so prove that works too.
        rows.first.click()
        page.wait_for_timeout(500)
        check("a second click clears the selection", "Why the link exists" not in selected_panel.inner_text())
        point = page.evaluate(
            """() => {
                const el = document.querySelector('svg .edge-hit');
                const total = el.getTotalLength();
                const m = el.getScreenCTM();
                for (const t of [0.5, 0.4, 0.6, 0.3, 0.7, 0.25, 0.75, 0.15, 0.85]) {
                    const pt = el.getPointAtLength(total * t);
                    const x = pt.x * m.a + pt.y * m.c + m.e;
                    const y = pt.x * m.b + pt.y * m.d + m.f;
                    const hit = document.elementFromPoint(x, y);
                    if (hit && hit.classList.contains('edge-hit')) return { x, y };
                }
                return null;
            }"""
        )
        check("the map line is clickable on screen", point is not None)
        if point:
            page.mouse.click(point["x"], point["y"])
        page.wait_for_timeout(700)
        check("clicking the line on the map selects it", "Why the link exists" in selected_panel.inner_text())

        page.get_by_role("button", name="Rebuild").click()
        page.wait_for_timeout(1500)
        check("rebuild keeps the map", page.locator("svg .edge-hit").count() >= 1)

        # ---------------- exports ----------------
        open_route(f"/case/{cluster_case['id']}/exports")
        for label in ("PDF case file", "CSV evidence list", "XLSX workbook"):
            page.get_by_role("button", name=label).click()
            page.wait_for_timeout(1500)
        page.wait_for_selector("table.tbl tbody tr")
        check("three files are listed", page.locator("table.tbl tbody tr").count() >= 3)

        verify_buttons = page.get_by_role("button", name="Verify")
        for index in range(min(3, verify_buttons.count())):
            verify_buttons.nth(index).click()
            page.wait_for_timeout(800)
        passes = page.get_by_text("Pass", exact=True).count()
        check("verify shows a pass for every file", passes >= 3, f"{passes} passes")

        records = api_get(f"/cases/{cluster_case['id']}/exports")
        all_ok = True
        detail = ""
        for record in records[:3]:
            path = DATA / "exports" / record["filename"]
            if not path.exists():
                all_ok, detail = False, f"missing {record['filename']}"
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != record["file_sha256"]:
                all_ok, detail = False, f"hash mismatch {record['filename']}"
            head = path.read_bytes()[:4]
            if record["fmt"] == "pdf" and not head.startswith(b"%PDF"):
                all_ok, detail = False, "pdf magic wrong"
            if record["fmt"] == "xlsx" and not head.startswith(b"PK"):
                all_ok, detail = False, "xlsx is not a zip"
            if record["fmt"] == "csv" and b"," not in path.read_bytes()[:400]:
                all_ok, detail = False, "csv has no columns"
        check("saved files open and match their SHA-256", all_ok, detail)

        # ---------------- web agent ----------------
        open_route(f"/case/{cluster_case['id']}/web")
        page.wait_for_selector("#wa-url")
        page.wait_for_timeout(1200)
        agent_on = "Agent on" in page.inner_text("body")
        if not agent_on:
            check("web agent is off in this run (agent checks skipped)", True)
        else:
            for label, expect in (
                ("SHOP A - ENQUIRY FORM", "The seller answered."),
                ("SHOP B - CHAT WIDGET", "The seller answered."),
                ("FIXTURE - CAPTCHA", "The run stopped."),
                ("FIXTURE - LOGIN WALL", "The run stopped."),
            ):
                before = api_get_optional(f"/cases/{cluster_case['id']}/web-agent/latest")
                before_id = run_id(before)
                page.get_by_role("button", name=label).click()
                page.get_by_role("button", name="Start a run").click()
                run = None
                for _ in range(140):
                    page.wait_for_timeout(500)
                    latest = api_get_optional(f"/cases/{cluster_case['id']}/web-agent/latest") or {}
                    run = latest.get("run")
                    if run and run.get("id") != before_id and run.get("status") != "running":
                        break
                page.wait_for_timeout(900)
                text = page.inner_text("body")
                state = (run or {}).get("status", "?")
                steps = len((run or {}).get("steps", []))
                check(f"web agent on {label}: {expect}", expect in text, f"status {state}, {steps} steps")

            # no-contact fixture has no button, so use the address field.
            before = api_get_optional(f"/cases/{cluster_case['id']}/web-agent/latest")
            before_id = run_id(before)
            page.fill("#wa-url", f"{DASH}/shops/nocontact")
            page.get_by_role("button", name="Start a run").click()
            run = None
            for _ in range(140):
                page.wait_for_timeout(500)
                latest = api_get_optional(f"/cases/{cluster_case['id']}/web-agent/latest") or {}
                run = latest.get("run")
                if run and run.get("id") != before_id and run.get("status") != "running":
                    break
            page.wait_for_timeout(900)
            body_text = page.inner_text("body")
            check("web agent on the no-contact page halts with a plain sentence", "No way to contact" in body_text)
            check("every web run leaves steps on the screen", page.locator("table.tbl tbody tr").count() >= 2)

        browser.close()

    failed = [name for name, ok, _ in results if not ok]
    print("")
    print(f"{len(results) - len(failed)} passed, {len(failed)} failed")
    for name in failed:
        print("  FAILED:", name)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
