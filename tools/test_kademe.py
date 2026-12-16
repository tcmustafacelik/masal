"""Futures kademeli kâr alma testleri (1.170.0): sinyal motoru (kaldirac) + gerçek masa (kaldirac_gercek) sahte borsayla.
Çalıştır: python3 tools/test_kademe.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import kaldirac as K, kaldirac_gercek as G

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


cfg = {**K.DEFAULT, **K.CORE, "lad_on": True}
K.HISSE = {"NVDA"}


def pos(side=1, entry=100.0, atr=1.0, qty=10.0):
    return {"side": side, "entry": entry, "atr": atr, "qty": qty, "margin": entry * qty / 3, "stop": entry - side * 7 * atr,
            "tp": entry + side * 12 * atr, "ts": 0, "now": entry}


def L0(c="BTC", **k):
    L = K.new_state(cfg)
    L["positions"][c] = pos(**k)
    return L


# --- sinyal motoru ---
L = L0()
p = L["positions"]["BTC"]
K._manage(L, "BTC", p, 103.0, 1, cfg)
chk(not p.get("sold") and p["qty"] == 10, "3 ATR'de satış olmamalı")
K._manage(L, "BTC", p, 104.2, 2, cfg)
chk(abs(p["sold"] - .25) < 1e-9 and abs(p["qty"] - 7.5) < 1e-9, "4 ATR: ilk tutarın %25'i")
ev = L.get("ev") or []
chk(any(e[0] == "part" and e[1] == "BTC" and abs(e[2] - .25) < 1e-9 for e in ev), "part olayı (oran %25)")
chk(L["trades"][-1]["part"] and L["trades"][-1]["pnl"] > 0, "kademe satırı kârda")
st = p["stop"]
chk(abs(st - (104.2 - 4.0)) < 1e-6, f"ilk satıştan sonra iz 4 ATR ({st})")
K._manage(L, "BTC", p, 104.5, 3, cfg)
chk(abs(p["sold"] - .25) < 1e-9 and len([t for t in L["trades"] if t.get("part")]) == 1, "aynı kademe ikinci kez satılmaz")
K._manage(L, "BTC", p, 106.1, 4, cfg)
chk(abs(p["sold"] - .40) < 1e-9 and abs(p["qty"] - 6.0) < 1e-9, "6 ATR: toplam %40")
K._manage(L, "BTC", p, 109.5, 5, cfg)
chk(abs(p["sold"] - .65) < 1e-9 and abs(p["qty"] - 3.5) < 1e-9, "9 ATR: toplam %65")
K._manage(L, "BTC", p, 105.4, 6, cfg)
chk("BTC" not in L["positions"] and L["trades"][-1]["reason"] == "iz süren stop", "geri dönüşte kalan iz süren stopla kapanır")
# tek adımda iki kademe
L = L0(); p = L["positions"]["BTC"]
K._manage(L, "BTC", p, 106.5, 1, cfg)
chk(abs(p["sold"] - .40) < 1e-9 and len([t for t in L["trades"] if t.get("part")]) == 1, "fiyat sıçrarsa iki kademe tek satışta")
# kısa yön
L = L0(side=-1); p = L["positions"]["BTC"]
K._manage(L, "BTC", p, 95.8, 1, cfg)
chk(abs(p["sold"] - .25) < 1e-9 and abs(p["stop"] - (95.8 + 4)) < 1e-6, "kısa yönde kademe ve iz")
# hisse hariç
L = L0("NVDA"); p = L["positions"]["NVDA"]
K._manage(L, "NVDA", p, 106.5, 1, cfg)
chk(not p.get("sold") and abs(p["stop"] - (106.5 - 7)) < 1e-6, "hissede 6,5 ATR'de satış yok, iz 7 ATR")
K._manage(L, "NVDA", p, 108.2, 2, cfg)
chk(abs(p["sold"] - .25) < 1e-9 and abs(p["stop"] - (108.2 - 5)) < 1e-6, "hisse 8 ATR: %25, iz 5 ATR")
K._manage(L, "NVDA", p, 111.1, 3, cfg)
chk(abs(p["sold"] - .5) < 1e-9 and abs(p["qty"] - 5) < 1e-9, "hisse 11 ATR: toplam %50 (iki kademe)")
K._manage(L, "NVDA", p, 111.9, 4, cfg)
chk(abs(p["sold"] - .5) < 1e-9, "hissede üçüncü kademe yok")
# kapalıyken eski davranış
L = L0(); p = L["positions"]["BTC"]
K._manage(L, "BTC", p, 106.5, 1, {**cfg, "lad_on": False})
chk(not p.get("sold") and abs(p["stop"] - 99.5) < 1e-6, "kapalıyken eski çıkış")
# zarar tarafında kademe yok
L = L0(); p = L["positions"]["BTC"]
K._manage(L, "BTC", p, 96.0, 1, cfg)
chk(not p.get("sold"), "zararda satış yok")


# --- gerçek masa ---
class FD:
    def __init__(self, n=10.0, lot=1.0, mn=1.0, fail=False):
        self.n, self.lot, self.mn, self.fail = n, lot, mn, fail
        self.orders, self.prot = [], []

    def specs(self):
        return {"BTC-USDT-SWAP": {"lotSz": self.lot, "minSz": self.mn, "ctVal": 0.01, "tickSz": 0.1}}

    def reduce(self, c, side, sz):
        self.orders.append(sz)
        if self.fail:
            self.n -= sz
            raise OSError("yanıt yok")
        self.n -= sz
        return 104.0, sz, -0.05

    def protect(self, c, side, stop, tp):
        self.prot.append((stop, tp))

    def has_stop(self, c):
        return True


def R0(n=10.0):
    R = G._new({})
    R["pos"]["BTC"] = G.R_pos(1, 100.0, n, 0.01, 3, 93.0, 112.0, "test", ts=int(time.time() * 1000) - 120000)
    return R


D = FD(); R = R0()
G._part(D, R, "BTC", .25, "kademe 1 · kâr al")
p = R["pos"]["BTC"]
chk(D.orders == [2.0], f"10 sözleşmenin %25'i lota yuvarlanır (2): {D.orders}")
chk(p["contracts"] == 8 and abs(p["qty"] - .08) < 1e-9, "kalan miktar 8 sözleşme")
chk(abs(R["realized"] - (4 * .02 - .05)) < 1e-9, f"gerçekleşen kâr ücret düşülerek ({R['realized']})")
chk(R["trades"][-1]["part"] and D.prot == [(93.0, 112.0)], "satır yazıldı, koruma kalanın tamamına kuruldu")
# en küçük miktara inmiyor
D = FD(n=2.0); R = R0(2.0)
G._part(D, R, "BTC", .25, "kademe 1 · kâr al")
chk(D.orders == [] and R["pos"]["BTC"]["contracts"] == 2, "küçük pozisyonda satış yok")
# kalan en küçüğün altına düşecek
D = FD(n=3.0, lot=1.0, mn=1.0); R = R0(3.0)
G._part(D, R, "BTC", .70, "kademe")
chk(D.orders == [2.0] and R["pos"]["BTC"]["contracts"] == 1, "kalan en küçük miktarda kalabiliyorsa satılır")
D = FD(n=2.0, lot=1.0, mn=1.0); R = R0(2.0)
G._part(D, R, "BTC", .9, "kademe")
chk(D.orders == [1.0], "%90'ı 1 sözleşmeye yuvarlanır, kalan 1 (pozisyon kapanmaz)")
# yanıt kaybolursa: hata, kayıt değişmez; eşitlemede borsadaki miktar alınır
D = FD(fail=True); R = R0()
try:
    G._part(D, R, "BTC", .25, "kademe")
    chk(False, "hata yükselmeliydi")
except OSError:
    chk(R["pos"]["BTC"]["contracts"] == 10, "yanıtsızda kayıt değişmez")
    chk(R["pos"]["BTC"].get("red_try"), "yanıtsız kademe satışı denemesi kayıtta (eşitleme buna bağlar)")


class FD2(FD):
    def balance(self):
        return 300.0, 300.0

    def positions(self):
        return {"BTC": {"pos": str(self.n), "avgPx": "100", "markPx": "104", "upl": "0.3", "margin": "25", "lever": "3",
                        "mgnMode": "isolated"}}


import bot.gspot as gs
gs.PHYS.update(v=0, n=0, busy=None, adj=0.0)
D = FD2(n=8.0); R = R0(); R["eq"] = 300.0; R["sync"] = 1; R["funded"] = 300.0
R["pos"]["BTC"].update(red_try=int(time.time() * 1000) - 60_000, red_sz=2.0)
G._opening = lambda *a: None
G._orphans = lambda *a: None
c2 = {"real": True, "_held": ["BTC"], "coins": ["BTC"], "real_budget": 300, "max_loss": 100, "daily_loss_pct": 10}
try:
    G._sync(D, R, c2)
except Exception as e:
    pass
p = R["pos"]["BTC"]
chk(p["contracts"] == 8 and abs(p["qty"] - .08) < 1e-9, f"eşitleme borsadaki küçük miktarı alır ({p['contracts']})")
chk(abs(R["realized"] - 2 * .01 * 4) < 1e-9 and R["trades"][-1]["reason"].startswith("kısmi kapanış"), "tahmini kâr yazıldı")
chk(D.prot, "eşitlemede koruma kalanın tamamına kuruldu")
chk(R["pos"]["BTC"].get("lad_n") == 1 and not R["pos"]["BTC"].get("red_try"), "yanıtsız kademe satışı sayıldı")
# bot satmadan küçülme (tasfiye / otomatik küçültme): kademe sayılmaz, ayrı adla ve uyarıyla yazılır
D = FD2(n=8.0); R = R0(); R["eq"] = 300.0; R["sync"] = 1; R["funded"] = 300.0
try:
    G._sync(D, R, c2)
except Exception:
    pass
chk(R["trades"][-1]["reason"].startswith("borsada küçüldü") and not R["pos"]["BTC"].get("lad_n")
    and any("bot satmadan" in (l[2] if isinstance(l, list) else str(l)) for l in R.get("log", [])), f"bot dışı küçülme ayrı yazıldı {R['trades'][-1]['reason']}")

# kademe denendi ama küçülme miktarı tutmuyor (ör. 2 satılacaktı, borsada 4 eksildi): kademe sayılmaz
D = FD2(n=6.0); R = R0(); R["eq"] = 300.0; R["sync"] = 1; R["funded"] = 300.0
R["pos"]["BTC"].update(red_try=int(time.time() * 1000) - 60_000, red_sz=2.0)
try:
    G._sync(D, R, c2)
except Exception:
    pass
chk(R["trades"][-1]["reason"].startswith("borsada küçüldü") and not R["pos"]["BTC"].get("lad_n"), "miktar tutmayan küçülme kademe sayılmadı")

# gerçek masada stop taşıma (G._trail)
class FT:
    def __init__(self):
        self.moved = []
    def move_stop(self, c, px):
        self.moved.append(px)
        return True
for ladn, want in ((0, 99.0), (1, 102.0)):
    D = FT(); R = R0(); R["log"] = []
    R["pos"]["BTC"].update(side=1, stop=93.0, lad_n=ladn)
    G._trail(D, R, ["trail", "BTC", 102.0, 99.0])
    chk(D.moved == [want] and R["pos"]["BTC"]["stop"] == want, f"lad_n={ladn}: stop {want} ({D.moved})")
D = FT(); R = R0(); R["log"] = []; R["pos"]["BTC"].update(side=1, stop=99.5)
G._trail(D, R, ["trail", "BTC", 102.0, 99.0])
chk(D.moved == [], "olağan stop geride kalıyorsa stop geri çekilmez")
D = FT(); R = R0(); R["log"] = []; R["pos"]["BTC"].update(side=1, stop=93.0)
G._trail(D, R, ["trail", "BTC", 102.0])
chk(D.moved == [102.0], "eski biçim olay (iki değersiz) aynen çalışır")

# iz süren stop: kademe borsada satılamadıysa (lad_n yok) tam pozisyon olağan mesafeyle izlenir
import bot.kaldirac as K
L = {"positions": {}, "ev": [], "bank": 100.0, "trades": [], "log": []}
pp = {"side": 1, "entry": 100.0, "atr": 1.0, "stop": 93.0, "tp": 200.0, "qty": 1.0, "now": 100.0, "margin": 10.0, "lev": 3, "ts": 0}
K._manage(L, "BTC", pp, 106.0, 0, dict(K.DEFAULT, sl_atr=7.0, lad_on=True))
tev = [e for e in L["ev"] if e[0] == "trail"]
chk(tev and abs(tev[-1][2] - 102.0) < 1e-9 and abs(tev[-1][3] - 99.0) < 1e-9, f"trail olayı iki stop taşıyor (kademe 102, olağan 99) {tev}")

# olay yönlendirme: kağıt kipte de part gerçek masaya gider
src = open(os.path.join(os.path.dirname(__file__), "..", "bot", "kaldirac_gercek.py")).read()
chk('e[0] in ("close", "trail", "part")' in src, "part olayı kuyruğa giriyor")

print("EKSİK", bad)
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
