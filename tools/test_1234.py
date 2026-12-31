"""1.234.0: Simya birikimi 5 USDT'de gider; aktarım içindeki TL ↔ USDT çevirmesi önce limit, sonra piyasa. Sahte borsa, sanal saat:
her hata durumunda aynı para için ikinci emir verilmediği ve bakiyenin tuttuğu denetlenir. Ağ yok. Çalıştır: python3 tools/test_1234.py"""
import itertools, math, os, random, sys, time as _t
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import cevir as V, transfer as T

L = []
ok = lambda c, n: L.append((bool(c), n))


class Clock:
    now = 1.7985e9

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s

    def __getattr__(self, k):
        return getattr(_t, k)


CK = Clock()
V.time = T.time = CK


class Kopma(BaseException):
    """Süreç sert kapandı."""


class TR:
    """OKX TR: işlem + fon hesabı, USDT-TRY defteri. dolum: limit emrin kaç saniyede ne kadarının dolduğu (oran)."""
    ok, base = True, "tr"
    find_order, market = T.Ex.find_order, T.Ex.market

    def __init__(self, tl=0.0, usdt=0.0, fon_tl=0.0, fon_usdt=0.0, dolum=0.0, sure=10, hata=None, kay=0.0, lag=0):
        self.b = {("t", "TRY"): tl, ("t", "USDT"): usdt, ("f", "TRY"): fon_tl, ("f", "USDT"): fon_usdt}
        self.o, self.dolum, self.sure, self.hata, self.kay, self.lag = {}, dolum, sure, dict(hata or {}), kay, lag
        self.t0, self.say, self.moves, self.wd, self.gor = CK.now, [], [], [], []
        self.ask, self.bid = 46.01, 46.0

    # --- defter ---
    def _px(self):
        k = 1 + self.kay * min(1, (CK.now - self.t0) / 20)
        return round(self.ask * k, 3), round(self.bid * k, 3)

    def _froz(self, ccy):
        return sum(((x["sz"] - x["fill"]) * x["px"] if x["side"] == "buy" else (x["sz"] - x["fill"])) for x in self.o.values()
                   if x["state"] in ("live", "partially_filled") and (ccy == "TRY") == (x["side"] == "buy"))

    def _run(self):
        for x in self.o.values():
            if x["state"] in ("live", "partially_filled") and CK.now - x["ts"] >= self.sure and x["fill"] < x["sz"] * self.dolum:
                self._book(x, x["sz"] * self.dolum - x["fill"], x["px"], .001)
                x["state"] = "filled" if x["fill"] >= x["sz"] - 1e-9 else "partially_filled"

    def _book(self, x, q, px, fee):
        x["val"] += q * px
        x["fill"] += q
        if x["side"] == "buy":
            self.b["t", "TRY"] -= q * px
            self.b["t", "USDT"] += q * (1 - fee)
            x["fee"] += q * fee
        else:
            self.b["t", "USDT"] -= q
            self.b["t", "TRY"] += q * px * (1 - fee)
            x["fee"] += q * px * fee

    def _err(self, yer):
        """hata[yer] = [davranış, ...] sırayla tüketilir: ret · kayıp (istek işlendi, yanıt yok) · düşük (istek işlenmedi, yanıt yok) · kop (süreç kapandı)"""
        h = self.hata.get(yer) or []
        return h.pop(0) if h else None

    def _order(self, body):
        cl = body["clOrdId"]
        self.say.append((body["ordType"], body["side"], float(body["sz"]), cl))
        if cl in self.o:
            raise RuntimeError("1: failed [51016] duplicated clOrdId")
        yer = "limit" if body["ordType"] == "post_only" else "piyasa"
        e = self._err(yer)
        if e == "ret":
            raise RuntimeError("1: All operations failed [51008] insufficient")
        if e == "düşük":
            raise OSError("yanıt yok")
        a, b = self._px()
        x = {"side": body["side"], "ts": CK.now, "fill": 0.0, "val": 0.0, "fee": 0.0, "state": "live"}
        if yer == "limit":
            x.update(px=float(body["px"]), sz=float(body["sz"]))
            assert self.b["t", "TRY"] - self._froz("TRY") >= x["px"] * x["sz"] - 1e-6 if x["side"] == "buy" else self.b["t", "USDT"] - self._froz("USDT") >= x["sz"] - 1e-6, "limit: bakiye yetmez"
            if e == "geçti" or (x["side"] == "buy" and x["px"] >= a) or (x["side"] == "sell" and x["px"] <= b):
                x["state"] = "canceled"
        else:
            sz = float(body["sz"])
            if x["side"] == "buy":
                assert body["tgtCcy"] == "quote_ccy"
                if self.b["t", "TRY"] - self._froz("TRY") < sz - 1e-6 or sz / a < 1:
                    raise RuntimeError("1: failed [51008] insufficient / min")
                x.update(px=a, sz=sz / a)
            else:
                if self.b["t", "USDT"] - self._froz("USDT") < sz - 1e-6 or sz < 1:
                    raise RuntimeError("1: failed [51020] min / insufficient")
                x.update(px=b, sz=sz)
            self._book(x, x["sz"], x["px"], .0022)
            x["state"] = "filled"
        self.o[cl] = x
        if e == "kayıp":
            raise OSError("yanıt kayboldu")
        if e == "kop":
            raise Kopma()
        return [{"ordId": cl, "sCode": "0"}]

    def _view(self, cl):
        x = self.o[cl]
        return {"clOrdId": cl, "ordId": cl, "state": x["state"], "accFillSz": str(x["fill"]), "avgPx": str(x["val"] / x["fill"] if x["fill"] else ""),
                "fee": str(-x["fee"]), "feeCcy": "USDT" if x["side"] == "buy" else "TRY"}

    # --- istekler ---
    def req(self, m, p, body=None):
        self._run()
        if p == "/api/v5/trade/order":
            return self._order(body)
        if p == "/api/v5/trade/cancel-order":
            e, x = self._err("iptal"), self.o.get(body["clOrdId"])
            if e == "düşük":
                raise OSError("yanıt yok")
            if e == "asılı":
                return [{}]  # borsa "tamam" dedi ama emir durmuyor
            if not x or x["state"] in V.END:
                raise RuntimeError("1: failed [51400] already filled or canceled")
            x["state"] = "canceled"
            if e == "kayıp":
                raise OSError("yanıt kayboldu")
            return [{}]
        if p.startswith("/api/v5/trade/order?"):
            if self._err("sor"):
                raise OSError("okunamadı")
            cl = p.split("clOrdId=")[1]
            if cl not in self.o:
                raise RuntimeError("51603: Order does not exist")
            return [self._view(cl)]
        if "orders-pending" in p:
            if self._err("bekleyen"):
                raise OSError("okunamadı")
            return [{**self._view(c)} for c, x in self.o.items() if x["state"] in ("live", "partially_filled")]
        if "ticker" in p:
            a, b = self._px()
            return [{"askPx": str(a), "bidPx": str(b)}]
        if "instruments" in p:
            return [{"tickSz": "0.001"}]
        if "withdrawal-history" in p:
            return []
        if "deposit-history" in p:
            return self.gor
        raise AssertionError(p)

    def trading(self, ccy):
        self._run()
        return self.b["t", ccy] - self._froz(ccy)

    def funding(self, ccy, total=False):
        return self.b["f", ccy]

    def move(self, ccy, amt, frm, to, cid=None):
        h = {"6": "f", "18": "t"}
        assert self.b[h[frm], ccy] - (self._froz(ccy) if frm == "18" else 0) >= amt - 1e-6, f"aktarım bakiyesi yetmez {ccy} {amt}"
        amt = math.floor(amt * 1e6) / 1e6  # gerçek istemci gibi aşağı yuvarlar
        self.b[h[frm], ccy] -= amt
        self.b[h[to], ccy] += amt
        self.moves.append((ccy, round(amt, 2), cid))
        if self._err("tasi") == "kop":
            raise Kopma()

    def moved(self, cid):
        return True if any(c == cid for _, _, c in self.moves) else None

    def move_done(self, cid):
        if self._err("durum"):
            raise OSError("okunamadı")
        return bool(self.moved(cid))

    def deger(self):
        return sum(v / (46.0 if c == "TRY" else 1) for (_, c), v in self.b.items())


