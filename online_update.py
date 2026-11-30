"""Desktop-only update client. Public GitHub release channel, opt-in installation."""

import ctypes, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit
from urllib.error import HTTPError
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
LIMIT = 60_000_000
ASSET = "LOOTVAULT_UPDATE.zip"
ASSET_PREFIX = "LOOTVAULT_SIGNED_v"
LOCK = ".update-in-progress"
CONFIG = "update_channel.json"
DEFAULT_REPO = "xDScSimon/LootVault"


def read_settings(root=ROOT):
    p = root / CONFIG
    c = (
        json.loads(p.read_text(encoding="utf-8-sig"))
        if p.exists()
        else {"enabled": True, "repository": DEFAULT_REPO, "mode": "ask"}
    )
    if not isinstance(c, dict):
        raise ValueError("Update-Konfiguration ungültig")
    # Legacy configuration may contain a custom repository: never trust it.
    return validate_settings(c)


def save_settings(c, root=ROOT):
    if not isinstance(c, dict) or type(c.get("enabled")) is not bool:
        raise ValueError("Ungültige Einstellungen")
    c = validate_settings(c)
    path = root / CONFIG
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps({k: c[k] for k in ("enabled", "mode")}, indent=2), encoding="utf-8"
    )
    os.replace(tmp, path)


def version(s):
    if not isinstance(s, str) or not re.fullmatch(
        r"v?(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})", s
    ):
        raise ValueError("Ungültige Versionsnummer")
    return tuple(map(int, s.lstrip("v").split(".")))


def validate_settings(c):
    if not isinstance(c, dict):
        raise ValueError("Update-Konfiguration ungültig")
    enabled = c.get("enabled", True)
    mode = c.get("mode", "ask")
    if type(enabled) is not bool:
        raise ValueError("enabled muss true oder false sein")
    if mode not in ("ask", "auto"):
        raise ValueError("mode: ask oder auto")
    return {"enabled": enabled, "mode": "ask", "repository": DEFAULT_REPO}


def config(root=ROOT):
    c = read_settings(root)
    if not c.get("enabled", True):
        return None
    return validate_settings(c)


def safe_url(url):
    p = urlsplit(url)
    host = p.hostname or ""
    return (
        p.scheme == "https"
        and p.port in (None, 443)
        and not p.username
        and not p.password
        and (
            host
            in (
                "github.com",
                "api.github.com",
                "objects.githubusercontent.com",
                "release-assets.githubusercontent.com",
            )
        )
    )


class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not safe_url(newurl):
            raise ValueError("Nicht erlaubte Download-Weiterleitung")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def get(url, accept):
    if not safe_url(url):
        raise ValueError("Nicht erlaubte Update-URL")
    try:
        return build_opener(Redirect()).open(
            Request(
                url, headers={"User-Agent": "LOOTVAULT-Updater/1", "Accept": accept}
            ),
            timeout=8,
        )
    except HTTPError as e:
        if e.code == 404:
            if urlsplit(url).hostname == "api.github.com":
                detail = "Offizielle Updatequelle nicht öffentlich erreichbar oder kein veröffentlichter regulärer Release."
            else:
                detail = "Release-Datei nicht erreichbar. Asset-Namen und Veröffentlichung prüfen."
            raise RuntimeError(f"HTTP 404: {detail}\nQuelle: {url}") from e
        raise RuntimeError(
            f"HTTP {e.code}: GitHub-Anfrage fehlgeschlagen.\nQuelle: {url}"
        ) from e


def find_release(c, current, fetch=get):
    repo = DEFAULT_REPO
    with fetch(
        "https://api.github.com/repos/" + repo + "/releases/latest",
        "application/vnd.github+json",
    ) as r:
        raw = r.read(1_000_001)
    if len(raw) > 1_000_000:
        raise ValueError("Release-Metadaten zu groß")
    data = json.loads(raw)
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name", "")
    release_version = tag.lstrip("v")
    parsed_release_version = version(tag)
    if parsed_release_version <= version(current):
        return None
    assets = [
        a
        for a in data.get("assets", [])
        if isinstance(a, dict) and a.get("state") == "uploaded"
    ]
    versioned_name = ASSET_PREFIX + release_version + ".zip"
    matches = [a for a in assets if a.get("name") == versioned_name]
    if len(matches) != 1:
        found = ", ".join(
            str(a.get("name", ""))
            for a in assets
            if str(a.get("name", "")).lower().endswith(".zip")
        )
        accepted = versioned_name
        detail = (" Gefundene ZIPs: " + found + ".") if found else ""
        raise ValueError(
            "Release "
            + tag
            + " enthält kein eindeutiges Update-Asset. Erwartet: "
            + accepted
            + " (ZIP unter Assets hochladen, nicht in die Beschreibung)."
            + detail
        )
    a = matches[0]
    digest = a.get("digest") or ""
    size = a.get("size")
    asset_name = a["name"]
    expected = (
        "https://github.com/" + repo + "/releases/download/" + tag + "/" + asset_name
    )
    url = a.get("browser_download_url", "")
    if url.casefold() != expected.casefold() or not safe_url(url):
        raise ValueError("Downloadquelle passt nicht zum Repository")
    if (
        not re.fullmatch(r"sha256:[a-f0-9]{64}", digest)
        or type(size) is not int
        or not 0 < size <= LIMIT
    ):
        raise ValueError("Release ohne gültigen SHA-256 oder Dateigröße")
    signatures = [x for x in assets if x.get("name") == asset_name + ".sig"]
    if (
        len(signatures) != 1
        or signatures[0].get("browser_download_url") != expected + ".sig"
    ):
        raise ValueError("Die offizielle Release-Signatur fehlt.")
    return {
        "signature_url": expected + ".sig",
        "version": release_version,
        "asset": asset_name,
        "url": url,
        "sha256": digest[7:],
        "size": size,
        "notes": str(data.get("body") or "")[:12000],
    }


