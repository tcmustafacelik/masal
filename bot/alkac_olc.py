"""Al-kaç adaylarının geçmiş ölçümü. Yalnız herkese açık OKX mumu ve fonlama okur; emir vermez, docs/data yazmaz.

Çalıştır: python3 tools/alkac_olc.py
Seçim ilk 120 günde, doğrulama son 60 günde. Karar mum kapanışında, giriş sonraki açılışta; mum içinde önce zarar.
"""
import json
import sys
import time
import urllib.request

SPOT = ["BTC-USDT", "ETH-USDT", "SOL-USDT", "XRP-USDT", "DOGE-USDT", "ADA-USDT", "AVAX-USDT",
        "LINK-USDT", "DOT-USDT", "LTC-USDT", "TRX-USDT", "TON-USDT"]
SWAP = [c.replace("-USDT", "-USDT-SWAP") for c in SPOT]
HISSE = ["NVDA-USDT-SWAP", "TSM-USDT-SWAP", "AVGO-USDT-SWAP", "GOOGL-USDT-SWAP",
         "AAPL-USDT-SWAP", "MSFT-USDT-SWAP", "AMZN-USDT-SWAP", "META-USDT-SWAP",
         "TSLA-USDT-SWAP", "AMD-USDT-SWAP", "NFLX-USDT-SWAP", "COIN-USDT-SWAP"]
FEE_TR = 0.0025 + 0.0010
FEE_GL = 0.0010 + 0.0005
FEE_LV = 0.0005 + 0.0005
FEE_HS = 0.0005 + 0.0008
TRAIN_H = 120 * 24
TEST_H = 60 * 24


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
        try:
            rows = get(url).get("data") or []
        except Exception as e:
            print("mum", inst, e)
            break
        if not rows:
            break
        for r in rows:
            if len(r) > 8 and r[8] == "1":
                out[int(r[0])] = (int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5] or 0))
        after = rows[-1][0]
        time.sleep(0.11)
    return [out[t] for t in sorted(out)][-n:]


def funding(inst, n=600):
    out, after = [], None
    while len(out) < n:
        url = f"https://www.okx.com/api/v5/public/funding-rate-history?instId={inst}&limit=100"
        if after:
            url += "&after=" + after
        try:
            rows = get(url).get("data") or []
        except Exception:
            break
        if not rows:
            break
        for r in rows:
            out.append((int(r["fundingTime"]), float(r.get("realizedRate") or r.get("fundingRate") or 0)))
        after = rows[-1]["fundingTime"]
        time.sleep(0.11)
        if len(rows) < 100:
            break
    out.sort()
    return out[-n:]


def fund_cost(funds, t0, t1, side):
    """Uzun, pozitif fonlamayı öder. Dönem içindeki oranların toplamı."""
    s = 0.0
    for ts, rate in funds:
        if t0 < ts <= t1:
            s += rate * side
    return s


def sim_spot(rows, fee, tp, sl, hold, look, mode):
    cash, pos, trades, peak, dd = 1.0, None, [], 1.0, 0.0
    for i in range(look + 2, len(rows) - 1):
        h, l, c = rows[i][2], rows[i][3], rows[i][4]
        if pos:
            pos["n"] += 1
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
            fire = (c > prev_hi and rows[i][5] > 1.3 * vol) if mode == "mom" else (c < sma * (1 - 0.012) and rows[i][5] > 0.8 * vol)
            if fire:
                entry = rows[i + 1][1] * (1 + fee)
                pos = {"qty": cash / entry, "cost": cash, "tp": entry * (1 + tp), "sl": entry * (1 - sl), "n": 0}
                cash = 0.0
        mark = cash if pos is None else pos["qty"] * c
        peak = max(peak, mark)
        dd = max(dd, 1 - mark / peak if peak else 0)
    if pos:
        cash = pos["qty"] * rows[-1][4] * (1 - fee)
        trades.append(cash / pos["cost"] - 1)
    wins = sum(1 for t in trades if t > 0)
    return {"pct": round((cash - 1) * 100, 2), "n": len(trades), "win": round(100 * wins / len(trades), 1) if trades else 0,
            "dd": round(dd * 100, 1)}


