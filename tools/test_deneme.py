"""Deneme masası (bot.deneme): kapalı ve bütçesizken hiçbir şey yapmaz; açıkken yalnız kendi parasıyla, Futures'ı, aktarımları ve
portföy frenini etkilemeden çalışır. Sahte OKX (istek düzeyinde) kullanılır; ağ yok.
Çalıştır: python3 tools/test_deneme.py"""
import os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import config, deneme as T, gspot, haber, kaldirac_gercek as G, port, settings, transfer

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


CLOCK = {"t": 1_800_000_000.0 // 900 * 900 + 10}  # mum kapanışından 10 sn sonra
time.time = lambda: CLOCK["t"]


def _sleep(s):
    CLOCK["t"] += s


time.sleep = _sleep
transfer._pace = lambda *a: None
haber.banned = lambda i: (False, "")
G.funding = lambda c: None
gspot.PHYS.update(v=0.0, busy=False, n=0, adj=0.0)
gspot.FUNDRES["v"] = transfer.MRES["v"] = transfer.HOLD["v"] = 0.0
CT = {"BTC": .01, "ETH": .1, "SOL": 1, "HYPE": 1, "XRP": 100, "ZEC": 1, "DOGE": 1000, "CL": 1, "BZ": 1}
PX0 = {"BTC": 90000, "ETH": 3000, "SOL": 150, "HYPE": 30, "XRP": 2, "ZEC": 400, "DOGE": .15, "CL": 65, "BZ": 70}


LEVER = {}  # coin -> sözleşmenin en yüksek kaldıracı (yoksa 50)


class Okx:
    """OKX'in vadeli + aktarım uçlarının küçük benzetimi (net pozisyon, yalıtılmış teminat)."""
    def __init__(s, fund=0.0, trade=0.0):
        s.f, s.t, s.px = fund, trade, dict(PX0)
        s.pos, s.algo, s.orders, s.hist, s.moves, s.lev, s.calls = {}, {}, [], {}, {}, {}, []
        s.fail, s.n = {}, 0

    def upl(s, c):
        p = s.pos[c]
        return p["n"] * CT[c] * (s.px[c] - p["avg"])

    def eq(s):
        return s.t + sum(p["m"] + s.upl(c) for c, p in s.pos.items())

    def shut(s, c, typ="2"):
        p = s.pos.pop(c)
        u = p["n"] * CT[c] * (s.px[c] - p["avg"])
        fee = abs(p["n"]) * CT[c] * s.px[c] * .0005
        s.t += p["m"] + u - fee
        s.algo.pop(c, None)
        s.hist[c] = {"uTime": str(int(time.time() * 1000)), "realizedPnl": str(u - fee + p["r"]), "closeAvgPx": str(s.px[c]), "type": typ}

    def tick(s, c, px):
        """Fiyat değişir; borsadaki stop / hedef çalışır."""
        s.px[c] = px
        a, p = s.algo.get(c), s.pos.get(c)
        if a and p:
            sd = 1 if p["n"] > 0 else -1
            if a.get("sl") and sd * (px - a["sl"]) <= 0 or a.get("tp") and sd * (px - a["tp"]) >= 0:
                s.shut(c)

    def req(s, m, path, body=None, _try=0):
        u, q = path.split("?")[0], dict(x.split("=") for x in path.split("?")[1].split("&")) if "?" in path else {}
        s.calls.append((m, u, body))
        src = body if isinstance(body, dict) else q
        c = src.get("instId", "").split("-")[0] if isinstance(src, dict) else ""
        fl = s.fail.get(u)
        if fl == "drop":
            raise OSError("bağlantı")
        if fl == "reject":
            raise RuntimeError("51000: ret")
        r = s._do(m, u, q, body, c)
        if fl == "lost":  # işlendi, yanıt kayboldu
            raise OSError("yanıt yok")
        return r

    def _do(s, m, u, q, b, c):
        if u.endswith("/account/config"):
            return [{"posMode": "net_mode"}]
        if u.endswith("/account/balance"):
            return [{"details": [{"ccy": "USDT", "eq": str(s.eq()), "availBal": str(s.t)}]}]
        if u.endswith("/account/positions"):
            return [{"instId": f"{c}-USDT-SWAP", "pos": str(p["n"]), "posSide": "net", "avgPx": str(p["avg"]), "markPx": str(s.px[c]), "upl": str(s.upl(c)),
                     "margin": str(p["m"]), "lever": str(p["lev"]), "liqPx": "", "cTime": str(p["ts"]), "mgnMode": p.get("mgn", "isolated"), "realizedPnl": str(p["r"])}
                    for c, p in s.pos.items()]
        if u.endswith("/public/instruments"):
            return [{"instId": f"{c}-USDT-SWAP", "ctVal": str(v), "lotSz": "0.01", "minSz": "0.01", "tickSz": "0.00001", "lever": str(LEVER.get(c, 50))} for c, v in CT.items()]
        if u.endswith("/set-leverage"):
            s.lev[c] = float(b["lever"])
            return [{}]
        if u.endswith("/trade/order") and m == "POST":
            s.n += 1
            sd, n, px = 1 if b["side"] == "buy" else -1, float(b["sz"]), s.px[c]
            no = n * CT[c] * px
            if b.get("reduceOnly") == "true":  # kademe satışı: teminatın payı ve satılan kısmın sonucu nakde döner, gerçekleşen pozisyonda birikir
                p = s.pos[c]
                assert (p["n"] > 0) != (sd > 0), "azaltma ters yönde olmalı"
                n = min(n, abs(p["n"]))
                f = n / abs(p["n"])
                u, fee = s.upl(c) * f, no * .0005
                s.t += p["m"] * f + u - fee
                p.update(n=round(p["n"] * (1 - f), 8), m=p["m"] * (1 - f), r=p["r"] + u - fee)
                s.red = getattr(s, "red", 0) + 1
                o = {"ordId": str(s.n), "instId": b["instId"], "clOrdId": None, "state": "filled", "avgPx": str(px), "accFillSz": str(n), "reduceOnly": "true",
                     "fee": str(-fee), "fillTime": str(int(time.time() * 1000))}
                s.orders.append(o)
                return [o]
            fee, mg = no * .0005, no / s.lev[c]
            if fee + mg > s.t + 1e-9:
                raise RuntimeError("1: All operations failed 51008 bakiye yetersiz")
            s.t -= fee + mg
            if c in s.pos:  # elle ekleme: aynı yön, ortalama yenilenir
                p = s.pos[c]
                assert (p["n"] > 0) == (sd > 0), "ekleme ters yön"
                q0, q1 = abs(p["n"]), abs(p["n"]) + n
                p["avg"] = (p["avg"] * q0 + px * n) / q1
                p["n"] = (1 if sd > 0 else -1) * q1
                p["m"] += mg
                p["r"] -= fee
            else:
                s.pos[c] = {"n": sd * n, "avg": px, "m": mg, "lev": s.lev[c], "ts": int(time.time() * 1000), "r": -fee}
            if b.get("attachAlgoOrds"):
                a = b["attachAlgoOrds"][0]
                s.algo[c] = {"sl": float(a["slTriggerPx"]), "tp": float(a["tpTriggerPx"])}
            o = {"ordId": str(s.n), "instId": b["instId"], "clOrdId": b.get("clOrdId"), "state": "filled", "avgPx": str(px), "accFillSz": str(n), "reduceOnly": "false",
                 "fillTime": str(int(time.time() * 1000))}
            s.orders.append(o)
            return [o]
        if u.endswith("/trade/order"):
            r = [o for o in s.orders if o["ordId"] == q.get("ordId") or o["clOrdId"] == q.get("clOrdId")]
            if not r:
                raise RuntimeError("51603: Order does not exist")
            return r[-1:]
        if u.endswith("/orders-history"):
            return [o for o in s.orders if o["instId"] == q["instId"]][::-1]
        if u.endswith("/orders-algo-pending"):
            a = s.algo.get(c)
            return [{"algoId": a.get("id") or c, "closeFraction": "" if a.get("att") else "1", "sz": str(a.get("att") or ""), "slTriggerPx": str(a["sl"]), "tpTriggerPx": str(a.get("tp") or "")}] if a and q["ordType"] == "oco" else []
        if u.endswith("/amend-algos"):
            s.algo[c]["sl"] = float(b["newSlTriggerPx"])
            if b.get("newTpTriggerPx"):
                s.algo[c]["tp"] = float(b["newTpTriggerPx"])
            return [{}]
        if u.endswith("/order-algo"):
            s.n += 1
            s.algo[c] = {"sl": float(b["slTriggerPx"]), "tp": float(b.get("tpTriggerPx") or 0), "id": f"{c}#{s.n}"}
            return [{}]
        if u.endswith("/cancel-algos"):
            for row in b or []:
                k = str(row.get("instId") or "").split("-")[0]
                if (s.algo.get(k) or {}).get("id") in (None, row.get("algoId")):
                    s.algo.pop(k, None)
            return [{}]
        if u.endswith("/close-position"):
            if c in s.pos:
                s.shut(c)
            return [{}]
        if u.endswith("/positions-history"):
            return [s.hist[c]] if c in s.hist else []
        if u.endswith("/asset/transfer"):
            a = float(b["amt"])
            src = "f" if b["from"] == transfer.FUNDING else "t"
            if a > getattr(s, src) + 1e-9:
                raise RuntimeError("58350: Insufficient balance")
            setattr(s, src, getattr(s, src) - a)
            dst = "t" if src == "f" else "f"
            setattr(s, dst, getattr(s, dst) + a)
            s.moves[b.get("clientId")] = "success"
            return [{}]
        if u.endswith("/transfer-state"):
            return [{"clientId": q["clientId"], "state": "success"}] if q["clientId"] in s.moves else []
        if u.endswith("/asset/balances"):
            return [{"bal": str(s.f), "frozenBal": "0"}]
        if u.endswith("/max-avail-size"):
            return [{"availBuy": str(s.t)}]
        if u.endswith("/max-withdrawal"):
            return [{"maxWd": str(s.t)}]
        raise AssertionError(u)


for k in ("_API_KEY", "_API_SECRET", "_API_PASSPHRASE"):
    os.environ["OKXG" + k] = "x"
B = {}
transfer.Ex.req = lambda s, *a, **k: B["x"].req(*a, **k)


class _Th:
    def __init__(s, *a, **k): pass
    def start(s): pass
    def is_alive(s): return True


T.threading = type("t", (), {"Thread": _Th})


def fresh(fund=100.0, trade=0.0, on=True, **kw):
    B["x"] = Okx(fund, trade)
    T._W.update(t=None, R=None, cfg=None, pub="", sync=0.0, orph=0.0, held=False, cmds=[])
    T._W["try"] = 0.0
    T.FREE["v"] = 0.0
    G._LEV_SET.clear(), G._ORPH.clear()
    G._W.update(R=None, cfg={})
    st = {}
    S = {"deneme": {**settings.DEFAULTS["deneme"], "on": on, "budget": 50.0, "start": 1, "lev_auto": False, **kw}}
    return st, S, G._Desk()


BARS = {}  # coin -> gösterge (fetch yerine)


def run(st, S, D, sec=60, bar=None, step=2):
    """Ana tur + işçi, saniye saniye. bar: bu sürede bir kez gelecek mum kararı."""
    T.fetch = lambda R, cfg: BARS.pop("b", None)
    if bar:
        BARS["b"] = bar
    for _ in range(int(sec / step)):
        T.step(st, S)
        if T._W["t"]:
            T.turn(D, T._W["R"], T._W["cfg"])
        CLOCK["t"] += step
    T.step(st, S)


def bar(t=None, **ks):
    """Kararlık mum: c=(yön, hacim oranı) kırılım sinyali."""
    t0 = int(CLOCK["t"] * 1000) // T.Q * T.Q - T.Q
    out = {}
    for c, (sd, vr) in ks.items():
        px = B["x"].px[c]
        out[c] = {"t": t0, "c": px, "atr": px * .003, "vw": px, "n": 40, "side": [True] * 41, "vr": vr, "hh": px * (.999 if sd > 0 else 1.01), "ll": px * (1.001 if sd < 0 else .99)}
    return t0, out


def nextbar():
    CLOCK["t"] = CLOCK["t"] // 900 * 900 + 910


# 1) varsayılan: kapalı, bütçe 0; hiçbir istek yok, iş parçacığı yok, kayıt oluşmaz
d0 = settings.DEFAULTS["deneme"]
chk(d0["on"] is False and d0["budget"] == 0 and d0 == T.DEFAULT, "varsayılan kapalı ve bütçesiz")
st, S, D = fresh(on=False, budget=0.0)
run(st, S, D)
chk(not B["x"].calls and T._W["t"] is None and "denr" not in st and T.share({}) is None and T.FREE["v"] == 0, f"kapalıyken hiçbir istek yok {B['x'].calls[:3]}")
for kw in ({"budget": 0.0}, {"budget": 14.99}, {"brk": False}, {"on": "evet"}, {"budget": float("nan")}):
    st, S, D = fresh(**kw)
    run(st, S, D)
    chk(not B["x"].calls, f"açık ama kullanılamaz ayar: istek yok {kw}")
chk(T.cfg_of({"deneme": {"on": True, "budget": 50, "lev": 7}})["lev"] == 5 and T.cfg_of({"deneme": None})["on"] is False, "kaldıraç seçeneklere iner, bozuk ayar kapalı")

# 2) açılış: bütçe kadar para bir kez geçer; fren, bekleme ve gecikmiş sinyal girişi keser
st, S, D = fresh(fund=80)
run(st, S, D)
X = B["x"]
chk(abs(X.t - 50) < 1e-6 and abs(X.f - 30) < 1e-6 and st["denr"]["funded"] == 50 and st["denr"]["filled"], f"bütçe geçti {X.t} {X.f}")
chk(abs(T.FREE["v"] - 50) < 1e-6 and transfer.g_trade_free(D.ex) == 0 and transfer.g_buyable(D.ex) == 0, "aktarımlar bu parayı boşta görmez")
nextbar()
st["port"] = {"hold": True, "why": "fren"}
run(st, S, D, bar=bar(SOL=(1, 9)))
chk(not X.pos and any("fren" in l[2] for l in st["denr"]["log"]), "portföy freninde yeni işlem yok")
nextbar()
st["port"] = {}
run(st, {**S, "stop_all": True}, D, bar=bar(SOL=(1, 9)))
chk(not X.pos, "Hepsini durdur'da yeni işlem yok")
nextbar()
b_old = bar(SOL=(1, 9))
CLOCK["t"] += 120
run(st, S, D, bar=b_old)
chk(not X.pos, "gecikmiş sinyale girilmez")

# 3) giriş: hacmi yüksek olandan başlayarak en çok 5; stop ve hedef borsada; teminat kasanın 1/5'i
nextbar()
run(st, S, D, bar=bar(BTC=(1, 7), ETH=(-1, 12), SOL=(1, 9), HYPE=(1, 8), XRP=(1, 11), ZEC=(1, 6.5), DOGE=(1, 5)))
chk(set(X.pos) == {"ETH", "XRP", "SOL", "HYPE", "BTC"}, f"en çok 5, hacim sırasıyla {set(X.pos)}")
chk(all(0 < p["m"] <= 10.0001 and p["lev"] == 3 for p in X.pos.values()) and sum(p["m"] for p in X.pos.values()) > 40, f"teminat paylaşımı {[round(p['m'], 2) for p in X.pos.values()]}")
a = X.algo["SOL"]
chk(abs(a["sl"] / 150 - (1 - .012)) < 1e-6 and abs(a["tp"] / 150 - 1.024) < 1e-6 and X.algo["ETH"]["sl"] > 3000, f"stop 4 ATR, hedef 8 ATR {a}")
chk(all(str(o["clOrdId"]).startswith("msld") for o in X.orders), "emir kimliği msld")
R = T._W["R"]
chk(abs(R["eq"] - X.eq()) < .01 and abs(T.FREE["v"] - X.t) < .01, f"masa değeri borsayla aynı {R['eq']} {X.eq()}")

# 4) borsada stop çalışır → sonuç kayda geçer; defter borsayla tutar
X.tick("SOL", 148)
run(st, S, D)
chk("SOL" not in R["pos"] and R["trades"][-1]["sym"] == "SOL" and R["trades"][-1]["pnl"] < 0 and abs(R["eq"] - X.eq()) < .01, f"stop sonucu {R['trades'][-1:]} {R['eq']} {X.eq()}")
# gerekçe bozulursa çıkış
nextbar()
t0, ks = bar(XRP=(1, 1))
ks["XRP"].update(c=R["pos"]["XRP"]["lvl"] * .999, hh=9e9, ll=0)
run(st, S, D, bar=(t0, ks))
chk("XRP" not in X.pos and "gerekçe" in R["trades"][-1]["reason"], "kırılım seviyesinin içine dönünce kapanır")
# 24 saat
for _ in range(100):
    nextbar()
    if not X.pos:
        break
    t0, ks = bar(**{c: (1, 0) for c in X.pos})
    for c in ks:
        ks[c].update(c=R["pos"][c]["lvl"] * (1 + .001 * R["pos"][c]["side"]))
    ages = {c: (t0 + T.Q - R["pos"][c]["bar"]) / T.Q for c in ks}
    n0 = len(X.pos)
    run(st, S, D, sec=30, bar=(t0, ks))
    if len(X.pos) < n0:
        break
chk(all(v == 96 for v in ages.values()) and not X.pos and R["trades"][-1]["reason"] == "24 saat doldu", f"24 saatte kapanır {ages}")
chk(abs(R["eq"] - X.eq()) < .01 and st["denr"]["funded"] == 50 and abs(X.f - 30) < 1e-6, "zarar edince yeniden para çekilmez")

# 5) kapatma: işlemler kapanır, kalan para Fon'a döner, sonra istek kalmaz; yeniden aç yeni çalışma
nextbar()
run(st, S, D, bar=bar(SOL=(1, 9)))
chk("SOL" in X.pos, "yeniden girdi")
off = {"deneme": {**S["deneme"], "on": False}}
run(st, off, D, sec=120)
chk(not X.pos and X.t < .011 and X.f > 75 and R["funded"] == 0 and T.FREE["v"] == 0 and not T.active(R), f"kapatınca para döner {X.t} {X.f} {R['funded']}")
n = len(X.calls)
run(st, off, D, sec=120)
chk(len(X.calls) == n, "kapalı ve boşken istek yok")
run(st, {"deneme": {**S["deneme"], "start": 2}}, D, sec=60)
chk(abs(R["funded"] - 50) < 1e-6 and R["realized"] == 0, f"yeniden açılış yeni çalışma {R['funded']}")

# 6) zarar sınırı: kayıp bütçenin yarısını bulunca masa durur, işlemler kapanır, kalan döner; kendiliğinden açılmaz
st, S, D = fresh(fund=50, lev=20)
run(st, S, D)
X, R = B["x"], T._W["R"]
nextbar()
run(st, S, D, bar=bar(BTC=(1, 9), ETH=(1, 9), SOL=(1, 9), HYPE=(1, 9), XRP=(1, 9)))
chk(len(X.pos) == 5, "20x ile 5 işlem")
X.algo.clear()
for c in list(X.pos):
    X.px[c] *= .971  # stoplar çalışmadan düşüş (kötü durum)
run(st, S, D, sec=120)
chk(R["dead"].startswith("zarar sınırı") and not X.pos and R["funded"] == 0 and X.t < .011 and X.f > 0, f"zarar sınırı {R['dead']} {X.t} {X.f}")
nextbar()
n = len(X.orders)
run(st, S, D, bar=bar(BTC=(1, 9)))
chk(len(X.orders) == n and X.t < .011, "durunca yeniden açılana kadar işlem ve aktarım yok")

# 7) kaybolan yanıtlar: aktarım ve emir iki kez yapılmaz
st, S, D = fresh(fund=80)
X = B["x"]
X.fail["/api/v5/asset/transfer"] = "lost"
run(st, S, D)
X.fail.clear()
run(st, S, D)
chk(abs(X.t - 50) < 1e-6 and T._W["R"]["funded"] == 50 and len(X.moves) == 1, f"aktarımın yanıtı kaybolunca bir kez {X.moves}")
nextbar()
X.fail["/api/v5/trade/order"] = "lost"
run(st, S, D, sec=4, bar=bar(SOL=(1, 9)))
R = T._W["R"]
chk("SOL" in R["opening"] and "SOL" in X.pos and T.holds("SOL"), "emir sonucu beklemede")
X.fail.clear()
run(st, S, D)
chk("SOL" in R["pos"] and len(X.orders) == 1 and not R["opening"], "emir kimliğiyle bulundu, iki kez verilmedi")
st2, S2, D2 = fresh(fund=80)
X = B["x"]
X.fail["/api/v5/asset/transfer"] = "drop"
run(st2, S2, D2, sec=60)
X.fail.clear()
run(st2, S2, D2, sec=60)
chk(abs(X.t - 50) < 1e-6 and abs(X.f - 30) < 1e-6 and T._W["R"]["funded"] == 50, "yapılmamış aktarım yeniden denenir")
st2, S2, D2 = fresh(fund=80)
X = B["x"]
X.fail["/api/v5/asset/transfer"] = "reject"
run(st2, S2, D2, sec=200)
chk(X.t == 0 and T._W["R"]["funded"] == 0 and sum(1 for c in X.calls if c[1].endswith("/asset/transfer")) == 1 and T.FREE["v"] == 0, "ret: 5 dk beklenir, para sayılmaz")

# 8) yeniden başlama: kayıttan devam; kayıt yarım kalmış aktarım kimliğiyle sorulur; kilit Futures ile ortak
st, S, D = fresh(fund=80)
run(st, S, D)
nextbar()
run(st, S, D, bar=bar(SOL=(1, 9)))
keep = T.quiesce()
chk(keep and "SOL" in keep["pos"] and G._LOCK.locked(), "yeniden başlamadan önce kilit alınır, son kayıt döner")
T.resume()
chk(not G._LOCK.locked(), "başlamazsa kilit bırakılır")
G._W["R"] = {"x": 1}
a = G.quiesce()
b = T.quiesce()
chk(a is not None and b is not None, "Futures kilidi almışken Deneme kaydı da alınır")
T.resume()
chk(G._LOCK.locked(), "ortak kilidi yalnız alan bırakır")
G.resume()
G._W["R"] = None
keep["mv"] = {"way": "in", "amt": 10, "cid": "yok", "ts": 0, "st": "new"}
T._W.update(R=None, t=None)
st = {"denr": keep}
T.prime(st)
chk(abs(T.FREE["v"] - (T.money(T._W["R"])[1] + 10)) < .001, "yeniden başlayınca para ilk istekten önce korunur")
run(st, S, D, sec=60)
chk(T._W["R"]["mv"] is None and T._W["R"]["funded"] == 50 and "SOL" in T._W["R"]["pos"], "yapılmamış aktarım düşer, pozisyon sürer")

# 9) sahipsiz pozisyon: kayıt kaybolduysa bu masa kendi emrini tanır ve kapatır; Futures onu elle açılmış sanmaz
X = B["x"]
T._W.update(R={**T.blank(), "start": 1}, t=None, orph=0.0)
CLOCK["t"] += 5
chk(T.mine(D, "SOL", X.pos["SOL"]["ts"] - 10_000) and not T.mine(D, "SOL", X.pos["SOL"]["ts"] + 5000), "emir kimliğiyle tanınır")
FC = {"real": True, "hand_sync": True, "coins": ["BTC"], "_held": []}
FR = G._new(FC)
G._ORPH.clear()
G._orphans(D, FR, FC, D.positions())
chk(not FR["pos"], "Futures bu masanın pozisyonunu almaz")
T._W["R"] = None
run({}, S, D, sec=120)
chk("SOL" not in X.pos, "sahipsiz pozisyon kapatılır")
X.pos["ETH"] = {"n": 1, "avg": 3000, "m": 10, "lev": 3, "ts": int(time.time() * 1000), "r": 0}
run({}, S, D, sec=120)
chk("ETH" in X.pos, "elle açılmış pozisyona dokunulmaz")

# 10) Futures ile aynı hesap: Futures'ın bakiyesi, günlük sınırı ve başlangıcı bu masadan etkilenmez; aynı coin iki masada olmaz
random.seed(5)
FCFG = {**G.DEFAULT, "real": True, "real_budget": 40.0, "real_lev": 3, "max_loss": 15.0, "daily_loss_pct": 5, "coins": ["BTC", "ADA"], "_held": ["BTC"], "max_pos": 3, "risk_pct": 1.0, "_harvest": False}


def duo(trial):
    """Aynı fiyat yolunda Futures: Deneme masası açık ve kapalıyken. Dönen: her eşitlemede Futures kaydı."""
    rnd = random.Random(7)
    st, S, D = fresh(fund=50.0 + (60 if trial else 0), trade=40.0, on=trial, budget=60.0, lev=10, stop_pct=100)
    X, F, DF = B["x"], G._new(FCFG), G._Desk()
    G._W.update(R=F, cfg=FCFG)
    out = []
    st["levr"] = F
    ports = []
    for i in range(260):
        if i % 15 == 3:
            nextbar()
            pick = {c: (rnd.choice((1, -1)), rnd.uniform(6, 20)) for c in rnd.sample(["ETH", "SOL", "HYPE", "XRP", "ZEC", "DOGE"] + (["BTC"] if i > 5 else []), 4)}
            bb = bar(**pick)
        else:
            bb = None
        if i == 5:
            G._open(DF, F, FCFG, ("open", "BTC", 1, X.px["BTC"], X.px["BTC"] * .03, X.px["BTC"] * .5, "test"))
        if i == 200:
            S = {"deneme": {**S["deneme"], "on": False}}
        for c in PX0:
            if c != "BTC":
                X.tick(c, X.px[c] * (1 + rnd.gauss(0, .004)))
        X.tick("BTC", X.px["BTC"] * (1 + rnd.gauss(0, .0015)))
        run(st, S, D, sec=10, bar=bb)
        F["sync"] = int(time.time() * 1000)
        G._sync(DF, F, FCFG)
        ports.append(port.tick(st, {})["hold"])
        out.append((round(F["eq"], 2), round(F["funded"], 2), round(F["day_eq"], 2), F["halt"], F["dead"], sorted(F["pos"])))
    return out, X, ports, st, F


o1, X1, p1, st1, F1 = duo(False)
o2, X2, p2, st2, F2 = duo(True)
tr = T._W["R"]["trades"]
chk(len(tr) >= 12 and sum(t["pnl"] for t in tr) < -10, f"karşılaştırma anlamlı: Deneme {len(tr)} işlem, {sum(t['pnl'] for t in tr):.1f} USDT")
dif = [(i, a, b) for i, (a, b) in enumerate(zip(o1, o2)) if abs(a[0] - b[0]) > .35 or abs(a[1] - b[1]) > .02 or a[3:] != b[3:]]
chk(not dif, f"Futures aynı kalır: {len(dif)} fark, ilk {dif[:2]}")
chk([l[2] for l in F1["log"]] == [l[2] for l in F2["log"]], f"Futures yatırma / çekme / zarar sanmaz {[l[2] for l in F2['log']]}")
chk(p1 == p2 and not any(p2), "Deneme'nin zararı ve para giriş çıkışı portföy frenini tetiklemez")
chk(all("BTC" != t["sym"] for t in tr) and any("Futures masasında açık" in l[2] for l in T._W["R"]["log"]) and "BTC" in X2.pos, "Futures'ın coinine girilmez")
chk(abs(X2.eq() - F2["eq"]) < .05, f"kapanınca işlem hesabında yalnız Futures'ın parası kalır {X2.eq()} {F2['eq']}")
# tersi: Deneme'nin coininde Futures açmaz
st, S, D = fresh(fund=50, trade=40)
run(st, S, D)
nextbar()
run(st, S, D, bar=bar(BTC=(1, 9)))
F = G._new(FCFG)
G._sync(D, F, FCFG)
G._open(D, F, FCFG, ("open", "BTC", -1, 90000, 2700, 9000, "x"))
chk("BTC" not in F["pos"] and "Atılım masasında açık" in F["log"][-1][2] and "BTC" in T._W["R"]["pos"], f"Futures Deneme'nin coinine girmez {F['log'][-1:]}")
chk(gspot._fut_short({"denr": {"pos": {"SOL": {"side": -1}, "ETH": {"side": 1}}}}) == {"SOL-USDT"}, "Global spot, Deneme'nin kısasına ters düşmez")
# kaldıraç kaydı ortak: Futures 3x'e çevirdikten sonra Deneme kendi kaldıracını yeniden yazar
chk(G._Desk().lev_set is D.lev_set, "kaldıraç kaydı ortak")

# 11) Global spot'ta elde olan coinde kısa açılmaz (ters pozisyon izni kapalıyken)
st, S, D = fresh(fund=50)
config.CROSS_OK = False
st["gspotr"] = {"positions": {"SOL-USDT": {}}}
run(st, S, D)
nextbar()
run(st, S, D, bar=bar(SOL=(-1, 9), ETH=(-1, 9)))
chk(set(B["x"].pos) == {"ETH"}, f"Global'de elde olan coinde kısa yok {set(B['x'].pos)}")

# 12) kurallar: gösterge ve sinyaller tanıma uyar (geriye bakış yok, önek sabit)
rnd = random.Random(3)
rows, p = [], 100.0
for i in range(700):
    o = p
    p *= 1 + rnd.gauss(0, .004)
    rows.append((1_799_971_200_000 + i * T.Q, max(o, p) * 1.001, min(o, p) * .999, p, rnd.lognormvariate(0, 1)))
k = T.calc(rows[-299:])
pv = [r for r in rows if r[0] // 86_400_000 == rows[-1][0] // 86_400_000]
vw = sum((r[1] + r[2] + r[3]) / 3 * r[4] for r in pv) / sum(r[4] for r in pv)
chk(abs(k["vw"] - vw) < 1e-9 and k["hh"] == max(r[1] for r in rows[-97:-1]) and k["n"] == len(pv) - 1 and T.calc(rows[:100]) is None, "VWAP, kanal ve gün sayacı")
full = T.calc(rows)
chk(abs(k["atr"] / full["atr"] - 1) < 1e-9, "300 mumluk pencere ATR'yi değiştirmez")
f = [(i * 28_800_000, x) for i, x in enumerate((1, 1, 1, -1, 1, 1, 1, -1))]
chk(T.fund_flip(f, f[3][0]) == -1 and T.fund_flip(f, f[4][0]) == 0 and T.fund_flip(f, f[7][0]) == -1 and T.fund_flip(f, 5) == 0, "fonlama dönüşü")
chk(T.signals({**k, "vr": 1}, {"fund": True}, -1) == [("C", 1, -1)] and T.broken({"rule": "C", "side": 1, "lvl": -1}, k, 1) and not T.broken({"rule": "C", "side": 1, "lvl": -1}, k, -1), "fonlama yönü ve çıkışı")

# 13) özet: tutarlar yalnız şifreli kutuda; kayıt SEALED listesinde
from bot import run as RUN
from bot import report
chk("deneme" not in str(report.public_settings({**settings.DEFAULTS, "deneme": {"on": True, "budget": 77.0}})), "bütçe açık özete yazılmaz")
chk("denr" in RUN.SEALED and T.public({}) is None and T.public({"denr": T.blank()})["positions"] == [], "kayıt şifreli, özet güvenli")
src = open(os.path.join(os.path.dirname(__file__), "..", "bot", "report.py"), encoding="utf-8").read()
chk(src.count("_denr(state)") == 2 and '"denr": denr_' in src and "z=True" in src and src.count("denr_") == 3, "özet yalnız şifreli kutuya yazılır")

# 14) 1.208.6: masa açık, para henüz gelmedi: gelen para bu masaya ayrılır; Futures ve Global spot bütçe tamamlarken almaz
def sira(once):
    """Fon boşken Atılım açılır, Futures'ın bütçesi de eksiktir; sonra Fon'a 19,2 gelir. once: hangi masa önce davranır."""
    st, S, D = fresh(fund=0.0, budget=20.0, start=7)
    T.prime(st, S)
    run(st, S, D, sec=30)
    w = T.WAIT["v"]
    FC = {"real": True, "real_budget": 65.0, "max_loss": 45, "daily_loss_pct": 20, "coins": ["BTC"], "_held": [], "_harvest": False, "auto": True}
    FR = G._new(FC); FR.update(funded=0.8, eq=0.2, sync=1, day=G._day(), day_eq=0.2, day_pl=0.0, trades=[{"ts": 1, "pnl": 0}])
    B["x"].t = 0.2
    B["x"].f += 19.2  # Simya'dan geldi
    for i in range(20):
        if once == "futures":
            G._sync(D, FR, FC)
        run(st, S, D, sec=4)
        if once != "futures":
            G._sync(D, FR, FC)
        CLOCK["t"] += 10
    return w, T._W["R"], FR, st, S, D
for kim in ("futures", "atilim"):
    w, R, FR, st, S, D = sira(kim)
    chk(w == 20.0 and abs(R["funded"] - 19.2) < 1e-6 and R["filled"] and FR["funded"] < 1, f"gelen 19,2 Atılım'a gider, Futures almaz ({kim} önce) {w} {R['funded']} {FR['funded']}")
    chk(abs(T.WAIT["v"] - 0.8) < 1e-6, f"eksik gelen bütçenin kalanı Atılım'a ayrılır ({T.WAIT['v']})")
nextbar()
run(st, S, D, bar=bar(BTC=(1, 9), SOL=(1, 8)))
chk(set(B["x"].pos) == {"BTC", "SOL"}, f"19,2 USDT ile işlem açılabiliyor {list(B['x'].pos)}")
st, S, D = fresh(fund=0.0, budget=20.0); T.prime(st, S); a = T.WAIT["v"]
T.prime(st, {"deneme": {**S["deneme"], "on": False}}); chk(a == 20.0 and T.WAIT["v"] == 0.0, "masa kapatılınca para serbest kalır")
T._W["R"]["dead"] = "x"; T._W["R"]["start"] = S["deneme"]["start"]; T.prime(st, S); chk(T.WAIT["v"] == 0.0, "durmuş masa para ayırmaz")
R = T._W["R"]; R.update(dead="", mv={"way": "out", "amt": 5}, funded=5.0, filled=True); T.prime(st, {"deneme": {**S["deneme"], "start": 99}})
chk(T.WAIT["v"] == 20.0, f"eski para dönerken yeniden açılırsa da ayrılır {T.WAIT['v']}")
# Simya'nın SOL satışı İşlem hesabından geçerken Futures onu yatırma saymaz
st, S, D = fresh(fund=0.0, on=False)
FC = {"real": True, "real_budget": 1.0, "max_loss": 45, "daily_loss_pct": 20, "coins": ["BTC"], "_held": [], "_harvest": False, "auto": True}
FR = G._new(FC); FR.update(funded=10.0, eq=10.0, avail=10.0, sync=1, day=G._day(), day_eq=10.0, day_pl=0.0, trades=[{"ts": 1, "pnl": 0}])
B["x"].t = 10.0; G._sync(D, FR, FC)
transfer.PASS["v"] = time.time() + 30; B["x"].t = 29.2; G._sync(D, FR, FC)
chk(FR["eq"] == 10.0 and FR["funded"] == 10.0, f"geçen para Futures'a yazılmaz {FR['eq']} {FR['funded']}")
transfer.PASS["v"] = 0.0; B["x"].t = 10.0; G._sync(D, FR, FC)
chk(FR["eq"] == 10.0 and FR["funded"] == 10.0 and not any("çıkmış" in l[2] or "girmiş" in l[2] for l in FR["log"]), "geçtikten sonra kayıt aynı")

st, S, D = fresh(fund=0.0); T.prime(st, S); T._W["R"].update(mv={"way": "out", "amt": 30.0, "st": "new"}, funded=30.0, filled=True)
T.prime(st, {"deneme": {**S["deneme"], "on": False}}); chk(T.WAIT["v"] == 30.0, "dönüş planlanır planlanmaz ayrılır (Futures araya giremez)")
T._W["R"].update(mv=None, funded=0.0, back=30.0, back_ts=0.0); gspot.FUNDRES["v"] = 40.0; transfer.FON_SEEN["USDT"] = (time.time(), 40.0)
T.prime(st, {"deneme": {**S["deneme"], "on": False}}); chk(T.WAIT["v"] == 30.0, "geciken Global kaydı dönen paranın ayrılmasını silemez"); gspot.FUNDRES["v"] = 0.0; transfer.FON_SEEN.clear()
# 15) 1.208.7: Atılım kapanınca / durunca Fon'a dönen parayı Futures almaz; kullanıcı Futures bütçesini değiştirirse alır
def don(degis=False, cek=False, yeniden=False):
    st, S, D = fresh(fund=30.0, budget=30.0)
    S["lev"] = {"real_budget": 65.0}
    T.prime(st, S); run(st, S, D)
    kapa = {**S, "deneme": {**S["deneme"], "on": False}}
    for _ in range(3): T.prime(st, kapa); run(st, kapa, D, sec=60)
    if yeniden: st = json.loads(json.dumps(st)); T._W.update(R=None, t=None); T.prime(st, kapa)
    if degis: kapa = {**kapa, "lev": {"real_budget": 80.0}}
    FC = {"real": True, "real_budget": 65.0, "max_loss": 45, "daily_loss_pct": 20, "coins": ["BTC"], "_held": [], "_harvest": False, "auto": True}
    FR = G._new(FC); FR.update(funded=0.2, eq=0.2, sync=1, day=G._day(), day_eq=0.2, day_pl=0.0, trades=[{"ts": 1, "pnl": 0}])
    B["x"].t = 0.2
    if cek:
        B["x"].f = 0.0
        for _ in range(5): CLOCK["t"] += 160; D.ex.funding("USDT"); T.prime(st, kapa)
        B["x"].f = 12.0  # parayı başka yere gönderdi, sonra Futures için 12 geldi
    for _ in range(3): T.prime(st, kapa); G._sync(D, FR, FC); CLOCK["t"] += 10
    return FR["funded"], B["x"].f
import json
a = don(); chk(a[0] < 1 and abs(a[1] - 30) < 1e-6, f"dönen para Fon'da kalır {a}")
a = don(yeniden=True); chk(a[0] < 1 and abs(a[1] - 30) < 1e-6, f"bot yeniden başlasa da kalır {a}")
a = don(degis=True); chk(a[0] > 30, f"Futures bütçesi değişince Futures alabilir {a}")
a = don(cek=True); chk(a[0] > 12 and a[1] < 1, f"kullanıcı parayı götürdüyse sonraki para engellenmez {a}")

# 16) 1.209.1: ayrılan tutar tek / kısa süreli eksik okumayla silinmez; gerçekten gittiyse serbest kalır
def oku(st, S, seri, ara=45):
    for v in seri:
        CLOCK["t"] += ara; transfer.FON_SEEN["USDT"] = (CLOCK["t"], v); T.prime(st, S)
    return T.WAIT["v"]
def bekle30():
    st, S, D = fresh(fund=0.0); S = {**S, "deneme": {**S["deneme"], "on": False}}; T.prime(st, S)
    T._W["R"].update(back=30.0, back_ts=CLOCK["t"]); T.prime(st, S); transfer.FON_SEEN.clear(); return st, S
st, S = bekle30(); chk(oku(st, S, [0.0, 0.0]) == 30 and oku(st, S, [30.0, 0.0, 0.0, 30.0]) == 30, "art arda iki boş yanıt ayrılan parayı silmez")
st, S = bekle30(); chk(oku(st, S, [0.0] * 12) == 30 and oku(st, S, [0.0] * 4) == 0, "para gerçekten gittiyse 10 dakikada serbest kalır")
st, S = bekle30(); chk(oku(st, S, [0.0, 18.0, 0.0, 0.0], 210) == 18, "o sürede görülen en yüksek bakiye korunur")
st, S = bekle30(); transfer.FON_SEEN["USDT"] = (CLOCK["t"] + 50, 0.0)
for _ in range(9): CLOCK["t"] += 45; T.prime(st, S)
chk(T.WAIT["v"] == 30, "aynı okuma yeniden sayılmaz")
st, S = bekle30(); gspot.FUNDRES["v"] = 40.0; chk(oku(st, S, [40.0] * 5, 600) == 30, "geciken Global kaydı 6 saatten önce serbest bırakmaz")
chk(oku(st, S, [40.0] * 40, 600) == 0, "yalnız Global'in parası kaldıysa 6 saat sonra serbest"); gspot.FUNDRES["v"] = 0.0
st, S = bekle30(); st["denr"] = {"on": False}; oku(st, S, [0.0]); T.step(st, S); chk(st["denr"].get("back") == 30.0 and "lack" in st["denr"], "sayaç kayda geçer")
st2 = json.loads(json.dumps(st)); T._W.update(R=None, t=None); chk(oku(st2, S, [0.0] * 3, 210) == 0, "bot yeniden başlasa da süre sürer")
st, S, D = fresh(fund=30.0); S = {**S, "lev": {"real_budget": 65.0}, "deneme": {**S["deneme"], "on": False}}
T._W.update(R=None, t=None); st = {"locked": {"denr": "x"}}; T.prime(st, S); chk(T.WAIT["v"] > 1e9, "kayıt açılamadıysa Futures Fon'dan tamamlamaz")
T.prime(st, {**S, "lev": {"real_budget": 80.0}}); chk(T.WAIT["v"] == 0, "Futures bütçesi değişince serbest")
T._W.update(R=None, t=None); st = {"locked": {"denr": "x"}}; T.step(st, S); T.step(st, {**S, "lev": {"real_budget": 80.0}})
st = json.loads(json.dumps(st)); T._W.update(R=None, t=None); T.prime(st, {**S, "lev": {"real_budget": 80.0}}); chk(isinstance(st.get("denr"), dict) and T.WAIT["v"] == 0, "bot yeniden başlayınca baştan kilitlenmez")
st, S, D = fresh(fund=60.0, budget=30.0); T._W.update(R=None, t=None); st = {"locked": {"denr": "x"}}; T.prime(st, S)
for _ in range(4): run(st, S, D, sec=60)
chk(T._W["R"]["funded"] == 0 and T._W["R"]["dead"] and T.WAIT["v"] > 1e9 and B["x"].f == 60.0, "kayıt açılamadıysa açık masa kendiliğinden yeniden bütçe almaz")
S = {**S, "deneme": {**S["deneme"], "start": S["deneme"]["start"] + 1}}
for _ in range(6): run(st, S, D, sec=60)
chk(T._W["R"]["funded"] == 30.0 and not T._W["R"].get("lost") and T.WAIT["v"] == 0, "kullanıcı yeniden açınca çalışır"); transfer.FON_SEEN.clear()

# 17) 1.209.3: gerçek ücret yalnız okunur; okunamazsa eskisi kalır, sık sorulmaz
class FX:
    def __init__(s, v): s.v, s.n = v, []
    def req(s, m, u, *a):
        s.n.append((m, u))
        if isinstance(s.v, Exception): raise s.v
        return s.v
class FD: pass
d, R = FD(), {}
CLOCK["t"] = (CLOCK["t"] // 900 + 1) * 900 + 5; T._W["fee"] = 0.0; d.ex = FX([{"takerU": "-0.0005"}]); T._fee(d, R); chk(not d.ex.n, "mum kapanışına yakın sorulmaz"); CLOCK["t"] += 295
T._W["fee"] = 0.0; d.ex = FX([{"takerU": "-0.0005"}]); T._fee(d, R); T._fee(d, R)
chk(R["fee"] == 0.05 and d.ex.n == [("GET", "/api/v5/account/trade-fee?instType=SWAP&instFamily=BTC-USDT")], "ücret okunur, 12 saatte bir")
for v in ([], [{"takerU": ""}], [{"takerU": "nan"}], OSError("x")):
    T._W["fee"] = 0.0; d.ex = FX(v); T._fee(d, R); T._fee(d, R); chk(R["fee"] == 0.05 and len(d.ex.n) == 1, f"bozuk yanıt {v}")
CLOCK["t"] += 1801; d.ex = FX([{"takerU": "-0.0004"}]); T._fee(d, R); chk(R["fee"] == 0.04, "yarım saat sonra yeniden sorulur")
for g, w in (([{"taker": "-0.0003"}, {"taker": "-0.0003"}], 0.03), ([{"taker": "-0.0002"}, {"taker": "-0.0005"}], 0.03)):
    T._W["fee"] = 0.0; d.ex = FX([{"takerU": "", "feeGroup": g}]); T._fee(d, R); chk(R["fee"] == w, f"yeni alan {g}")

print(f"{ok} kontrol geçti" + (f", {len(bad)} KALDI:" if bad else ""))
for b in bad:
    print("  -", b)
sys.exit(1 if bad else 0)
