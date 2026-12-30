"""1.194.0: hissede kademeli kâr alma kapalı. Yeni pozisyonda kademe satışı yok; değişiklikten önce açılmış pozisyonda
kendiliğinden satış yok ve koruma (başa baş, 3 ATR iz) düşmez. Kripto kademeleri aynı. Çalıştır: python3 tools/test_hisse_kademe.py"""
import copy, os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import kaldirac as K, kaldirac_gercek as G

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


cfg = {**K.DEFAULT, **K.CORE, "sl_atr": 8.0, "tp_atr": 18.0, "lad_on": True}
OLD = {**cfg, "lad_h_steps": ((2.0, 0.33), (4.0, 0.66))}
K.HISSE = G.HISSE = {"NVDA"}


def pos(s=1, **k):
    return {"side": s, "entry": 100.0, "atr": 1.0, "qty": 10.0, "margin": 333.0, "stop": 100 - s * 8.0, "tp": 100 + s * 18.0,
            "ts": 0, "now": 100.0, "why": "test", "liq": 0, **k}


def desk(c="NVDA", s=1, **k):
    L = K.new_state(cfg)
    L["lad_ver"] = K.LAD_VER
    L["positions"][c] = pos(s, **k)
    return L


def walk(L, c, xs, cf=cfg):
    """Fiyat dizisini yürütür: (stop geçmişi, kademe satışı sayısı, kapanış sebebi)."""
    st, p = [], L["positions"][c]
    for i, x in enumerate(xs):
        if c not in L["positions"]:
            break
        K._manage(L, c, p, x, i + 1, cf)
        st.append(p["stop"])
    ev = L.get("ev") or []
    return st, sum(e[0] == "part" for e in ev), next((e[2] for e in ev if e[0] == "close"), None)


chk(K.lad_of({}, "NVDA")[0] == () and K.lad_want(50, ()) == 0, "hissede kademe listesi boş, boş liste kripto kademesine düşmez")
chk(K.lad_of({}, "BTC")[0] == ((4.0, .5), (10.0, .75)), "kripto kademeleri aynı")

# 1) yeni hisse pozisyonu: satış yok, olağan iz (8 ATR), kademe kapalı motorla birebir aynı
for s in (1, -1):
    xs = [100 + s * v for v in (1.9, 2.1, 4.2, 10.5, 15.0, 7.1)]
    a = walk(desk(s=s), "NVDA", xs)
    b = walk(desk(s=s), "NVDA", xs, {**cfg, "lad_on": False})
    chk(a == b and a[1] == 0, f"yeni hisse pozisyonunda kademe satışı olmamalı ({s})")
    chk(abs(a[0][3] - (100 + s * 2.5)) < 1e-9, f"olağan iz 8 ATR ({a[0][3]})")

# 2) kademesi satılmış açık pozisyon: rastgele yollarda satış yok, stop hiç gevşemez, eski düzenle aynı stop ve aynı çıkış
rnd = random.Random(5)
for i in range(400):
    s = rnd.choice((1, -1)); sold = rnd.choice((.33, .66))
    st0 = 100 + s * rnd.choice((.2, 1.5))
    x, xs = 100 + s * rnd.uniform(2.1, 4.4), []
    for _ in range(80):
        x += rnd.gauss(0, .6); xs.append(x)
    K.LAD_SKIP.clear()
    L = desk(s=s, sold=sold, stop=st0, trailed=True)
    n = walk(L, "NVDA", xs)
    o = walk(desk(s=s, sold=sold, stop=st0, trailed=True), "NVDA", xs, OLD)
    if n[1] or n[0] != o[0] or n[2] != o[2]:
        chk(False, f"yol {i}: satış {n[1]}, stop/çıkış eski düzenden farklı"); break
    if any(s * (b - a) < -1e-9 for a, b in zip([st0] + n[0], n[0])):
        chk(False, f"yol {i}: stop gevşedi"); break
else:
    chk(True, "")
L = desk(sold=.33, stop=100.2, trailed=True); p = L["positions"]["NVDA"]
K._manage(L, "NVDA", p, 106.0, 1, cfg)
chk(abs(p["stop"] - 103.0) < 1e-9 and p["qty"] == 10, f"satılmış pozisyonda 3 ATR iz sürer, yeni satış yok ({p['stop']})")

