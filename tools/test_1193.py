"""1.192.3: elle para çekme zarar sayılmaz, fren satmadan önce zincire bakar, tek seferlik işaretler bota ulaşır.
python3 tools/test_1193.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_gercek as M, settings as S

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)
near = lambda a, b: abs(a - b) < 0.05
A, CH, CALL, FAIL = "ADDR", [], [], [False]
def tx(sig, d=0.0, tok=(), signed=True, fee=5000):
    pre, post = 10**9, 10**9 + round(d * 1e9) - (fee if signed else 0)
    keys = [{"pubkey": A, "signer": True}] if signed else [{"pubkey": "X", "signer": True}, {"pubkey": A, "signer": False}]
    b = lambda s: [{"owner": A, "mint": m, "uiTokenAmount": {"uiAmountString": str(x)}} for m, p, q in tok for x in [p if s else q]]
    CH.insert(0, {"signature": sig, "t": {"meta": {"err": None, "fee": fee, "preBalances": [pre] if signed else [0, pre], "postBalances": [post] if signed else [0, post],
        "preTokenBalances": b(1), "postTokenBalances": b(0)}, "transaction": {"message": {"accountKeys": keys}}}})
def rpc(m, p):
    CALL.append(m)
    if FAIL[0]: raise RuntimeError("rpc")
    if m == "getSignaturesForAddress":
        o = []
        for x in CH:
            if x["signature"] == p[1].get("until"): break
            o.append({"signature": x["signature"], "err": None})
        b = p[1].get("before")
        if b: o = o[[z["signature"] for z in o].index(b) + 1:]
        return o[:p[1].get("limit", 50)]
    return next(x["t"] for x in CH if x["signature"] == p[0])
M._rpc = rpc; M._jup_prices = lambda L: {}
def new(**k):
    CH.clear(); CALL.clear(); FAIL[0] = False; M._W["xfer"] = {"jobs": []}; M._W.pop("flow_k", None); M._W.pop("flow_n", None)
    tx("s0"); r = {**M._new({}), "addr": A, "start": 26.0, "solpx": 100.0, "sol": .2, **k}; M._ext_flow(r, {}); return r

r = new(); tx("old", -0.1); r2 = new(); tx("x"); 
chk(r["start"] == 26.0, "ilk okuma eskiyi saymaz")
r = new(); tx("a", -0.1); M._ext_flow(r, {}); chk(near(r["start"], 16), "elle SOL çekme: başlangıç düşer")
M._ext_flow(r, {}); chk(near(r["start"], 16), "aynı işlem ikinci kez sayılmaz")
r = new(); tx("a", -0.1, [("TOK", 0, 50)]); M._ext_flow(r, {"TOK": .2}); chk(r["start"] == 26.0, "alım (takas) çekme değil")
r = new(); tx("a", 0.05, [("TOK", 50, 0)]); M._ext_flow(r, {"TOK": .2}); chk(r["start"] == 26.0, "zararına satış çekme değil")
r = new(); tx("a", 0.002, [("TOK", 50, 0)]); M._ext_flow(r, {"TOK": .1}); chk(near(r["start"], 21.0), "elle gönderilen token")
r = new(); tx("a", 0, [("TOK", 50, 0)], signed=False); M._ext_flow(r, {"TOK": .1}); chk(r["start"] == 26.0, "bizim imzalamadığımız token kaybı zarar kalır")
r = new(); M._W["xfer"] = {"jobs": [{"dir": "m2g", "stage": "sent", "txId": "a"}]}; tx("a", -0.1); M._ext_flow(r, {}); chk(r["start"] == 26.0, "Masal'ın Geri al aktarımı iki kez düşülmez")
r = new(); r["trades"] = [{"sig": "a", "side": "AL"}]; tx("a", -0.1); M._ext_flow(r, {}); chk(r["start"] == 26.0, "botun kendi işlemi sayılmaz")
r = new(); M._W["xfer"] = {"jobs": [{"dir": "g2m", "stage": "sent", "sol": 0.1}]}; tx("a", 0.1, signed=False); M._ext_flow(r, {}); chk(r["start"] == 26.0, "Masal'dan gelen SOL iki kez eklenmez")
r = new(); tx("a", 0.1, signed=False); M._ext_flow(r, {}); chk(near(r["start"], 36), "dışarıdan gelen SOL kâr sayılmaz")
r = new(); tx("a", -0.002); M._ext_flow(r, {}); chk(r["start"] == 26.0, "ufak ücret sayılmaz")
r = new(); tx("a", -0.05); tx("b", -0.05); FAIL[0] = True
try: M._ext_flow(r, {}); chk(False, "hata yükselmeli")
except RuntimeError: chk(r["flow_sig"] == "s0", "okunamazsa yer ilerlemez")
FAIL[0] = False; M._ext_flow(r, {}); chk(near(r["start"], 16), "sonra ikisi de sayılır")

r = new(); tx("yeni", 0, signed=False); tx("b", -0.1); _r = M._rpc
def rpc2(m, p):
    if m == "getTransaction" and p[0] == "yeni": raise RuntimeError("RPC getTransaction: Transaction version (2) is not supported")
    return _r(m, p)
M._rpc = rpc2; M._ext_flow(r, {}); M._rpc = _r
chk(near(r["start"], 16) and r["flow_sig"] == "b", "okunamayan yeni işlem türü kontrolü kilitlemez")
# fren: gerçek _sync ile
PX = {"v": 100.0}; W = {"sol": .26}; SOLD = []
M._solpx = lambda: PX["v"]; M._sol = lambda a: W["sol"]; M._holdings = lambda a: {}
M._sell = lambda *a, **k: SOLD.append(a[2])
cfg = {"real": True, "max_loss": 10, "max_hold_h": 6, "sl_pct": 25}
M.BRK_SURE, M.BRK_MAX = 0.05, 0.4
import time as _t
def run(r, n=1, w=0.0):
    for _ in range(n): M._sync(r, cfg, {}, set(), None); _t.sleep(w)
W["sol"] = .26
def bal(v):
    m = CH[0]["t"]["meta"]; d = round(v * 1e9) - m["postBalances"][-1]
    m["postBalances"][-1] += d; m["preBalances"][-1] += d
r = new(sol=.26, value=26.0); bal(.26); run(r); tx("w", -0.15); bal(.11); W["sol"] = .11; run(r, 4, .06)
chk(not r["dead"] and near(r["start"], 11), "15 USDT elle çekildi: fren çalışmaz")
chk(r["outs"][-1][1] == 15.0 and any(o[0] == "gone" for o in r["out"]), "elle çıkış bildirilir")
# bakiye düştü ama işlem listesi gecikti, araya başka işlem girdi: satılmaz, işlem gelince düzelir
W["sol"] = .26; r = new(sol=.26, value=26.0); bal(.26); run(r); W["sol"] = .11; tx("spam", 0, signed=False); bal(.26); run(r, 3, .06)
chk(not r["dead"], "liste gecikirken satılmaz"); tx("w", -0.15); bal(.11); run(r, 2, .06); chk(not r["dead"] and near(r["start"], 11), "gecikme sonrası düzelir")
W["sol"] = .26; r = new(sol=.26, value=26.0); bal(.26); run(r); PX["v"] = 50.0; run(r)
chk(not r["dead"], "anlık fiyatla hemen satılmaz"); _t.sleep(.06); run(r); chk("toplam zarar" in r["dead"], "gerçek zararda doğrulanınca durur")
PX["v"] = 100.0; r = new(sol=.26, value=26.0); bal(.26); run(r); PX["v"] = 50.0; run(r); PX["v"] = 100.0; run(r); PX["v"] = 50.0; _t.sleep(.06); run(r)
chk(not r["dead"], "geçici düşüş süreyi sıfırlar")
PX["v"] = 100.0; r = new(sol=.26, value=26.0); bal(.26); run(r); PX["v"] = 50.0; FAIL[0] = True; run(r, 3, .06)
chk(not r["dead"], "zincir okunamazken kısa süre beklenir"); _t.sleep(.4); run(r); chk(bool(r["dead"]), "okunamasa da fren sonunda çalışır")
r = new()
for i in range(120): tx(f"s{i+1}x", 0, signed=False)
CH.insert(100, None); CH.pop(100); tx("son", 0, signed=False)
CH[90]["t"]["meta"].update(preBalances=[10**9], postBalances=[9 * 10**8 - 5000]); CH[90]["t"]["transaction"]["message"]["accountKeys"] = [{"pubkey": A, "signer": True}]
M._ext_flow(r, {}); chk(near(r["start"], 16) and r["flow_sig"] == "son", "50'den çok işlemde eskiler de okunur")
PX["v"] = 100.0; r = new(sol=.26, value=26.0); run(r, 4); c = len(CALL); run(r, 5); chk(len(CALL) == c, "bakiye değişmeyince zincire sorulmaz")

s = S._merge(S.DEFAULTS, {"meme": {"sl_pct": 40, "max_loss": 0, "safe_fix": 1}, "lev": {"loss_fix": 1}}); S.scale(s)
chk(s["meme"]["sl_pct"] == 40 and s["meme"]["max_loss"] == 0 and s["lev"]["loss_fix"] == 1, "kullanıcının sonradan yazdığı değer geçerli (işaret bota ulaşır)")
s = S._merge(S.DEFAULTS, {"meme": {"sl_pct": 55, "max_loss": 0}}); S.scale(s)
chk(s["meme"]["sl_pct"] == 25 and s["meme"]["max_loss"] == 10, "işaret yoksa koruma")
print(f"{ok} geçti, {len(bad)} kaldı", bad)
sys.exit(1 if bad else 0)
