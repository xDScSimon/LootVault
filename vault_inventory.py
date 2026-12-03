"""Inventory storage. Groups are canonical; stock and display status are derived."""

import base64
import hashlib
import io
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Group = Literal["Behalten", "Giveaway", "Nicht mehr vorhanden", "Wunschliste"]
GROUPS = ("Behalten", "Giveaway", "Nicht mehr vorhanden", "Wunschliste")
MISSING = GROUPS[2]
SPECIAL = {"Giveaway", "Wunschliste", "Verschenkt", "Verkauft"}
SCHEMA = 3
PriceBasis = Literal["unknown", "confirmed", "estimate"]
FEATURE_COLUMNS = (
    "price_basis TEXT NOT NULL DEFAULT 'unknown' CHECK(price_basis IN ('unknown','confirmed','estimate'))",
    "giveaway_record TEXT",
)
PHOTO_LIMIT = 4_000_000
IMAGE_HEADER = re.compile(r"^data:image/(jpeg|png|webp);base64,")
COLUMNS = (
    "month",
    "name",
    "franchise",
    "category",
    "qty",
    "barcode",
    "notes",
    "location",
    "condition",
)


class Item(BaseModel):
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    name: str = Field(min_length=1, max_length=300)
    franchise: str = Field(default="", max_length=300)
    category: str = Field(default="Sonstiges", max_length=100)
    qty: int = Field(default=1, ge=1, le=2**63 - 1)
    price: Decimal | None = Field(
        default=None, ge=0, le=Decimal("92233720368547758.07"), allow_inf_nan=False
    )
    price_basis: PriceBasis = "unknown"
    status: str = Field(default="Sammlung", max_length=100)
    barcode: str = Field(default="", max_length=64)
    notes: str = Field(default="", max_length=32_000)
    photo: str = Field(default="", max_length=PHOTO_LIMIT)
    in_stock: bool = True
    location: str = Field(default="", max_length=200)
    condition: str = Field(default="", max_length=100)
    extra_photos: str = Field(default="[]", max_length=3 * PHOTO_LIMIT + 16)
    inventory_group: Group = "Behalten"
    deleted: bool = False

    @field_validator("extra_photos")
    @classmethod
    def validate_extras(cls, value):
        extra_urls(value)
        return value


def extra_urls(value):
    photos = json.loads(value or "[]")
    if (
        not isinstance(photos, list)
        or len(photos) > 3
        or not all(
            isinstance(p, str) and len(p) <= PHOTO_LIMIT and IMAGE_HEADER.match(p)
            for p in photos
        )
    ):
        raise ValueError("Maximal drei Zusatzfotos im Bildformat erlaubt.")
    return photos


def transition(group, status="Sammlung", in_stock=True):
    """Apply the same rules to a form, legacy row, restore or PATCH request."""
    if group is None:
        if status == "Wunschliste":
            group = "Wunschliste"
        elif not in_stock or status in ("Verschenkt", "Verkauft"):
            group = MISSING
        else:
            group = "Giveaway" if status == "Giveaway" else "Behalten"
    if group not in GROUPS:
        raise ValueError("Unbekannter Inventarbereich.")
    detail = status or "Sammlung"
    if group in ("Giveaway", "Wunschliste") or (
        detail in SPECIAL
        and not (group == MISSING and detail in ("Verschenkt", "Verkauft"))
    ):
        detail = "Sammlung"
    return group, detail


