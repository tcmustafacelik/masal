"""1.219.0 · Al-kaç açıkken borsadaki stop Al-kaç'ın yüzdesini izler (Spot, Global, eldeki Futures / Hisse / Atılım işlemleri), stop
hiçbir an kalkmaz, kullanıcının elle koyduğu emre dokunulmaz; Ayarlar iki cihazda açıkken birbirini ezmez. python3 tools/test_1219.py"""
import contextlib, io, json, os, subprocess, sys, time
KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, KOK)
g = {"__file__": os.path.join(KOK, "tools", "test_1218.py"), "__name__": "ortak"}
bas = open(g["__file__"], encoding="utf-8").read().split("out = io.StringIO()")[0]
with contextlib.redirect_stdout(io.StringIO()):
    exec(compile(bas, "test_1218_bas", "exec"), g)  # sahte OKX, saat ve futures döngüsü
from bot import alkac, deneme as T, gspot, kaldirac_gercek as K, live as LV, okx
CLOCK, B, ayar, yeni, tur, ac, algo, P = (g[k] for k in ("CLOCK", "B", "ayar", "yeni", "tur", "ac", "algo", "P"))
ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


def yakin(a, b, t=1e-6):
    return a is not None and abs(a / b - 1) < t


AK = {"alkac": {"on": True, "d": {}}}
KAPALI = {"alkac": {"on": True, "d": {"global": False, "spot": False}}}
alkac.fix({"alkac": {"on": True, "fix": 1, "desk_fix": 1}})
out = io.StringIO()
with contextlib.redirect_stdout(out):
    # 1) Global: yer
    c = {"stop": 0.10, "_state": AK}
    pos = {"lots": [{"qty": 1.0, "cost": 100.0}, {"qty": 1.0, "cost": 90.0}]}  # ortalama 95
    ak = 95 * (1 - .016) * (1 - .004)
    eski = 95 * .9 * .99
    chk(yakin(gspot._guard_want(c, pos, 95.0)[1], ak), "Global: stop Al-kaç yüzdesinin hemen altında, ortalamadan")
    chk(ak < 95 * (1 - .016), "bot kendi yüzdesinde önce satar")
    chk(yakin(gspot._guard_want({**c, "_state": KAPALI}, pos, 95.0)[1], eski) and yakin(gspot._guard_want({**c, "_state": None}, pos)[1], eski), "Al-kaç kapalı: eski yer")
    chk(len(gspot._guard_want(c, pos, 93.0)) == 3 and len(gspot._guard_want(c, pos, None)) == 3, "fiyat yeni yeri geçmişse / bilinmiyorsa taşınmaz")
    alkac.fix({"alkac": {"on": True, "fix": 1, "desk_fix": 1, "r": {"global": {"sl": 12}, "spot": {"sl": 12}}}})
    chk(yakin(gspot._guard_want(c, pos, 95.0)[1], 95 * .88 * .99), "ekrandaki yüzde geçerli (eski stoptan geniş olsa da), pay en çok %1")
    alkac.fix({"alkac": {"on": True, "fix": 1, "desk_fix": 1}})

    # 2) Global: işçiye giden iş ve borsa adımı
    I = "ZZZ-USDT"
    gspot._INST[I], gspot._TICK[I] = (0.001, 0.001), 0.0001
    gspot._start_worker = lambda: None
    isler = []
    gspot._Q = type("Q", (), {"put": lambda s, x: isler.append(x)})()
    R = {"positions": {I: pos}, "pending": {}, "guard": {I: {"id": "a1", "cl": "x", "qty": 2 * .999, "px": eski}}, "log": []}

    def esit(c, bid):
        isler.clear()
        R["gpend"] = {}
        gspot._guard_sync(R, c, int(time.time() * 1000), bid)
        return isler[0] if isler else None
    chk(yakin(esit(c, {I: 95.0})["want"][1], ak), "Al-kaç açılınca duran stop taşınır")
    chk(esit(c, {I: 93.0}) is None and esit(c, {}) is None, "taşınamıyorsa duran stop kalır")
    R["guard"][I]["px"] = ak
    chk(esit(c, {I: 95.0}) is None and esit(c, {I: 93.4}) is None, "yerindeyken emir yok; fiyat inince eski yere dönmez")
    alkac.fix({"alkac": {"on": True, "fix": 1, "desk_fix": 1, "r": {"global": {"sl": 1.7}}}})
    chk(esit(c, {I: 95.0}) is not None, "0,1 puanlık kural değişikliği de borsaya geçer")
    alkac.fix({"alkac": {"on": True, "fix": 1, "desk_fix": 1}})
    chk(yakin(esit({**c, "_state": KAPALI}, {I: 95.0})["want"][1], eski), "Al-kaç kapanınca eski yerine döner")
    R["guard"] = {}
    chk(yakin(esit(c, {I: 93.0})["want"][1], eski), "stop yokken fiyat geçmişse eski yer denenir (stopsuz kalmaz)")

    class Ex:
        def __init__(s, ret=None):
            s.a, s.n, s.ret = {"a1": {"algoId": "a1", "algoClOrdId": "x", "state": "live", "px": eski}}, 1, ret

        def req(s, m, p, b=None):
            if m == "GET":
                k = p.split("=")[-1]
                r = [a for a in s.a.values() if k in (a["algoId"], a["algoClOrdId"])]
                if not r:
                    raise RuntimeError("51603: yok")
                return r
            if p.endswith("amend-algos"):  # bu testler kaldır-koy yolunu sınar; yerinde taşıma: tools/test_1220.py
                raise RuntimeError("1: 51000 ret")
            if p.endswith("cancel-algos"):
                s.a.pop(b[0]["algoId"])
                return [{}]
            if s.ret and abs(float(b["slTriggerPx"]) - s.ret[0]) < .01:
                raise s.ret[1]
            s.n += 1
            s.a[f"a{s.n}"] = {"algoId": f"a{s.n}", "algoClOrdId": b["algoClOrdId"], "state": "live", "px": float(b["slTriggerPx"])}
            return [{"algoId": f"a{s.n}"}]
    gspot.time = type("Z", (), {"time": time.time, "sleep": lambda s: None, "monotonic": time.monotonic})
    is_ = {"inst": I, "act": "guard", "old": {"id": "a1", "cl": "x", "px": eski, "qty": 1.998}, "want": (1.998, ak), "gcl": "y"}
    E1 = Ex()
    r = gspot._guard_job(E1, is_)
    chk(len(E1.a) == 1 and yakin(r["guard"]["px"], ak) and "back" not in r, "borsada tek stop, yeni yerde")
    E1 = Ex((ak, RuntimeError("51280: tetik fiyatı son fiyattan küçük olmalı")))
    r = gspot._guard_job(E1, is_)
    chk(len(E1.a) == 1 and yakin(r["guard"]["px"], eski) and r.get("back"), "yeni yer reddedilirse stop eski yerine konur")
    gspot._RES[:] = [{**is_, **r}]
    R = {"positions": {I: pos}, "pending": {}, "guard": {I: is_["old"]}, "log": []}
    gspot._apply_results(R)
    chk(yakin(R["guard"][I]["px"], eski) and R["gcool"][I] > time.time() * 1000 + 200_000, "5 dk sonra yeniden denenir")

    E1 = Ex((ak, RuntimeError("1: All operations failed 51008 yetersiz")))
    E1.kac = 0
    asil = E1.req

    def gecse(m, p, b=None):
        if p.endswith("order-algo") and m == "POST":
            E1.kac += 1
            if E1.kac == 3:
                E1.ret = None
        return asil(m, p, b)
    E1.req = gecse
    r = gspot._guard_job(E1, is_)
    chk(yakin(r["guard"]["px"], ak) and E1.kac == 3, "Global: coin geç serbest kalırsa birkaç kez denenir")
    E1 = Ex()
    E1.req = lambda m, p, b=None, r=E1.req: (_ for _ in ()).throw(RuntimeError("1: 51000 ret")) if p.endswith("order-algo") and m == "POST" else r(m, p, b)
    r = gspot._guard_job(E1, is_)
    gspot._RES[:] = [{**is_, **r}]
    R = {"positions": {I: pos}, "pending": {}, "guard": {I: is_["old"]}, "log": []}
    gspot._apply_results(R)
    chk(r["ok"] is False and R["gcool"][I] < time.time() * 1000 + 30_000, "Global: stop kalmadıysa 20 sn sonra yeniden denenir")

    E1 = Ex()
    E1.req = lambda m, p, b=None, r=E1.req: (_ for _ in ()).throw(OSError("zaman aşımı")) if m == "GET" and not E1.a else r(m, p, b)
    chk(gspot._guard_job(E1, is_).get("bare") and not E1.a, "Global: iptalden sonra yanıt kaybolursa 5 dk beklenmez")
    import importlib.util
    sp = importlib.util.spec_from_file_location("bot.transfer_asil", os.path.join(KOK, "bot", "transfer.py"))
    transfer = importlib.util.module_from_spec(sp)  # düzenek bot.transfer.Ex'i sahtesiyle değiştirir: gerçeği ayrıca yüklenir
    sp.loader.exec_module(transfer)
    X = transfer.Ex.__new__(transfer.Ex)
    X.base, X.key, X.sec, X.pas = "http://x", "k", "s", "p"
    yan = {"code": "1", "msg": "All operations failed", "data": [{"sCode": "51280", "sMsg": "SL trigger price"}]}
    pc, uo = transfer._pace, transfer.urllib.request.urlopen
    transfer._pace, transfer.urllib.request.urlopen = lambda *a: None, lambda *a, **k: contextlib.closing(io.BytesIO(json.dumps(yan).encode()))
    try:
        X.req("POST", "/x", {})
    except RuntimeError as e:
        chk("51280" in str(e) and gspot._rejected(e), f"borsanın asıl ret kodu kaybolmaz {e}")
    transfer._pace, transfer.urllib.request.urlopen = pc, uo

    # 3) Spot
    okx.tl_factor = lambda i: 40.0 if i.endswith("USDT") else 1.0

    class Api:
        def __init__(s): s.a, s.n, s.ret, s.bos = {}, 0, None, 0
        def protect(s, inst, qty, tp=None, sl=None):
            if s.ret and s.ret(sl):
                raise RuntimeError("OKX 1/51280: ret")
            s.n += 1
            s.a[f"s{s.n}"] = (qty, tp, sl)
            return f"s{s.n}"
        def cancel_algos(s, it):
            for a, _ in it:
                del s.a[a]
        def pending_algo_ids(s): return set(s.a)
        def amend(s, *a): return False

    def spot(ak, lots=((1.0, 100.0), (2.0, 91.0)), cfg=None):
        st = {"key": "grid", "cash": 0.0, "positions": {I: {"lots": [{"qty": q, "entry": e * 40, "entry_q": e, "cost": q * e * 40, "ts": 1, "algo": None} for q, e in lots]}}, "ak": ak, "day": {}, "trades": [], "last_prices": {}}
        L = LV.LivePortfolio.__new__(LV.LivePortfolio)
        L.s, L.armed, L.api, L.log, L.notifier, L.cfg, L.risk = st, True, Api(), [], None, {"stop": .07, "lot_tp": .018, "pos_tp": 0, "trail": False, **(cfg or {})}, {"stop_loss": .05}
        L._note = lambda ts, m: L.log.append(m)
        return L
    eskiler = lambda L: [tuple(round(x, 6) for x in v) for v in sorted(L.api.a.values())] == [(1.0, 101.8, 93.0), (2.0, round(91 * 1.018, 6), round(91 * .93, 6))]
    okx.BID[I] = 94 * 40.0
    okx.BID_T["v"] = time.monotonic() + 999
    LV.time = type("Z", (), {"time": time.time, "monotonic": time.monotonic, "sleep": lambda s: None})
    ort = (100 + 182) / 3
    ys = ort * (1 - .016) * (1 - .004)
    L = spot(False)
    L.reconcile()
    chk(eskiler(L), "Al-kaç kapalı: kademe başına eski koruma")
    L.s["ak"] = True
    L.reconcile()
    v = list(L.api.a.values())
    chk(len(v) == 2 and all(x[1] is None and yakin(x[2], ys) for x in v), f"Spot: bütün kademelerin stopu ortalamadan Al-kaç yerinde, kademe kâr emri yok {v}")
    n = L.api.n
    L.reconcile()
    okx.BID[I] = 92.0 * 40
    L.reconcile()
    chk(L.api.n == n, "yerindeyken ve fiyat inince emir oynamaz")
    okx.BID[I] = 94 * 40.0
    L.s["ak"] = False
    L.reconcile()
    chk(eskiler(L), "Al-kaç kapanınca eski koruma geri gelir")
    L.s["ak"], okx.BID[I] = True, 92.0 * 40
    n = L.api.n
    L.reconcile()
    chk(L.api.n == n and len(L.api.a) == 2, "fiyat yeni yeri geçmişse duran emirler kalır")
    okx.BID.pop(I)
    L.reconcile()
    chk(L.api.n == n, "fiyat bilinmiyorsa taşınmaz")
    okx.BID[I] = 94 * 40.0
    L.api.ret = lambda sl: yakin(sl, ys)
    L.reconcile()
    chk(len(L.api.a) == 2 and all(l["algo"] for l in L.s["positions"][I]["lots"]), "borsa yeni yeri reddederse eski yer kurulur, kademe stopsuz kalmaz")
    n = L.api.n
    L.reconcile()
    chk(L.api.n == n, "red sonrası her turda yeniden denenmez")

    L = spot(True)
    L.reconcile()
    kur = okx.tl_factor
    okx.tl_factor = lambda i: 40.04
    okx.BID[I] = 94 * 40.04
    n = L.api.n
    L.reconcile()
    chk(L.api.n == n, "küçük kur oynaması emri oynatmaz")
    okx.tl_factor = lambda i: 41.0
    L.reconcile()
    chk(all(yakin(x[2], ys * 40 / 41) for x in L.api.a.values()), "kur çok kaydıysa stop TL maliyetini izler (kârdaki coin borsada satılmaz)")
    def yok(i): raise ValueError("kur yok")
    okx.tl_factor = yok
    L2 = spot(True)
    L2.reconcile()
    L.reconcile()
    chk(eskiler(L2) and len(L.api.a) == 2, "kur okunamazsa yeni kademe eski korumasını alır, kayıt işleri durmaz")
    okx.tl_factor, okx.BID[I] = kur, 94 * 40.0
    okx.BID_T["v"] = time.monotonic() - 20
    n = L2.api.n
    L2.reconcile()
    chk(L2.api.n == n, "bayat fiyatla taşınmaz")
    okx.BID_T["v"] = time.monotonic() + 999
    kac = [2]
    def gec(sl):
        kac[0] -= 1
        if kac[0] >= 0:
            raise RuntimeError("OKX 1/51008: bakiye yetersiz")
    L2.api.ret = gec
    L2.reconcile()
    chk(len(L2.api.a) == 2 and all(yakin(x[2], ys) for x in L2.api.a.values()), "coin geç serbest kalırsa birkaç kez denenir")

    # 3b) Al-kaç açıkken anlık fiyat her turda okunur; bayat fiyat kalmaz, olmayan satış her turda denenmez
    from bot import alkac_trade, run
    fiyat, say = [94 * 40.0], []

    def liste():
        say.append(1)
        if not fiyat[0]:
            raise OSError("ağ")
        okx.BID[I] = fiyat[0]
        return {I: fiyat[0]}
    asil, okx.prices_tl = okx.prices_tl, liste
    sat = []
    L = spot(True)
    L._sell_lots = lambda ts, i, px, l, why: sat.append((px, why))
    L._can_open = lambda: False

    def spot_tur():
        run._PX["v"] = None
        try:
            run._ak_prices(L)
            alkac_trade.spot(L, {}, AK)
        except OSError:
            pass
    alkac.since = (lambda f: lambda s, d: time.time())(alkac.since)
    okx.BID.clear()
    spot_tur()
    fiyat[0] = 85 * 40.0
    spot_tur()
    spot_tur()
    chk(len(say) == 3 and sat == [(3400.0, "Al-kaç zarar")], f"Spot: anlık zararda satılır, olmayan satış 15 sn bekler {sat}")
    fiyat[0] = 0
    spot_tur()
    chk(I not in okx.BID, "fiyat okunamazsa eskisi kullanılmaz")
    L = spot(False)
    say.clear()
    run._ak_prices(L)
    chk(not say, "Al-kaç kapalıyken ek okuma yok")
    src = open(os.path.join(KOK, "bot", "run.py"), encoding="utf-8").read()
    chk("_ak_prices(live)\n        if live.s[\"ak\"]:" in src, "turda çağrılır")
    okx.prices_tl = asil

    okx.BID["YOK-EUR"], tk, ks = 5.0, okx.tickers, okx.rate
    okx.tickers, okx.note_rates = (lambda fast=False: [{"instId": "A-TRY", "last": "2", "bidPx": "2", "askPx": "2.1"}]), (lambda r: None)
    okx.rate = lambda q: 1.0
    okx.prices_tl()
    okx.tickers, okx.rate = tk, ks
    chk("YOK-EUR" not in okx.BID and okx.BID["A-TRY"] == 2.0, "listede olmayan coinin eski fiyatı taze sayılmaz")

    # 4) Futures / Atılım: borsadaki emrin taşınması
    class Vex:
        """Sahte vadeli emir defteri; stopun kalktığı anı sayar."""
        def __init__(s, rows, tek=False):
            s.al, s.n, s.log, s.bare, s.tek = {r["algoId"]: {"tdMode": "isolated", **r} for r in rows}, 0, [], 0, tek

        def req(s, m, p, b=None):
            if "orders-algo-pending" in p:
                t = p.split("ordType=")[1]
                return [dict(a) for a in s.al.values() if a.get("ordType", "oco") == t]
            u = p.split("/")[-1]
            s.log.append(u)
            if u == "cancel-algos":
                for x in b:
                    s.al.pop(x["algoId"])
                s.bare += not any(a.get("slTriggerPx") for a in s.al.values())
            elif u == "amend-algos":
                s.al[b["algoId"]].update(slTriggerPx=b["newSlTriggerPx"], tpTriggerPx=b["newTpTriggerPx"])
            elif u == "order-algo":
                if s.tek and s.al:
                    raise RuntimeError("51000: ikinci koruma olmaz")
                s.n += 1
                s.al[f"y{s.n}"] = {k: b.get(k) for k in ("tdMode", "ordType", "closeFraction", "slTriggerPx", "tpTriggerPx")} | {"algoId": f"y{s.n}"}
            return [{}]

    def masa(rows, **k):
        D = K._Desk.__new__(K._Desk)
        D.ex, D.spec, D.pos_mode, D.mm = Vex(rows, **k), {"BTC-USDT-SWAP": {"tickSz": .1}}, "net_mode", {"BTC": "isolated"}
        return D
    yer = lambda D: sorted((float(a.get("slTriggerPx") or 0), float(a.get("tpTriggerPx") or 0)) for a in D.ex.al.values())
    bot = {"algoId": "b", "sz": "5", "slTriggerPx": "95", "tpTriggerPx": "110"}
    D = masa([bot])
    chk(D.retarget("BTC", 1, [95., 110.], [97.8, 103.5], 5) is True and D.ex.log == ["amend-algos"] and yer(D) == [(97.8, 103.5)], "tek emir yerinde değişir (iptal yok)")
    D = masa([bot, {"algoId": "ben", "ordType": "conditional", "sz": "5", "slTriggerPx": "90"}])
    D.retarget("BTC", 1, [95., 110.], [97.8, 103.5], 5)
    chk(yer(D) == [(90., 0.), (97.8, 103.5)] and D.ex.log == ["amend-algos"], "kullanıcının ek emri durur")
    D = masa([{"algoId": "ben", "sz": "5", "slTriggerPx": "93", "tpTriggerPx": "120"}])
    chk(D.retarget("BTC", 1, [95., 110.], [97.8, 103.5], 5) is False and D.ex.log == [], "tanınmayan emre dokunulmaz")
    D = masa([{**bot, "sz": "3"}, {"algoId": "k", "ordType": "conditional", "closeFraction": "1", "slTriggerPx": "95"}])
    D.retarget("BTC", 1, [95., 110.], [97.8, 103.5], 5)
    chk(yer(D) == [(97.8, 103.5)] and D.ex.log == ["order-algo", "cancel-algos"] and D.ex.bare == 0, "eksik miktarlı emirler: önce yenisi konur, sonra eskiler kalkar")
    D.retarget("BTC", 1, [95., 110.], [97.8, 103.5], 5)
    chk(D.ex.log == ["order-algo", "cancel-algos"], "yerindeyse emir yok")
    D = masa([{**bot, "sz": "3"}], tek=True)
    D.retarget("BTC", 1, [95., 110.], [97.8, 103.5], 5)
    chk(yer(D) == [(97.8, 103.5)], "borsa ikinciyi almazsa iptal edip hemen kurar")
    for kod, kalan in (("51280", [(95., 110.)]), ("51000", [(95., 0.)])):
        D = masa([{**bot, "sz": "3"}])
        D.ex.req = lambda m, u, b=None, r=D.ex.req, k=kod: (_ for _ in ()).throw(RuntimeError(k + ": ret")) if b and "order-algo" in u and b.get("ordType") == "oco" else r(m, u, b)
        try:
            D.retarget("BTC", 1, [95., 110.], [97.8, 103.5], 5)
            chk(False, "hata yükselmeli")
        except RuntimeError:
            chk(yer(D) == kalan, f"{kod}: yeni yer reddedilirse stop eski yerinde {yer(D)}")
    D = masa([{**bot, "slTriggerPx": "95.1", "tpTriggerPx": "109.9"}])
    chk(D.retarget("BTC", 1, [95.02, 109.97], [97.8, 103.5], 5) is True and yer(D) == [(97.8, 103.5)], "fiyat adımına yuvarlanmış kendi emri tanınır")
    for benim in ("99", "102"):
        D = masa([{**bot, "slTriggerPx": benim}])
        chk(D.retarget("BTC", 1, [95., 110.], [97.8, 103.5], 5) is False and D.ex.log == [], "kullanıcının elle sıkılaştırdığı stop gevşemez")
    D = masa([])
    chk(D.retarget("BTC", 1, [95., 110.], [97.8, 103.5], 5) and yer(D) == [(97.8, 103.5)], "hiç emir yoksa koruma kurulur")

    rl = lambda c: {"sl": .022, "tp": .035}

    def oyna(D, desk=K.ak_put, **k):
        R = {"log": [], "err": "", "pos": {"BTC": {"side": 1, "entry": 100., "now": 101., "stop": 95., "tp": 110., "lev": 3, "contracts": 5, **k}}}
        K.ak_moves(D, R, rl, lambda c, p: desk(D, R, c, p))
        return R, R["pos"]["BTC"]
    for desk, ad in ((K.ak_put, "Futures"), (T._reprot, "Atılım")):
        D = masa([bot])
        R, p = oyna(D, desk)
        chk(yer(D) == [(97.8, 103.5)] and yakin(p["stop"], 97.8) and any("uygulandı" in x[2] for x in R["log"]), f"{ad}: eski stratejinin işlemi Al-kaç yerine taşınır")
        K.ak_moves(D, R, rl, lambda c, p: desk(D, R, c, p))
        chk(len(D.ex.log) == 1, f"{ad}: bir kez")
        K.ak_off(R)
        K.ak_moves(D, R, rl, lambda c, p: desk(D, R, c, p))
        chk(len(D.ex.log) == 1 and p.get("ak_v"), f"{ad}: kapatıp açınca zaten yerindeyse emir yok")
        D = masa([bot])
        D.ex.req = lambda m, u, b=None, r=D.ex.req: (_ for _ in ()).throw(OSError("ağ")) if m == "POST" else r(m, u, b)
        R, p = oyna(D, desk)
        chk(p["stop"] == 95. and p["ak_r"] is None and p["ak_next"] > K.time.time() and yer(D) == [(95., 110.)], f"{ad}: taşınamazsa kayıt eski yerde, 1 dk sonra yeniden")
        D = masa([{"algoId": "ben", "sz": "5", "slTriggerPx": "93", "tpTriggerPx": "120"}])
        R, p = oyna(D, desk)
        K.ak_moves(D, R, rl, lambda c, p: desk(D, R, c, p))
        chk((p["stop"], p["tp"]) == (95., 110.) and D.ex.log == [] and sum("dokunulmadı" in x[2] for x in R["log"]) == 1, f"{ad}: tanınmayan emir bir kez söylenir")
    D = masa([{**bot, "slTriggerPx": "101"}])
    R, p = oyna(D, stop=101., now=102.)
    chk(yer(D) == [(101., 103.5)] and p["stop"] == 101., "kâra geçmiş stop gevşemez, yalnız hedef taşınır")
    D = masa([bot])
    chk(oyna(D, now=97.)[1]["stop"] == 95. and oyna(D, now=104.)[1]["stop"] == 95. and oyna(D, hand=True)[1]["stop"] == 95. and D.ex.log == [], "fiyat yeni yeri geçmişse / elle pozisyonda dokunulmaz")
    chk(oyna(D, lev=40)[1]["stop"] == 95. and D.ex.log == [], "tasfiyeye yakın stop taşınmaz")
    D = masa([{**bot, "slTriggerPx": "105"}])
    chk(yakin(oyna(D, side=-1, now=99., stop=105., tp=90.)[1]["stop"], 102.2) or not D.ex.log, "kısa yön")
    D = masa([{**bot, "slTriggerPx": "105", "tpTriggerPx": "90"}])
    oyna(D, side=-1, now=99., stop=105., tp=90.)
    chk(yer(D) == [(102.2, 96.5)], "kısa yön: stop üstte, hedef altta")
    # stop kaldı ama kâr al kurulamadı (Atılım): kayıt doğru görünse de yeniden kurulur
    D = masa([])
    asil = D.ex.req
    D.ex.req = lambda m, u, b=None: (_ for _ in ()).throw(RuntimeError("51000: ret")) if b and "order-algo" in u and b.get("ordType") == "oco" else asil(m, u, b)
    R, p = oyna(D, T._reprot)
    chk(yer(D) == [(97.8, 0.)], "kâr al reddedilirse yalnız stop konur")
    D.ex.req, p["ak_next"] = asil, 0
    K.ak_moves(D, R, rl, lambda c, p: T._reprot(D, R, c, p))
    chk(yer(D) == [(97.8, 103.5)] and D.ex.bare == 0, "sonraki denemede kâr al da kurulur")

    # 5) gerçek futures döngüsü: Al-kaç kapalıyken açılan işlem, açılınca taşınır; kapatınca kalır
    S, st = ayar(d={"fut": False}), yeni()
    tur(st, S, c={})
    ac(st, S, 1200.0, "eski kural")
    once = algo()
    chk("ak_r" not in P(), "kapalıyken kural notu yok")
    S["alkac"]["d"] = {}
    tur(st, S, n=2)
    chk(algo() == {"sl": 88020.0, "tp": 93150.0} and algo() != once, f"döngüde taşınır {algo()}")
    S["alkac"]["d"] = {"fut": False}
    tur(st, S, n=2)
    chk(algo() == {"sl": 88020.0, "tp": 93150.0} and "ak_r" not in P(), "kapatınca borsadaki yer kalır, not silinir")

