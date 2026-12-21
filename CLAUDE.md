# Masal · Proje haritası (token tasarrufu için önce bunu oku)

Kişisel kripto botu (OKX TR + OKX Global, gerçek para). Sunucusuz: bot GitHub Actions'ta, uygulama GitHub Pages'te (`docs/`).
Kullanıcı kararları (masalar, risk, tasarım) hafızada zaten var; burada tekrar edilmez.

## Dosyalar
- `src/app.ts` (~3400 satır) + `src/types.d.ts` + `src/hisse.ts` (Hisse sekmesi: OKX hisse vadelisi; derleme `docs/hisse.js`, app.js'ten önce yüklenir — üst düzeyde app.js işlevi çağırma) — uygulama kaynağı. `npm run build` → `docs/app.js`.
  **`docs/app.js`'i elle düzenleme ve okuma** (derleme çıktısı).
- `docs/` — telefon uygulaması: `index.html`, `sw.js`, `en.json` (İngilizce), `version.json`.
- `docs/ayarlar.json` — uygulamanın Ayarlar ekranı yazar; `docs/data/*.json`, `docs/bag/` — botun ürettiği veri. Elle değiştirme.
- `bot/` (Python, giriş: `python -m bot.loop`):
  - `loop.py` kesintisiz tur · `run.py` tek tur/ana akış · `settings.py` ayarlar.json → bot · `config.py` sabitler
  - `engine.py` strateji + risk (Kademeli, Düşüşte al, Trend, Kendi kuralım) · `live.py` OKX TR gerçek spot · `gspot.py` Global spot (grid, borsada duran stop)
  - `gates.py` ortak alım kapıları (BTC piyasa, hacim, ücret, izleyen stop, günlük sayım) · `haber.py` haber yasağı / yalnız uyarı
  - `kaldirac.py` futures sinyal (otomatik çekirdek / elle / kendi kuralım) · `kaldirac_gercek.py` futures gerçek emir
  - `transfer.py` TR ↔ Global ↔ KASA aktarımı; 1.178.0 tek hat: Global'den çıkan her aktarım önce Fon'daki, yetmezse İşlem hesabındaki BOŞ USDT'yi kullanır (`g_trade_free`: availBal − Global spot nakdi; yalıtılmış teminat alınmaz), Futures'a önceden bildirilir (`kaldirac_gercek.note_out`) ve bütçesinden düşülür (`fut_cut`, ayarda bütçe değişince sıfırlanır); istekte `pct` (25/50/100) varsa tutar gönderim anında canlı bakiyeden (`pct_amt`); zincirler: TR→Global→Simya (`next`), TR→Global→KASA (`then: k`), zincir parası `HOLD`'da korunur; eski Simya payı birikimi fondaki parayla uzlaştırılır (`_mpay_true_up`, pay işinde `have`) — test `tools/test_hat.py` + otomatik bölüştürme (`auto_split`: `split` yarı Futures yarı Global spot, `simya` yeni yatırmanın tamamı Simya'ya; Simya payı birikimi 1 USDT, borsanın en az SOL çekimi daha yüksekse o tutar bekler ve SOL alınmaz) · `money.py` yatırma/çekme izleme · `dust.py` küçük bakiye
  - `kural_yen.py` kural yenileyici: Futures çekirdeğini (kaldirac.CORE) ayda bir 180 günle ayrı süreçte sınar, sağlamı varsa geçer (`state.kyen`, her tur `apply`) · `baskatip.py` sabah 09:00 / akşam bildirim saatinde tüm masaların özeti (`state.bkt`, bildirim türü daily)
  - `global_yen.py` Global yenileyici: Global spot kademe masasını ayda bir 180 günlük 15 dk mumla ayrı süreçte sınar (24 ayar; iki yarı artı + komşular artı + 1,5 kat ücret + düşüş ≤ %25); sağlayan varsa masayı o ayarla yeni alıma açar, yoksa kapalı tutar (`state.gyen`, her tur `apply`; kapı `settings.apply`: etkin `gspot.real` = `on` VE (`gspot.yen` kapalı YA DA yenileyici açtı); kurallar `gspot.cfg_of`). Para kaydına dokunmaz
  - `spot_yen.py` Spot yenileyici: Spot (OKX TR) Kademeli ayarını haftada bir (masa %10 eridiyse günde bir) 180 günlük 15 dk mumla ayrı süreçte, botun kendi motoruyla sınar; TL ve USDT çiftleri AYRI (24 ayar; iki yarı artı + komşular artı + 1,5 kat ücret + düşüş ≤ %25; şimdiki ayardan açıkça iyi değilse değiştirmez). Seçili paritenin türü sağlıyorsa o ayarla yeni alıma açar, yoksa kapalı tutar (`state.syen` = {tl, usdt}, her tur `apply`; kapı `settings.apply` → `spot.hold` → `live.yen_hold`: yalnız yeni alım durur; `spot.yen` kapalı / başka strateji / USDC-EUR ise karışmaz). Pariteyi değiştirmez, para kaydına dokunmaz; Spot masası silinmez
  - `kurallar.py` Kurallar menüsü (dört yenileyici için): kalıcı geçmiş (son 200), yedekler (değişmeden önce otomatik + elle; geri dön), elle test → bekleyen öneri (bot kendisi uygulamaz; Uygula / Uygulama istekle) · kayıt `state.krl` (şifreli), istek kanalı ayarlar `kural_req`, özet `krl`, `docs/data/kurallar.json` (geçmiş düz, yedekler şifreli), bildirim türü `rules`. Uygulama: `src/kurallar.ts` → `docs/kurallar.js` (başlıktaki Kurallar düğmesi)
  - `hisse_sec.py` haftalık otomatik hisse seçimi + hisseye özel kırılım (`hsec.hbrk`, adaylar 36/42/48/60 sa, ilk değer 48; sağlam değilse None → çekirdek; `kaldirac.HISSE_BRK` her tur `run.hisse_state`) (arka planda 90 günlük test, iki yarıda artı olanlar; `state.hsec`, özette `hsec`; `hisse.auto` varsayılan açık, `settings.hisse_list` kullanır)
  - Simya masası (eski adı Memecoin; Solana, MEME cüzdanı; ekranda her yerde "Simya", kodda anahtarlar meme/memer): `meme.py` sinyal motoru + ajanlar (Gözcü, Pump avcısı, Bekçi, Ölçücü, Çıkışçı; kazanç tavanı yok: %100'de yarısı satılır, kalan ay torbası genişleyen iz süren stopla süresiz) · `meme_gercek.py` gerçek alım-satım (Jupiter Swap V2, anahtar `MEME_SOL_KEY`/`MEME_SOL_SEED` gizli ayarı; türetilen adres `meme.wallet` ile tutmazsa işlem yok; bütçe cüzdandaki tutar, kâr masada) · `meme_aktar.py` Global ↔ MEME (SOL; yalnız elle istek `g2m`/`m2g`, bölüştürme bu masaya para göndermez; m2g "hepsi" önce `meme_gercek._sweep` ile masa tokenlerini satar, kayıt dışı tokenleri/USDT-USDC'yi SOL'a çevirir — test `tools/test_cekim.py`). Uygulama: `src/meme.ts` → `docs/meme.js`
  - `trend.py` trend avcısı (Spot + Global spot; hacimle kırılım, iz süren stop; geçmiş test artıdaysa açılır)
  - Hisse masası (ayrıntı): `kaldirac_gercek.HISSE/HISSE_PCT/_share` kese ayrımı (hisse.pct, varsayılan %50), `kaldirac.HISSE_MAX/full` ayrı pozisyon hakkı (hisse.max_pos ve hisse.kripto_max, varsayılan 5/5), `entry_block` seans bekçisi (ABD hafta sonu yeni giriş yok), bildirim başlığı "Hisse · …"; `docs/hisse_test.json` 90 günlük geçmiş test (uygulama okur)
  - Hisse masası: ayrı motor yok. `settings.hisse_coins` + `run.lev_view`: `hisse.on` açıkken `hisse.list`teki OKX hisse/fon vadelileri (ör. NVDA-USDT-SWAP) yalnız bu turun Futures kopyasına eklenir; bütçe, kaldıraç, zarar sınırları Futures'la ortak; sözleşmenin kaldıraç sınırı düşükse o kullanılır (`kaldirac_gercek._open`)
  - `report._etkin` Ayarlar ekranı için botun kayıtlı ayardan farklı kullandığı değerler (yenileyici/otomatik; şifreli kutuda `etkin`, uygulama `etk()` alanı kilitli gösterir) · `okx.py` herkese açık piyasa · `httpcache.py` herkese açık GET (gzip + iş parçacığı başına açık bağlantı; emir/aktarım kullanmaz) · `vault.py` kayıt şifreleme · `notify.py` ntfy bildirimi · `report.py` özet · `backtest.py`
  - `pnl.py` kalıcı net defter (masa/strateji; 300 satır tavanından bağımsız) · `port.py` portföy günlük/haftalık düşüş freni (yalnız yeni giriş; `risk.port_day_pct` / `port_week_pct`)
- `tools/surum.py` sürüm yayınlama · `tools/en_src.py` → `docs/en.json` · `tools/kontrol.py` anahtar kontrolü (salt okur) · `tools/test_karlilik.py` 1.183.0 kârlılık / risk / defter testleri · `tools/test_trend.py` trend avcısı testleri · `tools/test_simya.py` Simya üç kademeli kâr alma testleri (bot, gerçek masa, ekran hesabı eşliği; `python3 tools/test_simya.py`) · `tools/test_guvenlik.py` Simya imza öncesi zincir denemesi (`meme_gercek._sim_guard`) · `tools/test_aktarim.py` aktarımda bağlantı hatası sonrası bekleme (çift gönderim yok, `transfer.NET_WAIT`) · `tools/test_gsgeri.py` Global spot bütçesi düşünce işlem hesabındaki fazla USDT fona döner (`gspot._ret_excess`) · `tools/test_kademe.py` Futures kademeli kâr alma (kripto kaldirac.LAD_STEPS/LAD_TR, hisse LAD_H_STEPS/LAD_H_TR, `lev.lad_on`; gerçek masa `_part` → `_Desk.reduce` + `_protect`, yanıtsız kısmi kapanış `_sync`'te borsadan alınır) · `tools/test_hiz.py` gzip/açık bağlantı ve değişmeyen kayıt-ayar dosyasının yeniden çözülmemesi
- `.github/workflows/`: `bot.yml` (bot), `denetim.yml` (tsc + derleme güncel mi), `kontrol.yml`. Hazır GitHub eylemleri SHA ile sabit (etiket sonradan değiştirilemesin).
- Gizli ayarlar (adresler): `MASAL_KASA`, `MASAL_G_DEP`, `MASAL_TR_DEP` — kodda adres yok; gizli ayar eksikse KASA gönderimi yapılmaz (özet `live_public.addr` "eksik").

## Kurallar
- Gerçek para: emir/aktarım kodunda değişiklik küçük ve test edilmiş olmalı; çekim/aktarım mantığını sormadan genişletme.
- Depo herkese açık: bakiye, adres, anahtar, işlem kaydı açık metin olarak commit'lenmez (vault ile şifreli).
- Bot sürekli commit atar: göndermeden önce `git pull --rebase`.
- Yeni ekran metni → `tools/en_src.py`'ye İngilizcesi eklenir, `python3 tools/en_src.py` çalıştırılır.
- Sürüm: `python3 tools/surum.py X.Y.Z "Türkçe not"` (version.json, APP_VERSION, BOT_VER, app.js, sw.js önbelleği, index.html hepsi birlikte). Commit: `X.Y.Z: kısa açıklama`.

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
