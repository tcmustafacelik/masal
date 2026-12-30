"""1.184.4: kâr sayımı düzeltmeleri (Opus 5.6 incelemesi bulgu 1 ve 2). Ağ yok. Çalıştır: python3 tools/test_sayim.py
1) Spot'ta borsada elle satılan coin USDT paritesindeyse satış tutarı TL kasaya kurla çevrilerek yazılır.
2) Futures/Hisse: kademe satışının kârı tam kapanışta borsanın pozisyon sonucundan düşülür (iki kez sayılmaz);
   yalnız kısmi kapanış kaydı (type 1/4/5) tam kapanış sonucu sayılmaz."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bot.gspot as gs
from bot import live as Lv, okx, kaldirac_gercek as G

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


# ---------- 1) Spot elle satış, USDT paritesi ----------
okx.rate = lambda q: 1.0 if q == "TRY" else 43.0
ts = int(time.time() * 1000)


class Api:
    own_algos = None

    def __init__(s, px, fills):
        s.px, s.fills = px, fills

    def _req(s, m, path, *a):
        if "fills" in path:
            return list(s.fills)
        i = path.split("instId=")[-1]
        return [{"bidPx": str(s.px.get(i, 0)), "last": str(s.px.get(i, 0))}]


def lp(px, fills, **k):
    o = Lv.LivePortfolio.__new__(Lv.LivePortfolio)
    o.s = {"cash": 1000.0, "start_cash": 3000.0, "positions": {}, "trades": [], "log": [], "last_prices": {},
           "day": {"start_equity": 3000.0}}
    o.s.update(k)
    o.armed, o.cfg, o.api = True, {}, Api(px, fills)
    o.log = o.s["log"]
    o._protect = lambda *a: None
    o._emit = lambda *a, **k: None
    o._note = lambda t, x: o.s["log"].append(x)
    o.cancel_items = lambda i: None
    return o


for q, price in (("TRY", 860.0), ("USDT", 20.0)):
    inst = f"AVAX-{q}"
    o = lp({inst: price}, [{"instId": inst, "side": "sell", "fillSz": "2", "fillPx": str(price), "ts": str(ts + 5000)}],
           positions={inst: {"lots": [{"qty": 2.0, "cost": 1700.0, "entry": 850.0, "entry_q": price * .99, "ts": ts}]}},
           last_prices={inst: 860.0}, missing={inst: ts - 120000})
    o.check_holdings(have={"AVAX": 0.0}, base={inst: 2.0}, pending=set(), free=2720.0)
    t = o.s["trades"][-1] if o.s["trades"] else None
    chk(t and abs(t["amount"] - 1720.0) < 0.5 and abs(o.s["cash"] - 2720.0) < 0.5 and abs(t["pnl"] - 20.0) < 0.5,
        f"{q} paritesi elle satış TL olarak yazılır: {t and t['amount']} nakit {o.s['cash']}")

# ---------- 2) Kademe kârı + tam kapanış ----------
gs.PHYS.update(v=0, n=0, busy=None, adj=0.0)
now = lambda: int(time.time() * 1000)


class D:
    def __init__(s, typ="2"):
        s.cash, s.pos, s.real, s.moves, s.ex, s.typ = 30.0, {"BTC": 10.0, "SOL": 10.0}, 0.0, [], None, typ
        s.ex = s

    def specs(s):
        return {f"{c}-USDT-SWAP": {"lotSz": 1.0, "minSz": 1.0, "ctVal": 1.0, "tickSz": .01} for c in ("BTC", "SOL")}

    def balance(s):
        return s.cash, s.cash

    def funding(s, c):
        return 50.0

    def move(s, ccy, a, f, t, cid=None):
        s.moves.append((round(a, 4), f, t))
        s.cash += a if t == G.transfer.TRADING else -a

    def positions(s):
        return {c: {"pos": str(n), "avgPx": "100", "markPx": "100", "upl": "0", "margin": "5", "lever": "5", "mgnMode": "isolated"}
                for c, n in s.pos.items() if n}

    def reduce(s, c, side, sz):
        s.pos[c] -= sz
        s.real += sz * 1.0
        s.cash += sz * 1.0
        return 101.0, sz, 0.0

    def protect(s, *a):
        pass

    def has_stop(s, c, side=None):
        return True

    def last_closed(s, c):
        return {"uTime": str(now() + 1), "realizedPnl": str(s.real), "closeAvgPx": "101", "type": s.typ}


G._opening = lambda *a: None
G._orphans = lambda *a: None


def senaryo(typ="2"):
    d, R = D(typ), G._new({})
    for c in ("BTC", "SOL"):
        R["pos"][c] = G.R_pos(1, 100.0, 10.0, 1.0, 5, 93.0, 112.0, "t", ts=now() - 120000)
    R.update(eq=30.0, avail=30.0, sync=1, funded=30.0, day=G._day(), day_eq=30.0, day_pl=0.0, realized=0.0, pl_prev=0.0,
             trades=[{"ts": 1, "pnl": 0, "sym": "X"}])
    cfg = {"real": True, "_held": ["BTC", "SOL"], "coins": ["BTC", "SOL"], "real_budget": 30, "max_loss": 20, "daily_loss_pct": 10,
           "_harvest": False, "auto": True}
    G._part(d, R, "BTC", .4, "kademe")  # +4 USDT
    G._sync(d, R, cfg)
    d.pos["BTC"] = 0  # kalan 6 başa baş kapanır: gerçek toplam +4
    R["pos"]["BTC"]["closing"] = "sinyal kapandı"
    G._sync(d, R, cfg)
    G._sync(d, R, cfg)
    return d, R


d, R = senaryo()
chk(abs(R["realized"] - 4.0) < 1e-6, f"kademe kârı bir kez sayılır: {R['realized']}")
chk(not d.moves, f"kademe kârı yüzünden fondan para çekilmez: {d.moves}")
chk("BTC" not in R["pos"], "tam kapanış kayda geçti")
d, R = senaryo("1")
chk("BTC" in R["pos"] and abs(R["realized"] - 4.0) < 1e-6, f"yalnız kısmi kapanış kaydı varken beklenir: {R['realized']}")

# ---------- 2b) kenar durumları (Opus 5.6 ikinci bakış) ----------
import json


class D2(D):
    """Kapanış kaydı elle verilir (row: tür, sonuç, zaman); upl: BTC'nin açık sonucu."""
    def __init__(s):
        super().__init__()
        s.row, s.err, s.upl = None, False, 0.0

    def balance(s):
        return s.cash + s.upl, s.cash

    def positions(s):
        return {c: {"pos": str(n), "avgPx": "100", "markPx": "101", "upl": str(s.upl if c == "BTC" else 0), "margin": "5",
                    "lever": "5", "mgnMode": "isolated"} for c, n in s.pos.items() if n}

    def reduce(s, c, side, sz):
        r = super().reduce(c, side, sz)
        s.row = ("1", s.real, now())
        return r

    def full(s, pnl):
        s.upl, s.pos["BTC"] = 0.0, 0
        s.real += pnl
        s.cash += pnl

    def last_closed(s, c):
        if s.err:
            raise OSError("ağ")
        return s.row and {"type": s.row[0], "realizedPnl": str(s.row[1]), "uTime": str(s.row[2]), "closeAvgPx": "101"}


