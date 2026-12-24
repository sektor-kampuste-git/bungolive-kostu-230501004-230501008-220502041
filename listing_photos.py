from io import BytesIO

from flask import url_for
from PIL import Image, ImageOps, UnidentifiedImageError


MAX_PHOTO_BYTES = 3 * 1024 * 1024
MAX_PHOTOS = 4


def gallery_override(connection, listing_id):
    row = connection.execute(
        "SELECT revision_reference FROM listing_gallery_overrides WHERE listing_id = ?", (listing_id,),
    ).fetchone()
    return row["revision_reference"] if row else None


def demo_photo_files(listing_id, source):
    if source != "Sentetik demo verisi" or listing_id not in (1, 2, 3, 4):
        return []
    return [f"images/cabin-{listing_id}{suffix}.webp" for suffix in ("", "-interior")]


def read_photos(files):
    uploads = [file for file in files if file.filename]
    if len(uploads) > MAX_PHOTOS:
        raise ValueError("En fazla dört fotoğraf yükleyebilirsin.")
    photos = []
    for upload in uploads:
        data = upload.stream.read(MAX_PHOTO_BYTES + 1)
        if len(data) > MAX_PHOTO_BYTES:
            raise ValueError("Her fotoğraf en fazla 3 MB olabilir.")
        try:
            with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
                if image.width * image.height > 20_000_000 or getattr(image, "is_animated", False):
                    raise ValueError("Fotoğraf en fazla 20 megapiksel ve tek kare olmalı.")
                picture = ImageOps.exif_transpose(image).convert("RGB")
                picture.thumbnail((1600, 1600))
                output = BytesIO()
                picture.save(output, "WEBP", quality=85)
                photos.append(output.getvalue())
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            raise ValueError("Geçerli bir JPEG, PNG veya WebP fotoğrafı yükle.") from None
    return photos


def published_photo_ids(connection, listing_id):
    override = gallery_override(connection, listing_id)
    if override:
        return [row["id"] for row in connection.execute(
            "SELECT id FROM listing_photos WHERE revision_reference = ? ORDER BY position", (override,),
        )]
    return [
        row["id"] for row in connection.execute(
            """SELECT id FROM listing_photos WHERE revision_reference = (
                   SELECT r.reference FROM listing_revisions r
                   WHERE r.listing_id = ? AND r.status = 'approved'
                     AND EXISTS (SELECT 1 FROM listing_photos p WHERE p.revision_reference = r.reference)
                   ORDER BY r.created_at DESC, r.reference DESC LIMIT 1
               ) ORDER BY position""",
            (listing_id,),
        ).fetchall()
    ]


def listing_gallery(connection, listing_id, source):
    ids = published_photo_ids(connection, listing_id)
    if ids:
        return [
            {"url": url_for("listing_photo", photo_id=photo_id), "description": f"Fotoğraf {index}"}
            for index, photo_id in enumerate(ids, 1)
        ]
    if not gallery_override(connection, listing_id):
        return [
            {"url": url_for("static", filename=filename), "description": f"Temsili fotoğraf {index}"}
            for index, filename in enumerate(demo_photo_files(listing_id, source), 1)
        ]
    return []
