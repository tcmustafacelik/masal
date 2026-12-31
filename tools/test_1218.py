"""1.218.1 · 1.218.0'ın ikinci bağımsız denetimi: iz sürerek kilitlenen stop gevşemez, eksik koruma doğru yerden kurulur, kullanıcının
çapraz emri silinmez, yarısı satılmış Simya tokenine ekleme hemen satılmaz, ekran her masanın kendi anahtarını okur. python3 tools/test_1218.py"""
import contextlib, io, json, os, queue, subprocess, sys, types
KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, KOK)
bas = open(os.path.join(KOK, "tools", "test_deneme.py"), encoding="utf-8").read().split("# 1) varsayılan")[0]
g = {"__file__": os.path.join(KOK, "tools", "test_deneme.py"), "__name__": "ortak"}
with contextlib.redirect_stdout(io.StringIO()):
    exec(compile(bas, "test_deneme_bas", "exec"), g)  # sahte OKX ve saat
from bot import alkac, deneme as T, httpcache, kaldirac_gercek as K, meme, settings
CLOCK, B, CT = g["CLOCK"], g["B"], g["CT"]
httpcache.get_json = lambda *a, **k: (_ for _ in ()).throw(OSError("ağ yok"))
ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


class Okx(g["Okx"]):
    def _do(s, m, u, q, b, c):
        if u.endswith("/orders-pending"):
            return []
        if u.endswith("/trade/order") and m == "POST" and str(b.get("reduceOnly")) == "true":  # kademe satışı
            s.n += 1
            p, n, px = s.pos[c], float(b["sz"]), s.px[c]
            f, sd = n / abs(p["n"]), 1 if p["n"] > 0 else -1
            p["m"] *= 1 - f
            p["n"] -= sd * n
            o = {"ordId": str(s.n), "instId": b["instId"], "clOrdId": None, "state": "filled", "avgPx": str(px), "accFillSz": str(n), "fee": "0",
                 "reduceOnly": "true", "fillTime": str(int(CLOCK["t"] * 1000))}
            s.orders.append(o)
            return [o]
        return super()._do(m, u, q, b, c)


g["Okx"] = Okx


class Dur(BaseException):
    pass


class Is:
    def __init__(s, *a, **k): pass
    def start(s): pass
    def is_alive(s): return True


K.threading = types.SimpleNamespace(Thread=Is, Lock=K.threading.Lock)
meme.threading = K.threading


def ayar(**ak):
    s = {"alkac": {"on": True, "fix": 1, "desk_fix": 1, "maker": False, "d": {}, "r": {}, **ak},
         "deneme": {**settings.DEFAULTS["deneme"], "on": False}}
    alkac.fix(s)
    return s


