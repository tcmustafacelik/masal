"""1.259.0: masa kapatılınca / yeniden açılınca açık işlem kapanmaz, boşalan para döner; Kasalar'dan masanın yalnız boş parası gönderilir,
gönderilemezse masaya geri döner. Ağ yok (test_deneme'nin sahte borsası). Çalıştır: python3 tools/test_gonder.py [tur sayısı]"""
import os
import random
import sys
import types

_d = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_d, ".."))
H = types.ModuleType("h")
H.__dict__["__file__"], H.__dict__["__name__"] = os.path.join(_d, "test_deneme.py"), "test_deneme_harness"
src = open(os.path.join(_d, "test_deneme.py"), encoding="utf-8").read()
exec(compile(src[:src.index("# 1) varsayılan")], "test_deneme.py", "exec"), H.__dict__)
T, B, fresh, bar, nextbar, CLOCK, CT = H.T, H.B, H.fresh, H.bar, H.nextbar, H.CLOCK, H.CT
from bot import deneme_h as TH, gspot, transfer
ok, bad = 0, []
import builtins
T.print = transfer.print = lambda *a, **k: None


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)
        builtins.print("KALDI:", n)


class N:
    def add(s, *a, **k): pass


CFG = {"daily_max": 10000}
SENT = []  # borsadan çıkan (iş kimliği, tutar)
FAIL = {"v": ""}


def jobs_turn(st, S):
    """transfer.step'in masadan gönderimle ilgili kısmı: reserve → iş kaydı → masa adımı → işler (gerçek tutar hesabı, sahte çıkış)."""
    X = st["xfer"]
    transfer.reserve(st)
    for j in X["jobs"]:
        j.pop("hold", None)
    for rid in X.pop("cancel", []):
        j = next(q for q in X["jobs"] if q["id"] == rid)
        if j["stage"] == "new" and ("pull" in j or T.pull_stop(rid, "iptal edildi")):
            j.update(stage="failed", msg="iptal edildi")
    transfer._desk_step(X, CFG, N(), H.time.time())
    transfer._track(X)
    for j in X["jobs"]:
        if j["stage"] != "new" or transfer._held(j):
            continue
        g = transfer.Ex("https://www.okx.com", "OKXG")
        try:
            if j["dir"] == "g2m":
                from bot import meme_aktar
                usd = meme_aktar._g2m_plan(g, j, X, .1, 1, lambda *a: None)
                if FAIL["v"]:
                    raise RuntimeError(FAIL["v"])
                B["x"].f -= j["plan"]["f"]
                B["x"].t -= j["plan"]["t"]
            else:
                usd = j["amt"]
                need = usd + (g.chain()[1] if j["dir"] == "g2k" else 0)
                if not transfer._prepare(g, "g", need, j, X, {}):
                    if CLOCK["t"] * 1000 - j["ts"] > 900_000:
                        raise RuntimeError(j["msg"])  # gerçek akışla aynı süre
                    continue
                if FAIL["v"]:
                    raise RuntimeError(FAIL["v"])
                B["x"].f -= need
            SENT.append((j["id"], usd))
            j["stage"] = "done"
        except OSError:
            continue  # bağlantı hatası: gerçek akıştaki gibi sonraki turda sorulur
        except RuntimeError as e:
            j.update(stage="failed", msg=str(e))


def run(st, S, D, sec=60, bar=None, step=2):
    T.fetch = lambda R, cfg: H.BARS.pop("b", None)
    if bar:
        H.BARS["b"] = bar
    st.setdefault("xfer", {"jobs": [], "log": []})
    for _ in range(int(sec / step)):
        T.step(st, S)
        jobs_turn(st, S)
        if T._W["t"]:
            T.turn(D, T._W["R"], T._W["cfg"])
        CLOCK["t"] += step
    T.step(st, S)


_do = H.Okx._do
H.Okx._do = lambda s, m, u, q, b, c: [{"chain": "USDT-Arbitrum One", "canWd": True, "fee": "0.1", "minWd": "1"}] if u.endswith("/asset/currencies") else _do(s, m, u, q, b, c)
NID = [0]


def ask(st, dir="g2m", amt=1.0, pct=0, desk="k"):
    NID[0] += 1
    j = {"id": f"j{NID[0]}", "dir": dir, "amt": amt, "src": "bos", "desk": desk, "ts": int(CLOCK["t"] * 1000), "stage": "new", "msg": "", **({"pct": pct} if pct else {})}
    st["xfer"]["jobs"].append(j)
    return j


