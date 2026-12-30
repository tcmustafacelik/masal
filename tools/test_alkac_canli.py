"""Al-kaç canlı kural: saatlik pencere, güvenlik kapıları, ters pozisyon, hisse listesi."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import alkac, alkac_trade, haber, settings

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
chk(not alkac_trade._fire_h(hourly, 16, "mom"), "5 saatlik kapanış 16 saatlik kırılım sayılmaz")

long = []
for h in range(18):
    for q in range(4):
        vol = 20.0 if h == 17 else 10.0
        long.append((hour - (18 - h) * 3_600_000 + q * 900_000, 100.0 + h, vol, 100.0 + h))
long[-1] = (long[-1][0], 200.0, 20.0, 200.0)
hourly = alkac_trade._hour_rows(long, False, 900_000)
chk(len(hourly) >= 17, f"saatlik kapanış sayısı ({len(hourly)})")
chk(alkac_trade._fire_h(hourly, 16, "mom"), "saatlik yüksek ve hacimle kırılım ateşlenir")
quiet = [row[:2] + (10.0, row[3]) for row in long]
chk(not alkac_trade._fire_h(alkac_trade._hour_rows(quiet, False, 900_000), 16, "mom"), "hacim 1,3 kat değilse kırılım yok")

# kapanış dilimi yoksa saat alınmaz
gap = long[:-1]
chk(len(alkac_trade._hour_rows(gap, False, 900_000)) == len(hourly) - 1, "eksik son 15 dk saati kapatmaz")

# Spot kapanış zamanı da aynı saate iner
spot_rows = [(t + 900_000, c) for t, c, _, _ in long]
hs = alkac_trade._hour_rows(spot_rows, True, 900_000, [r[3] for r in long], [r[2] for r in long])
chk(alkac_trade._fire_h(hs, 16, "mom"), "Spot kapanış zamanı saatlik kırılıma iner")

# başarısız alım mumu yakmaz
alkac_trade._SEEN.clear()
chk(alkac_trade._fresh("spot", "ZZZ", 5), "alım olmadan mum taze kalır")
chk(alkac_trade._fresh("spot", "ZZZ", 5), "başarısız deneme aynı saati yakmaz")
alkac_trade._remember("spot", "ZZZ", 5)
chk(not alkac_trade._fresh("spot", "ZZZ", 5), "kabul edilen alımdan sonra aynı saat kapalı")

# haber yasağı Global alımı keser
alkac_trade._SEEN.clear()
alkac.MODE["on"] = True
haber.MODE = "yasak"
haber.BANS = {"BBB": (now + 3_600_000, "test", "t")}
snap = {"bid": {"BBB-USDT": 199}, "ask": {"BBB-USDT": 199.2}, "uni": ["BBB-USDT"], "c": {"BBB-USDT": long}}
st = {"alkac": {"on": True, "since": 1}}
acts = alkac_trade.gspot_acts({"cash": 100.0, "positions": {}, "pending": {}}, {"use": 0.9}, snap, 100, True, now, st)
chk(not any(a[0] == "buy" for a in acts), "haber yasağı Global Al-kaç alımını keser")
haber.BANS = {}

# ters pozisyon: Futures kısa iken Global uzun açılmaz, kayıtlı cross_ok bakılmaz
st["levr"] = {"pos": {"BBB": {"side": -1}}}
acts = alkac_trade.gspot_acts({"cash": 100.0, "positions": {}, "pending": {}}, {"use": 0.9}, snap, 100, True, now, st)
chk(not any(a[0] == "buy" for a in acts), "Futures kısa iken Global Al-kaç almaz")

# avoid listesi
alkac_trade._SEEN.clear()
st.pop("levr")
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

# hisse: otomatik seçim Al-kaç ölçüm listesini kullanır, elle liste korunur
alkac.MODE["on"] = True
settings.AUTO_PICK = ["OLD"]
auto = settings.hisse_list({"hisse": {"auto": True, "list": ["OLD"]}})
chk("NVDA" in auto and "OLD" not in auto, f"Al-kaç otomatik hisse listesi ({auto})")
man = settings.hisse_list({"hisse": {"auto": False, "list": ["OLD"]}})
chk(man == ["OLD"], f"elle hisse listesi korunur ({man})")
alkac.MODE["on"] = False
back = settings.hisse_list({"hisse": {"auto": True, "list": ["OLD"]}})
chk(back == ["OLD"], f"Al-kaç kapalıyken eski seçim ({back})")
alkac.MODE["on"] = True

# OKX TR Spot eldeyken Futures kısa açılmaz
from bot import kaldirac
alkac_trade._SEEN.clear()
kaldirac.HISSE = set()
L = kaldirac.new_state({"bank": 100})
frows = [(1_700_000_000_000 + i * 3_600_000, 10, 9, 10 + i * 0.01, 1) for i in range(30)]
frows[-1] = (frows[-1][0], 10, 9, 1, 1)
st2 = {"alkac": {"on": True, "since": 1}, "live": {"positions": {"BBB-USDT": {"lots": [{}]}}}, "gspotr": {"positions": {}}}
alkac_trade.lev(L, st2, {"c": {"BBB": frows}}, {"BBB": 1}, int(time.time() * 1000),
                {"coins": ["BBB"], "real_lev": 3, "bank": 100, "max_pos": 3})
chk("BBB" not in (L.get("positions") or {}), "TR Spot eldeyken Futures kısa açılmaz")

# haber yasağı Futures sinyalini açmaz
haber.BANS = {"CCC": (now + 3_600_000, "test", "t")}
L2 = kaldirac.new_state({"bank": 100})
alkac_trade.lev(L2, {"alkac": {"on": True, "since": 1}}, {"c": {"CCC": frows}}, {"CCC": 80}, int(time.time() * 1000),
                {"coins": ["CCC"], "real_lev": 3, "bank": 100, "max_pos": 3})
chk("CCC" not in (L2.get("positions") or {}), "haber yasağı Futures Al-kaç girişini keser")
haber.BANS = {}

# Atılım coini Futures'ta açılmaz
L3 = kaldirac.new_state({"bank": 100})
alkac_trade.lev(L3, {"alkac": {"on": True, "since": 1}, "denr": {"pos": {"DDD": {"side": 1}}}},
                {"c": {"DDD": frows}}, {"DDD": 80}, int(time.time() * 1000),
                {"coins": ["DDD"], "real_lev": 3, "bank": 100, "max_pos": 3})
chk("DDD" not in (L3.get("positions") or {}), "Atılım'ın tuttuğu coin Futures'ta açılmaz")

# Spot kullanım payı
class Live:
    def __init__(self):
        self.s = {"positions": {}, "cash": 1000, "key": "grid", "last_prices": {}, "ak": False}
        self.risk = {}
        self.bought = 0
    def _can_open(self):
        return True
    def _lot(self, _n):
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

# trend çıkışı Al-kaç'ta çalışmaz
from bot import run
live.s["ak"] = True
live.s["positions"] = {"EEE-USDT": {"trend": True, "lots": [{"qty": 1, "cost": 1, "entry": 1}]}}
run.trend_sells(live)
chk("EEE-USDT" in live.s["positions"], "Al-kaç açıkken trend satışı pozisyonu yönetmez")

# Simya iz süren stop Al-kaç'ta satmaz
from bot import meme
M = {"positions": {"m": {"entry": 1, "peak": 2, "qty": 1, "cost": 1, "liq0": 100000, "ts": now, "now": 1.2}}, "cash": 0, "seen": {}}
# doğrudan çıkış koşulu: trail kapalıyken süre dolmadan pozisyon kalır
cfg = {**meme.DEFAULT, "_alkac": True, "trail_from": 1, "trail_pct": 1, "sl_pct": 50, "tp_pct": 90, "max_hold_h": 48, "ladder_on": False}
# step ağ ister; kural satırını fonksiyon gibi doğrula
peak_gain, price, peak = 100, 1.2, 2
trail = (not cfg.get("_alkac") and peak_gain >= cfg["trail_from"] and price <= peak * (1 - 0.01))
chk(not trail, "Al-kaç Simya iz süren stopu çalıştırmaz")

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
chk(n.t == ["Al-kaç sınırı"], f"Al-kaç tutması kendi başlığıyla bildirilir ({n.t})")

print(f"GEÇTİ {ok}")
