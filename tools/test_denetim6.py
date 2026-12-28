"""1.206.0: 28 Ara 2026 bağımsız denetim bulguları (aktarım + Simya defteri). Ağ yok. Çalıştır: python3 tools/test_denetim6.py"""
import contextlib, copy, io, json, os, re, subprocess, sys, time, urllib.request
R0 = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, R0)
from bot import meme_aktar as A
from bot import meme_gercek as G
from bot import pnl
from bot import transfer as T

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


class N:
    def __init__(self): self.a = []
    def add(self, *a, **k): self.a.append(a)


H = 3600_000
now = lambda: int(time.time() * 1000)


# 1) Simya → Global: borsa parayı listeler ama açmaz
class Gx:
    def __init__(self, dep, lock): self.dep, self.lock, self.lk = dep, lock, 0
    def req(self, m, p, b=None):
        if "get-locked" in p:
            self.lk += 1
            return self.lock
        return self.dep


def m2g(yas, dep, lock):
    j = {"id": "a", "dir": "m2g", "amt": 7.0, "stage": "sent", "txId": "T", "sol": 0.05, "sent_ts": now() - int(yas * H)}
    n, X, g = N(), {"jobs": []}, Gx(dep, lock)
    err = None
    try:
        for _ in range(3):
            A._m2g(g, j, X, n, lambda *a: None)
    except RuntimeError as e:
        err = str(e)
    return j, n, g, err


G._W.update(key='k', R={'addr': 'a'})
D17, LK = [{"txId": "T", "state": "17", "amt": "0.05"}], [{"txId": "T", "ccy": "SOL", "amt": "0.05", "ts": str(now())}]
j, n, g, e = m2g(5, D17, LK)
chk(e is None and "gönderici bilgisi istiyor" in j["msg"] and len(n.a) == 1, f"listede kilitli: tek bildirim, iş sürer {e} {j['msg'][:60]} {len(n.a)}")
j, n, g, e = m2g(5, D17, [])
chk(e is None and "onayı bekleniyor" in j["msg"] and not n.a, f"listede, kilit yok: bekler {e} {j['msg']}")
j, n, g, e = m2g(73, D17, LK)
chk(e and "72 saattir" in e and "ulaşmadı" in e, f"72 saat: açık söz; iş kapanır (_run_jobs bu sözü arar) {e}")
j, n, g, e = m2g(5, [], [])
chk(e and "3 saattir" in e, f"hiç görünmeyen para eskisi gibi 3 saatte {e}")
j, n, g, e = m2g(1, [], [{"txId": "BASKA", "ccy": "SOL", "amt": "0.05", "ts": str(now())}])
chk(e is None and not n.a, "başka işlemin kilidi bu işe yazılmaz")
# 2) para birimi / işlem kodu
J = {"id": "x", "sent_ts": now() - H}
row = {"txId": "", "ccy": "SOL", "amt": "5", "ts": str(now())}
chk(not T.locked(Gx([], [row]), dict(J), 5.0) and T.locked(Gx([], [{**row, "ccy": "USDT"}]), dict(J), 5.0), "SOL kilidi USDT sayılmaz")


# 3) "meşgul" → yinelenen kimlik: ret sayılmaz
class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): pass


def http(cevap):
    c = list(cevap)
    urllib.request.urlopen = lambda *a, **k: Resp(json.dumps(c.pop(0)).encode())


T.time.sleep, _sl = (lambda s: None), time.sleep
ex = T.Ex("https://yok", "TEST")
W = "/api/v5/asset/withdrawal"
for cv, tur, ad in (([{"code": "50001", "msg": "busy"}, {"code": "58999", "msg": "Duplicate clientId"}], OSError, "meşgul + yinelenen"),
                    ([{"code": "58999", "msg": "Duplicate clientId"}], OSError, "ilk istekte yinelenen"),
                    ([{"code": "50001", "msg": "busy"}, {"code": "58350", "msg": "Insufficient balance"}], RuntimeError, "meşgul + bakiye")):
    http(cv)
    try:
        ex.req("POST", W, {"a": 1})
        r = None
    except Exception as e:
        r = e
    chk(isinstance(r, tur) and isinstance(r, RuntimeError) == (tur is RuntimeError), f"{ad}: {type(r).__name__}")