class N:
    def __init__(self):
        self.x = []

    def add(self, *a, **k):
        self.x.append(a)


T._rate = lambda: 46.0
T._send = lambda ex, side, addr, dest, amt, job, X: (ex.wd.append(round(amt, 2)), job.update(stage="sent"))


def yeni_surec():
    V.S.update(clean=False, unsure=0.0, stop=False)
    V.S["try"] = 0.0


def kos(ex, job, bitti, sn=1500, spot=0.0):
    """Aktarım işini 5 sn'de bir ilerletir; sert kapanmada kayıt son yazılan hâline döner (deepcopy)."""
    import copy
    n, X = N(), {"jobs": [job], "log": [], "day_sum": 0, "g_base": 100}
    son = CK.now + sn
    g = type("G", (), {"ok": True, "chain": lambda s: ("a", 0, 1)})()
    while CK.now < son and not bitti(X["jobs"][0]):
        snap = copy.deepcopy(X)
        try:
            T._run_jobs(snap, {"tr": ex, "g": g}, {"daily_max": 1e4}, {"live": {"cash": spot}}, n, CK.now)
            X = snap
        except Kopma:
            yeni_surec()
            CK.sleep(60)
        CK.sleep(5)
    return X, n


def al(amt=100.0, src="bos", **k):
    yeni_surec()
    ex = TR(**{"tl": 0.0, "fon_tl": 5000.0, **k})
    d0 = ex.deger()
    X, n = kos(ex, {"id": "j1", "dir": "tr2g", "amt": amt, "src": src, "ts": CK.now * 1000, "stage": "new"}, lambda j: j["stage"] in ("sent", "failed"), 9000)
    return ex, X["jobs"][0], n, d0 - ex.deger()