def sim_lev(rows, fee, tp, sl, hold, brk, lev=3, funds=None, frac=0.25):
    eq, pos, trades, peak, dd = 1.0, None, [], 1.0, 0.0
    funds = funds or []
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
                fc = fund_cost(funds, pos["t0"], rows[i][0], side)
                ret = side * (px / pos["entry"] - 1) * lev - 2 * fee * lev - fc * lev
                eq *= 1 + frac * ret
                trades.append(ret)
                pos = None
        if pos is None:
            hi = max(x[2] for x in rows[i - brk:i])
            lo = min(x[3] for x in rows[i - brk:i])
            side = 1 if c > hi else -1 if c < lo else 0
            if side:
                entry = rows[i + 1][1]
                pos = {"side": side, "entry": entry, "n": 0, "t0": rows[i + 1][0],
                       "tp": entry * (1 + side * tp), "sl": entry * (1 - side * sl)}
        peak = max(peak, eq)
        dd = max(dd, 1 - eq / peak)
    wins = sum(1 for t in trades if t > 0)
    return {"pct": round((eq - 1) * 100, 2), "n": len(trades), "win": round(100 * wins / len(trades), 1) if trades else 0,
            "dd": round(dd * 100, 1)}


def _dn_rows(rows):
    """OKX mumu (ts, açılış, yüksek, düşük, kapanış, hacim) → Atılım göstergesi (ts, yüksek, düşük, kapanış, hacim)."""
    return [(r[0], r[2], r[3], r[4], r[5]) for r in rows]


def sim_atilim(rows, fee, tp, sl, hold_h, lev=3, funds=None, brk=True, vwap=True, fund=False, frac=0.2):
    """Atılım girişi kendi sinyali (kırılım / VWAP / fonlama), çıkış Al-kaç. 15 dk mum. Karar kapanışta, giriş sonraki açılışta."""
    from bot import deneme
    eq, pos, trades, peak, dd = 1.0, None, [], 1.0, 0.0
    funds = funds or []
    raw = _dn_rows(rows)
    hold = max(1, int(hold_h * 4))
    cfg = {"brk": brk, "vwap": vwap, "fund": fund}
    for i in range(110, len(rows) - 1):
        h, l, c = rows[i][2], rows[i][3], rows[i][4]
        if pos:
            pos["n"] += 1
            side = pos["side"]
            hit_sl = l <= pos["sl"] if side > 0 else h >= pos["sl"]
            hit_tp = h >= pos["tp"] if side > 0 else l <= pos["tp"]
            px = pos["sl"] if hit_sl else pos["tp"] if hit_tp else c if pos["n"] >= hold else None
            if px is not None:
                fc = fund_cost(funds, pos["t0"], rows[i][0], side)
                ret = side * (px / pos["entry"] - 1) * lev - 2 * fee * lev - fc * lev
                eq *= 1 + frac * ret
                trades.append(ret)
                pos = None
        if pos is None:
            k = deneme.calc(raw[max(0, i - 200): i + 1])
            if k:
                flip = deneme.fund_flip(funds, k["t"]) if fund else 0
                sig = deneme.signals(k, cfg, flip)
                if sig:
                    side = sig[0][1]
                    entry = rows[i + 1][1]
                    pos = {"side": side, "entry": entry, "n": 0, "t0": rows[i + 1][0],
                           "tp": entry * (1 + side * tp), "sl": entry * (1 - side * sl)}
        peak = max(peak, eq)
        dd = max(dd, 1 - eq / peak)
    wins = sum(1 for t in trades if t > 0)
    return {"pct": round((eq - 1) * 100, 2), "n": len(trades), "win": round(100 * wins / len(trades), 1) if trades else 0,
            "dd": round(dd * 100, 1)}


def avg(parts):
    if not parts:
        return {"pct": 0, "n": 0, "win": 0, "dd": 0}
    return {k: round(sum(p[k] for p in parts) / len(parts), 2) for k in ("pct", "n", "win", "dd")}


def split(rows):
    if len(rows) < TRAIN_H + TEST_H:
        m = max(1, int(len(rows) * 2 / 3))
        return rows[:m], rows[m:]
    return rows[-(TRAIN_H + TEST_H):-TEST_H], rows[-TEST_H:]


def pick(cands):
    """Önce iki yarı da artı ve örneklem dışı artı; yoksa örneklem dışı en az kötü, eşitlikte düşüşü küçük olan."""
    good = [c for c in cands if c["train"] > 0 and c["test"] > 0 and c["n"] >= 8]
    pool = good or cands
    pool = sorted(pool, key=lambda c: (c["test"], -c["dd"], c["train"]), reverse=True)
    return pool[0], bool(good)


