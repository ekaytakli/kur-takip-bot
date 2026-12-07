# Doğrulama raporu

Tarih: 7 Aralık 2026 (İstanbul). Ortam: Windows, Python 3.12.10;
Docker Engine 29.5.3, Linux konteyneri. Bu rapor ürün özelliklerinin son kodunu kapsar.

| Kontrol | Sonuç |
| --- | --- |
| `python -m pytest -q` | **186 passed**, 9,17 saniye; uyarı yok |
| `python -m ruff check .` | Başarılı |
| `python -m ruff format --check .` | Başarılı; 34 Python dosyası |
| `python -m pip check` | Bozuk/uyumsuz bağımlılık yok |
| `python -m scripts.test_notification` | Ağsız sentetik test: `sent`, çıkış 0 |
| `python -m scripts.test_notification --scenario stale` | Gönderim engeli: `active`, çıkış 0 |
| `python -m scripts.check_history --render-dir artifacts/history-preview` | Gerçek USDTRY/EURTRY geçmişi; 4 PNG başarıyla üretildi |
| Grafik görsel kontrolü | USD ve EUR için 7/30 gün; başlıklar, tarihler, fiyat eksenleri ve kaynak okunabilir |
| `python -m scripts.check_docker` | Son koddan test imajı derlendi; ağsız/salt okunur geçici konteyner kontrolü başarılı |
| Docker çalışma kullanıcısı | UID 10001; imajda `.env` yok |
| Docker migration / grafik | V1 kayıt koruma, yedek, iptal, abonelik ve Agg PNG başarılı |
| Yerel `.env` / Telegram tokenı | Okunmadı, görüntülenmedi, değiştirilmedi |
| Üretim veritabanı / bot servisi | Açılmadı veya değiştirilmedi; yeni sürüm başlatılmadı |
| Yeni özelliklerin canlı Telegram testi | Bu oturumda yapılmadı; gönderimler otomatik testlerde mock edildi |
| Ücretli API / abonelik / sunucu / kredi kartı | Kullanılmadı, hesap veya ücretli kaynak oluşturulmadı |

## Gerçek geçmiş veri doğrulaması

Ücretsiz `https://biquote.io/api/USDTRY/ohlc?interval=1d&limit=60` ve EURTRY
karşılığı sorgulandı. Her iki paritede 27 Eylül–6 Aralık 2026 arasında 60
kapanmış günlük mum, ayrıca 7 Aralık açık mumu vardı. Açık mum dışlandı.
Doğrulanan son kapanış değişimleri (canlı fiyat değişimi değildir):

| Parite | Günlük kapanış değişimi | Haftalık kapanış değişimi |
| --- | --- | --- |
| USD/TRY | +%0,03 (3 → 6 Aralık) | +%0,40 (29 Kasım → 6 Aralık) |
| EUR/TRY | +%0,10 (3 → 6 Aralık) | -%0,62 (29 Kasım → 6 Aralık) |

Kaynak mumlarda eksik günler vardır; program bunları doldurmaz. Günlük tanımı
son iki uygun tamamlanmış kapanıştır; haftalık tanımı 7 gün önceki veya en fazla
3 gün daha eski mevcut kapanıştır. Karşılaştırma tarihleri kullanıcıya gösterilir.
Seri garantili bir arşiv değildir. Kaynak koşulları [API_RESEARCH.md](API_RESEARCH.md)
içinde resmî bağlantılarla kaydedildi.

Grafikler `artifacts/history-preview/` altında üretildi ve dördü de görsel olarak
incelendi. PNG'ler gerçek geçmiş API verisinden oluşturuldu; sentetik veriler
sadece otomatik testlerde ve açıkça etiketli bildirim mekanizmasında kullanıldı.

## Test kapsamı

Önceki 128 test korunur; 58 yeni test eklenmiştir. Kapsam:

- USD/EUR/TRY çapraz hesaplamaları, virgüllü giriş, tutar sınırı ve eski veride ret.
- Eski alarm oluşturma/claim/429/belirsiz teslimat güvenliği, kullanıcı izolasyonu.
- Aktif/tamamlanan/iptal edilen kategoriler, sayfalama, başkasının alarmını iptal edememe.
- Fiziksel silme yerine iptal kaydı; aynı koşulun sonradan yeniden kurulabilmesi.
- V1 yedeği, ID'ler, tarihler, kur önbelleği ve AUTOINCREMENT sayacının korunması.
- Migration tekrarlanabilirliği; hata halinde transaction rollback; yeni şemanın reddi.
- Günlük özetin varsayılan kapalı olması; kullanıcı bazında saat/aç-kapat izolasyonu.
- İstanbul saatine göre gönderim penceresi, aynı gün tekrar engeli ve ertesi gün tekrarı.
- Eşzamanlı servisler arasında atomik özet claim'i; yeniden başlatmada belirsiz teslimat.
- Telegram 429 beklemesi, ağ zaman aşımında tekrar etmeme, engellemede abonelik kapatma.
- Veri sorgusu sırasında abonelik kapatılırsa gönderimin durması.
- Geçmiş API şekli, OHLC tutarlılığı, tarih/para birimi doğrulama, sample/bozuk veri reddi.
- Açık gün mumunun dışlanması, tarihli yüzdelik değişimler, yetersiz veri açıklaması.
- Tarihsel önbellek, tek sorguyu paylaşan eşzamanlı istekler, ağ/429/500/eski veri hataları.
- Gerçek PNG çözümü ve Telegram fotoğraf çağrısına üretilmiş resmin iletilmesi.
- Yeni menüler, özel sohbet zorunluluğu, adımlı giriş ve zamanlanmış görev bağlantıları.

Testlerde `PYTHON_DOTENV_DISABLED=1` yerel `.env` okumayı kapatır; alt süreçler
de devralır. Testler geçici SQLite, sahte token, MockTransport ve mock Telegram
kullanır. Üretim dosyaları veya gerçek kullanıcı verileri test girdisi değildir.

## Docker ve yerel ortam

Yerel Docker Desktop başlangıçta kapalıydı; arka planda başlatıldı. Test imajı
`kur-takip-bot:product-check` etiketiyle derlendi. Konteyner `--rm --network none
--read-only --tmpfs /tmp` ile çalıştı; üretim volume'u bağlanmadı ve token
aktarılmadı. Grafik önbelleği `/tmp/matplotlib` içindedir. Kısa test konteyneri
sonunda kaldırıldı; üretim Compose servisi başlatılmadı.

Matplotlib 3.10.8 ve alt bağımlılıkları sabitlendi. NumPy 2.5.5'in Matplotlib ile
verdiği deprecation uyarısı, uyumlu NumPy 2.3.5 kullanılarak giderildi. Kontroller
Windows Microsoft Store Python başlatıcısı nedeniyle normal Windows erişiminde,
mevcut proje sanal ortamıyla çalıştırıldı.

## Üretime geçiş ve açık sınırlamalar

Kodda migration hazırdır; gerçek veritabanına geçiş bu oturumda uygulanmadı.
Kullanıcı mevcut tek botu durdurup bağımlılıkları güncelleyerek yeniden başlattığında
ilk açılışta tutarlı v1 yedeği alınır ve atomik v2 geçişi yapılır. Kullanıcının
eski canlı testleri başarılıdır; yeni hesaplama, grafik, kategori ve özet akışları
Telegram'da yeniden gözle doğrulanmalıdır. Token değişikliği gerekmez.

Ücretsiz sistem kendi açık bilgisayarında çalışır; bilgisayar uyurken bildirim
ve özet gönderilmez. Ücretsiz SLA veya garantili 7/24 barındırma sunulmaz.
Geçmiş veri yoksa ilgili grafik/oran üretilmez. ECB modunda geçmiş grafik/değişim
özelliği sunulmaz. Kapalı/eski piyasada hesaplama ve alarm engeli korunur.
Özetler seçilen saatten sonraki 15 dakika içinde denenir; kaçırılan günler
biriktirilmez. Ağ belirsizliğinde tam teslim garantisi yoktur; durum `/ozet` ve
alarm teslim sorunları ekranında görünür. Önceki sürümde fiziksel silinmiş
alarmlar kurtarılamaz. Hiçbir ücretli hizmet bu sınırları aşmak için kullanılmadı.
