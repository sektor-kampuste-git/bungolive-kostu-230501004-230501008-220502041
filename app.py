import os
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

from dotenv import load_dotenv
from flask import Flask, Response, abort, jsonify, redirect, render_template, request, session, url_for

import ai_search
import reservations
import rag
from amenities import FEATURES, FEATURE_GROUPS
from database import connect, initialize, is_postgres
from guest_accounts import register_guest_accounts, valid_guest_token
from listing_photos import demo_photo_files, gallery_override, published_photo_ids
from operator_listings import owned_listing
from operator_panel import register_operator_panel
from reservation_threads import guest_unread_messages
from search import find_listings


def create_app(database_path=None):
    load_dotenv()
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 4096
    app.config.update(
        SECRET_KEY=os.getenv("BUNGOLIVE_SESSION_KEY") or token_urlsafe(32),
        SESSION_COOKIE_SECURE=os.getenv("RENDER") == "true",
        SESSION_COOKIE_SAMESITE="Lax",
    )
    database_url = os.getenv("BUNGOLIVE_DATABASE_URL")
    if database_path is None and database_url and not is_postgres(database_url):
        raise RuntimeError("BUNGOLIVE_DATABASE_URL için PostgreSQL bağlantı adresi gerekli.")
    database = database_path or database_url or Path(app.instance_path) / "bungolive.sqlite3"
    initialize(database)
    register_operator_panel(app, database)
    register_guest_accounts(app, database)

    @app.before_request
    def restrict_operator_catalog():
        if session.get("operator_id") is None:
            return
        if request.endpoint in ("index", "login_choice"):
            return redirect(url_for("operator.dashboard"))
        if request.endpoint in ("listings", "ai_listings"):
            abort(403)

    def results(filters):
        with closing(connect(database)) as connection:
            listings = find_listings(connection, filters)
            hosted = {row["listing_id"] for row in connection.execute("SELECT listing_id FROM operator_listings")}
            for listing in listings:
                listing["requestable"] = listing["id"] in hosted
                listing["message_url"] = url_for("guest.listing_message", listing_id=listing["id"])
                listing["photos"] = [
                    url_for("listing_photo", photo_id=photo_id)
                    for photo_id in published_photo_ids(connection, listing["id"])
                ]
                listing["demo_photos"] = bool(demo_photo_files(listing["id"], listing["source"])) and not gallery_override(connection, listing["id"])
            return listings

    @app.get("/ilan-fotograflari/<uuid:photo_id>.webp")
    def listing_photo(photo_id):
        photo_id = str(photo_id)
        with closing(connect(database)) as connection:
            photo = connection.execute(
                """SELECT p.image, r.listing_id FROM listing_photos p JOIN listing_revisions r
                   ON p.revision_reference = r.reference WHERE p.id = ?""",
                (photo_id,),
            ).fetchone()
            if photo is None or photo_id not in published_photo_ids(connection, photo["listing_id"]):
                abort(404)
            if session.get("operator_id") is not None:
                owned_listing(connection, session["operator_id"], photo["listing_id"])
        return Response(bytes(photo["image"]), mimetype="image/webp",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"})

    @app.get("/")
    def index():
        role = None
        account = None
        unread_count = 0
        guest_id, operator_id = session.get("guest_id"), session.get("operator_id")
        if guest_id or operator_id:
            with closing(connect(database)) as connection:
                if guest_id:
                    role = "guest"
                    account = connection.execute(
                        "SELECT COALESCE(display_name, username) AS name FROM guests WHERE id = ?", (guest_id,),
                    ).fetchone()
                    if account:
                        unread_count = sum(guest_unread_messages(connection, guest_id).values())
                else:
                    role = "operator"
                    account = connection.execute(
                        "SELECT COALESCE(display_name, username) AS name FROM operators WHERE id = ?", (operator_id,),
                    ).fetchone()
            if account is None:
                session.clear()
        return render_template(
            "index.html", ai_enabled=ai_search.enabled(), amenity_groups=FEATURE_GROUPS,
            amenities=FEATURES, account_role=role if account else None,
            account_name=account["name"] if account else None, today=date.today().isoformat(),
            unread_count=unread_count,
        ), {"Cache-Control": "no-store"}

    @app.get("/giris")
    def login_choice():
        return render_template("login_choice.html")

    @app.get("/healthz")
    def health():
        return jsonify(status="ok")

    @app.get("/api/listings")
    def listings():
        try:
            return jsonify(listings=results(request.args))
        except ValueError as error:
            return jsonify(error=str(error)), 400

    @app.get("/api/listings/<int:listing_id>/calendar")
    def listing_calendar(listing_id):
        if not 1 <= listing_id <= 2**63 - 1:
            abort(404)
        today = date.today()
        end = today + timedelta(days=180)
        with closing(connect(database)) as connection:
            if session.get("operator_id") is not None:
                owned_listing(connection, session["operator_id"], listing_id)
            listings = find_listings(connection, {}, listing_id=listing_id)
            if not listings:
                abort(404)
            nights = connection.execute(
                """SELECT night, price, available FROM listing_nights
                   WHERE listing_id = ? AND night >= ? AND night <= ? ORDER BY night""",
                (listing_id, today.isoformat(), end.isoformat()),
            )
            return jsonify(today=today.isoformat(), end=end.isoformat(), cleaning_fee=listings[0]["cleaning_fee"],
                           nights=[dict(night) for night in nights]), {
                "Cache-Control": "no-store",
            }

    @app.post("/api/ai-search")
    def ai_listings():
        payload = request.get_json(silent=True)
        message = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(message, str) or not 1 <= len(message.strip()) <= 800:
            return jsonify(error="1–800 karakter arasında bir konaklama isteği yaz."), 400
        try:
            filters, question = ai_search.extract_filters(
                message.strip(), record_usage=app.config.get("LLM_USAGE_RECORDER"),
            )
            if question:
                return jsonify(question=question)
            return jsonify(filters=filters, listings=rag.recommend(message.strip(), results(filters)))
        except ai_search.ModelUnavailable as error:
            return jsonify(error=str(error), reason=error.reason, retry_after=error.retry_after), 503
        except ValueError as error:
            return jsonify(question=str(error))

    @app.post("/api/reservation-quote")
    @app.post("/api/reservation-requests")
    def reservation():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="Talep bilgilerini JSON nesnesi olarak gönder."), 400
        try:
            with closing(connect(database)) as connection:
                if request.path.endswith("/reservation-quote"):
                    listing_id = payload.get("listing_id")
                    if session.get("operator_id") is not None and type(listing_id) is int and 1 <= listing_id <= 2**63 - 1:
                        owned_listing(connection, session["operator_id"], listing_id)
                    return jsonify(quoted_total=reservations.quote(connection, payload), reference=str(uuid4()))
                guest_id = session.get("guest_id")
                if not guest_id:
                    return jsonify(error="Talep göndermek için misafir hesabınla giriş yap."), 401
                if not valid_guest_token(request.headers.get("X-Guest-CSRF", "")):
                    return jsonify(error="Oturum doğrulanamadı. Sayfayı yenileyip tekrar dene."), 400
                reference, status, created = reservations.submit(connection, payload, guest_id)
                return jsonify(reference=reference, status=status,
                               thread_url=url_for("guest.reservation_thread", reference=reference)), 201 if created else 200
        except ValueError as error:
            return jsonify(error=str(error)), 400
        except LookupError as error:
            return jsonify(error=str(error)), 409

    return app
