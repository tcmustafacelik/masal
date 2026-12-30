"""Futures sinyal motoru: OKX Global sürekli vadeli (perpetual) piyasasında gerçek fiyatlarla karar verir; kararlar gerçek masada uygulanır.

Bu dosya emir göndermez: kararlar olay olarak gerçek masaya (kaldirac_gercek.py) gider, emri o verir.
Yöntem (62 günlük 1 saatlik veride denendi): 20 saatlik kanal kırılımı, 200 saatlik ortalamanın yönünde
(pencereler ayarlardan: brk_h, trend_h, trend_on).
  Gözcü   1 sa mumlar: fiyat son 20 saatin zirvesini kırarsa ve 200 sa ortalamanın üstündeyse UZUN;
          dibini kırarsa ve altındaysa KISA
  Bekçi   aynı anda en fazla max_pos pozisyon, izole marjin; günlük zarar sınırında masayı o gün kapatır
  Ölçücü  her işlemde kasanın %risk_pct'i riske edilir (zarar durdurmaya kadar); teminat kasanın en fazla 1/3'ü
  Çıkışçı zarar durdur sl_atr (6) ATR, kâr al tp_atr (24) ATR, kâra geçince iz süren stop; 20/50 ortalamalar
          art arda 2 mum ters kalırsa çık
Veri çekme arka planda yapılır; ana turu bekletmez. Herkese açık OKX verisi kullanılır, anahtar gerekmez.

KANITLANMIŞ ÇEKİRDEK (CORE, "auto" açıkken ayarların üstüne yazılır): 12 coinin 2,5 yıllık (22.000 saat) verisi,
60 günlük 15 pencere, ücret %0,05 + kayma %0,05/yön. Eski kural (zarar durdur 2 ATR) yalnız ayarlandığı son iki
pencerede kârlıydı: önceki 13 pencerede ortalama sıfır, 2,5 yıl bileşik hesapta kasa eriyor (risk %3, 10x: 100 → 3).
Zarar durdur genişledikçe (3–10 ATR, hepsi 2'den iyi; plato) işlem sayısı ve ücret yükü düşüyor: 6 ATR ile 15
pencerenin 11'i artıda, 12 rastgele coin kümesinin 12'si artıda, kayma %0,15'te de artıda, uzun ve kısa taraf ayrı
ayrı artıda (düşen piyasada kazanç kısa taraftan gelir; ayrı rejim anahtarı fayda vermedi). Bileşik büyüme işlem
başına %2–3 riskte en yüksek, üstünde azalıyor (%5: düşüş %80+): "daha çok risk" daha hızlı kazandırmıyor.
"""
import threading
import time

from . import akis, bolunme, config, httpcache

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
# Portföy yöneticisi: kriptolar BTC ile birlikte hareket eder; aynı yönde 5 coin aslında tek büyük bahistir.
# 90 günlük testte aynı yönde en çok 3: iki yarıda da zarar ve en büyük düşüş azaldı (%53 → %40). Hisse sayılmaz.
SIDE_MAX = 3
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


def _windows(cfg):
    """Ayarlardaki pencereler (saat = mum) güvenli aralığa çekilir: kırılım 2-200, eğilim 20-280 mum
    (300 mumluk veri yeter)."""
    def num(k, lo, hi):
        try:
            return int(max(lo, min(hi, float(cfg.get(k) or DEFAULT[k]))))
        except (TypeError, ValueError):
            return int(max(lo, min(hi, DEFAULT[k])))
    return num("brk_h", 2, 200), num("trend_h", 20, 280), bool(cfg.get("trend_on", True))


def _ind(rows, brk=20, trend=200):
    h, l, c = [r[1] for r in rows], [r[2] for r in rows], [r[3] for r in rows]
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]
    v = [r[4] for r in rows if len(r) > 4]
    base = sum(v[-21:-1]) / 20 if len(v) > 21 else 0  # önceki 20 mumun ortalama hacmi
    vr = round(v[-1] / base, 1) if base > 0 else 0     # hacim oranı: 2 = ortalamanın 2 katı (yalnız gösterim, karara girmez)
    return {"t": rows[-1][0], "c": c[-1], "vr": vr, "atr": _ema(tr, 14)[-1], "e20": _ema(c, 20)[-1], "e50": _ema(c, 50)[-1],
            "e200": _ema(c, trend)[-1], "hh": max(h[-brk - 1:-1]), "ll": min(l[-brk - 1:-1])}  # e200: eğilim ortalaması (trend_h)


