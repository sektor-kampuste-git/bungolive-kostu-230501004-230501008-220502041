"""Review presentation and unread state for guests and listing owners."""

from database import write_transaction
from reservation_threads import ISTANBUL, as_datetime, timestamp


def reviews_for(connection, *, listing_id=None, operator_id=None):
    if (listing_id is None) == (operator_id is None):
        raise ValueError("Select one review scope.")
    scope = "r.listing_id = ?" if operator_id is None else """EXISTS (
        SELECT 1 FROM operator_listings o WHERE o.listing_id = r.listing_id AND o.operator_id = ?
    )"""
    rows = connection.execute(
        f"""SELECT r.listing_id, v.reference, v.body, v.created_at, COALESCE(g.display_name, 'Misafir') AS author,
                   reply.body AS reply_body, COALESCE(o.display_name, o.username) AS reply_author
            FROM stay_reviews v JOIN reservation_requests r ON r.reference = v.reference
            JOIN guest_reservations gr ON gr.reference = r.reference JOIN guests g ON g.id = gr.guest_id
            LEFT JOIN stay_review_replies reply ON reply.reference = v.reference
            LEFT JOIN operators o ON o.id = reply.operator_id
            WHERE {scope} ORDER BY v.created_at DESC, v.reference""",
        (listing_id if operator_id is None else operator_id,),
    )
    return [{**dict(row), "date": as_datetime(row["created_at"]).astimezone(ISTANBUL).date()} for row in rows]


def has_unread_reviews(connection, operator_id):
    return bool(connection.execute(
        """SELECT 1 FROM stay_reviews v JOIN reservation_requests r ON r.reference = v.reference
           JOIN operator_listings o ON o.listing_id = r.listing_id
           WHERE o.operator_id = ? AND NOT EXISTS (
               SELECT 1 FROM operator_review_reads seen WHERE seen.operator_id = o.operator_id AND seen.reference = v.reference
           ) LIMIT 1""", (operator_id,),
    ).fetchone())


def mark_reviews_read(connection, operator_id, reviews):
    if reviews:
        with write_transaction(connection):
            connection.executemany(
                "INSERT INTO operator_review_reads (operator_id, reference) VALUES (?, ?) ON CONFLICT DO NOTHING",
                [(operator_id, review["reference"]) for review in reviews],
            )


def has_unread_review_replies(connection, guest_id):
    return bool(connection.execute(
        """SELECT 1 FROM stay_review_replies reply JOIN guest_reservations g ON g.reference = reply.reference
           JOIN reservation_requests r ON r.reference = reply.reference
           WHERE g.guest_id = ? AND r.status = 'accepted' AND reply.guest_read_at IS NULL
           AND NOT EXISTS (SELECT 1 FROM reservation_cancellations c
                           WHERE c.reference = reply.reference AND c.status = 'approved') LIMIT 1""", (guest_id,),
    ).fetchone())


def mark_review_replies_read(connection, guest_id, reservations):
    pending = [(timestamp(), item["reference"], guest_id) for item in reservations
               if item["reply_body"] and item["reply_read_at"] is None]
    if pending:
        with write_transaction(connection):
            connection.executemany(
                """UPDATE stay_review_replies SET guest_read_at = ?
                   WHERE reference = ? AND guest_read_at IS NULL
                     AND EXISTS (SELECT 1 FROM guest_reservations g
                                 WHERE g.reference = stay_review_replies.reference AND g.guest_id = ?)""",
                pending,
            )
