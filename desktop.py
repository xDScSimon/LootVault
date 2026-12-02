"""Local Windows desktop shell with owned HTTP server lifetime."""
import ctypes
from pathlib import Path
import traceback
import threading
import time
import os
from close_policy import ClosePolicy
import winreg
from desktop_server import DesktopServer

ROOT = Path(__file__).resolve().parent
URL = 'http://127.0.0.1:8765'

def runtime_installed():
    key = r'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY, 0):
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as handle:
                    version, _ = winreg.QueryValueEx(handle, 'pv')
                    if version and version != '0.0.0.0':
                        return True
            except OSError:
                pass
    return False

def bring_to_front(title, report):
    """Use native asynchronous window positioning; never call WebView setters from shown."""
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        find = user32.FindWindowW
        find.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        find.restype = wintypes.HWND
        owner = user32.GetWindowThreadProcessId
        owner.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        owner.restype = wintypes.DWORD
        pos = user32.SetWindowPos
        pos.argtypes = [wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_uint]
        pos.restype = wintypes.BOOL
        activate = user32.SetForegroundWindow
        activate.argtypes = [wintypes.HWND]
        activate.restype = wintypes.BOOL
        hwnd = find(None, title)
        pid = wintypes.DWORD()
        if not hwnd or not owner(hwnd,ctypes.byref(pid)) or pid.value != os.getpid(): return
        # Asynchronous Z-order request, no move or resize.
        flags = 0x4000 | 0x0001 | 0x0002 | 0x0010
        try:
            pos(hwnd, ctypes.c_void_p(-1), 0,0,0,0, flags)
            activate(hwnd)
            time.sleep(.35)
        finally:
            pos(hwnd, ctypes.c_void_p(-2), 0,0,0,0, flags)
    except Exception as e:
        report('Fensteraktivierung: '+str(e))


