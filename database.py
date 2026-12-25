
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, timedelta
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from amenities import FEATURES

ROOT = Path(__file__).resolve().parent
INTEGRITY_ERRORS = (sqlite3.IntegrityError, psycopg.IntegrityError)

# Sentetik demo ilanları
DEMO_LISTINGS = [
    (1, "Orman Evi", "Kırkpınar", "Ağaçların arasında, teraslı ahşap bungalov.", 2, 1, 1, 0, 4800, 400),
    (2, "Göl Kıyısı", "Uzunkum", "Göl manzaralı, geniş bahçeli konaklama.", 4, 0, 0, 1, 3900, 300),
    (3, "Sedir Bungalov", "Maşukiye", "Bahçeli, şömineli aile bungalovu.", 5, 1, 0, 1, 5200, 500),
    (4, "Çam Teras", "Kurtköy", "Ormana bakan, iki kişilik teraslı bungalov.", 2, 0, None, 1, 3200, 0),
    (5, "Mavi Göl Bungalov", "Sapanca", "Göl manzaralı, jakuzili ve teraslı bungalov.", 4, 1, 1, 0, 4500, 350),
    (6, "Yeşil Vadi", "Maşukiye", "Orman manzaralı, bahçeli aile bungalovu.", 6, 1, 0, 1, 6200, 500),
    (7, "Saklı Bahçe", "Kırkpınar", "Özel bahçeli, şömineli çift kişilik bungalov.", 2, 0, 0, 1, 3500, 250),
    (8, "Zirve Dağ Evi", "Kartepe", "Geniş aileler için şömineli ve jakuzili dağ evi.", 8, 1, 1, 0, 8500, 600),
    (9, "Lavanta Evi", "Kurtköy", "Bahçeli, klimalı ve teraslı konaklama.", 3, 0, 0, 1, 3800, 200),
    (10, "Göl Panorama", "Uzunkum", "Panoramik göl manzaralı ve özel havuzlu bungalov.", 4, 1, 1, 0, 5800, 400),
    (11, "Kozalak Bungalov", "Maşukiye", "Orman içinde ekonomik, iki kişilik ahşap ev.", 2, 0, 0, 1, 2800, 150),
    (12, "Doğa Teras", "Sapanca", "Geniş teraslı ve özel bahçeli aile bungalovu.", 5, 1, 0, 1, 4700, 300),
    (13, "Ay Işığı", "Kırkpınar", "Çiftler için jakuzili ve şömineli bungalov.", 2, 0, 0, 0, 4200, 250),
    (14, "Meşe Konak", "Kartepe", "Orman manzaralı, ısıtmalı havuzlu aile evi.", 6, 1, 1, 1, 6800, 500),
    (15, "Huzur Vadisi", "Kurtköy", "Özel bahçeli, barbekülü ve teraslı bungalov.", 4, 0, 0, 1, 3900, 250),
    (16, "Nilüfer Bungalov", "Uzunkum", "Göl manzaralı, jakuzili ve klimalı konaklama.", 3, 0, 0, 0, 4600, 300),
    (17, "Şelale Evi", "Maşukiye", "Orman manzaralı, özel havuzlu ve şömineli ev.", 4, 1, 0, 1, 5300, 350),
    (18, "Yıldız Dağ Evi", "Kartepe", "Kalabalık gruplar için geniş bahçeli dağ evi.", 10, 1, 1, 1, 9500, 750),
    (19, "Zeytin Bahçe", "Sapanca", "Özel bahçeli, havuzlu ve barbekülü aile evi.", 5, 1, 0, 1, 5100, 400),
    (20, "Güneş Bungalov", "Kırkpınar", "Ekonomik, klimalı ve teraslı çift kişilik ev.", 2, 0, 0, 0, 3100, 150),
]

EXTRA_AMENITIES = [
    key for key in FEATURES
    if key not in {"private_pool", "heated_pool", "pets_allowed"}
]

