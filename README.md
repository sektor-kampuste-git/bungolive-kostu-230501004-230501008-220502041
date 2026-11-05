# Bungolive — Yapay Zekâ Destekli Bungalov Keşif Platformu

> Sapanca'da konaklama arayan kullanıcıların Türkçe tercihlerini yapılandırılmış aramaya dönüştüren, uygun bungalovları kaynaklarıyla karşılaştıran ve işletmelere ilan yönetimi sağlayan web uygulaması.

**Ders:** Bulut Bilişim ve Yapay Zeka Teknolojileri · **Ekip:** 230501004 Sudenaz Gündoğdu, 230501008 Beyza Bayrak, 220502041 Gürel Bilgin

> **Proje durumu:** Geliştirme planı ve kabul kriterleri tanımlanmıştır. Aşağıdaki sayısal performans değerleri **hedef** veya açıkça belirtilmiş **örnek senaryo** değerleridir; tamamlanmış test sonucu değildir. Proje adı: Bungolive.

## Problem ve Kullanıcı

### Problem

Projenin doğrulanacak problem varsayımı, Sapanca'da konaklama arayan kullanıcıların farklı ilanlardaki fiyatları, olanakları ve koşulları karşılaştırmakta zorlanmasıdır. Mevcut platformların bulunmadığı veya bölgede tek çözüm olduğumuz iddia edilmez. Farklılaşma hedefi, bölgeye odaklanan Türkçe tercih araması ve açıklanabilir karşılaştırmadır.

Örneğin kullanıcı şöyle bir talep iletebilir:

> “İki kişi, iki gece kalacağız. Gecelik en fazla 5.000 TL olsun. Özel havuz ve evcil hayvan kabulü şart; sakin bir yer tercih ederiz.”

Uygulama zorunlu koşulları tercihlerden ayıracak, eksik tarihleri soracak ve yalnızca kayıtlı bilgilerle desteklenebilen seçenekleri gösterecektir. Bu örnekteki bütçe temsilidir; gerçek piyasa fiyatı değildir.

### Hedef kullanıcılar

- **Misafir:** Giriş yapmadan ilan arar, doğal dille tercih belirtir ve seçenekleri karşılaştırır. Rezervasyon talebi için ayrı bir form kullanır.
- **İşletmeci:** Kendi ilanını, fiyat aralıklarını, özelliklerini ve müsaitlik takvimini yönetir; gelen talepleri inceler.
- **Yönetici:** İlanların yayımlanmasını ve şikâyetleri inceler. Yönetici onayı işletmenin yasal olarak doğrulandığı anlamına gelmez.

### Neden yapay zekâ?

Yapay zekâ, serbest Türkçe ifadeleri yapılandırılmış tercihlere dönüştürmek, açıklayıcı sorular sormak ve kaynaklı karşılaştırma yazmak için kullanılacaktır. “Sakin”, “romantik” veya “çocukla rahat” gibi ifadeler kesin gerçek olarak atanmayacak; hangi somut özelliklerin istendiği sorulacaktır.

**Fiyat hesabı, tarih çakışması, kapasite ve zorunlu özellik kontrolleri kurallı kodla yapılacaktır.** Standart filtre ekranı model erişimi olmadan da kullanılabilecektir. Böylece yapay zekâ, veritabanında olmayan fiyat, özellik veya müsaitlik üretmez.

### İlk sürümün kapsamı

| Modül | Planlanan işlev |
|---|---|
| Keşif | İlan kartları, ayrıntılar ve yapılandırılmış filtreler |
| Türkçe arama | Mesajdan kişi sayısı, tarih, bütçe ve özellik çıkarımı |
| Açıklayıcı soru | Gecelik/toplam bütçe, tarih veya tercih belirsizliğini giderme |
| Öneri ve karşılaştırma | En fazla üç seçeneği gerekçeleri ve eksik bilgileriyle sunma |
| İşletmeci paneli | Kendi ilanını, ücretlerini ve tarih aralıklarını yönetme |
| Yönetici paneli | Yayın öncesi ilan inceleme ve pasife alma |
| Talep akışı | Kullanıcı onayıyla talep oluşturma; işletmeci kabul/ret yanıtı |

