import re
from contextlib import closing
from datetime import date
from hmac import compare_digest
from secrets import token_urlsafe
from uuid import uuid4

from flask import Blueprint, abort, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from account_names import display_name
from database import INTEGRITY_ERRORS, connect, write_transaction
from listing_inquiries import inquiries_for, inquiry_thread, start_inquiry
from listing_photos import listing_gallery
from reservation_cancellations import handle_cancellation
from reservation_threads import (
    MESSAGE_LIMIT, STATUSES, guest_unread_messages, message_text, owned_reservation, render_inbox,
    render_thread, reservations_for, save_message, timestamp,
)
from stay_reviews import has_unread_review_replies, mark_review_replies_read


def valid_guest_token(value):
    expected = session.get("guest_csrf")
    return bool(expected and value.isascii() and compare_digest(expected, value))


def register_guest_accounts(app, database):
    guest = Blueprint("guest", __name__, url_prefix="/hesap")
    dummy_hash = generate_password_hash(token_urlsafe())

    @guest.before_request
    def protect_form():
        if request.method == "POST":
            if request.endpoint in ("guest.reservation_thread", "guest.listing_message", "guest.inquiry",
                                     "guest.profile", "guest.stay_review"):
                request.max_content_length = 16 * 1024
            if not valid_guest_token(request.form.get("csrf", "")):
                abort(400)

    @guest.after_request
    def prevent_caching(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @guest.route("/giris", endpoint="login", methods=["GET", "POST"])
    @guest.route("/kayit", endpoint="register", methods=["GET", "POST"])
    def credentials():
        registering = request.endpoint == "guest.register"
        continuation = request.args.get("devam")
        listing_id = request.args.get("ilan", "") if continuation == "mesaj" else ""
        if not re.fullmatch(r"[1-9][0-9]{0,18}", listing_id) or int(listing_id) > 2**63 - 1:
            listing_id = None
        if continuation not in ("rezervasyon", "anasayfa") and not listing_id:
            continuation = None
        error = None
        username = ""
        name = ""
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            if registering:
                name = request.form.get("display_name", "")
                if not re.fullmatch(r"[a-z0-9_.-]{3,64}", username) or not 12 <= len(password) <= 128:
                    error = "Kullanıcı adı 3–64 harf, rakam, nokta, tire veya alt çizgi, parola 12–128 karakter olmalı."
                elif password != request.form.get("confirmation"):
                    error = "Parolalar eşleşmiyor."
                else:
                    account_id = str(uuid4())
                    try:
                        normalized = display_name(name)
                        if "display_name" in request.form and normalized is None:
                            raise ValueError("Adını yaz.")
                        password_hash = generate_password_hash(password)
                        with closing(connect(database)) as connection, write_transaction(connection):
                            connection.execute(
                                "INSERT INTO guests (id, username, password_hash, display_name) VALUES (?, ?, ?, ?)",
                                (account_id, username, password_hash, normalized),
                            )
                    except ValueError as problem:
                        error = str(problem)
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
                if continuation == "rezervasyon":
                    destination = url_for("index", devam=continuation)
                elif continuation == "anasayfa":
                    destination = url_for("index")
                elif continuation == "mesaj":
                    destination = url_for("guest.listing_message", listing_id=int(listing_id))
                else:
                    destination = url_for("guest.requests")
                return redirect(destination, code=303)
        if "guest_csrf" not in session:
            session["guest_csrf"] = token_urlsafe()
        return render_template(
            "guest_credentials.html", registering=registering, username=username, error=error,
            continuation=continuation, listing_id=listing_id, name=name,
        ), 400 if error else 200

    @guest.route("/profil", methods=["GET", "POST"])
    def profile():
        guest_id = session.get("guest_id")
        if guest_id is None:
            return redirect(url_for("guest.login"))
        error = None
        with closing(connect(database)) as connection:
            account = connection.execute(
                """SELECT g.username, g.display_name, p.email, p.city, p.bio FROM guests g
                   LEFT JOIN guest_profile_details p ON p.guest_id = g.id WHERE g.id = ?""", (guest_id,),
            ).fetchone()
            if account is None:
                abort(404)
            name = account["display_name"] or ""
            details = {key: account[key] or "" for key in ("email", "city", "bio")}
            if request.method == "POST":
                name = request.form.get("display_name", "")
                details.update({key: request.form.get(key, value).strip() for key, value in details.items()})
                try:
                    normalized = display_name(name)
                    email, city, bio = (details[key] for key in ("email", "city", "bio"))
                    if email and (len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)):
                        raise ValueError("Geçerli bir e-posta adresi yaz.")
                    if len(city) > 80 or len(bio) > 400 or any("\x00" in value for value in details.values()):
                        raise ValueError("Şehir en fazla 80, hakkında alanı en fazla 400 karakter olmalı.")
                except ValueError as problem:
                    error = str(problem)
                else:
                    with write_transaction(connection):
                        connection.execute("UPDATE guests SET display_name = ? WHERE id = ?", (normalized, guest_id))
                        connection.execute(
                            """INSERT INTO guest_profile_details (guest_id, email, city, bio) VALUES (?, ?, ?, ?)
                               ON CONFLICT (guest_id) DO UPDATE SET email = excluded.email, city = excluded.city, bio = excluded.bio""",
                            (guest_id, email, city, bio),
                        )
                    session["guest_profile_saved"] = True
                    return redirect(url_for("guest.profile"), code=303)
        return render_template("guest_profile.html", name=name, username=account["username"], error=error,
                               details=details, saved=session.pop("guest_profile_saved", False)), 400 if error else 200

    @guest.get("/taleplerim")
    def requests():
        if "guest_id" not in session:
            return redirect(url_for("guest.login"))
        with closing(connect(database)) as connection:
            rows = reservations_for(connection, guest_id=session["guest_id"]).fetchall()
        status = request.args.get("durum")
        active_status = status if status in STATUSES else None
        reservations = [row for row in rows if row["status"] == active_status] if active_status else rows
        return render_template(
            "guest_requests.html", reservations=reservations, active_status=active_status,
            labels=STATUSES, has_requests=bool(rows), today=date.today().isoformat(),
            review_error=session.pop("review_error", None), review_saved=session.pop("review_saved", False),
        )

    @guest.get("/seyahatlerim")
    def trips():
        guest_id = session.get("guest_id")
        if not guest_id:
            return redirect(url_for("guest.login"))
        with closing(connect(database)) as connection:
            reservations = [dict(item) for item in reservations_for(connection, guest_id=guest_id)
                            if item["status"] == "accepted"]
            covers = {}
            for item in reservations:
                listing_id = item["listing_id"]
                if listing_id not in covers:
                    photos = listing_gallery(connection, listing_id, item["source"])
                    covers[listing_id] = photos[0]["url"] if photos else None
                item["cover"] = covers[listing_id]
            mark_review_replies_read(connection, guest_id, reservations)
        return render_template("guest_trips.html", reservations=reservations, today=date.today().isoformat(),
                               review_error=session.pop("review_error", None), review_saved=session.pop("review_saved", False))

    @guest.post("/taleplerim/<uuid:reference>/yorum")
    def stay_review(reference):
        guest_id = session.get("guest_id")
        if guest_id is None:
            return redirect(url_for("guest.login"))
        with closing(connect(database)) as connection, write_transaction(connection):
            item = owned_reservation(connection, str(reference), guest_id=guest_id)
            if (item["status"] != "accepted" or item["check_out"] > date.today().isoformat()
                    or item["cancellation_status"] == "pending"):
                abort(409)
            try:
                body = message_text(request.form.get("review", ""))
            except ValueError:
                session["review_error"] = f"Yorum 1–{MESSAGE_LIMIT} karakter olmalı."
            else:
                saved = connection.execute(
                    "INSERT INTO stay_reviews (reference, body, created_at) VALUES (?, ?, ?) ON CONFLICT (reference) DO NOTHING",
                    (item["reference"], body, timestamp()),
                )
                session["review_saved"] = bool(saved.rowcount)
        destination = "guest.trips" if request.form.get("return_to") == "trips" else "guest.requests"
        return redirect(url_for(destination, _anchor=f"yorum-{reference}"), code=303)

    @guest.get("/seyahatlerim/okunmamis")
    def unread_review_replies():
        guest_id = session.get("guest_id")
        if not guest_id:
            abort(401)
        with closing(connect(database)) as connection:
            return jsonify(unread=has_unread_review_replies(connection, guest_id))

    @guest.get("/mesajlar")
    def inbox():
        if "guest_id" not in session:
            return redirect(url_for("guest.login"))
        with closing(connect(database)) as connection:
            guest_id = session["guest_id"]
            return render_inbox(connection, reservations_for(connection, guest_id=guest_id),
                                inquiries=inquiries_for(connection, guest_id), unread=guest_unread_messages(connection, guest_id))

    @guest.get("/mesajlar/okunmamis")
    def unread_messages():
        guest_id = session.get("guest_id")
        if not guest_id:
            abort(401)
        with closing(connect(database)) as connection:
            count = sum(guest_unread_messages(connection, guest_id).values())
        return jsonify(unread=bool(count), count=count)

    @guest.route("/ilanlar/<int:listing_id>/mesaj", methods=["GET", "POST"])
    def listing_message(listing_id):
        if not 1 <= listing_id <= 2**63 - 1:
            abort(404)
        if "guest_id" not in session:
            return redirect(url_for("guest.login", devam="mesaj", ilan=listing_id))
        with closing(connect(database)) as connection:
            return start_inquiry(connection, listing_id, session["guest_id"])

    @guest.route("/mesajlar/ilan/<uuid:reference>", methods=["GET", "POST"])
    def inquiry(reference):
        if "guest_id" not in session:
            return redirect(url_for("guest.login"))
        with closing(connect(database)) as connection:
            return inquiry_thread(connection, str(reference), session["guest_id"])

    @guest.route("/mesajlar/<uuid:reference>", methods=["GET", "POST"])
    def reservation_thread(reference):
        if "guest_id" not in session:
            return redirect(url_for("guest.login"))
        reference = str(reference)
        owner = {"guest_id": session["guest_id"]}
        with closing(connect(database)) as connection:
            if request.method == "POST":
                content = request.form.get("message", "")
                try:
                    with write_transaction(connection):
                        item = owned_reservation(connection, reference, **owner)
                        save_message(connection, reference, "guest", content, request.form.get("message_id", ""))
                except ValueError as problem:
                    return render_thread(connection, item, message_error=str(problem), draft=content[:MESSAGE_LIMIT]), 400
                return redirect(url_for("guest.reservation_thread", reference=reference), code=303)
            return render_thread(
                connection, owned_reservation(connection, reference, **owner),
                cancellation_open=request.args.get("iptal") == "1",
            )

    @guest.post("/mesajlar/<uuid:reference>/iptal")
    def cancellation(reference):
        if "guest_id" not in session:
            return redirect(url_for("guest.login"))
        return handle_cancellation(database, str(reference), owner_id=session["guest_id"])

    @guest.post("/cikis")
    def logout():
        session.clear()
        return redirect(url_for("index"), code=303)

    app.register_blueprint(guest)
