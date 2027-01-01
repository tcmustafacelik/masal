"""1.236.0 · Ölçüm: Atılım / Hisse kuralı geniş listede ve daha kısa mumda ücretten sonra ne bırakıyor? YALNIZ OKUR (herkese açık OKX mumu),
ayar / emir yazmaz, anahtar kullanmaz. Karar Mustafa'nın; sonuç ekrana ve --out dosyasına yazılır.

  python3 tools/genis_olc.py indir --tur k --parca 0/4 --gun 90 --dir /tmp/olc     (parçalar yan yana çalışabilir)
  python3 tools/genis_olc.py hesap --tur k --dir /tmp/olc

Kural botla aynı (deneme.calc / signals kırılım, lad_* kademeler, lev_for otomatik kaldıraç, Al-kaç sl ve süre). Girişler mum kapanışından, çıkışlar
5 dk mumla: aynı mumda stop ve kademe birlikte değerse STOP sayılır (kötümser). Maliyet tek yön %0,05 ücret + %0,01 kayma (masanın listesi) /
%0,03 kayma (geniş liste); fonlama yok. Ölçülen seçenekler önceden yazılıdır, en iyisini aramak için çoğaltma."""
import argparse, json, math, os, statistics as st, sys, time, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bot import alkac, deneme as T, deneme_h as TH, genis as W

M5 = 300_000
FEE, SLIP_OWN, SLIP_GEN = .0005, .0001, .0003
#: ad -> (mum dk, kanal mumu, hacim katı)
SEC = {"15 dk (bugünkü)": (15, 96, 6.0), "5 dk, 24 saat kanal": (5, 288, 6.0), "5 dk, 8 saat kanal": (5, 96, 6.0)}


def raw(u):
    for k in range(6):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "masal/1.0"}), timeout=15).read())["data"]
        except Exception as e:
            time.sleep(1 + k)
    raise SystemExit("indirilemedi: " + u)


def liste(tur, d):
    """Semboller bir kez seçilir ve yazılır: (masanın listesi, geniş liste). Bugünün hacmine göre seçim geçmişi biraz iyi gösterir."""
    p = os.path.join(d, f"liste_{tur}.json")
    if os.path.exists(p):
        return json.load(open(p))
    W.scan()
    o = {"own": list((T if tur == "k" else TH).COINS), "gen": list(W._S[tur]), "lev": {}}
    ins = {x["instId"].split("-")[0]: float(x["lever"] or 0) for x in raw("https://www.okx.com/api/v5/public/instruments?instType=SWAP") if x["instId"].endswith("-USDT-SWAP")}
    o["lev"] = {c: min(ins.get(c, 0), 20 if c in o["gen"] else 100) for c in o["own"] + o["gen"]}
    json.dump(o, open(p, "w"))
    return o


def indir(a):
    L = liste(a.tur, a.dir)
    k, n = map(int, a.parca.split("/"))
    end = int(time.time() * 1000) // M5 * M5
    for c in (L["own"] + L["gen"])[k::n]:
        p = os.path.join(a.dir, f"{a.tur}_{c}.json")
        if os.path.exists(p):
            continue
        R, after = {}, end
        while after > end - a.gun * 86_400_000:
            t0 = time.time()
            d = raw(f"https://www.okx.com/api/v5/market/history-candles?instId={c}-USDT-SWAP&bar=5m&limit=300&after={after}")
            if not d:
                break
            for r in d:
                R[int(r[0])] = [float(x) for x in (r[2], r[3], r[4], r[7] or 0)]
            after = int(d[-1][0])
            time.sleep(max(0, .22 - time.time() + t0))  # 2 sn'de en çok 9 istek
        json.dump([[t, *R[t]] for t in sorted(R)], open(p, "w"))
        print(c, len(R), flush=True)


