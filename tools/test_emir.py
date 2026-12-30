"""1.184.0 emir güvenliği: yanıtı kaybolan emir ikinci kez verilmez (Spot, Global, Futures) ve "Hepsini durdur" anahtarı
bütün masalarda yeni girişi keser. Ağ yok, gerçek emir yok; sahte borsa.  Çalıştır: python3 tools/test_emir.py"""
import io, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
for k in ("OKX", "OKXG"):
    for s in ("_API_KEY", "_API_SECRET", "_API_PASSPHRASE"):
        os.environ[k + s] = "test"
from bot import engine, gspot, kaldirac, kaldirac_gercek as F, live, meme_gercek, port, run, settings, transfer

time.sleep = lambda s: None
ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


class Borsa:
    """Emri alır ama yanıtı kaybettirir; emir `late` sorgudan sonra listede görünür (99: hiç ulaşmamış)."""
    def __init__(self, late=0):
        self.late, self.sent, self.asked = late, [], 0

    def req(self, method, path, body=None):
        if method == "POST":
            self.sent.append(body)
            raise OSError("bağlantı koptu")
        self.asked += 1
        if self.asked <= self.late:
            raise RuntimeError("OKX 51603: Order does not exist")
        return [{"ordId": "7", "state": "filled", "accFillSz": "2", "avgPx": "10", "fee": "0", "feeCcy": "USDT"}]


# 1) Spot (OKX TR)
def spot(late):
    a = live.OkxPrivate()
    b = Borsa(late)
    a._req = b.req
    try:
        return b, a.market("SOL-TRY", "buy", "100", quote=True)
    except Exception as e:
        return b, e


b, r = spot(0)
chk(isinstance(r, dict) and len(b.sent) == 1, f"Spot: yanıtı kaybolan emir bulunur {r!r}")
b, r = spot(1)
chk(isinstance(r, dict) and len(b.sent) == 1, f"Spot: borsa emri geç listelerse 'verilmedi' sayılmaz {r!r}")
b, r = spot(99)
chk(isinstance(r, OSError) and not isinstance(r, live.OrderUnsure) and len(b.sent) == 1, f"Spot: hiç ulaşmayan emir verilmemiş sayılır {r!r}")
chk(b.sent[0].get("clOrdId"), "Spot: emrin kimliği var")


# 2) Global spot
def glob(late):
    x = transfer.Ex("https://test", "OKXG")
    b = Borsa(late)
    x.req = b.req
    try:
        return b, gspot._place(x, "SOL-USDT", "buy", "20", "mg1", True)
    except Exception as e:
        return b, e


b, r = glob(0)
chk(isinstance(r, tuple) and r[1] == 2 and len(b.sent) == 1, f"Global: yanıtı kaybolan emir bulunur {r!r}")
b, r = glob(1)
chk(isinstance(r, tuple) and len(b.sent) == 1, f"Global: borsa emri geç listelerse 'verilmedi' sayılmaz {r!r}")
b, r = glob(99)
chk(isinstance(r, RuntimeError) and len(b.sent) == 1, f"Global: hiç ulaşmayan emir verilmemiş sayılır {r!r}")

# 3) "borsa meşgul" sonrası yeniden denemede "bu kimlik zaten var": ilk istek işlenmiş demektir, ret değildir
ANS = []


class Yanit(io.BytesIO):
    pass


_uo, _pace = transfer.urllib.request.urlopen, transfer._pace
transfer.urllib.request.urlopen = lambda *a, **k: Yanit(json.dumps(ANS.pop(0)).encode())
transfer._pace = lambda *a: None
dup = {"code": "1", "msg": "All operations failed", "data": [{"sCode": "51016", "sMsg": "Client order ID already exists"}]}
x = transfer.Ex("https://test", "OKXG")
ANS[:] = [{"code": "50001", "msg": "unavailable"}, dup]
try:
    x.market("SOL-USDT", "buy", "20", True, "mg2")
    e = None
except Exception as e_:
    e = e_
chk(e is not None and not gspot._rejected(e) and not F._rejected(e), f"yeniden denemede yinelenen kimlik ret sayılmaz {e!r}")
ANS[:] = [dup]
try:
    x.market("SOL-USDT", "buy", "20", True, "mg2")
    e = None
except Exception as e_:
    e = e_
chk(isinstance(e, RuntimeError), "ilk denemede gelen ret, ret olarak kalır")
transfer.urllib.request.urlopen, transfer._pace = _uo, _pace


# 4) Futures: yanıtı kaybolan açma emri beklemede kalır, aynı coine ikinci emir verilmez, sonra borsadan alınır
class Masa:
    def __init__(self):
        self.n = 0

    def specs(self):
        return {"SOL-USDT-SWAP": {"lotSz": 0.01, "minSz": 0.01, "tickSz": 0.01, "ctVal": 1, "lever": 50}}

    def lever(self, *a):
        pass

    def open(self, *a, **k):
        self.n += 1
        raise OSError("bağlantı koptu")

    def find(self, c, cl):
        return {"state": "filled", "accFillSz": "0.5", "avgPx": "100"}


