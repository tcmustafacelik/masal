"""Simya masası çevrimdışı testi: çıkış (kârda yarısı, kalanı iz süren stop, süre, zarar) sinyal masasında ve gerçek masada aynı.
Ağ yok, emir yok, cüzdan yok.  Çalıştır:  python3 tools/test_simya.py"""
import os
import sys
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
for k in ("OKX_API_KEY", "MEME_SOL_KEY", "MEME_SOL_SEED"):
    os.environ.pop(k, None)

from bot import alkac, meme  # noqa: E402
from bot import meme_gercek as gercek  # noqa: E402

N_OK = [0]
FAIL = []


def ok(cond, name):
    if cond:
        N_OK[0] += 1
        print("  ✓", name)
    else:
        FAIL.append(name)
        print("  ✗ BAŞARISIZ:", name)


def near(a, b, eps=1e-6):
    return abs(a - b) <= eps




class _Alive:
    @staticmethod
    def is_alive():
        return True


meme._THREAD["t"] = _Alive()  # arka plan veri işi başlamasın (ağ yok)
MINT = "So1aNaTestMint1111111111111111111111111111"
S = {"meme": {"on": True, "slip_pct": 0, "fee_pct": 0}}
_ts = [int(time.time() * 1000)]


def tick(state, price, dk=1, liq=50000.0):
    _ts[0] += dk * 60_000
    with meme._LOCK:
        meme._SNAP.clear()
        meme._SNAP.update(ts=_ts[0], pairs={MINT: {"priceUsd": price, "liquidity": {"usd": liq}}}, cands=[], rug={}, err="", man={})
    meme.step(state, S)
    return [e for e in state["meme"].pop("ev", []) if e[0] == "sell"]


def fresh():
    M = meme.new_state(meme.cfg_of(S))
    M["positions"][MINT] = {"sym": "TOK", "ts": _ts[0], "entry": 1.0, "now": 1.0, "peak": 1.0, "qty": 100.0, "cost": 100.0, "liq0": 50000.0, "why": "t"}
    return {"meme": M, "alkac": {"since": 1}}


print("1. Sinyal masası")
r = alkac.RULES["simya"]
c = meme.cfg_of({"meme": {"tp_pct": 999, "sl_pct": 99, "ladder_on": True}})
ok((c["tp_pct"], c["sl_pct"], c["max_hold_h"], c["tp_part"]) == (r["tp_pct"], r["sl_pct"], r["hold_h"], r["tp_part"]), "eski ayar dosyasındaki çıkış alanları kullanılmaz")
st = fresh()
ok(tick(st, 1.11) == [] and tick(st, 0.93) == [], "sınırların arasında beklenir")
st = fresh()
e = tick(st, 1.13)
ok(len(e) == 1 and near(e[0][3], .5) and st["meme"]["positions"][MINT]["part"], f"kârda yarısı satılır {e}")
ok(tick(st, 1.4) == [] and tick(st, 1.3) == [], "kalan koşar")
e = tick(st, 1.28)
ok(len(e) == 1 and len(e[0]) == 3 and "iz süren" in e[0][2] and not st["meme"]["positions"], f"zirveden %8 dönünce kalan satılır {e}")
st = fresh()
e = tick(st, 0.91)
ok(len(e) == 1 and "zarar kes" in e[0][2], "zararda hepsi satılır")
st = fresh()
e = tick(st, 1.02, 121)
ok(len(e) == 1 and "süre doldu" in e[0][2], "2 saatte kâr ya da zarar gelmezse satılır")
st = fresh()
tick(st, 1.13)
ok(tick(st, 1.12, 130) == [] and "kalan kısmın süresi" in str(tick(st, 1.12, 24 * 60)), "yarısı satılanın kalanı 24 saat tutulur")
st = fresh()
ok("likidite" in str(tick(st, 1.0, 1, 20000.0)), "likidite çekilince satılır")

# ---------------------------------------------------------------- 2. gerçek masa
print("2. Gerçek masa (meme_gercek._sell, zincire istek yok)")
hold = {"raw": 1_000_000, "dec": 6, "ui": 1.0}
gercek._holdings = lambda a: {MINT: dict(hold)}
gercek._swap = lambda key, addr, m, out, amt: {"transaction": "x", "requestId": "r", "outAmount": str(amt)}
gercek._sol = lambda a: 1.0
gercek.close_empty = lambda *a: 0
gercek.time.sleep = lambda s: None
SOLD = []


def _exe(key, o):
    amt = int(o["outAmount"])
    SOLD.append(amt)
    hold["raw"] -= amt
    return {"status": "Success", "outputAmountResult": amt * 100}  # 1 token-birimi = 100 lamport (oran önemsiz)


gercek._execute = _exe
R = gercek._new({"max_pos": 5, "real": True, "sl_pct": 15, "tp_pct": 100})
R.update(addr="A", solpx=100.0, sol=1.0, start=100.0)
R["pos"][MINT] = {"sym": "TOK", "ts": int(time.time() * 1000) - 3600_000, "sol_in": 1.0, "cost": 100.0, "raw": 1_000_000,
                  "ui": 1.0, "px": 150.0, "val": 150.0, "why": "test"}
gp = R["pos"][MINT]
for frac, sold, left in [(0.25, 25, 750_000), (15 / 75, 40, 600_000), (25 / 60, 65, 350_000)]:
    gercek._sell(b"k", R, MINT, "kâr al", {}, frac)
    ok(near(gp["sold"], sold, 0.01) and gp["raw"] == left and hold["raw"] == left,
       f"oran {frac:.3f} → cüzdanda toplam %{sold} satılmış, {left} birim kaldı")
ok(near(gp["cost"], 35.0, 1e-6) and gp.get("part"), "kalan maliyet ilk tutarın %35'i")
ok(SOLD == [250_000, 150_000, 250_000], "satılan miktarlar: %25 · %15 · %25 (ilk tutara göre)")
gercek._sell(b"k", R, MINT, "iz süren stop", {}, 1.0)
ok(MINT not in R["pos"] and SOLD[-1] == 350_000, "iz süren stop: kalan %35 tek satışta, kayıt kapandı")
ok(len([t for t in R["trades"] if t["side"] == "SAT"]) == 4, "dört gerçek satış satırı yazıldı")

print(f"\nSONUÇ {N_OK[0]} / {N_OK[0] + len(FAIL)}")
sys.exit(1 if FAIL else 0)
