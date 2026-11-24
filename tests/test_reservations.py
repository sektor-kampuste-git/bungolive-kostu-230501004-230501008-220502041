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
        self.app = create_app(self.database)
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
        self.assertEqual(created.json, {"reference": payload["reference"], "status": "pending"})
        retry = self.client.post(endpoint, json=payload, headers=self.headers)
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json, created.json)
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

    def test_only_authenticated_owner_can_submit_and_track_request(self):
        payload = self.confirmed_request()
        endpoint = "/api/reservation-requests"
        other = self.app.test_client()
        self.assertEqual(other.post(endpoint, json=payload).status_code, 401)
        self.assertEqual(self.client.post(endpoint, json=payload).status_code, 400)
        self.assertEqual(self.client.post(endpoint, json=payload, headers=self.headers).status_code, 201)
        self.assertIn(payload["reference"], self.client.get("/hesap/taleplerim").get_data(as_text=True))
        other_headers = register_guest(other, "ikinci-misafir")
        self.assertEqual(other.post(endpoint, json=payload, headers=other_headers).status_code, 409)
        self.assertNotIn(payload["reference"], other.get("/hesap/taleplerim").get_data(as_text=True))
