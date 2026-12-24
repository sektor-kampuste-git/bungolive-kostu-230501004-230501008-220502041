import unittest
import json
from contextlib import closing
import re
from io import BytesIO
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from PIL import Image

from app import create_app
from amenities import FEATURES
from database import connect, write_transaction
from operator_panel import OVERLAP_REASON, monthly_activity
from test_reservations import register_guest


class OperatorPanelTests(unittest.TestCase):
    password = "test-only-password"

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "test.sqlite3"
        with patch.dict("os.environ", {"BUNGOLIVE_SESSION_KEY": "test-only-session-key", "RENDER": "false"}):
            self.app = create_app(self.database)
        self.client = self.app.test_client()
        self.guest_client = self.app.test_client()
        register_guest(self.guest_client, "test-misafir")
        for username, listing in (("test-operator", "1"), ("second-operator", "2")):
            result = self.app.test_cli_runner().invoke(
                args=["create-operator", username, listing],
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

    def cancellation_id(self, client, path):
        page = client.get(path).get_data(as_text=True)
        match = re.search(r'name="cancellation_id" value="([^"]+)"', page)
        self.assertIsNotNone(match, page)
        return match.group(1)

    def reservation(self, listing_id, *, guest_client=None, start=None, note=""):
        guest_client = guest_client or self.guest_client
        with guest_client.session_transaction() as session:
            headers = {"X-Guest-CSRF": session["guest_csrf"]}
        today = start or date.today()
        terms = {"listing_id": listing_id, "guests": 2, "check_in": today.isoformat(),
                 "check_out": (today + timedelta(days=1)).isoformat()}
        price = self.client.post("/api/reservation-quote", json=terms)
        self.assertEqual(price.status_code, 200)
        submitted = guest_client.post("/api/reservation-requests",
                                      json={**terms, **price.json, "confirmed": True, "message": note}, headers=headers)
        self.assertEqual(submitted.status_code, 201)
        return submitted.json["reference"], terms

    def test_login_and_ownership(self):
        own, _ = self.reservation(1)
        other, _ = self.reservation(2)
        self.assertEqual(self.client.get("/isletmeci/").status_code, 302)
        csrf = self.login()
        dashboard = self.client.get("/isletmeci/").get_data(as_text=True)
        self.assertIn("<h1>İlanlarım</h1>", dashboard)
        self.assertNotIn("Göl Kıyısı", dashboard)
        self.assertNotIn("Bekleyen talepler", dashboard)
        self.assertIn('aria-label="1 bekleyen talep"', dashboard)
        self.assertEqual(self.client.get("/").location, "/isletmeci/")
        self.assertEqual(self.client.get("/api/listings").status_code, 403)
        self.assertEqual(self.client.get("/api/listings/2/calendar").status_code, 404)
        dashboard = self.client.get("/isletmeci/?bolum=talepler").get_data(as_text=True)
        self.assertIn(own, dashboard)
        self.assertNotIn(other, dashboard)
        self.assertIn("Talep durumu dağılımı", dashboard)
        self.assertNotIn("Misafir yorumları", dashboard)
        reports = self.client.get("/isletmeci/?bolum=raporlar").get_data(as_text=True)
        self.assertIn("1 talep · %100", reports)
        self.assertIn("Misafir yorumları", reports)
        self.assertNotIn("Rezervasyon talepleri", reports)
        self.assertEqual(self.client.get(f"/isletmeci/talepler/{other}?karar=rejected").status_code, 404)
        self.assertEqual(self.client.post(f"/isletmeci/talepler/{other}", data={
            "csrf": csrf, "decision": "accepted",
        }).status_code, 404)

    def test_listing_message_survives_signup_and_is_shared_without_a_reservation(self):
        guest = self.app.test_client()
        entry = "/hesap/ilanlar/1/mesaj"
        login = guest.get(entry).location
        self.assertEqual(login, "/hesap/giris?devam=mesaj&ilan=1")
        register = "/hesap/kayit?devam=mesaj&ilan=1"
        self.assertIn(register.replace("&", "&amp;"), guest.get(login).get_data(as_text=True))
        with guest.session_transaction() as session:
            csrf = session["guest_csrf"]
        signup = guest.post(register, data={"csrf": csrf, "username": "new-inquirer", "display_name": "Deniz",
                                           "password": self.password, "confirmation": self.password})
        self.assertEqual(signup.location, entry)
        draft = guest.get(entry).get_data(as_text=True)
        self.assertIn("Orman Evi", draft)
        self.assertIn("cabin-1.webp", draft)
        self.assertNotIn("Rezervasyon özeti", draft)
        self.assertNotIn("Orman Evi", guest.get("/hesap/mesajlar").get_data(as_text=True))
        with guest.session_transaction() as session:
            csrf = session["guest_csrf"]
        payload = {"csrf": csrf, "message_id": str(uuid4()), "message": "Otopark var mı?"}
        self.assertEqual(guest.post(entry, data={**payload, "message": " "}).status_code, 400)
        sent = guest.post(entry, data=payload)
        self.assertEqual(sent.status_code, 303)
        thread = sent.location
        self.assertEqual(guest.post(entry, data=payload).location, thread)
        self.assertEqual(guest.get(entry).location, thread)
        self.assertEqual(guest.get(thread).get_data(as_text=True).count("Otopark var mı?"), 1)
        self.assertNotIn("Orman Evi", guest.get("/hesap/taleplerim").get_data(as_text=True))
        self.assertEqual(self.guest_client.get(thread).status_code, 404)

        host_thread = thread.replace("/hesap/", "/isletmeci/")
        self.login("second-operator")
        self.assertEqual(self.client.get(host_thread).status_code, 404)
        host_csrf = self.login()
        self.assertIn("Otopark var mı?", self.client.get("/isletmeci/mesajlar").get_data(as_text=True))
        response = self.client.post(host_thread, data={"csrf": host_csrf, "message_id": str(uuid4()),
                                                       "message": "Evet, evin önünde yer var."})
        self.assertEqual(response.status_code, 303)
        self.assertIn("Evet, evin önünde yer var.", guest.get("/hesap/mesajlar").get_data(as_text=True))

    def test_listing_message_reopens_existing_reservation_conversation(self):
        reference, _ = self.reservation(1)
        response = self.guest_client.get("/hesap/ilanlar/1/mesaj")
        self.assertEqual(response.location, f"/hesap/mesajlar/{reference}")

    def test_guest_counts_only_incoming_unread_messages_and_sees_host_name(self):
        reference, _ = self.reservation(1)
        csrf = self.login()
        self.assertEqual(self.client.post("/isletmeci/profil", data={"csrf": csrf, "display_name": "Orman Bungalovları"}).status_code, 303)
        thread_path = f"/mesajlar/{reference}"
        for text in ("İlk mesaj", "İkinci mesaj"):
            self.assertEqual(self.client.post("/isletmeci" + thread_path, data={
                "csrf": csrf, "message": text, "message_id": str(uuid4()),
            }).status_code, 303)
        self.assertIn('aria-label="2 okunmamış mesaj"', self.guest_client.get("/").get_data(as_text=True))
        self.assertIn('aria-label="2 okunmamış mesaj"', self.guest_client.get("/hesap/mesajlar").get_data(as_text=True))
        self.assertIn("<strong>Orman Bungalovları</strong>", self.guest_client.get("/hesap" + thread_path).get_data(as_text=True))
        self.assertNotIn('aria-label="2 okunmamış mesaj"', self.guest_client.get("/").get_data(as_text=True))

    def test_reviews_are_limited_to_completed_stays_and_grouped_by_owned_listing(self):
        reference, _ = self.reservation(1)
        path = f"/hesap/taleplerim/{reference}/yorum"
        with self.guest_client.session_transaction() as session:
            guest_csrf = session["guest_csrf"]
        data = {"csrf": guest_csrf, "review": "Sessiz ve rahat bir konaklamaydı."}
        self.assertEqual(self.guest_client.post(path, data=data).status_code, 409)
        self.login()
        with closing(connect(self.database)) as connection, write_transaction(connection):
            connection.execute("UPDATE reservation_requests SET status = 'accepted', check_in = ?, check_out = ? WHERE reference = ?",
                               ((date.today() - timedelta(days=1)).isoformat(), date.today().isoformat(), reference))
        self.assertEqual(self.guest_client.post(path, data=data).status_code, 303)
        self.assertEqual(self.guest_client.post(path, data={**data, "review": "İkinci yorum"}).status_code, 303)
        reports = self.client.get("/isletmeci/?bolum=yorumlar").get_data(as_text=True)
        self.assertLess(reports.index("Orman Evi"), reports.index(data["review"]))
        self.assertLess(reports.index(data["review"]), reports.index("Aylık ilan tercihleri"))
        self.assertNotIn("İkinci yorum", reports)
        self.login("second-operator")
        self.assertNotIn(data["review"], self.client.get("/isletmeci/?bolum=yorumlar").get_data(as_text=True))

    def test_manually_closed_checkout_cannot_be_selected_for_a_quote(self):
        _, terms = self.reservation(1)
        csrf = self.login()
        endpoint = "/isletmeci/ilanlar/1/takvim"
        values = {"csrf": csrf, "night": terms["check_out"], "price": "4800"}
        self.assertEqual(self.client.post(endpoint, data={**values, "available": "0"}).status_code, 303)
        calendar = self.guest_client.get("/api/listings/1/calendar").json
        self.assertEqual(calendar["cleaning_fee"], 400)
        self.assertEqual(calendar["nights"][1]["available"], 0)
        self.assertEqual(self.guest_client.post("/api/reservation-quote", json=terms).status_code, 409)
        self.assertEqual(self.client.post(endpoint, data={**values, "available": "1"}).status_code, 303)
        self.assertEqual(self.guest_client.post("/api/reservation-quote", json=terms).status_code, 200)

    def test_operator_display_name_is_used_in_header_and_logs_out(self):
        csrf = self.login()
        self.assertIn("Hoş geldin, test-operator", self.client.get("/isletmeci/").get_data(as_text=True))
        updated = self.client.post("/isletmeci/profil", data={"csrf": csrf, "display_name": "Orman Evleri"})
        self.assertEqual(updated.status_code, 303)
        for path in ("/isletmeci/", "/"):
            self.assertIn("Hoş geldin, Orman Evleri", self.client.get(path, follow_redirects=True).get_data(as_text=True))
        self.assertEqual(self.client.post("/isletmeci/cikis").status_code, 400)
        self.assertEqual(self.client.post("/isletmeci/cikis", data={"csrf": csrf}).headers["Location"], "/")
        self.assertIn('href="/giris">Giriş yap</a>', self.client.get("/").get_data(as_text=True))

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
        second_guest = self.app.test_client()
        second_csrf = register_guest(second_guest, "ikinci-misafir")["X-Guest-CSRF"]
        overlapping, _ = self.reservation(1, guest_client=second_guest)
        adjacent, _ = self.reservation(1, guest_client=second_guest, start=date.today() + timedelta(days=1))
        cancel = second_guest.post(f"/hesap/mesajlar/{overlapping}/iptal", data={
            "csrf": second_csrf, "action": "request", "reason": "Seyahat planım değişti.",
        })
        self.assertEqual(cancel.status_code, 303)
        csrf = self.login()
        endpoint = f"/isletmeci/talepler/{reference}"
        self.assertEqual(self.client.post(endpoint, data={"decision": "accepted"}).status_code, 400)
        self.assertIn("Kabulü onayla", self.client.get(endpoint + "?karar=accepted").get_data(as_text=True))
        outcome = self.client.post(endpoint, data={"csrf": csrf, "decision": "accepted"}, follow_redirects=True)
        self.assertIn("Kabul edildi", outcome.get_data(as_text=True))
        self.assertEqual(self.client.post("/api/reservation-quote", json=terms).status_code, 409)
        second = self.client.post(f"/isletmeci/talepler/{overlapping}",
                                  data={"csrf": csrf, "decision": "accepted"}, follow_redirects=True)
        self.assertEqual(second.status_code, 409)
        self.assertIn("daha önce yanıtlandı", second.get_data(as_text=True))
        self.assertIn(reference, self.guest_client.get("/hesap/taleplerim?durum=accepted").get_data(as_text=True))
        self.assertIn(OVERLAP_REASON, second_guest.get("/hesap/taleplerim?durum=rejected").get_data(as_text=True))
        self.assertIn("iptal isteği kapandı", second_guest.get(f"/hesap/mesajlar/{overlapping}").get_data(as_text=True))
        self.assertIn(adjacent, second_guest.get("/hesap/taleplerim?durum=pending").get_data(as_text=True))

    def test_rejection_does_not_close_nights(self):
        reference, terms = self.reservation(1)
        csrf = self.login()
        endpoint = f"/isletmeci/talepler/{reference}"
        data = {"csrf": csrf, "decision": "rejected"}
        self.assertIn('name="reason"', self.client.get(endpoint + "?karar=rejected").get_data(as_text=True))
        for reason in ("", "  ", "a" * 301):
            invalid = self.client.post(endpoint, data={**data, "reason": reason})
            self.assertEqual(invalid.status_code, 400)
        self.assertIn(reference, self.guest_client.get("/hesap/taleplerim?durum=pending").get_data(as_text=True))
        reason = "Bu tarihlerde bakım çalışması var."
        result = self.client.post(endpoint, data={**data, "reason": reason}, follow_redirects=True)
        self.assertIn("Reddedildi", result.get_data(as_text=True))
        self.assertIn(reason, self.guest_client.get("/hesap/taleplerim?durum=rejected").get_data(as_text=True))
        other_guest = self.app.test_client()
        register_guest(other_guest, "diger-misafir")
        self.assertNotIn(reason, other_guest.get("/hesap/taleplerim").get_data(as_text=True))
        self.assertEqual(self.client.post("/api/reservation-quote", json=terms).status_code, 200)

    def test_pending_guest_cancellation_requires_host_approval(self):
        reference, terms = self.reservation(1)
        guest_thread = f"/hesap/mesajlar/{reference}"
        host_thread = f"/isletmeci/mesajlar/{reference}"
        with self.guest_client.session_transaction() as session:
            guest_csrf = session["guest_csrf"]
        data = {"csrf": guest_csrf, "action": "request", "reason": " "}
        self.assertEqual(self.guest_client.post(guest_thread + "/iptal", data=data).status_code, 400)
        self.assertIn("Rezervasyonu iptal et", self.guest_client.get("/hesap/mesajlar").get_data(as_text=True))
        reason = "Seyahat tarihi değişti."
        for _ in range(2):
            self.assertEqual(self.guest_client.post(guest_thread + "/iptal", data={**data, "reason": reason}).status_code, 303)
        guest_page = self.guest_client.get(guest_thread).get_data(as_text=True)
        self.assertIn("ev sahibine iletildi", guest_page)
        self.assertIn("Onay bekliyor", guest_page)
        self.assertEqual(guest_page.count("Misafir iptal isteği gönderdi"), 1)

        host_csrf = self.login()
        host_inbox = self.client.get("/isletmeci/mesajlar").get_data(as_text=True)
        self.assertIn("İptal isteği", host_inbox)
        self.assertIn(reason, self.client.get(host_thread).get_data(as_text=True))
        cancellation_id = self.cancellation_id(self.client, host_thread)
        decision = {"action": "approved", "cancellation_id": cancellation_id}
        self.assertEqual(self.guest_client.post(guest_thread + "/iptal", data={**decision, "csrf": guest_csrf}).status_code, 403)
        self.assertEqual(self.client.post(f"/isletmeci/talepler/{reference}", data={
            "csrf": host_csrf, "decision": "accepted",
        }).status_code, 409)
        self.assertEqual(self.client.post(host_thread + "/iptal", data={**decision, "csrf": host_csrf}).status_code, 303)
        for client, path in ((self.guest_client, guest_thread), (self.client, host_thread)):
            self.assertIn("İptal onaylandı. Rezervasyon iptal edildi.", client.get(path).get_data(as_text=True))
        self.assertEqual(self.client.post("/api/reservation-quote", json=terms).status_code, 200)
        self.assertNotEqual(self.reservation(1)[0], reference)

    def test_host_cancellation_can_be_rejected_and_releases_nights_only_after_guest_approval(self):
        reference, terms = self.reservation(1)
        guest_thread = f"/hesap/mesajlar/{reference}"
        host_thread = f"/isletmeci/mesajlar/{reference}"
        host_csrf = self.login()
        self.assertEqual(self.client.post(f"/isletmeci/talepler/{reference}", data={
            "csrf": host_csrf, "decision": "accepted",
        }).status_code, 303)
        self.assertNotIn("Rezervasyonu iptal et", self.guest_client.get("/hesap/mesajlar").get_data(as_text=True))
        self.assertIn("Rezervasyonu iptal et", self.guest_client.get(guest_thread).get_data(as_text=True))
        host_request = {"csrf": host_csrf, "action": "request", "reason": "İlanda bakım gerekiyor."}
        self.assertEqual(self.client.post(host_thread + "/iptal", data=host_request).status_code, 303)

        with self.guest_client.session_transaction() as session:
            guest_csrf = session["guest_csrf"]
        first_id = self.cancellation_id(self.guest_client, guest_thread)
        self.assertEqual(self.client.post("/api/reservation-quote", json=terms).status_code, 409)
        self.assertEqual(self.guest_client.post(guest_thread + "/iptal", data={
            "csrf": guest_csrf, "action": "rejected", "cancellation_id": first_id,
        }).status_code, 303)
        self.assertIn("İptal isteği reddedildi", self.client.get(host_thread).get_data(as_text=True))
        self.assertEqual(self.client.post("/api/reservation-quote", json=terms).status_code, 409)

        self.assertEqual(self.client.post(host_thread + "/iptal", data=host_request).status_code, 303)
        next_id = self.cancellation_id(self.guest_client, guest_thread)
        self.assertNotEqual(first_id, next_id)
        other = self.app.test_client()
        other_csrf = register_guest(other, "diger-misafir")["X-Guest-CSRF"]
        approval = {"action": "approved", "cancellation_id": next_id}
        self.assertEqual(other.post(guest_thread + "/iptal", data={**approval, "csrf": other_csrf}).status_code, 404)
        self.assertEqual(self.guest_client.post(guest_thread + "/iptal", data={
            **approval, "csrf": guest_csrf, "cancellation_id": first_id,
        }).status_code, 409)
        self.assertEqual(self.guest_client.post(guest_thread + "/iptal", data={**approval, "csrf": guest_csrf}).status_code, 303)
        self.assertEqual(self.client.post("/api/reservation-quote", json=terms).status_code, 200)
        page = self.guest_client.get(guest_thread).get_data(as_text=True)
        self.assertIn("Talep kabul edildi", page)
        self.assertIn("İptal onaylandı. Rezervasyon iptal edildi.", page)

    def test_reservation_conversation_is_shared_only_by_its_participants(self):
        note = "Geç saatte giriş yapabilir miyiz?"
        reference, _ = self.reservation(1, note=note)
        outside, _ = self.reservation(2)
        guest_thread = f"/hesap/mesajlar/{reference}"
        host_thread = f"/isletmeci/mesajlar/{reference}"
        host_csrf = self.login()
        inbox = self.client.get("/isletmeci/mesajlar").get_data(as_text=True)
        self.assertIn(host_thread, inbox)
        self.assertIn('<strong class="inbox-request-title">Rezervasyon İsteği</strong>', inbox)
        self.assertIn('class="inbox-back home-link" href="/isletmeci/"', inbox)
        self.assertNotIn(outside, inbox)
        self.assertIn(guest_thread, self.guest_client.get("/hesap/mesajlar").get_data(as_text=True))
        self.assertIn(note, self.client.get(host_thread).get_data(as_text=True))

        reply = "Giriş saatini beraber planlayabiliriz."
        message = {"csrf": host_csrf, "message_id": str(uuid4()), "message": reply}
        self.assertEqual(self.client.post(f"/isletmeci/mesajlar/{outside}", data=message).status_code, 404)
        self.assertEqual(self.client.post(host_thread, data={**message, "csrf": ""}).status_code, 400)
        for _ in range(2):
            self.assertEqual(self.client.post(host_thread, data=message).status_code, 303)
        self.assertEqual(self.guest_client.get(guest_thread).get_data(as_text=True).count(reply), 1)
        self.assertEqual(self.client.post(host_thread, data={**message, "message": "farklı içerik"}).status_code, 400)
        other_guest = self.app.test_client()
        other_headers = register_guest(other_guest, "diger-misafir")
        self.assertEqual(other_guest.get(guest_thread).status_code, 404)
        self.assertEqual(other_guest.post(guest_thread, data={
            **message, "csrf": other_headers["X-Guest-CSRF"],
        }).status_code, 404)
        with self.guest_client.session_transaction() as session:
            guest_csrf = session["guest_csrf"]
        self.assertEqual(self.guest_client.post(guest_thread, data={
            "csrf": guest_csrf, "message_id": str(uuid4()), "message": "Saat 22.00'de varabiliriz.",
        }).status_code, 303)
        self.assertIn("Saat 22.00", self.client.get(host_thread).get_data(as_text=True))
        reason = "Gece girişini bu tarihte karşılayamıyoruz."
        result = self.client.post(f"/isletmeci/talepler/{reference}", data={
            "csrf": host_csrf, "decision": "rejected", "reason": reason,
        })
        self.assertEqual(result.headers["Location"], host_thread)
        for client, path in ((self.client, host_thread), (self.guest_client, guest_thread)):
            html = client.get(path).get_data(as_text=True)
            self.assertIn('<strong>Rezervasyon İsteği</strong>', html)
            self.assertEqual('href="/">Ana sayfaya dön</a>' in html, client is self.guest_client)
            self.assertIn("images/cabin-1.webp", html)
            self.assertIn("images/cabin-1-interior.webp", html)
            self.assertLess(html.index(note), html.index(reply))
            self.assertLess(html.index(reply), html.index(reason))
            self.assertIn("Talep reddedildi", html)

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
        public = self.app.test_client()
        calendar = public.get("/api/listings/1/calendar")
        self.assertEqual(calendar.status_code, 200)
        self.assertEqual(calendar.json["nights"][0], {"night": terms["check_in"], "price": 7250, "available": 1})
        self.assertEqual(public.post("/api/listings/1/calendar", json={"price": 1}).status_code, 405)
        self.assertEqual(public.get("/api/listings/999/calendar").status_code, 404)

        changed = self.client.post(f"/isletmeci/talepler/{reference}",
                                   data={"csrf": csrf, "decision": "accepted"}, follow_redirects=True)
        self.assertEqual(changed.status_code, 409)
        self.assertIn("Fiyat değişti", changed.get_data(as_text=True))
        rejected = self.client.post(f"/isletmeci/talepler/{reference}", data={
            "csrf": csrf, "decision": "rejected", "reason": "Gecelik fiyat güncellendi.",
        })
        self.assertEqual(rejected.status_code, 303)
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
        self.assertIn("İlan kaydedildi", response.get_data(as_text=True))
        self.assertEqual(self.client.get("/isletmeci/yonetim").status_code, 403)
        public = self.app.test_client()
        listings = public.get("/api/listings?pets_allowed=1").json["listings"]
        item = next(entry for entry in listings if entry["id"] == 1)
        self.assertEqual((item["name"], item["area"], item["description"]),
                         (update["name"], update["area"], update["description"]))
        self.assertIsNone(item["private_pool"])
        self.assertEqual(item["heated_pool"], 0)
        self.assertEqual((item["wifi"], item["barbecue"]), (0, 1))
        matched = public.get("/api/listings?barbecue=1&pets_allowed=1").json["listings"]
        self.assertEqual({entry["id"] for entry in matched}, {1, 3})
        self.assertNotIn(1, {entry["id"] for entry in public.get("/api/listings?wifi=1").json["listings"]})
        self.assertEqual((item["capacity"], item["nightly_price"]), (2, 4800))
        self.assertEqual(public.get("/api/listings?heated_pool=1").json["listings"], [])

    def test_new_listing_requires_admin_approval_and_owner_can_edit_published_gallery(self):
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
        public = self.app.test_client()
        edit = created.location
        draft = self.client.get(edit).get_data(as_text=True)
        preview = re.search(r'src="(/isletmeci/ilanlar/fotograflar/([0-9a-f-]+))"', draft)
        self.assertIsNotNone(preview)
        self.assertEqual(self.client.get(preview.group(1)).mimetype, "image/webp")
        self.assertEqual(public.get(f"/ilan-fotograflari/{preview.group(2)}.webp").status_code, 404)
        self.assertEqual(public.get("/api/listings/5/calendar").status_code, 404)
        self.assertNotIn(5, {item["id"] for item in public.get("/api/listings").json["listings"]})
        today = date.today()
        quote = {"listing_id": 5, "guests": 3, "check_in": today.isoformat(),
                 "check_out": (today + timedelta(days=1)).isoformat()}
        self.assertEqual(public.post("/api/reservation-quote", json=quote).status_code, 409)

        admin = self.app.test_cli_runner().invoke(args=["create-admin", "test-admin"],
                                                 input=f"{self.password}\n{self.password}\n")
        self.assertEqual(admin.exit_code, 0, admin.output)
        admin_csrf = self.login("test-admin")
        queue = self.client.get("/isletmeci/yonetim").get_data(as_text=True)
        review_path = re.search(r'action="(/isletmeci/yonetim/[0-9a-f-]+)"', queue).group(1)
        self.assertEqual(self.client.post(review_path, data={"csrf": admin_csrf, "decision": "rejected"}).status_code, 303)
        self.assertEqual(public.get("/api/listings/5/calendar").status_code, 404)

        csrf = self.login()
        data.update(csrf=csrf, description="Göl kenarındaki güncel ilan açıklaması.")
        self.assertEqual(self.client.get(preview.group(1)).mimetype, "image/webp")
        self.assertEqual(self.client.post(edit, data=data).status_code, 303)
        self.assertIn(data["description"], self.client.get(edit).get_data(as_text=True))
        self.assertEqual(public.post("/api/reservation-quote", json=quote).status_code, 409)
        admin_csrf = self.login("test-admin")
        queue = self.client.get("/isletmeci/yonetim").get_data(as_text=True)
        new_review_path = re.search(r'action="(/isletmeci/yonetim/[0-9a-f-]+)"', queue).group(1)
        self.assertNotEqual(review_path, new_review_path)
        self.assertEqual(self.client.post(new_review_path, data={"csrf": admin_csrf, "decision": "approved"}).status_code, 303)

        def listing_photos():
            item = next(item for item in public.get("/api/listings?lake_view=1").json["listings"] if item["id"] == 5)
            self.assertEqual(item["description"], data["description"])
            return item["photos"]

        first = listing_photos()[0]
        self.assertEqual(public.get(first).mimetype, "image/webp")
        self.assertEqual(public.post("/api/reservation-quote", json=quote).json["quoted_total"], 3200)
        first_id = first.rsplit("/", 1)[1].removesuffix(".webp")
        picture = BytesIO()
        Image.new("RGB", (8, 8), "red").save(picture, "PNG")
        picture.seek(0)
        data["csrf"] = self.login()
        response = self.client.post(edit, data={**data, "photos": (picture, "cover.png"),
                                               "photo_original": json.dumps([first_id]),
                                               "photo_order": json.dumps(["new:0", first_id])})
        self.assertEqual(response.status_code, 303)
        ordered = listing_photos()
        with Image.open(BytesIO(public.get(ordered[0]).data)) as cover:
            self.assertGreater(cover.getpixel((0, 0))[0], 230)
        self.assertEqual(public.get(first).status_code, 404)
        ids = [url.rsplit("/", 1)[1].removesuffix(".webp") for url in ordered]
        self.assertEqual(self.client.post(edit, data={**data, "photo_original": json.dumps(ids), "photo_order": "[]"}).status_code, 303)
        self.assertEqual(listing_photos(), [])
        outside_csrf = self.login("second-operator")
        self.assertEqual(self.client.post(edit, data={**data, "csrf": outside_csrf}).status_code, 404)