def kural_lev(k):
    """Futures "kendi kuralım" şemasını denetler: geçerliyse temiz kopya (dir + gereken listeler), değilse None.
    Yön neyse yalnız o yanın listeleri aranır; giriş listesi dolu olmalı, çıkış listesi boş kalabilir."""
    from . import engine
    if not isinstance(k, dict) or k.get("dir", "both") not in ("both", "long", "short"):
        return None
    d = k.get("dir", "both")
    keys = (("long_in", "long_out") if d != "short" else ()) + (("short_in", "short_out") if d != "long" else ())
    out = engine.kural_temiz(k, keys, ("long_out", "short_out"))
    if out is None:
        return None
    out["dir"] = d
    return out


def sinyal_modu(cfg):
    """Sinyali kim üretiyor: ("cekirdek" | "elle" | "kural" | "kural_bozuk", temiz kural ya da None).
    Otomatik kurallar açıkken her zaman çekirdek; kapalıyken "kural_on" seçiliyse kural yapıcı, değilse elle ayar."""
    if cfg.get("auto", True) is not False:
        return "cekirdek", None
    if not cfg.get("kural_on"):
        return "elle", None
    k = kural_lev(cfg.get("kural"))
    return ("kural", k) if k else ("kural_bozuk", None)


def _kural_n(rule):
    """Kuraldaki en uzun gösterge penceresi (mum)."""
    return max([side.get("n", 0) for key, conds in rule.items() if key != "dir" for c in conds
                for side in (c["a"], c["b"])] or [0])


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
    lev = max(1, min(3, float(cfg["lev"])))  # en fazla 3x (güvenlik sınırı, ayarla aşılamaz)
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
        # açık pozisyonu olan coin ayarlardan çıkarılsa da fiyatı okunur (zarar durdur / kâr al çalışmaya devam etsin)
        want = list(dict.fromkeys(list(cfg["coins"]) + list(L["positions"]) + list(L.get("hand_req") or {})))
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
    hs = [c for c in dict.fromkeys(list(cfg.get("coins") or []) + list(L["positions"])) if c in HISSE]
    if hs:
        bolunme.watch(hs)  # 1.201.0: hisselerin bölünme olayları arka planda okunur
    # Çıkışçı: zarar durdur / kâr al / iz süren stop (her fiyat kontrolünde)
    for c, p in list(L["positions"].items()):
        x = px.get(c)
        if not x:
            continue
        if c in HISSE and _split(L, c, p, x, ts):
            continue  # hisse bölünmesi: OKX'in ayarlaması bitene kadar fiyat sıçraması stop / hedef sayılmaz
        if (state.get("alkac") or {}).get("on") is True:
            p["now"] = x  # Al-kaç çıkışı aşağıda; eski ATR stop / kademe bu modda çalışmaz
            continue
        _manage(L, c, p, x, ts, cfg)

    _hand_take(L, snap, px, ts, cfg)  # borsada elle açılan pozisyon: bot kurallarıyla yönetime alınır
    _daily(L, ts, cfg, day)  # günlük zarar sınırı

    try:
        from . import alkac, alkac_trade
        if (state.get("alkac") or {}).get("on") is True:
            alkac_trade.lev(L, state, snap, px, ts, cfg)
            ak_done = True
        else:
            ak_done = False
    except Exception as e:
        print("Al-kaç Futures:", e)
        ak_on = (state.get("alkac") or {}).get("on") is True
        ak_done = ak_on  # hata eski çekirdeğe düşmesin
        if ak_on:
            try:
                alkac_trade.lev(L, state, snap, px, ts, {**cfg, "hold": True})  # yalnız koruyucu çıkış
            except Exception as e2:
                print("Al-kaç Futures çıkış:", e2)
    # Gözcü + Bekçi + Ölçücü: kapanan saatlik mumla karar
    win = _windows(cfg)
    mod, rule = sinyal_modu(cfg)
    need = _need(win, rule)
    coins = {c for c in (cfg.get("coins") or []) if not config.banned("lev", c)}  # kara listedekiler yeni sinyal üretmez
    hb = HISSE_BRK.get("v")
    win_h = (max(2, min(200, int(hb))),) + tuple(win[1:]) if isinstance(hb, int) and cfg.get("auto", True) is not False else win
    need_h = _need(win_h, rule)
    if not ak_done:
        for c, rows in (snap["c"] or {}).items():
            w = win_h if c in HISSE else win  # hisse kendi kırılımıyla (otomatik kuralda); kripto çekirdekle
            if len(rows) < (need_h if c in HISSE else need):
                continue
            _decide(L, state, c, rows, px, ts, cfg, lev, w, coins, mod, rule)

    # Ayarlardan çıkarılmış coin izleme listesinde kalmasın (yeniden başlamadan sonra mumu bellekte olmadığı için
    # yukarıdaki döngü ona hiç uğramaz ve kayıt sonsuza kadar taşınırdı)
    for c in [c for c in (L.get("watch") or {}) if c not in coins and c not in L["positions"]]:
        del L["watch"][c]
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
        k = _ind(rows, 20, min(200, len(rows)))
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


