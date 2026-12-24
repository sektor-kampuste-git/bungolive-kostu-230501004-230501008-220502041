import hmac
import json
import re
from collections import Counter
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4
from zoneinfo import ZoneInfo

import click
from flask import Blueprint, Response, abort, current_app, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from account_names import display_name
from database import INTEGRITY_ERRORS, connect, write_transaction
from listing_inquiries import inquiries_for, inquiry_thread
from listing_photos import (
    MAX_PHOTO_BYTES, MAX_PHOTOS, demo_photo_files, gallery_override, published_photo_ids, read_photos,
)
from reservation_cancellations import handle_cancellation
from reservation_threads import (
    MESSAGE_LIMIT, owned_reservation, render_inbox, render_thread, reservations_for, save_message, timestamp,
)
from reservations import quote
from search import FEATURES

LISTING_CONTENT_FIELDS = ("name", "area", "description", *FEATURES)
ISTANBUL = ZoneInfo("Europe/Istanbul")
MONTH_NAMES = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
MAX_REJECTION_REASON = 300
OVERLAP_REASON = "Seçtiğin tarihler başka bir konaklama için ayrıldı."


def request_month(item):
    created = datetime.fromisoformat(item["created_at"])
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    return created.astimezone(ISTANBUL).strftime("%Y-%m")


def month_options(requests, current, selected):
    months = {selected}
    first = current.date().replace(day=1)
    for _ in range(12):
        months.add(first.strftime("%Y-%m"))
        first = (first - timedelta(days=1)).replace(day=1)
    months.update(request_month(item) for item in requests)
    return [(month, f"{MONTH_NAMES[int(month[5:]) - 1]} {month[:4]}") for month in sorted(months, reverse=True)]


def monthly_activity(listings, requests, month):
    counts = Counter()
    statuses = Counter()
    for item in requests:
        if request_month(item) == month:
            counts[item["listing_id"]] += 1
            statuses[item["status"]] += 1
    total = sum(counts.values())
    ranked = sorted(listings, key=lambda item: (-counts[item["id"]], item["name"]))
    return total, [
        {"name": item["name"], "count": counts[item["id"]],
         "share": round(100 * counts[item["id"]] / total, 1) if total else 0}
        for item in ranked
    ], statuses


def decide(connection, operator_id, reference, decision, rejection_reason=""):
    with write_transaction(connection):
        reservation = owned_reservation(connection, reference, operator_id=operator_id)
        if reservation["status"] == decision:
            return
        if reservation["status"] != "pending":
            raise LookupError("Bu talep daha önce yanıtlandı.")
        if reservation["cancellation_status"] == "pending":
            raise LookupError("Rezervasyonu yanıtlamadan önce açık iptal isteğini değerlendir.")
        if decision == "rejected" and (not 1 <= len(rejection_reason) <= MAX_REJECTION_REASON or "\x00" in rejection_reason):
            raise ValueError(f"Misafire görünecek ret nedenini yaz (en fazla {MAX_REJECTION_REASON} karakter).")
        if decision == "accepted":
            try:
                current_price = quote(connection, dict(reservation))
            except (LookupError, ValueError):
                raise LookupError("Konaklama bu tarihlerde artık müsait değil. Talebi bir neden belirterek reddedebilirsin.") from None
            if current_price != reservation["quoted_total"]:
                raise LookupError("Fiyat değişti. Misafire nedeni bildirerek bu talebi reddet. Misafir güncel fiyatla yeni talep gönderebilir.")
            connection.execute(
                "UPDATE listing_nights SET available = 0 WHERE listing_id = ? AND night >= ? AND night < ?",
                (reservation["listing_id"], reservation["check_in"], reservation["check_out"]),
            )
        connection.execute("UPDATE reservation_requests SET status = ? WHERE reference = ?", (decision, reference))
        decided_at = timestamp()
        connection.execute(
            "INSERT INTO reservation_decisions (reference, rejection_reason, decided_at) VALUES (?, ?, ?)",
            (reference, rejection_reason if decision == "rejected" else None, decided_at),
        )
        if decision == "accepted":
            overlaps = connection.execute(
                """UPDATE reservation_requests SET status = 'rejected'
                   WHERE listing_id = ? AND status = 'pending' AND check_in < ? AND check_out >= ?
                     AND NOT EXISTS (SELECT 1 FROM reservation_cancellations c
                                     WHERE c.reference = reservation_requests.reference AND c.status = 'approved')
                   RETURNING reference""",
                (reservation["listing_id"], reservation["check_out"], reservation["check_in"]),
            ).fetchall()
            if overlaps:
                connection.executemany(
                    "INSERT INTO reservation_decisions (reference, rejection_reason, decided_at) VALUES (?, ?, ?)",
                    [(row["reference"], OVERLAP_REASON, decided_at) for row in overlaps],
                )
                connection.executemany(
                    "UPDATE reservation_cancellations SET status = 'closed', decided_at = ? WHERE reference = ? AND status = 'pending'",
                    [(decided_at, row["reference"]) for row in overlaps],
                )


