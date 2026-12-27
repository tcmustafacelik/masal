"""1.196.0: Simya deneme kapısı (paper_gate) ve Hisse ileriye dönük test kapısı; ikisi de yalnız yeni otomatik alımı durdurur.
Çalıştır: python3 tools/test_1196.py"""
import calendar, os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import hisse_sec as H, kaldirac as K, kaldirac_gercek as G, meme, meme_gercek as MG, settings

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


# ---- Simya
ts = int(time.time() * 1000)
cfg = {**meme.DEFAULT, "min_liq": 10000}


def rows(n, sn, c=cfg, liq=20000, age=1):
    return {f"t{i}": {"sn": sn, "sg": meme._exit_sig(c), "ts": ts - age * 86400_000, "liq": liq, "px": 1} for i in range(n)}


M = {"golge": {"rows": rows(29, -20)}}
chk(not meme.paper_gate(M, cfg, ts) and meme.paper_text(M) is None, "29 deneme: karar yok, açık")
M["golge"]["rows"] = rows(30, -20)
chk(meme.paper_gate(M, cfg, ts) and "denemenin ortalaması −%20" in meme.paper_text(M), "30 zararlı deneme: kapanır")
chk(not meme.paper_gate(M, cfg, ts), "aynı karar ikinci kez değişiklik sayılmaz (tek bildirim)")
c2 = {**cfg, "sl_pct": 77}
chk(not meme.paper_gate(M, c2, ts) and "ölçülüyor (0/30)" in meme.paper_text(M), "çıkış ayarı değişince kapı ölçümsüz açılmaz")
M["golge"]["rows"] = rows(30, 5, c2)
chk(meme.paper_gate(M, c2, ts) and meme.paper_text(M) is None, "yeni ayar artıda ölçülünce açılır")
chk(not meme.paper_gate({"golge": {"rows": rows(40, -20, age=8)}}, cfg, ts), "7 günden eski deneme sayılmaz")
chk(not meme.paper_gate({"golge": {"rows": rows(40, -20, liq=9000)}}, cfg, ts), "likidite sınırının altı sayılmaz")
chk(not meme.paper_gate({"golge": {"rows": {k: {**r, "age": 6} for k, r in rows(40, -20).items()}}}, {**cfg, "min_age_min": 30}, ts), "yaş sınırının altı sayılmaz")
G1 = {"golge": {"rows": rows(40, -20)}}
meme.paper_gate(G1, cfg, ts)
chk(meme.paper_gate(G1, {**cfg, "gate": False}, ts) and meme.paper_text(G1) is None and not meme.paper_gate(G1, {**cfg, "gate": False}, ts), "anahtar kapalı: kapı karışmaz")
chk(meme.paper_gate(G1, cfg, ts) and meme.paper_text(G1), "anahtar yeniden açılınca kapı döner")
G2 = {"golge": {"rows": rows(40, 1)}, "pgate": {"on": True, "avg": -5, "n": 40, "ts": 1}}
chk(not meme.paper_gate(G2, cfg, ts) and meme.paper_text(G2), "+%1 kapıyı açmaya yetmez")
for z in (0, "0", None, "false"):
    q = settings._merge(settings.DEFAULTS, {"meme": {"gate": z}, "hisse": {"gate": z}})
    chk(q["meme"]["gate"] is True and q["hisse"]["gate"] is True, f"bozuk değer kapıyı kapatmaz: {z!r}")