def _need(win, rule):
    """Göstergelerin oturması için gereken mum sayısı."""
    brk, trend, trend_on = win
    if rule:
        return max(60, brk + 2, _kural_n(rule) + 2)
    return max(60, brk + 2, trend + 10 if trend_on else 0)


def _decide(L, state, c, rows, px, ts, cfg, lev, win, coins, mod, rule):
    """Bir coinin kapanmış son mumuyla karar (Gözcü + Bekçi): çıkış sinyali ya da yeni pozisyon. Canlı tur ve geçmiş
    test aynı kodu kullanır. mod "kural": giriş/çıkış kullanıcının koşullarından; "kural_bozuk": yeni işlem açılmaz."""
    brk, trend, trend_on = win
    if c not in coins and c not in L["positions"]:
        # ayarlardan çıkarılan coin (mumları oturum sonuna kadar bellekte kalır): yeni sinyal üretmez, izleme listesinden düşer
        (L.get("watch") or {}).pop(c, None)
        return
    k = _ind(rows, brk, trend)
    L.setdefault("watch", {})[c] = {"hh": k["hh"], "ll": k["ll"], "e200": k["e200"], "up": k["e20"] > k["e50"],
                                    "trend": trend_on, "atr": k["atr"], "vr": k["vr"]}
    if L["seen"].get(c) == k["t"]:
        return  # bu mum için karar verildi
    L["seen"][c] = k["t"]
    L["stats"]["checked"] += 1
    p = L["positions"].get(c)
    if mod == "kural_bozuk":
        if not p:
            _note(L, ts, "risk", "ENGEL kendi kuralın okunamadı; yeni işlem açılmıyor (Ayarlar › Futures)")
        return  # eldeki pozisyonu zarar durdur / kâr al / iz süren stop yönetir
    if mod == "kural":
        from . import engine
        closes = [r[3] for r in rows]
        if p:
            if engine._conds_ok(closes, rule.get("long_out" if p["side"] > 0 else "short_out")):
                _close(L, c, px.get(c, k["c"]), ts, "kural çıkışı", cfg)
            return
        li = rule["dir"] != "short" and engine._conds_ok(closes, rule.get("long_in"))
        si = rule["dir"] != "long" and engine._conds_ok(closes, rule.get("short_in"))
        side = 0 if li == si else 1 if li else -1  # iki yön birden sağlanıyorsa (çelişki) işlem açılmaz
        if not side:
            return
        why = f"kendi kuralın: {'uzun' if side > 0 else 'kısa'} giriş koşulları sağlandı"
    else:
        if p and ((p["side"] > 0 and k["e20"] < k["e50"]) or (p["side"] < 0 and k["e20"] > k["e50"])):
            # Tek mumluk dönüş çoğu zaman sahte çıkıyordu (giriş sonrası 1 saatte küçük zararla kapanma):
            # eğilim art arda 2 saatlik mum ters kalırsa kapatılır; arada zarar durdur zaten borsada korur.
            p["against"] = p.get("against", 0) + 1
            if p["against"] >= 2:
                _close(L, c, px.get(c, k["c"]), ts, "eğilim döndü (20/50 ort., 2 mum)", cfg)
            return
        if p:
            p["against"] = 0
            return
        if trend_on:
            side = 1 if k["c"] > k["hh"] and k["c"] > k["e200"] else -1 if k["c"] < k["ll"] and k["c"] < k["e200"] else 0
        else:  # eğilim süzgeci kapalı: yönü yalnız kırılım belirler
            side = 1 if k["c"] > k["hh"] else -1 if k["c"] < k["ll"] else 0
        if not side:
            return
        # Kısa vadeli eğilim (20/50 ort.) kırılımın tersindeyse girilmez: aksi hâlde pozisyon bir sonraki mumda
        # "eğilim döndü" diye küçük zararla kapanıyordu (deneme masasındaki kayıpların çoğu buydu).
        if (side > 0) != (k["e20"] > k["e50"]):
            return
        hs = lambda n: f"{n:g} sa"
        why = (f"{hs(brk)} zirvesi kırıldı ({k['hh']:.6g})" if side > 0 else f"{hs(brk)} dibi kırıldı ({k['ll']:.6g})")
        if trend_on:
            why += f", {hs(trend)} ort. {'üstünde' if side > 0 else 'altında'}"
    L["stats"]["signals"] += 1
    name = "UZUN" if side > 0 else "KISA"
    bad = None
    if cfg.get("hold") and c not in HISSE:  # 1.183.5: kapı yalnız kripto kuralı için; hisse kendi haftalık testiyle seçilir (hisse_sec)
        bad = "kural yenileyici yeni girişi kapattı (sağlam artı ayar yok)"
    elif cfg.get("hisse_hold") and c in HISSE:  # 1.196.0: ileriye dönük hisse testi artıda değil (hisse_sec.allow)
        bad = "kural yenileyici hisse girişini kapattı (ileriye dönük test artıda değil)"
    elif cfg.get("port_hold"):
        bad = cfg.get("port_why") or "portföy düşüş freni"
    elif L["halt"]:
        bad = "günlük zarar sınırı dolu"
    elif full(L, c, cfg)[0]:
        bad = f"en fazla {full(L, c, cfg)[1]} {full(L, c, cfg)[2]}pozisyon"
    elif c not in HISSE and sum(1 for k2, q in L["positions"].items()
                                if k2 not in HISSE and q.get("side") == side) >= SIDE_MAX:
        bad = f"aynı yönde zaten {SIDE_MAX} kripto pozisyon (birlikte hareket eder, tek bahis sayılır)"
    elif _seans(c, ts if L.get("replay") else None):
        bad = _seans(c, ts if L.get("replay") else None)
    elif not px.get(c):
        bad = "fiyat yok"
    elif side < 0 and not config.CROSS_OK and f"{c}-USDT" in ((state.get("gspotr") or {}).get("positions") or {}):
        bad = "Global spot'ta elde (yükselişe oynuyor); ters pozisyon açılmaz"
    if not L.get("replay"):
        akis.note(L, c, ts, bad, FLOW)
    if bad:
        L["stats"]["blocked"] += 1
        _note(L, ts, "risk", f"ENGEL {c} {name}: {bad}")
        return
    _enter(L, c, side, k, px[c], cfg, lev, ts, why)


