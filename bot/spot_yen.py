"""Spot yenileyici: Spot masasının (OKX TR) Kademeli ayarını haftada bir son 180 günün 15 dk mumlarında sınar. TL çiftleri
ve USDT çiftleri AYRI AYRI sınanır (iki ayrı sonuç: "tl" ve "usdt"); şartları sağlayan ayar bulunan parite türü o ayarla
yeni alıma açılır, bulunamayan (ya da açıkken şartları bozulan) tür yeni alıma kapalı tutulur. Global yenileyici
(bot.global_yen) ile aynı mimari.

Geçmişe uydurmayı önleyen şartlar (HEPSİ gerekir; diğer yenileyicilerle aynı):
  - iki yarı (ilk 90 / son 90 gün) ayrı ayrı artı,
  - ızgaradaki komşu ayarlar (her eksende bir adım öte) da iki yarıda artı (tek şanslı noktaya geçilmez),
  - ücret 1,5 kat sayıldığında da artı,
  - en büyük düşüş %25'i geçmez, en az 30 satış var (üç beş işlemin şansı sayılmaz).
Birden çok ayar sağlıyorsa kötü yarısı en yüksek olan adaydır. Tür açıkken şimdiki ayar hâlâ sağlıyorsa yalnız aday
ondan AÇIKÇA iyiyse değiştirilir (kötü yarısı en az 3 puan yüksek, toplamı düşük değil, en büyük düşüşü en fazla 10 puan
kötü: global_yen ile aynı eşik); fark azsa dokunulmaz.

Kapı (tek yer: settings.apply): spot.yen açıkken (varsayılan), strateji Kademeli ve parite TL ya da USDT iken yenileyici
yönetir. Spot aynı anda tek paritede işlem yapar (ayarlardaki "quote"); kapıyı ve dört kuralı (adım, kademe kârı, zarar
sınırı, coin sayısı) SEÇİLİ paritenin türünün sonucu belirler, diğer türün sonucu bilgidir (pariteyi kullanıcı seçer;
yenileyici pariteyi kendisi değiştirmez, para çevirmez). Kayıt yoksa, bozuksa ya da son test STALE günden eskiyse KAPALI
sayılır. Kapalıyken yalnız YENİ alım durur (live["yen_hold"]: engine._can_open, ek kademe, anlık alım); eldeki coinler
kendi kâr al / zarar durdur kurallarıyla satılır. spot.yen kapatılırsa, başka strateji ya da başka parite (USDC, EUR)
seçilirse yenileyici karışmaz: masa kullanıcının kendi ayarıyla çalışır. Bütçe, kademe tutarları, kademe sayısı,
kullanım payı, süzgeçler, risk sınırları kullanıcının ayarından gelir; para kaydına hiç dokunulmaz. Spot masası
silinmez / kapatılmaz: yenileyici yalnız yeni alım kapısını yönetir.

Benzetim (ileriye bakmaz): botun KENDİ motoru (engine.Portfolio, Kademeli: mum kapanışında karar; hacim, düşen bıçak,
hacim patlaması, BTC 5 günlük piyasa anahtarı, günlük sayım / yarım lot, günlük sınır, acil fren) geçmiş mumlarla
çalıştırılır; ücret config.FEE_RATE, kayma config.SLIPPAGE. Modelde olmayanlar: mum içi anlık alım / satış (karar mum
kapanışında), borsadaki koruma emirleri, haber yasağı, trend avcısı, alış-satış farkı, USDT ↔ TL çevirme ücreti ve kur
değişimi (her tür kendi para biriminde sınanır). Evren bugünün en hacimli coinleridir (geçmişte listeden düşenler yok:
sonuç bir miktar iyimser olabilir).

Tarama ayrı süreçte yapılır (python -m bot.spot_yen tarama <girdi.json> <çıktı.json>): yalnız herkese açık piyasa verisi
okur (OKX TR), emir vermez, botun turunu yavaşlatmaz."""
import contextlib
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
STALE = 75 * 86400      # sn: son test bundan eskiyse hiçbir tür açık sayılmaz
START_WIN = 20 * 60     # sn: tarama yalnız oturumun ilk 20 dakikasında başlatılır (oturum ~50 dk)
TIMEOUT = 40 * 60       # sn: tarama sürecinin zaman aşımı
DAYS = 180
STEP = (2.5, 4.0)       # kademe aralığı %
TP = (2.5, 4.0, 6.0)    # kademe kârı %
STOP = (7.0, 12.0)      # zarar sınırı %
COINS = (3, 5)          # aynı anda en fazla coin
AXES = (STEP, TP, STOP, COINS)
MAX_DD = 25.0           # %: en büyük düşüş sınırı
MIN_SELLS = 30
BETTER_LOW = 3.0        # "açıkça iyi": kötü yarı en az bu kadar puan yüksek
BETTER_DD = 10.0        # ... ve en büyük düşüş en fazla bu kadar puan kötü
UNI = 30                # tür başına sınanan coin sayısı (en hacimliler)
MIN_COINS = 8           # bundan az coinle tür sınanmaz (kapalı sayılır)
BAR = 900_000
BPD = 96
KINDS = ("tl", "usdt")
QUOTE = {"tl": "TRY", "usdt": "USDT"}
LABEL = {"tl": "TL çiftleri", "usdt": "USDT çiftleri"}
# Kullanıcının ayarından benzetime geçen alanlar (yüzdeler; para tutarı yok)
BASE_KEYS = ("lot_pct", "lot2_pct", "lot3_pct", "step3_pct", "max_lots", "use_pct", "sma_hours", "trend_filter_pct", "vol_filter",
             "trail", "pos_tp_pct")
