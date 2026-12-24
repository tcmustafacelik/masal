"""1.194.1 "boşta" OKX'ten: pozisyondaki para hiçbir aktarımda boş sayılmaz, "Hepsi" OKX'in izin verdiği tutarın biraz altında
alım yapar, reddedilirse bir kez azıyla denenir, para ve Futures kaydı eksiksiz geri alınır, aynı emir iki kez verilmez.
Çalıştır: python3 tools/test_bosta.py   (ağ yok: borsa sahte)"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bot.gspot as gs
from bot import kaldirac_gercek as K
from bot import meme_aktar as A
from bot import meme_gercek as MG
from bot import transfer as T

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
A._g_sol_chain = lambda g: ("SOL-Solana", 0.001, 0.01, True, True)
MG._W["R"] = {"addr": "SimyaAdres"}
DESK = {"levr": {"on": True}}
LOW = ("1: All operations failed Order failed. Your available USDT balance is insufficient, and your available margin "
       "(in USD) is too low for borrowing.")
note = lambda X, t: X.setdefault("log", []).append(t)


class G:
    """Sahte OKX Global. avail: availBal · lock: availBal'da görünen ama pozisyonun tuttuğu tutar · fee: borsanın aradığı pay
    lag: Fon → İşlem aktarımının alımda görünmesi için gereken sorgu sayısı · refuse: ilk n emri "bakiye yetersiz" der"""

    def __init__(self, fund=0.0, avail=0.0, lock=0.0, fee=0.001, lag=0, refuse=0, ask=True, neterr=0, dup=False):
        self.f, self.avail, self.lock, self.fee = {"USDT": fund, "SOL": 0.0}, avail, lock, fee
        self.lag, self.pend, self.refuse, self.ask, self.neterr, self.dup = lag, 0.0, refuse, ask, neterr, dup
        self.book, self.tries, self.asked, self.wd, self.ok = {}, [], 0, [], True

    def total(self):
        return round(self.f["USDT"] + self.avail + self.pend, 6)

    def funding(self, ccy, total=False):
        return self.f.get(ccy, 0.0)

    def trading(self, ccy):
        return self.avail if ccy == "USDT" else 0.0

    def move(self, ccy, amt, frm, to, cid=None):
        if ccy == "SOL":
            self.f["SOL"] += amt
        elif frm == T.FUNDING:
            self.f["USDT"] -= amt
            if self.lag:
                self.pend += amt
            else:
                self.avail += amt
        else:
            self.avail, self.pend = self.avail + self.pend, 0.0
            if amt > self.avail - self.lock + 1e-9:
                raise RuntimeError("58350: Insufficient balance")
            self.avail -= amt
            self.f["USDT"] += amt

    def moved(self, cid):
        return None

    def chain(self):
        return "USDT-Arbitrum One", 0.0, 1.0

    def market(self, inst, side, sz, quote=False, cl=None):
        self.tries.append((float(sz), cl))
        if cl in self.book:
            raise RuntimeError("1: All operations failed Duplicated client order ID")
        if self.refuse > 0:
            self.refuse -= 1
            if self.dup:
                self._fill(sz, cl)
            raise RuntimeError(LOW)
        if float(sz) * (1 + self.fee) > self.avail - self.lock + 1e-9:
            raise RuntimeError(LOW)
        self._fill(sz, cl)
        if self.neterr:
            self.neterr -= 1
            raise OSError("bağlantı koptu")
        return self.book[cl]

    def _fill(self, sz, cl):
        self.avail -= float(sz)
        self.book[cl] = {"ordId": "o" + str(len(self.book)), "usd": float(sz)}

    def find_order(self, inst, cl):
        return self.book.get(cl)

    def req(self, method, path, body=None):
        if "max-avail-size" in path:
            if not self.ask:
                raise RuntimeError("50030: No permission")
            self.asked += 1
            if self.pend and self.asked > self.lag:
                self.avail, self.pend = self.avail + self.pend, 0.0
            return [{"instId": "SOL-USDT", "availBuy": str(max(0.0, self.avail - self.lock)), "availSell": "0"}]
        if "max-withdrawal" in path:
            if not self.ask:
                raise OSError("zaman aşımı")
            return [{"ccy": "USDT", "maxWd": str(max(0.0, self.avail - self.lock))}]
        if "withdrawal-history" in path:
            return []
        if path.startswith("/api/v5/trade/order"):
            o = next(o for o in self.book.values() if o["ordId"] in path)
            return [{"accFillSz": str(o["usd"] / 100), "state": "filled"}]
        if method == "POST" and "withdrawal" in path:
            self.wd.append(body)
            return [{"wdId": "w1"}]
        return []


def reset(phys=0.0):
    gs.PHYS.update(v=phys, busy=False, n=0, adj=0.0)
    gs.FUNDRES["v"] = T.MRES["v"] = T.HOLD["v"] = K._OUT["v"] = 0.0


def go(g, amt=1.0, X=None, job=None, **k):
    """İşi botun kendi döngüsüyle (_run_jobs) yürütür."""
    X = X or {"jobs": [], "log": [], "day_sum": 0}
    job = job or {"id": "x" + str(time.time()), "dir": "g2m", "amt": amt, "src": "bos", "stage": "new", "ts": int(time.time() * 1000), **k}
    if job not in X["jobs"]:
        X["jobs"].append(job)
    T._run_jobs(X, {"g": g, "tr": g}, {"daily_max": 10000}, DESK, N(), time.time())
    return job, X


clean = lambda job, X: abs(K._OUT["v"]) < 1e-9 and abs(X.get("fcut_d", 0)) < 1e-9 and not job.get("tpull") and not job.get("moved")

# 1) Ekrandaki üç hata: borsa son kuruşa izin vermiyor → "Hepsi" artık geçer (para İşlem'de / Fon'da / ikisinde)
for tot in (15.92, 17.84, 22.79):
    for fund in (0.0, 1.92, tot):
        reset()
        g = G(fund=fund, avail=tot - fund)
        job, X = go(g, pct=100)
        chk(job["stage"] == "sent" and len(g.tries) == 1 and tot * 0.99 < g.tries[0][0] < tot, f"Hepsi {tot} fon {fund}: {job} {g.tries}")
        chk(job["amt"] == g.tries[0][0], f"işin tutarı = alınan {job['amt']} {g.tries}")
        chk(abs(K._OUT["v"] - (job.get("tpull") or 0)) < 1e-9 and (job.get("tpull") or 0) <= tot - fund + 1e-9, f"Futures'a yalnız kullanılan bildirildi {job}")

# 2) Pozisyonun tuttuğu para availBal'da görünse de boşta sayılmaz (ekran ve aktarım aynı tutar)
reset()
g = G(fund=2.0, avail=20.0, lock=8.0)
chk(abs(T.g_trade_free(g) - 12.0) < 1e-9, f"boşta 12 (8'i pozisyonda) {T.g_trade_free(g)}")
job, X = go(g, pct=100)
chk(job["stage"] == "sent" and 13.8 < job["amt"] < 14.0, f"Hepsi = Fon 2 + boş 12 {job}")
reset(phys=3.0)
chk(abs(T.g_trade_free(G(avail=20.0, lock=8.0)) - 9.0) < 1e-9, "Global spot'un nakdi de düşülür")
gs.PHYS["busy"] = True
chk(T.g_trade_free(G(avail=20.0)) == 0.0, "Global spot emri sürerken 0")
reset()
g = G(avail=5.0, lock=9.0)
chk(T.g_trade_free(g) == 0.0, "eksiye düşmez")
job, X = go(g, pct=100)
chk(job["stage"] == "failed" and not g.tries and clean(job, X), f"boş para yoksa emir yok {job}")

# 3) Ekran: _balances aynı tutarı yazar
reset()


class GB(G):
    def req(self, method, path, body=None):
        if "asset-valuation" in path:
            return [{"totalBal": "14.15"}]
        if "asset/balances" in path:
            return [{"bal": "1", "frozenBal": "0"}]
        if "account/balance" in path:
            return [{"details": [{"ccy": "USDT", "eq": "25", "availBal": str(self.avail)}]}]
        return super().req(method, path, body)


T._rate = lambda: 40.0
T._uid = lambda c: "1"
T.kasa_balance = lambda: {}
gb = GB(avail=20.0, lock=8.456)
T._balances({"g": gb, "tr": type("E", (), {"ok": False})()}, {}, 0.0)
chk(T._BAL["out"].get("g_tfree") == 11.54, f"ekranda boşta 11,54 {T._BAL['out'].get('g_tfree')}")

# 4) Fon'dan taşınan para alımda geç görünürse beklenir; hiç görünmezse emir verilmez, her şey geri alınır
reset()
g = G(fund=10.0, avail=5.0, lag=3)
job, X = go(g, pct=100)
chk(job["stage"] == "sent" and len(g.tries) == 1 and job["amt"] > 14.8, f"aktarım beklenir {job} {g.tries}")
reset()
g = G(fund=10.0, avail=5.0, lag=99)
job, X = go(g, pct=100)
chk(job["stage"] == "failed" and not g.tries and g.f["USDT"] == 10.0 and g.total() == 15.0 and clean(job, X), f"görünmezse geri {job} {g.f}")

# 5) Borsa yine de reddederse: bir kez, %2 azıyla, aynı kimlikle
reset()
g = G(fund=4.0, avail=8.0, refuse=1)
job, X = go(g, pct=100)
chk(job["stage"] == "sent" and len(g.tries) == 2 and g.tries[1][0] < g.tries[0][0] and g.tries[0][1] == g.tries[1][1], f"ikinci deneme {g.tries}")
chk(job["amt"] == g.tries[1][0] and len(g.book) == 1 and abs(K._OUT["v"] - job["tpull"]) < 1e-9, f"kayıt gerçek tutar {job}")
reset()
g = G(fund=4.0, avail=8.0, refuse=9)
job, X = go(g, pct=100)
chk(job["stage"] == "failed" and len(g.tries) == 2 and g.f["USDT"] == 4.0 and g.avail == 8.0 and clean(job, X), f"iki ret: para ve kayıt geri {job} {g.tries}")

# 6) İlk emir aslında işlenmişse ikinci emir oluşmaz, bulunan emirle sürer
reset()
g = G(avail=12.0, refuse=1, dup=True)
job, X = go(g, pct=100)
chk(job["stage"] == "sent" and len(g.book) == 1, f"tek emir {job} {g.book}")
# yanıt kaybolursa: sonraki turda kimlikle bulunur, yeniden verilmez
reset()
g = G(avail=12.0, neterr=1)
job, X = go(g, pct=100)
chk(job["stage"] == "new" and len(g.tries) == 1, f"yanıt yok: bekler {job}")
go(g, X=X, job=job)
chk(job["stage"] == "sent" and len(g.tries) == 1 and len(g.book) == 1, f"kimlikle bulundu {job} {g.tries}")

# 7) Sınır sorulamazsa eski hesap (availBal) + pay + ikinci deneme çalışır
reset()
g = G(avail=12.0, ask=False)
job, X = go(g, pct=100)
chk(job["stage"] == "sent", f"sorulamadı ama gitti {job}")

# 8) Elle tutar: boş para yetiyorsa aynen gider; pozisyondaki para istenirse emir verilmez
reset()
g = G(avail=22.79)
job, X = go(g, 11.39)
chk(job["stage"] == "sent" and job["amt"] == 11.39, f"elle 11,39 aynen {job}")
reset()
g = G(avail=20.0, lock=8.0)
job, X = go(g, 15.0)
chk(job["stage"] == "failed" and not g.tries and clean(job, X), f"pozisyondaki para istenemez {job}")

# 9) Global → OKX TR / KASA "Hepsi": yalnız çıkarılabilir tutar taşınır; arada azalırsa yeniden hesaplanır
sent = []
T._already = lambda ex, job, X: False
T._send = lambda ex, side, addr, dest, amt, job, X: (sent.append(round(amt, 2)), job.update(stage="sent"))
for d in ("g2tr", "g2k"):
    reset()
    g = G(fund=3.0, avail=20.0, lock=8.0)
    job, X = go(g, dir=d, pct=100)
    chk(job["stage"] == "sent" and sent[-1] == 15.0 and g.avail == 8.0, f"{d} Hepsi 15 {job} {sent}")
reset()
g = G(fund=0.0, avail=12.0)
real, n = T._prepare, []
def drop(*a, **k):
    if not n:
        n.append(1)
        g.lock = 0.5  # fiyat oynadı, OKX izin verdiği tutarı düşürdü
    return real(*a, **k)
T._prepare = drop
job, X = go(g, dir="g2tr", pct=100)
chk(job["stage"] == "new" and not g.f["USDT"], f"ilk tur bekler, para taşınmaz {job}")
go(g, X=X, job=job)
chk(job["stage"] == "sent" and sent[-1] == 11.5, f"ikinci tur 11,50 {job} {sent}")
T._prepare = real

# 10) Simya payı işi: yalnız fondaki parası; en az çekim eşiğinde pay yüzünden takılmaz
reset()
g = G(fund=1.17, avail=0.0)
job, X = go(g, 1.17, src="pay")
chk(job["stage"] == "sent", f"pay işi eşikte {job}")

print("EKSİK", bad)
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
