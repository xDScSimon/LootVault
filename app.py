import sqlite3, json, io, os
from contextlib import closing
from html import escape
from typing import Literal
from threading import RLock
import shutil, sys, importlib.util
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, HTMLResponse, Response
import secrets, hmac, hashlib, time, base64, urllib.request, urllib.error, re
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("LOOTVAULT_DATA", str(ROOT)))
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / "lootvault.db"
import asyncio
import tempfile
from contextlib import asynccontextmanager, suppress
from starlette.concurrency import run_in_threadpool
from vault_auth import SESSION_AGE, VaultAuth
from vault_inventory import (
    GiveawayAction,
    change_giveaway_record,
    giveaway_overview_rows,
    Group,
    Item,
    catalog_rows,
    database,
    initialize,
    public_row,
    transition,
    with_images,
    write_item,
)
from vault_transfer import csv_rows, import_backup, json_rows, snapshot

AUTH = VaultAuth(DATA)
VERSION = (ROOT / "VERSION.txt").read_text(encoding="utf-8-sig").strip()
INSTANCE = hashlib.sha256(os.path.normcase(str(ROOT)).encode()).hexdigest()


@asynccontextmanager
async def lifespan(application):
    if not await asyncio.to_thread(AUTH.initialize):
        raise RuntimeError(
            "Zuerst lokal ein Passwort mit RESET_VAULTPW.bat oder python reset_password.py setzen."
        )
    await asyncio.to_thread(initialize, DB, verified_backup)
    publish_addresses()
    stop = asyncio.Event()
    task = asyncio.create_task(backup_loop(stop))
    try:
        yield
    finally:
        stop.set()
        await task


app = FastAPI(
    title="LOOTVAULT",
    version=VERSION,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    public = path.startswith(("/overlay/", "/assets/")) or path in (
        "/login",
        "/datenschutz",
        "/manifest.webmanifest",
        "/sw.js",
        "/icon.png",
        "/favicon.ico",
    )
    origin = request.headers.get("origin")
    if (
        request.method not in ("GET", "HEAD")
        and origin
        and origin.split("://", 1)[-1] != request.headers.get("host")
    ):
        response = JSONResponse({"detail": "Origin nicht erlaubt"}, 403)
    elif not public and not await run_in_threadpool(
        AUTH.valid, request.cookies.get("lv_session", "")
    ):
        response = (
            JSONResponse({"detail": "Bitte anmelden"}, 401)
            if path.startswith("/api/")
            else RedirectResponse("/login", 303)
        )
    else:
        response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    preview = path == "/api/creator/preview"
    response.headers["X-Frame-Options"] = "SAMEORIGIN" if preview else "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "connect-src 'self'; media-src 'self' blob:; worker-src 'self' blob:; frame-src 'self'; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors "
        + ("'self'" if preview else "'none'")
    )
    return response


@app.get("/login")
def login_page():
    return public_page(privacy=False, headers={"X-LootVault-Instance": INSTANCE})


@app.get("/datenschutz")
def privacy_page():
    return public_page(privacy=True)


def public_page(*, privacy, headers=None):
    operator = ""
    if privacy:
        try:
            with (DATA / "datenschutz-betreiber.txt").open(encoding="utf-8-sig") as file:
                notice = file.read(32769)
                if len(notice) <= 32768:
                    operator = notice.strip()
        except (OSError, UnicodeError):
            pass
    template = (ROOT / "login.html").read_text(encoding="utf-8")
    page = (
        template.replace("{{VERSION}}", VERSION)
        .replace("{{PUBLIC_TITLE}}", "Datenschutz" if privacy else "Anmelden")
        .replace("{{LOGIN_HIDDEN}}", "hidden" if privacy else "")
        .replace("{{PRIVACY_HIDDEN}}", "" if privacy else "hidden")
        .replace("{{OPERATOR_HIDDEN}}", "" if operator else "hidden")
        .replace("{{NO_OPERATOR_HIDDEN}}", "hidden" if operator else "")
        .replace("{{LOGIN_SCRIPT}}", "" if privacy else '<script src="/assets/login.js"></script>')
        .replace("{{OPERATOR_NOTICE}}", escape(operator))
    )
    return HTMLResponse(page, headers=headers)


class Login(BaseModel):
    password: str = Field(max_length=1024)


attempts = {}
attempts_lock = RLock()
attempts_checks = 0
MAX_ATTEMPT_IPS = 4096


def _allow_login_attempt(ip, now):
    global attempts_checks
    with attempts_lock:
        recent = [t for t in attempts.get(ip, []) if now - t < 60]
        if len(recent) >= 8:
            attempts[ip] = recent
            return False
        recent.append(now)
        attempts[ip] = recent
        attempts_checks += 1
        # Periodic pruning avoids an unbounded per-request scan while keeping stale
        # client addresses out of this in-memory rate-limit table.
        if attempts_checks % 128 == 0:
            for address, times in list(attempts.items()):
                active = [t for t in times if now - t < 60]
                if active:
                    attempts[address] = active
                else:
                    attempts.pop(address, None)
        if len(attempts) > MAX_ATTEMPT_IPS:
            oldest = min(
                attempts, key=lambda address: max(attempts[address], default=0)
            )
            attempts.pop(oldest, None)
        return True


