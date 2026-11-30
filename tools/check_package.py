"""Exercise first installation using the actual CI-built ZIP and a disposable key."""
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from approve_release import approve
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
        approve(fixture, hashlib.sha256(fixture.read_bytes()).hexdigest(), key, work)
        signed = work / candidate.name
        with ZipFile(fixture) as z:
            archive(signed, lambda n: (work/n).read_bytes() if n=="release-trust.pub" else z.read(n))
        (work/f"v{version}.sig").rename(str(signed)+".sig")
        verify(signed, work)
        target = work/"installed"
        subprocess.run([sys.executable,str(ROOT/"tools/first_install.py"),str(signed),str(work/"release-trust.pub"),str(target)],check=True)
        for file in ("LOOTVAULT.exe","LOOTVAULT_UPDATER.exe"):
            assert (target/file).read_bytes()[:2] == b"MZ"


if __name__=="__main__":
    main()
