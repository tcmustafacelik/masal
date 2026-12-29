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
chk('lim = -abs(cfg["max_loss"])' in src and 'v - R["start"] <= lim and _brake_ok(' in src and '_edge_bad(R)' in src and 'cfg.get("_alkac")' in src, "gerçek paranın zarar freni ve kazanç kapısı duruyor")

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

# 3. yaş sınırı ve yaş ölçümü
st = {}
M = tick(st, T0, pair(T0 - 30 * 60000), min_age_min=60)
chk(not buys(M) and M["golge"]["rows"][MINT]["age"] == 30, "sınır 60 dk: 30 dakikalık token alınmaz ama ölçülür")
r = lambda age, p6, **k: {"ts": T0, "liq": 60000, "px": 1.0, "p6": p6, "age": age, **k}
sg = meme._exit_sig(meme.DEFAULT)
B = meme.age_public({"golge": {"rows": {"a": r(6, -50, sn=-12, sg=sg), "b": r(19, -30, sn=2, sg=sg), "c": r(20, 5), "d": r(500, 9), "eski": {"ts": T0, "liq": 1e4, "px": 1.0, "p6": 1}}}})
chk(B["5"]["n"] == 3 and B["5"]["kavg"] == -5.0 and B["30"]["n"] == 0 and B["60"]["n"] == 1, f"yaş aralıkları {B}")
g = {"golge": {"rows": {"a": r(6, -50), "b": r(40, 7), "eski": {"ts": T0, "liq": 60000, "px": 1.0, "p6": 1}}}}
chk(meme._liq_bands(g, T0, {**meme.DEFAULT, "min_age_min": 30})[50000]["n"] == 2 and meme._liq_bands(g, T0)[50000]["n"] == 3,
    "likidite ölçümü kullanıcının yaş sınırına uymayanı saymaz")
chk(meme.age_public(g, {"meme": {"liq_auto": False, "min_liq": 100000}})["5"]["n"] == 0, "yaş ölçümü sınırın altındaki havuzu saymaz")
# sınır 30 dk: 3 dakikalık token her 15 dk'da bir ve tam 30. dakikada görülür
a = meme._young_at({"pairCreatedAt": T0 - 20 * 60000}, {"min_age_min": 30}, T0) + 15 * 60000 - T0
chk(10 * 60000 < a < 10 * 60000 + 5000, f"30 dk sınırında bekleme kalan süre kadar {a}")
from bot import settings
chk(settings.MEME_GUARD_NUM["min_age_min"] == (5, 1440), "bozuk yaş ayarı varsayılana döner")

print(*("KALDI  " + n for n in bad), sep="\n")
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