def desk(*coins, fund=80, **k):
    """Açık masa (50 USDT bütçe), istenirse pozisyonlarla."""
    transfer.WAY.clear(), SENT.clear()
    FAIL["v"] = ""
    TH.FREE["v"], TH._W["R"] = 0.0, None
    st, S, D = fresh(fund=fund, **k)
    T._W["pull"] = None
    st["xfer"] = {"jobs": [], "log": []}
    run(st, S, D)
    if coins:
        nextbar()
        run(st, S, D, bar=bar(**{c: (1, 9) for c in coins}))
        assert set(B["x"].pos) == set(coins), B["x"].pos
    return st, S, D, B["x"], T._W["R"]


off = lambda S: {**S, "deneme": {**S["deneme"], "on": False}}
total = lambda X: X.f + X.eq()
near = lambda a, b, e=.02: abs(a - b) <= e

# 1) kapatınca açık işlem durur, stop ve hedef aynı; boş para hemen, kalanı işlem bitince döner
st, S, D, X, R = desk("SOL", "ETH")
n, al, tot = {c: p["n"] for c, p in X.pos.items()}, {c: dict(a) for c, a in X.algo.items()}, total(X)
run(st, off(S), D, sec=120)
chk({c: p["n"] for c, p in X.pos.items()} == n and X.algo == al, "kapatınca pozisyon, stop ve hedef aynı kalır")
chk(X.f > 55 and X.t < .2 and near(total(X), tot), f"boş para Fon'a döndü {X.f} {X.t}")
chk(near(R["eq"], X.eq(), .03), f"kayıt borsayla aynı {R['eq']} {X.eq()}")
nextbar()
run(st, off(S), D, sec=30, bar=bar(XRP=(1, 9)))
chk("XRP" not in X.pos and "XRP" not in R["opening"], "kapalı masa yeni işlem açmaz")
X.tick("SOL", X.algo["SOL"]["tp"] * 1.001)
run(st, off(S), D, sec=60)
chk(set(X.pos) == {"ETH"} and X.t < .3, f"hedefe değen işlem bitti, parası döndü {X.t}")
X.tick("ETH", X.algo["ETH"]["sl"] * .999)
run(st, off(S), D, sec=120)
chk(not X.pos and X.t < .011 and R["funded"] == 0 and T.FREE["v"] == 0 and not T.active(R), f"son işlemden sonra hepsi döndü {X.t} {R['funded']}")
k = len(X.calls)
run(st, off(S), D, sec=60)
chk(len(X.calls) == k, "kapalı ve boşken borsaya istek gitmez")
chk([t["reason"] for t in R["trades"]].count("masa kapatıldı") == 0, "hiçbir işlem 'masa kapatıldı' diye bitmedi")

# 2) kapalı masada kademe, iz süren stop, süre ve elle kapatma çalışır
st, S, D, X, R = desk("SOL", lev=10)
run(st, off(S), D, sec=30)
c0, sl0 = X.pos["SOL"]["n"], X.algo["SOL"]["sl"]
for m in (1.02, 1.045, 1.075):
    X.tick("SOL", 150 * m)
    run(st, off(S), D, sec=60)
chk(X.pos["SOL"]["n"] < c0 * .65 and X.algo["SOL"]["sl"] > sl0, f"kapalıyken kademe satıldı, stop yükseldi {c0} {X.pos['SOL']['n']}")
chk(near(R["eq"], X.eq(), .05), f"kademeden sonra kayıt aynı {R['eq']} {X.eq()}")
for _ in range(100):
    nextbar()
    if not X.pos:
        break
    t0, ks = bar(SOL=(1, 0))
    ks["SOL"].update(c=R["pos"]["SOL"]["lvl"] * 1.03)
    run(st, off(S), D, sec=20, bar=(t0, ks))
chk(not X.pos, "kapalıyken süre dolunca kapanır")
st, S, D, X, R = desk("SOL")
S2 = {**off(S), "desk_cmd": [{"id": "c1", "ts": int(CLOCK["t"] * 1000), "desk": "deneme", "act": "close", "sym": "SOL"}]}
run(st, S2, D, sec=30)
chk(not X.pos, "kapalı masada elle kapatma çalışır")

# 3) yeniden açma açık işlemi kapatmaz: taban o anki değer, eksik Fon'dan tamamlanır
st, S, D, X, R = desk("SOL", "ETH")
run(st, off(S), D, sec=60)
n, tot = {c: p["n"] for c, p in X.pos.items()}, total(X)
S3 = {**S, "deneme": {**S["deneme"], "start": 9}}
run(st, S3, D, sec=120)
chk({c: p["n"] for c, p in X.pos.items()} == n, "yeniden açınca işlemler durur")
chk(R["start"] == 9 and R["filled"] and near(R["funded"], 50, .05) and near(R["eq"], X.eq(), .03) and near(total(X), tot), f"bütçe tamamlandı {R['funded']} {R['eq']} {X.eq()}")
nextbar()
run(st, S3, D, sec=30, bar=bar(XRP=(1, 9)))
chk("XRP" in X.pos, "yeniden açılan masa yeni işlem açar")
st, S, D, X, R = desk("SOL")
S3 = {**S, "deneme": {**S["deneme"], "start": 9}}
run(st, S3, D, sec=60)
chk("SOL" in X.pos and R["start"] == 9 and near(R["eq"], X.eq(), .03), "açıkken yeniden açma da kapatmaz")

