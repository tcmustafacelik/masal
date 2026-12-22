"""1.183.0 kârlılık, risk freni ve sade ajan masası. Çalıştır: python3 tools/test_karlilik.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bot import settings, kaldirac, kural_yen, hisse_sec, transfer, meme, meme_gercek, pnl, port, config

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
        print("  ✓", n)
    else:
        bad.append(n)
        print("  ✗", n)


print("1. Futures varsayılanları")
chk(settings.DEFAULTS["lev"]["lad_on"] is True, "ayar varsayılanı lad_on açık (1.185.0)")
chk(settings.DEFAULTS["lev"]["cross_ok"] is False, "ayar varsayılanı cross_ok kapalı")
chk(kaldirac.DEFAULT["lad_on"] is True, "motor varsayılanı lad_on açık (1.185.0)")
chk(config.CROSS_OK is False, "config.CROSS_OK varsayılan kapalı")
s = settings._merge(settings.DEFAULTS, {"lev": {"lad_on": False, "cross_ok": True}})
chk(s["lev"]["lad_on"] is False and s["lev"]["cross_ok"] is True, "kullanıcının seçimi ayarı ezmez")
s2 = settings._merge(settings.DEFAULTS, {})
chk(s2["lev"]["lad_on"] is True and s2["lev"]["cross_ok"] is False, "eski kayıtta anahtar yoksa yeni varsayılan")

print("2. Hisse: yalnız iki yarı artı, doldurma yok")
r = {
    "AAA": [10.0, 1.0, 20, 5.0, 10, 4.0],
    "BBB": [8.0, 0.5, 18, 6.0, 10, 2.0],
    "CCC": [12.0, -1.0, 22, 7.0, 10, 3.0],  # toplam artı, yarı eksi
    "DDD": [-2.0, -3.0, 15, 8.0, 10, -4.0],
    "EEE": [3.0, 0.2, 10, 4.0, 5, -0.1],  # 1,5 kat ücret eksi
}
pk = hisse_sec.pick(r, 8)
chk(pk == ["AAA", "BBB"], f"yalnız iki yarı + ücret artı: {pk}")
chk("CCC" not in pk and len(pk) < 8, "PICK_N'e eksi sembolle doldurulmaz")
chk(hisse_sec.both_ok([10.35, -2.0, 25, 9.37]) is False, "hisse_test biçimi: yarı eksi elenir")
chk(hisse_sec.both_ok([5.16, 1.98, 27, 5.01]) is True, "hisse_test biçimi: iki yarı artı geçer")

print("3. Futures yenileyici: sağlam ayar yoksa yeni giriş kapalı")
st = {"kyen": {"ts": 1, "weak": True, "open": False, "core": {"brk_h": 36, "sl_atr": 7.0, "tp_atr": 12.0}}}
kural_yen.apply(st)
chk(kural_yen.allow({"auto": True}) is False, "weak kayıt yeni girişi kapatır")
chk(kural_yen.allow({"auto": False}) is True, "elle kural: yenileyici kapıyı yönetmez")
st2 = {"kyen": {"ts": 1, "weak": False, "open": True, "core": {"brk_h": 36, "sl_atr": 7.0, "tp_atr": 12.0}}}
kural_yen.apply(st2)
chk(kural_yen.allow({"auto": True}) is True, "sağlam kural açık kalır")
# _record weak → open False
st3 = {}
kural_yen._record(st3, {"pick": None, "why": "zayıf", "weak": True, "cur": [-1, -1, -1, 10, 3], "best": None}, None)
chk(st3["kyen"]["open"] is False and st3["kyen"]["weak"] is True, "kayıt: weak → open False")
chk(kural_yen.ST["open"] is False, "apply sonrası kapı kapalı")

print("4. auto_split kapalı ızgara masasına para yazmaz")
chk(transfer.desk_split(20, False, "split", True) == {"fut": 20.0, "gs": 0.0, "simya": 0.0}, "Global kapalı → hepsi Futures")
chk(transfer.desk_split(20, True, "split", False) == {"fut": 0.0, "gs": 20.0, "simya": 0.0}, "Futures kapalı → hepsi Global")
chk(transfer.desk_split(20, False, "split", False) == {"fut": 0.0, "gs": 0.0, "simya": 0.0}, "ikisi kapalı → masaya yazılmaz")
chk(transfer._desk_live({"gspot": {"on": True, "real": False}}, "gs") is False, "Global real kapalı = canlı değil")
chk(transfer._desk_live({"gspot": {"on": True, "real": True}}, "gs") is True, "Global real açık = canlı")
chk(transfer._desk_live({"lev": {"on": True, "hold": True}}, "fut") is False, "Futures hold = canlı değil")
chk(transfer._desk_live({"lev": {"on": True, "hold": False}}, "fut") is True, "Futures hold yok = canlı")
chk(transfer._desk_live({"spot": {"hold": True}}, "spot") is False, "Spot yenileyici kapalı")
# eski çağrı (fut_live varsayılan True) geriye uyumlu
chk(transfer.desk_split(20, True, "split")["gs"] == 10.0, "eski desk_split çağrısı çalışır")

print("5. Simya max_loss, satış etkisi, gölge net")
chk(settings.DEFAULTS["meme"]["max_loss"] == 15.0, "Simya max_loss varsayılan 15")
chk(meme_gercek.DEFAULT["max_loss"] == 15.0, "gerçek masa max_loss varsayılan 15")
# satış etkisi: yüksek etki önce bekler
p = {"sym": "T", "imp_n": 0}
skip, why, split = meme_gercek._sell_impact(p, {"priceImpact": 9.0}, {"max_slip": 3}, "kâr al", 1.0)
chk(skip is True and "fiyat etkisi" in why, f"normal satış yüksek etkide bekler: {why}")
p["imp_n"] = 3
skip, why, split = meme_gercek._sell_impact(p, {"priceImpactPct": 0.09}, {"max_slip": 3}, "kâr al", 1.0)
chk(skip is False and split is True, "sınırlı denemeden sonra bölünmüş satış")
p["imp_n"] = 6
skip, why, split = meme_gercek._sell_impact(p, {"priceImpact": 9.0}, {"max_slip": 3}, "kâr al", 1.0)
chk(skip is False and split is False and "kilitlenmesin" in why, "son çare: pozisyon kilitlenmez")
p2 = {"sym": "T"}
skip, why, split = meme_gercek._sell_impact(p2, {"priceImpact": 9.0}, {"max_slip": 3}, "zarar kes %-16", 1.0)
chk(skip is True, "acil çıkış ilk turda bir kez bekler")
p2["imp_n"] = 1
skip, why, split = meme_gercek._sell_impact(p2, {"priceImpact": 9.0}, {"max_slip": 3}, "zarar kes %-16", 1.0)
chk(skip is False, "acil çıkış kısa denemeden sonra satılır")
# etki yoksa (eski kotasyon) satış serbest
skip, why, split = meme_gercek._sell_impact({"sym": "T"}, {"outAmount": "1"}, {"max_slip": 3}, "kâr al", 1.0)
chk(skip is False and split is False, "etki okunamazsa satış engellenmez")

# gölge: zarar kes yolu ham +% yerine net eksi
row = {"px": 1.0, "lo": 0.80, "hi": 1.05, "p1": -18.0, "p6": -20.0}
net = meme.golge_sim(row, dict(meme.DEFAULT))
chk(net is not None and net < -10, f"gölge SL + ücret: net {net}")
row2 = {"px": 1.0, "lo": 0.99, "hi": 1.40, "p1": 30.0, "p6": 35.0}
net2 = meme.golge_sim(row2, dict(meme.DEFAULT))
chk(net2 is not None and net2 > 0, f"gölge yükseliş kademe sonrası artı: {net2}")
# ham 6s değişimi +35 iken net ücret düşülmüş olmalı
chk(net2 < 35, "gölge net, ham fiyat değişiminden küçük (ücret/kayma)")

print("6. Kalıcı net defter 300 tavanını aşar")
state = {}
for i in range(350):
    pnl.add(state, "spot", {"ts": 1000 + i, "sym": "BTC-USDT", "side": "SAT", "pnl": 1.0 if i % 2 == 0 else -0.4, "fee": 0.01})
pub = pnl.public(state)
chk(pub["spot"]["n"] == 350, f"350 işlem defterde durur ({pub['spot']['n']})")
chk(pub["spot"]["pnl"] != 0, "net kâr sıfır değil")
# aynı parmak izi ikinci kez sayılmaz
pnl.add(state, "spot", {"ts": 1000, "sym": "BTC-USDT", "side": "SAT", "pnl": 1.0, "fee": 0.01})
chk(pnl.public(state)["spot"]["n"] == 350, "çift yazım yok")
# ingest eski state
st = {"live": {"trades": [{"ts": 1, "side": "SAT", "inst": "ETH-USDT", "pnl": 2.5, "reason": "kademe"}]},
      "gspotr": {"trades": [{"ts": 2, "side": "SAT", "sym": "SOL", "pnl": -1, "reason": "Trend avcısı · İz süren stop"}]},
      "memer": {"trades": [{"ts": 3, "side": "SAT", "sym": "X", "pnl": 4}]},
      "levr": {"trades": [{"ts": 4, "side": "UZUN", "sym": "BTC", "pnl": 3}]}}
led = pnl.public(st)
chk(led["spot"]["n"] == 1 and led["trend"]["n"] == 1 and led["simya"]["n"] == 1 and led["fut"]["n"] == 1,
    f"ingest masaları ayırır { {k: led[k]['n'] for k in ('spot','trend','simya','fut')} }")
# eski state pnl yok → boş defter
chk(pnl.box({})["d"]["simya"]["n"] == 0, "eski state.json güvenli varsayılan")

print("7. Portföy günlük / haftalık düşüş freni")
S = {"risk": {"port_day_pct": 8, "port_week_pct": 15}}
state = {"xfer": {"usdtry": 40},
         "live": {"cash": 4000, "positions": {}, "last_prices": {}, "start_cash": 4000, "key": "grid"},
         "gspotr": {"eq": 100, "start": 100},
         "levr": {"eq": 100, "funded": 100},
         "memer": {"value": 50, "start": 50}}
# engine.Portfolio live için key gerekir; equity() hata yerse nakit kullanılır
P = port.tick(state, S, now=1_700_000_000)
chk(P["hold"] is False, "başlangıçta fren yok")
# %10 düşüş
state["gspotr"]["eq"] = 50
state["levr"]["eq"] = 50
state["memer"]["value"] = 20
P = port.tick(state, S, now=1_700_000_000)
chk(P["hold"] is True and "günlük" in (P.get("why") or ""), f"günlük düşüş freni: {P.get('why')}")
# sınır 0 = kapalı
S0 = {"risk": {"port_day_pct": 0, "port_week_pct": 0}}
state0 = dict(state)
state0["port"] = {}
P0 = port.tick(state0, S0, now=1_700_000_000)
# taban yeniden kurulur; hold False çünkü limit 0
chk(P0["hold"] is False, "sınır 0 iken fren kapalı")
chk(settings.DEFAULTS["risk"]["port_day_pct"] == 8 and settings.DEFAULTS["risk"]["port_week_pct"] == 15,
    "portföy freni varsayılanları")

print("8. Ekran: Simya elde tokenler sırası ve masa kartları")
meme_js = open(os.path.join(os.path.dirname(__file__), "..", "src", "meme.ts"), encoding="utf-8").read()
i_pos = meme_js.find("Elde tokenler")
i_tr = meme_js.find("İşlemler")
i_ag = meme_js.find("Ajanlar<span")
chk(0 < i_pos < i_tr < i_ag, "Simya: Elde tokenler, İşlemler, Ajanlar sırası duruyor")
app = open(os.path.join(os.path.dirname(__file__), "..", "src", "app.ts"), encoding="utf-8").read()
chk("function deskUnits" in app and "Nöbet / Korumalar" in app, "Ajan masası masa birimlerine indi")
chk("['scan', 'i-eye', 'Gözcü'" not in app, "eski Gözcü boru hattı kartı ajan masasında yok")

print()
print(f"{ok} geçti, {len(bad)} kaldı")
if bad:
    sys.exit(1)