# Sentetik ilanların ek olanakları
DEMO_AMENITIES = {
    1: {"wifi", "kitchen", "parking", "forest_view", "terrace", "hot_tub"},
    2: {"wifi", "air_conditioning", "kitchen", "parking", "lake_view", "private_garden"},
    3: {"fireplace", "wifi", "kitchen", "parking", "private_garden", "barbecue"},
    4: {"air_conditioning", "kitchen", "forest_view", "terrace"},
    5: {"wifi", "kitchen", "parking", "lake_view", "terrace", "hot_tub"},
    6: {"wifi", "kitchen", "parking", "forest_view", "private_garden", "barbecue"},
    7: {"wifi", "kitchen", "private_garden", "fireplace"},
    8: {"wifi", "kitchen", "parking", "forest_view", "fireplace", "hot_tub", "terrace"},
    9: {"wifi", "air_conditioning", "kitchen", "private_garden", "terrace"},
    10: {"wifi", "air_conditioning", "kitchen", "parking", "lake_view", "terrace"},
    11: {"kitchen", "forest_view", "terrace"},
    12: {"wifi", "kitchen", "parking", "private_garden", "terrace", "barbecue"},
    13: {"wifi", "kitchen", "hot_tub", "fireplace", "air_conditioning"},
    14: {"wifi", "kitchen", "parking", "forest_view", "fireplace", "private_garden"},
    15: {"wifi", "kitchen", "private_garden", "barbecue", "terrace"},
    16: {"wifi", "kitchen", "lake_view", "hot_tub", "air_conditioning"},
    17: {"wifi", "kitchen", "parking", "forest_view", "fireplace"},
    18: {"wifi", "kitchen", "parking", "forest_view", "private_garden", "barbecue", "fireplace", "hot_tub"},
    19: {"wifi", "kitchen", "parking", "private_garden", "barbecue", "air_conditioning"},
    20: {"wifi", "air_conditioning", "kitchen", "terrace"},
}


class PostgresConnection(psycopg.Connection):
    def execute(self, query, params=None):
        return super().execute(query.replace("?", "%s"), params)

    def executemany(self, query, params):
        with self.cursor() as cursor:
            cursor.executemany(query.replace("?", "%s"), params)


def is_postgres(database):
    return isinstance(database, str) and database.startswith(
        ("postgresql://", "postgres://")
    )


def connect(database):
    if is_postgres(database):
        connection = PostgresConnection.connect(
            database,
            autocommit=True,
            row_factory=dict_row,
            connect_timeout=8,
        )

        try:
            connection.execute("SET search_path TO bungolive")
        except Exception:
            connection.close()
            raise

        return connection

    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


@contextmanager
def write_transaction(connection):
    if isinstance(connection, PostgresConnection):
        with connection.transaction():
            # PostgreSQL yazma işlemlerini sıraya al.
            connection.execute(
                "SELECT pg_advisory_xact_lock(230501004, 1)"
            )
            yield
    else:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            yield


def add_amenity_columns(connection, table):
    existing = {
        column[0]
        for column in connection.execute(
            f"SELECT * FROM {table} LIMIT 0"
        ).description
    }

    added = [
        key for key in EXTRA_AMENITIES
        if key not in existing
    ]

    for key in added:
        connection.execute(
            f"ALTER TABLE {table} ADD COLUMN {key} "
            f"INTEGER CHECK ({key} IN (0, 1))"
        )

    return added


