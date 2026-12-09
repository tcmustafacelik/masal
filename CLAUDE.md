# Masal · Proje haritası (token tasarrufu için önce bunu oku)

Kişisel kripto botu (OKX TR + OKX Global, gerçek para). Sunucusuz: bot GitHub Actions'ta, uygulama GitHub Pages'te (`docs/`).
Kullanıcı kararları (masalar, risk, tasarım) hafızada zaten var; burada tekrar edilmez.

## Dosyalar
- `src/app.ts` (~2500 satır) + `src/types.d.ts` — uygulama kaynağı. `npm run build` → `docs/app.js`.
  **`docs/app.js`'i elle düzenleme ve okuma** (derleme çıktısı).
- `docs/` — telefon uygulaması: `index.html`, `sw.js`, `en.json` (İngilizce), `version.json`.
- `docs/ayarlar.json` — uygulamanın Ayarlar ekranı yazar; `docs/data/*.json`, `docs/bag/` — botun ürettiği veri. Elle değiştirme.
- `bot/` (Python, giriş: `python -m bot.loop`):
  - `loop.py` kesintisiz tur · `run.py` tek tur/ana akış · `settings.py` ayarlar.json → bot · `config.py` sabitler
  - `engine.py` strateji + risk (Kademeli, Düşüşte al, Trend, Kendi kuralım) · `live.py` OKX TR gerçek spot · `gspot.py` Global spot (grid, borsada duran stop)
  - `gates.py` ortak alım kapıları (BTC piyasa, hacim, ücret, izleyen stop, günlük sayım) · `haber.py` haber yasağı / yalnız uyarı
  - `kaldirac.py` futures sinyal (otomatik çekirdek / elle / kendi kuralım) · `kaldirac_gercek.py` futures gerçek emir
  - `transfer.py` TR ↔ Global ↔ KASA aktarımı + otomatik bölüştürme (yeni yatırma → yarı Futures, yarı Global spot; kurallar dosyadaki açıklamada) · `money.py` yatırma/çekme izleme · `dust.py` küçük bakiye
  - `okx.py` herkese açık piyasa · `vault.py` kayıt şifreleme · `notify.py` ntfy bildirimi · `report.py` özet · `backtest.py`
- `tools/surum.py` sürüm yayınlama · `tools/en_src.py` → `docs/en.json` · `tools/kontrol.py` anahtar kontrolü (salt okur)
- `.github/workflows/`: `bot.yml` (bot), `denetim.yml` (tsc + derleme güncel mi), `kontrol.yml`, `strix.yml` (elle; OPENROUTER_API_KEY ile Strix taraması, rapor `tools/strix_pub.pem` ile şifreli dosya, günlüğe yazmaz).
- Gizli ayarlar (adresler): `MASAL_KASA`, `MASAL_G_DEP`, `MASAL_TR_DEP` — kodda adres yok; gizli ayar eksikse KASA gönderimi yapılmaz (özet `live_public.addr` "eksik").

## Kurallar
- Gerçek para: emir/aktarım kodunda değişiklik küçük ve test edilmiş olmalı; çekim/aktarım mantığını sormadan genişletme.
- Depo herkese açık: bakiye, adres, anahtar, işlem kaydı açık metin olarak commit'lenmez (vault ile şifreli).
- Bot sürekli commit atar: göndermeden önce `git pull --rebase`.
- Yeni ekran metni → `tools/en_src.py`'ye İngilizcesi eklenir, `python3 tools/en_src.py` çalıştırılır.
- Sürüm: `python3 tools/surum.py X.Y.Z "Türkçe not"` (version.json, APP_VERSION, app.js, sw.js önbelleği, index.html hepsi birlikte). Commit: `X.Y.Z: kısa açıklama`.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- graphify-out/ bu depoda saklanmaz (herkese açık depo; kodun haritası yayımlanmasın). Yoksa önce oluştur: `pip install --break-system-packages graphifyy && graphify update .` (yerel, ~10 sn, dışarı veri göndermez).
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.


## Çalışma araçları (Mustafa'nın projelerinde ortak)
- **Belgeler (PDF, Word, Excel, PowerPoint, görsel):** önce Microsoft MarkItDown ile Markdown'a çevir, sonra oku — `pip install --break-system-packages "markitdown[all]"`, `markitdown dosya.pdf > /tmp/claude-0/dosya.md`. Yerel çalışır; görsel açıklama / Azure seçenekleri buluta veri gönderir, kullanma.
- **Kod:** yukarıdaki Graphify kuralı (önce `graphify query/explain/path`).
- **Büyük, çok adımlı iş — danışman stratejisi:** ana oturum (Opus) planlar, karar verir, denetler, test eder ve yayınlar; iyi tarif edilmiş mekanik parçalar Sonnet/Haiku alt ajanlarına verilir (yasak: push, yayın, silme, kişisel veriyi açığa çıkarma). Küçük işte alt ajan kullanma. Büyük değişiklikten sonra bağımsız Fable denetimi.
