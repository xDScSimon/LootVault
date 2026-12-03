"""Exercise the Unboxing capture flow with an isolated Vault and fake camera."""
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


def check_browser(page, audience, base, password):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base)
    page.fill("#pw", password)
    page.click("#f button")
    expect(page.locator("#pageTitle")).to_have_text("Command Center")
    token = page.request.post(base + "/api/creator/start", data={}).json()["token"]
    overlay = base + "/overlay/" + token + "/current"
    page.click("#navCapture")
    page.locator("#smartCameraDetails").evaluate("(el) => { el.open = true; }")
    page.locator("#cameraObsAuto").evaluate("(el) => el.checked = true")
    page.locator("#unboxingEnabled").check()
    expect(page.locator("#cameraObsAuto")).to_be_disabled()
    expect(page.locator("#cameraObsSend")).to_be_disabled()
    page.locator("#month").fill("2026-09")
    page.locator("#month").dispatch_event("change")
    for code in ("12345678", "23456789"):
        page.fill("#barcode", code)
        page.locator("#barcode").press("Enter")
        expect(page.locator("#unboxingQueue")).to_contain_text(code)
        expect(page.locator("#barcode")).to_have_value("")
        assert audience.request.get(overlay).json() == {"item": None}
    expect(page.locator("#month")).to_have_value("2026-09")

    # Restart from the normal app page, not an injected state. The local queue
    # and selected month survive, and no card appeared in the OBS browser.
    page.reload()
    page.click("#navCapture")
    expect(page.locator("#unboxingEnabled")).to_be_checked()
    expect(page.locator("#month")).to_have_value("2026-09")
    page.locator("#unboxingQueueDetails summary").click()
    page.get_by_role("button", name="EAN 12345678 aus 2026-09 ergänzen").click()
    expect(page.locator("#barcode")).to_have_value("12345678")
    page.locator("#form details").filter(has_text="Weitere Artikeldaten").evaluate("(el) => { el.open = true; }")
    page.fill("#notes", "Unboxing intern, nicht in OBS")
    page.fill("#name", "Geprüfter Loot")
    assert audience.request.get(overlay).json() == {"item": None}
    page.click("#unboxingReveal")
    expect(page.locator("#scanOverlayStatus")).to_contain_text("Fund angezeigt")
    original = audience.request.get(overlay).json()["item"]
    assert original["name"] == "Geprüfter Loot" and original["barcode"] == "12345678"
    assert set(original) == {"id", "barcode", "name", "franchise", "category", "price", "photo", "photo_key"}
    page.fill("#name", "Neuer privater Entwurf")
    page.click("#save")
    expect(page.locator("#saveHint")).to_contain_text("Gespeichert")
    expect(page.locator("#unboxingCount")).to_have_text("Später ergänzen (1)")
    expect(page.locator("#month")).to_have_value("2026-09")
    assert audience.request.get(overlay).json()["item"] == original
    items = page.request.get(base + "/api/catalog").json()["items"]
    assert any(item["name"] == "Neuer privater Entwurf" and item["month"] == "2026-09" for item in items)

    # Real browser camera controls and media stream; mock only the EAN decoder
    # response because the fake camera stream has no physical barcode in it.
    page.route("**/api/scan", lambda route: route.fulfill(json={"codes": ["34567890"]}))
    camera_posts = []
    page.on("request", lambda request: camera_posts.append(request.url)
            if request.method == "POST" and request.url.endswith("/api/creator/camera") else None)
    page.locator("#smartCameraDetails").evaluate("(el) => { el.open = true; }")
    page.locator("#cameraObsAuto").evaluate("(el) => el.checked = true")
    page.click("#liveScan")
    expect(page.locator("#smartControls")).to_be_visible()
    expect(page.locator("#unboxingCount")).to_have_text("Später ergänzen (2)")
    assert audience.request.get(overlay).json()["item"] == original
    page.click("#cameraProduct")
    expect(page.locator("#cameraStatus")).to_contain_text("Produktfoto aufgenommen")
    assert not camera_posts
    assert audience.request.get(overlay).json()["item"] == original
    page.click("#stopCamera")

    # A new normal draft restores old automatic behavior.
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("#unboxingEnabled").uncheck()
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#newDraft")
    page.fill("#barcode", "45678901")
    with page.expect_response(lambda r: r.url.endswith("/api/creator/scan") and r.request.method == "POST"):
        page.locator("#barcode").press("Enter")
    assert audience.request.get(overlay).json()["item"]["barcode"] == "45678901"
    assert not errors, errors


def main():
    port = int(os.environ.get("LOOTVAULT_UNBOX_TEST_PORT", "8768"))
    executable = os.environ.get("LOOTVAULT_TEST_CHROMIUM") or shutil.which("google-chrome") or shutil.which("chromium")
    with tempfile.TemporaryDirectory() as work:
        password = secrets.token_urlsafe(24)
        os.environ.update(LOOTVAULT_DATA=work, LOOTVAULT_PASSWORD=password, LOOTVAULT_LOCAL_ONLY="1")
        server = DesktopServer(port=port)
        server.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=executable, args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
                )
                page = browser.new_page(viewport={"width": 1440, "height": 900}, permissions=["camera"])
                audience = browser.new_page()
                check_browser(page, audience, f"http://127.0.0.1:{port}", password)
                browser.close()
        finally:
            server.stop()


if __name__ == "__main__":
    main()