def _enter(L, c, side, k, x, cfg, lev, ts, why):
    """Pozisyon açar (sinyalle ya da elle): risk, stop ve kâr al aynı kurallarla hesaplanır; olay gerçek masaya gider."""
    name = "UZUN" if side > 0 else "KISA"
    if not L.get("replay"):
        LAD_SKIP.discard(c)
    entry = x * (1 + side * cfg["slip_pct"] / 100)
    dist = cfg["sl_atr"] * (k.get("atr") or 0)
    if not dist > 0 or not entry > 0:  # oynaklık (ATR) sıfır / eksik: stop mesafesi hesaplanamaz, işlem açılmaz
        return
    # Sinyal motoru: büyüklük yalnız kayıt içindir; gerçek tutarı gerçek masa kendi hesabına göre belirler.
    # (Eskiden sanal kasanın boş teminatı yetmeyince sinyal engelleniyor, gerçek hesapta para olsa da işlem açılmıyordu.)
    qty = min(L["bank"] * cfg["risk_pct"] / 100 / dist, L["bank"] / max(3, int(cfg.get("max_pos") or 3)) * lev / entry)
    if qty <= 0:
        return False
    margin = qty * entry / lev
    L["bank"] -= entry * qty * cfg["fee_pct"] / 100
    L["positions"][c] = {"side": side, "ts": ts, "entry": entry, "now": x, "qty": qty, "margin": margin,
                         "atr": k["atr"], "stop": entry - side * dist, "tp": entry + side * cfg["tp_atr"] * k["atr"],
                         "liq": entry * (1 - side * (1 / lev - 0.005)), "why": why}
    L["stats"]["entered"] += 1
    L.setdefault("ev", []).append(["open", c, side, x, dist, cfg["tp_atr"] * k["atr"], why])
    _note(L, ts, "buy", f"AÇ {c} {name} {lev:g}x · teminat {config.usdt(margin)} · {why}")
    return True