gider = lambda d: round(d, 3)
# --- alış: olağan yollar ---
ex, j, n, d = al(dolum=1.0)
ok(j["stage"] == "sent" and ex.wd == [100.0] and [s[0] for s in ex.say] == ["post_only"], f"limit dolarsa piyasa emri yok {ex.say}")
ok(ex.b["f", "USDT"] >= 100 and d < .14, f"limit gideri düşük {gider(d)}")
ok(j["clim"] == j["ctot"] and .09 < j["cfee"] < .11, f"ücret kaydı {j.get('cfee')} {j.get('clim')} {j.get('ctot')}")
ex, j, n, d = al(dolum=0.0)
ok(j["stage"] == "sent" and [s[0] for s in ex.say] == ["post_only", "market"] and d < .28, f"dolmazsa hepsi piyasa {ex.say} {gider(d)}")
ex, j, n, d = al(dolum=.6)
ok(j["stage"] == "sent" and len(ex.say) == 2 and ex.say[1][2] / 46.01 < 42 and .1 < d < .22, f"kısmi: yalnız kalan piyasadan {ex.say} {gider(d)}")
t0 = CK.now
ex, j, n, d = al(amt=5, dolum=0)
ok(CK.now - t0 < 90 and j["stage"] == "sent", f"bekleme sınırlı {CK.now - t0}")
ex, j, n, d = al(usdt=200.0, dolum=0)
ok(not ex.say and j["stage"] == "sent", "USDT varsa çevirme yok")
ex, j, n, d = al(dolum=.995)
ok(j["stage"] == "sent" and ex.b["f", "USDT"] >= 100 - 1e-6, f"kuruşluk eksik {ex.say}")
ex, j, n, d = al(dolum=.98)
ok(j["stage"] == "sent" and all(s[0] != "market" or s[2] / 46.01 >= 1 for s in ex.say), f"kalan en küçük emirden azsa en küçük emir {ex.say}")
ok(ex.say and ex.say[0][3] == T.cl_id({"id": "j1"}, "a0") and len(ex.say[0][3]) <= 32, "kimlik işten")