out = io.StringIO()
with contextlib.redirect_stdout(out):
    # 5) kullanıcının aynı coindeki çapraz pozisyonunun stopu silinmez, masanın stopu da sayılmaz
    class Ex:
        def __init__(s, ps=False):
            s.al = {"bot": {"algoId": "bot", "tdMode": "isolated", "slTriggerPx": "88020"}, "ben": {"algoId": "ben", "tdMode": "cross", "slTriggerPx": "99000"}}
            if ps:
                s.al = {"bot": {"algoId": "bot", "tdMode": "isolated", "posSide": "long", "slTriggerPx": "1"}, "ben": {"algoId": "ben", "tdMode": "isolated", "posSide": "short", "slTriggerPx": "2"}}

        def req(s, m, p, b=None):
            if "orders-algo-pending" in p:
                return list(s.al.values()) if p.endswith("=oco") else []
            if p.endswith("cancel-algos"):
                for x in b:
                    s.al.pop(x["algoId"])
            elif p.endswith("order-algo"):
                s.al["yeni"] = {"algoId": "yeni", "tdMode": b["tdMode"], "slTriggerPx": b["slTriggerPx"]}
            return [{}]

    def masa(ps=False):
        D = K._Desk.__new__(K._Desk)
        D.ex, D.spec, D.pos_mode, D.mm = Ex(ps), {"BTC-USDT-SWAP": {"tickSz": .1}}, "long_short_mode" if ps else "net_mode", {"BTC": "isolated"}
        return D
    D = masa()
    D.protect("BTC", 1, 88020., 94500.)
    chk(set(D.ex.al) == {"ben", "yeni"}, "çapraz emir durur, masanınki yenilenir")
    del D.ex.al["yeni"]
    chk(not D.has_stop("BTC"), "yalnız kullanıcının çapraz stopu varken masa korumasız sayılır")
    D = masa(True)
    D.protect("BTC", 1, 88020., 94500.)
    chk(set(D.ex.al) == {"ben", "yeni"}, "çift yön modunda ters yönün emri durur")
    D = masa(True)
    D.ex.req = lambda m, p, b=None, r=D.ex.req: (_ for _ in ()).throw(RuntimeError("51000: ret")) if b and "order-algo" in p and b["ordType"] == "oco" else r(m, p, b)
    p = {"side": 1, "entry": 100., "now": 101., "stop": 97.8, "tp": 103.5, "lev": 3, "ak_old": [97., 104.], "contracts": 5}
    T._reprot(D, {"err": "", "log": []}, "BTC", p)
    chk("ben" in D.ex.al, "hedefli koruma reddedilirken ters yönün stopuna dokunulmaz")

    D = masa()
    D.mm, D.lever, D.spec = {"BTC": "cross"}, lambda *a: None, {"BTC-USDT-SWAP": {"tickSz": .1, "lotSz": 1}}
    D.ex.req = lambda m, p, b=None, r=D.ex.req: [{"ordId": "1", "state": "filled", "avgPx": "100", "accFillSz": "1"}] if p.split("?")[0].endswith("/trade/order") else r(m, p, b)
    uyku, K.time = K.time, types.SimpleNamespace(sleep=lambda s: None, time=K.time.time)
    D.open("BTC", 1, 1, 98., 103., 3)
    K.time = uyku
    D.protect("BTC", 1, 98., 103.)
    chk("ben" in D.ex.al and D.ex.al["yeni"]["tdMode"] == "isolated", "yeni açılan işlemin koruması izole kurulur, çapraz emir durur")

    # 6) Atılım: yenileme başarısız ve eski emir duruyorsa kayıt eski yeri yazar
    class Eski:
        n = 0
        def retarget(s, *a): raise RuntimeError("x")
        def has_stop(s, *a): return True
        def place_stop(s, *a): s.n += 1
    R = {"log": [], "err": "", "pos": {"BTC": {"side": 1, "entry": 100., "now": 101., "stop": 97.8, "tp": 103.5, "lev": 3, "ak_r": [.022, .035]}}}
    D = Eski()
    K.ak_moves(D, R, lambda c: {"sl": .01, "tp": .035}, lambda c, p: T._reprot(D, R, c, p))
    q = R["pos"]["BTC"]
    chk((q["stop"], q["tp"], q["ak_r"], D.n) == (97.8, 103.5, None, 0) and "ak_old" not in q, "kayıt borsadaki yeri yazar, sonra yeniden denenir")

    # 7) Simya: yarısı satılmış, 11 saatlik tokene ekleme; sonraki turda "süre doldu" ile satılmaz, 2 saat sonra satılır
    meme._risk = lambda *a, **k: None
    t, S, st = CLOCK["t"], ayar(), {}
    alkac.tick(st, S)
    st["alkac"]["since"] = int(t) - 10 ** 6
    M = st["meme"] = meme.new_state(meme.DEFAULT)
    M["positions"]["T"] = {"sym": "T", "entry": 1.0, "peak": 1.3, "qty": 5, "cost": 5, "liq0": 1e5, "part": True, "sold": 50, "part_ts": (t - 36000) * 1000, "ts": int((t - 39600) * 1000)}
    sm = {"on": True, "real": True, "tp_pct": 12, "sl_pct": 8, "max_hold_h": 2, "tp_part": 50, "rest_h": 24, "ladder_on": False}

    def mt(man={}, sec=5):
        CLOCK["t"] += sec
        meme._SNAP.update(ts=int(CLOCK["t"] * 1000), pairs={"T": {"priceUsd": "1.28", "liquidity": {"usd": 1e5}, "baseToken": {"symbol": "T", "address": "T"}}}, rug={"T": {}}, cands=[], man=man)
        M["ev"] = []
        meme.step(st, {"meme": sm})
        return [e[0] for e in M["ev"]]
    chk(mt() == [], "kalan yarı duruyor")
    M["mreq"] = [{"id": "x1", "q": "T", "ts": int(CLOCK["t"] * 1000), "usd": 5}]
    meme._MAN_USD["x1"] = 5.0
    chk(mt({"x1": {"mint": "T"}}) == ["buy"] and mt() == [] and "T" in M["positions"], "ekleme hemen satılmaz")
    chk(mt(sec=7300) == ["sell"], "süre eklemeden sayılır")

