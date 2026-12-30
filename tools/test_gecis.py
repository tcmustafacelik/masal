"""1.185.0 kademe geçişi: açık Futures/hisse pozisyonlarına yeni kademe düzeni satışsız eklenir. Ağ yok.
Çalıştır: python3 tools/test_gecis.py"""
import json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import kaldirac as K, kaldirac_gercek as G

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


# hisse kademesi 1.194.0'dan beri canlıda kapalı; geçiş mekaniği eski iki kademeyle (cfg) sınanır
cfg = {**K.DEFAULT, **K.CORE, "lad_on": True, "lad_h_steps": ((2.0, 0.33), (4.0, 0.66))}
K.HISSE = {"NVDA"}


def pos(side=1, entry=100.0, now=100.0, atr=1.0, **k):
    p = {"side": side, "entry": entry, "atr": atr, "qty": 10.0, "margin": entry * 10 / 3, "stop": entry - side * 7 * atr,
         "tp": entry + side * 12 * atr, "ts": 0, "now": now}
    p.update(k)
    return p


def eski(**ps):
    L = K.new_state(cfg)
    L.pop("lad_ver", None)
    L["positions"] = {c: pos(**v) for c, v in ps.items()}
    return L


# kademeyi geçmemiş, geçmiş (hisse ve kısa yön), eski düzende kısmen satılmış, eski düzende yenisinden fazla satılmış
L = eski(AAA=dict(now=101.0), NVDA=dict(now=103.0), SSS=dict(side=-1, now=95.5), BTC=dict(now=105.0, sold=0.25, trailed=True, stop=101.0),
         ETH=dict(now=109.5, sold=0.65, stop=105.5))
once = json.loads(json.dumps(L["positions"]))
K._lad_migrate(L, cfg)
P = L["positions"]
chk(L["lad_ver"] == K.LAD_VER, "geçiş sürümü kayda yazıldı")
chk(not P["AAA"].get("sold") and not P["AAA"].get("lad_pass"), "kademeyi geçmemiş pozisyona dokunulmaz")
chk(abs(P["NVDA"]["sold"] - .33) < 1e-9 and P["NVDA"]["lad_pass"], "hisse 3 ATR kârda: 2 ATR kademesi satışsız geçildi")
chk(abs(P["SSS"]["sold"] - .5) < 1e-9 and P["SSS"]["lad_pass"], "kısa yönde 4,5 ATR: ilk kripto kademesi satışsız geçildi")
chk(abs(P["BTC"]["sold"] - .5) < 1e-9 and P["BTC"]["lad_pass"], "eski %25 satılmış, yeni düzende %50 sayılır (ek satış yok)")
chk(abs(P["ETH"]["sold"] - .65) < 1e-9 and not P["ETH"].get("lad_pass"), "eski düzende satılan pay düşürülmez")
chk(all(P[c][k] == once[c][k] for c in P for k in ("qty", "stop", "margin", "entry")), "geçişte miktar ve stop değişmez")
chk(not L.get("ev"), f"geçişte hiç olay (satış / stop) yok {L.get('ev')}")
# aynı fiyatta yönetim: satış yok, stop gevşemez, başa baş yok
for c in list(P):
    K._manage(L, c, P[c], P[c]["now"], 1, cfg)
