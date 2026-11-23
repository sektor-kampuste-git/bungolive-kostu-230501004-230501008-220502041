PRAGMA foreign_keys = ON;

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