def cents(value):
    if value is None:
        return None
    return int((Decimal(str(value)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


@contextmanager
def database(path, *, read_only=False):
    target = Path(path).resolve().as_uri() + "?mode=ro" if read_only else str(path)
    with closing(
        sqlite3.connect(target, uri=read_only, timeout=30, check_same_thread=False)
    ) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        with conn:
            yield conn


def create_schema(conn):
    conn.execute(f"""CREATE TABLE items (
        id INTEGER PRIMARY KEY, month TEXT NOT NULL, name TEXT NOT NULL,
        franchise TEXT NOT NULL, category TEXT NOT NULL, qty INTEGER NOT NULL CHECK(qty>0),
        barcode TEXT NOT NULL, notes TEXT NOT NULL, location TEXT NOT NULL, condition TEXT NOT NULL,
        price_cents INTEGER CHECK(price_cents>=0), inventory_group TEXT NOT NULL
            CHECK(inventory_group IN ('Behalten','Giveaway','Nicht mehr vorhanden','Wunschliste')),
        status_detail TEXT NOT NULL, trashed_at INTEGER, version TEXT NOT NULL,
        {",".join(FEATURE_COLUMNS)})""")
    conn.execute("""CREATE TABLE item_photos (
        item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
        slot INTEGER NOT NULL CHECK(slot BETWEEN 0 AND 3), mime TEXT NOT NULL,
        digest TEXT NOT NULL, original BLOB NOT NULL, thumbnail BLOB NOT NULL,
        PRIMARY KEY(item_id,slot))""")
    conn.execute(
        "CREATE INDEX item_month ON items(month DESC,id DESC) WHERE trashed_at IS NULL"
    )
    conn.execute("CREATE INDEX item_barcode ON items(barcode) WHERE trashed_at IS NULL")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS vault_revision (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL)"
    )
    conn.execute("INSERT OR IGNORE INTO vault_revision VALUES(1,0)")
    for action in ("insert", "update", "delete"):
        conn.execute(
            f"CREATE TRIGGER vault_rev_{action} AFTER {action} ON items BEGIN UPDATE vault_revision SET revision=revision+1 WHERE id=1; END"
        )
    conn.execute(f"PRAGMA user_version={SCHEMA}")


def store_photo(conn, item_id, slot, url):
    if not url:
        conn.execute(
            "DELETE FROM item_photos WHERE item_id=? AND slot=?", (item_id, slot)
        )
        return
    header = IMAGE_HEADER.match(url)
    if not header or len(url) > PHOTO_LIMIT:
        raise ValueError("Ungültiges Produktfoto.")
    mime = "image/" + header[1]
    raw = base64.b64decode(url[header.end() :], validate=True)
    digest = hashlib.sha256(raw).hexdigest()
    old = conn.execute(
        "SELECT digest,mime FROM item_photos WHERE item_id=? AND slot=?",
        (item_id, slot),
    ).fetchone()
    if old and tuple(old) == (digest, mime):
        return
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format.lower() != header[1] or im.width * im.height > 16_000_000:
                raise ValueError("Bildformat oder Abmessungen ungültig.")
            im = ImageOps.exif_transpose(im)
            im.thumbnail((480, 480))
            out = io.BytesIO()
            im.convert("RGB").save(out, "JPEG", quality=84)
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Produktfoto nicht lesbar.") from exc
    conn.execute(
        "INSERT OR REPLACE INTO item_photos VALUES(?,?,?,?,?,?)",
        (item_id, slot, mime, digest, raw, out.getvalue()),
    )


def write_item(
    conn, values, *, item_id=None, previous=None, supplied=None, deleted=False
):
    supplied = set(values) if supplied is None else supplied
    values = dict(values)
    if previous:
        for field in ("location", "condition"):
            if field not in supplied:
                values[field] = previous[field]
    group = values.get("inventory_group") if "inventory_group" in supplied else None
    if previous and not {"inventory_group", "in_stock", "status"} & supplied:
        group, detail = previous["inventory_group"], previous["status_detail"]
    else:
        status = values.get("status", "Sammlung")
        stock = values.get("in_stock", True)
        if (
            previous
            and "in_stock" not in supplied
            and group is None
            and status not in SPECIAL
        ):
            stock = previous["inventory_group"] in ("Behalten", "Giveaway")
        group, detail = transition(group, status, stock)
    price = cents(values.get("price"))
    basis = values.get("price_basis", "unknown")
    if price is None:
        basis = "unknown"
    elif "price_basis" not in supplied:
        basis = previous["price_basis"] if previous and price == previous["price_cents"] else "unknown"
    columns = (
        *COLUMNS,
        "price_cents",
        "price_basis",
        "inventory_group",
        "status_detail",
        "trashed_at",
        "version",
    )
    record = [values.get(k) or "" for k in COLUMNS]
    record.extend(
        [
            price,
            basis,
            group,
            detail,
            int(time.time()) if deleted else None,
            secrets.token_hex(16),
        ]
    )
    if previous is None:
        cur = conn.execute(
            f"INSERT INTO items (id,{','.join(columns)}) VALUES ({','.join('?' for _ in range(len(columns) + 1))})",
            [item_id, *record],
        )
        item_id = cur.lastrowid
    else:
        conn.execute(
            f"UPDATE items SET {','.join(k + '=?' for k in columns)} WHERE id=?",
            [*record, item_id],
        )
    if previous is None or "photo" in supplied:
        store_photo(conn, item_id, 0, values.get("photo") or "")
    if previous is None or "extra_photos" in supplied:
        extras = extra_urls(values.get("extra_photos") or "[]")
        for slot, photo in enumerate(extras, 1):
            store_photo(conn, item_id, slot, photo)
        conn.execute(
            "DELETE FROM item_photos WHERE item_id=? AND slot>?", (item_id, len(extras))
        )
    return item_id


def initialize(path, backup):
    """Take a verified snapshot and migrate the old table in a single transaction."""
    with database(path) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("BEGIN IMMEDIATE")
        ver = conn.execute("PRAGMA user_version").fetchone()[0]
        if ver == SCHEMA:
            return
        if ver == 2:
            folder = Path(path).parent / "backups"
            folder.mkdir(exist_ok=True)
            backup(folder / f"before-migration-{time.time_ns()}.db")
            for column in FEATURE_COLUMNS:
                conn.execute(f"ALTER TABLE items ADD COLUMN {column}")
            conn.execute(f"PRAGMA user_version={SCHEMA}")
            return
        if ver != 0:
            raise RuntimeError(f"Unbekannte Datenbankversion {ver}.")
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='items'"
        ).fetchone()
        if exists:
            folder = Path(path).parent / "backups"
            folder.mkdir(exist_ok=True)
            backup(folder / f"before-migration-{time.time_ns()}.db")
            for action in ("insert", "update", "delete"):
                conn.execute(f"DROP TRIGGER IF EXISTS vault_rev_{action}")
            conn.execute("ALTER TABLE items RENAME TO legacy_items")
        create_schema(conn)
        if exists:
            progress = Path(path).with_name(".vault-migrating")
            try:
                progress.touch()
                for row in conn.execute("SELECT * FROM legacy_items ORDER BY id"):
                    values = dict(row)
                    try:
                        write_item(
                            conn,
                            values,
                            item_id=row["id"],
                            deleted=values.get("deleted"),
                        )
                    except (
                        ValueError,
                        sqlite3.Error,
                        ArithmeticError,
                        TypeError,
                    ) as exc:
                        raise RuntimeError(
                            f"Migration bei Artikel {row['id']} abgebrochen. Die alte Datenbank ist intakt. {exc}"
                        ) from exc
                    progress.touch()
                conn.execute("DROP TABLE legacy_items")
            finally:
                progress.unlink(missing_ok=True)


def public_row(row):
    result = dict(row)
    result.pop("giveaway_record", None)
    result.setdefault("price_basis", "unknown")
    group = result["inventory_group"]
    detail = result.pop("status_detail")
    result["status"] = group if group in ("Giveaway", "Wunschliste") else detail
    result["in_stock"] = group in ("Behalten", "Giveaway")
    result["deleted"] = result.pop("trashed_at") is not None
    price = result.pop("price_cents")
    result["price"] = price / 100 if price is not None else None
    return result


def with_images(conn, row):
    item = public_row(row)
    main, extras = "", []
    for image in conn.execute(
        "SELECT slot,mime,original FROM item_photos WHERE item_id=? ORDER BY slot",
        (row["id"],),
    ):
        url = f"data:{image['mime']};base64," + base64.b64encode(
            image["original"]
        ).decode("ascii")
        if image["slot"] == 0:
            main = url
        else:
            extras.append(url)
    return dict(item, photo=main, extra_photos=json.dumps(extras))


def catalog_rows(conn):
    keys = {}
    for image in conn.execute("""SELECT p.item_id,p.slot,p.digest FROM item_photos p
              JOIN items i ON i.id=p.item_id WHERE i.trashed_at IS NULL ORDER BY p.item_id,p.slot"""):
        keys.setdefault(image[0], {})[image[1]] = image[2]
    items = []
    for row in conn.execute(
        "SELECT * FROM items WHERE trashed_at IS NULL ORDER BY month DESC,id DESC"
    ):
        photos = keys.get(row["id"], {})
        items.append(
            dict(
                public_row(row),
                photo_key=photos.get(0, ""),
                extra_keys=[v for k, v in photos.items() if k != 0],
            )
        )
    return items


# Private giveaway workflow: one reservation per stock position.


class GiveawayRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=300)
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    qty: int = Field(ge=1, le=2**63 - 1)
    reserved_at: int = Field(ge=1, le=253402300799)
    sent_at: int | None = Field(default=None, ge=1, le=253402300799)

    @model_validator(mode="after")
    def time_order(self):
        if self.sent_at is not None and self.sent_at < self.reserved_at:
            raise ValueError("Versanddatum liegt vor der Reservierung.")
        return self


