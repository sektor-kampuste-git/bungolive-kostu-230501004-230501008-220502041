# Tam canlı eval devir notu

**Ekipte devralınacak iş:** `main` dalındaki son kodu Groq `openai/gpt-oss-20b` ile 30 vakanın tamamında çalıştırıp JSON raporunu ve README sonucunu eklemek. 25 Aralık 2026 tarihli deneme, günlük kota 30 vakaya yetmediği için durduruldu.

1. Ortak reponun `main` dalından temiz bir kopya kullan. [Yerel kurulum](../README.md#yerel-prototipi-çalıştırma)
2. `.env.example` dosyasını `.env` olarak kopyala. `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_MODEL=openai/gpt-oss-20b` ve yetkili `LLM_API_KEY` değerini yerel dosyada tanımla. Anahtarı GitHub’a, rapora veya sohbete yazma. Tam koşu öncesinde sağlayıcıda 30 istek ve olası yeniden denemeler için yeterli günlük kapasite olduğunu kontrol et. [Groq kota bilgisi](https://console.groq.com/docs/rate-limits)
3. Proje klasöründe PowerShell’de çalıştır:

   ```powershell
   .\.venv\Scripts\python.exe -m eval.eval_calistir --live --interval 12 --retries 1
   ```

4. `eval/reports/` altında oluşan yeni `*_live.json` dosyasında `mode` değerinin `live`, `total` değerinin `30`, `selected_cases` değerinin `null` ve model ile commit bilgilerinin beklenen değerler olduğunu kontrol et. `passed`, `failed`, `service_errors` ve `api_attempts` alanlarını not al. Token kaydı sağlayıcı döndürdüğünde her vakanın `token_usage` alanında, süre ise `elapsed_ms` alanında yer alır. Kota veya servis hatalarını modelin filtre hatalarından ayrı değerlendir.
5. [README sonuç tablosuna](../README.md#sonuç-tablosu) UTC tarihini, modeli, kaynak commit’i, geçen/toplam sayılarını ve rapor bağlantısını ekle. Yalnız ilgili JSON dosyasını ve README’yi kendi GitHub hesabından ekle. Yerel sırlar ile `instance/` ve `.venv/` dosyalarını repoya dahil etme.

Bir vaka başarısız olursa önce `problem`, `expected_filters` ve `actual_filters` alanlarını karşılaştır. Düzeltme sonrasında hızlı kontrol için `--case E03` gibi vaka seçimi kullanılabilir. Nihai 30 vaka sonucu için `--case` olmadan yeniden çalıştır.
