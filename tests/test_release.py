import hashlib
import io
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import online_update
import update_install
from package_files import PROGRAM
from release_verify import NAMESPACE, signature_path, verify


class ReleaseCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.root = self.directory / "vault"
        self.root.mkdir()
        (self.root/"VERSION.txt").write_text("1.3.0\n")
        self.package = self.directory/"payload.zip"
        self.key=self.directory/"test-key"

    def signing(self):
        subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(self.key)],check=True)
        shutil.copyfile(str(self.key)+".pub",self.root/"release-trust.pub")

    def pack(self, *, version="1.4.0", extra=None, omit=None):
        with ZipFile(self.package,"w") as archive:
            for name in sorted(PROGRAM - set(omit or [])):
                content=(version+"\n").encode() if name=="VERSION.txt" else b"release fixture"
                if name=="release-trust.pub" and (self.root/name).exists():
                    content=(self.root/name).read_bytes()
                archive.writestr(name,content)
            if extra: archive.writestr(extra,b"fixture")

    def sign(self):
        signature_path(self.package).unlink(missing_ok=True)
        subprocess.run(["ssh-keygen","-Y","sign","-n",NAMESPACE,"-f",str(self.key),str(self.package)],check=True,capture_output=True)

    def test_exact_package_required_and_archive_members(self):
        self.pack()
        update_install.validate_archive(self.package,"1.4.0")
        with self.assertRaises(ValueError): update_install.validate_archive(self.package,"1.3.0")
        for extra in ("release-notes.md","login.secret","../outside.txt"):
            self.pack(extra=extra)
            with self.assertRaises(ValueError): update_install.validate_archive(self.package,"1.4.0")
        self.pack(omit=["assets/index.js"])
        with self.assertRaises(ValueError): update_install.validate_archive(self.package,"1.4.0")

    def test_signed_install_backup_and_rollback(self):
        self.signing()
        self.pack()
        (self.root/"app.py").write_text("old app")
        with closing(sqlite3.connect(self.root/"lootvault.db")) as db,db:
            db.execute("CREATE TABLE inventory(value)")
            db.execute("INSERT INTO inventory VALUES('keep')")
        with patch.dict(os.environ,{"LOOTVAULT_DATA":str(self.root)}):
            with self.assertRaises(ValueError): update_install.install(self.package,self.root,"1.4.0")
            self.sign()
            verify(self.package,self.root)
            original=os.replace
            def interrupted(src,dst):
                if Path(dst).resolve()==(self.root/"index.html").resolve() and "new" in Path(src).parts:
                    raise OSError("Staged update interrupted")
                return original(src,dst)
            with patch.object(update_install.os,"replace",side_effect=interrupted):
                with self.assertRaises(OSError): update_install.install(self.package,self.root,"1.4.0")
            self.assertEqual((self.root/"app.py").read_text(),"old app")
            self.assertEqual((self.root/"VERSION.txt").read_text().strip(),"1.3.0")
            old=update_install.install(self.package,self.root,"1.4.0")
            self.assertTrue((old/"completed").exists())
            with closing(sqlite3.connect(old/"lootvault.db")) as db:
                self.assertEqual(db.execute("SELECT value FROM inventory").fetchone()[0],"keep")
            self.assertEqual((self.root/"VERSION.txt").read_text().strip(),"1.4.0")
            self.pack(version="1.3.0")
            with self.assertRaises(ValueError): verify(self.package,self.root)
            self.sign()
            with self.assertRaises(ValueError): update_install.install(self.package,self.root,"1.3.0")

    def test_settings_migrate_auto_to_confirmation(self):
        (self.root/online_update.CONFIG).write_text('{"enabled":true,"mode":"auto"}')
        self.assertEqual(online_update.read_settings(self.root)["mode"],"ask")

    def test_retention_preserves_user_files(self):
        folder=self.directory / "backups"
        folder.mkdir()
        manual=folder/"manual-1.db"
        manual.touch()
        for i in range(7):
            (folder/f"before-update-20261130-01000{i}-abc.db").touch()
        update_install.prune_update_backups(folder,self.directory/"empty")
        self.assertEqual(len(list(folder.glob("before-update*"))),5)
        self.assertTrue(manual.exists())
