"""Ölçüm: hızlı karar (5 dk ve altı) ve geniş liste ücretten sonra ne bırakıyor? YALNIZ OKUR (herkese açık OKX mumu); ayar / emir yazmaz, anahtar
kullanmaz. GitHub'da `olcum.yml` ile parça parça çalışır (elle başlatılır), sonuç burada birleştirilir. Karar Mustafa'nın.

  python3 tools/genis_olc.py liste                         → semboller (tek satır JSON; LISTE ortam değişkeniyle parçalara verilir)
  LISTE='…' python3 tools/genis_olc.py parca --parca 0/12  → indirir, bütün seçenekleri hesaplar, işlemleri sıkıştırılmış satırlarla yazar
  python3 tools/genis_olc.py birlestir günlük1.txt …       → tablo

Seçim ölçüsü (sonuç görülmeden yazıldı, 1 Ocak 2027; Mustafa: "çok fark yoksa 5 dk, 15 daha iyiyse 15" ve "şu anki sistem bana günlük
kazandırıyor, ona göre ayarla"): temel bugünkü düzendir (15 dk + masanın listesi; Spot / Global: 1 saat). "5 dk · 24 saat" (Spot / Global:
"5 dk · 16 saat") ve geniş listede otomatik giriş ayrı ayrı ve birlikte ölçülür; her biri ancak ay_ort%'da temelden 10 puandan fazla kötü
değilse açık gelir. ay_ort%: tam bütçeyle başlayan ayrı 30 günlerin ortalama sonucu (önce 60 gün; iki ay
çeliştiği ve işlem az olduğu için aynı ölçüyle 180 güne uzatıldı, iki sonuç da DEVIR.md'de). Aynı anda sinyal gelirse masanın kendi listesi önce girer.
Son hâli (12:59, "Tek sistem olacak ayrı gayrı yok"): süre ve liste bütün masalarda tektir; karar dört masanın (Atılım, Hisse, Spot, Global)
eşit ağırlıklı ortalamasıyla bir kez verilir. Bugün çalışan tek masa Atılım olduğundan onun tek başına 10 puandan fazla kötüleşmesi de engeldir.

Vadeli masalar (k kripto, h hisse): kural botla aynı (deneme.calc / signals kırılım, lad_* kademeler, lev_for otomatik kaldıraç, Al-kaç sl ve süre),
çıkış 1 dk mumla. Spot masaları (g): yalnız alış, saatlik kuralın tanımı, çıkış 5 dk mumla. Aynı mumda stop ve kâr birlikte değerse STOP sayılır.
Maliyet tek yön: vadeli %0,05 ücret + %0,01 kayma (masanın listesi) / %0,03 (geniş liste); spot %0,15. Fonlama yok; semboller bugünün hacmiyle
seçildiğinden sonuç gerçekte biraz daha kötüdür. Seçenekler önceden yazılıdır: en iyisini aramak için çoğaltma."""
import argparse, base64, collections, json, math, os, re, statistics as st, sys, threading, time, urllib.request, zlib
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bot import alkac, config, deneme as T, deneme_h as TH, genis as W, kaldirac_gercek as K

FEE, SLIP_OWN, SLIP_GEN, COST_G = .0005, .0001, .0003, .0015
GUN = 60
#: (ad, mum dk, kanal mumu, hacim katı)
SEC = [("15 dk (bugünkü)", 15, 96, 6.0), ("5 dk · 24 saat", 5, 288, 6.0)]
SEC_G = [("1 saat (bugünkü)", 60, 16, 1.3), ("15 dk · 16 saat", 15, 64, 1.3), ("5 dk · 16 saat", 5, 192, 1.3)]


_KAPI, _SIRA = threading.Lock(), [0.0]


def raw(path):
    for k in range(7):
        with _KAPI:
            t = max(time.monotonic(), _SIRA[0])
            _SIRA[0] = t + .115  # OKX sınırı: 2 sn'de 20 istek
        time.sleep(max(0, t - time.monotonic()))
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request("https://www.okx.com/api/v5/" + path, headers={"User-Agent": "masal/1.0"}), timeout=15).read())
            if d.get("code") == "0":
                return d["data"]
        except Exception:
            pass
        time.sleep(1 + k)
    raise SystemExit("indirilemedi: " + path)


