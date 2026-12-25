CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    area TEXT NOT NULL,
    description TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    private_pool INTEGER CHECK (private_pool IN (0, 1)),
    heated_pool INTEGER CHECK (heated_pool IN (0, 1)),
    pets_allowed INTEGER CHECK (pets_allowed IN (0, 1)),
    nightly_price INTEGER NOT NULL CHECK (nightly_price >= 0),
    cleaning_fee INTEGER CHECK (cleaning_fee >= 0),
    source TEXT NOT NULL,
    updated_on TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS listing_nights (
    listing_id INTEGER NOT NULL REFERENCES listings(id),
    night TEXT NOT NULL,
    available INTEGER NOT NULL CHECK (available IN (0, 1)),
    price INTEGER CHECK (price >= 0),
    PRIMARY KEY (listing_id, night)
);

CREATE TABLE IF NOT EXISTS reservation_requests (
    reference TEXT PRIMARY KEY NOT NULL,
    listing_id INTEGER NOT NULL REFERENCES listings(id),
    check_in TEXT NOT NULL,
    check_out TEXT NOT NULL CHECK (check_out > check_in),
    guests INTEGER NOT NULL CHECK (guests > 0),
    quoted_total INTEGER NOT NULL CHECK (quoted_total >= 0),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'rejected')),
    created_at TEXT NOT NULL DEFAULT (CAST(CURRENT_TIMESTAMP AS TEXT))
);

CREATE TABLE IF NOT EXISTS reservation_decisions (
    reference TEXT PRIMARY KEY NOT NULL REFERENCES reservation_requests(reference),
    rejection_reason TEXT CHECK (rejection_reason IS NULL OR length(trim(rejection_reason)) BETWEEN 1 AND 300),
    decided_at TEXT NOT NULL DEFAULT (CAST(CURRENT_TIMESTAMP AS TEXT))
);

CREATE TABLE IF NOT EXISTS reservation_messages (
    reference TEXT NOT NULL REFERENCES reservation_requests(reference),
    id TEXT NOT NULL,
    sender TEXT NOT NULL CHECK (sender IN ('guest', 'host')),
    body TEXT NOT NULL CHECK (length(trim(body)) BETWEEN 1 AND 800),
    sent_at TEXT NOT NULL,
    PRIMARY KEY (reference, id)
);

CREATE INDEX IF NOT EXISTS reservation_message_order ON reservation_messages (reference, sent_at);

CREATE TABLE IF NOT EXISTS reservation_cancellations (
    id TEXT PRIMARY KEY NOT NULL,
    reference TEXT NOT NULL REFERENCES reservation_requests(reference),
    requester TEXT NOT NULL CHECK (requester IN ('guest', 'host')),
    reason TEXT NOT NULL CHECK (length(trim(reason)) BETWEEN 1 AND 300),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'closed')),
    requested_at TEXT NOT NULL,
    decided_at TEXT,
    CHECK ((status = 'pending' AND decided_at IS NULL) OR (status <> 'pending' AND decided_at IS NOT NULL))
);

CREATE UNIQUE INDEX IF NOT EXISTS reservation_active_cancellation ON reservation_cancellations (reference)
    WHERE status IN ('pending', 'approved');
CREATE INDEX IF NOT EXISTS reservation_cancellation_history ON reservation_cancellations (reference, requested_at);

CREATE TABLE IF NOT EXISTS operators (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT
);

CREATE TABLE IF NOT EXISTS operator_listings (
    listing_id INTEGER PRIMARY KEY REFERENCES listings(id),
    operator_id INTEGER NOT NULL REFERENCES operators(id)
);

CREATE INDEX IF NOT EXISTS reservation_listing_status
    ON reservation_requests (listing_id, status);

CREATE TABLE IF NOT EXISTS administrators (
    operator_id INTEGER PRIMARY KEY REFERENCES operators(id)
);

CREATE TABLE IF NOT EXISTS listing_revisions (
    reference TEXT PRIMARY KEY NOT NULL,
    listing_id INTEGER NOT NULL REFERENCES listings(id),
    author_id INTEGER NOT NULL REFERENCES operators(id),
    name TEXT NOT NULL,
    area TEXT NOT NULL,
    description TEXT NOT NULL,
    private_pool INTEGER CHECK (private_pool IN (0, 1)),
    heated_pool INTEGER CHECK (heated_pool IN (0, 1)),
    pets_allowed INTEGER CHECK (pets_allowed IN (0, 1)),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    reviewer_id INTEGER REFERENCES administrators(operator_id),
    created_at TEXT NOT NULL DEFAULT (CAST(CURRENT_TIMESTAMP AS TEXT))
);

CREATE UNIQUE INDEX IF NOT EXISTS listing_one_pending_revision
    ON listing_revisions (listing_id) WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS unpublished_listings (
    listing_id INTEGER PRIMARY KEY REFERENCES listings(id)
);