class Ex:
    def __init__(self, k): self.k, self.b = k, []
    def req(self, m, p, b=None):
        self.b.append(copy.deepcopy(b))
        e = self.k(b)
        if e: raise e
        return [{"wdId": "1"}]


INFO = {"walletType": "exchange", "rcvrCountry": "TR", "rcvrLastName": "X", "rcvrStreetName": "s"}


def wd(k, tr=True):
    x = Ex(k)
    try:
        return x, T._wd(x, {"clientId": "c"}, dict(INFO), ["A", "X"], "g", tr)
    except Exception as e:
        return x, e


x, r = wd(lambda b: None if (b.get("rcvrInfo") or {}).get("turkeyTransferDescribe") == ["12"] else RuntimeError("58380: rcvr" if "rcvrInfo" not in b else "58380: "))
chk(r == {"wdId": "1"}, "açıklamasız 58380'de liste biçimi de denenir")
x, r = wd(lambda b: None if (b.get("rcvrInfo") or {}).get("rcvrCountry") == "Turkey" else RuntimeError("58237: rcvrInfo" if "rcvrInfo" not in b else "51000: Parameter rcvrCountry error"), False)
chk(r == {"wdId": "1"}, "rcvrCountry hatasında öteki yazımlar")
x, r = wd(lambda b: None if b.get("rcvrInfo") else RuntimeError("50014: Alıcı bilgisi boş olamaz"))
chk(r == {"wdId": "1"}, "Türkçe hata yazısı")
x, r = wd(lambda b: RuntimeError("58237: rcvrInfo") if "rcvrInfo" not in b else RuntimeError("58999: Duplicate clientId"))
chk(isinstance(r, OSError) and len(x.b) == 2, "yeniden denemede yinelenen kimlik: borsanın kaydına bakılır")
# ikinci tur: liste denemesi biçim hatasını gizlemez; Türkçe harfsiz yazıma geçilir
INFO["rcvrLastName"] = "Çınar"
x, r = wd(lambda b: RuntimeError("58237: rcvrInfo") if "rcvrInfo" not in b else None if b["rcvrInfo"]["rcvrLastName"] == "Cinar" else RuntimeError("51000: x") if isinstance(b["rcvrInfo"]["turkeyTransferDescribe"], list) else RuntimeError("58380: "))
chk(r == {"wdId": "1"} and len(x.b) == 4, f"biçim hatasından sonra harfsiz yazım {r} {len(x.b)}")
x, r = wd(lambda b: RuntimeError("58237: rcvrInfo") if "rcvrInfo" not in b else RuntimeError("51000: x") if isinstance(b["rcvrInfo"]["turkeyTransferDescribe"], list) else RuntimeError("58380: "))
chk("58380" in str(r) and len(x.b) <= 9, "asıl hata kodu gösterilir")


# _run_jobs üzerinden: borsa kaydı geç görünür; ad / adres günlüğe düşmez
class Bz:
    ok = True
    def __init__(self, gec, hata): self.gec, self.hata, self.posts, self.ids, self.t = gec, hata, 0, set(), 0.0
    def funding(self, c, total=False): return 1000.0
    def chain(self): return ("USDT-Arbitrum One", 0.1, 1.0)
    def move(self, *a, **k): pass
    def req(self, m, p, b=None):
        if "withdrawal-history" in p:
            return [{"clientId": "J1", "wdId": "7", "ts": "1", "state": "0"}] if self.t >= self.gec else []
        if m == "POST" and p.endswith("/withdrawal"):
            self.posts += 1
            self.ids.add(b["clientId"])
            raise self.hata
        return [{}]