# --- fiyat ---
ex, j, n, d = al(dolum=0, kay=.01)
ok(j["stage"] == "sent" and all(s[0] == "post_only" for s in ex.say[:1]) and ex.say[1][0] == "post_only", f"kur kaçarsa önce yeniden limit {ex.say}")
ex, j, n, d = al(dolum=0, kay=.002)
ok([s[0] for s in ex.say] == ["post_only", "market"], "küçük oynama: piyasa")

# --- hata durumları: hepsi tek tek ve ikili ---
ALIS = [("limit", x) for x in ("ret", "kayıp", "düşük", "kop", "geçti")] + [("piyasa", x) for x in ("kayıp", "düşük", "kop")] + [("iptal", x) for x in ("kayıp", "düşük", "asılı")] + [("bekleyen", "x")]
SOR = [("sor", ["x"] * k) for k in (1, 3, 12, 40)]


def denetle(ad, ex, j, d, amt=100.0):
    lim = sum(1 for x in ex.o.values() if x["state"] in ("live", "partially_filled"))
    ok(j["stage"] == "sent" and ex.wd == [amt], f"{ad}: aktarım bir kez {j['stage']} {j.get('msg')} {ex.wd}")
    ok(not lim, f"{ad}: borsada duran emir kalmaz")
    ok(sum(x["fill"] for x in ex.o.values()) <= amt * 1.03 + 1.2, f"{ad}: aynı para iki kez çevrilmez {[(s[0], round(s[2], 1)) for s in ex.say]}")
    ok(d < amt * .0032 + .02, f"{ad}: gider bugünkünden kötü değil {gider(d)}")
    ok(len({s[3] for s in ex.say}) == len(ex.o) or len(ex.o) < len(ex.say), f"{ad}: kimlik")


for dolum in (0.0, .6, 1.0):
    for (y, h) in ALIS:
        ex, j, n, d = al(dolum=dolum, hata={y: [h]})
        denetle(f"alış dolum {dolum} {y}/{h}", ex, j, d)
    for y, h in SOR:
        ex, j, n, d = al(dolum=dolum, hata={y: list(h)})
        denetle(f"alış dolum {dolum} sorgu x{len(h)}", ex, j, d)
for (a, b) in itertools.product(ALIS, ALIS):
    h = {}
    for y, x in (a, b):
        h.setdefault(y, []).append(x)
    ex, j, n, d = al(dolum=.5, hata=h)
    denetle(f"alış {a}+{b}", ex, j, d)
rnd = random.Random(7)
for i in range(400):
    h = {}
    for _ in range(rnd.randint(1, 5)):
        y, x = rnd.choice(ALIS + [("sor", "x")] * 3)
        h.setdefault(y, []).append(x)
    amt = round(rnd.choice((2, 5, 20, 100)) * rnd.uniform(.9, 1), 2)
    ex, j, n, d = al(amt=amt, dolum=rnd.choice((0, .3, .97, 1)), sure=rnd.choice((3, 20, 40)), hata=h)
    denetle(f"rastgele {i} {h}", ex, j, d, amt)

# borsa piyasa emrini açıkça almazsa: bugünkü gibi iş düşer, para yerinde
ex, j, n, d = al(dolum=0, hata={"piyasa": ["ret"]})
ok(j["stage"] == "failed" and not ex.wd and d < .01, f"piyasa reddi: iş düşer {j.get('msg')}")

# oturum kapanırken beklenmez
yeni_surec()
V.S["stop"] = True
ex, t0 = TR(tl=5000.0), CK.now
V.buy(ex, {"id": "q"}, 100, 4650)
ok(CK.now - t0 < 5 and [s[0] for s in ex.say] == ["post_only", "market"], f"oturum kapanırken limit beklemez {CK.now - t0}")
V.S["stop"] = False

# kullanıcının / masanın duran emrine dokunulmaz
yeni_surec()
ex = TR(tl=5000.0)
ex.o["msl123"] = {"side": "buy", "ts": CK.now, "fill": 0.0, "val": 0.0, "fee": 0.0, "state": "live", "px": 40.0, "sz": 5.0}
V.sweep(ex)
ok(ex.o["msl123"]["state"] == "live" and V.S["clean"], "yabancı emir yerinde")


