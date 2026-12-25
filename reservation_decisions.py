"""Business rules for accepting or rejecting reservation requests."""

from database import write_transaction
from reservation_threads import owned_reservation, timestamp
from reservations import quote

MAX_REJECTION_REASON = 300
OVERLAP_REASON = "Seçtiğin tarihler başka bir konaklama için ayrıldı."


def record_rejections(connection, requests, reason, decided_at):
    """Record reasons and close pending cancellations for already rejected requests."""
    if not requests:
        return
    connection.executemany(
        "INSERT INTO reservation_decisions (reference, rejection_reason, decided_at) VALUES (?, ?, ?)",
        [(row["reference"], reason, decided_at) for row in requests],
    )
    connection.executemany(
        "UPDATE reservation_cancellations SET status = 'closed', decided_at = ? WHERE reference = ? AND status = 'pending'",
        [(decided_at, row["reference"]) for row in requests],
    )


def decide(connection, operator_id, reference, decision, rejection_reason=""):
    """Apply a host decision and reserve accepted dates in one transaction."""
    with write_transaction(connection):
        reservation = owned_reservation(connection, reference, operator_id=operator_id)
        if reservation["status"] == decision:
            return
        if reservation["status"] != "pending":
            raise LookupError("Bu talep daha önce yanıtlandı.")
        if reservation["cancellation_status"] == "pending":
            raise LookupError("Rezervasyonu yanıtlamadan önce açık iptal isteğini değerlendir.")
        if decision == "rejected" and (not 1 <= len(rejection_reason) <= MAX_REJECTION_REASON or "\x00" in rejection_reason):
            raise ValueError(f"Misafire görünecek ret nedenini yaz (en fazla {MAX_REJECTION_REASON} karakter).")
        if decision == "accepted":
            try:
                current_price = quote(connection, dict(reservation))
            except (LookupError, ValueError):
                raise LookupError("Konaklama bu tarihlerde artık müsait değil. Talebi bir neden belirterek reddedebilirsin.") from None
            if current_price != reservation["quoted_total"]:
                raise LookupError("Fiyat değişti. Misafire nedeni bildirerek bu talebi reddet. Misafir güncel fiyatla yeni talep gönderebilir.")
            connection.execute(
                "UPDATE listing_nights SET available = 0 WHERE listing_id = ? AND night >= ? AND night < ?",
                (reservation["listing_id"], reservation["check_in"], reservation["check_out"]),
            )
        connection.execute("UPDATE reservation_requests SET status = ? WHERE reference = ?", (decision, reference))
        decided_at = timestamp()
        connection.execute(
            "INSERT INTO reservation_decisions (reference, rejection_reason, decided_at) VALUES (?, ?, ?)",
            (reference, rejection_reason if decision == "rejected" else None, decided_at),
        )
        if decision == "accepted":
            overlaps = connection.execute(
                """UPDATE reservation_requests SET status = 'rejected'
                   WHERE listing_id = ? AND status = 'pending' AND check_in < ? AND check_out >= ?
                     AND NOT EXISTS (SELECT 1 FROM reservation_cancellations c
                                     WHERE c.reference = reservation_requests.reference AND c.status = 'approved')
                   RETURNING reference""",
                (reservation["listing_id"], reservation["check_out"], reservation["check_in"]),
            ).fetchall()
            record_rejections(connection, overlaps, OVERLAP_REASON, decided_at)
