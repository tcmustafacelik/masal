"""1.188.2 Simya girişleri: sanal kaydın zararı gerçek para sınırıyla karşılaştırılıp sinyali kalıcı kesmez; "çok yeni" diye
elenen tokene yaşı dolunca yeniden bakılır, bütün kontroller sürer. Ağ yok.  Çalıştır: python3 tools/test_simya_giris.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme, meme_gercek

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


class _Alive:
    def is_alive(self):
        return True


meme._THREAD["t"] = _Alive()  # ağ yok
MINT = "So1aNaTestMint1111111111111111111111111111"
RUG = {"v": 2, "score_normalised": 1, "rugged": False, "risks": [], "lp": 100.0, "pools": {}, "mint": False, "freeze": False, "top10": 5.0}
T0 = int(time.time() * 1000)


def pair(dogum, **k):
    return {"baseToken": {"address": MINT, "symbol": "TOK"}, "quoteToken": {"symbol": "SOL"}, "priceUsd": "1.0", "fdv": 500000,
            "liquidity": {"usd": 60000}, "pairCreatedAt": dogum, "volume": {"m5": 9000, "h1": 20000},
            "priceChange": {"m5": 6, "h1": 30}, "txns": {"m5": {"buys": 60, "sells": 10}}, **k}


def tick(st, ts, p, rug=RUG, **mm):
    with meme._LOCK:
        meme._SNAP.clear()
        meme._SNAP.update(ts=ts, pairs={MINT: p}, cands=[MINT], rug={MINT: rug}, err="", man={})
    meme.step(st, {"meme": {"on": True, "liq_auto": False, "min_liq": 10000, **mm}})
    return st["meme"]


def buys(M):
    return [e for e in M.get("ev", []) if e[0] == "buy"]


# 1. sanal zarar
st = {"meme": meme.new_state(meme.DEFAULT)}
st["meme"]["trades"] = [{"ts": T0 - 9e6, "sym": "Z", "side": "SAT", "pnl": -40.0, "usd": 1}]
M = tick(st, T0, pair(T0 - 3600_000), max_loss=15.0)
chk(len(buys(M)) == 1, f"sanal -40 USDT zarar yeni alımı kesmez {M['log'][-1:]}")
# gerçek fren yerinde
src = open(meme_gercek.__file__, encoding="utf8").read()
chk('v - R["start"] <= -abs(cfg["max_loss"])' in src and 'eb = _edge_bad(R)' in src, "gerçek paranın zarar freni ve kazanç kapısı duruyor")

# 2. çok yeni token
st = {}
dogum = T0 - 3 * 60000  # 3 dakikalık havuz, şart 5 dk
M = tick(st, T0, pair(dogum))
chk(not buys(M) and M["stats"]["blocked"] == 1, "3 dakikalık token alınmaz")
M = tick(st, T0 + 60_000, pair(dogum))
chk(not buys(M) and M["stats"]["blocked"] == 1, "yaşı dolmadan yeniden bakılmaz")
M = tick(st, T0 + 125_000, pair(dogum))
chk(len(buys(M)) == 1, f"5 dakikası dolunca yeniden bakılır ve alınır {M['log'][-1:]}")
chk(M["golge"]["rows"].get(MINT), "deneme sayacı da kaydeder")
# yaşı dolunca öteki kontroller aynen
for ad, kw in {"kilitsiz havuz": {"rug": {**RUG, "lp": 0.0}}, "tehlike": {"rug": {**RUG, "rugged": True}}, "rapor yok": {"rug": None}}.items():
    st = {}
    tick(st, T0, pair(dogum), **kw)
    M = tick(st, T0 + 125_000, pair(dogum), **kw)
    chk(not buys(M), f"{ad}: yaşı dolsa da alınmaz")
st = {}
tick(st, T0, pair(dogum))
M = tick(st, T0 + 125_000, pair(dogum, txns={"m5": {"buys": 5, "sells": 60}}))
chk(not buys(M), "sinyali kalmayan token alınmaz")
# başka sebeple elenen 15 dk bekler
st = {}
tick(st, T0, pair(T0 - 3600_000), rug={**RUG, "lp": 0.0})
M = tick(st, T0 + 300_000, pair(T0 - 3600_000))
chk(not buys(M), "başka sebeple elenen tokene 15 dk bakılmaz (değişmedi)")

print(*("KALDI  " + n for n in bad), sep="\n")
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