RISK_KEYS = ("trade_pct", "max_positions", "stop_pct", "daily_loss_pct", "kill_pct")

ST = {k: {"open": False, "cfg": None} for k in KINDS}   # her tur apply() doldurur; allow / over okur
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
        v = {k: float(c[k]) for k in ("step", "tp", "stop", "coins")}
    except (KeyError, TypeError, ValueError):
        return None
    if any(isinstance(c[k], bool) or not math.isfinite(x) for k, x in v.items()):
        return None
    if not (1 <= v["step"] <= 10 and 0.5 <= v["tp"] <= 15 and 3 <= v["stop"] <= 30 and 1 <= v["coins"] <= 20
            and v["coins"] == int(v["coins"])):
        return None
    return {"step": v["step"], "tp": v["tp"], "stop": v["stop"], "coins": int(v["coins"])}


def _rec(state):
    k = (state or {}).get("syen")
    return k if isinstance(k, dict) else {}


def _kd(k, kind):
    d = k.get(kind) if isinstance(k, dict) else None
    return d if isinstance(d, dict) else {}


def _ts(k):
    try:
        v = float(k.get("ts") or 0)
        return v if math.isfinite(v) else 0.0
    except (TypeError, ValueError):
        return 0.0


def kind_of(q):
    """Parite → tür ("tl" / "usdt"); sınanmayan parite (USDC, EUR) None."""
    return {"TRY": "tl", "USDT": "usdt"}.get(q) if isinstance(q, str) else None


def apply(state, now=None):
    """Kayıtlı kararı bu sürece yükler (her tur, ayarlar okunmadan önce). Bir türün açık sayılması için: open tam olarak
    True, seçim geçerli, son test STALE'den yeni ve gelecekte değil. Aksi her durumda kapalı."""
    for kind in KINDS:
        ST[kind] = {"open": False, "cfg": None}
    k = _rec(state)
    now = now or time.time()
    ts = _ts(k)
    fresh = 0 < ts <= now + 3600 and now - ts <= STALE
    for kind in KINDS:
        d = _kd(k, kind)
        c = _clean(d.get("cfg"))
        if not c:
            continue
        ST[kind]["cfg"] = c
        ST[kind]["open"] = bool(d.get("open") is True and fresh)


def managing(S):
    """Kapıyı yenileyici mi yönetiyor: spot.yen kapatılmamış, strateji Kademeli, parite sınanan türlerden (TL / USDT)."""
    if not isinstance(S, dict):
        return False
    sp = S.get("spot")
    if isinstance(sp, dict) and sp.get("yen", True) is False:
        return False
    return S.get("strategy") == "grid" and kind_of(S.get("quote")) is not None


def allow(S):
    """settings.apply için: Spot yeni alıma açık mı. Yenileyici yönetmiyorsa True (kullanıcı kendi yönetiyor)."""
    if not managing(S):
        return True
    return ST[kind_of(S.get("quote"))]["open"] is True


def over(S):
    """settings.apply için: yenileyicinin seçili parite türü için seçtiği dört kural (ayar anahtarlarıyla) ya da None.
    Yalnız yenileyici yönetirken ve bir seçim varken; tür kapandıktan sonra da geçerlidir (eldeki kademeler alındıkları
    kuralla satılır)."""
    if not managing(S):
        return None
    c = ST[kind_of(S.get("quote"))]["cfg"]
    if not c:
        return None
    return {"step_pct": c["step"], "lot_tp_pct": c["tp"], "stop_pct": c["stop"], "max_coins": c["coins"]}


def urgent(state):
    """Acil tetik: yenileyicinin açtığı Spot masası (bir türü açıkken) masadaki paranın %10'u kadar eridiyse True."""
    k = _rec(state)
    if not any(_kd(k, kind).get("open") is True for kind in KINDS):
        return False
    L = state.get("live") if isinstance(state.get("live"), dict) else {}
    eq = L.get("equity")
    try:
        last = eq[-1] if isinstance(eq, list) and eq else None
        e, f = float(last[1]), float(last[2])
    except (TypeError, ValueError, IndexError):
        return False
    return f > 0 and e > 0 and e <= f * (1 - URGENT_DD)


def due(state, now=None):
    age = (now or time.time()) - _ts(_rec(state))
    return age >= EVERY or (age >= URGENT_GAP and urgent(state))


def _busy_other():
    """Başka bir yenileyicinin taraması sürüyor mu (iki ağır tarama aynı anda çalışmaz; sıradaki oturuma kalır)."""
    try:
        from . import kurallar
        return kurallar.scanning("syen")
    except Exception:
        return False


