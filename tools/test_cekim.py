"""Simya'dan hepsini çek (1.172.0): masa tokenleri satılır, kayıt dışı tokenler (USDT/USDC dahil) SOL'a çevrilir,
aktarım bunu bekleyip eldeki SOL'u gönderir. Çalıştır: python3 tools/test_cekim.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_gercek as G, meme_aktar as A

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


R = G._new({}) if hasattr(G, "_new") else {}
R.update(addr="ADR", sol=0.1, solpx=100.0, start=50.0, pos={"TOKA": {"sym": "TOKA", "raw": 5, "ts": 0, "cost": 10}}, trades=[], log=[])
sold, swapped = [], []
G._sell = lambda key, R, m, reason, cfg, frac=1.0: (sold.append((m, reason)), R["pos"].pop(m))
G._holdings = lambda a: {"USDCMINT": {"raw": 20_000_000, "dec": 6, "ui": 20.0}, "KIRINTI": {"raw": 3, "dec": 0, "ui": 3},
                         "BOZUK": {"raw": 9, "dec": 0, "ui": 9}}
def swap(key, addr, inp, out, amt):
    if inp == "BOZUK":
        raise RuntimeError("rota yok")
    return {"outAmount": str(200_000_000 if inp == "USDCMINT" else 1000), "inp": inp}
G._swap = swap
G._execute = lambda key, o: (swapped.append(o["inp"]), {"outputAmountResult": o["outAmount"]})[1]
G.close_empty = lambda *a: 0
G._W["sweep_done"] = 0
G._sweep(b"k", R, {})
chk(sold == [("TOKA", "Simya'dan çekim")], f"masa tokeni satıldı {sold}")
chk(swapped == ["USDCMINT"], f"yalnız değerli kayıt dışı token çevrildi (kırıntı ve bozuk atlandı) {swapped}")
chk(abs(R["start"] - 70.0) < 1e-9, f"çevrilen kayıt dışı para kâr sayılmadı (başlangıç +20) {R['start']}")
chk(any("çevrilemedi" in l[2] for l in R["log"]), "çevrilemeyen günlükte")
chk(G._W["sweep_done"] > 0, "bitti işareti")
chk(G._W.get("sweep_left") is True, "çevrilemeyen token kaldı: kalan var işareti")
# wSOL çevrilmez (SOL→SOL takası yok); hepsi çevrilince kalan yok
swapped.clear()
G._holdings = lambda a: {G.SOL: {"raw": 5_000_000, "dec": 9, "ui": 0.005}, "USDCMINT": {"raw": 20_000_000, "dec": 6, "ui": 20.0}}
R["pos"] = {}
G._sweep(b"k", R, {})
chk(swapped == ["USDCMINT"] and G._W.get("sweep_left") is False, f"wSOL atlandı, kalan yok {swapped} {G._W.get('sweep_left')}")
# hata olsa da bitti işareti
G._W["sweep_done"] = 0
G._holdings = lambda a: (_ for _ in ()).throw(RuntimeError("rpc"))
R["pos"] = {}
G._sweep(b"k", R, {})
chk(G._W["sweep_done"] > 0, "okuma hatasında da bitti işareti")

# aktarım: önce çevirme ister, bitene kadar bekler, sonra eldeki SOL'u gönderir
q = []
G.request_sweep = lambda: q.append("sweep")
G._W.update(key=b"k", R={"addr": "ADR", "pos": {}}, sweep_done=0)
A._px = lambda: 100.0
sent = {}
G._sol = lambda a: 0.5
A._g_sol_chain = lambda g: ("SOL-Solana", 0, 0, True, True)
A._sol_sign = lambda key, to, lam: (sent.update(lam=lam), ("TX", "SIG"))[1]
G._rpc = lambda m, p: {}
class FG:
    def req(self, *a):
        return [{"addr": "DEP", "chain": "SOL-Solana"}]
job = {"dir": "m2g", "all": True, "stage": "new", "ts": int(time.time() * 1000), "amt": 1}
X = {}
notes = []
A._m2g(FG(), job, X, None, lambda X, t: notes.append(t))
chk(q == ["sweep"] and job["stage"] == "new" and "çevriliyor" in job["msg"], "önce çevirme istendi, gönderim yok")
A._m2g(FG(), job, X, None, lambda X, t: notes.append(t))
chk(job["stage"] == "new" and not sent, "çevirme bitmeden gönderilmez")
G._W.update(sweep_done=time.time() + 1, sweep_left=True)
j2 = dict(job); s2 = {}
_ss = A._sol_sign
A._sol_sign = lambda key, to, lam: (s2.update(lam=lam), ("TX", "SIG"))[1]
A._m2g(FG(), j2, X, None, lambda X, t: notes.append(t))
chk(abs(s2.get("lam", 0) - (0.5 - G.RESERVE) * 1e9) < 1e3, f"satılamayan token kaldıysa satış ücreti payı (RESERVE) kalır {s2}")
A._sol_sign = _ss
G._W.update(sweep_done=time.time() + 1, sweep_left=False)
A._m2g(FG(), job, X, None, lambda X, t: notes.append(t))
chk(job["stage"] == "sent" and abs(sent.get("lam", 0) - 0.498e9) < 1e3, f"çevirme bitince eldeki SOL gönderildi {sent} {job.get('msg')}")
chk(q == ["sweep"], "çevirme bir kez istendi")

# Yalnız SOL: tokenlere dokunulmaz, çevirme istenmez, ücret payı (RESERVE) kalır
q.clear(); sent.clear()
G._W["R"] = {"addr": "ADR", "pos": {"TOKA": {}}}
job = {"dir": "m2g", "solall": True, "stage": "new", "ts": int(time.time() * 1000), "amt": 1}
A._m2g(FG(), job, X, None, lambda X, t: notes.append(t))
chk(q == [] and job["stage"] == "sent", f"yalnız SOL: çevirme yok, hemen gönderildi {job.get('msg')}")
chk(abs(sent.get("lam", 0) - (0.5 - G.RESERVE) * 1e9) < 1e3, f"yalnız SOL: ücret payı kaldı {sent}")
# Elle satış (Trust Wallet): token kaybolur, SOL artar → satış satırı; SOL artmazsa (başka adrese gönderim) satır yok
import importlib
importlib.reload(G)
G._still = lambda a, m: m in hold  # 1.208.5: token tek başına sorulur
G._solpx = lambda: 100.0
bal = {"sol": 1.0}
hold = {"MX": {"raw": 1000, "dec": 6, "ui": 10.0}}
G._sol = lambda a: bal["sol"]
G._holdings = lambda a: dict(hold)
G._jup_prices = lambda m: {}
G.close_empty = lambda *a: 0
def R1():
    R = G._new({}); R.update(addr="ADR", solpx=100.0, sol=1.0, start=100.0, trades=[], log=[])
    R["pos"]["MX"] = {"sym": "MX", "ts": int(time.time() * 1000) - 3600_000, "cost": 20.0, "raw": 1000, "ui": 10.0, "val": 30.0, "px": 3.0}
    return R
cfg = {"real": True, "max_pos": 5}
R = R1(); G._sync(R, cfg, {}, set(), b"k")
hold.clear(); bal["sol"] = 1.28
G._sync(R, cfg, {}, set(), b"k")
chk("MX" in R["pos"], "tek boş okumada silinmez")
G._sync(R, cfg, {}, set(), b"k")
t = [x for x in R["trades"] if x.get("hand")]
chk("MX" not in R["pos"] and len(t) == 1 and abs(t[0]["usd"] - 28.0) < 0.01 and abs(t[0]["pnl"] - 8.0) < 0.01, f"elle satış satırı (SOL farkı) {t}")
hold["MX"] = {"raw": 1000, "dec": 6, "ui": 10.0}; bal["sol"] = 1.0
R = R1(); G._sync(R, cfg, {}, set(), b"k")
hold.clear(); G._sync(R, cfg, {}, set(), b"k"); G._sync(R, cfg, {}, set(), b"k")
chk("MX" not in R["pos"] and not [x for x in R["trades"] if x.get("side") == "SAT"], "SOL artmadıysa satış sayılmaz")
# Elle kısmi satış: %40'ı satıldı, SOL arttı → satır, maliyet düşer, kademe "satılmış" sayılmaz
hold["MX"] = {"raw": 1000, "dec": 6, "ui": 10.0}; bal["sol"] = 1.0
R = R1(); G._sync(R, cfg, {}, set(), b"k")
hold["MX"] = {"raw": 600, "dec": 6, "ui": 6.0}; bal["sol"] = 1.12
G._sync(R, cfg, {}, set(), b"k")
p = R["pos"]["MX"]; t = [x for x in R["trades"] if x.get("hand")]
chk(len(t) == 1 and abs(t[0]["usd"] - 12.0) < 0.01 and abs(t[0]["pnl"] - 4.0) < 0.01 and "kısmi" in t[0]["reason"], f"elle kısmi satış satırı {t}")
chk(abs(p["cost"] - 12.0) < 1e-6 and not p.get("sold") and not p.get("part"), f"maliyet %60'a indi, kademe sayılmadı {p.get('cost')} {p.get('sold')}")
# botun bekleyen kısmi satışı varken eksilme: eski davranış (kademe sayılır, elle satır yok)
hold["MX"] = {"raw": 1000, "dec": 6, "ui": 10.0}; bal["sol"] = 1.0
R = R1(); R["pos"]["MX"]["tp_due"] = 0.25; G._sync(R, cfg, {}, set(), b"k")
hold["MX"] = {"raw": 750, "dec": 6, "ui": 7.5}; bal["sol"] = 1.07
G._sync(R, cfg, {}, set(), b"k")
chk(not [x for x in R["trades"] if x.get("hand")] and R["pos"]["MX"].get("sold"), "botun kısmi satışı elle sayılmaz")
# SOL artmadan eksilme (gönderim): satır yok
hold["MX"] = {"raw": 1000, "dec": 6, "ui": 10.0}; bal["sol"] = 1.0
R = R1(); G._sync(R, cfg, {}, set(), b"k")
hold["MX"] = {"raw": 500, "dec": 6, "ui": 5.0}
G._sync(R, cfg, {}, set(), b"k")
chk(not [x for x in R["trades"] if x.get("hand")] and abs(R["pos"]["MX"]["cost"] - 10.0) < 1e-6, "gönderimde satır yok, maliyet orantılı")
print("EKSİK", bad)
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
