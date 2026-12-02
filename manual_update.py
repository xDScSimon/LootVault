"""Independent Windows updater, no webview, no running inventory server."""

import ctypes
import csv
import os
import socket
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent


def dialog(text, flags=0x40):
    user32 = ctypes.windll.user32
    fn = user32.MessageBoxW
    fn.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
    fn.restype = ctypes.c_int
    return fn(
        None, str(text), "LOOTVAULT – unabhängiger Updater", flags | 0x40000 | 0x10000
    )


def log(text):
    from online_update import log as write

    write(ROOT, text)


def check_stopped(root=ROOT):
    with socket.socket() as sock:
        sock.settimeout(0.5)
        if sock.connect_ex(("127.0.0.1", 8765)) == 0:
            raise RuntimeError(
                "LOOTVAULT-Server läuft noch (Port 8765). Bitte Programm UND Server beenden."
            )
    if os.name == "nt":
        # Do not terminate arbitrary processes. Refuse an update while the main launcher exists.
        p = subprocess.run(
            ["tasklist.exe", "/FI", "IMAGENAME eq LOOTVAULT.exe", "/FO", "CSV", "/NH"],
            capture_output=True,
            timeout=10,
            creationflags=0x08000000,
        )
        if p.returncode != 0:
            raise RuntimeError(
                "Prozessprüfung fehlgeschlagen. Windows neu starten und erneut versuchen."
            )
        for row in csv.reader(p.stdout.decode("utf-8", errors="replace").splitlines()):
            if row and row[0].casefold() == "lootvault.exe":
                raise RuntimeError(
                    "LOOTVAULT.exe läuft noch. Bitte vollständig beenden oder Windows neu starten."
                )


def choose_zip():
    # Native Windows file picker via the Python standard library (tkinter).
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return filedialog.askopenfilename(
            parent=root,
            title="Vertrauenswürdiges LOOTVAULT-Update auswählen",
            filetypes=[("LOOTVAULT Update ZIP", "*.zip")],
        )
    finally:
        root.destroy()


def local_version(path, current):
    from online_update import version
    from update_install import validate_archive
    from release_verify import verify

    verify(path)
    with ZipFile(path) as z:
        info = z.getinfo("VERSION.txt")
        if info.file_size > 64:
            raise ValueError("Ungültige VERSION.txt")
        v = z.read(info).decode("utf-8").strip()
    if version(v) < version(current):
        raise ValueError(
            "Ältere Version: Downgrade wird aus Sicherheitsgründen nicht automatisch installiert."
        )
    validate_archive(path, required_version=v)
    return v


def apply_payload(path, version, root=ROOT, progress=None):
    from online_update import LOCK
    from update_install import install

    check_stopped(root)
    lock = root / LOCK
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError(
            "Ein Update läuft oder eine alte Updatesperre ist vorhanden. Siehe REPARATUR_UPDATER.txt."
        )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        check_stopped(root)
        return install(path, root=root, required_version=version, progress=progress)
    finally:
        lock.unlink(missing_ok=True)