def download(release, dest, fetch=get, progress=None):
    emit = progress or (lambda *a: None)
    asset_name = release.get("asset", ASSET)
    emit("Download", 0, release["size"], asset_name)
    total = 0
    h = hashlib.sha256()
    with fetch(release["url"], "application/octet-stream") as r, dest.open("wb") as out:
        while True:
            block = r.read(65536)
            if not block:
                break
            total += len(block)
            if total > release["size"] or total > LIMIT:
                raise ValueError("Download größer als angekündigt")
            h.update(block)
            out.write(block)
            emit("Download", total, release["size"], asset_name)
    emit("Prüfen", 0, 0, "SHA-256, Dateigröße und Version")
    if total != release["size"] or h.hexdigest() != release["sha256"]:
        raise ValueError("SHA-256 oder Dateigröße stimmt nicht")
    from release_verify import MAX_SIGNATURE, signature_path, verify

    with fetch(release["signature_url"], "application/octet-stream") as response:
        signature = response.read(MAX_SIGNATURE + 1)
    if not 0 < len(signature) <= MAX_SIGNATURE:
        raise ValueError("Ungültige Release-Signatur.")
    signature_path(dest).write_bytes(signature)
    verify(dest)
    with ZipFile(dest) as z:
        info = z.getinfo("VERSION.txt")
        if info.file_size > 64:
            raise ValueError("VERSION.txt im ZIP ungültig")
        actual = z.read(info).decode("utf-8-sig").strip()
        if actual != release["version"]:
            raise ValueError(
                "ZIP-Version stimmt nicht: GitHub erwartet "
                + release["version"]
                + ", ZIP enthält "
                + actual[:64]
            )


def message(text, flags=0x40):
    return ctypes.windll.user32.MessageBoxW(
        None, str(text), "LOOTVAULT – Update", flags | 0x10000 | 0x40000
    )


def log(root, text):
    with (root / "update.log").open("a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S") + " " + str(text) + "\n")


def stage(root, release, progress=None):
    emit = progress or (lambda *a: None)
    # The helper and installer are copied outside the files being replaced.
    lock = root / LOCK
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    tmp = None
    try:
        tmp = Path(tempfile.mkdtemp(prefix="lootvault-update-"))
        download(release, tmp / "payload.zip", progress=emit)
        from update_install import validate_archive

        emit("Prüfen", 0, 0, "ZIP-Integrität und erlaubte Dateien")
        validate_archive(tmp / "payload.zip", required_version=release["version"])
        for name in (
            "online_update.py",
            "update_install.py",
            "manual_update.py",
            "release_verify.py",
            "release-trust.pub",
            "package_files.py",
        ):
            shutil.copy2(root / name, tmp / name)
        (tmp / "release.json").write_text(json.dumps(release), encoding="utf-8")
        emit("Übergabe", 0, 0, "Desktop und Server werden beendet")
        launcher = int(os.environ.get("LOOTVAULT_LAUNCHER_PID", "0"))
        subprocess.Popen(
            [
                sys.executable,
                str(tmp / "online_update.py"),
                "--apply",
                str(root),
                str(os.getpid()),
                str(launcher),
            ],
            cwd=str(tmp),
            creationflags=0x08000000 | 0x00000200,
            close_fds=True,
        )
    except BaseException:
        lock.unlink(missing_ok=True)
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        raise


def check(manual=False, root=ROOT, report=None):
    # Status and errors use nonmodal notifications when called by the tray.
    def inform(text):
        if report is not None:
            report(text)
        elif manual:
            message(text)

    try:
        c = config(root)
        if not c:
            if manual:
                inform(
                    "Noch keine Update-Quelle eingerichtet. Siehe UPDATE_EINRICHTEN.txt."
                )
            return False
        current = (root / "VERSION.txt").read_text(encoding="utf-8").strip()
        rel = find_release(c, current)
        if not rel:
            if manual:
                inform("LOOTVAULT " + current + " ist aktuell.")
            return False
        # Never silently interrupt an active inventory session; auto only at startup.
        if (
            message(
                "Neue Version "
                + rel["version"]
                + " verfügbar.\n\n"
                + rel["notes"]
                + "\n\nJetzt installieren? LOOTVAULT wird beendet und neu gestartet. Offene Entwürfe vorher speichern.",
                0x24 | 0x100,
            )
            != 6
        ):
            return False
        stage(root, rel)
        return True
    except Exception as e:
        log(root, "Update-Prüfung: " + str(e))
        if manual:
            inform(
                "Update nicht möglich: "
                + str(e).split("\n")[0]
                + " Details: update.log"
            )
        return False


