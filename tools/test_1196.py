"""1.196.0: Simya deneme kapısı (paper_gate) ve Hisse ileriye dönük test kapısı; ikisi de yalnız yeni otomatik alımı durdurur.
Çalıştır: python3 tools/test_1196.py"""
import calendar, os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme, meme_gercek as MG, settings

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

chk(meme.paper_text({"pgerr": 1}) and meme.paper_text({}) is None, "okunamayan ölçüm ekranda da kapalı görünür")

print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