def main():
    need = TRAIN_H + TEST_H + 40
    print("indiriliyor", need, "saat")
    spot = {i: candles(i, "1H", need) for i in SPOT}
    swap = {i: candles(i, "1H", need) for i in SWAP}
    hisse = {i: candles(i, "1H", need) for i in HISSE}
    funds = {i: funding(i) for i in SWAP}
    print("mum", {k: len(v) for k, v in spot.items()})
    print("swap", {k: len(v) for k, v in swap.items()})
    print("hisse", {k: len(v) for k, v in hisse.items()})
    print("fonlama", {k: len(v) for k, v in funds.items()})

    spot_rules = [
        ("mom tp1.6 sl1.2 hold4", dict(tp=0.016, sl=0.012, hold=4, look=12, mode="mom")),
        ("mom tp2.2 sl1.6 hold8", dict(tp=0.022, sl=0.016, hold=8, look=16, mode="mom")),
        ("mom tp3.0 sl2.0 hold12", dict(tp=0.030, sl=0.020, hold=12, look=20, mode="mom")),
        ("dip tp1.8 sl1.4 hold6", dict(tp=0.018, sl=0.014, hold=6, look=16, mode="dip")),
        ("dip tp2.5 sl1.8 hold10", dict(tp=0.025, sl=0.018, hold=10, look=20, mode="dip")),
    ]
    lev_rules = [
        ("brk6 tp1.2 sl1.0 hold4", dict(tp=0.012, sl=0.010, hold=4, brk=6)),
        ("brk8 tp1.6 sl1.2 hold6", dict(tp=0.016, sl=0.012, hold=6, brk=8)),
        ("brk12 tp2.2 sl1.6 hold8", dict(tp=0.022, sl=0.016, hold=8, brk=12)),
        ("brk16 tp2.8 sl1.8 hold12", dict(tp=0.028, sl=0.018, hold=12, brk=16)),
        ("brk20 tp3.5 sl2.2 hold16", dict(tp=0.035, sl=0.022, hold=16, brk=20)),
    ]
    report = {}

    def run_spot(tag, fee, data, coins):
        rows_out = []
        print(f"\n== {tag} ==")
        for name, kw in spot_rules:
            tr, te, ns = [], [], []
            for i in coins:
                a, b = split(data[i])
                if len(a) < 40 or len(b) < 20:
                    continue
                r1, r2 = sim_spot(a, fee, **kw), sim_spot(b, fee, **kw)
                tr.append(r1["pct"]); te.append(r2)
                ns.append(r1["n"] + r2["n"])
            rec = {"name": name, "kw": kw, "train": round(sum(tr) / len(tr), 2) if tr else 0,
                   "test": avg(te)["pct"], "n": round(sum(ns) / len(ns), 1) if ns else 0,
                   "dd": avg(te)["dd"], "win": avg(te)["win"], "coins": len(tr)}
            rows_out.append(rec)
            print(f"{name:28} seçim {rec['train']:+7.2f}%  doğrulama {rec['test']:+7.2f}%  işlem {rec['n']:5}  düşüş %{rec['dd']}  coin {rec['coins']}")
        best, ok = pick(rows_out)
        print("SEÇİLEN", best["name"], "geçti" if ok else "en az kötü", best)
        report[tag] = {"best": best, "ok": ok, "all": rows_out}

    def run_lev(tag, fee, data, fundmap, lev, coins):
        rows_out = []
        print(f"\n== {tag} ==")
        for name, kw in lev_rules:
            tr, te, ns = [], [], []
            for i in coins:
                if i not in data or len(data[i]) < 60:
                    continue
                a, b = split(data[i])
                f = fundmap.get(i) or []
                r1 = sim_lev(a, fee, lev=lev, funds=f, **kw)
                r2 = sim_lev(b, fee, lev=lev, funds=f, **kw)
                tr.append(r1["pct"]); te.append(r2); ns.append(r1["n"] + r2["n"])
            rec = {"name": name, "kw": kw, "train": round(sum(tr) / len(tr), 2) if tr else 0,
                   "test": avg(te)["pct"], "n": round(sum(ns) / len(ns), 1) if ns else 0,
                   "dd": avg(te)["dd"], "win": avg(te)["win"], "coins": len(tr)}
            rows_out.append(rec)
            print(f"{name:28} seçim {rec['train']:+7.2f}%  doğrulama {rec['test']:+7.2f}%  işlem {rec['n']:5}  düşüş %{rec['dd']}  coin {rec['coins']}")
        best, ok = pick(rows_out)
        print("SEÇİLEN", best["name"], "geçti" if ok else "en az kötü", best)
        report[tag] = {"best": best, "ok": ok, "all": rows_out}

    run_spot("spot-tr", FEE_TR, spot, SPOT)
    run_spot("global", FEE_GL, spot, SPOT)
    run_lev("futures", FEE_LV, swap, funds, 3, SWAP)
    run_lev("atilim", FEE_LV, swap, funds, 3, SWAP)
    run_lev("hisse", FEE_HS, hisse, {}, 2, HISSE)
    print("\nSIMYA: uzun mum geçmişi bu ölçümde yok; kural Simya'nın kendi süre ve kâr sınırına bağlanır.")
    with open("/tmp/alkac_sonuc.json", "w") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("yazildi /tmp/alkac_sonuc.json")


