import base64
import io
import os
import secrets
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

import app
from vault_auth import VaultAuth


class UnboxingRevealCase(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        password = secrets.token_urlsafe(16)
        stack.enter_context(patch.dict(os.environ, {"LOOTVAULT_PASSWORD": password}))
        stack.enter_context(patch.multiple(
            app, DATA=directory, DB=directory / "lootvault.db", AUTH=VaultAuth(directory),
            catalog_cache=None, creator=("", ""), scan_event=None, camera_frame=None,
        ))
        self.client = stack.enter_context(TestClient(app.app))
        self.assertEqual(self.client.post("/login", json={"password": password}).status_code, 200)
        self.public = stack.enter_context(TestClient(app.app))
        token = self.client.post("/api/creator/start", json={}).json()["token"]
        self.overlay = "/overlay/" + token
        self.reveal = "/api/creator/scan/reveal"

    def test_explicit_reveal_is_authenticated_allowlisted_and_atomic(self):
        c, public = self.client, self.public
        body = {"barcode": "12345678", "name": "  Freigegebener Fund   ",
                "franchise": "Test", "category": "Figur", "price": 0}
        self.assertEqual(public.get(self.overlay + "/current").json(), {"item": None})
        self.assertEqual(public.post(self.reveal, json=body).status_code, 401)
        self.assertEqual(c.post(self.reveal, json={**body, "notes": "privat"}).status_code, 422)
        self.assertEqual(c.post(self.reveal, json={**body, "name": "   "}).status_code, 422)
        self.assertEqual(c.post(self.reveal, json={**body, "photo": "kaputt"}).status_code, 400)
        self.assertEqual(public.get(self.overlay + "/current").json(), {"item": None})
        raw = io.BytesIO()
        Image.new("RGB", (20, 14), "violet").save(raw, "PNG")
        photo = "data:image/png;base64," + base64.b64encode(raw.getvalue()).decode()
        response = c.post(self.reveal, json={**body, "photo": photo})
        self.assertEqual(response.status_code, 200)
        event_id = response.json()["id"]
        result = public.get(self.overlay + "/current").json()["item"]
        self.assertTrue(result["photo"])
        self.assertEqual({key: value for key, value in result.items() if key != "photo_key"}, {
            "id": event_id, "barcode": "12345678", "name": "Freigegebener Fund",
            "franchise": "Test", "category": "Figur", "price": 0, "photo": True,
        })
        image = public.get(self.overlay + "/photo", params={"v": result["photo_key"]})
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image.headers["content-type"], "image/jpeg")
        self.assertEqual(c.patch("/api/creator/scan/" + event_id,
            json={"name": "Späterer Entwurf", "sequence": 1}).status_code, 409)
        self.assertEqual(public.get(self.overlay + "/current").json()["item"], result)

    def test_normal_scan_remains_live_but_stale_requests_cannot_touch_reveal(self):
        c, public = self.client, self.public
        scan = "/api/creator/scan"
        old_id = c.post(scan, json={"barcode": "12345678"}).json()["id"]
        self.assertEqual(c.patch(scan + "/" + old_id,
            json={"name": "Normale Erfassung", "sequence": 1}).status_code, 200)
        self.assertEqual(public.get(self.overlay + "/current").json()["item"]["name"], "Normale Erfassung")
        new_id = c.post(self.reveal, json={"barcode": "23456789", "name": "Unboxing"}).json()["id"]
        self.assertEqual(c.patch(scan + "/" + old_id,
            json={"name": "Veralteter Scan", "sequence": 2}).status_code, 409)
        self.assertEqual(public.get(self.overlay + "/current").json()["item"]["id"], new_id)
        c.post("/api/creator/stop")
        self.assertIsNone(c.post(self.reveal, json={"barcode": "23456789", "name": "Unboxing"}).json()["id"])


if __name__ == "__main__":
    unittest.main()
