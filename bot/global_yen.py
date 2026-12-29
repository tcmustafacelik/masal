"""Global yenileyici: Global spot kademe masasını ayda bir son 180 günün 15 dk mumlarında sınar; şartları sağlayan bir
ayar bulursa masayı o ayarla yeni alıma kendisi açar ve bildirir, bulamazsa (ya da açıkken şartlar bozulursa) kapalı tutar.

Neden: 1.152.0'da elle yapılan incelemede 180 günde 24 ayarın hiçbiri artıda değildi; Global yeni alıma kapatıldı. Bu ajan
aynı sınavı her ay kendisi tekrarlar. Geçmişe uydurmayı önleyen şartlar (HEPSİ gerekir):
  - iki yarı (ilk 90 / son 90 gün) ayrı ayrı artı,
  - ızgaradaki komşu ayarlar (her eksende bir adım öte) da iki yarıda artı (tek şanslı noktaya geçilmez),
  - ücret 1,5 kat sayıldığında da artı,
  - en büyük düşüş %25'i geçmez, en az 30 satış var (üç beş işlemin şansı sayılmaz).
Birden çok ayar sağlıyorsa kötü yarısı en yüksek olan seçilir; masa açıkken şimdiki ayar hâlâ sağlıyorsa değiştirilmez.

Kapı (tek yer: settings.apply): gspot.yen açıkken (varsayılan) etkin "real" = masa açık (on) VE state["gyen"]["open"].
Kayıt yoksa, bozuksa ya da son test STALE günden eskiyse KAPALI sayılır. gspot.yen kapatılırsa yenileyici karışmaz:
masa kullanıcının kendi ayarıyla açıktır. Yenileyici yalnız kapıyı ve dört kuralı (adım, kademe kârı, zarar sınırı,
coin sayısı; ayrıca izlenen coin sayısı, anlık alım açık, izleyen stop kapalı: sınanan model) yönetir; bütçe, en fazla
kayıp, kademe tutarları kullanıcının ayarından gelir, para kaydına (cash/start/funded) hiç dokunmaz. Kapandıktan sonra
eldeki kademeler aynı kâr / zarar kuralıyla satılmaya devam eder (seçim kayıtta kalır).

Benzetim (ileriye bakmaz; canlı gspot.decide sırası): karar yalnız kapanmış mumla (i-1) verilir; mum içinde fiyat aşağı
inerken sırayla alım (hedef fiyattan; boşluk varsa önceki kapanıştan) ve coin stopu (stop seviyesinden), sonra önceki
mumlarda alınmış kademelerin kârı (hedef seviyesinden). Aynı mumda alınan kademe o mumda satılmaz. Ücret gspot.FEE, kayma
gspot.SLIP; BTC 5 günlük ortalama kapısı, hacim kuru / hacim patlaması / düşen bıçak süzgeçleri, günlük ücret sayımı
(yarım lot) canlıdaki gibi. Modelde olmayanlar: haber yasağı, futures kısa çakışması, trend avcısı, alış-satış farkı.
Evren bugünün en hacimli coinleridir (geçmişte listeden düşenler yok: sonuç bir miktar iyimser olabilir).

Tarama ayrı süreçte yapılır (python -m bot.global_yen tarama <girdi.json> <çıktı.json>): yalnız herkese açık piyasa verisi
okur, emir vermez, botun turunu yavaşlatmaz."""
import json
import math
import os
import sys
import tempfile
import threading
import time

from . import kagit

EVERY = 7 * 86400       # sn: test aralığı (haftada bir; açık masa %10 eridiyse günde bir)
URGENT_DD = 0.10
URGENT_GAP = 86400
RETRY = 3 * 3600        # sn: başarısız / yarım kalan taramadan sonra bekleme (kayıtta durur, oturumlar arası geçerli)
STALE = 75 * 86400      # sn: son test bundan eskiyse masa açık sayılmaz (tarama uzun süre yapılamadıysa)
START_WIN = 20 * 60     # sn: tarama yalnız oturumun ilk 20 dakikasında başlatılır (~22 dk sürer; oturum ~50 dk)
TIMEOUT = 40 * 60       # sn: tarama sürecinin zaman aşımı
DAYS = 180
STEP = (2.5, 4.0)       # kademe aralığı %
TP = (1.5, 3.0, 5.0)    # kademe kârı %
STOP = (8.0, 15.0)      # zarar sınırı %
COINS = (4, 8)          # aynı anda en fazla coin
AXES = (STEP, TP, STOP, COINS)
MAX_DD = 25.0           # %: en büyük düşüş sınırı
MIN_SELLS = 30
UNI = (40, 60)          # sınanan (ve açılınca izlenen) coin sayısı aralığı
BAR, BPH = 900_000, 4
# Kullanıcının ayarından benzetime geçen alanlar (para tutarı yok)
BASE_KEYS = ("lot_pct", "lot2_pct", "lot3_pct", "step3_pct", "max_lots", "use_pct", "sma_hours", "trend_filter_pct", "vol_filter")