# 4) zarar sınırı eskisi gibi kapatır (açık ve kapalı masada)
_g0 = T._guard
for kapali in (False, True):
    st, S, D, X, R = desk("SOL", lev=20, stop_pct=10)
    X.algo.clear()
    if kapali:
        run(st, off(S), D, sec=20)
    X.px["SOL"] = 150 * .966
    T._guard = lambda *a: None
    run(st, off(S) if kapali else S, D, sec=60)
    chk(not X.pos and R["dead"].startswith("zarar sınırı") and X.t < .02, f"zarar sınırı kapatır (kapalı={kapali}) {R['dead']} {X.pos}")
T._guard = _g0

# 5) Kasalar'dan masanın boş parası: açık işlem, stop, hedef ve zarar payı aynı; bütçe düşer, Fon'dan geri tamamlanmaz
for d, pct in (("g2m", 100), ("g2tr", 50), ("g2k", 100), ("g2m", 25)):
    st, S, D, X, R = desk("SOL", "ETH", fund=55)
    n, al = {c: p["n"] for c, p in X.pos.items()}, {c: dict(a) for c, a in X.algo.items()}
    f0, t0, eq0, room = X.f, X.t, X.eq(), T._lim(R, T._W["cfg"]) - (R["funded"] - R["eq"])
    j = ask(st, d, pct=pct)
    run(st, S, D, sec=90)
    fee = .1 if d == "g2k" else 0
    want = (f0 + t0 - T._rez(R) - fee) * pct / 100
    chk(j["stage"] == "done" and near(j["amt"], want, .05), f"{d} %{pct}: gitti {j['stage']} {j['msg']} {j['amt']} {want}")
    chk({c: p["n"] for c, p in X.pos.items()} == n and X.algo == al, f"{d} %{pct}: pozisyon ve emirler aynı")
    chk(near(R["eq"], X.eq(), .03) and near(R["eq"], eq0 - j["pull"], .03), f"{d} %{pct}: kayıt {R['eq']} {X.eq()}")
    chk(near(T._lim(R, T._W["cfg"]) - (R["funded"] - R["eq"]), min(room, R["eq"] - .05 * R["funded"]), .05), f"{d} %{pct}: zarar payı aynı {room}")
    X.f += 200
    run(st, S, D, sec=300)
    chk(near(R["eq"], X.eq(), .03) and not R["mv"] and X.f > 199, f"{d} %{pct}: Fon'dan geri tamamlanmaz {X.f}")
    for c in list(X.pos):
        X.tick(c, X.algo[c]["tp"] * (1.001 if X.pos[c]["n"] > 0 else .999))
    run(st, S, D, sec=300)
    chk(not X.pos and not R["dead"] and "lim_x" not in R and X.f > 199, f"{d} %{pct}: işlemler bitince de geri tamamlanmaz, masa durmaz")

# 6) işlem yokken "Hepsi": masa boşalır, kendiliğinden para almaz, yanlış 'para bekliyor' yazmaz; yeniden açınca dolar
st, S, D, X, R = desk(fund=50)
j = ask(st, pct=100)
run(st, S, D, sec=60)
chk(j["stage"] == "done" and near(j["amt"], 50) and R["funded"] == 0 and R["filled"], f"hepsi gitti {j} {R['funded']}")
X.f += 100
nextbar()
run(st, S, D, sec=120, bar=bar(SOL=(1, 9)))
st["denr"] = T.json.loads(T.json.dumps(R))
p = T.public(st)
chk(not X.pos and X.f == 100 and p["gone"] and not p["wait"] and p["free"] == 0, f"boş masa işlem açmaz, para almaz {X.f} {p['gone']} {p['wait']}")
run(st, {**S, "deneme": {**S["deneme"], "start": 5}}, D, sec=60)
chk(near(R["funded"], 50), "yeniden açınca bütçe dolar")

