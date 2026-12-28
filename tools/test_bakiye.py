"""1.208.5: borsadan / zincirden eksik gelen bakiye hiçbir masada "satılmış / çekilmiş" sayılmaz.  python3 tools/test_bakiye.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bot import okx, gspot as G, live as L, run, meme_gercek as M
F = []
def chk(c, n):
    print("ok  " if c else "HATA", n)
    if not c: F.append(n)
def ret(f):
    try: f(); return False
    except RuntimeError: return True
r_ = lambda tot, *rows: [{"totalEq": str(tot), "details": [{"ccy": c, "eqUsd": str(u), "cashBal": str(q), "availBal": str(q)} for c, u, q in rows]}]

# ortak süzgeç
chk(ret(lambda: okx.acct_rows([])) and ret(lambda: okx.acct_rows([{}])), "boş yanıt hata olur")
chk(ret(lambda: okx.acct_rows(r_(100, ("USDT", 10, 10)))) and ret(lambda: okx.acct_rows(r_(100))), "toplamı tutmayan liste eksik sayılır")
chk(len(okx.acct_rows(r_(100, ("USDT", 60, 60), ("BTC", 38, .001)))) == 2 and okx.acct_rows(r_(0)) == [], "tam liste ve gerçekten boş hesap geçer")
chk(len(okx.acct_rows([{"details": [{"ccy": "USDT", "cashBal": "5"}]}])) == 1, "toplam gelmezse eski davranış")

# Spot (OKX TR): boş yanıt pozisyonu silmez
class Api:
    def __init__(s, y): s.y = y
    def _req(s, *a, **k): return s.y
    def pending_algo_ids(s): return set()
chk(L.spot_snapshot(Api([]), [], "*")["have"] is None and L.spot_snapshot(Api(r_(100)), [], "*")["have"] is None, "Spot: eksik listede karşılaştırma yapılmaz")
chk(L.spot_snapshot(Api(r_(100, ("BTC", 99, 1))), [], "*")["have"] == {"BTC": 1.0}, "Spot: tam listede yapılır")
S = {"okx": {"ok": True, "try": 0, "cash_tl": 0, "ts": time.time() * 1000, "eksik": True}}
P = {"armed": True, "cash": 500.0, "trades": [], "over_ts": time.time() * 1000 - 100_000}
run.sync_cash(S, P); chk(P["cash"] == 500.0, "Spot: eksik listeyle nakit düşürülmez")
S["okx"].pop("eksik"); run.sync_cash(S, P); chk(P["cash"] == 0.0, "Spot: gerçek eksik yine düzeltilir")

# Global: satış ve eşleştirme gerçek iş parçacığıyla
class Ex:
    def __init__(s): s.yan, s.n = [], 0
    def req(s, m, p, b=None):
        if "account/balance" in p:
            s.n += 1; return s.yan[min(s.n - 1, len(s.yan) - 1)]
        return []
    def funding(s, c): return 0.0
ex = Ex(); G._ex = lambda: ex; G.time.sleep = lambda *_: None
import threading
threading.Thread(target=G._work, daemon=True).start()
gercek = __import__("threading").Event()
def is_(job, yan):
    ex.yan, ex.n = yan, 0; G._RES.clear(); G._Q.put(job)
    for _ in range(400):
        gercek.wait(.01)
        if G._RES: return G._RES.pop()
G._INST["BTC-USDT"] = (0.0001, 0.0001)
tam, eks = r_(100, ("USDT", 50, 50), ("BTC", 50, 1)), r_(100, ("USDT", 60, 60))
j = {"act": "recon", "inst": "RECON-USDT", "insts": ["BTC-USDT"], "usdt": 50, "guards": {}, "known": []}
x = is_(dict(j), [eks, tam]); chk(x["ok"] and x["bal"].get("BTC") == 1.0 and ex.n == 2, "Global: coin listede yoksa yeniden okunur")
x = is_(dict(j), [r_(100)]); chk(not x["ok"], "Global: hep eksikse eşleştirme yapılmaz")
x = is_(dict(j), [eks]); chk(x["ok"] and "BTC" not in x["bal"], "Global: üç okumada da yoksa gerçek kabul edilir")
sat = {"act": "sell", "inst": "BTC-USDT", "lots": [{"qty": 1}], "cl": "x", "guard": None}
x = is_(dict(sat), [r_(100)]); chk(not x["ok"] and not x.get("dust"), "Global: satışta coin görünmezse kayıt silinmez, yeniden denenir")

# toplamın küçük bir parçası eksik gelirse (liste "tam" görünür) coin tek başına da sorulur
kucuk, tek = r_(100, ("USDT", 90, 90)), [{"totalEq": "100", "details": [{"ccy": "BTC", "cashBal": "0.1", "availBal": "0.1"}]}]
x = is_(dict(j), [kucuk, kucuk, kucuk, tek]); chk(x["ok"] and x["bal"].get("BTC") == 0.1, "Global: küçük coin eksik gelse de bulunur (Eşleştir düğmesi dahil)")
class Api2(Api):
    def _req(s, m, p, *a): return tek if "ccy=" in p else kucuk
chk(L.spot_snapshot(Api2(0), [], "*", ["BTC"])["have"].get("BTC") == 0.1, "Spot: küçük coin eksik gelse de bulunur")
class Api3(Api):
    def _req(s, m, p, *a): return [] if "ccy=" in p else kucuk
chk(L.spot_snapshot(Api3(0), [], "*", ["BTC"])["have"] is None, "Spot: ikinci soru boş dönerse karar verilmez")

class Api4(Api):
    def _req(s, m, p, *a):
        if "ccy=" in p: raise OSError("zaman aşımı")
        return kucuk
chk(L.spot_snapshot(Api4(0), [], "*", ["BTC"])["have"] is None, "Spot: ikinci soru yanıtsız kalırsa karar verilmez")
# Fon hesabı: para varken gelen tek boş yanıt 0 sayılmaz; gerçekten biterse sayılır
from bot import transfer as TR, money as MN
TR.time.sleep = lambda *_: None
yan = []; TR.Ex.req = lambda s, *a, **k: yan.pop(0)
e = TR.Ex("https://b", "OKXG"); yan[:] = [[{"bal": "30", "frozenBal": "0"}], [], [{"bal": "30", "frozenBal": "0"}], [], [], []]
chk([e.funding("USDT") for _ in range(4)] == [30.0, 30.0, 0.0, 0.0] and not yan, "Fon: boş yanıt bir kez doğrulanır, bitmiş hesap yeniden sorulmaz")
TR._FON.clear(); yan[:] = [[], [{"bal": "30", "frozenBal": "0"}]]
chk(e.funding("USDT") == 30.0, "Fon: yeniden başlayınca ilk boş yanıt da doğrulanır")
class TL:
    def __init__(s, r): s.r = r
    def _req(s, *a): return s.r.pop(0)
    def available(s, c): return 0.0
MN.time.sleep = lambda *_: None; a = TL([[{"bal": "5000"}], [], [{"bal": "5000"}]])
chk(MN.balances(a)[0] == 5000 and MN.balances(a)[0] == 5000, "OKX TR: boş yanıt para çekildi bildirimi üretmez")

# Simya: SOL ve token
A, zin = "CUZDAN", {"post": 5_000_000_000, "tok": "7", "hata": False}
def rpc(m, p):
    if zin["hata"]: raise RuntimeError("rpc")
    if m == "getSignaturesForAddress": return [{"signature": "s"}]
    if m == "getTransaction": return {"transaction": {"message": {"accountKeys": [{"pubkey": A}]}}, "meta": {"postBalances": [zin["post"]]}}
    if m == "getTokenAccountsByOwner": return {"value": [{"account": {"data": {"parsed": {"info": {"tokenAmount": {"amount": zin["tok"]}}}}}}] if zin["tok"] else []}
M._rpc = rpc; M._sol = lambda a: 0.0
chk(M._sol_ok(A, 5.0) == 5.0, "Simya: zincir dolu derken 0 okunan bakiye kullanılmaz (fren satmaz)")
zin["post"] = 0; chk(M._sol_ok(A, 5.0) == 0.0, "Simya: gerçekten boşaltılan cüzdan kabul edilir")
zin["hata"] = True; chk(M._sol_ok(A, 5.0) == 5.0 and M._still(A, "T"), "Simya: zincir okunamazsa önceki bakiye sürer")
zin["hata"] = False; M._sol = lambda a: 3.0; chk(M._sol_ok(A, 5.0) == 3.0 and M._still(A, "T"), "Simya: olağan okuma, duran token")
zin["tok"] = ""; chk(not M._still(A, "T"), "Simya: gerçekten giden token kayıttan çıkabilir")
# elle alınan tokenin zarar kesi SOL okunamazken de çalışır, fren yanlış satmaz
zin["hata"] = True; M._sol = lambda a: 0.0; M._solpx = lambda: 100.0; M._jup_prices = lambda m: {"T": 1.0}; satis = []
M._holdings = lambda a: {"T": {"raw": 10, "dec": 0, "ui": 10.0}}; M._sell = lambda k, R, m, why, c, f=1.0: satis.append(why) or R["pos"].pop(m)
r = M._new({}); r.update(addr=A, sol=1.0, solpx=100.0, start=120.0, base1=1, log=[], trades=[])
r["pos"]["T"] = {"sym": "T", "ts": 1, "cost": 20.0, "raw": 10, "ui": 10.0, "val": 20.0, "px": 2.0, "hand": True}
M._sync(r, {"real": True, "sl_pct": 25, "max_loss": 50, "max_pos": 5}, {"T": 1.0}, set(), b"k")
chk(len(satis) == 1 and "zarar kes" in satis[0] and not r["dead"], f"Simya: bakiye okunamazken zarar kes çalışır, fren çalışmaz {satis}")
# Global: satışı denenen eksik coin 5 dk sayacını sıfırlamaz
R = {"positions": {"BTC-USDT": {"lots": [{"qty": 1, "cost": 50}]}}, "pending": {"BTC-USDT": 1}, "phys": 0.0, "cash": 0.0, "short_ts": 1000, "start": 50.0, "eq": 50.0, "log": [], "trades": []}
G._recon_apply(R, {"ok": True, "bal": {"USDT": 0.0}, "fund": 0.0}, 2000)
chk(R.get("short_ts") == 1000, "Global: satış denenirken eksik sayacı sürer")
R["pending"] = {}; G._recon_apply(R, {"ok": True, "bal": {"USDT": 0.0}, "fund": 0.0}, 400_000)
chk("BTC-USDT" not in R["positions"], "Global: 5 dk sonra gerçekten olmayan coin kayıttan çıkar")
chk(ret(lambda: okx.acct_rows([{"totalEq": "", "details": []}])), "ne satır ne toplam gelirse eksik sayılır")
print("\nHATA:" if F else "\nHepsi geçti", F or "")
sys.exit(bool(F))
