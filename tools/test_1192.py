"""1.192.0: Simya kapısı eski işlemleri saymaz ama yeni zararda yine kapanır; süpürme notu kâr yokken yazılmaz;
iz süren stop notu coin başına tek satır; listeden çıkan hisse kripto sayılmaz. python3 tools/test_1192.py"""
import os, sys, time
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
    def move_stop(self, c, s): return True
R = {"log": [], "pos": {c: {"side": 1, "stop": 90.0} for c in ("AAA", "BBB")}}
for c, s in (("AAA", 92.0), ("BBB", 93.0), ("AAA", 95.0), ("AAA", 98.0)):
    K._trail(D(), R, ("trail", c, s))
chk(len(R["log"]) == 2 and "98" in R["log"][-1][2] and R["pos"]["AAA"]["stop"] == 98.0, "coin başına tek stop notu, stop yine taşınır")

S.AUTO_PICK, S.STOCKS, S.HELD = ["NVDA"], {"NVDA", "CRWV"}, {"CRWV", "BTC"}
L = S.hisse_list({"hisse": {"on": True, "auto": True}})
chk("CRWV" in L and "BTC" not in L, "listeden çıkan ama açık olan hisse, hisse sayılır")
print(f"{ok} geçti, {len(bad)} kaldı", bad)
sys.exit(1 if bad else 0)
