"""Browser regression check for Box-Rückblick against a temporary LootVault."""

import os
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desktop_server import DesktopServer

BASE = "http://127.0.0.1:8765"


def check_box_review(page, password):
    page.goto(BASE)
    page.fill("#pw", password)
    page.click("#f button")
    page.click("#navBoxes")
    expect(page.locator("#pageTitle")).to_have_text("Box-Rückblick")
    expect(page.locator("#boxReviewMonth")).to_be_disabled()
    expect(page.locator("#boxReviewEmpty")).to_contain_text("Noch keine Boxen")

    for item in [
        {"name": "Figur <Box>", "month": "2026-10", "qty": 2, "price": 7.50},
        {"name": "Giveaway ohne Preis", "month": "2026-10", "inventory_group": "Giveaway"},
        {"name": "Nicht mehr da", "month": "2026-10", "inventory_group": "Nicht mehr vorhanden", "price": 0},
        {"name": "Andere Box", "month": "2026-11", "price": 20},
        {"name": "Nur Wunschliste", "month": "2026-12", "inventory_group": "Wunschliste"},
    ]:
        response = page.request.post(BASE + "/api/items", data=item)
        assert response.ok, response.text()

    page.reload()
    page.click("#navBoxes")
    months = page.locator("#boxReviewMonth")
    expect(months).to_have_value("2026-11")
    expect(months.locator("option")).to_have_count(2)
    expect(page.locator("#boxReviewItems li")).to_have_count(1)
    months.select_option("2026-10")
    expect(page.locator("#boxReviewItems li")).to_have_count(3)

    summary = page.locator("#boxReviewSummary")
    group = page.locator("#boxReviewGroup")
    missing = page.locator("#boxReviewMissing")
    expect(summary).to_contain_text("4 Stück")
    expect(summary.get_by_text("Herkunft offen", exact=True).locator("..")).to_contain_text("15,00")
    expect(page.locator("#boxReviewGroups")).to_contain_text("Giveaway: 1 Stück")
    group.select_option("Nicht mehr vorhanden")
    expect(page.locator("#boxReviewItems li")).to_have_count(1)
    expect(page.locator("#boxReviewItems")).to_contain_text("0,00")
    group.select_option("")
    missing.check()
    expect(page.locator("#boxReviewItems li")).to_have_count(1)
    expect(page.locator("#boxReviewItems")).to_contain_text("Giveaway ohne Preis")
    missing.uncheck()

    basis = page.get_by_label("Preis-Herkunft: Figur <Box>", exact=True)
    expect(basis).to_have_value("unknown")
    with page.expect_response(lambda response: response.request.method == "PATCH" and "/price-basis" in response.url) as patch:
        basis.select_option("estimate")
    assert patch.value.ok, patch.value.text()
    expect(page.locator("#boxReviewStatus")).to_contain_text("gespeichert")
    expect(summary.get_by_text("Schätzung", exact=True).locator("..")).to_contain_text("15,00")
    expect(summary.get_by_text("Herkunft offen", exact=True).locator("..")).to_contain_text("0,00")

    page.reload()
    page.click("#navBoxes")
    months.select_option("2026-10")
    expect(basis).to_have_value("estimate")
    basis.select_option("confirmed")
    expect(summary.get_by_text("Bestätigt", exact=True).locator("..")).to_contain_text("15,00")
    # Catalog text in buttons must not be interpreted as HTML.
    page.get_by_role("button", name="Figur <Box>", exact=True).click()
    expect(page.locator("#detailDialog")).to_be_visible()
    page.keyboard.press("Escape")
    assert not page.locator("#detailDialog").is_visible()
    page.set_viewport_size({"width": 320, "height": 780})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def main():
    with tempfile.TemporaryDirectory() as data:
        password = secrets.token_urlsafe(24)
        os.environ.update(LOOTVAULT_DATA=data, LOOTVAULT_PASSWORD=password)
        server = DesktopServer()
        server.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=os.environ.get("LOOTVAULT_TEST_CHROME")
                    or shutil.which("google-chrome") or shutil.which("chromium")
                )
                page = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
                check_box_review(page, password)
                browser.close()
        finally:
            server.stop()


if __name__ == "__main__":
    main()
