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

CREATE TABLE IF NOT EXISTS operators (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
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

CREATE TABLE IF NOT EXISTS listing_photos (
    id TEXT PRIMARY KEY NOT NULL,
    revision_reference TEXT NOT NULL REFERENCES listing_revisions(reference),
    position INTEGER NOT NULL,
    image BYTEA NOT NULL,
    UNIQUE (revision_reference, position)
);

CREATE TABLE IF NOT EXISTS guests (
    id TEXT PRIMARY KEY NOT NULL,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS guest_reservations (
    reference TEXT PRIMARY KEY NOT NULL REFERENCES reservation_requests(reference),
    guest_id TEXT NOT NULL REFERENCES guests(id)
);

CREATE INDEX IF NOT EXISTS guest_reservation_owner ON guest_reservations (guest_id);

CREATE TABLE IF NOT EXISTS operator_profiles (
    operator_id INTEGER PRIMARY KEY REFERENCES operators(id),
    image BYTEA NOT NULL
);
