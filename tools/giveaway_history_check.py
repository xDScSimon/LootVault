"""Drive the private Giveaway workflow through the browser."""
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


def main():
    with tempfile.TemporaryDirectory() as data:
        password = secrets.token_urlsafe(24)
        os.environ.update(LOOTVAULT_DATA=data, LOOTVAULT_PASSWORD=password)
        server = DesktopServer(port=18764)
        server.start()
        try:
            with sync_playwright() as pw:
                executable = (
                    os.environ.get("LOOTVAULT_CHROMIUM")
                    or shutil.which("google-chrome") or shutil.which("chromium")
                )
                browser = pw.chromium.launch(executable_path=executable)
                page = browser.new_page(viewport={"width": 390, "height": 844})
                base = "http://127.0.0.1:18764"
                page.goto(base)
                page.fill("#pw", password)
                with page.expect_response(lambda response: response.url.endswith("/login") and response.request.method == "POST"):
                    page.click("#f button")
                expect(page.locator("#navGiveaways")).to_be_visible()
                item = page.request.post(base + "/api/items", data={
                    "name": "LootVault-Testbecher", "month": "2026-10",
                    "qty": 2, "inventory_group": "Giveaway",
                }).json()
                assert item["id"] > 0
                page.reload()
                page.click("#navGiveaways")
                expect(page.locator("#giveawayPanel")).to_be_visible()
                expect(page.locator("#giveawayAvailable")).to_contain_text("Box 2026-10 · 2 Stück")
                page.locator("#giveawayAvailable").get_by_role("button", name="Position reservieren").click()
                expect(page.locator("#giveawayReserved")).to_contain_text("LootVault-Testbecher")
                expect(page.locator("#giveawayAvailable")).to_contain_text("Keine freie Position")
                page.once("dialog", lambda dialog: dialog.dismiss())
                page.get_by_role("button", name="Als verschickt markieren").click()
                expect(page.locator("#giveawayReserved")).to_contain_text("LootVault-Testbecher")
                page.once("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="Als verschickt markieren").click()
                expect(page.locator("#giveawaySent")).to_contain_text("Box 2026-10 · 2 Stück")
                expect(page.locator("#giveawayReserved")).to_contain_text("Noch keine Position reserviert")
                page.reload()
                page.click("#navGiveaways")
                expect(page.locator("#giveawaySent")).to_contain_text("LootVault-Testbecher")
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                browser.close()
        finally:
            server.stop()


if __name__ == "__main__":
    main()
