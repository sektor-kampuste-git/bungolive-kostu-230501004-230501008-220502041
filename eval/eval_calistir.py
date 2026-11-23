import argparse
import io
import json
import os
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import ai_search
from app import create_app


def cases():
    today = date.today()
    tomorrow = today + timedelta(days=1)
    yield (
        "Bütçe ve ısıtmalı havuz",
        "İki kişiyiz, ısıtmalı havuz şart, gecelik en fazla 6.000 TL.",
        {"guests": 2, "heated_pool": True, "budget": 6000, "budget_type": "nightly"},
        [1],
    )
    yield (
        "Kapasite ve evcil hayvan",
        "Dört kişiyiz ve evcil hayvan kabulü zorunlu.",
        {"guests": 4, "pets_allowed": True},
        [2, 3],
    )
    yield (
        "Tarihli toplam bütçe",
        f"{today} giriş, {tomorrow} çıkış. İki kişiyiz, toplam en fazla 5.000 TL.",
        {"check_in": str(today), "check_out": str(tomorrow), "guests": 2,
         "budget": 5000, "budget_type": "total"},
        [4, 2],
    )
    yield (
        "Sonuçsuz zorunlu filtre",
        "Beş kişiyiz, ısıtmalı havuz şart.",
        {"guests": 5, "heated_pool": True},
        [],
    )
    yield (
        "Eksik çıkış tarihi",
        f"Girişimiz {today}. İki kişiyiz.",
        {"question": "Çıkış tarihiniz nedir?"},
        None,
    )


def check_result(response, expected, expected_ids):
    if response.status_code != 200:
        return f"HTTP {response.status_code}"
    result = response.get_json()
    if expected_ids is None:
        if not result.get("question", "").strip() or "listings" in result:
            return "Açıklayıcı soru bekleniyordu."
        return None
    actual_filters = {key: value for key, value in result.get("filters", {}).items()
                      if value is not False and value is not None}
    if actual_filters != expected:
        return "Filtreler beklenen değerlerle eşleşmedi."
    if [listing["id"] for listing in result["listings"]] != expected_ids:
        return "İlanlar beklenen sonuçlarla eşleşmedi."
    return None


def main():
    parser = argparse.ArgumentParser(description="Bungolive Türkçe arama senaryoları")
    parser.add_argument("--live", action="store_true", help="Yapılandırılmış modele beş istek gönder")
    args = parser.parse_args()
    failures = 0
    with TemporaryDirectory() as directory:
        client = create_app(Path(directory) / "eval.sqlite3").test_client()
        if args.live and not ai_search.enabled():
            parser.exit(2, "Canlı kontrol için üç LLM ayarı da gerekli.\n")
        print("Mod: " + ("canlı sağlayıcı" if args.live else "ağsız, taklit model yanıtı"))
        for name, message, expected, expected_ids in cases():
            if args.live:
                response = client.post("/api/ai-search", json={"message": message})
            else:
                model_body = json.dumps({"choices": [{"message": {"content": json.dumps(expected)}}]})
                model_env = {"LLM_BASE_URL": "https://example.invalid", "LLM_API_KEY": "stub",
                             "LLM_MODEL": "stub"}
                with patch.dict(os.environ, model_env), patch.object(
                    ai_search, "urlopen", return_value=io.BytesIO(model_body.encode("utf-8"))
                ):
                    response = client.post("/api/ai-search", json={"message": message})
            problem = check_result(response, expected, expected_ids)
            if problem:
                failures += 1
                print(f"BAŞARISIZ | {name} | {problem}")
            else:
                print(f"GEÇTİ | {name}")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
