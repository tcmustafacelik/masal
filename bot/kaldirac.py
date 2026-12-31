"""Kaldırılan eski Futures / Hisse sisteminden (1.228.0) kalan açık işlemin çıkış yönetimi. YENİ İŞLEM AÇMAZ: giriş sinyali, geçmiş test ve
yenileyiciler 1.229.0'da silindi. Zarar durdur / kâr al / iz süren stop / kademe / süre kararı olay olarak gerçek masaya (kaldirac_gercek)
gider, emri o verir. Kalan işlem kapanınca (özet live_public.eski = "yok") bu dosya da silinebilir; başkasının kullandığı parçalar: _get
(günlük kayıt), CORE / CORE_MAX_LOSS (settings, kaldirac_gercek). Veri arka planda, herkese açık OKX adresinden okunur."""
import threading
import time

from . import alkac, bolunme, config, httpcache

BASE = "https://www.okx.com"
DEFAULT = {
    "on": True,
    "bank": 100.0,        # motorun iç hesap tabanı (USDT; gerçek tutarı gerçek masa belirler)
    "lev": 3,             # kaldıraç (izole)
    "risk_pct": 1.0,      # işlem başına riske edilen kasa yüzdesi
    "max_pos": 3,
    "sl_atr": 6.0,        # zarar durdur: 6 ATR (2 ATR saatlik gürültünün içinde kalıyordu; bkz. KANITLANMIŞ ÇEKİRDEK)
    "tp_atr": 24.0,       # kâr al uzakta: çıkışı iz süren stop ve eğilim dönüşü yapar
    "auto": True,         # True: CORE kuralları kullanılır (ayarlardaki eski değerler yok sayılır); False: elle ayar
    "daily_loss_pct": 5,  # gün içi zarar bu yüzdeye ulaşırsa pozisyonlar kapanır, o gün yeni işlem yok
    "fee_pct": 0.05,      # OKX taker ücreti (her yön)
    "slip_pct": 0.05,
    "coins": ["BTC", "ETH", "SOL", "XRP", "DOGE", "HYPE", "ZEC", "PEPE"],
    "brk_h": 20,          # kırılım kanalı (saat): fiyat son brk_h saatin zirvesini/dibini kırınca sinyal. Küçüldükçe daha sık işlem
    "trend_h": 200,       # eğilim süzgeci: bu kadar saatlik ortalamanın yönünde işlem (en fazla 280)
    "trend_on": True,     # False: eğilim süzgeci kapalı, yönü yalnız kırılım belirler (daha sık ve daha riskli)
    # Kendi kuralım (kural yapıcı): yalnız "auto" KAPALIYKEN ve "kural_on" açıkken kullanılır; şema Spot'takiyle aynıdır
    # (engine.kural_temiz), mum = 1 saat. dir: both | long | short. Çıkış listeleri boş kalabilir: pozisyon o zaman
    # zarar durdur / kâr al (sl_atr, tp_atr) ve iz süren stopla kapanır. Kaldıraç, risk ölçekleme, tasfiye koruması aynıdır.
    "kural_on": False,
    "lad_on": True,       # kademeli kâr alma (1.185.0: varsayılan açık, kademeler yakınlaştı; canlıda zaten açıktı)
    "kural": {"dir": "both", "long_in": [], "long_out": [], "short_in": [], "short_out": []},
}
# Kanıtlanmış çekirdek: "auto" açıkken bu değerler geçerlidir (settings.apply yazar). Hepsi kasaya oranlıdır;
# kasa 6 USDT de olsa birkaç bin USDT de olsa aynı kurallar çalışır. Kaldıraç buraya girmez: kullanıcı seçer.
# 1.149.6: 180 günlük testte (18 coin, en çok 5 pozisyon, aynı yönde en çok 3) eski 12 sa/6/24 ayarı −%3,8, son 90 gün
# −%23. 36 sa kırılım / 7 ATR stop / 12 ATR hedef: +%36, iki yarı +%20 / +%11, 1,5 kat ücretle +%29, en büyük düşüş %27.
# Çevresi (30–48 sa, 6–8 ATR, hedef 12) de iki yarıda artı: tek noktaya uydurulmuş değil.
CORE = {"brk_h": 36, "trend_h": 200, "trend_on": True, "sl_atr": 7.0, "tp_atr": 12.0,
        "risk_pct": 3.0, "max_pos": 8, "daily_loss_pct": 10}  # risk %3: testte verimli bandın (%2-3) üst ucu.