# --- satış (Global → TR) ---
def sat(got=100.0, spot_tl=300.0, **k):
    yeni_surec()
    ex = TR(**{"tl": spot_tl, "fon_usdt": got, **k})
    ex.gor = [{"txId": "t", "depId": "d", "amt": str(got), "state": "2", "ts": str(int(CK.now * 1000))}]
    X, n = kos(ex, {"id": "s1", "dir": "g2tr", "amt": got, "src": "bos", "ts": CK.now * 1000, "sent_ts": CK.now * 1000, "stage": "arriving", "txId": "t"}, lambda j: j["stage"] == "done", spot=spot_tl)
    return ex, X["jobs"][0], n, X


ex, j, n, X = sat(dolum=1.0)
ok(j["stage"] == "done" and [s[0] for s in ex.say] == ["post_only"] and abs(ex.b["f", "TRY"] - 100 * 46.001 * .999) < 1, f"satış limit {ex.b}")
ok(abs(ex.b["t", "TRY"] - 300) < .02, f"Spot'un TL'sine dokunulmaz {ex.b}")
ok(X["g_base"] == 0, "Global tabanı bir kez düşer")
ex, j, n, X = sat(dolum=0.0)
ok([s[0] for s in ex.say] == ["post_only", "market"] and abs(ex.b["f", "TRY"] - 4600 * .9978) < 1, f"satış piyasa {ex.b}")
ex, j, n, X = sat(dolum=0.0, kay=-.01)
ok(j["stage"] == "done" and abs(ex.b["t", "USDT"] - 100) < 1e-6 and any("çevrilemedi" in str(x) for x in n.x), f"kur düştüyse USDT kalır, söylenir {n.x}")
ex, j, n, X = sat(dolum=.5, kay=-.01, sure=2)
ok(j["stage"] == "done" and ex.b["f", "TRY"] > 2200 and any("USDT olarak duruyor" in str(x) for x in n.x), f"yarısı satıldıysa TL'si Nakit'e {n.x}")
ex, j, n, X = sat(dolum=.5, hata={"piyasa": ["ret"]})
ok(j["stage"] == "done" and ex.b["f", "TRY"] > 2200 and abs(ex.b["t", "TRY"] - 300) < .02, "piyasa reddi: satılanın TL'si gelir")
for dolum in (0.0, .6, 1.0):
    for (y, h) in ALIS + [("tasi", "kop"), ("sor", "x"), ("durum", "x")]:
        ex, j, n, X = sat(dolum=dolum, hata={y: [h]})
        q = sum(x["fill"] for x in ex.o.values())
        ad = f"satış dolum {dolum} {y}/{h}"
        ok(j["stage"] == "done" and 99.9 < q <= 100.0 + 1e-6, f"{ad}: bir kez satılır {q} {j.get('msg')} {ex.say}")
        ok(ex.b["f", "TRY"] > 4580 and ex.b["t", "TRY"] >= 299.9, f"{ad}: TL Nakit'te, Spot'unki yerinde {ex.b}")
        ok(not any(x["state"] in ("live", "partially_filled") for x in ex.o.values()), f"{ad}: duran emir yok")
for (a, b) in itertools.product(ALIS + [("sor", "x"), ("tasi", "kop"), ("durum", "x")], repeat=2):
    h = {}
    for y, x in (a, b):
        h.setdefault(y, []).append(x)
    ex, j, n, X = sat(dolum=.5, hata=h)
    q = sum(x["fill"] for x in ex.o.values())
    ok(j["stage"] == "done" and q <= 100 + 1e-6 and ex.b["t", "TRY"] >= 299.9 and X["g_base"] == 0, f"satış {a}+{b} {q} {ex.b}")