# 3) satışsız geçilmiş ya da hiç satmamış, kârdaki açık pozisyon: satış yok, stop gevşemez
for k in (dict(sold=.33, lad_pass=True, stop=95.0), dict(stop=97.0, now=105.0)):
    r = walk(desk(**k), "NVDA", [105.0, 104.0, 110.0, 106.0])
    chk(r[1] == 0 and min(r[0]) >= k["stop"], f"açık pozisyon satışsız sürer {k}")

# 4) bot yeniden başlar (tam tur, gerçek masa kaydıyla): olay yalnız stop ilerletme olabilir, kayıt aynı kalır
for ver in (K.LAD_VER, None):   # None: kademe geçişi hiç yapılmamış eski kayıt
    L = desk(sold=.33, stop=100.2, trailed=True, now=105.0)
    L["positions"]["BTC"] = pos(now=103.0)
    if ver is None:
        L.pop("lad_ver")
    st = copy.deepcopy({"lev": L, "levr": {"pos": {"NVDA": {"contracts": 2.0, "c0": 3.0, "lad_n": 1}, "BTC": {"contracts": 3.0}}}})
    K._SNAP.update(ts=int(time.time() * 1000) + (0 if ver else 1), px={"NVDA": 105.0, "BTC": 103.0}, c={}, bar=K.BAR)
    K._TH.update(last=time.time() + 99)   # ağdan veri çekilmesin
    K.step(st, {"lev": {**cfg, "on": True, "coins": ["NVDA", "BTC"]}})
    q = st["lev"]["positions"]["NVDA"]
    chk({e[0] for e in st["lev"].get("ev") or []} <= {"trail"}, f"yeniden başlamada satış olayı yok {st['lev'].get('ev')}")
    chk(q["sold"] == .33 and not q.get("lad_pass") and q["stop"] >= 102.0 - 1e-9 and q["qty"] == 10, f"satılmış pay ve sıkı iz korunur {q}")

# 5) gerçek masa: iz olayı kademesi satılmış pozisyonda sıkı stopu taşır, emir vermez
class FD:
    moved, orders = [], []

    def move_stop(self, c, ns, side=None):
        self.moved.append(ns); return True

    def reduce(self, *a):
        self.orders.append(a); raise AssertionError("satış emri olmamalı")


R = G._new({})
R["pos"]["NVDA"] = {**G.R_pos(1, 100.0, 2.0, 1.0, 5, 100.2, 118.0, "test", ts=1), "lad_n": 1, "c0": 3.0}
L = desk(sold=.33, stop=100.2, trailed=True)
K._manage(L, "NVDA", L["positions"]["NVDA"], 106.0, 1, cfg)
for e in L["ev"]:
    chk(e[0] == "trail", f"yalnız stop olayı {e}")
    G._trail(FD(), R, e)
chk(abs(R["pos"]["NVDA"]["stop"] - 103.0) < 1e-9 and not FD.orders, f"borsadaki stop ileri gider ({R['pos']['NVDA']['stop']})")

# 6) ekran: hissede kademe çentiği yok, gerçekten satılmış pay görünür; kriptoda çentikler durur
st = {"lev": L}
chk(G._lad_pub(st, "NVDA", R["pos"]["NVDA"]) == ([], .33) and G._got(st, "NVDA", R["pos"]["NVDA"]) == .33, "ekran bilgisi")
L2 = desk("BTC"); chk(len(G._lad_pub({"lev": L2}, "BTC", {"side": 1, "entry": 100.0})[0]) == 2, "kripto çentikleri")

# 7) kripto değişmedi
L = desk("BTC"); r = walk(L, "BTC", [104.1, 110.1])
chk(r[1] == 2 and abs(L["positions"]["BTC"]["sold"] - .75) < 1e-9, "kripto 4 / 10 ATR kademeleri satar")

# 8) borsada elle açılıp katılan hisse: kademe yok, hata yok
L = desk(); L["positions"].clear(); L["hand_req"] = {"NVDA": {"side": 1, "entry": 100.0, "qty": 1}}
rows = [(i, 100.5, 99.5, 100.0, 1.0) for i in range(60)]
K._hand_take(L, {"c": {"NVDA": rows}}, {"NVDA": 105.0}, 1, cfg)
q = L["positions"].get("NVDA") or {}
chk(q and not q["sold"] and not q.get("lad_pass"), f"elle katılan hisse {q}")

print(f"{ok}/{ok + len(bad)} geçti")
for b in bad:
    print("KALDI:", b)
sys.stdout.flush()
os._exit(1 if bad else 0)  # arka planda ağ okuyan iş parçacığı sürerken olağan kapanış bazen çöküyor (1.221.0)
