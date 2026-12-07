# Bionluk Portföy Sunumu

## Önerilen başlık

**Python ile Türkçe Telegram Döviz Takip ve Kişisel Kur Alarm Botu**

## Proje açıklaması

Bu projeyi, Telegram bot geliştirme ve güvenilir otomasyon konusundaki teknik
yetkinliklerimi göstermek amacıyla bağımsız olarak geliştirdim. Tamamlanmış bir
müşteri siparişi değildir.

Kur Takip Asistanı, kullanıcıların USD/TRY ve EUR/TRY gösterge kurlarını
Telegram üzerinden takip etmesini ve hedef kur alarmları oluşturmasını sağlar.
Türkçe menüler ve etkileşimli düğmeler ile döviz, eşik yönü ve hedef tutar seçilir.
Her kullanıcı yalnızca kendi alarmlarını ve özet aboneliğini yönetebilir. Kayıtlar SQLite
üzerinde saklandığından bot yeniden başlatıldığında kaybolmaz.

Ürün akışı USD, EUR ve TRY arasında hesaplama; son tamamlanmış günlük fiyatlardan
günlük/haftalık değişim; 7 ve 30 takvim günlük grafikler ve saat seçilebilen
günlük özet içerir. Grafikler ücretsiz geçmiş API verisiyle yerelde üretilir,
Telegram'a görsel olarak gönderilir. Eksik fiyatlar uydurulmaz; kaynak, gerçek
veri aralığı ve karşılaştırma tarihleri görünür. Günlük özet varsayılan kapalıdır
ve kullanıcı açarsa İstanbul saatine göre gönderilir.

Alarmlar aktif, tamamlanan ve iptal edilen kategorilerde; teslim sorunları ayrıca
listelenir. İptal edilen kayıtlar silinmez. Yedekli ve atomik SQLite migration,
önceki kayıtların ID'lerini ve geçmişini korur. Eski sürümde fiziksel silinmiş
kayıtlar yeniden oluşturulamaz.

Varsayılan veri kaynağı, API anahtarı gerektirmeyen biquote broker fiyat akışıdır.
İki parite tek HTTP isteğinde alınır; bid/ask orta noktası `Decimal` ile hesaplanır.
Bot varsayılan olarak 60 saniyede bir veri sorgular ve alarm koşullarını değerlendirir.
Bu, verinin sıfır gecikmeli olduğu veya her dakika mutlaka değişeceği garantisi değildir.
Fiyatın kaynak zamanı, broker adı ve son başarılı sorgu ayrı gösterilir.
Beş dakika eski veri veya kapalı piyasa durumunda alarmlar bekletilir.
Günlük ECB/Frankfurter referans modu ayrıca seçilebilir; kesintide otomatik
olarak bu moda geçilmez. Kaynak bağlantıları korunur, bağlantı önizlemeleri kapalıdır.

Ücretsiz sağlayıcının kullanım koşulları bot içinde ticari gösterime ve
önbelleğe izin verir; ham veriyi ayrı bir veri servisi olarak yeniden dağıtmak
yasaktır. Ücretsiz erişimde SLA yoktur. Bu proje işlem yapılabilir fiyat veya
lisanslı borsa verisi sunduğunu iddia etmez. Kaynaklar ve alternatiflerin
sınırlamaları [API_RESEARCH.md](API_RESEARCH.md) içinde açıklanır.

Bildirimlerde atomik veritabanı durum geçişleri kullanılarak tekrar gönderim
önlenir. Ağ hatası nedeniyle teslimatın belirsiz kaldığı durumlar ayrıca
gösterilir. Böylece dış servis hataları kullanıcıya anlaşılır biçimde yansıtılır.

## Gösterilen teknik yetkinlikler

İkinci geliştirme aşamasında komut kayıtları, yardım ve Telegram komut menüsü
tek kataloğa taşındı. Doğrudan komut, büyük harfli komut, bot adına yöneltilen
komut ve komut metaverisi eksik mesaj yolları gerçek Telegram Update nesneleriyle
test edilir. Başka bota yönelik komutlar yok sayılır; bilinmeyen komutlar
yardıma yönlendirilir. Hesaplama verisi ve hata yanıtları için regresyonlar vardır.

Grafikler KurTakip’in koyu lacivert ve yeşil renkleriyle 1200×1200 kare biçimde
hazırlanır. Büyük kapanış fiyatı, az sayıda eksen etiketi, gerçek tarih aralığı
ve okunabilir kaynak notu mobil sohbeti hedefler. Dönem değişimi ilk ve son
çizilen kapanış arasında hesaplanır; günlük/haftalık değişimle karıştırılmaz.

Git geçmişi ve herkese açık GitHub ref'leri, değerleri açığa çıkarmayan yerel bir
denetim aracıyla kontrol edilir. Bu, örüntü tabanlı denetimdir; mutlak güvenlik
sertifikası veya özel GitHub ayarlarının denetlendiği iddiası değildir. Commit
ve push kullanıcı tarafından yapılır.

