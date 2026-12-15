"""Trend avcısı — Spot (OKX TR) ve Global spot masalarının ortak yükseliş kırılımı ajanı.

İki masa da normalde yalnız DÜŞÜŞTE alır (kademe). Trend avcısı buna ek olarak hacimle YUKARI kıran coini küçük bir
lotla alır ve kârı iz süren stopla korur. Masanın bütün korumalarının İÇİNDE çalışır: aynı bütçe, aynı coin sayısı ve
kullanım payı, aynı kara liste / haber yasağı / piyasa anahtarı / acil fren / günlük sınır / zarar durdur.

Sinyal (15 dk'lık kapanmış mumlar; iki masanın elinde de yalnız kapanış + hacim vardır, o yüzden "en yüksek kapanış"):
  kırılım   son kapanış, önceki BRK_N mumun (24 saat) en yüksek kapanışının üstünde
  hacim     son mumun hacmi, önceki VOL_N mumun ortalamasının en az VOL_K katı
  yön       son kapanış MA_N mumluk (50 saat) ortalamanın üstünde
  kovalama  kapanış eski zirvenin en çok %MAX_EXT üstünde (tek mumda fırlamış coin tepeden alınmaz)
Çıkış:
  iz süren stop   alıştan beri görülen en yüksek fiyatın %trail altına inince (alıştan itibaren geçerli)
  zarar sınırı    masanın kendi coin başı zarar sınırı (borsada duran stop da aynı seviyede kalır)
  hedef kâr       yalnız masa borsaya kâr al emri koyuyorsa (Spot: izleyen stop ve toplu kâr kapalıyken)

Canlı alım yalnız geçmiş test artıdaysa açılır (gate): bot kendi ortamında bot.backtest ile son 30 günü sınar, sonucu
docs/data/backtest.json içine "avci" olarak yazar. Bu dosya saf hesaptır (ağ, emir, kayıt yok); test edilebilir.
"""
import json
import os
import time

TAG = "Trend avcısı"            # işlem sebeplerinin öneki: kademe işlemlerinden ayırt edilir
WHY_TRAIL = f"{TAG} · İz süren stop"
WHY_STOP = f"{TAG} · Zarar sınırı"
WHY_TP = f"{TAG} · Hedef kâr"

BRK_N = 96        # mum: 24 saatin en yüksek kapanışı
VOL_N = 20        # mum: hacim ortalaması
VOL_K = 2.0       # son mum hacmi ortalamanın en az bu katı
MA_N = 200        # mum: 50 saatlik ortalama (yön)
MAX_EXT = 0.04    # kapanış eski zirvenin en çok %4 üstünde
CHASE = 0.01      # canlı: alım fiyatı sinyal kapanışının en çok %1 üstünde (daha da kaçtıysa alınmaz)
LOT_K = 0.5       # lot: masanın 1. kademesinin yarısı
TRAILS = (0.03, 0.04, 0.06)  # geçmiş testte denenen iz süren stop aralıkları; en iyisi canlıda kullanılır
TRAIL = 0.04      # test sonucu yokken / okunamazken
COOL_BARS = 16    # aynı coinde trend satışından sonra 4 saat yeniden girilmez
FRESH_MS = 300_000  # canlı: sinyal mumu kapanalı 5 dakikadan fazla olduysa alınmaz (eski kırılım kovalanmaz)
MIN_N = 20        # otomatik açılış için testte en az işlem
MAX_AGE_D = 21    # test bundan eskiyse otomatik açılmaz (haftada bir yenilenir)
NEED = max(BRK_N + 1, VOL_N + 1, MA_N)  # sinyal için gereken en az mum

BT_PATH = os.path.join(os.path.dirname(__file__), "..", "docs", "data", "backtest.json")
BT_KEY = "avci"   # backtest.json içindeki bölüm ("trend" adı Trend takibi stratejisinin sonucudur)


def is_trend(reason):
    return str(reason or "").startswith(TAG)


def buy_why(vr):
    return f"{TAG} · Trend kırılımı · 24 sa zirvesi aşıldı · hacim ×{vr:.1f}".replace(".", ",")


