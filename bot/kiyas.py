""""Hiç dokunmasaydım" karşılaştırması (yalnız sayım; hiçbir masa buradan karar almaz, emir vermez).

Masalardaki para (Spot, Global, Futures + Hisse, Simya, Atılım) kaydın başladığı günden beri USDT'de ya da BTC'de dursaydı
ne olurdu? USDT'de sonuç tanım gereği 0'dır. BTC için sanal bir kutu tutulur: başlangıçta masalardaki para kadar; her adımda
BTC'nin değişimiyle çarpılır, masalara giren / çıkan para o an eklenir / düşülür.

Giren-çıkan para ayrıca okunmaz: masanın değerindeki değişimden o andaki kâr/zarar değişimi çıkarılınca kalan, para
hareketidir. Bir okuma eksik gelirse sonraki okumada tersi yazılır, sonuç bozulmaz. Bir masanın verisi hiç yoksa o adım
atlanır (eski noktadan sürer). Simya'nın boştaki SOL'unun fiyat değişimi Masal'ın sonucuna sayılır (para o masada SOL durur).
Spot'un lirası dolara karşı değer yitirirse
o kayıp da Masal'ın sonucuna yazılır (para USDT'de dursaydı olmayacaktı). Spot USDT paritesindeyse boştaki para zaten
USDT'dir: kur farkı yalnız eldeki coinlerin lira değerine uygulanır.

Kayıt: state["kiyas"] (run.SEALED) {t0, cap, net, btc, flow, last}; tutarlar USDT."""
import math
import time

GAP = 60        # sn: en sık bu aralıkla ilerler


def _n(v):
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("sayı değil")
    return v


def _sum(rows):
    return sum(_n(p.get("pnl") or 0) for p in rows or [])


def desks(o):
    """Özetin gerçek hesap parçalarından {masa: [değer, net k/z]} (Spot TL, diğerleri USDT). Eksikse None."""
    P, S = o.get("pnl"), o.get("spot")
    if not isinstance(P, dict) or not isinstance(S, dict):
        return None
    led = lambda *ks: sum(_n((P.get(k) or {}).get("pnl") or 0) for k in ks)
    out = {"spot": [_n(S.get("equity") or 0), led("spot", "trend_tr") + _sum(S.get("positions"))]}
    G, F, M, D = o.get("gspotr"), o.get("levr"), o.get("memer"), o.get("denr")
    if isinstance(G, dict):
        out["global"] = [_n(G.get("equity") or 0), led("global", "trend_gl") + _sum(G.get("positions"))]
    if isinstance(F, dict):
        out["fut"] = [_n(F.get("equity") or 0), led("fut", "hisse") + _sum(F.get("positions"))]
    if isinstance(M, dict):
        pl = sum(0.0 if p.get("np") else _n(p.get("val") or 0) - _n(p.get("cost") or 0) for p in M.get("positions") or [])
        out["simya"] = [_n(M.get("value") or 0), led("simya") + pl]
    if isinstance(D, dict):
        out["atilim"] = [_n(D.get("equity") or 0), _n(D.get("total") or 0) + _n(D.get("upl") or 0)]
    H = o.get("denh")
    if isinstance(H, dict):
        out["ahis"] = [_n(H.get("equity") or 0), _n(H.get("total") or 0) + _n(H.get("upl") or 0)]
    return out


def update(state, o, rate, btc, now=None):
    """Bir adım. o: {spot, gspotr, levr, memer, denr, pnl} · rate: USDT/TL · btc: BTC fiyatı. Dönen: public() ya da None."""
    K = state.get("kiyas") if isinstance(state.get("kiyas"), dict) else None
    try:
        now = now or time.time()
        rate, btc = _n(rate or 0), _n(btc or 0)
        cur = desks(o)
        if not cur or rate <= 0 or btc <= 0:
            return public(state)
        M = o.get("memer") if isinstance(o.get("memer"), dict) else {}
        sol, spx = _n(M.get("sol") or 0), _n(M.get("solpx") or 0)
        sp = o.get("spot") or {}
        # kur farkının uygulanacağı lira tutarı
        fx = cur["spot"][0] if o.get("quote", "TRY") == "TRY" else sum(_n(p.get("cost") or 0) + _n(p.get("pnl") or 0) for p in sp.get("positions") or [])
        last = {"t": int(now), "fx": fx, "btc": btc, "rate": rate, "d": cur, "sol": sol, "spx": spx}
        usd = lambda k, v: v / rate if k == "spot" else v
        if not K or not isinstance(K.get("last"), dict):
            cap = sum(usd(k, v[0]) for k, v in cur.items())
            if cap < 1:
                return None
            state["kiyas"] = {"t0": int(now), "cap": round(cap, 4), "net": 0.0, "btc": round(cap, 6), "flow": 0.0, "last": last}
            return public(state)
        L = K["last"]
        gone = [k for k in L["d"] if k not in cur]
        if now - L["t"] < GAP or (gone and now - L["t"] < 86400):
            return public(state)    # çok erken ya da bir masanın verisi bu tur yok (bir gün boyunca hiç gelmezse masa kalkmış sayılır)
        r0 = L.get("rate") or rate
        usd0 = lambda k, v: v / r0 if k == "spot" else v
        net, flow = 0.0, -sum(usd0(k, L["d"][k][0]) for k in gone)
        for k, (eq, pl) in cur.items():
            e0, p0 = L["d"].get(k) or [0.0, pl]     # yeni açılan masa: bütün parası giriş sayılır
            dn = usd(k, pl - p0)
            if k == "spot":     # liranın dolar karşısındaki değişimi
                dn += (L.get("fx") or 0) * (1 / rate - 1 / r0)
            if k == "simya" and spx > 0 and L.get("spx"):
                dn += (L.get("sol") or 0) * (spx - L["spx"])
            net += dn
            flow += usd(k, eq) - usd0(k, e0) - dn
        K.update(net=round(K["net"] + net, 6), flow=round(K["flow"] + flow, 6),
                 btc=round(K["btc"] * btc / L["btc"] + flow, 6), last=last)
        return public(state)
    except (TypeError, ValueError, KeyError, ZeroDivisionError) as e:
        print("Karşılaştırma yazılamadı:", str(e)[:80])
        return public(state)


def public(state):
    K = state.get("kiyas")
    if not isinstance(K, dict) or not isinstance(K.get("last"), dict):
        return None
    return {"t0": K["t0"] * 1000, "cap": round(K["cap"] + K["flow"], 2), "net": round(K["net"], 2),
            "btc": round(K["btc"] - K["cap"] - K["flow"], 2)}
