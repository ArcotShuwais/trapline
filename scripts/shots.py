"""Local screenshots of the TrapLine dashboard. Runs chromium inside the VM."""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def main(case_id: str) -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)

        def shot(name: str) -> None:
            page.wait_for_timeout(700)
            page.screenshot(path=str(OUT / name))
            print("saved", name)

        page.goto(f"{BASE}/#/cases", wait_until="networkidle")
        page.wait_for_selector("table.tbl", timeout=15000)
        shot("01-cases.png")

        page.goto(f"{BASE}/#/case/{case_id}", wait_until="networkidle")
        page.wait_for_selector(".msg-text", timeout=15000)
        shot("02-case-detail.png")

        page.goto(f"{BASE}/#/case/{case_id}/monitor", wait_until="networkidle")
        page.wait_for_selector(".loop-cell", timeout=15000)
        shot("03-monitor.png")

        page.goto(f"{BASE}/#/case/{case_id}/graph", wait_until="networkidle")
        page.wait_for_selector("svg .edge-hit", timeout=15000)
        shot("04-graph.png")

        # Select one link from the list so the reason panel is visible in the picture.
        page.locator("table.tbl tbody tr").first.click()
        page.wait_for_timeout(500)
        shot("05-graph-selected.png")

        page.goto(f"{BASE}/#/case/{case_id}/exports", wait_until="networkidle")
        page.wait_for_selector("table.tbl", timeout=15000)
        verify = page.get_by_role("button", name="Verify").first
        verify.click()
        page.wait_for_timeout(900)
        shot("06-exports.png")

        browser.close()
        print("done")


if __name__ == "__main__":
    main(sys.argv[1])