ST = {"open": False, "cfg": None}   # her tur apply() doldurur; settings.apply ve gspot.cfg_of okur
_TH = {"t": None, "res": None, "man": None, "cur": None}   # man: süren tarama elle istendiyse isteğin kimliği (bot.kurallar)
_T0 = time.time()                   # oturumun (sürecin) başlangıcı


def _p(v):
    """Yüzde, Türkçe biçim: +%36,1 / −%3,8"""
    return ("+" if v >= 0 else "−") + "%" + f"{abs(v):.1f}".replace(".", ",")


def _g(v):
    return f"{v:g}".replace(".", ",")


def _name(c):
    return f"adım %{_g(c['step'])} · kâr %{_g(c['tp'])} · stop %{_g(c['stop'])} · {c['coins']} coin"


def _clean(c):
    """Kayıttaki / taramadan gelen seçim: geçerliyse temiz kopya, değilse None (bozuk kayıt masayı açmasın, kuralı bozmasın)."""
    if not isinstance(c, dict):
        return None
    try:
        v = {k: float(c[k]) for k in ("step", "tp", "stop", "coins", "uni")}
    except (KeyError, TypeError, ValueError):
        return None
    if any(isinstance(c[k], bool) or not math.isfinite(x) for k, x in v.items()):
        return None
    if not (1 <= v["step"] <= 10 and 0.5 <= v["tp"] <= 15 and 3 <= v["stop"] <= 30 and 1 <= v["coins"] <= 20
            and 5 <= v["uni"] <= 60 and v["coins"] == int(v["coins"]) and v["uni"] == int(v["uni"])):
        return None
    return {"step": v["step"], "tp": v["tp"], "stop": v["stop"], "coins": int(v["coins"]), "uni": int(v["uni"])}


def _same(a, b):
    """Aynı kural mı (izlenen coin sayısı kullanıcının ayarından gelir: kuralı değiştirmez)."""
    return bool(a and b) and all(a[x] == b[x] for x in ("step", "tp", "stop", "coins"))


def _rec(state):
    k = (state or {}).get("gyen")
    return k if isinstance(k, dict) else {}


def _ts(k):
    try:
        v = float(k.get("ts") or 0)
        return v if math.isfinite(v) else 0.0
    except (TypeError, ValueError):
        return 0.0


def apply(state, now=None):
    """Kayıtlı kararı bu sürece yükler (her tur, ayarlar okunmadan önce). Açık sayılması için: open tam olarak True,
    seçim geçerli, son test STALE'den yeni ve gelecekte değil. Aksi her durumda kapalı."""
    ST["open"], ST["cfg"] = False, None
    k = _rec(state)
    c = _clean(k.get("cfg"))
    if not c:
        return
    ST["cfg"] = c
    now = now or time.time()
    ts = _ts(k)
    if k.get("open") is True and 0 < ts <= now + 3600 and now - ts <= STALE:
        ST["open"] = True


def managing(g):
    """Kapıyı yenileyici mi yönetiyor: masa açık (on) ve gspot.yen kapatılmamış."""
    return isinstance(g, dict) and g.get("on", True) is not False and g.get("yen", True) is not False


def allow(g):
    """settings.apply için: Global gerçek masası yeni alıma açık mı (g: ayarların gspot bölümü, "on" zaten açık)."""
    if isinstance(g, dict) and g.get("yen", True) is False:
        return True     # kullanıcı kendi yönetiyor
    return ST["open"] is True


def over(g):
    """gspot.cfg_of için: yenileyicinin seçtiği kurallar (ayar anahtarlarıyla) ya da None. Yalnız yenileyici yönetirken
    ve bir seçim varken; masa kapandıktan sonra da geçerlidir (eldeki kademeler alındıkları kuralla satılır)."""
    c = ST["cfg"]
    if not c or not managing(g):
        return None
    return {"step_pct": c["step"], "lot_tp_pct": c["tp"], "stop_pct": c["stop"], "max_coins": c["coins"], "coins": c["uni"],
            "instant": True, "trail": False}


def urgent(state):
    """Acil tetik: yenileyicinin açtığı Global masası bütçesinin %10'u kadar eridiyse True (kapalıyken anlamsız)."""
    if not (_rec(state) or {}).get("open"):
        return False
    G = state.get("gspotr") if isinstance(state.get("gspotr"), dict) else {}
    try:
        f, e = float(G.get("funded") or G.get("start") or 0), float(G.get("eq") or 0)
    except (TypeError, ValueError):
        return False
    return f > 0 and e > 0 and e <= f * (1 - URGENT_DD)


def due(state, now=None):
    age = (now or time.time()) - _ts(_rec(state))
    return age >= EVERY or (age >= URGENT_GAP and urgent(state))


def _busy_other():
    """Başka bir yenileyicinin taraması sürüyor mu (iki ağır tarama aynı anda çalışmaz; sıradaki oturuma kalır).
    Eskiden yalnız Spot yenileyici Global'i bekliyordu; Global, süren Spot taramasının üstüne başlayabiliyordu."""
    try:
        from . import kurallar
        return kurallar.scanning("gyen")
    except Exception:
        return False


