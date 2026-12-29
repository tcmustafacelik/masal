# Masal · Devir notu

Son güncelleme: 29.12.2026 · sürüm 1.210.1. İşi bırakan bu dosyayı günceller, devralan önce bunu, sonra `CLAUDE.md`'yi okur.
Depo herkese açık: buraya bakiye, adres, şifre, anahtar yazılmaz.

## Nerede kaldık
- 1.210.1 yayında. Mustafa'nın 28.12 tarihli ekran videosundan çıkan tutarsızlıklar bitti; yarım kalan kod yok.
- Açık dal, bekleyen birleştirme isteği yok; yalnız `main` ve `data` dalları vardır, ikisi de silinmez.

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
1. Kâr sorunu çözülmedi: Spot, Global, Futures ve Hisse testte artı vermediği için, Simya kazanç kapısı yüzünden yeni otomatik alıma kapalı. Yeni özellikten önce kazandıran kural aranmalı; yalnız geçmiş veriyle, parasız. Kapıları gevşetme.
2. Eğilim izleme (`bot/egilim.py`) yalnız bilgi için sürüyor; 5 yıllık testte kaldı, gerçek paraya geçirme.
3. Simya 10 yeni işlem yapınca alım kurallarına sonuçlarla bak.
4. APK sonraya bırakıldı. İmza anahtarı depoda yok, Mustafa'da olmalı.

## Bilinen sınırlar
- Spot'un defter tutulmadan önceki sonucu kayıtta yok; Spot toplamına girmez. Global'in eski satışları masa toplamında durur.
- Bot ekrana son 40 işlemi gönderir; listeler daha eskisini göstermez.
- Gerçek bakiye ve ayarlar şifreli: ekran görüntüsü olmadan görülemez.

## Mustafa'nın kararları
- Kısa, sade Türkçe; telefonda okunur. Sürekli onay sorma, işi bitir. Ne değişti / ne atlandı dürüstçe söylenir.
- Çekim, aktarım ve emir mantığı sormadan genişletilmez. Para işlemini Claude yapmaz.
- Günlük yedek istemedi. Hissede kademeli kâr alma kapalı, Futures'ta açık.
- Aynı anda iki hesapta çalışılmaz: birinde iş sürerken öbürü bekler.

## Yayın
Testler `for t in tools/test_*.py; do python3 $t; done` → `git pull --rebase` → `python3 tools/surum.py X.Y.Z "not"` → commit → push → `version.json` ve botun `bot_ver` değeri kontrol.
