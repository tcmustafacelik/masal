"""OKX hisse/fon vadelilerinin listelenmeden bugune 1 sa ve 15 dk kapanmis mumlari (herkese acik veri, anahtarsiz)."""
import gzip, json, os, sys, time, urllib.request
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)

def get(path, n=6):
    for i in range(n):
        try:
            r = urllib.request.Request("https://www.okx.com" + path, headers={"User-Agent": "masal/1.0"})
            d = json.load(urllib.request.urlopen(r, timeout=20))
            if d.get("code") == "0":
                return d["data"]
            err = d.get("msg")
        except Exception as e:
            err = e
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{path}: {err}")

ins = [x for x in get("/api/v5/public/instruments?instType=SWAP") if x.get("instCategory") == "3" and x["instId"].endswith("-USDT-SWAP")]
tk = {x["instId"]: x for x in get("/api/v5/market/tickers?instType=SWAP")}
meta, bad = [], []
for x in ins:
    i = x["instId"]; t = tk.get(i, {})
    meta.append({"id": i, "list": int(x.get("listTime") or 0), "state": x.get("state"), "lever": x.get("lever"), "ctVal": x.get("ctVal"),
                 "vol": float(t.get("volCcy24h") or 0) * float(t.get("last") or 0)})
meta.sort(key=lambda m: -m["vol"])

def hist(i, bar, since):
    out, after = {}, None
    while True:
        rows = get(f"/api/v5/market/history-candles?instId={i}&bar={bar}&limit=100" + (f"&after={after}" if after else ""))
        if not rows:
            break
        for r in rows:
            if r[8] == "1":
                out[int(r[0])] = [int(r[0])] + r[1:5] + [r[7]]   # ts, acilis, yuksek, dusuk, kapanis, USDT hacim
        after = rows[-1][0]
        if int(after) <= since:
            break
    return [out[k] for k in sorted(out)]

from concurrent.futures import ThreadPoolExecutor
import threading, calendar
_lk, _nx = threading.Lock(), [0.0]
_get = get
def get(path, n=6):   # butun is parcaciklari birlikte en cok ~8 istek/sn (OKX siniri 10/sn)
    with _lk:
        w = max(0.0, _nx[0] - time.time()); _nx[0] = max(_nx[0], time.time()) + 0.125
    time.sleep(w)
    return _get(path, n)

def day(s): return calendar.timegm(time.strptime(s, "%Y-%m-%d")) * 1000
V = {}
def one(a):
    m, bar = a; c = m["id"].split("-")[0]
    try:
        h = hist(m["id"], bar, m["list"])
    except Exception as e:
        bad.append([m["id"], bar, str(e)[:200]]); print("HATA", m["id"], bar, e, flush=True); return
    with gzip.open(f"{OUT}/{c}_{bar}.csv.gz", "wt") as f:
        f.writelines(",".join(map(str, r)) + "\n" for r in h)
    if bar == "1H":
        V[c] = [(r[0], float(r[5] or 0)) for r in h]
    print(m["id"], bar, len(h), flush=True)

with ThreadPoolExecutor(5) as ex:
    if sys.argv[2] == "1H":
        list(ex.map(one, [(m, "1H") for m in meta]))
        pick = set()
        for t0 in map(day, ("2026-04-01", "2026-06-28", "2026-09-23")):
            v = {c: sum(q for t, q in x if t0 - 14 * 86400000 <= t < t0) for c, x in V.items()}
            pick |= set(sorted((c for c in v if v[c] > 0), key=lambda c: -v[c])[:30])
        json.dump({"ts": int(time.time()), "meta": meta, "bad": bad, "pick": sorted(pick)}, open(f"{OUT}/meta.json", "w"))
    else:
        pick = set(json.load(open(f"{OUT}/meta.json"))["pick"])
        list(ex.map(one, [(m, "15m") for m in meta if m["id"].split("-")[0] in pick]))
        json.dump(bad, open(f"{OUT}/bad15.json", "w"))
