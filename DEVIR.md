# Masal · Devir notu

Son güncelleme: 30.12.2026 · sürüm 1.216.0. İşi bırakan bu dosyayı günceller, devralan önce bunu, sonra `CLAUDE.md`'yi okur.
Depo herkese açık: buraya bakiye, adres, şifre, anahtar yazılmaz.

## İş günlüğü (en yeni üstte; her iş biter bitmez yazılır, son 20 kayıt kalır)
- 30.12 12:01 · BİTTİ · 1.217.0 (Mustafa: hızlı al-kaç sürsün, masa kapanmasın, her şeyi kendim açıp kapatayım, fazlayı temizle): Al-kaç kuralı masa masa Ayarlar'dan (alkac.r); bot artık kayıttaki eski kopyayı değil geçerli kuralı kullanır (hataydı). Ucuz giriş: vadeli açılış önce 8 sn kuyrukta (post_only), dolmazsa piyasa; belirsizlikte ikinci emir yok; açılışta sahipsiz kuyruk emri iptal. Simya: %12'de yarısı, kalan zirveden %8 dönünce (elle alınan token dahil). Kullanılmayan kod silindi. Bağımsız denetimin 10 bulgusu düzeltildi. Ölçüm: 1 yıl 15 dk mum, 26 sembol, 368 hızlı kural, hiçbiri ücretten sonra artı değil; kural sayıları bu yüzden değişmedi. Sınandı: bütün testler, sahte borsa, ekran 360/393. Denenmeyen: gerçek borsada kuyruk emri, gerçek telefon.
- 30.12 11:08 · BİTTİ · 1.216.1 (Mustafa: Ayarlar'da bölüm başlığına basınca köşeli kutu çıkıyor): başlık basılınca küçülmez, zemini kartın köşesinde kalır; Uygulama sekmesinde kart arası 8 px. Bütün ekranlar basılı hâlde tarandı (393 açık, 360 koyu): başka yok. Yalnız ekran.
- 30.12 10:58 · BİTTİ · 1.216.0 (Mustafa: menüler karmaşık, oklar bizimki gibi değil, yeni düzene geçelim): Ayarlar'ın işlem sekmeleri aynı sırada, bölümler başlık başına tek listede; dağılmış 'Al-kaç kapalıyken geçerli' alanları tek kartta; açılan kartın başlığı ile içi aynı kutuda. Alım satım kodu, ayar değerleri ve kayıt biçimi aynı. Sınandı: bütün testler; eski ve yeni ekranın bütün alanları Al-kaç açık / kapalı karşılaştırıldı (kayıp yok); 360/393 açık / koyu TR / EN. Denenmeyen: gerçek telefon.
- 30.12 · BİTTİ · 1.215.6: tools/test_bell.py Playwright yokken tarayıcı kısmını atlar, statik kontroller zorunlu. CI bot işi bu yüzden düşüyordu. Para taşınmadı.
- 30.12 · BİTTİ · 1.215.5 (Mustafa: zil yine kayboluyor, bulut gri ve dönüyor): nBadge konu bilinmeden zili gizlemez ve masal_bell silmez. Ayar okunamazsa hatırlanan zil kalır. Bulut ilk boyamada cok; ilk yüklemede dönmez; kırmızı yalnız eşitleme düşünce. Son canlı saat masal_live ile ilk satırda. Mod ve kural noktası da hatırlanır. Para taşınmadı.
- 30.12 · BİTTİ · 1.215.4 (Mustafa: zil geç geliyor): Bildirim zili, bildirim açık sahibin cihazında ilk boyamada yerinde. Bayrak masal_bell; misafir, kilit ve bildirim kapalıyken silinir. Zile notlar gelmeden basmak bildirim sayfasını açar. Mod düğmesi ve Canlı saati ilk satırda yer tutar. Misafir başlık düğmeleri ilk boyamada gizlenir. Para taşınmadı.
- 30.12 · BİTTİ · 1.215.3 (bağımsız denetim 1.215.2): Spot/Global kırılımı saatlik en yüksek ve saatlik hacimle; 15 dk hacim kapısı kalktı. Saat ancak kapanış dilimi gelince sayılır. Mum ancak alım kabul edilince yazılır. Spot kullanım payı uygulanır. TR Spot ile Futures/Atılım ters pozisyon iki yönde kapalı. Futures haber ve Atılım coini. Atılım stop mesafesi Al-kaç stopu. Simya iz süren stop ve deneme bildirimi Al-kaç'ta yok. Trend çıkışı Al-kaç'ta çalışmaz. Nöbetçi ve Asistan Al-kaç durumunu yazar. Para taşınmadı.
- 30.12 · BİTTİ · 1.215.2 (Mustafa: canlı Al-kaç ölçülen kuralla aynı olsun): Spot ve Global kırılımı 15 dk mumda 4 saat değil, saatlik kapanışta 16 saat. Haber yasağı, eşitleme, fark ve ücret yeni alımı keser; eski kademe ve piyasa kapısı bu modda kesmez. Al-kaç açıkken kayıtlı ters pozisyon izni uygulanmaz. Hisse otomatik listesi ölçülen 12 likit hisse; elle liste durur. Spot coin sayısı kuraldan (3). Para taşınmadı.
- 30.12 · BİTTİ · 1.215.1 (PR 33 denetimi): Kasalar yüzde aktarımı src bot iken masa nakdini tabana katar; alınan kadar bütçe düşer. Global 60 sn bırakma beklemesi bu seçimde yok. g2m aynı tabanı kullanır. Kurallar parasız masada PARA YOK yazar. Ölçüm yazısı 180 gün. Futures ekleme Al-kaç zararını kuraldan okur. Hisse 12 hisse ve Atılım ölçümü kayda geçti. Para taşınmadı.
- 30.12 · BİTTİ · 1.215.0 (Mustafa: Kurallar, Ayarlar, Kasalar, hız, yayın): Al-kaç açıkken Kurallar botun kullandığı kuralı ve masanın gerçek durumunu yazar; ölçüm öneridir, kuralı değiştirmez. Aynı mum koruması kayıtta durur. Al-kaç kodu hata verirse eski stratejiye dönülmez. Atılım çıkışı kâr, zarar ve süre; en küçük bütçe 15 USDT. Ayarlar'da Al-kaç işlem sekmelerinin başında; eski alanlar kapalı bölümde durur, kayıt silinmez. Kasalar boş paranın nerede durduğunu yazar; masa nakdi yalnız açık düğmeyle gider. Bağımsız okumalar birlikte sorulur. Uygulama betikleri önceden iner. Para taşınmadı. Sınanan: bütün testler, `tools/test_hiz_okuma.py`, uydurma veriyle Kasalar ve Ayarlar 360/393.
- 30.12 · BİTTİ · 1.214.0 (Mustafa: Atılım'da elle kapat / ekle / aç, TL, öteki masalarla aynı ekran): Atılım komutu ana turda emir vermez; işçi kendi kilidinde bir kez uygular. İşçi yoksa sebep kayda yazılır. Elle kapatılan coin aynı mumda yeniden açılmaz. Ekran Futures ile aynı kahraman, pozisyon satırı, bakiye seyri, işlem ve not düzeninde; TL karşılığı var. VWAP açık kalır. Al-kaç açıkken çıkış yazısı kâr %3,5, zarar %2,2, 16 saat. Sınanan: bütün testler, `tools/test_deneme_elle.py`, 360/393.
- 30.12 · BİTTİ · 1.213.2 (yeniden denetim): Al-kaç turu `desk_fix` kaydını silmiyordu sanılıyordu, siliyordu; kapatılan masa sonraki turda yeniden açılıyordu. Kayıt korunur. Al-kaç kapalı kaydedilince yeniden başlatınca da kapalı kalır. Çevrimdışı aynı kayıtta uyarı ve yeniden deneme durur. Atılım "durmasına kalan" botun %95 sınırını kullanır. Futures Al-kaç çıkışı bölünme ayarını ve elle stop tutuşunu bekler. Sınanan: bütün testler, dosyadan yeniden yükleme ile `desk_once → tick → desk_once`.
- 30.12 · BİTTİ · 1.213.1 (bağımsız denetim): Ayarlar › Uygulama'da Al-kaç bölümü çizilir. Aynı mumda kapanan coin yeniden alınmaz. Futures Al-kaç girişi seans, yön sınırı ve Global ters pozisyon korumasından geçer; kaldıraç masanın ayarıdır; eski ATR çıkışı bu modda çalışmaz. Simya kârda tamamını satar, süre mod açılışından sayılır, kazanç kapısı Al-kaç'ta yeni alımı kesmez. Atılım %2,2 zararı canlı fiyatta da kapatır; bütçe yetmezse açılmaz. Kilit tutarı açık özete yazılmaz. Kapatılan masa yeniden açılmaz. Sınanan: bütün testler, `tools/test_alkac_denetim.py`, uydurma hesapla Ayarlar › Al-kaç ve masa şeridi.
- 30.12 · BİTTİ · 1.213.0 (Mustafa: bütün masaları aç, ayar ile ekran aynı olsun, yalnız al-kaç): Al-kaç açıkken Spot, Global, Futures, Hisse, Simya ve Atılım yeni işlemi yalnız al-kaç kuralıyla açar; eski uzun tutan strateji yeni alım açmaz. Eldeki pozisyon stopunu korur; kâr ve süre modun açıldığı andan sayılır, ilk turda toplu satış yok. Kâr kilidi moddan sonraki kâra bakar. Ortak sınır Atılım parasını da sayar. 180 gün, 11 coin, seçim 120 / doğrulama 60, ücret + kayma, vadelide fonlama: hiçbir kural artı değil; en az kötüleri kullanılıyor (Spot doğrulama −%15,5, Global −%5,1, Futures −%3,5, Hisse −%7,9). Simya için uzun mum yok. Para taşınmadı. Ayarlar › Al-kaç kapatılınca eski kapılar döner. Bir kez masalar açılır; bütçe uydurulmaz.
- 30.12 02:00 · BİTTİ · 1.212.0 (Mustafa: hataları düzelt, hızlandır, al-kaç; Masal'daki paranın tamamının kaybını kabul ediyor): ekran hataları düzeldi (Ajan masası Spot'u yenileyici kapalıyken açık yazıyordu; Atılım halkada, kartta ve akışta yoktu; kilitliyken Simya 0, Futures kapalı görünüyordu; misafir Spot açıklaması iki kez ve kayıtlı en iyi sonuçla çelişiyordu). Al-kaç bir kez açılır, Ayarlar › Al-kaç'tan kapanır: gerçekleşmiş kârın %40'ı kilitlenir, açık işlemler paranın %70'ini aşınca yeni alım durur. 90 gün, 5 coin, ücret + kayma: denenen hızlı kuralların hepsi eksi; kapılar bu yüzden açılmadı. Atılım eksik gelen bütçenin kalanını ayırır. Sınanan: bütün `tools/test_*.py`, `tools/test_alkac.py`, `npm run check`, misafir ekranı 360/393 açık/koyu TR/EN (taşma yok). Sınanmayan: gerçek telefon, gerçek hesap, canlı bot turu (bu ortamda borsa anahtarı yok), bağımsız ikinci denetim, Hisse ve Simya için ayrı 90 günlük al-kaç ölçümü.
- 29.12 23:33 · BİTTİ · 1.211.2 (Mustafa: "Onları da denetle"): 1.211.1'in denetlenmemiş düzeltmeleri bağımsız denetlendi. Fren, bildirim beklemesi, yedekten dönüş ve çeviri mantığı temiz çıktı. Bulunan ve düzelen (yalnız ekran / bildirim / yazı): "Hepsini durdur" açıkken Fren nöbetçisi "sakin" diyordu; "Frenler daraltıldı" balonu yeni botta hiç çıkmıyordu; yedekte olmayan fren alanı da değişiyordu; 360'tan dar telefonda masa tutarı kesiliyordu; fren bildirimi yüzdesi noktalıydı; eksik İngilizce. Emir, aktarım, kapı, stop, acil fren aynı. Düzeltmeler yayından önce iki tur daha denetlendi. `tools/test_denetim7.py` 1.211.1 kodunda 24 denetimde kalıyor, yenide geçiyor.
- 29.12 23:13 · BİTTİ · Devir notu düzeltmesi (kod ve sürüm değişmedi): "kâğıt denemeleri sürüyor" yanlıştı, süren deneme yok. 1.211.1'in yan etkisi, denetlenmeyen kısmı ve frenin durumu "Nerede kaldık"a yazıldı.
- 29.12 20:58 · BİTTİ · 1.211.1 (Mustafa: "ne gerekliyse yap düzelt hepsini yayınla", "frenler falan her şeyi düzelt"): (1) Portföy freni bir kez günlük %50'den %8'e, haftalık %80'den %15'e; Spot günlük kayıp sınırı %50'den %10'a indi (`settings.risk_fix`, işaret `risk.port_fix`). Yalnız yeni alımı durdurur, satış başlatmaz; sonra ne yazarsa o geçerli. (2) Kâğıt denemesi günlük testte iki günde düşüyordu, artık gün sayılır. (3) Fren sınırda gidip gelince bildirim yağmaz. (4) Yanlış cümleler, "sonraki test" günü, 'Hiç dokunmasaydım' kur farkı, 360 genişlikte kesilen tutar, eksik İngilizce. Sınandı: bütün testler, yeni `tools/test_risk.py`, 26–29 Aralık bot günlükleri (87 oturum, çökme yok), uydurma hesapla 360/393 ekranlar (taşma ve hata raporu), bağımsız denetim bir tur. Denenmeyen: gerçek telefonda gerçek hesapla görünüm, gerçek 30 günlük deneme. Dokunulmadı (öneri): acil fren (%90, her şeyi satar) ve Spot stopu (%47,5).
- 29.12 20:16 · BİTTİ · 1.211.0: (1) Yenileyicinin bulduğu yeni ayar önce 30 gün kâğıt üstünde denenir (`bot/kagit.py`). (2) Özet'te 'Hiç dokunmasaydım' satırı (`bot/kiyas.py`). Sınandı: bütün testler, `test_kagit` 62 senaryo, üç tarama gerçek OKX mumuyla, ekran 360/393 Türkçe ve İngilizce, bağımsız denetim iki tur (15 bulgu giderildi). Denenmeyen: gerçek 30 günlük deneme (zaman ister). Mustafa'nın kararı: masalar, yenileyiciler ve Canlı Ofis kalır (ona kolaylık sağlıyor), aylık karne istemiyor.
- 29.12 19:33 · KARAR (Mustafa) · Atılım'da VWAP açık kalır, Simya'nın toplam zarar sınırı olduğu gibi kalır. Risk kendisine anlatıldı; kapatma / düşürme önerisi yeniden yapılmaz.
- 29.12 19:30 · BİTTİ · Hesaplar arası devir sistemi: `tools/devir.py` + `CLAUDE.md` başındaki kural; Masal, 18-veri, yazdera, mizan depolarına kondu.
- 29.12 19:20 · BİTTİ · 1.210.5: Simya'da (ve Futures'ta) cüzdan / borsa listesi gecikince yanlış stop, fazla satış, çift maliyet ve sahte yatırma önlendi. `tools/test_gecikme.py`: eski kod 17 denemenin 13'ünde yanlıştı. Dört turda bağımsız denetlendi (son tur temiz). Gerçek işlemde henüz görülmedi.
- 29.12 19:06 · BİTTİ · 1.210.4: Simya'da eldeki tokene uygulamadan ekleme yapılınca cüzdan okuması gecikirse tokenin yanlışlıkla satılması önlendi (emir tarafında, küçük; testte önce hata gösterildi, sonra düzeldi). İkinci göz denetimi yapılmadı.
- 29.12 19:04 · BİTTİ · İşlem geçmişi ekranı 40 kurgu kayıtla Türkçe (360) ve İngilizce (393) denendi: taşma yok; işlem sebepleri İngilizceye çevrildi.
- 29.12 18:50 · BİTTİ · Devir notu kuralı: her iş anında buraya yazılacak.
- 29.12 18:48 · BİTTİ · 1.210.3: ikinci bağımsız denetimin 3 ekran hatası (Spot canlı fark, yeni token zararı, kademe için az para) düzeldi; defterde eski satışın ikinci kez sayılması önlendi.
- 29.12 18:46 · BİTTİ · İngilizce: ana ekranlar, Kurallar, Canlı Ofis, Atılım ve Ayarlar'ın bütün sekmeleri gerçekten İngilizce açılıp tarandı; yaklaşık 40 karşılık eklendi. Önceki "bakıldı" kaydı yanlıştı, ekran Türkçe açılıyordu.
- 29.12 18:38 · BİTTİ · 1.210.2: eğilim notunun çevirisi. 1.210.1 bir çeviri testi takılıyken yayınlanmıştı.

## Nerede kaldık
- Canlı sürüm 1.217.0 (30.12.2026). Yarım iş yok. Mustafa'nın kararı: hızlı al-kaç sürer, hiçbir masa kapatılmaz, masaları ve kuralı kendisi ekrandan yönetir; para kaybını kabul ediyor.
- Al-kaç kuralı masa masa Ayarlar'dan değişir (kâr, zarar, süre, kırılım). Al-kaç aç / kapa anahtarı ise ORTAK: kapatınca bütün masalar eski kurala ve kapılara döner; masa başına ayrı anahtar yok.
- Simya: %12 kârda yarısı satılır, kalan zirveden %8 dönünce; kalan yarıda süre sınırı yok. Geçmişle ölçülemedi.
- Ucuz giriş (kuyruk emri) varsayılan AÇIK ve doğrudan gerçek parada; planlanan 30 günlük parasız deneme yapılmadı. Yalnız Futures, Hisse, Atılım; Spot ve Global'de yok.
- Ölçüm: kripto 1 yıl, hisseler 8–10 ay (15 dk mum). 368 hızlı kuraldan ücretten sonra artı çıkan yok.
- Denenmeyen: gerçek borsada ilk kuyruk emri, gerçek telefon. Denetimin 10 bulgusu düzeltildi; düzeltmelerin kendisi ikinci kez bağımsız denetlenmedi (testleri var).
- Zarar yüzdesi sonradan değişirse açık işlemin borsadaki stopu yerinde kalır; önce yakın olan çalışır.
- Futures / Hisse son oturumlarda hiç işlem açamadı: 9 sinyalin 9'u "en küçük işlem bile bütçe/risk sınırını aşıyor" ile engellendi (masadaki para ya da işlem başına risk çok küçük). Ucuz giriş bu yüzden canlıda henüz çalışmadı.
- ntfy bildirim sınırı ara sıra doluyor (HTTP 429, son oturumda görüldü): o sırada telefona bildirim düşmeyebilir.
- Para: masa bakiyeleri bu ortamda okunmaz. Spot en az 50 TL, Global en az 5 USDT, Atılım en az 15 USDT, Simya cüzdanda SOL.
- Yenileyiciler eski stratejiyi ölçer; Al-kaç açıkken kapıyı kapatamaz. Süren kâğıt denemesi yok.
- Kalıcı dallar `main` ve `data`; ikisi de silinmez.

## 1.210.3'te yapılanlar
- Son değişiklikler ikinci kez bağımsız denetlendi; üç ekran hatası düzeldi. Emir ve aktarım kodunda hata çıkmadı.
- İngilizce ekranların hepsi açılıp tarandı, eksik çeviriler eklendi.

## 1.210.1'de yapılanlar
- Bağımsız denetimin 8 bulgusu düzeltildi (hepsi sayım / ekran; ayrıntı `CLAUDE.md` 1.210.1).
- Eğilim kuralı 2020–2025 günlük verisiyle (Binance vadeli arşivi, 446 coin, silinenler dahil, gerçek fonlama) bir kez sınandı ve KALDI: yılda −%7,4, düşüş %79, 6 yılın 5'i eksi. Kabul şartları sonuç görülmeden yazılmıştı. Betikler `tools/egilim_indir.py`, `tools/egilim_5yil.py`. Bu veri artık görülmüş sayılır: aynı veride ayar arama.

## 1.210.0'da yapılanlar
- Masaların kâr/zararı bütün ekranlarda aynı (`deskNet`). Özet toplamı artık Simya'nın eski zararını da içerir.
- Tutarların saydırılması kalktı; çeviri örneğindeki gerçek bakiye değişti.
- Spot'ta para yetmiyor ya da piyasa kapısı kapalıyken "ŞART TAMAM" yazmıyor, sebebi yazıyor.
- Bakiye seyri para giriş çıkışını kâr/zarar gibi göstermiyor. Yüzde ve virgül yazımı düzeldi.
- Alım satım, aktarım ve risk kodu değişmedi.

## Sıradaki iş
1. Al-kaç açık kalsın; kapatmak Ayarlar'daki işlem sekmesinin başından.
2. Al-kaç ölçümü yalnız öneri. Daha iyi aday çıksa da kural kendiliğinden değişmez.
3. İlk Futures / Atılım açılışından sonra kuyruk emrini doğrula (oturum günlüğü, Atılım / Futures notları). Simya için uzun mum geçmişi yok.
4. Eğilim izleme yalnız bilgi; 5 yıllık testte kaldı, gerçek paraya geçirme.
5. APK sonraya bırakıldı. İmza anahtarı depoda yok, Mustafa'da olmalı.

## Bilinen sınırlar
- Spot'un defter tutulmadan önceki sonucu kayıtta yok; Spot toplamına girmez. Global'in eski satışları masa toplamında durur.
- Bot ekrana son 40 işlemi gönderir; listeler daha eskisini göstermez. Atılım sayımı artık özetteki kapanış sayısını kullanır.
- Gerçek bakiye ve ayarlar şifreli: ekran görüntüsü olmadan görülemez.
- Al-kaç kilitli kârı ayrı kasaya taşımaz: yeni alımı durdurarak kilitler. Borsa alt sınırının altında transfer yok.
- Al-kaç açık işlem sınırını portföy freni yoluyla uygular; "Hepsini durdur" ayrı kalır.
- Al-kaç ölçümü 180 gün, 12 likit coin, Hisse'de 12 hisse, Atılım 9 coin ve 15 dk mum; seçim 120 gün / doğrulama 60 gün, ücret + kayma, vadelide fonlama. Hisse 12 hisse: kullanılan kural seçim −%10,6, doğrulama −%5,8. Atılım kullanılan kural seçim −%8,6, doğrulama +%0,4; seçim yarısı eksi olduğu için kural değişmedi. Aday %2,8 / %1,8 / 12 saat doğrulama +%1,3, seçim −%13,3. Simya için uzun mum yok.

## Mustafa'nın kararları
- Kısa, sade Türkçe; telefonda okunur. Sürekli onay sorma, işi bitir. Ne değişti / ne atlandı dürüstçe söylenir.
- Çekim, aktarım ve emir mantığı sormadan genişletilmez. Para işlemini Claude yapmaz.
- Günlük yedek istemedi. Hissede kademeli kâr alma kapalı, Futures'ta açık.
- Aynı anda iki hesapta çalışılmaz: birinde iş sürerken öbürü bekler.
- 29.12.2026: Masal'daki paranın tamamının kaybını kabul ediyor. Bütün masalarda yalnız Al-kaç. Atılım VWAP açık kalır. 1.213.0'dan beri Al-kaç açık ve eski kapılar bu modda yeni alımı kapatmaz. Kasalar'dan masa nakdi yalnız açık düğmeyle gider; bot kendiliğinden para taşımaz.

## Yayın
Testler `for t in tools/test_*.py; do python3 $t; done` → `git pull --rebase` → `python3 tools/surum.py X.Y.Z "not"` → commit → push → `version.json` ve botun `bot_ver` değeri kontrol.
