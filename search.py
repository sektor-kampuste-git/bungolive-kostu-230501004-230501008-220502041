from datetime import date, timedelta

from amenities import FEATURES


def validate_filters(params):
    def number(key, maximum):
        value = params.get(key)
        if value in (None, ""):
            return None
        if isinstance(value, bool) or not str(value).isascii() or not str(value).isdigit():
            raise ValueError("Kişi sayısı ve bütçe tam sayı olmalı.")
        if len(str(value)) > len(str(maximum)) or not 1 <= int(value) <= maximum:
            raise ValueError("Kişi sayısı veya bütçe geçerli aralıkta değil.")
        return int(value)

    start, end = params.get("check_in"), params.get("check_out")
    if bool(start) != bool(end):
        raise ValueError("Giriş ve çıkış tarihlerini birlikte belirt.")
    if start:
        try:
            start, end = date.fromisoformat(start), date.fromisoformat(end)
        except (TypeError, ValueError):
            raise ValueError("Tarihleri YYYY-AA-GG biçiminde belirt.") from None
        if start < date.today() or not 1 <= (end - start).days <= 30:
            raise ValueError("Giriş bugünden önce olamaz ve konaklama 1–30 gece olmalı.")
    nights = [start + timedelta(days=i) for i in range((end - start).days)] if start else []
    guests = number("guests", 30)
    budget = number("budget", 10_000_000)
    budget_type = params.get("budget_type") or "nightly"
    if budget_type not in ("nightly", "total"):
        raise ValueError("Bütçe türü gecelik veya toplam olmalı.")
    if budget and budget_type == "total" and not nights:
        raise ValueError("Toplam bütçe için giriş ve çıkış tarihlerini belirt.")
    if any(params.get(key) not in (None, "", "1", True, False) for key in FEATURES):
        raise ValueError("Özellik filtreleri geçersiz.")
    required = [key for key in FEATURES if params.get(key) in ("1", True)]
    return guests, budget, budget_type, nights, required


def find_listings(connection, params, *, listing_id=None):
    guests, budget, budget_type, nights, required = validate_filters(params)
    listings = connection.execute(
        """SELECT * FROM listings WHERE capacity >= ? AND (CAST(? AS BIGINT) IS NULL OR id = ?)
           AND NOT EXISTS (SELECT 1 FROM unpublished_listings u WHERE u.listing_id = listings.id)
           AND NOT EXISTS (SELECT 1 FROM archived_listings a WHERE a.listing_id = listings.id)
           ORDER BY nightly_price, id""",
        (guests or 1, listing_id, listing_id),
    ).fetchall()
    results = []
    for row in listings:
        if any(row[key] != 1 for key in required):
            continue
        item = dict(row)
        item["total_price"] = None
        item["nights"] = len(nights)
        nightly_limit_price = row["nightly_price"]
        if nights:
            calendar = connection.execute(
                """SELECT available, price FROM listing_nights
                   WHERE listing_id = ? AND night BETWEEN ? AND ? ORDER BY night""",
                (row["id"], nights[0].isoformat(), (nights[-1] + timedelta(days=1)).isoformat()),
            ).fetchall()
            if len(calendar) != len(nights) + 1 or any(not night["available"] for night in calendar):
                continue
            if calendar[-1]["price"] is None:
                continue
            prices = calendar[:-1]
            nightly_limit_price = None
            if all(night["price"] is not None for night in prices):
                nightly_limit_price = max(night["price"] for night in prices)
                if row["cleaning_fee"] is not None:
                    item["total_price"] = sum(night["price"] for night in prices) + row["cleaning_fee"]
        amount = item["total_price"] if budget_type == "total" else nightly_limit_price
        if budget is not None and (amount is None or amount > budget):
            continue
        results.append(item)
    return results