def tick(state, S, N=None):
    """Her tur: biten taramayı kayda geçirir (türleri açar / kapatır, bildirir); süresi geldiyse yenisini başlatır."""
    if _TH["res"] is not None:
        res, _TH["res"] = _TH["res"], None
        man, _TH["man"] = _TH.get("man"), None
        if man:     # elle test: bot kendisi uygulamaz, öneri olarak bekler (yönetim kapatıldıysa öneri de yazılmaz)
            from . import kurallar
            kurallar.proposal(state, "syen", man, res if managing(S) else None, N)
        elif managing(S) and _TH.get("cur") in (None, current(state)):
            _record(state, res, S, N)
        # tarama sürerken kural elle değiştiyse sonuç eskisinindir: yazılmaz, sıradaki test yenisini sınar
        # yönetim bu arada kapatıldıysa sonuç yazılmaz: yeniden açılınca taze test yapılır
    now = time.time()
    k = _rec(state)
    stale = [kind for kind in KINDS if _kd(k, kind).get("open") is True and now - _ts(k) > STALE]
    if stale:
        # test uzun süredir yenilenemedi: eski sonuca güvenilip açık bırakılmaz
        from . import kurallar
        old = current(state)
        kurallar.auto_backup(state, "syen")
        why = f"Son test {int(STALE / 86400)} günden eski, yenilenemedi; Spot yeni alıma kapatıldı."
        for kind in stale:
            k[kind].update(open=False, changed=int(now), act="close", why=why)
        apply(state)
        print("Spot yenileyici:", why)
        kurallar.log(state, "syen", "close", old, current(state), why=why)
        if N and managing(S):
            N.add("rules", "Spot yenileyici · Spot kapandı", why + " Eldeki coinler kurallarıyla satılır.", 4, ["warning"])
    if not managing(S) or not due(state, now) or (_TH["t"] is not None and _TH["t"].is_alive()):
        return
    try:
        last_try = float(k.get("try") or 0)
    except (TypeError, ValueError):
        last_try = 0.0
    if 0 <= now - last_try < RETRY or now - _T0 > START_WIN or _busy_other():
        return
    inp = _input(state, S)
    state["syen"] = {**k, "try": int(now)}
    _TH["cur"] = current(state)
    _TH["t"] = threading.Thread(target=_run, args=(inp,), daemon=True)
    _TH["t"].start()


def _input(state, S):
    """Tarama girdisi (para tutarı yok): kullanıcının Kademeli ve risk yüzdeleri + açık türlerin şimdiki seçimi."""
    k = _rec(state)
    g = S.get("grid") if isinstance(S.get("grid"), dict) else {}
    r = S.get("risk") if isinstance(S.get("risk"), dict) else {}
    return {"g": {x: g.get(x) for x in BASE_KEYS if x in g}, "risk": {x: r.get(x) for x in RISK_KEYS if x in r},
            "cur": {kind: _clean(_kd(k, kind).get("cfg")) if _kd(k, kind).get("open") is True or _kd(k, kind).get("ara") is True else None
                    for kind in KINDS},
            "trial": {kind: kagit.clean(_kd(k, kind).get("trial"), _clean) for kind in KINDS}}


def test_now(state, S, rid):
    """Elle test (bot.kurallar): tarama boştaysa aynı ayrı süreçte başlatır; sonuç tick'te kayda GEÇİRİLMEZ, bekleyen öneri
    olur. Otomatik testin takvimine (ts / try) dokunmaz. Dönen: "" başladı · "busy" başka tarama sürüyor · "wait" oturumun
    başlangıç penceresi geçti (sonraki oturumda başlar) · diğerleri: neden başlatılamadı."""
    if not managing(S):
        return "Spot yenileyici kapalı (kendi yönetiminde, başka strateji ya da sınanmayan parite); test edilmedi."
    if (_TH["t"] is not None and _TH["t"].is_alive()) or _TH["res"] is not None or _busy_other():
        return "busy"
    if time.time() - _T0 > START_WIN:
        return "wait"
    _TH["man"] = rid
    _TH["t"] = threading.Thread(target=_run, args=(_input(state, S),), daemon=True)
    _TH["t"].start()
    return ""


def current(state):
    """Şu an yürürlükteki kayıt (bot.kurallar: geçmiş, yedek, öneri): {tl: {open, cfg}, usdt: {open, cfg}}."""
    k = _rec(state)
    out = {}
    for kind in KINDS:
        c = _clean(_kd(k, kind).get("cfg"))
        out[kind] = {"open": bool(_kd(k, kind).get("open") is True and c), "cfg": c}
    return out


def valid(new):
    """Elle uygulama / yedek girdisi: iki tür de geçerliyse temiz kopya, değilse None."""
    if not isinstance(new, dict):
        return None
    out = {}
    for kind in KINDS:
        d = new.get(kind)
        if not isinstance(d, dict) or d.get("open") not in (True, False):
            return None
        c = _clean(d.get("cfg"))
        if (d.get("cfg") is not None and not c) or (d["open"] and not c):
            return None
        out[kind] = {"open": d["open"], "cfg": c}
    return out


def set_manual(state, new, res=None, ts=None, why=""):
    """Elle uygulama / yedekten geri dönüş (bot.kurallar): iki türün kapısını ve seçimini kayda yazar, sürece uygular.
    Açmak için geçerli seçim şart; ts verilirse (o seçimin test zamanı) kayda o yazılır: apply() STALE'den eski testle
    hiçbir türü AÇMAZ ve haftalık otomatik test aynı kuralla sürer. Geçersiz girdide hiçbir şey değişmez."""
    v = valid(new)
    if not v:
        return False
    prev = _rec(state)
    now = int(time.time())
    k = dict(prev)
    opens = any(v[kind]["open"] for kind in KINDS)
    if opens and ts is not None:
        try:
            t = float(ts)
        except (TypeError, ValueError):
            return False
        if not (math.isfinite(t) and 0 < t <= now + 3600):
            return False
        k["ts"] = int(t)
    for kind in KINDS:
        d0 = _kd(prev, kind)
        old = _clean(d0.get("cfg"))
        was = d0.get("open") is True and old is not None
        o, c = v[kind]["open"], v[kind]["cfg"]
        if o == was and (c or old) == old:
            continue    # bu tür değişmiyor: kaydı (test rakamları, son değişiklik) aynen kalır
        r = _nums((res or {}).get(kind), 6) if isinstance(res, dict) else None
        d = dict(d0)
        d.update(open=o, cfg=c or old, res=r if o else None, why=str(why)[:400], changed=now, man=True,
                 act="open" if o and not was else "switch" if o else "close" if was else "hold", trial=None, ara=False)
        k[kind] = d
    state["syen"] = k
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
        r = kurallar.run_scan(_TH, [sys.executable, "-m", "bot.spot_yen", "tarama", a, b],
                           cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), timeout=TIMEOUT,
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout or "?").strip().splitlines()[-1][:160])
        with open(b) as f:
            res = json.load(f)
        if not isinstance(res, dict) or not any(isinstance(res.get(kind), dict) for kind in KINDS):
            raise RuntimeError("beklenmeyen sonuç")
        kurallar.put_res(_TH, rid, res)
    except Exception as e:
        print("Spot yenileyici taranamadı (sonra yeniden denenir):", str(e)[:160])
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


