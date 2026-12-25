# Bungolive kullanım senaryosu

**Amaç** Misafir, Sapanca’da bütçe ve kapasitesine uyan ilanı bulur, kaynak bilgilerini inceler ve işletmeci onayına bağlı konaklama talebi gönderir.

**Başlangıç koşulları** [Yerel kurulum](../README.md#yerel-prototipi-çalıştırma) tamamlanır. [Demo işletmeci ve yönetici](../README.md#demo-işletmeci-paneli) hesapları oluşturulur. Prototipin ilanları ve görselleri temsilidir. AI araması kullanılacaksa `.env` üzerinden sağlayıcı ayarlanır.

## Temel akış

| Adım | Eylem | Beklenen davranış |
|---|---|---|
| 1 | Misafir keşif ekranında iki kişi, ısıtmalı havuz ve gecelik 6.000 TL üst sınırıyla arar. AI açıksa aynı isteği Türkçe yazar. | Standart filtreler veritabanında uygulanır. AI önerisi varsa kartta açıklama ve ilan/parça kaynağı görünür. |
| 2 | Misafir ilan kartını açar ve fotoğrafları kaydırır. Daha geniş bir aramada iki ilan seçerek karşılaştırır. | Fotoğraflar, kapasite, kayıtlı olanaklar, gecelik fiyat, temizlik ücreti ve kaynak bilgisi gösterilir. |
| 3 | Misafir hesap açar, işletmeciye bağlı Orman Evi için açık iki tarih ve kişi sayısı seçer, toplamı kontrol ederek talebi onaylar. | Sunucu fiyatı ve müsaitliği yeniden doğrular. Talep bekliyor durumuyla iki tarafın konuşmasında görünür. |
| 4 | İşletmeci gelen talebi açar ve kabul eder. | Talep durumu değişir, konaklama geceleri kapanır ve karar misafirin konuşmasına eklenir. |
| 5 | İşletmeci panelde yeni ilan taslağı oluşturur. Yönetici ayrı oturumda ilanı inceler ve onaylar. | Yeni ilan yönetici onayının ardından keşif ekranında görünür. |

## Alternatif akışlar

- Toplam bütçeyle tarihsiz aramada sistem tarih ister. Kayıtlarda doğrulanamayan zorunlu bir olanak için açıklama gösterir.
- Model bağlantısı yoksa misafir standart filtrelerle arama yapabilir.
- Fiyat veya müsaitlik değişirse sunucu eski koşullarla talebi kabul etmez. Misafir güncel şartları inceler.
- Kabul edilmiş talep için iptal, karşı taraf onayından sonra tamamlanır. Takvim açılmadan önce başka rezervasyon çakışması denetlenir.

## Demo videosu akışı

[1 dakika 53 saniyelik yerel demo](../output/demo/Bungolive-Yerel-Demo.mp4), uygulamanın gerçek ekranlarından ve Türkçe açıklamalardan oluşur. AI sahnesi çevrimdışı örnek yanıtla çekildi.

| Süre | Gösterilecek ekran |
|---|---|
| 00:00–00:12 | Yerel keşif ekranı ve temsili ilanlar |
| 00:12–00:41 | Türkçe arama, sonuç kartındaki kaynak ve ilan ayrıntıları |
| 00:41–01:11 | Tarihli toplam fiyat ve misafirin gönderdiği talep |
| 01:11–01:39 | İşletmeci paneli ve talebin kabulü |
| 01:39–01:53 | Yeni ilanın yönetici incelemesi |

Kayıtta yalnız demo hesaplarını ve sentetik ilan verisini göster. Parola ve API anahtarı girişlerini kayıt dışında yap.