# 1.126.0 agresif (kullanıcı isteği, geçmiş testi yapılmadan): kırılım 20→12 saat (daha sık sinyal), en çok 6→8 pozisyon
# (Geçmiş) Kademeli kâr alma (1.170.0, kullanıcı isteği: "çok ileri gidip satmıyor, stop ile hedef arası çok açık").
# 180 günlük testte (8 coin, en çok 5 pozisyon) şimdiki çıkış −%21,2 (yarılar −%19,6 / −%1,6, düşüş %29); 4/6/9 ATR'de
# ilk tutarın %25 / %15 / %25'i satılıp ilk satıştan sonra iz 7 yerine 4 ATR: −%1,4 (yarılar −%4,1 / +%5,6, düşüş %23),
# 1,5 kat ücretle −%6,3 (şimdiki −%25,0). Denenen 60 ayarın çoğu şimdikini geçti; iz 3,5–4 ATR iyi, 4,5 kötü.
# Hisse ayrı ve az kademeli (1.171.0, kullanıcı: "hisseye de, ama az kademe"): kriptonun 4/6/9'u hissede +%83 → +%44
# düşürdü. 90 günlük testte 8 / 11 ATR'de %25 + %25, ilk satıştan sonra iz 5 ATR: seçili 8 hisse +%83 → +%113
# (yarılar +%50 / +%25 → +%64 / +%32), en hacimli 23 hisse +%87 → +%84 (aynı); tek kademe (8 ATR %25) de benzer.
# 1.185.0 (kullanıcı: "hedefler çok uzak, kârı elle kapatmak zorunda kalıyorum"): 110 ayarlık tarama, canlıyla aynı karar
# kodu (replay), çekirdek 36 sa / 7 ATR stop / 12 ATR hedef, en çok 5 pozisyon. [toplam, yarı 1, yarı 2, düşüş, 1,5 kat ücret]
#  Hisse (hacmi en yüksek 20 hisse, 90 gün, 48 sa kırılım): eski 8/11 ATR −%7,6 (−13,1 / −4,5, %28, −10,7), kademesiz +%1,2.
#    Yakın, iki kademe (kullanıcı hissede az kademe istemişti) 2 / 4 ATR'de ilk tutarın %33 / %66'sı, ilk satıştan sonra iz
#    3 ATR ve stop başa baş (+0,2 ATR): +%71,3 (+20,4 / +28,6, düşüş %13, 1,5 kat ücret +64,4), kazanma %70. Üç kademe
#    (2/4/7) +%73,8 ile aynı. Komşuları (ilk kademe 1,5–2,5 ATR, iz 3–5) da iki yarıda artı ve +%65–81: tek noktaya
#    uydurulmuş değil. Uyarı (Opus 5.6 incelemesi): saatlik kapanışla yürüyen test yakın kademeyi iyimser gösterir, hisse
#    listesi bugünkü hacme göre seçildi ve tek sonucun rastgele sapması ±22–29 puan: bu sayılar beklenti değildir.
#  Kripto (18 coin, 180 gün): eski 4/6/9 ATR −%4,1 (+7,5 / −7,5, %26, −9,7), kademesiz +%13,1 (+21,8 / −6,6, %27, +7,3).
#    4 ATR'de yarısı, 10 ATR'de toplam %75, iz 5 ATR, başa baş: +%9,3 (+11,9 / −1,2, düşüş %23, +3,3): toplamı kademesizden
#    düşük ama iki yarı en dengeli ve düşüş en küçük olan bu. 1,5 ATR gibi daha yakın kripto kademeleri ikinci yarıda −%8–10.
LAD_STEPS = ((4.0, 0.50), (10.0, 0.75))   # (kâr ATR, o ana kadar satılan ilk tutar oranı)
LAD_TR = 5.0
# 1.194.0 (kullanıcı kararı): hissede kademeli kâr alma KAPALI (boş = kademe satışı yok). Seçimde kullanılmamış dönemde
# (Nisan–22 Eylül 2026; bölünmeler düzeltilmiş, canlıdaki hafta sonu yasağı ve stop sınırı, 15 dk mumla çıkış) 2 / 4 ATR
# kademe −%41, kademesiz −%25 (ikisi de zararda; farkın şans olma payı ~beşte bir). 1.185.0'daki +%71'in üstünlüğü canlıda
# yasak olan hafta sonu girişlerinden geliyordu: aynı 90 günde onlar çıkınca +%26'ya karşı kademesiz +%31.
# Değişiklikten önce kademesi satılmış açık pozisyon korumasını korur: LAD_H_TR izi ve LAD_H_BE başa başı onun içindir.
LAD_H_STEPS = ()
LAD_H_TR = 3.0
LAD_VER = 2  # 1.185.0 kademe düzeni; açık pozisyonlar bu sürüme bir kez satışsız geçirilir (step → _lad_migrate)
LAD_SKIP = set()  # gerçek masanın en küçük miktar yüzünden kademe satamadığı coinler: motor olağan izi kullanır
LAD_BE = 0.2  # ilk kademe satılınca stop en az giriş + bu kadar ATR'ye çekilir (ücret payı; None: başa baş yok)
LAD_H_BE = 0.2


