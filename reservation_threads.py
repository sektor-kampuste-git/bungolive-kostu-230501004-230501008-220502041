from datetime import UTC, datetime
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from flask import abort, render_template, session

from database import write_transaction
from listing_photos import listing_gallery


STATUSES = {"pending": "Onay bekliyor", "accepted": "Kabul edildi", "rejected": "Reddedildi", "cancelled": "İptal edildi"}
MESSAGE_LIMIT = 800
ISTANBUL = ZoneInfo("Europe/Istanbul")


def timestamp():
    return datetime.now(UTC).isoformat(timespec="microseconds")


def reservations_for(connection, *, guest_id=None, operator_id=None, reference=None):
    if guest_id is not None:
        owner_join = ""
        owner_where = "gr.guest_id = ?"
        parameters = [guest_id]
    elif operator_id is not None:
        owner_join = "JOIN operator_listings o ON o.listing_id = r.listing_id"
        owner_where = "o.operator_id = ?"
        parameters = [operator_id]
    else:
        raise ValueError("Reservation participant required")
    if reference is not None:
        owner_where += " AND r.reference = ?"
        parameters.append(reference)
    return connection.execute(
        f"""SELECT r.reference, r.listing_id, r.check_in, r.check_out, r.guests, r.quoted_total, r.created_at,
                   r.status AS booking_status,
                   CASE WHEN active_cancel.status = 'approved' THEN 'cancelled' ELSE r.status END AS status,
                   l.name, l.source, gr.guest_id, g.username, gr.guest_read_through,
                   COALESCE(host.display_name, host.username) AS host_name, d.rejection_reason, d.decided_at,
                   review.body AS stay_review,
                   reply.body AS reply_body, reply.guest_read_at AS reply_read_at,
                   COALESCE(reply_owner.display_name, reply_owner.username) AS reply_author,
                   latest.sent_at AS last_message_at, latest.body AS latest_message,
                   active_cancel.id AS cancellation_id, active_cancel.status AS cancellation_status,
                   active_cancel.requester AS cancellation_requester, active_cancel.reason AS cancellation_reason,
                   last_cancel.requested_at AS last_cancel_requested_at, last_cancel.decided_at AS last_cancel_decided_at,
                   last_cancel.status AS last_cancel_status
            FROM reservation_requests r
            JOIN listings l ON l.id = r.listing_id
            LEFT JOIN operator_listings assignment ON assignment.listing_id = r.listing_id
            LEFT JOIN operators host ON host.id = assignment.operator_id
            LEFT JOIN guest_reservations gr ON gr.reference = r.reference
            LEFT JOIN stay_reviews review ON review.reference = r.reference
            LEFT JOIN stay_review_replies reply ON reply.reference = r.reference
            LEFT JOIN operators reply_owner ON reply_owner.id = reply.operator_id
            LEFT JOIN guests g ON g.id = gr.guest_id
            LEFT JOIN reservation_decisions d ON d.reference = r.reference
            LEFT JOIN reservation_cancellations active_cancel ON active_cancel.reference = r.reference
                AND active_cancel.status IN ('pending', 'approved')
            LEFT JOIN reservation_cancellations last_cancel ON last_cancel.id = (
                SELECT c.id FROM reservation_cancellations c WHERE c.reference = r.reference
                ORDER BY COALESCE(c.decided_at, c.requested_at) DESC, c.id DESC LIMIT 1
            )
            LEFT JOIN reservation_messages latest ON latest.reference = r.reference AND latest.id = (
                SELECT m.id FROM reservation_messages m WHERE m.reference = r.reference
                ORDER BY m.sent_at DESC, m.id DESC LIMIT 1
            )
            {owner_join}
            WHERE {owner_where}
            ORDER BY r.created_at DESC, r.reference""",
        parameters,
    )


def owned_reservation(connection, reference, **owner):
    item = reservations_for(connection, reference=reference, **owner).fetchone()
    if item is None:
        abort(404)
    return item


def message_text(value, *, required=True):
    if not isinstance(value, str):
        raise ValueError("Mesaj metin olmalı.")
    value = value.strip()
    if (required and not value) or len(value) > MESSAGE_LIMIT or "\x00" in value:
        raise ValueError(f"Mesaj 1–{MESSAGE_LIMIT} karakter olmalı.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Mesaj geçersiz karakter içeriyor.") from None
    return value


