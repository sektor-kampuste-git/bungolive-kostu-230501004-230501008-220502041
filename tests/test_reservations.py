import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from app import create_app
from database import connect


class ReservationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "bungolive.sqlite3"
        self.client = create_app(self.database).test_client()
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
        self.assertEqual(self.client.post(endpoint, json={**payload, "confirmed": 1}).status_code, 400)
        created = self.client.post(endpoint, json=payload)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json, {"reference": payload["reference"], "status": "pending"})
        retry = self.client.post(endpoint, json=payload)
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json, created.json)
        self.assertEqual(self.client.post(endpoint, json={**payload, "guests": 1}).status_code, 409)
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
            response = self.client.post("/api/reservation-requests", json=payload)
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
