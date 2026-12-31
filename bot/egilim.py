"""Eğilim izleme (1.203.0): PARASIZ kâğıt kaydı. Emir vermez, hesaba / bakiyeye dokunmaz, hiçbir masa buradan karar okumaz.

Neden: 27 Ara 2026 araştırmasında (18 kripto, 18 ay, ücret + kayma + fonlama dahil, kaldıraçsız) 47 kuraldan yalnız bu, hiç
bakılmamış son 6 ayda artıda kaldı (+%10,2; ilk 12 ay +%27,8). Kanıt zayıf: 90 günlük parça tek başına −%24,6, kazancın çoğu tek
aydan. Gerçek paraya değip değmeyeceği ancak bundan sonraki, kuralı seçerken görülmemiş günlerle anlaşılır.

Kural (sınanan tanımın aynısı; değiştirilirse kayıt baştan başlamalı): her gün 00:00 UTC kapanışında, 40 / 60 / 90 gün önceye
göre yükselen coin uzun, düşen kısa; ağırlık son 20 günün oynaklığıyla ters orantılı, toplam en çok 1 kat. Üç süre ayrı
yürür, sonuç ortalamalarıdır. Ağırlık ertesi gün taşınır (ileriye bakmaz); her değişen tutara %0,1 maliyet, gerçek fonlama."""
import math
import threading
import time

from . import httpcache

COINS = ("ADA", "AVAX", "BCH", "BNB", "BTC", "DOGE", "DOT", "ETH", "HYPE", "LINK", "LTC", "PEPE", "SOL", "SUI", "TRX", "WIF", "XRP", "ZEC")
LOOK, VOL, COST = (40, 60, 90), 20, 0.001
DAY = 86_400_000
RETRY = 1800      # sn: okunamayan gün bu sıklıkla yeniden denenir
LATE = 300        # sn: gün kapanışından sonra mumun kesinleşmesi beklenir
MISS = 3          # en çok bu kadar coin okunamazsa gün işlenir (o coin o gün hesaba girmez)
_TH = {"t": None, "res": None, "try": 0.0}


def weights(cl, n):
    """cl: {coin: [kapanış]} (son öğe bugünün kapanışı). Dönen: {coin: ağırlık}."""
    inv, sg = {}, {}
    for c, x in cl.items():
        if len(x) <= VOL:
            continue
        r = [math.log(b / a) for a, b in zip(x[-VOL - 1:-1], x[-VOL:])]
        m = sum(r) / VOL
        v = math.sqrt(sum((q - m) ** 2 for q in r) / VOL)
        if not v > 0:
            continue
        inv[c] = 1 / v
        if len(x) > n:
            d = x[-1] / x[-n - 1] - 1
            sg[c] = 1 if d > 0 else -1 if d < 0 else 0
    tot = sum(inv.values())
    return {c: s * inv[c] / tot for c, s in sg.items()} if tot > 0 else {}


def new(ts):
    """ts: başlangıç gününün mum açılışı (ms). Kayıt 100'den başlar."""
    return {"v": 1, "since": ts, "last": ts, "eq": 100.0, "peak": 100.0, "dd": 0.0, "days": 0, "w": {}, "pay": {}, "h": [[ts, 100.0]]}


def advance(E, rows, fund, upto):
    """Kaydı E["last"]'tan sonraki her kapanmış güne sırayla ilerletir. rows: {coin: [(ts, kapanış)]}, fund: {coin: [(ts, oran)]}."""
    px = {c: dict(r) for c, r in rows.items()}

    def closes(t):  # t gününün kapanışı bilinen coinler; seride boşluk varsa boşluktan sonrası
        out = {}
        for c, p in px.items():
            x, q = [], t
            while q in p and len(x) <= max(LOOK) + 1:
                x.append(p[q])
                q -= DAY
            if x:
                out[c] = x[::-1]
        return out
    if not E["w"]:
        cl = closes(E["last"])
        E["w"] = {str(n): weights(cl, n) for n in LOOK}
        E["pay"] = {k: {} for k in E["w"]}  # henüz maliyeti yazılmamış geçiş: önceki günün ağırlığı
    t = E["last"] + DAY
    while t <= upto:
        tot, cl = 0.0, None
        for k, w in E["w"].items():
            old = E["pay"].get(k) or {}
            cost = sum(abs(w.get(c, 0) - old.get(c, 0)) for c in {*w, *old}) * COST
            g = 0.0
            for c, a in w.items():
                p = px.get(c) or {}
                if t in p and t - DAY in p:
                    g += a * (p[t] / p[t - DAY] - 1)
                g -= a * sum(f for ts, f in fund.get(c) or [] if t < ts <= t + DAY)
            tot += g - cost
        E["eq"] = E["eq"] * (1 + tot / len(E["w"]))
        E["peak"] = max(E["peak"], E["eq"])
        E["dd"] = max(E["dd"], 1 - E["eq"] / E["peak"])
        E["days"] += 1
        cl = closes(t)
        E["pay"], E["w"] = E["w"], {str(n): weights(cl, n) for n in LOOK}
        E["h"] = (E["h"] + [[t, round(E["eq"], 3)]])[-400:]
        E["last"] = t
        t += DAY
    return E