chk(not any(e[0] == "part" for e in L.get("ev") or []), f"geçiş sonrası aynı fiyatta satış yok {L.get('ev')}")
chk(all(P[c]["side"] * (P[c]["stop"] - once[c]["stop"]) >= -1e-9 for c in P), "hiçbir stop gevşemedi")
chk(abs(P["NVDA"]["stop"] - max(once["NVDA"]["stop"], 103.0 - 7)) < 1e-9, f"satışsız geçilen kademede başa baş yok, olağan iz ({P['NVDA']['stop']})")
chk(all(P[c]["side"] * (P[c]["now"] - P[c]["stop"]) > 0 for c in P), "yeni stop fiyatın hemen tetikleyeceği yerde değil")
# ikinci kez çalışmaz (yeniden başlama: kayıt JSON'dan)
L = json.loads(json.dumps(L))
L["positions"]["AAA"]["now"] = 105.0
st = {"lev": L}
K.step(st, {"lev": {**cfg, "on": True, "coins": []}})
chk(not L["positions"]["AAA"].get("lad_pass") and not L["positions"]["AAA"].get("sold"), "geçiş yeniden başlamada tekrar etmez")
# yeni kademe gelince: kalan miktarın oranıyla satılır, sonra olağan kademe davranışı
L["ev"] = []
p = L["positions"]["BTC"]
K._manage(L, "BTC", p, 110.2, 2, cfg)
ev = [e for e in L["ev"] if e[0] == "part"]
chk(ev and abs(ev[0][2] - .5) < 1e-9 and ev[0][4] is None, f"sonraki kademe kalan miktarın yarısı, toplam oran gönderilmez {ev}")
chk(abs(p["sold"] - .75) < 1e-9 and not p.get("lad_pass"), "satıştan sonra işaret kalkar")
chk(abs(p["stop"] - (110.2 - 5)) < 1e-9, f"gerçek satıştan sonra kademe izi 5 ATR ({p['stop']})")
# hisse: satışsız geçilmiş ilk kademe, sonra 4 ATR
L["ev"] = []
p = L["positions"]["NVDA"]
K._manage(L, "NVDA", p, 104.1, 3, cfg)
ev = [e for e in L["ev"] if e[0] == "part"]
chk(ev and abs(ev[0][2] - (.66 - .33) / (1 - .33)) < 1e-9 and ev[0][4] is None, f"hisse ikinci kademe: kalanın ~%49'u {ev}")


# gerçek masa: oran yolu ve küçük pozisyon
class FD:
    def __init__(self, n):
        self.n, self.orders = n, []

    def specs(self):
        return {"BTC-USDT-SWAP": {"lotSz": 1.0, "minSz": 1.0, "ctVal": 0.01, "tickSz": 0.1}}

    def reduce(self, c, side, sz):
        self.orders.append(sz)
        self.n -= sz
        return 104.0, sz, 0.0

    def protect(self, *a):
        pass

    def has_stop(self, c, side=None):
        return True


def R0(n):
    R = G._new({})
    R["pos"]["BTC"] = G.R_pos(1, 100.0, n, 0.01, 3, 93.0, 112.0, "test", ts=int(time.time() * 1000) - 120000)
    R["log"] = []
    return R


D, R = FD(10.0), R0(10.0)
G._part(D, R, "BTC", .5, "kademe 2", None)
chk(D.orders == [5.0], f"geçilmiş kademeden sonra 10 sözleşmenin yarısı {D.orders}")
D, R = FD(3.0), R0(3.0)
G._part(D, R, "BTC", (.66 - .33) / .67, "kademe 2", None)
chk(D.orders == [1.0] and R["pos"]["BTC"]["contracts"] == 2, f"küçük pozisyon (3): bir birim {D.orders}")
D, R = FD(1.0), R0(1.0)
G._part(D, R, "BTC", .49, "kademe 2", None)
chk(D.orders == [] and "BTC" in K.LAD_SKIP and R["pos"]["BTC"].get("lad_skip"), "tek sözleşme: satış yok, olağan iz")
K.LAD_SKIP.clear()
# eski düzende kademe satmış gerçek pozisyonun kaydı korunur (booked kurulur, silinmez)
R = R0(6.0)
R["trades"] = [{"ts": 1, "sym": "BTC", "pnl": 3.0, "part": True, "open": R["pos"]["BTC"]["ts"]}]
R["pos"]["BTC"]["lad_n"] = 1
D = FD(6.0)
G._part(D, R, "BTC", .5, "kademe 2", None)
chk(abs(R["pos"]["BTC"]["booked"] - (3.0 + 4 * 3 * 0.01)) < 1e-9, f"eski kademe kârı korunur, yenisi eklenir ({R['pos']['BTC'].get('booked')})")