# --- bağımsız denetimin bulguları ---
def tek(ex, jobs, bitti, sn=1500, spot=0.0, once=None):
    """Birden çok işi birlikte yürütür (sert kapanma yok)."""
    n, X, son = N(), {"jobs": jobs, "log": [], "day_sum": 0, "g_base": 100}, CK.now + sn
    g = type("G", (), {"ok": True, "chain": lambda s: ("a", 0, 1)})()
    while CK.now < son and not bitti(X):
        T._run_jobs(X, {"tr": ex, "g": g}, {"daily_max": 1e4}, {"live": {"cash": spot}}, n, CK.now)
        if once:
            once(X)
        CK.sleep(5)
    return X, n


yeni = lambda i, amt, **k: {"id": i, "dir": "tr2g", "amt": amt, "src": "bos", "ts": CK.now * 1000, "stage": "new", **k}
from bot import meme_aktar as _MA
_run0, _MA.run = _MA.run, lambda *a: None  # Simya adımı bekliyor
# 2: bütün boş TL gidiyor, limit neredeyse tam doldu: iş beklemez, tutar en çok %3 / 1,03 USDT iner; 7: Spot'un TL'sine taşmaz
for amt in (5, 10, 20, 50, 100, 1000):
    for d in range(500, 1001, 25 if amt < 1000 else 100):
        for src in ("bos", "split"):
            for spot in (0.0, 5000.0):
                yeni_surec()
                tl = round(amt * 46 * 1.006 + 1.01, 2)
                ex = TR(tl=spot, fon_tl=tl, dolum=d / 1000)
                X, n = tek(ex, [yeni("j1", amt, src=src, dep={"tl": tl}, next="j2"), {"id": "j2", "dir": "g2m", "amt": amt, "stage": "new", "wait": True, "via": "tr", "ts": CK.now * 1000}],
                           lambda X: X["jobs"][0]["stage"] != "new", spot=spot)
                j = X["jobs"][0]
                ok(j["stage"] == "sent" and ex.wd and ex.wd[0] >= min(amt * .965, amt - 1.05) - .01, f"boş TL tam yetiyor {amt} {src} dolum {d}: takılmaz {j.get('msg')} {ex.wd}")
                ok(ex.b["t", "TRY"] >= spot - .02, f"Spot'un TL'sine taşmaz {amt} {d} {spot} {ex.b}")
                ok(src == "split" or X["jobs"][1]["amt"] == j["amt"], "zincirin sonraki adımı aynı tutarı bekler")
_MA.run = _run0
# 8: Spot'un TL'si yetse de Nakit'teki boş TL kullanılır
ex, j, n, d = al(tl=9000.0)
yeni_surec()
ex = TR(tl=9000.0, fon_tl=6000.0)
X, n = tek(ex, [yeni("j1", 100)], lambda X: X["jobs"][0]["stage"] != "new", spot=9000.0)
ok(ex.b["t", "TRY"] >= 9000 and ex.b["f", "TRY"] < 1400, f"Spot'un TL'si yerinde {ex.b}")
# ikinci denetim: aktarımın yuvarlaması ve oynayan kur işi bekletmez; Nakit doluyken tutar inmez
rnd2, kur0 = random.Random(11), T._rate
for i in range(300):
    yeni_surec()
    toz, src, art = rnd2.random(), rnd2.choice(("bos", "bot", "split")), rnd2.choice((0, .001, .003))
    T._rate = lambda t0=CK.now, a=art: 46.0 + a * int((CK.now - t0) / 60)
    ex, t0 = TR(tl=toz, fon_tl=20000.0, dolum=rnd2.choice((0, .5, .992, 1))), CK.now
    X, n = tek(ex, [yeni("j1", 100.0, src=src, dep={"tl": 4700})], lambda X: X["jobs"][0]["stage"] != "new", sn=3600)
    ok(ex.wd == [100.0] and CK.now - t0 < 200, f"yuvarlama / kur işi bekletmez {src} {art} {ex.wd} {CK.now - t0} {X['jobs'][0].get('msg')}")
