"""Global spot'tan geri (1.174): bütçe düşünce işlem hesabındaki fazla USDT fon hesabına döner; sonucu belirsiz
aktarım aynı kimlikle sorulur, iki kez gönderilmez. Çalıştır: python3 tools/test_gsgeri.py"""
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


def base(**k):
    R = {"phys": 40.0, "cash": 25.0, "pending": {}, "log": [], "guard": {}, "positions": {}}
    R.update(k)
    return R


R = base()
G._ret_excess(R, ts)
chk(len(q) == 1 and q[0]["act"] == "ret" and abs(q[0]["amt"] - 15.0) < 1e-9 and R["ret"]["cid"] == q[0]["cid"], f"fazla 15 USDT, kimlik kayıtta {q}")
chk(G._ret_live(R), "futures o sırada bakiyeyi kullanmaz")
G._ret_excess(R, ts + 1000)
chk(len(q) == 1, "iş sürerken ikinci iş yok")
# başarılı sonuç
G._RES[:] = [{"act": "ret", "inst": "RET-USDT", "amt": 15.0, "ok": True}]
G._apply_results(R)
chk(abs(R["phys"] - 25.0) < 1e-9 and not R.get("ret"), f"phys nakde indi {R['phys']}")
q.clear(); G._ret_excess(R, ts + 2000)
chk(not q, "fazla kalmadı: yeni iş yok")
# kesin başarısız: kayıt kalkar, 5 dk bekler, phys değişmez
R = base(); G._ret_excess(R, ts); q.clear()
G._RES[:] = [{"act": "ret", "inst": "RET-USDT", "amt": 15.0, "ok": False, "fail": "x"}]
G._apply_results(R)
chk(abs(R["phys"] - 40.0) < 1e-9 and not R.get("ret") and R.get("ret_cool", 0) > ts, "kesin başarısız: 5 dk sonra yeni deneme")
# BELİRSİZ: kayıt durur, yeni kimlikle gönderilmez; 1 dk sonra AYNI kimlikle sorulur
R = base(); G._ret_excess(R, ts); cid = q[-1]["cid"]; q.clear()
G._RES[:] = [{"act": "ret", "inst": "RET-USDT", "amt": 15.0, "ok": False, "unk": True, "fail": "yanıt yok"}]
G._apply_results(R)
t1 = R["ret"]["ts"]
chk(R.get("ret") and R["ret"]["cid"] == cid and abs(R["phys"] - 40.0) < 1e-9, "belirsiz: kayıt durur")
G._ret_excess(R, t1 + 30_000); chk(not q, "1 dk dolmadan sorulmaz")
G._ret_excess(R, t1 + 61_000)
chk(len(q) == 1 and q[0]["cid"] == cid and q[0].get("check"), f"aynı kimlikle soruldu {q}")
# bot yeniden başladı (kuyruk boşaldı): kayıttaki iş 5 dk sonra yeniden kuyruğa girer, yine aynı kimlik
q.clear(); G._ret_excess(R, t1 + 61_000 + 200_000); chk(not q, "kuyruktayken 5 dk beklenir")
G._ret_excess(R, t1 + 61_000 + 301_000); chk(len(q) == 1 and q[0]["cid"] == cid, "yeniden başlamadan sonra aynı kimlik")
# 30 dk belirsiz: durur, futures serbest; bütçe yeniden kaydedilince aynı kimlikle yeniden sorulur
q.clear(); G._ret_excess(R, R["ret"]["t0"] + 1_900_000)
chk(R["ret"].get("dead") and not G._ret_live(R) and not q, "30 dk sonra durdu, futures bakiyeyi kullanabilir")
G._ret_excess(R, R["ret"]["t0"] + 2_000_000); chk(not q, "durduktan sonra kendiliğinden yeni aktarım yok")
R.update(budget_set=50, funded=25, start=25); G._budget(R, {"budget": 40, "real": False}, ts)
chk(R["ret"] and not R["ret"].get("dead") and R["ret"]["cid"] == cid, "bütçe yeniden kaydedildi: aynı kayıt yeniden sorulacak")
# bekleyen emir varken yok, küçük fark yok
q.clear()
G._ret_excess(base(pending={"X-USDT": {}}, cash=10.0), ts); chk(not q, "bekleyen emir varken yok")
G._ret_excess(base(phys=10.3, cash=10.0), ts); chk(not q, "0,5 altı fark gönderilmez")