def tick(state, S, N=None):
    """Her tur: biten taramayı kayda geçirir (masayı açar / kapatır, bildirir); süresi geldiyse yenisini başlatır."""
    g = (S or {}).get("gspot") or {}
    if _TH["res"] is not None:
        res, _TH["res"] = _TH["res"], None
        man, _TH["man"] = _TH.get("man"), None
        if man:     # elle test: bot kendisi uygulamaz, öneri olarak bekler (yönetim kapatıldıysa öneri de yazılmaz)
            from . import kurallar
            kurallar.proposal(state, "gyen", man, res if managing(g) else None, N)
        elif managing(g) and _TH.get("cur") in (None, _now(state)):
            _record(state, res, N)
        # tarama sürerken kural elle değiştiyse sonuç eskisinindir: yazılmaz, sıradaki test yenisini sınar
        # yönetim bu arada kapatıldıysa sonuç yazılmaz: yeniden açılınca taze test yapılır
    now = time.time()
    k = _rec(state)
    if k.get("open") is True and now - _ts(k) > STALE:
        # test uzun süredir yenilenemedi: eski sonuca güvenilip açık bırakılmaz
        from . import kurallar
        kurallar.auto_backup(state, "gyen")
        k["open"], k["changed"], k["act"] = False, int(now), "close"
        k["why"] = f"Son test {int(STALE / 86400)} günden eski, yenilenemedi; Global yeni alıma kapatıldı."
        apply(state)
        print("Global yenileyici:", k["why"])
        kurallar.log(state, "gyen", "close", {"open": True, "cfg": _clean(k.get("cfg"))}, {"open": False, "cfg": _clean(k.get("cfg"))}, why=k["why"])
        if N and managing(g):
            N.add("rules", "Global yenileyici · Global kapandı", k["why"] + " Eldeki coinler kurallarıyla satılır.", 4, ["warning"])
    if managing(g) and "real" in g:
        g["real"] = ST["open"] is True  # karar bu turda değiştiyse aynı turun kalanı da yeni kapıyı görür (settings.apply ile aynı kural)
    if not managing(g) or not due(state, now) or (_TH["t"] is not None and _TH["t"].is_alive()):
        return
    try:
        last_try = float(k.get("try") or 0)
    except (TypeError, ValueError):
        last_try = 0.0
    if 0 <= now - last_try < RETRY or now - _T0 > START_WIN or _busy_other():
        return
    inp = _input(state, g)   # küçük kasada en küçük emir (5 USDT) kademeyi büyütür: gerçek tabanla sınanır
    state["gyen"] = {**k, "try": int(now)}
    _TH["cur"] = _now(state)
    _TH["t"] = threading.Thread(target=_run, args=(inp,), daemon=True)
    _TH["t"].start()


def _now(state):
    k = _rec(state)
    return [k.get("open") is True, _clean(k.get("cfg"))]


def _input(state, g):
    """Tarama girdisi (para tutarı yok; yalnız taban: en küçük emir kademeyi büyüttüğü için gerçek başlangıçla sınanır)."""
    k = _rec(state)
    R = state.get("gspotr") if isinstance(state.get("gspotr"), dict) else {}
    try:
        base = float(R.get("start") or 0)
    except (TypeError, ValueError):
        base = 0.0
    try:
        uni = int(float(g.get("coins") or 0))
    except (TypeError, ValueError, OverflowError):
        uni = 0
    return {"g": {x: g.get(x) for x in BASE_KEYS if x in g}, "uni": max(UNI[0], min(UNI[1], uni)),
            "base": base if 20 <= base <= 1e6 else 1000.0,
            "cur": _clean(k.get("cfg")) if k.get("open") is True else None, "trial": kagit.clean(k.get("trial"), _clean)}


def test_now(state, S, rid):
    """Elle test (bot.kurallar): tarama boştaysa aynı ayrı süreçte başlatır; sonuç tick'te kayda GEÇİRİLMEZ, bekleyen öneri
    olur. Otomatik testin takvimine (ts / try) dokunmaz. Dönen: "" başladı · "busy" başka tarama sürüyor · "wait" oturumun
    başlangıç penceresi geçti (tarama ~22 dk; sonraki oturumda başlar) · diğerleri: neden başlatılamadı."""
    g = (S or {}).get("gspot") or {}
    if not managing(g):
        return "Global yenileyici kapalı (masa kapalı ya da kendi yönetiminde); test edilmedi."
    if (_TH["t"] is not None and _TH["t"].is_alive()) or _TH["res"] is not None or _busy_other():
        return "busy"
    if time.time() - _T0 > START_WIN:
        return "wait"
    _TH["man"] = rid
    _TH["t"] = threading.Thread(target=_run, args=(_input(state, g),), daemon=True)
    _TH["t"].start()
    return ""