# 7) tutarla: önce Fon'daki boş para, yetmezse masadan; fazlası istenirse hiçbir şey oynamaz
st, S, D, X, R = desk(fund=60)
j = ask(st, "g2tr", amt=8.0)
run(st, S, D, sec=40)
chk(j["stage"] == "done" and j["pull"] == 0 and R["funded"] == 50, "Fon yetiyorsa masaya dokunulmaz")
j = ask(st, "g2tr", amt=30.0)
run(st, S, D, sec=60)
chk(j["stage"] == "done" and near(j["pull"], 28) and near(R["funded"], 22), f"eksik masadan {j['pull']} {R['funded']}")
e = R["eq"]
j = ask(st, "g2m", amt=500.0)
run(st, S, D, sec=60)
chk(j["stage"] == "failed" and R["eq"] == e and "yetmiyor" in j["msg"], f"fazla istenirse para oynamaz {j['msg']}")

# 8) gönderim düşerse para, bütçe ve kayıt geri döner
for pos in ((), ("SOL", "ETH")):
    st, S, D, X, R = desk(*pos, fund=55)
    FAIL["v"] = "SOL çekimi kapalı"
    f, rl, ex, tot = R["funded"], R["realized"], R.get("ext"), total(X)
    j = ask(st, pct=100)
    run(st, S, D, sec=120)
    chk(j["stage"] == "failed" and j["pull"] > 20, f"düştü {j['msg']}")
    chk(near(R["funded"], f, .001) and near(R["realized"], rl, .001) and T._bud(R, T._W["cfg"]) == 50, f"kayıt ve bütçe eski hâlinde {R['funded']} {R['realized']}")
    chk(near(R["eq"], X.eq(), .03) and near(total(X), tot) and "give" not in R and "lim_x" not in R, "para masaya döndü")
    FAIL["v"] = ""
    j = ask(st, pct=100)
    run(st, S, D, sec=60)
    chk(j["stage"] == "done", "yeniden gönderilebilir")

# 9) iptal: masa çıkarmadan önce → para masada; çıkardıktan sonra → geri döner
st, S, D, X, R = desk(fund=50)
j = ask(st, pct=100)
T.step(st, S), jobs_turn(st, S)
st["xfer"]["cancel"] = [j["id"]]
run(st, S, D, sec=60)
chk(j["stage"] == "failed" and R["funded"] == 50 and X.t == 50 and not SENT, f"erken iptal {j['stage']} {R['funded']}")

# 10) yanıt kaybolursa / yeniden başlarsa para ikinci kez alınmaz
for how in ("lost", "drop", "reject"):
    st, S, D, X, R = desk("SOL", fund=50)
    eq0, t0 = X.eq(), X.t
    X.fail["/api/v5/asset/transfer"] = how
    j = ask(st, pct=100)
    run(st, S, D, sec=14)
    X.fail.clear()
    run(st, S, D, sec=400)
    chk(near(R["eq"], X.eq(), .03) and "SOL" in X.pos and sum(a for i, a in SENT) <= t0 + .01, f"{how}: kayıt tutuyor {R['eq']} {X.eq()} {j['stage']} {j['msg']}")
    chk(j["stage"] == ("failed" if how == "reject" else "done"), f"{how}: {j['stage']} {j['msg']}")
for cut in range(2, 40, 4):
    st, S, D, X, R = desk("SOL", fund=50)
    tot, j = total(X), ask(st, pct=100)
    run(st, S, D, sec=cut)
    st = T.json.loads(T.json.dumps(st))
    T._W.update(R=None, pull=None, t=None, pub="", sync=0.0)
    run(st, S, D, sec=90)
    R, j = T._W["R"], st["xfer"]["jobs"][-1]
    chk(j["stage"] == "done" and len(SENT) == 1 and near(R["eq"], X.eq(), .03) and near(total(X) + SENT[0][1], tot), f"{cut}. sn yeniden başlama {j['stage']} {len(SENT)} {R['eq']} {X.eq()}")

# 11) kapalı masa: gönderim Fon'a dönen parayla sürer
st, S, D, X, R = desk("SOL", fund=50)
run(st, off(S), D, sec=60)
j = ask(st, pct=100)
run(st, off(S), D, sec=90)
chk(j["stage"] == "done" and "SOL" in X.pos, f"kapalı masada {j['stage']} {j['msg']}")

# 12) öteki masanın ve Global spot'un İşlem'deki parası gönderilmez
st, S, D, X, R = desk(fund=50)
TH.FREE["v"], gspot.PHYS["v"] = 20.0, 15.0
X.t += 35
j = ask(st, pct=100)
run(st, S, D, sec=60)
chk(near(j["amt"], 50) and near(X.t, 35), f"yalnız bu masanın parası {j['amt']} {X.t}")
TH.FREE["v"] = gspot.PHYS["v"] = 0.0

