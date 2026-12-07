# Doğrulama raporu — ikinci geliştirme aşaması

Tarih: 7 Aralık 2026 (İstanbul). Windows / Python 3.12.10.
Kullanıcı, önceki sürümün hesaplama butonu, değişim, grafik, alarm oluşturma,
listeleme, iptal, geçmiş ve zamanlanmış özet canlı testlerinin geçtiğini bildirdi.
Bu rapor yeni komut düzeltmelerini, tasarımı ve güvenlik denetimini kapsar.

| Kontrol | Sonuç |
| --- | --- |
| `python -m pytest -q` | **239 passed**, 34,82 saniye; uyarı yok |
| `python -m ruff check .` | Başarılı |
| `python -m ruff format --check .` | Başarılı; 38 Python dosyası |
| `python -m pip check` | Uyumsuz/bozuk bağımlılık yok |
| Gerçek Telegram Update/Application ile komut yönlendirme | 12 komut; metaverili ve metaverisiz yollar başarılı |
| Telegram menüsü | Aynı katalogdan 12 komut; varsayılan/özel sohbet ve genel/TR kapsamları mock API ile doğrulandı |
| Gerçek geçmiş veriden grafik | USD/EUR, 7/30 gün: dört 1200×1200 PNG başarılı |
| Mobil görsel kontrol | Dört resim 360×360 önizlemede incelendi; fiyat, tarihler, değişim ve kaynak sığıyor |
| `python -m scripts.check_docker` | Yeni koddan yerel test imajı derlendi; ağsız/salt okunur konteyner kontrolü geçti |
| Git nesneleri | 52 blob/commit/tag nesnesi tarandı; örüntü eşleşmesi yok |
| Git bütünlüğü | `git fsck --full` başarılı |
| Public GitHub kontrolü | `origin`: 1 yayımlanmış ref; ilgili nesneler yerelde mevcut ve tarama kapsamında |
| Ignore kuralları | `.env`, yerel ortam, DB/yedek, anahtar ve artifacts dışlanıyor; `.env.example` paylaşılabilir |
| Token / yerel `.env` | Açılmadı, görüntülenmedi, değiştirilmedi |
| Üretim veritabanı / bot | Açılmadı, değiştirilmedi; üretim botu yeniden başlatılmadı |
| Commit / push / fetch / geçmiş yeniden yazma | Yapılmadı; HEAD `92d385f477616932aba5b9a62cbfd2cc30e747ca` kaldı |
| Ücretli hizmet | Kullanılmadı; hesap, abonelik veya maliyetli kaynak oluşturulmadı |
| Yeni sürümle gerçek Telegram teslimatı | Bu oturumda yapılmadı; testler sahte bot/token kullanır |

## Komut arızasının araştırılması

Değişiklik öncesi gerçek Update/CommandHandler/Application regresyonunda:

- `/hesapla 100 USD TRY`: başarılı.
- `/hesapla@KurTakipTestBot 100 USD TRY`: başarılı.
- `/HESAPLA 100 USD TRY`: hatalı biçimde bilinmeyen komuta yönlendi.
- BOT_COMMAND entity'si olmayan `/hesapla 100 USD TRY`: normal metin akışına düştü.

Bu dört testin ikisi önce başarısız, düzeltmeden sonra tamamı başarılıdır.
CommandHandler komut adını küçük harfle eşleştirirken uygulama ham harflerle
route seçiyordu. Ayrıca normal metin fallback'i komutları ayrıştırmıyor ve
fallback handler context.args alanını doldurmuyordu. Ortak parse_command artık
komut adını normalize eder, mesajın argümanlarını okur ve bot mention'ını denetler.
Metaverisiz slash komutları da aynı yoldan geçer. Başka bota ait komutlar yok sayılır.

Kullanıcının standart komutu canlıda neden çalışmadığına ilişkin eski Update
veya süreç sürümü kaydı bulunmadığından, bunun kesinlikle bu iki durumdan biri
olduğu ileri sürülmez. Çalışan eski süreç/istemci durumu bu oturumda incelenmedi.
Kayıtlı komutlar ve fallback sırası gerçek dispatcher üzerinden test edilmiştir.

Tek seferlik genel işlem hatasını doğrulayacak kalıcı yerel olay logu bulunmadı.
Geçmiş olayın kesin kök nedeni çözülememiştir. Önleyici olarak geçersiz fiyatlar
(0, NaN, sonsuz) doğrulama hatasıdır; beklenen Decimal, SQLite ve HTTP hesaplama
hataları kullanıcıya güvenli bir yanıt verir. Beklenmeyen hata tanısı yalnızca
exception türü, izin verilen komut adı ve proje dosya/satırını kaydeder.
Exception metni, URL, token, kullanıcı mesajı, tutar ve yerel değişkenler yazılmaz.
Regresyonlar hassas örnek hata metninin loga/yanıta sızmadığını doğrular.

