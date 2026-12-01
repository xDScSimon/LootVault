"""Bind the reviewed build to the maintainer's offline Ed25519 key and sign it."""

import argparse
import hashlib
import hmac
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from build_release import ROOT, archive
from release_verify import NAMESPACE, signature_path, signer, verify
from update_install import validate_archive


def approve(candidate, digest, key, out) -> bytes:
    if not hmac.compare_digest(
        hashlib.sha256(candidate.read_bytes()).hexdigest(), digest.strip().lower()
    ):
        raise ValueError("Die Prüfsumme passt nicht zum geprüften CI-Build.")
    version = (ROOT / "VERSION.txt").read_text().strip()
    validate_archive(candidate, version)
    ssh = shutil.which("ssh-keygen")
    if not ssh:
        raise RuntimeError("OpenSSH-Client fehlt.")
    if not key.is_file():
        key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        subprocess.run(
            [
                ssh,
                "-t",
                "ed25519",
                "-a",
                "100",
                "-f",
                str(key),
                "-C",
                "LootVault Releases",
            ],
            check=True,
            stdout=sys.stderr,
        )
    pub = Path(str(key) + ".pub").read_text(encoding="ascii")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "release-trust.pub").write_text(pub, encoding="ascii")
        normalized = (signer(work) + "\n").encode("ascii")
        with zipfile.ZipFile(candidate) as old:
            embedded = old.read("release-trust.pub")
            if embedded.strip() != normalized.strip() and not embedded.startswith(
                b"# Configure "
            ):
                raise ValueError(
                    "Der Release verwendet einen anderen öffentlichen Schlüssel."
                )
            approved = work / f"LOOTVAULT_SIGNED_v{version}.zip"
            archive(
                approved,
                lambda name: normalized
                if name == "release-trust.pub"
                else old.read(name),
            )
        subprocess.run(
            [ssh, "-Y", "sign", "-n", NAMESPACE, "-f", str(key), str(approved)],
            check=True,
            stdout=sys.stderr,
        )
        verify(approved, work)
        signature = signature_path(approved).read_bytes()
        out.mkdir(parents=True, exist_ok=True)
        (out / "release-trust.pub").write_bytes(normalized)
        (out / f"v{version}.sig").write_bytes(signature)
        print(
            f"Signierte Ausgabe v{version}: {hashlib.sha256(approved.read_bytes()).hexdigest()}",
            file=sys.stderr,
        )
    print(
        f"Freigabe bereit in {out}. Nur release-trust.pub und v{version}.sig weitergeben.",
        file=sys.stderr,
    )
    return signature


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("--sha256")
    parser.add_argument(
        "--key", type=Path, default=Path.home() / ".ssh" / "lootvault-release"
    )
    parser.add_argument("--out", type=Path, default=ROOT / "release-freigabe")
    parser.add_argument(
        "--signature-stdout",
        action="store_true",
        help="Die geprüfte öffentliche SSH-Signatur als Bytes auf stdout ausgeben.",
    )
    args = parser.parse_args()
    bundled = list(ROOT.glob("LOOTVAULT_SIGNED_v*.zip"))
    candidate = args.candidate or (bundled[0] if len(bundled) == 1 else None)
    if candidate is None:
        print("Pfad zur geprüften ZIP: ", end="", file=sys.stderr, flush=True)
        candidate = Path(input().strip().strip('"'))
    digest = args.sha256
    if not digest:
        print("SHA-256 aus der GitHub Actions Zusammenfassung: ", end="", file=sys.stderr, flush=True)
        digest = input()
    signature = approve(candidate, digest, args.key, args.out)
    if args.signature_stdout:
        sys.stdout.buffer.write(signature)


if __name__ == "__main__":
    main()
