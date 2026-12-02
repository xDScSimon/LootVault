"""Own a separate HTTP process; close its stdin to request graceful shutdown."""
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
PRIVATE_NETWORKS = tuple(ipaddress.IPv4Network(value) for value in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16"
))


def private_ipv4(value):
    try:
        if not isinstance(value, str):
            return False
        address = ipaddress.IPv4Address(value)
        return any(address in network for network in PRIVATE_NETWORKS)
    except (ValueError, TypeError):
        return False


def local_addresses():
    """Prefer the address used by the default route, with other local choices."""
    addresses = set()
    preferred = ""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            # UDP connect chooses a local interface without sending a packet.
            sock.connect(("192.0.2.1", 9))
            preferred = sock.getsockname()[0]
            addresses.add(preferred)
    except OSError:
        pass
    try:
        for result in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addresses.add(result[4][0])
    except OSError:
        pass
    usable = []
    for address in addresses:
        if not private_ipv4(address):
            continue
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.bind((address, 0))
            usable.append(address)
        except OSError:
            continue
    return sorted(usable, key=lambda address: (
        address != preferred, ipaddress.IPv4Address(address)
    ))


def network_settings(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("enabled") is False:
            return ""
        if data.get("enabled") is True and private_ipv4(data.get("address")):
            return data["address"]
    except (OSError, ValueError, AttributeError):
        pass
    return None


def save_network_settings(path, address):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        json.dump({"enabled": bool(address), "address": address}, f)
        temporary = Path(f.name)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def listen_sockets(addresses, port):
    sockets = []
    try:
        for address in addresses:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sockets.append(sock)
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((address, port))
        return sockets
    except BaseException:
        for sock in sockets:
            sock.close()
        raise


def configure_windows_firewall(address, port):
    if not private_ipv4(address) or address not in local_addresses():
        raise ValueError("Diese LAN-Adresse gehört nicht zu diesem Vault-PC.")
    if sys.platform != "win32":
        return
    # The elevated process receives only a fixed, scoped firewall command.
    powershell = Path(os.environ.get("SystemRoot", "C:/Windows")) / (
        "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    name = "LootVault-LAN-" + hashlib.sha256(
        (str(ROOT) + "|" + address + "|" + str(port)).encode("utf-8")
    ).hexdigest()[:16]
    configure = f"""
$ErrorActionPreference = 'Stop'
try {{
    $interface = Get-NetIPAddress -AddressFamily IPv4 -IPAddress '{address}' | Select-Object -First 1
    $profile = Get-NetConnectionProfile -InterfaceIndex $interface.InterfaceIndex
    if ($profile.NetworkCategory -ne 'Private') {{ exit 12 }}
    $rule = Get-NetFirewallRule -Name '{name}' -ErrorAction SilentlyContinue
    if ($rule) {{
        Set-NetFirewallRule -Name '{name}' -Direction Inbound -Action Allow -Enabled True -Protocol TCP -LocalPort {port} -LocalAddress '{address}' -RemoteAddress LocalSubnet -Profile Private | Out-Null
    }} else {{
        New-NetFirewallRule -Name '{name}' -DisplayName 'LootVault Heimnetz' -Direction Inbound -Action Allow -Enabled True -Protocol TCP -LocalPort {port} -LocalAddress '{address}' -RemoteAddress LocalSubnet -Profile Private | Out-Null
    }}
    exit 0
}} catch {{ exit 1 }}
"""
    encoded = base64.b64encode(configure.encode("utf-16-le")).decode("ascii")
    command = (
        "$ErrorActionPreference = 'Stop'; "
        "$p = Start-Process -FilePath "
        "(Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe') "
        "-Verb RunAs -Wait -PassThru -ArgumentList "
        f"'-NoProfile','-NonInteractive','-EncodedCommand','{encoded}'; exit $p.ExitCode"
    )
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True, timeout=180,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode == 12:
        raise RuntimeError(
            "Windows stuft dieses Netzwerk nicht als privat ein. "
            "Stelle in Windows unter Netzwerk & Internet das vertrauenswürdige Heimnetz auf Privat und versuche es erneut."
        )
    if result.returncode:
        raise RuntimeError("Firewallfreigabe konnte nicht eingerichtet werden. Bestätige die Administratorabfrage.")


class DesktopServer:
    def __init__(self, app=None, host=None, port=8765):
        self.host = host or os.environ.get("LOOTVAULT_HOST", "127.0.0.1")
        self.port = port
        self.process = None
        self.network_file = Path(os.environ.get("LOOTVAULT_DATA") or ROOT) / "desktop_network.json"
        self.configured_lan = network_settings(self.network_file)
        self.active_lan = ""
        self.network_warning = ""

    def network_status(self):
        addresses = local_addresses()
        manual = self.configured_lan is None and self.host not in ("127.0.0.1", "localhost", "::1")
        running = self.process is not None and self.process.poll() is None
        active = self.active_lan if running and self.active_lan in addresses else ""
        if manual and not active and running:
            if self.host in ("0.0.0.0", "::"):
                active = addresses[0] if addresses else ""
            elif self.host in addresses:
                active = self.host
        return {
            "addresses": addresses,
            "address": active,
            "url": f"http://{active}:{self.port}" if active else "",
            "manual": manual,
            "warning": self.network_warning,
        }

    def start(self):
        if self.configured_lan is None:
            self._launch(self.host)
            return
        address = self.configured_lan
        if address and address in local_addresses():
            try:
                self._launch("127.0.0.1", address)
                return
            except (OSError, RuntimeError) as err:
                self.network_warning = f"Heimnetz konnte nicht gestartet werden: {err}"
        elif address:
            self.network_warning = "Die gespeicherte LAN-Adresse ist nicht verfügbar. Heimnetz erneut verbinden."
        self._launch("127.0.0.1")

    def enable_network(self, address):
        if not private_ipv4(address) or address not in local_addresses():
            raise ValueError("Bitte eine verfügbare LAN-Adresse auswählen.")
        if self.configured_lan == address and self.active_lan == address and self.process is not None and self.process.poll() is None:
            return self.network_status()
        configure_windows_firewall(address, self.port)
        return self.change_network(address)

    def change_network(self, address):
        if address and address not in local_addresses():
            raise ValueError("Diese LAN-Adresse gehört nicht zu diesem Vault-PC.")
        previous = self.configured_lan
        old_warning = self.network_warning
        if previous == address and self.active_lan == address and self.process is not None and self.process.poll() is None:
            save_network_settings(self.network_file, address)
            return self.network_status()
        self.stop()
        self.configured_lan = address
        self.network_warning = ""
        try:
            self._launch("127.0.0.1", address)
            save_network_settings(self.network_file, address)
        except (OSError, RuntimeError, ValueError):
            self.stop()
            self.configured_lan = previous
            self.network_warning = old_warning
            self.start()
            raise
        return self.network_status()

    def _launch(self, host, lan_address=""):
        with socket.socket() as sock:
            sock.settimeout(.5)
            if sock.connect_ex(("127.0.0.1", self.port)) == 0:
                raise RuntimeError("Port bereits belegt. Vorhandenen Server zuerst beenden.")
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.process = subprocess.Popen(
            [sys.executable, "-u", str(ROOT / "desktop_server.py"), "--child",
             host, str(self.port), lan_address],
            cwd=ROOT, stdin=subprocess.PIPE, creationflags=flags,
        )
        expected = hashlib.sha256(os.path.normcase(str(ROOT)).encode("utf-8")).hexdigest()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        marker = Path(os.environ.get("LOOTVAULT_DATA") or ROOT) / ".vault-migrating"
        deadline = time.monotonic() + 90
        targets = ["127.0.0.1"] + ([lan_address] if lan_address else [])
        try:
            while time.monotonic() < deadline:
                if marker.is_file() and time.time() - marker.stat().st_mtime < 60:
                    deadline = time.monotonic() + 90
                if self.process.poll() is not None:
                    raise RuntimeError("HTTP-Prozess beendet: " + str(self.process.returncode))
                try:
                    for target in targets:
                        with opener.open(f"http://{target}:{self.port}/login", timeout=1) as r:
                            if r.status != 200 or r.headers.get("X-LootVault-Instance") != expected:
                                raise ValueError("Unerwartete Server-Antwort")
                    self.active_lan = lan_address
                    print("Desktop HTTP bereit, PID", self.process.pid, flush=True)
                    return
                except (OSError, ValueError):
                    pass
                time.sleep(.15)
            raise RuntimeError("HTTP-Server antwortet nicht innerhalb des Startzeitfensters.")
        except BaseException:
            self.stop()
            raise

    def stop(self):
        process = self.process
        self.process = None
        self.active_lan = ""
        if process is None:
            return
        if process.stdin:
            try:
                process.stdin.close()
            except OSError:
                pass
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        print("Desktop HTTP beendet:", process.returncode, flush=True)


def child(host, port, lan_address=""):
    import uvicorn
    # Advertise precisely the additional interface used by this child.
    os.environ["LOOTVAULT_HOST"] = host
    if lan_address:
        os.environ["LOOTVAULT_DESKTOP_LAN"] = lan_address
    else:
        os.environ.pop("LOOTVAULT_DESKTOP_LAN", None)
    from app import app

    server = uvicorn.Server(uvicorn.Config(
        app, host=host, port=port, timeout_graceful_shutdown=10,
        proxy_headers=True, forwarded_allow_ips="127.0.0.1",
    ))

    def watch_parent():
        try:
            sys.stdin.buffer.read()
        finally:
            server.should_exit = True

    sockets = None
    if lan_address:
        if not private_ipv4(lan_address):
            raise ValueError("Nur private LAN-Adressen sind zulässig.")
        sockets = listen_sockets(("127.0.0.1", lan_address), port)
    threading.Thread(target=watch_parent, daemon=True).start()
    try:
        server.run(sockets=sockets)
    finally:
        for sock in sockets or []:
            sock.close()


if __name__ == "__main__" and len(sys.argv) in (4, 5) and sys.argv[1] == "--child":
    child(sys.argv[2], int(sys.argv[3]), sys.argv[4] if len(sys.argv) == 5 else "")