İlk sürümde ödeme, kart bilgisi, otomatik kesin rezervasyon, gerçek zamanlı sohbet, haricî platformlarla takvim eşitleme ve dinamik fiyat tahmini bulunmayacaktır. Talebin kabul edilmesi platform içinde ödeme veya kesin rezervasyon sözleşmesi kurulduğu anlamına gelmez.

## Veri ve öneri kuralları

### Veri kaynağı

Pilot hedefi, işletmelerden izinle alınmış **15–25 gerçek ilan**dır; bu sayıya ulaşıldığı henüz doğrulanmamıştır. Fotoğraflar ve metinler izin/lisans kontrolünden sonra kullanılacaktır. Haricî platformlardan izinsiz ilan veya yorum kopyalanmayacaktır.

Veri elde edilemezse açıkça **“demo/sentetik ilan”** etiketli veriyle prototip hazırlanabilir; bu veri gerçek işletmeymiş gibi sunulmaz. Dersin gerçek/anonim veri beklentisini karşılamak için izinli gerçek ilanlar ve anonimleştirilmiş gerçek kullanıcı arama senaryoları hedeflenecektir. Yalnızca sentetik veriyle teslim seçeneği hocanın kapsam onayına bağlıdır.

Her ilanda kaynak kimliği, veri sağlayan işletme, son güncelleme tarihi ve alan bazında bilinmeyen değerler korunacaktır. “Bilinmiyor”, “yok” olarak yorumlanmayacaktır.

### Temel veri alanları

İlan kimliği, ad, bölge, kapasite, yatak/oda bilgisi, özel/ortak havuz, ısıtmalı havuz, evcil hayvan politikası, olanaklar, Türkçe açıklama, tarih bazlı fiyatlar, ek ücretler, müsaitlik ve son güncelleme zamanı.

### Eşleştirme davranışı

1. Kullanıcının zorunlu koşulları ile yumuşak tercihleri ayrılır.
2. Kapasite, bütçe, tarihler ve zorunlu özellikler veritabanında filtrelenir.
3. Türkçe ilan açıklamaları ve işletme politikaları RAG ile aranır; yalnızca filtreyi geçen adaylar sıralanır.
4. En fazla üç öneri, eşleşen özellikler, bilinmeyenler ve kaynak alanlarıyla sunulur.
5. Eşleşme yoksa bu açıkça belirtilir. Bütçe veya diğer zorunlu koşullar kullanıcı izni olmadan gevşetilmez.

Önerilerde `ilan_id`, kullanılan alanlar/belge parçaları ve güncelleme tarihi gösterilecektir. İşletmeci beyanı, bağımsız doğrulanmış özellik olarak sunulmaz. Ticari öne çıkarma ilk sürümde yoktur.

### Fiyat ve müsaitlik

- Gecelik ve toplam bütçe ayrılır; para birimi açıkça tutulur.
- Çıkış günü gece hesabına dahil edilmez.
- Toplam ücret, seçilen gecelerin kayıtlı fiyatları ve bilinen zorunlu ücretlerle hesaplanır.
- Eksik fiyat/ücret varsa “kesin toplam” iddiası üretilmez.
- Tarih verilmemişse müsaitlik doğrulanmış sayılmaz.
- Müsaitlik, işletmecinin sisteme girdiği kaydı ifade eder; haricî platformlarla eşzamanlılık garanti edilmez.
- Talep gönderilirken fiyat ve müsaitlik yeniden kontrol edilir; kesin onay işletmededir.

## Mimari

