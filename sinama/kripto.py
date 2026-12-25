"""OKX kripto vadelilerinin kapanmis 15 dk mumlari ve fonlama gecmisi (herkese acik veri, anahtarsiz). python3 kripto.py CIKTI fon|mum"""
import calendar, csv, gzip, io, json, os, sys, threading, time, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
OUT, NE = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
C = "BTC ETH SOL HYPE XRP ZEC DOGE PEPE BNB ADA LINK SUI AVAX LTC DOT WIF BCH TRX".split()
T0 = calendar.timegm((2025, 6, 25, 0, 0, 0)) * 1000; T1 = calendar.timegm((2026, 12, 25, 0, 0, 0)) * 1000
_lk, _nx = threading.Lock(), [0.0]

def raw(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "masal/1.0"}), timeout=30).read()

def get(path, n=6, hiz=0.11):
    err = None
    for i in range(n):
        with _lk:
            w = max(0.0, _nx[0] - time.time()); _nx[0] = max(_nx[0], time.time()) + hiz
        time.sleep(w)
        try:
            d = json.loads(raw("https://www.okx.com" + path))
            if d.get("code") == "0":
                return d["data"]
            err = d.get("msg")
        except Exception as e:
            err = e
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{path}: {err}")

def yaz(ad, rows):
    with gzip.open(f"{OUT}/{ad}.csv.gz", "wt") as f:
        f.writelines(",".join(map(str, r)) + "\n" for r in rows)

ins = get("/api/v5/public/instruments?instType=SWAP")
PET = [x["instId"] for x in ins if x["instId"].split("-")[0] in ("CL", "WTI", "XTI", "OIL", "USOIL", "BRENT", "XBR", "BZ") and x["instId"].endswith("-USDT-SWAP")]
var = {x["instId"]: x for x in ins}
IDS = [f"{c}-USDT-SWAP" for c in C if f"{c}-USDT-SWAP" in var] + PET

def fon(i):
    o, after = {}, None                                   # 1) uc nokta (son aylar)
    while True:
        r = get(f"/api/v5/public/funding-rate-history?instId={i}&limit=100" + (f"&after={after}" if after else ""), hiz=0.25)
        if not r: break
        for x in r: o[int(x["fundingTime"])] = float(x.get("realizedRate") or x["fundingRate"])
        after = r[-1]["fundingTime"]
        if int(after) <= T0: break
    return o

def arsiv(log):
    """2) OKX'in aylik fonlama arsivi (varsa)"""
    fam = [i.replace("-SWAP", "") for i in IDS]; urls, heads = [], []
    for k in range(0, len(fam), 5):
        a = T0
        while a < T1:
            b = min(a + 200 * 86400000, T1)
            try:
                r = get(f"/api/v5/public/market-data-history?module=3&instType=SWAP&instFamilyList={','.join(fam[k:k+5])}&dateAggrType=monthly&begin={a}&end={b}", 3, 0.5)
                if not urls and not heads: heads.append(json.dumps(r)[:1500])
                def gez(z):
                    if isinstance(z, dict):
                        if str(z.get("url", "")).startswith("https://static.okx.com/"): urls.append(z["url"])
                        for v in z.values(): gez(v)
                    elif isinstance(z, list):
                        for v in z: gez(v)
                gez(r)
            except Exception as e:
                heads.append(str(e)[:300])
            a = b
    o = {}
    for u in dict.fromkeys(urls):
        try:
            z = zipfile.ZipFile(io.BytesIO(raw(u)))
            for n in z.namelist():
                rd = csv.DictReader(io.TextIOWrapper(z.open(n), "utf-8", errors="replace"))
                if len(heads) < 6: heads.append([u, rd.fieldnames])
                for x in rd:
                    i = x.get("instrument_name") or x.get("instId") or ""
                    if i in IDS:
                        o.setdefault(i, {})[int(float(x.get("funding_time") or x.get("fundingTime")))] = float(x.get("real_funding_rate") or x.get("realizedRate") or x.get("funding_rate") or x.get("fundingRate"))
        except Exception as e:
            heads.append([u, str(e)[:200]])
        time.sleep(0.2)
    log["arsiv"] = {"url": len(set(urls)), "ornek": heads[:12]}
    return o

def mum(i):
    o, after = {}, T1
    while True:
        r = get(f"/api/v5/market/history-candles?instId={i}&bar=15m&limit=100&after={after}")
        if not r: break
        for x in r:
            if x[8] == "1": o[int(x[0])] = [int(x[0])] + x[1:5] + [x[7]]
        after = int(r[-1][0])
        if after <= T0: break
    return [o[k] for k in sorted(o) if k >= T0]

log = {"ts": int(time.time()), "ids": IDS, "petrol": PET, "hata": [],
       "diger": sorted(x["instId"] for x in ins if x.get("instCategory") not in ("1", "3") and x["instId"].endswith("-USDT-SWAP"))[:80]}
if NE == "fon":
    A = arsiv(log)
    for i in IDS:
        try: o = {**A.get(i, {}), **fon(i)}
        except Exception as e: log["hata"].append([i, str(e)[:200]]); o = A.get(i, {})
        yaz(i.split("-")[0] + "_fon", [(t, o[t]) for t in sorted(o)])
        print(i, len(o), min(o, default=0), len(A.get(i, {})), flush=True)
else:
    def bir(i):
        try: r = mum(i); yaz(i.split("-")[0] + "_15m", r); print(i, len(r), flush=True)
        except Exception as e: log["hata"].append([i, str(e)[:200]]); print("HATA", i, e, flush=True)
    with ThreadPoolExecutor(6) as ex: list(ex.map(bir, IDS))
json.dump(log, open(f"{OUT}/log_{NE}.json", "w"), indent=1)
