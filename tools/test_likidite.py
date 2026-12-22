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
chk(P["band"]["15000"] == {"n": 9, "med": -93, "rug": 1.0} and P["band"]["20000"] == {"n": 0}, f"aralık sonucu {P['band']}")
A = meme.liq_public(M, {"meme": D})
chk(A["auto"] and A["val"] == 25000 and A["band"] == P["band"], "ekran: otomatik")
M["liq"]["next"] = 0
meme._liq_tune(M, ts)
chk(M["liq"]["val"] == 25000 and "10000" not in str(M["liq"]["hist"][-1][2]), "ayarlama kuralı değişmedi")
chk(settings.DEFAULTS["meme"]["liq_auto"] is True, "varsayılan otomatik")

print(*("KALDI  " + n for n in bad), sep="\n")
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