# 13) rastgele: aç/kapat/yeniden aç/gönder/iptal/hata/fiyat; para hiç kaybolmaz, kayıt borsayla aynı, kapatmak pozisyon kapatmaz
TUR, ILK = [int(x) for x in (sys.argv[1:] + ['150', '0'])[:2]] if len(sys.argv) != 2 else (int(sys.argv[1]), 0)
for seed in range(ILK, ILK + TUR):
    rnd = random.Random(seed)
    st, S, D, X, R = desk(fund=rnd.choice([30, 55, 120]), lev=rnd.choice([3, 10, 20]))
    start, err = 1, ""
    for step in range(25):
        a = rnd.random()
        if a < .15:
            S = off(S) if S["deneme"]["on"] else {**S, "deneme": {**S["deneme"], "on": True}}
        elif a < .25:
            start += 1
            S = {**S, "deneme": {**S["deneme"], "on": True, "start": start}}
        elif a < .45 and sum(j["stage"] == "new" for j in st["xfer"]["jobs"]) < 1 + seed % 3:  # üç tohumdan ikisinde aynı anda 2-3 gönderim
            ask(st, rnd.choice(["g2m", "g2tr", "g2k"]), amt=rnd.choice([2.0, 15.0, 90.0]), pct=rnd.choice([0, 25, 50, 100]))
        elif a < .5:
            st["xfer"]["cancel"] = [j["id"] for j in st["xfer"]["jobs"] if j["stage"] == "new"]
        elif a < .6:
            FAIL["v"] = "" if FAIL["v"] else "hata"
        elif a < .65:
            X.fail["/api/v5/asset/transfer"] = rnd.choice(["lost", "drop", "reject"])
        elif a < .7:
            st = T.json.loads(T.json.dumps(st))
            T._W.update(R=None, pull=None, t=None, pub="", sync=0.0)
        before, dead0 = {c: p["n"] for c, p in X.pos.items()}, bool((T._W["R"] or {}).get("dead"))
        tot, m = total(X) + sum(x[1] + (.1 if next(j for j in st["xfer"]["jobs"] if j["id"] == x[0])["dir"] == "g2k" else 0) for x in SENT), rnd.choice([6, 20, 60])
        b = None
        if rnd.random() < .5:
            nextbar()
            b = bar(**{c: (rnd.choice([1, -1]), 9) for c in rnd.sample(list(CT), 2)})
            for c in X.pos:
                b[1].pop(c, None)
        nt = len(T._W["R"]["trades"]) if T._W["R"] else 0
        run(st, S, D, sec=m, bar=b)
        X.fail.clear()
        R = T._W["R"]
        why = [t["reason"] for t in R["trades"][-8:]]
        fees = tot - total(X) - sum(x[1] + (.1 if next(j for j in st["xfer"]["jobs"] if j["id"] == x[0])["dir"] == "g2k" else 0) for x in SENT)
        if "masa kapatıldı" in why:
            err = "kapatmak pozisyon kapattı"
        for c, v in before.items():
            if c not in X.pos and not R["dead"] and not dead0:
                err = f"{c} sebepsiz kapandı {why}"
        if not -.01 <= fees < 1.5 * max(1, len(X.pos)):
            err = f"para kayboldu {fees}"
        if R["funded"] < 0 or X.t < -.011 or X.f < -1e-4:
            err = f"eksi {R['funded']} {X.t} {X.f}"
        for c in list(X.pos):
            if rnd.random() < .4:
                X.px[c] *= 1 + rnd.uniform(-.004, .004)
        if err:
            break
    if not err:
        FAIL["v"] = ""
        run(st, S, D, sec=1400)
        R = T._W["R"]
        m = (R["mv"] or {})
        if not m and R["funded"] and not near(R["eq"], X.eq(), .06):
            err = f"kayıt {R['eq']} borsa {X.eq()}"
        if any(j["stage"] == "new" for j in st["xfer"]["jobs"]):
            err = f"takılan iş {[j for j in st['xfer']['jobs'] if j['stage'] == 'new']}"
        if R.get("give") and not m and R["give"]["amt"] <= T._fund_free(D):
            err = f"dönecek para dönmedi {R['give']}"
        if not S["deneme"]["on"] and not X.pos and X.t > .05:
            err = f"kapalı masada para kaldı {X.t}"
    chk(not err, f"tohum {seed} adım {step}: {err}")

# 14) 1.259.1 denetimi: bekleyen, geri dönen ya da sonucu okunamayan para
def block(ids):
    """ids içindeki işler Fon'da bekler (ör. SOL çekimi kapalı)."""
    o = transfer._held
    transfer._held = lambda j: o(j) or j["id"] in ids
    return o


