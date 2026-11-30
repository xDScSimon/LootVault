"""Verify the ZIP against an independently obtained key before first extraction."""

import argparse
import tempfile
from pathlib import Path
from zipfile import ZipFile

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from release_verify import signer, verify
from update_install import safe_entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument(
        "public_key", type=Path, help="Vom Herausgeber separat bestätigte .pub-Datei"
    )
    parser.add_argument(
        "destination", type=Path, help="Neuer, noch nicht existierender Ordner"
    )
    args = parser.parse_args()
    if args.destination.exists():
        parser.error("Bitte einen neuen Programmordner auswählen.")
    import shutil
    from release_verify import signature_path, MAX_SIGNATURE, MAX_ZIP

    if (
        args.zip.stat().st_size > MAX_ZIP
        or signature_path(args.zip).stat().st_size > MAX_SIGNATURE
    ):
        parser.error("Paket zu groß.")
    args.destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.destination.parent) as tmp:
        trust = Path(tmp)
        (trust / "release-trust.pub").write_bytes(args.public_key.read_bytes())
        payload = trust / "payload.zip"
        shutil.copyfile(args.zip, payload)
        shutil.copyfile(signature_path(args.zip), signature_path(payload))
        verify(payload, trust)
        stage = trust / "install"
        with ZipFile(payload) as z:
            entries = safe_entries(z)
            if z.read("release-trust.pub").decode().strip() != signer(trust):
                parser.error(
                    "Installierter Schlüssel stimmt nicht mit dem bestätigten Schlüssel überein."
                )
            for info in entries:
                target = stage / info.filename
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
        stage.rename(args.destination)
    print("Signatur geprüft. Programmordner bereit:", args.destination)


if __name__ == "__main__":
    main()