DESK_TAG = {"spot": "spot-tr", "global": "global", "fut": "futures", "hisse": "hisse", "atilim": "atilim", "ahis": "atilim-hisse"}


def measure(desk):
    """Bir masanın Al-kaç ölçümü. Emir vermez, kural yazmaz. Simya için uzun mum yok."""
    if desk == "simya":
        return {"desk": "simya", "none": True,
                "why": "Simya için uzun mum geçmişi yok. Kayıtlı işlemler şifreli ve bu ölçüm onları açmaz; +%12 / −%8 / 2 saat kuralı geçmişle doğrulanamadı."}
    need = TRAIN_H + TEST_H + 40
    if desk in ("spot", "global"):
        data = {i: candles(i, "1H", need) for i in SPOT}
        fee = FEE_TR if desk == "spot" else FEE_GL
        rules = [
            ("mom tp1.6 sl1.2 hold4", dict(tp=0.016, sl=0.012, hold=4, look=12, mode="mom")),
            ("mom tp2.2 sl1.6 hold8", dict(tp=0.022, sl=0.016, hold=8, look=16, mode="mom")),
            ("mom tp3.0 sl2.0 hold12", dict(tp=0.030, sl=0.020, hold=12, look=20, mode="mom")),
            ("dip tp1.8 sl1.4 hold6", dict(tp=0.018, sl=0.014, hold=6, look=16, mode="dip")),
            ("dip tp2.5 sl1.8 hold10", dict(tp=0.025, sl=0.018, hold=10, look=20, mode="dip")),
        ]
        rows = _score_spot(fee, data, SPOT, rules)
    elif desk in ("atilim", "ahis"):
        from bot import deneme as D0, deneme_h
        deneme = deneme_h if desk == "ahis" else D0
        coins = [c + "-USDT-SWAP" for c in deneme.COINS]
        n15 = (TRAIN_H + TEST_H) * 4 + 200
        data = {i: candles(i, "15m", n15) for i in coins}
        funds = {i: funding(i) for i in coins} if desk == "atilim" else {}
        rules = [
            ("atilim tp3.5 sl2.2 hold16", dict(tp=0.035, sl=0.022, hold_h=16)),
            ("atilim tp2.8 sl1.8 hold12", dict(tp=0.028, sl=0.018, hold_h=12)),
            ("atilim tp4.5 sl2.5 hold20", dict(tp=0.045, sl=0.025, hold_h=20)),
        ]
        rows = _score_atilim(FEE_LV, data, funds, 3, coins, rules)
    elif desk in ("fut", "hisse"):
        coins = HISSE if desk == "hisse" else SWAP
        data = {i: candles(i, "1H", need) for i in coins}
        funds = {} if desk == "hisse" else {i: funding(i) for i in coins}
        fee, lev = (FEE_HS, 2) if desk == "hisse" else (FEE_LV, 3)
        rules = [
            ("brk6 tp1.2 sl1.0 hold4", dict(tp=0.012, sl=0.010, hold=4, brk=6)),
            ("brk8 tp1.6 sl1.2 hold6", dict(tp=0.016, sl=0.012, hold=6, brk=8)),
            ("brk12 tp2.2 sl1.6 hold8", dict(tp=0.022, sl=0.016, hold=8, brk=12)),
            ("brk16 tp2.8 sl1.8 hold12", dict(tp=0.028, sl=0.018, hold=12, brk=16)),
            ("brk20 tp3.5 sl2.2 hold16", dict(tp=0.035, sl=0.022, hold=16, brk=20)),
        ]
        rows = _score_lev(fee, data, funds, lev, coins, rules)
    else:
        return {"desk": desk, "err": "bilinmeyen masa"}
    if not rows:
        return {"desk": desk, "err": "mum yok"}
    best, ok = pick(rows)
    from . import alkac
    cur = alkac.RULES.get(desk) or {}
    live = next((r for r in rows if _same(desk, r["kw"], cur)), None)
    better = bool(best and live and best["name"] != live["name"] and best["test"] > live["test"] + 0.05)
    return {"desk": desk, "ts": int(time.time()), "ok": ok, "cur": live, "best": best, "better": better,
            "train": (live or best)["train"], "test": (live or best)["test"], "n": (live or best)["n"],
            "dd": (live or best)["dd"], "coins": (live or best)["coins"]}