def topla(k, dk):
    """5 dk mumlardan dk'lık kapanmış mumlar: (başlangıç, yüksek, düşük, kapanış, hacim, son 5 dk mumunun sırası)."""
    n, out, B = dk // 5, [], None
    for i, r in enumerate(k):
        b = r[0] // (dk * 60_000) * (dk * 60_000)
        if not B or B[0] != b:
            B = [b, r[1], r[2], r[3], 0.0, i, 0]
            out.append(B)
        B[1], B[2], B[3], B[4], B[5], B[6] = max(B[1], r[1]), min(B[2], r[2]), r[3], B[4] + r[4], i, B[6] + 1
    return [x for x in out if x[6] == n]


def sinyal(b, kanal, kat):
    """deneme.calc + signals (kırılım) ile aynı tanım; kanal: kaç mum. Dönen: [(5 dk sırası, yön, kapanış, ATR oranı, hacim katı)]."""
    from collections import deque
    out, atr, pc, V, hi, lo = [], 0.0, b[0][3] if b else 0, 0.0, deque(), deque()
    for i, r in enumerate(b):
        tr = max(r[1] - r[2], abs(r[1] - pc), abs(r[2] - pc))
        atr = tr if i == 0 else atr + 2 / 15 * (tr - atr)
        pc = r[3]
        if i >= kanal + 14 and r[0] - b[i - kanal][0] == (b[1][0] - b[0][0]) * kanal and V > 0:
            vr = r[4] / (V / kanal)
            s = 1 if r[3] > b[hi[0]][1] else -1 if r[3] < b[lo[0]][2] else 0
            if s and vr >= kat:
                out.append((r[5], s, r[3], atr / r[3], vr))
        V += r[4] - (b[i - kanal][4] if i >= kanal else 0)
        for q, f, sg in ((hi, 1, 1), (lo, 2, -1)):
            while q and sg * (b[q[-1]][f] - r[f]) <= 0:
                q.pop()
            q.append(i)
            while q[0] <= i - kanal:
                q.popleft()
    return out


def islem(k, i, s, e, lev, sl, hold, cost):
    """Kademeli çıkış, 5 dk mumla. Dönen: (teminata göre sonuç, kapandığı sıra, geçilen kademe)."""
    mv = T.lad_moves(lev)
    stop, left, pnl, lad, pk = -T.lad_sl(lev, sl), 1.0, -cost, 0, 0.0
    tp = T.lad_tp({"lev": lev, "lad": 0}, 0) if lev >= T.LAD_LEV else None
    end = k[i][0] + hold * 3_600_000
    for j in range(i + 1, len(k)):
        t, h, l, c, _ = k[j]
        up, dn = (h / e - 1, l / e - 1) if s > 0 else (1 - l / e, 1 - h / e)
        if dn <= stop:
            return lev * (pnl + left * (min(stop, max(dn, stop)) - cost)), j, lad
        pk = max(pk, up)
        while lad < 3 and up >= mv[lad]:
            part = T.LAD[lad][1] - (T.LAD[lad - 1][1] if lad else 0)
            pnl, left, lad = pnl + part * (mv[lad] - cost), left - part, lad + 1
        if lad >= T.LAD_STOP:
            x = 1 + pk * lev
            stop = max(stop, T.LAD_FEE, (x * (1 - (0.35 if x >= 10 else 0.25 if x >= 3 else T.LAD_TR)) - 1) / lev)
        if t >= end or j == len(k) - 1:
            return lev * (pnl + left * (s * (c / e - 1) - cost)), j, lad
    return None


def masa(S, tek=.2):
    """5 yerli masa: işlemler zaman sırasıyla, kasanın 1/5'i teminatla. Dönen: (son değer, en büyük düşüş, girilen işlem)."""
    eq, pk, dd, acik, n = 1.0, 1.0, 0.0, [], 0
    for t0, t1, c, r in sorted(S):
        for x in sorted(y for y in acik if y[0] <= t0):
            eq += x[2]
            acik.remove(x)
            pk, dd = max(pk, eq), max(dd, 1 - eq / max(pk, eq))
        if len(acik) >= 5 or any(x[1] == c for x in acik) or eq <= .05:
            continue
        acik.append((t1, c, eq * tek * .97 * max(r, -1)))
        n += 1
    for x in sorted(acik):
        eq += x[2]
        pk, dd = max(pk, eq), max(dd, 1 - eq / max(pk, eq))
    return eq - 1, dd, n


