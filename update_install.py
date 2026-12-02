"""Install trusted updates with allowlist, rollback and user-data preservation."""

from pathlib import Path, PurePosixPath
from zipfile import ZipFile
from tempfile import TemporaryDirectory
import shutil, socket, sys, os, stat, sqlite3, time, json, tempfile, re, ntpath, logging
from contextlib import closing

ROOT = Path(__file__).resolve().parent
from package_files import PROGRAM as ALLOWED
from release_verify import MAX_SIGNATURE, MAX_ZIP, signature_path, verify


def safe_entries(z, required_version=None):
    names = set()
    total = 0
    entries = []
    for info in z.infolist():
        if info.is_dir():
            if info.filename != "assets/" or stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError("Unbekannter Ordner im Paket.")
            continue
        n = info.filename
        pure = PurePosixPath(n)
        if (
            "\\" in n
            or ":" in n
            or pure.is_absolute()
            or ".." in pure.parts
            or n != pure.as_posix()
            or n.casefold() in names
            or stat.S_ISLNK(info.external_attr >> 16)
        ):
            raise ValueError("Unsicherer ZIP-Dateiname")
        if n not in ALLOWED:
            raise ValueError("Nicht erlaubte Datei: " + n)
        names.add(n.casefold())
        total += info.file_size
        entries.append(info)
        if total > 100_000_000 or len(entries) > 1000:
            raise ValueError("Update zu groß")
    if {name.casefold() for name in ALLOWED} != names:
        raise ValueError("Kein vollständiges LOOTVAULT-Update")
    if required_version is not None:
        info = z.getinfo("VERSION.txt")
        if info.file_size > 64:
            raise ValueError("VERSION.txt im ZIP ungültig")
        actual = z.read(info).decode("utf-8-sig").strip()
        if actual != required_version:
            raise ValueError(
                "ZIP-Version stimmt nicht: erwartet "
                + required_version
                + ", ZIP enthält "
                + actual[:64]
            )
    return entries


def validate_archive(path, required_version=None):
    with ZipFile(path) as z:
        safe_entries(z, required_version)
        if z.testzip() is not None:
            raise ValueError("Beschädigtes ZIP")


def resolve_data(root):
    value = os.environ.get("LOOTVAULT_DATA")
    cfg = root / "CONFIG_LOOTVAULT.bat"
    if cfg.is_file():
        raw = cfg.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("mbcs" if os.name == "nt" else "cp1252")
        lines = [
            line.strip()
            for line in text.splitlines()
            if not re.match(r"^\s*(?:@?rem\b|::)", line, re.I)
            and "LOOTVAULT_DATA" in line.upper()
        ]
        if lines:
            m = (
                re.fullmatch(
                    r'@?set\s+(?:"LOOTVAULT_DATA=([^"\r\n]+)"|LOOTVAULT_DATA=([^\r\n]+))',
                    lines[0],
                    re.I,
                )
                if len(lines) == 1
                else None
            )
            if not m:
                raise RuntimeError(
                    "Komplexe LOOTVAULT_DATA-Konfiguration: Datenordner vor dem Update eindeutig festlegen und separat sichern."
                )
            configured = (m.group(1) or m.group(2)).strip()
            if os.name == "nt":
                configured = ntpath.expandvars(
                    configured.replace("%~dp0", str(root) + os.sep)
                )
            if any(x in configured for x in ("%", "!", "&", "|", "<", ">", "^")):
                raise RuntimeError(
                    "Datenpfad enthält nicht aufgelöste Batch-Variablen oder Sonderzeichen."
                )
            if value and os.path.normcase(
                os.path.abspath(os.path.join(root, value))
            ) != os.path.normcase(os.path.abspath(os.path.join(root, configured))):
                raise RuntimeError(
                    "Abweichende LOOTVAULT_DATA-Pfade. Datenordner prüfen."
                )
            value = configured
    data = Path(value or root).expanduser()
    if not data.is_absolute():
        data = root / data
    if value and not (data / "lootvault.db").is_file():
        raise RuntimeError("Konfigurierte Inventardatenbank fehlt: " + str(data))
    return data


