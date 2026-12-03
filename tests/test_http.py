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


class HttpCase(unittest.TestCase):
    def setUp(self):
        stack=self.enterContext(ExitStack()) if hasattr(self,"enterContext") else ExitStack()
        self.addCleanup(stack.close)
        directory=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        password=secrets.token_urlsafe(16)
        stack.enter_context(patch.dict(os.environ, {"LOOTVAULT_PASSWORD":password,"LOOTVAULT_LOCAL_ONLY":"","LOOTVAULT_EXTERNAL_BACKUP":""}))
        stack.enter_context(patch.multiple(app, DATA=directory,DB=directory/"lootvault.db",AUTH=VaultAuth(directory),catalog_cache=None,creator=("", ""),scan_event=None,camera_frame=None))
        self.client=stack.enter_context(TestClient(app.app))
        self.assertEqual(self.client.post("/login",json={"password":password}).status_code,200)

    def test_account_display_name(self):
        c = self.client
        self.assertEqual(c.get("/api/account").json()["display_name"], "Lokales Konto")
        self.assertEqual(c.put("/api/account", json={"display_name": " xDScSimon "}).json()["display_name"], "xDScSimon")
        self.assertEqual(c.get("/api/account").json()["display_name"], "xDScSimon")
        self.assertEqual(c.put("/api/account", json={"display_name": "   "}).status_code, 422)
        public = TestClient(app.app)
        self.addCleanup(public.close)
        self.assertEqual(public.get("/api/account").status_code, 401)
        self.assertEqual(public.put("/api/account", json={"display_name": "Other"}).status_code, 401)

    def test_privacy_blocks_direct_requests_and_keeps_inventory_lookup(self):
        c=self.client
        self.assertTrue(c.get("/api/config").json()["local"])
        code="12345678"
        with patch("urllib.request.urlopen",side_effect=AssertionError("unexpected network")), patch("web_research.research",side_effect=AssertionError("unexpected research")):
            self.assertEqual(c.get("/api/lookup/"+code+"?local=false").json()["local_only"],True)
            self.assertEqual(c.post("/api/research",json={"barcode":code}).status_code,403)
            self.assertEqual(c.post("/api/identify",json={"photo":""}).status_code,403)
            self.assertEqual(c.post("/api/items",json={"name":"Test","month":"2026-11","barcode":code}).status_code,200)
            self.assertEqual(c.get("/api/lookup/"+code).json()["source"],"Inventar")
        self.assertEqual(c.put("/api/config",json={"local":False,"ean_online":False}).status_code,200)
        with patch("web_research.research",return_value={"results":[]}) as research:
            self.assertEqual(c.post("/api/research",json={"name":"Tasse","barcode":"99887766"}).status_code,200)
            research.assert_called_once_with("Tasse","","")
        c.put("/api/config",json={"local":False,"ean_online":True})
        with patch.object(app.urllib.request,"urlopen") as opener:
            opener.return_value.__enter__.return_value.read.return_value=b'{"product":{"product_name":"Becher"}}'
            self.assertEqual(c.get("/api/lookup/99887766").json()["name"],"Becher")
            self.assertEqual(opener.call_count,1)
        with patch.dict(os.environ, {"LOOTVAULT_LOCAL_ONLY":"1"}):
            self.assertEqual(c.put("/api/config",json={"local":False,"ean_online":True}).status_code,403)
            self.assertTrue(c.get("/api/config").json()["local"])

    def test_versions_groups_photos_and_overlay(self):
        c=self.client
        im=io.BytesIO()
        Image.new("RGB",(20,14),"violet").save(im,"PNG")
        url="data:image/png;base64,"+base64.b64encode(im.getvalue()).decode()
        item={"month":"2026-11","name":"Becher","price":3.55,"photo":url}
        item_id=c.post("/api/items",json=item).json()["id"]
        path=f"/api/items/{item_id}"
        entry=c.get("/api/catalog").json()["items"][0]
        self.assertNotIn("photo",entry)
        photo=c.get(path+"/photo",params={"thumb":"true","v":entry["photo_key"]})
        self.assertEqual(photo.headers["content-type"],"image/jpeg")
        self.assertIn("immutable",photo.headers["cache-control"])
        self.assertEqual(c.get(path+"/photo?v=outdated").status_code,404)
        for method,suffix,data in [("PUT","",item),("DELETE","",None),("PATCH","/stock",{"in_stock":False}),("PATCH","/group",{"inventory_group":"Giveaway"})]:
            self.assertEqual(c.request(method,path+suffix,json=data).status_code,428)
            self.assertEqual(c.request(method,path+suffix,json=data,headers={"If-Match":"old"}).status_code,409)
        self.assertEqual(c.patch(path+"/group",json={"inventory_group":"Giveaway"},headers={"If-Match":entry["version"]}).status_code,200)
        self.assertEqual(c.get(path).json()["status"],"Giveaway")
        current=c.get(path).json()["version"]
        self.assertEqual(c.delete(path,headers={"If-Match":current}).status_code,200)
        trash=c.get("/api/trash").json()[0]
        self.assertEqual(c.delete(f"/api/trash/{item_id}",headers={"If-Match":trash["version"]}).status_code,200)
        self.assertEqual(c.get("/api/trash").json(),[])

    def test_price_provenance_requires_a_value_and_tracks_price_edits(self):
        c = self.client
        item = {"month": "2026-11", "name": "Becher"}
        item_id = c.post("/api/items", json=item).json()["id"]
        path = f"/api/items/{item_id}"
        classify = path + "/price-basis"
        version = c.get(path).json()["version"]
        estimate = {"basis": "estimate"}
        self.assertEqual(c.patch(classify, json=estimate).status_code, 428)
        self.assertEqual(c.patch(classify, json=estimate, headers={"If-Match": version}).status_code, 422)
        item["price"] = 0  # Zero is an explicitly entered price, not missing.
        self.assertEqual(c.put(path, json=item, headers={"If-Match": version}).status_code, 200)
        row = c.get("/api/catalog").json()["items"][0]
        self.assertEqual(row["price_basis"], "unknown")
        self.assertEqual(c.patch(classify, json=estimate, headers={"If-Match": version}).status_code, 409)
        updated = c.patch(classify, json=estimate, headers={"If-Match": row["version"]})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(c.get("/api/catalog").json()["items"][0]["price_basis"], "estimate")
        self.assertEqual(c.put(path, json={**item, "name": "Test"}, headers={"If-Match": updated.json()["version"]}).status_code, 200)
        row = c.get(path).json()
        self.assertEqual(row["price_basis"], "estimate")
        self.assertEqual(c.put(path, json={**item, "price": 14.99}, headers={"If-Match": row["version"]}).status_code, 200)
        self.assertEqual(c.get(path).json()["price_basis"], "unknown")
        with TestClient(app.app) as public:
            self.assertEqual(public.patch(classify, json=estimate).status_code, 401)

    def test_scan_overlay_exposes_only_the_current_explicit_scan(self):
        c = self.client
        code = "4006381333931"
        second = "5901234123457"
        im = io.BytesIO()
        Image.new("RGB", (20, 14), "violet").save(im, "PNG")
        photo = "data:image/png;base64," + base64.b64encode(im.getvalue()).decode()
        known = {"month": "2026-10", "name": "Passender Becher", "barcode": code,
                 "price": 3.55, "franchise": "Testserie", "category": "Tasse", "notes": "vertraulich", "photo": photo}
        self.assertEqual(c.post("/api/items", json=known).status_code, 200)
        self.assertEqual(c.post("/api/items", json={"month": "2026-11", "name": "Privater Artikel",
                                                 "barcode": "12345678", "price": 99}).status_code, 200)
        self.assertIsNone(c.post("/api/creator/scan", json={"barcode": code}).json()["id"])
        token = c.post("/api/creator/start", json={"month": "2026-11"}).json()["token"]
        self.assertEqual(token, c.post("/api/creator/start", json={}).json()["token"])
        path = "/overlay/" + token
        # Public OBS browser source, without the authenticated user's cookies.
        public = TestClient(app.app)
        self.addCleanup(public.close)
        self.assertEqual(public.get(path + "/current").json(), {"item": None})
        self.assertEqual(public.get(path + "/photo").status_code, 404)
        self.assertEqual(public.post("/api/creator/scan", json={"barcode": code}).status_code, 401)
        self.assertEqual(c.post("/api/creator/scan", json={"barcode": "bad"}).status_code, 422)
        self.assertEqual(c.get("/api/lookup/" + code).status_code, 200)
        self.assertIsNone(public.get(path + "/current").json()["item"])

        eid = c.post("/api/creator/scan", json={"barcode": code}).json()["id"]
        result = public.get(path + "/current").json()
        item = result["item"]
        self.assertEqual(item["id"], eid)
        self.assertEqual(item["barcode"], code)
        self.assertEqual(item["name"], known["name"])
        self.assertEqual(item["price"], 3.55)
        self.assertEqual(set(result), {"item", "age"})
        self.assertEqual(set(item), {"id", "barcode", "name", "franchise", "category", "price", "photo", "photo_key"})
        self.assertEqual(item["franchise"], "Testserie")
        self.assertEqual(item["category"], "Tasse")
        self.assertGreaterEqual(result["age"], 0)
        photo_url = path + "/photo?v=" + item["photo_key"]
        self.assertEqual(public.get(photo_url).status_code, 200)
        self.assertEqual(public.get(photo_url).headers["Cache-Control"], "no-store")
        self.assertEqual(public.get(path + "/photo?v=old").status_code, 404)
        c.post("/api/items", json={"month": "2026-11", "name": "Neu gespeichert"})
        self.assertEqual(public.get(path + "/current").json()["item"]["id"], eid)

        # New and repeated scans replace the event, not just the item ID.
        new = c.post("/api/creator/scan", json={"barcode": second}).json()["id"]
        item = public.get(path + "/current").json()["item"]
        self.assertEqual([item["id"], item["barcode"], item["name"], item["photo"]],
                         [new, second, "", False])
        self.assertIsNone(item["price"])
        self.assertEqual(public.get(photo_url).status_code, 404)
        self.assertEqual(c.patch("/api/creator/scan/" + eid, json={"name": "Verspätet"}).status_code, 409)
        self.assertEqual(public.patch("/api/creator/scan/" + new, json={"name": "Fremd"}).status_code, 401)
        self.assertEqual(c.patch("/api/creator/scan/" + new, json={"photo": "invalid"}).status_code, 400)
        self.assertEqual(c.patch("/api/creator/scan/" + new, json={
            "name": "Neuer Fund", "franchise": "Neue Serie", "category": "Figur",
            "photo": photo, "price": 9.99, "sequence": 2, "notes": "privat"
        }).status_code, 200)
        item = public.get(path + "/current").json()["item"]
        self.assertEqual(item["name"], "Neuer Fund")
        self.assertEqual(item["franchise"], "Neue Serie")
        self.assertEqual(item["category"], "Figur")
        self.assertEqual(item["price"], 9.99)
        self.assertNotIn("notes", item)
        self.assertEqual(public.get(path + "/photo?v=" + item["photo_key"]).status_code, 200)
        # Delayed request for the same scan may not revert newer edits.
        self.assertEqual(c.patch("/api/creator/scan/" + new, json={"name": "Alt", "sequence": 1}).status_code, 409)
        old_published = app.scan_event["published"]
        self.assertEqual(c.patch("/api/creator/scan/" + new, json={"name": "Neuer Fund", "sequence": 3}).status_code, 200)
        self.assertEqual(app.scan_event["published"], old_published)
        self.assertEqual(c.patch("/api/creator/scan/" + new, json={"price": None, "photo": "", "sequence": 4}).status_code, 200)
        corrected = public.get(path + "/current").json()["item"]
        self.assertIsNone(corrected["price"])
        self.assertFalse(corrected["photo"])
        self.assertEqual(public.get(path + "/photo?v=" + item["photo_key"]).status_code, 404)
        self.assertNotEqual(c.post("/api/creator/scan", json={"barcode": second}).json()["id"], new)

        self.assertEqual(c.delete("/api/creator/scan").status_code, 200)
        self.assertIsNone(public.get(path + "/current").json()["item"])
        self.assertEqual(c.patch("/api/creator/scan/" + new, json={"name": "Verspätet"}).status_code, 409)
        self.assertEqual(c.post("/api/creator/stop").status_code, 200)
        self.assertEqual(public.get(path + "/current").status_code, 404)
        self.assertEqual(public.get(path + "/photo?v=" + item["photo_key"]).status_code, 404)
        fresh = c.post("/api/creator/start", json={}).json()["token"]
        self.assertNotEqual(fresh, token)
        self.assertIsNone(public.get("/overlay/" + fresh + "/current").json()["item"])

    def test_headers_asset_login_and_logout(self):
        c=self.client
        home=c.get("/")
        self.assertIn(app.VERSION,home.text)
        self.assertIn("script-src 'self'", home.headers["content-security-policy"])
        self.assertIn("/assets/index.js",home.text)
        self.assertEqual(c.get("/assets/index.js").status_code,200)
        self.assertFalse(c.get("/api/addresses").json()["addresses"])
        cookie=c.cookies.get("lv_session")
        self.assertEqual(c.post("/api/logout").status_code,200)
        self.assertEqual(c.get("/api/catalog",headers={"Cookie":"lv_session="+cookie}).status_code,401)