F.entry_block = lambda c, s: None
cfg = {**kaldirac.DEFAULT, **F.DEFAULT, "real": True, "real_lev": 3, "max_pos": 3, "_held": ["SOL"]}
R = F._new(cfg)
R.update(eq=300.0, avail=300.0, funded=300.0)
ev = ("open", "SOL", 1, 100.0, 5.0, 20.0, "deneme")
M = Masa()
F._open(M, R, cfg, ev)
F._open(M, R, cfg, ev)
chk(M.n == 1 and "SOL" in R["opening"], f"Futures: sonucu belirsizken ikinci emir verilmez (gönderilen {M.n})")
F._opening(M, R, cfg, {"SOL": {}})
chk("SOL" in R["pos"] and not R["opening"], "Futures: dolmuş emir borsadan bulunup masaya alınır")

# 5) Hepsini durdur
chk(settings.DEFAULTS.get("stop_all") is False, "varsayılan: durdurma kapalı")
risk = {"risk": {"port_day_pct": 8, "port_week_pct": 15}}
st = {"xfer": {"usdtry": 40}, "gspotr": {"eq": 100, "start": 100}, "levr": {"eq": 100, "funded": 100}}
P = port.tick(st, {**risk, "stop_all": True})
chk(P["hold"] is True and port.stopped(st) and "durduruldu" in P["why"], f"durdurma bütün masaların freninde görünür {P.get('why')}")
_eq = port.equity
port.equity = lambda s: 1 / 0
st2 = {}
try:
    port.tick(st2, {**risk, "stop_all": True})
except ZeroDivisionError:
    pass
chk(port.hold(st2) and port.stopped(st2), "bakiye hesabı hata verse de durdurma geçerli")
port.equity = _eq
R = F._new(cfg)
R.update(eq=300.0, avail=300.0, funded=300.0)
M = Masa()
F._open(M, R, {**cfg, "port_hold": port.hold(st), "port_why": port.why(st)}, ev)
chk(M.n == 0, "Futures / Hisse: durdurulunca açma emri gitmez")
R["pos"]["SOL"] = {"side": 1, "lev": 3, "entry": 100, "stop": 90, "tp": 130, "now": 100, "margin": 10, "contracts": 1, "qty": 1}
F._add(M, R, {**cfg, "port_stop": True}, "SOL")
chk(M.n == 0 and any("durduruldu" in str(l) for l in R["log"]), "Futures: durdurulunca elle ekleme de yapılmaz")
G = {"gspotr": gspot.new_state(100.0), "port": st["port"]}
Sg = json.loads(json.dumps(settings.DEFAULTS))
Sg["gspot"].update(real=True, on=True, yen=False)
gspot.manual_buy(G, Sg, "SOL-USDT")
chk("durduruldu" in json.dumps(G["gspotr"]["log"], ensure_ascii=False), f"Global: durdurulunca elle alım yapılmaz {G['gspotr']['log']}")
sw = []
meme_gercek._swap = lambda *a: sw.append(1) or {}
MR = {"dead": "", "pos": {}, "sol": 5.0, "solpx": 100.0, "log": [], "addr": "x"}
meme_gercek._buy(None, MR, ("buy", "m1", "TOK", "deneme"), {"_state": st, "max_pos": 5, "size_pct": 10, "max_slip": 3})
chk(not sw, "Simya: durdurulunca alım gönderilmez")
L = engine.new_state("grid", 1000.0)
chk(engine.Portfolio(L)._can_open(), "Spot: olağan durumda alım kapısı açık")
L["port_hold"] = True
chk(not engine.Portfolio(L)._can_open(), "Spot: durdurulunca alım kapısı kapalı")
L.update(log=[], port_stop=True, watch={"items": [{"i": "SOL-TRY", "t": 200.0}]}, last_prices={"SOL-TRY": 100.0})
run.okx.prices_tl = lambda: {"SOL-TRY": 100.0}
PF, al = engine.Portfolio(L), []
PF._note, PF.log = lambda *a: None, []
PF._buy = lambda *a: al.append(a) or True
run.buy_selected(PF, {"buy": [{"id": "a1", "ts": time.time() * 1000, "inst": "SOL-TRY", "amt": 100}]})
chk(not al, "Spot: durdurulunca elle alım yapılmaz")
L["port_stop"] = False
run.buy_selected(PF, {"buy": [{"id": "a2", "ts": time.time() * 1000, "inst": "SOL-TRY", "amt": 100}]})
chk(len(al) == 1, "Spot: devam edince elle alım çalışır")
P = port.tick(st, {**risk, "stop_all": False})
chk(P["hold"] is False and not port.stopped(st), "Devam et: masalar kaldığı yerden açılır")

print(*("KALDI  " + n for n in bad), sep="\n")
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
