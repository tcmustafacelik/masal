"""1.184.3: Futures → Global geçişi reddedilince / yanıtı kaybolunca istek kaybolmaz, para iki kez gitmez; OKX TR fiyat
listesi gecikince öbür masalar beklemez; günlüğe yazılıp geçilen kod hatası telefona bildirilir. Ağ yok.
Çalıştır: python3 tools/test_kesinti.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bot.gspot as gs
from bot import hata, okx

ok, bad = 0, []
gs.PHYS.update(v=0.0, n=0, busy=False, adj=0.0)


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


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
