"""1.211.0 kâğıt üstünde deneme (bot/kagit.py) ve "hiç dokunmasaydım" (bot/kiyas.py). Çalıştır: python3 tools/test_kagit.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import kagit, kiyas, global_yen as GY, spot_yen as SY, kural_yen as KY, kaldirac

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1; print("  ✓", n)
    else:
        bad.append(n); print("  ✗", n)


class N:
    def __init__(self): self.q = []
    def add(self, k, t, m, *a): self.q.append((t, m))


D = 86400
real = time.time
clock = [real()]
time.time = lambda: clock[0]
eq = lambda a, b: a == b

print("1. Deneme kuralı")
c = {"step": 2.5, "tp": 3.0, "stop": 8.0, "coins": 4, "uni": 40}
p, t = kagit.step(None, c, None, eq)
chk(not p and t["cfg"] == c and t["pct"] is None, "yeni ayar hemen geçmez, deneme başlar")
f = lambda t, pct, n: {"cfg": t["cfg"], "ts": t["ts"], "pct": pct, "n": n}
clock[0] += 29 * D
chk(kagit.step(t, c, f(t, 5, 20), eq)[0] is False, "29. gün: artıda bile geçmez")
clock[0] += 2 * D
chk(kagit.step(t, c, f(t, 5, 20), eq)[0] is True, "31. gün, artı, 20 satış: geçer")
chk(kagit.step(t, c, f(t, 5, 7), eq)[0] is False, "satış azsa süre uzar")
chk(kagit.step(t, c, None, eq)[0] is False, "ölçüm yoksa geçmez")
chk(kagit.step(t, c, {**f(t, 5, 20), "ts": t["ts"] - 1}, eq)[0] is False, "başka denemenin ölçümü sayılmaz")
chk(kagit.step(t, c, f(t, float("nan"), 20), eq)[0] is False, "bozuk ölçüm geçmez")
p, t2 = kagit.step(t, c, f(t, -1, 20), eq)
chk(not p and t2["ts"] > t["ts"] and t2["k"] == 2 and "zararda bitti" in kagit.text(t2), "eksi: deneme baştan başlar")
p, t3 = kagit.step(t, {**c, "tp": 5.0}, f(t, 5, 20), eq)
chk(not p and t3["ts"] == t["ts"] and t3["miss"] == int(clock[0]), "aday bir hafta değişirse deneme sürer ama o hafta geçmez")
gun = lambda t, g, c=None, w=None: kagit.step(kagit.clean(t, GY._clean), c, w, eq, clock[0] + g * D)[1]
g = t3
for i in range(1, 6):   # 1.211.1: masa eriyince test günde bir yapılır (acil test)
    g = gun(g, i)
chk(g and g["ts"] == t["ts"] and gun(g, 6) is None, "günlük testte iki günlük kaçırma denemeyi düşürmez; 6 gün sürerse düşer")
chk("miss" not in gun(gun(t3, 1), 2, c, f(t3, 5, 7)), "arada bir kez tutan ayarın sayacı sıfırlanır")
clock[0] += 7 * D
p, t4 = kagit.step(t3, {**c, "tp": 5.0}, None, eq)
chk(not p and t4["ts"] == int(clock[0]) and t4["cfg"]["tp"] == 5.0, "iki hafta üst üste değişirse yeni ayar sıfırdan")
chk(kagit.step(t3, c, f(t3, 5, 20), eq)[0] is True and kagit.step(t3, None, None, eq) == (False, None), "geri dönen ayar geçebilir; iki hafta boş: deneme düşer")
chk(kagit.clean({**t2, "u": ["BTC-USDT"]}, GY._clean)["last"] == -1 and kagit.clean({**t2, "u": ["BTC-USDT"]}, GY._clean)["u"] == ["BTC-USDT"], "son sonuç ve coin listesi kayıtta kalır")
chk(kagit.clean({"cfg": c, "ts": clock[0] + 9e6}, GY._clean) is None and kagit.clean({"cfg": {}, "ts": 1}, GY._clean) is None, "bozuk / gelecek tarihli kayıt yok sayılır")

print("2. Global yenileyici")
G = lambda pick, **k: {"pick": pick, "res": [10, 4, 5, 9, 6, 60] if pick else None, "why": "test.", **k}
st, n = {}, N()
GY._record(st, G(c), n)
chk(st["gyen"]["open"] is False and st["gyen"]["trial"]["cfg"] == c and GY.ST["open"] is False, "ilk geçişte masa AÇILMAZ, deneme yazılır")
chk(st["gyen"]["cfg"] is None and GY.over({"on": True}) is None, "denemedeki ayar eldeki coinlere uygulanmaz")
chk(GY._input(st, {})["trial"]["cfg"] == c, "sonraki taramaya deneme gider")
tr = st["gyen"]["trial"]
clock[0] += 14 * D
GY._record(st, G({**c, "uni": 45}, fwd=f(tr, 2, 9)), n)
chk(st["gyen"]["open"] is False and st["gyen"]["trial"]["ts"] == tr["ts"] and st["gyen"]["trial"]["pct"] == 2, "izlenen coin sayısı değişse de deneme sürer")
clock[0] += 21 * D
GY._record(st, G(c, fwd=f(tr, 3, 20)), n)
chk(st["gyen"]["open"] is True and st["gyen"]["trial"] is None and GY.ST["open"] and "açıldı" in n.q[-1][0], "35. gün artı: açılır, bildirir")
clock[0] += 7 * D
GY._record(st, G({**c, "uni": 50}), n)
chk(st["gyen"]["open"] is True and st["gyen"]["act"] in ("keep", "switch"), "açık masada aynı kural sürer")
c2 = {**c, "stop": 15.0}
GY._record(st, G(c2), n)
chk(st["gyen"]["open"] is False and st["gyen"]["act"] == "close" and st["gyen"]["trial"]["cfg"] == c2 and st["gyen"]["cfg"]["stop"] == 8.0,
    "şimdiki ayar bozulup başkası geçerse masa kapanır, yenisi denenir; eldekiler eski kuralla satılır")
GY._record(st, G(None), n)
chk(st["gyen"]["trial"]["miss"] and not st["gyen"]["open"], "tek kötü hafta denemeyi silmez, masa kapalı kalır")
clock[0] += 7 * D
GY._record(st, G(None), n)
chk(st["gyen"]["trial"] is None and not st["gyen"]["open"], "iki hafta üst üste bozulursa deneme düşer")
GY.set_manual(st, True, c, [10, 4, 5, 9, 6, 60], clock[0], "elle")
chk(st["gyen"]["open"] is True, "kullanıcının elle uyguladığı ayar beklemez")
chk(GY.public(st)["trial"] is None, "özet: deneme yok")

S0 = {"gspot": {"on": True, "yen": True}}
GY._T0 = clock[0] - 9e9     # yeni tarama başlamasın
GY._TH.update(res=G(c2), man=None, cur=[True, c2]); GY.tick(st, S0, n)
chk(st["gyen"]["open"] is True and st["gyen"]["cfg"] == c, "tarama sürerken elle değişen kuralın üstüne eski sonuç yazılmaz")
GY._TH.update(res=G(c), man=None, cur=[True, c]); GY.tick(st, S0, n)
chk(st["gyen"]["act"] == "keep", "kural aynıysa sonuç yazılır")

print("3. Spot yenileyici (iki tür ayrı)")
s1, s2 = {"step": 2.5, "tp": 4.0, "stop": 7.0, "coins": 3}, {"step": 4.0, "tp": 4.0, "stop": 7.0, "coins": 3}
S = {"strategy": "grid", "quote": "TRY", "spot": {}}
st = {}
SY._record(st, {"tl": G(s1), "usdt": G(None)}, S, n)
chk(st["syen"]["tl"]["open"] is False and st["syen"]["tl"]["trial"] and st["syen"]["usdt"]["trial"] is None, "yalnız geçen tür denenir, açılmaz")
tr = st["syen"]["tl"]["trial"]; clock[0] += 31 * D
SY._record(st, {"tl": G(s1, fwd=f(tr, 1, 12)), "usdt": G(None)}, S, n)
chk(st["syen"]["tl"]["open"] is True and SY.allow(S), "deneme artı: tür açılır")
SY._record(st, {"tl": G(s2, cur_ok=True), "usdt": G(None)}, S, n)
chk(st["syen"]["tl"]["open"] is True and st["syen"]["tl"]["cfg"] == s1 and st["syen"]["tl"]["trial"]["cfg"] == s2, "şimdiki hâlâ sağlam: o sürer, daha iyisi yanında denenir")
SY._record(st, {"tl": G(s2, cur_ok=False), "usdt": G(None)}, S, n)
chk(st["syen"]["tl"]["open"] is False and st["syen"]["tl"]["cfg"] == s1, "şimdiki bozuldu: kapanır")
chk(SY.public(st)["tl"]["trial"]["cfg"] == s2, "özet: deneme görünür")

st = {}
SY._record(st, {"tl": G(s1), "usdt": G(None)}, S, n); tr = st["syen"]["tl"]["trial"]; clock[0] += 28 * D
SY._record(st, {"tl": {"err": "veri yok"}, "usdt": G(None)}, S, n)
chk(st["syen"]["tl"]["trial"] == tr and not st["syen"]["tl"]["open"], "veri hatası denemeyi silmez")
clock[0] += 7 * D
SY._record(st, {"tl": G(s1, fwd=f(tr, 1, 12)), "usdt": G(None)}, S, n)
SY._record(st, {"tl": {"err": "veri yok"}, "usdt": G(None)}, S, n)
chk(st["syen"]["tl"]["open"] is False and SY._input(st, S)["cur"]["tl"] == s1, "veri hatası açık türü o hafta kapatır, ayarı unutmaz")
SY._record(st, {"tl": G(s1), "usdt": G(None)}, S, n)
chk(st["syen"]["tl"]["open"] is True and st["syen"]["tl"]["act"] == "open", "veri düzelince aynı ayar yeniden denenmeden açılır")
SY._T0 = clock[0] - 9e9
SY.set_manual(st, {"tl": {"open": True, "cfg": s2}, "usdt": {"open": False, "cfg": None}}, None, clock[0], "elle")
SY._TH.update(res={"tl": G(s1, cur_ok=True), "usdt": G(None)}, man=None, cur={"tl": {"open": True, "cfg": s1}, "usdt": {"open": False, "cfg": None}}); SY.tick(st, S, n)
chk(st["syen"]["tl"]["cfg"] == s2 and st["syen"]["tl"]["man"] is True, "tarama sürerken elle değişen Spot kuralı korunur")

st = {}
SY._record(st, {"tl": {"err": "yok"}, "usdt": G(s1)}, S, n); tr = st["syen"]["usdt"]["trial"]; clock[0] += 31 * D
SY._record(st, {"tl": {"err": "yok"}, "usdt": G(s1, fwd=f(tr, 1, 12))}, S, n)
chk(st["syen"]["usdt"]["open"] is True and st["krl"]["hist"][-1]["a"] == "open", "bir tür hep veri hatası verirken öbürü açılır, geçmişe yazılır")

print("4. Futures yenileyici")
cur = {k: kaldirac.CORE[k] for k in KY.KEYS}
new = {**cur, "brk_h": 48 if cur["brk_h"] != 48 else 42}
R = lambda pick, cu, weak=False, **k: {"pick": pick, "cur": cu, "weak": weak, "why": "test.", "best": None, **k}
st = {"kyen": {"ts": 1, "weak": True, "open": False, "core": cur}}; KY.apply(st)
KY._record(st, R(new, [-5, -2, -3, 10, 9]), n)
chk(st["kyen"]["open"] is False and {k: kaldirac.CORE[k] for k in KY.KEYS} == cur and st["kyen"]["trial"]["cfg"] == new, "kapalı masa yeni kuralla hemen açılmaz, çekirdek değişmez")
tr = st["kyen"]["trial"]; clock[0] += 32 * D
KY._record(st, R(new, [-5, -2, -3, 10, 9], fwd=f(tr, 2, 10)), n)
chk(st["kyen"]["open"] is True and {k: kaldirac.CORE[k] for k in KY.KEYS} == new, "deneme artı: kurala geçer ve açar")
KY._record(st, R(cur, [5, 2, 3, 10, 9]), n)
chk(st["kyen"]["open"] is True and {k: kaldirac.CORE[k] for k in KY.KEYS} == new and st["kyen"]["trial"]["cfg"] == cur, "açıkken şimdiki sağlam: sürer, yenisi denenir")
n.q.clear()
KY._record(st, R(cur, [-5, 2, -3, 10, 9]), n)
chk(st["kyen"]["open"] is False and any("kapalı" in q[0] for q in n.q), "şimdiki zayıfladı: kapanır ve bildirir")
KY._record(st, R(None, [-5, 2, -3, 10, 9], weak=True), n); clock[0] += 7 * D
KY._record(st, R(None, [5, 2, 3, 10, 9]), n)
chk(st["kyen"]["open"] is False and st["kyen"]["trial"]["cfg"] == new, "kapalıyken şimdiki kural düzelirse o da önce denenir")
KY.set_core(st, cur, "elle", True)
chk(st["kyen"]["open"] is True and st["kyen"]["trial"] is None, "elle uygulama beklemez")
cur = {k: kaldirac.CORE[k] for k in KY.KEYS}
st = {"kyen": {"ts": 1, "weak": True, "open": False, "core": cur}}; KY.apply(st)
ac = 0
for w in range(12):     # dört haftada bir zayıflayan, denemesi artıda kural
    tt = (st["kyen"].get("trial") or {}); fw = f(tt, 3, 20) if tt else None; kotu = w % 4 == 3
    KY._record(st, R(None, [-1, -1, 1, 9, 9] if kotu else [5, 2, 3, 9, 9], weak=kotu, fwd=fw, trial_ok=not kotu), n)
    ac = ac or (st["kyen"]["open"] and w); clock[0] += 7 * D
chk(ac and ac <= 7, f"arada bir zayıflayan kural sonsuza dek beklemez (hafta {ac})")
st = {"kyen": {"ts": 1, "weak": True, "open": False, "core": cur}}; KY.apply(st)
KY._record(st, R(None, [5, 2, 3, 9, 9]), n); tr = st["kyen"]["trial"]; clock[0] += 28 * D
KY._record(st, R(new if new != cur else {**cur, "brk_h": 30}, [5, 2, 3, 9, 9], fwd=f(tr, 2, 9), trial_ok=True), n)
chk(st["kyen"]["trial"]["ts"] == tr["ts"] and st["kyen"]["trial"]["cfg"] == cur and not st["kyen"]["open"], "denemesi süren kural sağlamsa daha iyi aday denemeyi sıfırlamaz")
KY.set_core(st, cur, "Yedekten", False)
n.q.clear(); KY._record(st, R(None, [5, 2, 3, 9, 9]), n)
chk(any("açıldı" in q[0] for q in n.q), "açılınca bildirim gider")
chk(st["kyen"]["open"] is True, "yedekten dönülen kural testte sağlam çıkarsa beklemeden açılır")
KY.set_core(st, cur, "Yedekten", False)
KY._record(st, R(None, [-5, -2, 3, 9, 9], weak=True), n)
chk(st["kyen"]["open"] is False, "yedekten dönülen kural zayıfsa kapalı kalır")
n.q.clear(); KY._record(st, R(None, [-5, -2, 3, 9, 9], weak=True), n)
chk([q[0] for q in n.q] == ["Kural yenileyici · kapalı tutuyor"] and "durdu" not in n.q[0][1], "zaten kapalı masa her testte 'yeni giriş durdu' diye uyarmaz")
st = {}; KY.apply(st); n.q.clear(); KY._record(st, R(None, [-5, -2, 3, 9, 9], weak=True), n)
chk([q[0] for q in n.q] == ["Kural yenileyici · yeni giriş kapalı"], "açık masa kapanınca uyarır")
from bot import kurallar
st = {"krl": {}, "kyen": {"ts": 1000}, "levr": {"funded": 100, "eq": 95}}
a = kurallar.public(st)["next"]["kyen"]; st["levr"]["eq"] = 80; b = kurallar.public(st)["next"]["kyen"]
chk(a == 1000 + 7 * D and b == 1000 + D, "masa eridiyse 'sonraki test' bir gün sonrası yazar (acil test)")
st = {}; KY.apply(st); KY._record(st, R(None, [5, 2, 3, 10, 9]), n)
chk(st["kyen"]["open"] is True and st["kyen"]["trial"] is None, "açık masa ve sağlam kural: hiçbir şey değişmez")

print("5. Hiç dokunmasaydım")


def box(spot=(4000, 0), glob=(100, 0), fut=(0, 0), sim=(200, 0, 1.0, 100.0), at=(15, 0)):
    return {"spot": {"equity": spot[0], "positions": []}, "gspotr": {"equity": glob[0], "positions": []}, "levr": {"equity": fut[0], "positions": []},
            "memer": {"value": sim[0], "sol": sim[2], "solpx": sim[3], "positions": []}, "denr": {"equity": at[0], "total": at[1], "upl": 0},
            "pnl": {"spot": {"pnl": spot[1]}, "global": {"pnl": glob[1]}, "fut": {"pnl": fut[1]}, "simya": {"pnl": sim[1]}}}


st = {}
u = lambda b, btc, rate=40.0: (clock.__setitem__(0, clock[0] + 100), kiyas.update(st, b, rate, btc))[1]
r = u(box(), 100000)
chk(r["cap"] == 415 and r["net"] == 0 and r["btc"] == 0, "başlangıç: fark yok")
r = u(box(), 110000)
chk(r["net"] == 0 and abs(r["btc"] - 41.5) < .01, "BTC %10 çıktı, Masal yerinde")
r = u(box(glob=(1100, 0)), 110000)
chk(r["net"] == 0 and abs(r["btc"] - 41.5) < .01 and r["cap"] == 1415, "para yatırmak kâr sayılmaz")
r = u(box(glob=(1050, -50)), 110000)
chk(r["net"] == -50 and abs(r["btc"] - 41.5) < .01, "zarar yalnız Masal'a yazılır")
r = u(box(glob=(1000, -50), fut=(50, 0)), 110000)
chk(r["net"] == -50 and abs(r["btc"] - 41.5) < .01, "masalar arası aktarım sonucu değiştirmez")
r1 = u(box(glob=(0, -50), fut=(50, 0)), 110000); r = u(box(glob=(1000, -50), fut=(50, 0)), 110000)
chk(r["net"] == -50 and abs(r["btc"] - 41.5) < .01, "bir turluk boş bakiye sonucu bozmaz")
r = u(box(glob=(1000, -50), fut=(50, 0), sim=(210, 0, 1.0, 110.0)), 110000)
chk(r["net"] == -40 and abs(r["btc"] - 41.5) < .01, "Simya'daki SOL'un değer artışı Masal'a yazılır")
r = u(box(glob=(1000, -50), fut=(50, 0), sim=(210, 0, 1.0, 110.0)), 110000, 50.0)
chk(r["net"] == -60 and abs(r["btc"] - 41.5) < .01, "liranın dolar karşısındaki kaybı Masal'a yazılır (USDT'de dursaydı olmazdı)")
b = box(glob=(1000, -50), fut=(50, 0), sim=(210, 0, 1.0, 110.0)); b["memer"] = None
r = u(b, 120000, 50.0)
chk(r["net"] == -60 and abs(r["btc"] - 41.5) < .01, "bir masa okunamadıysa o adım atlanır")
chk(kiyas.update(st, box(), 0, 1) == kiyas.public(st) and kiyas.update({}, {}, 40, 1) is None, "kur ya da veri yoksa hesap yok")
st = {}
z = box(spot=(0, 0), glob=(1000, 0), sim=(0, 0, 0, 0), at=(0, 0)); bos = box(spot=(0, 0), sim=(0, 0, 0, 0), glob=(0, 0), at=(0, 0))
u(z, 100000); u(z, 80000); u(bos, 80000); r = u(z, 80000)
chk(r["btc"] == -200 and r["net"] == 0, "BTC düşmüşken bir turluk boş bakiye BTC kaybını silmez")
st = {}
q = {**box(spot=(4000, 0), glob=(0, 0), sim=(0, 0, 0, 0), at=(0, 0)), "quote": "USDT"}
u(q, 100000, 40.0); r = u(q, 100000, 44.0)
chk(r["net"] == 0, "Spot USDT paritesinde boştaki para kurdan zarar yazmaz")
st = {}
a = {**q, "spot": {"equity": 4000, "positions": [{"cost": 4000, "pnl": 0}]}}; b2 = {**q, "spot": {"equity": 4400, "positions": [{"cost": 4000, "pnl": 400}]}}
u(a, 100000, 40.0); r = u(b2, 100000, 44.0)
chk(abs(r["net"]) < .01, "dolar değeri değişmeyen coin kur artınca kâr yazmaz")
st = {}
a = {**q, "spot": {"equity": 5000, "positions": [{"cost": 4000, "pnl": 1000}]}}; b2 = {**q, "spot": {"equity": 5500, "positions": [{"cost": 4000, "pnl": 1500}]}}
u(a, 100000, 40.0); r = u(b2, 100000, 44.0)
chk(abs(r["net"]) < .01, "kârdaki coin de kur artınca kâr yazmaz (kur farkı maliyete değil değere)")
from bot import run
chk("kiyas" in run.SEALED, "tutarlar kayıtta şifreli")

time.time = real
print(f"\n{ok} geçti, {len(bad)} kaldı")
if bad:
    print("KALAN:", bad); sys.exit(1)