def initialize(database, start=None, demo_limit=None):
    # Normal kullanımda bütün sentetik ilanlar oluşturulur.
    # Regresyon testlerinde sınırlı veri seti kullanılabilir.
    if demo_limit is not None:
        if type(demo_limit) is not int or not 0 <= demo_limit <= len(DEMO_LISTINGS):
            raise ValueError("Geçersiz demo ilan sınırı.")

    demo_listings = (
        DEMO_LISTINGS
        if demo_limit is None
        else DEMO_LISTINGS[:demo_limit]
    )

    demo_ids = {
        listing[0]
        for listing in demo_listings
    }

    if not is_postgres(database):
        Path(database).parent.mkdir(
            parents=True,
            exist_ok=True,
        )

    start = start or date.today()

    nights = [
        start + timedelta(days=offset)
        for offset in range(181)
    ]

    schema = (ROOT / "schema.sql").read_text(
        encoding="utf-8"
    )

    with closing(connect(database)) as connection, write_transaction(connection):

        if is_postgres(database):
            connection.execute(
                "CREATE SCHEMA IF NOT EXISTS bungolive"
            )

            connection.execute(
                """CREATE TABLE IF NOT EXISTS operators (
                       id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                       username TEXT NOT NULL UNIQUE,
                       password_hash TEXT NOT NULL,
                       display_name TEXT
                   )"""
            )

        # Veritabanı tablolarını oluştur.
        for statement in schema.split(";"):
            if statement.strip():
                connection.execute(statement)

        # Mevcut kullanıcı tablolarının uyumluluğunu koru.
        for table in ("guests", "operators"):
            columns = connection.execute(
                f"SELECT * FROM {table} LIMIT 0"
            ).description

            if "display_name" not in {
                column[0] for column in columns
            }:
                connection.execute(
                    f"ALTER TABLE {table} "
                    "ADD COLUMN display_name TEXT"
                )

        # Mesaj okuma bilgilerinin uyumluluğunu koru.
        for table in ("guest_reservations", "listing_inquiries"):
            columns = connection.execute(
                f"SELECT * FROM {table} LIMIT 0"
            ).description

            if "guest_read_through" not in {
                column[0] for column in columns
            }:
                connection.execute(
                    f"ALTER TABLE {table} "
                    "ADD COLUMN guest_read_through TEXT"
                )

        added = add_amenity_columns(
            connection,
            "listings",
        )

        added_to_revisions = add_amenity_columns(
            connection,
            "listing_revisions",
        )

        # Mevcut ilanları belirle.
        existing_ids = {
            row["id"]
            for row in connection.execute(
                "SELECT id FROM listings"
            )
        }

        # Eksik sentetik ilanları ekle.
        # Mevcut ilanların üzerine yazılmaz.
        connection.executemany(
            """INSERT INTO listings (
                   id, name, area, description, capacity,
                   private_pool, heated_pool, pets_allowed,
                   nightly_price, cleaning_fee, source, updated_on
               )
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (id) DO NOTHING""",
            [
                (
                    *listing,
                    "Sentetik demo verisi",
                    start.isoformat(),
                )
                for listing in demo_listings
            ],
        )

        # Yeni ilanların olanaklarını kaydet.
        # Mevcut ilanlarda yapılan düzenlemeleri koru.
        for key in EXTRA_AMENITIES:
            for listing_id, amenities in DEMO_AMENITIES.items():
                if (
                    listing_id in demo_ids
                    and key in amenities
                    and (
                        key in added
                        or listing_id not in existing_ids
                    )
                ):
                    connection.execute(
                        f"UPDATE listings SET {key} = 1 "
                        "WHERE id = ? AND source = ?",
                        (
                            listing_id,
                            "Sentetik demo verisi",
                        ),
                    )

        # İlan revizyonlarının yeni olanak sütunlarını güncelle.
        for key in added_to_revisions:
            connection.execute(
                f"""UPDATE listing_revisions SET {key} = (
                    SELECT {key}
                    FROM listings
                    WHERE listings.id = listing_revisions.listing_id
                )"""
            )

        # Yalnızca sentetik veri setine ait ilanları belirle.
        # Başka ilanlarla ID çakışması durumunda takvimlerini değiştirme.
        seeded_ids = {
            row["id"]
            for row in connection.execute(
                "SELECT id FROM listings WHERE source = ?",
                ("Sentetik demo verisi",),
            )
        }

        # İlanların fiyat ve müsaitlik takvimlerini oluştur.
        # Hafta sonlarında gecelik fiyata 250 TL eklenir.
        # Mevcut takvim kayıtları korunur.
        connection.executemany(
            """INSERT INTO listing_nights
               VALUES (?, ?, ?, ?)
               ON CONFLICT (listing_id, night) DO NOTHING""",
            [
                (
                    listing[0],
                    night.isoformat(),
                    int(offset != listing[0] + 2),
                    listing[8] + (
                        250 if night.weekday() >= 5 else 0
                    ),
                )
                for listing in demo_listings
                if listing[0] in seeded_ids
                for offset, night in enumerate(nights)
            ],
        )
