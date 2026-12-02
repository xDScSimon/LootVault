"""Local credentials, revocable sessions and the vault-wide privacy policy."""

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

SESSION_AGE = 7 * 86400


def password_hash(password):
    salt = secrets.token_bytes(16)
    digest = derive(password, salt)
    return f"scrypt-32768-8-3${salt.hex()}${digest.hex()}"


def derive(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=32768, r=8, p=3, dklen=32, maxmem=64 * 1024**2
    )


def matches(password, stored):
    if not stored:
        return False
    scheme, salt, digest = stored.split("$")
    return scheme == "scrypt-32768-8-3" and hmac.compare_digest(
        derive(password, bytes.fromhex(salt)), bytes.fromhex(digest)
    )


def token_id(token):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{43}", token or ""):
        return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()


class VaultAuth:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.database = self.directory / "vault-auth.db"

    @contextmanager
    def connection(self, write=False):
        with closing(sqlite3.connect(self.database, timeout=15)) as conn, conn:
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn

    def initialize(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.database, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        legacy = self.directory / "login.secret"
        env = os.environ.get("LOOTVAULT_PASSWORD", "").strip()
        with self.connection(write=True) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS credentials (id INTEGER PRIMARY KEY CHECK(id=1), local_hash TEXT, env_hash TEXT)"
            )
            conn.execute("INSERT OR IGNORE INTO credentials(id) VALUES(1)")
            conn.execute("CREATE TABLE IF NOT EXISTS account_profile (id INTEGER PRIMARY KEY CHECK(id=1), display_name TEXT NOT NULL)")
            conn.execute("INSERT OR IGNORE INTO account_profile VALUES(1,'Lokales Konto')")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS sessions (digest TEXT PRIMARY KEY, expires INTEGER NOT NULL)"
            )
            conn.execute("CREATE INDEX IF NOT EXISTS expires_at ON sessions(expires)")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS privacy (id INTEGER PRIMARY KEY CHECK(id=1), local INTEGER NOT NULL, ean INTEGER NOT NULL)"
            )
            conn.execute("INSERT OR IGNORE INTO privacy VALUES(1,1,1)")
            local, active = conn.execute(
                "SELECT local_hash,env_hash FROM credentials"
            ).fetchone()
            if legacy.is_file() and local is None:
                raw = legacy.read_bytes()
                encoding = (
                    "utf-16"
                    if raw.startswith((b"\xff\xfe", b"\xfe\xff"))
                    else "utf-8-sig"
                )
                password = raw.decode(encoding).strip()
                if password:
                    local = password_hash(password)
                    conn.execute("UPDATE credentials SET local_hash=?", (local,))
            if (env and not matches(env, active)) or (active and not env):
                conn.execute(
                    "UPDATE credentials SET env_hash=?",
                    (password_hash(env) if env else None,),
                )
                conn.execute("DELETE FROM sessions")
            conn.execute("DELETE FROM sessions WHERE expires<=?", (int(time.time()),))
        if local:
            legacy.unlink(missing_ok=True)
        return bool(local or env)

    def login(self, password):
        with self.connection(write=True) as conn:
            stored = conn.execute(
                "SELECT COALESCE(env_hash,local_hash) FROM credentials"
            ).fetchone()[0]
            if not matches(password, stored):
                return None
            token = secrets.token_urlsafe(32)
            now = int(time.time())
            conn.execute("DELETE FROM sessions WHERE expires<=?", (now,))
            conn.execute(
                "INSERT INTO sessions VALUES(?,?)", (token_id(token), now + SESSION_AGE)
            )
        return token

    def valid(self, token):
        digest = token_id(token)
        if digest is None:
            return False
        with self.connection() as conn:
            return (
                conn.execute(
                    "SELECT 1 FROM sessions WHERE digest=? AND expires>?",
                    (digest, int(time.time())),
                ).fetchone()
                is not None
            )

    def logout(self, token):
        with self.connection(write=True) as conn:
            conn.execute("DELETE FROM sessions WHERE digest=?", (token_id(token),))

    def set_password(self, new, *, old=None):
        new = new.strip()
        if not 8 <= len(new) <= 256:
            raise ValueError("Das neue Passwort muss 8 bis 256 Zeichen lang sein.")
        with self.connection(write=True) as conn:
            stored, env = conn.execute(
                "SELECT local_hash,env_hash FROM credentials"
            ).fetchone()
            if env or os.environ.get("LOOTVAULT_PASSWORD"):
                raise RuntimeError(
                    "Das Passwort wird über LOOTVAULT_PASSWORD verwaltet."
                )
            if old is not None and not matches(old.strip(), stored):
                raise ValueError("Das bisherige Passwort stimmt nicht.")
            conn.execute("UPDATE credentials SET local_hash=?", (password_hash(new),))
            conn.execute("DELETE FROM sessions")
        (self.directory / "login.secret").unlink(missing_ok=True)

    def account_name(self):
        with self.connection() as conn:
            return conn.execute("SELECT display_name FROM account_profile WHERE id=1").fetchone()[0]

    def set_account_name(self, name):
        name = name.strip()
        if not 1 <= len(name) <= 48 or any(ord(c) < 32 for c in name):
            raise ValueError("Kontoname: 1 bis 48 Zeichen.")
        with self.connection(write=True) as conn:
            conn.execute("UPDATE account_profile SET display_name=? WHERE id=1", (name,))
        return name

    def privacy(self):
        with self.connection() as conn:
            local, ean = conn.execute("SELECT local,ean FROM privacy").fetchone()
        locked = os.environ.get("LOOTVAULT_LOCAL_ONLY", "").lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        return {
            "local": bool(local or locked),
            "ean_online": bool(ean),
            "locked": locked,
        }

    def set_privacy(self, local, ean):
        if self.privacy()["locked"]:
            raise ValueError(
                "Der Lokalbetrieb ist in der Serverkonfiguration festgelegt."
            )
        with self.connection(write=True) as conn:
            conn.execute(
                "UPDATE privacy SET local=?,ean=? WHERE id=1", (int(local), int(ean))
            )
        return self.privacy()
