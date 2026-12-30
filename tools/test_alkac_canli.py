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
chk(not alkac_trade._fire([c for _, c, _ in hourly], 16, "mom"), "5 saatlik kapanış 16 saatlik kırılım sayılmaz")

long = []
for h in range(18):
    for q in range(4):
        long.append((hour - (18 - h) * 3_600_000 + q * 900_000, 100.0 + h, 10.0))
long[-1] = (long[-1][0], 200.0, 10.0)
hourly = alkac_trade._hour_rows(long, False, 900_000)
chk(len(hourly) >= 17, f"saatlik kapanış sayısı ({len(hourly)})")
chk(alkac_trade._fire([c for _, c, _ in hourly], 16, "mom"), "17 saatlik kapanışta kırılım ateşlenir")

# Spot kapanış zamanı da aynı saate iner
spot_rows = [(t + 900_000, c) for t, c, _ in long]
hs = alkac_trade._hour_rows(spot_rows, True, 900_000)
chk(alkac_trade._fire([c for _, c, _ in hs], 16, "mom"), "Spot kapanış zamanı saatlik kırılıma iner")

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

print(f"GEÇTİ {ok}")