def lad_of(cfg, c):
    """Bu coinin kademe kuralı: (kademeler, ilk satıştan sonraki iz mesafesi ATR, başa baş ATR ya da None).
    cfg'deki lad_steps / lad_tr / lad_be (hisse: lad_h_*) yalnız geçmiş testte denenen ayarlar içindir."""
    h = c in HISSE
    k = "lad_h_" if h else "lad_"
    steps = cfg.get(k + "steps")
    if steps is None:
        steps = LAD_H_STEPS if h else LAD_STEPS  # boş: kademe yok (hisse, 1.194.0)
    tr = cfg.get(k + "tr") or (LAD_H_TR if h else LAD_TR)
    be = cfg[k + "be"] if k + "be" in cfg else (LAD_H_BE if h else LAD_BE)
    return tuple((float(a), float(b)) for a, b in steps), float(tr), be
CORE_MAX_LOSS = 0.70  # masayı tamamen durduran toplam zarar: bütçenin oranı (ölçülen en büyük düşüş ~%50; bütçeyle büyür)
EVERY = 3        # fiyat kontrolü (sn); asıl stop borsada durur, bu iz süren stop ve sinyal için
CANDLE_EVERY = 300  # mum yenileme (sn); karar kapanmış saatlik mumla verilir

BAR, BAR_SEC = "1H", 3600  # karar mumu: 1 saat (15 dk'lık "al-kaç" modu geçmiş testte zararda olduğu için kaldırıldı)

_SNAP = {"ts": 0, "px": {}, "c": {}, "err": "", "bar": ""}
_LOCK = threading.Lock()
_TH = {"t": None, "last": 0.0, "clast": 0.0}


def _get(path):
    d = httpcache.get_json(BASE + path, timeout=10, headers={"User-Agent": "masal/1.0"})
    if d.get("code") != "0":
        raise RuntimeError(d.get("msg"))
    return d["data"]


def _fetch(coins, candles, bar="1H"):
    try:
        px = {}
        for t in _get("/api/v5/market/tickers?instType=SWAP"):
            c = t["instId"].split("-")[0]
            if t["instId"].endswith("-USDT-SWAP") and c in coins:
                px[c] = float(t["last"])
        with _LOCK:
            _SNAP["px"] = px  # fiyatlar mumları beklemeden yayınlanır
        out, errs = {}, []
        if candles:
            from concurrent.futures import ThreadPoolExecutor

            def one(c):
                try:
                    rows = _get(f"/api/v5/market/candles?instId={c}-USDT-SWAP&bar={bar}&limit=300")
                    rows = [r for r in rows if r[8] == "1"]  # yalnız kapanmış mumlar
                    out[c] = [(int(r[0]), float(r[2]), float(r[3]), float(r[4]), float(r[5] or 0)) for r in reversed(rows)]  # son alan: mum hacmi
                    if c in HISSE:
                        out[c] = bolunme.fix_rows(c, out[c])  # 1.201.0: bölünmeden önceki mumlar ayarlanmamışsa yeni fiyat düzeyine
                except Exception as e:
                    errs.append(f"{c}: {e}")
            with ThreadPoolExecutor(6) as pool:
                list(pool.map(one, coins))
        if candles and errs:
            _TH["clast"] = time.time() - CANDLE_EVERY + 30  # bir coinin mumu alınamadı: 5 dk değil 30 sn sonra yeniden denenir
        with _LOCK:
            _SNAP["err"] = errs[0] if errs else ""
            if out:
                # isteği başarısız olan coin eski mumlarıyla kalır; mum süresi değiştiyse eskiler atılır
                _SNAP["c"] = {**(_SNAP.get("c", {}) if _SNAP.get("bar") == bar else {}), **out}
                _SNAP["bar"] = bar
            _SNAP["ts"] = int(time.time() * 1000)
    except Exception as e:
        _SNAP["err"] = str(e)
        if candles:
            _TH["clast"] = time.time() - CANDLE_EVERY + 30  # fiyat listesi alınamadı: mum kararı 5 dk gecikmesin


def _ema(a, n):
    k, o = 2 / (n + 1), [a[0]]
    for x in a[1:]:
        o.append(o[-1] + k * (x - o[-1]))
    return o


