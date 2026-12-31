"""1.220.0 · Global ve Spot'ta borsa stopu kaldırılmadan yerinde taşınır; ters pozisyon izni masa başına; gidemeyen bildirimler
sonraki oturuma geçer ve tek mesajda gider. python3 tools/test_1220.py"""
import contextlib, io, json, os, re, subprocess, sys, time
KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, KOK)
from bot import alkac, alkac_trade, config, gspot, live as LV, notify, okx
ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


yakin = lambda a, b, t=1e-6: bool(a) and abs(a / b - 1) < t
Z = type("Z", (), {"time": time.time, "monotonic": time.monotonic, "sleep": lambda s: None})
gspot.time = LV.time = Z
I = "ZZZ-USDT"
gspot._INST[I], gspot._TICK[I] = (0.001, 0.001), 0.0001
out = io.StringIO()
with contextlib.redirect_stdout(out):
    # 1) Global
    class Ex:
        def __init__(s, **k):
            s.a = {"algoId": "a1", "algoClOrdId": "x", "state": "live", "slTriggerPx": "85"}
            s.log, s.hata, s.gec, s.yeni = [], k.get("hata"), k.get("gec", 0), None

        def req(s, m, p, b=None):
            if m == "GET":
                if s.yeni and s.gec <= 0:
                    s.a["slTriggerPx"], s.yeni = s.yeni, None
                s.gec -= 1
                if "algoId=a1" not in p:
                    raise RuntimeError("51603: yok")
                return [dict(s.a)]
            u = p.split("/")[-1]
            s.log.append(u)
            if u == "amend-algos":
                if isinstance(s.hata, RuntimeError):
                    raise s.hata
                s.yeni = b["newSlTriggerPx"]
                if s.hata:
                    raise s.hata
                return [{}]
            if u == "cancel-algos":
                s.a["state"] = "canceled"
                return [{}]
            return [{"algoId": "a2"}]
    job = lambda q=1.0, **k: {"inst": I, "act": "guard", "old": {"id": "a1", "cl": "x", "px": 85.0, "qty": 1.0, **k}, "want": (q, 93.12345), "gcl": "y"}
    E = Ex()
    r = gspot._guard_job(E, job())
    chk(E.log == ["amend-algos"] and E.a["slTriggerPx"] == "93.1234" and r["guard"] == {"id": "a1", "cl": "x", "px": 93.12345, "qty": 1.0} and "back" not in r, f"stop yerinde taşınır {E.log} {r}")
    E = Ex(gec=2)
    chk(gspot._guard_job(E, job())["guard"]["id"] == "a1" and E.log == ["amend-algos"], "borsa geç yansıtsa da ikinci emir yok")
    E = Ex(hata=OSError("yanıt yok"))
    chk(gspot._guard_job(E, job())["guard"]["px"] == 93.12345 and E.log == ["amend-algos"], "yanıt kaybolur ama işlenmişse taşınmış sayılır")
    E = Ex(hata=RuntimeError("1: failed SL trigger price [51280]"))
    r = gspot._guard_job(E, job())
    chk(r["guard"]["px"] == 85.0 and r["back"] and E.log == ["amend-algos"], "fiyat reddi: eski stop durur")
    E = Ex(hata=RuntimeError("1: unsupported [51000]"))
    r = gspot._guard_job(E, job())
    chk(E.log == ["amend-algos", "cancel-algos", "order-algo"] and r["guard"]["id"] == "a2", "borsa yerinde değiştirmiyorsa kaldır-koy")
    E = Ex(gec=99)
    chk(gspot._guard_job(E, job())["guard"]["id"] == "a2" and E.log[-1] == "order-algo", "kabul edip değiştirmediyse kaldır-koy")
    E = Ex(hata=RuntimeError("50016: parametre"))
    E.yeni = None
    E.req = lambda m, p, b=None, r=E.req: r(m, p, b) if m == "GET" or "amend" not in p else (E.log.append("amend-algos"), (_ for _ in ()).throw(E.hata))
    chk(gspot._guard_job(E, job())["guard"]["id"] == "a2" and E.log[-1] == "order-algo", "belirsiz kod, stop eski yerinde: kaldır-koy")
    E = Ex()
    E.req = lambda m, p, b=None, r=E.req: (_ for _ in ()).throw(OSError("ağ")) if m == "GET" else r(m, p, b)
    r = {**job(), **gspot._guard_job(E, job())}
    gspot._RES[:] = [r]
    R = {"positions": {}, "pending": {}, "guard": {I: job()["old"]}, "log": []}
    gspot._apply_results(R)
    chk(E.log == ["amend-algos"] and R["guard"][I]["px"] == -1 and R["guard"][I]["id"] == "a1" and R["gcool"][I] < time.time() * 1000 + 30_000, "Global: yeri okunamayan stop kayıtta bilinmiyor, 20 sn sonra yeniden")
    # yeri bilinmeyen stop: önce okunur; yerindeyse emir yok, değilse yerinde taşınır; yenisi reddedilirse coin stopsuz kalmaz
    E = Ex()
    E.a["slTriggerPx"] = "93.1234"
    chk(gspot._guard_job(E, job(px=-1.0))["guard"]["px"] == 93.12345 and E.log == [], "taşınmış çıktıysa emir gönderilmez")
    E = Ex()
    chk(gspot._guard_job(E, job(px=-1.0))["guard"]["id"] == "a1" and E.log == ["amend-algos"], "eski yerindeyse yerinde taşınır")
    E = Ex(hata=RuntimeError("1: failed SL trigger price [51280]"))
    chk(gspot._guard_job(E, job(px=-1.0))["guard"]["px"] == 85.0 and E.log == ["amend-algos"], "fiyat reddi: gerçek yeri kayda geçer, stop durur")
    E = Ex()
    E.a["slTriggerPx"] = "98"
    chk(gspot._guard_job(E, {**job(px=-1.0), "keep": True})["guard"]["px"] == 98.0 and E.log == [], "duran stop gevşetilmez, yeri öğrenilir")
    E = Ex()
    E.a["slTriggerPx"] = "93.1235"
    gspot._guard_job(E, job(px=-1.0))
    chk(E.log == ["amend-algos"], "bir adım yukarıdaki stop yerinde sayılmaz")
    from bot import kaldirac_gercek as KG
    p_ = {"side": 1, "entry": 100.0, "now": 100.0, "stop": 90.0, "tp": 110.0, "lev": 2, "ak_n": 6, "ak_next": time.time() + 999, "ak_fk": [.05, .05]}

    def olmadi(c, p):
        KG.ak_later(p)
        p["prot"] = 1
    KG.ak_moves(None, {"pos": {"Q": p_}, "log": []}, lambda c: {"sl": .02, "tp": .03}, olmadi)
    chk(p_["ak_n"] == 1 and p_["ak_next"] < time.time() + 61, f"kural değişince bekleme baştan sayılır {p_}")
    # yerinde taşınırken bot yeniden başladı: eski kimlik unutulmaz
    R = {"positions": {}, "pending": {}, "gpend": {I: {"ts": 1, "gcl": "y", "old": "a1"}}, "guard": {I: job()["old"]}, "log": []}
    isler = []
    gspot._start_worker, gspot._Q = (lambda: None), type("Q", (), {"put": lambda s, x: isler.append(x)})()
    gspot._guard_sync(R, {"stop": .1}, int(time.time() * 1000), {})
    E = Ex()
    gspot._guard_job(E, isler[0])
    chk(isler[0]["old"].get("was") == "a1" and E.log == ["cancel-algos"], "yeniden başlayınca borsadaki eski stop da kaldırılır")
    R["gpend"][I]["ts"] = 1
    gspot._guard_sync(R, {"stop": .1}, int(time.time() * 1000), {})
    chk(isler[1]["old"].get("was") == "a1", "ikinci kez yeniden başlasa da unutulmaz")
    for j, n in ((job(q=2.0), "miktar değişti"), (job(id=None), "kimliği bilinmeyen stop")):
        E = Ex()
        gspot._guard_job(E, j)
        chk("amend-algos" not in E.log, n)
    E = Ex()
    gspot._guard_job(E, {**job(), "want": None})
    chk(E.log == ["cancel-algos"], "coin satıldıysa stop kalkar")

    # 2) Spot (TR)
    okx.tl_factor = lambda i: 40.0
    okx.BID[I], okx.BID_T["v"] = 95 * 40.0, time.monotonic() + 999
    ret, kor = [None], [False]

    class P(LV.OkxPrivate):
        def __init__(s):
            s._inst, s.al, s.n, s.log = {I: (0.001, 0.001, 0.01)}, {}, 0, []

        def _req(s, m, p, b=None, _try=0):
            if "orders-algo-pending" in p:
                return [{"algoId": k} for k in s.al]
            if m == "GET":
                if kor[0]:
                    raise OSError("okunamadı")
                k = p.split("algoId=")[1]
                return [{"algoId": k, "state": "live" if k in s.al else "canceled", "slTriggerPx": str(s.al.get(k) or "")}]
            u = p.split("/")[-1]
            s.log.append(u)
            if u == "amend-algos":
                if isinstance(ret[0], Exception):
                    raise ret[0]
                s.al[b["algoId"]] = b["newSlTriggerPx"]
                if ret[0] == "kayıp":
                    raise OSError("yanıt yok")
            elif u == "cancel-algos":
                for x in b:
                    del s.al[x["algoId"]]
            else:
                s.n += 1
                s.al[f"s{s.n}"] = b["slTriggerPx"]
                return [{"algoId": f"s{s.n}"}]
            return [{}]

    def spot(trail=True):
        L = LV.LivePortfolio.__new__(LV.LivePortfolio)
        L.s = {"key": "grid", "cash": 0.0, "positions": {I: {"lots": [{"qty": 1.0, "entry": 4000.0, "entry_q": 100.0, "cost": 4000.0, "ts": 1, "algo": None}]}}, "ak": False, "trades": [], "last_prices": {}, "day": {}}
        L.armed, L.api, L.log, L.notifier, L.cfg, L.risk = True, P(), [], None, {"stop": .07, "lot_tp": .018, "pos_tp": 0, "trail": trail}, {"stop_loss": .05}
        L._note = lambda ts, m: L.log.append(m)
        L.reconcile()
        L.api.log.clear()
        L.s["ak"] = True
        return L, L.s["positions"][I]["lots"][0]
    okx.BID[I] = 99.5 * 40
    L, l = spot()
    L.reconcile()
    L.reconcile()
    chk(L.api.log == ["amend-algos"] and L.api.al == {"s1": "98.00"} and l["algo"] == "s1" and yakin(l["sl"], 98.0064 * 40), f"Spot: yerinde taşınır {L.api.log} {L.api.al}")
    L.s["ak"] = False
    L.reconcile()
    chk(L.api.log == ["amend-algos"] * 2 and L.api.al == {"s1": "93.00"} and "ak_sl" not in l and yakin(l["sl"], 3720), "Spot: Al-kaç kapanınca yerinde geri döner")
    ret[0] = RuntimeError("OKX 1/51280: tetik")
    L.s["ak"] = True
    L.reconcile()
    L.reconcile()
    chk(L.api.log == ["amend-algos"] * 3 and L.api.al == {"s1": "93.00"} and yakin(l["sl"], 3720) and l["ak_next"] > time.time() + 200, "Spot: fiyat reddi, eski stop durur, her turda denenmez")
    ret[0] = "kayıp"
    L, l = spot()
    L.reconcile()
    chk(L.api.log == ["amend-algos"] and L.api.al == {"s1": "98.00"} and l["ak_sl"] > 0, "Spot: yanıt kaybolur ama işlenmişse taşınmış sayılır")
    for e in (OSError("ağ"), RuntimeError("OKX 50016: parametre")):
        ret[0] = e
        L, l = spot()
        L.reconcile()
        chk(L.api.log == ["amend-algos", "cancel-algos", "order-algo"] and L.api.al == {"s2": "98.00"}, f"Spot: belirsiz yanıt, emir eski yerinde: kaldır-koy {e}")
    ret[0], kor[0] = "kayıp", True
    L, l = spot()
    L.reconcile()
    L.reconcile()
    chk(L.api.log == ["amend-algos"] and l["ak_sl"] == -1, "Spot: yeri okunamadıysa 30 sn beklenir, yeri bilinmiyor yazılır")
    ret[0], kor[0], l["ak_next"], L.s["ak"] = None, False, 0, False
    L.reconcile()
    chk(L.api.al == {"s1": "93.00"} and "ak_sl" not in l, "Spot: o arada Al-kaç kapandıysa stop yine eski yerine döner")
    ret[0] = RuntimeError("OKX 1/51000: ret")
    L, l = spot()
    L.reconcile()
    chk(L.api.log == ["amend-algos", "cancel-algos", "order-algo"] and L.api.al == {"s2": "98.00"}, "Spot: yerinde olmuyorsa kaldır-koy")
    ret[0] = None
    L, l = spot(trail=False)
    L.reconcile()
    chk("amend-algos" not in L.api.log and L.api.al == {"s2": "98.00"} and l["tp"] is None, "Spot: kâr al emri de varsa kaldır-koy")

    # 3) ters pozisyon izni masa başına
    def ayar(izin, **d):
        config.CROSS_OK = izin
        alkac.fix({"alkac": {"on": True, "fix": 1, "desk_fix": 1, "d": {**{k: False for k in alkac.DESKS}, **d}}})
    st = {"levr": {"pos": {"AAA": {"side": -1}, "UZ": {"side": 1}}}, "denr": {"pos": {"BBB": {"side": -1}}}}
    fs = lambda: gspot._fut_short(st)
    ayar(True)
    chk(fs() == set(), "izin açık, Al-kaç kapalı: serbest")
    ayar(True, spot=True, simya=True)
    chk(fs() == set(), "ilgisiz masanın Al-kaç'ı izni kapatmaz")
    ayar(True, fut=True)
    chk(fs() == {"AAA-USDT"}, "Futures Al-kaç'ta: yalnız onun kısası engel")
    ayar(True, atilim=True)
    chk(fs() == {"BBB-USDT"}, "Atılım Al-kaç'ta: yalnız onun kısası engel")
    ayar(True, **{"global": True})
    chk(fs() == {"AAA-USDT", "BBB-USDT"}, "Global Al-kaç'ta: hepsi engel")
    ayar(False)
    chk(fs() == {"AAA-USDT", "BBB-USDT"}, "izin kapalı: engel")
    chk(not any(alkac.cross(a, b) for a in alkac.DESKS for b in alkac.DESKS), "izin kapalıyken hiçbir çift serbest değil")
    src = open(os.path.join(KOK, "bot", "alkac_trade.py"), encoding="utf-8").read()
    chk("CROSS_OK" not in src, "Al-kaç girişleri izne bakmaz")
    for f, d in (("kaldirac.py", 'alkac.cross("fut", "global")'), ("deneme.py", 'alkac.cross(AKD, d)')):
        chk(d in open(os.path.join(KOK, "bot", f), encoding="utf-8").read(), f)

    # 4) geciken bildirimler
    giden, dur = [], [None]

    def post(m):
        if dur[0]:
            raise dur[0]
        giden.append(m)
    notify._post = post
    notify._WAKE.wait = lambda s=0: None
    notify.time = type("T", (), {"time": time.time, "sleep": lambda s: None, "strftime": time.strftime, "gmtime": time.gmtime})
    H = type("E429", (Exception,), {"code": 429})()
    H4 = type("E400", (Exception,), {"code": 400})()
    M = lambda i, t="konu": {"topic": t, "title": f"Alındı {i}", "message": "1\n2", "priority": 4, "tags": []}
    simdi = time.time()

    def gonder(*ms):
        notify._OUTQ[:] = [(simdi, m) for m in ms]
        notify._sender()
    dur[0] = H
    gonder(M(1), M(2))
    d = notify.late_dump()
    chk(len(d) == 2 and not giden and notify.stat()["q"] == 2, "sınırdayken silinmez, bekler")
    notify._LATE["q"] = []
    notify.late_load(json.loads(json.dumps(d)) + ["x", [1], [simdi, {}], [simdi - 7 * 3600, M(0)]])
    chk(notify.late_send() is False and len(notify.late_dump()) == 2, "hâlâ sınırdaysa yerinde kalır, çok eskisi atılır")
    dur[0] = None
    gonder(M(3))
    chk([m["title"] for m in giden] == ["Alındı 3", "Geciken 2 bildirim"] and giden[1]["message"].count("\n") == 1 and "Alındı 1: 1 2" in giden[1]["message"]
        and re.match(r"\d\d:\d\d · ", giden[1]["message"]) and notify.late_dump() is None, f"açılınca tek mesajda gider {giden}")
    giden.clear()
    dur[0] = H4
    gonder(M(4))
    chk(notify.late_dump() is None, "ntfy'ın açıkça reddettiği bildirim beklemez")
    notify._OUTQ[:] = [(simdi - 1000, M(5))]
    dur[0] = None
    notify.STAT.update(ok_ts=0, fail_ts=1)
    notify._sender()
    chk(not giden and len(notify.late_dump()) == 1, "15 dk'dan eski olan gecikenlere geçer")
    notify._LATE["q"] = []
    notify.late_load([[simdi, {**M(i), "message": "ş" * 200}] for i in range(80)])
    chk(len(notify.late_dump()) == 60 and notify.late_send() and len(giden[-1]["message"].encode()) < 3500 and "bildirim daha" in giden[-1]["message"], "uzun liste tek mesaja sığar")
    notify._OUTQ[:] = [(simdi, M(6)), (simdi, M(7))]
    notify._sender(own=False, until=time.time() - 1)
    chk(len(notify.late_dump()) == 2 and not notify._OUTQ, "oturum kapanırken kalanlar sonraki oturuma geçer")
    notify._LATE["q"], notify._OUTQ[:] = [], [(simdi, M(8))]
    notify._SND["m"] = (simdi, M(9))
    chk([x[1]["title"] for x in notify.late_dump(son=True)] == ["Alındı 9", "Alındı 8"] and notify.late_dump() is None, "kapanışta elde ve kuyrukta olan da yazılır")
    notify._SND["m"], notify._OUTQ[:] = None, []
    notify.late_load([[float("inf"), M(1)], [simdi, {**M(1), "priority": "x"}], [simdi, M(2)], None, "a"])
    chk(len(notify.late_dump()) == 1, "bozuk kayıt atılır")
    n0 = len(giden)
    chk(notify.late_send(type("N", (), {"on": False, "topic": "k"})()) is False and notify.late_dump() is None and len(giden) == n0, "bildirim kapatıldıysa gönderilmez")
    notify.late_load([[simdi, M(2)]])
    dur[0] = H4
    chk(notify.late_send() is False and notify.late_dump() is None, "açıkça reddedilen toplu mesaj sırada takılmaz")
    dur[0] = None
    notify.late_load([[simdi, {**M(2), "message": "bozuk \ud83d"}]])
    n0 = len(giden)
    chk(notify.late_send() is True and len(giden) == n0 + 1, "bozuk karakter sırayı tıkamaz")
    from bot import run
    chk("ntfy" in run.SEALED, "kayıt şifreli")

