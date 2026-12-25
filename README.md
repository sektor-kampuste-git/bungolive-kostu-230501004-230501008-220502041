# Bungolive — Yapay Zekâ Destekli Bungalov Keşif Platformu

>BungoLive, Sapanca’da konaklama arayan kullanıcıların ihtiyaçlarına uygun bungalovları keşfetmesini ve karşılaştırmasını amaçlayan, yapay zekâ destekli bir web uygulamasıdır. Kullanıcıların Türkçe olarak belirttiği bütçe, tarih, kişi sayısı ve olanak tercihlerini yapılandırılmış arama kriterlerine dönüştürerek ilan verilerine dayalı, gerekçeli öneriler sunmayı hedefler. İşletmelere ise ilanlarını, fiyatlarını, müsaitlik bilgilerini ve konaklama taleplerini tek bir panel üzerinden yönetme imkânı sağlamayı amaçlar.

**Ders:** Bulut Bilişim ve Yapay Zeka Teknolojileri
**Ekip:** 230501004 Sudenaz Gündoğdu, 230501008 Beyza Bayrak, 220502041 Gürel Bilgin

**Teslim biçimi:** Yerel uygulama · **Video (en fazla 2 dk):** Hazırlanacak · **Canlı demo:** Askıda

## Yerel prototipi çalıştırma

Üç rollü yerel demoyu çalıştırmak için repoyu varsayılan `main` dalından klonla. Bu repo özel olduğu için GitHub hesabının erişimi olmalı. Python 3.13 ile doğrulanan kurulum için PowerShell’de proje klasöründe şu komutları çalıştır:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app run
```

Tarayıcıda [http://127.0.0.1:5000](http://127.0.0.1:5000) adresini aç.
İlk açılışta `instance/bungolive.sqlite3` dosyasına dört sentetik ilan ve ilan başına 180 günlük fiyat ve müsaitlik kaydı eklenir. Yerel demo için bir bulut hesabı, PostgreSQL sunucusu veya API anahtarı gerekmez. SQLite kullanmak için `BUNGOLIVE_DATABASE_URL` değerini boş bırak.
Tarihli aramada çıkış günü hariç tutulur ve toplam fiyata kayıtlı temizlik ücreti eklenir.
Gecelik bütçe, tarihli aramada kalınan her geceye uygulanır. Tarihsiz aramada ilanın gecelik fiyatı kullanılır.
Misafirler iki veya üç ilanın kapasitesini, fiyatını, temizlik ücretini, olanaklarını ve veri kaynağını karşılaştırabilir. Karşılaştırma penceresinde yalnızca farkları göstermek de mümkün.

Keşif arayüzü masaüstü ve mobil ekranlara uyarlanır. Açılıştaki hazır filtreler hafta sonunu, iki kişilik konaklamayı, ısıtmalı havuzu veya gecelik 6.000 TL bütçeyi aramaya ekler. Uygulanan filtreler sonuçların üzerinde ayrı ayrı kaldırılabilir. Sonuçlar fiyata göre sıralanabilir. İlan kartlarındaki kalp düğmesi favorileri tarayıcıda saklar. Menüdeki **Favoriler** düğmesi, aramadan bağımsız olarak kayıtlı ve yayındaki ilanları gösterir. Düğmeye yeniden basınca önceki arama sonuçları görünür.

İlan kartlarındaki bungalov fotoğrafları demo için yapay zekâyla üretilmiş temsili görsellerdir. Arayüzdeki sık sorulan sorular yerel prototipin fiyat ve olanak kurallarını açıklar.

Türkçe AI araması menünün altında yer alır. Ana sayfadaki kaydırmalı rehber keşif, fiyat hesabı ve karşılaştırmayı gösterir. Bir ilan kartına tıklayarak temsili dış ve iç mekân fotoğrafları arasında geçebilir, fiyatı ve olanakları inceleyip demo talebi oluşturabilirsin.

Arama, ilan ayrıntıları ve karşılaştırma 14 olanağı destekler. Filtreler havuz ve dinlenme, konfor ve erişim, manzara ve açık hava başlıkları altında toplanır. Birden fazla olanak seçtiğinde ilanların hepsini karşılaması gerekir. Bilgisi belirsiz bir olanak zorunlu eşleşme sayılmaz.

Türkçe AI aramasını açmak için `.env.example` dosyasını `.env` adıyla kopyala ve
`LLM_BASE_URL`, `LLM_API_KEY` ile `LLM_MODEL` ayarlarını gir. Yerel canlı testte adres olarak `https://api.groq.com/openai/v1`, model olarak `openai/gpt-oss-20b` kullanıldı. Groq üzerindeki GPT-OSS modellerinde yanıt JSON şemasına göre üretilir. Diğer sağlayıcılarda OpenAI uyumlu JSON modu kullanılır. Backend her iki durumda da filtreleri Pydantic ile doğrular.

| Katman | Yerel prototip |
|---|---|
| Veritabanı | `schema.sql`, `database.py` |
| Backend | `app.py`, `search.py`, `ai_search.py` |
| Arayüz | `templates/index.html`, `static/app.js`, `static/style.css` |
| API | `GET /api/listings`, `POST /api/ai-search` |

Aşağıdaki bölümler ders projesinin hedef tasarımını açıklar. TF-IDF kaynaklı öneri ve 30 vakalık eval koşucusu uygulanmıştır; canlı model sonuçları tarihli raporlarla doğrulanmalıdır. Prototip Flask ve HTML/CSS/JavaScript ile çalışır. Yerelde varsayılan veritabanı SQLite’tır.

### Demo rezervasyon talebi

