"""Al-kaç canlı kural: saatlik pencere, güvenlik kapıları, ters pozisyon, hisse listesi."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import alkac_trade, haber

ok = 0


def chk(c, m):
    global ok
    if not c:
        raise SystemExit("KALDI: " + m)
    ok += 1
    print("  ok ", m)


# 16 adet 15 dk mum 4 saattir: saatlik kural ateşlenmez. 17 saatlik kapanış gerekir.
now = int(time.time() * 1000)
hour = now // 3_600_000 * 3_600_000
short = []
for h in range(5):
    for q in range(4):
        short.append((hour - (5 - h) * 3_600_000 + q * 900_000, 100.0, 10.0))
short[-1] = (short[-1][0], 140.0, 10.0)
hourly = alkac_trade._hour_rows(short, False, 900_000)
chk(not alkac_trade._fire_h(hourly, 16), "5 saatlik kapanış 16 saatlik kırılım sayılmaz")

long = []
for h in range(18):
    for q in range(4):
        vol = 20.0 if h == 17 else 10.0
        long.append((hour - (18 - h) * 3_600_000 + q * 900_000, 100.0 + h, vol, 100.0 + h))
long[-1] = (long[-1][0], 200.0, 20.0, 200.0)
hourly = alkac_trade._hour_rows(long, False, 900_000)
chk(len(hourly) >= 17, f"saatlik kapanış sayısı ({len(hourly)})")
chk(alkac_trade._fire_h(hourly, 16), "saatlik yüksek ve hacimle kırılım ateşlenir")
quiet = [row[:2] + (10.0, row[3]) for row in long]
chk(not alkac_trade._fire_h(alkac_trade._hour_rows(quiet, False, 900_000), 16), "hacim 1,3 kat değilse kırılım yok")

# kapanış dilimi yoksa saat alınmaz
gap = long[:-1]
chk(len(alkac_trade._hour_rows(gap, False, 900_000)) == len(hourly) - 1, "eksik son 15 dk saati kapatmaz")

# Spot kapanış zamanı da aynı saate iner
spot_rows = [(t + 900_000, c) for t, c, _, _ in long]
hs = alkac_trade._hour_rows(spot_rows, True, 900_000, [r[3] for r in long], [r[2] for r in long])
chk(alkac_trade._fire_h(hs, 16), "Spot kapanış zamanı saatlik kırılıma iner")

# başarısız alım mumu yakmaz
alkac_trade._SEEN.clear()
chk(alkac_trade._fresh("spot", "ZZZ", 5), "alım olmadan mum taze kalır")
chk(alkac_trade._fresh("spot", "ZZZ", 5), "başarısız deneme aynı saati yakmaz")
alkac_trade._remember("spot", "ZZZ", 5)
chk(not alkac_trade._fresh("spot", "ZZZ", 5), "kabul edilen alımdan sonra aynı saat kapalı")

# haber yasağı Global alımı keser
alkac_trade._SEEN.clear()
haber.MODE = "yasak"
haber.BANS = {"BBB": (now + 3_600_000, "test", "t")}
snap = {"bid": {"BBB-USDT": 199}, "ask": {"BBB-USDT": 199.2}, "uni": ["BBB-USDT"], "c": {"BBB-USDT": long}}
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
chk(any(a[0] == "buy" and a[1] == "BBB-USDT" for a in acts), f"kapılar açıkken saatlik kırılım alınır ({acts})")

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
okx.HI["EEE-USDT"] = [r[3] for r in long]
okx.VOL["EEE-USDT"] = [r[2] for r in long]
okx.ASK = {"EEE-USDT": 200}
okx.BID = {"EEE-USDT": 199}
okx.SPREAD = {"EEE-USDT": 0.001}
spot_bars = [(t + 900_000, c) for t, c, _, _ in long]
alkac_trade.spot(live, {"EEE-USDT": spot_bars}, {"alkac": {"on": True, "since": 1}})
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
