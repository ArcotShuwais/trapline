"""Local screenshots of the TrapLine dashboard. Runs chromium inside the VM.

Usage: python scripts/shots.py   (with the app running and the seed loaded)
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
API = "http://127.0.0.1:8000/api"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def case_ids() -> dict[str, str]:
    with urllib.request.urlopen(f"{API}/cases", timeout=20) as response:
        cases = json.loads(response.read().decode())
    return {item["reference"]: item["id"] for item in cases}


def main() -> None:
    ids = case_ids()
    main_case = ids["TN-CYB-2026-0142"]
    cluster_case = ids["TN-CYB-2026-0151"]

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1160, "height": 760}, device_scale_factor=1)

        def shot(name: str) -> None:
            page.wait_for_timeout(800)
            page.screenshot(path=str(OUT / name))
            print("saved", name)

        page.goto(f"{BASE}/#/cases", wait_until="networkidle")
        page.wait_for_selector("table.tbl", timeout=15000)
        shot("01-cases.png")

        page.goto(f"{BASE}/#/case/{main_case}", wait_until="networkidle")
        page.wait_for_selector(".msg-text", timeout=15000)
        shot("02-case-detail.png")

        page.goto(f"{BASE}/#/case/{main_case}/monitor", wait_until="networkidle")
        page.wait_for_selector(".loop-cell", timeout=15000)
        shot("03-monitor.png")

        page.goto(f"{BASE}/#/case/{main_case}/graph", wait_until="networkidle")
        page.wait_for_selector("svg .edge-hit", timeout=15000)
        shot("04-graph.png")

        # Select one link from the list so the reason panel is visible in the picture.
        page.locator("table.tbl tbody tr").first.click()
        page.wait_for_timeout(700)
        shot("05-graph-selected.png")

        page.goto(f"{BASE}/#/case/{main_case}/exports", wait_until="networkidle")
        for label in ("PDF case file", "CSV evidence list", "XLSX workbook"):
            page.get_by_role("button", name=label).click()
            page.wait_for_timeout(1500)
        page.wait_for_selector("table.tbl tbody tr", timeout=15000)
        page.get_by_role("button", name="Verify").first.click()
        page.wait_for_timeout(1200)
        shot("06-exports.png")

        page.goto(f"{BASE}/#/case/{main_case}/web", wait_until="networkidle")
        page.wait_for_selector("#wa-url", timeout=15000)
        page.wait_for_timeout(1200)
        page.get_by_role("button", name="SHOP A - ENQUIRY FORM").click()
        page.get_by_role("button", name="Start a run").click()
        page.wait_for_function(
            "() => document.body.innerText.includes('The seller answered.')"
            " || document.body.innerText.includes('The run stopped.')",
            timeout=45000,
        )
        shot("07-web-agent.png")

        # The seeded cluster, from the second case: two accounts, one exact match.
        page.goto(f"{BASE}/#/case/{cluster_case}/graph", wait_until="networkidle")
        page.wait_for_selector("svg .edge-hit", timeout=15000)
        page.locator("table.tbl tbody tr").first.click()
        page.wait_for_timeout(700)
        shot("08-seeded-cluster.png")

        browser.close()
        print("done")


if __name__ == "__main__":
    main()