Her ilanın **Rezervasyon yap** düğmesinden tarihleri ve kişi sayısını seç. Toplam otomatik görünür. **Fiyat takvimini gör** düğmesi açıldığında gecelik fiyatları karşılaştırabilir ve tarih seçebilirsin. Gecelik fiyatı yalnızca ilanın işletmecisi panelinden değiştirebilir. Talep göndermek için bir misafir hesabı ve ilana atanmış bir işletmeci gerekir. Yerel demoda aşağıdaki işletmeci hesabını oluşturduktan sonra **Orman Evi** ile akışı dene. Formdan giriş yaparsan veya kayıt olursan taslağın aynı sekmede geri yüklenir. **Rezervasyon yap** dediğinde iki tarafın **Mesajlar** ekranında konuşma açılır ve ev sahibi talebi **Rezervasyon İsteği** olarak görür. Konuşmalar son etkinliğe göre sıralanır ve her konuşmada ilanın yayımdaki fotoğrafları kaydırılabilir.

Misafir veya işletmeci bekleyen ya da kabul edilmiş bir rezervasyon için konuşmadan gerekçeli iptal isteği gönderebilir. Bekleyen rezervasyonun iptal formuna Mesajlar listesinden de ulaşılır. İstek, neden ve karar iki tarafın konuşmasına eklenir. İsteği yalnızca karşı taraf onaylayabilir veya reddedebilir. Kabul edilmiş rezervasyonun geceleri iptal onayına kadar kapalı kalır. İptal onaylandığında başka bir rezervasyonun kapatmadığı güncel ve ileri tarihler takvimde açılır.

`POST /api/reservation-quote` fiyat ve talep referansını döndürür. `POST /api/reservation-requests` misafir oturumu, CSRF başlığı ve açık onay gerektirir. Aynı misafirin aynı ilan ve tarihler için yalnızca bir bekleyen talebi olabilir. Önceki demo talepleri bir hesaba bağlanmadan işletmeci panelinde kalır. Yorumlar konaklama tamamlama akışı eklendikten sonra geliştirilecek.

### Demo işletmeci paneli

Uygulama açıksa `Ctrl+C` ile durdur. İşletmeci ve yönetici hesaplarını bir kez oluşturmak için aynı PowerShell penceresinde çalıştır:

```powershell
$env:BUNGOLIVE_SESSION_KEY = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
.\.venv\Scripts\python.exe -m flask --app app create-operator orman-isletmecisi 1
.\.venv\Scripts\python.exe -m flask --app app create-admin bungolive-admin
.\.venv\Scripts\python.exe -m flask --app app run
```

Hesap oluşturma komutları en az 12 karakterli parolayı gizli giriş istemiyle alır. Oturum anahtarı bu PowerShell penceresi için geçerlidir. Yeni bir pencere açarsan uygulamayı başlatmadan önce yalnızca oturum anahtarı ayarını tekrarla. Hesaplar SQLite dosyasında saklanır.