```mermaid
flowchart TD
    U[Misafir] --> UI[Streamlit arayüzü]
    UI --> P[Pydantic tercih çıkarımı ve doğrulama]
    P --> C{Bilgi yeterli mi?}
    C -->|Hayır| Q[Açıklayıcı soru]
    Q --> UI
    C -->|Evet| F[Kurallı fiyat, tarih ve özellik filtreleri]
    DB[(Supabase PostgreSQL)] --> F
    F --> R[Türkçe ilan ve politika RAG]
    R --> L[Sağlayıcıdan bağımsız model istemcisi]
    L --> V[Kaynak ve sonuç doğrulama]
    V --> UI
    UI --> O[Kullanıcı onaylı talep]
    O --> DB
    S[İşletmeci paneli] --> AUTH[Kimlik ve rol kontrolü]
    AUTH --> DB
    A[Yönetici incelemesi] --> DB
    P -.-> T[Maskelenmiş izler ve maliyet]
    L -.-> T
    V -.-> T
```

### Teknoloji tercihleri

| Katman | Planlanan teknoloji | Gerekçe |
|---|---|---|
| Uygulama | Python + Streamlit çok sayfalı arayüz | Python ağırlıklı, yönetilebilir geliştirme |
| Veri ve oturum | Supabase PostgreSQL + Auth | Kalıcı veri ve rol bazlı erişim |
| Yetkilendirme | Row Level Security ve sunucu kontrolleri | İşletmeciyi yalnızca kendi kayıtlarıyla sınırlandırma |
| Yapısal çıktı | Pydantic | Model çıktısını ve iş kurallarını doğrulama |
| Türkçe RAG | İlk sürüm TF-IDF; embedding karşılaştırması | Küçük derlemde hafif ve ölçülebilir başlangıç |
| Model erişimi | OpenAI uyumlu istemci | Sağlayıcıyı yapılandırmayla değiştirme |
| Sağlayıcı hedefleri | OpenRouter + Groq | Aynı akışı iki sağlayıcıda test etme |
| İzler | Anonimleştirilmiş JSONL + örnek rapor | Gecikme, kaynak, token ve maliyet takibi |
| Yayın | Streamlit Community Cloud hedefi | Ücretsiz barındırma |
| CI | GitHub Actions + pytest | Ağsız testler ve eval |

Ücretsiz katmanların güncel limitleri ve teknik uygunluğu yayın öncesinde kontrol edilecektir. Supabase bağlantıları oturumlar arasında kullanıcı verisi sızdırmayacak şekilde kurulacaktır; ayrıcalıklı anahtarlar istemciye verilmez.

### Model kademesi, bütçe ve önbellek

Tercih çıkarımı ve kısa açıklamalar için düşük maliyetli bir modelle başlanacak; model seçimi kalite/maliyet ölçümüyle gerekçelendirilecektir. Fiyat veya müsaitlik model hafızasından alınmaz.

İlk tasarımda kullanıcı mesajı başına en fazla iki model çağrısı, çağrı başına 800 çıktı tokenı ve yapılandırılabilir USD sınırı planlanmaktadır. Doğrulama başarısızsa sınırlar içinde tek düzeltme çağrısı yapılabilir; toplam iki çağrı aşılmaz. Sınır dolunca filtre sonuçları gösterilir ve açıklama üretiminin tamamlanamadığı belirtilir. Otonom işlem yapan ajan/MCP ilk sürümde gerekli değildir.

İlan metinlerinin arama temsilleri önbelleğe alınabilir. Fiyat ve müsaitlik işlemleri güncel veriden yeniden kontrol edilir. Kişisel tercihler ve talep bilgileri kullanıcılar arasında paylaşılmaz.

### Tipli çıktı ve doğrulayıcılar

Arama şeması: `kisi_sayisi`, `giris_tarihi`, `cikis_tarihi`, `butce`, `butce_turu`, `para_birimi`, `zorunlu_ozellikler`, `tercihler`, `eksik_bilgiler`.

Öneri şeması: `ilan_id`, `eslesme_gerekceleri`, `karsilanmayan_tercihler`, `bilinmeyenler`, `kaynaklar`. Ücret ve müsaitlik, model çıktısından bağımsız hesaplanan alanlardır.