# 9) ekran: her masa kendi anahtarını okur
def ekran(d, kod, **ek):
    now = int(__import__("time").time() * 1000)
    s = {"updated": now, "settings": {"alkac": {"on": True, "lock_pct": 0, "cap_pct": 70, "d": d}, "gspot": {"on": True}, "lev": {"on": True}, "hisse": {"on": True, "auto": False, "list": ["NVDA"]}, "strategy": "grid", "spot": {"hold": True}},
         "alkac": {"on": True, "d": d, "rules": alkac.RULES}, "piyasa": {"down": True, "px": 90000, "ma": 95000}, "gyen": {"open": False}, "live_public": {"armed": True}, "strategies": {"live": {}},
         "levr": {"on": True, "funded": 20, "equity": 20, "positions": [], "need": {"k": [35.5, now, "BTC"]}}, **ek}
    js = "const h=require(process.argv[1])();h.g.__S=JSON.parse(process.argv[2]);h.g.__els=h.els;h.run('S=__S;draft=JSON.parse(JSON.stringify(S.settings));orig=draft');console.log(JSON.stringify(h.run(process.argv[3])));process.exit()"
    r = subprocess.run(["node", "-e", js, os.path.join(KOK, "tools", "ekran_dene.cjs"), json.dumps(s), kod], capture_output=True, text=True, timeout=60)
    return json.loads(r.stdout.strip().split("\n")[-1]) if r.returncode == 0 and r.stdout.strip() else r.stderr[-300:]


misafir = "renderGuest();Object.fromEntries([...Object.values(__els).map(e=>e.innerHTML).join('').matchAll(/data-gd=\"(\\w+)\".*?<em class=\"gvb (\\w+)/g)].map(m=>[m[1],m[2]]))"
a, b, c = (ekran(d, misafir) for d in ({"global": False}, {"spot": False}, {"fut": False}))
chk((a["spot"], a["gspot"]) == ("on", "wait"), f"misafir: Global eski kuralda bekler {a}")
chk((b["spot"], b["gspot"]) == ("wait", "on"), f"misafir: Spot eski kuralda bekler {b}")
chk((c["spot"], c["gspot"]) == ("on", "on"), f"misafir: Futures anahtarı Spot ve Global'i etkilemez {c}")
oz = "STAB='fut';SUMS['Al-kaç']()"
chk(ekran({"atilim": False, "ahis": False}, oz).startswith("Bu masada kapalı") and ekran({"atilim": False}, oz) == "Atılım kapalı · Hisse açık" and "%0 kadarı" in ekran({}, oz), "Atılım sekmesi özeti")
chk(ekran({}, "dnExit({side:'UZUN',entry:100,stop:98.6,tp:102.8}).stop") == 98.6, "Atılım kapat / ekle: borsadaki stop")
chk(ekran({}, "draft.alkac.r={atilim:{tp:2.5,hold:1.5}};S.settings.alkac.r=draft.alkac.r;LANG='en';akEnd('atilim')") == "kâr %2,5 · zarar %2,2 · en\u00a0çok\u00a01,5\u00a0saat", "sayı biçimi (İngilizceye tx çevirir)")

print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
