"""Check the real collection UI against an isolated, temporary Vault."""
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


def capture_item(page, name, franchise, category, price):
    page.click("#navCapture")
    page.fill("#name", name)
    page.fill("#franchise", franchise)
    page.select_option("#category", category)
    page.fill("#price", price)
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/items")) as saved:
        page.click("#save")
    assert saved.value.ok
    expect(page.locator("#save")).to_be_enabled()
    page.click("#showInventory")
    expect(page.get_by_role("button", name=name, exact=True)).to_be_visible()


def check_browser(page, password, previews):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("http://127.0.0.1:8765")
    page.locator(".login").get_by_role("link", name="Datenschutz").click()
    expect(page).to_have_url("http://127.0.0.1:8765/datenschutz")
    expect(page.get_by_role("heading", name="Datenschutz", exact=True)).to_be_visible()
    expect(page.locator(".operator-notice")).to_have_text("Beispielbetreiber <Test>")
    expect(page.locator("#pw")).to_be_hidden()
    page.get_by_role("link", name="Zur Vault").click()
    page.fill("#pw", password)
    page.click("#f button")
    expect(page.locator("#pageTitle")).to_have_text("Mein Inventar")
    expect(page.get_by_text("Dein Inventar ist leer")).to_be_visible()

    live_sync = page.get_by_role("switch", name="Live-Sync")
    expect(live_sync).to_be_checked()
    page.locator(".lv-sync-slider").click()
    expect(live_sync).not_to_be_checked()
    expect(page.locator("#syncStatus")).to_have_text("Pausiert")
    page.reload()
    expect(live_sync).not_to_be_checked()
    expect(page.locator("#syncStatus")).to_have_text("Pausiert")
    with page.expect_response(lambda r: r.url.endswith("/api/catalog")) as manual:
        page.click("#syncNow")
    assert manual.value.ok
    expect(live_sync).not_to_be_checked()
    live_sync.focus()
    with page.expect_response(lambda r: r.url.endswith("/api/revision")) as resumed:
        live_sync.press("Space")
    assert resumed.value.ok
    expect(live_sync).to_be_checked()

    capture_item(page, "Vault Boy", "Fallout", "Figur", "24.90")
    capture_item(page, "Majoras Maske", "The Legend of Zelda", "Schlüsselanhänger", "8.50")
    capture_item(page, "Nuka-Cola Becher", "Fallout", "Tasse", "12.90")

    entry = page.locator(".entry").filter(has=page.get_by_role("button", name="Nuka-Cola Becher", exact=True))
    with page.expect_response(lambda r: r.request.method == "PATCH" and r.url.endswith("/group")) as changed:
        entry.locator("select").select_option("Giveaway")
    assert changed.value.ok
    expect(page.locator("#showGiveaways b")).to_have_text("1")
    page.screenshot(path=previews / "inventar-desktop.png")
    page.click("#showGiveaways")
    expect(page.locator(".entry")).to_have_count(1)
    page.get_by_role("button", name="Nuka-Cola Becher", exact=True).click()
    expect(page.locator("#detailDialog")).to_be_visible()
    expect(page.locator("#detailTitle")).to_have_text("Nuka-Cola Becher")
    page.click("#detailClose")
    page.click("#galleryMode")
    expect(page.locator("#list")).to_have_class("gallery")
    page.click("#obsSetup")
    expect(page.locator("#obsDialog")).to_be_visible()
    page.click("#obsClose")
    page.click("#settingsOpen")
    page.wait_for_selector("#settingsDialog[open]")
    page.click('[data-settings="connections"]')
    expect(page.locator("#privacySettings a")).to_have_attribute("href", "/datenschutz")
    page.click('[data-settings="design"]')
    expect(page.locator("#rgbSettings")).to_be_visible()
    page.keyboard.press("Escape")

    page.set_viewport_size({"width": 390, "height": 844})
    page.click("#navOverview")
    expect(page.locator("#pageTitle")).to_have_text("Auswertung")
    page.click("#showInventory")
    page.click("#listMode")
    expect(page.locator(".entry")).to_have_count(3)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.screenshot(path=previews / "inventar-mobil.png")
    page.set_viewport_size({"width": 320, "height": 780})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert not errors, errors


def main():
    previews = ROOT / "artifacts" / "gui"
    previews.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as data:
        password = secrets.token_urlsafe(24)
        os.environ.update(LOOTVAULT_DATA=data, LOOTVAULT_PASSWORD=password)
        (Path(data) / "datenschutz-betreiber.txt").write_text("Beispielbetreiber <Test>", encoding="utf-8")
        server = DesktopServer()
        server.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=shutil.which("google-chrome"))
                page = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
                check_browser(page, password, previews)
                browser.close()
        finally:
            server.stop()


if __name__ == "__main__":
    main()
