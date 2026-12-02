import base64
import hashlib
import os
import subprocess
import time
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

import auto_sign_release as signing
from package_files import PROGRAM
from release_verify import signer

VERSION = "1.7.0"
HEAD = "a" * 40


class ReleaseSignerCase(unittest.TestCase):
    def artifact(self, key):
        package = BytesIO()
        with ZipFile(package, "w") as archive:
            for name in sorted(PROGRAM):
                content = b"fixture"
                if name == "VERSION.txt":
                    content = VERSION.encode()
                elif name == "release-trust.pub":
                    content = key.encode()
                archive.writestr(name, content)
        outer = BytesIO()
        with ZipFile(outer, "w") as archive:
            archive.writestr(f"LOOTVAULT_SIGNED_v{VERSION}.zip", package.getvalue())
        payload = outer.getvalue()
        return payload, {"digest": "sha256:" + hashlib.sha256(payload).hexdigest()}

    def test_artifact_must_match_digest_version_and_local_key(self):
        outer, artifact = self.artifact(signer())
        untrusted, untrusted_artifact = self.artifact("otro")
        with TemporaryDirectory() as work:
            folder = Path(work)
            self.assertTrue(signing.extract_candidate(outer, artifact, VERSION, folder).is_file())
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                signing.extract_candidate(outer + b" ", artifact, VERSION, folder)
            with self.assertRaisesRegex(ValueError, "Release-ZIP"):
                signing.extract_candidate(outer, artifact, "1.8.0", folder)
            with self.assertRaisesRegex(ValueError, "öffentliche Schlüssel"):
                signing.extract_candidate(untrusted, untrusted_artifact, VERSION, folder)

    def test_approval_is_conditional_on_the_exact_main_head(self):
        for version in (VERSION, "2.1.3"):
            with self.subTest(version=version):
                with patch.object(signing, "github_json", return_value={
                    "data": {"createCommitOnBranch": {"commit": {"oid": "b" * 40}}}
                }) as request:
                    self.assertEqual(signing.submit_approval(HEAD, version, b"signature"), "b" * 40)
                called = request.call_args.kwargs["payload"]["variables"]["input"]
                self.assertEqual(called["expectedHeadOid"], HEAD)
                self.assertEqual(called["branch"], {
                    "repositoryNameWithOwner": signing.REPO,
                    "branchName": "main",
                })
                self.assertEqual(called["fileChanges"]["additions"], [{
                    "path": f"release-approvals/v{version}.sig",
                    "contents": base64.b64encode(b"signature").decode(),
                }])

    def test_published_release_never_reaches_signing_agent(self):
        metadata = [
            {"commit": {"sha": HEAD}},
            {"content": base64.b64encode(VERSION.encode()).decode()},
            [{"tag_name": f"v{VERSION}", "draft": False}],
        ]
        with patch.object(signing, "github_json", side_effect=metadata), \
                patch.object(signing, "sign_candidate") as sign:
            self.assertIn("bereits veröffentlicht", signing.sign_latest())
            sign.assert_not_called()

    def test_only_successful_push_of_the_exact_head_is_used(self):
        valid = {
            "id": 7, "head_sha": HEAD, "head_branch": "main",
            "head_repository": {"full_name": signing.REPO},
            "path": signing.WORKFLOW, "event": "push", "conclusion": "success",
        }
        artifact = {"name": signing.ARTIFACT, "expired": False}
        runs = [valid | change for change in (
            {"event": "pull_request"}, {"head_sha": "b" * 40},
            {"head_repository": {"full_name": "other/repo"}},
            {"head_branch": "feature"}, {"conclusion": "failure"}, {},
        )]
        with patch.object(signing, "github_json", side_effect=[
            {"workflow_runs": runs}, {"artifacts": [artifact]}
        ]) as request:
            self.assertEqual(signing.find_artifact(HEAD), artifact)
            self.assertEqual(request.call_count, 2)

    @patch.object(signing.shutil, "which", return_value="gh")
    def test_setup_opens_device_login_without_git_configuration(self, which):
        with patch.object(signing, "github_json", side_effect=[
            RuntimeError("To get started with GitHub CLI, please run: gh auth login"),
            {"permissions": {"push": True}},
        ]) as repo, patch.object(signing.subprocess, "run") as run, \
                patch.object(signing.webbrowser, "open") as browser:
            signing.ensure_github_access()
        browser.assert_called_once_with("https://github.com/login/device")
        run.assert_called_once()
        self.assertEqual(
            run.call_args.args[0],
            ["gh", "auth", "login", "--hostname", "github.com", "--web"],
        )
        self.assertEqual(run.call_args.kwargs["env"]["GH_PROMPT_DISABLED"], "1")
        self.assertEqual(repo.call_count, 2)

    @patch.object(signing.shutil, "which", return_value="gh")
    def test_setup_reuses_successful_oauth_even_if_cli_returns_an_error(self, which):
        with patch.object(signing, "github_json", side_effect=[
            RuntimeError("gh: Bad credentials (HTTP 401)"),
            {"permissions": {"push": True}},
        ]), patch.object(signing.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)), \
                patch.object(signing.webbrowser, "open"):
            signing.ensure_github_access()

    @patch.object(signing.shutil, "which", return_value="gh")
    def test_setup_does_not_open_login_for_other_errors(self, which):
        with patch.object(signing, "github_json", side_effect=RuntimeError("DNS unavailable")), \
                patch.object(signing.subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "DNS unavailable"):
                signing.ensure_github_access()
        run.assert_not_called()

    @patch.object(signing.shutil, "which", return_value="gh")
    def test_setup_rejects_an_account_without_write_access(self, which):
        with patch.object(signing, "github_json", return_value={"permissions": {"push": False}}), \
                patch.object(signing.subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "Schreibzugriff"):
                signing.ensure_github_access()
        run.assert_not_called()

    def test_empty_agent_does_not_require_elevation(self):
        with patch.object(signing.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, b"", b"")):
            self.assertFalse(signing.agent_key_loaded())

    def test_unavailable_agent_is_distinguished_from_empty_agent(self):
        with patch.object(signing.subprocess, "run", return_value=subprocess.CompletedProcess([], 2, b"", b"")):
            with self.assertRaises(signing.AgentUnavailable):
                signing.agent_key_loaded()

    def test_setup_starts_unavailable_service_and_rechecks_agent(self):
        with patch.object(signing, "agent_key_loaded", side_effect=[signing.AgentUnavailable(), False]) as check, \
                patch.object(signing, "start_windows_agent") as start:
            self.assertFalse(signing.prepare_agent())
        start.assert_called_once_with()
        self.assertEqual(check.call_count, 2)

    def test_setup_reuses_reachable_agent(self):
        with patch.object(signing, "agent_key_loaded", return_value=True), \
                patch.object(signing, "start_windows_agent") as start:
            self.assertTrue(signing.prepare_agent())
        start.assert_not_called()

    def test_service_configuration_requests_elevation_only_for_ssh_agent(self):
        with patch.object(signing.Path, "is_file", return_value=True), \
                patch.object(signing, "run") as run:
            signing.start_windows_agent()
        command = run.call_args.args[0][-1]
        self.assertIn("-Verb RunAs -Wait", command)
        encoded = command.split("'-EncodedCommand','")[1].split("'")[0]
        script = base64.b64decode(encoded).decode("utf-16-le")
        self.assertIn("Set-Service -Name ssh-agent -StartupType Automatic", script)
        self.assertIn("Start-Service -Name ssh-agent", script)
        self.assertNotIn("ssh-add", script)

    @unittest.skipUnless(os.environ.get("LOOTVAULT_TEST_AGENT") == "1", "requires a CI SSH agent")
    def test_signing_uses_the_agent_and_verifies_the_result(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            key, socket = folder / "test-key", folder / "agent"
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True
            )
            public = " ".join((folder / "test-key.pub").read_text().split()[:2])
            (folder / "release-trust.pub").write_text(public + "\n", encoding="ascii")
            outer, metadata = self.artifact(public)
            agent = subprocess.Popen(
                ["ssh-agent", "-D", "-a", str(socket)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            try:
                for _ in range(50):
                    if socket.exists() or agent.poll() is not None:
                        break
                    time.sleep(.04)
                with patch.dict(os.environ, {"SSH_AUTH_SOCK": str(socket)}), \
                        patch.object(signing, "ROOT", folder):
                    subprocess.run(["ssh-add", str(key)], check=True, timeout=10)
                    key.unlink()
                    candidate = signing.extract_candidate(outer, metadata, VERSION, folder)
                    signature = signing.sign_candidate(candidate)
                    self.assertTrue(signature.startswith(b"-----BEGIN SSH SIGNATURE-----"))
            finally:
                agent.terminate()
                agent.communicate(timeout=10)