def save_message(connection, reference, sender, content, message_id=None, *, inquiry=False):
    content = message_text(content)
    if message_id is None:
        message_id = str(uuid4())
    else:
        try:
            message_id = str(UUID(message_id))
        except ValueError:
            raise ValueError("Mesaj doğrulanamadı. Sayfayı yenileyip tekrar dene.") from None
    table = "listing_inquiry_messages" if inquiry else "reservation_messages"
    previous = connection.execute(
        f"SELECT sender, body FROM {table} WHERE reference = ? AND id = ?",
        (reference, message_id),
    ).fetchone()
    if previous:
        if previous["body"] != content or previous["sender"] != sender:
            raise ValueError("Bu mesaj zaten gönderildi. Yeni bir mesaj yazmak için sayfayı yenile.")
        return
    connection.execute(
        f"INSERT INTO {table} (reference, id, sender, body, sent_at) VALUES (?, ?, ?, ?, ?)",
        (reference, message_id, sender, content, timestamp()),
    )


def as_datetime(value):
    value = datetime.fromisoformat(value)
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def guest_unread_messages(connection, guest_id):
    return {(row["kind"], row["reference"]): row["total"] for row in connection.execute(
        """SELECT 'reservation' AS kind, gr.reference, COUNT(*) AS total
           FROM guest_reservations gr JOIN reservation_messages m ON m.reference = gr.reference
           WHERE gr.guest_id = ? AND m.sender = 'host'
             AND (gr.guest_read_through IS NULL OR m.sent_at > gr.guest_read_through)
           GROUP BY gr.reference
           UNION ALL
           SELECT 'inquiry', i.reference, COUNT(*)
           FROM listing_inquiries i JOIN listing_inquiry_messages m ON m.reference = i.reference
           WHERE i.guest_id = ? AND m.sender = 'host'
             AND (i.guest_read_through IS NULL OR m.sent_at > i.guest_read_through)
           GROUP BY i.reference""", (guest_id, guest_id),
    )}


def mark_guest_messages_read(connection, item, messages, *, inquiry=False):
    latest = max((message["sent_at"] for message in messages if message["sender"] == "host"), default=None)
    previous = item["guest_read_through"]
    if latest is None or previous is not None and previous >= latest:
        return
    table = "listing_inquiries" if inquiry else "guest_reservations"
    with write_transaction(connection):
        connection.execute(
            f"""UPDATE {table} SET guest_read_through = ? WHERE reference = ? AND guest_id = ?
                AND (guest_read_through IS NULL OR guest_read_through < ?)""",
            (latest, item["reference"], item["guest_id"], latest),
        )


def has_unread_operator_messages(connection, operator_id):
    """Check guest messages and private moderation notices for one operator."""
    row = connection.execute(
        """SELECT EXISTS (
               SELECT 1 FROM operator_listings o JOIN reservation_requests r ON r.listing_id = o.listing_id
               JOIN reservation_messages m ON m.reference = r.reference AND m.sender = 'guest'
               LEFT JOIN operator_message_reads seen ON seen.operator_id = o.operator_id
                   AND seen.kind = 'reservation' AND seen.reference = r.reference
               WHERE o.operator_id = ? AND (seen.read_through IS NULL OR m.sent_at > seen.read_through)
               UNION ALL
               SELECT 1 FROM listing_inquiries i JOIN listing_inquiry_messages m ON m.reference = i.reference
               LEFT JOIN operator_message_reads seen ON seen.operator_id = i.operator_id
                   AND seen.kind = 'inquiry' AND seen.reference = i.reference
               WHERE i.operator_id = ? AND m.sender = 'guest' AND (seen.read_through IS NULL OR m.sent_at > seen.read_through)
               UNION ALL
               SELECT 1 FROM listing_edit_requests m
               LEFT JOIN operator_message_reads seen ON seen.operator_id = m.operator_id
                   AND seen.kind = 'moderation' AND seen.reference = m.id
               WHERE m.operator_id = ? AND seen.reference IS NULL
           ) AS unread""", (operator_id, operator_id, operator_id),
    ).fetchone()
    return bool(row["unread"])


def mark_operator_message_read(connection, operator_id, kind, reference, latest):
    """Record only the newest inbound message included in the displayed thread."""
    if latest is None:
        return
    with write_transaction(connection):
        connection.execute(
            """INSERT INTO operator_message_reads (operator_id, kind, reference, read_through)
               VALUES (?, ?, ?, ?)
               ON CONFLICT (operator_id, kind, reference) DO UPDATE SET read_through = excluded.read_through
               WHERE operator_message_reads.read_through < excluded.read_through""",
            (operator_id, kind, reference, latest),
        )