class UpdateWindow:
    def __init__(self, root, title="LOOTVAULT – Update Center"):
        import tkinter as tk
        from tkinter import ttk
        import queue

        self.tk = tk
        self.ttk = ttk
        self.root = Path(root)
        self.events = queue.Queue()
        self.busy = False
        w = self.window = tk.Tk()
        w.title(title)
        w.geometry("760x670")
        w.minsize(580, 520)
        w.configure(bg="#101510")
        try:
            w.iconbitmap(str(self.root / "LOOTVAULT.ico"))
        except Exception:
            pass
        style = ttk.Style(w)
        style.theme_use("clam")
        style.configure(
            "LV.Horizontal.TProgressbar",
            troughcolor="#29342c",
            background="#a4f94d",
            bordercolor="#29342c",
            lightcolor="#a4f94d",
            darkcolor="#a4f94d",
        )
        self.frame = tk.Frame(w, bg="#101510", padx=20, pady=16)
        self.frame.pack(fill="both", expand=True)

        def label(t, size=11, color="#e8f0e9"):
            x = tk.Label(
                self.frame,
                text=t,
                bg="#101510",
                fg=color,
                font=("Segoe UI", size),
                anchor="w",
                justify="left",
            )
            x.pack(fill="x", pady=(0, 7))
            return x

        label("LOOTVAULT  /  UPDATE CENTER", 20, "#a4f94d")
        self.versions = label("", 13)
        self.phase = label("Bereit", 12, "#a4f94d")
        self.detail = label("")
        self.detail.configure(wraplength=530)
        self.bar = ttk.Progressbar(
            self.frame, style="LV.Horizontal.TProgressbar", maximum=100
        )
        self.bar.pack(fill="x", pady=(0, 12))
        label("Release-Notizen / Dateien / Installationsprotokoll", 10, "#b3c1b6")
        pane = tk.Frame(self.frame, bg="#18211b")
        pane.pack(fill="both", expand=True)
        self.output = tk.Text(
            pane,
            bg="#18211b",
            fg="#e8f0e9",
            insertbackground="#fff",
            relief="flat",
            wrap="word",
            font=("Consolas", 10),
            state="disabled",
            padx=10,
            pady=8,
        )
        scroll = ttk.Scrollbar(pane, command=self.output.yview)
        self.output.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.output.pack(side="left", fill="both", expand=True)
        self.buttons = tk.Frame(self.frame, bg="#101510")
        self.buttons.pack(fill="x", pady=(12, 0))
        self.controls = []
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.after(40, self.drain)

    def button(self, text, fn, primary=False):
        b = self.tk.Button(
            self.buttons,
            text=text,
            command=fn,
            bg="#a4f94d" if primary else "#29342c",
            fg="#101510" if primary else "#e8f0e9",
            activebackground="#d0ff97",
            activeforeground="#101510",
            relief="flat",
            padx=13,
            pady=9,
            font=("Segoe UI", 10),
        )
        b.pack(side="left", padx=(0, 8))
        self.controls.append(b)
        return b

    def actions(self):
        for b in self.controls:
            b.destroy()
        self.controls = []

    def write(self, text):
        self.output.configure(state="normal")
        self.output.insert("end", str(text) + "\n")
        self.output.see("end")
        self.output.configure(state="disabled")

    def reset(self):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")

    def close(self):
        if self.busy:
            return
        self.window.destroy()

    def emit(self, *args):
        self.events.put(("progress", args))

    def run(self, work, done):
        import threading

        if self.busy:
            return
        self.busy = True
        self.done = done
        for b in self.controls:
            b.configure(state="disabled")

        def worker():
            try:
                self.events.put(("done", work(self.emit)))
            except Exception as e:
                try:
                    from online_update import log

                    log(self.root, traceback.format_exc())
                except Exception:
                    pass
                self.events.put(("error", str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def drain(self):
        import queue

        try:
            for _ in range(300):
                kind, data = self.events.get_nowait()
                if kind == "progress":
                    phase, done, total, detail = data
                    self.bar.stop()
                    self.bar.configure(mode="determinate" if total else "indeterminate")
                    if total:
                        self.bar.configure(value=100 * done / total)
                    else:
                        self.bar.start(14)
                    suffix = f" – {100 * done / total:.0f}%" if total else ""
                    self.phase.configure(text=phase + suffix)
                    count = (
                        f"{done / 1048576:.2f} / {total / 1048576:.2f} MiB"
                        if phase == "Download" and total
                        else f"{done} / {total} Dateien"
                        if total and phase in ("Entpacken", "Installieren")
                        else ""
                    )
                    self.detail.configure(text=(count + "  " + detail).strip())
                    if phase != "Download" and detail:
                        self.write(phase + ": " + detail)
                else:
                    self.busy = False
                    self.bar.stop()
                    self.bar.configure(mode="determinate")
                    for b in self.controls:
                        b.configure(state="normal")
                    if kind == "error":
                        self.phase.configure(text="Fehler – siehe update.log")
                        self.detail.configure(text=data[:500])
                        self.write("FEHLER: " + data)
                    else:
                        self.done(data)
        except queue.Empty:
            pass
        self.window.after(40, self.drain)

    def finish(self, target, auto_restart=False):
        self.phase.configure(text="Installation abgeschlossen")
        self.bar.configure(value=100)
        self.detail.configure(text="LOOTVAULT " + target + " wurde installiert.")
        self.actions()

        launched = False

        def restart():
            nonlocal launched
            if launched:
                return
            try:
                subprocess.Popen(
                    [str(self.root / "LOOTVAULT.exe")],
                    cwd=str(self.root),
                    close_fds=True,
                )
            except Exception as e:
                self.write("Start fehlgeschlagen: " + str(e))
                return
            launched = True
            self.close()

        self.button("LOOTVAULT starten", restart, True)
        self.button("Schließen", self.close)
        if auto_restart:
            self.detail.configure(text="LOOTVAULT " + target + " wurde installiert. Neustart folgt …")
            self.window.after(1200, restart)


def preview(path, root, version):
    from update_install import safe_entries

    with ZipFile(path) as z:
        entries = safe_entries(z, version)
        rows = []
        unchanged = 0
        for info in entries:
            dest = Path(root) / info.filename
            if not dest.exists():
                rows.append("NEU       " + info.filename)
            elif (
                dest.is_file()
                and not dest.is_symlink()
                and dest.read_bytes() == z.read(info)
            ):
                unchanged += 1
            else:
                rows.append("GEÄNDERT  " + info.filename)
        return (
            f"{len(rows)} neue/geänderte Dateien, {unchanged} unverändert.\n"
            + "\n".join(rows)
        )


def installation_window(root, work, auto_restart=False):
    try:
        ui = UpdateWindow(root)
    except Exception:
        # If Tk is missing, preserve the existing installer path and release the lock.
        try:
            target = work(lambda *a: None)
        except Exception as e:
            dialog("Update fehlgeschlagen: " + str(e) + "\nDetails: update.log", 0x30)
            return
        if auto_restart or dialog("LOOTVAULT " + target + " installiert. Jetzt starten?", 0x24) == 6:
            try:
                subprocess.Popen(
                    [str(Path(root) / "LOOTVAULT.exe")], cwd=str(root), close_fds=True
                )
            except Exception as e:
                dialog("Installation erfolgreich, Neustart fehlgeschlagen: " + str(e), 0x30)
        return
    ui.versions.configure(text="Installation des vorbereiteten Updates")
    ui.write("Bitte LOOTVAULT und die Update-Installation nicht unterbrechen.")
    ui.button("Schließen", ui.close)
    ui.run(work, lambda target: ui.finish(target, auto_restart=auto_restart))
    ui.window.mainloop()


def main():
    from online_update import (
        read_settings,
        validate_settings,
        find_release,
        download,
        version,
        LOCK,
    )
    from update_install import validate_archive
    from tkinter import filedialog, messagebox

    if not (ROOT / "LOOTVAULT.exe").is_file():
        raise RuntimeError(
            "Updater bitte direkt im bestehenden LOOTVAULT-Ordner starten."
        )
    check_stopped()
    if (ROOT / LOCK).exists():
        raise RuntimeError("Updatesperre vorhanden. Siehe REPARATUR_UPDATER.txt.")
    current = (ROOT / "VERSION.txt").read_text(encoding="utf-8-sig").strip()
    version(current)
    log("Manueller Updater gestartet; installierte Version: " + current)
    with tempfile.TemporaryDirectory(prefix="lootvault-manual-") as td:
        path = Path(td) / "payload.zip"
        ui = UpdateWindow(ROOT)
        ui.versions.configure(text="Installiert: V" + current)

        def start_screen():
            ui.actions()
            ui.button("GitHub prüfen", online, True)
            ui.button("Lokale ZIP", local)
            ui.button("Schließen", ui.close)

        def ready(target, files):
            ui.versions.configure(
                text="Installiert: V" + current + "   →   Ziel: V" + target
            )
            ui.phase.configure(text="Geprüft – bereit zur Installation")
            ui.bar.configure(value=100)
            ui.detail.configure(
                text="Automatische Sicherung vor der Installation. Bitte offene Entwürfe auf allen Geräten speichern."
            )
            ui.write("\nDATEIVORSCHAU\n" + files)
            ui.actions()

            def install_now():
                if not messagebox.askyesno(
                    "Installation bestätigen",
                    "Programmdateien aktualisieren? Vorher wird zwingend eine Datensicherung angelegt.\nAlle Entwürfe speichern; LOOTVAULT und Server müssen beendet sein.",
                    parent=ui.window,
                ):
                    return

                def work(emit):
                    backup = apply_payload(path, target, progress=emit)
                    log(
                        "Manuell installiert: " + target + "; Sicherung: " + str(backup)
                    )
                    return target

                ui.run(work, ui.finish)

            ui.button("Installieren", install_now, True)
            ui.button("Zurück", start_screen)
            ui.button("Schließen", ui.close)

        def online():
            try:
                c = validate_settings(read_settings(ROOT))
                if not c.get("enabled", True) and not messagebox.askyesno(
                    "Online-Updates",
                    "Online-Updates sind deaktiviert. Einmalig trotzdem prüfen?",
                    parent=ui.window,
                ):
                    return
            except Exception as e:
                ui.write(str(e))
                return
            ui.reset()
            ui.versions.configure(text="Installiert: V" + current)

            def lookup(emit):
                emit("GitHub prüfen", 0, 0, "Offizieller Updatekanal")
                return find_release(c, current)

            def found(rel):
                if not rel:
                    ui.phase.configure(text="LOOTVAULT ist aktuell")
                    ui.detail.configure(
                        text="Für eine Reparatur eine lokale ZIP wählen."
                    )
                    return
                target = rel["version"]
                ui.versions.configure(
                    text="Installiert: V" + current + "   →   Ziel: V" + target
                )
                ui.phase.configure(text="Update verfügbar")
                ui.detail.configure(
                    text=f"{rel['size'] / 1048576:.2f} MiB – {c['repository']}"
                )
                ui.write(
                    "RELEASE-NOTIZEN\n"
                    + (rel["notes"] or "Keine Release-Notizen vorhanden.")
                )
                ui.actions()

                def prepare():
                    def work(emit):
                        download(rel, path, progress=emit)
                        emit("Prüfen", 0, 0, "ZIP-Integrität und Dateiliste")
                        validate_archive(path, required_version=target)
                        return preview(path, ROOT, target)

                    ui.run(work, lambda files: ready(target, files))

                ui.button("Herunterladen & prüfen", prepare, True)
                ui.button("Zurück", start_screen)
                ui.button("Schließen", ui.close)

            ui.run(lookup, found)

        def local():
            selection = filedialog.askopenfilename(
                parent=ui.window,
                title="Vertrauenswürdiges LOOTVAULT-Update",
                filetypes=[("ZIP", "*.zip")],
            )
            if not selection or not messagebox.askyesno(
                "Lokales Update",
                "Die passende .zip.sig muss im selben Ordner liegen. Signatur und Paket prüfen?",
                parent=ui.window,
            ):
                return
            ui.reset()
            ui.write("Lokales Paket: " + Path(selection).name)

            def work(emit):
                import shutil

                source = Path(selection)
                if source.stat().st_size > 60_000_000:
                    raise ValueError("ZIP zu groß")
                emit("Prüfen", 0, 0, "Lokales Paket kopieren und validieren")
                shutil.copyfile(source, path)
                from release_verify import signature_path, MAX_SIGNATURE

                sig = signature_path(source)
                if not sig.is_file() or sig.stat().st_size > MAX_SIGNATURE:
                    raise ValueError("Passende .zip.sig fehlt oder ist ungültig.")
                shutil.copyfile(sig, signature_path(path))
                target = local_version(path, current)
                with ZipFile(path) as z:
                    notes = (
                        z.read("CHANGELOG.txt").decode("utf-8", errors="replace")[
                            -12000:
                        ]
                        if "CHANGELOG.txt" in z.namelist()
                        else "Kein Changelog enthalten."
                    )
                return target, notes, preview(path, ROOT, target)

            def found(result):
                target, notes, files = result
                ui.write("CHANGELOG\n" + notes)
                ready(target, files)

            ui.run(work, found)

        start_screen()
        ui.window.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        try:
            log("Manueller Updater: " + traceback.format_exc())
        except Exception:
            pass
        dialog("Update nicht möglich:\n" + str(e) + "\n\nDetails: update.log", 0x30)
        sys.exit(1)