T.ROUTES["g2k"] = ("g", "0x" + "1" * 40, None)
n, ex2 = N(), Bz(600, OSError("çekim ilk istekte işlenmiş"))
X = {"jobs": [{"id": "J1", "dir": "g2k", "amt": 10.0, "stage": "new", "ts": now(), "src": "user"}], "day_sum": 0}
t0 = time.time()
for dt in range(0, 900, 5):
    ex2.t = dt
    if X["jobs"][0]["stage"] == "new":
        T._run_jobs(X, {"g": ex2}, {"daily_max": 100.0}, {}, n, t0 + dt)
chk(X["jobs"][0]["stage"] == "sent" and ex2.ids == {"J1"} and not n.a, f"geç görünen kayıt: başarısız sayılmaz, kimlik aynı {X['jobs'][0]['stage']} {ex2.posts}")
X = {"jobs": [{"id": "J1", "dir": "g2k", "amt": 10.0, "stage": "new", "ts": now(), "src": "user"}], "day_sum": 0}
b = io.StringIO()
with contextlib.redirect_stdout(b):
    T._run_jobs(X, {"g": Bz(9e9, RuntimeError("58350: beneficiary Ali Cinar Cicek Sokak rejected"))}, {"daily_max": 100.0}, {}, N(), t0)
chk(X["jobs"][0]["stage"] == "failed" and "Cinar" not in b.getvalue() and "58350" in b.getvalue(), f"günlük (HATA yolu) {b.getvalue()!r}")

# kilit 3 saatten sonra açılır, para geçmişe henüz düşmemiştir
j = {"id": "a", "dir": "m2g", "amt": 7.0, "stage": "sent", "txId": "T", "sol": 0.05, "sent_ts": now() - 5 * H}
g = Gx([], LK)
A._m2g(g, j, {"jobs": []}, N(), lambda *a: None)
g.lock, j["lk_ts"] = [], 0
try:
    A._m2g(g, j, {"jobs": []}, N(), lambda *a: None)
    e = None
except RuntimeError as x_:
    e = x_
chk(e is None and j["lock_ts"], f"kilit yeni açıldı: iş düşmez {e}")

# Global → Simya: çekim yanıtı kayboldu, SOL fondan çıktı, geçmiş geç güncelleniyor
class Gs:
    ok = True
    def __init__(self): self.f, self.h, self.p = 0.05, [], 0
    def funding(self, c): return self.f
    def req(self, m, p, b=None):
        if "withdrawal-history" in p: return self.h
        if m == "POST":
            self.p += 1
            self.f = 0.0
            raise OSError("yanıt yok")
        return [{"accFillSz": "0.05", "fee": "0", "state": "filled"}]


A._g_sol_chain, A._px, A._move_once = (lambda g: ("SOL-Solana", 0.001, 0.01, True, None)), (lambda: 140.0), (lambda *a, **k: None)
gs, j = Gs(), {"id": "S1", "dir": "g2m", "amt": 7.0, "stage": "new", "bought": 0.05, "ordId": "1", "ts": now()}
X = {"jobs": [j]}
try:
    A._g2m(gs, j, X, N(), lambda *a: None)
except OSError:
    pass
A._g2m(gs, j, X, N(), lambda *a: None)
j["wd_ts"] -= 600_000
A._g2m(gs, j, X, N(), lambda *a: None)
chk(j["stage"] == "new" and gs.p == 1 and "aranıyor" in j["msg"], f"Global → Simya: yanıt kaybolunca ikinci istek yok, başarısız denmez {gs.p} {j.get('msg')}")
gs.h = [{"clientId": "S1", "wdId": "3", "state": "0"}]
A._g2m(gs, j, X, N(), lambda *a: None)
chk(j["stage"] == "sent", "kayıt görününce sürer")
# üçüncü tur: "meşgul" yanıtı süren işi düşürmez; sonucu öğrenilemeyen çekim 24 saatte açık sözle kapanır
G._W["R"] = {"addr": "a"}
class Gm(Gs):
    ok = True
    def req(self, m, p, b=None):
        if "withdrawal-history" in p and self.p: raise RuntimeError("50011: Too Many Requests")
        return super().req(m, p, b)


