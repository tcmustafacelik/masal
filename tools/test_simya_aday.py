"""1.191.1 Simya: ikinci aday kaynağı (trend listesi), gerçek masada olmayan sanal token yer kaplamaz, sanal kasa sinyali kesmez.
Ağ yok.  Çalıştır: python3 tools/test_simya_aday.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


class _Alive:
    def is_alive(self):
        return True


B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
mint = lambda i: "So1aNaTestMint11111111111111111111111" + B58[i // 58] + B58[i % 58]
RUG = {"v": 2, "score_normalised": 1, "rugged": False, "risks": [], "lp": 100.0, "pools": {}, "mint": False, "freeze": False, "top10": 5.0}
T0 = int(time.time() * 1000)

# --- trend kaynağı
calls = []
def get(url, timeout=8, limit=0):
    calls.append(url)
    if "geckoterminal" in url:
        if boz:
            raise OSError("429")
        return {"data": [{"relationships": {"base_token": {"data": {"id": "solana_" + mint(i)}}}} for i in range(20)] + [{"relationships": {}}, {}]}
    if "/tokens/v1/" in url:
        return []
    return [{"chainId": "solana", "tokenAddress": mint(i)} for i in range(15, 25)]
meme._get, boz = get, False
t = time.time()
chk(len(meme._trend(t)) == 20, "trend listesi okunur, bozuk satır atlanır")
n = len(calls)
meme._trend(t + 5)
chk(len(calls) == n, "30 sn dolmadan yeniden istenmez")
boz = True
chk(len(meme._trend(t + 40)) == 20, "kaynak yanıt vermezse eski sayfa sürer")
chk(meme._trend(t + 700) == [], "10 dakikadan eski sayfa kullanılmaz")
boz = False
meme._TREND.update(i=0, last=0.0, pages={})
meme._fetch([])
S = meme._SNAP
chk(len(S["cands"]) == 25 and len(set(S["cands"])) == 25, f"iki kaynak birleşir, aynı token iki kez girmez {len(S['cands'])}")
chk(S["cands"][:10] == [mint(i) for i in range(15, 25)] and mint(0) not in S["rek"] and mint(20) in S["rek"], "reklam listesi önce, kaynak işaretli")
boz = True
meme._TREND.update(i=0, last=0.0, pages={})
meme._fetch([])
chk(len(S["cands"]) == 10 and not S["err"], "trend kapalıyken tarama eskisi gibi sürer")

# --- adım
meme._THREAD["t"] = _Alive()
def pair(m, liq=60000):
    return {"baseToken": {"address": m, "symbol": "T" + m[-2:]}, "quoteToken": {"symbol": "SOL"}, "priceUsd": "1.0", "fdv": 500000,
            "liquidity": {"usd": liq}, "pairCreatedAt": T0 - 5 * 3600_000, "volume": {"m5": 9000, "h1": 20000},
            "txns": {"m5": {"buys": 40, "sells": 10}}, "priceChange": {"m5": 5, "h1": 20}}
CFG = {"on": True, "real": True, "min_liq": 10000, "liq_auto": False, "min_age_min": 30, "size_pct": 15, "max_pos": 3}
def tur(st, ts, cands, pairs=None, asked=None):
    P = {m: pair(m) for m in (pairs if pairs is not None else cands)}
    meme._SNAP.update(ts=ts, pairs=P, cands=list(cands), rug={m: RUG for m in cands}, man={}, asked=set(asked or P), rek=set())
    meme.step(st, {"meme": CFG})
    return st["meme"]

real = lambda *ms, **k: {"on": True, "pos": {m: {"sym": "x"} for m in ms}, "buy_pend": k.get("bp") or {}}
A = [mint(i) for i in range(6)]
st = {"memer": real()}
M = tur(st, T0, A[:3])
chk(len(M["positions"]) == 3, "üç sinyal, sınır dolu")
st["memer"] = real(A[0], bp={A[1]: T0})
tur(st, T0 + 1000, [A[3]], A)
M = tur(st, T0 + 9 * 60000, [A[3]], A)
chk(A[2] in M["positions"] and A[3] not in M["positions"], "10 dakika dolmadan bırakılmaz")
ev0 = len(M["ev"])
M = tur(st, T0 + 11 * 60000 + 1000, [A[3]], A)
chk(A[2] not in M["positions"] and A[3] in M["positions"], "gerçekte alınmayan token yeri bırakır, yeni sinyal girer")
chk(A[0] in M["positions"] and A[1] in M["positions"], "gerçek masanın tuttuğu ve yanıtı beklenen token kalır")
chk([e[0] for e in M["ev"][ev0:]] == ["buy"], "yer açmak satış emri üretmez")
# gerçek masa okunamıyorsa hiçbir şey bırakılmaz
st2 = {"memer": None}
tur(st2, T0, A[:2]); tur(st2, T0 + 1000, [], A[:2]); M = tur(st2, T0 + 3 * 3600_000, [], A[:2])
chk(len(M["positions"]) == 2, "gerçek masa kapalıyken fiyatı gelen token kalır")
tur(st2, T0 + 3 * 3600_000 + 1000, [], [A[0]], A[:2]); M = tur(st2, T0 + 3 * 3600_000 + 32 * 60000, [], [A[0]], A[:2])
chk(list(M["positions"]) == [A[0]], "borsadan kalkan token 30 dakika sonra düşer")
# sanal kasa
M["cash"] = 5.5
M = tur(st2, T0 + 4 * 3600_000, [A[4]], [A[0], A[4]])
chk(A[4] in M["positions"] and M["cash"] > 50, "sanal kasa elde token varken de yenilenir, sinyal kesilmez")
chk(M["golge"]["rows"][A[4]]["src"] == 1 and set(meme.src_public(M, {"meme": CFG})) == {"0", "1"}, "deneme sayacı kaynağı yazar")

print(*("KALDI  " + n for n in bad), sep="\n")
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