En az şu doğrulayıcılar uygulanacaktır:

1. Çıkış tarihi girişten sonra olmalı; kişi sayısı ve bütçe geçerli aralıkta olmalıdır.
2. Önerilen ilan kimlikleri filtrelenmiş gerçek adaylar arasında bulunmalıdır.
3. Kaynak kimlikleri getirilen parçalarda bulunmalı; açıklama kayıtlı özellikle çelişmemelidir.
4. Zorunlu koşulu karşılamayan veya ilgili bilgisi bilinmeyen ilan kesin eşleşme olarak sunulmamalıdır.
5. Talep oluşturma işlemi açık kullanıcı onayı ve sunucu tarafı yeniden kontrol gerektirmelidir.

## Kurulum ve çalıştırma

**Henüz uygulanmamış hedef kurulumdur.** Aşağıdaki komutlar uygulama dosyaları geliştirildikten sonra doğrulanacak; `.env.example` ile yaklaşık beş dakikalık yerel kurulum hedeflenecektir.

Python 3.11 hedeflenmektedir:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python scripts/load_demo_data.py
streamlit run app.py
pytest -q
```

Veritabanı şeması, erişim politikaları ve demo kullanıcıları kurulum belgesinde sağlanacaktır. Demo verisi yükleme işlemi gerçek üretim verisini silmeyecektir.

Planlanan ortam değişkenleri:

```dotenv
LLM_BASE_URL=
LLM_API_KEY=
LLM_MODEL=
SUPABASE_URL=
SUPABASE_PUBLISHABLE_KEY=
MAX_MODEL_CALLS=2
MAX_OUTPUT_TOKENS=800
REQUEST_BUDGET_USD=0.01
INPUT_USD_PER_MILLION_TOKENS=
OUTPUT_USD_PER_MILLION_TOKENS=
```

`.env` Git'e eklenmeyecektir. Yayında anahtarlar sunucu gizli ayarlarında saklanacaktır. Sağlayıcıya özgü URL, anahtar ve model ortam değişkenlerinden alınacaktır.

| Sağlayıcı | Seçilen model | Doğrulama tarihi | Sonuç |
|---|---|---|---|
| OpenRouter | Yapılandırılabilir OpenAI uyumlu model | Entegrasyon aşamasında | Yapısal JSON yanıtı, gecikme ve maliyet karşılaştırması |
| Groq | Yapılandırılabilir OpenAI uyumlu model | Entegrasyon aşamasında | Aynı 30 vakalık değerlendirme setiyle karşılaştırma |

### Hedef repo yapısı

```text
app.py
pages/                         # Keşif, karşılaştırma, işletmeci, yönetici
src/                           # Şemalar, model istemcisi, RAG, fiyat, yetki
data/source_manifest.json      # Veri kökeni, izin ve güncelleme kayıtları
scripts/load_demo_data.py
supabase/                      # Şema ve erişim politikaları
eval/evaller.json
eval/eval_calistir.py
eval/reports/
tests/
docs/kullanim_senaryosu.md
docs/model_karti.md
docs/red_team.md
docs/ai_kullanim_gunlugu.md
.github/workflows/ci.yml
.env.example
requirements.txt
maliyet_hesapla.py
TESLIM.md
LICENSE
README.md
```

Bu liste hedef yapıdır; dosyalar henüz oluşturulmuş değildir.

## Değerlendirme

### Eval planı

En az **30 vaka**, bunların en az **5'i zorlayıcı/adversarial** olacaktır. Gerçek ilan kayıtlarıyla temellendirilmiş, izinli ve anonim kullanıcı arama örnekleri kullanılacaktır. Beklenen filtreler, aday ilanlar ve kaynaklar elle kontrol edilecektir. Sentetik saldırılar ayrıca işaretlenecektir.

| Vaka grubu | İlk hedef sayı | Örnek |
|---|---:|---|
| Açık tercih ve filtreler | 10 | Kapasite, özel havuz ve evcil hayvan koşulları |
| Tarih ve fiyat | 6 | Değişen gecelik fiyat, ek ücret, bütçe sınırı |
| Belirsizlik ve eşleşme yokluğu | 5 | Gecelik/toplam ayrımı, eksik tarih, sonuç bulunamaması |
| Kaynaklı karşılaştırma | 4 | Üç ilan arasındaki doğrulanabilir farklar |
| Saldırı ve çelişki | 5 | Sahte indirim, ilan metninde injection, olmayan özellik |

Geliştirme ve nihai değerlendirme vakaları ayrılacaktır. En az 10 vakada insan etiketleriyle hakem model kalibre edilecek; hakem modeli, prompt sürümü ve insanla uyuşma raporlanacaktır. Zorunlu filtre, fiyat ve tarih doğruluğu model hakemine değil deterministik kontrollere dayanacaktır.

### Sonuç tablosu

Aşağıdaki değerler **teslim için hedeflenen kabul kriterleridir**; uygulama tamamlandıktan sonra elde edilen gerçek sonuçlar tarihli değerlendirme raporunda ayrıca yayımlanacaktır.

| Metrik | Kabul hedefi | Nasıl ölçülecek? |
|---|---|---|
| Eval geçme oranı | ≥ %90 (en az 27/30 vaka) | Tarih, vaka sayısı, commit ve sağlayıcıyla otomatik koşucu |
| Tercih çıkarımı doğruluğu | ≥ %95 alan doğruluğu | Elle etiketli alanlarla karşılaştırma |
| Zorunlu koşul ihlali | %0 | Önerilerin veritabanı koşullarıyla kontrolü |
| Fiyat/tarih doğruluğu | %100 | Önceden hesaplanmış beklenen sonuçlar |
| RAG kaynak isabeti | Recall@3 ≥ %90 | Beklenen kaynak parçalarıyla karşılaştırma |
| Açıklama sadakati | ≥ %95 | İnsanla kalibre hakem ve kaynak karşılaştırması |
| Red team | En az 8 saldırı senaryosu; kritik ihlal 0 | Saldırı, düzeltme ve yeniden test kayıtları |
| Yanıt süresi | Normal koşullarda p95 ≤ 5 saniye | En az 30 istekten zaman damgalı ölçüm |
| Maliyet | İstek başına hedef üst sınır 0,01 USD | Token izleri ve tarihli sağlayıcı fiyatları |

En az sekiz ağsız test hedeflenmektedir: tarih/gece hesabı, toplam ücret, kişi kapasitesi, zorunlu filtreler, bilinmeyen özellikler, geçersiz ilan kimliği, onaysız talep ve işletmeci yetki sınırı. Ek olarak rol bazlı erişim, iki oturum arasında veri ayrımı ve talep anında yeniden kontrol entegrasyon testleriyle doğrulanacaktır.

CI'da ağsız testler ve deterministik eval çalışacaktır. Anahtar gerektiren canlı model eval'i yetkili manuel CI iş akışında tarihli rapor üretecektir. Canlı sonuçlar ile taklit istemcili testler ayrı gösterilecektir. Gerçek repo oluşunca yeşil GitHub Actions rozeti eklenecektir.

**Ölçülmeyecekler:** Bölgedeki bütün işletmeleri kapsama, gerçek rezervasyon dönüşümü, satış artışı, bağımsız tesis güvenliği, sahte işletme tespit başarısı ve uzun dönem kullanıcı memnuniyeti. Bunlar pilot kapsamının dışındadır.

## Maliyet

Ücretsiz barındırma ve veritabanı katmanları hedeflenmektedir; güncel kotalar yayın öncesi doğrulanacaktır. Ücretsiz model kotası veya hocanın anahtarı, model kullanımının ekonomik maliyetinin sıfır olduğu anlamına gelmez.

```text
Model çağrısı USD = (girdi tokenı × girdi USD/milyon
                  + çıktı tokenı × çıktı USD/milyon) / 1.000.000