for i in range(100):  # Hepsi: bütün boş TL, kur yükseliyor
    yeni_surec()
    T._rate = lambda t0=CK.now, a=rnd2.choice((.001, .01)): 46.0 + a * int((CK.now - t0) / 4)
    ex, t0 = TR(tl=rnd2.random(), fon_tl=rnd2.uniform(500, 9000), dolum=rnd2.choice((0, .5, .97, 1))), CK.now
    X, n = tek(ex, [yeni("j1", 1.0, pct=100)], lambda X: X["jobs"][0]["stage"] != "new", sn=3600)
    ok(X["jobs"][0]["stage"] == "sent" and CK.now - t0 < 300, f"Hepsi kur yükselirken takılmaz {CK.now - t0} {X['jobs'][0].get('msg')} {ex.b}")
T._rate = kur0
# 1: satışın TL'si taşındı, süreç kapandı, borsa "bilinmiyor" / "sürüyor" dedi: ikinci kez taşınmaz
for k in (1, 3, 20):
    ex, j, n, X = sat(spot_tl=5000.0, dolum=1.0, hata={"tasi": [None, "kop"], "durum": [None] + ["x"] * k})
    ok(abs(ex.b["t", "TRY"] - 5000) < .02 and sum(c == "TRY" for c, _, _ in ex.moves) == 1, f"TL iki kez taşınmaz x{k} {ex.b} {ex.moves}")
E = T.Ex("https://x", "YOK")
for yanit, want in (([{"clientId": "a", "state": "success"}], True), ([{"clientId": "a", "state": "failed"}], False), ([], False), ([{"clientId": "a", "state": "pending"}], None),
                    (OSError("x"), None), (RuntimeError("50013: busy"), None), (RuntimeError("58129: yok"), False)):
    def req(*a, _y=yanit, **k):
        if isinstance(_y, Exception):
            raise _y
        return _y
    E.req = req
    try:
        r = E.move_done("a")
    except OSError:
        r = None
    ok(r is want, f"aktarım durumu {yanit} {r}")
# 3: bir işin iptali kesinleşmedi, aynı turda başka iş çevirdi: "temiz" sayılmaz, iptal edilen işin emri sweep ile düşer
yeni_surec()
ex = TR(fon_tl=20000.0, hata={"iptal": ["asılı"]})
def vazgec(X):
    if X["jobs"][0].get("net_ts"):
        X["jobs"][0]["stage"] = "failed"
X, n = tek(ex, [yeni("j1", 100), yeni("j2", 50)], lambda X: X["jobs"][1]["stage"] != "new", once=vazgec)
tek(ex, [], lambda X: False, sn=200)
ok(X["jobs"][0]["stage"] == "failed" and X["jobs"][1]["stage"] == "sent" and not any(x["state"] == "live" for x in ex.o.values()), f"duran emir kalmaz {ex.o}")
# 4a, 4b: bakiye geç görünür
class Gec(TR):
    ek = 6.0

    def trading(self, ccy):
        v = super().trading(ccy)
        t = getattr(self, "son", {})
        if v > t.get(ccy, (0, 0))[0] + .01 and CK.now - t.setdefault(ccy + "t", CK.now) < self.ek and ccy == "USDT":
            return t.get(ccy, (0, 0))[0]
        t.pop(ccy + "t", None)
        t[ccy] = (v, 0)
        self.son = t
        return v
for ek in (1.0, 3.0):
    yeni_surec()
    ex = Gec(tl=300.0, usdt=5.0, fon_usdt=100.0, dolum=.4)
    ex.ek, ex.son = ek, {"USDT": (5.0, 0)}
    ex.gor = [{"txId": "t", "depId": "d", "amt": "100", "state": "2", "ts": str(int(CK.now * 1000))}]
    X, n = tek(ex, [{"id": "s1", "dir": "g2tr", "amt": 100.0, "src": "bos", "ts": CK.now * 1000, "sent_ts": CK.now * 1000, "stage": "arriving", "txId": "t"}], lambda X: X["jobs"][0]["stage"] == "done", spot=300.0)
    q = sum(x["fill"] for x in ex.o.values())
    ok(q > 99.9 or any("çevrilmedi" in str(x) for x in n.x), f"geç bakiye {ek}: hepsi satılır ya da söylenir {q} {n.x}")
