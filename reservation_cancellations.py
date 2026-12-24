from contextlib import closing
from datetime import date
from uuid import uuid4

from flask import abort, redirect, request, url_for

from database import connect, write_transaction
from reservation_threads import owned_reservation, render_thread, timestamp


REASON_LIMIT = 300


def request_cancellation(connection, item, actor, reason):
    if item["guest_id"] is None or item["status"] not in ("pending", "accepted"):
        raise LookupError("Bu rezervasyon için iptal isteği açılamıyor.")
    if not 1 <= len(reason) <= REASON_LIMIT or "\x00" in reason:
        raise ValueError("İptal nedenini 1–300 karakter arasında yaz.")
    if item["cancellation_status"] == "pending":
        if item["cancellation_requester"] == actor and item["cancellation_reason"] == reason:
            return
        raise LookupError("Bu rezervasyon için yanıt bekleyen bir iptal isteği var.")
    connection.execute(
        """INSERT INTO reservation_cancellations (id, reference, requester, reason, requested_at)
           VALUES (?, ?, ?, ?, ?)""",
        (str(uuid4()), item["reference"], actor, reason, timestamp()),
    )


def answer_cancellation(connection, item, actor, cancellation_id, decision):
    cancellation = connection.execute(
        "SELECT requester, status FROM reservation_cancellations WHERE id = ? AND reference = ?",
        (cancellation_id, item["reference"]),
    ).fetchone()
    if cancellation is None:
        abort(404)
    if cancellation["requester"] == actor:
        abort(403)
    if cancellation["status"] == decision:
        return
    if cancellation["status"] != "pending" or item["status"] not in ("pending", "accepted"):
        raise LookupError("Bu iptal isteği artık yanıtlanamaz.")

    connection.execute(
        "UPDATE reservation_cancellations SET status = ?, decided_at = ? WHERE id = ?",
        (decision, timestamp(), cancellation_id),
    )
    if decision == "approved" and item["booking_status"] == "accepted":
        # Release the booking's dates, except any night still held by another active booking.
        connection.execute(
            """UPDATE listing_nights SET available = 1
               WHERE listing_id = ? AND night >= ? AND night < ?
                 AND NOT EXISTS (
                     SELECT 1 FROM reservation_requests r
                     WHERE r.listing_id = listing_nights.listing_id AND r.status = 'accepted'
                       AND r.check_in <= listing_nights.night AND r.check_out > listing_nights.night
                       AND NOT EXISTS (SELECT 1 FROM reservation_cancellations c
                                       WHERE c.reference = r.reference AND c.status = 'approved')
                 )""",
            (item["listing_id"], max(item["check_in"], date.today().isoformat()), item["check_out"]),
        )


def handle_cancellation(database, reference, *, owner_id, host=False):
    owner = {"operator_id": owner_id} if host else {"guest_id": owner_id}
    actor = "host" if host else "guest"
    action = request.form.get("action")
    reason = request.form.get("reason", "").strip()
    if action not in ("request", "approved", "rejected"):
        abort(400)
    with closing(connect(database)) as connection:
        try:
            with write_transaction(connection):
                item = owned_reservation(connection, reference, **owner)
                if action == "request":
                    request_cancellation(connection, item, actor, reason)
                else:
                    answer_cancellation(connection, item, actor, request.form.get("cancellation_id", ""), action)
        except (ValueError, LookupError) as error:
            item = owned_reservation(connection, reference, **owner)
            return render_thread(
                connection, item, host=host, cancellation_error=str(error),
                cancellation_open=action == "request", cancellation_draft=reason[:REASON_LIMIT],
                reason_limit=REASON_LIMIT,
            ), 400 if isinstance(error, ValueError) else 409
    return redirect(url_for(
        "operator.reservation_thread" if host else "guest.reservation_thread",
        reference=reference, _anchor="iptal",
    ), code=303)
