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
        stack.enter_context(patch.multiple(app, DATA=directory,DB=directory/"lootvault.db",AUTH=VaultAuth(directory),catalog_cache=None))
        self.client=stack.enter_context(TestClient(app.app))
        self.assertEqual(self.client.post("/login",json={"password":password}).status_code,200)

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
        token=c.post("/api/creator/start",json={"month":item["month"]}).json()["token"]
        try:
            self.assertEqual(c.get("/overlay/"+token+"/current").json()["total"],3.55)
            self.assertEqual(c.get("/overlay/"+token+"/photo").status_code,200)
        finally: c.post("/api/creator/stop")
        current=c.get(path).json()["version"]
        self.assertEqual(c.delete(path,headers={"If-Match":current}).status_code,200)
        trash=c.get("/api/trash").json()[0]
        self.assertEqual(c.delete(f"/api/trash/{item_id}",headers={"If-Match":trash["version"]}).status_code,200)
        self.assertEqual(c.get("/api/trash").json(),[])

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