def checked_pick(r):
    """Tarama sürecinden gelen tür sonucu → (seçim, rakamlar): seçim kendi rakamlarıyla tutmuyorsa kullanılmaz."""
    if not isinstance(r, dict):
        return None, None
    pick, n = _clean(r.get("pick")), _nums(r.get("res"), 6)
    if pick and not (n and n[1] > 0 and n[2] > 0 and n[4] > 0 and n[3] <= MAX_DD):
        pick = None
    return pick, (n if pick else None)


def _record(state, res, S, N):
    """Tarama sonucunu kayda geçirir (iki tür ayrı). Açma yalnız geçerli bir seçim VE geçerli sonuç rakamlarıyla; her
    bozukluk (sonuç yok, veri yetmedi) o tür için kapalı demektir."""
    prev = _rec(state)
    before = current(state)
    now = int(time.time())
    k = {"ts": now, "days": DAYS}
    acts = {}
    for kind in KINDS:
        r = res.get(kind) if isinstance(res.get(kind), dict) else {}
        d0 = _kd(prev, kind)
        old = _clean(d0.get("cfg"))
        was = d0.get("open") is True and old is not None
        pick, n = checked_pick(r)
        why = str(r.get("why") or r.get("err") or "Test sonuç vermedi; tür yeni alıma kapalı.")[:400]
        best = r.get("best") if isinstance(r.get("best"), dict) else {}
        if not isinstance(res.get(kind), dict) or r.get("err"):
            # veri hatası: tür bu hafta yeni alıma kapanır ama deneme ve eski ayar kaybolmaz ("ara": sıradaki sağlam testte aynı
            # ayar yeniden denenmeden açılır)
            k[kind] = {**d0, "open": False, "cfg": old, "why": why, "ara": was or d0.get("ara") is True, "act": "close" if was else "hold",
                       "changed": now if was else d0.get("changed")}
            acts[kind] = k[kind]["act"]
            continue
        var = was or (d0.get("ara") is True and old is not None)
        need = bool(pick) and not (var and pick == old)
        passed, trial = kagit.step(kagit.clean(d0.get("trial"), _clean), pick if need else None, r.get("fwd"), lambda a, b: a == b, now,
                                   r.get("names"))
        if need:
            # 1.211.0: yeni ayar gerçek parayla hemen açılmaz; önce kagit.DAYS gün kâğıt üstünde denenir. Açık türde şimdiki
            # ayar hâlâ sağlamsa o sürer, yenisi yanında denenir
            if passed:
                why, trial = (why + "\nKâğıt üstündeki denemeyi de geçti: " + kagit._p(trial["pct"]) + ".")[:400], None
            else:
                keep = var and r.get("cur_ok") is True
                why = (why + "\n" + kagit.text(trial, now))[:400]
                pick, n = (old, _nums(d0.get("res"), 6)) if keep else (None, None)
        d = {"open": bool(pick), "cfg": pick or old, "res": n, "trial": trial,
             "best": {"cfg": _clean(best.get("cfg")), "res": _nums(best.get("res"), 4)} if _clean(best.get("cfg")) else None,
             "n": r.get("n"), "ok": r.get("ok"), "coins": r.get("coins"), "why": why,
             "changed": d0.get("changed"), "act": "keep" if pick else "hold"}
        if pick and not was:
            d["act"], d["changed"] = "open", now
        elif pick and pick != old:
            d["act"], d["changed"] = "switch", now
        elif not pick and was:
            d["act"], d["changed"] = "close", now
        k[kind], acts[kind] = d, d["act"]
    changed = [kind for kind in KINDS if acts[kind] in ("open", "switch", "close")]
    if changed:
        from . import kurallar
        kurallar.auto_backup(state, "syen")    # değişmeden hemen önce eski hâl yedeklenir
    state["syen"] = k
    apply(state)
    sel = kind_of((S or {}).get("quote"))
    order = [x for x in (sel, *KINDS) if x in KINDS]
    order = list(dict.fromkeys(order))
    # tür başına bir satır: bildirim ve uygulama satır satır çevirir (her tür cümlesi tek kalıp)
    text = "\n".join(f"{LABEL[kind]}: {k[kind]['why']}" for kind in order)
    if changed:
        act = next((a for a in ("close", "open", "switch") if any(acts[x] == a for x in changed)), "switch")
        if sel in changed:
            act = acts[sel]
        kurallar.log(state, "syen", act, before, current(state),
                     res={kind: kurallar.nums_gyen(k[kind].get("res")) for kind in KINDS if k[kind].get("res")} or None, why=text)
    print("Spot yenileyici:", " · ".join(f"{kind} {acts[kind]}" for kind in KINDS), "·", text.replace("\n", " "))
    if not N:
        return
    a = acts.get(sel) if sel else None
    if a == "open":
        N.add("rules", "Spot yenileyici · Spot açıldı", f"Spot yeni alıma açıldı ({LABEL[sel]}): {_name(k[sel]['cfg'])}.\n{text}", 4,
              ["white_check_mark"])
    elif a == "switch":
        N.add("rules", "Spot yenileyici · ayar değişti", f"Spot ayarı yenilendi ({LABEL[sel]}): {_name(k[sel]['cfg'])}.\n{text}", 3,
              ["arrows_counterclockwise"])
    elif a == "close":
        N.add("rules", "Spot yenileyici · Spot kapandı", f"Spot yeniden yeni alıma kapatıldı ({LABEL[sel]}). Eldeki coinler kurallarıyla satılır.\n{text}",
              4, ["warning"])
    elif a == "hold":
        N.add("rules", "Spot yenileyici · kapalı tutuyor", text, 2, ["lock"])
    elif changed:   # seçili türde değişiklik yok; diğer türün durumu değişti (yalnız bilgi)
        N.add("rules", "Spot yenileyici · test sonucu", text, 2, ["information_source"])