def main():
    print("Desktop-Start",time.strftime("%Y-%m-%d %H:%M:%S"),flush=True)
    if not runtime_installed():
        ctypes.windll.user32.MessageBoxW(None, 'Microsoft WebView2 Runtime fehlt. Bitte installieren:\nhttps://developer.microsoft.com/microsoft-edge/webview2/\nDanach LOOTVAULT erneut starten.', 'LOOTVAULT', 0x30)
        return
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('xDScSimon.LootVault.Desktop')
    from online_update import check, LOCK, config, SettingsBridge, log
    if (ROOT / LOCK).exists():
        return
    from reset_password import setup_desktop
    if not setup_desktop():
        return
    import webview
    webview.settings['ALLOW_DOWNLOADS'] = True
    webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True  # only explicit manual product-search link
    import pystray
    from PIL import Image
    server = DesktopServer()
    tray = None
    tray_thread = None
    tray_ready = threading.Event()
    try:
        server.start()
        update_busy = threading.Lock()
        from urllib.parse import urlsplit
        def allowed():
            try:
                u=urlsplit(window.get_current_url() or '')
                return (u.scheme,u.netloc,u.path)==('http','127.0.0.1:8765','/')
            except Exception: return False
        def on_install():
            policy.exiting=True
            threading.Timer(0.8,window.destroy).start()
        class DesktopBridge(SettingsBridge):
            def lan_status(self):
                if not allowed():
                    return {"ok": False, "error": "Nur im lokalen Desktop-Fenster verfügbar."}
                return {"ok": True, **server.network_status()}

            def lan_enable(self, address):
                return self._run(lambda: server.enable_network(address))

            def lan_disable(self):
                return self._run(lambda: server.change_network(""))

        bridge=DesktopBridge(ROOT,allowed,update_busy,on_install)
        title='LOOTVAULT '+(ROOT/'VERSION.txt').read_text(encoding='utf-8').strip()
        print('WebView-Fenster erstellen',flush=True)
        window = webview.create_window(title, URL, width=1280, height=850,
                              min_size=(420, 500), background_color='#101510', js_api=bridge, on_top=False)
        focus_lock = threading.Lock()
        def raise_window():
            if not focus_lock.acquire(blocking=False): return
            try:
                bring_to_front(title, lambda message: log(ROOT, message))
            finally:
                focus_lock.release()
        # Only the initial window creation, not page loads or inventory sync.
        first_show = threading.Event()
        def shown():
            if not first_show.is_set():
                first_show.set()
                print('WebView shown',flush=True)
                threading.Thread(target=raise_window,daemon=True).start()
        window.events.shown += shown
        user32 = ctypes.windll.user32
        user32.GetActiveWindow.restype = ctypes.c_void_p
        user32.MessageBoxW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]

        def ask():
            return user32.MessageBoxW(user32.GetActiveWindow(),
                'Soll der LOOTVAULT-Server ebenfalls heruntergefahren werden?\n\n'
                'Ja: Programm und Server beenden.\n'
                'Nein: Server aktiv lassen (Handyzugriff bleibt moeglich).\n'
                'Abbrechen: Fenster offen lassen.', 'LOOTVAULT – Beenden',
                0x03 | 0x20 | 0x200)  # YES/NO/CANCEL, question, default Cancel

        policy = ClosePolicy(ask, window.hide, window.minimize, tray_ready.is_set)
        def notify(text):
            try:
                tray.notify(str(text), 'LOOTVAULT – Update')
            except Exception as e:
                from online_update import log
                log(ROOT, 'Tray notification: '+str(e)+'; '+str(text))

        def closing():
            if update_busy.locked() and not policy.exiting:
                notify('Desktop-Aktion läuft. Bitte nach Abschluss erneut schließen.')
                return False
            return policy.closing()

        window.events.closing += closing

        def reopen(icon, item):
            if not policy.exiting:
                window.show()
                window.restore()
                raise_window()

        def shutdown(icon, item):
            if update_busy.locked():
                notify('Desktop-Aktion läuft. Bitte nach Abschluss erneut beenden.')
                return
            policy.exiting = True
            window.destroy()

        def show_updates(run=False):
            if policy.exiting: return
            window.show(); window.restore()
            raise_window()
            try:
                window.evaluate_js('window.lootvaultUpdateOpen && window.lootvaultUpdateOpen('+('true' if run else 'false')+')')
            except Exception as e: notify('Bitte im Desktop-Fenster anmelden und Einstellungen > Updates öffnen.')
        def check_updates(icon, item):
            show_updates(True)
        def setup_updates(icon, item):
            show_updates(False)

        def open_update_log(icon, item):
            import subprocess
            path = ROOT / 'update.log'
            path.touch(exist_ok=True)
            subprocess.Popen(['notepad.exe', str(path)])

        with Image.open(ROOT / 'LOOTVAULT.ico') as image:
            tray_image = image.convert('RGBA')
        tray = pystray.Icon('LOOTVAULT', tray_image, 'LOOTVAULT – Server aktiv',
                            pystray.Menu(pystray.MenuItem('LOOTVAULT öffnen', reopen, default=True),
                                         pystray.MenuItem('Nach Updates suchen', check_updates),
                                         pystray.MenuItem('Update-Quelle einrichten', setup_updates),
                                         pystray.MenuItem('Update-Protokoll öffnen', open_update_log),
                                         pystray.MenuItem('Programm und Server beenden', shutdown)))

        def tray_setup(icon):
            icon.visible = True
            tray_ready.set()

        def run_tray():
            try:
                tray.run(setup=tray_setup)
            finally:
                tray_ready.clear()

        def start_tray():
            nonlocal tray_thread
            tray_thread = threading.Thread(target=run_tray, name='lootvault-tray', daemon=True)
            tray_thread.start()
            def startup_check():
                from online_update import find_release
                if not update_busy.acquire(blocking=False): return
                try:
                    c=config(ROOT)
                    if c and c.get('mode')!='auto':
                        rel=find_release(c,(ROOT/'VERSION.txt').read_text().strip())
                        if rel: notify('LOOTVAULT '+rel['version']+' verfügbar. Einstellungen > Updates öffnen.')
                except Exception as e: log(ROOT,'Startprüfung: '+str(e))
                finally: update_busy.release()
            threading.Thread(target=startup_check,daemon=True).start()

        print('WebView2 starten',flush=True)
        webview.start(start_tray, gui='edgechromium', private_mode=False,
                      storage_path=str(ROOT / 'desktop-profile'), icon=str(ROOT / 'LOOTVAULT.ico'))
    finally:
        try:
            if tray is not None and tray_thread is not None:
                tray.stop()
                tray_thread.join(timeout=3)
        finally:
            server.stop()

if __name__ == '__main__':
    try:
        main()
    except Exception:
        traceback.print_exc()
        try: ctypes.windll.user32.MessageBoxW(None, "Desktop-Start fehlgeschlagen. Details: launcher.log. Notfallstart: SERVER_LOOTVAULT.bat, dann Browser http://127.0.0.1:8765/login", "LOOTVAULT", 0x40030)
        except Exception: pass
        raise SystemExit(1)
