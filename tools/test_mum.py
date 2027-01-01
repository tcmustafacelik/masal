"""bot/mum.py: kısa mum önbelleği. Ağ yok; sahte OKX mum ucu."""
import os, sys, time, urllib.parse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bot import config, httpcache, mum
OK, KALDI = 0, []


def chk(x, ad):
    global OK
    if x:
        OK += 1
    else:
        KALDI.append(ad)


CLK, ASK, GAPS, LATE = {"t": 1_798_800_000.0 + 10}, [], set(), set()
time.time = lambda: CLK["t"]
time.sleep = lambda s: None
BAS = {"n": 5000}


def sahte(url, timeout=0, headers=None):
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    i, dk, lim, af = q["instId"], int(q["bar"][:-1]), int(q["limit"]), int(q.get("after") or 0)
    ASK.append((i, lim, af))
    Q = dk * 60000
    now = int(CLK["t"] * 1000) // Q * Q
    son = (af - Q) if af else now
    L = [t for t in range(son, now - BAS["n"] * Q, -Q)][:lim]
    return {"code": "0", "data": [[str(t), "1", str(t % 97 + 2), "0.5", "1.5", "1", "1", "1000", "0" if t == now or (i in LATE and t == now - Q) else "1"] for t in L if t not in GAPS]}


httpcache.get_json = sahte
r = mum.rows("A-USDT-SWAP", 5)
chk(len(r) == 299 and r[-1][0] == mum.last(5) and all(b[0] - a[0] == 300000 for a, b in zip(r, r[1:])), f"ilk okuma: 299 kapanmış mum, sıralı {len(r)}")
chk(r[-1][1:] == (r[-1][0] % 97 + 2, .5, 1.5, 1000.0), "alanlar: yüksek, düşük, kapanış, USDT hacmi")
n = len(ASK)
mum.rows("A-USDT-SWAP", 5)
chk(len(ASK) == n, "mum kapanmadan yeniden sorulmaz")
CLK["t"] += 300
r2 = mum.rows("A-USDT-SWAP", 5)
chk(ASK[-1][1] == 3 and r2[-1][0] == r[-1][0] + 300000 and len(r2) == 300 and r2[:-1] == r, f"yalnız eksik mum istenir {ASK[-1]}")
LATE.add("A-USDT-SWAP")
CLK["t"] += 300
r3 = mum.rows("A-USDT-SWAP", 5)
chk(r3[-1][0] == r2[-1][0], "borsa mumu henüz kapatmadıysa eldeki döner")
LATE.clear()
chk(mum.rows("A-USDT-SWAP", 5)[-1][0] == mum.last(5), "sonra tamamlanır")
CLK["t"] += 20 * 300
chk(ASK and mum.rows("A-USDT-SWAP", 5)[-1][0] == mum.last(5) and ASK[-1][1] == 22 and all(b[0] - a[0] == 300000 for a, b in zip(mum.have("A-USDT-SWAP", 5), mum.have("A-USDT-SWAP", 5)[1:])), f"20 mumluk boşluk tek istekle kapanır {ASK[-1]}")
CLK["t"] += 400 * 300
n = len(ASK)
x = mum.rows("A-USDT-SWAP", 5)
chk(len(ASK) == n + 1 and len(x) == 299 and x[-1][0] == mum.last(5) and all(b[0] - a[0] == 300000 for a, b in zip(x, x[1:])), "uzun aradan sonra baştan okunur, eski mumla karışmaz")
x = mum.rows("B-USDT", 5, mum.OKX, 576)
chk(len(x) >= 577 and all(b[0] - a[0] == 300000 for a, b in zip(x, x[1:])), f"48 saatlik kanal: sayfa sayfa {len(x)}")
CLK["t"] += 300
n = len(ASK)
x = mum.rows("B-USDT", 5, mum.OKX, 576)
chk(len(ASK) == n + 1 and len(x) >= 577, f"uzun kanal da tek mumla yenilenir {len(x)} {ASK[n:]}")
BAS["n"] = 120
x = mum.rows("YENI-USDT", 5, mum.OKX, 192)
n = len(ASK)
mum.rows("YENI-USDT", 5, mum.OKX, 192)
chk(len(x) == 119 and len(ASK) == n, f"yeni listelenen coin her turda baştan sorulmaz {len(x)} {len(ASK) - n}")
BAS["n"] = 5000
e0 = httpcache.get_json
httpcache.get_json = lambda *a, **k: {"code": "50011", "msg": "Too Many Requests"}
CLK["t"] += 300
o, er = mum.many(["A-USDT-SWAP", "C-USDT-SWAP"], 5)
chk(not o and len(er) == 2 and mum.have("A-USDT-SWAP", 5), "hata eldeki kaydı bozmaz")
httpcache.get_json = e0
o, er = mum.many([f"S{i}-USDT-SWAP" for i in range(60)], 5)
chk(len(o) == 60 and not er, "60 sembol birlikte")
# hız sınırı
t, w = [0.0], []
m0, time.monotonic = time.monotonic, lambda: t[0]
time.sleep = lambda s: w.append(s)
mum._NEXT[0] = 0.0
for _ in range(41):
    mum.gate()