def _ind(rows):
    h, l, c = [r[1] for r in rows], [r[2] for r in rows], [r[3] for r in rows]
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]
    return {"t": rows[-1][0], "c": c[-1], "atr": _ema(tr, 14)[-1], "e20": _ema(c, 20)[-1], "e50": _ema(c, 50)[-1]}


def new_state(cfg):
    return {"bank": cfg["bank"], "start": cfg["bank"], "positions": {}, "trades": [], "log": [], "equity": [],
            "seen": {}, "day": "", "day_eq": cfg["bank"], "halt": "", "snap": 0,
            "stats": {"checked": 0, "signals": 0, "entered": 0, "blocked": 0}}


def _note(L, ts, kind, text):
    if kind == "risk" and text.startswith("ENGEL "):
        # aynı engel (aynı coin, aynı sebep) her turda yeniden yazılıp kaydı doldurmasın: saatte bir
        seen = L.setdefault("_seen", {})
        if ts - seen.get(text, 0) < 3_600_000:
            return
        seen[text] = ts
        for k in [k for k, v in seen.items() if ts - v > 3_600_000]:
            del seen[k]
    L["log"].append([ts, kind, text])
    L["log"] = L["log"][-80:]


def _upnl(p, px):
    if p.get("hand"):
        return 0.0  # borsada elle açılıp katılan pozisyon: sonucu gerçek masada; sinyal kasasına yazılmaz
    return p["side"] * (px - p["entry"]) * p["qty"]


def _close(L, c, px, ts, reason, cfg):
    p = L["positions"].pop(c)
    if not L.get("replay"):
        LAD_SKIP.discard(c)
    L.setdefault("ev", []).append(["close", c, reason])  # gerçek masa aynı kararı uygular
    if p.get("hand"):  # elle açılıp katılan: karar gerçek masaya gider, sinyal kasasına kâr/zarar yazılmaz
        _note(L, ts, "exit", f"KAPAT {c} {'UZUN' if p['side'] > 0 else 'KISA'} (borsadan alındı) · {reason}")
        return
    exit_px = px * (1 - p["side"] * cfg["slip_pct"] / 100)
    pnl = p["side"] * (exit_px - p["entry"]) * p["qty"] - exit_px * p["qty"] * cfg["fee_pct"] / 100
    L["bank"] += pnl
    pct = pnl / p["margin"] * 100
    L["trades"].append({"ts": ts, "sym": c, "side": "UZUN" if p["side"] > 0 else "KISA", "pnl": round(pnl, 2),
                        "pct": round(pct, 1), "reason": reason, "open": p["ts"]})
    _note(L, ts, "exit", f"KAPAT {c} {'UZUN' if p['side'] > 0 else 'KISA'} · {config.usdt(pnl, True)} "
                         f"(teminata göre {config.pct_s(pct)}) · {reason}")


