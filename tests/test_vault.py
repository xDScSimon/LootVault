"""Run with python -m pytest. All tests use disposable data directories."""
import base64
import hashlib
import io
import json
import os
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from vault_auth import VaultAuth, token_id
from vault_inventory import Item, catalog_rows, database, initialize, public_row, transition, with_images, write_item
from vault_transfer import csv_rows, import_backup, json_rows, snapshot


def photo():
    out = io.BytesIO()
    Image.new("RGB", (22, 14), "#62b85e").save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


class VaultCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "lootvault.db"
        self.env = patch.dict(os.environ, {"LOOTVAULT_PASSWORD":"", "LOOTVAULT_LOCAL_ONLY":""})
        self.env.start()
        self.addCleanup(self.env.stop)

    def init(self):
        initialize(self.db, lambda path: snapshot(self.db, path))

    def test_password_migration_sessions_logout_reset_and_expiry(self):
        old = self.root / "login.secret"
        old.write_text("älteresPasswort", encoding="utf-16")
        auth = VaultAuth(self.root)
        self.assertTrue(auth.initialize())
        self.assertFalse(old.exists())
        a, b = auth.login("älteresPasswort"), auth.login("älteresPasswort")
        self.assertNotEqual(a,b)
        with auth.connection() as conn:
            self.assertTrue(conn.execute("SELECT local_hash FROM credentials").fetchone()[0].startswith("scrypt-"))
            self.assertNotIn(a, [r[0] for r in conn.execute("SELECT digest FROM sessions")])
        auth.logout(a)
        self.assertFalse(auth.valid(a))
        self.assertTrue(auth.valid(b))
        with auth.connection(write=True) as conn:
            conn.execute("UPDATE sessions SET expires=0 WHERE digest=?", (token_id(b),))
        self.assertFalse(auth.valid(b))
        c = auth.login("älteresPasswort")
        auth.set_password("neuesPasswort", old="älteresPasswort")
        self.assertFalse(auth.valid(c))
        self.assertIsNone(auth.login("älteresPasswort"))
        self.assertTrue(auth.valid(auth.login("neuesPasswort")))
        self.assertTrue(auth.initialize())

    def test_privacy_persists_and_environment_locks(self):
        auth = VaultAuth(self.root)
        self.assertFalse(auth.initialize())
        self.assertTrue(auth.privacy()["local"])
        auth.set_privacy(False,False)
        self.assertFalse(VaultAuth(self.root).privacy()["local"])
        with patch.dict(os.environ, {"LOOTVAULT_LOCAL_ONLY":"1"}):
            self.assertTrue(auth.privacy()["local"])
            with self.assertRaises(ValueError):
                auth.set_privacy(False,True)

    def test_transitions(self):
        for args, result in [
            ((None,"Giveaway",True),("Giveaway","Sammlung")),
            ((None,"Verkauft",True),("Nicht mehr vorhanden","Verkauft")),
            ((None,"Wunschliste",False),("Wunschliste","Sammlung")),
            (("Behalten","Verkauft",False),("Behalten","Sammlung")),
            (("Behalten","Tausch",True),("Behalten","Tausch")),
            (("Nicht mehr vorhanden","Giveaway",True),("Nicht mehr vorhanden","Sammlung")),
        ]:
            with self.subTest(args=args): self.assertEqual(transition(*args),result)

    def test_old_schema_transactional_migration_and_backups(self):
        url = photo()
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("CREATE TABLE items(id INTEGER PRIMARY KEY,month TEXT,name TEXT,qty INTEGER,price REAL,status TEXT,photo TEXT)")
            conn.execute("INSERT INTO items VALUES(27,'2026-11','Tasse',2,1.235,'Verkauft',?)",(url,))
        self.init()
        self.init()
        snapshots = list((self.root/"backups").glob("before-migration-*.db"))
        self.assertEqual(len(snapshots),1)
        self.assertEqual(json.loads(b"".join(json_rows(snapshots[0])))[0]["photo"],url)
        with database(self.db) as c:
            row=c.execute("SELECT * FROM items").fetchone()
            self.assertEqual((row["id"],row["price_cents"],row["inventory_group"]),(27,124,"Nicht mehr vorhanden"))
            self.assertNotIn("photo",row.keys())
            self.assertNotIn("in_stock",row.keys())
            self.assertEqual(c.execute("PRAGMA journal_mode").fetchone()[0],"wal")
            self.assertEqual(with_images(c,row)["photo"],url)
            self.assertEqual(len(catalog_rows(c)[0]["photo_key"]),64)
        self.assertEqual(json.loads(b"".join(json_rows(self.db)))[0]["id"],27)

    def test_migration_error_keeps_original(self):
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute("CREATE TABLE items(id INTEGER PRIMARY KEY, month TEXT, name TEXT, qty INTEGER, photo TEXT)")
            c.execute("INSERT INTO items VALUES(1,'2026-11','Tasse',1,'unlesbar')")
        with self.assertRaisesRegex(RuntimeError, "Artikel 1"): self.init()
        with database(self.db) as c:
            self.assertEqual(c.execute("SELECT photo FROM items").fetchone()[0],"unlesbar")
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],0)

    def test_stream_roundtrip_includes_photos_trash_and_ids(self):
        self.init()
        url=photo()
        with database(self.db) as c:
            item=Item(month="2026-11",name="=Tasse",price="0.10",photo=url,extra_photos=json.dumps([url]))
            write_item(c,item.model_dump(),item_id=9)
            write_item(c,item.model_dump(),item_id=14,deleted=True)
        csv="".join(csv_rows(self.db))
        self.assertNotIn("base64",csv)
        self.assertIn("'=Tasse",csv)
        raw=b"".join(json_rows(self.db))
        package=self.root/"backup.json"
        package.write_bytes(raw)
        import_backup(package,self.db,self.root/"incoming.db")
        exported=json.loads(b"".join(json_rows(self.db)))
        self.assertEqual([x["id"] for x in exported],[9,14])
        self.assertEqual(exported[0]["photo"],url)
        self.assertEqual(json.loads(exported[0]["extra_photos"]),[url])
        self.assertTrue(exported[1]["deleted"])
        package.write_bytes(b'[{"not_an_item":true}]')
        with self.assertRaises(ValueError): import_backup(package,self.db,self.root/"invalid.db")
        self.assertEqual(exported,json.loads(b"".join(json_rows(self.db))))
        self.assertEqual(len(list((self.root/"backups").glob("before-restore*"))),1)


if __name__=="__main__":
    unittest.main()
