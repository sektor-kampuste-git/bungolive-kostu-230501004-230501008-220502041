"""Listing data, revision handling and calendar updates for the operator panel."""

import json
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

from flask import abort, current_app, url_for

from amenities import FEATURES
from database import write_transaction
from listing_photos import MAX_PHOTOS, demo_photo_files, gallery_override, published_photo_ids

LISTING_CONTENT_FIELDS = ("name", "area", "description", *FEATURES)


def owned_listing(connection, operator_id, listing_id, *, include_archived=False):
    """Find a listing assigned to the current operator."""
    listing = connection.execute(
        """SELECT l.* FROM listings l
           JOIN operator_listings o ON o.listing_id = l.id
           WHERE o.operator_id = ? AND l.id = ? AND (? = 1 OR NOT EXISTS (
               SELECT 1 FROM archived_listings a WHERE a.listing_id = l.id
           ))""",
        (operator_id, listing_id, int(include_archived)),
    ).fetchone()
    if listing is None:
        abort(404)
    return listing


def update_night(connection, operator_id, listing_id, night, price, available):
    """Update one owned calendar date while preserving accepted reservations."""
    with write_transaction(connection):
        owned_listing(connection, operator_id, listing_id)
        reserved = connection.execute(
            """SELECT 1 FROM reservation_requests r
               WHERE r.listing_id = ? AND r.status = 'accepted' AND r.check_in <= ? AND r.check_out > ?
                 AND NOT EXISTS (SELECT 1 FROM reservation_cancellations c
                                 WHERE c.reference = r.reference AND c.status = 'approved')
               LIMIT 1""",
            (listing_id, night, night),
        ).fetchone()
        if reserved and available:
            raise ValueError("Kabul edilmiş talebin gecesi tekrar açılamaz.")
        updated = connection.execute(
            "UPDATE listing_nights SET price = ?, available = ? WHERE listing_id = ? AND night = ?",
            (price, available, listing_id, night),
        )
        if not updated.rowcount:
            raise ValueError("Bu gece demo takviminde bulunamadı.")


def listing_content(form):
    """Validate the public listing fields submitted by an operator."""
    content = {key: form.get(key, "").strip() for key in ("name", "area", "description")}
    if not (1 <= len(content["name"]) <= 100 and 1 <= len(content["area"]) <= 80
            and 1 <= len(content["description"]) <= 500):
        raise ValueError("İlan adı 1–100, bölge 1–80 ve açıklama 1–500 karakter olmalı.")
    options = {"1": 1, "0": 0, "unknown": None}
    for key in FEATURES:
        value = form.get(key)
        if value not in options:
            raise ValueError("Her olanak için geçerli bir durum seç.")
        content[key] = options[value]
    return content


def is_admin(connection, account_id):
    return connection.execute(
        "SELECT 1 FROM administrators WHERE operator_id = ?", (account_id,)
    ).fetchone() is not None


def save_revision(connection, listing_id, operator_id, content, photos):
    """Persist a listing revision and its optional photo gallery."""
    reference = str(uuid4())
    fields = ("reference", "listing_id", "author_id", *LISTING_CONTENT_FIELDS, "created_at")
    placeholders = ", ".join("?" for _ in fields)
    connection.execute(
        f"INSERT INTO listing_revisions ({', '.join(fields)}) VALUES ({placeholders})",
        (reference, listing_id, operator_id, *(content[key] for key in LISTING_CONTENT_FIELDS),
         datetime.now(UTC).isoformat(timespec="microseconds")),
    )
    if photos:
        connection.executemany(
            "INSERT INTO listing_photos (id, revision_reference, position, image) VALUES (?, ?, ?, ?)",
            [(str(uuid4()), reference, position, image) for position, image in enumerate(photos)],
        )
    return reference


def editable_photos(connection, listing):
    listing_id = listing["id"]
    ids = published_photo_ids(connection, listing_id)
    if ids or gallery_override(connection, listing_id):
        return [{"id": photo_id, "url": url_for("listing_photo", photo_id=photo_id)} for photo_id in ids]
    pending = pending_gallery(connection, listing_id)
    if pending:
        return [{"id": photo_id, "url": url_for("operator.preview_listing_photo", photo_id=photo_id)} for photo_id in pending]
    return [{"id": filename, "url": url_for("static", filename=filename)}
            for filename in demo_photo_files(listing_id, listing["source"])]


def unpublished_revision(connection, listing_id):
    return connection.execute(
        """SELECT r.* FROM listing_revisions r JOIN unpublished_listings u ON u.listing_id = r.listing_id
           WHERE r.listing_id = ? ORDER BY r.created_at DESC, r.reference DESC LIMIT 1""", (listing_id,),
    ).fetchone()


def pending_gallery(connection, listing_id):
    revision = unpublished_revision(connection, listing_id)
    if revision is None:
        return []
    return [row["id"] for row in connection.execute(
        "SELECT id FROM listing_photos WHERE revision_reference = ? ORDER BY position", (revision["reference"],),
    )]


def edited_gallery(connection, listing, form, uploads):
    existing = [photo["id"] for photo in editable_photos(connection, listing)]
    additions = [f"new:{index}" for index in range(len(uploads))]
    try:
        original = json.loads(form["photo_original"]) if "photo_original" in form else existing
        order = json.loads(form["photo_order"]) if form.get("photo_order") else [*existing, *additions]
    except (ValueError, RecursionError):
        raise ValueError("Fotoğraf sırası okunamadı.") from None
    if original != existing:
        raise ValueError("Fotoğraflar değişti. Düzenleyiciyi yeniden açıp tekrar dene.")
    if (not isinstance(order, list) or len(order) > MAX_PHOTOS
            or any(not isinstance(key, str) or key not in existing + additions for key in order)
            or len(set(order)) != len(order) or not set(additions).issubset(order)):
        raise ValueError("Fotoğraf sırası geçersiz veya galeride dörtten fazla fotoğraf var.")
    if order == existing and not pending_gallery(connection, listing["id"]):
        return None
    photos = dict(zip(additions, uploads))
    for key in order:
        if key in photos:
            continue
        if key.startswith("images/"):
            photos[key] = (Path(current_app.static_folder) / key).read_bytes()
        else:
            row = connection.execute("SELECT image FROM listing_photos WHERE id = ?", (key,)).fetchone()
            photos[key] = bytes(row["image"])
    return [photos[key] for key in order]


def save_listing(connection, listing_id, operator_id, content, photos):
    """Save edits and publish them immediately for an already published listing."""
    unpublished = connection.execute("SELECT 1 FROM unpublished_listings WHERE listing_id = ?", (listing_id,)).fetchone()
    connection.execute("UPDATE listing_revisions SET status = 'rejected' WHERE listing_id = ? AND status = 'pending'",
                       (listing_id,))
    reference = save_revision(connection, listing_id, operator_id, content, photos)
    if unpublished:
        return False
    connection.execute("UPDATE listing_revisions SET status = 'approved' WHERE reference = ?", (reference,))
    if photos is not None:
        connection.execute(
            """INSERT INTO listing_gallery_overrides (listing_id, revision_reference) VALUES (?, ?)
               ON CONFLICT (listing_id) DO UPDATE SET revision_reference = excluded.revision_reference""",
            (listing_id, reference),
        )
    fields = ", ".join(f"{key} = ?" for key in LISTING_CONTENT_FIELDS)
    connection.execute(f"UPDATE listings SET {fields}, updated_on = ? WHERE id = ?",
                       (*(content[key] for key in LISTING_CONTENT_FIELDS), date.today().isoformat(), listing_id))
    return True