def step(state, S):
    cfg = {**DEFAULT, **(S.get("lev") or {})}
    if not cfg.get("on"):
        return
    _lad_skip(state)
    L = state.get("lev")
    if not L:
        L = state["lev"] = new_state(cfg)
        L["lad_ver"] = LAD_VER
    now = time.time()
    th = _TH["t"]
    if (th is None or not th.is_alive()) and now - _TH["last"] >= EVERY:
        bar, sec = BAR, BAR_SEC
        hour0 = now - now % sec + 4  # mum kapanır kapanmaz (4 sn sonra) çekilir; karar beklemeden verilir
        need_c = (now - _TH["clast"] >= CANDLE_EVERY or not _SNAP["c"] or _SNAP.get("bar") != bar
                  or (now >= hour0 and _TH["clast"] < hour0)
                  # elle açılıp katılan pozisyonun mumu yoksa (ATR'si hesaplanamaz) 30 sn'de bir yeniden çekilir
                  or (now - _TH["clast"] >= 30 and any(c not in (_SNAP["c"] or {}) for c in (L.get("hand_req") or {}))))
        _TH["last"] = now
        if need_c:
            _TH["clast"] = now
        want = list(dict.fromkeys(list(L["positions"]) + list(L.get("hand_req") or {})))
        _TH["t"] = threading.Thread(target=_fetch, args=(want, need_c, bar), daemon=True)
        _TH["t"].start()
    with _LOCK:
        snap = {"ts": _SNAP["ts"], "px": dict(_SNAP["px"]), "c": _SNAP["c"] if _SNAP.get("bar") == BAR else {}}
    if not snap["ts"] or snap["ts"] == L.get("snap"):
        return
    L["snap"] = ts = snap["ts"]
    px = snap["px"]
    day = time.strftime("%Y-%m-%d", time.gmtime(ts / 1000 + 3 * 3600))
    eq = L["bank"] + sum(_upnl(p, px.get(c, p["now"])) for c, p in L["positions"].items())
    if day != L["day"]:
        L["day"], L["day_eq"], L["halt"] = day, eq, ""

    if L.get("lad_ver") != LAD_VER:
        _lad_migrate(L, cfg, px)  # ilk canlı fiyatla: bot kapalıyken geçilen kademe de satışsız sayılır
    hs = [c for c in L["positions"] if c in HISSE]
    if hs:
        bolunme.watch(hs)  # 1.201.0: hisselerin bölünme olayları arka planda okunur
    # Çıkışçı: zarar durdur / kâr al / iz süren stop (her fiyat kontrolünde)
    for c, p in list(L["positions"].items()):
        x = px.get(c)
        if not x:
            continue
        if c in HISSE and _split(L, c, p, x, ts):
            continue  # hisse bölünmesi: OKX'in ayarlaması bitene kadar fiyat sıçraması stop / hedef sayılmaz
        if alkac.live(state, "fut"):
            p["now"] = x  # Al-kaç çıkışı aşağıda; eski ATR stop / kademe bu modda çalışmaz
            continue
        _manage(L, c, p, x, ts, cfg)

    _hand_take(L, snap, px, ts, cfg)  # borsada elle açılan pozisyon: bot kurallarıyla yönetime alınır
    _daily(L, ts, cfg, day)  # günlük zarar sınırı

    try:
        from . import alkac_trade
        if alkac.live(state, "fut"):
            alkac_trade.lev(L, state, snap, px, ts, cfg)
            ak_done = True
        else:
            ak_done = False
    except Exception as e:
        print("Al-kaç Futures:", e)
        ak_on = alkac.live(state, "fut")
        ak_done = ak_on  # hata eski çekirdeğe düşmesin
        if ak_on:
            try:
                alkac_trade.lev(L, state, snap, px, ts, {**cfg, "hold": True})  # yalnız koruyucu çıkış
            except Exception as e2:
                print("Al-kaç Futures çıkış:", e2)
    if not ak_done:
        for c in list(L["positions"]):
            rows = (snap["c"] or {}).get(c) or []
            if len(rows) >= 60:
                _donus(L, c, _ind(rows), px, ts, cfg)
    L.pop("watch", None)
    L["trades"] = L["trades"][-300:]
    eq = L["bank"] + sum(_upnl(p, p["now"]) for p in L["positions"].values())
    if not L["equity"] or ts - L["equity"][-1][0] >= 15 * 60000:
        L["equity"].append([ts, round(eq, 2)])
        L["equity"] = L["equity"][-700:]


def _lad_skip(state):
    """Gerçek masada kademesi henüz satılmamış pozisyonlar (lad_n yok): satış borsada gerçekleşene kadar motor olağan izi
    kullanır, stopu girişe çekmez. Tek birimlik pozisyon, borsanın reddettiği ya da yeniden başlamada kaybolan satış ve
    satış sonucu beklenen an aynı yoldan korunur. Satış kayda geçince (birkaç sn) sonraki fiyatta kademe kuralı başlar."""
    try:
        now = {c for c, q in ((state.get("levr") or {}).get("pos") or {}).items() if isinstance(q, dict) and not q.get("lad_n")}
        LAD_SKIP.clear()
        LAD_SKIP.update(now)
    except Exception as e:
        print("Kademe kaydı okunamadı:", e)


