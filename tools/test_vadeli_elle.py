"""Futures'ta elle açılan pozisyon (1.181.0): borsada masanın emir kimliği olmayan pozisyon gerçek masaya "borsadan
alındı" olarak katılır, sinyal motoru ona ATR'ye göre zarar durdur / kâr al kurar ve bot kurallarıyla yönetir;
katılma anına kadarki kâr/zarar masanın sonucuna yazılmaz, sinyal kasasına hiç yazılmaz. Masa durmuşsa, gerçek masa
kapalıysa ya da anahtar kapalıysa katılmaz; masanın kendi emriyle açılmış sahipsiz pozisyon eskisi gibi kapatılır.
Çalıştır: python3 tools/test_vadeli_elle.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import kaldirac as K, kaldirac_gercek as G

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


class D:
    def __init__(self, ours=None):
        self._ours, self.closed = ours, []

    def ours(self, c, since):
        return self._ours

    def specs(self):
        return {"SOL-USDT-SWAP": {"lotSz": 1, "minSz": 1, "tickSz": 0.01, "ctVal": 0.1}}

    def close(self, c, side):
        self.closed.append(c)


now = int(time.time() * 1000)
X = {"instId": "SOL-USDT-SWAP", "pos": "-5", "posSide": "net", "avgPx": "200", "markPx": "190", "upl": "5",
     "margin": "33", "lever": "10", "liqPx": "250", "cTime": str(now - 3600_000), "mgnMode": "cross"}
cfg = {"real": True, "hand_sync": True, "coins": ["BTC"], "_held": []}

# 1) katılma
G._ORPH.clear()
R = G._new(cfg); R["realized"] = 2.0
G._orphans(D(), R, cfg, {"SOL": X})
p = R["pos"].get("SOL")
chk(p and p["hand"] and not p["core"] and p["side"] == -1, f"elle KISA pozisyon katıldı {p}")
chk(p and "borsadan alındı" in p["why"] and p["mgn"] == "cross" and p["lev"] == 10, "etiket, teminat türü ve kaldıraç korunur")
chk(abs(R["realized"] - (2.0 - 5.0)) < 1e-9, f"katılmadan önceki kâr masanın sonucuna yazılmaz {R['realized']}")
chk(not any("kapatılıyor" in l[2] for l in R["log"]), "katılan pozisyon kapatılmaz")

# 2) katılmayan durumlar
for name, c2, R2 in (("masa kapalı", {**cfg, "real": False}, G._new(cfg)), ("anahtar kapalı", {**cfg, "hand_sync": False}, G._new(cfg)),
                     ("günlük sınır", cfg, {**G._new(cfg), "halt": "x"}), ("toplam sınır", cfg, {**G._new(cfg), "dead": "x"})):
    G._ORPH.clear()
    G._orphans(D(), R2, c2, {"SOL": X})
    chk("SOL" not in R2["pos"], f"{name}: katılmaz")
G._ORPH.clear()
R2, d2 = G._new(cfg), D(ours={"clOrdId": "x"})
G._orphans(d2, R2, cfg, {"SOL": X})
chk(R2["pos"].get("SOL") and not R2["pos"]["SOL"].get("hand") and R2["pos"]["SOL"].get("closing"), "masanın kendi emriyle açılmış sahipsiz pozisyon kapatılır (eskisi gibi)")

# 3) motora bağlanma: istek → motor ATR'yle stop/hedef → gerçek masa aynı seviyeleri alır
L = K.new_state({"bank": 100.0})
G._hand_link(L, R, cfg)
chk("SOL" in L["hand_req"] and not p["core"], "motora katılım isteği gitti")
rows = [(now - (40 - i) * 3600_000, 201.0, 199.0, 200.0, 1.0) for i in range(40)]  # ATR ≈ 2
kcfg = {**K.DEFAULT, "sl_atr": 6.0, "tp_atr": 24.0}
K._hand_take(L, {"c": {"SOL": rows}}, {"SOL": 190.0}, now, kcfg)
q = L["positions"].get("SOL")
chk(q and q["hand"] and abs(q["stop"] - (200 + 6 * q["atr"])) < 1e-6 and abs(q["tp"] - (200 - 24 * q["atr"])) < 1e-6,
    f"motor bot kuralıyla stop/hedef kurdu {q}")
chk(q and q["sold"] == K.lad_want(10 / q["atr"]), "katılmadan önce geçilen kademeler satılmaz")
chk(not L["hand_req"], "istek tamamlandı")
G._hand_link(L, R, cfg)
chk(p["core"] and p["prot"] and abs(p["stop"] - q["stop"]) < 1e-9 and "SOL" in cfg["_held"], "gerçek masa korumayı bot seviyesine kurar")

# 4) motorda yönetim: sinyal kasası etkilenmez, karar gerçek masaya gider
bank = L["bank"]
chk(K._upnl(q, 150.0) == 0.0, "elle pozisyonun kâr/zararı sinyal kasasına sayılmaz")
K._manage(L, "SOL", q, q["stop"] + 1, now, kcfg)
chk("SOL" not in L["positions"] and L["ev"][-1][0] == "close" and L["bank"] == bank and not L["trades"],
    f"stop: kapatma kararı gerçek masaya gitti, kasaya yazılmadı {L.get('ev')}")

# 5) borsada elle kapatılınca motordaki kayıt temizlenir
L2 = K.new_state({"bank": 100.0})
L2["positions"]["SOL"] = dict(q)
G._hand_link(L2, G._new(cfg), cfg)
chk("SOL" not in L2["positions"], "borsada kapanan elle pozisyon motorda hak tutmaz")

print(f"SONUÇ {ok} / {ok + len(bad)}")
for b in bad:
    print("HATA:", b)
sys.exit(1 if bad else 0)
