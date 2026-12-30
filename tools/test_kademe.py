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


# 1.194.0: hissede kademe canlıda kapalı (LAD_H_STEPS boş, bkz. test_hisse_kademe.py); buradaki hisse satırları iki kademeli
# düzenin mekaniğini geçmiş testte denendiği gibi cfg ile sınar
cfg = {**K.DEFAULT, **K.CORE, "lad_on": True, "lad_h_steps": ((2.0, 0.33), (4.0, 0.66))}
K.HISSE = {"NVDA"}


def pos(side=1, entry=100.0, atr=1.0, qty=10.0):
    return {"side": side, "entry": entry, "atr": atr, "qty": qty, "margin": entry * qty / 3, "stop": entry - side * 7 * atr,
            "tp": entry + side * 12 * atr, "ts": 0, "now": entry}


def L0(c="BTC", **k):
    L = K.new_state(cfg)
    L["positions"][c] = pos(**k)
    return L


# --- sinyal motoru (1.185.0: kripto 4 / 10 ATR %50 / %75, iz 5 ATR; hisse 2 / 4 ATR %33 / %66, iz 3 ATR; ikisinde
#     de ilk satıştan sonra stop en az giriş + 0,2 ATR) ---
L = L0()
p = L["positions"]["BTC"]
K._manage(L, "BTC", p, 103.0, 1, cfg)
chk(not p.get("sold") and p["qty"] == 10, "kripto 3 ATR'de satış olmamalı")
K._manage(L, "BTC", p, 104.2, 2, cfg)
chk(abs(p["sold"] - .5) < 1e-9 and abs(p["qty"] - 5) < 1e-9, "kripto 4 ATR: ilk tutarın yarısı")
ev = L.get("ev") or []
chk(any(e[0] == "part" and e[1] == "BTC" and abs(e[2] - .5) < 1e-9 and abs(e[4] - .5) < 1e-9 for e in ev), "part olayı (oran %50, toplam %50)")
chk(L["trades"][-1]["part"] and L["trades"][-1]["pnl"] > 0, "kademe satırı kârda")
chk(abs(p["stop"] - 100.2) < 1e-6, f"ilk satıştan sonra stop başa baş (100,2) ({p['stop']})")
chk(any(e[0] == "trail" and abs(e[2] - 100.2) < 1e-6 for e in ev), "başa baş borsaya da gider (trail olayı)")
K._manage(L, "BTC", p, 106.0, 3, cfg)
chk(abs(p["stop"] - 101.0) < 1e-6, f"iz 5 ATR (101) ({p['stop']})")
K._manage(L, "BTC", p, 106.5, 4, cfg)
chk(len([t for t in L["trades"] if t.get("part")]) == 1, "aynı kademe ikinci kez satılmaz")
K._manage(L, "BTC", p, 110.1, 5, cfg)
chk(abs(p["sold"] - .75) < 1e-9 and abs(p["qty"] - 2.5) < 1e-9, "kripto 10 ATR: toplam %75")
K._manage(L, "BTC", p, 104.9, 6, cfg)
chk("BTC" not in L["positions"] and L["trades"][-1]["reason"] == "iz süren stop", "geri dönüşte kalan iz süren stopla kapanır")
# başa baş: kademe sonrası fiyat geri gelirse kalan zararla kapanmaz
L = L0(); p = L["positions"]["BTC"]
K._manage(L, "BTC", p, 104.1, 1, cfg)
K._manage(L, "BTC", p, 100.1, 2, cfg)
chk("BTC" not in L["positions"] and L["trades"][-1]["pnl"] >= -0.2, f"kalan başa başta kapanır ({L['trades'][-1]['pnl']})")
# tek adımda iki kademe
L = L0(); p = L["positions"]["BTC"]
K._manage(L, "BTC", p, 110.5, 1, cfg)
chk(abs(p["sold"] - .75) < 1e-9 and len([t for t in L["trades"] if t.get("part")]) == 1, "fiyat sıçrarsa iki kademe tek satışta")
# kısa yön
L = L0(side=-1); p = L["positions"]["BTC"]
K._manage(L, "BTC", p, 95.8, 1, cfg)
chk(abs(p["sold"] - .5) < 1e-9 and abs(p["stop"] - 99.8) < 1e-6, f"kısa yönde kademe ve başa baş ({p['stop']})")
# hisse
L = L0("NVDA"); p = L["positions"]["NVDA"]
K._manage(L, "NVDA", p, 101.9, 1, cfg)
chk(not p.get("sold") and abs(p["stop"] - (101.9 - 7)) < 1e-6, "hissede 1,9 ATR'de satış yok, iz 7 ATR")
K._manage(L, "NVDA", p, 102.1, 2, cfg)
chk(abs(p["sold"] - .33) < 1e-9 and abs(p["stop"] - 100.2) < 1e-6, f"hisse 2 ATR: %33, stop başa baş ({p['stop']})")
K._manage(L, "NVDA", p, 104.0, 3, cfg)
chk(abs(p["sold"] - .66) < 1e-9 and abs(p["stop"] - 101.0) < 1e-6, f"hisse 4 ATR: toplam %66, iz 3 ATR ({p['stop']})")
K._manage(L, "NVDA", p, 110.0, 4, cfg)
chk(abs(p["sold"] - .66) < 1e-9, "hissede üçüncü kademe yok")
# gerçek masa küçük pozisyonu satamadı (LAD_SKIP): motor olağan izi kullanır, başa baş yok
K.LAD_SKIP.add("NVDA")
L = L0("NVDA"); p = L["positions"]["NVDA"]
K._manage(L, "NVDA", p, 102.1, 1, cfg)
chk(abs(p["sold"] - .33) < 1e-9 and abs(p["stop"] - (102.1 - 7)) < 1e-6, f"satılamayan kademede olağan iz 7 ATR ({p['stop']})")
K._close(L, "NVDA", 102.0, 2, "test", cfg)
chk("NVDA" not in K.LAD_SKIP, "pozisyon kapanınca LAD_SKIP temizlenir")
# geçmiş test canlı LAD_SKIP'i kullanmaz ve silmez
K.LAD_SKIP.add("NVDA")
L = L0("NVDA"); L["replay"] = True; p = L["positions"]["NVDA"]
K._manage(L, "NVDA", p, 102.1, 1, cfg)
chk(abs(p["stop"] - 100.2) < 1e-6 and "NVDA" in K.LAD_SKIP, "geçmiş testte LAD_SKIP yok sayılır")
K.LAD_SKIP.clear()
# kayıttan (bot yeniden başladı) LAD_SKIP geri gelir
st = {"lev": K.new_state(cfg), "levr": {"pos": {"SOL": {"lad_skip": True}}}}
K.step(st, {"lev": {**cfg, "on": True, "coins": []}})
chk("SOL" in K.LAD_SKIP, "yeniden başlayınca kademe satılamayan pozisyon kayıttan okunur")
K.LAD_SKIP.clear()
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

    def has_stop(self, c, side=None):
        return True