def _hand_take(L, snap, px, ts, cfg):
    """1.181.0: gerçek masanın katıldığı elle açılmış pozisyon (L["hand_req"]) sinyal motoruna alınır. Zarar durdur ve
    kâr al botun kuralıyla, girişten ATR'ye göre kurulur (sl_atr / tp_atr); sonrası (iz süren stop, kademeli kâr alma,
    eğilim dönünce kapatma) bot pozisyonlarıyla aynıdır. Katılma anına kadar geçilmiş kademeler satılmaz (yalnız sonraki
    kademeler). Pozisyon hakkını doldurur; sinyal kasasına kâr/zarar yazılmaz (sonuç gerçek masada)."""
    req = L.get("hand_req") or {}
    for c, r in list(req.items()):
        if c in L["positions"]:
            del req[c]  # motor bu coini zaten tutuyor: gerçek masa onun stop/hedefini kullanır
            continue
        rows = (snap["c"] or {}).get(c) or []
        x = px.get(c)
        if len(rows) < 30 or not x:
            continue  # mum/fiyat henüz yok: sonraki turda
        k = _ind(rows)
        atr, s, e = k["atr"], r["side"], float(r["entry"])
        if not atr or not e:
            continue
        lad = lad_of(cfg, c)[0]
        stop, tp = e - s * cfg["sl_atr"] * atr, e + s * cfg["tp_atr"] * atr
        hold = s * (x - stop) <= 0  # fiyat bot stopunu katılırken geçmiş: hemen kapatılmaz
        L["positions"][c] = {"side": s, "ts": int(r.get("ts") or ts), "entry": e, "now": x, "qty": float(r.get("qty") or 0),
                             "margin": float(r.get("margin") or 0), "atr": atr, "stop": stop,
                             "tp": tp, "liq": float(r.get("liq") or 0), "hand": True, "hand_hold": hold,
                             "sold": lad_want(s * (x - e) / atr, lad), "why": "borsadan alındı (Masal'dan açılmadı)"}
        if L["positions"][c]["sold"]:
            L["positions"][c]["lad_pass"] = True  # katılmadan önce geçilen kademe satılmadı: olağan iz, sonraki kademe kalanın oranıyla
        del req[c]
        if hold:
            _note(L, ts, "risk", f"KATIL {c} {'UZUN' if s > 0 else 'KISA'} · fiyat botun zarar durdurunu ({stop:.6g}) geçmiş; "
                                f"pozisyon kapatılmadı, senin koruman duruyorsa ona dokunulmaz")
        else:
            _note(L, ts, "buy", f"KATIL {c} {'UZUN' if s > 0 else 'KISA'} · borsada elle açılmış pozisyon bot kurallarına alındı · "
                                f"zarar durdur {stop:.6g} / kâr al {tp:.6g}")


def _lad_migrate(L, cfg, px=None):
    """1.185.0 geçişi (kullanıcı: "mevcut pozisyonlara da eklensin ama satış olmadan ilk etapta"): açık pozisyonlarda
    son kayıtlı ya da ilk canlı fiyatın zaten geçtiği yeni kademeler SATILMADAN geçilmiş sayılır (sold yükselir, hiç düşmez; eski düzende
    satılmış pay korunur). Böyle pozisyon lad_pass ile işaretlenir: gerçek bir kademe satışı olana kadar sıkı kademe izi ve
    başa baş uygulanmaz (stop gevşemez, yeniden kurulmaz), sonraki kademe kalan miktarın oranıyla satılır. Bir kez çalışır
    (lad_ver kayıtta; yeniden başlamada tekrar etmez)."""
    for c, p in (L.get("positions") or {}).items():
        try:
            if not p.get("atr"):
                continue
            xs = [float(v) for v in (p.get("now"), (px or {}).get(c)) if v] or [p["entry"]]
            w = lad_want(max(p["side"] * (x - p["entry"]) for x in xs) / p["atr"], lad_of(cfg, c)[0])
            if w > float(p.get("sold") or 0) + 1e-9:
                p["sold"], p["lad_pass"] = w, True
        except Exception as e:
            print("Kademe geçişi yapılamadı:", c, e)
    L["lad_ver"] = LAD_VER


def lad_on(cfg):
    """Kademeli kâr alma açık mı (lad_on; 1.185.0'dan beri yoksa açık sayılır)."""
    return cfg.get("lad_on", True) is not False


def lad_want(gain_atr, steps=None):
    """Kâr (ATR cinsinden) bu seviyedeyken ilk tutarın satılmış olması gereken oranı."""
    w = 0.0
    for lv, tot in (LAD_STEPS if steps is None else steps):
        if gain_atr >= lv:
            w = max(w, tot)
    return w


def _part(L, c, p, x, ts, frac, cfg, step, cum=None):
    """Kademeli kâr alma: pozisyonun `frac` kadarı kapanır (gerçek masa aynı oranı borsada kapatır)."""
    if p.get("hand"):  # elle açılıp katılan: yalnız karar gerçek masaya gider
        p["qty"] -= p["qty"] * frac
        p["margin"] -= p["margin"] * frac
        L.setdefault("ev", []).append(["part", c, frac, f"kademe {step} · kâr al", cum])
        _note(L, ts, "exit", f"KADEME {c} (borsadan alındı) · %{frac * 100:.0f}'i kapanıyor · kademe {step}")
        return
    q = p["qty"] * frac
    m = p["margin"] * frac
    exit_px = x * (1 - p["side"] * cfg["slip_pct"] / 100)
    pnl = p["side"] * (exit_px - p["entry"]) * q - exit_px * q * cfg["fee_pct"] / 100
    L["bank"] += pnl
    p["qty"] -= q
    p["margin"] -= m
    why = f"kademe {step} · kâr al"
    L.setdefault("ev", []).append(["part", c, frac, why, cum])
    L["trades"].append({"ts": ts, "sym": c, "side": "UZUN" if p["side"] > 0 else "KISA", "pnl": round(pnl, 2),
                        "pct": round(pnl / m * 100, 1) if m else 0, "reason": why, "open": p["ts"], "part": True})
    _note(L, ts, "exit", f"KADEME {c} {'UZUN' if p['side'] > 0 else 'KISA'} · %{frac * 100:.0f}'i kapandı · "
                         f"{config.usdt(pnl, True)} · {why}")