# ---------- sinyal ----------
def signal(closes, vols):
    """Son kapanmış mumda yükseliş kırılımı var mı. Varsa {"level": aşılan zirve, "vr": hacim katı}, yoksa None.
    closes ve vols eskiden yeniye, SON ELEMANLARI AYNI MUM olmalı. Veri yetmezse None (alım yok)."""
    if not closes or not vols or len(closes) < NEED or len(vols) < VOL_N + 1:
        return None
    px = closes[-1]
    level = max(closes[-BRK_N - 1:-1])
    if not (px > level > 0) or px > level * (1 + MAX_EXT):
        return None
    if px <= sum(closes[-MA_N:]) / MA_N:
        return None
    v = [float(x or 0) for x in vols[-VOL_N - 1:]]
    avg = sum(v[:-1]) / VOL_N
    if avg <= 0 or v[-1] < avg * VOL_K:
        return None
    return {"level": level, "vr": v[-1] / avg}


def exit_why(entry, peak, price, trail, stop, tp=None):
    """Eldeki trend pozisyonu satılmalı mı: sebep ya da None. peak: alıştan beri en yüksek fiyat (alış dahil)."""
    if price <= entry * (1 - stop):
        return WHY_STOP
    if price <= max(peak, entry) * (1 - trail):
        return WHY_TRAIL
    if tp and price >= entry * (1 + tp):
        return WHY_TP
    return None


def track(pos, price):
    """Pozisyonun zirvesini günceller ve döndürür (pos["tpk"]). Zirve yoksa ilk kademenin alış fiyatından başlar."""
    e = pos["lots"][0]["entry"] if pos.get("lots") else price
    pk = max(float(pos.get("tpk") or e), e, price or 0)
    if pk != pos.get("tpk"):
        pos["tpk"] = pk
    return pk


def lot(first_lot, min_order=0.0):
    """Trend lotu: 1. kademenin yarısı. Yarısı borsanın en küçük emrine yetmiyorsa en küçük emir kadar alınır, ama
    hiçbir zaman normal 1. kademeden büyük olmaz; o da yetmiyorsa 0 (alınmaz)."""
    amt = first_lot * LOT_K
    if min_order and amt < min_order:
        amt = min_order
    return amt if 0 < amt <= first_lot + 1e-9 else 0.0


def cooling(trades, inst, now_ms, bar_ms=900_000):
    """Bu coinde son COOL_BARS mum içinde trend satışı oldu mu (zikzakta art arda giriş olmasın)."""
    for t in reversed(trades or []):
        if now_ms - (t.get("ts") or 0) > COOL_BARS * bar_ms:
            return False
        if t.get("inst") == inst and t.get("side") == "SAT" and is_trend(t.get("reason")):
            return True
    return False


# ---------- geçmiş test sonucu ve otomatik anahtar ----------
_BT = {"mt": None, "v": None}


def bt_read(path=None):
    """backtest.json içindeki "avci" bölümü (dosya değişmedikçe yeniden okunmaz). Yoksa / bozuksa None."""
    p = path or BT_PATH
    try:
        mt = os.stat(p).st_mtime_ns
    except OSError:
        _BT.update(mt=None, v=None)
        return None
    if _BT["mt"] != (p, mt):
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            v = d.get(BT_KEY) if isinstance(d, dict) else None
            _BT.update(mt=(p, mt), v=v if isinstance(v, dict) else None)
        except Exception:
            _BT.update(mt=(p, mt), v=None)
    return _BT["v"]


def mode_of(S):
    """Ayar: "auto" (varsayılan) | "on" | "off". Tanınmayan / bozuk değer temkinli: "off"."""
    a = (S or {}).get("avci")
    m = a.get("on") if isinstance(a, dict) else None
    return m if m in ("auto", "on", "off") else "off"


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def gate(mode, bt, desk, now_ms=None):
    """Canlı trend alımı açık mı: (açık, Türkçe sebep, özet {n, win, pnl} ya da None, iz süren stop oranı).
    "auto": yalnız bu masanın son geçmiş testi artıdaysa (net kâr > 0, en az MIN_N işlem, denenen stop aralıklarının
    çoğunda artı, test taze). Kapalıyken eldeki trend pozisyonları kurallarıyla satılmaya devam eder."""
    r = (bt or {}).get(desk) if isinstance(bt, dict) else None
    ok_r = isinstance(r, dict) and not r.get("err") and all(_num(r.get(k)) for k in ("n", "win", "pnl_pct"))
    brief = {"n": int(r["n"]), "win": round(float(r["win"]), 1), "pnl": round(float(r["pnl_pct"]), 2)} if ok_r else None
    tr = r.get("trail") if ok_r else None
    trail = float(tr) if _num(tr) and tr in TRAILS else TRAIL
    if mode == "off":
        return False, "Ayarlardan kapalı", brief, trail
    if mode == "on":
        return True, "Ayarlardan açık (geçmiş test şartı aranmıyor)", brief, trail
    if mode != "auto":
        return False, "Ayar okunamadı", brief, trail
    if not isinstance(r, dict):
        return False, "Geçmiş test sonucu henüz yok", None, trail
    if not ok_r:
        return False, "Geçmiş test çalıştırılamadı" + (f" ({str(r.get('err'))[:60]})" if r.get("err") else ""), None, trail
    now_ms = now_ms or int(time.time() * 1000)
    gen = bt.get("generated")
    if not _num(gen) or now_ms - gen > MAX_AGE_D * 86_400_000:
        return False, f"Geçmiş test {MAX_AGE_D} günden eski", brief, trail
    if brief["n"] < MIN_N:
        return False, f"Testte yalnız {brief['n']} işlem var (en az {MIN_N} gerekli)", brief, trail
    if brief["pnl"] <= 0:
        return False, f"Son test ekside (−%{abs(brief['pnl']):.2f}, {brief['n']} işlem)".replace(".", ","), brief, trail
    okv = r.get("ok_var")
    if not _num(okv) or okv * 2 <= len(TRAILS):
        return False, "Test yalnız tek ayarda artıda (sağlam değil)", brief, trail
    return True, f"Test artıda (%+{brief['pnl']:.2f}, {brief['n']} işlem, kazanma %{brief['win']:.0f})".replace(".", ","), brief, trail