chk(settings._merge(settings.DEFAULTS, {"hisse": {"gate": False}})["hisse"]["gate"] is False, "açık false kapatır")
q = settings._merge(settings.DEFAULTS, {})
chk(q["meme"]["gate"] is True and q["hisse"]["gate"] is True, "kapılar varsayılan açık")
notes, swaps = [], []
R = {**MG._new({}), "sol": 5.0, "solpx": 100.0, "value": 500.0, "addr": "a"}
MG._swap = lambda *a: swaps.append(a) or (_ for _ in ()).throw(RuntimeError("takas istendi"))
bc = {**cfg, "size_pct": 10, "max_pos": 5, "max_slip": 3, "_paper": "son 7 günde 30 denemenin ortalaması −%20"}
MG._buy("k", R, ["buy", "mint1", "AAA", "test"], bc)
chk(not swaps and any("denemenin" in str(x) for x in R["log"]), "otomatik alım durur, sebebi yazılır")
n = len(R["log"])
MG._buy("k", R, ["buy", "mint2", "BBB", "test"], bc)
chk(len(R["log"]) == n, "engel her sinyalde yazılmaz")
for ev, c in ((["buy", "mint1", "AAA", "elle", {"usd": 5, "id": "x1"}], bc), (["buy", "mint3", "CCC", "t"], {**bc, "_paper": None})):
    try:
        MG._buy("k", R, ev, c)
    except RuntimeError:
        pass
chk(len(swaps) == 2, "elle alım ve kapı açıkken otomatik alım sürer")
src = open(os.path.join(os.path.dirname(__file__), "../bot/meme_gercek.py")).read()
i = src.index('_note(R, "info", "Masa yeniden başlatıldı")')
chk('R["guard"] =' not in src[i - 900:i], "Yeniden başlat bekçiyi sıfırlamaz")

for fix, sl, ml, want in ((0, 90, 0, (25, 10)), (1, 90, 0, (25, 0)), (1, 12, 7, (12, 7)), (2, 90, 0, (90, 0))):
    q = settings._merge(settings.DEFAULTS, {"meme": {"sl_pct": sl, "max_loss": ml, "safe_fix": fix}})
    settings.scale(q)
    chk((q["meme"]["sl_pct"], q["meme"]["max_loss"]) == want, f"zarar kes bir kez %25'e iner, sonraki elle değer kalır ({fix}, {sl})")

# ---- Hisse kapısı
S = {"hisse": {"on": True, "auto": True}}
F = {"ts": time.time(), "n": 100, "pnl": 5.0, "weeks": 26, "core": H._core_sig(), "brk": H.HB_DEF}
chk(not H.allow({}, S) and not H.allow({"hsec": {"ts": 1}}, S), "ölçüm yoksa kapalı")
chk(H.allow({"hsec": {"fwd": F}}, S), "artıda: açık")
chk(not H.allow({"hsec": {"fwd": {**F, "pnl": -1}}}, S) and not H.allow({"hsec": {"fwd": {**F, "n": 5}}}, S), "eksi ya da az işlem: kapalı")
chk(not H.allow({}, {"hisse": {"auto": False}}) and H.allow({}, {"hisse": {"gate": False}}), "elle listede de geçerli; yalnız kendi anahtarı kapatır")


class Not:
    def __init__(self):
        self.a = []

    def add(self, *a):
        self.a.append(a)


NN, st = Not(), {"hsec": {"fwd": {**F, "pnl": -1, "why": "test −%1"}}}
H.tell(st, S, NN); H.tell(st, S, NN)
chk(not NN.a and st["hgate"] is False, "ilk kayıt sessiz")
st["hsec"]["fwd"] = F
H.tell(st, S, NN); H.tell(st, S, NN)
chk(len(NN.a) == 1 and "açıldı" in NN.a[0][1], "kapı değişince bir bildirim")
h = {"ts": time.time(), "core": H._core_sig()}
chk(not H.fwd_ok({"fwd": {**F, "ts": time.time() - 22 * 86400}}), "üç haftadan eski ölçüm kapıyı açık tutmaz")
chk(not H.fwd_ok({"fwd": F, "hbrk": 60}) and not H.fwd_ok({"fwd": {**F, "core": "eski"}}), "başka kırılımın / kuralın ölçümü sayılmaz")
chk(H.due({"hsec": {**h, "ts": time.time() - 7 * 3600, "hbrk": 60, "fwd": {**F, "ts": time.time() - 7 * 3600}}}), "kural değişince yeniden ölçülür")
sm = {"hsec": {**h, "pick": ["NVDA"], "r": {}, "fwd": F}}
H._TH.update(man="q1", res={"r": {}, "pick": ["NVDA"], "ts": 1, "fwd": {**F, "pnl": -5.0}})
H.tick(sm)
chk(sm["hsec"]["fwd"]["pnl"] == -5.0 and not H.allow(sm, S), "elle testin yeni eksi sonucu kapıya işler")
seen_t, _hist = [], K.history


