"""1.178.0 tek aktarım hattı: Global'in İşlem hesabındaki boş USDT de aktarılır (teminata dokunulmaz), Futures masası
bunu zarar sanmaz ve parayı geri çekmez, eski Simya payı birikimi uzlaştırılır, %25 / %50 / Hepsi canlı bakiyeden.
Çalıştır: python3 tools/test_hat.py   (ağ yok: borsa, cüzdan ve fiyat sahte)"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_aktar as A
from bot import transfer as T
from bot import kaldirac_gercek as K
from bot import meme_gercek as MG
import bot.gspot as gs

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


class N:
    def add(self, *a, **k):
        pass


time.sleep = lambda s: None
A._px = lambda: 100.0
A._g_sol_chain = lambda g: ("SOL-Solana", 0.001, 0.01, True, True)  # en az çekim + ücret ≈ 1,16 USDT
MG._W["R"] = {"addr": "SimyaAdres"}


class G:
    """Sahte OKX Global: Fon / İşlem bakiyesi, hesap içi aktarım, SOL alımı ve çekim."""

    def __init__(self, fund=0.0, avail=0.0, reject=False):
        self.f = {"USDT": fund, "SOL": 0.0}
        self.avail = avail
        self.moves, self.orders, self.wd = [], [], []
        self.reject = reject
        self.ok = True

    def funding(self, ccy, total=False):
        return self.f.get(ccy, 0.0)

    def trading(self, ccy):
        return self.avail if ccy == "USDT" else 0.0

    def move(self, ccy, amt, frm, to, cid=None):
        self.moves.append((ccy, round(amt, 2), frm, to))
        if ccy == "USDT":
            if frm == T.FUNDING:
                self.f["USDT"] -= amt
                self.avail += amt
            else:
                self.f["USDT"] += amt
                self.avail -= amt
        elif ccy == "SOL" and to == T.FUNDING:
            self.f["SOL"] += amt

    def moved(self, cid):
        return None

    def market(self, inst, side, sz, quote=False, cl=None):
        if self.reject:
            raise RuntimeError("51008: yetersiz bakiye")
        self.orders.append((inst, side, float(sz)))
        self.avail -= float(sz)
        return {"ordId": "o1"}

    def find_order(self, inst, cl):
        return None

    def req(self, method, path, body=None):
        if "withdrawal-history" in path:
            return []
        if path.startswith("/api/v5/trade/order"):
            usd = self.orders[-1][2]
            return [{"accFillSz": str(usd / 100), "state": "filled"}]
        if method == "POST" and "withdrawal" in path:
            self.wd.append(body)
            return [{"wdId": "w1"}]
        return []


def reset(phys=0.0, busy=False):
    gs.PHYS.update(v=phys, busy=busy, n=0, adj=0.0)
    gs.FUNDRES["v"] = 0.0
    T.MRES["v"] = 0.0
    T.HOLD["v"] = 0.0
    K._OUT["v"] = 0.0


def g2m(amt, **k):
    return {"id": "x" + str(time.time()), "dir": "g2m", "amt": amt, "src": "bos", "stage": "new",
            "ts": int(time.time() * 1000), "msg": "sırada", **k}


notes = []
note = lambda X, t: notes.append(t)
DESK = {"levr": {"on": True}}

# --- 1) Kullanıcının hatası: para İşlem hesabında, Fon boş, açık pozisyon yok → Simya'ya gider ---  (1.194.1: %0,5 alım payı kalır)
reset()
g, X = G(fund=0.0, avail=8.39), {"jobs": []}
job = g2m(8.39)
A._g2m(g, job, X, N(), note, DESK)
chk(job["stage"] == "sent" and g.orders and abs(g.orders[0][2] - 8.34) < 1e-9, f"İşlem'deki 8,39 USDT ile SOL alındı {job.get('msg')} {g.orders}")
chk(not any(m[0] == "USDT" for m in g.moves), f"Fon boşken USDT taşınmaz (yerinde kullanılır) {g.moves}")
chk(abs(K._OUT["v"] - 8.34) < 1e-9, f"Futures masasına önceden bildirildi {K._OUT['v']}")
chk(abs(X.get("fcut_d", 0) - 8.34) < 1e-9 and job.get("tcut") == 8.34, f"Futures bütçesinden düşülecek {X.get('fcut_d')}")
chk("teminat" not in str(job.get("msg")), "eski 'teminatına dokunulmaz' hatası yok")

# --- 2) Fon + İşlem birlikte; Global spot'un nakdi alınmaz ---
reset(phys=2.0)
g, X = G(fund=3.0, avail=7.0), {"jobs": []}
job = g2m(8.0)
A._g2m(g, job, X, N(), note, DESK)
chk(job["plan"] == {"f": 3.0, "t": 5.0}, f"önce Fon (3), sonra İşlem'in boşu (5) {job.get('plan')}")
chk(("USDT", 3.0, T.FUNDING, T.TRADING) in g.moves, f"yalnız Fon kısmı İşlem'e taşındı {g.moves}")

# --- 3) Açık pozisyon: teminat availBal'da yok; elle tutar fazla → para harcanmaz, sebep yazılır ---
reset(phys=1.0)
g, X = G(fund=1.0, avail=3.0), {"jobs": []}  # 3 boş (teminat hariç), 1'i Global spot'un
job = g2m(5.0)
try:
    A._g2m(g, job, X, N(), note, DESK)
    chk(False, "fazla tutar hata vermeli")
except RuntimeError as e:
    chk("boşta 3.00" in str(e) and "teminat" in str(e), f"sebep: {e}")
chk(not g.orders and not g.moves and K._OUT["v"] == 0, "hiçbir şey harcanmadı")

# Hepsi (%100): canlı boş bakiye = Fon 1 + İşlem 2 (Global spot'un 1'i hariç)
job = g2m(1.0, pct=100, cap=10000)
A._g2m(g, job, X, N(), note, DESK)
chk(abs(job["amt"] - 2.98) < 1e-9 and job["plan"] == {"f": 1.0, "t": 2.0}, f"Hepsi = 3,00 − alım payı {job['amt']} {job.get('plan')}")
reset()
g, X = G(fund=10.0, avail=5.0), {"jobs": []}
job = g2m(1.0, pct=25, cap=10000)
A._g2m(g, job, X, N(), note, DESK)
chk(abs(job["amt"] - 3.75) < 1e-9, f"%25 = 3,75 {job['amt']}")
job = g2m(1.0, pct=50, cap=3.0)
g = G(fund=10.0, avail=1.0)
A._g2m(g, job, X, N(), note, DESK)
chk(abs(job["amt"] - 3.0) < 1e-9, f"%50 günlük sınırla 3,00 {job['amt']}")

# Global spot emri sürerken İşlem hesabı okunmaz (ara durum)
reset(phys=0.0, busy=True)
chk(T.g_trade_free(G(avail=50.0)) == 0.0, "Global spot emri sürerken 0")
reset()

# --- 4) Emir reddedilirse: Fon kısmı geri, İşlem kısmının bildirimi ve bütçe düşüşü geri alınır ---
g, X = G(fund=2.0, avail=4.0, reject=True), {"jobs": []}
job = g2m(6.0)
try:
    A._g2m(g, job, X, N(), note, DESK)
except RuntimeError:
    pass
chk(abs(g.f["USDT"] - 2.0) < 1e-9, f"Fon kısmı geri döndü {g.f['USDT']}")
chk(abs(K._OUT["v"]) < 1e-9 and abs(X.get("fcut_d", 0)) < 1e-9 and not job.get("moved"), f"bildirim geri alındı {K._OUT['v']} {X.get('fcut_d')}")

# Futures masası kapalıyken İşlem'deki para masanın değil: bildirim ve bütçe düşüşü yok
reset()
g, X = G(fund=0.0, avail=4.0), {"jobs": []}
job = g2m(4.0)
A._g2m(g, job, X, N(), note, {"levr": {"on": False}})
chk(job["stage"] == "sent" and K._OUT["v"] == 0 and not X.get("fcut_d"), "masa kapalı: sayaç yok")

# --- 5) Simya payı (eski birikim): para fonda yoksa İşlem'e dokunulmaz, birikim fondakine iner ---
reset()
g, X = G(fund=2.0, avail=50.0), {"jobs": []}
job = g2m(8.39, src="pay")
try:
    A._g2m(g, job, X, N(), note, DESK)
    chk(False, "pay işi fonda yoksa durmalı")
except RuntimeError as e:
    chk("elle aktarılmış" in str(e) and job.get("have") == 2.0, f"pay: {e} {job.get('have')}")
chk(not g.orders and K._OUT["v"] == 0, "pay işi İşlem hesabına dokunmadı")
job.update(stage="failed", msg="x")
T._mpay_wallet = lambda: (True, "")
Xm = {"jobs": [job], "log": [], "day_sum": 0,
      "mpay": {"acc": 0, "sent": 0, "n": 1, "keys": [], "ids": [], "hist": [], "on_ts": 1, "job": job["id"]}}
T._mpay_step(Xm, {"money": {}}, {"meme_on": True, "meme_pct": 10, "daily_max": 10000},
             {"g": type("E", (), {"ok": True})()}, N(), time.time(), False)
mp = Xm["mpay"]
chk(abs(mp["drop"] - 6.39) < 1e-9 and any("uzlaştırıldı" in str(x) for x in Xm["log"]), f"eski birikim temizlendi {mp}")
chk(not mp.get("fail_ts"), "uzlaştırma sonrası saat başı yineleme yok")
chk(any(j["dir"] == "g2m" and j["src"] == "pay" and abs(j["amt"] - 2.0) < 1e-9 for j in Xm["jobs"]), "fondaki 2 USDT gönderilir")

# iş yokken: birikim fondaki paradan 10 dk boyunca fazlaysa fondakine iner
now = time.time()
Xs = {"jobs": [], "log": [], "g_fund_all": 0.5, "g_res": 0.0, "bal_at": now,
      "mpay": {"acc": 8.39, "sent": 0, "n": 0, "keys": [], "ids": [], "hist": []}}
T._mpay_true_up(Xs, Xs["mpay"], now)
chk(Xs["mpay"]["acc"] == 8.39 and Xs["mpay"].get("short_ts"), "ilk görüşte silinmez")
Xs["bal_at"] = now + 700
T._mpay_true_up(Xs, Xs["mpay"], now + 700)
chk(abs(Xs["mpay"]["acc"] - 0.5) < 1e-9 and abs(Xs["mpay"]["drop"] - 7.89) < 1e-9, f"10 dk sonra fondakine indi {Xs['mpay']}")
Xs = {"jobs": [], "log": [], "g_fund_all": 9.0, "g_res": 0.0, "bal_at": now,
      "mpay": {"acc": 8.39, "sent": 0, "n": 0, "keys": [], "ids": [], "hist": []}}
T._mpay_true_up(Xs, Xs["mpay"], now)
chk(not Xs["mpay"].get("short_ts"), "para fondaysa dokunulmaz")

# --- 6) Futures masası: önceden bildirilen çıkış zarar / "hesaptan çıkmış" sayılmaz, para geri çekilmez ---
gs.PHYS.update(v=0.0, n=0, busy=False, adj=0.0)


class Desk:
    def __init__(self, eq):
        self.eq, self.moved = eq, None
        self.ex = self

    def balance(self):
        return self.eq, self.eq

    def positions(self):
        return {}

    def funding(self, ccy):
        return 50.0

    def move(self, *a, **k):
        self.moved = a


R = K._new({"real_reset": 0})
R.update(funded=10.0, eq=10.0, day=K._day(), day_eq=10.0, day_pl=0.0, sync=1, realized=0.0, harvest=0.0, taken=0.0,
         pl_prev=0.0, log=[], trades=[{"ts": 1, "pnl": 0}])
K._OUT["v"] = 0.0
K.note_out(4.0)
D = Desk(6.0)
CFG = {"real": True, "real_budget": 6.0, "max_loss": 100, "daily_loss_pct": 10, "coins": ["BTC"], "_harvest": True}
K._sync(D, R, CFG)
chk(abs(R["funded"] - 6.0) < 1e-6 and abs(R["day_eq"] - 6.0) < 1e-6, f"başlangıç ve gün başı 6 {R['funded']} {R['day_eq']}")
chk(not any("Hesaptan" in x[2] for x in R["log"]) and any("Aktarım İşlem" in x[2] for x in R["log"]), "çıkış iki kez düşülmedi")
chk(D.moved is None and not R["dead"], f"bütçe düşük: masa fondan geri çekmedi {D.moved}")

# kâr önce sayılır (bileşik): 10 başlangıç + 3 gerçekleşmiş kâr, 4 çıkınca başlangıç 9
R = K._new({"real_reset": 0})
R.update(funded=10.0, eq=13.0, day=K._day(), day_eq=13.0, day_pl=3.0, sync=1, realized=3.0, harvest=0.0, taken=0.0,
         pl_prev=3.0, log=[], trades=[{"ts": 1, "pnl": 3}])
K.note_out(4.0)
K._sync(Desk(9.0), R, {**CFG, "real_budget": 9.0})
chk(abs(R["taken"] - 3.0) < 1e-6 and abs(R["funded"] - 9.0) < 1e-6, f"kâr önce: taken 3, funded 9 ({R['taken']}, {R['funded']})")

# --- 7) Bütçe düşüşü: iş parçacığından gelir, ayar değişince sıfırlanır ---
S = {"lev": {"real_budget": 30, "add_fold": 0}}
X = {"jobs": [], "log": [], "fcut_d": 8.39}
T._fcut_step(X, S)
chk(X["fcut"]["amt"] == 8.39 and T.fut_cut({"xfer": X}, S) == 8.39, f"düşüş kayda geçti {X.get('fcut')}")
X["fcut_d"] = 1.0
T._fcut_step(X, S)
chk(abs(T.fut_cut({"xfer": X}, S) - 9.39) < 1e-9, "birikir")
S2 = {"lev": {"real_budget": 20.61, "add_fold": 0}}
chk(T.fut_cut({"xfer": X}, S2) == 0.0, "ayar değişince geçersiz")
T._fcut_step(X, S2)
chk("fcut" not in X, "ayar değişince sıfırlandı")

# --- 8) Global → KASA / TR hazırlığı: Fon yetmezse İşlem'in boşu Fon'a alınır ---
reset()
g, X = G(fund=1.0, avail=5.0), {"jobs": []}
job = {"id": "k1", "dir": "g2k", "amt": 4.0, "src": "bos"}
chk(T._prepare(g, "g", 4.0, job, X, DESK) is True, "hazır")
chk(("USDT", 3.0, T.TRADING, T.FUNDING) in g.moves and abs(K._OUT["v"] - 3.0) < 1e-9, f"3 USDT İşlem → Fon {g.moves} {K._OUT['v']}")
reset()
g, X = G(fund=1.0, avail=1.0), {"jobs": []}
job = {"id": "k2", "dir": "g2k", "amt": 4.0, "src": "bos"}
chk(T._prepare(g, "g", 4.0, job, X, DESK) is False and "boşta 2.00" in job["msg"], f"yetmezse bekler, sebep yazılır: {job['msg']}")
reset()
g, X = G(fund=0.0, avail=5.0), {"jobs": []}
job = {"id": "k3", "dir": "g2k", "amt": 4.0, "src": "kar"}
chk(T._prepare(g, "g", 4.0, job, X, DESK) is False and not g.moves, "kâr süpürme yalnız fondaki kârı kullanır")

# Zincirleme aktarımın Global'e gelen parası (TR → Global → Simya) başka aktarıma gitmez
reset()
T.HOLD["v"] = 5.0
g, X = G(fund=5.0, avail=0.0), {"jobs": []}
try:
    A._g2m(g, g2m(5.0), X, N(), note, DESK)
    chk(False, "HOLD parası kullanılmamalı")
except RuntimeError as e:
    chk("boşta 0.00" in str(e), f"HOLD: {e}")
job = g2m(5.0, wait=True, via="tr")
A._g2m(g, job, X, N(), note, DESK)
chk(job["stage"] == "sent", f"zincirin kendi adımı HOLD parasını kullanır {job.get('msg')}")
reset()

# --- 9) Yüzde: Global → TR %50 / Hepsi tutarı gönderim anında canlı bakiyeden; Hepsi'de İşlem'in boşu da gider ---
sent = []
T._already = lambda ex, job, X: False
T._send = lambda ex, side, addr, dest, amt, job, X: (sent.append(round(amt, 2)), job.update(stage="sent"))
for pct, want in ((50, 8.0), (100, 16.0)):
    reset()
    g = G(fund=10.0, avail=6.0)
    T._clients = lambda: {"g": g, "tr": g}
    X = {"jobs": [{"id": f"p{pct}", "dir": "g2tr", "amt": 1.0, "pct": pct, "src": "bos", "stage": "new", "ts": int(time.time() * 1000)}],
         "log": [], "day_sum": 0}
    T._run_jobs(X, {"g": g, "tr": g}, {"daily_max": 10000}, DESK, N(), time.time())
    chk(sent and sent[-1] == want and X["jobs"][0]["amt"] == want, f"%{pct} = {want} {sent} {X['jobs'][0].get('msg')}")
chk(("USDT", 6.0, T.TRADING, T.FUNDING) in g.moves, f"Hepsi'de İşlem'in boşu Fon'a alındı {g.moves}")
# Global spot nakdini bırakması beklenirken (rel) tutar hesaplanmaz
reset()
g = G(fund=10.0)
X = {"jobs": [{"id": "r1", "dir": "g2tr", "amt": 1.0, "pct": 100, "rel": 1, "src": "bos", "stage": "new", "ts": int(time.time() * 1000)}],
     "log": [], "day_sum": 0}
n0 = len(sent)
T._run_jobs(X, {"g": g, "tr": g}, {"daily_max": 10000}, DESK, N(), time.time())
chk(len(sent) == n0 and not X["jobs"][0].get("pct_ok"), "Global spot beklenirken gönderilmez")
# TR → Global → Simya zinciri: TR adımı tutarı belirleyince Simya adımı aynı tutarı bekler
T._free_tr = lambda ex, state: 351.0
T._rate = lambda: 35.0
X = {"jobs": [{"id": "z1t", "dir": "tr2g", "amt": 1.0, "pct": 100, "next": "z1", "src": "bos", "stage": "new", "ts": int(time.time() * 1000)},
              {"id": "z1", "dir": "g2m", "amt": 1.0, "src": "bos", "stage": "new", "wait": True, "via": "tr", "ts": int(time.time() * 1000)}],
     "log": [], "day_sum": 0}
T._prepare = lambda *a, **k: True
T._run_jobs(X, {"g": g, "tr": g}, {"daily_max": 10000}, DESK, N(), time.time())
chk(X["jobs"][0]["amt"] == 9.94 and X["jobs"][1]["amt"] == 9.94, f"zincir tutarı {X['jobs'][0]['amt']} {X['jobs'][1]['amt']}")

# --- 10) Yüzde ---
chk(T.pct_of({"pct": 50}) == 50 and T.pct_of({"pct": 33}) == 0 and T.pct_of({}) == 0, "yalnız %25 / %50 / Hepsi")
chk(T.pct_amt(10.009, 100) == 10.0 and T.pct_amt(9.99, 25) == 2.49 and T.pct_amt(100, 50, cap=20) == 20, "yuvarlama ve sınır")

print("EKSİK", bad)
# 1.183.2: TR → Global → Simya zinciri: TR adımı bitmeden Simya adımı Global'deki başka parayı kullanmaz; TR adımı düşerse düşer
_g = G(fund=40.0)
_j = {"id": "g2m-z", "dir": "g2m", "amt": 10.0, "wait": 1, "via": "tr", "ts": int(time.time() * 1000) - 4 * 3600_000, "stage": "new"}
_X = {"jobs": [{"id": "tr-z", "dir": "tr2g", "next": "g2m-z", "stage": "sent"}, _j]}
chk(A._g2m_plan(_g, _j, _X, 0.01, 1.2, lambda *a: None) is None and _g.moves == [], "TR adımı sürerken Simya adımı bekler (4 saat geçse de)")
_X["jobs"][0]["stage"] = "failed"
try:
    A._g2m_plan(_g, _j, _X, 0.01, 1.2, lambda *a: None); chk(False, "TR adımı düşünce Simya adımı da düşmeli")
except RuntimeError:
    chk(_g.moves == [] and _g.orders == [], "TR adımı düşünce Simya adımı düştü, paraya dokunulmadı")
# 1.183.2: Simya → Global: sert kapanmada kayda geçmeden giden gönderim ağda bulunur, ikinci kez gönderilmez
_old = MG._rpc
def _rpc(m, p):
    if m == "getSignaturesForAddress":
        return [{"signature": "S1", "blockTime": int(time.time()), "err": None}, {"signature": "S0", "blockTime": int(time.time()), "err": None}]
    if m == "getTransaction":
        dst = "DEP" if p[0] == "S1" else "BASKA"
        return {"transaction": {"message": {"instructions": [{"program": "system", "parsed": {"type": "transfer", "info": {"source": "SimyaAdres", "destination": dst, "lamports": 50_000_000}}}]}}}
    return {}
MG._rpc = _rpc
chk(A._sent_before("SimyaAdres", "DEP", time.time() * 1000 - 60_000) == ("S1", 50_000_000), "önceki gönderim bulundu")
chk(A._sent_before("SimyaAdres", "DEP", time.time() * 1000 - 60_000, {"S1"}) is None, "başka işin gönderimi sayılmaz")
chk(A._sent_before("SimyaAdres", "DEP", time.time() * 1000 + 3600_000) is None, "işten önceki gönderim sayılmaz")
MG._rpc = _old
# 1.183.2: düşen / iptal edilen Global işinde İşlem'den Fon'a alınan USDT geri konur, Futures'a bildirim geri alınır
_g = G(fund=12.0, avail=0.0)
_j = {"id": "gb", "tpull": 7.0, "tnote": 7.0, "mv": {"t": 1}}
_X = {}
_n0 = K.OUT["v"] if hasattr(K, "OUT") and isinstance(getattr(K, "OUT"), dict) and "v" in K.OUT else None
back = T._g_take_back(_g, _j, _X)
chk(abs(back - 7.0) < 1e-9 and abs(_g.avail - 7.0) < 1e-9 and not _j.get("tpull") and not _j["mv"].get("t"), f"İşlem'e geri kondu {back} {_g.avail} {_j}")
# 1.183.2: KASA → Global → Simya: KASA yatırması görülmeden Global'deki başka paraya dokunulmaz
_g = G(fund=40.0)
_j = {"id": "g2m-k", "dir": "g2m", "amt": 10.0, "wait": 1, "via": "k", "ts": int(time.time() * 1000), "stage": "new"}
chk(A._g2m_plan(_g, _j, {"jobs": [_j]}, 0.01, 1.2, lambda *a: None) is None and _g.moves == [], "KASA parası gelmeden beklenir")
_j["ts"] -= 4 * 3600_000
try:
    A._g2m_plan(_g, _j, {"jobs": [_j]}, 0.01, 1.2, lambda *a: None); chk(False, "3 saatte gelmeyince düşmeli")
except RuntimeError:
    chk(_g.moves == [], "3 saatte gelmedi: düştü, paraya dokunulmadı")
_X = {"jobs": [dict(_j, ts=int(time.time() * 1000))], "log": []}
_st = {"money": {"gdeps": [{"key": "dep:1", "ccy": "USDT", "amt": 9.9, "ts": int(time.time() * 1000) + 1000, "ext": True}]}}
try:
    T._mpay_step(_X, _st, {}, {}, N(), time.time(), False)
except Exception:
    pass
chk(_X["jobs"][0].get("karr") == 9.9, f"KASA yatırması işe eşlendi {_X['jobs'][0]}")
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
