# Masal

Kişisel otomasyon ve işlem sistemi. Web paneli GitHub Pages üzerinden, bot motoru GitHub Actions üzerinden çalışır.

## Proje yapısı

| Yol | Amaç |
|---|---|
| `bot/` | Python bot motoru, stratejiler, borsa bağlantıları ve risk kontrolleri |
| `src/` | Web uygulamasının TypeScript kaynak kodu |
| `docs/` | GitHub Pages uygulaması; `app.js` derleme çıktısıdır |
| `android/` | Android uygulama kabuğu ve APK derleme betiği |
| `tools/` | Sürüm, devir, denetim ve regresyon test yardımcıları |
| `.github/workflows/` | Bot, kod denetimi, sağlık ve ölçüm otomasyonları |
| `.claude/` | Claude çalışma alanı ayarları |
| `CLAUDE.md` | Ayrıntılı teknik proje haritası ve geliştirme kuralları |
| `DEVIR.md` | En son iş, sürüm, test ve devralma notları |

## Geliştirme

- TypeScript denetimi: `npm run check`
- Web çıktısını üretme: `npm run build` (`src/` → `docs/app.js`)
- Bot regresyon testleri (CI ile aynı): `for t in tools/test_*.py; do python3 "$t" || exit 1; done`

**Derleme çıktısı olan `docs/app.js` elle düzenlenmez.** Değişiklikler `src/` içinde yapılır ve derlenir. `docs/ayarlar.json` ile `docs/bag/` uygulama/bot tarafından kullanılan çalışma verileridir; elle temizlenmez.

## Yayın

- Web uygulaması: https://tcmustafacelik.github.io/masal/
- Kaynak depo: https://github.com/tcmustafacelik/masal
- GitHub Pages kaynağı: `main` dalındaki `/docs` klasörü.

## Güvenlik

- API anahtarları, imza anahtarları, parolalar, cüzdan bilgileri ve kişisel veriler depoya eklenmez.
- Borsa API anahtarlarında para çekme yetkisi kullanılmaz.
- Gerçek emir, bütçe, kaldıraç, zarar sınırı ve açık pozisyon korumaları açık onay olmadan değiştirilmez.

Devralacak kişi önce `DEVIR.md`, sonra `CLAUDE.md` dosyasını okumalıdır.
