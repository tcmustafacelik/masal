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
F = {"ts": time.time(), "n": 100, "pnl": 5.0, "weeks": 26}
chk(not H.allow({}, S) and not H.allow({"hsec": {"ts": 1}}, S), "ölçüm yoksa kapalı")
chk(H.allow({"hsec": {"fwd": F}}, S), "artıda: açık")
chk(not H.allow({"hsec": {"fwd": {**F, "pnl": -1}}}, S) and not H.allow({"hsec": {"fwd": {**F, "n": 5}}}, S), "eksi ya da az işlem: kapalı")
chk(H.allow({}, {"hisse": {"auto": False}}), "elle listeye karışmaz")
h = {"ts": time.time(), "core": H._core_sig()}
chk(H.due({"hsec": h}) and not H.due({"hsec": {**h, "fwd": F}}), "ileriye dönük test yoksa hemen yapılır")
chk(not H.due({"hsec": {**h, "fwd": {"err": "x", "ts": time.time()}}}) and H.due({"hsec": {**h, "fwd": {"err": "x", "ts": time.time() - 7 * 3600}}}), "hata: 6 saat sonra yeniden")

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
H._FW.update(d=L, cfg=base)
H.one_test = lambda c, s, cf: [round((s[-1][3] / s[0][3] - 1) * 100, 1), 1, 5, 5, 1]  # hızlı vekil (tam test ~10 dk sürer)
t0 = wed - 28 * 86400_000
a = H._fw_week(t0)
H._FW["d"] = {c: [r if r[0] < t0 else (r[0], r[1] * 9, r[2] * 9, r[3] * 9, r[4] * 9) for r in s] for c, s in L.items()}
chk(a[1] and a == H._fw_week(t0) and a[2] == 16, "seçim geleceğe bakmaz")
w = H.forward(L, base, weeks=8)
chk(w["weeks"] == 8 and isinstance(w["pnl"], float) and w["why"], "ileriye dönük test uçtan uca çalışır")

print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
