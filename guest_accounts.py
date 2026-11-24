import re
from contextlib import closing
from hmac import compare_digest
from secrets import token_urlsafe
from uuid import uuid4

from flask import Blueprint, abort, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import INTEGRITY_ERRORS, connect, write_transaction


def valid_guest_token(value):
    expected = session.get("guest_csrf")
    return bool(expected and value.isascii() and compare_digest(expected, value))


def register_guest_accounts(app, database):
    guest = Blueprint("guest", __name__, url_prefix="/hesap")
    dummy_hash = generate_password_hash(token_urlsafe())

    @guest.before_request
    def protect_form():
        if request.method == "POST" and not valid_guest_token(request.form.get("csrf", "")):
            abort(400)

    @guest.after_request
    def prevent_caching(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @guest.route("/giris", endpoint="login", methods=["GET", "POST"])
    @guest.route("/kayit", endpoint="register", methods=["GET", "POST"])
    def credentials():
        registering = request.endpoint == "guest.register"
        error = None
        username = ""
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            if registering:
                if not re.fullmatch(r"[a-z0-9_.-]{3,64}", username) or not 12 <= len(password) <= 128:
                    error = "Kullanıcı adı 3–64 harf, rakam, nokta, tire veya alt çizgi, parola 12–128 karakter olmalı."
                elif password != request.form.get("confirmation"):
                    error = "Parolalar eşleşmiyor."
                else:
                    account_id = str(uuid4())
                    password_hash = generate_password_hash(password)
                    try:
                        with closing(connect(database)) as connection, write_transaction(connection):
                            connection.execute("INSERT INTO guests VALUES (?, ?, ?)", (account_id, username, password_hash))
                    except INTEGRITY_ERRORS:
                        error = "Bu kullanıcı adı kullanılamıyor."
            else:
                with closing(connect(database)) as connection:
                    account = connection.execute("SELECT * FROM guests WHERE username = ?", (username,)).fetchone()
                if check_password_hash(account["password_hash"] if account else dummy_hash, password) and account:
                    account_id = account["id"]
                else:
                    error = "Kullanıcı adı veya parola geçersiz."
            if error is None:
                session.clear()
                session.update(guest_id=account_id, guest_csrf=token_urlsafe())
                return redirect(url_for("guest.requests"), code=303)
        if "guest_csrf" not in session:
            session["guest_csrf"] = token_urlsafe()
        return render_template("guest_credentials.html", registering=registering, username=username, error=error), 400 if error else 200

    @guest.get("/taleplerim")
    def requests():
        if "guest_id" not in session:
            return redirect(url_for("guest.login"))
        with closing(connect(database)) as connection:
            rows = connection.execute(
                """SELECT r.*, l.name FROM reservation_requests r
                   JOIN guest_reservations g ON g.reference = r.reference
                   JOIN listings l ON l.id = r.listing_id
                   WHERE g.guest_id = ? ORDER BY r.created_at DESC, r.reference""",
                (session["guest_id"],),
            ).fetchall()
        return render_template("guest_requests.html", reservations=rows)

    @guest.post("/cikis")
    def logout():
        session.clear()
        return redirect(url_for("index"), code=303)

    app.register_blueprint(guest)
