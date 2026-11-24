import unittest
import re
from io import BytesIO
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image

from app import create_app
from amenities import FEATURES
from operator_panel import monthly_activity
from test_reservations import register_guest


class OperatorPanelTests(unittest.TestCase):
    password = "test-only-password"

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        with patch.dict("os.environ", {"BUNGOLIVE_SESSION_KEY": "test-only-session-key", "RENDER": "false"}):
            self.app = create_app(Path(directory.name) / "test.sqlite3")
        self.client = self.app.test_client()
        self.guest_client = self.app.test_client()
        self.guest_headers = register_guest(self.guest_client, "test-misafir")
        result = self.app.test_cli_runner().invoke(
            args=["create-operator", "test-operator", "1"],
            input=f"{self.password}\n{self.password}\n",
        )
        self.assertEqual(result.exit_code, 0, result.output)

    def login(self, username="test-operator"):
        self.client.get("/isletmeci/giris")
        with self.client.session_transaction() as session:
            csrf = session["operator_csrf"]
        result = self.client.post("/isletmeci/giris", data={
            "csrf": csrf, "username": username, "password": self.password,
        })
        self.assertEqual(result.status_code, 303)
        with self.client.session_transaction() as session:
            return session["operator_csrf"]

    def reservation(self, listing_id):
        today = date.today()
        terms = {"listing_id": listing_id, "guests": 2, "check_in": today.isoformat(),
                 "check_out": (today + timedelta(days=1)).isoformat()}
        price = self.client.post("/api/reservation-quote", json=terms)
        self.assertEqual(price.status_code, 200)
        submitted = self.guest_client.post("/api/reservation-requests",
                                          json={**terms, **price.json, "confirmed": True}, headers=self.guest_headers)
        self.assertEqual(submitted.status_code, 201)
        return submitted.json["reference"], terms

    def test_login_and_ownership(self):
        own, _ = self.reservation(1)
        other, _ = self.reservation(2)
        self.assertEqual(self.client.get("/isletmeci/").status_code, 302)
        csrf = self.login()
        dashboard = self.client.get("/isletmeci/").get_data(as_text=True)
        self.assertIn(own, dashboard)
        self.assertNotIn(other, dashboard)
        self.assertIn("1 talep · %100", dashboard)
        self.assertIn("Misafir yorumları", dashboard)
        self.assertEqual(self.client.post(f"/isletmeci/talepler/{other}", data={
            "csrf": csrf, "decision": "accepted",
        }).status_code, 404)

    def test_monthly_activity_uses_istanbul_time_and_request_share(self):
        listings = [{"id": 1, "name": "Orman Evi"}, {"id": 2, "name": "Göl Kıyısı"}]
        requests = [
            {"listing_id": 1, "created_at": "2026-04-30 21:00:00", "status": "pending"},
            {"listing_id": 1, "created_at": "2026-05-15 12:00:00+00", "status": "accepted"},
            {"listing_id": 2, "created_at": "2026-05-30 12:00:00", "status": "rejected"},
            {"listing_id": 2, "created_at": "2026-05-31 21:00:00", "status": "pending"},
        ]
        total, rows, statuses = monthly_activity(listings, requests, "2026-05")
        self.assertEqual(total, 3)
        self.assertEqual([(row["count"], row["share"]) for row in rows], [(2, 66.7), (1, 33.3)])
        self.assertEqual(statuses, {"pending": 1, "accepted": 1, "rejected": 1})
        self.assertEqual(monthly_activity(listings, requests, "2026-04")[0], 0)

    def test_acceptance_requires_csrf_and_closes_overlapping_nights(self):
        reference, terms = self.reservation(1)
        overlapping, _ = self.reservation(1)
        csrf = self.login()
        endpoint = f"/isletmeci/talepler/{reference}"
        self.assertEqual(self.client.post(endpoint, data={"decision": "accepted"}).status_code, 400)
        outcome = self.client.post(endpoint, data={"csrf": csrf, "decision": "accepted"}, follow_redirects=True)
        self.assertIn("Kabul edildi", outcome.get_data(as_text=True))
        self.assertEqual(self.client.post("/api/reservation-quote", json=terms).status_code, 409)
        second = self.client.post(f"/isletmeci/talepler/{overlapping}",
                                  data={"csrf": csrf, "decision": "accepted"}, follow_redirects=True)
        self.assertIn("artık müsait değil", second.get_data(as_text=True))

    def test_rejection_does_not_close_nights(self):
        reference, terms = self.reservation(1)
        csrf = self.login()
        result = self.client.post(f"/isletmeci/talepler/{reference}",
                                  data={"csrf": csrf, "decision": "rejected"}, follow_redirects=True)
        self.assertIn("Reddedildi", result.get_data(as_text=True))
        self.assertEqual(self.client.post("/api/reservation-quote", json=terms).status_code, 200)

    def test_calendar_changes_quotes_and_protects_owned_and_reserved_nights(self):
        reference, terms = self.reservation(1)
        csrf = self.login()
        endpoint = "/isletmeci/ilanlar/1/takvim"
        other = "/isletmeci/ilanlar/2/takvim"
        update = {"csrf": csrf, "night": terms["check_in"], "price": "7250", "available": "1"}

        self.assertIn("Orman Evi takvimi", self.client.get(endpoint).get_data(as_text=True))
        self.assertEqual(self.client.get(other).status_code, 404)
        self.assertEqual(self.client.post(other, data=update).status_code, 404)
        self.assertEqual(self.client.post(endpoint, data={**update, "price": "-1"}).status_code, 400)
        self.assertEqual(self.client.post(endpoint, data=update).status_code, 303)
        self.assertEqual(self.client.post("/api/reservation-quote", json=terms).json["quoted_total"], 7650)

        changed = self.client.post(f"/isletmeci/talepler/{reference}",
                                   data={"csrf": csrf, "decision": "accepted"}, follow_redirects=True)
        self.assertIn("Fiyat değişti", changed.get_data(as_text=True))
        current, _ = self.reservation(1)
        self.client.post(f"/isletmeci/talepler/{current}", data={"csrf": csrf, "decision": "accepted"})
        blocked = self.client.post(endpoint, data=update)
        self.assertEqual(blocked.status_code, 400)
        self.assertIn("tekrar açılamaz", blocked.get_data(as_text=True))
        self.assertEqual(self.client.post("/api/reservation-quote", json=terms).status_code, 409)
        next_night = self.client.post(endpoint, data={**update, "night": terms["check_out"]})
        self.assertEqual(next_night.status_code, 303)

    def test_listing_edit_is_owned_and_updates_public_filters(self):
        csrf = self.login()
        endpoint = "/isletmeci/ilanlar/1/icerik"
        update = {**dict.fromkeys(FEATURES, "unknown"), "csrf": csrf, "name": "Orman Evi Demo", "area": "Sapanca",
                  "description": "Ağaçların arasında demo konaklama.",
                  "heated_pool": "0", "pets_allowed": "1", "wifi": "0", "barbecue": "1"}
        self.assertEqual(self.client.get(endpoint).status_code, 200)
        self.assertEqual(self.client.get("/isletmeci/ilanlar/2/icerik").status_code, 404)
        self.assertEqual(self.client.post("/isletmeci/ilanlar/2/icerik", data=update).status_code, 404)
        self.assertEqual(self.client.post(endpoint, data={**update, "name": ""}).status_code, 400)
        self.assertEqual(self.client.post(endpoint, data={**update, "csrf": ""}).status_code, 400)
        response = self.client.post(endpoint, data=update, follow_redirects=True)
        self.assertIn("incelemeye gönderildi", response.get_data(as_text=True))
        self.assertEqual(self.client.post(endpoint, data=update).status_code, 409)
        self.assertEqual(self.client.get("/isletmeci/yonetim").status_code, 403)
        old_item = next(item for item in self.client.get("/api/listings?heated_pool=1").json["listings"]
                        if item["id"] == 1)
        self.assertEqual(old_item["name"], "Orman Evi")
        self.assertEqual(old_item["wifi"], 1)
        self.assertIsNone(old_item["barbecue"])

        admin = self.app.test_cli_runner().invoke(
            args=["create-admin", "test-admin"], input=f"{self.password}\n{self.password}\n"
        )
        self.assertEqual(admin.exit_code, 0, admin.output)
        for decision in ("rejected", "approved"):
            admin_csrf = self.login("test-admin")
            queue = self.client.get("/isletmeci/yonetim").get_data(as_text=True)
            self.assertIn(update["name"], queue)
            action = re.search(r'action="(/isletmeci/yonetim/[0-9a-f-]+)"', queue).group(1)
            self.assertEqual(self.client.post(action, data={"decision": decision}).status_code, 400)
            self.assertEqual(self.client.post(action, data={"csrf": admin_csrf, "decision": decision}).status_code, 303)
            self.assertEqual(self.client.post(action, data={"csrf": admin_csrf, "decision": decision}).status_code, 409)
            if decision == "rejected":
                self.assertEqual(self.client.get("/api/listings?heated_pool=1").json["listings"][0]["name"], "Orman Evi")
                self.assertEqual(self.client.post(endpoint, data={**update, "csrf": self.login()}).status_code, 303)
        listings = self.client.get("/api/listings?pets_allowed=1").json["listings"]
        item = next(entry for entry in listings if entry["id"] == 1)
        self.assertEqual((item["name"], item["area"], item["description"]),
                         (update["name"], update["area"], update["description"]))
        self.assertIsNone(item["private_pool"])
        self.assertEqual(item["heated_pool"], 0)
        self.assertEqual((item["wifi"], item["barbecue"]), (0, 1))
        matched = self.client.get("/api/listings?barbecue=1&pets_allowed=1").json["listings"]
        self.assertEqual({entry["id"] for entry in matched}, {1, 3})
        self.assertNotIn(1, {entry["id"] for entry in self.client.get("/api/listings?wifi=1").json["listings"]})
        self.assertEqual((item["capacity"], item["nightly_price"]), (2, 4800))
        self.assertEqual(self.client.get("/api/listings?heated_pool=1").json["listings"], [])

    def test_new_listing_and_photo_require_approval(self):
        csrf = self.login()
        endpoint = "/isletmeci/ilanlar/yeni"
        self.assertEqual(self.client.get(endpoint).status_code, 200)
        data = {**dict.fromkeys(FEATURES, "unknown"), "csrf": csrf, "name": "Yeni Göl Evi",
                "area": "Sapanca", "description": "Göl kenarında demo evi.", "capacity": "3",
                "nightly_price": "3100", "cleaning_fee": "100", "lake_view": "1"}
        invalid = self.client.post(endpoint, data={**data, "photos": (BytesIO(b"<svg/>"), "fake.png")})
        self.assertEqual(invalid.status_code, 400)
        picture = BytesIO()
        Image.new("RGB", (8, 8), "green").save(picture, "PNG")
        picture.seek(0)
        created = self.client.post(endpoint, data={**data, "photos": (picture, "example.png")})
        self.assertEqual(created.status_code, 303)
        dashboard = self.client.get("/isletmeci/").get_data(as_text=True)
        preview = re.search(r'src="(/isletmeci/ilanlar/fotograflar/[0-9a-f-]+)"', dashboard).group(1)
        self.assertEqual(self.client.get(preview).mimetype, "image/webp")
        self.assertEqual(self.app.test_client().get(preview).status_code, 302)
        self.assertEqual({item["id"] for item in self.client.get("/api/listings").json["listings"]}, {1, 2, 3, 4})
        today = date.today()
        quote = {"listing_id": 5, "guests": 3, "check_in": today.isoformat(),
                 "check_out": (today + timedelta(days=1)).isoformat()}
        self.assertEqual(self.client.post("/api/reservation-quote", json=quote).status_code, 409)
        admin = self.app.test_cli_runner().invoke(args=["create-admin", "test-admin"],
                                                input=f"{self.password}\n{self.password}\n")
        self.assertEqual(admin.exit_code, 0, admin.output)
        admin_csrf = self.login("test-admin")
        queue = self.client.get("/isletmeci/yonetim").get_data(as_text=True)
        self.assertIn("Yeni Göl Evi", queue)
        private = re.search(r'src="(/isletmeci/yonetim/fotograflar/([0-9a-f-]+))"', queue)
        public = f"/ilan-fotograflari/{private.group(2)}.webp"
        self.assertEqual(self.client.get(private.group(1)).mimetype, "image/webp")
        self.assertEqual(self.client.get(public).status_code, 404)
        action = re.search(r'action="(/isletmeci/yonetim/[0-9a-f-]+)"', queue).group(1)
        self.assertEqual(self.client.post(action, data={"csrf": admin_csrf, "decision": "approved"}).status_code, 303)
        item = next(item for item in self.client.get("/api/listings?lake_view=1").json["listings"] if item["id"] == 5)
        self.assertEqual(item["photos"], [public])
        self.assertEqual(self.client.get(public).mimetype, "image/webp")
        self.assertEqual(self.client.post("/api/reservation-quote", json=quote).json["quoted_total"], 3200)
        self.login()
        self.assertEqual(self.client.get(private.group(1)).status_code, 403)