def closed_day(now=None):
    """Son kapanmış günün mum açılışı (ms)."""
    return (int((now or time.time()) - LATE) // 86400) * DAY - DAY


def _get(path):
    d = httpcache.get_json("https://www.okx.com" + path, timeout=10, headers={"User-Agent": "masal/1.0"})
    if d.get("code") != "0":
        raise RuntimeError(d.get("msg"))
    return d["data"]


def _load(last, upto):
    rows, fund, miss = {}, {}, []
    for c in COINS:
        try:
            i = f"{c}-USDT-SWAP"
            r = _get(f"/api/v5/market/candles?instId={i}&bar=1Dutc&limit=300")
            r = sorted((int(x[0]), float(x[4])) for x in r if x[8] == "1" and int(x[0]) <= upto)
            time.sleep(0.15)
            f = _get(f"/api/v5/public/funding-rate-history?instId={i}&limit=100")
            f = sorted((int(x["fundingTime"]), float(x.get("realizedRate") or x["fundingRate"])) for x in f)
            time.sleep(0.15)
            if not r or r[-1][0] != upto or (upto > last and (not f or f[0][0] > last + 2 * DAY)):
                raise RuntimeError("eksik gün")
            rows[c], fund[c] = r, f
        except Exception as e:
            miss.append(f"{c}: {str(e)[:60]}")
    if len(miss) > MISS:
        raise RuntimeError(f"{len(miss)} coin okunamadı ({miss[0]})")
    return rows, fund, miss


def _run(last, upto):
    try:
        _TH["res"] = (last, upto, *_load(last, upto))
    except Exception as e:
        print("Eğilim izleme: veri alınamadı, sonra yeniden denenir:", str(e)[:120])


def tick(state, now=None):
    """Her tur: günde bir kez arka planda veri okur, gelince kaydı ilerletir. Yalnız state["egl"]'e yazar."""
    now = now or time.time()
    E = state.get("egl") if isinstance(state.get("egl"), dict) else None
    res, _TH["res"] = _TH["res"], None
    if res:
        last, upto, rows, fund, miss = res
        if E is None:
            E = new(upto)
        if E["last"] in (last, upto):  # bu kayıt için okunmuş veri
            state["egl"] = advance(E, rows, fund, upto)
            state["egl"]["miss"] = [m.split(":")[0] for m in miss]
    day = closed_day(now)
    due = E is None or E["last"] < day or not E["w"]
    if due and now - _TH["try"] >= RETRY and (_TH["t"] is None or not _TH["t"].is_alive()):
        _TH["try"] = now
        _TH["t"] = threading.Thread(target=_run, args=(E["last"] if E else day, day), daemon=True)
        _TH["t"].start()


def public(state):
    """Herkese açık özet: yalnız kâğıt sonuç (para, bakiye, emir yok)."""
    E = state.get("egl")
    if not isinstance(E, dict):
        return None
    net = {}
    for w in E["w"].values():
        for c, a in w.items():
            net[c] = net.get(c, 0) + a / len(E["w"])
    top = sorted(net.items(), key=lambda x: -abs(x[1]))
    return {"since": E["since"], "last": E["last"], "days": E["days"], "ret": round(E["eq"] - 100, 2), "dd": round(E["dd"] * 100, 1),
            "up": [c for c, a in top if a > 0.005][:6], "dn": [c for c, a in top if a < -0.005][:6], "net": round(sum(net.values()) * 100),
            "h": [x[1] for x in E["h"][-120:]], "miss": E.get("miss") or []}
