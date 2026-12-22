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
        meme._golge_live(r, x, liq, cf, bit and i == len(pxs) - 1)
    return r


chk(yol(.95, .84, .1).get("sn") == -16.0, f"zarar kes gördüğü fiyattan satar, sonraki dip sayılmaz {yol(.95, .84, .1).get('sn')}")
chk(yol(.3).get("sn") == -70.0, "ani çöküşte stop fiyatı değil gerçek fiyat")
chk(yol(1.02, liq=30000).get("sn") == 2.0, "havuz %40'tan çok azalınca satar")
chk("sn" not in yol(1.02, 0) and yol(1.02, 0, 1.03, bit=True)["sn"] == 3.0, "bir an gelmeyen fiyat kayıp sayılmaz")
chk("sn" not in yol(1.02, 1.05) and yol(1.02, 1.05, bit=True)["sn"] == 5.0, "6. saatte kalan o anki fiyatla kapanır")
L = meme.ladder_of(D)
tepe = 1 + L["be"] / 100 + .001
chk(abs(yol(tepe, .99, ladder_on=True).get("sn", 99)) < 25 and "s" not in yol(tepe, .99, ladder_on=True), "başa baş stopu çalışır")
k = yol(1.6, 1.0)
chk(k.get("sn") is not None and k["sn"] > 0, f"kademeli satışın kârı sayılır {k}")
ucret = yol(1.0, bit=True, slip_pct=1, fee_pct=.5)["sn"]
chk(ucret < 0, f"ücret ve kayma düşülür {ucret}")
M["golge"]["rows"] = {"a": {**row(12000, 1), "sn": -10}, "b": {**row(12000, 1), "sn": 30}, "c": row(12000, 1)}
bb = meme._liq_bands(M, ts)[10000]
chk(bb["kn"] == 2 and bb["kavg"] == 10.0 and bb["n"] == 3, f"ekrana ortalama ve sayı gider {bb}")
G2 = {"golge": {"rows": {"x": {"ts": ts - 1000, "liq": 60000, "px": 1.0, "s": {"entry": 1.0, "peak": 1.0, "qty": 1.0, "got": 0.0}}}}}
meme._golge_mark(G2, {"x": {"priceUsd": ".5", "liquidity": {"usd": 60000}}}, ts, D)
chk(G2["golge"]["rows"]["x"].get("sn", 0) < -45, "izleme turunda yürür")

print(*("KALDI  " + n for n in bad), sep="\n")
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
