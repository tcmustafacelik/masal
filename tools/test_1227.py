"""1.227.0 · 31.12.2026 videosu: borsada kapanan işlemin sebebi, saat şeridinde bütün masalar, işaretsiz sıfır."""
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import deneme as D

n = 0
def ok(v, ad):
    global n
    n += 1
    assert v, ad

P = {"side": 1, "entry": 100.0, "stop": 97.8, "tp": 105.0, "margin": 5.0, "lev": 20}
ok(D._exit_why(P, {"closeAvgPx": "97.79"}) == "zarar durdur", "stop")
ok(D._exit_why(P, {"closeAvgPx": "105.01"}) == "hedefe ulaştı", "hedef")
ok("/ hedef" in D._exit_why(P, {"closeAvgPx": "101.5"}), "ikisine de uzak: tahmin yazılmaz")
ok("/ hedef" in D._exit_why(P, {}), "fiyat yok")
ok("/ hedef" in D._exit_why({"side": 1}, {"closeAvgPx": "x"}), "bozuk kayıt")
ok(D._exit_why({**P, "stop": 102.0, "trailed": True}, {"closeAvgPx": "102"}) == "iz süren stop", "iz süren")
# kademe satılmış uzun: ortalama 103,1 ama kalan 60 birim 102'den çıktı (sonuç 1,2 + kademeler 1,0)
q = {**P, "stop": 102.0, "tp": 110.0, "trailed": True, "margin": 3.0, "booked": 1.0}
ok(D._exit_why(q, {"closeAvgPx": "103.1", "realizedPnl": "2.2"}) == "iz süren stop", "kademeli uzun")
k = {**q, "side": -1, "stop": 98.0, "tp": 90.0}
ok(D._exit_why(k, {"closeAvgPx": "96.9", "realizedPnl": "2.2"}) == "iz süren stop", "kademeli kısa")

A = open("src/app.ts", encoding="utf8").read()
ev = A[A.index("function tradeEvents()"):A.index("function tradeWatch()")]
for m in ("'Spot'", "'Hisse' : 'Futures'", "'Global'", "'Simya'", "'Atılım'"):
    ok(m in ev, "saat şeridi / işlem kartı: " + m)
ok(ev.index(".filter((l: any) => l[1] === 'buy' && /^GERÇEK") < ev.index(".slice(0, 15)"), "açılış notu önce süzülür, sonra kesilir")
ok("zc(v)?" in A and "sınır ${nf(ml, 2)} + kâr" in A, "işaretsiz sıfır, kalan risk")
ok("Giriş küçük" not in open("src/meme.ts", encoding="utf8").read(), "Simya: para yetersiz her ekranda aynı söz")
print(f"test_1227: {n} denetim tamam")
