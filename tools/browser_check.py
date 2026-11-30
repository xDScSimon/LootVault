"""Exercise the actual UI at desktop and mobile widths on the Linux CI runner."""
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop_server import DesktopServer


def main():
    with tempfile.TemporaryDirectory() as data:
        os.environ.update(LOOTVAULT_DATA=data,LOOTVAULT_PASSWORD=secrets.token_urlsafe(24))
        server=DesktopServer()
        server.start()
        try:
            with sync_playwright() as playwright:
                browser=playwright.chromium.launch(executable_path=shutil.which("google-chrome"))
                page=browser.new_page()
                errors=[]
                page.on("pageerror",lambda e: errors.append(str(e)))
                page.goto("http://127.0.0.1:8765")
                page.locator("#pw").fill(os.environ["LOOTVAULT_PASSWORD"])
                page.locator("#f button").click()
                page.locator("#navCapture").click()
                page.fill("#name","CI Testbecher")
                page.click("#save")
                page.click("#showInventory")
                select=page.locator("[data-update-group]").first
                select.wait_for()
                select.select_option("Giveaway")
                page.wait_for_function("document.querySelector('[data-update-group]')?.value==='Giveaway' && !document.querySelector('[data-update-group]').disabled")
                page.click("#settingsOpen")
                page.wait_for_selector("#settingsDialog[open]")
                page.keyboard.press("Escape")
                page.set_viewport_size({"width":390,"height":844})
                page.click("#navOverview")
                assert page.locator("#pageTitle").inner_text()=="Übersicht"
                assert not errors,errors
                browser.close()
        finally:
            server.stop()


if __name__=="__main__":
    main()