js = open(os.path.join(KOK, "docs", "deneme.js"), encoding="utf-8").read()
i = js.index("function dnRadNo(")
fn = js[i:js.index("\n}", i) + 2]
kod = js[js.index("const DN_HI = "):js.index("const dnSlS")].split("/** Radar")[0].split("const dnCoinLev")[0] + "const DN_LADLEV=10,DN_LV=[1,2,3];let AK=[],CR=true,S;const DN_SP={A:{ct:1,lot:1,min:1,lev:0}},dnSet=()=>({lev:1}),dnR=()=>({equity:1e6,positions:[]}),kmSt=()=>({lev:{cross_ok:CR}}),banAll=()=>[],banKey=x=>x,akOn=d=>AK.includes(d),DNX='k',DN_M={k:{ak:'atilim'}},dnAk=()=>AK.includes('atilim'),hsShut=()=>false;" + fn + """
const x={px:1,atr:.001},f=(ak,cr,s)=>{AK=ak;CR=cr;S=s;return !!dnRadNo('A',-1,x)};const G={gspotr:{positions:[{sym:'A'}]}},T={strategies:{live:{positions:[{sym:'A'}]}}};
console.log(JSON.stringify([f([],true,G),f(['global'],true,G),f(['spot'],true,G),f(['spot'],true,T),f(['atilim'],true,T),f([],false,T),f(['fut','simya'],true,G)]))"""
r = subprocess.run(["node", "-e", kod], capture_output=True, text=True)
chk(r.stdout.strip() == "[false,true,false,true,true,true,false]", f"Atılım ekranı botla aynı kural {r.stdout} {r.stderr[-300:]}")

print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