def liste():
    """[[tür, sembol, masanın kendi listesinde mi, en yüksek kaldıraç]]"""
    W.scan()
    lev = {x["instId"].split("-")[0]: float(x["lever"] or 0) for x in raw("public/instruments?instType=SWAP") if x["instId"].endswith("-USDT-SWAP")}
    sl, o = alkac.RULES["atilim"]["sl"], []
    for tur, M in (("k", T), ("h", TH)):
        o += [[tur, c, 1, int(min(lev.get(c, 0), T.LEVS[-1]))] for c in M.COINS if lev.get(c)]
        o += [[tur, c, 0, W.lev_top(c, sl)] for c in W._S[tur] if c not in M.COINS and W.lev_top(c, sl)]
    ok = {x["instId"] for x in raw("public/instruments?instType=SPOT") if x.get("state") == "live" and str(x.get("instCategory") or "1") == "1" and x.get("quoteCcy") == "USDT"}
    g = []
    for t in raw("market/tickers?instType=SPOT"):
        c, b, a = t["instId"].split("-")[0], W._f(t["bidPx"]), W._f(t["askPx"])
        if t["instId"] in ok and c not in W.STABLE and c.isascii() and 0 < b < a and a / b - 1 < .003:
            g.append((W._f(t["volCcy24h"]), c))
    return o + [["g", c, 1, 1] for _, c in sorted(g, reverse=True)[:60]]


def indir(inst, bar, dk, gun):
    """Mumlar 4 kola bölünüp aynı anda iner (hız tek kapıdan)."""
    end = int(time.time() * 1000) // 3_600_000 * 3_600_000
    b = gun * 86_400_000 // 4
    with ThreadPoolExecutor(4) as p:
        L = list(p.map(lambda i: _dilim(inst, bar, end - i * b, end - (i + 1) * b), range(4)))
    R = {t: x for d in L for t, x in d.items()}
    return [[t, *R[t]] for t in sorted(R)]


def _dilim(inst, bar, after, alt):
    R = {}
    while after > alt:
        d = raw(f"market/history-candles?instId={inst}&bar={bar}&limit=300&after={after}")
        if not d:
            break
        for r in d:
            R[int(r[0])] = [float(x) for x in (r[2], r[3], r[4], r[7] or 0)]
        after = int(d[-1][0])
    return R