GiveawayAction = Literal["reserve", "release", "send"]


def read_giveaway_record(raw):
    return GiveawayRecord.model_validate_json(raw) if raw is not None else None


def restore_giveaway_record(conn, item_id, values):
    if values is not None:
        record = GiveawayRecord.model_validate(values)
        conn.execute(
            "UPDATE items SET giveaway_record=? WHERE id=?",
            (record.model_dump_json(), item_id),
        )


def giveaway_overview_rows(conn):
    available = []
    history = []
    for row in conn.execute(
        """SELECT id,version,name,month,qty,inventory_group,giveaway_record FROM items
        WHERE trashed_at IS NULL AND (inventory_group='Giveaway' OR giveaway_record IS NOT NULL)
        ORDER BY month DESC,id DESC"""
    ):
        record = read_giveaway_record(row["giveaway_record"])
        if record:
            history.append({
                "id": row["id"], "version": row["version"], **record.model_dump(),
                "can_send": record.sent_at is None
                and row["inventory_group"] == "Giveaway" and record.qty == row["qty"],
            })
        elif row["inventory_group"] == "Giveaway":
            available.append({key: row[key] for key in ("id", "version", "name", "month", "qty")})
    history.sort(key=lambda row: (row["sent_at"] or row["reserved_at"], row["id"]), reverse=True)
    return {"available": available, "history": history}