def install(path, root=ROOT, required_version=None, progress=None):
    def emit(*event):
        if progress is not None:
            try:
                progress(*event)
            except Exception:
                logging.getLogger(__name__).exception(
                    "Update-Fortschritt konnte nicht gemeldet werden"
                )

    root = Path(root).resolve()
    with socket.socket() as sock:
        sock.settimeout(1)
        if sock.connect_ex(("127.0.0.1", 8765)) == 0:
            raise RuntimeError("LOOTVAULT-Server zuerst beenden!")
    with TemporaryDirectory(dir=root) as temp:
        # Verify and extract the same private snapshot, including local repair packages.
        payload = Path(temp) / "payload.zip"
        signature = signature_path(path)
        if (
            not signature.is_file()
            or signature.stat().st_size > MAX_SIGNATURE
            or Path(path).stat().st_size > MAX_ZIP
        ):
            raise ValueError("Paket oder Release-Signatur ungültig.")
        shutil.copyfile(path, payload)
        shutil.copyfile(signature, signature_path(payload))
        verify(payload, root)
        with ZipFile(payload) as z:
            entries = safe_entries(z, required_version)
            actual = z.read("VERSION.txt").decode("utf-8-sig").strip()
            from online_update import version

            if version(actual) < version(
                (root / "VERSION.txt").read_text(encoding="utf-8-sig").strip()
            ):
                raise ValueError(
                    "Eine ältere Programmversion kann nicht installiert werden."
                )
            staged = Path(temp) / "new"
            emit("Entpacken", 0, len(entries), "")
            for i, info in enumerate(entries, 1):
                dest = staged / info.filename
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, dest.open("wb") as out:
                    shutil.copyfileobj(src, out)
                emit("Entpacken", i, len(entries), info.filename)
        # Validate the entire target set and save ALL old files before any replacement.
        sources = sorted(
            (x for x in staged.rglob("*") if x.is_file()),
            key=lambda path: (
                path.name == "VERSION.txt",
                path.relative_to(staged).as_posix(),
            ),
        )
        replacements = []
        for source in sources:
            rel = source.relative_to(staged)
            dest = root / rel
            if dest.is_symlink() or any(
                x.is_symlink() for x in dest.parents if x != root
            ):
                raise ValueError("Verknüpfung im Zielordner")
            if dest.exists() and not dest.is_file():
                raise ValueError("Ziel ist keine Datei: " + str(rel))
            if not dest.exists() or dest.read_bytes() != source.read_bytes():
                replacements.append((source, rel))
        emit("Sicherung", 0, 0, "SQLite, Konfiguration und Programmdateien")
        backup_root = root / ".update-backups"
        if backup_root.is_symlink():
            raise ValueError("Backup-Verzeichnis ist Verknüpfung")
        backup_root.mkdir(exist_ok=True)
        old = Path(
            tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=backup_root)
        )
        db = None
        visible = None
        visible_tmp = None
        try:
            data = resolve_data(root)
            db = data / "lootvault.db"
            if db.exists():
                emit("Sicherung", 0, 0, "Inventar inklusive Fotos (SQLite)")
                with (
                    closing(
                        sqlite3.connect(
                            db.resolve().as_uri() + "?mode=ro", uri=True, timeout=10
                        )
                    ) as src,
                    closing(sqlite3.connect(str(old / "lootvault.db"))) as dst,
                ):
                    src.backup(dst)
                    if dst.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                        raise RuntimeError("SQLite-Sicherung ist beschädigt")
            elif (data / "login.secret").exists() or (
                data / "creator_state.json"
            ).exists():
                raise RuntimeError(
                    "Inventardatenbank fehlt im Datenordner: " + str(data)
                )
            auth = data / "vault-auth.db"
            if auth.exists():
                with (
                    closing(
                        sqlite3.connect(auth.resolve().as_uri() + "?mode=ro", uri=True)
                    ) as src,
                    closing(sqlite3.connect(old / "vault-auth.db")) as dst,
                ):
                    src.backup(dst)
                    dst.execute("DELETE FROM sessions")
                    dst.commit()
                    if dst.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                        raise RuntimeError("Sicherung der Zugangsdaten fehlgeschlagen.")
            for folder, names, sub in [
                (
                    data,
                    ("login.secret", "creator_state.json", "scanner_source.json", "desktop_network.json"),
                    "data-config",
                ),
                (
                    root,
                    ("update_channel.json", "CONFIG_LOOTVAULT.bat", ".env"),
                    "root-config",
                ),
            ]:
                for name in names:
                    source = folder / name
                    if source.exists():
                        if not source.is_file():
                            raise ValueError("Konfiguration ist keine Datei: " + name)
                        target = old / sub / name
                        target.parent.mkdir(exist_ok=True)
                        shutil.copy2(source, target)
            for i, (_, rel) in enumerate(replacements, 1):
                dest = root / rel
                if dest.exists():
                    previous = old / "program" / rel
                    previous.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dest, previous)
                emit("Sicherung", i, len(replacements), str(rel))
            if db.exists():
                folder = data / "backups"
                if folder.is_symlink():
                    raise ValueError("Backup-Verzeichnis ist Verknüpfung")
                folder.mkdir(exist_ok=True)
                visible = folder / ("before-update-" + old.name + ".db")
                visible_tmp = visible.with_suffix(".tmp")
                shutil.copy2(old / "lootvault.db", visible_tmp)
                os.replace(visible_tmp, visible)
            (old / "snapshot.json").write_text(
                json.dumps(
                    {
                        "from": (root / "VERSION.txt").read_text().strip()
                        if (root / "VERSION.txt").exists()
                        else None,
                        "to": required_version,
                        "data_dir": str(data.resolve()),
                        "database": db.exists(),
                        "changed": [str(rel) for _, rel in replacements],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception as e:
            if visible_tmp:
                visible_tmp.unlink(missing_ok=True)
            if visible:
                visible.unlink(missing_ok=True)
            shutil.rmtree(old, ignore_errors=True)
            raise RuntimeError(
                "Sicherung fehlgeschlagen – keine Programmdatei ersetzt: " + str(e)
            ) from e
        emit("Sicherung abgeschlossen", 1, 1, str(old))
        changed = []
        try:
            emit("Installieren", 0, len(sources), "")
            replace_set = {rel for _, rel in replacements}
            for i, source in enumerate(sources, 1):
                rel = source.relative_to(staged)
                dest = root / rel
                if rel not in replace_set:
                    emit("Installieren", i, len(sources), str(rel) + " – unverändert")
                    continue
                if dest.is_symlink() or any(
                    x.is_symlink() for x in dest.parents if x != root
                ):
                    raise ValueError("Verknüpfung im Zielordner")
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.replace(source, dest)
                changed.append(rel)
                emit("Installieren", i, len(sources), str(rel) + " – aktualisiert")
        except Exception as install_error:
            emit("Rollback", 0, 0, "Programmdateien werden wiederhergestellt")
            failures = []
            for rel in reversed(changed):
                previous = old / "program" / rel
                dest = root / rel
                try:
                    if previous.exists():
                        restore_file = Path(temp) / "rollback" / rel
                        restore_file.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(previous, restore_file)
                        os.replace(restore_file, dest)
                    else:
                        dest.unlink(missing_ok=True)
                except OSError as rollback_error:
                    failures.append(f"{rel}: {rollback_error}")
            if failures:
                raise RuntimeError(
                    "Installation fehlgeschlagen. Rollback unvollständig. Sicherung: "
                    + str(old)
                    + ". Betroffene Dateien: "
                    + "; ".join(failures)
                ) from install_error
            raise
        try:
            (old / "completed").touch()
            prune_update_backups(data / "backups", backup_root)
        except OSError:
            logging.getLogger(__name__).exception(
                "Alte Updatesicherungen konnten nicht aufgeräumt werden"
            )
        emit("Fertig", 1, 1, "Sicherung: " + str(old))
        return old


def prune_update_backups(visible, snapshots, keep=5):
    pattern = re.compile(r"\d{8}-\d{6}-[a-zA-Z0-9_-]+")
    if visible.is_dir() and not visible.is_symlink():
        files = sorted(
            p
            for p in visible.glob("before-update-*.db")
            if p.is_file()
            and not p.is_symlink()
            and pattern.fullmatch(p.stem.removeprefix("before-update-"))
        )
        for path in files[:-keep]:
            path.unlink()
    if snapshots.is_dir() and not snapshots.is_symlink():
        folders = sorted(
            p
            for p in snapshots.iterdir()
            if pattern.fullmatch(p.name)
            and not p.is_symlink()
            and (p / "snapshot.json").is_file()
            and (p / "completed").is_file()
        )
        for path in folders[:-keep]:
            shutil.rmtree(path)


if __name__ == "__main__":
    try:
        path = (
            sys.argv[1]
            if len(sys.argv) > 1
            else input("Pfad zum vertrauenswürdigen LOOTVAULT-Update-ZIP: ")
            .strip()
            .strip('"')
        )
        if (
            input(
                "Nur vertrauenswürdige Original-Updates einspielen. Fortfahren? [j/N] "
            ).lower()
            != "j"
        ):
            sys.exit(0)
        from manual_update import apply_payload, local_version

        current = (ROOT / "VERSION.txt").read_text().strip()
        target = local_version(path, current)
        apply_payload(
            path,
            target,
            root=ROOT,
            progress=lambda phase, done, total, detail: print(
                phase, done, "/", total, detail, flush=True
            ),
        )
        print("Update installiert. LOOTVAULT.exe erneut starten.")
    except Exception as e:
        print("Update fehlgeschlagen:", e)
        sys.exit(1)