def topla(k, dk, alt):
    """alt dakikalık mumlardan dk'lık KAPANMIŞ mumlar: [başlangıç, yüksek, düşük, kapanış, hacim, son alt mumun sırası]."""
    out, B = [], None
    for i, r in enumerate(k):
        b = r[0] // (dk * 60_000) * (dk * 60_000)
        if not B or B[0] != b:
            B = [b, r[1], r[2], r[3], 0.0, i, 0]
            out.append(B)
        B[1], B[2], B[3], B[4], B[5], B[6] = max(B[1], r[1]), min(B[2], r[2]), r[3], B[4] + r[4], i, B[6] + 1
    return [x for x in out if x[6] == dk // alt]


def sinyal(b, kanal, kat):
    """deneme.calc + signals (kırılım) ile aynı tanım; kanal: kaç mum. Dönen: [(alt mum sırası, yön, kapanış, ATR oranı, hacim katı)]."""
    out, atr, pc, V, hi, lo = [], 0.0, b[0][3] if b else 0, 0.0, collections.deque(), collections.deque()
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
    """Kademeli çıkış. Dönen: (teminata göre sonuç, kapandığı sıra, geçilen kademe)."""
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


def masa(S, tek=.2, yer=5, own={}, giren=None):
    """Masanın yerleri dolana kadar sırayla girilir; her işlem o anki kasanın tek payı. Dönen: (sonuç, en büyük düşüş, giriş, 10 günde bir başlayan
    çalışmaların günlük ortalama değişimi: kasa bitince ortalama bozulmasın diye sabit paylı hesap)."""
    eq, pk, dd, acik, n, sab, ilk, son = 1.0, 1.0, 0.0, [], 0, 0.0, None, 0
    for t0, _, c, t1, r, *_ in sorted((x[0], 1 - own.get(x[2], 1), x[2], x[1], x[3]) for x in S):
        ilk, son = t0 if ilk is None else ilk, max(son, t1)
        for x in sorted(y for y in acik if y[0] <= t0):
            eq += x[2]
            acik.remove(x)
            pk, dd = max(pk, eq), max(dd, 1 - eq / max(pk, eq))
        if len(acik) >= yer or any(x[1] == c for x in acik):
            continue
        acik.append((t1, c, max(eq, 0) * tek * .97 * max(r, -1)))
        sab += tek * .97 * max(r, -1)
        n += 1
        if giren is not None:
            giren.append((t0, c))
    for x in sorted(acik):
        eq += x[2]
        pk, dd = max(pk, eq), max(dd, 1 - eq / max(pk, eq))
    return eq - 1, dd, n, sab / max(1, (son - (ilk or 0)) / 1440)


def spot(k, i, e, tp, sl, hold):
    end = k[i][0] + hold * 3_600_000
    for j in range(i + 1, len(k)):
        t, h, l, c, _ = k[j]
        if l / e - 1 <= -sl:
            return -sl - 2 * COST_G, j, 0
        if h / e - 1 >= tp:
            return tp - 2 * COST_G, j, 1
        if t >= end or j == len(k) - 1:
            return c / e - 1 - 2 * COST_G, j, 0


def parca(a):
    L = json.loads(os.environ["LISTE"])
    n, m = map(int, a.parca.split("/"))
    r, g = alkac.RULES["atilim"], alkac.RULES["global"]
    out = []
    for q in range(n, len(L), m):
        tur, c, own, top = L[q]
        alt = 5 if tur == "g" else 1
        k = indir(f"{c}-USDT" + ("" if tur == "g" else "-SWAP"), f"{alt}m", alt, a.gun)
        if len(k) < 3000:
            continue
        cost = FEE + (SLIP_OWN if own else SLIP_GEN)
        for v, (_, dk, kanal, kat) in enumerate(SEC_G if tur == "g" else SEC):
            for i, s, e, atr, _ in sinyal(topla(k, dk, alt), kanal, kat):
                if tur == "g":
                    x = spot(k, i, e, g["tp"], g["sl"], g["hold_h"]) if s > 0 else None
                    if x:
                        out.append([q, v, 0, k[i][0] // 60000, (k[x[1]][0] - k[i][0]) // 60000, round(x[0] * 1e5), x[2], 1])
                    continue
                if tur == "h" and K.stock_closed(k[i][0] / 1000 + dk * 60):
                    continue
                oto = T.lev_for({"lev": 10, "lev_auto": True, "ak": True, "ak_sl": r["sl"]}, atr * math.sqrt(15 / dk), top)  # kaldıraç hep 15 dk oynaklığıyla seçilir
                for z, lev in ((0, oto), (1, min(10, top))):
                    x = islem(k, i, s, e, int(lev), r["sl"], r["hold_h"], cost)
                    if x:
                        out.append([q, v, z, k[i][0] // 60000, (k[x[1]][0] - k[i][0]) // 60000, round(max(x[0], -1) * 1e5), x[2], int(lev)])
        print(c, tur, len(k), "mum", flush=True)
    b = base64.b64encode(zlib.compress(json.dumps(out, separators=(",", ":")).encode(), 9)).decode()
    for i in range(0, len(b), 4000):
        print(f"@@{n}:{i // 4000}:{b[i:i + 4000]}")
    print(f"@@{n}:son:{len(b)}", flush=True)


def birlestir(a):
    B, L = {}, None
    for f in a.dosya:
        for l in open(f, encoding="utf-8"):
            m = re.search(r"@@(\d+):(\d+):(\S+)", l)
            if m:
                B.setdefault(int(m[1]), {})[int(m[2])] = m[3]
            m = re.search(r'@LISTE (\[\[.*\]\])', l)
            if m:
                L = json.loads(m[1])
    X = [x for n in B for x in json.loads(zlib.decompress(base64.b64decode("".join(B[n][i] for i in sorted(B[n])))))]
    print(f"{len(B)} parça, {len(X)} işlem, {len(L)} sembol")
    OWN = {i: x[2] for i, x in enumerate(L)}
    out = []
    for tur in "khg":
        for v, sec in enumerate(SEC_G if tur == "g" else SEC):
            sira = [i for i, x in enumerate(L) if x[0] == tur]  # masanın listesi, sonra hacim sırasıyla ekler
            for boy in ((60,) if tur == "g" else (sum(L[i][2] for i in sira), 20, 30, 45, 60)):
                for z in ((0,) if tur == "g" or v and boy not in (9, 12, 60) else (0, 1)):
                    lad, kim = f"{min(boy, len(sira))} sembol", set(sira[:boy])
                    S = [x for x in X if x[1] == v and x[2] == z and x[0] in kim]
                    if len(S) < 10:
                        continue
                    r, gun = [x[5] / 1e5 for x in S], a.gun
                    mid = sorted(x[3] for x in S)[len(S) // 2]
                    h1, h2 = [x[5] / 1e3 for x in S if x[3] < mid], [x[5] / 1e3 for x in S if x[3] >= mid]
                    m = masa([(x[3], x[3] + x[4], x[0], x[5] / 1e5) for x in S], *((.12, 3) if tur == "g" else (.2, 5)), own=OWN)
                    lev, gir = st.mean(x[7] for x in S), []
                    masa([(x[3], x[3] + x[4], x[0], x[5] / 1e5) for x in S], *((.12, 3) if tur == "g" else (.2, 5)), own=OWN, giren=gir)
                    son = max(x[3] + x[4] for x in X if L[x[0]][0] == tur)  # ayrı 30 günler: her biri tam bütçeyle baştan başlar
                    D30 = [[x for x in S if son - g1 * 1440 <= x[3] < son - g0 * 1440] for g0, g1 in [(g, g + 30) for g in range(a.gun - 30, -1, -30)]]
                    son3 = [round(masa([(x[3], x[3] + x[4], x[0], x[5] / 1e5) for x in S if x[3] >= son - g1 * 1440], *((.12, 3) if tur == "g" else (.2, 5)), own=OWN)[0] * 100, 1) for g1 in (7, 14, 21)]
                    m30 = [masa([(x[3], x[3] + x[4], x[0], x[5] / 1e5) for x in d], *((.12, 3) if tur == "g" else (.2, 5)), own=OWN) for d in D30]
                    row = {"tur": tur, "kural": sec[0], "liste": lad, "kaldirac": "oto" if z == 0 else "10x", "sinyal_gun": round(len(S) / gun, 1), "giris_gun": round(m[2] / gun, 1), "islem_ort%": round(st.mean(r) * 100, 2),
                           "hata": round(st.stdev(r) / math.sqrt(len(r)) * 100, 2), "kazanan%": round(sum(y > 0 for y in r) / len(r) * 100), "kademe1%": round(sum(x[6] >= 1 for x in S) / len(S) * 100),
                           "aylar%": [round(x[0] * 100) for x in m30], "ay_ort%": round(st.mean(x[0] for x in m30) * 100, 1), "ay_giris": [x[2] for x in m30], "son7_14_21%": son3, "kendi_giris": sum(OWN[c] for _, c in gir), "yari1": round(st.mean(h1), 2), "yari2": round(st.mean(h2), 2), "masa%": round(m[0] * 100, 1), "dusus%": round(m[1] * 100), "gunluk%": round(m[3] * 100, 2), "sure_dk": round(st.median(x[4] for x in S)), "ort_lev": round(lev)}
                    out.append(row)
                    print(" | ".join(f"{y}" for y in row.values()), flush=True)
    if a.out:
        json.dump(out, open(a.out, "w"), ensure_ascii=False)


if __name__ == "__main__":
    P = argparse.ArgumentParser()
    P.add_argument("is_", choices=["liste", "parca", "birlestir"]); P.add_argument("dosya", nargs="*"); P.add_argument("--parca", default="0/1")
    P.add_argument("--gun", type=int, default=GUN); P.add_argument("--out", default="")
    a = P.parse_args()
    {"liste": lambda a: print(json.dumps(liste(), separators=(",", ":"))), "parca": parca, "birlestir": birlestir}[a.is_](a)
