import base64
import io
import json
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
from vault_inventory import Item, create_schema, database, initialize, write_item
from vault_transfer import json_rows, snapshot


class GiveawayHistoryCase(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        password = secrets.token_urlsafe(16)
        stack.enter_context(patch.dict(os.environ, {"LOOTVAULT_PASSWORD": password}))
        stack.enter_context(patch.multiple(
            app, DATA=self.directory, DB=self.directory / "lootvault.db",
            AUTH=VaultAuth(self.directory), catalog_cache=None, creator=("", ""), scan_event=None,
        ))
        self.client = stack.enter_context(TestClient(app.app))
        self.assertEqual(self.client.post("/login", json={"password": password}).status_code, 200)

    def test_workflow_private_and_restorable(self):
        c = self.client
        item = {"name": "Becher", "month": "2026-10", "qty": 2, "inventory_group": "Giveaway"}
        item_id = c.post("/api/items", json=item).json()["id"]
        path = f"/api/giveaway-history/{item_id}"
        item_path = f"/api/items/{item_id}"
        overview = "/api/giveaway-history"
        version = c.get(item_path).json()["version"]

        def change(action, version):
            return c.patch(path, json={"action": action}, headers={"If-Match": version})

        with TestClient(app.app) as guest:
            self.assertEqual(guest.get(overview).status_code, 401)
            self.assertEqual(guest.patch(path, json={"action": "reserve"}).status_code, 401)
        self.assertEqual(c.patch(path, json={"action": "reserve"}).status_code, 428)
        self.assertEqual(change("send", version).status_code, 409)
        self.assertEqual(change("reserve", version).status_code, 200)
        self.assertEqual(change("send", version).status_code, 409)
        self.assertEqual(c.get(overview).json()["available"], [])
        self.assertEqual(c.get(overview).json()["history"][0]["month"], "2026-10")

        current = c.get(item_path).json()
        self.assertNotIn("giveaway_record", current)
        self.assertEqual(c.put(
            item_path, json={**item, "month": "2026-11", "qty": 3},
            headers={"If-Match": current["version"]},
        ).status_code, 200)
        current = c.get(item_path).json()
        self.assertFalse(c.get(overview).json()["history"][0]["can_send"])
        self.assertEqual(change("send", current["version"]).status_code, 409)
        self.assertEqual(c.put(
            item_path, json={**item, "month": "2026-11"},
            headers={"If-Match": current["version"]},
        ).status_code, 200)
        self.assertEqual(change("send", c.get(item_path).json()["version"]).status_code, 200)
        current = c.get(item_path).json()
        self.assertEqual((current["inventory_group"], current["status"], current["in_stock"]),
                         ("Nicht mehr vorhanden", "Verschenkt", False))
        history = c.get(overview).json()["history"][0]
        self.assertEqual((history["name"], history["month"], history["qty"]), ("Becher", "2026-10", 2))
        self.assertGreaterEqual(history["sent_at"], history["reserved_at"])
        self.assertEqual(change("release", current["version"]).status_code, 409)
        self.assertNotIn("giveaway_record", c.get("/api/catalog").json()["items"][0])
        self.assertNotIn("giveaway_record", c.get("/api/items").json()[0])
        backup = c.get("/api/backup")
        self.assertEqual(backup.json()[0]["giveaway_record"]["sent_at"], history["sent_at"])
        self.assertEqual(c.post("/api/restore", content=backup.content).status_code, 200)
        restored = c.get(overview).json()["history"][0]
        self.assertEqual(restored["month"], history["month"])
        self.assertEqual(restored["sent_at"], history["sent_at"])

    def test_release_returns_an_item_to_pool(self):
        c = self.client
        item_id = c.post("/api/items", json={
            "name": "Tasse", "month": "2026-11", "inventory_group": "Giveaway",
        }).json()["id"]
        current = lambda: c.get(f"/api/items/{item_id}").json()["version"]
        path = f"/api/giveaway-history/{item_id}"
        self.assertEqual(c.patch(path, json={"action": "reserve"}, headers={"If-Match": current()}).status_code, 200)
        self.assertEqual(c.patch(path, json={"action": "release"}, headers={"If-Match": current()}).status_code, 200)
        result = c.get("/api/giveaway-history").json()
        self.assertFalse(result["history"])
        self.assertEqual([x["id"] for x in result["available"]], [item_id])

    def test_v2_schema_migrates_with_snapshot_and_unknown_price_basis(self):
        old = self.directory / "legacy-v2.db"
        image = io.BytesIO()
        Image.new("RGB", (16, 12), "violet").save(image, "PNG")
        photo = "data:image/png;base64," + base64.b64encode(image.getvalue()).decode()
        with database(old) as conn:
            create_schema(conn)
            item = Item(name="Alt", month="2026-11", price="3.00", photo=photo)
            write_item(conn, item.model_dump(), item_id=42)
            conn.execute("ALTER TABLE items DROP COLUMN giveaway_record")
            conn.execute("ALTER TABLE items DROP COLUMN price_basis")
            conn.execute("PRAGMA user_version=2")
        initialize(old, lambda dest: snapshot(old, dest))
        backups = list((self.directory / "backups").glob("before-migration-*.db"))
        self.assertEqual(len(backups), 1)
        with database(backups[0], read_only=True) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertNotIn("price_basis", [row[1] for row in conn.execute("PRAGMA table_info(items)")])
        pre = json.loads(b"".join(json_rows(backups[0])))[0]
        self.assertEqual((pre["id"], pre["price"], pre["price_basis"], pre["photo"]), (42, 3.0, "unknown", photo))
        with database(old) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 3)
            row = conn.execute("SELECT id,price_basis,giveaway_record FROM items").fetchone()
            self.assertEqual(tuple(row), (42, "unknown", None))
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        migrated = json.loads(b"".join(json_rows(old)))[0]
        self.assertEqual((migrated["id"], migrated["photo"]), (42, photo))
