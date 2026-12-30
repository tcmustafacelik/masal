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
chk(ex.hist >= 2 and ex.posts == 2, f"süre dolunca önce soruldu, sonra gönderildi posts={ex.posts} hist={ex.hist}")
# bağlantı hatası sonrası borsada kayıt çıkarsa: ikinci gönderim yok, iş "gönderildi" olur; iptal isteği de işlenmez
class EX2(EX):
    def req(self, m, path, body=None):
        if "withdrawal-history" in path:
            self.hist += 1; return [{"clientId": "job-test-2", "wdId": "77", "ts": "1"}]
        return super().req(m, path, body)
ex2 = EX2(); C2 = {"g": ex2}
X2 = {"jobs": [{"id": "job-test-2", "dir": "g2k", "amt": 10.0, "stage": "new", "ts": 1_000_000, "src": "user", "net_ts": 1000.0}], "day_sum": 0}
T._run_jobs(X2, C2, cfg, {}, N(), 1000.0 + T.NET_WAIT + 1)
chk(ex2.posts == 0 and X2["jobs"][0]["stage"] == "sent", f"kayıt bulundu: gönderilmedi, iş gönderildi {X2['jobs'][0]}")
# iptal: bağlantı hatasından hemen sonra iptal edilmez (borsanın kaydı beklenir)
import time as _t
X3 = {"jobs": [{"id": "job-test-3", "dir": "g2k", "amt": 10.0, "stage": "new", "ts": 1, "src": "user", "net_ts": _t.time()}], "day_sum": 0}
ex3 = EX(); T._JOBS.pop("t", None)
T._clients = lambda: {"g": ex3, "tr": ex3}
T._balances = lambda *a: None  # gerçek ağa çıkmasın: süren okuma, Python kapanırken testi çökertiyordu (600'de 3)
try:
    T.step({"xfer": X3}, {"xfer_cancel": ["job-test-3"], "xfer": {}}, N())
except Exception:
    pass
chk(X3["jobs"][0]["stage"] == "new" and ex3.hist == 0, f"iptal NET_WAIT boyunca bekledi {X3['jobs'][0]['stage']} hist={ex3.hist}")
print("EKSİK", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