# çekim ağı kapalı: masanın yönetimi sürer, para masadan çıkmaz
st, S, D, X, R = desk("SOL", lev=10)
_o, n0, sl0 = H.Okx._do, X.pos["SOL"]["n"], X.algo["SOL"]["sl"]
H.Okx._do = lambda s, m, u, q, b, c: [{"chain": "USDT-Arbitrum One", "canWd": False}] if u.endswith("/asset/currencies") else _o(s, m, u, q, b, c)
j, f0 = ask(st, "g2k", amt=5.0), R["funded"]
X.px["SOL"] = 150 * 1.045
run(st, S, D, sec=100)
X.px["SOL"] = 150 * 1.075
run(st, S, D, sec=60)
chk(X.pos["SOL"]["n"] < n0 and X.algo["SOL"]["sl"] > sl0, "çekim ağı kapalı: kademe ve iz süren stop sürüyor")
chk(j["stage"] == "failed" and "çekimi şu an kapalı" in j["msg"] and R["funded"] == f0, "çekim ağı kapalı: gönderim doğru sebeple düşer, para masada")
H.Okx._do = _o
# para adımında borsa hatası: açık işlemin yönetimi kesilmez
st, S, D, X, R = desk("SOL", lev=10)
n0, _g = X.pos["SOL"]["n"], transfer.g_trade_free
transfer.g_trade_free = lambda *a, **k: (_ for _ in ()).throw(OSError("bağlantı yok"))
j = ask(st, "g2tr", amt=5.0)
X.px["SOL"] = 150 * 1.045
run(st, S, D, sec=100)
chk(X.pos["SOL"]["n"] < n0 and j["stage"] == "new", "bakiye okunamazken kademe sürer, istek bekler")
transfer.g_trade_free = _g
run(st, S, D, sec=60)
chk(j["stage"] == "done", "bakiye okununca gönderim sürer")
# bekleyen gönderimin parası ikinciye gitmez; ikinci, birinci bitince başlar
st, S, D, X, R = desk(fund=50)
ids = set()
_h = block(ids)
a = ask(st, "g2m", amt=30.0)
ids.add(a["id"])
run(st, S, D, sec=30)
b = ask(st, "g2tr", pct=100)
run(st, S, D, sec=40)
chk(b["stage"] == "new" and "pull" not in b and near(X.f, 30), "ikinci gönderim birincinin parasını almaz")
ids.clear()
run(st, S, D, sec=60)
chk([x for x in SENT] == [(a["id"], 30.0), (b["id"], 20.0)], f"ikisi de kendi parasıyla gider {SENT}")
# masadan olmayan, Fon'da bekleyen gönderimin parası da sayılmaz
st, S, D, X, R = desk(fund=80)
ids.clear()
a = ask(st, "g2m", amt=30.0)
a.pop("desk")
ids.add(a["id"])
run(st, S, D, sec=10)
b = ask(st, "g2tr", amt=10.0)
run(st, S, D, sec=40)
chk(b["stage"] == "done" and near(b["pull"], 10) and near(X.f, 30), "başka gönderimin Fon'daki parası korunur, eksik masadan alınır")
# masadan alınan para Fon'da en çok 15 dk bekler, o sürede başka masa alamaz
for d in ("g2m", "g2tr"):
    st, S, D, X, R = desk("SOL", fund=50)
    ids.clear()
    a = ask(st, d, pct=100)
    ids.add(a["id"])
    run(st, S, D, sec=60)
    TH._W["R"] = {**TH.blank(), "start": 5}
    a["ts"] -= 960_000
    transfer.reserve(st)
    chk(TH._fund_free(D) < .01, f"{d}: 16. dakikada da öteki masa alamaz")
    TH._W["R"] = None
    chk(not transfer.desk_late(a, CLOCK["t"]) and transfer.desk_late(a, CLOCK["t"] + 901), f"{d}: süre paranın çıktığı andan sayılır")
    chk(not any(transfer.desk_late({**a, k: 1}, CLOCK["t"] + 9e4) for k in ("moved", "ordId", "clOrd", "mv", "wd_ts", "net_ts", "bought")), f"{d}: başlamış iş süreyle düşmez")
# günlük sınır para yoldayken dolarsa iş masayı yarıda bırakmaz
for w in (2, 6, 10):
    CFG["daily_max"] = 60
    st, S, D, X, R = desk("SOL", fund=50)
    a, t0 = ask(st, "g2tr", amt=20.0), total(X)
    run(st, S, D, sec=w)
    st["xfer"]["day_sum"] = 45
    run(st, S, D, sec=600)
    chk(a["stage"] == "done" and near(X.f, 0) and near(t0 - total(X), 20), f"günlük sınır {w}. sn'de doldu: para sahipsiz kalmadı")