# 6) Ayarlar iki cihazda
JS = """const M=require(process.argv[1])(undefined,{masal_pw:'x'});
const r=M.run(`(async()=>{const J=x=>JSON.parse(JSON.stringify(x));${process.argv[2]}})()`);r.then(x=>console.log(JSON.stringify(x))).catch(e=>{console.error(e);process.exit(1)})"""


def ekran(kod):
    r = subprocess.run(["node", "-e", JS, os.path.join(KOK, "tools", "ekran_dene.cjs"), kod], capture_output=True, text=True, timeout=60)
    return json.loads(r.stdout.strip().split("\n")[-1]) if r.returncode == 0 and r.stdout.strip() else r.stderr[-600:]


ORTAK = """token='t';let D=%s,put=0;cloudGet=async()=>[J(D),'s'];cloudPut=async o=>{put++;if(put===%d){%s;return{status:409,ok:false}}D=J(o);return{ok:true,status:200}};renderForm=()=>{};render=()=>{};toast=t=>{globalThis.TT=t};
const ac=()=>{origRaw=J(D);orig=J(D);orig.grid={use_pct:40,...orig.grid};orig.alkac={on:true,fix:1,desk_fix:1,...orig.alkac};draft=J(orig)};const AKS=o=>AK_DESKS.filter(x=>akIn(o,x)).join();"""
ILK = "{alkac:{on:true,fix:1,desk_fix:1},grid:{step_pct:3},risk:{a:1,b:2},l:[1,2],notify:{topic:{enc:1,salt:'a',ct:'b'}}}"