CREATE TABLE IF NOT EXISTS archived_listings (
    listing_id INTEGER PRIMARY KEY REFERENCES listings(id),
    archived_by INTEGER NOT NULL REFERENCES administrators(operator_id),
    archived_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS listing_edit_requests (
    id TEXT PRIMARY KEY NOT NULL,
    listing_id INTEGER NOT NULL REFERENCES listings(id),
    operator_id INTEGER NOT NULL REFERENCES operators(id),
    administrator_id INTEGER NOT NULL REFERENCES administrators(operator_id),
    body TEXT NOT NULL CHECK (length(trim(body)) BETWEEN 1 AND 800),
    sent_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS listing_edit_requests_recipient ON listing_edit_requests (operator_id, sent_at);

CREATE TABLE IF NOT EXISTS operator_message_reads (
    operator_id INTEGER NOT NULL REFERENCES operators(id),
    kind TEXT NOT NULL CHECK (kind IN ('reservation', 'inquiry', 'moderation')),
    reference TEXT NOT NULL,
    read_through TEXT NOT NULL,
    PRIMARY KEY (operator_id, kind, reference)
);

CREATE TABLE IF NOT EXISTS listing_photos (
    id TEXT PRIMARY KEY NOT NULL,
    revision_reference TEXT NOT NULL REFERENCES listing_revisions(reference),
    position INTEGER NOT NULL,
    image BYTEA NOT NULL,
    UNIQUE (revision_reference, position)
);

CREATE TABLE IF NOT EXISTS listing_gallery_overrides (
    listing_id INTEGER PRIMARY KEY REFERENCES listings(id),
    revision_reference TEXT NOT NULL REFERENCES listing_revisions(reference)
);

CREATE TABLE IF NOT EXISTS guests (
    id TEXT PRIMARY KEY NOT NULL,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT
);

CREATE TABLE IF NOT EXISTS guest_profile_details (
    guest_id TEXT PRIMARY KEY REFERENCES guests(id),
    email TEXT NOT NULL,
    city TEXT NOT NULL,
    bio TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS guest_reservations (
    reference TEXT PRIMARY KEY NOT NULL REFERENCES reservation_requests(reference),
    guest_id TEXT NOT NULL REFERENCES guests(id),
    guest_read_through TEXT
);

CREATE INDEX IF NOT EXISTS guest_reservation_owner ON guest_reservations (guest_id);

CREATE TABLE IF NOT EXISTS stay_reviews (
    reference TEXT PRIMARY KEY NOT NULL REFERENCES reservation_requests(reference) ON DELETE CASCADE,
    body TEXT NOT NULL CHECK (length(trim(body)) BETWEEN 1 AND 800),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stay_review_replies (
    reference TEXT PRIMARY KEY REFERENCES stay_reviews(reference) ON DELETE CASCADE,
    operator_id INTEGER NOT NULL REFERENCES operators(id),
    body TEXT NOT NULL CHECK (length(trim(body)) BETWEEN 1 AND 800),
    created_at TEXT NOT NULL,
    guest_read_at TEXT
);

CREATE TABLE IF NOT EXISTS operator_review_reads (
    operator_id INTEGER NOT NULL REFERENCES operators(id),
    reference TEXT NOT NULL REFERENCES stay_reviews(reference) ON DELETE CASCADE,
    PRIMARY KEY (operator_id, reference)
);

CREATE TABLE IF NOT EXISTS listing_inquiries (
    reference TEXT PRIMARY KEY NOT NULL,
    listing_id INTEGER NOT NULL REFERENCES listings(id),
    guest_id TEXT NOT NULL REFERENCES guests(id),
    operator_id INTEGER NOT NULL REFERENCES operators(id),
    guest_read_through TEXT,
    UNIQUE (listing_id, guest_id, operator_id)
);

CREATE TABLE IF NOT EXISTS listing_inquiry_messages (
    reference TEXT NOT NULL REFERENCES listing_inquiries(reference),
    id TEXT NOT NULL,
    sender TEXT NOT NULL CHECK (sender IN ('guest', 'host')),
    body TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    PRIMARY KEY (reference, id)
);

CREATE INDEX IF NOT EXISTS listing_inquiry_guest ON listing_inquiries (guest_id);
CREATE INDEX IF NOT EXISTS listing_inquiry_operator ON listing_inquiries (operator_id);
CREATE INDEX IF NOT EXISTS listing_inquiry_message_order ON listing_inquiry_messages (reference, sent_at, id);

CREATE TABLE IF NOT EXISTS operator_profiles (
    operator_id INTEGER PRIMARY KEY REFERENCES operators(id),
    image BYTEA NOT NULL
);