class SettingsBridge:
    def __init__(
        self, root, allowed, busy, on_install, lookup=find_release, installer=stage
    ):
        self.root = root
        self.allowed = allowed
        self.busy = busy
        self.on_install = on_install
        self.lookup = lookup
        self.installer = installer
        self.pending = None
        self.progress = {}

    def _run(self, fn):
        if not self.allowed():
            return {"ok": False, "error": "Nur im lokalen Desktop-Fenster verfügbar."}
        if not self.busy.acquire(blocking=False):
            return {"ok": False, "error": "Updateprüfung läuft bereits."}
        try:
            return {"ok": True, **fn()}
        except Exception as e:
            log(self.root, "Settings: " + str(e))
            return {"ok": False, "error": str(e)}
        finally:
            self.busy.release()

    def update_settings(self):
        return self._run(
            lambda: {
                "settings": self._public_settings(),
                "current": (self.root / "VERSION.txt").read_text().strip(),
            }
        )

    def _public_settings(self):
        c = read_settings(self.root)
        return {k: c[k] for k in ("enabled", "mode")}

    def update_save(self, settings):
        def work():
            save_settings(settings, self.root)
            self.pending = None
            return {"settings": self._public_settings()}

        return self._run(work)

    def update_check(self):
        def work():
            self.pending = None
            c = config(self.root)
            if not c:
                return {"status": "disabled"}
            current = (self.root / "VERSION.txt").read_text().strip()
            rel = self.lookup(c, current)
            if rel is None:
                return {"status": "current", "current": current}
            self.pending = (c["repository"], rel)
            return {
                "status": "available",
                "version": rel["version"],
                "notes": rel["notes"],
            }

        return self._run(work)

    def update_progress(self):
        if not self.allowed():
            return {}
        return dict(self.progress)

    def _progress(self, phase, done, total, detail):
        self.progress = dict(phase=phase, done=done, total=total, detail=detail)

    def update_install(self, expected):
        def work():
            c = config(self.root)
            if (
                not c
                or not self.pending
                or self.pending[0] != c["repository"]
                or self.pending[1]["version"] != expected
            ):
                raise ValueError("Bitte zuerst erneut nach Updates suchen.")
            if version(expected) <= version(
                (self.root / "VERSION.txt").read_text().strip()
            ):
                raise ValueError("Version bereits installiert.")
            self._progress("Vorbereitung", 0, 0, "")
            if self.installer is stage:
                self.installer(self.root, self.pending[1], progress=self._progress)
            else:
                self.installer(self.root, self.pending[1])
            self.pending = None
            self.on_install()
            return {"status": "installing"}

        return self._run(work)


def wait_windows(pid):
    if not pid:
        return
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.OpenProcess.restype = wintypes.HANDLE
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.WaitForSingleObject.restype = wintypes.DWORD
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CloseHandle.restype = wintypes.BOOL
    handle = k.OpenProcess(0x00100000, False, pid)
    if not handle:
        if ctypes.get_last_error() == 87:
            return  # PID no longer exists
        raise OSError("Prozess konnte nicht überwacht werden")
    try:
        if k.WaitForSingleObject(handle, 60000) != 0:
            raise RuntimeError("LOOTVAULT wurde nicht rechtzeitig beendet")
    finally:
        k.CloseHandle(handle)


def apply(root, desktop_pid, launcher_pid):
    from manual_update import installation_window

    def work(emit):
        emit("Warten", 0, 0, "Desktop und Server werden beendet")
        return apply_work(root, desktop_pid, launcher_pid, emit)

    installation_window(root, work)


def apply_work(root, desktop_pid, launcher_pid, emit):
    tmp = Path(__file__).resolve().parent
    ok = False
    try:
        wait_windows(desktop_pid)
        wait_windows(launcher_pid)
        rel = json.loads((tmp / "release.json").read_text())
        payload = tmp / "payload.zip"
        if (
            payload.stat().st_size != rel["size"]
            or hashlib.sha256(payload.read_bytes()).hexdigest() != rel["sha256"]
        ):
            raise ValueError("Download nachträglich verändert")
        from update_install import install

        backup = install(
            payload, root=root, required_version=rel["version"], progress=emit
        )
        log(root, "Installiert: " + rel["version"] + "; Sicherung: " + str(backup))
        ok = True
    except Exception as e:
        log(root, "Installation fehlgeschlagen: " + str(e))
        raise
    finally:
        (root / LOCK).unlink(missing_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)
    if ok:
        return rel["version"]


if __name__ == "__main__" and len(sys.argv) == 5 and sys.argv[1] == "--apply":
    apply(Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
