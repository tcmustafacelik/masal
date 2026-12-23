"""1.190.0: masa akışı sayımı (bot/akis.py), Simya güven puanı, Futures/Hisse ayrımı. python3 tools/test_akis.py"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import akis, kaldirac, meme  # noqa: E402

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
src = open(os.path.join(os.path.dirname(__file__), "..", "bot", "kaldirac.py"), encoding="utf-8").read()
t("geçmiş test canlı sayıma yazmaz", 'if not L.get("replay"):\n        akis.note(' in src)
print(f"\nSONUÇ {ok} / {n}")
sys.exit(ok != n)
