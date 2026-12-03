"""Check the real collection UI against an isolated, temporary Vault."""
import os
import io
import importlib.util
import secrets
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desktop_server import DesktopServer, local_addresses


def capture_item(page, name, franchise, category, price, barcode=""):
    page.click("#navCapture")
    page.fill("#name", name)
    page.fill("#franchise", franchise)
    page.select_option("#category", category)
    page.fill("#price", price)
    page.fill("#barcode", barcode)
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/items")) as saved:
        page.click("#save")
    assert saved.value.ok
    expect(page.locator("#save")).to_be_enabled()
    page.click("#showInventory")
    expect(page.get_by_role("button", name=name, exact=True)).to_be_visible()


def barcode_image():
    # Encode a valid EAN-13 (5901234123457); independent of the scanner.
    left = ("0001101", "0011001", "0010011", "0111101", "0100011",
            "0110001", "0101111", "0111011", "0110111", "0001011")
    digits = "5901234123457"
    parity = "LGGLLG"  # prefix 5
    bits = "101"
    for digit, kind in zip(digits[1:7], parity):
        code = left[int(digit)]
        bits += code if kind == "L" else code.translate(str.maketrans("01", "10"))[::-1]
    bits += "01010"
    for digit in digits[7:]:
        bits += left[int(digit)].translate(str.maketrans("01", "10"))
    bits += "101"
    img = Image.new("RGB", ((len(bits) + 24) * 5, 220), "white")
    draw = ImageDraw.Draw(img)
    for index, bit in enumerate(bits):
        if bit == "1":
            draw.rectangle(((index + 12) * 5, 15, (index + 13) * 5 - 1, 204), fill="black")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def check_scan_overlay(phone, link):
    # Separate cookie jar, exactly like an OBS browser source.
    stream = phone.context.browser.new_page(viewport={"width": 800, "height": 350})
    try:
        stream.goto(link.replace("seconds=15", "seconds=3"))
        expect(stream.locator("#card")).to_be_hidden()
        phone.click("#navCapture")
        phone.fill("#barcode", "4006381333931")
        phone.locator("#barcode").press("Enter")
        expect(stream.locator("#name")).to_have_text("Vault Boy")
        expect(stream.locator("#card")).to_be_visible()
        expect(stream.locator("#price")).to_have_text("24,90 €")
        assert "Boxenwert" not in stream.locator("body").inner_text()
        assert "Nuka-Cola" not in stream.locator("body").inner_text()
        expect(phone.locator("#scanOverlayUpdate")).to_be_enabled()
        expect(stream.locator("#card")).to_be_hidden(timeout=8000)
        with stream.expect_response(lambda r: r.url.split("?")[0].endswith("/current")):
            stream.reload()
        expect(stream.locator("#card")).to_be_hidden()
        # A fresh draft and photo scan; CI exercises actual zxing decoding.
        phone.reload()
        phone.click("#navCapture")
        if importlib.util.find_spec("zxingcpp"):
            phone.locator("#barcodeFile").set_input_files(
                {"name": "ean.png", "mimeType": "image/png", "buffer": barcode_image()}
            )
        else:
            print("Barcode decoder unavailable locally; exercise keyboard scanner", flush=True)
            phone.fill("#barcode", "5901234123457")
            phone.locator("#barcode").press("Enter")
        expect(phone.locator("#barcode")).to_have_value("5901234123457")
        expect(stream.locator("#code")).to_have_text("EAN 5901234123457")
        expect(stream.locator("#name")).to_have_text("Artikel erkannt · Name offen")
        expect(stream.locator("#price")).to_be_hidden()
        expect(phone.locator("#scanOverlayUpdate")).to_be_enabled()
        # Manual entry and actual search-result buttons update the same
        # scan automatically; no "Jetzt synchronisieren" click is necessary.
        phone.fill("#name", "Neuer Scan")
        phone.fill("#franchise", "Testserie")
        phone.select_option("#category", "Figur")
        phone.fill("#price", "5.50")
        expect(stream.locator("#name")).to_have_text("Neuer Scan")
        expect(stream.locator("#meta")).to_have_text("Testserie · Figur")
        expect(stream.locator("#price")).to_have_text("5,50 €")
        # Render deterministic research results without contacting the internet.
        phone.evaluate("""() => showResearch({results: [{
            title: "Ausgewählter Produkttitel", franchise: "Andere Serie",
            category: "Tasse", domain: "example.invalid", provider: "Test",
            url: "https://example.invalid/product", snippet: "Testtreffer",
            price: 8.75
        }]})""")
        phone.locator("#researchDetails").evaluate("(el) => { el.open = true; }")
        phone.get_by_role("button", name="Titel übernehmen", exact=True).click()
        phone.get_by_role("button", name="8,75 € übernehmen", exact=True).click()
        expect(stream.locator("#name")).to_have_text("Ausgewählter Produkttitel")
        expect(stream.locator("#price")).to_have_text("8,75 €")
        picture = io.BytesIO()
        Image.new("RGB", (40, 40), "green").save(picture, "PNG")
        phone.locator("#photoFile").set_input_files(
            {"name": "product.png", "mimeType": "image/png", "buffer": picture.getvalue()}
        )
        expect(stream.locator("#photo")).to_be_visible()
        expect(phone.locator("#scanOverlayUpdate")).to_be_enabled()
        # Edit notes without giving public viewers access to the text.
        phone.locator("#notes").evaluate("(el) => { el.value = 'Privater Kaufbeleg'; el.dispatchEvent(new Event('input')); }")
        current = stream.request.get(link.split("?")[0] + "/current").json()["item"]
        assert "notes" not in current
        assert "Privater Kaufbeleg" not in stream.locator("body").inner_text()
        # Immediate save must flush the last edit before the form resets.
        phone.fill("#name", "Finaler Scan")
        with phone.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/items")) as saved:
            phone.click("#save")
        assert saved.value.ok
        saved_id = saved.value.json()["id"]
        expect(stream.locator("#name")).to_have_text("Finaler Scan")
        expect(phone.locator("#name")).to_have_value("")
        phone.fill("#name", "Privater Entwurf ohne Scan")
        assert stream.request.get(link.split("?")[0] + "/current").json()["item"]["name"] == "Finaler Scan"
        # Clean the test article so the inventory-count tests remain isolated.
        base = link.split("/overlay/")[0]
        saved_item = phone.request.get(base + "/api/items/" + str(saved_id)).json()
        assert phone.request.delete(base + "/api/items/" + str(saved_id), headers={"If-Match": saved_item["version"]}).ok
        phone.click("#scanOverlayClear")
        expect(stream.locator("#card")).to_be_hidden()
        assert stream.request.get(link.split("?")[0] + "/current").json() == {"item": None}
        # Typing into a new draft after hiding cannot resurrect the old scan.
        phone.fill("#name", "Noch ein privater Entwurf")
        phone.wait_for_timeout(1200)
        assert stream.request.get(link.split("?")[0] + "/current").json() == {"item": None}
    finally:
        stream.close()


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
        expect(phone.locator("#pageTitle")).to_have_text("Command Center")
        phone.click("#showInventory")
        expect(phone.locator("#count")).to_contain_text("3 Positionen")
        check_scan_overlay(phone, link.replace(address, target, 1))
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


