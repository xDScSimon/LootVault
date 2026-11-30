"""Create reproducible Windows ZIPs from the shared installation manifest."""

import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from package_files import PROGRAM
from update_install import validate_archive


def archive(output, read):
    output = Path(output)
    output.parent.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as target:
        for name in sorted(PROGRAM):
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            target.writestr(info, read(name))


def render_readme(root=ROOT):
    version = (root / "VERSION.txt").read_text().strip()
    template = (root / "docs/README.template.txt").read_text(encoding="utf-8")
    changelog = (root / "CHANGELOG.txt").read_text(encoding="utf-8").strip()
    return template.replace("{{VERSION}}", version).replace("{{CHANGELOG}}", changelog)


def main():
    version = (ROOT / "VERSION.txt").read_text().strip()
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version):
        raise SystemExit("Ungültige VERSION.txt")
    readme = ROOT / "README.txt"
    if sys.argv[1:] == ["--write-readme"]:
        readme.write_bytes(render_readme().encode())
        return
    if readme.read_text(encoding="utf-8") != render_readme():
        raise SystemExit(
            "Bitte python tools/build_release.py --write-readme ausführen."
        )
    if sys.argv[1:] == ["--check-readme"]:
        return
    out = ROOT / "dist" / f"LOOTVAULT_SIGNED_v{version}.zip"
    archive(out, lambda name: (ROOT / name).read_bytes())
    validate_archive(out, version)
    print(f"{out.name} SHA-256 {hashlib.sha256(out.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
