"""Own a separate HTTP process; close its stdin to request graceful shutdown."""
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parent

class DesktopServer:
    def __init__(self, app=None, host=None, port=8765):
        self.host = host or os.environ.get('LOOTVAULT_HOST', '127.0.0.1')
        self.port = port
        self.process = None

    def start(self):
        with socket.socket() as sock:
            sock.settimeout(.5)
            if sock.connect_ex(('127.0.0.1', self.port)) == 0:
                raise RuntimeError('Port bereits belegt. Vorhandenen Server zuerst beenden.')
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        self.process = subprocess.Popen([sys.executable, '-u', str(ROOT/'desktop_server.py'), '--child', self.host, str(self.port)], cwd=ROOT, stdin=subprocess.PIPE, creationflags=flags)
        expected = hashlib.sha256(os.path.normcase(str(ROOT)).encode('utf-8')).hexdigest()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        marker = Path(os.environ.get("LOOTVAULT_DATA") or ROOT) / ".vault-migrating"
        deadline = time.monotonic() + 90
        try:
            while time.monotonic() < deadline:
                if marker.is_file() and time.time() - marker.stat().st_mtime < 60:
                    deadline = time.monotonic() + 90
                if self.process.poll() is not None:
                    raise RuntimeError('HTTP-Prozess beendet: '+str(self.process.returncode))
                try:
                    with opener.open(f'http://127.0.0.1:{self.port}/login', timeout=1) as r:
                        if r.status == 200 and r.headers.get('X-LootVault-Instance') == expected:
                            print('Desktop HTTP bereit, PID', self.process.pid, flush=True)
                            return
                except (OSError, ValueError): pass
                time.sleep(.15)
            raise RuntimeError('HTTP-Server antwortet nicht innerhalb des Startzeitfensters.')
        except BaseException:
            self.stop()
            raise

    def stop(self):
        p = self.process
        if p is None: return
        self.process = None
        if p.stdin:
            try: p.stdin.close()
            except OSError: pass
        try: p.wait(timeout=15)
        except subprocess.TimeoutExpired:
            p.terminate()
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait()
        print('Desktop HTTP beendet:', p.returncode, flush=True)


def child(host, port):
    import uvicorn
    from app import app
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, timeout_graceful_shutdown=10, proxy_headers=True, forwarded_allow_ips='127.0.0.1'))
    def watch_parent():
        try: sys.stdin.buffer.read()
        finally: server.should_exit = True
    threading.Thread(target=watch_parent, daemon=True).start()
    server.run()

if __name__ == '__main__' and len(sys.argv)==4 and sys.argv[1]=='--child':
    child(sys.argv[2], int(sys.argv[3]))
