"""1.213.0 denetim düzeltmeleri. python3 tools/test_alkac_denetim.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bot import alkac, alkac_trade, deneme, kaldirac, meme_gercek

ok, bad = 0, []

def chk(c, n):
    global ok
    ok, _ = (ok + 1, 0) if c else (ok, bad.append(n))

src = open(os.path.join(os.path.dirname(__file__), "..", "src", "app.ts"), encoding="utf-8").read()
chk("'Al-kaç':()" in src and "'Al-kaç':'gold'" in src and "akTopH" in src and "STAB==='spot'||STAB==='gspot'||STAB==='fut'||STAB==='meme'" in src, "Ayarlar Al-kaç işlem sekmelerinin başında, özet ve renk tanımlı")

# aynı mumda yeniden giriş yok
alkac_trade._SEEN.clear()
bars = [(1_700_000_000_000 + i * 3_600_000, 100 + i) for i in range(20)]
bars[-1] = (bars[-1][0], 200)
chk(alkac_trade._fire_h([(t, c, 2.0 if c == 200 else 1.0, c) for t, c in bars], 16, "mom"), "kırılım ateşlenir")
n = 0
for _ in range(8):
    if alkac_trade._fresh("spot", "BTC-USDT", alkac_trade._bar(bars)):
        alkac_trade._remember("spot", "BTC-USDT", alkac_trade._bar(bars))
        n += 1
chk(n == 1, f"aynı mumda tek karar ({n})")
bars2 = bars + [(bars[-1][0] + 3_600_000, 210)]
chk(alkac_trade._fresh("spot", "BTC-USDT", alkac_trade._bar(bars2)), "yeni mumda yeniden bakılır")

# gspot: satılan coinin maliyeti kullanımdan düşer, aynı mumda yeniden alınmaz
alkac_trade._SEEN.clear()
G = {"cash": 100.0, "positions": {"AAA-USDT": {"lots": [{"qty": 1, "cost": 40, "ts": 1, "entry": 40}]}}, "pending": {}}
base = 1_700_000_400_000 - (1_700_000_400_000 % 3_600_000) - 20 * 3_600_000
rows = [(base + i * 900_000, 10 + i * 0.01, 1, 10 + i * 0.01) for i in range(80)]
rows[-1] = (rows[-1][0], 20, 8, 20)
for i in range(76, 80):
    rows[i] = (rows[i][0], rows[i][1] if i < 79 else 20, 8, rows[i][3] if i < 79 else 20)
snap = {"bid": {"AAA-USDT": 50, "BBB-USDT": 20}, "ask": {"AAA-USDT": 50.1, "BBB-USDT": 20},
        "uni": ["BBB-USDT"], "c": {"BBB-USDT": rows, "AAA-USDT": rows}}
st = {"alkac": {"on": True, "since": 1, "rules": alkac.RULES}}
acts = alkac_trade.gspot_acts(G, {"use": 0.9}, snap, 100, True, int(time.time() * 1000), st)
chk(any(a[0] == "sell" and a[1] == "AAA-USDT" for a in acts), f"kârda satış ({acts})")
chk(any(a[0] == "buy" and a[1] == "BBB-USDT" for a in acts), f"satılan pay yeni alıma yer açar ({acts})")
acts2 = alkac_trade.gspot_acts({"cash": 100.0, "positions": {}, "pending": {}}, {"use": 0.9}, snap, 100, True, int(time.time() * 1000), st)
chk(not any(a[0] == "buy" and a[1] == "BBB-USDT" for a in acts2), "aynı mumda ikinci alım yok")

# futures: seans, yön sınırı, kaldıraç
alkac_trade._SEEN.clear()
kaldirac.HISSE = {"NVDA"}
L = kaldirac.new_state({"bank": 100})
rows = [(1_700_000_000_000 + i * 3_600_000, 10, 9, 9.5, 1) for i in range(24)]
rows[-1] = (rows[-1][0], 12, 11, 11.5, 1)
snap = {"c": {"BTC": rows, "NVDA": rows}, "px": {"BTC": 11.5, "NVDA": 11.5}}
cfg = {"coins": ["BTC", "NVDA"], "real_lev": 5, "lev": 3, "max_pos": 3, "hold": False, "hisse_hold": False, "port_hold": False,
       "slip_pct": 0.05, "fee_pct": 0.05, "risk_pct": 1.0}
# hafta sonu: stock_closed True ise hisse açılmaz
import bot.kaldirac_gercek as KG
was = KG.stock_closed
KG.stock_closed = lambda ts=None: True
alkac_trade.lev(L, st, snap, snap["px"], rows[-1][0], cfg)
KG.stock_closed = was
chk("NVDA" not in L["positions"], "hafta sonu hisse açılmaz")
chk("BTC" in L["positions"] and L["positions"]["BTC"].get("ak"), "kripto al-kaç ile açılır")
# aynı mum
n0 = len(L["positions"])
alkac_trade.lev(L, st, snap, snap["px"], rows[-1][0], cfg)
chk(len(L["positions"]) == n0, "futures aynı mumda ikinci giriş yok")

# simya kuralı: yarısı satılır (1.217.0), kâr maliyetin üstünde
r = alkac.RULES["simya"]
chk(r["tp_part"] == 50 and r["tp_pct"] > 2 * (1.0 + 0.5), "Simya kârı gidiş-dönüş maliyetinin üstünde ve yarısı satılır")
chk(meme_gercek.gate_text({"alkac": {"on": True}, "memer": {"trades": []}}) is None, "Al-kaç açıkken Simya kazanç kapısı yeni alımı kesmez")

# Atılım: zarar stopu ve bütçe kapısı
chk(deneme.cfg_of({"deneme": {"on": True, "budget": 10, "lev": 3, "brk": True}})["on"] is False, "bütçe yetmezse Atılım açılmaz")
R = {"pos": {"BTC": {"side": 1, "entry": 100, "now": 97, "bar": 1, "closing": False}}, "log": []}
closed = []
deneme._shut = lambda D, R, c, why: closed.append(why)
deneme._ak_live(None, R, {"ak_sl": 0.022, "ak_tp": 0.035, "ak_hold": 16, "ak_since": 0})
chk(closed == ["Al-kaç zarar"], f"Atılım canlı zararda kapanır ({closed})")

# Futures çıkışı: bölünme beklerken ve elle stop tutuşunda kapatmaz
L2 = kaldirac.new_state({"bank": 100})
L2["positions"]["NVDA"] = {"side": 1, "entry": 100, "now": 100, "stop": 90, "tp": 130, "qty": 1, "margin": 10, "ts": 1}
kaldirac.HISSE = {"NVDA"}
real_split = kaldirac._split
kaldirac._split = lambda *a, **k: True
alkac_trade.lev(L2, st, {"c": {}}, {"NVDA": 50}, 2, cfg)
kaldirac._split = real_split
chk("NVDA" in L2["positions"], "bölünme sürerken Al-kaç kapatmaz")
L2["positions"]["BTC"] = {"side": 1, "entry": 100, "now": 100, "stop": 99, "tp": 130, "qty": 1, "margin": 10, "ts": 1, "hand_hold": True}
alkac_trade.lev(L2, st, {"c": {}}, {"BTC": 90, "NVDA": 100}, 3, cfg)
chk("BTC" in L2["positions"], "elle tutulan stop hemen kapatılmaz")

dn = open(os.path.join(os.path.dirname(__file__), "..", "src", "deneme.ts"), encoding="utf-8").read()
chk("funded * 0.95" in dn, "Atılım kalan zarar botun %95 sınırını kullanır")
app = open(os.path.join(os.path.dirname(__file__), "..", "src", "app.ts"), encoding="utf-8").read()
chk("same&&!offlineData" in app, "çevrimdışıyken aynı kayıt çizimi atlamaz")

# ofis: alkac yoksa açık sayılmaz
of = open(os.path.join(os.path.dirname(__file__), "..", "src", "ofis.ts"), encoding="utf-8").read()
chk("akOn('fut') ? fe" in of and "a.d?.[k]!==false" in app and "o?.alkac?akIn(o,d):(S as any)?.alkac?.on===true" in app, "Ofis eksik Al-kaç ayarını açık saymaz")

if bad:
    print("KALDI", len(bad))
    for b in bad:
        print(" -", b)
    sys.exit(1)
print(ok, "kontrol geçti")