- Python 3.12 ile modüler ve asenkron uygulama geliştirme.
- python-telegram-bot ile komutlar, inline klavyeler ve kişisel kullanıcı akışları.
- httpx ile REST API entegrasyonu, yanıt doğrulama, önbellek ve hata yönetimi.
- SQLite ile kalıcı veri saklama, parametreli sorgular ve kullanıcı izolasyonu.
- Decimal ile parasal eşik hesaplama ve katı giriş doğrulama.
- USD/EUR/TRY çapraz dönüşümleri ve Türkçe sonuç biçimlendirme.
- Matplotlib Agg ile sunucusuz yerel grafik üretimi; açık günlük mumların dışlanması.
- Kullanıcıya özel, açılıp kapatılabilir günlük özet ve kalıcı gönderim claim'leri.
- Yedekli SQLite migration, alarm geçmişi kategorileri ve sayfalama.
- Zamanlanmış görevler, veri güncelliği kontrolü ve tek seferlik bildirim mantığı.
- ECB yayın takvimini dikkate alan güncellik ve eski veri güvenlik kontrolü.
- Piyasa ve günlük veri modları; zaman damgası doğrulama, kapalı piyasa kontrolü.
- Toplu API isteği, sağlayıcıya özel kalıcı önbellek ve limitlere uygun sorgulama.
- Geçici SQLite ve sentetik API verileriyle üretimden bağımsız bildirim testi.
- Tokenin ortam değişkeninde saklanması ve gizli bilgi içermeyen JSON günlükleri.
- pytest ile mock API, veritabanı, iş mantığı ve handler testleri.
- Docker Compose ile taşınabilir kurulum ve kalıcı veri depolama.

## Bot çalıştıktan sonra önerilen ekran görüntüleri

1. **Karşılama:** `/start` mesajı ve ana menü düğmeleri.
2. **Kur ekranı:** USD/TRY ve EUR/TRY, pariteye özel fiyat zamanı, sorgu saati ve broker kaynağı.
3. **Alarm oluşturma:** Döviz ve üst/alt koşulu seçim düğmeleri.
4. **Alarm onayı:** Hedef tutar, alarm numarası ve tek seferlik bildirim açıklaması.
5. **Alarmlar:** Aktif/tamamlanan/iptal edilen kategoriler ve iptal düğmeleri.
6. **Bildirim testi:** Kontrollü senaryoyla gelen, **TEST BİLDİRİMİ — SENTETİK VERİ**
   etiketli tek seferlik alarm; test etiketi görüntüde korunmalı.
7. **Hata yönetimi:** Geçersiz tutar için Türkçe doğrulama mesajı.
8. **Teknik kalite:** Gerçek pytest sonuçları ve proje klasör yapısı.
9. **Hesaplama:** Doğrudan `/hesapla 100 USD TRY` sonucu ve veri kaynağı.
10. **Geçmiş:** Lacivert/yeşil 7/30 günlük grafik, gerçek tarih aralığı ve kapanış değişimleri.
11. **Günlük özet:** Kullanıcının seçtiği saat, abonelik durumu ve teslim sonucu.

Üretim alarmlarını ve gerçek kur verilerini değiştirmeden bildirim ekranı almak
için README'deki `scripts.test_notification --send --chat-id ...` komutunu
kullanın. Gerçek Telegram taşıma kanalı üzerinden sentetik verili test bildirimi
gönderilir; bu görüntüyü gerçek piyasa tetiklenmesi olarak sunmayın.
Tarihleri, test etiketini veya bildirimleri görselde değiştirmeyin.
Ekran görüntülerinde token, `.env`, kişisel hesap bilgileri ve sohbet ID'leri görünmemelidir.

## Dürüst sunum notu

Kullanıcı önceki sürümün bütün canlı testlerini başarıyla tamamladığını bildirdi.
Hesaplama butonu, değişimler, grafikler, alarm oluşturma/listeleme/iptal,
alarm geçmişi ve zamanlanmış günlük özet kullanıcı tarafından ayrıca canlı doğrulandı.
Bu aşamadaki komut ve tasarım değişiklikleri için yeni canlı teslimat iddiası
otomatik testlerden türetilmez. Önceki tek seferlik genel hatanın olay kaydı
olmadığından kesin kök neden belirlenemedi; güvenli konum tanısı eklendi.
Piyasa ve günlük geçmiş veri sözleşmeleri gerçek HTTP ile doğrulandı; dört gerçek
grafik üretilip görsel olarak kontrol edildi. Yeni özelliklerin Telegram uçtan uca
testi bu geliştirme oturumunda yapılmadı. Sentetik test mekanizması
korundu ve yeni piyasa veri akışıyla otomatik test edildi. Bu sürüm için canlı
teslimat iddiası operatör doğrulaması sonrası yapılmalıdır.
Gerçek olmayan müşteri yorumu, kullanıcı sayısı veya
performans istatistiği eklemeyin. Projeyi “bağımsız geliştirilmiş portföy projesi”
olarak sunun. Gösterge fiyatı işlem yapılabilir kur olarak, günlük veya gecikmeli
veriyi “anlık alım-satım kuru” şeklinde tanıtmayın.

Tüm çalışma bileşenleri ücretsiz erişim ve açık kaynak kütüphanelerle yerel
bilgisayarda çalışır. Ücretli API, abonelik, kredi kartı veya kiralık sunucu
gerektirmez. Ücretsiz sağlayıcı için SLA, bilgisayar kapalıyken özet gönderimi
ve sınırsız tarihsel arşiv sunulmaz. ECB modunda geçmiş grafik/değişim özelliği
etkin değildir; bu sınırlama kullanıcıya açıkça gösterilir.