def public(A, positions):
    """Uygulamadaki "Trend avcısı" ajan kartı (Spot ve Global spot aynı biçim): on = canlı alım açık mı, why = Türkçe
    sebep, bt = son geçmiş test {n: işlem, win: kazanma %, pnl: net sonuç (bütçenin %'si)} ya da None, pos = eldeki
    trend coini sayısı, trail = iz süren stop (%). Tutar / bakiye içermez; yine de masanın şifreli kutusunda durur."""
    A = A if isinstance(A, dict) else {}
    return {"on": bool(A.get("on")), "why": str(A.get("why") or "Henüz denetlenmedi"), "bt": A.get("bt") or None,
            "pos": sum(1 for p in (positions or {}).values() if p.get("trend")),
            "trail": round(float(A.get("trail") or TRAIL) * 100, 2)}


# ---------- geçmiş test (saf benzetim) ----------
def market_map(btc_rows, bph=4, h=120):
    """BTC mumlarından piyasa anahtarı: {mum zamanı: BTC son h saatlik ortalamanın altında mı}. gates.below ile aynı
    hesap (saat başı örnekler, anlık fiyat = o mumun kapanışı). Veri yetmeyen mumlar haritada yoktur (kapalı sayılır)."""
    out = {}
    cl = [r[1] for r in btc_rows]
    for i in range(h * bph, len(cl)):
        ma = sum(cl[i - k * bph] for k in range(1, h + 1)) / h
        out[btc_rows[i][0]] = cl[i] < ma
    return out


def signals(rows):
    """Bir coinin bütün mumları için sinyal: {mum sırası: hacim katı}. rows: [(ts, kapanış, en yüksek, en düşük, hacim)]."""
    cl = [r[1] for r in rows]
    vo = [r[4] for r in rows]
    out = {}
    for i in range(NEED - 1, len(rows)):
        s = signal(cl[max(0, i - 299):i + 1], vo[max(0, i - VOL_N):i + 1])
        if s:
            out[i] = s["vr"]
    return out