# ---------- geçmiş test (uygulamadaki "kendi kuralını test et": bot/backtest.py çağırır) ----------
# Hisse masası açıkken pozisyon hakları ayrılır: kripto en çok max_pos, hisseler en çok HISSE_MAX pozisyon (biri ötekinin
# hakkını doldurmaz). HISSE_MAX = 0 ise eski ortak sınır (toplam max_pos). run.lev_view doldurur.
HISSE = set()
FLOW = (("kural yenileyici", "yenileyici kapalı"), ("günlük zarar", "günlük sınır"), ("en fazla", "yer dolu"), ("aynı yönde", "aynı yön dolu"),
        ("seans", "seans kapalı"), ("fiyat yok", "fiyat yok"), ("Global spot", "ters yön"))  # akış çubuğundaki kısa sebepler (akis.note)
# Hisse kırılımı (saat): haftalık hisse testi (hisse_sec) seçer; None → Futures çekirdeğinin kırılımı (CORE). 1.160: 48
HISSE_BRK = {"v": 48}
HISSE_MAX = 0
KRIPTO_MAX = 0  # ayrım varken kripto hakkı (0: Futures ayarındaki max_pos)


def full(L, c, cfg):
    """Bu coinin tarafında pozisyon hakkı dolu mu: (dolu mu, sınır, taraf adı)."""
    if not HISSE_MAX:
        return len(L["positions"]) >= cfg["max_pos"], cfg["max_pos"], ""
    stock = c in HISSE
    n = sum(1 for k in L["positions"] if (k in HISSE) == stock)
    lim = HISSE_MAX if stock else (KRIPTO_MAX or cfg["max_pos"])
    return n >= lim, lim, "hisse " if stock else "kripto "


def _seans(c, ts=None):
    """Hisse ve ABD hafta sonu arası: sinyal motoru da pozisyon açmaz (gerçek masanın seans bekçisiyle aynı kural).
    Yoksa gerçek masanın reddettiği giriş sinyal kaydında karşılıksız pozisyon olarak kalıyor, hafta sonu biriken bu
    kayıtlar hisse pozisyon haklarını doldurup pazartesi gerçek girişleri engelliyordu. Kripto etkilenmez.
    ts (ms): geçmiş testte mumun kapanış anı (1.196.0); canlıda yasak olan hafta sonu girişleri testte de sayılmaz."""
    if c not in HISSE:
        return None
    from . import kaldirac_gercek
    return "seans: ABD borsası kapalı (hafta sonu / tatil)" if kaldirac_gercek.stock_closed(ts / 1000 if ts else None) else None


