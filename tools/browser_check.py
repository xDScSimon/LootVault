"""Check the real collection UI against an isolated, temporary Vault."""
import os
import secrets
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desktop_server import DesktopServer, local_addresses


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


def check_lan_connection(page, server, password):
    addresses = local_addresses()
    real_lan = bool(addresses)

    def response(action, *args):
        try:
            return {"ok": True, **action(*args)}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    if real_lan:
        page.expose_function("testLanStatus", lambda: response(server.network_status))
        page.expose_function("testLanEnable", lambda address: response(server.enable_network, address))
        page.expose_function("testLanDisable", lambda: response(server.change_network, ""))
    else:
        # An isolated runner can lack a bindable private interface. In that case
        # test the real UI/QR and authenticated HTTP with a simulated bridge.
        print("GUI LAN: simulated bridge (no bindable private interface)", flush=True)
        addresses = ["192.168.1.20"]
        state = {"ok": True, "addresses": addresses, "address": "", "url": "", "manual": False, "warning": ""}
        def enable(address):
            state.update(address=address, url=f"http://{address}:8765")
            return state
        def disable():
            state.update(address="", url="")
            return state
        page.expose_function("testLanStatus", lambda: state)
        page.expose_function("testLanEnable", enable)
        page.expose_function("testLanDisable", disable)
    page.evaluate("""() => {
      window.pywebview = {api: {
        lan_status: window.testLanStatus,
        lan_enable: window.testLanEnable,
        lan_disable: window.testLanDisable,
      }};
    }""")
    page.click("#obsSetup")
    expect(page.locator("#obsLanEnable")).to_be_visible()
    expect(page.locator("#obsLanEnable")).to_be_enabled()
    page.click("#obsLanEnable")
    expect(page.locator("#obsStatus")).to_contain_text("Links sind bereit", timeout=30000)
    link = page.locator("#obsLink").input_value()
    address = f"http://{addresses[0]}:8765"
    assert link.startswith(address + "/overlay/")
    target = address if real_lan else "http://127.0.0.1:8765"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(link.replace(address, target, 1), timeout=5) as reply:
        assert reply.status == 200
    # Emulate a separate phone session with a separate cookie jar.
    phone = page.context.browser.new_page()
    try:
        phone.set_viewport_size({"width": 390, "height": 844})
        phone.goto(target, timeout=10000)
        phone.fill("#pw", password)
        phone.click("#f button")
        expect(phone.locator("#pageTitle")).to_have_text("Mein Inventar")
        expect(phone.locator("#count")).to_contain_text("3 Positionen")
    finally:
        phone.close()
    page.click("#obsClose")
    page.click("#openPrivacySettings")
    expect(page.locator("#lanPhoneUrl")).to_have_value(address)
    expect(page.locator("#connectionLanLink")).to_be_visible()
    expect(page.locator("#lanPhoneQr")).to_be_visible()
    expect(page.locator("#lanPhoneQr")).to_have_js_property("complete", True)
    assert page.locator("#lanPhoneQr").evaluate("img => img.naturalWidth > 0")
    page.click("#connectionLanDisable")
    expect(page.locator("#connectionLanLink")).to_be_hidden(timeout=30000)
    if real_lan:
        assert server.network_status()["url"] == ""
    # Existing local login and backend remain available after the switch.
    expect(page.locator("#privacySettings")).to_be_visible()
    assert page.request.get("http://127.0.0.1:8765/api/catalog").ok
    page.keyboard.press("Escape")
    page.evaluate("delete window.pywebview")


def check_browser(page, password, previews, server):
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
    check_lan_connection(page, server, password)
    page.click("#settingsOpen")
    page.wait_for_selector("#settingsDialog[open]")
    page.click('[data-settings="maintenance"]')
    expect(page.locator("#updateSettings")).to_be_visible()
    page.click('[data-settings="connections"]')
    expect(page.locator("#privacySettings")).to_be_visible()
    expect(page.locator("#settings-maintenance")).to_be_hidden()
    expect(page.locator("#privacySettings a")).to_have_attribute("href", "/datenschutz")
    expect(page.locator("#privacyStatus")).to_have_text("Privatmodus aktiv")
    expect(page.locator("#connectionOrigin")).to_have_text("http://127.0.0.1:8765")
    expect(page.locator("#eanOnline")).to_be_disabled()
    page.screenshot(path=previews / "datenschutz.png")
    with page.expect_response(lambda r: r.request.method == "PUT" and r.url.endswith("/api/config")) as changed:
        page.locator("#localMode").uncheck()
    assert changed.value.ok
    expect(page.locator("#privacyStatus")).to_have_text("Online-Funktionen verfügbar")
    expect(page.locator("#eanOnline")).to_be_enabled()
    page.locator("#eanOnline").uncheck()
    expect(page.locator("#privacyFeedback")).to_have_text("Für diese Vault gespeichert.")
    expect(page.locator("#eanOnline")).not_to_be_checked()
    page.locator("#localMode").check()
    expect(page.locator("#privacyStatus")).to_have_text("Privatmodus aktiv")
    page.click("#settingsCreditsOpen")
    expect(page.locator("#creditsDialog")).to_be_visible()
    expect(page.get_by_role("heading", name="xDScSimon", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="Twitch")).to_be_visible()
    page.screenshot(path=previews / "credits.png")
    page.click("#creditsClose")
    expect(page.locator("#privacySettings")).to_be_visible()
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
    page.click("#openPrivacySettings")
    expect(page.locator("#privacySettings")).to_be_visible()
    assert page.locator("#settingsDialog").evaluate("panel => panel.scrollWidth <= panel.clientWidth")
    page.keyboard.press("Escape")

    for index in range(25):
        response = page.request.post("http://127.0.0.1:8765/api/items", data={"name": f"Testartikel {index:02}", "month": "2026-11"})
        assert response.ok
    page.reload()
    expect(page.locator(".entry")).to_have_count(24)
    expect(page.locator("#count")).to_contain_text("von 28 Positionen")
    page.click("#pageNext")
    expect(page.locator(".entry")).to_have_count(4)
    expect(page.locator("#pageRange")).to_have_text("2 / 2")
    page.keyboard.press("/")
    expect(page.locator("#search")).to_be_focused()
    page.fill("#search", "Testartikel 24")
    expect(page.locator(".entry")).to_have_count(1)
    expect(page.locator("#pagination")).to_be_hidden()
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
                check_browser(page, password, previews, server)
                browser.close()
        finally:
            server.stop()


if __name__ == "__main__":
    main()