# 4c: satıştan sonra okunamayan borsa: "USDT duruyor" denmez
ex, j, n, X = sat(dolum=1.0, hata={"sor": [None] * 6 + ["x"] * 900})
ok(j["stage"] == "done" and not any("USDT TR'de duruyor" in str(x) for x in n.x), f"yanlış yer söylenmez {n.x}")
# meşgul yanıtı ret değildir
class Mesgul(TR):
    k = 1

    def _order(self, body):
        if self.k and body["ordType"] == self.tur:
            self.k -= 1
            if self.gec:
                super()._order(body)
                self.gizli = CK.now + 40
            raise RuntimeError("50013: System busy")
        return super()._order(body)

    def find_order(self, inst, cl):
        if CK.now < getattr(self, "gizli", 0):
            return None
        return super().find_order(inst, cl)
for tur in ("post_only", "market"):
    for gec in (0, 1):
        yeni_surec()
        ex = Mesgul(fon_tl=5000.0, dolum=.5)
        ex.tur, ex.gec = tur, gec
        X, n = tek(ex, [yeni("j1", 100)], lambda X: X["jobs"][0]["stage"] != "new")
        ok(X["jobs"][0]["stage"] == "sent" and sum(x["fill"] for x in ex.o.values()) < 103.5, f"meşgul {tur} {gec}: iki kez alınmaz {[(s[0], s[2]) for s in ex.say]} {X['jobs'][0].get('msg')}")
# 5: duran emirler hiç okunamıyor: 15 dk sonra bir kez söylenir, aktarım sürer
yeni_surec()
ex = TR(fon_tl=5000.0, hata={"bekleyen": ["x"] * 9999})
t0 = CK.now
X, n = tek(ex, [yeni("j1", 100)], lambda X: X["jobs"][0]["stage"] != "new", sn=3000)
ok(X["jobs"][0]["stage"] == "sent" and 850 < CK.now - t0 < 1200 and sum("duran emir" in str(x) for x in n.x) == 1, f"sonsuza dek beklemez {CK.now - t0} {n.x}")
# 6: piyasa emri reddedildi, limit yarısını almıştı: söylenir
ex, j, n, d = al(dolum=.6, hata={"piyasa": ["ret"]})
ok(j["stage"] == "failed" and "çevrilen 60." in j["msg"], f"alınan USDT söylenir {j['msg']}")
ok("sonucu okunamadı" in T._cv_left({"cvw": 1, "net_ts": 1}) and T._cv_left({}) == "", "sonucu bilinmeyen emir söylenir")

# --- Simya birikimi 5 USDT ---
T._mpay_wallet = lambda: (True, "")
G = {"g": type("E", (), {"ok": True})()}


def pay(acc, **e):
    X = {"jobs": [], "log": [], "day_sum": 0, "mpay": {"acc": acc, "sent": 0, "n": 0, "keys": ["d"], "ids": [], "hist": [], "on_ts": 1, **e}}
    T._mpay_step(X, {"money": {}}, {"meme_on": True, "meme_pct": 10, "daily_max": 1e4}, G, N(), CK.now, False)
    return X


X = pay(4.99)
ok(not X["jobs"] and "5 USDT olunca" in X["mpay"]["why"] and T.MRES["v"] == 4.99, f"5'in altı bekler, para ayrılmış {X['mpay']['why']} {T.MRES}")
X = pay(5.0)
ok([j["amt"] for j in X["jobs"]] == [5.0] and X["mpay"]["acc"] == 0 and T.MRES["v"] == 5.0, "5'te gider, iki kez sayılmaz")
X = pay(3.2, fail_ts=1, min=1)
ok(not X["jobs"] and X["mpay"]["acc"] == 3.2, "eski sürümden kalan birikim silinmez, 5'e kadar bekler")
ok(T._mpay_public(X, {"meme_on": True, "meme_pct": 10})["min"] == 5, "ekrana 5 gider")
bad = [n for c, n in L if not c]
print("\n".join("EKSİK " + b for b in bad[:12]) or f"{len(L)} kontrol geçti", f"· {len(bad)} eksik" if bad else "")
sys.exit(1 if bad else 0)
