"""1.183.5 kazanç kapıları: Simya otomatik alım kapısı (_edge_bad), Futures kural kapısı eski kayıtta da çalışır,
hisse kapıdan muaf. python3 tools/test_kapi.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_gercek as M

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)

now = time.time()
M.EDGE_V9 = 0  # yeni biçim (geçiş testleri aşağıda ayrıca)
M.EDGE_FROM = 0  # 1.192.0 başlangıcı ayrı sınanır (tools/test_1192.py)
T = lambda i, p, d=0.05, **k: {"side": "SAT", "ts": (now - d * 86400) * 1000, "mint": f"m{i}", "pnl": p, **k}
chk(M._edge_bad({"trades": [T(i, -1 if i % 3 else 0.5) for i in range(12)]}), "eksi ve düşük kazanma: kapı kapalı")
chk(M._edge_bad({"trades": [T(i, 1 if i % 2 else -0.5) for i in range(12)]}) is None, "artı: kapı açık")
chk(M._edge_bad({"trades": [T(i, -1) for i in range(8)]}) is None, "az işlem: karar yok")
chk(M._edge_bad({"trades": [T(i, -1, d=20) for i in range(12)]}) is None, "eski işlemler pencereden çıktı: açık")
chk(M._edge_bad({"trades": [T(i, -1, hand=True) for i in range(12)]}) is None, "elle işlemler sayılmaz")
chk(M._edge_bad({"trades": [T(i, -1, own=True) for i in range(12)]}) is None, "elle alınıp botça satılanlar sayılmaz")
chk(M._edge_bad({"trades": [T(0, -1)] * 5 + [T(i, 1) for i in range(1, 11)]}) is None, "aynı tokenin kısmi satışları tek sayılır")

# 1.183.7 denetim düzeltmeleri
chk(M._edge_bad({"trades": [T(i, -1, reason="Simya'dan çekim") for i in range(12)]}) is None, "çekim satışları sayılmaz")
chk(M._edge_bad({"trades": [T(i, -1, reason="masa kapatıldı") for i in range(12)]}) is None, "masa kapatma satışları sayılmaz")
hand_al = [{"side": "AL", "ts": (now - 2 * 86400) * 1000, "mint": f"m{i}", "hand": True} for i in range(12)]
M.EDGE_V9 = int(now)
chk(M._edge_bad({"trades": hand_al + [T(i, -1) for i in range(12)]}) is None, "eski satırda elle katılmış token sayılmaz")
M.EDGE_V9 = 0
two = [T(i, -1, bts=1) for i in range(6)] + [T(i, -1, bts=2) for i in range(6)]
chk(M._edge_bad({"trades": two}) is not None, "aynı tokenin ayrı alımları ayrı sayılır")
M.EDGE_V9 = int(now)
mix = [T(i, -1, bts=1) for i in range(12)] + [{"side": "SAT", "ts": (now - 3600) * 1000, "mint": f"m{i}", "pnl": -1} for i in range(12)]
r = M._edge_bad({"trades": mix})
chk(r is not None and "12 otomatik" in r, "geçiş: eski ve yeni satırlar aynı pozisyon sayılır")
M.EDGE_V9 = 0
hs = [{"side": "SAT", "ts": (now - 3600) * 1000, "mint": f"m{i}", "pnl": -1, "hand": True, "reason": "elle satış"} for i in range(6)]
two = [T(i, -1, bts=1) for i in range(6)] + [T(i, -1, bts=2) for i in range(6)]
chk(M._edge_bad({"trades": hs + two}) is not None, "elle satış, botun ayrı alımlarını birleştirmez")
# 1.183.12 sabah/akşam özeti
from bot import baskatip as BK
body = BK.build({"levr": {"eq": 25, "pos": {"NFLX": {}}}, "gspotr": {"eq": 30}}, S={"lev": {"hold": True}, "gspot": {"on": True, "real": False}})
chk("yalnız kapanışı bekleniyor" in body and "Global 30" in body and "yeni alım kapalı" in body, "özet: eski Futures ve Global kapısı yazılır")
body = BK.build({"levr": {"eq": 25, "pos": {"NFLX": {}}}, "gspotr": {"eq": 30}}, S={"lev": {"hold": False}, "gspot": {"on": True, "real": True}})
chk("kapalı" not in body, "özet: kapı açıkken yazılmaz")
# 1.183.19 işaretler (uygulama metinden tahmin etmez)
from bot import kurallar as KR
k = {"msg": {}, "v": 0}
KR._say(k, "gyen", "Öneri uygulanmadı; kural aynı kaldı.", ok=True, tone="info")
chk(k["msg"]["gyen"]["tone"] == "info", "mesaj tonu: bilgi")
KR._say(k, "gyen", "Test yapılamadı")
chk(k["msg"]["gyen"]["tone"] == "warn", "mesaj tonu: varsayılan uyarı")
print("EKSİK", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