gs, j = Gm(), {"id": "S2", "dir": "g2m", "amt": 7.0, "stage": "new", "bought": 0.05, "ordId": "1", "ts": now()}
X, n = {"jobs": [j], "day_sum": 0}, N()
for _ in range(4):
    T._run_jobs(X, {"g": gs, "tr": gs}, {"daily_max": 100.0}, {}, n, time.time())
chk(j["stage"] == "new" and gs.p == 1 and not n.a, f"meşgul yanıtı işi düşürmez {j['stage']} {j.get('msg')} {gs.p}")
gs, j["wd_ts"], j["wd_ts0"] = Gs(), 1, now() - 25 * H
X = {"jobs": [j], "day_sum": 0}
T._run_jobs(X, {"g": gs, "tr": gs}, {"daily_max": 100.0}, {}, n, time.time())
chk(j["stage"] == "failed" and "çekim geçmişine bak" in j["msg"] and gs.p == 0, f"24 saat: açık söz {j['stage']} {j['msg']}")
b = io.StringIO()
with contextlib.redirect_stdout(b):
    T._note({}, "OKX Global → Simya: 2.51234 SOL (~350.10 USDT) gönderildi")
chk("51234" not in b.getvalue() and "başarısız" not in b.getvalue(), f"tutar kod sanılmaz {b.getvalue()!r}")
# 4) herkese açık günlük
b = io.StringIO()
X = {}
with contextlib.redirect_stdout(b):
    T._note(X, "Aktarım başarısız: OKX TR reddetti (58380: Çiçek Sokak No 5 Ali Çınar)")
chk("Çiçek" not in b.getvalue() and "58380" in b.getvalue() and "Çiçek" in X["log"][0][1], f"günlükte ad / adres yok {b.getvalue()}")
time.sleep = _sl
# 5) defter: ad değişince ikinci kez sayılmaz, eski çift kayıt bir kez geri alınır
M = "Ffyv" + "A" * 40
t = {"ts": 5, "sym": "Ffyv…", "mint": M, "side": "SAT", "pnl": -7.0}
st = {"memer": {"pos": {}, "trades": [t, {"ts": 6, "sym": "JESUS", "mint": "J" * 44, "side": "SAT", "pnl": 3.0}], "log": []}}
pnl.ingest(st)
G._NAMES[M] = "YENI"
G._name_fix(st["memer"], 1e6)
pnl.ingest(st)
d = st["pnl"]["d"]["simya"]
chk(t["sym"] == "YENI" and d["n"] == 2 and d["pnl"] == -4.0, f"yeni düzeltme bir kez sayılır {d}")
t2 = {**t, "sym": "Ffyv…"}
t2.pop("sym0", None)
st = {"memer": {"trades": [t2]}}
pnl.ingest(st)
t2["sym"] = "YENI"  # 1.205.1: sym0 yok
pnl.add(st, "simya", t2)
chk(st["pnl"]["d"]["simya"]["n"] == 2, "bozuk defter kuruldu")
for _ in range(3):
    pnl.ingest(st)
    t2.pop("sym0", None)  # kayıt başka kopyadan sym0'sız gelse de
d = st["pnl"]["d"]["simya"]
chk(d["n"] == 1 and d["pnl"] == -7.0 and d["gl"] == -7.0 and d["win"] == 0, f"çift kayıt bir kez geri alınır {d}")
# 6) ekran: Futures kapanış başlığı
s = open(os.path.join(R0, "src/app.ts"), encoding="utf-8").read()
rx = re.search(r"hm=(/\^\(AÇ\|KAPAT.*?/)\.exec", s)[1]
o = json.loads(subprocess.run(["node", "-e", f"console.log(JSON.stringify(['KAPAT BTC','AÇ NVDA UZUN 3x','KADEME SOL','EKLE ETH: ekleme'].map(x=>({rx}).exec(x)).map(m=>[m[1],m[2],m[3]||''])))"], capture_output=True, text=True).stdout or "null")
chk(o == [["KAPAT", "BTC", ""], ["AÇ", "NVDA", "UZUN"], ["KADEME", "SOL", ""], ["EKLE", "ETH", ""]], f"başlık {o}")
print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
