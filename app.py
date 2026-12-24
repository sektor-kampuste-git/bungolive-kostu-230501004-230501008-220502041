import os
from contextlib import closing
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

from dotenv import load_dotenv
from flask import Flask, Response, abort, jsonify, render_template, request, session, url_for

import ai_search
import reservations
import rag
from amenities import FEATURES, FEATURE_GROUPS
from database import connect, initialize, is_postgres
from guest_accounts import register_guest_accounts, valid_guest_token
from listing_photos import published_photo_ids
from operator_panel import register_operator_panel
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

    def results(filters):
        with closing(connect(database)) as connection:
            listings = find_listings(connection, filters)
            for listing in listings:
                listing["photos"] = [
                    url_for("listing_photo", photo_id=photo_id)
                    for photo_id in published_photo_ids(connection, listing["id"])
                ]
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
        return Response(bytes(photo["image"]), mimetype="image/webp",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"})

    @app.get("/")
    def index():
        return render_template("index.html", ai_enabled=ai_search.enabled(),
                               amenity_groups=FEATURE_GROUPS, amenities=FEATURES)

    @app.get("/healthz")
    def health():
        return jsonify(status="ok")

    @app.get("/api/listings")
    def listings():
        try:
            return jsonify(listings=results(request.args))
        except ValueError as error:
            return jsonify(error=str(error)), 400

    @app.post("/api/ai-search")
    def ai_listings():
        payload = request.get_json(silent=True)
        message = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(message, str) or not 1 <= len(message.strip()) <= 800:
            return jsonify(error="1–800 karakter arasında bir konaklama isteği yaz."), 400
        try:
            filters, question = ai_search.extract_filters(message.strip())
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
                    return jsonify(quoted_total=reservations.quote(connection, payload), reference=str(uuid4()))
                guest_id = session.get("guest_id")
                if not guest_id:
                    return jsonify(error="Talep göndermek için misafir hesabınla giriş yap."), 401
                if not valid_guest_token(request.headers.get("X-Guest-CSRF", "")):
                    return jsonify(error="Oturum doğrulanamadı. Sayfayı yenileyip tekrar dene."), 400
                reference, status, created = reservations.submit(connection, payload, guest_id)
                return jsonify(reference=reference, status=status), 201 if created else 200
        except ValueError as error:
            return jsonify(error=str(error)), 400
        except LookupError as error:
            return jsonify(error=str(error)), 409

    return app