def fake(path):
    seen_t.append(time.monotonic())
    if len(seen_t) in (2, 5):
        raise OSError("429")
    return []


_g, K._get, _sl = K._get, fake, time.sleep
H.time = type("T", (), {"sleep": staticmethod(lambda x: _sl(min(x, .02))), "monotonic": staticmethod(time.monotonic), "time": staticmethod(time.time)})
chk(all(v is not None for v in H.download([f"A{i}-USDT-SWAP" for i in range(6)], gap=.01).values()), "başarısız sayfa yeniden denenir")
chk(min(b - a for a, b in zip(sorted(seen_t), sorted(seen_t)[1:])) >= .009, "iki kol ortak hız sınırına uyar")
K._get = lambda p: (_ for _ in ()).throw(OSError("yok"))
try:
    H.download(["A-USDT-SWAP", "B-USDT-SWAP"], gap=0)
    chk(False, "veri alınamazsa tarama sayılmaz")
except RuntimeError:
    chk(True, "")
H.time, K._get = time, _g
chk(H.due({"hsec": h}) and not H.due({"hsec": {**h, "fwd": F}}), "ileriye dönük test yoksa hemen yapılır")
chk(not H.due({"hsec": {**h, "fwd": {"err": "x", "ts": time.time()}}}) and H.due({"hsec": {**h, "ts": time.time() - 7 * 3600, "fwd": {"err": "x", "ts": time.time() - 7 * 3600}}}), "hata: 6 saat sonra yeniden")

sat, wed = (calendar.timegm((2026, 12, d, 17, 0, 0)) * 1000 for d in (12, 9))
K.HISSE = G.HISSE = {"AAA"}
chk(K._seans("AAA", sat) and not K._seans("AAA", wed) and not K._seans("BTC", sat), "seans: testte mumun saati")
K.HISSE_MAX = K.KRIPTO_MAX = 0


def walk(seed, n, drift=0.0, end=wed):
    r, x, out = random.Random(seed), 100.0, []
    for i in range(n):
        y = x * (1 + drift + r.gauss(0, .006))
        out.append((end - (n - 1 - i) * 3600_000, max(x, y) * 1.002, min(x, y) * .998, y, 1000.0))
        x = y
    return out


base = {**K.DEFAULT, **K.CORE, "auto": True}
K.HISSE = {f"S{i}" for i in range(16)}
D = {f"S{i}": walk(i, 24 * 80) for i in range(6)}
opened, _e = [], K._enter
K._enter = lambda L, c, side, k, x, cf, lev, t, why: opened.append((c, t)) or _e(L, c, side, k, x, cf, lev, t, why)
K.replay(D, {**base, "coins": list(D)}, 60)
chk(opened and not any(G.stock_closed(t / 1000) for _, t in opened), "geçmiş testte hafta sonu girişi yok")
opened.clear()
t1, t2 = wed - 20 * 86400_000, wed - 10 * 86400_000
K.replay(D, {**base, "coins": list(D)}, 60, [(t1, ["S0", "S1"]), (t2, ["S2"])])
chk(opened and all(t > t1 and c in (("S0", "S1") if t <= t2 else ("S2",)) for c, t in opened), "değişen liste: her hafta yalnız kendi seçimi girer")
opened.clear()
_m, seen = K._manage, []
K._manage = lambda L, c, p, x, t, cf: seen.append((c, t)) or _m(L, c, p, x, t, cf)
K.replay(D, {**base, "coins": list(D)}, 60)
ot = next(t for c, t in opened if sum(1 for c2, t2_ in seen if c2 == c and t < t2_ <= t + 10 * 3600_000) >= 10)  # en az 10 saat açık kalan
oc = next(c for c, t in opened if t == ot)
seen.clear()
K.replay(D, {**base, "coins": list(D)}, 60, [(t1 - 60 * 86400_000, [oc]), (ot, [])])
K._manage = _m
chk(any(c == oc and t > ot + 3600_000 for c, t in seen), "listeden çıkan hissenin açık pozisyonu yönetilmeye devam eder")
opened.clear()
K.replay(D, {**base, "coins": list(D), "hisse_hold": True}, 60)
chk(not opened, "kapı kapalı: hisse girişi yok")
K._enter = _e