def _why_one(why, kind, best):
    """İki türün ortak açıklaması tek türe indirilir. Kayıtlı en iyi sonuç açıklamadaki yüzdeyle tutmuyorsa rakam yazılır."""
    why = str(why or "")
    lab, other = LABEL[kind], LABEL["usdt" if kind == "tl" else "tl"]
    if lab in why and other in why:
        cuts = [why.find(x) for x in (lab, other) if why.find(x) >= 0]
        pre = why[:min(cuts)].strip()
        start = why.find(lab)
        nxt = why.find(other, start + len(lab))
        body = why[start:nxt if nxt > start else len(why)].strip()
        why = ((pre + "\n") if pre else "") + body
    res = (best or {}).get("res") if isinstance(best, dict) else None
    if isinstance(res, (list, tuple)) and res:
        try:
            pct = float(res[0])
        except (TypeError, ValueError):
            pct = None
        if pct is not None:
            shown = _p(pct)
            if shown not in why and f"{pct:.1f}".replace(".", ",") not in why:
                why = (why + f" Kayıttaki en iyi sonuç {shown}.").strip()
    return why[:400]


def public(state):
    """Herkese açık özet (yalnız piyasa testi; para bilgisi yok): uygulama Ajan masasında ve Spot sekmesinde gösterir."""
    k = (state or {}).get("syen")
    if not isinstance(k, dict):
        return None
    ts = _ts(k)
    fresh = 0 < ts and time.time() - ts <= STALE
    out = {"ts": k.get("ts"), "days": k.get("days")}
    for kind in KINDS:
        d = _kd(k, kind)
        o = {x: d.get(x) for x in ("res", "best", "n", "ok", "coins", "why", "changed", "act")}
        o["cfg"] = _clean(d.get("cfg"))
        o["trial"] = kagit.public(kagit.clean(d.get("trial"), _clean))
        o["open"] = bool(d.get("open") is True and o["cfg"] and fresh)
        o["why"] = _why_one(o.get("why"), kind, o.get("best"))
        out[kind] = o
    return out


# ---------------- benzetim ve tarama (ayrı süreçte) ----------------