def check_update_center(page):
    # Exercise the real desktop GUI with a local, deterministic bridge.
    # The Python updater's network/installation paths have separate unit tests.
    expect(page.locator("#updateBanner")).to_be_hidden()
    page.evaluate("""() => {
        const settings = { enabled: true, mode: "ask", startup_check: true };
        const current = document.querySelector("#updateCurrentVersion").textContent.replace(/^v/, "");
        const result = {status: "starting", last_checked: ""};
        const mock = window.updateTest = {settings, result, installs: [], checks: 0};
        const snapshot = () => ({ok: true, settings: {...settings}, current, ...mock.result});
        window.pywebview = {api: {
          update_snapshot: async () => snapshot(),
          update_check: async () => {
            mock.checks++;
            mock.result = {status: "available", downloaded: true, version: "9.9.9", size: 1234567, notes: "Isolierter Test-Release", last_checked: "2026-12-02 12:00:00"};
            return snapshot();
          },
          update_save: async next => {
            Object.assign(settings, next);
            mock.result = {status: "idle", last_checked: ""};
            return snapshot();
          },
          update_install: async version => {
            mock.installs.push(version);
            await new Promise(resolve => setTimeout(resolve, 500));
            return {ok: true, status: "installing"};
          },
          update_progress: async () => ({phase: "Download", done: 10, total: 20, detail: "Test"}),
        }};
        window.dispatchEvent(new Event("pywebviewready"));
    }""")
    expect(page.locator("#updateState")).to_contain_text("im Hintergrund geprüft")
    expect(page.locator("#navCapture")).to_be_enabled()
    assert page.evaluate("window.updateTest.checks") == 0
    page.evaluate("""() => Object.assign(window.updateTest.result, {
        status: "downloading", version: "9.9.9", size: 1234567,
        progress: {phase: "Download", done: 50, total: 100},
        notes: "Isolierter Test-Release", last_checked: "2026-12-02 12:00:00"
    })""")
    expect(page.locator("#updateBanner")).to_be_visible()
    expect(page.locator("#updateBannerTitle")).to_contain_text("v9.9.9")
    expect(page.locator("#updateNavDot")).to_be_visible()
    expect(page.locator("#updateInstall")).to_be_hidden()
    assert page.evaluate("window.updateTest.installs.length") == 0
    page.evaluate("Object.assign(window.updateTest.result, {status: 'available', downloaded: true})")
    expect(page.locator("#updateState")).to_contain_text("heruntergeladen und geprüft")
    page.click("#updateBannerLater")
    expect(page.locator("#updateBanner")).to_be_hidden()
    expect(page.locator("#updateBadge")).to_be_visible()
    expect(page.locator("#updateNavDot")).to_be_visible()
    page.click("#updateBadge")
    expect(page.locator("#pageTitle")).to_have_text("Update Center")
    expect(page.locator("#settingsDialog")).to_be_hidden()
    expect(page.locator("#updateSettings")).to_be_visible()
    expect(page.locator("#updateTargetVersion")).to_have_text("v9.9.9")
    expect(page.locator("#updateNotes")).to_have_text("Isolierter Test-Release")
    expect(page.locator("#updateStartup")).to_be_checked()
    expect(page.locator("#updateBanner")).to_be_hidden()
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.click("#updateInstall")
    assert page.evaluate("window.updateTest.installs.length") == 0
    page.locator("#updateStartup").uncheck()
    page.click("#updateSave")
    expect(page.locator("#updateState")).to_contain_text("Keine automatische Startprüfung")
    assert page.evaluate("window.updateTest.settings.startup_check") is False
    page.click("#updateCheck")
    expect(page.locator("#updateInstall")).to_be_visible()
    assert page.evaluate("window.updateTest.checks") == 1
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#updateInstall")
    expect(page.locator("#updateState")).to_contain_text("Download geprüft", timeout=10000)
    assert page.evaluate("window.updateTest.installs") == ["9.9.9"]
    expect(page.locator("#updateState")).to_contain_text("im Hintergrund aktualisiert")
    expect(page.locator("#updateTargetVersion")).to_have_text("v9.9.9")
    expect(page.locator("#updateCheck")).to_be_disabled()
    assert page.locator(".mast").evaluate("el => el.inert")
    page.reload()
    expect(page.locator("#pageTitle")).to_have_text("Command Center")
    expect(page.locator("#updateBanner")).to_be_hidden()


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
    expect(page.locator("#pageTitle")).to_have_text("Command Center")
    expect(page.locator("#commandRecent")).to_contain_text("Dein Inventar ist leer")
    page.click("#showInventory")
    check_update_center(page)
    expect(page.locator("#accountLabel")).to_have_text("Lokales Konto")
    page.locator(".account-menu summary").click()
    page.once("dialog", lambda dialog: dialog.accept("xDScSimon"))
    page.click("#accountRename")
    expect(page.locator("#accountLabel")).to_have_text("xDScSimon")
    page.reload()
    expect(page.locator("#accountLabel")).to_have_text("xDScSimon")
    page.click("#settingsOpen")
    expect(page.locator("#settingsDialog")).to_be_visible()
    panel = page.locator("#settingsDialog").bounding_box()
    page.mouse.click(max(1, panel["x"] - 10), max(1, panel["y"] - 10))
    expect(page.locator("#settingsDialog")).to_be_hidden()

    page.click("#showInventory")
    live_sync = page.get_by_role("switch", name="Live-Sync")
    expect(live_sync).to_be_checked()
    page.locator(".lv-neo-toggle").click()
    expect(live_sync).not_to_be_checked()
    expect(page.locator("#syncStatus")).to_have_text("Pausiert")
    page.reload()
    page.click("#showInventory")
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

    capture_item(page, "Vault Boy", "Fallout", "Figur", "24.90", barcode="4006381333931")
    capture_item(page, "Majoras Maske", "The Legend of Zelda", "Schlüsselanhänger", "8.50")
    capture_item(page, "Nuka-Cola Becher", "Fallout", "Tasse", "12.90")

    page.locator("#selectPage").check()
    expect(page.locator("#selectionCount")).to_have_text("3 markiert")
    page.get_by_role("checkbox", name="Nuka-Cola Becher markieren", exact=True).uncheck()
    expect(page.locator("#selectionCount")).to_have_text("2 markiert")
    page.locator("#bulkGroup").select_option("Giveaway")
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#bulkApply")
    expect(page.locator("#selectionCount")).to_have_text("0 markiert")
    page.click("#showGiveaways")
    expect(page.locator(".entry")).to_have_count(2)
    page.locator("#selectPage").check()
    page.locator("#bulkGroup").select_option("Behalten")
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#bulkApply")
    expect(page.locator("#selectionCount")).to_have_text("0 markiert")
    page.locator('[data-group-tab=""]').click()
    expect(page.locator(".entry")).to_have_count(3)

    entry = page.locator(".entry").filter(has=page.get_by_role("button", name="Nuka-Cola Becher", exact=True))
    with page.expect_response(lambda r: r.request.method == "PATCH" and r.url.endswith("/group")) as changed:
        entry.locator("select").select_option("Giveaway")
    assert changed.value.ok
    expect(page.locator("#showGiveaways b")).to_have_text("1")
    page.screenshot(path=previews / "inventar-desktop.png")
    page.click("#navDashboard")
    expect(page.locator("#commandStock")).to_have_text("3")
    expect(page.locator("#commandGiveaway")).to_have_text("1")
    expect(page.locator("#commandRecent .command-item")).to_have_count(3)
    page.screenshot(path=previews / "command-center.png")
    page.click("#navGiveaways")
    expect(page.locator(".entry")).to_have_count(1)
    page.click("#navWishlist")
    expect(page.locator(".entry")).to_have_count(0)
    page.click("#showInventory")
    page.click("#showGiveaways")
    expect(page.locator(".entry")).to_have_count(1)
    page.get_by_role("button", name="Nuka-Cola Becher", exact=True).click()
    expect(page.locator("#detailDialog")).to_be_visible()
    expect(page.locator("#detailTitle")).to_have_text("Nuka-Cola Becher")
    page.click("#detailEdit")
    expect(page.locator("#editDialog")).to_be_visible()
    expect(page.locator("#pageTitle")).to_have_text("Mein Inventar")
    expect(page.locator("#screen-capture")).to_be_hidden()
    expect(page.locator("#name")).to_have_value("Nuka-Cola Becher")
    expect(page.locator("#save")).to_have_text("Speichern & schließen")
    page.fill("#price", "13.90")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.keyboard.press("Escape")
    expect(page.locator("#editDialog")).to_be_visible()
    expect(page.locator("#price")).to_have_value("13.90")
    # A failed save must keep the modal and draft open.
    def conflict(route):
        if route.request.method == "PUT":
            route.fulfill(status=409, json={"detail": "Artikel wurde zwischenzeitlich geändert."})
        else:
            route.continue_()
    page.route("**/api/items/*", conflict)
    page.click("#save")
    expect(page.locator("#saveHint")).to_contain_text("zwischenzeitlich geändert")
    expect(page.locator("#editDialog")).to_be_visible()
    expect(page.locator("#price")).to_have_value("13.90")
    page.unroute("**/api/items/*", conflict)
    page.locator("#processingOptions").evaluate("el => { el.open = true; }")
    page.locator("#autoScan").uncheck()
    page.locator("#processingOptions").evaluate("el => { el.open = false; }")
    picture = io.BytesIO()
    Image.new("RGB", (500, 350), "green").save(picture, "PNG")
    page.locator("#photoFile").set_input_files(
        {"name": "inventory.png", "mimeType": "image/png", "buffer": picture.getvalue()}
    )
    expect(page.locator("#save")).to_be_enabled()
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/items/" in r.url) as edited:
        page.click("#save")
    assert edited.value.ok
    assert edited.value.request.headers.get("if-match")
    expect(page.locator("#editDialog")).to_be_hidden()
    expect(page.locator("#editNotice")).to_contain_text("Änderungen gespeichert")
    expect(page.locator("#list .entry")).to_have_count(1)
    expect(page.locator("#list .entry-value")).to_contain_text("13,90")
    expect(page.locator("#filterGroup")).to_have_value("Giveaway")
    art = page.locator("#list .lv-cyber-art")
    edit_button = page.get_by_role("button", name="Nuka-Cola Becher bearbeiten", exact=True)
    page.emulate_media(reduced_motion="no-preference")
    art.hover(position={"x": 5, "y": 5})
    expect(art.locator(".lv-cyber-glare")).to_have_css("opacity", "1")
    assert art.locator("img").evaluate("img => img.complete && img.naturalWidth > 0")
    # The decorated surface is clipped to the photo and cannot intercept clicks.
    assert art.evaluate("el => getComputedStyle(el).overflow === 'hidden'")
    assert art.locator(".lv-cyber-surface").evaluate("el => getComputedStyle(el).pointerEvents === 'none'")
    edit_button.hover()
    expect(art.locator(".lv-cyber-glare")).to_have_css("opacity", "0")
    edit_button.click()
    page.emulate_media(reduced_motion="reduce")
    expect(page.locator("#editDialog")).to_be_visible()
    assert float(page.locator("#price").input_value()) == 13.9
    old_size = page.viewport_size
    page.set_viewport_size({"width": 320, "height": 780})
    assert page.locator("#editDialog").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.screenshot(path=previews / "direktbearbeitung-mobil.png")
    page.set_viewport_size(old_size)
    page.fill("#name", "Nicht speichern")
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#editClose")
    expect(page.locator("#editDialog")).to_be_hidden()
    expect(page.get_by_role("button", name="Nuka-Cola Becher", exact=True)).to_be_visible()
    expect(page.locator("#screen-capture #form")).to_have_count(1)
    page.click("#galleryMode")
    expect(page.locator("#list")).to_have_class("gallery")
    page.emulate_media(reduced_motion="no-preference")
    page.locator("#list .lv-cyber-art").hover()
    expect(page.locator("#list .lv-cyber-glare")).to_have_css("opacity", "1")
    page.get_by_role("button", name="Nuka-Cola Becher bearbeiten", exact=True).click()
    expect(page.locator("#editDialog")).to_be_visible()
    page.click("#editClose")
    page.emulate_media(reduced_motion="reduce")
    page.screenshot(path=previews / "foto-hover.png")
    page.click("#obsSetup")
    expect(page.locator("#obsDialog")).to_be_visible()
    page.click("#obsClose")
    check_lan_connection(page, server, password)
    page.click("#settingsOpen")
    page.wait_for_selector("#settingsDialog[open]")
    page.click('[data-settings="maintenance"]')
    expect(page.locator("#settingsUpdateLink")).to_be_visible()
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
    expect(page.locator("#credits .credit-slogan")).to_have_text("Mehr Loot. Weniger Chaos. GG.")
    expect(page.locator("#credits .social-link")).to_have_count(8)
    expect(page.locator("#credits .social-link .credit-icon svg")).to_have_count(8)
    expect(page.locator("#credits .lv-social-tooltip")).to_have_count(8)
    expect(page.locator("#credits img.credit-axiom")).to_have_js_property("complete", True)
    assert page.locator("#credits img.credit-axiom").evaluate("img => img.naturalWidth >= 112")
    assert page.locator("#credits .social-link").evaluate_all(
        "(links) => links.every(a => a.href.startsWith('https://') && a.rel.includes('noopener') && Boolean(a.getAttribute('aria-label')))"
    )
    page.screenshot(path=previews / "credits.png")
    old_size = page.viewport_size
    page.set_viewport_size({"width": 320, "height": 780})
    assert page.locator("#creditsDialog").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.set_viewport_size(old_size)
    page.click("#creditsClose")
    expect(page.locator("#privacySettings")).to_be_visible()
    page.click('[data-settings="design"]')
    expect(page.locator("#rgbSettings")).to_be_visible()
    page.locator("#rgbBorders").check()
    page.locator("#rgbSpeed").select_option("4s")
    page.keyboard.press("Escape")
    page.click("#navDashboard")
    # Reduced-motion mode keeps an accessible static accent for all new surfaces.
    assert page.evaluate("""() => {
      const intro = getComputedStyle(document.querySelector(".command-intro")).borderTopColor;
      const cards = [...document.querySelectorAll(".command-panel,.command-metrics .stat,.command-status")];
      return document.documentElement.dataset.rgbBorders === "on" &&
        cards.every(el => getComputedStyle(el).borderTopColor === intro) &&
        getComputedStyle(document.querySelector("#navDashboard")).boxShadow.includes(intro);
    }""")
    page.emulate_media(reduced_motion="no-preference")
    assert page.evaluate("getComputedStyle(document.documentElement).animationDuration") == "4s"
    page.wait_for_function("""() => {
      const color = getComputedStyle(document.querySelector(".command-intro")).borderTopColor;
      return getComputedStyle(document.querySelector("#navDashboard")).boxShadow.includes(color) &&
             [...document.querySelectorAll(".command-panel")].every(el => getComputedStyle(el).borderTopColor === color);
    }""")
    page.screenshot(path=previews / "command-center-rgb.png")
    page.emulate_media(reduced_motion="reduce")
    page.click("#navOverview")
    assert page.evaluate("""() => {
      const color = getComputedStyle(document.querySelector(".report-grid > section")).borderTopColor;
      return getComputedStyle(document.querySelector("#navOverview")).boxShadow.includes(color) &&
             !getComputedStyle(document.querySelector("#navDashboard")).boxShadow.includes("inset");
    }""")
    page.click("#settingsOpen")
    page.locator("#rgbBorders").uncheck()
    page.keyboard.press("Escape")
    assert page.evaluate("document.documentElement.dataset.rgbBorders === 'off'")
    assert page.evaluate("getComputedStyle(document.documentElement).animationName === 'none'")

    page.set_viewport_size({"width": 390, "height": 844})
    page.click("#navDashboard")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.screenshot(path=previews / "command-center-mobil.png")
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
    page.click("#showInventory")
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
                browser = playwright.chromium.launch(executable_path=shutil.which("google-chrome") or shutil.which("chromium"))
                page = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
                check_browser(page, password, previews, server)
                browser.close()
        finally:
            server.stop()


if __name__ == "__main__":
    main()
