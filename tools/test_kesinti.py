"""1.184.3: Futures → Global geçişi reddedilince / yanıtı kaybolunca istek kaybolmaz, para iki kez gitmez; OKX TR fiyat
listesi gecikince öbür masalar beklemez; günlüğe yazılıp geçilen kod hatası telefona bildirilir. Ağ yok.
Çalıştır: python3 tools/test_kesinti.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bot.gspot as gs
from bot import hata, kaldirac_gercek as G, okx

ok, bad = 0, []
gs.PHYS.update(v=0.0, n=0, busy=False, adj=0.0)


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


class Desk:
    """Borsa: `mode` ret (reddeder) / kayip (yanıt yok, para gitmedi) / kayip_gitti (yanıt yok, para gitti) / ok."""
    def __init__(self, eq):
        self.eq, self.mode, self.n, self.ex = eq, "ok", 0, self

    def balance(self):
        return self.eq, self.eq

    def positions(self):
        return {}

    def funding(self, ccy):
        return 0.0

    def move(self, ccy, amt, a, b, cid=None):
        self.n += 1
        self.st = getattr(self, "st", {})
        if self.mode in ("ok", "kayip_gitti"):
            self.eq -= amt
            if cid:
                self.st[cid] = "success"
        elif self.mode == "ret" and cid:
            self.st[cid] = "failed"
        if self.mode == "ret":
            raise RuntimeError("58350: yetersiz bakiye")
        if self.mode.startswith("kayip"):
            raise OSError("yanıt yok")

    def move_state(self, cid):
        return None if getattr(self, "sorulamaz", False) else getattr(self, "st", {}).get(cid, "none")


CFG = {"real": True, "real_budget": 40, "max_loss": 100, "daily_loss_pct": 10, "coins": ["BTC"], "_harvest": False, "ret": 7}


def yeni():
    R = G._new({"real_reset": 0})
    R.update(funded=100.0, eq=100.0, avail=100.0, day=G._day(), day_eq=100.0, day_pl=0.0, sync=1, realized=0.0, pl_prev=0.0,
             trades=[{"ts": 1, "pnl": 0}], log=[])
    return R


def tur(D, R, ileri=0):
    """ileri: bekleme kayıtları bu kadar sn eskitilir."""
    if ileri:
        for k in ("ret_try",):
            if R.get(k):
                R[k]["ts"] -= ileri
        if R.get("move_wait"):
            R["move_wait"] -= ileri
    try:
        G._sync(D, R, CFG)
    except OSError:
        pass


D, R = Desk(100.0), yeni()
tur(D, R)
chk(D.n == 1 and abs(D.eq - 40) < .01 and abs(R["funded"] - 40) < .01 and not R.get("ret_try"), f"olağan geçiş {D.n} {D.eq} {R['funded']}")
tur(D, R, 400)
chk(D.n == 1, "olağan geçiş yinelenmez")

D, R = Desk(100.0), yeni()
D.mode = "ret"
tur(D, R)
tur(D, R)
chk(D.n == 1 and R["funded"] == 100, "ret sonrası 5 dk beklenir")
D.mode = "ok"
tur(D, R, 400)
chk(D.n == 2 and abs(D.eq - 40) < .01, f"reddedilen geçiş 5 dk sonra yeniden denenir {D.n} {D.eq}")

D, R = Desk(100.0), yeni()
D.mode = "kayip"
tur(D, R)
D.mode = "ok"
tur(D, R)
chk(D.n == 1, "yanıtı kaybolan geçiş 60 sn dolmadan yinelenmez")
tur(D, R, 100)
tur(D, R)
chk(D.n == 2 and abs(D.eq - 40) < .01 and abs(R["funded"] - 40) < .01, f"gitmediği görülünce yeniden gönderilir {D.n} {D.eq} {R['funded']}")

D, R = Desk(100.0), yeni()
D.mode = "kayip_gitti"
tur(D, R)
D.mode = "ok"
tur(D, R)
tur(D, R, 100)
tur(D, R, 400)
chk(D.n == 1 and abs(D.eq - 40) < .01, f"giden para ikinci kez gönderilmez {D.n} {D.eq}")
chk(abs(R["funded"] - 40) < .01 and not R["dead"] and not R["halt"], f"giden para zarar sayılmaz {R['funded']} {R['dead']}")

# 1.185.0: yanıtı kaybolan geçiş kimliğiyle sorulur: para gitmiş, o arada hesaba başka para girmiş -> ikinci kez gönderilmez
D, R = Desk(100.0), yeni()
D.mode = "kayip_gitti"
tur(D, R)
D.mode = "ok"
D.eq += 60  # o arada Global spot satışı / yatırma (eski bakiye karşılaştırması bunu "gitmedi" sanıyordu)
tur(D, R, 100)
tur(D, R, 400)
chk(D.n == 1, f"kimlikle sorulan geçiş, bakiye artsa da ikinci kez gönderilmez {D.n}")
# borsa yanıt veremiyor: 30 dk bekler, sonra eski bakiye karşılaştırması
D, R = Desk(100.0), yeni()
D.mode, D.sorulamaz = "kayip", True
tur(D, R)
D.mode = "ok"
tur(D, R, 100)
chk(D.n == 1 and R.get("ret_try"), "sorulamayan geçişte beklenir")
tur(D, R, 1800)
tur(D, R)
chk(D.n == 2 and abs(D.eq - 40) < .01, f"30 dk sonra bakiyeyle karar verilir {D.n} {D.eq}")

# OKX TR gecikmesi
say = []


def gec(*a, **k):
    say.append(k.get("timeout"))
    raise RuntimeError("zaman aşımı")


okx._get_keepalive = gec
for _ in range(5):
    try:
        okx.tickers(fast=True)
        chk(False, "gecikmede hata yükselmeli")
    except RuntimeError:
        pass
chk(len(say) == 1 and say[0] <= 3, f"gecikince art arda sorulmaz {say}")
okx._FAST["until"] = 0
okx._get_keepalive = lambda *a, **k: [1]
chk(okx.tickers(fast=True) == [1], "düzelince yeniden okunur")


# yutulan kod hatası
class N:
    def __init__(self):
        self.L = []

    def add(self, *a):
        self.L.append(a)


import builtins
_p = builtins.print
hata._print = lambda *a, **k: None
hata.install()
try:
    try:
        tanimsiz_ad  # noqa: F821
    except Exception as e:
        print("Bakiye eşleştirme yapılamadı:", e)
    print("Fiyat okunamadı:", OSError("ağ"), 1)
    print("Fiyat okunamadı:", RuntimeError("502"))
    print("Bir iş yapılamadı:", TypeError("bir kez"))
finally:
    builtins.print = _p
st, n = {}, N()
hata.report(st, n)
chk(len(n.L) == 1 and "tanimsiz_ad" in n.L[0][2], f"kod hatası bildirilir, ağ hatası ve tek seferlik tür hatası bildirilmez {n.L}")
hata.report(st, n)
chk(len(n.L) == 1, "aynı hata aynı gün yinelenmez")
hata.report(st, n, time.time() + 90000)
chk(len(n.L) == 2, "sürüyorsa ertesi gün yeniden bildirilir")

print(*("KALDI  " + x for x in bad), sep="\n")
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
