"""Create or reset a password at the machine that owns the vault."""

import getpass
import os
import socket
import sys
from pathlib import Path

from vault_auth import VaultAuth


def auth_store():
    return VaultAuth(
        os.environ.get("LOOTVAULT_DATA") or Path(__file__).resolve().parent
    )


def setup_desktop():
    store = auth_store()
    if store.initialize():
        return True
    import tkinter as tk
    from tkinter import messagebox, simpledialog

    root = tk.Tk()
    root.withdraw()
    try:
        while True:
            new = simpledialog.askstring(
                "LootVault einrichten",
                "Passwort für deine Vault festlegen (8–256 Zeichen)",
                show="*",
                parent=root,
            )
            if new is None:
                return False
            repeat = simpledialog.askstring(
                "LootVault einrichten", "Passwort wiederholen", show="*", parent=root
            )
            if repeat is None:
                return False
            if new == repeat:
                try:
                    store.set_password(new)
                    return True
                except ValueError as exc:
                    messagebox.showerror("Passwort", str(exc), parent=root)
            else:
                messagebox.showerror(
                    "Passwort", "Die Eingaben unterscheiden sich.", parent=root
                )
    finally:
        root.destroy()


def main():
    if os.environ.get("LOOTVAULT_PASSWORD"):
        print("Das Passwort wird über LOOTVAULT_PASSWORD verwaltet.")
        return 1
    with socket.socket() as sock:
        sock.settimeout(1)
        if sock.connect_ex(("127.0.0.1", 8765)) == 0:
            print("Zuerst den LootVault-Server beenden.")
            return 1
    store = auth_store()
    store.initialize()
    new = getpass.getpass("Neues Vault-Passwort (8–256 Zeichen): ")
    if new != getpass.getpass("Wiederholen: "):
        print("Die Eingaben unterscheiden sich.")
        return 1
    try:
        store.set_password(new)
    except ValueError as exc:
        print(exc)
        return 1
    print(
        "Passwort gespeichert. Bei allen Geräten ist eine neue Anmeldung erforderlich."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
