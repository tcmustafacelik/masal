"""Al-kaç canlı kural: saatlik pencere, güvenlik kapıları, ters pozisyon, hisse listesi."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import alkac_trade, config, haber

ok = 0


def chk(c, m):
    global ok
    if not c:
        raise SystemExit("KALDI: " + m)
    ok += 1
    print("  ok ", m)


# kırılım: kapanış son 16 saatin en yükseğini aşar, mumun hacmi ortalamanın 1,3 katını geçer; iki karar süresinde de
import mum_sahte
from bot import alkac, mum
now = int(time.time() * 1000)
kir = lambda: alkac_trade._kirilim("K-USDT", alkac.dk(), 16, mum.OKX)
for dk in alkac.DKS:
    alkac.fix({"alkac": {"dk": dk}})
    chk(alkac.dk() == dk, f"karar süresi ortak ayardan okunur ({dk})")
    mum_sahte.koy("K-USDT")
    k = kir()
    chk(k and k[2] and abs(k[3] - 10.01) < 1e-9 and round(k[4], 1) == 2.0, f"{dk} dk: zirve ve hacimle kırılım ateşlenir")
    mum_sahte.koy("K-USDT", hacim=1.2)
    chk(kir() and not kir()[2], f"{dk} dk: hacim 1,3 kat değilse kırılım yok")
    mum_sahte.koy("K-USDT", kir=False)
    chk(kir() and not kir()[2], f"{dk} dk: zirve aşılmadıysa kırılım yok")
    mum_sahte.koy("K-USDT", n=16 * 60 // dk)
    chk(kir() is None, f"{dk} dk: 16 saatlik geçmiş yoksa karar yok")
    mum_sahte.koy("K-USDT", gec=1)
    chk(kir() is None and alkac_trade._kirilim("K-USDT", dk, 16, mum.OKX, True), f"{dk} dk: son mum gelmeden karar yok, radar öncekiyle sürer")
alkac.fix({"alkac": {"dk": 7}})
chk(alkac.dk() == alkac.DEF["dk"], "tanınmayan süre varsayılana döner")
alkac.fix({})

# başarısız alım mumu yakmaz
alkac_trade._SEEN.clear()
chk(alkac_trade._fresh("spot", "ZZZ", 5), "alım olmadan mum taze kalır")
chk(alkac_trade._fresh("spot", "ZZZ", 5), "başarısız deneme aynı mumu yakmaz")
alkac_trade._remember("spot", "ZZZ", 5)
chk(not alkac_trade._fresh("spot", "ZZZ", 5), "kabul edilen alımdan sonra aynı mum kapalı")
K15 = 1_798_812_000_000  # kayıt kapanış anıdır: 15 dk'dan 5 dk'ya geçince aynı kapanışa ikinci kez girilmez
alkac_trade._remember("spot", "QQQ", K15)
chk(not alkac_trade._fresh("spot", "QQQ", K15) and not alkac_trade._fresh("spot", "QQQ", K15 - 300_000) and alkac_trade._fresh("spot", "QQQ", K15 + 300_000), "süre değişince aynı kapanış yeniden alınmaz")

# haber yasağı Global alımı keser
alkac_trade._SEEN.clear()
haber.MODE = "yasak"
haber.BANS = {"BBB": (now + 3_600_000, "test", "t")}
snap = {"bid": {"BBB-USDT": 199}, "ask": {"BBB-USDT": 199.2}, "uni": ["BBB-USDT"], "c": {}}
mum_sahte.koy("BBB-USDT")
st = {"alkac": {"on": True, "since": 1}}
acts = alkac_trade.gspot_acts({"cash": 100.0, "positions": {}, "pending": {}}, {"use": 0.9}, snap, 100, True, now, st)
chk(not any(a[0] == "buy" for a in acts), "haber yasağı Global Al-kaç alımını keser")
haber.BANS = {}

# ters pozisyon: Atılım kısa iken Global uzun açılmaz, kayıtlı cross_ok bakılmaz
st["denr"] = {"pos": {"BBB": {"side": -1}}}
acts = alkac_trade.gspot_acts({"cash": 100.0, "positions": {}, "pending": {}}, {"use": 0.9}, snap, 100, True, now, st)
chk(not any(a[0] == "buy" for a in acts), "Atılım kısa iken Global Al-kaç almaz")

# avoid listesi
alkac_trade._SEEN.clear()
st.pop("denr")
acts = alkac_trade.gspot_acts({"cash": 100.0, "positions": {}, "pending": {}}, {"use": 0.9}, snap, 100, True, now, st, ("BBB-USDT",))
chk(not any(a[0] == "buy" for a in acts), "avoid listesindeki coin alınmaz")

# eşitleme kilidi
alkac_trade._SEEN.clear()
acts = alkac_trade.gspot_acts({"cash": 100.0, "positions": {}, "pending": {}, "short_ts": 1}, {"use": 0.9}, snap, 100, True, now, st)
chk(not any(a[0] == "buy" for a in acts), "eşitleme kilidi Global alımı keser")

# temiz durumda alım olur
alkac_trade._SEEN.clear()
acts = alkac_trade.gspot_acts({"cash": 100.0, "positions": {}, "pending": {}}, {"use": 0.9}, snap, 100, True, now, st)
chk(any(a[0] == "buy" and a[1] == "BBB-USDT" for a in acts), f"kapılar açıkken kırılım alınır ({acts})")

# Spot kullanım payı
class Live:
    def __init__(self):
        self.s = {"positions": {}, "cash": 1000, "key": "grid", "last_prices": {}, "ak": False}
        self.risk = {}
        self.bought = 0
    def _can_open(self):
        return True
    def _lot(self):
        return 100
    def _room(self, amt):
        return False
    def _buy(self, *a):
        self.bought += 1
        return True
    def _sell_lots(self, *a):
        pass
live = Live()
from bot import okx
mum_sahte.koy("EEE-USDT", config.BASE_URL)
okx.ASK = {"EEE-USDT": 200}
okx.BID = {"EEE-USDT": 199}
okx.SPREAD = {"EEE-USDT": 0.001}
alkac_trade.spot(live, {"EEE-USDT": []}, {"alkac": {"on": True, "since": 1}})
chk(live.bought == 0, "kullanım payı doluyken Spot Al-kaç almaz")

# port bildirimi
class N:
    def __init__(self):
        self.t = []
    def add(self, *a):
        self.t.append(a[1])
from bot import port
st = {"port": {"hold": True, "why": "Al-kaç: açık işlem sınırı doldu", "alkac": True, "told": False}}
n = N()
port.tell(st, n)
chk(n.t == ["Ortak sınır devrede"], f"Al-kaç tutması kendi başlığıyla bildirilir ({n.t})")

print(f"GEÇTİ {ok}")
