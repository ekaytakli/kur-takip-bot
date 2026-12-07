# KurTakip

[@KurTakipAsistaniBot](https://t.me/KurTakipAsistaniBot) için Python ile geliştirilmiş,
Türkçe Telegram kur takip ve hedef alarm uygulaması. USD/TRY ve EUR/TRY için
broker kaynaklı gösterge kurları gösterir; belirlenen eşiklere ulaşıldığında tek seferlik
bildirim gönderir. Bağımsız geliştirilmiş bir portföy projesidir; müşteri işi değildir.

Proje ücretsiz API erişimi, açık kaynak Python kütüphaneleri ve yerel bilgisayar
üzerinde çalışır. Ücretli API, sunucu, deneme aboneliği veya kredi kartı gerekmez.
7/24 çalışma için açık kalan kendi bilgisayarınız gerekir; ücretsiz ve kesintisiz
barındırma garantisi verilmez.

## Özellikler

- Türkçe komutlar, inline menüler ve adımlı alarm oluşturma.
- Tek komut kataloğundan üretilen yardım ve Telegram menüsü; doğrudan komut regresyonları.
- Varsayılan anahtarsız biquote piyasa verisi; iki parite için tek istek ve 60 saniye önbellek.
- Pariteye özel fiyat zamanı/kaynak gösterimi; kapalı veya eski veride alarm engeli.
- İsteğe bağlı ECB günlük referans modu; modlar arasında otomatik geçiş yapılmaz.
- Üst/eşit (`≥`) ve alt/eşit (`≤`) koşulları; virgül veya nokta ile ondalık giriş.
- USD, EUR ve TRY arasında Decimal ile döviz hesaplama.
- Gerçek günlük kapanışlardan günlük/haftalık değişimler ve Telegram'a 7/30 günlük PNG grafikler.
- Aktif, tamamlanan, iptal edilen alarmlar ve teslim sorunları için ayrı, sayfalı listeler.
- Kullanıcının belirlediği İstanbul saatinde açılıp kapatılabilir günlük özet.
- Kullanıcıya özel alarm/abonelik yönetimi; özel sohbet zorunluluğu.
- Yedekli, atomik SQLite v1 → v2 migration; iptal işleminde kayıt silinmez.
- SQLite üzerinde kalıcı alarm durumları ve kur önbelleği; yeniden başlatmada korunur.
- Eski veri uyarısı ve eski veride bildirimlerin duraklatılması.
- HTTP zaman aşımı, artan yeniden deneme beklemesi ve `Retry-After` desteği.
- Atomik bildirim sahiplenme ile tekrar gönderim önleme; belirsiz teslimatların görünürlüğü.
- JSON günlükleri; token, mesaj içeriği veya HTTP URL'si günlüklere yazılmaz.
- Yetkisiz kullanıcıyla çalışan Docker imajı ve kalıcı Docker volume.

## Teknoloji ve mimari

Python 3.12, python-telegram-bot 22, SQLite, python-dotenv, httpx,
Matplotlib (Agg), pytest/pytest-asyncio, Ruff, Docker ve Docker Compose kullanılır.
Ana bağımlılıklar sürüme sabitlenmiştir; tüm kurulu alt bağımlılıklar
`requirements-lock.txt` içinde kaydedilir.
Kurulum bu kilit dosyasını kısıt olarak kullanır; Docker'a test araçları yüklenmez.

```text
kur_bot/
  __main__.py       Giriş noktası ve güvenli hata çıkışı
  app.py            Bağımlılıklar, polling, zamanlanmış görev, kapanış
  commands.py       Komut kataloğu, yardım metni ve ortak komut ayrıştırma
  config.py         Ortam ayarları ve doğrulama
  handlers.py       Türkçe komutlar ve düğme akışları
  models.py         Decimal tabanlı doğrulama ve alan modelleri
  rates.py          Kur API'si, kalıcı önbellek ve hata beklemesi
  presentation.py   Sağlayıcıya uygun veri etiketleri ve zaman/kaynak gösterimi
  ecb_calendar.py   İsteğe bağlı ECB modu için yayın takvimi
  alerts.py         Eşik kontrolü ve bildirim durum makinesi
  history.py        Ücretsiz günlük OHLC, değişimler ve yerel PNG grafikleri
  summaries.py      İstanbul saatinde opt-in günlük özet ve teslim güvenliği
  migrations.py     Tutarlı yedekle atomik SQLite şema geçişi
  database.py       Parametreli SQL, atomik işlemler ve kullanıcı izolasyonu
  logging_setup.py  Kimlik bilgisi içermeyen JSON günlükleri
tests/              Mock API, SQLite, iş mantığı, handler ve yaşam döngüsü testleri
scripts/            İsteğe bağlı canlı sağlayıcı kontrolü
Dockerfile
docker-compose.yml
.env.example
PORTFOLIO.md
API_RESEARCH.md
```

Telegram güncellemeleri sıralı işlenir. Zamanlanmış görev eşzamanlı çalışabilir;
servis kilitleri ve SQLite atomik durum geçişleri aynı alarmın yeniden
gönderilmesini önler. SQLite işlemleri kısa bağlantılarla `asyncio.to_thread`
üzerinde çalışır; HTTP çağrıları asenkrondur. Veritabanı WAL modunda açılır.

## İkinci geliştirme aşaması: komutlar ve arayüz

12 kullanıcı komutu `kur_bot/commands.py` içinde tek listede tanımlıdır.
Telegram komut menüsü ve `/yardim` bu listeden üretilir. Açılışta varsayılan
ve tüm özel sohbet kapsamları, genel dil ve `tr` için aynı komutlarla güncellenir.
Değişikliğin canlı menüye ulaşması için mevcut tek bot süreci yeniden başlatılmalıdır.

Yönlendirme sırası: kayıtlı `CommandHandler` → diğer komutlar → callback menüleri
→ komut olmayan metin. Bütün komutlar gerçek Telegram Update ve Application
yönlendirmesiyle ağsız test edilir. `/hesapla 100 USD TRY`, bot adına yöneltilen
biçim ve büyük harfli `/HESAPLA` desteklenir. `BOT_COMMAND` metaverisi eksik
olsa da eğik çizgili metin komut olarak ayrıştırılır; alarm tutarı sanılmaz.
Argümanlar mesajdan okunur; fallback handler'da boş kalabilen `context.args`
kullanılmaz. Başka bota yöneltilen komutlara yanıt verilmez.

İncelemede standart küçük harfli, metaverili `/hesapla 100 USD TRY` ilk kodda
da geçti. Bozuk olduğu testle gösterilen yollar büyük harfli komut ve eksik
metaveridir. Kullanıcının canlı hatasının tam olarak hangi yoldan oluştuğu,
eski olayın logu olmadan kesinleştirilemez. Tek seferlik genel hesaplama hatası
için de kalıcı olay kaydı bulunmadı; doğrulanmamış bir kök neden ileri sürülmez.
Geçersiz dönüşüm kurları doğrulama hatasıdır; Decimal, HTTP ve SQLite kaynaklı
beklenen hesaplama sorunları güvenli kullanıcı yanıtı üretir. Diğer hatalarda
yalnızca tür, izin verilen komut adı ve proje dosya/satır konumu loglanır.
Token, istek URL'si, kullanıcı mesajı, tutar ve exception metni loglanmaz.

## Kur kaynağı ve veri sözleşmesi

Varsayılan `RATE_PROVIDER=biquote` modudur. Sağlayıcı karşılaştırması, ücretsiz
limitler, lisans koşulları ve gerçek HTTP gözlemleri [API_RESEARCH.md](API_RESEARCH.md)
içindedir. API anahtarı veya abonelik gerekmez.

```text
GET https://biquote.io/api/latest?symbols=USDTRY&symbols=EURTRY
```

İki parite tek istekte alınır. `bid` ve `ask` pozitif/sonlu olmalı ve `bid ≤ ask`
koşulunu sağlamalıdır; bot fiyatı `(bid + ask) / 2` olarak `Decimal` ile hesaplar.
Bu bir **gösterge kurdur (mid)**; bankanın alış/satış fiyatı, işlem yapılabilir
kotasyon veya sıfır gecikmeli veri garantisi değildir. Kaynak, parite bazında
broker adıyla birlikte gösterilir. Fiyat zamanları sağlayıcının UTC `timestamp`
alanından alınır ve İstanbul saatine çevrilir; HTTP sorgu zamanı yerine kullanılmaz.

Varsayılan 60 saniye sorgu aralığı, uygulamanın örnekleme sıklığıdır; sağlayıcıdan
mutlaka her dakika yeni tick geleceği anlamına gelmez. Belgeler tick akışı sunar;
ücretsiz hizmet için SLA yoktur. Bot gecikmiş fiyatı “anlık” olarak etiketlemez.

Önbellek bellekte ve SQLite'ta sağlayıcıya özel tutulur. Menü ve zamanlanmış
kontroller aynı `asyncio.Lock` ile korunur; eşzamanlı kullanıcılarda tek HTTP
sorgusu yapılır. Başarılı sorgular `MARKET_POLL_SECONDS` (60–300) boyunca
paylaşılır. Eski `API_CACHE_SECONDS=3600` ayarı piyasa modunu saatlik yapmaz.
Alarm görevi `CHECK_INTERVAL_SECONDS` ile piyasa sorgu aralığının küçüğünde çalışır.
Varsayılan yaklaşık 1 istek/dakika, sağlayıcının 15.000 istek/dakika/IP limitinin altındadır.

Her iki paritenin de veri yaşı `MARKET_STALE_SECONDS` (varsayılan 300 saniye)
altında, sağlayıcı `stale=false` ve `marketState=open` olmalıdır. Bir parite
uygun değilse tüm alarmlar güvenli biçimde bekler; kayıtlar aktif kalır.
Tam eşikte veri eski sayılır. Hafta sonu/kapalı piyasada son fiyat gösterilebilir,
ancak eski veride alarm için tolerans uzatılmaz. Uzun bildirim listelerinde her
gönderim öncesi güncellik tekrar kontrol edilir.

Eksik parite, geçersiz/gelecek/saat dilimsiz zaman, geriye giden parite zamanı,
geçersiz fiyat veya durum reddedilir. Kesintide son başarılı veri uyarıyla
gösterilir; başarılı yeniden sorgu aynı eski fiyat zamanını yeniymiş gibi yapmaz.
429/503 için `Retry-After`, diğer ağ/yanıt hatalarında artan 60–3600 saniye
bekleme uygulanır ve yeniden başlatmada korunur. Kesintide ECB'ye otomatik
geçilmez; farklı veri türleriyle yanlış alarm oluşması önlenir.

### İsteğe bağlı günlük referans modu

`RATE_PROVIDER=ecb` seçilirse önceki [Frankfurter v2](https://frankfurter.dev/)
entegrasyonu kullanılmaya devam eder:

```text
GET https://api.frankfurter.dev/v2/rates?base=EUR&quotes=USD,TRY&providers=ecb
```

Yanıt, `date`, `base`, `quote`, `rate` alanları olan iki JSON kaydıdır.
Örnek (temsili):

```json
[
  {"date": "2026-01-02", "base": "EUR", "quote": "USD", "rate": 1.25},
  {"date": "2026-01-02", "base": "EUR", "quote": "TRY", "rate": 50.0}
]
```

EUR/TRY doğrudan TRY kotasyonudur. USD/TRY = EUR/TRY ÷ EUR/USD olarak
`Decimal` ile hesaplanır. USD, EUR ve TRY desteği gerçek API yanıtıyla doğrulandı.
Eksik para birimi, farklı tarihler, gelecekteki veri tarihi, sıfır/negatif/sonlu
olmayan değerler ve geriye giden veri tarihi reddedilir.

- API anahtarı gerekmez. Günlük/aylık kota yoktur; kötüye kullanıma karşı istek
  sınırlaması vardır. Sayısal anlık limit yayımlanmamıştır. HTTP 429 ve
  `Retry-After` işlenir. Varsayılan başarılı sorgu aralığı 1 saattir.
- [ECB referans kurları](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html)
  iş günlerinde genellikle 16:00 CET civarında güncellenir; TARGET tatilleri
  hariçtir. Frankfurter aktarımı ek gecikme içerebilir.
- Sağlayıcı sadece veri **tarihi** verir; bot sahte bir gözlem saati üretmez.
  Son başarılı HTTP sorgusu ayrıca İstanbul saatiyle gösterilir.
- Güncellik son tarihi iki değerin geç olanıdır: veri günü UTC 00:00 +
  `STALE_AFTER_HOURS` (varsayılan 36 saat) ve bir sonraki ECB yayın gününde
  Frankfurt saatiyle 17:00 (yaklaşık 16:00 yayını + 1 saat aktarım payı).
  `Europe/Berlin` saat dilimi yaz/kış saati geçişlerini işler. Hafta sonları,
  1 Ocak, Kutsal Cuma, Paskalya Pazartesisi, 1 Mayıs, 25 ve 26 Aralık atlanır.
  Diğer ECB ofis tatilleri otomatik olarak yayın tatili kabul edilmez.
  Bu uygulama politikasıdır; sağlayıcının teslimat garantisi değildir.
  Örneğin 4 Aralık 2026 cuma verisi, 7 Aralık pazartesi 17:00 Frankfurt
  (19:00 İstanbul) saatine kadar kabul edilir. Son tarihte veri hâlâ
  yenilenmemişse alarm gönderilmez; güncel veri gelince yeniden değerlendirilir.
  Kaynak: [TARGET kapanış takvimi](https://www.ecb.europa.eu/paym/pdf/target/current/targetfaq.pdf).
- Bunlar günlük referans kurlarıdır; anlık piyasa veya banka alış/satış kurları
  değildir. Kaynak bağlantıları bot çıktısında gösterilir. Genel API'nin SLA'sı yoktur.

## Windows PowerShell ile kurulum

Python 3.12 gereklidir. Bu çalışma klasöründe `.venv` ve bağımlılıklar hazırlanmıştır.
Yeni bir kopyada:

```powershell
cd C:\Users\DELL\Desktop\kur-takip-bot
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Mevcut `.env` dosyanız varsa kopyalama adımını atlayın. PowerShell aktivasyonu
gerekmez; tüm komutlar sanal ortamın Python yolunu doğrudan kullanır.
Microsoft Store Python kısayolu çalışmazsa normal bir PowerShell penceresi
kullanın ve kurulumunuzun `python3.12.exe` tam yoluyla sanal ortamı oluşturun.

`.env` dosyasını yerel editörünüzde açın; aşağıdaki alanın sağ tarafına
BotFather tokeninizi yazıp kaydedin. Tokeni sohbetlere veya ekran görüntülerine eklemeyin.

```dotenv
TELEGRAM_BOT_TOKEN=BOTFATHER_TOKENINIZ
```

Ardından:

```powershell
.\.venv\Scripts\python.exe -m kur_bot
```

Telegram'da [@KurTakipAsistaniBot](https://t.me/KurTakipAsistaniBot) özel sohbetini
açın ve `/start` gönderin. Uzun polling kullanılır; webhook veya dışarıya açık
port gerekmez. Durdurmak için `Ctrl+C`: görevler durdurulur, devam eden işlerin
tamamlanması beklenir ve HTTP istemcisi kapatılır.

## Ortam değişkenleri

Bu sürüme geçerken bağımlılıkları da güncelleyin:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Mevcut kurulumda botu normal şekilde durdurup aşağıdaki ayarlarla yeniden başlatın.
Tokeni değiştirmek gerekmez. Alarm kayıtları korunur; eski ECB önbelleği piyasa
modunda kullanılmaz. Bot açıldığında mevcut aktif alarmlar yeni gösterge kurlara
göre değerlendirilecektir.

```powershell
$env:RATE_PROVIDER = "biquote"
$env:MARKET_POLL_SECONDS = "60"
$env:MARKET_STALE_SECONDS = "300"
.\.venv\Scripts\python.exe -m kur_bot
```

Bu ayarlar PowerShell oturumuna aittir. Kalıcılık için yerel yapılandırmaya yalnızca
bu alanları ekleyebilirsiniz. Eski günlük moda dönmek için `RATE_PROVIDER=ecb`
seçip tek bot sürecini yeniden başlatın. Docker kullanımında ayarları konteynere
iletip `docker compose up -d --build` ile güncelleyin; volume'u silmeyin.

| Değişken | Varsayılan | Açıklama |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | boş | Zorunlu, yalnızca yerel `.env` veya süreç ortamında |
| `DATABASE_PATH` | `data/alerts.db` | SQLite yolu; Docker bunu `/app/data/alerts.db` yapar |
| `RATE_PROVIDER` | `biquote` | Piyasa verisi: `biquote`; günlük referans: `ecb` |
| `CHECK_INTERVAL_SECONDS` | `60` (ECB: `300`) | Alarm değerlendirmesi; 30–86400 saniye; piyasa modunda sorgu aralığını aşmaz |
| `MARKET_POLL_SECONDS` | `60` | biquote sorgusu ve önbellek süresi; 60–300 saniye |
| `MARKET_STALE_SECONDS` | `300` | biquote fiyat zamanından azami yaş; 60–300 saniye; tam eşik eski sayılır |
| `API_CACHE_SECONDS` | `3600` | Yalnızca ECB başarılı sorgu aralığı; 60–86400 saniye |
| `STALE_AFTER_HOURS` | `36` | Yalnızca ECB veri günü başlangıcından asgari yaş eşiği; 1–168 saat |
| `HTTP_TIMEOUT_SECONDS` | `15` | Kur API'si ağ zaman aşımı; 1–120 saniye |
| `MAX_ALERTS_PER_USER` | `20` | Aktif/gönderimdeki alarm limiti; 1–100 |
| `LOG_LEVEL` | `INFO` | DEBUG, INFO, WARNING, ERROR, CRITICAL |

Süreç ortamı `.env` değerlerine göre önceliklidir. Token ayarlı değilse uygulama
ağa bağlanmadan anlaşılır bir Türkçe hata ve çıkış kodu 2 ile kapanır.
Kontrol sıklığını azaltmak sağlayıcının verisini daha sık güncellemez.

## Komut örnekleri

| Komut | Davranış |
| --- | --- |
| `/start` | Karşılama ve ana menü |
| `/kur` | USD/TRY, EUR/TRY, fiyat zamanı, kaynak ve güncellik durumu |
| `/alarm` | Döviz → koşul → hedef tutar akışı |
| `/alarm USD ust 55,50` | USD/TRY ≥ 55,50 için tek seferlik alarm |
| `/alarm EUR alt 52` | EUR/TRY ≤ 52 için tek seferlik alarm |
| `/hesapla 100 USD TRY` | USD, EUR, TRY arasında gösterge kurla hesaplama |
| `/degisim` | Son tamamlanmış günlük kapanışların günlük/haftalık yüzdelik değişimleri |
| `/grafik` | Parite ve 7/30 gün seçimi için düğmeler |
| `/grafik EUR 30` | EUR/TRY için son 30 takvim günündeki mevcut günlük kapanışlar |
| `/ozet` | Abonelik saati, açık/kapalı durum ve son teslim sonucu |
| `/ozet 09:00` | Günlük özeti İstanbul saatiyle 09:00 için açar veya saatini değiştirir |
| `/ozet kapat` | Günlük özeti kapatır |
| `/ozet ac` | Önceden seçilen saatte yeniden açar (`aç` da desteklenir) |
| `/alarmlar` | Aktif alarmlar, kategori ve sayfa düğmeleri |
| `/alarmlar tamamlanan` | Gönderimi başarıyla tamamlanan alarmlar |
| `/alarmlar iptal` | İptal edilen alarmlar |
| `/alarmlar sorun` | Başarısız veya teslimi belirsiz alarmlar |
| `/sil` | İptal edilecek alarmı seçer; eski komut korunur |
| `/sil 12` | Kullanıcıya ait #12 alarmını iptal eder; kayıt saklanır |
| `/yardim` | Kullanım açıklaması |
| `/iptal` | Devam eden alarm girişini iptal |
| `/kimlik` | Özel sohbet ID'sini gösterir; bildirim testinde kullanılır |

`ust`, `üst`, `above`, `alt`, `below` koşulları desteklenir. Binlik ayıracı,
bilimsel gösterim, sıfır, negatif değer veya 6'dan fazla ondalık kabul edilmez.
Hedef üst sınırı 1.000.000 TL'dir. Aynı aktif alarm tekrar oluşturulamaz.
Koşul oluşturma anında zaten sağlanıyorsa ilk uygun kontrolde bildirim gelir.
Tamamlanan alarm tekrar kurulabilir. Adımlı giriş 10 dakika sonra sona erer;
tamamlanmamış girişler yeniden başlatmada kaybolur. Hesaplama en fazla 6 ondalık
ve 1 trilyona kadar pozitif tutar kabul eder. Sonuç 2 ondalıkla gösterilir;
makas/komisyon hesaplanmaz. Veri eskiyse veya piyasa kapalıysa hesaplama yapılmaz.

## Geçmiş veriler, değişimler ve grafikler

biquote modunda ücretsiz `GET /api/{USDTRY|EURTRY}/ohlc?interval=1d&limit=60`
uç noktası kullanılır. Her parite için bir saatlik ortak bellek önbelleği vardır;
menüler, kur ekranı ve günlük özet aynı servisi paylaşır. Hatalarda bekleme
uygulanır. Önbellek 24 saatten eskiyse veya son kapanış 4 günden eskiyse geçmiş
veri sunulmaz. Bozuk veriden fiyat üretilmez.

Sağlayıcının [belgeleri](https://biquote.io/docs/) günlük seriyi kayan pencere
olarak tanımlar; geçmişin derinliği enstrümana göre değişebilir. [Kullanım koşulları](https://api.biquote.io/terms.html)
botta geçmiş veri gösterimini, önbelleği ve ticari kullanımı kapsar; ham veri
servisi olarak yeniden dağıtım yasaktır. Ücretsiz SLA yoktur; asıl kaynakların
hakları da geçerlidir. OHLC farklı geçmiş kaynakları/tick derlemeleri içerebilir;
canlı broker fiyatı ile aynı veri dizisi olduğu varsayılmaz.

Grafikler yerelde Matplotlib ile üretilir ve Telegram'a fotoğraf olarak gönderilir.
KurTakip tasarımı koyu lacivert (`#0B1426`) ve yeşil (`#32D39A`) kullanır.
1200×1200 kare resim; büyük son kapanış fiyatı, en fazla dört tarih etiketi,
belirgin işaretçiler ve geniş yazılarla mobil sohbet için düzenlenmiştir.
Grafikteki “Dönem değişimi”, çizilen ilk ve son gerçek kapanış arasındaki orandır;
`/degisim` ekranındaki günlük/haftalık oranlarla aynı dönem olmak zorunda değildir.
7 ve 30 **takvim günü** seçilir; yalnızca `isOpen=false` tamamlanmış UTC günlük
mumlar çizilir. Kaynak, gerçek veri aralığı ve tarih ekseni resimde görünür.
Hafta sonu veya eksik günler yapay fiyatla doldurulmaz; noktalar gerçek kapanışlardır.
En az iki yakın tarihli kapanış yoksa grafik gönderilmez. Kayan pencere, her
takvim gününde bir gözlem veya sınırsız arşiv garantisi değildir.

Günlük değişim son iki mevcut tamamlanmış kapanış arasında hesaplanır; araları
en fazla 4 takvim günü olabilir. Haftalık değişim son kapanış ile 7 gün önceki
kapanışı karşılaştırır; o gün veri yoksa en fazla 3 gün daha eski mevcut kapanış
kullanılır. Karşılaştırılan tarihler açıkça yazılır. Formül `(son / önceki - 1) × 100`.
Yeterli veri yoksa oran yerine açıklama gösterilir. Bu değerler gün içi değişim
değildir; canlı fiyat tarihsel kapanışla karıştırılmaz. ECB modunda geçmiş
grafik/değişim özelliği sunulmaz; kullanıcıya bu sınırlama bildirilir.

Token veya veritabanı kullanmadan gerçek geçmiş sözleşmesini ve grafikleri kontrol edin:

```powershell
.\.venv\Scripts\python.exe -m scripts.check_history
.\.venv\Scripts\python.exe -m scripts.check_history --render-dir artifacts/history-preview
```

## Günlük özet aboneliği

Varsayılan kapalıdır. Her kullanıcı kendi saatini `SS:DD` biçiminde belirler;
saat dilimi `Europe/Istanbul` olur. Bot, 30 saniyede bir uygun abonelikleri kontrol
eder. Gönderim seçilen saatten itibaren 15 dakikalık pencere içinde denenir;
uzun kesintiden sonra geçmiş günlerin mesajları biriktirilip gönderilmez.
Gece yarısından önce kaçırılan özet ertesi güne taşınmaz. Saat değişikliği
yapılsa da kullanıcı başına aynı yerel günde en fazla bir başarılı gönderim hedeflenir.

Özet güncel fiyatları ve varsa geçmiş kapanış değişimlerini içerir. Kur API'si
ulaşılamıyorsa açık bir erişim hatası; fiyat eski/kapalıysa tarihli son fiyat ve
durum uyarısı gösterilir. Bu durum alarm güvenlik eşiğini gevşetmez. Geçmiş
yenilemesi başarısızsa kullanılabilir önbellek veya eksik veri açıklaması gösterilir.

Abonelikler ve günlük gönderim claim'leri SQLite'ta kalır. Belirsiz ağ teslimatı
ve yeniden başlatmada yarım kalmış gönderim otomatik tekrarlanmaz; `/ozet`
son teslim durumunu gösterir. Telegram 429 açık reddinde, pencere içinde
`Retry-After` sonrasında tekrar denenebilir. Bot engellenirse abonelik kapatılır.
Abonelik kapatma veri sorgusu sırasında gelirse bekleyen gönderim iptal edilir;
Telegram'a zaten iletilmiş mesaj geri alınmaz. Bilgisayar uyurken özet gönderilemez.

## Veritabanı geçişi ve veri koruma

İlk açılışta SQLite `user_version=1` şeması v2'ye geçirilir. Botu önce normal
şekilde durdurun; aynı veritabanını kullanan ikinci bot başlatmayın.
Geçişten önce SQLite backup API ile aynı klasörde
`alerts.db.pre-v2-<UTC-zaman>.bak` adında tutarlı bir yedek oluşturulur.
Yedek alınamazsa geçiş başlamaz. Şema değişiklikleri tek transaction'dır;
hata olursa geri alınır. Daha yeni şema sürümüyle veri açılmaz.

Alarm ID'leri, kullanıcı/chat ID'leri, koşullar, hedefler, tarihler, tamamlanmış
kayıtlar, AUTOINCREMENT sayacı ve mevcut kur önbelleği korunur. Yarım kalmış
`claimed` gönderimler önceki güvenlik politikasıyla `uncertain` olur.
Abonelik ve günlük teslim tabloları eklenir; kullanıcılar otomatik abone edilmez.
`/sil` artık fiziksel DELETE yerine `cancelled` durumuna geçirir; iptal edilenler
saklanır. Eski sürümde zaten fiziksel silinmiş kayıtlar geri getirilemez.
Yedekler kişisel veri içerir; veritabanıyla aynı erişim korumasına tabi olmalıdır.
Eski uygulama sürümüne dönmeden önce botu durdurup uygun yedeği ayrı inceleyin;
eski kodu v2 şeması üzerinde çalıştırmayın.

## Bildirim güvenilirliği

Tüm Telegram metinlerinde bağlantı önizlemesi kapalıdır; kaynak bağlantıları
tıklanabilir kalır. Kur ekranı Türkçe ondalık ayıracıyla dört basamak,
fiyat zamanı (ECB modunda yalnızca tarih) ve son başarılı sorgu saatini ayrı gösterir.

Alarm durumları: `active → claimed → sent / uncertain / failed`; uygun kayıtlar
kullanıcı tarafından `cancelled` yapılabilir. `claimed` ve `sent` iptal edilemez.
SQLite üzerinde atomik `active → claimed` geçişi gönderimden **önce** kaydedilir.
Başarılı alarm tekrar kontrol edilmez. Çökme anında `claimed` kalan kayıtlar
açılışta `uncertain` yapılır. Telegram açıkça 429 ile reddederse yeniden denemek
güvenlidir; alarm aktif bırakılır ve belirtilen süre beklenir.

Telegram `sendMessage` idempotency anahtarı sağlamaz. Ağ zaman aşımında mesajın
ulaşıp ulaşmadığı kesin bilinemez. Tekrar bildirim riskini önlemek için belirsiz
gönderimler otomatik tekrarlanmaz; nadir durumda bildirim kaçabilir.
`/alarmlar sorun` teslim sorunu olan kayıtları gösterir; kullanıcı bunları iptal edip yeni
alarm oluşturabilir. Bu davranış **tam olarak bir teslimat garantisi değildir**.

## Kontrollü otomatik bildirim testi

Test aracı gerçek `RateService → AlertService → Telegram sendMessage` akışını
kullanır. Kur HTTP yanıtı `MockTransport` ile sabittir: USD/TRY=40, EUR/TRY=50.
Her çalıştırmada işletim sisteminin geçici klasöründe yeni SQLite dosyası açılır
ve sonunda bağlantılar kapatılıp silinir. `DATABASE_PATH`, üretim alarmları,
gerçek kur API'si ve üretim önbelleği kullanılmaz. Senaryolar test verisi olduğunu
belirten **TEST BİLDİRİMİ — SENTETİK VERİ** mesajı üretir.

Önce internetsiz önizleme (token veya `.env` okunmaz):

```powershell
.\.venv\Scripts\python.exe -m scripts.test_notification
```

Gerçek Telegram teslimatı için güncel botu yeniden başlatın, özel sohbetten
`/start` ve `/kimlik` gönderin. Aşağıdaki değişkene `/kimlik` yanıtındaki sayıyı yazın:

```powershell
$testChatId = 123456789
.\.venv\Scripts\python.exe -m scripts.test_notification --send --chat-id $testChatId --scenario above
.\.venv\Scripts\python.exe -m scripts.test_notification --send --chat-id $testChatId --scenario below
```

`--send` açıkça verilirse araç mevcut yerel yapılandırmadan tokeni çalışma
anında yükler; tokeni komuta yazmayın. Hedefin özel sohbet olduğu Telegram'dan
doğrulanır. `above`: 40 ≥ 39; `below`: 40 ≤ 41. Her komut en fazla bir test
mesajı gönderir, iki değerlendirmeyle aynı alarmın tekrar gönderilmediğini sınar.
Beklenen durum `sent`, çıkış kodu 0'dır. Test aracı polling başlatmadığı için
çalışan botla birlikte kullanılabilir; ikinci normal bot süreci başlatmayın.

Bildirim **gelmemesi** gereken kontroller:

```powershell
.\.venv\Scripts\python.exe -m scripts.test_notification --send --chat-id $testChatId --scenario not-reached
.\.venv\Scripts\python.exe -m scripts.test_notification --send --chat-id $testChatId --scenario stale
```

`not-reached`: 40 ≥ 41 sağlanmaz. `stale`: 30 günlük sentetik veri reddedilir.
Test aracı yeni piyasa ayrıştırıcısını ve güncellik kontrolünü kullanır;
sentetik broker verisi hiçbir zaman canlı sağlayıcı önbelleğine yazılmaz.
Her ikisinde de beklenen durum `active`, çıkış kodu 0 ve mesaj sayısı sıfırdır.
Tüm senaryolar `--send` olmadan çevrimdışı da çalıştırılabilir.
Gönderim hatası veya belirsiz teslimatta çıkış kodu 1'dir; otomatik tekrar yoktur.
Her yeni komut bağımsız bir testtir: tekrar çalıştırmadan önce sohbeti kontrol edin.
Başarılı API yanıtı, kullanıcının mesajı okuduğunu garanti etmez; sohbeti gözle doğrulayın.

## Docker ile çalıştırma

Docker Desktop'u Linux containers modunda başlatın. Yerel `.env` içinde tokeni
ayarladıktan sonra:

```powershell
docker compose up -d --build
docker compose logs -f --tail 100 bot
docker compose down
```

`bot-data` named volume, veritabanını konteyner yeniden oluşturulsa bile korur.
`docker compose down -v` verileri siler; rutin durdurmada kullanmayın.
Token imaja kopyalanmaz; `env_file` ile çalışma anında verilir.
`docker compose config` çıktısını paylaşmayın; token dahil çözülmüş ortamı
içerebilir. Doğrulama için `docker compose config --quiet` kullanın.

Aynı token ile yalnızca **bir bot süreci** çalıştırın; yerel süreç ve Docker'ı
aynı anda çalıştırmayın. Uygulama tek instance içindir. Docker 60 saniyelik
kapanış süresi verir; `restart: unless-stopped` ile süreç hatalarında yeniden başlar.

## Test ve kalite kontrolleri

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pip check
```

Testler Telegram tokeni ve internet istemez. `httpx.MockTransport` ile API
istek/yanıtları, SQLite CRUD ve yeniden başlatma, eşzamanlı claim ve limit,
kullanıcı izolasyonu, geçersiz girişler, üst/alt/eşit eşikler, çift bildirim
engeli, eski veri, ağ/429/500/bozuk JSON hataları, düğmeli akış ve uygulama
başlatma/kapanış bağlantıları doğrulanır. Telegram gönderimleri mock edilir.

İsteğe bağlı, yalnızca kur API'sine bağlanan gerçek sözleşme kontrolü:

```powershell
.\.venv\Scripts\python.exe -m scripts.check_provider
.\.venv\Scripts\python.exe -m scripts.check_provider --provider ecb
```

Geliştirme doğrulamaları ve ortam sınırlamaları `VALIDATION.md` içindedir.

Üretim veritabanına veya `.env` dosyasına dokunmadan yerel Docker imajını
derleyip ağsız geçici konteynerde doğrulamak için:

```powershell
.\.venv\Scripts\python.exe -m scripts.check_docker
```

Bu kontrol UID 10001'i, imajda `.env` bulunmadığını, v1 migration'ını, alarmın
korunup iptal edilmesini, aboneliği ve Agg PNG üretimini doğrular. Üretim volume'u
bağlanmaz; test verileri yalnızca geçici `/tmp` alanındadır. Docker imajı grafik
önbelleği için `MPLCONFIGDIR=/tmp/matplotlib` kullanır; salt okunur kök dosya
sistemiyle çalışır. Test için `kur-takip-bot:product-check` ayrı etiketi kullanılır.

## İşletim ve bilinen sınırlamalar

- Kullanıcı önceki sürümün tüm canlı Telegram testlerini başarıyla tamamladığını
  bildirmiştir. Yeni sağlayıcı HTTP üzerinden doğrulandı; bu sürümün Telegram
  uçtan uca doğrulaması güncel bot yeniden başlatıldıktan sonra yapılmalıdır.
- Sorgular arasındaki fiyat hareketleri kaçabilir. Broker gösterge fiyatı diğer
  kurumların fiyatından farklı olabilir; ücretsiz hizmet erişilebilirlik garantisi vermez.
- Piyasa kapalı veya veri eskiyse alarmlar bekler. İsteğe bağlı ECB modu günlük
  referans veridir ve kısa vadeli fiyat alarmı için uygun değildir.
- Uygulama ve internet bağlantısı açık kalmalıdır; bilgisayar uyurken çalışmaz.
- SQLite ve long polling ile tek instance hedeflenir; yatay ölçekleme,
  yönetim paneli veya ödeme/işlem entegrasyonu yoktur.
- Telegram kullanıcı ID'si, özel sohbet ID'si, alarm bilgisi ve zamanları SQLite'ta
  tutulur. Kullanıcı mesajları ve token veritabanına kaydedilmez. Veritabanı
  şifreli değildir; dosya/volume erişimini işletim sistemi düzeyinde sınırlandırın.
  Tamamlanan alarm kayıtları otomatik temizlenmez; operatör saklama politikasını belirler.
- Yedekleme için botu düzgün durdurup `data/` klasörünü veya Docker volume'unu
  yedekleyin. Çalışan SQLite dosyasını tek başına kopyalamak WAL verilerini atlayabilir.
- Dış servis kesintisinde son başarılı veri gösterilir; veri eşiği aşılmışsa
  bildirim gönderilmez. Yeniden deneme beklemesi de veritabanında korunur.
- Bağımlılıkların güvenlik güncellemeleri düzenli olarak izlenmelidir.

## Git ve GitHub güvenlik denetimi

Salt okunur, değerleri çıktıya dökmeyen denetim:

```powershell
.\.venv\Scripts\python.exe -m scripts.audit_repository --remote --report artifacts/security-audit.json
git diff --check
```

Araç tüm yerel blob/commit/tag nesnelerini (reflog ve erişilemeyen nesneler dahil),
geçmişteki hassas dosya yollarını ve mevcut paylaşılabilir dosyaları örüntülerle
tarar. Telegram/GitHub/AWS/API anahtarı, özel anahtar ve kimlik bilgili URL
örüntülerinde yalnızca kural adı, dosya ve nesne kimliği raporlanır; eşleşen değer
yazılmaz. Yerel `.env`, üretim veritabanı ve log dosyaları açılmaz. Git bütünlüğü
ve ignore kuralları ayrıca kontrol edilir. `.env.example` paylaşılabilir kalır;
`.env*`, veritabanları/yedekleri, anahtar dosyaları ve `artifacts/` dışlanır.

`--remote`, GitHub'ın herkese açık dal/etiket ref'lerini anonim API ile okur ve
yerel taramada kapsanan nesnelerde bulunmalarını doğrular. Fetch, commit, push
veya geçmiş yeniden yazma yapmaz. Çıkış 0: taranan kapsamda bulgu yok; 1: bulgu;
2: denetim/uzak kapsam tamamlanamadı. Gizli, farklı biçimli veya şifreli bir
değerin yokluğunu örüntü taraması mutlak olarak kanıtlayamaz. GitHub Actions
secrets, özel PR/fork geçmişi ve üçüncü taraf kopyaları bu denetimin kapsamında değildir.

## Portföy

Türkçe Bionluk sunumu ve bot çalıştıktan sonra çekilecek ekran görüntüsü önerileri
`PORTFOLIO.md` dosyasındadır. Bu depo bağımsız geliştirme yetkinliğini göstermek
içindir; gerçek bir müşteri teslimatı veya doğrulanmamış kullanıcı sayısı iddiası içermez.
