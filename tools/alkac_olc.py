"""Al-kaç adaylarının geçmiş ölçümü. Yalnız herkese açık OKX mumu okur; emir vermez, docs/data yazmaz.

Çalıştır: python3 tools/alkac_olc.py
Sonuç stdout'a yazılır. Karar mum kapanışında, giriş bir sonraki mumun açılışında; mum içinde önce zarar.
"""
import json
import time
import urllib.request

SPOT = ["BTC-USDT", "ETH-USDT", "SOL-USDT", "XRP-USDT", "DOGE-USDT"]
SWAP = [c + "-SWAP" for c in SPOT]
FEE_TR = 0.0025 + 0.0010   # OKX TR tek yön + kayma
FEE_GL = 0.0010 + 0.0005   # Global spot tek yön + kayma
FEE_LV = 0.0005 + 0.0005   # vadeli tek yön + kayma


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "masal-olc"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def candles(inst, bar, n):
    out, after = {}, None
    while len(out) < n:
        url = f"https://www.okx.com/api/v5/market/history-candles?instId={inst}&bar={bar}&limit=100"
        if after:
            url += "&after=" + after
        rows = get(url).get("data") or []
        if not rows:
            break
        for r in rows:
            if r[8] == "1":
                out[int(r[0])] = (int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5] or 0))
        after = rows[-1][0]
        time.sleep(0.12)
    return [out[t] for t in sorted(out)][-n:]


def sim_spot(rows, fee, tp, sl, hold, look, mode):
    """mode: mom = look mumun zirvesini hacimle kırınca al · dip = look mum ortalamasının %look altına inince al."""
    cash, pos, trades, eq, peak, dd = 1.0, None, [], [], 1.0, 0.0
    for i in range(look + 2, len(rows) - 1):
        o, h, l, c = rows[i][1], rows[i][2], rows[i][3], rows[i][4]
        if pos:
            pos["n"] += 1
            # mum içi: önce zarar, sonra kâr (temkinli)
            if l <= pos["sl"]:
                px = pos["sl"] * (1 - fee)
                cash = pos["qty"] * px
                trades.append(cash / pos["cost"] - 1)
                pos = None
            elif h >= pos["tp"]:
                px = pos["tp"] * (1 - fee)
                cash = pos["qty"] * px
                trades.append(cash / pos["cost"] - 1)
                pos = None
            elif pos["n"] >= hold:
                px = c * (1 - fee)
                cash = pos["qty"] * px
                trades.append(cash / pos["cost"] - 1)
                pos = None
        if pos is None and cash > 0:
            window = rows[i - look:i]
            vol = sum(x[5] for x in window) / look
            prev_hi = max(x[2] for x in window)
            sma = sum(x[4] for x in window) / look
            fire = (c > prev_hi and rows[i][5] > 1.4 * vol) if mode == "mom" else (c < sma * (1 - look / 1000) and rows[i][5] > 0.8 * vol)
            if fire:
                entry = rows[i + 1][1] * (1 + fee)  # sonraki açılış
                qty = cash / entry
                pos = {"qty": qty, "cost": cash, "tp": entry * (1 + tp), "sl": entry * (1 - sl), "n": 0}
                cash = 0.0
        mark = cash if pos is None else pos["qty"] * c
        peak = max(peak, mark)
        dd = max(dd, 1 - mark / peak if peak else 0)
        eq.append(mark)
    if pos:
        cash = pos["qty"] * rows[-1][4] * (1 - fee)
        trades.append(cash / pos["cost"] - 1)
    wins = sum(1 for t in trades if t > 0)
    return {"pct": round((cash - 1) * 100, 2), "n": len(trades), "win": round(100 * wins / len(trades), 1) if trades else 0,
            "dd": round(dd * 100, 1)}