def set_manual(state, open_, cfg, res=None, ts=None, why=""):
    """Elle uygulama / yedekten geri dönüş (bot.kurallar): kapıyı ve seçimi kayda yazar, sürece uygular. Açmak için geçerli
    seçim şart; ts verilirse (o seçimin test zamanı) kayda o yazılır: apply() STALE'den eski testle masayı yine AÇMAZ ve
    haftalık otomatik test aynı kuralla sürer (şartlar bozulursa kendisi kapatır). Geçersiz girdide hiçbir şey değişmez."""
    c = _clean(cfg)
    if open_ not in (True, False) or (open_ and not c):
        return False
    prev = _rec(state)
    was = prev.get("open") is True and _clean(prev.get("cfg")) is not None
    old = _clean(prev.get("cfg"))
    now = int(time.time())
    k = dict(prev)
    k.update(open=open_, cfg=c or old, res=_nums(res, 6) if open_ else None, why=str(why)[:400], changed=now, man=True,
             act="open" if open_ and not was else "switch" if open_ else "close" if was else "hold", trial=None)
    if open_ and ts is not None:
        try:
            t = float(ts)
        except (TypeError, ValueError):
            return False
        if not (math.isfinite(t) and 0 < t <= now + 3600):
            return False
        k["ts"] = int(t)
    state["gyen"] = k
    apply(state)
    return True


def _run(inp):
    from . import kurallar
    rid = _TH.get("man")  # elle test kimliği: durdurulursa sonuç yazılmaz (kurallar.put_res)
    a = b = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(inp, f)
            a = f.name
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            b = f.name
        r = kurallar.run_scan(_TH, [sys.executable, "-m", "bot.global_yen", "tarama", a, b],
                           cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), timeout=TIMEOUT,
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout or "?").strip().splitlines()[-1][:160])
        with open(b) as f:
            res = json.load(f)
        if not isinstance(res, dict):
            raise RuntimeError("beklenmeyen sonuç")
        kurallar.put_res(_TH, rid, res)
    except Exception as e:
        print("Global yenileyici taranamadı (sonra yeniden denenir):", str(e)[:160])
    finally:
        for p in (a, b):
            try:
                if p:
                    os.unlink(p)
            except OSError:
                pass


def _nums(v, n):
    """Sonuç rakamları (yalnız yüzde / sayı): n sayılık liste ya da None."""
    if not isinstance(v, (list, tuple)) or len(v) != n:
        return None
    try:
        out = [round(float(x), 1) for x in v]
    except (TypeError, ValueError):
        return None
    return out if all(math.isfinite(x) for x in out) else None


def _record(state, res, N):
    """Tarama sonucunu kayda geçirir. Açma yalnız geçerli bir seçim VE geçerli sonuç rakamlarıyla; her bozukluk kapalı demektir."""
    prev = _rec(state)
    was = prev.get("open") is True and _clean(prev.get("cfg")) is not None
    old = _clean(prev.get("cfg"))
    pick = _clean(res.get("pick"))
    r = _nums(res.get("res"), 6)
    if pick and not (r and r[1] > 0 and r[2] > 0 and r[4] > 0 and r[3] <= MAX_DD):
        pick = None     # süreçten gelen seçim kendi rakamlarıyla tutmuyorsa kullanılmaz
    now = int(time.time())
    why = str(res.get("why") or "")[:400]
    best = res.get("best") if isinstance(res.get("best"), dict) else {}
    tr0 = kagit.clean(prev.get("trial"), _clean)
    need = bool(pick) and not (was and _same(pick, old))
    # 1.211.0: yeni ayar gerçek parayla hemen açılmaz; önce kagit.DAYS gün kâğıt üstünde denenir
    passed, trial = kagit.step(tr0, pick if need else None, res.get("fwd"), _same, now, res.get("names"))
    if need:
        why = (why + "\n" + (kagit.text(trial, now) if not passed else "Kâğıt üstündeki denemeyi de geçti: " + kagit._p(trial["pct"]) + "."))[:400]
        if passed:
            trial = None
        else:
            pick = None
    k = {"ts": now, "days": DAYS, "open": bool(pick), "cfg": pick or old, "res": r if pick else None, "trial": trial,
         "best": {"cfg": _clean(best.get("cfg")), "res": _nums(best.get("res"), 4)} if _clean(best.get("cfg")) else None,
         "n": res.get("n"), "ok": res.get("ok"), "coins": res.get("coins"), "why": why,
         "changed": prev.get("changed"), "act": "keep" if pick else "hold"}
    if pick and not was:
        k["act"], k["changed"] = "open", now
    elif pick and pick != old:
        k["act"], k["changed"] = "switch", now
    elif not pick and was:
        k["act"], k["changed"] = "close", now
    if k["act"] in ("open", "switch", "close"):
        from . import kurallar
        kurallar.auto_backup(state, "gyen")    # değişmeden hemen önce eski hâl yedeklenir
    state["gyen"] = k
    apply(state)
    if k["act"] in ("open", "switch", "close"):
        kurallar.log(state, "gyen", k["act"], {"open": was, "cfg": old}, {"open": bool(pick), "cfg": pick or old}, res=kurallar.nums_gyen(r), why=why)
    print("Global yenileyici:", k["act"], "·", why)
    if not N:
        return
    if k["act"] == "open":
        halt = (state.get("gspotr") or {}).get("halt") if isinstance(state.get("gspotr"), dict) else ""
        N.add("rules", "Global yenileyici · Global açıldı",
              f"Global yeni alıma açıldı: {_name(pick)}. {why}"
              + (" Masa zarar sınırında durmuş: Ayarlar › Global spot › Yeniden başlat gerekir." if halt else ""), 4, ["white_check_mark"])
    elif k["act"] == "switch":
        N.add("rules", "Global yenileyici · ayar değişti", f"Global ayarı yenilendi: {_name(old)} → {_name(pick)}. {why}", 3,
              ["arrows_counterclockwise"])
    elif k["act"] == "close":
        N.add("rules", "Global yenileyici · Global kapandı",
              f"Global yeniden yeni alıma kapatıldı. {why}" + ("\n" if "\n" in why else " ") + "Eldeki coinler kurallarıyla satılır.", 4, ["warning"])
    elif k["act"] == "hold":
        N.add("rules", "Global yenileyici · kapalı tutuyor", why, 2, ["lock"])


