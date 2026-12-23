"""1.190.0: masa akışı sayımı (bot/akis.py), Simya güven puanı, Futures/Hisse ayrımı. python3 tools/test_akis.py"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import akis, kaldirac, kaldirac_gercek as kg, meme, meme_gercek as mg  # noqa: E402

ok = n = 0


def t(ad, c):
    global ok, n
    n += 1
    ok += bool(c)
    print("✓" if c else "✗", ad)


now = int(time.time() * 1000)
D = {}
akis.note(D, "a", now, "çok yeni (3 dk)", meme.FLOW)
akis.note(D, "b", now, "ilk 10 cüzdan %40", meme.FLOW)
akis.note(D, "c", now, None, meme.FLOW)
akis.note(D, "d", now - akis.KEEP - 1, None, meme.FLOW)
P = akis.public(D)
t("sinyal 3, geçen 1 (24 saatten eskisi sayılmaz)", P["sig"] == 3 and P["ok"] == 1)
akis.note(D, "a", now, None, meme.FLOW)
P = akis.public(D)
t("aynı token bir kez sayılır, son karar geçerli", P["sig"] == 3 and P["ok"] == 2 and P["red"] == [["cüzdan yoğun", 1]])
t("tanınmayan engel 'fren' olur", (akis.note(D, "e", now, "bilinmeyen", meme.FLOW), D["flow"]["e"][1])[1] == "fren")
for i in range(120):
    akis.note(D, f"x{i}", now - akis.KEEP - 5, None, meme.FLOW)
akis.note(D, "son", now, None, meme.FLOW)
t("eski kayıtlar birikmez", len(D["flow"]) < 20)
t("boş kayıt sorun çıkarmaz", akis.public({})["sig"] == 0 and akis.public(None)["sig"] == 0)
t("güven puanı 100 − risk", meme._safe({"score_normalised": 12}) == 88 and meme._safe({}) is None and meme._safe(None) is None and meme._safe({"score_normalised": 0}) == 100)

# Futures sinyali gerçek karar yolundan geçer (_step_coin yerine sayım noktası): kapı kapalıyken kripto elenir, hisse ayrı sayılır
kaldirac.HISSE = {"NVDA"}
L = {"flow": {}}
akis.note(L, "BTC", now, "kural yenileyici yeni girişi kapattı (sağlam artı ayar yok)", kaldirac.FLOW)
akis.note(L, "NVDA", now, None, kaldirac.FLOW)
k, h = akis.public(L, lambda c: c not in kaldirac.HISSE), akis.public(L, lambda c: c in kaldirac.HISSE)
t("kripto ve hisse akışı ayrı", k["sig"] == 1 and k["red"] == [["yenileyici kapalı", 1]] and h["sig"] == 1 and h["ok"] == 1 and h["red"] == [])
t("sayım başlangıcı bir kez yazılır", k["t0"] == h["t0"] == L["flow_t0"])
t("geçen, sonraki elenmeyle geri düşmez", (akis.note(L, "NVDA", now, "en fazla 5 pozisyon", kaldirac.FLOW), L["flow"]["NVDA"][1])[1] == "ok")

# emir yolunda hiçbir durumda hata vermez
try:
    akis.note(None, "a", now, None, ())
    akis.note({"flow": 5, "flow_v": 2}, "a", now, None, ())
    akis.real({}, "a", False, None, ())
    akis.real(None, "a", False, "x", ())
    kg._flow({}, ["open"], False, None)
    kg._flow(None, None, False, None)
    t("bozuk kayıtta hata vermez", True)
except Exception as e:
    t(f"bozuk kayıtta hata vermez ({e})", False)

# Futures gerçek masa: sonuç masanın kendi notundan
R = {"on": True, "pos": {}, "log": [], "opening": {}}
ev = lambda c, why="36 sa zirvesi": ["open", c, 1, 100, 5, 10, why]
L = {"flow": {}}
akis.public(L)  # sayım sürümü
for c in ("SOL", "XRP", "ADA", "BNB", "LTC"):
    akis.note(L, c, now - 5, None, kaldirac.FLOW)


def ac(c, text=None, pos=False, why="36 sa zirvesi"):
    had, n0 = c in R["pos"], kg._last(R)
    if text:
        R["log"].append([now, "risk", text])
    if pos:
        R["pos"][c] = {"side": 1}
    kg._flow(R, ev(c, why), had, n0)


ac("SOL", "GERÇEK AÇ SOL UZUN 3x", True)
ac("XRP", "GERÇEK ENGEL XRP UZUN: en küçük işlem bile bütçe/risk sınırını aşıyor")
ac("ADA")  # not yok: borsa hatası
R["opening"]["BNB"] = {}
ac("BNB", "GERÇEK BNB UZUN: açma emrinin sonucu öğrenilemedi (bağlantı)")
ac("LTC", "GERÇEK ENGEL LTC UZUN: seans: ABD borsası kapalı (hafta sonu / tatil)")
ac("DOT", "GERÇEK AÇ DOT UZUN 3x", True, "elle açıldı")
P = akis.public(L, None, R)
t("açılan yalnız sinyalle açılan (elle açma sayılmaz)", P["got"] == 1 and "DOT" not in R["flow"])
t("masa ret sebepleri", dict(P["no"]) == {"tutar küçük": 1, "borsa almadı": 1, "sonuç bekleniyor": 1, "seans kapalı": 1})
R["pos"]["BNB"] = {"side": 1}
t("sonradan doğrulanan emir açılan sayılır", akis.public(L, None, R)["got"] == 2)
del R["pos"]["SOL"]
t("kapanan pozisyon 24 saat açılan sayılır", akis.public(L, None, R)["got"] == 2)
t("gerçek masa kapalıysa sayı yok", akis.public(L, None, {**R, "on": False})["got"] is None and akis.public(L)["got"] is None)

# Simya gerçek masa: ret, 6 saatte bir yazılan notta da her seferinde sayılır; karar değişmez
cfg = {**meme.DEFAULT, "max_pos": 5, "size_pct": 15}
R = {"dead": "", "pos": {}, "sol": 0.0, "solpx": 100, "log": [], "trades": []}
mg._buy(None, R, ["buy", "m1", "AAA", "hacim"], cfg)
mg._buy(None, R, ["buy", "m2", "BBB", "hacim"], cfg)
t("Simya: boş SOL yok iki token için de sayılır, not bir kez", [v[1] for v in R["flow"].values()] == ["boş SOL yok"] * 2 and len(R["log"]) == 1)
mg._buy(None, R, ["buy", "m3", "CCC", "elle", {"usd": 5, "id": "x1"}], cfg)
t("Simya: elle alım akışa sayılmaz", "m3" not in R["flow"])

src = open(os.path.join(os.path.dirname(__file__), "..", "bot", "kaldirac.py"), encoding="utf-8").read()
t("geçmiş test canlı sayıma yazmaz", 'if not L.get("replay"):\n        akis.note(' in src)
print(f"\nSONUÇ {ok} / {n}")
sys.exit(ok != n)