def sim_lev(rows, fee, tp, sl, hold, brk, lev=3):
    """Saatlik kırılım: brk mum zirvesi/dibi. Uzun ve kısa. Kaldıraç lev, teminatın tamamı değil %30'u."""
    eq, pos, trades, peak, dd = 1.0, None, [], 1.0, 0.0
    for i in range(brk + 2, len(rows) - 1):
        h, l, c = rows[i][2], rows[i][3], rows[i][4]
        if pos:
            pos["n"] += 1
            side = pos["side"]
            hit_sl = l <= pos["sl"] if side > 0 else h >= pos["sl"]
            hit_tp = h >= pos["tp"] if side > 0 else l <= pos["tp"]
            px = None
            if hit_sl:
                px = pos["sl"]
            elif hit_tp:
                px = pos["tp"]
            elif pos["n"] >= hold:
                px = c
            if px is not None:
                ret = side * (px / pos["entry"] - 1) * lev - 2 * fee * lev
                eq *= 1 + 0.30 * ret
                trades.append(ret)
                pos = None
        if pos is None:
            hi = max(x[2] for x in rows[i - brk:i])
            lo = min(x[3] for x in rows[i - brk:i])
            side = 1 if c > hi else -1 if c < lo else 0
            if side:
                entry = rows[i + 1][1]
                pos = {"side": side, "entry": entry, "n": 0,
                       "tp": entry * (1 + side * tp), "sl": entry * (1 - side * sl)}
        peak = max(peak, eq)
        dd = max(dd, 1 - eq / peak)
    wins = sum(1 for t in trades if t > 0)
    return {"pct": round((eq - 1) * 100, 2), "n": len(trades), "win": round(100 * wins / len(trades), 1) if trades else 0,
            "dd": round(dd * 100, 1)}


def half(rows):
    m = len(rows) // 2
    return rows[:m], rows[m:]


def show(name, r):
    print(f"{name:42} {r['pct']:+7.2f}%  işlem {r['n']:4}  kazanma %{r['win']:5.1f}  düşüş %{r['dd']}")


def main():
    print("indiriliyor…")
    spot = {i: candles(i, "15m", 90 * 96) for i in SPOT}
    swap = {i: candles(i, "1H", 90 * 24) for i in SWAP}
    print("mum", {k: len(v) for k, v in spot.items()}, {k: len(v) for k, v in swap.items()})

    spot_rules = [
        ("mom tp1.8 sl1.4 hold8", dict(tp=0.018, sl=0.014, hold=8, look=16, mode="mom")),
        ("mom tp2.5 sl1.8 hold16", dict(tp=0.025, sl=0.018, hold=16, look=16, mode="mom")),
        ("mom tp3.5 sl2.5 hold24", dict(tp=0.035, sl=0.025, hold=24, look=20, mode="mom")),
        ("dip tp1.8 sl1.6 hold12", dict(tp=0.018, sl=0.016, hold=12, look=20, mode="dip")),
        ("dip tp3.5 sl8 hold48", dict(tp=0.035, sl=0.080, hold=48, look=20, mode="dip")),
    ]
    for fee, tag in ((FEE_TR, "TR"), (FEE_GL, "GL")):
        print(f"\n== Spot {tag} 90 gün, 5 coin ortalaması ==")
        for name, kw in spot_rules:
            parts = [sim_spot(spot[i], fee, **kw) for i in SPOT]
            avg = {k: round(sum(p[k] for p in parts) / len(parts), 2) for k in parts[0]}
            # iki yarı: ilk/son 45 gün, coin ortalaması
            h1 = [sim_spot(half(spot[i])[0], fee, **kw)["pct"] for i in SPOT]
            h2 = [sim_spot(half(spot[i])[1], fee, **kw)["pct"] for i in SPOT]
            avg["h1"], avg["h2"] = round(sum(h1) / len(h1), 2), round(sum(h2) / len(h2), 2)
            show(f"{tag} {name} yarı {avg['h1']}/{avg['h2']}", avg)

    lev_rules = [
        ("cekirdek benzer brk36 tp4% sl2.5% hold48", dict(tp=0.040, sl=0.025, hold=48, brk=36)),
        ("alkac brk8 tp1.6% sl1.2% hold8", dict(tp=0.016, sl=0.012, hold=8, brk=8)),
        ("alkac brk12 tp2.2% sl1.6% hold12", dict(tp=0.022, sl=0.016, hold=12, brk=12)),
        ("alkac brk6 tp1.2% sl1.0% hold6", dict(tp=0.012, sl=0.010, hold=6, brk=6)),
        ("orta brk20 tp3% sl2% hold24", dict(tp=0.030, sl=0.020, hold=24, brk=20)),
    ]
    print("\n== Vadeli 90 gün 1sa, 3x, 5 coin ortalaması ==")
    for name, kw in lev_rules:
        parts = [sim_lev(swap[i], FEE_LV, **kw) for i in SWAP]
        avg = {k: round(sum(p[k] for p in parts) / len(parts), 2) for k in parts[0]}
        h1 = [sim_lev(half(swap[i])[0], FEE_LV, **kw)["pct"] for i in SWAP]
        h2 = [sim_lev(half(swap[i])[1], FEE_LV, **kw)["pct"] for i in SWAP]
        show(f"{name} yarı {round(sum(h1)/len(h1),2)}/{round(sum(h2)/len(h2),2)}", avg)


if __name__ == "__main__":
    main()
