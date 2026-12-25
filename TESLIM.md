# Bungolive teslim dosyası

- **Ders** Bulut Bilişim ve Yapay Zeka Teknolojileri
- **Teslim ortamı** GitHub `main` dalı ve yerel Flask uygulaması
- **Ekip** 230501004 Sudenaz Gündoğdu, 230501008 Beyza Bayrak, 220502041 Gürel Bilgin

## Değerlendirici için

1. Ortak repoda `main` dalını aç ve [README’deki yerel kurulumu](README.md#yerel-prototipi-çalıştırma) izle. Kurulum Python 3.13 ile sınandı. Uygulama ilk açılışta dört sentetik ilanı ve fiyat takvimlerini SQLite’a ekler.
2. [Kullanım senaryosunda](docs/kullanim_senaryosu.md) misafir, işletmeci ve yönetici akışını izle. Standart filtreler ve demo rezervasyon için harici hesap gerekmez. Türkçe AI araması için README’deki sağlayıcı ayarlarını kullan.
3. [Model kartında](docs/model_karti.md) verinin kapsamını, önerilerin kaynağını ve model sınırlarını incele. [Güvenlik kontrollerinde](docs/red_team.md) doğrulanan davranışlar ve açık kalan kontroller yer alır.
4. [CI ve yerel test sonuçlarını](README.md#ci-ve-yerel-test-sonuçları) ve [eval raporlarını](eval/reports) incele. GitHub Actions organizasyon kotası nedeniyle değerlendirici yerel sonuçlara bakabilir.
5. [İki sayfalık teslim raporunu](output/pdf/Bungolive-Teslim-Raporu.pdf) ve [2 dakika 19 saniyelik demo videosunu](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/raw/refs/heads/main/output/demo/Bungolive-Yerel-Demo.mp4) aç.

## Katkılar

| Ekip üyesi | Repodaki katkı | GitHub kaydı |
|---|---|---|
| Beyza Bayrak | Misafir akışı, ilan karşılaştırma, rezervasyon ekranları | [PR #1](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/pull/1) |
| Gürel Bilgin | TF-IDF önerileri, 30 vakalık veri seti, canlı ve çevrimdışı eval raporları | [PR #2](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/pull/2) |
| Sudenaz Gündoğdu | İşletmeci paneli ve ilan yönetimi, Pydantic doğrulamaları, CI ve canlı eval düzeltmeleri | [İşletmeci paneli](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/cf74c0a), [doğrulama](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/cb2e7fa), [canlı eval güncellemesi](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/commit/c067cc6) |

## Teslim öncesi açık işler

- Tam canlı koşu ve ölçüm tekrarı ekipte. [Canlı test devir notu](docs/canli_test_devri.md)
- Lisans, ekip seçimi ve izinleri teyit edildikten sonra eklenecek.
- OpenRouter ile ikinci sağlayıcı doğrulaması, eksik güvenlik kontrolleri ve insan hakemi kalibrasyonu. [Model kartı](docs/model_karti.md), [güvenlik kontrolleri](docs/red_team.md)
