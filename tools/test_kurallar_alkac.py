"""Al-kaç açıkken Kurallar eski kapıyı göstermez; ölçüm kural yazmaz, masa kapatmaz.
Al-kaç kapalıyken eski yenileyici yolu durur. Ağ yok.
Çalıştır: python3 tools/test_kurallar_alkac.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import alkac, alkac_olc, alkac_test, kurallar

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


# ölçüm işlevi sentetik mumda çalışır, emir ve kural yazmaz
rows = []
px = 100.0
for i in range(80):
    px *= 1.01 if i % 9 == 0 else 0.999
    rows.append((i * 3600_000, px, px * 1.002, px * 0.998, px, 1000.0))
r = alkac_olc.sim_spot(rows, 0.003, 0.022, 0.016, 8, 16, "mom")
chk(r["n"] >= 0 and "pct" in r, "spot ölçümü sonuç verir")
chk(alkac_olc.measure("simya")["none"] is True, "Simya ölçümü uzun geçmiş yok der")

# Al-kaç açık: elle test kuyruğa alınır, eski tarama başlamaz, uygulama ve yedek reddedilir
st = {"alkac": {"on": True}}
S = {"alkac": {"on": True}, "lev": {}, "gspot": {}, "hisse": {}}
alkac.MODE["on"] = True
k = kurallar._k(st)
kurallar._do(st, S, k, {"id": "t1", "act": "test", "who": "gyen"}, None)
chk("global" in (st["alkac"].get("mq") or {}), "Al-kaç testi ölçüm kuyruğuna girer")
kurallar._do(st, S, k, {"id": "t2", "act": "test", "who": "kyen"}, None)
chk("kyen" not in k["q"] and "fut" not in st["alkac"]["mq"] and "kalktı" in str(k["msg"]["kyen"]["txt"]), "eski Futures testi yok")
kurallar._do(st, S, k, {"id": "a1", "act": "apply", "who": "gyen", "pid": "x"}, None)
chk("uygulanmaz" in str((k.get("msg") or {}).get("gyen", {}).get("txt")), "Al-kaç açıkken eski öneri uygulanmaz")
kurallar._do(st, S, k, {"id": "r1", "act": "restore", "rules": {}}, None)
chk("geri yüklenmez" in str((k.get("msg") or {}).get("yedek", {}).get("txt")), "Al-kaç açıkken yedek geri yüklenmez")

# Al-kaç kapalı: eski test sırası durur
alkac.MODE["on"] = False
st2, S2 = {}, {"alkac": {"on": False}}
k2 = kurallar._k(st2)
kurallar._do(st2, S2, k2, {"id": "t2", "act": "test", "who": "gyen"}, None)
chk("gyen" in k2["q"], "Al-kaç kapalıyken eski Global testi sıraya girer")

src = open(os.path.join(os.path.dirname(__file__), "..", "src", "kurallar.ts"), encoding="utf-8").read()
chk("kmAkH" in src and "KAPALI TUTUYOR" not in src.split("function kmAkH")[1].split("function kmRulesH")[0], "Al-kaç kartı KAPALI TUTUYOR yazmaz")
chk("uzun mum geçmişi yok" in src, "Simya için geçmiş yok yazısı")
# aynı mum koruması yeniden başlamada durur
from bot import alkac_trade, deneme
st3 = {"alkac": {"on": True, "seen": {}}}
alkac_trade.bind_seen(st3)
chk(alkac_trade._fresh("lev", "BTC", 1000), "ilk mum taze")
alkac_trade._remember("lev", "BTC", 1000)
chk(not alkac_trade._fresh("lev", "BTC", 1000), "aynı mum ikinci kez alınmaz")
alkac_trade._SEEN.clear()
alkac_trade.bind_seen(st3)
chk(not alkac_trade._fresh("lev", "BTC", 1000), "yeniden başlayınca aynı mum yine alınmaz")
chk(len(st3["alkac"]["seen"]) <= alkac_trade._SEEN_MAX, "koruma kaydı sınırlı")

chk(deneme.min_budget(3) == 15 and deneme.min_budget(5) == 15 and deneme.min_budget(20) == 15, "Atılım en küçük bütçe 15 altına inmez")
chk(deneme.min_budget(1) == 45, "1x bütçe aynı işlem için büyür")

# Al-kaç açıkken gerekçe bozuldu çıkışı yok
R = {"pos": {"BTC": {"side": 1, "entry": 100.0, "bar": 0, "rule": "B", "lvl": 99.0, "stop": 90, "tp": 120, "d": 1}}, "bar": 0}
class D0:
    def move_stop(self, *a):
        return False
shut = []
deneme._shut = lambda *a: shut.append(a[3])
k = {"c": 98.0, "sign": 0, "atr": 1, "vw": 100, "n": 0}
deneme.decide(D0(), R, {"ak": True, "ak_sl": 0.022, "ak_tp": 0.035, "ak_hold": 16, "ak_since": 0, "on": False}, (900_000, {"BTC": k}), {})
chk(not shut, "Al-kaç açıkken gerekçe bozuldu kapatmaz")
R["pos"]["BTC"]["entry"] = 100.0
k2 = {"c": 97.0, "sign": 0}
deneme.decide(D0(), R, {"ak": True, "ak_sl": 0.022, "ak_tp": 0.035, "ak_hold": 16, "ak_since": 0, "on": False}, (1_800_000, {"BTC": k2}), {})
chk(shut == ["Al-kaç zarar"], "Al-kaç zararı kapatır")

# Global Al-kaç hatasında eski kademe kararı dönmez
from bot import gspot
alkac.MODE["on"] = True
def boom(*a, **k):
    raise RuntimeError("deneme")
alkac_trade.gspot_acts = boom
G = {"positions": {}, "pending": {}, "cool": {}}
acts = gspot.decide(G, {"_state": {"alkac": {"on": True}}, "coins": []}, {"bid": {}, "ask": {}}, "USDT", True, 0)
chk(acts == [], "Al-kaç Global hatasında eski strateji alım açmaz")

alkac.MODE["on"] = False
print("KALDI: " + " · ".join(bad) if bad else f"{ok} kontrol geçti")
sys.exit(1 if bad else 0)