def hesap(a):
    L, R = liste(a.tur, a.dir), alkac.RULES["atilim"]
    sl, hold = R["sl"], R["hold_h"]
    D = {}
    for c in L["own"] + L["gen"]:
        p = os.path.join(a.dir, f"{a.tur}_{c}.json")
        if os.path.exists(p):
            k = json.load(open(p))
            if len(k) > 2000:
                D[c] = k
    own, gen = [c for c in L["own"] if c in D], [c for c in L["gen"] if c in D]
    gun = max((k[-1][0] - k[0][0]) / 864e5 for k in D.values())
    print(f"{a.tur}: {len(own)} + {len(gen)} sembol, {gun:.0f} gün; stop %{sl * 100:g}, en çok {hold} saat, maliyet tek yön %0,06 / %0,08")
    out = []
    for ad, (dk, kanal, kat) in SEC.items():
        for lname, C in (("bugünkü liste", own), ("yalnız ekler", gen), ("geniş liste", own + gen)):
            for lv in ("oto", 10):
                S = []
                for c in C:
                    k, cost = D[c], FEE + (SLIP_OWN if c in own else SLIP_GEN)
                    for i, s, e, atr, vr in sinyal(topla(k, dk), kanal, kat):
                        lev = min(lv, L["lev"].get(c) or 10) if lv != "oto" else T.lev_for({"lev": 10, "lev_auto": True, "ak": True, "ak_sl": sl}, atr * (math.sqrt(15 / dk)), L["lev"].get(c) or 10)
                        x = islem(k, i, s, e, int(lev), sl, hold, cost)
                        if x:
                            S.append((k[i][0], k[x[1]][0], c, x[0], x[2], lev))
                if len(S) < 20:
                    continue
                r = [x[3] for x in S]
                mid = sorted(x[0] for x in S)[len(S) // 2]
                h1, h2 = [x[3] for x in S if x[0] < mid], [x[3] for x in S if x[0] >= mid]
                m = masa([x[:4] for x in S])
                row = {"kural": ad, "liste": lname, "kaldirac": lv, "sinyal": len(S), "gunde": round(len(S) / gun, 1), "islem_ort": round(st.mean(r) * 100, 2), "hata": round(st.stdev(r) / math.sqrt(len(r)) * 100, 2),
                       "kazanan": round(sum(x > 0 for x in r) / len(r) * 100), "kademe1": round(sum(x[4] >= 1 for x in S) / len(S) * 100), "ilk_yari": round(st.mean(h1) * 100, 2), "ikinci_yari": round(st.mean(h2) * 100, 2),
                       "masa": round(m[0] * 100, 1), "dusus": round(m[1] * 100), "girilen": m[2], "ort_kaldirac": round(st.mean(x[5] for x in S))}
                out.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
    if a.out:
        json.dump(out, open(a.out, "w"), ensure_ascii=False)


if __name__ == "__main__":
    P = argparse.ArgumentParser()
    P.add_argument("is_", choices=["liste", "indir", "hesap"]); P.add_argument("--tur", default="k", choices=["k", "h"]); P.add_argument("--parca", default="0/1")
    P.add_argument("--gun", type=int, default=90); P.add_argument("--dir", default="/tmp/olc"); P.add_argument("--out", default="")
    a = P.parse_args()
    os.makedirs(a.dir, exist_ok=True)
    {"liste": lambda a: print(liste(a.tur, a.dir)), "indir": indir, "hesap": hesap}[a.is_](a)