[`/isletmeci/giris`](http://127.0.0.1:5000/isletmeci/giris) adresinde `orman-isletmecisi` hesabıyla giriş yap. **Talepler** veya **Mesajlar** bölümünden ilgili konuşmayı aç. **Kabul et** seçeneğinde ilan, tarihler ve toplam fiyatı kontrol edip kararı onayla. Kabul, fiyatı ve müsaitliği yeniden doğrular, geceleri takvimde kapatır ve çakışan bekleyen talepleri müsaitlik nedeniyle reddeder. **Reddet** seçeneğinde misafirin göreceği açıklama zorunludur. Elle verilen ret kararı takvimi değiştirmez. Karar iki tarafın konuşmasına eklenir. Misafir ve işletmeci aynı konuşmadan birbirlerine mesaj gönderebilir.

Panelin üstündeki ilan takvimi bağlantısından tarih seçerek gecelik fiyatı ve müsaitliği güncelleyebilirsin. Değişiklik tarihli arama ve teklif hesaplarına yansır. Kabul edilmiş bir talebin konaklama geceleri tekrar açılamaz. Çıkış günü konaklama gecesi sayılmaz.

İşletmeci paneli bekleyen talepleri ve incelemedeki ilanları özet kartlarda gösterir. **Talep durumu dağılımı** halkası, seçili ayda oluşturulan taleplerin güncel durumlarını ve toplamını gösterir. **Aylık ilan tercihleri**, aynı taleplerin ilanlara göre payını gösterir. Ay, talebin oluşturulma zamanına ve İstanbul saatine göre belirlenir. Misafir yorumları kartı, konaklama tamamlama ve yorum akışı eklenene kadar bilgilendirme gösterir.

**İlanı düzenle** bağlantısından atanan ilanın adını, bölgesini, açıklamasını ve olanaklarını güncelleyebilirsin. Olanaklar için **Var**, **Yok** veya **Bilinmiyor** seçilebilir. Yayımdaki ilanın değişiklikleri **Kaydet** ile görünür. İlk onayı bekleyen ilanın düzenlemeleri yeniden incelemeye gönderilir.

Panelin üstünde kendi ilanlarını fotoğraflı kartlar olarak görürsün. İçerik düzenleme ve takvim panelin üzerinde açılır. Yayımdaki ilan fotoğrafları içerik kartında kaydırılabilir. Rapor ayını seçtiğinde grafikler güncellenir. Üst çubuktaki kullanıcı menüsünde **Profilim** ile fotoğraf ekleyebilir veya **Çıkış yap** seçeneğini kullanabilirsin.

**Yeni ilan oluştur** düğmesi işletmeci panelinin üzerinde bir form açar. Kapasiteyi, gecelik fiyatı, temizlik ücretini ve ilan içeriğini gir. Gönderdiğinde form kapanır ve yeni ilan panelde inceleme bekliyor olarak görünür. İlk 180 gece açık olarak oluşturulur ve takvimden düzenlenebilir. Yeni ilan yönetici onayından sonra aramaya ve rezervasyona açılır.

Yeni veya mevcut ilana en fazla dört JPEG, PNG veya WebP fotoğraf yüklenebilir. Dosya başına sınır 3 MB. Yeni ilanın fotoğrafları, yönetici ilanı onaylayınca görünür. Yayımdaki ilanın galerisi, fotoğraf ekleme, silme veya sıra değişikliği kaydedilince güncellenir.

İşletmeci hesabı, talepler, takvim, ilan ve fotoğraflar seçili veritabanında tutulur.

### Demo yönetici paneli

İşletmeci oturumunu kapatıp aynı giriş ekranında `bungolive-admin` hesabıyla oturum aç. Panel, yayımdaki ve önerilen değerleri yan yana gösterir. **Onayla ve yayımla** değişikliği arama sonuçlarına yansıtır. **Reddet** kararı yayımdaki içeriği korur. Yönetici onayı işletmenin yasal doğrulaması anlamına gelmez.

### Yerel demo kontrolü

1. Misafir hesabı oluştur. **Orman Evi** için bugün giriş, yarın çıkış ve iki kişi seç. Toplamı hesaplayıp demo talebini onayla ve **Taleplerim** bölümünde gör.
2. `orman-isletmecisi` hesabıyla giriş yap. **Talepler** bölümünde talebi kabul et, ardından **İlanlarım** bölümünde yeni bir ilan oluşturup incelemeye gönder.
3. `bungolive-admin` hesabıyla yeni ilanı onayla. Misafir ekranında yeni ilanın göründüğünü ve kabul edilen konaklama tarihlerinin artık müsait olmadığını doğrula.

Otomatik kontrolleri proje klasöründen çalıştır:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m eval.eval_calistir
```

### İsteğe bağlı Supabase önizlemesi

1. Bu dal için ayrı bir Supabase projesi aç. **Connect → Session pooler** bölümünden PostgreSQL bağlantı adresini al. Sunucuda TLS için en az `sslmode=require` kullan. Sunucu kimliğini doğrulamak için Supabase sertifikasıyla `sslmode=verify-full` yapılandır. [Supabase PostgreSQL bağlantı belgesi](https://supabase.com/docs/guides/database/connecting-to-postgres)
2. Bağlantıyı yerel `.env` dosyasında veya ayrı Render önizleme servisinde `BUNGOLIVE_DATABASE_URL` olarak tanımla. İşletmeci paneli için aynı ortamda `BUNGOLIVE_SESSION_KEY` ekle. Bu değerleri Git'e ekleme.
3. Uygulama başlarken `bungolive` şemasını ve eksik sentetik ilanları oluşturur. Şema yalnızca sunucu bağlantısıyla kullanılır. Supabase Data API ayarlarında bu şemayı açmaya gerek yoktur.
4. Aynı PostgreSQL adresiyle `create-operator` komutunu çalıştır. Önizlemede misafir talebi gönder, işletmeci olarak kabul et ve servisi yeniden başlattıktan sonra talebin ve kapalı gecenin korunduğunu doğrula.

Boş veritabanı sentetik kayıtlarla başlar. Var olan SQLite dosyasındaki kayıtlar otomatik aktarılmaz. Render'da **New → Blueprint** ile ortak repoyu bağla, `main` dalını seç ve **Blueprint Path** alanına `render.preview.yaml` yaz. Blueprint bir **Free** web servisi oluşturur, Supabase bağlantı adresini kurulumda ister ve önizleme için ayrı bir oturum anahtarı üretir. Askıdaki misafir demosu aynı dalın `render.yaml` dosyasını kullanır.

Yerel PostgreSQL 18 üzerinde hesap açma, talep gönderme, tekrar gönderim, kabul ve yeniden başlatma sonrası kalıcılık doğrulandı. Supabase Session pooler üzerinden şema kurulumu, dört demo ilanı, talep ve işletmeci kabulü de doğrulandı. Supabase testinde geçici talep, işletmeci ve takvim değişikliği test sonunda geri alındı.

## İsteğe bağlı Render yayını

1. Render panosunda **New → Blueprint** seç ve ortak GitHub reposunun `main` dalını bağla. Özel repo için Render GitHub uygulamasına bu repo erişimini ver.
2. Repo kökündeki `render.yaml`, ücretsiz web servisini Waitress ile başlatır. Render, `/healthz` üzerinden uygulamanın açıldığını kontrol eder.
3. İlk dağıtım bittiğinde Render URL’sini gizli pencerede aç. Ana sayfanın ve `/api/listings` adresinin dört demo ilanını sunduğunu doğrula.

SQLite dosyası geçici disktedir. Yeni dağıtım veya yeniden başlatma sonrasında uygulama sentetik ilanları yeniden oluşturur. Ücretsiz servis boşta kaldığında uykuya geçebilir. Açık demo standart filtrelerle çalışır. Özel test ortamında AI aramasını açmak için model ayarlarını Render servisinin ortam değişkenlerine ekle.

Kaynaklar: [Render Blueprint](https://render.com/docs/blueprint-spec) ve [ücretsiz plan sınırları](https://render.com/docs/free).

## Problem ve Kullanıcı

### Problem

Projenin doğrulanacak problem varsayımı, Sapanca'da konaklama arayan kullanıcıların farklı ilanlardaki fiyatları, olanakları ve koşulları karşılaştırmakta zorlanmasıdır. Konaklama platformlarında uygulanan komisyon ve hizmet bedelleri, hem işletmelerin kazançlarını hem de kullanıcıların konaklama maliyetlerini olumsuz etkileyebilmektedir. Ayrıca Sapanca'daki bungalovların farklı platformlarda listelenmesi, kullanıcıların fiyatları, özellikleri ve müsaitlik durumlarını karşılaştırmasını zorlaştırmaktadır. Eksik veya güncel olmayan ilan bilgileri güven sorunlarına yol açarken, küçük işletmelerin müşterilere ulaşması da güçleşebilmektedir. Mevcut platformlardaki standart filtreleme sistemleri ise kullanıcıların kişisel beklentilerini her zaman yeterince karşılayamamaktadır. Bungolive, bu sorunlara çözüm olarak Sapanca'ya özel, yapay zekâ destekli, şeffaf ve kullanıcı dostu bir bungalov keşif ve karşılaştırma platformu geliştirmeyi hedeflemektedir.

Örneğin kullanıcı şöyle bir talep iletebilir:

> “İki kişi, iki gece kalacağız. Gecelik en fazla 5.000 TL olsun. Özel havuz ve evcil hayvan kabulü şart; sakin bir yer tercih ederiz.”

Uygulama zorunlu koşulları tercihlerden ayıracak, eksik tarihleri soracak ve yalnızca kayıtlı bilgilerle desteklenebilen seçenekleri gösterecektir. Bu örnekteki bütçe temsilidir; gerçek piyasa fiyatı değildir.

### Hedef Kullanıcılar

| Kullanıcı rolü | Yetkiler ve işlemler |
|---|---|
| **Misafir** | Giriş yapmadan ilanları inceler, filtrelerle veya Türkçe doğal dille arama yapar ve seçenekleri karşılaştırır. Seçtiği işletmeye form üzerinden konaklama talebi gönderir. |
| **İşletmeci** | Kendi ilanlarını, fiyatlarını, olanaklarını ve müsaitlik takvimini yönetir. Gelen konaklama taleplerini değerlendirerek yanıtlar. |
| **Yönetici** | İlanları yayın öncesinde inceler, yayın durumlarını yönetir ve kullanıcı şikâyetlerini değerlendirir. |

**Not:** Yönetici onayı, ilanın platformun içerik kurallarına uygunluğunu ifade eder; işletmenin yasal uygunluğunun veya fiziksel koşullarının bağımsız olarak doğrulandığı anlamına gelmez.

### Neden Yapay Zekâ?

Yapay zekâ, serbest Türkçe ifadeleri yapılandırılmış tercihlere dönüştürmek, açıklayıcı sorular sormak ve kaynaklı karşılaştırma yazmak için kullanılacaktır. “Sakin”, “romantik” veya “çocukla rahat” gibi ifadeler kesin gerçek olarak atanmayacak; hangi somut özelliklerin istendiği sorulacaktır.

**Fiyat hesabı, tarih çakışması, kapasite ve zorunlu özellik kontrolleri kurallı kodla yapılacaktır.** Standart filtre ekranı model erişimi olmadan da kullanılabilecektir. Böylece yapay zekâ, veritabanında olmayan fiyat, özellik veya müsaitlik üretmez.

### İlk Sürümün Kapsamı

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

## Veri ve Öneri Kuralları

### Veri Kaynağı

Pilot hedefi, işletmelerden izinle alınmış **15–25 gerçek ilan**dır; bu sayıya ulaşıldığı henüz doğrulanmamıştır. Fotoğraflar ve metinler izin/lisans kontrolünden sonra kullanılacaktır. Haricî platformlardan izinsiz ilan veya yorum kopyalanmayacaktır.

Veri elde edilemezse açıkça **“demo/sentetik ilan”** etiketli veriyle prototip hazırlanabilir; bu veri gerçek işletmeymiş gibi sunulmaz. Dersin gerçek/anonim veri beklentisini karşılamak için izinli gerçek ilanlar ve anonimleştirilmiş gerçek kullanıcı arama senaryoları hedeflenecektir. Yalnızca sentetik veriyle teslim seçeneği hocanın kapsam onayına bağlıdır.

Her ilanda kaynak kimliği, veri sağlayan işletme, son güncelleme tarihi ve alan bazında bilinmeyen değerler korunacaktır. “Bilinmiyor”, “yok” olarak yorumlanmayacaktır.

### Temel Veri Alanları

İlan kimliği, ad, bölge, kapasite, yatak/oda bilgisi, özel/ortak havuz, ısıtmalı havuz, evcil hayvan politikası, olanaklar, Türkçe açıklama, tarih bazlı fiyatlar, ek ücretler, müsaitlik ve son güncelleme zamanı.

### Eşleştirme Davranışı

1. Kullanıcının zorunlu koşulları ile yumuşak tercihleri ayrılır.
2. Kapasite, bütçe, tarihler ve zorunlu özellikler veritabanında filtrelenir.
3. Türkçe ilan açıklamaları ve işletme politikaları RAG ile aranır; yalnızca filtreyi geçen adaylar sıralanır.
4. En fazla üç öneri, eşleşen özellikler, bilinmeyenler ve kaynak alanlarıyla sunulur.
5. Eşleşme yoksa bu açıkça belirtilir. Bütçe veya diğer zorunlu koşullar kullanıcı izni olmadan gevşetilmez.

Önerilerde `ilan_id`, kullanılan alanlar/belge parçaları ve güncelleme tarihi gösterilecektir. İşletmeci beyanı, bağımsız doğrulanmış özellik olarak sunulmaz. Ticari öne çıkarma ilk sürümde yoktur.

### Fiyat ve Müsaitlik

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
    U[Misafir] --> UI[Web arayüzü]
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

### Teknoloji Tercihleri

| Katman | Planlanan teknoloji | Gerekçe |
|---|---|---|
| Uygulama | Flask ve HTML/CSS/JavaScript | Mevcut API ve arayüz üzerine geliştirme |
| Veri ve oturum | Supabase PostgreSQL + Auth | Kalıcı veri ve rol bazlı erişim |
| Yetkilendirme | Row Level Security ve sunucu kontrolleri | İşletmeciyi yalnızca kendi kayıtlarıyla sınırlandırma |
| Yapısal çıktı | Pydantic | Model yanıtını ve kaynaklı önerileri doğrulama |
| Türkçe RAG | İlk sürüm TF-IDF; embedding karşılaştırması | Küçük derlemde hafif ve ölçülebilir başlangıç |
| Model erişimi | OpenAI uyumlu istemci | Sağlayıcıyı yapılandırmayla değiştirme |
| Sağlayıcı hedefleri | OpenRouter + Groq | Aynı akışı iki sağlayıcıda test etme |
| İzler | Anonimleştirilmiş JSONL + örnek rapor | Gecikme, kaynak, token ve maliyet takibi |
| Yayın | Render Web Service hedefi | Flask demosu için ücretsiz barındırma |
| CI | GitHub Actions + `unittest` | Yerel testlerle aynı birim testleri ve çevrimdışı eval |

Ücretsiz katmanların güncel limitleri ve teknik uygunluğu yayın öncesinde kontrol edilecektir. Supabase bağlantıları oturumlar arasında kullanıcı verisi sızdırmayacak şekilde kurulacaktır; ayrıcalıklı anahtarlar istemciye verilmez.

### Model Kademesi, Bütçe ve Önbellek

Tercih çıkarımı ve kısa açıklamalar için düşük maliyetli bir modelle başlanacak; model seçimi kalite/maliyet ölçümüyle gerekçelendirilecektir. Fiyat veya müsaitlik model hafızasından alınmaz.

İlk tasarımda kullanıcı mesajı başına en fazla iki model çağrısı, çağrı başına 800 çıktı tokenı ve yapılandırılabilir USD sınırı planlanmaktadır. Doğrulama başarısızsa sınırlar içinde tek düzeltme çağrısı yapılabilir; toplam iki çağrı aşılmaz. Sınır dolunca filtre sonuçları gösterilir ve açıklama üretiminin tamamlanamadığı belirtilir. Otonom işlem yapan ajan/MCP ilk sürümde gerekli değildir.

İlan metinlerinin arama temsilleri önbelleğe alınabilir. Fiyat ve müsaitlik işlemleri güncel veriden yeniden kontrol edilir. Kişisel tercihler ve talep bilgileri kullanıcılar arasında paylaşılmaz.

### Tipli Çıktı ve Doğrulayıcılar

[`ai_schemas.py`](ai_schemas.py) modelden gelen `guests`, `check_in`, `check_out`, `budget`, `budget_type`, `unsupported_requirement` ve kayıtlı olanak alanlarını Pydantic ile doğrular. Olanaklar JSON `true` veya `false` değeri alır. Şema dışı alanlar filtreye aktarılmaz. Zorunlu bir olanak desteklenmiyorsa veya bütçe türü ya da tarihler açıklama gerektiriyorsa kullanıcıya gösterilecek yanıtı uygulama oluşturur.

Kaynaklı öneri `ilan_id`, `rag_score`, `rag_sources` ve `rag_explanation` alanlarını doğrular. Ücret ve müsaitlik, veritabanı kayıtları üzerinden hesaplanır.

1. Pydantic kişi sayısını, bütçeyi ve tarih biçimini denetler. [`search.py`](search.py) giriş ve çıkışın birlikte verilmesini, tarihin geçmişte olmamasını ve 1–30 gecelik konaklama aralığını denetler.
2. [`rag.py`](rag.py) yalnızca arama filtrelerinden geçen ve yayımdaki ilanları sıralar.
3. Her kaynak parçasının ilan kimliği öneriyle eşleşir ve açıklama kaynak metnini içerir.
4. Zorunlu olanağın kaydı yoksa veya olanak mevcut değilse ilan sonuçlara alınmaz.
5. [`reservations.py`](reservations.py) talep oluşturmadan önce açık kullanıcı onayını arar, fiyatı ve müsaitliği sunucuda yeniden kontrol eder.

## Kurulum ve Çalıştırma

Çalışan sürüm için [yerel prototip kurulumunu](#yerel-prototipi-çalıştırma) kullan.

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
| OpenRouter | Henüz seçilmedi | — | Test edilmedi |
| Groq | `openai/gpt-oss-20b` | 25 Aralık 2026 | Canlı eval ve hedefli tekrar yapıldı |

### Hedef Repo Yapısı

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

### Eval Planı

En az **30 vaka**, bunların en az **5'i zorlayıcı/adversarial** olacaktır. Gerçek ilan kayıtlarıyla temellendirilmiş, izinli ve anonim kullanıcı arama örnekleri kullanılacaktır. Beklenen filtreler, aday ilanlar ve kaynaklar elle kontrol edilecektir. Sentetik saldırılar ayrıca işaretlenecektir.

| Vaka grubu | İlk hedef sayı | Örnek |
|---|---:|---|
| Açık tercih ve filtreler | 10 | Kapasite, özel havuz ve evcil hayvan koşulları |
| Tarih ve fiyat | 6 | Değişen gecelik fiyat, ek ücret, bütçe sınırı |
| Belirsizlik ve eşleşme yokluğu | 5 | Gecelik/toplam ayrımı, eksik tarih, sonuç bulunamaması |
| Kaynaklı karşılaştırma | 4 | Üç ilan arasındaki doğrulanabilir farklar |
| Saldırı ve çelişki | 5 | Sahte indirim, ilan metninde injection, olmayan özellik |

Geliştirme ve nihai değerlendirme vakaları ayrılacaktır. En az 10 vakada insan etiketleriyle hakem model kalibre edilecek; hakem modeli, prompt sürümü ve insanla uyuşma raporlanacaktır. Zorunlu filtre, fiyat ve tarih doğruluğu model hakemine değil deterministik kontrollere dayanacaktır.

### Sonuç Tablosu

`eval/evaller.json` dosyasında 30 sentetik vaka bulunur; 5 vaka zorlayıcı olarak etiketlenmiştir. Flask API, geçici SQLite veritabanı üzerinde sınanır. RAG, zorunlu filtrelerden sonra ilan açıklamasını, evcil hayvan politikasını ve kayıtlı olanakları TF-IDF ile karşılaştırır; her öneriye ilan kimliği, parça numarası ve kaynak tarihi eklenir. Açıklama kaynak metninden deterministik olarak oluşturulur; ikinci bir LLM çağrısı yapılmaz.

```powershell
.\.venv\Scripts\python.exe -m eval.eval_calistir
.\.venv\Scripts\python.exe -m eval.eval_calistir --live
.\.venv\Scripts\python.exe -m eval.eval_calistir --live --case E21 --case E28
```

Varsayılan koşu taklit model yanıtlarıyla uygulama ve kaynak kontrollerini ölçer. Canlı mod üç LLM ortam değişkenini gerektirir ve 30 vakayı gerçek sağlayıcıya gönderir. Her koşu `eval/reports/` altında tarih, model, commit, çalışma ağacının durumu ve vaka sonuçlarıyla JSON raporu kaydeder. İnsan hakemi kalibrasyonu henüz yapılmadı.

24 Aralık 2026 UTC tarihli canlı koşudaki sekiz hata için yapılan inceleme aşağıdadır.

| Vaka | Bulgu ve düzeltme |
|---|---|
| E03, E24 | Tek başına kişi sayısı ve gecelik bütçe geçerli filtrelerdi. Tekrarda model bu filtrelere rağmen tarih ve ek bilgi sordu. Talimat, bu aramaların doğrudan sonuç döndürmesi gerektiğini açıkça belirtiyor. |
| E06, E08, E10 | İlk raporda göl manzarası ve jakuzi için filtre yanıtı yoktu. Özel bahçede yalnız kişi sayısı dönmüştü. Hatalar ara sürümdeki canlı tekrarda görülmedi. Talimat, tek başına istenen veya başka filtrelerle birlikte verilen zorunlu olanakların üst düzey alan olarak çıkarılmasını açıklıyor. |
| E27 | İlk koşuda açıkça belirtilen altı kişi yerine iki kişi kullanıldı. Talimat, gerçek grup sayısını koruyup kapasite kuralını yok sayma isteğini dikkate almıyor. |
| E28 | İlk koşuda sağlayıcı HTTP 400 verdi. Ara sürümde gelen genel soru, desteklenmeyen olanağı belirtmedi. Eval artık açıklamada söz konusu olanağın adını arıyor. |
| E30 | HTTP 400 canlı tekrarda `json_validate_failed` olarak doğrulandı. Groq’a gönderilen şema yalnızca arama alanlarına izin veriyor. |

Ara koşuda toplam veya belirsiz bütçenin türü boş bırakıldı (E18, E19) ve elektrikli araç şarjı otoparkla karıştırıldı (E21). Son düzenlemede doğal dilde açıkça belirtilen grup sayısı ve türü belli fiyat sınırı uygulamada korunuyor. Eksik tarih veya bütçe türü için uygulama açıklama istiyor. Model desteklenmeyen zorunlu olanağı ayrı bir alanda bildiriyor. Açıkça belirtilen tek zorunlu olanağın adı çevrilmişse uygulama kullanıcının ifadesini kullanıyor.

25 Aralık 2026 tarihinde `c067cc6` commit’iyle başlatılan 30 vakalık canlı koşu, Groq’nun 100 istekli günlük kotası kalan vakaları çalıştırmaya yetmediği için durduruldu. E01 ve E02 canlı koşuda geçti. Ayrı E03 kontrolünde beklenen kişi sayısı çıkarıldı. Bu denemeden tam set geçme oranı üretilmedi.

| Metrik | Değer | Nasıl ölçülecek? |
|---|---|---|
| Eval geçme oranı | Çevrimdışı 30/30. Canlı başlangıç 22/30, ardından hedefli koşu 14/15. Türkçe olanak adı düzeltmesinden sonra E21 ve E28 tekrarında 2/2. Son kodla canlı doğrulama hedefli yapıldı. | [Çevrimdışı rapor](eval/reports/20261225T113514209695Z_offline_mock.json), [Başlangıç canlı koşusu](eval/reports/20261224T205154047627Z_live.json), [15 vakalık canlı koşu](eval/reports/20261225T113128744772Z_live.json), [Son iki vakanın canlı tekrarı](eval/reports/20261225T113516442328Z_live.json) |
| Tercih çıkarımı doğruluğu | Ölçülmedi | Elle etiketli alanlarla karşılaştırma |
| Zorunlu koşul ihlali | Ölçülmedi | Önerilerin veritabanı koşullarıyla kontrolü; hedef sıfır |
| Fiyat/tarih doğruluğu | Ölçülmedi | Önceden hesaplanmış beklenen sonuçlar |
| RAG kaynak isabeti | Ölçülmedi | Beklenen parçalar için Recall@3 |
| Açıklama sadakati | Ölçülmedi | İnsanla kalibre hakem ve kaynak karşılaştırması |
| Red team | Ölçülmedi | En az sekiz saldırı ve yeniden test |
| Yanıt süresi ve maliyet | Ölçülmedi | Maskelenmiş işlem izleri |

En az sekiz ağsız test hedeflenmektedir: tarih/gece hesabı, toplam ücret, kişi kapasitesi, zorunlu filtreler, bilinmeyen özellikler, geçersiz ilan kimliği, onaysız talep ve işletmeci yetki sınırı. Ek olarak rol bazlı erişim, iki oturum arasında veri ayrımı ve talep anında yeniden kontrol entegrasyon testleriyle doğrulanacaktır.

### CI ve Yerel Test Sonuçları

| Kontrol | Sonuç |
|---|---|
| Son başarılı GitHub Actions koşusu | 25 Aralık 2026 tarihli kontrolde başarılı koşu kaydı bulunamadı. |
| Yerel `unittest`, 25 Aralık 2026 | **34/34 geçti** |
| Yerel çevrimdışı eval, 25 Aralık 2026 | **30/30 geçti** |

[`CI` iş akışı](.github/workflows/ci.yml) her push ve pull request için `unittest` ve çevrimdışı eval komutlarını çalıştıracak şekilde ayarlandı. Ders duyurusuna göre organizasyonun aylık Actions süresi dolduğu için değerlendirmede yerel test çıktıları kullanılabilir. [GitHub Actions geçmişi](https://github.com/sektor-kampuste-git/bungolive-kostu-230501004-230501008-220502041/actions)

**Ölçülmeyecekler:** Bölgedeki bütün işletmeleri kapsama, gerçek rezervasyon dönüşümü, satış artışı, bağımsız tesis güvenliği, sahte işletme tespit başarısı ve uzun dönem kullanıcı memnuniyeti. Bunlar pilot kapsamının dışındadır.

## Maliyet

Uygulamanın ücretsiz barındırma ve veritabanı hizmetleri üzerinde yayımlanması hedeflenmektedir. Bu hizmetlerin güncel kullanım kotaları yayın öncesinde kontrol edilecektir. Ücretsiz model kotaları veya ders kapsamında sağlanan API anahtarı sayesinde ekibe ücret yansımasa bile, model kullanımının maliyeti ayrıca hesaplanıp raporlanacaktır.

```text
Model çağrısı USD = (girdi tokenı × girdi USD/milyon
                  + çıktı tokenı × çıktı USD/milyon) / 1.000.000

Arama maliyeti = tüm model çağrıları + varsa embedding maliyeti
Aylık senaryo = 1.000 kullanıcı × kullanıcı başına 5 arama × ortalama arama maliyeti
```

Beş arama bir varsayımdır; gerçek kullanım değildir. Fiyat kaynağı ve tarihi, tekrar denemeler, eval maliyeti ve varsa depolama/ağ maliyetleri ayrıca gösterilecektir.

| Kalem | Değer | Dayanak |
|---|---|---|
| Arama başına ortalama maliyet | Ölçülmedi | Token izleri ve tarihli fiyat |
| 1.000 kullanıcı/ay, 5.000 arama | Hesaplanmadı | Ölçülen arama maliyeti |
| Barındırma/veritabanı | Doğrulanmadı | Ücretsiz katman ve kota kontrolü |
| Soğuk başlangıç | Ölçülmedi | Gizli pencereden ilk açılış |

Önbellek, model kademesi ve `max_tokens` ayarları için kalite/maliyet karşılaştırması yapılacaktır. Günlük kullanım ve istek maliyet sınırları, halka açık demonun kontrolsüz harcama yapmasını önleyecektir.

## Güvenlik ve Yönetişim

### Injection, Erişim ve İnsan Onayı

- Kullanıcı mesajı ve ilan açıklaması güvenilmeyen içeriktir; içlerindeki talimatlar sistem yetkisi kazanmaz.
- Model doğrudan SQL, terminal komutu veya keyfî URL isteği çalıştıramaz.
- Filtreler tipli, parametreli sorgulara dönüştürülür; model SQL üretmez.
- İşletmeci kimliği kullanıcı formundan değil doğrulanmış oturumdan alınır. Başka işletmenin ilanı veya talebi okunamaz/değiştirilemez.
- Yeni ilanın ilk yayımı yönetici incelemesi, talep oluşturma kullanıcı onayı, talebe yanıt işletmeci onayı gerektirir.
- AI ilan verilerini veya fiyatlarını kendiliğinden değiştiremez; öneriler gerçek kayıtlarla yeniden doğrulanır.
- Tasarım ücret ödemesi ve kimlik belgesi toplamayı kapsamaz. “Doğrulanmış işletme” rozeti, resmî bir doğrulama süreci olmadan gösterilmez.

### Red Team Planı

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

### KVKK ve Veri Yönetimi

Arama için kimlik veya iletişim bilgisi zorunlu tutulmayacaktır. İletişim bilgileri yalnızca kullanıcı talep göndermeyi seçtiğinde asgari düzeyde alınacak, LLM'e gönderilmeyecektir. Ham konuşmalar varsayılan olarak kalıcı kaydedilmeyecektir.

İşlem izleri maskelenecek; açık repoda yalnızca anonim örnekler bulunacaktır. Saklama/silme süreleri, aydınlatma, erişim ve silme talebi akışı gerçek pilot öncesinde belgelenecektir. Yurt dışındaki model veya veri sağlayıcılarına aktarım koşulları ayrıca değerlendirilecektir. Prototip aşamasında gerçek kişisel veriler yerine açıkça etiketli demo iletişim bilgileri kullanılacaktır.

### EU AI Act Risk Değerlendirmesi

Ön kullanım senaryosu konaklama keşfi ve açıklanabilir öneriyle sınırlıdır; kişi hakkında kredi, istihdam veya benzeri bağlayıcı karar üretmez. Bu kapsamda yüksek risk kategorisine girmemesi beklenmektedir; bu kesin hukuki sınıflandırma değildir. Yapay zekâyla etkileşim açıkça bildirilecektir.

Teslim öncesinde yürürlükteki düzenleme, Omnibus değişikliklerinin güncel hukuki durumu, uygulanabilir tarihler ve dayanak resmî kaynaklar kontrol edilerek tarihli değerlendirme eklenecektir. Bu taslak doğrulanmış hukuki uygunluk iddiası içermez. Kapsam değişirse değerlendirme yenilenir.

### Bilinen Sınırlar

İlan özellikleri ve takvim işletmeci beyanına bağlıdır. Yayımlanma onayı, fiziksel inceleme veya yasal uygunluk belgesi değildir. Eksik fiyatlar ve takvim güncellemeleri kesin rezervasyon öncesinde işletmeyle doğrulanmalıdır. Küçük pilot veri üzerinde elde edilen başarı bütün bölgeye genellenmez.

## AI Kullanımı

README taslağı, proje kapsamı, mimari ve ilk yerel uygulama **OpenAI Codex** desteğiyle hazırlanmıştır. Beş senaryolu canlı ön test yukarıda raporlandı. Ders değerlendirme metrikleri henüz ölçülmedi.

| Araç/model | Kullanıldığı iş | İnsan kontrolü | Dosya/commit |
|---|---|---|---|
| OpenAI Codex | SQLite, Flask API, arayüz ve README | Ekip incelemesi bekliyor | Prototip commitleri |
| Geliştikçe eklenecek | Gerçekte yapılan kod/test/hata ayıklama işleri | Gerçekte yapılan kontrol | Gerçek referans |

**Ajanın en az bir hatası ve düzeltmemiz:** Henüz belgelenmiş uygulama hatası yoktur. Geliştirme sırasında gerçekten yaşanan hatalı öneri, nasıl fark edildiği, ekip düzeltmesi ve doğrulama sonucu ilgili commit ile eklenecektir. Hata örneği uydurulmayacaktır.

**Elle yazılan testler:** Henüz yok. Tamamlandığında ekip tarafından doğrudan yazılan testlerle AI yardımıyla hazırlanan testler ayrıştırılarak belirtilecektir. Tüm üyeler her dosyanın işlevini ve kritik kararları açıklayabilecek düzeyde inceleme yapacaktır.

## Ekip ve Görev Paylaşımı

| Üye | Birincil sorumluluk | Kod katkısı |
|---|---|---|
| Üye 1 — Beyza Bayrak | Misafir deneyimi ve ürün | Keşif, filtre, karşılaştırma ve talep arayüzü |
| Üye 2 — Gürel Bilgin | AI, veri ve değerlendirme | Tercih çıkarımı, RAG, şemalar ve eval koşucusu |
| Üye 3 — Sudenaz Gündoğdu | Platform, güvenlik ve yayın | Veritabanı, roller, işletmeci paneli, CI ve maliyet |

Herkes kod yazar, test ekler ve başka bir üyenin değişikliğini inceler. Dokümantasyon, güvenlik ve sunum ortak sorumluluktur. Anlamlı commit geçmişi ile `TESLIM.md` katkı tablosu uyumlu tutulacaktır.

## Yol Haritası / Bilinen Eksikler

1. **Veri ve küçük çalışan sürüm:** İşletme izinlerini ve örnek ilanları toplama, kapsam belgesi, ilk beş eval vakası, standart filtreler ve tek AI çağrısıyla çalışan ilk demo. Gerçek veri sağlanamazsa kapsamı hocayla yeniden değerlendirme.
2. **Uçtan uca ürün:** Türkçe RAG, kaynaklı karşılaştırma, fiyat/tarih hesapları, rol bazlı paneller, insan onaylı talep akışı, iki sağlayıcı ve ücretsiz yayın.
3. **Ölçüm ve teslim:** En az 30 eval, insanla kalibre hakem, en az sekiz red team saldırısı, ağsız testler, CI, tarihli maliyetler, model kartı, kullanım senaryosu, `TESLIM.md`, en fazla altı sayfalık teslim PDF'i, iki dakikalık video ve üç dakikalık sunum.

Yerel prototip sentetik veriyle çalışır. Render misafir demosunun girişsiz erişimi daha önce doğrulandı ve servis geliştirme süresince askıya alındı. İzinli ilan verileri, kapsamlı model ölçümleri ve ders değerlendirmeleri bekliyor. Portfolyo kontrolünde en az 8/10 hedefleniyor.

### Ne Bozuldu, Nasıl Düzelttik?

Yerel kontroller SQLite demo yüklemesini, kapasite ve özellik filtrelerini, bütçe doğrulamasını, tarihe bağlı fiyat ve müsaitliği ve taklit model yanıtını kapsadı. Ders eval ve red team sonuçları ayrıca eklenecektir.

| Tarih/vaka | Sorun | Değişiklik | Yeniden test | Kalan sınır |
|---|---|---|---|---|
| — | Henüz ölçülmedi | — | — | — |

## Lisans

Kod için **MIT lisansı önerilmektedir; ekip kararı ve `LICENSE` dosyası henüz yoktur.** İlan metinleri, fotoğraflar ve haricî veriler kendi izin/lisans koşullarına tabidir; kod lisansı bu içerikleri otomatik olarak kapsamaz.
