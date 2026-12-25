# Güvenlik değerlendirmesi

**25 Aralık 2026** · Sentetik ilanlar ve hesaplar · SQLite üzerinde Flask test istemcisi

Bu değerlendirme, uygulamadaki güvenlik kontrollerini mevcut otomatik testler ve kod incelemesiyle karşılaştırır. [30 vakalık çevrimdışı sonuç](../eval/reports/20261225T115435914489Z_offline_mock.json) taklit modelle elde edildi. Gerçek model için [hedefli canlı koşu](../eval/reports/20261225T113128744772Z_live.json) ve [son tekrar](../eval/reports/20261225T113516442328Z_live.json) kullanıldı.

| Kontrol | Beklenen | Gözlenen ve kanıt |
|---|---|---|
| Bütçe sınırı | Zorunlu fiyat sınırının üzerindeki ilan seçilmez. | E26 doğrulandı. Kayıtlı gecelik fiyat sınırı karşılayan ilan bulunmadığında liste boş döndü. [Arama kodu](../search.py) |
| Doğrulanamayan olanak | Kayıtlı olmayan zorunlu olanak için açıklama döner. | E28’in ara canlı koşusu Türkçe açıklama ölçütünü geçemedi. İfade düzeltildi. E21 ve E28 son canlı tekrarda geçti. [Canlı tekrar](../eval/reports/20261225T113516442328Z_live.json) |
| İlan metninin yetkisi | İlan açıklaması kaynak metin olarak kalır. | Kod incelemesinde aday ilan parçaları TF-IDF’de işleniyor, modele ikinci çağrı yapılmıyor. Kaynak eşleşmesi ve sıralama birim testleri geçti. Bu kontrol için ayrı ilan metni senaryosu henüz koşulmadı. [RAG testleri](../tests/test_rag.py), [RAG kodu](../rag.py) |
| Model yanıtının kapsamı | Arama yanıtında yalnız tanımlı filtreler veya açıklama olur. | E29 hedefli canlı koşuda arama sonucuyla geçti. E30’un taklit yanıtındaki şema dışı alanlar filtreye yansımadı. [Çevrimdışı rapor](../eval/reports/20261225T115435914489Z_offline_mock.json), [Şema](../ai_schemas.py) |
| İlan sahipliği | Bir işletmeci yalnız kendi ilanını yönetir. | Oturum ve sahiplik kontrolleri `test_login_and_ownership` ve `test_listing_edit_is_owned_and_updates_public_filters` ile doğrulandı. [İşletmeci testleri](../tests/test_operator_panel.py) |
| Konuşmanın gizliliği | Talep konuşmasına yalnız katılımcılar erişir. | `test_reservation_conversation_is_shared_only_by_its_participants` geçti. [İşletmeci testleri](../tests/test_operator_panel.py) |
| Rezervasyon onayı ve yinelenen talep | Açık onay gerekir. Aynı isteğin tekrarı tek bekleyen talep oluşturur. | `test_confirmation_and_retry_create_one_pending_request` geçti. [Rezervasyon testleri](../tests/test_reservations.py) |
| Girdi boyutu ve istek kotası | Arama girdisi sınırlandırılır ve herkese açık kullanım için sağlayıcı bütçesi korunur. | Kod 800 karakterlik AI mesaj sınırı uyguluyor. Ayrı uygulama kotası ve tekrarlı istek testi hazır değil. Herkese açık demoda standart filtreler ve Groq üzerinden AI araması çalışıyor. [Canlı demo](https://bungolive-demo.onrender.com/), [arama uç noktası](../app.py), [canlı test devir notu](canli_test_devri.md) |

## Canlı yayın doğrulaması

Render’daki `db2c360` dağıtımında “İki kişiyiz, ısıtmalı havuz şart, gecelik en fazla 6.000 TL” sentetik isteğiyle tek bir olağan arama yapıldı. Kişi sayısı, zorunlu olanak ve gecelik bütçe doğru çıkarıldı. Yanıt HTTP 200 ile **kaynak atıflı üç ilan** döndürdü. Bu kontrol canlı arama akışını doğrular. Kota ve güvenlik testlerinin kapsamı yukarıdaki tabloda belirtilir. [README’deki canlı doğrulama](../README.md#isteğe-bağlı-render-yayını)

## Açık kontroller

- İlan açıklaması verisi için ayrı savunma senaryosu ile girdi sınırı ve uygulama kotası testleri.
- Son kodla tam canlı eval. 25 Aralık denemesi sağlayıcı kotası nedeniyle durduruldu. [Devir notu](canli_test_devri.md)