def cih(kod, ilk=ILK, cak=0, ara=""):
    return ekran(ORTAK % (ilk, cak, ara) + kod)


r = cih("ac();D.alkac.d={spot:false,global:true,fut:true,atilim:true,simya:true};D.risk.b=5;D.l=[9];D.notify.topic={enc:1,salt:'c',ct:'d'};D.yeni=7;akToggle('atilim');draft.risk.a=3;await save_();return [AKS(D),D.risk,D.l,D.notify.topic.ct,D.yeni,D.grid,JSON.stringify(orig)===JSON.stringify(clean(draft))]")
chk(r == ["global,ahis,simya", {"a": 3, "b": 5}, [9], "d", 7, {"use_pct": 40, "step_pct": 3}, True], f"iki cihazın değişikliği de kalır {r}")
r = cih("ac();D.alkac.d={spot:false,global:true,fut:true,atilim:true,simya:true};akToggle('spot');akToggle('spot');akToggle('global');await save_();return AKS(D)")
chk(r == "atilim,ahis,simya", f"dokunulup geri alınan anahtar değişmiş sayılmaz {r}")
r = cih("ac();for(const x of AK_DESKS)if(x!=='simya')akToggle(x==='global'?'global':x);D.alkac.d={spot:true,global:true,fut:true,atilim:true,simya:false};await save_();return [AKS(D),D.alkac.on]")
chk(r == ["", False], f"birlikte hepsi kapandıysa mod kapanır {r}")
r = cih("ac();D.risk.a=8;draft.risk.a=3;await save_();return D.risk.a")
chk(r == 3, "aynı alan iki yerde değiştiyse son kaydeden geçerli")
r = cih("ac();draft.risk.a=3;await save_();return [D.risk,D.l,AKS(D),put]", cak=1, ara="D.risk.b=6;D.alkac.d={spot:false}")
chk(r == [{"a": 3, "b": 6}, [1, 2], "global,atilim,ahis,simya", 2], f"çakışmada güncel dosyayla birleşir {r}")
r = cih("ac();D.risk.b=5;draft.risk.a=9;const k=J(orig);k.paused=true;await save(k,'x',true);const a=J(D);await save_();return [a.risk,a.paused,D.risk,D.paused]")
chk(r == [{"a": 1, "b": 5}, True, {"a": 9, "b": 5}, True], f"tek düğme kaydı taslağı da öteki cihazı da bozmaz {r}")
r = cih("ac();D.alkac.r={fut:{sl:3}};(draft.alkac.r={fut:{tp:5}});await save_();return D.alkac.r")
chk(r == {"fut": {"sl": 3, "tp": 5}} or r == {"fut": {"tp": 5, "sl": 3}}, f"kural alanları ayrı ayrı birleşir {r}")
r = cih("ac();D.alkac.r=undefined;D=J(D);draft.risk.a=2;await save_();return [D.alkac.r===undefined,D.risk.a]", ilk="{alkac:{on:true,fix:1,desk_fix:1,r:{fut:{sl:3}}},risk:{a:1}}")
chk(r == [True, 2], f"öteki cihazda silinen alan geri gelmez {r}")
r = cih("ac();const tam=J(D);const cg=cloudGet;pw='x';cloudGet=async()=>[{lang:'tr'},'s'];draft.risk.a=2;await save_();return [D.risk,D.l]")
chk(r == [{"a": 2, "b": 2}, [1, 2]], f"şifresiz gelen dosya ayarları silmez {r}")
r = cih("ac();delete D.alkac.r;const k=J(orig);k.paused=true;await save(k,'x',true);await save_();return D.alkac.r===undefined", ilk="{alkac:{on:true,fix:1,desk_fix:1,r:{fut:{sl:9}}},risk:{a:1}}")
chk(r is True, f"öteki cihazda varsayılana dönen kural hızlı kayıttan sonra geri gelmez {r}")
r = cih("D.paused=true;ac();D.paused=false;const k=J(orig);k.liquidate=5;k.paused=true;await save(k,'x');return [D.paused,D.liquidate]")
chk(r == [True, 5], f"Hepsini sat botu durdurur, öteki cihaz arada açmış olsa da {r}")
r = cih("ac();await cloudPatch(o=>{o.risk.b=7},'x');D.risk.b=2;draft.risk.a=4;await save_();return D.risk")
chk(r == {"a": 4, "b": 2}, f"tek dokunuşluk kayıttan sonra öteki cihazın değişikliği kalır {r}")
r = cih("ac();const n=J(D);draft.risk.a=2;await save_();return Object.keys(D).length>=Object.keys(n).length&&D.grid.use_pct===40")
chk(r is True, "tek cihazda davranış aynı")

print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