def _load(rows_by_inst, mkt_rows):
    """{inst: [(ts, kapanış, hacim)]} → ortak zaman ızgarası (piyasa anahtarının BTC-USDT mumları) üstünde diziler.
    Her coin sıkıştırılmış dizilerle tutulur (yalnız var olan mumlar; motor da böyle görür); at[t] = o andaki sıra ya da −1."""
    from . import config
    raw = {i: r for i, r in rows_by_inst.items() if isinstance(r, list) and len(r) >= 2000 and i.split("-")[0] not in config.EXCLUDED}
    if not isinstance(mkt_rows, list) or len(mkt_rows) < DAYS * BPD + 500:
        raise RuntimeError("BTC mumları yok")
    if not raw:
        raise RuntimeError("yeterli coin verisi yok")
    end = min(min(r[-1][0] for r in raw.values()), mkt_rows[-1][0])
    t0 = mkt_rows[0][0]
    n = (end - t0) // BAR + 1
    D = {}
    for inst, rows in raw.items():
        ts, cl, vo = [], [], []
        for r in rows:
            if t0 <= r[0] <= end:
                ts.append(r[0])
                cl.append(float(r[1]))
                vo.append(float(r[2]))
        if len(cl) < 2000:
            continue
        at = [-1] * n
        for j, t in enumerate(ts):
            at[(t - t0) // BAR] = j
        rank, s = [1.0] * len(cl), 0.0     # engine._dip_rank: kapanış / son 20 kapanışın ortalaması
        for j, v in enumerate(cl):
            s += v
            if j >= 20:
                s -= cl[j - 20]
            m = s / min(j + 1, 20)
            rank[j] = v / m if m else 1.0
        D[inst] = {"cl": cl, "vo": vo, "at": at, "rank": rank}
    mc = [None] * n
    for r in mkt_rows:
        if t0 <= r[0] <= end:
            mc[(r[0] - t0) // BAR] = float(r[1])
    last = None
    for j in range(n):      # eksik mum: son bilinen kapanış
        if mc[j] is None:
            mc[j] = last
        last = mc[j]
    return D, n, t0, mc


def _market(mc, bph=4):
    """Piyasa anahtarı (bot.backtest ile aynı hesap): fiyat, kendinden önceki 120 saatlik kapanışın (bu mumdan geriye
    saat adımıyla) ortalamasının altında mı. Veri yetmezse kapı açık (backtest gibi)."""
    from . import gates
    h = gates.MKT_H
    out = [False] * len(mc)
    pre = [[0.0] for _ in range(bph)]   # kalan sınıfı başına önek toplamları
    idx = [0] * len(mc)
    for i, v in enumerate(mc):
        p = pre[i % bph]
        p.append(p[-1] + (v or 0.0))
        idx[i] = len(p) - 1
    for i, v in enumerate(mc):
        if i < h * bph or v is None or mc[i - h * bph] is None:
            continue
        p = pre[i % bph]
        k = idx[i]                      # p[k] = mc[i] dahil toplam
        tot = p[k - 1] - p[k - 1 - h]   # mc[i-4] … mc[i-480]
        out[i] = v < tot / h
    return out


class _Vol:
    """okx.VOL yerine: motorun o anda gördüğü hacim dizisi (son 300 kapanmış mum), istenince kesilir."""
    def __init__(self, D, cur):
        self.D, self.cur = D, cur

    def get(self, inst, default=None):
        i = self.cur.get(inst)
        if i is None:
            return default
        return self.D[inst]["vo"][max(0, i - 299): i + 1]


@contextlib.contextmanager
def _patched(vol, mk, fee):
    """Benzetim süresince motorun dış dünyaya bakan uçları geçmiş veriye bağlanır; çıkışta eski hâline döner."""
    from . import config, gates, haber, okx
    old = (okx.VOL, gates.market_state, haber.banned, config.FEE_RATE)
    okx.VOL, gates.market_state, haber.banned, config.FEE_RATE = vol, mk, (lambda inst: (False, "")), fee
    try:
        yield
    finally:
        okx.VOL, gates.market_state, haber.banned, config.FEE_RATE = old


def _sim(D, n, t0, MK, cfg, risk, i0, ref, fee=None):
    """Botun kendi motoruyla (engine.Portfolio, Kademeli) geçmiş mumlar. cfg / risk: settings.grid_cfg / risk_cfg çıktısı.
    Dönen: (mum başına değer eğrisi, satış sayısı). engine.run_bars ile aynı sıra: aynı mumda en derin düşüş önce."""
    from . import config, engine

    class P(engine.Portfolio):
        quiet = True

        def __init__(self):
            super().__init__(engine.new_state("grid"))
            self.cfg, self.risk = dict(config.STRATEGIES["grid"], **cfg), dict(risk)
            self.curve, self.sells, self.real, self.rday = [], 0, 0.0, None

        def _sell_lots(self, ts, inst, price, lots, reason):
            super()._sell_lots(ts, inst, price, lots, reason)
            self.sells += 1
            self.real += self.s["trades"][-1].get("pnl", 0)

        def start_bar(self, ts):
            super().start_bar(ts)
            if self.s["day"]["date"] != self.rday:
                self.rday, self.real = self.s["day"]["date"], 0.0

        def end_bar(self, ts):
            # engine.Portfolio.end_bar ile aynı kurallar (acil fren, günlük sınır); gün içi zarar her mumda işlem
            # listesinden yeniden toplanmaz (sayaç), değer eğrisi kırpılmadan tutulur
            s = self.s
            eq = self.equity()
            if not s["halted"] and eq < self.risk["kill_switch"]:
                for inst in list(s["positions"]):
                    px = s["last_prices"].get(inst) or s["positions"][inst]["lots"][-1]["entry"]
                    self._sell_lots(ts, inst, px, list(s["positions"][inst]["lots"]), "Acil fren")
                s["halted"] = True
                eq = self.equity()
            lim = self.risk["daily_loss_limit"]
            s["blocked_today"] = lim > 0 and self.real <= -lim
            self.curve.append(eq)
            if len(s["trades"]) > 500:
                s["trades"] = s["trades"][-500:]

    cur = {}
    state = {"t": 0}
    names = sorted(D)
    old_ref = engine.MARKET_REF
    engine.MARKET_REF = ref
    try:
        with _patched(_Vol(D, cur), lambda: ((True, "BTC 5 günlük ortalamanın altında") if MK[state["t"]] else (False, "")),
                      config.FEE_RATE if fee is None else fee):
            p = P()
            for t in range(i0, n):
                state["t"] = t
                ts = t0 + (t + 1) * BAR     # motor mumu kapanış zamanıyla tanır
                group = []
                for inst in names:
                    j = D[inst]["at"][t]
                    if j >= 0:
                        cur[inst] = j
                        group.append((D[inst]["rank"][j], inst, j))
                p.start_bar(ts)
                group.sort(key=lambda g: g[0])
                for _, inst, j in group:
                    p.on_bar(ts, inst, D[inst]["cl"][max(0, j - 299): j + 1])
                p.end_bar(ts)
                if p.s["halted"] and not p.s["positions"]:
                    p.curve.extend([p.curve[-1]] * (n - 1 - t))  # acil fren: masa durdu, değer artık değişmez
                    break
            return p.curve, p.sells
    finally:
        engine.MARKET_REF = old_ref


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


def _half_ok(R, k):
    return k in R and R[k][1] > 0 and R[k][2] > 0


def _stable(R, k):
    return _half_ok(R, k) and all(_half_ok(R, n) for n in _neighbors(k))


def better(v, cu):
    """Aday (v) şimdikinden (cu) AÇIKÇA iyi mi: kötü yarısı en az BETTER_LOW puan yüksek, toplamı düşük değil, en büyük
    düşüşü en fazla BETTER_DD puan kötü (global_yen ile aynı eşik)."""
    return min(v[1], v[2]) >= min(cu[1], cu[2]) + BETTER_LOW and v[0] >= cu[0] and v[3] <= cu[3] + BETTER_DD


def choose(R, H, cur=None):
    """Saf seçim. R: {(adım, kâr, stop, coin): (toplam, yarı1, yarı2, düşüş, satış)}, H: {aynı anahtar: 1,5 kat ücretle toplam}.
    cur: tür açıksa şimdiki ayarın anahtarı. Şimdiki ayar hâlâ şartları sağlıyorsa yalnız en sağlam aday ondan açıkça
    iyiyse değiştirilir. Dönen: (seçilen anahtar ya da None, şartları sağlayanlar [sağlamdan zayıfa], iki yarıda artı sayısı)."""
    good = [k for k in R if _stable(R, k) and R[k][3] <= MAX_DD and R[k][4] >= MIN_SELLS and H.get(k) is not None and H[k] > 0]
    good.sort(key=lambda k: (-min(R[k][1], R[k][2]), -R[k][0], k))
    pick = good[0] if good else None
    if pick and cur in good and pick != cur and not better(R[pick], R[cur]):
        pick = cur      # değişiklik az: dokunulmaz
    return pick, good, sum(1 for k in R if _half_ok(R, k))


def fails(R, H, k):
    """Bir ayarın sağlamadığı şartlar (choose ile aynı ölçütler; elle testte bilgi için): "half" iki yarıda artı değil ·
    "nb" komşular iki yarıda artı değil · "dd" düşüş sınırın üstünde · "sells" az satış · "fee" 1,5 kat ücretle artı değil ·
    "better" şimdiki (hâlâ sağlam) ayardan açıkça iyi değil."""
    out = []
    if not _half_ok(R, k):
        out.append("half")
    elif not all(_half_ok(R, n) for n in _neighbors(k)):
        out.append("nb")
    if k in R and not R[k][3] <= MAX_DD:
        out.append("dd")
    if k in R and not R[k][4] >= MIN_SELLS:
        out.append("sells")
    if not (H.get(k) is not None and H[k] > 0):
        out.append("fee")
    return out


def _as_cfg(k):
    return {"step": k[0], "tp": k[1], "stop": k[2], "coins": k[3]}


def scan_kind(kind, rows, mkt_rows, g=None, risk=None, cur=None, log=None, trial=None):
    """Bir parite türünün ızgarasını sınar. rows: {inst: [(ts, kapanış, hacim)]}; g / risk: kullanıcının Kademeli ve risk
    yüzdeleri; cur: tür açıksa şimdiki seçim. Dönen: global_yen.scan ile aynı biçim (pick, res, why, best, cand, grid…)."""
    from . import config, settings
    D, n, t0, mc = _load(rows, mkt_rows)
    if len(D) < MIN_COINS:
        raise RuntimeError("yeterli coin verisi yok")
    i0 = n - DAYS * BPD
    if i0 < 500:
        raise RuntimeError("yeterli mum yok")
    MK = _market(mc)
    ug = {**settings.DEFAULTS["grid"], **{k: v for k, v in (g or {}).items() if k in BASE_KEYS and v is not None}}
    ur = {**settings.DEFAULTS["risk"], **{k: v for k, v in (risk or {}).items() if k in RISK_KEYS and v is not None}}
    rk = settings.risk_cfg(ur)
    base = config.START_CASH
    ref = f"BTC-{QUOTE[kind]}"

    def cfg(k):
        return settings.grid_cfg({**ug, "step_pct": k[0], "lot_tp_pct": k[1], "stop_pct": k[2], "max_coins": k[3]})

    R, H = {}, {}
    for st in STEP:
        for tp in TP:
            for sl in STOP:
                for mc_ in COINS:
                    k = (st, tp, sl, mc_)
                    e, s = _sim(D, n, t0, MK, cfg(k), rk, i0, ref)
                    R[k] = _stats(e, base) + (s,)
                    if log:
                        log(f"{kind} {k} {R[k]}")

    def hard(k):
        if k not in H:
            e2, _ = _sim(D, n, t0, MK, cfg(k), rk, i0, ref, fee=config.FEE_RATE * 1.5)
            H[k] = round((e2[-1] / base - 1) * 100, 1)
        return H[k]

    for k in R:     # 1,5 kat ücret yalnız gerekenlerde sınanır: iki yarıda artı + komşuları sağlam olanlar
        if _stable(R, k):
            hard(k)
    ck = (cur["step"], cur["tp"], cur["stop"], cur["coins"]) if cur else None
    ck = ck if ck in R else None
    pick, good, n_ok = choose(R, H, ck)
    tk = (trial["cfg"]["step"], trial["cfg"]["tp"], trial["cfg"]["stop"], trial["cfg"]["coins"]) if trial else None
    if tk in good and (ck not in good or (tk != ck and better(R[tk], R[ck]))):
        pick = tk   # denemedeki ayar hâlâ şartları sağlıyor: deneme yarıda başka ayara geçmez
    best = max(R, key=lambda k: (R[k][0], k))
    n_uni = len(D)
    out = {"pick": None, "res": None, "why": "", "n": len(R), "ok": n_ok, "pass": len(good), "coins": n_uni, "days": DAYS,
           "best": {"cfg": _as_cfg(best), "res": list(R[best][:4])}, "names": sorted(D),
           "grid": [[*k, *R[k], H.get(k)] for k in sorted(R)]}
    out["cur_ok"] = ck is not None and ck in good
    if tk in R:     # deneme: yalnız başladığından beri oluşan mumlar (seçimi etkilemeyen veri)
        i1 = max(i0, min(n, (trial["ts"] * 1000 - t0) // BAR + 1))
        if n - i1 >= BPD:
            e, s = _sim({x: v for x, v in D.items() if not trial.get("u") or x in trial["u"]}, n, t0, MK, cfg(tk), rk, i1, ref)
            out["fwd"] = {"cfg": trial["cfg"], "ts": trial["ts"], "pct": round((e[-1] / base - 1) * 100, 2), "n": s}
    ca = pick or min(R, key=lambda k: (-min(R[k][1], R[k][2]), -R[k][0], k))   # elle test için aday (seçimi etkilemez)
    fl = fails(R, {**H, ca: hard(ca)}, ca)
    if not pick and ck in good and ca != ck:
        fl.append("better")
    out["cand"] = {"cfg": _as_cfg(ca), "res": [*R[ca][:4], H[ca], R[ca][4]], "fails": fl}
    if pick:
        v = R[pick]
        out["pick"], out["res"] = _as_cfg(pick), [v[0], v[1], v[2], v[3], H[pick], v[4]]
        out["why"] = (f"{DAYS} günlük test ({n_uni} coin): {_p(v[0])} (yarılar {_p(v[1])} / {_p(v[2])} · en büyük düşüş %{v[3]:.0f} · "
                      f"{v[4]} satış); 1,5 kat ücretle {_p(H[pick])}; komşu ayarlar da iki yarıda artı.")
    else:
        b = R[best]
        out["why"] = (f"{DAYS} günlük testte ({n_uni} coin) {len(R)} ayarın hiçbiri şartları sağlamadı (iki yarıda artı: {n_ok}). "
                      f"En iyisi {_p(b[0])} (yarılar {_p(b[1])} / {_p(b[2])}): {_name(_as_cfg(best))}.")
    return out


def scan(raw, g=None, risk=None, cur=None, log=None, trial=None):
    """İki türü AYRI AYRI sınar. raw: {"tl": {inst: mumlar}, "usdt": {...}, "mkt": BTC-USDT mumları}. Bir türün verisi
    yetmezse o türe {"err": …} yazılır (kapalı sayılır); diğer tür etkilenmez."""
    out = {"days": DAYS}
    cur = cur if isinstance(cur, dict) else {}
    trial = trial if isinstance(trial, dict) else {}
    mkt = raw.get("mkt") or (raw.get("usdt") or {}).get("BTC-USDT")
    for kind in KINDS:
        try:
            out[kind] = scan_kind(kind, raw.get(kind) or {}, mkt, g, risk, _clean(cur.get(kind)), log,
                                  kagit.clean(trial.get(kind), _clean))
        except Exception as e:
            out[kind] = {"err": f"Test edilemedi ({str(e)[:80]}); yeni alıma kapalı."}
            print("Spot yenileyici:", kind, "sınanamadı:", str(e)[:120], flush=True)
    return out


def fetch(days=DAYS, n=UNI, threads=3):
    """OKX TR herkese açık 15 dk mumları: her tür için Spot evreni (okx.universe süzgeciyle en hacimli n coin) + piyasa
    anahtarı için BTC-USDT. {"tl": {inst: [(ts, kapanış, hacim)]}, "usdt": {...}, "mkt": [...]}"""
    from . import okx
    uni = {kind: okx.universe(QUOTE[kind])[:n] for kind in KINDS}
    need = days * BPD + 700
    todo = [(kind, i) for kind in KINDS for i in uni[kind]]
    if "BTC-USDT" not in uni["usdt"]:
        todo.append(("mkt", "BTC-USDT"))
    data, lock = {kind: {} for kind in KINDS}, threading.Lock()

    def work():
        while True:
            with lock:
                if not todo:
                    return
                kind, inst = todo.pop(0)
            rows, after = {}, None
            try:
                while len(rows) < need:
                    params = {"instId": inst, "bar": "15m", "limit": 300}
                    if after:
                        params["after"] = after
                    page = okx._get("/api/v5/market/history-candles", params, retries=5)
                    if not page:
                        break
                    for r in page:
                        if r[8] == "1":
                            rows[int(r[0])] = (int(r[0]), float(r[4]), float(r[5]))
                    after = page[-1][0]
            except Exception as e:
                print("Atlandı (Spot yenileyici):", inst, str(e)[:80], flush=True)
                continue    # yarım geçmişle sınanmaz
            with lock:
                out = [rows[k] for k in sorted(rows)][-need:]
                if kind == "mkt":
                    data["mkt"] = out
                else:
                    data[kind][inst] = out
    th = [threading.Thread(target=work, daemon=True) for _ in range(threads)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    data.setdefault("mkt", data["usdt"].get("BTC-USDT"))
    return data


if __name__ == "__main__" and len(sys.argv) >= 4 and sys.argv[1] == "tarama":
    with open(sys.argv[2]) as f:
        _inp = json.load(f)
    if len(sys.argv) >= 5:      # deneme: mumlar dosyadan (ağa çıkmaz)
        with open(sys.argv[4]) as f:
            _raw = json.load(f)
    else:
        _raw = fetch()
    _res = scan(_raw, _inp.get("g"), _inp.get("risk"), _inp.get("cur"),
                log=(lambda s: print(s, flush=True)) if os.environ.get("SPOT_YEN_LOG") else None, trial=_inp.get("trial"))
    with open(sys.argv[3], "w") as f:
        json.dump(_res, f, ensure_ascii=False)
