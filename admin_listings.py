"""Administrator listing moderation and private messages to listing owners."""

from contextlib import closing
from unicodedata import normalize, combining
from uuid import uuid4

from flask import abort, redirect, render_template, request, session, url_for

from amenities import FEATURES
from database import connect, write_transaction
from listing_photos import demo_photo_files, gallery_override, published_photo_ids
from operator_listings import is_admin, pending_gallery, unpublished_revision
from reservation_decisions import record_rejections
from reservation_threads import ISTANBUL, MESSAGE_LIMIT, as_datetime, mark_operator_message_read, message_text, timestamp
from stay_reviews import reviews_for


def admin_account(connection):
    """Return the authenticated administrator or deny access."""
    account = connection.execute(
        """SELECT o.id, COALESCE(o.display_name, o.username) AS name
           FROM administrators a JOIN operators o ON o.id = a.operator_id WHERE o.id = ?""",
        (session["operator_id"],),
    ).fetchone()
    if account is None:
        abort(403)
    return account


def search_name(value):
    """Match Turkish names case-insensitively, including plain-keyboard spellings."""
    return "".join(char for char in normalize("NFKD", value.casefold().replace("ı", "i"))
                   if not combining(char))


def admin_listing(connection, listing_id):
    if not 1 <= listing_id <= 2**63 - 1:
        abort(404)
    listing = connection.execute(
        """SELECT l.*, a.archived_at, u.listing_id AS unpublished, o.operator_id,
                  COALESCE(owner.display_name, owner.username) AS owner_name
           FROM listings l LEFT JOIN archived_listings a ON a.listing_id = l.id
           LEFT JOIN unpublished_listings u ON u.listing_id = l.id
           LEFT JOIN operator_listings o ON o.listing_id = l.id
           LEFT JOIN operators owner ON owner.id = o.operator_id
           WHERE l.id = ?""", (listing_id,),
    ).fetchone()
    if listing is None:
        abort(404)
    return dict(listing)


def admin_gallery(connection, listing):
    listing_id = listing["id"]
    ids = pending_gallery(connection, listing_id) if listing["unpublished"] else published_photo_ids(connection, listing_id)
    if ids or gallery_override(connection, listing_id):
        return [url_for("operator.review_photo", photo_id=photo_id) for photo_id in ids]
    return [url_for("static", filename=path) for path in demo_photo_files(listing_id, listing["source"])]


def edit_requests_for(connection, operator_id, *, request_id=None):
    """Return private moderation messages belonging to one operator."""
    query = """SELECT m.*, l.name, l.source, COALESCE(o.display_name, o.username) AS admin_name,
                      a.archived_at
               FROM listing_edit_requests m JOIN listings l ON l.id = m.listing_id
               JOIN operators o ON o.id = m.administrator_id
               LEFT JOIN archived_listings a ON a.listing_id = l.id
               WHERE m.operator_id = ?"""
    if request_id is not None:
        return connection.execute(query + " AND m.id = ?", (operator_id, request_id)).fetchone()
    return connection.execute(query + " ORDER BY m.sent_at DESC, m.id DESC", (operator_id,)).fetchall()