## Grafik ve arayüz

KurTakip paleti: lacivert `#0B1426`, yeşil `#32D39A`.
Kare resim, büyük son kapanış değeri, dört tarih etiketi ve daha büyük eksen
metinleri kullanılır. Dönem değişimi çizilen ilk/son gerçek kapanıştan hesaplanır;
günlük/haftalık oranlarla aynı dönem olarak sunulmaz. Açık günlük mum dışlanır;
eksik günler doldurulmaz. Kaynak, gerçek tarih aralığı ve gözlem sayısı görünür.

Dört gerçek grafik ve mobil önizlemeleri `artifacts/history-preview/` altındadır.
Bu klasör Git dışında tutulur. Önceki veri koruma, alarm, abonelik ve sentetik
bildirim testlerinin tamamı geçer; veritabanı şeması bu aşamada değiştirilmedi.

## Güvenlik denetiminin kapsamı

`python -m scripts.audit_repository --remote --report artifacts/security-audit.json`
sonuç kodu 0'dır. Son taramada 52 Git nesnesi, 56 tarihsel yol ve 51 mevcut
paylaşılabilir dosya incelendi. Yerel nesne taraması reflog/erişilemeyen nesneleri
de kapsar. Telegram, GitHub, AWS, özel anahtar, API anahtarı, atanmış parola ve
kimlik bilgili URL örüntülerinde bulgu yoktur. Çıktı eşleşen değerleri içermez.

GitHub'ın public API'si anonim ve salt okunur kullanıldı. Yayımlanmış dal/etiket
ref'i yerelde mevcut olduğundan aynı nesne taraması onu da kapsar. Yeni nesne
indirilmedi, remote veya ref değiştirilmedi. Başlangıç ve bitiş HEAD aynıdır.

Ignore denetimi NUL ayırıcılı binary stdin/stdout kullanır; Windows CRLF'nin
probe adlarını değiştirmemesi için regresyon testi vardır. `.env.example`
kural dışı bırakılır; `.env` ve `.env.local` dışlanır. DB migration yedekleri,
özel anahtar uzantıları ve artifacts da yanlışlıkla eklenmeye karşı dışlanır.

Bu sonuç, taranan kapsamda eşleşme bulunmadığını gösterir; mutlak gizli bilgi
yokluğu kanıtı değildir. Farklı biçimli/şifreli sırlar, GitHub Actions secrets,
özel PR/fork geçmişi ve üçüncü taraf kopyaları denetlenmedi. Lokal gerçek `.env`,
üretim veritabanı ve log dosyası içerikleri açılmadı. Denetim çıktısına gizli
bir değer veya kullanıcı kaydı yazdırılmadı.

## Değişen dosyalar

- `kur_bot/commands.py` (yeni), `app.py`, `handlers.py`, `models.py`: ortak katalog,
  yönlendirme, menü kapsamları, sade metinler ve güvenli hesaplama/tanı.
- `kur_bot/history.py`: KurTakip paleti ve mobil grafik düzeni.
- `.gitignore`, `scripts/audit_repository.py` (yeni): paylaşım koruması ve salt okunur tarama.
- `tests/test_command_dispatch.py` ve `tests/test_security_audit.py` (yeni);
  `tests/test_app.py`, `tests/test_handlers.py`, `tests/test_history.py` güncellendi.
- `README.md`, `PORTFOLIO.md`, `VALIDATION.md`: yeni davranışlar, sonuçlar ve sınırlar.

Toplam 15 kaynak/belge dosyası değişti veya eklendi. Önizlemeler ve makine
okunur güvenlik raporu artifacts içinde tutulur; commit kapsamına girmez.

## Devreye alma

Kullanıcı değişiklikleri inceleyip commit/push işlemlerini kendisi yapacaktır.
Bot yeni kodla tek süreç olarak yeniden başlatılınca komut menüsü senkronize olur:

```powershell
.\.venv\Scripts\python.exe -m kur_bot
```

Docker kullanılıyorsa yerel süreç kapalıyken `docker compose up -d --build`.
Bu oturumda Compose üretim servisi veya veri volume'u kullanılmadı; test imajı
`kur-takip-bot:product-check` ayrı etiketindedir. Yeni canlı doğrulamada doğrudan
`/hesapla 100 USD TRY`, büyük harfli komut, `/yardim`, komut menüsü ve 7/30 gün
grafikleri denenmelidir. Hesaplama için güncel veri ve açık piyasa gerekir.