def simulate(data, *, fee, slip, base, lot_amt, max_pos, cap, stop, trail, tp=None, market=None, btc=None,
             start_ts=0, sig=None, banned=()):
    """Trend avcısının tek başına benzetimi (masanın ücret ve kaymasıyla).
    data: {coin: [(ts, kapanış, en yüksek, en düşük, hacim)]} eskiden yeniye. market: {ts: kapalı mı} (None = anahtar yok);
    haritada olmayan mum kapalı sayılır; btc: anahtarın uygulanmadığı coin. cap: coinlere yatırılabilecek en fazla tutar.
    Çıkış mum içinde izlenir (canlıda anlık fiyatla izlenir): önce o mumun en düşüğü eski zirveye göre stopa değdi mi,
    sonra zirve o mumun en yükseğiyle güncellenip kapanışa bakılır. Mum stop seviyesinin tamamen altında açılıp
    kapandıysa (boşluk) satış kapanıştan sayılır.
    Dönen: {"n", "win", "pnl", "pnl_pct", "dd", "open", "trades"}; açık kalan pozisyon son fiyattan (ücretle) değerlenir."""
    sig = sig if sig is not None else {i: signals(r) for i, r in data.items()}
    ev = sorted((r[0], inst, k) for inst, rows in data.items() for k, r in enumerate(rows))
    cash, pos, trades, cool = float(base), {}, [], {}  # cool: coin -> son trend satışının mum sırası
    peak_eq, dd, last = float(base), 0.0, {}

    def sell(inst, px, ts, why, k):
        nonlocal cash
        p = pos.pop(inst)
        got = p["qty"] * px * (1 - slip) * (1 - fee)
        cash += got
        trades.append({"ts": ts, "inst": inst, "pnl": got - p["cost"], "why": why})
        cool[inst] = k

    i = 0
    while i < len(ev):
        ts = ev[i][0]
        grp = []
        while i < len(ev) and ev[i][0] == ts:
            grp.append(ev[i])
            i += 1
        cands = []
        for _, inst, k in grp:
            _, c, hi, lo, _ = data[inst][k]
            last[inst] = c
            p = pos.get(inst)
            if p:
                lvl = max(p["peak"] * (1 - trail), p["entry"] * (1 - stop))
                if lo <= lvl:  # mum içinde stopa değdi
                    px = c if hi < lvl else lvl
                    sell(inst, px, ts, WHY_STOP if px <= p["entry"] * (1 - stop) * (1 + 1e-12) else WHY_TRAIL, k)
                elif tp and hi >= p["entry"] * (1 + tp):
                    sell(inst, p["entry"] * (1 + tp), ts, WHY_TP, k)
                else:
                    p["peak"] = max(p["peak"], hi)
                    w = exit_why(p["entry"], p["peak"], c, trail, stop)
                    if w:
                        sell(inst, c, ts, w, k)
                continue
            vr = sig[inst].get(k)
            if vr and ts >= start_ts and inst not in banned and k - cool.get(inst, -10 ** 9) >= COOL_BARS:
                cands.append((-vr, inst, k, c))
        for _, inst, k, c in sorted(cands):  # aynı mumda birden çok kırılım: hacmi en güçlü olan önce
            if market is not None and inst != btc and market.get(ts, True):
                continue
            used = sum(p["cost"] for p in pos.values())
            amt = min(lot_amt, cash)
            if len(pos) >= max_pos or amt < lot_amt * 0.999 or used + amt > cap + 0.01:
                continue
            eff = c * (1 + slip)
            cash -= amt
            pos[inst] = {"qty": amt * (1 - fee) / eff, "cost": amt, "entry": eff, "peak": eff}
        eq = cash + sum(p["qty"] * last.get(n, p["entry"]) for n, p in pos.items())
        peak_eq = max(peak_eq, eq)
        dd = max(dd, (peak_eq - eq) / peak_eq if peak_eq > 0 else 0.0)
    n_open = len(pos)
    final = cash + sum(p["qty"] * last.get(n, p["entry"]) * (1 - slip) * (1 - fee) for n, p in pos.items())
    wins = sum(1 for t in trades if t["pnl"] > 0)
    return {"n": len(trades), "win": round(wins / len(trades) * 100, 1) if trades else 0.0,
            "pnl": round(final - base, 2), "pnl_pct": round((final / base - 1) * 100, 2) if base else 0.0,
            "dd": round(dd * 100, 2), "open": n_open, "trades": trades}


def backtest(data, *, days, market=None, btc=None, banned=(), **desk):
    """Bir masa için: TRAILS'teki her aralık denenir, en iyisi seçilir. backtest.json'a yazılacak özet döner.
    desk: simulate'in masa değerleri (fee, slip, base, lot_amt, max_pos, cap, stop, tp)."""
    if not data:
        return {"err": "mum verisi yok"}
    if market is not None and not market:
        return {"err": "BTC verisi yok (piyasa anahtarı hesaplanamadı)"}
    end = max(r[-1][0] for r in data.values() if r)
    start_ts = end - days * 86_400_000
    sig = {i: signals(r) for i, r in data.items()}
    runs = []
    for tr in TRAILS:
        r = simulate(data, trail=tr, market=market, btc=btc, start_ts=start_ts, sig=sig, banned=banned, **desk)
        r.pop("trades")
        runs.append(dict(r, trail=tr))
    best = max(runs, key=lambda r: (r["pnl_pct"], -r["trail"]))
    return {**best, "ok_var": sum(1 for r in runs if r["pnl_pct"] > 0 and r["n"] > 0), "vars": runs,
            "coins": len(data), "sig": sum(len(s) for s in sig.values()), "err": ""}