def mark_operator_thread_read(connection, operator_id, kind, reference, messages):
    latest = max((message["sent_at"] for message in messages if message["sender"] == "guest"), default=None)
    mark_operator_message_read(connection, operator_id, kind, reference, latest)


def render_inbox(connection, rows, *, host=False, inquiries=(), unread=None, edit_requests=()):
    items = []
    covers = {}
    for row in [*rows, *inquiries]:
        item = dict(row)
        listing_id = item["listing_id"]
        if listing_id not in covers:
            photos = listing_gallery(connection, listing_id, item["source"])
            covers[listing_id] = photos[0] if photos else None
        item["cover"] = covers[listing_id]
        item["unread_count"] = (unread or {}).get(("inquiry" if item.get("inquiry") else "reservation", item["reference"]), 0)
        if item.get("inquiry"):
            item["activity_date"] = as_datetime(item["last_message_at"]).astimezone(ISTANBUL)
            item["preview"] = item["latest_message"]
            items.append(item)
            continue
        activity = {"request": as_datetime(item["created_at"])}
        if item["decided_at"]:
            activity["decision"] = as_datetime(item["decided_at"])
        if item["last_message_at"]:
            activity["message"] = as_datetime(item["last_message_at"])
        if item["last_cancel_requested_at"]:
            activity["cancellation"] = as_datetime(item["last_cancel_decided_at"] or item["last_cancel_requested_at"])
        latest = max(activity, key=activity.get)
        item["activity_date"] = activity[latest].astimezone(ISTANBUL)
        item["preview"] = item["latest_message"] if latest == "message" else STATUSES[item["status"]]
        if latest == "cancellation":
            item["preview"] = {
                "pending": "İptal isteği gönderildi",
                "approved": "Rezervasyon iptal edildi",
                "rejected": "İptal isteği reddedildi",
                "closed": "İptal isteği kapatıldı",
            }[item["last_cancel_status"]]
        items.append(item)
    for message in edit_requests:
        items.append({
            "moderation": True, "reference": message["id"], "name": message["name"],
            "admin_name": message["admin_name"], "preview": message["body"],
            "activity_date": as_datetime(message["sent_at"]).astimezone(ISTANBUL),
        })
    items.sort(key=lambda item: item["activity_date"], reverse=True)
    return render_template("reservation_inbox.html", items=items, statuses=STATUSES, host=host)


def render_thread(connection, item, *, host=False, **form):
    events = [{"type": "request", "date": as_datetime(item["created_at"])}]
    if item["booking_status"] != "pending":
        events.append({
            "type": "decision", "date": as_datetime(item["decided_at"] or item["created_at"]),
            "undated": not item["decided_at"],
        })
    messages = connection.execute(
        """SELECT sender, body, sent_at FROM reservation_messages
           WHERE reference = ? ORDER BY sent_at, id""", (item["reference"],),
    ).fetchall()
    if host:
        mark_operator_thread_read(connection, session["operator_id"], "reservation", item["reference"], messages)
    elif item["guest_id"]:
        mark_guest_messages_read(connection, item, messages)
    for message in messages:
        events.append({
            "type": "message", "date": as_datetime(message["sent_at"]),
            "body": message["body"], "sender": message["sender"],
        })
    for cancellation in connection.execute(
        """SELECT requester, reason, status, requested_at, decided_at FROM reservation_cancellations
           WHERE reference = ? ORDER BY requested_at, id""", (item["reference"],),
    ):
        events.append({
            "type": "cancellation_request", "date": as_datetime(cancellation["requested_at"]),
            "sender": cancellation["requester"], "body": cancellation["reason"],
        })
        if cancellation["decided_at"]:
            events.append({
                "type": "cancellation_decision", "date": as_datetime(cancellation["decided_at"]),
                "status": cancellation["status"],
            })
    events.sort(key=lambda event: event["date"])
    for event in events:
        event["local_date"] = event["date"].astimezone(ISTANBUL)
    return render_template(
        "reservation_thread.html", item=item, events=events, host=host, statuses=STATUSES,
        photos=listing_gallery(connection, item["listing_id"], item["source"]),
        message_limit=MESSAGE_LIMIT, message_id=uuid4(), **form,
    )