# çalışan (gerçek _ret_job)
class EX:
    def __init__(self, states, fail):
        self.states, self.fail, self.moves = list(states), fail, 0
    def move_state(self, cid):
        return self.states.pop(0) if self.states else None
    def move(self, ccy, amt, frm, to, cid):
        self.moves += 1
        chk((ccy, frm, to) == ("USDT", "18", "6") and cid == "C", "işlem hesabından (18) fona (6), aynı kimlikle")
        if self.fail:
            raise OSError("yanıt yok")


def run(ex, check=False):
    r = {}
    G._ret_job(ex, {"amt": 5, "cid": "C", "check": check}, r)
    return r, ex.moves


r, n = run(EX([], False)); chk(r.get("ok") and n == 1, "ilk gönderim başarılı")
r, n = run(EX(["success"], True)); chk(r.get("ok") and n == 1, "yanıt kayboldu ama kimlikle başarılı")
r, n = run(EX(["none"], True)); chk(not r.get("ok") and r.get("unk"), "yanıt yok, kayıt henüz görünmüyor: belirsiz (yeniden gönderilmez)")
r, n = run(EX(["failed"], True)); chk(not r.get("ok") and not r.get("unk"), "borsa başarısız dedi: kesin başarısız")
r, n = run(EX(["success"], False), check=True); chk(r.get("ok") and n == 0, "sorgu: zaten yapılmış, YENİDEN GÖNDERİLMEZ")
r, n = run(EX(["pending"], False), check=True); chk(r.get("unk") and n == 0, "sorgu: sürüyor, gönderilmez")
r, n = run(EX([None], False), check=True); chk(r.get("unk") and n == 0, "sorgu yapılamadı: gönderilmez")
r, n = run(EX(["none"], False), check=True); chk(r.get("ok") and n == 1, "sorgu: borsada yok, aynı kimlikle yeniden gönderildi")
# eşleştirme farkı ayrı sayılır (rp_adj): borsada yok olan coinin değer farkı
G._SNAP["bid"]["X-USDT"] = 0.8
R = {"phys": 0.0, "cash": 0.0, "start": 10.0, "pending": {}, "log": [], "guard": {}, "rpnl": 0.0,
     "positions": {"X-USDT": {"lots": [{"qty": 10.0, "cost": 10.0, "px": 1.0}]}}}
G._recon_apply(R, {"ok": True, "force": True, "bal": {"USDT": 0.0, "X": 0.0}, "fund": 0.0}, ts)
chk(abs(R.get("rp_adj", 0) - (-2.0)) < 1e-6 and abs(R["rpnl"] - (-2.0)) < 1e-6 and "X-USDT" not in R["positions"],
    f"eşleştirme farkı ayrı sayıldı {R.get('rp_adj')} {R.get('rpnl')}")
chk(abs(R["start"] - 2.0) < 1e-6, f"çıkan değer başlangıçtan düştü {R['start']}")
chk(R.get("outs") and abs(R["outs"][-1]["usd"] - 8.0) < 1e-6, f"masadan çıkan para kayıtta {R.get('outs')}")
# kısmi satış: kalan küsurat < 1 USDT ise kademe bütün kapanır, büyükse kalan kayıtta durur
for ratio, rest_ok in ((0.995, False), (0.5, True)):
    R = base(phys=0.0, cash=0.0, start=10.0, rpnl=0.0, trades=[], stats={"sells": 0},
             positions={"Y-USDT": {"lots": [{"qty": 10.0, "cost": 10.0, "entry": 1.0, "ts": 7}]}})
    G._RES[:] = [{"act": "sell", "inst": "Y-USDT", "ok": True, "ratio": ratio, "got": 10.0 * ratio, "px": 1.0, "lot_ts": [7], "why": "t"}]
    G._apply_results(R)
    left = "Y-USDT" in R["positions"]
    chk(left == rest_ok, f"kısmi satış oran {ratio}: kalan kayıtta {left} (beklenen {rest_ok})")
print("EKSİK", bad)
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
