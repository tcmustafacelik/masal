"""Aktarım çift gönderim koruması (1.176.4): gönderimde bağlantı hatasından sonra NET_WAIT boyunca borsaya
yeniden sorulmaz / gönderilmez; süre dolunca clientId ile sorulur. Çalıştır: python3 tools/test_aktarim.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import transfer as T

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)

class EX:
    ok = True
    def __init__(self): self.posts = 0; self.hist = 0
    def funding(self, c, total=False): return 1000.0
    def chain(self): return ("USDT-Arbitrum One", 0.1, 1.0)
    def req(self, m, path, body=None):
        if "withdrawal-history" in path:
            self.hist += 1; return []
        if m == "POST" and path.endswith("/withdrawal"):
            self.posts += 1; raise OSError("yanıt yok")
        return [{}]

ex = EX()
T.KASA = "0x" + "1" * 40
T.ROUTES["g2k"] = ("g", T.KASA, None)
C = {"g": ex}
X = {"jobs": [{"id": "job-test-1", "dir": "g2k", "amt": 10.0, "stage": "new", "ts": 1_000_000, "src": "user"}], "day_sum": 0}
cfg = {"daily_max": 100.0}
class N:
    def add(self, *a, **k): pass
T._run_jobs(X, C, cfg, {}, N(), 1000.0)
j = X["jobs"][0]
chk(ex.posts == 1 and j["stage"] == "new" and j.get("net_ts") == 1000.0, f"bağlantı hatası: iş yeni kaldı, zaman yazıldı {j}")
T._run_jobs(X, C, cfg, {}, N(), 1005.0)
chk(ex.posts == 1 and ex.hist == 1, f"süre dolmadan yeniden sorulmadı/gönderilmedi posts={ex.posts} hist={ex.hist}")
T._run_jobs(X, C, cfg, {}, N(), 1000.0 + T.NET_WAIT + 1)
chk(ex.hist == 2 and ex.posts == 2, f"süre dolunca önce soruldu, sonra gönderildi posts={ex.posts} hist={ex.hist}")
print("EKSİK", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
