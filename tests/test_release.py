import hashlib
import io
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import threading
import time
from contextlib import closing
from pathlib import Path
from unittest.mock import patch, Mock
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

    def test_background_apply_restarts_once_without_installer_window(self):
        with patch.object(online_update, "apply_work", return_value="1.4.0") as work, \
             patch.object(online_update.subprocess, "Popen") as launch, \
             patch.object(online_update, "message") as dialog:
            self.assertTrue(online_update.apply(self.root, 123, 456))
            args = work.call_args.args
            self.assertEqual(args[:3], (self.root, 123, 456))
            launch.assert_called_once_with([str(self.root / "LOOTVAULT.exe")], cwd=str(self.root), close_fds=True)
            dialog.assert_not_called()

    def test_background_apply_failure_never_restarts(self):
        with patch.object(online_update, "apply_work", side_effect=OSError("Rollback unvollständig")), \
             patch.object(online_update.subprocess, "Popen") as launch, \
             patch.object(online_update, "message") as dialog:
            self.assertFalse(online_update.apply(self.root, 123, 456))
            launch.assert_not_called()
            dialog.assert_called_once()

    def test_background_apply_restart_failure_reports_error(self):
        with patch.object(online_update, "apply_work", return_value="1.4.0"), \
             patch.object(online_update.subprocess, "Popen", side_effect=OSError("start error")) as launch, \
             patch.object(online_update, "message") as dialog:
            self.assertFalse(online_update.apply(self.root, 123, 456))
            launch.assert_called_once()
            dialog.assert_called_once()
            self.assertIn("Neustart fehlgeschlagen", (self.root / "update.log").read_text())

    def test_prefetch_downloads_without_install_and_reuses_verified_cache(self):
        release = {"version": "1.4.0", "notes": "Test", "size": 1, "sha256": "test"}
        started, finish = threading.Event(), threading.Event()
        def fetch(rel, dest, progress):
            started.set()
            if not finish.wait(5):
                raise RuntimeError("timeout")
            dest.write_bytes(b"x")
            signature_path(dest).write_bytes(b"sig")
        restart = Mock()
        with patch.object(online_update, "stage") as install:
            bridge = online_update.SettingsBridge(self.root, lambda: True, threading.Lock(), restart,
                                                  Mock(return_value=release), install, prefetch=fetch)
            self.assertEqual(bridge.update_check()["status"], "downloading")
            self.assertTrue(started.wait(3))
            self.assertFalse(bridge.update_install("1.4.0")["ok"])
            install.assert_not_called()
            restart.assert_not_called()
            finish.set()
            for _ in range(300):
                if bridge.update_snapshot().get("downloaded"): break
                time.sleep(.01)
            self.assertTrue(bridge.update_snapshot()["downloaded"])
            self.assertEqual(bridge.update_check()["status"], "available")
            cached = bridge._cache[2]
            self.assertTrue(cached.exists())
            self.assertTrue(bridge.update_install("1.4.0")["ok"])
            self.assertEqual(install.call_args.kwargs["cached"], cached)
            restart.assert_called_once()
            self.assertFalse(cached.exists())

    def test_disabling_updates_cancels_the_active_prefetch(self):
        release = {"version": "1.4.0", "size": 2}
        started, resume, consumed = [threading.Event() for _ in range(3)]
        paths = []

        def fetch(rel, dest, progress):
            paths.append(dest)
            dest.write_bytes(b"x")
            progress("Download", 1, 2, "Teilpaket")
            started.set()
            if not resume.wait(5):
                raise RuntimeError("test timeout")
            progress("Download", 2, 2, "Nächster Block")
            consumed.set()

        install, restart = Mock(), Mock()
        bridge = online_update.SettingsBridge(
            self.root, lambda: True, threading.Lock(), restart,
            Mock(return_value=release), install, prefetch=fetch,
        )
        threads = []

        def make_worker(**kwargs):
            worker = threading.Thread(**kwargs)
            threads.append(worker)
            return worker

        with patch.object(online_update, "Thread", side_effect=make_worker):
            self.assertEqual(bridge.update_check()["status"], "downloading")
            try:
                self.assertTrue(started.wait(3))
                result = bridge.update_save({"enabled": False})
                self.assertEqual(result["status"], "disabled")
            finally:
                resume.set()
            # Wait for the worker and its temporary directory cleanup.
            self.assertEqual(len(threads), 1)
            threads[0].join(5)
            self.assertFalse(threads[0].is_alive())
            self.assertFalse(paths[0].parent.exists())
        self.assertFalse(consumed.is_set())
        self.assertEqual(bridge.update_snapshot()["status"], "disabled")
        self.assertEqual(bridge.update_snapshot()["progress"], {})
        self.assertIsNone(bridge._cache)
        install.assert_not_called()
        restart.assert_not_called()

    def test_prefetch_failure_does_not_install(self):
        release = {"version": "1.4.0", "notes": "Test", "size": 1}
        restart, install = Mock(), Mock()
        bridge = online_update.SettingsBridge(self.root, lambda: True, threading.Lock(), restart,
            Mock(return_value=release), install, prefetch=Mock(side_effect=OSError("offline")))
        bridge.update_check()
        for _ in range(300):
            if bridge.update_snapshot().get("download_error"): break
            time.sleep(.01)
        snap = bridge.update_snapshot()
        self.assertEqual(snap["status"], "available")
        self.assertFalse(snap["downloaded"])
        self.assertIn("offline", snap["download_error"])
        restart.assert_not_called()
        install.assert_not_called()

    def test_settings_migrate_auto_to_confirmation(self):
        (self.root/online_update.CONFIG).write_text('{"enabled":true,"mode":"auto"}')
        self.assertEqual(online_update.read_settings(self.root)["mode"],"ask")
        self.assertTrue(online_update.read_settings(self.root)["startup_check"])

    def test_startup_check_is_nonblocking_shared_and_never_installs(self):
        allowed = Mock(return_value=True)
        busy = threading.Lock()
        requested, finish = threading.Event(), threading.Event()
        release = {"version": "1.4.0", "notes": "Test release", "size": 100}

        def lookup(config, current):
            requested.set()
            if not finish.wait(5):
                raise RuntimeError("test timeout")
            return release

        finder = Mock(side_effect=lookup)
        install, restart = Mock(), Mock()
        bridge = online_update.SettingsBridge(self.root, allowed, busy, restart, finder, install)
        thread = threading.Thread(target=bridge._startup_check)
        thread.start()
        try:
            self.assertTrue(requested.wait(3))
            self.assertEqual(bridge.update_snapshot()["status"], "checking")
            self.assertFalse(busy.locked())
            self.assertEqual(bridge.update_check()["status"], "checking")
            self.assertEqual(finder.call_count, 1)
            install.assert_not_called()
        finally:
            finish.set()
            thread.join(5)
        snap = bridge.update_snapshot()
        self.assertEqual([snap["status"], snap["current"], snap["version"]], ["available", "1.3.0", "1.4.0"])
        self.assertEqual(snap["notes"], "Test release")
        self.assertTrue(snap["last_checked"])
        self.assertEqual(bridge._startup_check()["status"], "available")
        self.assertEqual(finder.call_count, 1)
        self.assertFalse(bridge.update_install("9.9.9")["ok"])
        install.assert_not_called()
        self.assertTrue(bridge.update_install("1.4.0")["ok"])
        install.assert_called_once_with(self.root, release)
        restart.assert_called_once()
        allowed.return_value = False
        for result in (bridge.update_snapshot(), bridge.update_check(), bridge.update_install("1.4.0")):
            self.assertFalse(result["ok"])

    def test_startup_optout_manual_check_offline_and_retry(self):
        finder = Mock(return_value=None)
        restart, install = Mock(), Mock()
        bridge = online_update.SettingsBridge(self.root, lambda: True, threading.Lock(), restart, finder, install)
        online_update.save_settings({"enabled": True, "startup_check": False, "mode": "ask"}, self.root)
        self.assertEqual(bridge._startup_check()["status"], "startup_disabled")
        finder.assert_not_called()
        self.assertFalse(bridge.update_snapshot()["settings"]["startup_check"])
        finder.side_effect = OSError("offline")
        result = bridge.update_check()
        self.assertEqual(result["status"], "error")
        self.assertIn("offline", result["error"])
        finder.side_effect = None
        self.assertEqual(bridge.update_check()["status"], "current")
        self.assertEqual(finder.call_count, 2)
        self.assertTrue(bridge.update_save({"enabled": False, "startup_check": True, "mode": "ask"})["ok"])
        self.assertEqual(bridge.update_check()["status"], "disabled")
        self.assertEqual(finder.call_count, 2)
        restart.assert_not_called()
        install.assert_not_called()

    def test_changing_settings_invalidates_inflight_result(self):
        requested, finish = threading.Event(), threading.Event()

        def lookup(config, current):
            requested.set()
            if not finish.wait(5):
                raise RuntimeError("timeout")
            return {"version": "1.4.0", "notes": "obsolete", "size": 100}

        bridge = online_update.SettingsBridge(self.root, lambda: True, threading.Lock(), Mock(), lookup, Mock())
        thread = threading.Thread(target=bridge._startup_check)
        thread.start()
        try:
            self.assertTrue(requested.wait(3))
            result = bridge.update_save({"enabled": False, "startup_check": False, "mode": "ask"})
            self.assertEqual(result["status"], "disabled")
        finally:
            finish.set()
            thread.join(5)
        self.assertEqual(bridge.update_snapshot()["status"], "disabled")
        self.assertIsNone(bridge.pending)
        self.assertFalse(bridge.update_install("1.4.0")["ok"])

    def test_install_error_is_retryable_and_restart_is_only_on_success(self):
        release = {"version": "1.4.0", "notes": "Test", "size": 1}
        install = Mock(side_effect=OSError("download failed"))
        restart = Mock()
        bridge = online_update.SettingsBridge(self.root, lambda: True, threading.Lock(), restart, Mock(return_value=release), install)
        self.assertEqual(bridge.update_check()["status"], "available")
        self.assertFalse(bridge.update_install("1.4.0")["ok"])
        self.assertEqual(bridge.update_snapshot()["status"], "available")
        restart.assert_not_called()
        install.side_effect = None
        self.assertTrue(bridge.update_install("1.4.0")["ok"])
        restart.assert_called_once()

    def test_integrated_success_schedules_restart_only_once(self):
        # The native Tk window is represented by controls; no real EXE starts.
        from manual_update import UpdateWindow
        ui = Mock()
        ui.root = self.root
        callbacks = {}
        ui.button.side_effect = lambda label, callback, *args: callbacks.setdefault(label, callback)
        UpdateWindow.finish(ui, "1.4.0", auto_restart=True)
        delay, automatic = ui.window.after.call_args.args
        self.assertEqual(delay, 1200)
        with patch("manual_update.subprocess.Popen") as launch:
            automatic()
            callbacks["LOOTVAULT starten"]()
            launch.assert_called_once_with([str(self.root / "LOOTVAULT.exe")], cwd=str(self.root), close_fds=True)
        ui.close.assert_called_once()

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