def R0(n=10.0):
    R = G._new({})
    R["pos"]["BTC"] = G.R_pos(1, 100.0, n, 0.01, 3, 93.0, 112.0, "test", ts=int(time.time() * 1000) - 120000)
    return R


D = FD(); R = R0()
G._part(D, R, "BTC", .25, "kademe 1 · kâr al")
p = R["pos"]["BTC"]
chk(D.orders == [3.0], f"10 sözleşmenin %25'i en yakın lota yuvarlanır (2,5 → 3): {D.orders}")
chk(p["contracts"] == 7 and abs(p["qty"] - .07) < 1e-9, "kalan miktar 7 sözleşme")
chk(abs(R["realized"] - (4 * .03 - .05)) < 1e-9, f"gerçekleşen kâr ücret düşülerek ({R['realized']})")
chk(R["trades"][-1]["part"] and D.prot == [(93.0, 112.0)], "satır yazıldı, koruma kalanın tamamına kuruldu")
# en küçük miktara inmiyor (oran yolu: toplam oran yok)
D = FD(n=2.0); R = R0(2.0)
G._part(D, R, "BTC", .25, "kademe 1 · kâr al")
chk(D.orders == [1.0], f"2 sözleşmede oran yolunda da ilk kademe en az bir birim {D.orders}")
D = FD(n=1.0); R = R0(1.0)
G._part(D, R, "BTC", .25, "kademe 1 · kâr al")
chk(D.orders == [] and R["pos"]["BTC"]["contracts"] == 1, "tek sözleşmede satış yok")
chk("BTC" in K.LAD_SKIP and R["pos"]["BTC"].get("lad_skip"), "satılamayan ilk kademe motora bildirilir")
K.LAD_SKIP.clear()
# 1.185.0 küçük pozisyon: toplam orana göre en yakın birim, ilk kademede en az bir birim
D = FD(n=3.0); R = R0(3.0)
G._part(D, R, "BTC", .33, "kademe 1", .33)
chk(D.orders == [1.0] and R["pos"]["BTC"]["contracts"] == 2, f"3 sözleşmede ilk kademe 1 satılır {D.orders}")
G._part(D, R, "BTC", .66 / 1, "kademe 2", .66)
chk(D.orders == [1.0, 1.0] and R["pos"]["BTC"]["contracts"] == 1, f"ikinci kademe toplamı 2'ye tamamlar {D.orders}")
G._part(D, R, "BTC", .75, "kademe 3", .9)
chk(D.orders == [1.0, 1.0], "son birim satılmaz (iz süren stopla kalır)")
D = FD(n=2.0); R = R0(2.0)
G._part(D, R, "BTC", .25, "kademe 1", .25)
chk(D.orders == [1.0], f"2 sözleşmede ilk kademe 1 {D.orders}")
D = FD(n=1.0); R = R0(1.0)
G._part(D, R, "BTC", .5, "kademe 1", .5)
chk(D.orders == [] and "BTC" in K.LAD_SKIP, "tek sözleşme bölünmez: motor olağan izi kullanır")
D.n = 1.0
R["pos"]["BTC"]["contracts"] = 1.0
K.LAD_SKIP.clear()
D = FD(n=10.0); R = R0(10.0)
G._part(D, R, "BTC", .5, "kademe 1", .5)
G._part(D, R, "BTC", .5, "kademe 2", .75)
chk(D.orders == [5.0, 3.0], f"10 sözleşme: %50 → 5, %75 → toplam 8 (yuvarlanmış) {D.orders}")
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
except Exception:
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
    def move_stop(self, c, px, side=None):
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
chk(tev and abs(tev[-1][2] - 101.0) < 1e-9 and abs(tev[-1][3] - 99.0) < 1e-9, f"trail olayı iki stop taşıyor (kademe 101, olağan 99) {tev}")

# olay yönlendirme: kağıt kipte de part gerçek masaya gider
src = open(os.path.join(os.path.dirname(__file__), "..", "bot", "kaldirac_gercek.py")).read()
chk('e[0] in ("close", "trail", "part")' in src, "part olayı kuyruğa giriyor")

print("EKSİK", bad)
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.stdout.flush()
os._exit(1 if bad else 0)  # arka planda ağ okuyan iş parçacığı sürerken olağan kapanış bazen çöküyor (1.221.0)