# eski düzende kademe satmış (c0 yok) pozisyon: toplam oran gelse de kalan miktarın oranıyla satılır
R = R0(4.0)
R["pos"]["BTC"]["lad_n"] = 2
D = FD(4.0)
G._part(D, R, "BTC", (.75 - .65) / .35, "kademe 2", .75)
chk(D.orders == [1.0], f"eski kademeli pozisyonda kalanın oranı (4 × 0,29 → 1), toplam %75 değil {D.orders}")

# --- Opus 5.6 ikinci bakış (1.185.0) ---
# 1) gerçek masada kademesi henüz borsada satılmamış pozisyon: motor stopu girişe çekmez, olağan iz
K._lad_skip({"levr": {"pos": {"NVDA": {"contracts": 1.0}, "BTC": {"contracts": 4.0, "lad_n": 1}}}})
chk("NVDA" in K.LAD_SKIP and "BTC" not in K.LAD_SKIP, f"lad_n olmayan gerçek pozisyon LAD_SKIP'te {K.LAD_SKIP}")
L = K.new_state(cfg)
L["positions"]["NVDA"] = pos(now=100.0)
p = L["positions"]["NVDA"]
K._manage(L, "NVDA", p, 102.1, 1, cfg)
chk(abs(p["sold"] - .33) < 1e-9 and abs(p["stop"] - (102.1 - 7)) < 1e-9,
    f"kademe kararı verilen turda (satış borsada olmadan) başa baş yok, olağan iz ({p['stop']})")
K._manage(L, "NVDA", p, 100.1, 2, cfg)
chk("NVDA" in L["positions"], "satılamayan tek birim girişe dönünce bütün olarak kapanmaz")
K._lad_skip({"levr": {"pos": {"NVDA": {"contracts": 2.0, "lad_n": 1}}}})
K._manage(L, "NVDA", p, 101.0, 3, cfg)
chk(abs(p["stop"] - 100.2) < 1e-9, f"satış borsada gerçekleşince başa baş gelir ({p['stop']})")
K.LAD_SKIP.clear()
# 2) geçiş ilk canlı fiyatla: kayıtta 1,9 ATR, ilk fiyat 2,1 ATR -> satış yok, kademe geçilmiş sayılır
K._fetch = lambda *a: None
L = K.new_state(cfg)
L.pop("lad_ver", None)
L["positions"]["NVDA"] = pos(side=-1, now=98.1)
st = {"lev": L, "levr": {"pos": {"NVDA": {"contracts": 3.0}}}}
K._SNAP.update(ts=123456, px={"NVDA": 97.9}, c={}, bar=K.BAR)
K.step(st, {"lev": {**cfg, "on": True, "coins": ["NVDA"]}})
q = st["lev"]["positions"]["NVDA"]
chk(not any(e[0] == "part" for e in st["lev"].get("ev") or []), f"ilk canlı fiyat kademeyi geçmiş olsa da satış yok {st['lev'].get('ev')}")
chk(abs(q["sold"] - .33) < 1e-9 and q.get("lad_pass") and st["lev"]["lad_ver"] == K.LAD_VER, "kademe satışsız geçildi, geçiş kayda yazıldı")
# 3) ekranda satışsız geçilen kademe "alındı" görünmez (got)
R = G._new({})
R["pos"]["BTC"] = G.R_pos(1, 100.0, 3.0, 0.01, 3, 93.0, 112.0, "t")
chk(G._got({}, "BTC", R["pos"]["BTC"]) == 0, "borsada satış yoksa alınan pay 0")
R["pos"]["BTC"].update(lad_n=1, c0=3.0, contracts=2.0)
chk(abs(G._got({}, "BTC", R["pos"]["BTC"]) - .33) < 1e-9, "1/3 satıldıysa alınan pay %33")

print("EKSİK", bad) if bad else None
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.stdout.flush()
os._exit(1 if bad else 0)  # arka planda ağ okuyan iş parçacığı sürerken olağan kapanış bazen çöküyor (1.221.0)