sp = [(i, 100., 90., 95., 1.) for i in range(3)] + [(i, 10., 9., 9.5, 10.) for i in range(3, 6)]
f = H.splitfix(sp)
chk(abs(f[0][3] - 9.5) < 1e-9 and f[-1] == sp[-1], "bölünme düzeltilir")

# ileriye dönük test: gelecekteki mumlar geçmiş haftanın seçimini değiştirmez
L = {f"S{i}": walk(100 + i, 24 * 175) for i in range(16)}
real_test = H.one_test
t0 = wed - 28 * 86400_000
fut = {c: [r if r[0] < t0 else (r[0], r[1] * 9, r[2] * 9, r[3] * 9, r[4] * 9) for r in s] for c, s in L.items()}
t9 = [t0 - 7 * 86400_000, t0]
chk(H._fw_tops(L, t9) == H._fw_tops(fut, t9) and len(H._fw_tops(L, t9)[t0]) == 16, "aday listesi geleceğe bakmaz")
H._FW.update(d=L, cfg=base)
a1 = H._fw_coin(("S1", t9))
H._FW.update(d=fut)
chk(a1 == H._fw_coin(("S1", t9)), "haftalık test geleceğe bakmaz")
chk(a1[1] == {t: real_test("S1", H._fw_cut(L["S1"], t), base) for t in t9} and a1[1][t0][2] > 0, "gösterge belleği sonucu değiştirmez")
H.one_test = lambda c, s, cf: [round((s[-1][3] / s[0][3] - 1) * 100, 1), 1, 5, 5, 1]  # uçtan uca için hızlı vekil
w = H.forward(L, base, weeks=8)
chk(w["weeks"] == 8 and isinstance(w["pnl"], float) and w["why"], "ileriye dönük test uçtan uca çalışır")

chk(w["brk"] == base["brk_h"] and ("açık." in w["why"].split("). ")[1][:24]) == H.fwd_ok({"hbrk": w["brk"], "fwd": w}), "sonuç yazısı kapıyla aynı şeyi söyler")
_ft, _par = H._fw_coin, os.getpid()


def olen(job):
    os._exit(9)


H._fw_coin = olen
t_ = time.time()
try:
    H.forward(L, base, weeks=8)
    chk(False, "alt süreç ölünce hata verilir")
except Exception:
    chk(time.time() - t_ < 30, "alt süreç ölünce tarama takılmaz")
H._fw_coin = _ft
NN, st = Not(), {"hgate": True, "hsec": {"hbrk": 60, "fwd": {**F, "why": "Yeni hisse girişi açık."}}}
H.tell(st, S, NN)
chk(len(NN.a) == 1 and "Kural değişti" in NN.a[0][2], "bildirim doğru sebebi yazar")
chk(meme.paper_text({"pgerr": 1}) and meme.paper_text({}) is None, "okunamayan ölçüm ekranda da kapalı görünür")

print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