CF = {"real": True, "_held": ["BTC", "SOL"], "coins": ["BTC", "SOL"], "real_budget": 30, "max_loss": 20, "daily_loss_pct": 50,
      "_harvest": False, "auto": True}


def kur():
    gs.PHYS.update(v=0, n=0, busy=None, adj=0.0)
    d, R = D2(), G._new({})
    for c in ("BTC", "SOL"):
        R["pos"][c] = G.R_pos(1, 100.0, 10.0, 1.0, 5, 93.0, 112.0, "t", ts=now() - 120000)
    R.update(eq=30.0, avail=30.0, sync=1, funded=30.0, day=G._day(), day_eq=30.0, day_pl=0.0, realized=0.0, pl_prev=0.0,
             trades=[{"ts": 1, "pnl": 0, "sym": "X"}])
    return d, R


def kapan(d, R):
    d.upl = -3.0
    G._sync(d, R, CF)
    d.full(-3)


T0 = time.time
ileri = lambda s: setattr(time, "time", lambda: T0() + s)
try:
    # eski kayıt: kademe güncellemeden önce satılmış (booked alanı yok) -> işlem listesinden kurulur
    d, R = kur()
    G._part(d, R, "BTC", .4, "k")
    G._sync(d, R, CF)
    R["pos"]["BTC"].pop("booked")
    kapan(d, R)
    d.row = ("2", d.real, now())
    G._sync(d, R, CF)
    G._sync(d, R, CF)
    chk("BTC" not in R["pos"] and abs(R["realized"] - d.real) < 1e-6, f"eski kayıtta da kademe kârı bir kez: {R['realized']} / {d.real}")
    # iki kademe + yeniden başlatma (kayıt JSON'dan)
    d, R = kur()
    G._part(d, R, "BTC", .4, "k")
    G._part(d, R, "BTC", .34, "k2")
    G._sync(d, R, CF)
    R = json.loads(json.dumps(R))
    kapan(d, R)
    d.row = ("2", d.real, now())
    G._sync(d, R, CF)
    chk("BTC" not in R["pos"] and abs(R["realized"] - d.real) < 1e-6, f"iki kademe + yeniden başlama: {R['realized']} / {d.real}")
    # tam kapanış kaydı gecikirse: 20 sn sonra 0 yazılmaz, tam kayıt gelince doğru sonuç
    d, R = kur()
    G._part(d, R, "BTC", .4, "k")
    G._sync(d, R, CF)
    kapan(d, R)
    G._sync(d, R, CF)
    ileri(25)
    G._sync(d, R, CF)
    chk("BTC" in R["pos"], "yalnız kısmi kayıt varken 25 sn sonra da beklenir")
    d.row = ("2", d.real, now())
    G._sync(d, R, CF)
    chk("BTC" not in R["pos"] and abs(R["realized"] - d.real) < 1e-6, f"gecikmiş tam kayıtla doğru sonuç: {R['realized']} / {d.real}")
    time.time = T0
    # pozisyon listesi bir tur boş gelirse bekleme süresi sıfırlanır
    d, R = kur()
    G._part(d, R, "BTC", .4, "k")
    G._sync(d, R, CF)
    n = d.pos["BTC"]
    d.pos["BTC"] = 0
    G._sync(d, R, CF)
    d.pos["BTC"] = n
    G._sync(d, R, CF)
    chk("gone_ts" not in R["pos"]["BTC"], "liste yeniden gelince bekleme süresi silinir")
finally:
    time.time = T0

print("EKSİK", bad) if bad else None
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