def owned_listing(connection, operator_id, listing_id):
    listing = connection.execute(
        """SELECT l.* FROM listings l
           JOIN operator_listings o ON o.listing_id = l.id
           WHERE o.operator_id = ? AND l.id = ?""",
        (operator_id, listing_id),
    ).fetchone()
    if listing is None:
        abort(404)
    return listing


def update_night(connection, operator_id, listing_id, night, price, available):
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


def register_operator_panel(app, database):
    panel = Blueprint("operator", __name__, url_prefix="/isletmeci")
    dummy_hash = generate_password_hash(token_urlsafe())

    @panel.before_request
    def check_session():
        if not current_app.secret_key:
            abort(404)
        if request.endpoint != "operator.login" and "operator_id" not in session:
            return redirect(url_for("operator.login"))
        if request.method == "POST":
            if request.endpoint == "operator.profile":
                request.max_content_length = MAX_PHOTO_BYTES + 64 * 1024
            elif request.endpoint in ("operator.new_listing", "operator.edit_listing"):
                request.max_content_length = MAX_PHOTOS * MAX_PHOTO_BYTES + 64 * 1024
                request.max_form_parts = 32
            elif request.endpoint in ("operator.reservation_thread", "operator.decision", "operator.inquiry"):
                request.max_content_length = 16 * 1024
            token = session.get("operator_csrf", "")
            submitted = request.form.get("csrf", "")
            if not token or not submitted.isascii() or not hmac.compare_digest(token, submitted):
                abort(400)

    @panel.after_request
    def prevent_caching(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @panel.route("/giris", methods=["GET", "POST"])
    def login():
        error = None
        username = ""
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            with closing(connect(database)) as connection:
                operator = connection.execute(
                    "SELECT id, password_hash FROM operators WHERE username = ?",
                    (username,),
                ).fetchone()
            password_hash = operator["password_hash"] if operator else dummy_hash
            if check_password_hash(password_hash, request.form.get("password", "")) and operator:
                session.clear()
                session.update(operator_id=operator["id"], operator_csrf=token_urlsafe())
                return redirect(url_for("operator.dashboard"), code=303)
            error = "Kullanıcı adı veya parola geçersiz."
        if "operator_csrf" not in session:
            session["operator_csrf"] = token_urlsafe()
        return render_template("operator_login.html", error=error, username=username), 401 if error else 200

    @panel.get("/")
    def dashboard():
        section = request.args.get("bolum", "ilanlar")
        if section == "raporlar":
            section = "yorumlar"
        if section not in ("talepler", "ilanlar", "takvim", "yorumlar"):
            abort(404)
        reviews_by_listing = {}
        with closing(connect(database)) as connection:
            if is_admin(connection, session["operator_id"]):
                return redirect(url_for("operator.review_queue"))
            account = connection.execute(
                """SELECT o.username, COALESCE(o.display_name, o.username) AS name, p.operator_id AS avatar FROM operators o
                   LEFT JOIN operator_profiles p ON p.operator_id = o.id WHERE o.id = ?""",
                (session["operator_id"],),
            ).fetchone()
            if account is None:
                session.clear()
                return redirect(url_for("operator.login"))
            listings = [dict(row) for row in connection.execute(
                """SELECT l.id, l.name, l.area, l.source, u.listing_id AS unpublished,
                          CASE WHEN EXISTS (
                              SELECT 1 FROM listing_revisions r WHERE r.listing_id = l.id AND r.status = 'pending'
                          ) THEN 1 ELSE 0 END AS under_review
                   FROM listings l JOIN operator_listings o ON o.listing_id = l.id
                   LEFT JOIN unpublished_listings u ON u.listing_id = l.id
                   WHERE o.operator_id = ? ORDER BY l.name""",
                (session["operator_id"],),
            ).fetchall()]
            for listing in listings:
                photos = published_photo_ids(connection, listing["id"])
                if photos:
                    listing["cover"] = url_for("listing_photo", photo_id=photos[0])
                elif demo_photo_files(listing["id"], listing["source"]) and not gallery_override(connection, listing["id"]):
                    listing["cover"] = url_for("static", filename=f"images/cabin-{listing['id']}.webp")
                elif listing["under_review"]:
                    cover = connection.execute(
                        """SELECT p.id FROM listing_photos p JOIN listing_revisions r
                           ON p.revision_reference = r.reference
                           WHERE r.listing_id = ? AND r.status = 'pending' ORDER BY p.position LIMIT 1""",
                        (listing["id"],),
                    ).fetchone()
                    if cover:
                        listing["cover"] = url_for("operator.preview_listing_photo", photo_id=cover["id"])
            requests = sorted(
                reservations_for(connection, operator_id=session["operator_id"]),
                key=lambda item: item["status"] != "pending",
            )
            if section == "yorumlar":
                for review in connection.execute(
                    """SELECT r.listing_id, v.body, v.created_at, COALESCE(g.display_name, g.username) AS author
                       FROM stay_reviews v JOIN reservation_requests r ON r.reference = v.reference
                       JOIN operator_listings o ON o.listing_id = r.listing_id
                       JOIN guest_reservations gr ON gr.reference = r.reference JOIN guests g ON g.id = gr.guest_id
                       WHERE o.operator_id = ? ORDER BY v.created_at DESC, v.reference""", (session["operator_id"],),
                ):
                    reviews_by_listing.setdefault(review["listing_id"], []).append({
                        **dict(review), "date": datetime.fromisoformat(review["created_at"]).astimezone(ISTANBUL).date(),
                    })
        now = datetime.now(ISTANBUL)
        current_month = now.strftime("%Y-%m")
        month = request.args.get("ay", current_month)
        if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month) or month.startswith("0000") or month > current_month:
            month = current_month
        activity_total, activity, statuses = monthly_activity(listings, requests, month)
        return render_template("operator_dashboard.html", requests=requests, listings=listings, section=section,
                               month=month, activity_total=activity_total, activity=activity,
                               statuses=statuses, account_name=account["name"], avatar=account["avatar"], features=FEATURES,
                               pending_count=sum(item["status"] == "pending" for item in requests),
                               reviews_by_listing=reviews_by_listing,
                               month_options=month_options(requests, now, month))

    @panel.route("/ilanlar/yeni", methods=["GET", "POST"])
    def new_listing():
        operator_id = session["operator_id"]
        inline = request.accept_mimetypes.best == "application/json"
        with closing(connect(database)) as connection:
            if is_admin(connection, operator_id):
                abort(403)
            if request.method == "POST":
                try:
                    content = listing_content(request.form)
                    photos = read_photos(request.files.getlist("photos"))
                    values = [request.form.get(key, "") for key in ("capacity", "nightly_price", "cleaning_fee")]
                    if not all(re.fullmatch(r"[0-9]{1,8}", value) for value in values):
                        raise ValueError("Kapasite ve fiyatları tam sayı olarak gir.")
                    capacity, nightly_price, cleaning_fee = map(int, values)
                    if not 1 <= capacity <= 30 or not 1 <= nightly_price <= 10_000_000 or cleaning_fee > 10_000_000:
                        raise ValueError("Kapasite veya fiyat geçerli aralıkta değil.")
                except ValueError as error:
                    if inline:
                        return jsonify(error=str(error)), 400
                    return render_template("operator_listing.html", new=True, features=FEATURES,
                                           form=request.form, error=str(error)), 400
                today = date.today()
                with write_transaction(connection):
                    listing_id = connection.execute("SELECT MAX(id) + 1 AS next_id FROM listings").fetchone()["next_id"]
                    fields = ("id", *LISTING_CONTENT_FIELDS, "capacity", "nightly_price", "cleaning_fee", "source", "updated_on")
                    placeholders = ", ".join("?" for _ in fields)
                    connection.execute(
                        f"INSERT INTO listings ({', '.join(fields)}) VALUES ({placeholders})",
                        (listing_id, *(content[key] for key in LISTING_CONTENT_FIELDS), capacity, nightly_price,
                         cleaning_fee, "İşletmeci beyanı", today.isoformat()),
                    )
                    connection.execute("INSERT INTO operator_listings (listing_id, operator_id) VALUES (?, ?)",
                                       (listing_id, operator_id))
                    connection.execute("INSERT INTO unpublished_listings (listing_id) VALUES (?)", (listing_id,))
                    connection.executemany(
                        "INSERT INTO listing_nights (listing_id, night, available, price) VALUES (?, ?, 1, ?)",
                        [(listing_id, (today + timedelta(days=offset)).isoformat(), nightly_price) for offset in range(181)],
                    )
                    save_revision(connection, listing_id, operator_id, content, photos)
                if inline:
                    return jsonify(listing_id=listing_id, message="Yeni ilan incelemeye gönderildi."), 201
                session["listing_notice"] = "Yeni ilan incelemeye gönderildi."
                return redirect(url_for("operator.edit_listing", listing_id=listing_id), code=303)
        return render_template("operator_listing.html", new=True, features=FEATURES)

    @panel.route("/ilanlar/<int:listing_id>/takvim", methods=["GET", "POST"])
    def calendar(listing_id):
        if listing_id > 2**63 - 1:
            abort(404)
        current = date.today()
        today = current.isoformat()
        end = (current + timedelta(days=180)).isoformat()
        values = request.form if request.method == "POST" else request.args
        night = values.get("night", today)
        error = None
        entry = None
        with closing(connect(database)) as connection:
            listing = owned_listing(connection, session["operator_id"], listing_id)
            try:
                parsed = date.fromisoformat(night)
            except ValueError:
                parsed = None
            if parsed is None or parsed.isoformat() != night or not today <= night <= end:
                error = "Takvim aralığında geçerli bir tarih seç."
            else:
                entry = connection.execute(
                    "SELECT price, available FROM listing_nights WHERE listing_id = ? AND night = ?",
                    (listing_id, night),
                ).fetchone()
                if entry is None:
                    error = "Bu gece demo takviminde bulunamadı."
            if request.method == "POST" and error is None:
                price = values.get("price", "")
                available = values.get("available")
                if not re.fullmatch(r"[0-9]{1,8}", price) or int(price) > 10_000_000 or available not in ("0", "1"):
                    error = "Geçerli bir fiyat ve müsaitlik durumu seç."
                else:
                    try:
                        update_night(connection, session["operator_id"], listing_id, night, int(price), int(available))
                    except ValueError as problem:
                        error = str(problem)
                    else:
                        session["calendar_notice"] = "Takvim güncellendi."
                        return redirect(url_for("operator.calendar", listing_id=listing_id, night=night), code=303)
            nights = [dict(row) for row in connection.execute(
                """SELECT n.night, n.price, n.available, EXISTS (
                       SELECT 1 FROM reservation_requests r WHERE r.listing_id = n.listing_id
                         AND r.status = 'accepted' AND r.check_in <= n.night AND r.check_out > n.night
                         AND NOT EXISTS (SELECT 1 FROM reservation_cancellations c
                                         WHERE c.reference = r.reference AND c.status = 'approved')
                   ) AS reserved FROM listing_nights n
                   WHERE n.listing_id = ? AND n.night BETWEEN ? AND ? ORDER BY n.night""", (listing_id, today, end),
            )]
        return render_template("operator_calendar.html", listing=listing, entry=entry, today=today,
                               calendar={"today": today, "end": end, "nights": nights},
                               night=night, error=error, notice=session.pop("calendar_notice", None)), 400 if error else 200

    @panel.route("/ilanlar/<int:listing_id>/icerik", methods=["GET", "POST"])
    def edit_listing(listing_id):
        if listing_id > 2**63 - 1:
            abort(404)
        operator_id = session["operator_id"]
        with closing(connect(database)) as connection:
            listing = owned_listing(connection, operator_id, listing_id)
            photos = editable_photos(connection, listing)
            draft = unpublished_revision(connection, listing_id)
            if request.method == "POST":
                try:
                    content = listing_content(request.form)
                    uploaded = read_photos(request.files.getlist("photos"))
                    with write_transaction(connection):
                        listing = owned_listing(connection, operator_id, listing_id)
                        gallery = edited_gallery(connection, listing, request.form, uploaded)
                        published = save_listing(connection, listing_id, operator_id, content, gallery)
                except ValueError as error:
                    return render_template("operator_listing.html", listing=draft or listing, draft=draft, features=FEATURES,
                                           photos=photos, form=request.form, error=str(error)), 400
                session["listing_notice"] = "İlan kaydedildi." if published else "İlan incelemeye gönderildi."
                return redirect(url_for("operator.edit_listing", listing_id=listing_id), code=303)
        return render_template("operator_listing.html", listing=draft or listing, draft=draft, features=FEATURES, photos=photos,
                               notice=session.pop("listing_notice", None))

    @panel.route("/profil", methods=["GET", "POST"])
    def profile():
        operator_id = session["operator_id"]
        error = None
        with closing(connect(database)) as connection:
            account = connection.execute(
                """SELECT o.username, o.display_name, p.operator_id AS avatar FROM operators o
                   LEFT JOIN operator_profiles p ON p.operator_id = o.id WHERE o.id = ?""", (operator_id,)
            ).fetchone()
            if account is None:
                abort(404)
            name = account["display_name"] or ""
            if request.method == "POST":
                name = request.form.get("display_name", name)
                try:
                    normalized = display_name(name)
                    images = read_photos(request.files.getlist("avatar"))
                    if len(images) > 1:
                        raise ValueError("En fazla bir profil fotoğrafı seç.")
                except ValueError as problem:
                    error = str(problem)
                else:
                    with write_transaction(connection):
                        connection.execute("UPDATE operators SET display_name = ? WHERE id = ?", (normalized, operator_id))
                        if images:
                            connection.execute(
                                """INSERT INTO operator_profiles (operator_id, image) VALUES (?, ?)
                                   ON CONFLICT (operator_id) DO UPDATE SET image = excluded.image""",
                                (operator_id, images[0]),
                            )
                    session["profile_notice"] = "Profilin güncellendi."
                    return redirect(url_for("operator.profile"), code=303)
        return render_template("operator_profile.html", account=account, name=name, error=error,
                               notice=session.pop("profile_notice", None)), 400 if error else 200

    @panel.get("/profil/fotograf")
    def profile_photo():
        with closing(connect(database)) as connection:
            photo = connection.execute("SELECT image FROM operator_profiles WHERE operator_id = ?",
                                       (session["operator_id"],)).fetchone()
            if photo is None:
                abort(404)
        return Response(bytes(photo["image"]), mimetype="image/webp", headers={"X-Content-Type-Options": "nosniff"})

    @panel.get("/yonetim")
    def review_queue():
        with closing(connect(database)) as connection:
            if not is_admin(connection, session["operator_id"]):
                abort(403)
            published_fields = ", ".join(f"l.{key} AS published_{key}" for key in LISTING_CONTENT_FIELDS)
            revisions = [dict(row) for row in connection.execute(
                f"""SELECT r.*, {published_fields}, u.listing_id AS unpublished,
                           l.capacity, l.nightly_price, l.cleaning_fee
                   FROM listing_revisions r JOIN listings l ON l.id = r.listing_id
                   LEFT JOIN unpublished_listings u ON u.listing_id = r.listing_id
                   WHERE r.status = 'pending' ORDER BY r.created_at, r.reference"""
            ).fetchall()]
            for revision in revisions:
                revision["photos"] = connection.execute(
                    "SELECT id FROM listing_photos WHERE revision_reference = ? ORDER BY position",
                    (revision["reference"],),
                ).fetchall()
        return render_template("admin_reviews.html", revisions=revisions, features=FEATURES)

    @panel.get("/yonetim/fotograflar/<uuid:photo_id>")
    def review_photo(photo_id):
        with closing(connect(database)) as connection:
            if not is_admin(connection, session["operator_id"]):
                abort(403)
            photo = connection.execute("SELECT image FROM listing_photos WHERE id = ?", (str(photo_id),)).fetchone()
            if photo is None:
                abort(404)
        return Response(bytes(photo["image"]), mimetype="image/webp", headers={"X-Content-Type-Options": "nosniff"})

    @panel.get("/ilanlar/fotograflar/<uuid:photo_id>")
    def preview_listing_photo(photo_id):
        with closing(connect(database)) as connection:
            photo = connection.execute(
                """SELECT p.image FROM listing_photos p JOIN listing_revisions r
                   ON r.reference = p.revision_reference JOIN operator_listings o ON o.listing_id = r.listing_id
                   WHERE p.id = ? AND o.operator_id = ? AND (
                       r.status = 'pending' OR (r.status = 'rejected' AND EXISTS (
                           SELECT 1 FROM unpublished_listings u WHERE u.listing_id = r.listing_id
                       ))
                   )""",
                (str(photo_id), session["operator_id"]),
            ).fetchone()
            if photo is None:
                abort(404)
        return Response(bytes(photo["image"]), mimetype="image/webp", headers={"X-Content-Type-Options": "nosniff"})

    @panel.post("/yonetim/<uuid:reference>")
    def review_listing(reference):
        decision = request.form.get("decision")
        if decision not in ("approved", "rejected"):
            abort(400)
        with closing(connect(database)) as connection, write_transaction(connection):
            reviewer_id = session["operator_id"]
            if not is_admin(connection, reviewer_id):
                abort(403)
            revision = connection.execute(
                "SELECT * FROM listing_revisions WHERE reference = ?", (str(reference),)
            ).fetchone()
            if revision is None:
                abort(404)
            if revision["status"] != "pending":
                abort(409)
            if decision == "approved":
                fields = ", ".join(f"{key} = ?" for key in LISTING_CONTENT_FIELDS)
                connection.execute(
                    f"UPDATE listings SET {fields}, updated_on = ? WHERE id = ?",
                    (*(revision[key] for key in LISTING_CONTENT_FIELDS), date.today().isoformat(),
                     revision["listing_id"]),
                )
                connection.execute("DELETE FROM unpublished_listings WHERE listing_id = ?", (revision["listing_id"],))
            connection.execute(
                "UPDATE listing_revisions SET status = ?, reviewer_id = ? WHERE reference = ?",
                (decision, reviewer_id, str(reference)),
            )
        return redirect(url_for("operator.review_queue"), code=303)

    @panel.get("/mesajlar")
    def inbox():
        with closing(connect(database)) as connection:
            operator_id = session["operator_id"]
            return render_inbox(connection, reservations_for(connection, operator_id=operator_id), host=True,
                                inquiries=inquiries_for(connection, operator_id, host=True))

    @panel.route("/mesajlar/ilan/<uuid:reference>", methods=["GET", "POST"])
    def inquiry(reference):
        with closing(connect(database)) as connection:
            return inquiry_thread(connection, str(reference), session["operator_id"], host=True)

    @panel.route("/mesajlar/<uuid:reference>", methods=["GET", "POST"])
    def reservation_thread(reference):
        reference = str(reference)
        owner = {"operator_id": session["operator_id"]}
        with closing(connect(database)) as connection:
            if request.method == "POST":
                content = request.form.get("message", "")
                try:
                    with write_transaction(connection):
                        item = owned_reservation(connection, reference, **owner)
                        if item["guest_id"] is None:
                            abort(409)
                        save_message(connection, reference, "host", content, request.form.get("message_id", ""))
                except ValueError as problem:
                    return render_thread(
                        connection, item, host=True, reason_limit=MAX_REJECTION_REASON,
                        message_error=str(problem), draft=content[:MESSAGE_LIMIT],
                    ), 400
                return redirect(url_for("operator.reservation_thread", reference=reference), code=303)
            return render_thread(
                connection, owned_reservation(connection, reference, **owner),
                host=True, reason_limit=MAX_REJECTION_REASON, cancellation_open=request.args.get("iptal") == "1",
            )

    @panel.post("/mesajlar/<uuid:reference>/iptal")
    def cancellation(reference):
        return handle_cancellation(database, str(reference), owner_id=session["operator_id"], host=True)

    @panel.route("/talepler/<uuid:reference>", methods=["GET", "POST"])
    def decision(reference):
        posting = request.method == "POST"
        choice = request.form.get("decision") if posting else request.args.get("karar")
        if choice not in ("accepted", "rejected"):
            abort(400)
        operator_id = session["operator_id"]
        reason = request.form.get("reason", "").strip() if posting else ""
        error = None
        status_code = 200
        with closing(connect(database)) as connection:
            if posting:
                try:
                    decide(connection, operator_id, str(reference), choice, reason)
                except ValueError as problem:
                    error, status_code = str(problem), 400
                except LookupError as problem:
                    error, status_code = str(problem), 409
                else:
                    return redirect(url_for("operator.reservation_thread", reference=reference), code=303)
            item = owned_reservation(connection, str(reference), operator_id=operator_id)
            if item["status"] != "pending":
                error, status_code = "Bu talep daha önce yanıtlandı.", 409
            return render_thread(
                connection, item, host=True, choice=choice, decision_error=error,
                reason=reason[:MAX_REJECTION_REASON], reason_limit=MAX_REJECTION_REASON,
            ), status_code

    @panel.post("/cikis")
    def logout():
        session.clear()
        return redirect(url_for("index"), code=303)

    def create_account(username, listing_ids=(), *, administrator=False):
        username = username.strip().lower()
        if not re.fullmatch(r"[a-z0-9_.-]{3,64}", username):
            raise click.ClickException("Kullanıcı adı 3–64 harf, rakam, nokta, tire veya alt çizgi içermeli.")
        password = click.prompt("Parola", hide_input=True, confirmation_prompt=True)
        if not 12 <= len(password) <= 128:
            raise click.ClickException("Parola 12–128 karakter olmalı.")
        try:
            with closing(connect(database)) as connection, write_transaction(connection):
                operator_id = connection.execute(
                    "INSERT INTO operators (username, password_hash) VALUES (?, ?) RETURNING id",
                    (username, generate_password_hash(password)),
                ).fetchone()["id"]
                if listing_ids:
                    connection.executemany(
                        "INSERT INTO operator_listings (listing_id, operator_id) VALUES (?, ?)",
                        [(listing_id, operator_id) for listing_id in dict.fromkeys(listing_ids)],
                    )
                if administrator:
                    connection.execute("INSERT INTO administrators (operator_id) VALUES (?)", (operator_id,))
        except INTEGRITY_ERRORS:
            raise click.ClickException("Kullanıcı adı kayıtlı veya ilan geçersiz ya da atanmış.") from None

    @app.cli.command("create-operator")
    @click.argument("username")
    @click.argument("listing_ids", nargs=-1, type=click.IntRange(1, 2**63 - 1))
    def create_operator(username, listing_ids):
        create_account(username, listing_ids)
        click.echo("İşletmeci hesabı oluşturuldu.")

    @app.cli.command("create-admin")
    @click.argument("username")
    def create_admin(username):
        create_account(username, administrator=True)
        click.echo("Yönetici hesabı oluşturuldu.")

    app.register_blueprint(panel)
