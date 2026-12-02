"""Sign eligible LootVault release builds with the local OpenSSH agent."""

import argparse
import base64
import hashlib
import io
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import webbrowser
from zipfile import ZipFile

from release_verify import MAX_ZIP, NAMESPACE, signature_path, signer, verify
from update_install import validate_archive

ROOT = Path(__file__).resolve().parent
REPO = "xDScSimon/LootVault"
BRANCH = "main"
WORKFLOW = ".github/workflows/release.yml"
ARTIFACT = "windows-package"
OUTER_LIMIT = MAX_ZIP + 5_000_000
TASK_NAME = "LootVault-ReleaseSigner"
VERSION_PATTERN = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
APPROVAL_MUTATION = """
mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) { commit { oid } }
}
"""


def run(command, *, payload=None, timeout=90, interactive=False):
    if interactive:
        subprocess.run(command, timeout=timeout, check=True)
        return b""
    result = subprocess.run(
        command,
        input=payload or b"",
        capture_output=True,
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        detail = result.stderr.decode(errors="replace").strip()
        raise RuntimeError(detail or f"{Path(command[0]).name} meldet Fehler {result.returncode}.")
    return result.stdout


def github(endpoint, *, payload=None):
    command = ["gh", "api", "--hostname", "github.com", endpoint]
    if payload is not None:
        command.extend(["--input", "-"])
    return run(command, payload=json.dumps(payload).encode() if payload is not None else None)


def github_json(endpoint, *, payload=None):
    return json.loads(github(endpoint, payload=payload))


def get_version(head):
    file = github_json(f"repos/{REPO}/contents/VERSION.txt?ref={head}")
    version = base64.b64decode(file["content"]).decode("utf-8-sig").strip()
    if not VERSION_PATTERN.fullmatch(version):
        raise ValueError("VERSION.txt enthält keine gültige Release-Version.")
    return version


def find_artifact(head):
    runs = github_json(
        f"repos/{REPO}/actions/workflows/release.yml/runs"
        f"?branch={BRANCH}&event=push&head_sha={head}&status=success&per_page=20"
    )["workflow_runs"]
    for entry in runs:
        if (
            entry["head_sha"] != head
            or entry["head_branch"] != BRANCH
            or (entry.get("head_repository") or {}).get("full_name") != REPO
            or entry["path"].split("@")[0] != WORKFLOW
            or entry["event"] != "push"
            or entry["conclusion"] != "success"
        ):
            continue
        artifacts = github_json(
            f"repos/{REPO}/actions/runs/{entry['id']}/artifacts?name={ARTIFACT}"
        )["artifacts"]
        current = [item for item in artifacts if item["name"] == ARTIFACT and not item["expired"]]
        if len(current) == 1:
            return current[0]
    return None


def extract_candidate(outer, artifact, version, directory):
    digest = "sha256:" + hashlib.sha256(outer).hexdigest()
    if not 0 < len(outer) <= OUTER_LIMIT or digest != artifact.get("digest"):
        raise ValueError("Der Download stimmt nicht mit der SHA-256 des GitHub-Artefakts überein.")
    name = f"LOOTVAULT_SIGNED_v{version}.zip"
    candidate = directory / name
    with ZipFile(io.BytesIO(outer)) as kit:
        matches = [entry for entry in kit.infolist() if entry.filename == name]
        if len(matches) != 1 or not 0 < matches[0].file_size <= MAX_ZIP:
            raise ValueError("Das Artefakt enthält keine eindeutige Release-ZIP.")
        candidate.write_bytes(kit.read(matches[0]))
    validate_archive(candidate, version)
    with ZipFile(candidate) as package:
        key_info = package.getinfo("release-trust.pub")
        if not 0 < key_info.file_size <= 4096:
            raise ValueError("Ungültiger öffentlicher Schlüssel im Release.")
        key = package.read(key_info).decode("ascii").strip()
    if key != signer(ROOT):
        raise ValueError("Der öffentliche Schlüssel im Build stimmt nicht mit der lokalen Freigabe überein.")
    return candidate


def openssh(tool):
    if os.name == "nt":
        executable = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "OpenSSH" / (tool + ".exe")
        if executable.is_file():
            return str(executable)
    return tool


class AgentUnavailable(RuntimeError):
    """The local OpenSSH agent cannot be reached."""


def agent_key_loaded():
    result = subprocess.run(
        [openssh("ssh-add"), "-L"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=10,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode == 2:
        raise AgentUnavailable("SSH-Agent nicht erreichbar. Auto-Signatur-Einrichtung starten.")
    if result.returncode == 1:
        return False
    if result.returncode:
        raise RuntimeError("SSH-Agent konnte seine Schlüssel nicht auflisten.")
    keys = result.stdout.decode().splitlines()
    return any(" ".join(key.split()[:2]) == signer(ROOT) for key in keys)


def start_windows_agent():
    """Request elevation for the service setup alone; keep signing in the user's session."""
    powershell = Path(os.environ.get("SystemRoot", "C:/Windows")) / (
        "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    if not powershell.is_file():
        raise RuntimeError("Windows PowerShell fehlt. Den Dienst ssh-agent in Dienste starten.")
    configure = (
        "$ErrorActionPreference = 'Stop'; "
        "try { Set-Service -Name ssh-agent -StartupType Automatic; "
        "Start-Service -Name ssh-agent; exit 0 } "
        "catch { Write-Error $_; exit 1 }"
    )
    encoded = base64.b64encode(configure.encode("utf-16-le")).decode("ascii")
    command = (
        "$ErrorActionPreference = 'Stop'; "
        "$process = Start-Process -FilePath "
        "(Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe') "
        "-Verb RunAs -Wait -PassThru -ArgumentList "
        f"'-NoProfile','-NonInteractive','-EncodedCommand','{encoded}'; "
        "exit $process.ExitCode"
    )
    print("Windows-SSH-Agent wird eingerichtet. Bestätige die Administratorabfrage.", flush=True)
    try:
        run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", command], timeout=300)
    except (OSError, RuntimeError, subprocess.SubprocessError) as err:
        raise RuntimeError(
            "SSH-Agent konnte nicht aktiviert werden. Bestätige die Windows-Administratorabfrage "
            "oder aktiviere den Dienst ssh-agent als Administrator und starte die Einrichtung erneut."
        ) from err


def prepare_agent():
    try:
        return agent_key_loaded()
    except AgentUnavailable:
        start_windows_agent()
    try:
        return agent_key_loaded()
    except AgentUnavailable as err:
        raise RuntimeError(
            "SSH-Agent ist nach dem Dienststart weiterhin nicht erreichbar. "
            "Prüfe den Dienst OpenSSH Authentication Agent in Windows."
        ) from err


def sign_candidate(candidate):
    if not agent_key_loaded():
        raise RuntimeError("Der LootVault-Schlüssel ist noch nicht im lokalen SSH-Agenten geladen.")
    # Passing only the public key makes ssh-keygen use the corresponding agent key.
    run([
        openssh("ssh-keygen"), "-Y", "sign", "-n", NAMESPACE,
        "-f", str(ROOT / "release-trust.pub"), str(candidate),
    ])
    verify(candidate, ROOT)
    return signature_path(candidate).read_bytes()


def submit_approval(head, version, signature):
    path = f"release-approvals/v{version}.sig"
    mutation = {
        "query": APPROVAL_MUTATION,
        "variables": {
            "input": {
                "branch": {"repositoryNameWithOwner": REPO, "refName": f"refs/heads/{BRANCH}"},
                "expectedHeadOid": head,
                "message": {"headline": f"Approve the signed LootVault v{version} release"},
                "fileChanges": {
                    "additions": [{"path": path, "contents": base64.b64encode(signature).decode("ascii")}]
                },
            }
        },
    }
    result = github_json("graphql", payload=mutation)
    if result.get("errors"):
        raise RuntimeError(str(result["errors"][0]["message"]))
    return result["data"]["createCommitOnBranch"]["commit"]["oid"]


def sign_latest():
    head = github_json(f"repos/{REPO}/branches/{BRANCH}")["commit"]["sha"]
    version = get_version(head)
    tag = f"v{version}"
    releases = github_json(f"repos/{REPO}/releases?per_page=30")
    release = next((release for release in releases if release["tag_name"] == tag), None)
    if release is None:
        return f"{tag} · warte auf Release-Entwurf"
    if not release["draft"]:
        return f"{tag} · bereits veröffentlicht"
    approvals = github_json(f"repos/{REPO}/contents/release-approvals?ref={head}")
    if any(entry["name"] == f"{tag}.sig" for entry in approvals):
        return f"{tag} · Signatur liegt vor, GitHub übernimmt die Veröffentlichung"
    artifact = find_artifact(head)
    if artifact is None:
        return f"{tag} · warte auf erfolgreichen Build von {head[:8]}"
    if not 0 < artifact["size_in_bytes"] <= OUTER_LIMIT:
        raise ValueError("Das Signierartefakt überschreitet die zulässige Größe.")

    with TemporaryDirectory() as work:
        outer = github(f"repos/{REPO}/actions/artifacts/{artifact['id']}/zip")
        candidate = extract_candidate(outer, artifact, version, Path(work))
        signature = sign_candidate(candidate)
    submitted = submit_approval(head, version, signature)
    return f"{tag} · signiert und an GitHub übergeben ({submitted[:8]})"


def ensure_github_access():
    executable = shutil.which("gh")
    if executable is None:
        raise RuntimeError("GitHub CLI (gh) installieren und die Einrichtung neu starten.")

    endpoint = f"repos/{REPO}"
    try:
        repository = github_json(endpoint)
    except RuntimeError as err:
        message = str(err).lower()
        if "gh auth login" not in message and "http 401" not in message:
            raise
        print(
            "Gib den von GitHub CLI angezeigten Code unter https://github.com/login/device ein.",
            flush=True,
        )
        try:
            webbrowser.open("https://github.com/login/device")
        except webbrowser.Error:
            pass
        result = subprocess.run(
            [executable, "auth", "login", "--hostname", "github.com", "--web"],
            env={**os.environ, "GH_PROMPT_DISABLED": "1"},
            timeout=600,
            check=False,
        )
        try:
            repository = github_json(endpoint)
        except RuntimeError as status_error:
            if result.returncode:
                raise RuntimeError(
                    "GitHub-Anmeldung fehlgeschlagen. Bestätige den Zugriff im Browser "
                    "und starte die Einrichtung erneut."
                ) from status_error
            raise
    if not repository.get("permissions", {}).get("push"):
        raise RuntimeError(
            f"Das aktive GitHub-Konto braucht Schreibzugriff auf {REPO}. "
            "Mit gh auth switch das passende Konto auswählen."
        )


def install():
    if os.name != "nt":
        raise RuntimeError("Die automatische Einrichtung ist für Windows vorgesehen.")
    ensure_github_access()
    print("Ein erfolgreicher Release-Build aus main gilt als Freigabe zum Signieren.")
    print("Personen und Dienste mit Schreibzugriff auf main beeinflussen damit, was signiert wird.")
    if input("Automatische Freigabe für main einrichten? Tippe main und drücke Enter: ").strip() != BRANCH:
        return
    if not prepare_agent():
        default_key = Path.home() / ".ssh" / "lootvault-release"
        print(f"Vorhandener Standard-Schlüssel: {default_key}")
        key = input("Anderer Schlüsselpfad [Enter = oben angezeigter Schlüssel]: ").strip().strip('"')
        key = Path(key).expanduser() if key else default_key
        if not key.is_file():
            raise FileNotFoundError(f"Schlüssel fehlt: {key}")
        run([openssh("ssh-add"), str(key)], timeout=180, interactive=True)
        if not agent_key_loaded():
            raise RuntimeError("Dieser Schlüssel passt nicht zum LootVault-Release-Schlüssel.")

    target = Path(os.environ["LOCALAPPDATA"]) / "LootVault" / "ReleaseSigner"
    target.mkdir(parents=True, exist_ok=True)
    for name in ("auto_sign_release.py", "release_verify.py", "package_files.py",
                 "update_install.py", "release-trust.pub", "AUTO_SIGN_EINRICHTEN.bat"):
        source, destination = ROOT / name, target / name
        if source.resolve() != destination.resolve():
            shutil.copyfile(source, destination)
    register_task(target)
    run(["schtasks", "/Run", "/TN", TASK_NAME])
    print(f"Eingerichtet. Status und Fehler stehen in {target / 'release-signer.log'}")


def register_task(target):
    from xml.sax.saxutils import escape

    account = run(["whoami", "/user", "/fo", "csv", "/nh"])
    match = re.search(rb"S-1-(?:[0-9]+-)*[0-9]+", account)
    if not match:
        raise RuntimeError("Die SID des aktuellen Windows-Kontos fehlt.")
    sid = match.group().decode("ascii")
    python = Path(sys.executable)
    windowless = python.with_name("pythonw.exe")
    command = escape(str(windowless if windowless.is_file() else python))
    script = escape(str(target / "auto_sign_release.py"))
    sid = escape(sid)
    working_directory = escape(str(target))
    task = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers><LogonTrigger><UserId>{sid}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Signer"><UserId>{sid}</UserId><LogonType>InteractiveToken</LogonType>
    <RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit></Settings>
  <Actions Context="Signer"><Exec><Command>{command}</Command>
    <Arguments>"{script}" --watch-main</Arguments>
    <WorkingDirectory>{working_directory}</WorkingDirectory></Exec></Actions>
</Task>
"""
    with TemporaryDirectory() as work:
        config = Path(work) / "task.xml"
        config.write_text(task, encoding="utf-16")
        run(["schtasks", "/Create", "/TN", TASK_NAME, "/XML", str(config), "/F"])


def watch():
    log = logging.getLogger("lootvault.release")
    log.setLevel(logging.INFO)
    handler = RotatingFileHandler(ROOT / "release-signer.log", maxBytes=256_000,
                                  backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    previous = None
    while True:
        try:
            message = sign_latest()
            level = logging.INFO
        except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as err:
            message = str(err)
            level = logging.ERROR
        status = (level, message)
        if status != previous:
            log.log(level, message)
            previous = status
        time.sleep(120)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--install", action="store_true", help="Windows-Autostart einrichten")
    modes.add_argument("--watch-main", action="store_true", help="Geprüfte main-Builds automatisch signieren")
    modes.add_argument("--once", action="store_true", help="Geprüften main-Build einmalig prüfen und signieren")
    args = parser.parse_args()
    if args.install:
        install()
    elif args.watch_main:
        watch()
    else:
        print(sign_latest())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as err:
        print(f"LootVault-Signierer: {err}", file=sys.stderr)
        sys.exit(1)
