"""1.192.0: Simya kapısı eski işlemleri saymaz ama yeni zararda yine kapanır; süpürme notu kâr yokken yazılmaz;
iz süren stop notu coin başına tek satır; listeden çıkan hisse kripto sayılmaz. python3 tools/test_1192.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_gercek as M, transfer as T, kaldirac_gercek as K, settings as S

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)

F = M.EDGE_FROM
def tr(i, p, ts, bts): return {"side": "SAT", "ts": ts * 1000, "bts": bts * 1000, "mint": f"m{i}", "pnl": p}
now = F + 2 * 86400
old = [tr(i, -1, F - 3600, F - 7200) for i in range(20)]
chk(M._edge_bad({"trades": old}, now) is None, "eski işlemler sayılmaz: kapı açık")
late = [tr(i, -1, F + 600, F - 600) for i in range(12)]
chk(M._edge_bad({"trades": late}, now) is None, "önce alınıp sonra satılan sayılmaz")
new = [tr(i, -1, F + 7200, F + 3600) for i in range(9)]
chk(M._edge_bad({"trades": old + new}, now) is None, "9 yeni işlem: karar yok")
new += [tr(10, -1, F + 7200, F + 3600)]
chk(M._edge_bad({"trades": old + new}, now), "10 yeni zararlı işlem: kapı yine kapanır")

class G: ok = True
def sweep(h):
    X = {"sweep_at": 0, "lev_reset": 0, "swept": 0, "log": [], "jobs": []}
    T._sweep({"g": G}, X, {"sweep_pct": 50, "wd_on": True, "sweep_min": 11, "sweep_days": 7}, None, {"levr": {"harvest": h}})
    T._sweep({"g": G}, X, {"sweep_pct": 50, "wd_on": True, "sweep_min": 11, "sweep_days": 7}, None, {"levr": {"harvest": h}})
    return X
chk(not sweep(0)["log"] and not sweep(0)["jobs"], "kâr 0: not yok, aktarım yok")
chk(len(sweep(3)["log"]) == 1 and not sweep(3)["jobs"], "eşik altı: günde bir not")
chk(len(sweep(20)["jobs"]) == 1, "eşik üstü: aktarım eskisi gibi")

class D:
    def move_stop(self, c, s, side=None): return True
R = {"log": [], "pos": {c: {"side": 1, "stop": 90.0} for c in ("AAA", "BBB")}}
for c, s in (("AAA", 92.0), ("BBB", 93.0), ("AAA", 95.0), ("AAA", 98.0)):
    K._trail(D(), R, ("trail", c, s))
chk(len(R["log"]) == 2 and "98" in R["log"][-1][2] and R["pos"]["AAA"]["stop"] == 98.0, "coin başına tek stop notu, stop yine taşınır")

S.AUTO_PICK, S.STOCKS, S.HELD = ["NVDA"], {"NVDA", "CRWV"}, {"CRWV", "BTC"}
L = S.hisse_list({"hisse": {"on": True, "auto": True}})
chk("CRWV" in L and "BTC" not in L, "listeden çıkan ama açık olan hisse, hisse sayılır")
# 1.192.1 zarar sınırı masadaki parayı aşamaz
def fl(ml, funded, loss=0.0, **k):
    r = {"funded": funded, "harvest": 0.0, "peak": 0.0}
    return K._loss_floor(r, {"max_loss": ml, "real_budget": funded, "_harvest": False, **k}, loss)
near = lambda a, b: abs(a - b) < 0.01
chk(near(fl(40, 24)[1], 16.8) and near(fl(40, 24)[0], -16.8), "sınır paradan büyük: paranın %70'i")
chk(near(fl(20, 24)[1], 20), "paradan küçük ama %70'ten büyük sınır aynı")
chk(near(fl(5, 24)[1], 16.8), "otomatik kuralda taban eskisi gibi %70")
chk(near(fl(40, 24, auto=False)[1], 16.8) and near(fl(5, 24, auto=False)[1], 5), "elle kuralda küçük sınır korunur, büyük sınır küçülür")
chk(near(fl(40, 24, 10)[1], 40 if 40 < 34 else 23.8), "kârla büyüyen kasada da paradan büyük olamaz")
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
m = {"meme": {"sl_pct": 55, "max_loss": 0}}; S.scale(m)
chk(m["meme"]["sl_pct"] == 25 and m["meme"]["max_loss"] == 10, "zarar kes %25, fren 10")
m = {"meme": {"sl_pct": 15, "max_loss": 5}}; S.scale(m)
chk(m["meme"]["sl_pct"] == 15 and m["meme"]["max_loss"] == 5, "daha sıkı değerler korunur")
m = {"meme": {"sl_pct": 40, "max_loss": 0, "safe_fix": 2}}; S.scale(m)
chk(m["meme"]["sl_pct"] == 40 and m["meme"]["max_loss"] == 0, "sonradan yazılan değer kullanıcının")
D3 = [{"sym": "NVDA", "side": "KISA", "open": 1, "pnl": .2}, {"sym": "NVDA", "side": "KISA", "open": 1, "pnl": .1}, {"sym": "NVDA", "side": "KISA", "open": 2, "pnl": -.4}]
c3 = K._coins(D3)[0]
chk((c3["sells"], c3["w"], c3["realized"]) == (2, 1, -.1), "kademe satışları tek işlem")
print(f"{ok} geçti, {len(bad)} kaldı", bad)
sys.exit(1 if bad else 0)
