"""1.186.0 Simya en az likidite: elle kilit (liq_auto kapalı) botun seçtiği sınırı yener, otomatiğe dönünce bot kaldığı
yerden sürer; ekrandaki aralık sonuçları deneme sayacıyla aynı. Ağ yok.  Çalıştır: python3 tools/test_likidite.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme, settings

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


ts = time.time() * 1000
row = lambda liq, p6, gun=1: {"ts": ts - gun * 86400_000, "liq": liq, "px": 1.0, "p6": p6}
R = {f"a{i}": row(16000, -93) for i in range(9)}
R.update({f"b{i}": row(11000, 5) for i in range(3)}, eski=row(11000, -99, 9), taze={"ts": ts, "liq": 11000, "px": 1.0})
M = {"liq": {"val": 25000, "since": 0, "next": ts + 1e7, "hist": []}, "golge": {"rows": R}, "log": []}
D = meme.DEFAULT
kilit = {**D, "liq_auto": False, "min_liq": 10000}
chk(meme.liq_now(M, D, ts) == 25000, "otomatik: botun sınırı")
chk(meme.liq_now(M, kilit, ts) == 10000, "kilitli: elle değer geçerli")
chk(meme.liq_now(M, {**kilit, "min_liq": 25000}, ts) == 25000, "kilitli 25.000")
chk(M["liq"]["val"] == 25000 and meme.liq_now(M, D, ts) == 25000, "otomatiğe dönünce kaldığı yerden")
P = meme.liq_public(M, {"meme": kilit})
chk(P["auto"] is False and P["val"] == 10000 and P["was"] == 25000, f"ekran: kilitli değer ve otomatiğin sınırı {P}")
chk(P["band"]["10000"]["n"] == 3 and P["band"]["10000"]["med"] == 5, "aralık: 7 günden eski ve sonucu olmayan sayılmaz")
chk(P["band"]["15000"] == {"n": 9, "med": -93, "rug": 1.0} and P["band"]["20000"] == {"n": 0} and P["band"]["50000"] == {"n": 0}, f"aralık sonucu {P['band']}")
A = meme.liq_public(M, {"meme": D})
chk(A["auto"] and A["val"] == 25000 and A["band"] == P["band"], "ekran: otomatik")
R.update({f"c{i}": row(30000, -90) for i in range(9)}, **{f"d{i}": row(80000, 4) for i in range(8)})
P = meme.liq_public(M, {"meme": kilit})
chk(P["band"]["25000"]["n"] == 9 and P["band"]["50000"] == {"n": 8, "med": 4, "rug": 0.0}, f"25k–50k ve 50k üstü de ölçülür {P['band']}")
pub = meme.golge_public({"golge": {**M["golge"], "since": 0, "seen": 0, "red": {}}})
chk(pub["e10"]["n"] == 14 and pub["e15"]["n"] == 9, "eski sayaç özeti 25.000 altıyla aynı kalır")
G = {"log": []}
buyuk = {"liquidity": {"usd": 60000}, "priceUsd": "1", "fdv": 1e6}
_r, meme._risk = meme._risk, lambda *a, **k: None
meme._golge_add(G, "x", buyuk, {}, D, ts, "X", "s")
meme._golge_add(G, "y", {**buyuk, "liquidity": {"usd": 9000}}, {}, D, ts, "Y", "s")
meme._risk = _r
chk(list(G["golge"]["rows"]) == ["x"], "sayaç: 25.000 üstü yazılır, 10.000 altı yazılmaz")
M["liq"]["next"] = 0
meme._liq_tune(M, ts)
chk(M["liq"]["val"] == 25000 and "10000" not in str(M["liq"]["hist"][-1][2]), "ayarlama kuralı değişmedi")
chk(settings.DEFAULTS["meme"]["liq_auto"] is True, "varsayılan otomatik")



# botun kurallarıyla canlı deneme: aynı fiyat yolu gerçek Çıkışçı sırasıyla
def yol(*pxs, liq=60000, bit=False, **c):
    r = {"ts": 0, "liq": 60000, "px": 1.0, "s": {"entry": 1.0, "peak": 1.0, "qty": 1.0, "got": 0.0}}
    cf = {**D, "slip_pct": 0, "fee_pct": 0, "sl_pct": 15, **c}
    for i, x in enumerate(pxs):
        meme._golge_live(r, x, liq, cf, 6.1 * 3600_000 if bit and i == len(pxs) - 1 else 0)
    return r


chk(yol(.95, .84, .1).get("sn") == -16.0, f"zarar kes gördüğü fiyattan satar, sonraki dip sayılmaz {yol(.95, .84, .1).get('sn')}")
chk(yol(.3).get("sn") == -70.0, "ani çöküşte stop fiyatı değil gerçek fiyat")
chk(yol(1.02, liq=30000).get("sn") == 2.0, "havuz %40'tan çok azalınca satar")
chk("sn" not in yol(1.02, 1.05) and yol(1.02, 1.05, bit=True)["sn"] == 5.0, "yükselmeyen token süresi dolunca kapanır")
L = meme.ladder_of(D)
tepe = 1 + L["be"] / 100 + .001
chk(abs(yol(tepe, .99, ladder_on=True).get("sn", 99)) < 25 and "s" not in yol(tepe, .99, ladder_on=True), "başa baş stopu çalışır")
k = yol(1.6, 1.0)
chk(k.get("sn") is not None and k["sn"] > 0, f"kademeli satışın kârı sayılır {k}")
ucret = yol(1.0, bit=True, slip_pct=1, fee_pct=.5)["sn"]
chk(ucret < 0, f"ücret ve kayma düşülür {ucret}")
sg = meme._exit_sig(D)
M["golge"]["rows"] = {"a": {**row(12000, 1), "sn": -10, "sg": sg}, "b": {**row(12000, 1), "sn": 30, "sg": sg}, "c": row(12000, 1),
                      "eski": {**row(12000, 1), "sn": 500, "sg": 1}}
bb = meme._liq_bands(M, ts)[10000]
chk(bb["kn"] == 2 and bb["kavg"] == 10.0 and bb["n"] == 4, f"ortalama ve sayı; eski ayarla ölçülen karışmaz {bb}")
chk("kn" not in meme._liq_bands(M, ts, {**D, "sl_pct": 9})[10000] and meme._exit_sig({**D, "min_liq": 5}) == sg, "yalnız çıkış ayarı değişince baştan")


def yeni(yas=0):
    return {"golge": {"rows": {"x": {"ts": ts - yas, "liq": 60000, "px": 1.0, "s": {"entry": 1.0, "peak": 1.0, "qty": 1.0, "got": 0.0}}}}}


pr = lambda x: {"x": {"priceUsd": str(x), "liquidity": {"usd": 60000}}}
G2 = yeni(1000)
meme._golge_mark(G2, pr(.5), ts, D)
x = G2["golge"]["rows"]["x"]
chk(x.get("sn", 0) < -45 and x["sg"] == sg, "izleme turunda yürür")
# yok olan token
G2 = yeni(1000)
x = G2["golge"]["rows"]["x"]
for i in range(400):
    meme._golge_mark(G2, {}, ts + i * 5000, D)
chk("p6" not in x and "sn" not in x, "veri gelmiyorsa (kesinti) kayıp yazılmaz")
for i in range(300):
    meme._golge_mark(G2, {}, ts + i * 5000, D, {"x"})
chk("sn" not in x, "25 dk görünmeyen token beklenir")
meme._golge_mark(G2, pr(1.01), ts + 1500_000, D, {"x"})
chk("mt" not in x and "sn" not in x, "geri gelen token sürer")
for i in range(400):
    meme._golge_mark(G2, {}, ts + 1600_000 + i * 5000, D, {"x"})
chk(x.get("sn") == -100.0 and x["p6"] == -100.0 and x["l6"] == 0, f"30 dk hiç çıkmayan token tam kayıp {x}")
# uzun tutma: kademe satan token 6. saatte kapanmaz, 48. saatte kapanır
G2 = yeni(7 * 3600_000)
x = G2["golge"]["rows"]["x"]
x["s"].update(part=True, sold=25, qty=.75, got=.35, be=True, peak=1.3)
meme._golge_mark(G2, pr(1.25), ts, D)
chk("p6" in x and "s" in x and meme._golge_due(G2, ts) == ["x"], "kademe satan token 6 saatten sonra da izlenir")
meme._golge_mark(G2, pr(1.25), ts + 42 * 3600_000, D)
chk(x.get("sn", 0) > 20 and not meme._golge_due(G2, ts + 42 * 3600_000), f"48. saatte kapanır {x.get('sn')}")

print(*("KALDI  " + n for n in bad), sep="\n")
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