def history(c, bars, get=None):
    """Kapanmış saatlik mumlar (sayfalı, herkese açık veri), eskiden yeniye: (ts, yüksek, düşük, kapanış, hacim)."""
    out, after = {}, None
    while len(out) < bars:
        rows = (get or _get)(f"/api/v5/market/history-candles?instId={c}-USDT-SWAP&bar={BAR}&limit=100" + (f"&after={after}" if after else ""))
        if not rows:
            break
        for r in rows:
            if r[8] == "1":
                out[int(r[0])] = (int(r[0]), float(r[2]), float(r[3]), float(r[4]), float(r[5] or 0))
        after = rows[-1][0]
        if not get:  # verilen indirici kendi hızını ayarlar (hisse_sec.download)
            time.sleep(0.12)
    return [out[t] for t in sorted(out)][-bars:]


def replay(series, cfg, days, sched=None):
    """Sinyal motorunu geçmiş saatlik mumlarda yürütür; canlı turla aynı karar kodu (_manage, _daily, _decide, _enter,
    _close), aynı ücret ve kayma. İleriye bakmaz: karar, kapanmış mumun kapanışıyla verilir; pozisyon bir sonraki
    mumdan itibaren yönetilir. Mum içinde önce aleyhe olan uç denenir (zarar durdur, kâr aldan önce: temkinli sıra).
    sched: [(ts, [coin])] izlenen liste zamanla değişir (hisse_sec.forward); ilk andan önceki mumlar işlenmez.
    series: {coin: [(ts, yüksek, düşük, kapanış, hacim)]}. Dönen: getiri, işlem, kazanma oranı, en büyük düşüş."""
    cfg = {**DEFAULT, **cfg}
    L = new_state(cfg)
    L["replay"] = True  # geçmiş test: canlı masanın LAD_SKIP kaydına dokunmaz, onu kullanmaz
    lev = max(1, min(3, float(cfg["lev"])))
    win = _windows(cfg)
    mod, rule = sinyal_modu(cfg)
    need = _need(win, rule)
    coins = {c for c in (cfg.get("coins") or []) if c in series and not config.banned("lev", c)}
    idx = {c: {r[0]: i for i, r in enumerate(series[c])} for c in coins}
    times = sorted({t for c in coins for t in idx[c]})[-int(days) * 24:]
    peak, mdd, eqs = L["bank"], 0.0, []
    known, sched = coins, list(sched or [])
    if sched:
        times = [t for t in times if t >= sched[0][0]]
    for t in times:
        while sched and t >= sched[0][0]:
            coins = known & set(sched.pop(0)[1])
        ts = t + BAR_SEC * 1000  # mumun kapanış anı
        bars = {c: series[c][idx[c][t]] for c in known if t in idx[c]}
        # known: listeden çıkan coinin açık pozisyonu da yönetilir
        day = time.strftime("%Y-%m-%d", time.gmtime(ts / 1000 + 3 * 3600))
        if day != L["day"]:
            eq = L["bank"] + sum(_upnl(p, p["now"]) for p in L["positions"].values())
            L["day"], L["day_eq"], L["halt"] = day, eq, ""
        for c, p in list(L["positions"].items()):
            b = bars.get(c)
            if not b or p["ts"] >= ts:
                continue
            hi, lo, cl = b[1], b[2], b[3]
            s = p["side"]
            bad, good = (lo, hi) if s > 0 else (hi, lo)
            if s * (bad - p["stop"]) <= 0:
                _manage(L, c, p, p["stop"], ts, cfg)  # stop seviyesinden dolar (kayma _close içinde)
            elif s * (good - p["tp"]) >= 0:
                _manage(L, c, p, p["tp"], ts, cfg)
            else:
                _manage(L, c, p, cl, ts, cfg)
        _daily(L, ts, cfg, day)
        px = {c: b[3] for c, b in bars.items()}
        for c in sorted(bars):
            i = idx[c][t]
            rows = series[c][max(0, i - 299): i + 1]
            if len(rows) >= need:
                _decide(L, {}, c, rows, px, ts, cfg, lev, win, coins, mod, rule)
        L.pop("ev", None)
        eq = L["bank"] + sum(_upnl(p, p["now"]) for p in L["positions"].values())
        peak = max(peak, eq)
        mdd = max(mdd, (peak - eq) / peak if peak > 0 else 0)
        eqs.append([ts, round(eq, 2)])
    done = L["trades"]
    pos_pnl = config.by_position(done)  # kısmi satışlar ve kapanış: tek işlem
    wins = [v for v in pos_pnl if v > 0]
    eq = L["bank"] + sum(_upnl(p, p["now"]) for p in L["positions"].values())
    return {"pnl_pct": round((eq / L["start"] - 1) * 100, 2), "trades": len(pos_pnl),
            "win_rate": round(len(wins) / len(pos_pnl) * 100, 1) if pos_pnl else 0, "max_drawdown": round(mdd * 100, 2),
            "long": sum(1 for x in done if x["side"] == "UZUN"), "short": sum(1 for x in done if x["side"] == "KISA"),
            "open": len(L["positions"]), "mod": mod, "equity": eqs[::6]}


