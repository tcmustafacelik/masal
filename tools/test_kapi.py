"""1.183.5 kazanç kapıları: Simya otomatik alım kapısı (_edge_bad), Futures kural kapısı eski kayıtta da çalışır,
hisse kapıdan muaf. python3 tools/test_kapi.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_gercek as M, kural_yen as KY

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

KY.apply({"kyen": {"cur": [-7.1, 6.5, -12.3, 26.2, 307], "weak": None, "pick": None}})
chk(KY.allow({}) is False, "eski kayıt (weak yok) zayıf kural: Futures kapısı kapalı")
KY.apply({"kyen": {"cur": [5.0, 2.0, 3.0, 10, 100], "weak": None}})
chk(KY.allow({}) is True, "sağlam kural: açık")
KY.apply({"kyen": {"cur": [-7.1, 6.5, -12.3, 26.2, 307], "weak": None}})
chk(KY.allow({"auto": False}) is True, "kendi kuralı (auto kapalı): kapı karışmaz")
# 1.183.7 denetim düzeltmeleri
chk(M._edge_bad({"trades": [T(i, -1, reason="Simya'dan çekim") for i in range(12)]}) is None, "çekim satışları sayılmaz")
chk(M._edge_bad({"trades": [T(i, -1, reason="masa kapatıldı") for i in range(12)]}) is None, "masa kapatma satışları sayılmaz")
hand_al = [{"side": "AL", "ts": (now - 2 * 86400) * 1000, "mint": f"m{i}", "hand": True} for i in range(12)]
M.EDGE_V9 = int(now)
chk(M._edge_bad({"trades": hand_al + [T(i, -1) for i in range(12)]}) is None, "eski satırda elle katılmış token sayılmaz")
M.EDGE_V9 = 0
two = [T(i, -1, bts=1) for i in range(6)] + [T(i, -1, bts=2) for i in range(6)]
chk(M._edge_bad({"trades": two}) is not None, "aynı tokenin ayrı alımları ayrı sayılır")
from bot import kurallar as KR
st = {"kyen": {"cur": [-7.1, 6.5, -12.3, 26.2, 307], "weak": None}}
KY.apply(st); KR._apply(st, "kyen", {"brk_h": 48, "sl_atr": 7, "tp_atr": 12}, "test", {"tot": 9, "h1": 4, "h2": 5, "fee": 3})
chk(KY.allow({}) is True, "testte sağlam öneri uygulanınca kapı açılır")
KR._apply(st, "kyen", {"brk_h": 36, "sl_atr": 7, "tp_atr": 12}, "geri dönüş", None)
chk(KY.allow({}) is False, "yedekten geri dönüş kapıyı açmaz")
KR._apply(st, "kyen", {"brk_h": 48, "sl_atr": 7, "tp_atr": 12}, "zorla", {"tot": -3, "h1": 4, "h2": -7})
chk(KY.allow({}) is False, "şartları sağlamayan zorla uygulama kapıyı açmaz")
from bot import report
KY.apply({"kyen": {"cur": [-7.1, 6.5, -12.3, 26.2, 307], "weak": True}})
chk(report._kyen({"kyen": {"weak": True}}, {"lev": {"real": True}})["closed"] is True, "rozet: gerçek masa + bot kuralı kapalı")
chk(report._kyen({"kyen": {"weak": True}}, {"lev": {"real": True, "auto": False}})["closed"] is False, "rozet: kendi kuralında kapalı görünmez")
# 1.183.8 ikinci denetim
KR._apply(st, "kyen", {"brk_h": 48, "sl_atr": 7, "tp_atr": 12}, "zorla nb", {"tot": 9, "h1": 4, "h2": 5, "fee": 3}, forced=True)
chk(KY.allow({}) is False, "komşu şartını geçmeyen zorla uygulama kapıyı açmaz")
KR._apply(st, "kyen", {"brk_h": 48, "sl_atr": 7, "tp_atr": 12}, "ücret bilinmiyor", {"tot": 9, "h1": 4, "h2": 5})
chk(KY.allow({}) is False, "ücret testi bilinmeyen öneri kapıyı açmaz")
st["kyen"]["ts"] = int(time.time())  # tarama başlamasın
KY._TH["res"], KY._TH["man"] = {"cur": [6, 3, 3, 10, 50], "weak": False, "why": "sağlam"}, {"brk_h": 48}
_p = KR.proposal; KR.proposal = lambda *a, **k: None
try:
    KY.tick(st, {}, None)
finally:
    KR.proposal = _p
chk(KY.allow({}) is True, "kullanıcının uyguladığı, sınanmamış kural elle testte sağlam çıkarsa kapı açılır")
M.EDGE_V9 = int(now)
mix = [T(i, -1, bts=1) for i in range(12)] + [{"side": "SAT", "ts": (now - 3600) * 1000, "mint": f"m{i}", "pnl": -1} for i in range(12)]
r = M._edge_bad({"trades": mix})
chk(r is not None and "12 otomatik" in r, "geçiş: eski ve yeni satırlar aynı pozisyon sayılır")
M.EDGE_V9 = 0
# 1.183.9 üçüncü denetim
from bot import kaldirac as KA
st = {"kyen": {"cur": [-7.1, 6.5, -12.3, 26.2, 307], "weak": True, "ts": int(time.time())}}
KY.apply(st)
core = {k: KA.CORE[k] for k in KY.KEYS}
KY._TH["res"], KY._TH["man"], KY._TH["cur"] = {"cur": [-5, -3, -2, 20, 100], "weak": False, "pick": {"brk_h": 24}, "why": "aday"}, {"x": 1}, dict(core)
_p = KR.proposal; KR.proposal = lambda *a, **k: None
try:
    KY.tick(st, {}, None)
    chk(KY.allow({}) is False, "elle test aday bulsa da şimdiki kural eksiyse kapı kapalı")
    KY._TH["res"], KY._TH["man"], KY._TH["cur"] = {"cur": [6, 3, 3, 10, 50], "weak": False}, {"x": 1}, {**core, "brk_h": core["brk_h"] + 1}
    KY.tick(st, {}, None)
    chk(KY.allow({}) is False, "tarama sürerken kural değiştiyse sonuç kapıyı açmaz")
    KY._TH["res"], KY._TH["man"], KY._TH["cur"] = {"cur": [6, 3, 3, 10, 50], "weak": False}, {"x": 1}, dict(core)
    KY.tick(st, {}, None)
    chk(KY.allow({}) is False and "Elle test" in st["kyen"]["why"], "aynı kural sağlam: kapalı masa açılmaz, neden yazılır")
finally:
    KR.proposal = _p
hs = [{"side": "SAT", "ts": (now - 3600) * 1000, "mint": f"m{i}", "pnl": -1, "hand": True, "reason": "elle satış"} for i in range(6)]
two = [T(i, -1, bts=1) for i in range(6)] + [T(i, -1, bts=2) for i in range(6)]
chk(M._edge_bad({"trades": hs + two}) is not None, "elle satış, botun ayrı alımlarını birleştirmez")
KY.apply({"kyen": {"weak": True}})
chk(KR._apply(st, "kyen", {"brk_h": 48, "sl_atr": 7, "tp_atr": 12}, "yuvarlak", {"tot": 9, "h1": 4, "h2": 5, "fee": 0.0}) and KY.allow({}) is True,
    "ücret 0,0 (yuvarlanmış artı) sağlam öneriyi engellemez")
# 1.183.10 dördüncü denetim
st2 = {"kyen": {"ts": int(time.time()), "weak": False, "lad": KA.LAD_VER}}  # 1.185.1: yeni kademeyle yapılmış tarama
KR._apply(st2, "kyen", {"brk_h": 48, "sl_atr": 7, "tp_atr": 12}, "Yedekten geri dönüldü: x.", None)
chk(KY.due(st2) is True, "sınanmamış kural (geri dönüş) hemen yeniden sınanır")
st2["kyen"]["ts"] = int(time.time()); KR._apply(st2, "kyen", {"brk_h": 48, "sl_atr": 7, "tp_atr": 12}, "sağlam", {"tot": 9, "h1": 4, "h2": 5, "fee": 1})
chk(KY.due(st2) is False, "sağlam öneri haftalık takvimi bozmaz")
said = []
_s = KR._say; KR._say = lambda k, w, t, ok=False, tone=None: said.append(t)
try:
    KR.proposal({}, "kyen", "r1", {"cur": [1, 1, 1, 1, 1]}, None, stale=True)
finally:
    KR._say = _s
chk(said and "değişti" in said[0], "eski kuralın testi öneri yazmaz")
# 1.183.12 sabah/akşam özeti
from bot import baskatip as BK
body = BK.build({"levr": {"eq": 25, "pos": {"NFLX": {}}}, "gspotr": {"eq": 30}}, S={"lev": {"hold": True}, "gspot": {"on": True, "real": False}})
chk("yeni kripto girişi kapalı" in body and "Global 30" in body and "yeni alım kapalı" in body, "özet: Futures ve Global kapısı yazılır")
body = BK.build({"levr": {"eq": 25, "pos": {"NFLX": {}}}, "gspotr": {"eq": 30}}, S={"lev": {"hold": False}, "gspot": {"on": True, "real": True}})
chk("kapalı" not in body, "özet: kapı açıkken yazılmaz")
# 1.183.19 işaretler (uygulama metinden tahmin etmez)
st3 = {"kyen": {"ts": int(time.time()), "weak": False}}
KR._apply(st3, "kyen", {"brk_h": 48, "sl_atr": 7, "tp_atr": 12}, "Yedekten geri dönüldü: x.", None)
chk(st3["kyen"].get("untested") is True, "geri dönüş: untested işareti")
KR._apply(st3, "kyen", {"brk_h": 48, "sl_atr": 7, "tp_atr": 12}, "sağlam", {"tot": 9, "h1": 4, "h2": 5, "fee": 1})
chk(st3["kyen"].get("untested") is False, "sağlam öneri: untested yok")
k = {"msg": {}, "v": 0}
KR._say(k, "kyen", "Öneri uygulanmadı; kural aynı kaldı.", ok=True, tone="info")
chk(k["msg"]["kyen"]["tone"] == "info", "mesaj tonu: bilgi")
KR._say(k, "kyen", "Test yapılamadı")
chk(k["msg"]["kyen"]["tone"] == "warn", "mesaj tonu: varsayılan uyarı")
print("EKSİK", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
