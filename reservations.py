from datetime import date
from uuid import UUID

from database import write_transaction
from search import find_listings


def quote(connection, payload):
    listing_id = payload.get("listing_id")
    guests = payload.get("guests")
    if type(listing_id) is not int or not 1 <= listing_id <= 2**63 - 1:
        raise ValueError("Geçerli bir ilan seç.")
    if type(guests) is not int or not 1 <= guests <= 30:
        raise ValueError("Kişi sayısı 1 ile 30 arasında olmalı.")
    if not all(isinstance(payload.get(key), str) and payload[key] for key in ("check_in", "check_out")):
        raise ValueError("Giriş ve çıkış tarihlerini belirt.")
    try:
        for key in ("check_in", "check_out"):
            if date.fromisoformat(payload[key]).isoformat() != payload[key]:
                raise ValueError
    except ValueError:
        raise ValueError("Tarihleri YYYY-AA-GG biçiminde belirt.") from None
    filters = {key: payload[key] for key in ("check_in", "check_out", "guests")}
    matches = find_listings(connection, filters, listing_id=listing_id)
    if not matches or matches[0]["total_price"] is None:
        raise LookupError("Bu tarihler ve kişi sayısı için fiyat veya müsaitlik bulunamadı.")
    return matches[0]["total_price"]


def submit(connection, payload, guest_id):
    if payload.get("confirmed") is not True:
        raise ValueError("Demo talebini göndermek için onay ver.")
    expected = payload.get("quoted_total")
    if type(expected) is not int or not 0 <= expected <= 2**63 - 1:
        raise ValueError("Talebi göndermeden önce toplam fiyatı hesapla.")
    try:
        reference = str(UUID(str(payload.get("reference")), version=None))
    except ValueError:
        raise ValueError("Geçerli bir talep referansı gerekli.") from None

    terms = tuple(payload.get(key) for key in ("listing_id", "check_in", "check_out", "guests"))
    if (type(terms[0]) is not int or type(terms[3]) is not int
            or not all(isinstance(value, str) for value in terms[1:3])):
        raise ValueError("Talep bilgileri geçersiz.")
    with write_transaction(connection):
        existing = connection.execute(
            """SELECT r.listing_id, r.check_in, r.check_out, r.guests, r.quoted_total, r.status, g.guest_id
               FROM reservation_requests r LEFT JOIN guest_reservations g ON g.reference = r.reference
               WHERE r.reference = ?""",
            (reference,),
        ).fetchone()
        if existing:
            if existing["guest_id"] != guest_id or tuple(dict(existing).values())[:5] != (*terms, expected):
                raise LookupError("Bu talep referansı farklı bilgilerle kullanıldı.")
            return reference, existing["status"], False
        total = quote(connection, payload)
        if total != expected:
            raise LookupError("Fiyat değişti. Güncel toplamı yeniden hesaplayıp onayla.")
        connection.execute(
            """INSERT INTO reservation_requests
               (reference, listing_id, check_in, check_out, guests, quoted_total)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (reference, *terms, total),
        )
        connection.execute("INSERT INTO guest_reservations VALUES (?, ?)", (reference, guest_id))
        return reference, "pending", True
