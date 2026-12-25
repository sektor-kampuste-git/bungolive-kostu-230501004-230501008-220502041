# Bungolive teslim dosyası

- **Ders** Bulut Bilişim ve Yapay Zeka Teknolojileri
- **Teslim ortamı** GitHub `main` dalı ve yerel Flask uygulaması
- **Ekip** 230501004 Sudenaz Gündoğdu, 230501008 Beyza Bayrak, 220502041 Gürel Bilgin

## Değerlendirici için

1. Ortak repoda `main` dalını aç ve [README’deki yerel kurulumu](README.md#yerel-prototipi-çalıştırma) izle. Kurulum Python 3.13 ile sınandı. Uygulama ilk açılışta 20 sentetik ilanı ve fiyat takvimlerini SQLite’a ekler.
2. [Kullanım senaryosunda](docs/kullanim_senaryosu.md) misafir, işletmeci ve yönetici akışını izle. Standart filtreler ve demo rezervasyon için harici hesap gerekmez. Türkçe AI araması için README’deki sağlayıcı ayarlarını kullan.
3. [Model kartında](docs/model_karti.md) verinin kapsamını, önerilerin kaynağını ve model sınırlarını incele. [Güvenlik kontrollerinde](docs/red_team.md) doğrulanan davranışlar ve açık kalan kontroller yer alır.
4. [CI ve yerel test sonuçlarını](README.md#ci-ve-yerel-test-sonuçları) ve [eval raporlarını](eval/reports) incele. GitHub Actions organizasyon kotası nedeniyle değerlendirici yerel sonuçlara bakabilir.
5. [Teslim dosyasının PDF çıktısını](output/pdf/Bungolive-Teslim-Raporu.pdf) ve [2 dakika 8 saniyelik demo videosunu](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/raw/refs/heads/main/output/demo/Bungolive-Yerel-Demo.mp4) aç.

## Yerel test sonuçları

25 Aralık 2026 tarihinde `main` dalındaki `be473c3` commit’inin uygulama koduyla yerelde doğrulandı.

| Kontrol | Sonuç |
|---|---|
| Birim testleri (`unittest`) | **39/39 geçti** |
| Çevrimdışı eval | **30/30 geçti** |

Çevrimdışı eval taklit model yanıtlarıyla çalıştırıldı. Son kodla 30 vakanın tam canlı koşusu açık. [README ve CI durumu](README.md#ci-ve-yerel-test-sonuçları)

## Katkılar

| Ekip üyesi | Repodaki katkı | GitHub kaydı |
|---|---|---|
| Beyza Bayrak | Misafir akışı, ilan karşılaştırma, rezervasyon ve mesajlaşma, yönetici paneli, Seyahatlerim, konaklama yorumları ve yanıtları, bildirimler ve sesli demo videosu | [PR #1](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/pull/1), [PR #3](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/pull/3), [Sesli demo](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/f84b1f6f45120df40c1a482973498ef3ec07001f) |
| Gürel Bilgin | TF-IDF tabanlı kaynak atıflı RAG, 30 senaryolu Eval sistemi, canlı ve çevrimdışı test raporları, canlı Eval hata yönetimi, demo videosu, 20 ilanlık sentetik katalog, 40 temsili görsel ve regresyon test altyapısı | [PR #2](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/pull/2), [df10951](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/df10951), [6504cf4](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/6504cf4), [e128926](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/e128926), [a733175](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/a733175), [be473c3](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/be473c3) |
| Sudenaz Gündoğdu | SQLite şeması ve ilk demo verileri, PostgreSQL/Supabase desteği. Keşif, karşılaştırma, fotoğraf galerisi, misafir hesabı ve rezervasyon talebinin ilk uygulaması. İşletmeci paneli, ilan yönetimi ve modül ayrımı. Render kurulumu, Groq entegrasyonu, Pydantic doğrulaması, CI, canlı eval düzeltmeleri ve token/süre ölçümü. Teslim belgeleri, PDF ve canlı test devri. | [SQLite](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/09731d5), [PostgreSQL](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/6637ada), [keşif](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/2a0aeaf), [galeri](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/1c33b3a), [misafir ve talep akışı](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/bbb5445), [işletmeci paneli](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/cf74c0a), [modül ayrımı](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/2534632), [Render](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/6612670), [Groq](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/502a34d), [Pydantic](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/cb2e7fa), [CI](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/6a702a0), [canlı eval](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/c067cc6), [ölçüm](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/3f6c876), [teslim ve devir](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/5ae7a1b), [PDF](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/a126b69) |

## Sekiz zorunlu bileşen

| # | Gereksinim | Durum | Kanıt |
|---|---|---|---|
| 1 | Tipli ve doğrulanmış çıktılar | **Karşılanıyor.** Pydantic kişi sayısı, bütçe, tarih biçimi, olanak tipleri ve kaynak eşleşmesini doğruluyor. | [Şema](ai_schemas.py), [arama kuralları](search.py), [şema testleri](tests/test_ai_schemas.py) |
| 2 | Türkçe RAG veya araç/MCP | **RAG ile karşılanıyor.** TF-IDF, sentetik Türkçe ilan parçalarını sıralıyor. Öneride ilan kimliği ve kaynak parça numarası gösteriliyor. | [RAG kodu](rag.py), [arayüz](static/app.js), [kaynak testleri](tests/test_rag.py) |
| 3 | Ücretsiz dağıtım ve gizli ayarlar | **Kısmi.** Yerel Flask demosu çalışıyor. Model ayarları ortam değişkenlerinden okunuyor. Render askıda ve girişsiz canlı URL sunulmuyor. | [Yerel kurulum](README.md#yerel-prototipi-çalıştırma), [Render yapılandırması](render.yaml), [ortam değişkenleri örneği](.env.example) |
| 4 | Eval, güvenlik testi, izler ve CI | **Kısmi.** 30 sentetik vaka, 5 zorlayıcı örnek, tarihli raporlar ve token/süre ölçümü var. Son kodun tam canlı koşusu, insan hakemi kalibrasyonu ve bazı güvenlik testleri açık. CI yapılandırıldı. Kota nedeniyle yerel test sonuçları belgelendi. | [Vaka seti](eval/evaller.json), [koşucu](eval/eval_calistir.py), [raporlar](eval/reports), [güvenlik raporu](docs/red_team.md), [CI](.github/workflows/ci.yml) |
| 5 | Maliyet ölçümü | **Kısmi.** Tek canlı aramadan istek başına ve aylık önbellekli/önbelleksiz tahmin hesaplandı. Model kademesi ve çıktı sınırı karşılaştırması ile ayrı hesaplama betiği açık. | [Maliyet tablosu](README.md#maliyet), [canlı token ölçümü](eval/reports/20261225T115124183467Z_live.json) |
| 6 | Güvenlik ve yönetişim | **Büyük ölçüde karşılanıyor.** Ön AI Act risk değerlendirmesi, KVKK notu, yetki sınırları ve insan onayı belgeli. Omnibus sonrası ilgili uygulama tarihleri belgede ayrıca yazılmadı. | [Model kartı](docs/model_karti.md), [kullanım senaryosu](docs/kullanim_senaryosu.md), [yönetişim](README.md#güvenlik-ve-yönetişim) |
| 7 | Sağlayıcıdan bağımsız istemci ve iki sağlayıcı | **Kısmi.** Adres, anahtar ve model ortam değişkenlerinden okunuyor. Groq doğrulandı, OpenRouter doğrulaması açık. | [İstemci](ai_search.py), [ayar örneği](.env.example), [sağlayıcı tablosu](README.md#kurulum-ve-çalıştırma) |
| 8 | README’de AI kullanımı | **Karşılanıyor.** Araçlar, kullanım alanları, Codex’in yol açtığı regresyon ve düzeltmenin yeniden test sonucu belgeli. | [AI kullanımı](README.md#ai-kullanımı) |

## Teslim öncesi açık işler

- Tam canlı koşu ve ölçüm tekrarı ekipte. [Canlı test devir notu](docs/canli_test_devri.md)
- Lisans, ekip seçimi ve izinleri teyit edildikten sonra eklenecek.
- OpenRouter ile ikinci sağlayıcı doğrulaması, eksik güvenlik kontrolleri ve insan hakemi kalibrasyonu. [Model kartı](docs/model_karti.md), [güvenlik kontrolleri](docs/red_team.md)
