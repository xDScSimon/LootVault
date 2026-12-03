"""Stream legacy-compatible JSON and CSV; stage imports before replacing live rows."""

import csv
import io
import json
import os
import sqlite3
import tempfile
import time
from contextlib import closing
from itertools import chain
from pathlib import Path

from vault_inventory import (
    read_giveaway_record,
    restore_giveaway_record,
    Item,
    SCHEMA,
    create_schema,
    database,
    public_row,
    with_images,
    write_item,
)


def snapshot(source_path, target):
    target = Path(target)
    fd, filename = tempfile.mkstemp(prefix=".backup-", suffix=".tmp", dir=target.parent)
    os.close(fd)
    tmp = Path(filename)
    try:
        with (
            database(source_path, read_only=True) as src,
            closing(sqlite3.connect(tmp)) as dst,
        ):
            src.backup(dst)
            if dst.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise RuntimeError("SQLite-Sicherung fehlerhaft.")
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def json_rows(path, *, active=False, order_by_month=False):
    with database(path, read_only=True) as conn:
        conn.execute("BEGIN")
        schema = conn.execute("PRAGMA user_version").fetchone()[0]
        modern = 2 <= schema <= SCHEMA
        where = " WHERE trashed_at IS NULL" if active else ""
        order = "month DESC,id DESC" if order_by_month else "id"
        yield b"["
        sep = b""
        for row in conn.execute(f"SELECT * FROM items{where} ORDER BY {order}"):
            item = with_images(conn, row) if modern else dict(row)
            if not active and schema >= 3:
                record = read_giveaway_record(row["giveaway_record"])
                if record:
                    item["giveaway_record"] = record.model_dump()
            yield (
                sep
                + json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode()
            )
            sep = b","
        yield b"]"


def csv_rows(path):
    columns = [
        "id",
        "month",
        "name",
        "franchise",
        "category",
        "qty",
        "price",
        "status",
        "barcode",
        "notes",
        "in_stock",
        "location",
        "condition",
        "inventory_group",
    ]
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(columns)
    yield "\ufeff" + output.getvalue()
    with database(path, read_only=True) as conn:
        for record in conn.execute(
            "SELECT * FROM items WHERE trashed_at IS NULL ORDER BY month DESC,id DESC"
        ):
            output.seek(0)
            output.truncate()
            row = public_row(record)
            cells = (row[k] for k in columns)
            writer.writerow(
                "'" + v
                if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@"))
                else v
                for v in cells
            )
            yield output.getvalue()


def import_backup(source, db_path, staged):
    import ijson

    with database(staged) as target, open(source, "rb") as stream:
        target.execute("BEGIN")
        create_schema(target)
        events = ijson.parse(stream)
        try:
            first = next(events, None)
            if first != ("", "start_array", None):
                raise ValueError("Das Backup muss eine JSON-Liste sein.")
            count = 0
            for count, values in enumerate(
                ijson.items(chain((first,), events), "item"), 1
            ):
                try:
                    item = Item.model_validate(values)
                    old_id = values.get("id")
                    if old_id is not None and (
                        type(old_id) is not int or not 1 <= old_id <= 2**63 - 1
                    ):
                        raise ValueError("Ungültige Artikel-ID.")
                    restored_id = write_item(
                        target,
                        item.model_dump(),
                        item_id=old_id,
                        supplied=item.model_fields_set,
                        deleted=item.deleted,
                    )
                    restore_giveaway_record(target, restored_id, values.get("giveaway_record"))
                except (ValueError, sqlite3.IntegrityError, ArithmeticError) as exc:
                    raise ValueError(
                        f"Datensatz {count} ist ungültig. Bitte Eingaben und Fotos prüfen."
                    ) from exc
        except ijson.JSONError as exc:
            raise ValueError("Unvollständiges oder ungültiges JSON-Backup.") from exc
    folder = Path(db_path).parent / "backups"
    folder.mkdir(exist_ok=True)
    with database(db_path) as live:
        live.execute("ATTACH DATABASE ? AS incoming", (str(staged),))
        live.execute("BEGIN IMMEDIATE")
        snapshot(db_path, folder / f"before-restore-{time.time_ns()}.db")
        live.execute("DELETE FROM items")
        live.execute("INSERT INTO main.items SELECT * FROM incoming.items")
        live.execute("INSERT INTO main.item_photos SELECT * FROM incoming.item_photos")
        live.execute("UPDATE vault_revision SET revision=revision+1 WHERE id=1")
    return count