chk(abs(max(w) - 40 * mum.GAP) < 1e-6 and 2 / mum.GAP < 40, f"2 saniyede en çok {2 / mum.GAP:.0f} istek {max(w)}")
time.monotonic = m0
time.sleep = lambda s: None
# OKX TR ile Global aynı sırayı paylaşır; karar bekleyen masa öne geçer; aynı mum iki kez istenmez
from bot import okx, run
SL, SY = [], []
time.sleep = lambda s: SL.append(s)
mum._NEXT[0] = 0.0
t[0], time.monotonic = 1000.0, lambda: t[0]
okx._LAST[0] = 0.0
for h in (mum.OKX, config.BASE_URL, mum.OKX, config.BASE_URL):
    mum.gate(h)
chk(abs(mum._NEXT[0] - 1000 - 4 * mum.GAP) < 1e-6, f"iki sunucu tek sırada {mum._NEXT}")
mum._ACELE[0] = 1


def uyku(s):
    SY.append(s)
    if len(SY) == 3:
        mum._ACELE[0] = 0


time.sleep = uyku
mum._NEXT[0] = 0.0
mum.gate(mum.OKX, True)
chk(not SY and mum._ACELE[0] == 1, "öncelikli istek beklemez, sayaç geri iner")
mum.gate(mum.OKX)
chk(len(SY) >= 3, "öbürü öncelikli bitene kadar bekler")
time.monotonic, time.sleep = m0, lambda s: None
mum._NEXT[0] = okx._LAST[0] = 0.0
n = len(ASK)
import threading
T = [threading.Thread(target=mum.rows, args=("CIFT-USDT", 15)) for _ in range(8)]
[x.start() for x in T]; [x.join(5) for x in T]
chk(len(ASK) == n + 1, f"aynı mumu sekiz iş parçacığı bir kez ister {len(ASK) - n}")
# Spot'un mum listesi aynı önbellekten: okx.candles ile aynı sonuç, ikinci istek yok
okx._RATE.update(v=40.0, t=time.time())
okx._get = lambda path, p=None, **k: e0("x?" + urllib.parse.urlencode(p))["data"]
eski = okx.candles("SPOT-USDT", limit=300, vol_out={}, hi_out=(H := {}))
run._fetch_bars(["SPOT-USDT"])
b, v, h = run._BARS.pop("out")
chk(b["SPOT-USDT"][2] == eski and h["SPOT-USDT"] == H["SPOT-USDT"], f"Spot mumları aynı {b['SPOT-USDT'][2][-1]} {eski[-1]}")
n = len(ASK)
chk(mum.rows("SPOT-USDT", 15, config.BASE_URL)[-1][0] == mum.last(15) and len(ASK) == n, "karar aynı mumu yeniden istemez")
# arka plan
CLK["t"] = CLK["t"] // 300 * 300 + 1
n = len(ASK)
mum._BG.clear()
mum.kick(["K1", "K2"], 5)
chk(len(ASK) == n, "mum kapanışının ilk 3 saniyesinde sorulmaz")
CLK["t"] += 4
mum.kick(["K1", "K2"], 5)
mum._BG[(mum.OKX, 5)][0].join(5)
chk(mum.have("K1", 5) and mum.have("K2", 5), "arka planda okunur")
n = len(ASK)
CLK["t"] += 6
mum.kick(["K1", "K2"], 5)
chk(len(ASK) == n, "tam olan yeniden sorulmaz")
# hiç gelmeyen mum: ilk 90 sn 5 sn'de, sonra dakikada bir; yeni coin beklemez
CLK["t"] = CLK["t"] // 300 * 300 + 300 + 4
LATE.update(("K1", "K2"))


def tur(sn, L=("K1", "K2")):
    n = len(ASK)
    for _ in range(sn // 5):
        mum.kick(list(L), 5)
        mum._BG[(mum.OKX, 5)][0].join(5)
        CLK["t"] += 5
    return len(ASK) - n


a, b = tur(90), tur(120)
chk(a == 36 and b <= 6, f"gelmeyen mum seyrelerek sorulur {a} {b}")
chk(tur(5, ("K1", "K2", "K3")) >= 1 and mum.have("K3", 5), "listeye yeni giren beklemez")
LATE.clear()
# 429 / 50011: o sunucunun sırası 2 sn ileri alınır
mum._NEXT[0] = 0.0
t0 = time.monotonic()
httpcache.get_json = lambda *a, **k: (_ for _ in ()).throw(OSError("HTTP Error 429: Too Many Requests"))
mum.many(["X1"], 5)
chk(mum._NEXT[0] > t0 + 1.9 and "429" in mum.ERR[mum.OKX], f"hız sınırında bekler, sebep ekrana gider {mum.ERR}")
httpcache.get_json = e0
mum.many(["X1"], 5)
chk(mum.ERR[mum.OKX] == "", "düzelince hata silinir")
mum._USED.update({k: 0 for k in mum._USED})
mum._trim()
chk(not mum._R and not mum._USED, "kullanılmayan silinir")
print(f"{OK} geçti" + (f" · KALDI: {KALDI}" if KALDI else ""))
sys.exit(bool(KALDI))