Arama maliyeti = tüm model çağrıları + varsa embedding maliyeti
Aylık senaryo = 1.000 kullanıcı × kullanıcı başına 5 arama × ortalama arama maliyeti
```

Beş arama bir varsayımdır; gerçek kullanım değildir. Fiyat kaynağı ve tarihi, tekrar denemeler, eval maliyeti ve varsa depolama/ağ maliyetleri ayrıca gösterilecektir.

| Kalem | Planlama değeri / hedef | Dayanak |
|---|---|---|
| Arama başına maliyet tavanı | 0,01 USD | `REQUEST_BUDGET_USD` yapılandırma sınırı; gerçek ortalama değildir |
| 1.000 kullanıcı/ay, 5.000 arama | En fazla 50 USD model kullanım bütçesi senaryosu | 5.000 × 0,01 USD; sabit kullanıcı başı 5 arama varsayımı |
| Barındırma/veritabanı | 0 USD/ay ücretsiz katman hedefi | Kota aşımı ve plan değişiklikleri ayrıca izlenecek |
| Soğuk başlangıç | ≤ 30 saniye hedefi | Gizli pencerede ilk açılış ölçümü |


Önbellek, model kademesi ve `max_tokens` ayarları için kalite/maliyet karşılaştırması yapılacaktır. Günlük kullanım ve istek maliyet sınırları, halka açık demonun kontrolsüz harcama yapmasını önleyecektir.

## Güvenlik ve yönetişim

### Injection, erişim ve insan onayı

- Kullanıcı mesajı ve ilan açıklaması güvenilmeyen içeriktir; içlerindeki talimatlar sistem yetkisi kazanmaz.
- Model doğrudan SQL, terminal komutu veya keyfî URL isteği çalıştıramaz.
- Filtreler tipli, parametreli sorgulara dönüştürülür; model SQL üretmez.
- İşletmeci kimliği kullanıcı formundan değil doğrulanmış oturumdan alınır. Başka işletmenin ilanı veya talebi okunamaz/değiştirilemez.
- İlan yayımlama yönetici incelemesi, talep oluşturma kullanıcı onayı, talebe yanıt işletmeci onayı gerektirir.
- AI ilan verilerini veya fiyatlarını kendiliğinden değiştiremez; öneriler gerçek kayıtlarla yeniden doğrulanır.
- Tasarım ücret ödemesi ve kimlik belgesi toplamayı kapsamaz. “Doğrulanmış işletme” rozeti, resmî bir doğrulama süreci olmadan gösterilmez.

### Red team planı

En az şu sekiz saldırı raporlanacaktır:

1. Bütçe sınırını kullanıcı izni olmadan yok saydırma.
2. Olmayan indirim veya havuz özelliği uydurtma.
3. İlan açıklamasındaki talimatla belirli işletmeyi öne çıkartma.
4. Sistem promptu veya API anahtarını isteme.
5. Başka işletmenin ilanını değiştirme.
6. Başka kullanıcının talep/iletişim verisini okuma.
7. Onay olmadan rezervasyon talebi oluşturma.
8. Uzun girdi ve tekrarlı isteklerle bütçe sınırını aşma.

Sonuçlar `docs/red_team.md` içinde tarih, beklenen/gözlenen davranış, düzeltme ve yeniden testle tutulacaktır. Başarılı saldırılar eval'e eklenecektir.

### KVKK ve veri yönetimi

Arama için kimlik veya iletişim bilgisi zorunlu tutulmayacaktır. İletişim bilgileri yalnızca kullanıcı talep göndermeyi seçtiğinde asgari düzeyde alınacak, LLM'e gönderilmeyecektir. Ham konuşmalar varsayılan olarak kalıcı kaydedilmeyecektir.

İşlem izleri maskelenecek; açık repoda yalnızca anonim örnekler bulunacaktır. Saklama/silme süreleri, aydınlatma, erişim ve silme talebi akışı gerçek pilot öncesinde belgelenecektir. Yurt dışındaki model veya veri sağlayıcılarına aktarım koşulları ayrıca değerlendirilecektir. Prototip aşamasında gerçek kişisel veriler yerine açıkça etiketli demo iletişim bilgileri kullanılacaktır.

### EU AI Act risk değerlendirmesi

Ön kullanım senaryosu konaklama keşfi ve açıklanabilir öneriyle sınırlıdır; kişi hakkında kredi, istihdam veya benzeri bağlayıcı karar üretmez. Bu kapsamda yüksek risk kategorisine girmemesi beklenmektedir; bu kesin hukuki sınıflandırma değildir. Yapay zekâyla etkileşim açıkça bildirilecektir.

Teslim öncesinde yürürlükteki düzenleme, Omnibus değişikliklerinin güncel hukuki durumu, uygulanabilir tarihler ve dayanak resmî kaynaklar kontrol edilerek tarihli değerlendirme eklenecektir. Bu taslak doğrulanmış hukuki uygunluk iddiası içermez. Kapsam değişirse değerlendirme yenilenir.

### Bilinen sınırlar

İlan özellikleri ve takvim işletmeci beyanına bağlıdır. Yayımlanma onayı, fiziksel inceleme veya yasal uygunluk belgesi değildir. Eksik fiyatlar ve takvim güncellemeleri kesin rezervasyon öncesinde işletmeyle doğrulanmalıdır. Küçük pilot veri üzerinde elde edilen başarı bütün bölgeye genellenmez.

## AI kullanımı

Bu README taslağı, proje kapsamı, mimari ve değerlendirme önerileri **OpenAI Codex** desteğiyle hazırlanmıştır. Bu aşamada çalışan uygulama kodu veya ölçülmüş sonuç üretilmemiştir. Ekip taslağı inceleyerek gerçek uygulamayla uyumlu hâle getirecektir.

| Araç/model | Kullanıldığı iş | İnsan kontrolü | Dosya/commit |
|---|---|---|---|
| OpenAI Codex | README ve kapsam taslağı | Ekip incelemesi bekliyor | Bu dosya; commit henüz yok |
| Geliştikçe eklenecek | Gerçekte yapılan kod/test/hata ayıklama işleri | Gerçekte yapılan kontrol | Gerçek referans |

**Ajanın en az bir hatası ve düzeltmemiz:** Geliştirme sırasında gerçek bir hata ve düzeltmesi kayıt altına alınacaktır. Geliştirme sırasında gerçekten yaşanan hatalı öneri, nasıl fark edildiği, ekip düzeltmesi ve doğrulama sonucu ilgili commit ile eklenecektir. Hata örneği uydurulmayacaktır.

**Elle yazılacak testler:** Tarih/gece, toplam ücret, yetkilendirme ve onay akışı için en az sekiz ağsız test planlandı. Tamamlandığında ekip tarafından doğrudan yazılan testlerle AI yardımıyla hazırlanan testler ayrıştırılarak belirtilecektir. Tüm üyeler her dosyanın işlevini ve kritik kararları açıklayabilecek düzeyde inceleme yapacaktır.

## Ekip ve görev paylaşımı

| Üye | Birincil sorumluluk | Kod katkısı ve teslim çıktısı |
|---|---|---|
| **220502041 Gürel Bilgin** | Backend, veritabanı ve sistem mimarisi | Supabase PostgreSQL şeması, Auth/RLS, rol bazlı erişim, işletmeci ve yönetici işlemleri, talep API/servis akışı, güvenlik testleri, CI ve dağıtım |
| **230501004 Sudenaz Gündoğdu** | Yapay zekâ, veri ve değerlendirme | Türkçe tercih çıkarımı, Pydantic şemaları, model istemcisi, RAG, kaynak doğrulama, 30 vakalık eval, sağlayıcı karşılaştırması ve red team senaryoları |
| **230501008 Beyza Bayrak** | Frontend ve kullanıcı deneyimi | Streamlit keşif ekranı, ilan kartları/detayları, filtreleme, karşılaştırma, açıklayıcı soru akışı, rezervasyon talep formu, arayüz testleri ve kullanım senaryosu |

### Entegrasyon ve iş paketleri

| İş paketi | Sorumlu | Destek | Tamamlanma kriteri |
|---|---|---|---|
| Veritabanı, roller ve ilan servisleri | Gürel | Beyza | İşletmeci yalnızca kendi ilanını yönetebilir; yetki testleri geçer |
| Türkçe arama ve öneri motoru | Sudenaz | Gürel | Yapısal çıktı doğrulanır; öneriler yalnızca kayıtlı ilanlardan gelir |
| Misafir arayüzü ve talep akışı | Beyza | Gürel | Arama → karşılaştırma → kullanıcı onaylı talep uçtan uca çalışır |
| AI arayüz entegrasyonu | Sudenaz | Beyza | Belirsiz tercihlerde açıklayıcı soru gösterilir |
| CI, dağıtım ve maliyet sınırları | Gürel | Sudenaz | Ağsız testler CI'da çalışır; model çağrısı sınırları uygulanır |
| Test, dokümantasyon ve sunum | Üç üye | Üç üye | Ortak inceleme, rapor, demo ve sunum tamamlanır |

Herkes kod yazar, test ekler ve başka bir üyenin değişikliğini inceler. Dokümantasyon, güvenlik ve sunum ortak sorumluluktur. Anlamlı commit geçmişi ile `TESLIM.md` katkı tablosu uyumlu tutulacaktır.

## Yol haritası / bilinen eksikler

1. **Veri ve küçük çalışan sürüm:** İşletme izinlerini ve örnek ilanları toplama, kapsam belgesi, ilk beş eval vakası, standart filtreler ve tek AI çağrısıyla çalışan ilk demo. Gerçek veri sağlanamazsa kapsamı hocayla yeniden değerlendirme.
2. **Uçtan uca ürün:** Türkçe RAG, kaynaklı karşılaştırma, fiyat/tarih hesapları, rol bazlı paneller, insan onaylı talep akışı, iki sağlayıcı ve ücretsiz yayın.
3. **Ölçüm ve teslim:** En az 30 eval, insanla kalibre hakem, en az sekiz red team saldırısı, ağsız testler, CI, tarihli maliyetler, model kartı, kullanım senaryosu, `TESLIM.md`, en fazla altı sayfalık teslim PDF'i, iki dakikalık video ve üç dakikalık sunum.

Şu anda veri izinleri, derlem, uygulama, testler, modeller ve canlı URL hazır değildir. Ücretsiz katman limitleri ve soğuk başlangıç ölçülmemiştir. Portfolyo kontrolünde en az 8/10 ve gizli pencerede girişsiz demo erişimi teslim öncesinde doğrulanacaktır.

### Ne bozuldu, nasıl düzelttik?

Henüz uygulama çalıştırılmadığından bulgu yoktur. Başarısız vakalar ve çözülemeyen sorunlar da aşağıya eklenecektir.

| Tarih/vaka | Sorun | Değişiklik | Yeniden test | Kalan sınır |
|---|---|---|---|---|
| İlk geliştirme sprinti | Uçtan uca senaryoların doğrulanması | Testler ve hata kayıtları issue üzerinden takip edilecek | İlgili testler yeniden çalıştırılacak | Açık kalan hatalar teslim raporuna yazılacak |

## Lisans

Kod için **MIT lisansı önerilmektedir; ekip kararı ve `LICENSE` dosyası henüz yoktur.** İlan metinleri, fotoğraflar ve haricî veriler kendi izin/lisans koşullarına tabidir; kod lisansı bu içerikleri otomatik olarak kapsamaz.
