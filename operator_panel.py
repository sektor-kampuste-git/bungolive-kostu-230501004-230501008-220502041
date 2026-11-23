import hmac
import re
from contextlib import closing
from datetime import UTC, date, datetime
from secrets import token_urlsafe
from uuid import uuid4

import click
from flask import Blueprint, abort, current_app, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import INTEGRITY_ERRORS, connect, write_transaction
from reservations import quote
from search import FEATURES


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


def register_operator_panel(app, database):
    panel = Blueprint("operator", __name__, url_prefix="/isletmeci")
    dummy_hash = generate_password_hash(token_urlsafe())

    @panel.before_request
    def check_session():
        if not current_app.secret_key:
            abort(404)
        if request.method == "POST":
            token = session.get("operator_csrf", "")
            submitted = request.form.get("csrf", "")
            if not token or not submitted.isascii() or not hmac.compare_digest(token, submitted):
                abort(400)
        if request.endpoint != "operator.login" and "operator_id" not in session:
            return redirect(url_for("operator.login"))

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
            listings = connection.execute(
                """SELECT l.id, l.name FROM listings l JOIN operator_listings o ON o.listing_id = l.id
                   WHERE o.operator_id = ? ORDER BY l.name""",
                (session["operator_id"],),
            ).fetchall()
            requests = connection.execute(
                """SELECT r.*, l.name FROM reservation_requests r
                   JOIN operator_listings o ON o.listing_id = r.listing_id
                   JOIN listings l ON l.id = r.listing_id
                   WHERE o.operator_id = ?
                   ORDER BY (r.status = 'pending') DESC, r.created_at DESC""",
                (session["operator_id"],),
            ).fetchall()
        return render_template("operator_dashboard.html", requests=requests, listings=listings,
                               error=session.pop("operator_error", None))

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
            revision = connection.execute(
                """SELECT * FROM listing_revisions WHERE listing_id = ? AND author_id = ?
                   ORDER BY (status = 'pending') DESC, created_at DESC, reference DESC LIMIT 1""",
                (listing_id, operator_id),
            ).fetchone()
            if request.method == "POST":
                try:
                    content = listing_content(request.form)
                except ValueError as error:
                    return render_template("operator_listing.html", listing=listing, revision=revision, features=FEATURES,
                                           form=request.form, error=str(error)), 400
                try:
                    with write_transaction(connection):
                        owned_listing(connection, operator_id, listing_id)
                        connection.execute(
                            """INSERT INTO listing_revisions
                               (reference, listing_id, author_id, name, area, description, private_pool,
                                heated_pool, pets_allowed, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (str(uuid4()), listing_id, operator_id, content["name"], content["area"],
                             content["description"], content["private_pool"], content["heated_pool"],
                             content["pets_allowed"], datetime.now(UTC).isoformat(timespec="microseconds")),
                        )
                except INTEGRITY_ERRORS:
                    return "Bu ilan için inceleme bekleyen bir değişiklik var.", 409
                session["listing_notice"] = "İlan değişikliği incelemeye gönderildi."
                return redirect(url_for("operator.edit_listing", listing_id=listing_id), code=303)
        return render_template("operator_listing.html", listing=revision or listing, revision=revision, features=FEATURES,
                               notice=session.pop("listing_notice", None))

    @panel.get("/yonetim")
    def review_queue():
        with closing(connect(database)) as connection:
            if not is_admin(connection, session["operator_id"]):
                abort(403)
            revisions = connection.execute(
                """SELECT r.*, l.name AS published_name, l.area AS published_area,
                          l.description AS published_description, l.private_pool AS published_private_pool,
                          l.heated_pool AS published_heated_pool, l.pets_allowed AS published_pets_allowed
                   FROM listing_revisions r JOIN listings l ON l.id = r.listing_id
                   WHERE r.status = 'pending' ORDER BY r.created_at, r.reference"""
            ).fetchall()
        return render_template("admin_reviews.html", revisions=revisions, features=FEATURES)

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
                connection.execute(
                    """UPDATE listings SET name = ?, area = ?, description = ?, private_pool = ?,
                       heated_pool = ?, pets_allowed = ?, updated_on = ? WHERE id = ?""",
                    (revision["name"], revision["area"], revision["description"], revision["private_pool"],
                     revision["heated_pool"], revision["pets_allowed"], date.today().isoformat(),
                     revision["listing_id"]),
                )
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

    def create_account(username, listing_ids=()):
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
                else:
                    connection.execute("INSERT INTO administrators (operator_id) VALUES (?)", (operator_id,))
        except INTEGRITY_ERRORS:
            raise click.ClickException("Kullanıcı adı kayıtlı veya ilan geçersiz ya da atanmış.") from None

    @app.cli.command("create-operator")
    @click.argument("username")
    @click.argument("listing_ids", nargs=-1, required=True, type=click.IntRange(1, 2**63 - 1))
    def create_operator(username, listing_ids):
        create_account(username, listing_ids)
        click.echo("İşletmeci hesabı oluşturuldu.")

    @app.cli.command("create-admin")
    @click.argument("username")
    def create_admin(username):
        create_account(username)
        click.echo("Yönetici hesabı oluşturuldu.")

    app.register_blueprint(panel)