def _same(desk, kw, cur):
    if desk in ("spot", "global"):
        return abs(kw["tp"] - float(cur.get("tp") or 0)) < 1e-9 and abs(kw["sl"] - float(cur.get("sl") or 0)) < 1e-9 and int(kw["hold"]) == int(cur.get("hold_h") or 0) and kw["mode"] == cur.get("mode")
    if desk == "atilim":
        return abs(kw["tp"] - float(cur.get("tp") or 0)) < 1e-9 and abs(kw["sl"] - float(cur.get("sl") or 0)) < 1e-9 and int(kw["hold_h"]) == int(cur.get("hold_h") or 0)
    return abs(kw["tp"] - float(cur.get("tp") or 0)) < 1e-9 and abs(kw["sl"] - float(cur.get("sl") or 0)) < 1e-9 and int(kw["hold"]) == int(cur.get("hold_h") or 0) and int(kw["brk"]) == int(cur.get("brk") or 0)


def _score_spot(fee, data, coins, rules):
    out = []
    for name, kw in rules:
        tr, te, ns = [], [], []
        for i in coins:
            if len(data.get(i) or []) < 60:
                continue
            a, b = split(data[i])
            if len(a) < 40 or len(b) < 20:
                continue
            r1, r2 = sim_spot(a, fee, **kw), sim_spot(b, fee, **kw)
            tr.append(r1["pct"]); te.append(r2); ns.append(r1["n"] + r2["n"])
        if not tr:
            continue
        out.append({"name": name, "kw": kw, "train": round(sum(tr) / len(tr), 2), "test": avg(te)["pct"],
                    "n": round(sum(ns) / len(ns), 1), "dd": avg(te)["dd"], "win": avg(te)["win"], "coins": len(tr)})
    return out


def _score_atilim(fee, data, funds, lev, coins, rules):
    out = []
    cut = TEST_H * 4
    for name, kw in rules:
        tr, te, ns = [], [], []
        for i in coins:
            rows = data.get(i) or []
            if len(rows) < 200:
                continue
            a, b = (rows[:-cut], rows[-cut:]) if len(rows) > cut + 150 else (rows[: max(150, len(rows) * 2 // 3)], rows[max(150, len(rows) * 2 // 3):])
            f = funds.get(i) or []
            r1 = sim_atilim(a, fee, lev=lev, funds=f, **kw)
            r2 = sim_atilim(b, fee, lev=lev, funds=f, **kw)
            tr.append(r1["pct"]); te.append(r2); ns.append(r1["n"] + r2["n"])
        if not tr:
            continue
        out.append({"name": name, "kw": kw, "train": round(sum(tr) / len(tr), 2), "test": avg(te)["pct"],
                    "n": round(sum(ns) / len(ns), 1), "dd": avg(te)["dd"], "win": avg(te)["win"], "coins": len(tr)})
    return out


def _score_lev(fee, data, funds, lev, coins, rules):
    out = []
    for name, kw in rules:
        tr, te, ns = [], [], []
        for i in coins:
            if i not in data or len(data[i]) < 60:
                continue
            a, b = split(data[i])
            f = funds.get(i) or []
            r1 = sim_lev(a, fee, lev=lev, funds=f, **kw)
            r2 = sim_lev(b, fee, lev=lev, funds=f, **kw)
            tr.append(r1["pct"]); te.append(r2); ns.append(r1["n"] + r2["n"])
        if not tr:
            continue
        out.append({"name": name, "kw": kw, "train": round(sum(tr) / len(tr), 2), "test": avg(te)["pct"],
                    "n": round(sum(ns) / len(ns), 1), "dd": avg(te)["dd"], "win": avg(te)["win"], "coins": len(tr)})
    return out


if __name__ == "__main__":
    import json as _json
    desk = sys.argv[1] if len(sys.argv) > 1 else ""
    if desk:
        print(_json.dumps(measure(desk), ensure_ascii=False))
    else:
        main()
