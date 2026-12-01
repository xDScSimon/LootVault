"""Exercise first installation using the actual CI-built ZIP and a disposable key."""
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from build_release import ROOT, archive
from release_verify import verify


def main():
    version = (ROOT / "VERSION.txt").read_text().strip()
    candidate = ROOT / "dist" / f"LOOTVAULT_SIGNED_v{version}.zip"
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        key = work / "test-key"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
        # Rehearse initial pinning with a test-only trust slot, even for later releases.
        fixture = work / "fixture.zip"
        with ZipFile(candidate) as z:
            archive(fixture, lambda n: b"# Configure test key\n" if n == "release-trust.pub" else z.read(n))
        result = subprocess.run(
            [
                sys.executable, str(ROOT / "tools/approve_release.py"), str(fixture),
                "--sha256", hashlib.sha256(fixture.read_bytes()).hexdigest(),
                "--key", str(key), "--out", str(work), "--signature-stdout",
            ],
            check=True,
            stdout=subprocess.PIPE,
        )
        signature = work / f"v{version}.sig"
        assert result.stdout == signature.read_bytes()
        assert result.stdout.startswith(b"-----BEGIN SSH SIGNATURE-----")
        signed = work / candidate.name
        with ZipFile(fixture) as z:
            archive(signed, lambda n: (work/n).read_bytes() if n=="release-trust.pub" else z.read(n))
        signature.rename(str(signed) + ".sig")
        verify(signed, work)
        target = work/"installed"
        subprocess.run([sys.executable,str(ROOT/"tools/first_install.py"),str(signed),str(work/"release-trust.pub"),str(target)],check=True)
        for file in ("LOOTVAULT.exe","LOOTVAULT_UPDATER.exe"):
            assert (target/file).read_bytes()[:2] == b"MZ"


if __name__=="__main__":
    main()