def change_giveaway_record(conn, row, action):
    record = read_giveaway_record(row["giveaway_record"])
    available = row["inventory_group"] == "Giveaway"
    if action == "reserve":
        if not available or record:
            raise ValueError("Nur verfügbare Positionen aus dem Giveaway-Pool können reserviert werden.")
        record = GiveawayRecord(
            name=row["name"], month=row["month"], qty=row["qty"],
            reserved_at=int(time.time()),
        )
    else:
        if record is None or record.sent_at is not None:
            raise ValueError("Die Position ist nicht (mehr) zum Versand reserviert.")
        if action == "release":
            record = None
        elif action == "send":
            if not available or record.qty != row["qty"]:
                raise ValueError("Bereich oder Stückzahl wurde geändert. Bitte die Reservierung aufheben und bei Bedarf neu reservieren.")
            record.sent_at = max(record.reserved_at, int(time.time()))
        else:
            raise ValueError("Unbekannte Aktion.")
    group, detail = (
        ("Nicht mehr vorhanden", "Verschenkt") if action == "send"
        else (row["inventory_group"], row["status_detail"])
    )
    conn.execute(
        "UPDATE items SET giveaway_record=?,inventory_group=?,status_detail=?,version=? WHERE id=?",
        (record.model_dump_json() if record else None, group, detail, secrets.token_hex(16), row["id"]),
    )
