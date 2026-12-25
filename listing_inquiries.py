from uuid import uuid4

from flask import abort, redirect, render_template, request, url_for

from database import write_transaction
from listing_photos import listing_gallery
from reservation_threads import (
    ISTANBUL, MESSAGE_LIMIT, as_datetime, mark_guest_messages_read, mark_operator_thread_read, save_message,
)


def inquiries_for(connection, owner_id, *, host=False, reference=None):
    owner = "i.operator_id" if host else "i.guest_id"
    condition = f"{owner} = ?"
    params = [owner_id]
    if reference is not None:
        condition += " AND i.reference = ?"
        params.append(reference)
    return connection.execute(
        f"""SELECT i.*, l.name, l.source, g.username, 1 AS inquiry,
                   COALESCE(o.display_name, o.username) AS host_name,
                   latest.sent_at AS last_message_at, latest.body AS latest_message
            FROM listing_inquiries i JOIN listings l ON l.id = i.listing_id
            JOIN guests g ON g.id = i.guest_id
            JOIN operators o ON o.id = i.operator_id
            JOIN listing_inquiry_messages latest ON latest.reference = i.reference AND latest.id = (
                SELECT m.id FROM listing_inquiry_messages m WHERE m.reference = i.reference
                ORDER BY m.sent_at DESC, m.id DESC LIMIT 1
            )
            WHERE {condition}""", params,
    )


def render_inquiry(connection, item, action, *, host=False, error=None, draft=""):
    events = []
    if item["reference"]:
        messages = connection.execute(
            """SELECT sender, body, sent_at FROM listing_inquiry_messages
               WHERE reference = ? ORDER BY sent_at, id""", (item["reference"],),
        ).fetchall()
        if host:
            mark_operator_thread_read(connection, item["operator_id"], "inquiry", item["reference"], messages)
        else:
            mark_guest_messages_read(connection, item, messages, inquiry=True)
        for message in messages:
            date = as_datetime(message["sent_at"])
            events.append({"type": "message", "date": date, "local_date": date.astimezone(ISTANBUL),
                           "sender": message["sender"], "body": message["body"]})
    return render_template(
        "reservation_thread.html", item=item, events=events, host=host, inquiry=True, message_action=action,
        photos=listing_gallery(connection, item["listing_id"], item["source"]),
        message_limit=MESSAGE_LIMIT, message_id=uuid4(), message_error=error, draft=draft,
    )


def inquiry_thread(connection, reference, owner_id, *, host=False):
    endpoint = "operator.inquiry" if host else "guest.inquiry"
    action = url_for(endpoint, reference=reference)
    item = inquiries_for(connection, owner_id, host=host, reference=reference).fetchone()
    if item is None:
        abort(404)
    if request.method == "POST":
        content = request.form.get("message", "")
        try:
            with write_transaction(connection):
                save_message(connection, reference, "host" if host else "guest", content,
                             request.form.get("message_id", ""), inquiry=True)
        except ValueError as problem:
            return render_inquiry(connection, item, action, host=host, error=str(problem), draft=content[:MESSAGE_LIMIT]), 400
        return redirect(action, code=303)
    return render_inquiry(connection, item, action, host=host)


def listing_recipient(connection, listing_id):
    if not 1 <= listing_id <= 2**63 - 1:
        abort(404)
    item = connection.execute(
        """SELECT l.id AS listing_id, l.name, l.source, o.operator_id
           FROM listings l LEFT JOIN operator_listings o ON o.listing_id = l.id
           WHERE l.id = ? AND NOT EXISTS (SELECT 1 FROM unpublished_listings u WHERE u.listing_id = l.id)
             AND NOT EXISTS (SELECT 1 FROM archived_listings a WHERE a.listing_id = l.id)""",
        (listing_id,),
    ).fetchone()
    if item is None:
        abort(404)
    if item["operator_id"] is None:
        abort(409, "Bu ilan şu anda mesaj almıyor.")
    return dict(item)


def existing_thread(connection, listing_id, guest_id, operator_id):
    inquiry = connection.execute(
        """SELECT reference FROM listing_inquiries
           WHERE listing_id = ? AND guest_id = ? AND operator_id = ?""", (listing_id, guest_id, operator_id),
    ).fetchone()
    if inquiry:
        return url_for("guest.inquiry", reference=inquiry["reference"])
    reservation = connection.execute(
        """SELECT r.reference FROM reservation_requests r JOIN guest_reservations g ON g.reference = r.reference
           WHERE r.listing_id = ? AND g.guest_id = ? ORDER BY r.created_at DESC, r.reference LIMIT 1""",
        (listing_id, guest_id),
    ).fetchone()
    return url_for("guest.reservation_thread", reference=reservation["reference"]) if reservation else None


def start_inquiry(connection, listing_id, guest_id):
    item = listing_recipient(connection, listing_id)
    item.update(guest_id=guest_id, reference=None)
    action = url_for("guest.listing_message", listing_id=listing_id)
    if request.method == "GET":
        destination = existing_thread(connection, listing_id, guest_id, item["operator_id"])
        return redirect(destination) if destination else render_inquiry(connection, item, action)

    content = request.form.get("message", "")
    try:
        with write_transaction(connection):
            recipient = listing_recipient(connection, listing_id)
            parameters = (listing_id, guest_id, recipient["operator_id"])
            existing = connection.execute(
                """SELECT reference FROM listing_inquiries
                   WHERE listing_id = ? AND guest_id = ? AND operator_id = ?""", parameters,
            ).fetchone()
            reference = existing["reference"] if existing else str(uuid4())
            if existing is None:
                connection.execute(
                    "INSERT INTO listing_inquiries (reference, listing_id, guest_id, operator_id) VALUES (?, ?, ?, ?)",
                    (reference, *parameters),
                )
            save_message(connection, reference, "guest", content, request.form.get("message_id", ""), inquiry=True)
    except ValueError as problem:
        return render_inquiry(connection, item, action, error=str(problem), draft=content[:MESSAGE_LIMIT]), 400
    return redirect(url_for("guest.inquiry", reference=reference), code=303)
