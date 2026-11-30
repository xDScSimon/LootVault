"""Verify release archives with the public Ed25519 key from the installed Vault."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAMESPACE = "lootvault-release"
IDENTITY = "lootvault"
MAX_ZIP = 60_000_000
MAX_SIGNATURE = 4096


def signer(root=ROOT):
    path = Path(root) / "release-trust.pub"
    fields = path.read_text(encoding="ascii").strip().split()
    if len(fields) < 2 or fields[0] != "ssh-ed25519":
        raise ValueError(
            "Für diese Ausgabe ist noch kein Release-Schlüssel hinterlegt."
        )
    import base64

    key = base64.b64decode(fields[1], validate=True)
    if len(key) != 51 or key[:19] != b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20":
        raise ValueError("Ungültiger Ed25519-Release-Schlüssel.")
    return " ".join(fields[:2])


def signature_path(archive):
    return Path(str(archive) + ".sig")


def verify(archive, root=ROOT):
    archive = Path(archive)
    key = signer(root)
    sig = signature_path(archive)
    if not sig.is_file() or not 0 < sig.stat().st_size <= MAX_SIGNATURE:
        raise ValueError("Die zugehörige Datei .zip.sig fehlt oder ist ungültig.")
    if not 0 < archive.stat().st_size <= MAX_ZIP:
        raise ValueError("Ungültige ZIP-Größe.")
    exe = (
        Path(os.environ.get("SystemRoot", "C:/Windows"))
        / "System32/OpenSSH/ssh-keygen.exe"
        if os.name == "nt"
        else None
    )
    if not exe or not exe.is_file():
        exe = shutil.which("ssh-keygen")
    if not exe:
        raise RuntimeError("Zur Signaturprüfung den OpenSSH-Client installieren.")
    with tempfile.TemporaryDirectory() as directory:
        allowed = Path(directory) / "allowed_signers"
        allowed.write_text(f"{IDENTITY} {key}\n", encoding="ascii")
        with archive.open("rb") as data:
            result = subprocess.run(
                [
                    str(exe),
                    "-Y",
                    "verify",
                    "-f",
                    str(allowed),
                    "-I",
                    IDENTITY,
                    "-n",
                    NAMESPACE,
                    "-s",
                    str(sig),
                ],
                stdin=data,
                capture_output=True,
                timeout=60,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
    if result.returncode:
        raise ValueError(
            "Die Release-Signatur passt nicht zum installierten Schlüssel."
        )