def _manage(L, c, p, x, ts, cfg):
    """Çıkışçı (tek pozisyon, tek fiyat): zarar durdur / kâr al / kademeli kâr alma / iz süren stop."""
    p["now"] = x
    s = p["side"]
    if p.get("hand_hold"):
        if s * (x - p["stop"]) > 0:
            p.pop("hand_hold", None)  # fiyat toparlandı: bundan sonra olağan stop
        else:
            return  # katılırken stop zaten geçmişti: hemen kapatılmaz
    if s * (x - p["stop"]) <= 0:
        _close(L, c, x, ts, "iz süren stop" if p.get("trailed") else "zarar durdur", cfg)
        return
    if s * (x - p["tp"]) >= 0:
        _close(L, c, x, ts, "kâr al", cfg)
        return
    lad = lad_on(cfg) and p.get("atr")
    steps, ltr, be = lad_of(cfg, c)
    # gerçek masa kademeyi satamadı ya da kademe satışsız geçildi (geçiş / borsadan katılma): olağan iz, başa baş yok
    skip = (c in LAD_SKIP and not L.get("replay")) or p.get("lad_pass")
    if lad:
        want = lad_want(s * (x - p["entry"]) / p["atr"], steps)
        sold = float(p.get("sold") or 0)
        if want > sold + 1e-9 and p["qty"] > 0:
            n = sum(1 for lv, tot in steps if tot <= want + 1e-9)
            # satışsız geçilmiş kademe varsa (lad_pass) gerçek masa toplam orana değil kalan miktarın oranına göre satar
            _part(L, c, p, x, ts, (want - sold) / (1 - sold), cfg, n, None if p.pop("lad_pass", None) else want)
            p["sold"] = want
            skip = c in LAD_SKIP and not L.get("replay")
        if p.get("sold") and be is not None and not skip:
            # ilk kademe satıldı: kalan kısım zararla kapanmasın, stop girişin (ücret payıyla) kâr tarafına çekilir
            nb = p["entry"] + s * float(be) * p["atr"]
            if s * (nb - p["stop"]) > 0 and s * (x - nb) > 0:
                p["stop"], p["trailed"] = nb, True
                L.setdefault("ev", []).append(["trail", c, nb, x - s * cfg["sl_atr"] * p["atr"]])
    if s * (x - p["entry"]) > 1.5 * p["atr"]:  # kâra geçti (1,5 ATR): stopu sl_atr arkaya çek (kademe başladıysa LAD_TR)
        tr = ltr if lad and p.get("sold") and not skip else cfg["sl_atr"]
        ns = x - s * tr * p["atr"]
        if s * (ns - p["stop"]) > 0:
            p["stop"], p["trailed"] = ns, True
            # gerçek masa borsadaki stopu da taşır; kademe borsada satılamadıysa (en küçük miktar) tam pozisyon
            # sıkı kademe stopuyla değil, olağan stop mesafesiyle izlenir (4. öğe)
            L.setdefault("ev", []).append(["trail", c, ns, x - s * cfg["sl_atr"] * p["atr"]])


