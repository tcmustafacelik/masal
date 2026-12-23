"""1.183.14 tek seferlik geçmiş temizliği: eski işlemler silinir, güvenlik için son günler korunur, bir kez çalışır.
python3 tools/test_temizlik.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import run, meme_gercek as M

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)

now = time.time() * 1000
D = 86400_000
row = lambda age_d, **k: {"ts": now - age_d * D, "side": "SAT", "pnl": -1.0, **k}
st = {"live": {"trades": [row(30), row(1)], "log": [[1, "x"]] * 9, "coin_arch": {"a": 1}},
      "gspotr": {"trades": [row(30, pnl=-2.0), row(1, pnl=-1.0)], "rpnl": 0, "log": []},
      "levr": {"trades": [row(10), row(0.5)], "log": []},
      "memer": {"trades": [row(20, mint="old")] + [row(3, mint=f"m{i}") for i in range(11)], "log": []},
      "xfer": {"jobs": [], "log": []}}
from bot import kurallar
KY = {"brk": 36}
st2 = {"krl": {"hist": [{"t": 1}], "bak": [{"id": "a"}]}, "kyen": dict(KY)}
kurallar._k(st2)["bak"] = [{"id": "a"}]
run.clear_old(st2, {"clear": 5, "clear_all": 5})
chk(kurallar._k(st2)["bak"] and not kurallar._k(st2)["hist"], "uygulamadaki düğme kural yedeklerini silmez")
kurallar._k(st)["bak"] = [{"id": "a"}]
st["kyen"] = dict(KY)
run.HIST_WIPE = int(time.time())
run.clear_old(st, {})
chk(kurallar._k(st)["bak"] == [] and st["kyen"] == KY, "tek seferlik temizlik yedekleri siler, geçerli kural durur")
chk(len(st["live"]["trades"]) == 1 and st["live"]["coin_arch"] == {}, "Spot: eski silindi, son 2 gün kaldı")
chk(len(st["gspotr"]["trades"]) == 1 and st["gspotr"]["rp_cut"] == -2.0, "Global: silinen satışın sonucu rp_cut'a")
chk(len(st["levr"]["trades"]) == 1, "Futures: son 2 gün kaldı")
chk(len(st["memer"]["trades"]) == 11, "Simya: son 15 gün kaldı")
M.EDGE_V9 = 0
M.EDGE_FROM = 0  # 1.192.0 başlangıcı test_1192.py'de sınanır
chk(M._edge_bad(st["memer"]) is not None, "Simya kazanç kapısı temizlikten sonra da kapalı")
n = len(st["live"]["trades"]); st["live"]["trades"].append(row(40))
run.clear_old(st, {})
chk(len(st["live"]["trades"]) == n + 1, "temizlik bir kez çalışır")
print("EKSİK", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
