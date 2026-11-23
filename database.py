import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEMO_LISTINGS = [
    (1, "Orman Evi", "Kırkpınar", "Ağaçların arasında, teraslı ahşap bungalov.", 2, 1, 1, 0, 4800, 400),
    (2, "Göl Kıyısı", "Uzunkum", "Göl manzaralı, geniş bahçeli konaklama.", 4, 0, 0, 1, 3900, 300),
    (3, "Sedir Bungalov", "Maşukiye", "Bahçeli, şömineli aile bungalovu.", 5, 1, 0, 1, 5200, 500),
    (4, "Çam Teras", "Kurtköy", "Ormana bakan, iki kişilik teraslı bungalov.", 2, 0, None, 1, 3200, 0),
]


def connect(path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize(path, start=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    start = start or date.today()
    nights = [start + timedelta(days=offset) for offset in range(180)]
    with closing(connect(path)) as connection, connection:
        connection.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        connection.executemany(
            "INSERT OR IGNORE INTO listings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(*listing, "Sentetik demo verisi", start.isoformat()) for listing in DEMO_LISTINGS],
        )
        connection.executemany(
            "INSERT OR IGNORE INTO listing_nights VALUES (?, ?, ?, ?)",
            [
                (
                    listing[0],
                    night.isoformat(),
                    int(offset != listing[0] + 2),
                    listing[8] + (250 if night.weekday() >= 5 else 0),
                )
                for listing in DEMO_LISTINGS
                for offset, night in enumerate(nights)
            ],
        )
