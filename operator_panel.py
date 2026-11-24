import hmac
import re
from collections import Counter
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from secrets import token_urlsafe
from uuid import uuid4
from zoneinfo import ZoneInfo

import click
from flask import Blueprint, Response, abort, current_app, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import INTEGRITY_ERRORS, connect, write_transaction
from listing_photos import MAX_PHOTO_BYTES, MAX_PHOTOS, published_photo_ids, read_photos
from reservations import quote
from search import FEATURES

LISTING_CONTENT_FIELDS = ("name", "area", "description", *FEATURES)
ISTANBUL = ZoneInfo("Europe/Istanbul")
MONTH_NAMES = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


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


def decide(connection, operator_id, reference, decision):
    with write_transaction(connection):
        reservation = connection.execute(
            """SELECT r.* FROM reservation_requests r
               JOIN operator_listings o ON o.listing_id = r.listing_id
               WHERE r.reference = ? AND o.operator_id = ?""",
            (reference, operator_id),
        ).fetchone()
        if reservation is None:
            abort(404)
        if reservation["status"] == decision:
            return
        if reservation["status"] != "pending":
            raise ValueError("Bu talep daha önce yanıtlandı.")
        if decision == "accepted":
            try:
                current_price = quote(connection, dict(reservation))
            except (LookupError, ValueError):
                raise ValueError("Konaklama bu tarihlerde artık müsait değil.") from None
            if current_price != reservation["quoted_total"]:
                raise ValueError("Fiyat değişti. Misafirin güncel fiyatla yeni talep oluşturması gerekiyor.")
            connection.execute(
                "UPDATE listing_nights SET available = 0 WHERE listing_id = ? AND night >= ? AND night < ?",
                (reservation["listing_id"], reservation["check_in"], reservation["check_out"]),
            )
        connection.execute("UPDATE reservation_requests SET status = ? WHERE reference = ?", (decision, reference))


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
            """SELECT 1 FROM reservation_requests
               WHERE listing_id = ? AND status = 'accepted' AND check_in <= ? AND check_out > ?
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
        if request.method == "POST":
            with closing(connect(database)) as connection:
                operator = connection.execute(
                    "SELECT id, password_hash FROM operators WHERE username = ?",
                    (request.form.get("username", "").strip().lower(),),
                ).fetchone()
            password_hash = operator["password_hash"] if operator else dummy_hash
            if check_password_hash(password_hash, request.form.get("password", "")) and operator:
                session.clear()
                session.update(operator_id=operator["id"], operator_csrf=token_urlsafe())
                return redirect(url_for("operator.dashboard"), code=303)
            error = "Kullanıcı adı veya parola geçersiz."
        if "operator_csrf" not in session:
            session["operator_csrf"] = token_urlsafe()
        return render_template("operator_login.html", error=error), 401 if error else 200

    @panel.get("/")
    def dashboard():
        with closing(connect(database)) as connection:
            if is_admin(connection, session["operator_id"]):
                return redirect(url_for("operator.review_queue"))
            account = connection.execute(
                """SELECT o.username, p.operator_id AS avatar FROM operators o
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
                elif listing["source"] == "Sentetik demo verisi" and listing["id"] in (1, 2, 3, 4):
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
            requests = connection.execute(
                """SELECT r.*, l.name FROM reservation_requests r
                   JOIN operator_listings o ON o.listing_id = r.listing_id
                   JOIN listings l ON l.id = r.listing_id
                   WHERE o.operator_id = ?
                   ORDER BY (r.status = 'pending') DESC, r.created_at DESC""",
                (session["operator_id"],),
            ).fetchall()
        section = request.args.get("bolum", "talepler")
        if section not in ("talepler", "ilanlar", "takvim"):
            abort(404)
        now = datetime.now(ISTANBUL)
        current_month = now.strftime("%Y-%m")
        month = request.args.get("ay", current_month)
        if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month) or month.startswith("0000") or month > current_month:
            month = current_month
        activity_total, activity, statuses = monthly_activity(listings, requests, month)
        return render_template("operator_dashboard.html", requests=requests, listings=listings, section=section,
                               month=month, activity_total=activity_total, activity=activity,
                               statuses=statuses, username=account["username"], avatar=account["avatar"], features=FEATURES,
                               month_options=month_options(requests, now, month),
                               error=session.pop("operator_error", None))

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
                    connection.execute("INSERT INTO unpublished_listings (listing_id) VALUES (?)", (listing_id,))
                    connection.execute("INSERT INTO operator_listings (listing_id, operator_id) VALUES (?, ?)",
                                       (listing_id, operator_id))
                    connection.executemany(
                        "INSERT INTO listing_nights (listing_id, night, available, price) VALUES (?, ?, 1, ?)",
                        [(listing_id, (today + timedelta(days=offset)).isoformat(), nightly_price) for offset in range(180)],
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
        today = date.today().isoformat()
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
            if parsed is None or parsed.isoformat() != night or night < today:
                error = "Bugün veya sonrası için geçerli bir tarih seç."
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
        return render_template("operator_calendar.html", listing=listing, entry=entry, today=today,
                               night=night, error=error, notice=session.pop("calendar_notice", None)), 400 if error else 200

    @panel.route("/ilanlar/<int:listing_id>/icerik", methods=["GET", "POST"])
    def edit_listing(listing_id):
        if listing_id > 2**63 - 1:
            abort(404)
        operator_id = session["operator_id"]
        with closing(connect(database)) as connection:
            listing = owned_listing(connection, operator_id, listing_id)
            photo_ids = published_photo_ids(connection, listing_id)
            photos = [url_for("listing_photo", photo_id=photo_id) for photo_id in photo_ids]
            if not photos and listing["source"] == "Sentetik demo verisi" and listing_id in (1, 2, 3, 4):
                photos = [url_for("static", filename=f"images/cabin-{listing_id}{suffix}.webp")
                          for suffix in ("", "-interior")]
            revision = connection.execute(
                """SELECT * FROM listing_revisions WHERE listing_id = ? AND author_id = ?
                   ORDER BY (status = 'pending') DESC, created_at DESC, reference DESC LIMIT 1""",
                (listing_id, operator_id),
            ).fetchone()
            if request.method == "POST":
                try:
                    content = listing_content(request.form)
                    uploaded = read_photos(request.files.getlist("photos"))
                except ValueError as error:
                    return render_template("operator_listing.html", listing=listing, revision=revision, features=FEATURES,
                                           photos=photos, form=request.form, error=str(error)), 400
                try:
                    with write_transaction(connection):
                        owned_listing(connection, operator_id, listing_id)
                        save_revision(connection, listing_id, operator_id, content, uploaded)
                except INTEGRITY_ERRORS:
                    return "Bu ilan için inceleme bekleyen bir değişiklik var.", 409
                session["listing_notice"] = "İlan değişikliği incelemeye gönderildi."
                return redirect(url_for("operator.edit_listing", listing_id=listing_id), code=303)
        return render_template("operator_listing.html", listing=revision or listing, revision=revision, features=FEATURES, photos=photos,
                               notice=session.pop("listing_notice", None))

    @panel.route("/profil", methods=["GET", "POST"])
    def profile():
        operator_id = session["operator_id"]
        error = None
        with closing(connect(database)) as connection:
            account = connection.execute(
                """SELECT o.username, p.operator_id AS avatar FROM operators o
                   LEFT JOIN operator_profiles p ON p.operator_id = o.id WHERE o.id = ?""", (operator_id,)
            ).fetchone()
            if account is None:
                abort(404)
            if request.method == "POST":
                try:
                    images = read_photos(request.files.getlist("avatar"))
                    if len(images) != 1:
                        raise ValueError("Bir profil fotoğrafı seç.")
                except ValueError as problem:
                    error = str(problem)
                else:
                    with write_transaction(connection):
                        connection.execute(
                            """INSERT INTO operator_profiles (operator_id, image) VALUES (?, ?)
                               ON CONFLICT (operator_id) DO UPDATE SET image = excluded.image""",
                            (operator_id, images[0]),
                        )
                    session["profile_notice"] = "Profil fotoğrafın güncellendi."
                    return redirect(url_for("operator.profile"), code=303)
        return render_template("operator_profile.html", account=account, error=error,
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
                   WHERE p.id = ? AND o.operator_id = ? AND r.status = 'pending'""",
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

    @panel.post("/talepler/<uuid:reference>")
    def decision(reference):
        choice = request.form.get("decision")
        if choice not in ("accepted", "rejected"):
            abort(400)
        try:
            with closing(connect(database)) as connection:
                decide(connection, session["operator_id"], str(reference), choice)
        except ValueError as error:
            session["operator_error"] = str(error)
        return redirect(url_for("operator.dashboard"), code=303)

    @panel.post("/cikis")
    def logout():
        session.clear()
        return redirect(url_for("operator.login"), code=303)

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
