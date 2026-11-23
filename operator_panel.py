import hmac
import re
import sqlite3
from contextlib import closing
from secrets import token_urlsafe

import click
from flask import Blueprint, abort, current_app, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import connect
from reservations import quote


def decide(connection, operator_id, reference, decision):
    with connection:
        connection.execute("BEGIN IMMEDIATE")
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
            requests = connection.execute(
                """SELECT r.*, l.name FROM reservation_requests r
                   JOIN operator_listings o ON o.listing_id = r.listing_id
                   JOIN listings l ON l.id = r.listing_id
                   WHERE o.operator_id = ?
                   ORDER BY (r.status = 'pending') DESC, r.created_at DESC""",
                (session["operator_id"],),
            ).fetchall()
        return render_template("operator_dashboard.html", requests=requests, error=session.pop("operator_error", None))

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

    @app.cli.command("create-operator")
    @click.argument("username")
    @click.argument("listing_ids", nargs=-1, required=True, type=click.IntRange(1, 2**63 - 1))
    def create_operator(username, listing_ids):
        username = username.strip().lower()
        if not re.fullmatch(r"[a-z0-9_.-]{3,64}", username):
            raise click.ClickException("Kullanıcı adı 3–64 harf, rakam, nokta, tire veya alt çizgi içermeli.")
        password = click.prompt("Parola", hide_input=True, confirmation_prompt=True)
        if not 12 <= len(password) <= 128:
            raise click.ClickException("Parola 12–128 karakter olmalı.")
        try:
            with closing(connect(database)) as connection, connection:
                operator_id = connection.execute(
                    "INSERT INTO operators (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                ).lastrowid
                connection.executemany(
                    "INSERT INTO operator_listings (listing_id, operator_id) VALUES (?, ?)",
                    [(listing_id, operator_id) for listing_id in dict.fromkeys(listing_ids)],
                )
        except sqlite3.IntegrityError:
            raise click.ClickException("Kullanıcı adı kayıtlı veya ilan geçersiz ya da atanmış.") from None
        click.echo("İşletmeci hesabı oluşturuldu.")

    app.register_blueprint(panel)
