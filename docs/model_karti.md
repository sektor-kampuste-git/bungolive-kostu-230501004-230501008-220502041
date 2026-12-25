# Bungolive model kartı

- **Değerlendirme tarihi** 25 Aralık 2026
- **AI araması** Groq üzerinde `openai/gpt-oss-20b`, Türkçe tercih çıkarımı
- **Ayarlar** `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` üzerinden OpenAI uyumlu sohbet istemcisi

## Amaç ve veri

Model arama metninden kişi sayısını, tarihleri, bütçeyi ve zorunlu olanakları çıkarır. Arama metni model sağlayıcısına gönderilir. Model çağrısı hesap bilgilerini, rezervasyon kayıtlarını, ilan koleksiyonunu veya sağlayıcı anahtarını model girdisine eklemez. Kullanıcı arama kutusuna kişisel bilgi yazmamalıdır. Demo dört sentetik ilan, temsili görseller ve sentetik takvim kayıtlarıyla başlar.

## Karar ve kaynaklar

1. [Pydantic şeması](../ai_schemas.py) model çıktısını doğrular. Uygulama, açıkça yazılan bazı kişi ve bütçe ifadelerini doğrudan metinden korur.
2. [Arama kodu](../search.py) kapasiteyi, güncel takvimi, bütçeyi ve zorunlu olanakları veritabanı üzerinden uygular. Belirsiz olanak zorunlu eşleşme sayılmaz.
3. [RAG kodu](../rag.py) aday ilanların açıklaması, evcil hayvan politikası ve olanak parçaları üzerinde TF-IDF kullanır. En fazla üç ilan, her biri kendi kaynak parçasından oluşturulan açıklama ile sunulur. Kartta ilan kimliği, parça numarası ve güncelleme tarihi görünür.
4. Rezervasyon talebi misafir onayı ile açılır. Fiyat ve müsaitlik sunucuda yeniden kontrol edilir. Kabul kararı işletmeciye aittir.

## Kanıtlar ve sınırlar

- Sentetik eval setinde 30 vaka ve 5 zorlayıcı vaka bulunur. Sonuçlar, model ve commit bilgisiyle [README’de](../README.md#sonuç-tablosu) listelenir. Çevrimdışı koşu taklit yanıtlarla uygulama davranışını doğrular. Canlı ve hedefli koşuların kapsamı raporlarda belirtilir.
- Model bir koşulu atlayabilir veya fazla genel yorumlayabilir. Belirli bölgelerdeki gerçek ilan kalitesi, öneri kapsamı ve kullanıcı eğilimleri ölçülmedi. İnsan hakemi kalibrasyonu ve OpenRouter entegrasyon testi açık.
- Sağlayıcı kotasında veya bağlantı hatasında standart filtreler kullanılabilir. Gerçek kullanıcı pilotu açılmadan önce veri aktarımı, saklama süreleri ve aydınlatma metni değerlendirilmeli.

## Yönetişim değerlendirmesi

Ders prototipi için ön sınıflandırma, **yüksek risk kapsamı beklenmeyen, kullanıcıyla doğrudan etkileşim nedeniyle şeffaflık gerektirebilen öneri sistemi** şeklindedir. Amaç konaklama keşfidir. Kullanım biçimi belirlenirken AB AI Act Madde 6 ve Ek III kapsamları ile doğrudan etkileşimi açıklayan Madde 50(1) dikkate alındı. Arayüzde AI araması belirtilir ve demo görselleri temsili olarak işaretlenir. AB’de gerçek kullanıma geçilirse rol, yer, kapsam ve güncel kurallar yeniden kontrol edilir. Dijital Omnibus sonrasındaki uygulama tarihleri için Komisyon takvimi esas alınır. [AB AI Act](https://eur-lex.europa.eu/legal-content/EN/ALL/?uri=OJ%3AL_202401689), [Komisyon uygulama takvimi](https://ai-act-service-desk.ec.europa.eu/en/ai-act/eu-ai-act-implementation-timeline), [Madde 50 kılavuzu](https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=OJ%3AC_202606005)