CFG["daily_max"] = 10000
# geri dönecek para beklerken yeni gönderim: kullandığı kadarı gider, kalanı masaya döner
for amt in (5.0, 900.0):
    st, S, D, X, R = desk("SOL", fund=50)
    FAIL["v"] = "SOL çekimi kapalı"
    a = ask(st, pct=100)
    while a["stage"] == "new":
        run(st, S, D, sec=2)
    FAIL["v"] = ""
    b = ask(st, "g2tr", amt=amt)
    run(st, S, D, sec=300)
    chk(near(X.f, 0) and near(R["funded"], 45 if amt < 9 else 50, .05) and near(R["eq"], X.eq(), .05) and "give" not in R, f"düşen gönderimden sonra {amt:g}: kalan para masaya döndü")
# ikisi de düşerse ikisi de döner
st, S, D, X, R = desk("SOL", fund=50)
FAIL["v"] = "x"
a, b = ask(st, "g2m", amt=20.0), ask(st, "g2tr", amt=15.0)
run(st, S, D, sec=400)
FAIL["v"] = ""
chk(a["stage"] == b["stage"] == "failed" and near(X.f, 0) and near(R["funded"], 50, .05) and near((R.get("ext") or {}).get("amt", 0), 0), "iki gönderim de düşünce para ve bütçe tam döner")
# sonradan başarılı gönderimin düşüşü, önceki düşünce silinmez
R0 = {**T.blank(), "funded": 15.0, "realized": 0.0, "ext": {"key": [50.0, 1], "amt": 35.0}, "mv": {"way": "in", "amt": 10.0, "give": {"amt": 10.0, "cut": 10.0, "rl": 0.0, "dx": 10.0, "key": [50.0, 1]}}}
T._moved(R0, {"budget": 50.0, "start": 1, "stop_pct": 50})
chk(R0["funded"] == 25 and R0["ext"]["amt"] == 25, "gitmiş gönderimin parası Fon'dan geri tamamlanmaz")
# masaya dönen paranın sonucu okunamıyor: açık işlem kapanmaz, öğrenilince masa dolar
st, S, D, X, R = desk("SOL", fund=50)
FAIL["v"] = "x"
a = ask(st, pct=100)
while not R.get("give"):
    run(st, S, D, sec=2)
FAIL["v"], ON = "", [1]


def _lost(s, m, u, q, b, c):
    if ON and u.endswith("/transfer-state"):
        raise RuntimeError("50001: servis yok")
    r = _o(s, m, u, q, b, c)
    if ON and u.endswith("/asset/transfer"):
        raise OSError("yanıt yok")
    return r


H.Okx._do = _lost
run(st, S, D, sec=900)
chk("SOL" in X.pos and not R["dead"], "sonuç okunamazken açık işlem kapanmaz")
ON.clear()
run(st, S, D, sec=60)
chk(near(R["funded"], 50, .05) and near(R["eq"], X.eq(), .05), "sonuç öğrenilince para masaya yazılır")
H.Okx._do = _o
# beklerken masa kapatıldı, gönderim düştü: para Fon'da bu masanın parası olarak korunur
st, S, D, X, R = desk(fund=50)
ids.clear()
a = ask(st, "g2tr", amt=40.0)
ids.add(a["id"])
run(st, S, D, sec=30)
run(st, off(S), D, sec=60)
st["xfer"]["cancel"] = [a["id"]]
run(st, off(S), D, sec=60)
TH._W["R"] = {**TH.blank(), "start": 5}
chk(near(R["back"], 50) and TH._fund_free(D) < .01, "kapalı masanın dönen parasını öteki masa almaz")
TH._W["R"] = None
transfer._held = _h
# telefonun saati geri: iş ilk turda düşmez
st, S, D, X, R = desk("SOL", fund=50)
a = ask(st, "g2tr", amt=10.0)
a["ts"] -= 360_000
run(st, S, D, sec=40)
chk(a["stage"] == "done", "eski saatli istek çalışır")

# 15) 1.259.1 ikinci denetim: geri dönen para yoldayken ikinci gönderim de düşerse ikisinin parası da masaya döner
for w in range(0, 24, 2):
    st, S, D, X, R = desk("SOL", fund=50)
    ids.clear()
    _h = block(ids)
    FAIL["v"] = "x"
    a = ask(st, pct=100)
    while a["stage"] == "new":
        run(st, S, D, sec=2)
    b = ask(st, "g2tr", amt=5.0)
    ids.add(b["id"])
    while "pull" not in b:
        run(st, S, D, sec=2)
    run(st, S, D, sec=w)
    ids.clear()
    run(st, S, D, sec=300)
    FAIL["v"] = ""
    transfer._held = _h
    chk(b["stage"] == "failed" and near(X.f, 0) and near(R["funded"], 50, .05) and near((R.get("ext") or {}).get("amt", 0), 0), f"dönüş sürerken {w}. sn'de düşen ikinci gönderim: {X.f:.2f} Fon'da, bütçe {R['funded']}")