@app.post("/login")
def login(body: Login, request: Request):
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    if not _allow_login_attempt(ip, now):
        raise HTTPException(429, "Zu viele Versuche; 60 Sekunden warten")
    token = AUTH.login(body.password.strip())
    if not token:
        raise HTTPException(401, "Falsches Passwort")
    with attempts_lock:
        attempts.pop(ip, None)
    response = JSONResponse({"ok": True})
    response.set_cookie(
        "lv_session",
        token,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        max_age=SESSION_AGE,
    )
    return response


@app.post("/api/logout")
def logout(request: Request):
    AUTH.logout(request.cookies.get("lv_session", ""))
    response = JSONResponse({"ok": True})
    response.delete_cookie("lv_session")
    response.headers["Clear-Site-Data"] = '"cache"'
    return response


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(
        ROOT / "manifest.webmanifest", media_type="application/manifest+json"
    )


@app.get("/sw.js")
def worker():
    return FileResponse(ROOT / "sw.js", media_type="application/javascript")


@app.get("/icon.png")
def icon():
    return FileResponse(ROOT / "icon.png")


@app.get("/favicon.ico")
def favicon():
    return FileResponse(ROOT / "LOOTVAULT.ico", media_type="image/x-icon")


class AccountProfile(BaseModel):
    display_name: str = Field(min_length=1, max_length=48)


@app.get("/api/account")
def account_profile():
    return {"display_name": AUTH.account_name()}


