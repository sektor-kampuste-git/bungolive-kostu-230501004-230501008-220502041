import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from app import create_app
from database import connect


def register_guest(client, username):
    client.get("/hesap/kayit")
    with client.session_transaction() as session:
        token = session["guest_csrf"]
    password = "local-test-password"
    response = client.post("/hesap/kayit", data={
        "username": username, "password": password, "confirmation": password, "csrf": token,
    })
    if response.status_code != 303:
        raise AssertionError("Could not register the test guest")
    with client.session_transaction() as session:
        return {"X-Guest-CSRF": session["guest_csrf"]}


class ReservationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "bungolive.sqlite3"
        self.app = create_app(self.database, demo_limit=4)
        operator = self.app.test_cli_runner().invoke(
            args=["create-operator", "test-host", "1"],
            input="local-test-password\nlocal-test-password\n",
        )
        self.assertEqual(operator.exit_code, 0, operator.output)
        self.client = self.app.test_client()
        self.headers = register_guest(self.client, "test-misafir")
        today = date.today()
        self.terms = {
            "listing_id": 1,
            "check_in": today.isoformat(),
            "check_out": (today + timedelta(days=1)).isoformat(),
            "guests": 2,
        }

    def confirmed_request(self):
        response = self.client.post("/api/reservation-quote", json=self.terms)
        self.assertEqual(response.status_code, 200)
        return {**self.terms, **response.json, "confirmed": True}

    def test_confirmation_and_retry_create_one_pending_request(self):
        payload = self.confirmed_request()
        endpoint = "/api/reservation-requests"
        self.assertEqual(self.client.post(endpoint, json={**payload, "confirmed": 1}, headers=self.headers).status_code, 400)
        created = self.client.post(endpoint, json=payload, headers=self.headers)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json, {
            "reference": payload["reference"], "status": "pending",
            "thread_url": f"/hesap/mesajlar/{payload['reference']}",
        })
        retry = self.client.post(endpoint, json=payload, headers=self.headers)
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json, created.json)
        duplicate = self.client.post(endpoint, json=self.confirmed_request(), headers=self.headers)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(duplicate.json, created.json)
        self.assertEqual(self.client.post(endpoint, json={**payload, "guests": 1}, headers=self.headers).status_code, 409)
        with closing(connect(self.database)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM reservation_requests").fetchone()[0], 1)

    def test_changed_price_or_availability_rejects_creation(self):
        payload = self.confirmed_request()
        for update in ("price = price + 100", "available = 0"):
            with self.subTest(update=update), closing(connect(self.database)) as connection, connection:
                connection.execute(
                    f"UPDATE listing_nights SET {update} WHERE listing_id = ? AND night = ?",
                    (payload["listing_id"], payload["check_in"]),
                )
            response = self.client.post("/api/reservation-requests", json=payload, headers=self.headers)
            self.assertEqual(response.status_code, 409)
        with closing(connect(self.database)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM reservation_requests").fetchone()[0], 0)

    def test_price_quote_rejects_invalid_capacity_dates_and_listing(self):
        for change, status in (
            ({"guests": 3}, 409),
            ({"check_out": self.terms["check_in"]}, 400),
            ({"listing_id": 999}, 409),
        ):
            with self.subTest(change=change):
                response = self.client.post("/api/reservation-quote", json={**self.terms, **change})
                self.assertEqual(response.status_code, status)

    def test_unassigned_listing_can_be_priced_without_opening_a_request(self):
        terms = {**self.terms, "listing_id": 2}
        listings = self.client.get("/api/listings").json["listings"]
        self.assertFalse(next(item for item in listings if item["id"] == 2)["requestable"])
        quote = self.client.post("/api/reservation-quote", json=terms)
        self.assertEqual(quote.status_code, 200)
        response = self.client.post(
            "/api/reservation-requests", json={**terms, **quote.json, "confirmed": True}, headers=self.headers,
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("rezervasyon talebi almıyor", response.json["error"])

    def test_only_authenticated_owner_can_submit_and_track_request(self):
        payload = self.confirmed_request()
        endpoint = "/api/reservation-requests"
        other = self.app.test_client()
        self.assertEqual(other.post(endpoint, json=payload).status_code, 401)
        self.assertEqual(self.client.post(endpoint, json=payload).status_code, 400)
        self.assertEqual(self.client.post(endpoint, json=payload, headers=self.headers).status_code, 201)
        self.assertIn(payload["reference"], self.client.get("/hesap/taleplerim").get_data(as_text=True))
        pending = self.client.get("/hesap/taleplerim?durum=pending").get_data(as_text=True)
        self.assertIn(payload["reference"], pending)
        self.assertIn('durum=pending" aria-current="page"', pending)
        accepted = self.client.get("/hesap/taleplerim?durum=accepted").get_data(as_text=True)
        self.assertNotIn(payload["reference"], accepted)
        self.assertIn("Bu durumda bir konaklama talebin yok.", accepted)
        other_headers = register_guest(other, "ikinci-misafir")
        self.assertEqual(other.post(endpoint, json=payload, headers=other_headers).status_code, 409)
        self.assertNotIn(payload["reference"], other.get("/hesap/taleplerim?durum=pending").get_data(as_text=True))

    def test_login_and_registration_can_return_to_the_reservation(self):
        for route, username in (("giris", "test-misafir"), ("kayit", "yeni-misafir")):
            with self.subTest(route=route):
                client = self.app.test_client()
                path = f"/hesap/{route}?devam=rezervasyon"
                html = client.get(path).get_data(as_text=True)
                other_route = "kayit" if route == "giris" else "giris"
                self.assertIn(f"/hesap/{other_route}?devam=rezervasyon", html)
                with client.session_transaction() as session:
                    token = session["guest_csrf"]
                password = "local-test-password"
                response = client.post(path, data={
                    "csrf": token, "username": username, "password": password, "confirmation": password,
                })
                self.assertEqual(response.status_code, 303)
                self.assertEqual(response.headers["Location"], "/?devam=rezervasyon")

    def test_home_registration_welcomes_guest_and_logout_restores_account_menu(self):
        client = self.app.test_client()
        home = client.get("/").get_data(as_text=True)
        self.assertIn('href="/giris">Giriş yap</a>', home)
        self.assertNotIn('data-unread-url="/hesap/mesajlar/okunmamis"', home)
        roles = client.get("/giris").get_data(as_text=True)
        self.assertIn('href="/hesap/giris?devam=anasayfa"', roles)
        self.assertIn('href="/isletmeci/giris"', roles)
        self.assertIn('href="/hesap/kayit?devam=anasayfa"', client.get("/hesap/giris?devam=anasayfa").get_data(as_text=True))
        path = "/hesap/kayit?devam=anasayfa"
        client.get(path)
        with client.session_transaction() as session:
            csrf = session["guest_csrf"]
        password = "local-test-password"
        data = {"csrf": csrf, "username": "beyza-demo", "password": password, "confirmation": password}
        self.assertEqual(client.post(path, data={**data, "display_name": "   "}).status_code, 400)
        response = client.post(path, data={**data, "display_name": "  Beyza   Bayrak  "})
        self.assertEqual(response.headers["Location"], "/")
        self.assertIn("Hoş geldin, Beyza Bayrak", client.get("/").get_data(as_text=True))
        signed_in = client.get("/").get_data(as_text=True)
        self.assertIn('href="/hesap/seyahatlerim"', signed_in)
        self.assertIn('data-unread-url="/hesap/seyahatlerim/okunmamis"', signed_in)
        self.assertEqual(signed_in.count('href="/hesap/mesajlar" data-unread-url="/hesap/mesajlar/okunmamis"'), 1)
        with client.session_transaction() as session:
            csrf = session["guest_csrf"]
        profile = {"csrf": csrf, "display_name": "Beyza", "city": "Sakarya", "email": "beyza@example.test",
                   "bio": "Doğa yürüyüşlerini severim."}
        self.assertEqual(client.post("/hesap/profil", data={**profile, "email": "geçersiz"}).status_code, 400)
        saved = client.post("/hesap/profil", data=profile, follow_redirects=True).get_data(as_text=True)
        for value in ("Profilin kaydedildi.", profile["city"], profile["email"], profile["bio"]):
            self.assertIn(value, saved)
        self.assertNotIn(profile["email"], client.get("/").get_data(as_text=True))
        self.assertEqual(client.post("/hesap/cikis").status_code, 400)
        self.assertEqual(client.post("/hesap/cikis", data={"csrf": csrf}).headers["Location"], "/")
        self.assertIn('href="/giris">Giriş yap</a>', client.get("/").get_data(as_text=True))
