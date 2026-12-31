"""1.192.0: Simya kapısı eski işlemleri saymaz ama yeni zararda yine kapanır; süpürme notu kâr yokken yazılmaz;
iz süren stop notu coin başına tek satır; listeden çıkan hisse kripto sayılmaz. python3 tools/test_1192.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_gercek as M, transfer as T, report as K, settings as S

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)

class G: ok = True
def sweep(h):
    X = {"sweep_at": 0, "lev_reset": 0, "swept": 0, "log": [], "jobs": []}
    T._sweep({"g": G}, X, {"sweep_pct": 50, "wd_on": True, "sweep_min": 11, "sweep_days": 7}, None, {"levr": {"harvest": h}})
    T._sweep({"g": G}, X, {"sweep_pct": 50, "wd_on": True, "sweep_min": 11, "sweep_days": 7}, None, {"levr": {"harvest": h}})
    return X
chk(not sweep(0)["log"] and not sweep(0)["jobs"], "kâr 0: not yok, aktarım yok")
chk(len(sweep(3)["log"]) == 1 and not sweep(3)["jobs"], "eşik altı: günde bir not")
chk(len(sweep(20)["jobs"]) == 1, "eşik üstü: aktarım eskisi gibi")
# 1.192.1 Simya cüzdan farkı bir kez bugünden
def b1(jobs=(), **k):
    r = {"start": 100.0, "value": 30.0, "dead": "", "log": [], "trades": [1], **k}
    return M._base_once({"xfer": {"jobs": list(jobs)}}, r), r
d, r = b1()
chk(d and r["start"] == 30.0 and r["start0"] == 100.0 and r["trades"] == [1], "başlangıç bugünkü değer")
r["value"] = 25.0
chk(M._base_once({}, r) is False and r["start"] == 30.0, "yalnız bir kez")
chk(b1([{"dir": "g2m", "stage": "sent"}])[0] is False, "aktarım sürerken bekler")
chk(b1([{"dir": "g2m", "stage": "done"}, {"dir": "m2g", "stage": "failed"}])[0] is True, "biten aktarım engellemez")
chk(b1(dead="toplam zarar")[0] is False, "durmuş masaya dokunmaz")
chk(M._LOCK.acquire(False), "kilit bırakılır"); M._LOCK.release()
# 1.192.2 Simya korumaları ve kademe sayımı
m = {"meme": {"max_loss": 0}}; S.scale(m)
chk(m["meme"]["max_loss"] == 10, "kapalı fren 10")
m = {"meme": {"max_loss": 0, "safe_fix": 2}}; S.scale(m)
chk(m["meme"]["max_loss"] == 0, "sonradan yazılan değer kullanıcının")
D3 = [{"sym": "NVDA", "side": "KISA", "open": 1, "pnl": .2}, {"sym": "NVDA", "side": "KISA", "open": 1, "pnl": .1}, {"sym": "NVDA", "side": "KISA", "open": 2, "pnl": -.4}]
c3 = K._coins(D3)[0]
chk((c3["sells"], c3["w"], c3["realized"]) == (2, 1, -.1), "kademe satışları tek işlem")
print(f"{ok} geçti, {len(bad)} kaldı", bad)
sys.exit(1 if bad else 0)