def register_admin_listings(panel, database):
    @panel.get("/yonetim/ilanlar")
    def admin_catalog():
        query = request.args.get("q", "").strip()[:100]
        needle = search_name(query)
        with closing(connect(database)) as connection:
            account = admin_account(connection)
            rows = connection.execute(
                """SELECT l.id, COALESCE(draft.name, l.name) AS name,
                          COALESCE(draft.area, l.area) AS area, l.source, u.listing_id AS unpublished, a.archived_at
                   FROM listings l LEFT JOIN archived_listings a ON a.listing_id = l.id
                   LEFT JOIN unpublished_listings u ON u.listing_id = l.id
                   LEFT JOIN listing_revisions draft ON draft.reference = (
                       SELECT r.reference FROM listing_revisions r WHERE r.listing_id = u.listing_id
                       ORDER BY r.created_at DESC, r.reference DESC LIMIT 1
                   )"""
            )
            listings = sorted((dict(row) for row in rows if needle in search_name(row["name"])),
                              key=lambda item: (bool(item["archived_at"]), search_name(item["name"]), item["id"]))
            for listing in listings:
                photos = admin_gallery(connection, listing)
                listing["cover"] = photos[0] if photos else None
        return render_template("admin_catalog.html", admin_name=account["name"], listings=listings, query=query)

    @panel.route("/yonetim/ilanlar/<int:listing_id>", methods=["GET", "POST"])
    def admin_detail(listing_id):
        error = None
        body = ""
        with closing(connect(database)) as connection:
            account = admin_account(connection)
            listing = admin_listing(connection, listing_id)
            if request.method == "POST":
                body = request.form.get("message", "")[:MESSAGE_LIMIT + 1]
                try:
                    content = message_text(body)
                    with write_transaction(connection):
                        listing = admin_listing(connection, listing_id)
                        if listing["archived_at"] or listing["operator_id"] is None:
                            abort(409, "Bu ilan için düzenleme isteği gönderilemiyor.")
                        connection.execute(
                            """INSERT INTO listing_edit_requests
                               (id, listing_id, operator_id, administrator_id, body, sent_at)
                               VALUES (?, ?, ?, ?, ?, ?)""",
                            (str(uuid4()), listing_id, listing["operator_id"], account["id"], content, timestamp()),
                        )
                except ValueError as problem:
                    error = str(problem)
                else:
                    return redirect(url_for("operator.admin_detail", listing_id=listing_id, sonuc="gonderildi"), code=303)
            draft = unpublished_revision(connection, listing_id)
            if draft:
                for field in ("name", "area", "description", *FEATURES):
                    listing[field] = draft[field]
            photos = admin_gallery(connection, listing)
            reviews = reviews_for(connection, listing_id=listing_id)
        return render_template("admin_listing.html", admin_name=account["name"], listing=listing, photos=photos,
                               features=FEATURES, reviews=reviews, error=error, draft_message=body,
                               message_limit=MESSAGE_LIMIT, result=request.args.get("sonuc")), 400 if error else 200

    @panel.post("/yonetim/ilanlar/<int:listing_id>/sil")
    def admin_delete_listing(listing_id):
        if request.form.get("confirmed") != "1":
            abort(400)
        with closing(connect(database)) as connection, write_transaction(connection):
            admin = admin_account(connection)
            listing = admin_listing(connection, listing_id)
            if not listing["archived_at"]:
                archived_at = timestamp()
                connection.execute("INSERT INTO archived_listings (listing_id, archived_by, archived_at) VALUES (?, ?, ?)",
                                   (listing_id, admin["id"], archived_at))
                connection.execute(
                    "UPDATE listing_revisions SET status = 'rejected', reviewer_id = ? WHERE listing_id = ? AND status = 'pending'",
                    (admin["id"], listing_id),
                )
                requests = connection.execute(
                    """UPDATE reservation_requests SET status = 'rejected' WHERE listing_id = ? AND status = 'pending'
                       AND NOT EXISTS (SELECT 1 FROM reservation_cancellations c
                                       WHERE c.reference = reservation_requests.reference AND c.status = 'approved')
                       RETURNING reference""", (listing_id,),
                ).fetchall()
                record_rejections(connection, requests, "İlan yayından kaldırıldı.", archived_at)
        return redirect(url_for("operator.admin_detail", listing_id=listing_id, sonuc="silindi"), code=303)

    @panel.get("/mesajlar/yetkili/<uuid:request_id>")
    def edit_request_message(request_id):
        with closing(connect(database)) as connection:
            operator_id = session["operator_id"]
            if is_admin(connection, operator_id):
                abort(403)
            item = edit_requests_for(connection, operator_id, request_id=str(request_id))
            if item is None:
                abort(404)
            mark_operator_message_read(connection, operator_id, "moderation", item["id"], item["sent_at"])
            return render_template("operator_edit_request.html", item=item,
                                   sent_at=as_datetime(item["sent_at"]).astimezone(ISTANBUL))