# iki gönderimden biri gidip biri düşünce açık işlemin zarar payı (USDT) aynı kalır
st, S, D, X, R = desk("SOL", fund=50)
room = lambda: T._lim(R, T._W["cfg"]) - (R["funded"] - R["eq"])
X.tick("SOL", 150 * .99)
run(st, S, D, sec=10)
r0 = room()
a = ask(st, "g2tr", amt=15.0)
run(st, S, D, sec=60)
chk(a["stage"] == "done" and near(room(), r0, .03), f"gönderimden sonra zarar payı aynı {r0} {room()}")
FAIL["v"] = "x"
b = ask(st, "g2tr", amt=8.0)
run(st, S, D, sec=120)
FAIL["v"] = ""
chk(b["stage"] == "failed" and near(X.f, 0) and near(room(), r0, .03), f"düşen ikinci gönderimden sonra da aynı {r0} {room()}")
# boş masa: "Hepsi" düştü, para dönmeden masa kapatıldı: para bu masanın bekleyen parası olur, kayıtta asılı kalmaz
st, S, D, X, R = desk(fund=50)
FAIL["v"] = "x"
a = ask(st, pct=100)
while not R.get("give"):
    run(st, S, D, sec=2)
FAIL["v"] = ""
chk(R["funded"] == 0, "Hepsi: masa boşaldı")
if R["mv"]:
    R["mv"] = None
run(st, off(S), D, sec=60)
chk(not R.get("give") and near(R["back"], 50), f"kapalı ve boş masada dönecek para bekleyene geçer {R.get('give')} {R['back']}")
# öteki masaya dönecek para bu masanın gönderiminde kullanılmaz
st, S, D, X, R = desk(fund=50)
TH._W["R"] = {**TH.blank(), "start": 5, "give": {"amt": 20.0, "cut": 20.0, "rl": 0.0, "dx": 20.0, "key": [20.0, 5], "ts": CLOCK["t"]}}
X.f += 20
a = ask(st, "g2tr", amt=30.0)
run(st, S, D, sec=40)
TH._W["R"] = None
chk(a["stage"] == "done" and near(a["pull"], 30) and near(X.f, 20), f"öteki masaya dönecek para korunur {a.get('pull')} {X.f}")
# bekleyen gönderimin İşlem'deki parası da sayılır
st, S, D, X, R = desk(fund=50)
X.t += 20
ids.clear()
_h = block(ids)
a = ask(st, "g2m", amt=20.0)
a.pop("desk")
ids.add(a["id"])
b = ask(st, "g2tr", pct=100)
run(st, S, D, sec=40)
transfer._held = _h
chk(b["stage"] == "done" and near(b["amt"], 50), f"bekleyen gönderimin İşlem'deki 20 USDT'si ikinciye gitmez {b['amt']}")

# 16) gerçek iş döngüsü (_run_jobs): masadan alınan para Fon'da 15 dakikadan uzun beklemez, başlamış iş süreyle düşmez
class Ex0:
    ok = True
    def __init__(s): s.back = []
    def chain(s): return "a", .1, 1.0
    def funding(s, c, total=False): return 0.0
    def trading(s, c): return 0.0
    def move(s, *a): s.back.append(a)


_p, _a, _s = transfer._prepare, transfer._already, transfer._send
transfer._already, transfer._send = lambda *a: False, lambda *a: SENT.append("x")
transfer._prepare = lambda ex, side, amt, job, X, st: job.update(msg="bekliyor") or False
now = CLOCK["t"]
for d in ("g2tr", "g2k"):
    for extra, age, want in (({}, 60, "new"), ({}, 901, "failed"), ({"locked": True}, 901, "failed"), ({"locked": True, "mv": {"t": {"f0": 0, "ok": True}}}, 901, "failed"),
                             ({"mv": {"t": {"f0": 0, "ok": True}}}, 600, "new"), ({"desk": ""}, 901, "new"), ({"desk": "", "locked": True}, 90000, "new")):
        SENT.clear()
        q = {"id": "z", "dir": d, "amt": 5.0, "src": "bos", "desk": "k", "ts": int((now - age - 400) * 1000), "stage": "new", "msg": "", "pull": 5.0, "pull_ts": now - age, **extra}
        transfer._run_jobs({"jobs": [q], "log": [], "day_sum": 0}, {"g": Ex0(), "tr": types.SimpleNamespace(ok=False)}, CFG, {}, N(), now)
        chk(q["stage"] == want and not SENT, f"{d} {extra} {age} sn: {q['stage']} {q['msg']}")
transfer._prepare, transfer._already, transfer._send = _p, _a, _s

builtins.print(f"{ok} geçti" + (f", {len(bad)} KALDI" if bad else ""))
sys.exit(1 if bad else 0)
