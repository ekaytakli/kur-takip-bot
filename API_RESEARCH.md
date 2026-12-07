# Döviz veri sağlayıcısı değerlendirmesi

Kontrol tarihi: 7 Aralık 2026. Resmî ürün, dokümantasyon ve kullanım koşulları
incelendi; ücretsiz erişimin kalıcı olduğu veya kesintisiz çalışacağı varsayılmadı.

| Sağlayıcı | Güncellik ve ücretsiz sınır | Anahtar | Ticari kullanım / karar |
| --- | --- | --- | --- |
| [biquote](https://biquote.io/docs/) | Tick verisi; IP başına 15.000 istek/dakika. Sabit güncelleme süresi veya SLA garantisi yok. | Gerekmez | [Koşullar](https://api.biquote.io/terms.html) bot içinde gösterime, önbelleğe ve ticari kullanıma izin veriyor; ham veri servisi olarak yeniden dağıtım yasak. Varsayılan olarak eklendi. |
| [Twelve Data Basic](https://twelvedata.com/pricing) | [Forex](https://twelvedata.com/forex): en az dakikada bir güncelleme; Basic 8 kredi/dakika, 800/gün. | Gerekir | Basic kişisel/iç kullanım içindir; kullanıcılara sunulan ürün için business plan gerekir. Ücretsiz ticari bot için seçilmedi. |
| [Live-Rates](https://www.live-rates.com/) | Feed yaklaşık saniyelik; anahtarsız yalnızca 3 istek/saat/IP. | Düşük limitte gerekmez | [Ticari gösterim izni ücretli abonelikte](https://www.live-rates.com/terms-privacy); ücretsiz erişim 1–5 dakika hedefini karşılamıyor. |
| [ExchangeRate-API Open](https://www.exchangerate-api.com/docs/free) | Günde bir güncelleme. Kesin sayısal açık kota verilmez; saatte bir sorgu önerisi limit aşmıyor. Anahtarlı Free: 1.500 istek/ay, yine günlük veri. | Open için gerekmez | Atıfla ticari para dönüşümü mümkün; yeniden dağıtım yasak. Fiyat alarmı için yavaş. |
| [exchangerate.dev Free](https://exchangerate.dev/pricing) | 5.000 istek/ay, 10/dakika; ücretsiz veride 15 dakika gecikme. | Plan için gerekir | Bağlantılı atıfla ticari kullanım mümkün. 1–5 dakika veri güncelliğini karşılamıyor. |
| [Crystal Ball Markets](https://crystalballmarkets.com/markets/rates-api) | Dosyalar dakikalık; en az 60 saniye önbellek, 60 istek/dakika. Bazı kurlar merkez bankası referansı olabilir. | Kendi seçtiğiniz site anahtarı | Kendi alan adında görünür atıf ve site doğrulaması istiyor. Telegram sohbeti tek başına bu koşulu karşılamıyor; seçilmedi. |

Twelve Data'da iki sembolü 5 dakikada bir sorgulamak, sembol başına bir kredi
varsayımıyla günde 576 kredi eder; 1 dakikada bir sorgu 2.880 kredi eder.
Kota hesabı, ticari gösterim lisansı sorununu ortadan kaldırmaz.

## Seçilen yaklaşım ve doğrulamanın sınırı

biquote üzerinde `USDTRY` ve `EURTRY` tek toplu istekte gerçek HTTP 200 yanıtıyla
doğrulandı. İlk yanıtta veri zamanları 13:11:02 / 13:11:05 UTC idi. Daha sonraki
uygulama kontrolünde 13:16:19 / 13:16:39 UTC zamanları geldi ve uygulamanın
güncellik kontrolü `FRESH` sonucunu verdi. Bu iki gözlem akışın değiştiğini doğrular;
uzun dönem erişilebilirlik veya her dakikada mutlaka yeni tick garantisi değildir.

Bot, broker bid/ask değerlerinin `Decimal` ile hesaplanan orta noktasını kullanır.
Bu, merkezî veya işlem yapılabilir tek bir “gerçek kur” değildir; kaynaklara göre
farklılaşabilen gösterge fiyatıdır. Telegram'da sağlayıcı ve broker adı, her
paritenin kendi fiyat zamanı, sorgu zamanı ve durum bilgisi gösterilir.

Varsayılan sorgu ve alarm değerlendirmesi 60 saniyedir; iki parite tek istektir.
Bu, kullanıcı sayısından bağımsız yaklaşık 1.440 istek/gün demektir; limitin çok
altındadır. Menü sorguları aynı kilitli önbelleği paylaşır. `MARKET_POLL_SECONDS`
60–300 saniye aralığında ayarlanabilir. Daha seyrek sorgu ara hareketleri kaçırabilir.

Ücretsiz hizmetin SLA'sı yoktur. Sağlayıcının kendi hakları ve üçüncü taraf kaynak
koşulları geçerlidir; ticari ürünün veri sağlayıcısına dönüşmesine izin verilmez.
Ücretli plan, deneme aboneliği veya hesap açılmadı. Otomatik günlük veri yedeğine
geçilmez: kesintide son veri gösterilir, güncellik güvenliği geçerli kalır.

## Ücretsiz geçmiş veriye erişim

7 Aralık 2026'da [OHLC belgeleri](https://biquote.io/docs/) ve
[ticari kullanım koşulları](https://api.biquote.io/terms.html) yeniden kontrol edildi.
Günlük seri `GET /api/{symbol}/ohlc?interval=1d&limit=60` ile anahtarsız alınabiliyor.
Koşullar geçmiş fiyatların gösterimine ve ürün içinde önbelleğe alınmasına izin
veriyor; ham veri servisi olarak yeniden dağıtımı kapsamıyor. Üçüncü taraf
kaynak hakları ve ücretsiz hizmetin garanti vermemesi geçerli kalıyor.

USDTRY ve EURTRY gerçek HTTP yanıtlarında 27 Eylül–6 Aralık 2026 aralığında
60 tamamlanmış günlük mum ve ayrıca açık gün mumu görüldü. Uygulama açık mumu
kullanmadan her iki paritenin 7/30 günlük PNG grafiklerini üretti. Sağlayıcı
OHLC'nin tick derlemeleri, MT5 geçmişi ve bootstrap kaynaklarını içerebildiğini
belirtiyor; canlı fiyatla geçmiş kapanışlar doğrudan birleştirilmiyor.
Ücretsiz kayan pencere derinliği değişebilir; eksik veri doldurulmaz. Bu
özellik için ücretli arşiv veya başka bir abonelik alınmadı.