def _split(L, c, p, x, ts):
    """1.201.0: hisse bölünmesi / ters bölünme. OKX fiyatı oranla değiştirir (miktarı ters oranla): sıçrama zarar
    durdur ya da kâr al sayılsaydı pozisyon (gerçek masada da) boşuna kapanırdı. Olay OKX'ten doğrulanınca giriş, stop,
    hedef ve ATR aynı oranla ayarlanır; ayarlama sürerken pozisyon beklenir. True: bu fiyatla yönetilmez."""
    r = x / p["now"] if p.get("now") else 1.0
    jump = r > bolunme.JUMP or r < 1 / bolunme.JUMP
    ev = bolunme.cached(c)  # ana tur ağa çıkmaz; yalnız fiyat sıçradıysa OKX'e hemen sorulur
    e = bolunme.pending(ev, p["ts"], p.get("ca"), ts)
    if jump and not e:
        ev = bolunme.get(c, force=True)
        e = bolunme.pending(ev, p["ts"], p.get("ca"), ts)
    seen, p["nt"] = p.get("nt") or p["ts"], ts  # son bakış: bot kapalıyken geçen bölünme de tanınır
    if e and bolunme.level(r, e["k"]) and (jump or seen < e["at"] or bolunme.waiting(e, ts, True)):
        bolunme.scale_engine(p, e["k"])
        p.setdefault("ca", []).append(e["id"])
        p.pop("ca_wait", None)
        _note(L, ts, "risk", f"BÖLÜNME {c}: OKX fiyatı ×{e['k']:.4g} ayarladı; giriş {p['entry']:.6g}, zarar durdur "
                             f"{p['stop']:.6g}, kâr al {p['tp']:.6g} aynı oranla ayarlandı")
        return False
    if e and bolunme.waiting(e, ts, jump):
        if not jump:
            bolunme.watch([c], force=True)  # olay saati / durumu değişmiş olabilir: kayıt arka planda tazelenir
            p["now"] = x  # beklerken son fiyat tazelenir: küçük oranlı (5:4) bölünme sürüklenmeden ayırt edilsin
        return True
    if jump and ev is None:
        # OKX'e sorulamadı: 30 dk beklenir (bölünme olabilir), sonra olağan yönetim
        w = p.setdefault("ca_wait", ts)
        if ts - w < 1_800_000:
            return True
    p.pop("ca_wait", None)
    return False


def _daily(L, ts, cfg, day):
    """Günlük zarar sınırı: dolduysa pozisyonlar kapanır, o gün yeni işlem yok."""
    eq = L["bank"] + sum(_upnl(p, p["now"]) for p in L["positions"].values())
    if not L["halt"] and eq <= L["day_eq"] * (1 - cfg["daily_loss_pct"] / 100):
        for c in list(L["positions"]):
            _close(L, c, L["positions"][c]["now"], ts, "günlük zarar sınırı", cfg)
        L["halt"] = day
        _note(L, ts, "risk", f"Günlük zarar sınırı (%{cfg['daily_loss_pct']}) doldu; bugün yeni işlem yok")


def _donus(L, c, k, px, ts, cfg):
    """Eğilim (20/50 ort.) art arda 2 saatlik mum ters kalırsa kapatılır (yalnız Al-kaç kapalıyken)."""
    p = L["positions"][c]
    if L["seen"].get(c) == k["t"]:
        return  # bu mum için karar verildi
    L["seen"][c] = k["t"]
    if (p["side"] > 0 and k["e20"] < k["e50"]) or (p["side"] < 0 and k["e20"] > k["e50"]):
        p["against"] = p.get("against", 0) + 1
        if p["against"] >= 2:
            _close(L, c, px.get(c, k["c"]), ts, "eğilim döndü (20/50 ort., 2 mum)", cfg)
        return
    p["against"] = 0


# run.lev_view doldurur: hisse sembolleri ve ayrı pozisyon hakları (gerçek masanın pay hesabı okur)
HISSE = set()
HISSE_MAX = 0
KRIPTO_MAX = 0


def manual_close(state, sym, reason="elle kapatıldı", S=None):
    """Uygulamadan 'Kapat': motorda kapatılır, olay gerçek masaya gider."""
    L = state.get("lev") or {}
    p = (L.get("positions") or {}).get(sym)
    if p:
        _close(L, sym, p["now"], int(time.time() * 1000), reason, {**DEFAULT, **((S or {}).get("lev") or {})})
    else:
        L.setdefault("ev", []).append(["close", sym, reason])


def public(state):
    L = state.get("lev")
    if not L:
        return None
    eq = L["bank"] + sum(_upnl(p, p["now"]) for p in L["positions"].values())
    done = L["trades"]
    pos_pnl = config.by_position(done)  # kısmi satışlar ve kapanış: tek işlem
    wins = [v for v in pos_pnl if v > 0]
    return {"equity": round(eq, 2), "start": L["start"], "stats": L["stats"], "halt": L["halt"],
            "positions": [{"sym": c, "side": "UZUN" if p["side"] > 0 else "KISA", "ts": p["ts"], "entry": p["entry"],
                           "now": p["now"], "stop": p["stop"], "tp": p["tp"], "liq": p["liq"], "margin": round(p["margin"], 2),
                           "pnl": round(_upnl(p, p["now"]), 2), "why": p["why"]} for c, p in L["positions"].items()],
            "trades": done[-40:][::-1], "log": L["log"][-40:][::-1], "equity_series": L["equity"][-200:], "fav": config.top_earners(done),
            "closed": len(pos_pnl), "win_rate": round(len(wins) / len(pos_pnl) * 100) if pos_pnl else None,
            "updated": L.get("snap"), "err": _SNAP.get("err") or ""}
