import json
import os
from datetime import date
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from search import FEATURES


class ModelUnavailable(Exception):
    def __init__(self, message, reason="invalid_response", retry_after=None):
        super().__init__(message)
        self.reason = reason
        self.retry_after = retry_after


def enabled():
    return all(os.getenv(key) for key in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"))


def extract_filters(message):
    if not enabled():
        raise ModelUnavailable("Türkçe AI araması için model ayarları gerekli.", "not_configured")
    system_prompt = (
        f"Bugün {date.today().isoformat()}. Türkçe konaklama isteğini yalnızca JSON nesnesine dönüştür. "
        "Alanlar: guests (tam sayı), check_in ve check_out (YYYY-MM-DD), budget (TL tam sayı), "
        "budget_type (nightly veya total), "
        f"olanaklar (zorunluysa true): {', '.join(f'{key} = {label}' for key, label in FEATURES.items())}, "
        "question (kullanıcıya Türkçe açıklayıcı soru). Belirtilmeyen alanları JSON'a ekleme. "
        "Tarihsiz arama yapılabilir: kullanıcı iki tarihi de belirtmediyse ve toplam bütçe istemediyse "
        "tarih alanlarını atla ve tarih sorma. Yalnız bir tarih verilmişse veya toplam bütçe için "
        "tarihler eksikse question ile eksik tarihi sor. "
        "Bütçe verilmişse gecelik için nightly, toplam için total yaz. Bütçe yoksa budget_type ekleme. "
        "Türkçe fiyatlarda 6.000 TL, 6000 TL demektir. Olanakları ayrı değerlendir: "
        "ısıtmalı havuz isteği özel havuz isteği anlamına gelmez. "
        "Bütçe türü belirsizse veya zorunlu koşul bu alanlarla ifade edilemiyorsa question yaz. "
        "Açıkça belirtilmemiş özellik veya fiyat uydurma."
    )
    request = Request(
        os.environ["LLM_BASE_URL"].rstrip("/") + "/chat/completions",
        data=json.dumps({
            "model": os.environ["LLM_MODEL"],
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": message}],
            "max_tokens": 600,
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + os.environ["LLM_API_KEY"],
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Bungolive/0.1",
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            content = json.load(response)["choices"][0]["message"]["content"]
        result = json.loads(content)
        if not isinstance(result, dict):
            raise ValueError("Expected a JSON object")
        question = result.pop("question", None)
        if question is not None and not isinstance(question, str):
            raise ValueError("Expected a question string")
        allowed = {"guests", "check_in", "check_out", "budget", "budget_type", *FEATURES}
        return {key: value for key, value in result.items() if key in allowed}, question
    except HTTPError as error:
        # Do not expose provider response bodies or request headers.
        retry_after = None
        if error.code == 429 and error.headers:
            try:
                retry_after = max(0, int(error.headers.get("Retry-After", "")))
            except (TypeError, ValueError):
                pass
        error.close()
        raise ModelUnavailable(
            "Model servisi şu anda yanıt veremiyor. Standart filtreler kullanılabilir.",
            f"provider_http_{error.code}", retry_after,
        ) from None
    except (URLError, TimeoutError):
        raise ModelUnavailable("Model bağlantısı kurulamadı. Standart filtreler kullanılabilir.", "connection_error") from None
    except (ValueError, KeyError, IndexError, TypeError):
        raise ModelUnavailable("Modelden geçerli bir yanıt alınamadı. Standart filtreler kullanılabilir.", "invalid_response") from None