def public(state):
    """Herkese açık özet (yalnız piyasa testi; para bilgisi yok): uygulama Ajan masasında ve Global sekmesinde gösterir."""
    k = (state or {}).get("gyen")
    if not isinstance(k, dict):
        return None
    out = {x: k.get(x) for x in ("ts", "days", "res", "best", "n", "ok", "coins", "why", "changed", "act")}
    out["cfg"] = _clean(k.get("cfg"))
    out["trial"] = kagit.public(kagit.clean(k.get("trial"), _clean))
    out["open"] = bool(k.get("open") is True and out["cfg"] and 0 < _ts(k) and time.time() - _ts(k) <= STALE)
    return out


# ---------------- benzetim ve tarama (ayrı süreçte) ----------------

def _rmean(x, n):
    out = [None] * len(x)
    s, cnt = 0.0, 0
    for k, v in enumerate(x):
        if v is None:
            s, cnt = 0.0, 0
            continue
        s += v
        cnt += 1
        if cnt > n:
            s -= x[k - n]
            cnt = n
        if cnt == n:
            out[k] = s / n
    return out


def _load(raw):
    """{inst: [(ts, kapanış, en yüksek, en düşük, hacim)]} → ortak zaman ızgarasında diziler (eksik mum None)."""
    from . import gspot
    raw = {i: r for i, r in raw.items() if isinstance(r, list) and len(r) >= 2000}
    if "BTC-USDT" not in raw:
        raise RuntimeError("BTC mumları yok")
    end = min(r[-1][0] for r in raw.values())
    t0 = min(r[0][0] for r in raw.values())
    n = (end - t0) // BAR + 1
    D = {}
    for inst, rows in raw.items():
        if inst.split("-")[0] in gspot.STABLE:
            continue
        cl, hi, lo, vo = [None] * n, [None] * n, [None] * n, [None] * n
        for r in rows:
            if r[0] > end:
                continue
            k = (r[0] - t0) // BAR
            cl[k], hi[k], lo[k], vo[k] = r[1], r[2], r[3], r[4]
        D[inst] = {"cl": cl, "hi": hi, "lo": lo, "vo": vo, "first": (rows[0][0] - t0) // BAR}
    return D, n


def _prep(D, sma_n, vol_k, cf):
    for d in D.values():
        cl, vo = d["cl"], d["vo"]
        n = len(cl)
        d["sma"] = _rmean(cl, sma_n)
        m15, m96 = _rmean(vo, 15), _rmean(vo, 96)
        d["dry"], d["spike"], d["knife"] = [False] * n, [False] * n, [False] * n
        for j in range(1, n):
            if vo[j] is None:
                continue
            a = m15[j - 1]
            if a is not None and a > 0 and vo[j] < a:
                d["dry"][j] = True      # gates.vol_dry
            b = m96[j - 1]
            if vol_k and b is not None and b > 0 and vo[j] / b > vol_k:
                d["spike"][j] = True    # gspot._entry_ok: hacim patlaması
        if cf:
            s = _rmean(cl, 48 * BPH)
            for j in range(24 * BPH, n):
                if s[j] is not None and s[j - 24 * BPH] is not None and s[j] < s[j - 24 * BPH] * (1 - cf):
                    d["knife"][j] = True


def _market(D, h=None):
    """gates piyasa anahtarı: BTC son fiyatı, son 120 saatlik kapanış ortalamasının altında mı (mum i'de bilinenle)."""
    from . import gates
    h = h or gates.MKT_H
    cl = D["BTC-USDT"]["cl"]
    out = [True] * len(cl)      # veri yoksa temkinli: kapalı (gates.market_state gibi)
    for i in range(h * BPH, len(cl)):
        v = [cl[i - k * BPH] for k in range(1, h + 1)]
        if cl[i] is None or None in v:
            continue
        out[i] = cl[i] < sum(v) / h
    return out


def _sim(D, MK, c, i0, i1, names, base=1000.0, fee=None, slip=None):
    """c: gspot.cfg_of çıktısı. Dönen: (mum başına değer eğrisi, {buys, tp, stop})."""
    from . import gspot
    fee = gspot.FEE if fee is None else fee
    slip = gspot.SLIP if slip is None else slip
    cash, pos, last = base, {}, {}
    eqc, nb, ntp, nst = [], 0, 0, 0
    lot_k, day, d_fee, d_net, d_rows = 1.0, None, 0.0, 0.0, 0
    step, step3, tp, stop, mxl, mxc = c["step"], c["step3"], c["tp"], c["stop"], c["max_lots"], c["max_coins"]
    for i in range(i0, i1):
        d3 = i // 96
        if d3 != day:   # gates.day_roll: dünün ücreti brüt kârdan büyükse bugün yarım lot
            if day is not None:
                lot_k = 0.5 if d_rows and d_fee > d_net + d_fee else 1.0
            day, d_fee, d_net, d_rows = d3, 0.0, 0.0, 0
        j = i - 1
        mdown = MK[j]
        room = c["use"] * base - sum(l[2] for p in pos.values() for l in p)
        cands = []
        for inst in names:
            d = D[inst]
            lo, pc = d["lo"][i], d["cl"][j]
            if lo is None or pc is None:
                continue
            p = pos.get(inst)
            if p:
                cands.append((pc / p[-1][1], inst))
            else:
                m = d["sma"][j]
                if m is None or lo > m * (1 - step):
                    continue
                cands.append((pc / (m * (1 - step)), inst))
        for _, inst in sorted(cands):
            d = D[inst]
            lo, pc = d["lo"][i], d["cl"][j]
            ok = (j - d["first"] + 1 >= gspot.WARM) and not d["dry"][j] and not d["spike"][j] and (inst == "BTC-USDT" or not mdown)
            while True:
                p = pos.get(inst)
                t = s = None
                if ok:
                    if p:
                        if len(p) < mxl:
                            t = p[-1][1] * (1 - (step3 if len(p) >= 2 else step))
                    elif len(pos) < mxc and not d["knife"][j]:
                        m = d["sma"][j]
                        t = m * (1 - step) if m else None
                if p:
                    q = sum(l[0] for l in p)
                    cost = sum(l[2] for l in p)
                    s = cost / q * (1 - stop)
                ev = []
                if t is not None and lo <= t:
                    ev.append((min(t, pc), 0))
                if s is not None and lo <= s:
                    ev.append((min(s, pc), 1))
                if not ev:
                    break
                px, kind = max(ev)      # fiyat inerken önce yukarıdaki seviye
                if kind == 1:
                    got = q * px * (1 - slip) * (1 - fee)
                    cash += got
                    room += cost
                    f = q * px * fee
                    d_fee += f
                    d_net += got - cost
                    d_rows += 1
                    nst += 1
                    del pos[inst]
                    break
                amt = gspot.lot_size(c, base, len(p) if p else 0, lot_k)
                if amt < gspot.MIN_ORDER or amt > room + 0.01 or amt > cash:
                    break
                qty = amt / (px * (1 + slip)) * (1 - fee)
                pos.setdefault(inst, []).append([qty, amt / qty, amt, i])
                cash -= amt
                room -= amt
                d_fee += amt * fee
                d_rows += 1
                nb += 1
        for inst in list(pos):
            d = D[inst]
            hi = d["hi"][i]
            if hi is None:
                continue
            pc, keep = d["cl"][j], []
            for l in pos[inst]:
                lv = l[1] * (1 + tp)
                if l[3] < i and hi >= lv:   # aynı mumda alınan kademe o mumda satılmaz
                    sp = max(lv, pc) if (pc is not None and pc <= hi) else lv
                    got = l[0] * sp * (1 - slip) * (1 - fee)
                    cash += got
                    d_fee += l[0] * sp * fee
                    d_net += got - l[2]
                    d_rows += 1
                    ntp += 1
                else:
                    keep.append(l)
            if keep:
                pos[inst] = keep
            else:
                del pos[inst]
        eq = cash
        for inst, p in pos.items():
            v = D[inst]["cl"][i]
            if v is not None:
                last[inst] = v
            eq += sum(l[0] for l in p) * last.get(inst, p[-1][1])
        eqc.append(eq)
    return eqc, {"buys": nb, "tp": ntp, "stop": nst}


def _stats(eqc, base):
    """(toplam %, ilk yarı %, son yarı %, en büyük düşüş %)"""
    n = len(eqc)
    pk, dd = base, 0.0
    for e in eqc:
        pk = max(pk, e)
        dd = max(dd, (pk - e) / pk)
    mid = eqc[n // 2 - 1]
    return (round((eqc[-1] / base - 1) * 100, 1), round((mid / base - 1) * 100, 1), round((eqc[-1] / mid - 1) * 100, 1),
            round(dd * 100, 1))


def _neighbors(k):
    out = []
    for ax, vals in enumerate(AXES):
        i = vals.index(k[ax])
        for x in (i - 1, i + 1):
            if 0 <= x < len(vals):
                out.append(k[:ax] + (vals[x],) + k[ax + 1:])
    return out


def choose(R, H, cur=None):
    """Saf seçim. R: {(adım, kâr, stop, coin): (toplam, yarı1, yarı2, düşüş, satış)}, H: {aynı anahtar: 1,5 kat ücretle toplam}.
    Dönen: (seçilen anahtar ya da None, şartları sağlayanlar [sağlamdan zayıfa], iki yarıda artı olan sayısı)."""
    ok = lambda k: k in R and R[k][1] > 0 and R[k][2] > 0
    good = [k for k in R if ok(k) and all(ok(n) for n in _neighbors(k)) and R[k][3] <= MAX_DD and R[k][4] >= MIN_SELLS
            and H.get(k) is not None and H[k] > 0]
    good.sort(key=lambda k: (-min(R[k][1], R[k][2]), -R[k][0], k))
    pick = cur if cur in good else (good[0] if good else None)
    return pick, good, sum(1 for k in R if ok(k))


def fails(R, H, k):
    """Bir ayarın sağlamadığı şartlar (choose ile aynı ölçütler; elle testte bilgi için): "half" iki yarıda artı değil ·
    "nb" komşular iki yarıda artı değil · "dd" düşüş sınırın üstünde · "sells" az satış · "fee" 1,5 kat ücretle artı değil."""
    ok = lambda x: x in R and R[x][1] > 0 and R[x][2] > 0
    out = []
    if not ok(k):
        out.append("half")
    elif not all(ok(n) for n in _neighbors(k)):
        out.append("nb")
    if k in R and not R[k][3] <= MAX_DD:
        out.append("dd")
    if k in R and not R[k][4] >= MIN_SELLS:
        out.append("sells")
    if not (H.get(k) is not None and H[k] > 0):
        out.append("fee")
    return out


def scan(raw, g=None, uni=None, base=1000.0, cur=None, trial=None):
    """Izgarayı sınar. raw: {inst: mumlar}; g: kullanıcının Global ayarından BASE_KEYS; cur: masa açıksa şimdiki seçim."""
    from . import gspot
    D, n = _load(raw)
    if len(D) < 15:
        raise RuntimeError("yeterli coin verisi yok")
    i0 = n - DAYS * 96
    if i0 < gspot.WARM + 1:
        raise RuntimeError("yeterli mum yok")
    names = [i for i in D if not (i == "BTC-USDT" and raw.get("_btc_extra"))]   # BTC yalnız piyasa anahtarı için indirildiyse alınmaz
    user = {k: v for k, v in (g or {}).items() if k in BASE_KEYS}

    def cfg(k):
        # "yen": False → cfg_of yenileyicinin kendi seçimini üstüne yazmaz; sınanan model: anlık alım, izleyen stop kapalı
        return gspot.cfg_of({"gspot": {**user, "on": True, "yen": False, "instant": True, "trail": False,
                                       "step_pct": k[0], "lot_tp_pct": k[1], "stop_pct": k[2], "max_coins": k[3]}})
    c0 = cfg((STEP[0], TP[0], STOP[0], COINS[0]))
    _prep(D, c0["sma_n"], c0["vol_k"], c0["cf"])
    MK = _market(D)
    R, H = {}, {}
    for st in STEP:
        for tp in TP:
            for sl in STOP:
                for mc in COINS:
                    k = (st, tp, sl, mc)
                    e, s = _sim(D, MK, cfg(k), i0, n, names, base)
                    R[k] = _stats(e, base) + (s["tp"] + s["stop"],)
                    e2, _ = _sim(D, MK, cfg(k), i0, n, names, base, fee=gspot.FEE * 1.5)
                    H[k] = round((e2[-1] / base - 1) * 100, 1)
    ck = (cur["step"], cur["tp"], cur["stop"], cur["coins"]) if cur else None
    pick, good, n_ok = choose(R, H, ck)
    tk = (trial["cfg"]["step"], trial["cfg"]["tp"], trial["cfg"]["stop"], trial["cfg"]["coins"]) if trial else None
    if tk in good and ck not in good:
        pick = tk   # denemedeki ayar hâlâ şartları sağlıyor: deneme yarıda başka ayara geçmez
    best = max(R, key=lambda k: (R[k][0], k))
    n_uni = len(names)
    as_cfg = lambda k: {"step": k[0], "tp": k[1], "stop": k[2], "coins": k[3], "uni": max(5, min(60, int(uni or n_uni)))}
    out = {"pick": None, "res": None, "why": "", "n": len(R), "ok": n_ok, "pass": len(good), "coins": n_uni, "days": DAYS,
           "best": {"cfg": as_cfg(best), "res": list(R[best][:4])}, "names": names,
           "grid": [[*k, *R[k], H[k]] for k in sorted(R)]}
    if tk in R:     # deneme: yalnız başladığından beri oluşan mumlar (seçimi etkilemeyen veri)
        end = min(x[-1][0] for i, x in raw.items() if isinstance(x, list) and len(x) >= 2000)
        i1 = max(i0, n - max(0, int((end - trial["ts"] * 1000) // BAR)))
        if n - i1 >= 96:
            e, s = _sim(D, MK, cfg(tk), i1, n, [x for x in names if x in trial["u"]] if trial.get("u") else names, base)
            out["fwd"] = {"cfg": trial["cfg"], "ts": trial["ts"], "pct": round((e[-1] / base - 1) * 100, 2), "n": s["tp"] + s["stop"]}
    ca = pick or min(R, key=lambda k: (-min(R[k][1], R[k][2]), -R[k][0], k))   # elle test için aday (seçimi etkilemez)
    out["cand"] = {"cfg": as_cfg(ca), "res": [*R[ca][:4], H[ca], R[ca][4]], "fails": fails(R, H, ca)}
    if pick:
        v = R[pick]
        out["pick"], out["res"] = as_cfg(pick), [v[0], v[1], v[2], v[3], H[pick], v[4]]
        out["why"] = (f"{DAYS} günlük test ({n_uni} coin): {_p(v[0])} (yarılar {_p(v[1])} / {_p(v[2])} · en büyük düşüş %{v[3]:.0f} · "
                      f"{v[4]} satış); 1,5 kat ücretle {_p(H[pick])}; komşu ayarlar da iki yarıda artı.")
    else:
        b = R[best]
        out["why"] = (f"{DAYS} günlük testte ({n_uni} coin) {len(R)} ayarın hiçbiri şartları sağlamadı (iki yarıda artı olan: {n_ok}). "
                      f"En iyisi {_p(b[0])} (yarılar {_p(b[1])} / {_p(b[2])}): {_name(as_cfg(best))}. Global yeni alıma kapalı.")
    return out


def fetch(days, n, threads=3, pause=0.12):
    """OKX herkese açık 15 dk mumları: Global spot evreni (gspot._fetch süzgeciyle en hacimli n coin + BTC)."""
    import urllib.error
    from . import gspot, httpcache

    def get(path):
        for a in range(6):
            try:
                d = httpcache.get_json(gspot.BASE + path, timeout=15, headers={"User-Agent": "masal/1.0"})
                if d.get("code") != "0":
                    raise RuntimeError(d.get("msg"))
                return d["data"]
            except Exception as e:
                if a == 5:
                    raise
                time.sleep((3.0 if isinstance(e, urllib.error.HTTPError) and e.code == 429 else 1.0) * (a + 1))

    ok = {x["instId"] for x in get("/api/v5/public/instruments?instType=SPOT")
          if x.get("quoteCcy") == "USDT" and x.get("state") == "live" and str(x.get("instCategory") or "1") == "1"
          and x.get("ruleType", "normal") == "normal"}
    cand = []
    for t in get("/api/v5/market/tickers?instType=SPOT"):
        i = t["instId"]
        b0 = i.split("-")[0]
        if i not in ok or b0 in gspot.STABLE or b0.endswith(("3L", "3S", "UP", "DOWN")):
            continue
        try:
            b, a, v = float(t.get("bidPx") or 0), float(t.get("askPx") or 0), float(t.get("volCcy24h") or 0)
        except ValueError:
            continue
        if a > 0 and b > 0 and (a - b) / a <= 0.003:
            cand.append((v, i))
    uni = [i for _, i in sorted(cand, reverse=True)[:n]]
    extra = "BTC-USDT" not in uni
    if extra:
        uni.append("BTC-USDT")
    need = days * 96 + 300
    data, lock, todo = {}, threading.Lock(), list(uni)

    def work():
        while True:
            with lock:
                if not todo:
                    return
                inst = todo.pop(0)
            rows, after = {}, None
            try:
                while len(rows) < need:
                    page = get(f"/api/v5/market/history-candles?instId={inst}&bar=15m&limit=100" + (f"&after={after}" if after else ""))
                    if not page:
                        break
                    for r in page:
                        if r[8] == "1":
                            rows[int(r[0])] = (int(r[0]), float(r[4]), float(r[2]), float(r[3]), float(r[6]))
                    after = page[-1][0]
                    time.sleep(pause)
            except Exception as e:
                print("Atlandı (Global yenileyici):", inst, str(e)[:80], flush=True)
                continue    # yarım geçmişle sınanmaz
            with lock:
                data[inst] = [rows[k] for k in sorted(rows)][-need:]
    th = [threading.Thread(target=work, daemon=True) for _ in range(threads)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    if extra:
        data["_btc_extra"] = True   # BTC yalnız piyasa anahtarı için indirildi: alım evreninde değil
    return data


if __name__ == "__main__" and len(sys.argv) >= 4 and sys.argv[1] == "tarama":
    with open(sys.argv[2]) as f:
        _inp = json.load(f)
    if len(sys.argv) >= 5:      # deneme: mumlar dosyadan (ağa çıkmaz)
        with open(sys.argv[4]) as f:
            _raw = json.load(f)
        _raw = _raw.get("data", _raw)
    else:
        _raw = fetch(DAYS, int(_inp.get("uni") or UNI[1]))
    _res = scan(_raw, _inp.get("g"), _inp.get("uni"), float(_inp.get("base") or 1000.0), _clean(_inp.get("cur")),
                kagit.clean(_inp.get("trial"), _clean))
    with open(sys.argv[3], "w") as f:
        json.dump(_res, f, ensure_ascii=False)
