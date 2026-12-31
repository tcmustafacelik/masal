"""1.184.4: kâr sayımı düzeltmeleri (Opus 5.6 incelemesi bulgu 1 ve 2). Ağ yok. Çalıştır: python3 tools/test_sayim.py
1) Spot'ta borsada elle satılan coin USDT paritesindeyse satış tutarı TL kasaya kurla çevrilerek yazılır.
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bot.gspot as gs
from bot import live as Lv, okx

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

print("EKSİK", bad) if bad else None
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