@app.put("/api/account")
def change_account_profile(body: AccountProfile):
    try:
        return {"display_name": AUTH.set_account_name(body.display_name)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/config")
def config():
    policy = AUTH.privacy()
    return dict(policy, ai=not policy["local"], version=VERSION)


class PrivacyChange(BaseModel):
    local: bool = Field(strict=True)
    ean_online: bool = Field(strict=True)


@app.put("/api/config")
def change_config(body: PrivacyChange):
    try:
        AUTH.set_privacy(body.local, body.ean_online)
    except ValueError as exc:
        raise HTTPException(403, str(exc)) from exc
    return config()


def require_online():
    if AUTH.privacy()["local"]:
        raise HTTPException(403, "Der Privatmodus ist für diese Vault aktiv.")


class Scan(BaseModel):
    photo: str = Field(max_length=4000000)
    name: str = ""
    barcode: str = ""


def image_bytes(photo):
    if not re.match(r"^data:image/(jpeg|png|webp);base64,", photo):
        raise HTTPException(400, "Bitte ein Foto aufnehmen")
    try:
        return base64.b64decode(photo.split(",", 1)[1], validate=True)
    except ValueError:
        raise HTTPException(400, "Ungültiges Foto")


@app.post("/api/scan")
def scan(body: Scan):
    try:
        import zxingcpp
        from PIL import Image
    except ImportError:
        raise HTTPException(
            503, "Barcode-Bibliothek fehlt. REPAIR_SCANNER.bat ausführen."
        )
    try:
        with Image.open(io.BytesIO(image_bytes(body.photo))) as im:
            if im.width * im.height > 16000000:
                raise HTTPException(400, "Foto zu groß")
            codes = zxingcpp.read_barcodes(im.convert("RGB"))
        return {
            "codes": list(
                dict.fromkeys(
                    x.text for x in codes if re.fullmatch(r"[0-9]{8,14}", x.text)
                )
            )
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Foto konnte nicht gelesen werden")


def lookup_code(code, local_only=False):
    code = code.strip()
    if not re.fullmatch(r"[0-9]{8,14}", code):
        return {"source": "none"}
    with connect() as c:
        rows = c.execute(
            "SELECT name,franchise,category,barcode FROM items WHERE barcode=? AND trashed_at IS NULL ORDER BY id DESC",
            (code,),
        ).fetchall()
    if rows:
        return dict(rows[0]) | {"source": "Inventar", "duplicates": len(rows)}
    policy = AUTH.privacy()
    if local_only or policy["local"] or not policy["ean_online"]:
        return {"source": "none", "local_only": True}
    # Open Products Facts is a community database; coverage is not guaranteed.
    try:
        req = urllib.request.Request(
            "https://world.openproductsfacts.org/api/v2/product/"
            + code
            + ".json?fields=product_name,product_name_de,brands,categories",
            headers={"User-Agent": f"LootVault/{VERSION} personal inventory"},
        )
        with urllib.request.urlopen(req, timeout=8) as r:
            result = json.load(r)
        product = result.get("product", {})
        name = product.get("product_name_de") or product.get("product_name")
        if name:
            return {
                "name": name,
                "notes": product.get("brands", ""),
                "source": "Open Products Facts",
                "barcode": code,
            }
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"source": "none"}
        return {
            "source": "none",
            "warning": "Öffentliche Produktdatenbank antwortet mit HTTP "
            + str(e.code)
            + ".",
        }
    except Exception:
        return {
            "source": "none",
            "warning": "Öffentliche Produktdatenbank nicht erreichbar.",
        }
    return {"source": "none"}


@app.get("/api/lookup/{code}")
def lookup(code: str, local: bool = False):
    return lookup_code(code, local_only=local)


@app.post("/api/identify")
def identify(body: Scan):
    require_online()
    raw = image_bytes(body.photo)
    payload = {
        "model": os.environ.get("LOOTVAULT_OLLAMA_MODEL", "qwen2.5vl:3b"),
        "stream": False,
        "format": "json",
        "messages": [
            {
                "role": "user",
                "content": "Identifiziere den Merchandise-Artikel anhand des Fotos. Lies sichtbaren Text. Gib nur JSON mit name, franchise, category (Figur, Kleidung, Plüschtier, Tasse, Poster, Gaming, Schlüsselanhänger, Sammlerartikel, Sonstiges), notes zurück. Unbekanntes leer lassen, nichts erfinden. Keine Preise.",
                "images": [base64.b64encode(raw).decode()],
            }
        ],
    }
    try:
        req = urllib.request.Request(
            os.environ.get("LOOTVAULT_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
            + "/api/chat",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=180) as r:
            result = json.load(r)
        out = json.loads(result["message"]["content"])
        return {
            k: v[:500]
            for k, v in out.items()
            if k in ("name", "franchise", "category", "notes") and isinstance(v, str)
        } | {"source": "Ollama (lokaler Vorschlag)"}
    except urllib.error.HTTPError as e:
        raise HTTPException(
            503,
            "Ollama antwortet mit HTTP "
            + str(e.code)
            + ". Modell qwen2.5vl:3b und launcher.log prüfen.",
        )
    except urllib.error.URLError:
        raise HTTPException(
            503, "Ollama nicht erreichbar. Hintergrunddienst und Port 11434 prüfen."
        )
    except TimeoutError:
        raise HTTPException(
            504, "Ollama braucht zu lange. Modell prüfen und erneut versuchen."
        )
    except Exception:
        raise HTTPException(
            503,
            "Ollama hat keine verwertbare Antwort geliefert. Erneut mit einem klaren Produktfoto versuchen.",
        )


class ResearchRequest(BaseModel):
    name: str = Field(default="", max_length=300)
    franchise: str = Field(default="", max_length=120)
    barcode: str = Field(default="", max_length=40)


@app.post("/api/research")
def online_research(body: ResearchRequest):
    require_online()
    from web_research import research

    return research(
        body.name, body.franchise, body.barcode if AUTH.privacy()["ean_online"] else ""
    )


class PasswordChange(BaseModel):
    old: str = Field(max_length=1024)
    new: str = Field(min_length=8, max_length=256)


@app.post("/api/password")
def change_password(body: PasswordChange):
    try:
        AUTH.set_password(body.new, old=body.old)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


def connect():
    return database(DB)


@app.get("/")
def home():
    return html_page("index.html")


def html_page(name, headers=None):
    return HTMLResponse(
        (ROOT / name).read_text(encoding="utf-8").replace("{{VERSION}}", VERSION),
        headers=headers,
    )


@app.get("/api/items")
def items():
    return StreamingResponse(
        json_rows(DB, active=True, order_by_month=True), media_type="application/json"
    )


@app.get("/api/revision")
def revision():
    with connect() as c:
        return {
            "revision": c.execute(
                "SELECT revision FROM vault_revision WHERE id=1"
            ).fetchone()[0]
        }


catalog_lock = RLock()
catalog_cache = None


@app.get("/api/catalog")
def catalog():
    global catalog_cache
    with connect() as c:
        c.execute("BEGIN")
        rev = c.execute("SELECT revision FROM vault_revision WHERE id=1").fetchone()[0]
        with catalog_lock:
            if catalog_cache is not None and catalog_cache["revision"] == rev:
                return catalog_cache
        result = {"revision": rev, "items": catalog_rows(c)}
    with catalog_lock:
        if catalog_cache is None or catalog_cache["revision"] <= rev:
            catalog_cache = result
    return result


def current_row(conn, item_id, request=None):
    row = conn.execute(
        "SELECT * FROM items WHERE id=? AND trashed_at IS NULL", (item_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Artikel nicht mehr vorhanden.")
    if request is not None:
        expected = request.headers.get("if-match")
        if not expected:
            raise HTTPException(
                428, "Artikelversion fehlt. Bitte den Artikel erneut öffnen."
            )
        if expected not in (row["version"], '"' + row["version"] + '"'):
            raise HTTPException(
                409,
                "Artikel wurde auf einem anderen Gerät geändert. Bitte den Entwurf abgleichen.",
            )
    return row


@app.get("/api/items/{id}")
def get_item(id: int):
    with connect() as c:
        c.execute("BEGIN")
        return with_images(c, current_row(c, id))


class PriceBasisChange(BaseModel):
    basis: Literal["unknown", "confirmed", "estimate"]


@app.patch("/api/items/{id}/price-basis")
def change_price_basis(id: int, body: PriceBasisChange, request: Request):
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        row = current_row(c, id, request)
        if row["price_cents"] is None and body.basis != "unknown":
            raise HTTPException(422, "Für diesen Artikel ist kein Preis eingetragen.")
        version = row["version"]
        if row["price_basis"] != body.basis:
            version = secrets.token_hex(16)
            c.execute(
                "UPDATE items SET price_basis=?,version=? WHERE id=?",
                (body.basis, version, id),
            )
        return {"ok": True, "price_basis": body.basis, "version": version}


@app.get("/api/items/{id}/photo")
def item_photo(id: int, thumb: bool = False, slot: int = 0, v: str = ""):
    with connect() as c:
        column = "thumbnail" if thumb else "original"
        row = c.execute(
            f"SELECT p.digest,p.mime,p.{column} FROM item_photos p JOIN items i ON i.id=p.item_id WHERE p.item_id=? AND p.slot=? AND i.trashed_at IS NULL",
            (id, slot),
        ).fetchone()
    if row is None or (v and v != row["digest"]):
        raise HTTPException(404, "Kein passendes Produktfoto.")
    headers = {"Cache-Control": "private, max-age=31536000, immutable"} if v else {}
    return Response(
        row[2], media_type="image/jpeg" if thumb else row["mime"], headers=headers
    )


def save_item(c, item, **kwargs):
    try:
        return write_item(
            c, item.model_dump(), supplied=item.model_fields_set, **kwargs
        )
    except ValueError as exc:
        raise HTTPException(422, "Artikel oder Produktfoto ungültig.") from exc


@app.post("/api/items")
def add(item: Item):
    with connect() as c:
        return {"id": save_item(c, item)}


@app.put("/api/items/{id}")
def edit(id: int, item: Item, request: Request):
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        previous = current_row(c, id, request)
        save_item(c, item, item_id=id, previous=previous)
    return {"ok": True}


class StockChange(BaseModel):
    in_stock: bool


class GroupChange(BaseModel):
    inventory_group: Group


def move_item(id, request, *, group=None, stock=None):
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        row = current_row(c, id, request)
        old = public_row(row)
        status = old["status"]
        if stock and status in ("Verschenkt", "Verkauft", "Wunschliste"):
            status = "Sammlung"
        group, detail = transition(
            group, status, old["in_stock"] if stock is None else stock
        )
        c.execute(
            "UPDATE items SET inventory_group=?,status_detail=?,version=? WHERE id=?",
            (group, detail, secrets.token_hex(16), id),
        )
    return {"ok": True}


@app.patch("/api/items/{id}/stock")
def change_stock(id: int, body: StockChange, request: Request):
    return move_item(id, request, stock=body.in_stock)


@app.patch("/api/items/{id}/group")
def change_inventory_group(id: int, body: GroupChange, request: Request):
    return move_item(id, request, group=body.inventory_group)


class GiveawayChange(BaseModel):
    action: GiveawayAction


@app.get("/api/giveaway-history")
def giveaway_overview():
    with connect() as c:
        return giveaway_overview_rows(c)


@app.patch("/api/giveaway-history/{id}")
def change_giveaway(id: int, body: GiveawayChange, request: Request):
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        row = current_row(c, id, request)
        try:
            change_giveaway_record(c, row, body.action)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
    return {"ok": True}


@app.delete("/api/items/{id}")
def remove(id: int, request: Request):
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        current_row(c, id, request)
        c.execute(
            "UPDATE items SET trashed_at=?,version=? WHERE id=?",
            (int(time.time()), secrets.token_hex(16), id),
        )
    return {"ok": True}


@app.get("/api/export")
def export():
    return StreamingResponse(
        csv_rows(DB),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=lootvault.csv"},
    )


@app.get("/api/backup")
def backup():
    return StreamingResponse(
        json_rows(DB),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=lootvault-backup.json"},
    )


def verified_backup(target):
    snapshot(DB, target)


@app.post("/api/restore")
async def restore(request: Request):
    with tempfile.TemporaryDirectory(dir=DATA) as directory:
        upload = Path(directory) / "restore.json"
        with upload.open("wb") as out:
            async for chunk in request.stream():
                if chunk:
                    await run_in_threadpool(out.write, chunk)
        try:
            count = await run_in_threadpool(
                import_backup, upload, DB, Path(directory) / "staged.db"
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except (sqlite3.Error, OSError) as exc:
            raise HTTPException(
                500,
                "Wiederherstellung fehlgeschlagen. Speicherplatz und Schreibrechte prüfen.",
            ) from exc
    return {"ok": True, "count": count}


def daily_backup():
    from datetime import date

    folder = DATA / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / f"{date.today()}.db"
    if not target.exists():
        verified_backup(target)
    for old in sorted(folder.glob("????-??-??.db"))[:-14]:
        old.unlink(missing_ok=True)


external_lock = RLock()
external_last = {"status": "pending", "last": None}


def external_directory():
    value = os.environ.get("LOOTVAULT_EXTERNAL_BACKUP", "").strip()
    if not value:
        return None
    folder = Path(value).expanduser()
    if not folder.is_absolute():
        raise ValueError("Externer Pfad muss absolut sein")
    folder = folder.resolve()
    if (
        folder == DATA.resolve()
        or folder == ROOT.resolve()
        or folder.is_relative_to(DATA.resolve())
        or folder.is_relative_to(ROOT.resolve())
    ):
        raise ValueError("Separaten Sicherungsordner außerhalb von LOOTVAULT verwenden")
    if not folder.is_dir():
        raise ValueError("Sicherungsziel nicht erreichbar")
    return folder


def external_backup(force=False):
    from datetime import datetime

    with external_lock:
        try:
            folder = external_directory()
            if folder is None:
                return {"configured": False, "status": "disabled", "last": None}
            prefix = "lootvault-" + INSTANCE[:12] + "-"
            now = datetime.now()
            day = now.strftime("%Y%m%d")
            daily = folder / (prefix + day + ".db")
            target = (
                folder / (prefix + now.strftime("%Y%m%d-%H%M%S-%f") + ".db")
                if force
                else daily
            )
            if force or not target.exists():
                verified_backup(target)
            else:
                with closing(
                    sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)
                ) as c:
                    if c.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                        raise RuntimeError(
                            "Externe Tagesdatei beschädigt; manuelle Sicherung verwenden"
                        )
            external_last.update(
                status="ok",
                last=datetime.fromtimestamp(target.stat().st_mtime).isoformat(
                    timespec="seconds"
                ),
            )
            return {"configured": True, **external_last, "name": target.name}
        except Exception as e:
            external_last.update(status="error")
            print("External backup failed:", type(e).__name__, flush=True)
            if force:
                raise HTTPException(
                    503,
                    "Externe Sicherung fehlgeschlagen. Ziel und Schreibrechte lokal prüfen.",
                ) from e
            return {"configured": True, **external_last}


@app.get("/api/external-backup")
def external_status():
    configured = bool(os.environ.get("LOOTVAULT_EXTERNAL_BACKUP", "").strip())
    with external_lock:
        return (
            {"configured": configured, **external_last}
            if configured
            else {"configured": False, "status": "disabled", "last": None}
        )


@app.post("/api/external-backup")
def external_now():
    if not os.environ.get("LOOTVAULT_EXTERNAL_BACKUP", "").strip():
        raise HTTPException(409, "Externen Sicherungspfad zuerst lokal konfigurieren.")
    return external_backup(True)


@app.get("/api/diagnostics")
def diagnostics():
    import platform

    checks = []

    def add(name, status, detail):
        checks.append({"name": name, "status": status, "detail": detail})

    add("HTTP-Server", "ok", "Antwort von LOOTVAULT " + app.version)
    try:
        with connect() as c:
            ok = c.execute("PRAGMA quick_check").fetchall()
            count = c.execute(
                "SELECT COUNT(*) FROM items WHERE trashed_at IS NULL"
            ).fetchone()[0]
        add(
            "SQLite",
            "ok" if len(ok) == 1 and ok[0][0] == "ok" else "error",
            str(count) + " aktive Positionen; Integritätsprüfung",
        )
    except Exception:
        add("SQLite", "error", "Datenbankprüfung fehlgeschlagen")
    try:
        free = shutil.disk_usage(DATA).free
        add(
            "Speicherplatz",
            "ok" if free >= 512 * 1024**2 else "warning",
            str(round(free / 1024**3, 2)) + " GiB frei",
        )
    except OSError:
        add("Speicherplatz", "warning", "Nicht ermittelbar")
    for name, module in [
        ("Barcode", "zxingcpp"),
        ("Bildverarbeitung", "PIL"),
        ("Websuche", "ddgs"),
    ]:
        present = importlib.util.find_spec(module) is not None
        add(
            name,
            "ok" if present else "warning",
            "Bibliothek vorhanden" if present else "Bibliothek fehlt",
        )
    try:
        require_online()
        url = os.environ.get("LOOTVAULT_OLLAMA_URL", "http://127.0.0.1:11434").rstrip(
            "/"
        )
        with urllib.request.urlopen(url + "/api/tags", timeout=3) as r:
            models = [x["name"] for x in json.loads(r.read(2 * 1024 * 1024))["models"]]
        model = os.environ.get("LOOTVAULT_OLLAMA_MODEL", "qwen2.5vl:3b")
        add(
            "Ollama",
            "ok" if model in models else "warning",
            "Modell verfügbar" if model in models else "Konfiguriertes Modell fehlt",
        )
    except HTTPException:
        add("Ollama", "ok", "Privatmodus aktiv; keine Verbindung aufgebaut")
    except Exception:
        add("Ollama", "warning", "API nicht erreichbar oder ungültige Antwort")
    ext = external_status()
    add(
        "Externe Sicherung",
        "ok" if ext["status"] == "ok" else "warning",
        ("Letzte Prüfung fehlgeschlagen; " if ext["status"] == "error" else "")
        + (
            "Letzter Erfolg: " + ext["last"]
            if ext.get("last")
            else (
                "Noch keine erfolgreiche Sicherung"
                if ext["configured"]
                else "Nicht konfiguriert"
            )
        ),
    )
    add(
        "Updatekanal",
        "ok",
        "Offizieller Kanal fest hinterlegt; kein Live-Download geprüft",
    )
    return {
        "version": app.version,
        "python": sys.version.split()[0],
        "platform": platform.system(),
        "checks": checks,
    }


async def backup_loop(stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(daily_backup)
        except Exception as exc:
            print("Backupfehler:", exc, flush=True)
        if os.environ.get("LOOTVAULT_EXTERNAL_BACKUP", "").strip():
            await asyncio.to_thread(external_backup)
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=3600)


@app.get("/api/trash")
def trash():
    with connect() as c:
        return [
            dict(r)
            for r in c.execute(
                "SELECT id,name,month,qty,version FROM items WHERE trashed_at IS NOT NULL ORDER BY id DESC"
            )
        ]


@app.post("/api/trash/{id}/restore")
def restore_item(id: int):
    with connect() as c:
        if not c.execute(
            "UPDATE items SET trashed_at=NULL,version=? WHERE id=? AND trashed_at IS NOT NULL",
            (secrets.token_hex(16), id),
        ).rowcount:
            raise HTTPException(404, "Artikel nicht im Papierkorb")
    return {"ok": True}


@app.delete("/api/trash/{id}")
def purge(id: int, request: Request):
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        version = request.headers.get("if-match")
        if not version:
            raise HTTPException(428, "Artikelversion fehlt.")
        if not c.execute(
            "DELETE FROM items WHERE id=? AND version=? AND trashed_at IS NOT NULL",
            (id, version),
        ).rowcount:
            raise HTTPException(409, "Papierkorb wurde geändert. Bitte neu laden.")
    return {"ok": True}


@app.get("/api/backups")
def backups():
    folder = DATA / "backups"
    folder.mkdir(exist_ok=True)
    return [
        {"name": p.name, "size": p.stat().st_size}
        for p in sorted(folder.glob("*.db"), reverse=True)
    ]


@app.post("/api/backups")
def create_backup():
    from datetime import datetime

    folder = DATA / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / ("manual-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".db")
    try:
        verified_backup(target)
    except Exception as e:
        print("Manual backup failed:", e, flush=True)
        raise HTTPException(
            500, "Sicherung fehlgeschlagen. Keine neue Sicherungsdatei erstellt."
        ) from e
    return {"name": target.name}


@app.get("/api/backups/{name}")
def download_backup(name: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.db", name):
        raise HTTPException(400, "Ungültiger Dateiname")
    path = DATA / "backups" / name
    if not path.is_file():
        raise HTTPException(404, "Backup nicht gefunden")
    return StreamingResponse(
        json_rows(path),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={name}.json"},
    )


@app.get("/api/qr")
def qr(address: str):
    from urllib.parse import urlparse

    u = urlparse(address)
    if (
        u.scheme not in ("http", "https")
        or not u.hostname
        or u.username
        or u.password
        or len(address) > 300
    ):
        raise HTTPException(400, "Gültige HTTP(S)-Adresse eingeben")
    try:
        import qrcode

        img = qrcode.make(address)
        out = io.BytesIO()
        img.save(out, format="PNG")
        return Response(out.getvalue(), media_type="image/png")
    except ImportError:
        raise HTTPException(
            503,
            "QR-Bibliothek fehlt. LOOTVAULT aus dem vollständigen Update-Paket erneut installieren.",
        )


class ScannerSource(BaseModel):
    address: str = Field(default="", max_length=300)


def scanner_address(address):
    from urllib.parse import urlsplit

    address = address.strip().rstrip("/")
    if not address:
        return ""
    try:
        u = urlsplit(address)
        port = u.port
        if (
            u.scheme != "https"
            or not u.hostname
            or u.username
            or u.password
            or u.path
            or u.query
            or u.fragment
            or any(c.isspace() or c in "\\" for c in address)
        ):
            raise ValueError()
    except ValueError:
        raise HTTPException(
            400,
            "HTTPS-Serveradresse ohne Pfad eingeben (z. B. https://pc.example.ts.net)",
        )
    return address


@app.get("/api/scanner-source")
def get_scanner_source():
    p = DATA / "scanner_source.json"
    try:
        return {
            "address": scanner_address(
                json.loads(p.read_text(encoding="utf-8"))["address"]
            )
        }
    except (OSError, ValueError, KeyError, TypeError, HTTPException):
        return {"address": ""}


@app.put("/api/scanner-source")
def set_scanner_source(body: ScannerSource):
    import tempfile

    address = scanner_address(body.address)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=DATA, delete=False
    ) as f:
        json.dump({"address": address}, f)
        tmp = Path(f.name)
    try:
        os.replace(tmp, DATA / "scanner_source.json")
    finally:
        tmp.unlink(missing_ok=True)
    return {"address": address}


def lan_addresses():
    import ipaddress, socket

    if os.environ.get("LOOTVAULT_ADVERTISE_LAN") == "0":
        return []
    desktop_lan = os.environ.get("LOOTVAULT_DESKTOP_LAN")
    if desktop_lan:
        from desktop_server import private_ipv4
        return [f"http://{desktop_lan}:8765"] if private_ipv4(desktop_lan) else []
    host = os.environ.get("LOOTVAULT_HOST", "127.0.0.1")
    if host in ("localhost", "127.0.0.1", "::1"):
        return []
    try:
        ips = socket.getaddrinfo(
            socket.gethostname() if host in ("0.0.0.0", "::") else host,
            None,
            socket.AF_INET,
        )
    except OSError:
        return []
    return sorted(
        {
            f"http://{r[4][0]}:8765"
            for r in ips
            if not ipaddress.ip_address(r[4][0]).is_loopback
        }
    )


def publish_addresses():
    path = ROOT / "HANDY_ADRESSE.txt"
    try:
        ips = lan_addresses()
        if ips:
            path.write_text("\n".join(ips) + "\n", encoding="utf-8")
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass


@app.get("/api/addresses")
def addresses():
    return {"addresses": lan_addresses()}


def load_creator():
    try:
        obj = json.loads((DATA / "creator_state.json").read_text(encoding="utf-8"))
        token, month = obj["token"], obj["month"]
        if re.fullmatch(r"[A-Za-z0-9_-]{43}", token) and re.fullmatch(
            r"\d{4}-(0[1-9]|1[0-2])", month
        ):
            return token, month
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return "", ""


def save_creator(token, month):
    import tempfile

    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=DATA, delete=False
    ) as f:
        json.dump({"token": token, "month": month}, f)
        tmp = Path(f.name)
    try:
        os.replace(tmp, DATA / "creator_state.json")
    finally:
        tmp.unlink(missing_ok=True)


creator = load_creator()
import threading

camera_lock = threading.Lock()
camera_frame = None
scan_event = None


@app.get("/api/creator/status")
def creator_status():
    return {"token": creator[0], "month": creator[1]}


class CreatorStart(BaseModel):
    # Retain the legacy month field for older clients and existing links.
    month: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


@app.post("/api/creator/start")
def creator_start(body: CreatorStart):
    global creator, camera_frame, scan_event
    with camera_lock:
        token = creator[0] or secrets.token_urlsafe(32)
        month = body.month or creator[1] or time.strftime("%Y-%m")
        if creator != (token, month):
            save_creator(token, month)
            creator = (token, month)
            camera_frame = None
            scan_event = None
    return {"token": token}


@app.post("/api/creator/stop")
def creator_stop():
    global creator, camera_frame, scan_event
    with camera_lock:
        save_creator("", "")
        creator = ("", "")
        camera_frame = None
        scan_event = None
    return {"ok": True}


def verify_overlay(token):
    expected, month = creator
    if (
        not expected
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
        or not hmac.compare_digest(token, expected)
    ):
        raise HTTPException(404, "Overlay deaktiviert")
    return month


@app.get("/api/creator/preview")
def creator_preview():
    return FileResponse(ROOT / "overlay.html")


@app.get("/overlay/{token}")
def overlay(token: str):
    verify_overlay(token)
    return FileResponse(ROOT / "overlay.html")


class CreatorScan(BaseModel):
    barcode: str = Field(pattern=r"^[0-9]{8,14}$")


class CreatorScanUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=300)
    franchise: str | None = Field(default=None, max_length=300)
    category: str | None = Field(default=None, max_length=100)
    sequence: int | None = Field(default=None, ge=1, le=2**53 - 1)
    price: float | None = Field(default=None, ge=0, le=92233720368547758.07, allow_inf_nan=False)
    photo: str | None = Field(default=None, max_length=4000000)


@app.post("/api/creator/scan")
def creator_scan(body: CreatorScan):
    """A confirmed scan, never a catalog change, is the sole automatic trigger."""
    global scan_event, camera_frame
    with camera_lock:
        if not creator[0]:
            return {"id": None}
        # A matching EAN can supply a product thumbnail, not any other item.
        with connect() as c:
            row = c.execute(
                """SELECT i.name,i.franchise,i.category,i.price_cents,p.thumbnail FROM items i
                   LEFT JOIN item_photos p ON p.item_id=i.id AND p.slot=0
                   WHERE i.barcode=? AND i.trashed_at IS NULL
                   ORDER BY i.id DESC LIMIT 1""",
                (body.barcode,),
            ).fetchone()
        photo = row["thumbnail"] if row else None
        scan_event = {
            "id": secrets.token_hex(16),
            "barcode": body.barcode,
            "name": row["name"] if row else "",
            "franchise": row["franchise"] if row else "",
            "category": row["category"] if row else "",
            "sequence": 0,
            "price": row["price_cents"] / 100 if row and row["price_cents"] is not None else None,
            "photo": photo,
            "photo_key": secrets.token_hex(16) if photo else "",
            "published": time.monotonic(),
        }
        camera_frame = None
        return {"id": scan_event["id"]}


def scan_photo(data):
    from PIL import Image, ImageOps

    try:
        with Image.open(io.BytesIO(image_bytes(data))) as im:
            if im.width * im.height > 16000000:
                raise ValueError("Foto zu groß")
            im = ImageOps.exif_transpose(im)
            im.thumbnail((800, 800))
            out = io.BytesIO()
            im.convert("RGB").save(out, format="JPEG", quality=85)
            return out.getvalue()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, "Ungültiges Produktfoto") from exc


class CreatorReveal(CreatorScan):
    # The streaming snapshot deliberately excludes every private capture field.
    model_config = {"extra": "forbid"}
    name: str = Field(min_length=1, max_length=300)
    franchise: str = Field(default="", max_length=300)
    category: str = Field(default="", max_length=100)
    price: float | None = Field(default=None, ge=0, le=92233720368547758.07, allow_inf_nan=False)
    photo: str = Field(default="", max_length=4000000)


@app.post("/api/creator/scan/reveal")
def creator_reveal(body: CreatorReveal):
    """Publish a complete reviewed card atomically, never a partial scan."""
    global scan_event, camera_frame
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Artikelnamen für die OBS-Freigabe eingeben.")
    photo = scan_photo(body.photo) if body.photo else None
    with camera_lock:
        if not creator[0]:
            return {"id": None}
        scan_event = {
            "id": secrets.token_hex(16),
            "barcode": body.barcode,
            "name": name,
            "franchise": body.franchise.strip(),
            "category": body.category.strip(),
            "sequence": 0,
            "price": body.price,
            "photo": photo,
            "photo_key": secrets.token_hex(16) if photo else "",
            "published": time.monotonic(),
            "manual": True,
        }
        camera_frame = None
        return {"id": scan_event["id"]}


@app.patch("/api/creator/scan/{event_id}")
def creator_scan_update(event_id: str, body: CreatorScanUpdate):
    global scan_event
    # Decode before the lock, then verify the event again to reject stale
    # responses (e.g. a slow phone lookup after another device scans).
    photo = scan_photo(body.photo) if body.photo else None
    with camera_lock:
        if not creator[0] or not scan_event or scan_event["id"] != event_id:
            raise HTTPException(409, "Dieser Scan ist nicht mehr aktuell.")
        if scan_event.get("manual"):
            raise HTTPException(409, "Manuell freigegebene Funde nur erneut freigeben.")
        # A timed-out upload may still finish on the server after the next
        # update; never let it overwrite newer data of the same scan.
        if body.sequence is not None and body.sequence <= scan_event["sequence"]:
            raise HTTPException(409, "Diese Scan-Aktualisierung ist veraltet.")
        changes = body.model_fields_set
        updated = dict(scan_event)
        for key in ("name", "franchise", "category"):
            if key in changes:
                updated[key] = (getattr(body, key) or "").strip()
        if "price" in changes:
            updated["price"] = body.price
        if "photo" in changes and photo != updated["photo"]:
            updated["photo"] = photo
            updated["photo_key"] = secrets.token_hex(16) if photo else ""
        if updated != scan_event:
            updated["published"] = time.monotonic()
        if body.sequence is not None:
            updated["sequence"] = body.sequence
        scan_event = updated
        return {"ok": True}


@app.delete("/api/creator/scan")
def creator_scan_clear():
    global scan_event, camera_frame
    with camera_lock:
        scan_event = None
        camera_frame = None
    return {"ok": True}


@app.get("/overlay/{token}/current")
def overlay_current(token: str):
    with camera_lock:
        verify_overlay(token)
        event = scan_event
        if event is None:
            return {"item": None}
        return {
            "item": {
                "id": event["id"],
                "barcode": event["barcode"],
                "name": event["name"],
                "franchise": event["franchise"],
                "category": event["category"],
                "price": event["price"],
                "photo": bool(event["photo"]),
                "photo_key": event["photo_key"],
            },
            "age": max(0, time.monotonic() - event["published"]),
        }


@app.get("/overlay/{token}/photo")
def overlay_photo(token: str, v: str = ""):
    with camera_lock:
        verify_overlay(token)
        event = scan_event
        if not event or not event["photo"] or v != event["photo_key"]:
            raise HTTPException(404, "Kein aktuelles Scan-Foto.")
        return Response(event["photo"], media_type="image/jpeg")


class CameraFrame(BaseModel):
    photo: str = Field(max_length=4000000)


@app.post("/api/creator/camera")
def publish_camera(body: CameraFrame):
    global camera_frame
    state = creator
    if not state[0]:
        raise HTTPException(409, "Zuerst Creator-Overlay aktivieren.")
    frame = None
    if body.photo:
        from PIL import Image

        try:
            with Image.open(io.BytesIO(image_bytes(body.photo))) as im:
                if im.width * im.height > 16000000:
                    raise ValueError("Foto zu groß")
                im.thumbnail((2000, 2000))
                out = io.BytesIO()
                im.convert("RGB").save(out, format="JPEG", quality=87)
                frame = (secrets.token_hex(16), out.getvalue(), time.monotonic())
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(400, "Ungültiges Foto")
    with camera_lock:
        if creator is not state:
            raise HTTPException(
                409, "Die OBS-Übertragung wurde geändert. Foto erneut senden."
            )
        camera_frame = frame
    return {"ok": True}


def active_camera(token):
    verify_overlay(token)
    with camera_lock:
        verify_overlay(token)
        frame = camera_frame
        return frame if frame and time.monotonic() - frame[2] < 600 else None


@app.get("/overlay/{token}/camera")
def camera_overlay(token: str):
    verify_overlay(token)
    return HTMLResponse(
        """<!doctype html><html><meta charset=utf-8><style>html,body{margin:0;width:100%;height:100%;background:transparent}img{width:100%;height:100%;object-fit:contain}img[hidden]{display:none}</style><img id=photo hidden alt=''><script src="/assets/camera.js"></script></html>"""
    )


@app.get("/overlay/{token}/camera/current")
def camera_current(token: str):
    frame = active_camera(token)
    return {"key": frame[0] if frame else None}


@app.get("/overlay/{token}/camera/photo")
def camera_photo(token: str, v: str = ""):
    frame = active_camera(token)
    if not frame or v != frame[0]:
        raise HTTPException(404)
    return Response(frame[1], media_type="image/jpeg")


if __name__ == "__main__":
    import uvicorn

    if not AUTH.initialize() and sys.stdin.isatty():
        from reset_password import main as configure_password

        if configure_password():
            raise SystemExit(1)
    uvicorn.run(
        app,
        host=os.environ.get("LOOTVAULT_HOST", "127.0.0.1"),
        port=8765,
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
    )