def manual_open(state, S, sym, side):
    """Uygulamadan elle açma: botun kurallarıyla (ATR'ye göre zarar durdur, kâr al, iz süren stop, eğilim dönünce kapat)
    açılır ve sonrasını bot yönetir. Günlük zarar sınırı ve pozisyon sayısı sınırı elle açmada da geçerlidir."""
    cfg = {**DEFAULT, **(S.get("lev") or {})}
    L = state.get("lev")
    side = 1 if int(side or 0) > 0 else -1
    name = "UZUN" if side > 0 else "KISA"
    ts = int(time.time() * 1000)
    if not cfg.get("on") or not L:
        return
    with _LOCK:
        rows = list((_SNAP["c"] or {}).get(sym) or []) if _SNAP.get("bar") == BAR else []
        x = _SNAP["px"].get(sym)
    brk, trend, trend_on = _windows(cfg)
    try:
        from . import port
        stop = port.why(state) if port.stopped(state) else ""
    except Exception:
        stop = ""
    bad = (stop if stop else "zaten açık" if sym in L["positions"] else "kara listede" if config.banned("lev", sym) else "izlenen coinler arasında değil" if sym not in (cfg.get("coins") or [])
           else "günlük zarar sınırı dolu" if L["halt"]
           else f"en fazla {full(L, sym, cfg)[1]} {full(L, sym, cfg)[2]}pozisyon" if full(L, sym, cfg)[0]
           else _seans(sym) if _seans(sym)
           else "fiyat yok" if not x else "mumlar henüz yüklenmedi" if len(rows) < max(60, brk + 2) else None)
    if bad:
        _note(L, ts, "risk", f"ENGEL {sym} {name} (elle): {bad}")
        return
    lev = max(1, min(3, float(cfg["lev"])))
    _enter(L, sym, side, _ind(rows, brk, trend), x, cfg, lev, ts, "elle açıldı")


def watch_list(L, px):
    """Uygulama için: izlenen coinler, fiyat ve sinyale uzaklık (brk_h sa zirve/dip kırılımı, trend_h sa ortalama yönü)."""
    out = []
    for c, w in (L.get("watch") or {}).items():
        x = px.get(c) or 0
        if not x:
            continue
        if w.get("trend", True):
            side = "UZUN" if x > w["e200"] else "KISA"
        else:  # eğilim süzgeci kapalı: hangi kırılım daha yakınsa o
            side = "UZUN" if abs(w["hh"] - x) <= abs(x - w["ll"]) else "KISA"
        lvl = w["hh"] if side == "UZUN" else w["ll"]
        out.append({"sym": c, "px": x, "side": side, "lvl": lvl, "dist": round((lvl / x - 1) * 100, 2), "open": c in L["positions"], "up": bool(w.get("up")), "atr": w.get("atr"), "vr": w.get("vr") or 0})
    return sorted(out, key=lambda r: abs(r["dist"]))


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
            "watch": watch_list(L, {c: p for c, p in _SNAP.get("px", {}).items()}),
            "closed": len(pos_pnl), "win_rate": round(len(wins) / len(pos_pnl) * 100) if pos_pnl else None,
            "updated": L.get("snap"), "err": _SNAP.get("err") or "",
            "flow": akis.public(L, lambda c: c not in HISSE, state.get("levr")), "flow_h": akis.public(L, lambda c: c in HISSE, state.get("levr"))}
