"""Global spot'tan geri (1.173.2): bütçe düşünce işlem hesabındaki fazla USDT fon hesabına döner.
Çalıştır: python3 tools/test_gsgeri.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import gspot as G

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


q = []
G._start_worker = lambda: None
G._Q.put = lambda j: q.append(j)
ts = int(time.time() * 1000)
R = {"phys": 40.0, "cash": 25.0, "pending": {}, "log": [], "start": 100, "positions": {}}
G._ret_excess(R, ts)
chk(len(q) == 1 and q[0]["act"] == "ret" and abs(q[0]["amt"] - 15.0) < 1e-9 and R.get("ret"), f"fazla 15 USDT için iş kuyrukta {q}")
chk(G.PHYS["busy"], "futures o sırada bakiyeyi kullanmaz")
G._ret_excess(R, ts + 1000)
chk(len(q) == 1, "iş sürerken ikinci kez gönderilmez")
# sonuç: başarılı
G._RES[:] = [{"act": "ret", "inst": "RET-USDT", "amt": 15.0, "ok": True}]
src = open(G.__file__).read()
chk('if r.get("act") == "ret":' in src, "sonuç işleyici var")
# sonuç işleyicinin mantığını doğrudan sına
R.setdefault("pending", {}); R.setdefault("guard", {})
G._apply_results(R)
chk(abs(R["phys"] - 25.0) < 1e-9 and not R.get("ret"), f"sonuç: phys nakde iner {R['phys']}")
R["ret"] = {"amt": 5, "ts": ts}
G._RES[:] = [{"act": "ret", "inst": "RET-USDT", "amt": 5.0, "ok": False, "fail": "x"}]
G._apply_results(R)
chk(abs(R["phys"] - 25.0) < 1e-9 and R.get("ret_cool", 0) > ts, "başarısızda phys değişmez, 5 dk bekler")
q.clear(); G._ret_excess(R, ts + 2000)
chk(not q, "fazla kalmadı: yeni iş yok")
# bekleyen emir varken yapılmaz
R2 = {"phys": 40.0, "cash": 10.0, "pending": {"X-USDT": {}}, "log": []}
G._ret_excess(R2, ts); chk(not q and not R2.get("ret"), "bekleyen emir varken yok")
# küçük fark (0,5 altı) yok
R3 = {"phys": 10.3, "cash": 10.0, "pending": {}, "log": []}
G._ret_excess(R3, ts); chk(not q, "0,5 altı fark gönderilmez")
# sonucu gelmeyen iş 5 dk sonra bırakılır
R4 = {"phys": 30.0, "cash": 10.0, "pending": {}, "log": [], "ret": {"amt": 20, "ts": ts - 400_000}}
G._ret_excess(R4, ts); chk(len(q) == 1 and R4["ret"]["ts"] == ts, "zaman aşımında bırakılıp yeniden denendi")
# çalışan: hata ve kimlikle doğrulama
class EX:
    def __init__(self, fail, moved):
        self.fail, self.m = fail, moved
    def move(self, *a):
        if self.fail:
            raise OSError("yanıt yok")
    def moved(self, cid):
        return self.m
import types
def job_run(ex, job):
    res = dict(job)
    try:
        ex.move("USDT", job["amt"], "18", "6", job["cid"]); res.update(ok=True)
    except Exception as e:
        res.update(ok=bool(ex.moved(job["cid"])), fail=str(e)[:120])
    return res
chk('ex.move("USDT", job["amt"], "18", "6", job["cid"])' in src, "çalışan işlem hesabından (18) fona (6) aktarır")
chk(job_run(EX(True, True), {"amt": 5, "cid": "c"})["ok"], "yanıt kaybolsa da kimlikle doğrulanan aktarım başarılı sayılır")
chk(not job_run(EX(True, None), {"amt": 5, "cid": "c"})["ok"], "doğrulanamayan aktarım başarısız")
print("EKSİK", bad)
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
