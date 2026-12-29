"""Kural yenileyici: Futures çekirdek kuralını (kaldirac.CORE: kırılım saati, zarar durdur, kâr al) haftada bir (masa
%10 eridiyse hemen, en çok günde bir) son
180 günün saatlik mumlarında yeniden sınar; daha sağlam bir ayar bulursa kendisi geçer ve bildirir.

Neden: 1.149.6'da eski kuralın (12 sa / 6 / 24) son 90 günde −%23 zararda olduğu elle bulundu. Bu ajan aynı eskimeyi
kendisi yakalar. Geçmişe uydurmayı önleyen şartlar (hepsi gerekir):
  - iki yarı (ilk 90 / son 90 gün) ayrı ayrı artı,
  - komşu ayarlar (kırılım bir adım, stop bir adım öte) da iki yarıda artı (tek şanslı noktaya geçilmez),
  - ücret 1,5 kat sayıldığında da artı (doğrulayıcı),
  - şimdiki kuraldan açıkça iyi: kötü yarısı en az 3 puan yüksek, toplamı düşük değil, en büyük düşüşü en fazla
    10 puan kötü. Şimdiki kural iki yarıdan birinde ekside ise şartları sağlayan en iyi ayara geçilir.
Hiçbir ayar şartları sağlamazsa kural değişmez; şimdiki kural da ekside ise yeni giriş durur (1.183.0:
Spot / Global yenileyicileri gibi). Eldeki pozisyonlar kendi stop / kâr al kurallarıyla yönetilir.

Tarama ayrı bir süreçte yapılır (python -m bot.kural_yen tarama): uzun hesap botun turlarını yavaşlatmaz. Yalnız herkese
açık piyasa verisi okunur; emir vermez. Seçim state["kyen"]'e yazılır, her tur kaldirac.CORE'a uygulanır; kaldirac.CORE
değişince aylık hisse seçimi de kendiliğinden yenilenir (hisse_sec.due)."""
import json
import os
import sys
import tempfile
import threading
import time

from . import kagit

EVERY = 7 * 86400   # haftada bir (kural ancak açıkça iyiyse değişir)
URGENT_DD = 0.10   # acil tetik: Futures gerçek masa bütçesinin %10'u kadar eridiyse haftayı beklemeden test
URGENT_GAP = 86400  # acil test en çok günde bir
RETRY = 12 * 3600
DAYS = 180
BRK = (24, 30, 36, 42, 48)
SL = (6.0, 7.0, 8.0)
TP = (12.0, 18.0, 24.0)
KEYS = ("brk_h", "sl_atr", "tp_atr")


def _p(v):
    """Yüzde, Türkçe biçim: +%36,1 / −%3,8"""
    return ("+" if v >= 0 else "−") + "%" + f"{abs(v):.1f}".replace(".", ",")
_TH = {"cur": None, "t": None, "res": None, "try": 0.0, "man": None}   # man: süren tarama elle istendiyse isteğin kimliği (bot.kurallar)
ST = {"open": True}  # yeni giriş kapısı: tarama yokken açık (eski kayıt); weak tarama kapatır


def clean(c):
    """Çekirdek seçimi geçerliyse temiz kopya, değilse None (bozuk kayıt / istek motoru bozmasın)."""
    if not isinstance(c, dict) or any(isinstance(c.get(k), bool) for k in KEYS):
        return None
    try:
        b, s, t = float(c["brk_h"]), float(c["sl_atr"]), float(c["tp_atr"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (b == b and s == s and t == t and b == int(b)):
        return None
    if 6 <= b <= 96 and 2 <= s <= 15 and 4 <= t <= 60:
        return {"brk_h": int(b), "sl_atr": s, "tp_atr": t}
    return None


def apply(state):
    """Kayıtlı seçimi motorun çekirdeğine uygular (her tur, ayarlar okunmadan önce).
    Kapı: son tarama 'weak' ise (sağlam artı ayar yok) yeni giriş kapalı; tarama yoksa açık kalır."""
    from . import kaldirac
    k = state.get("kyen") if isinstance(state.get("kyen"), dict) else {}
    c = clean(k.get("core"))
    if c:
        kaldirac.CORE.update(c)
    cu = k.get("cur") if isinstance(k.get("cur"), list) else None
    old_weak = (k.get("weak") is None and not k.get("pick") and cu is not None and len(cu) >= 3
                and not (cu[1] > 0 and cu[2] > 0))  # 1.183.5: kapıdan önceki kayıt (weak alanı yok) da aynı kuralla okunur
    if k.get("open") is False or k.get("weak") is True or old_weak:
        ST["open"] = False
    else:
        ST["open"] = True


def allow(lv=None):
    """settings.apply için: Futures yeni işleme açık mı. Kullanıcı kendi kuralını kullanıyorsa (auto kapalı) True."""
    if isinstance(lv, dict) and lv.get("auto", True) is False:
        return True
    return ST["open"] is True


def set_core(state, core, why="", ok=False):
    """Elle uygulama / yedekten geri dönüş (bot.kurallar): seçimi kayda yazar ve motora uygular. Test zamanı (ts) değişmez:
    haftalık otomatik test takvimi aynı kalır. Geçersiz seçimde hiçbir şey değişmez (False)."""
    from . import kaldirac
    new = clean(core)
    if not new:
        return False
    prev = {k: kaldirac.CORE[k] for k in KEYS}
    k = dict(state.get("kyen")) if isinstance(state.get("kyen"), dict) else {}
    # 1.183.8: testte iki yarıda artı olan öneri (ok) kapıyı açar; şartları sağlamayan (zorla) uygulama ve yedekten
    # geri dönüş kapıyı KAPALI tutar: o kuralın sağlamlığı bilinmiyor, bir sonraki haftalık tarama karar verir
    k.update(core=new, prev=prev, changed=int(time.time()), why=str(why)[:400], weak=not ok, open=bool(ok),
             recheck=not ok, untested=not ok, trial=None)  # 1.183.10: sınanmamış kural hemen sınanır; untested: uygulama "kural sınanmadı" yazar
    state["kyen"] = k
    apply(state)
    return True


def test_now(state, S, rid):
    """Elle test (bot.kurallar): tarama boştaysa aynı ayrı süreçte başlatır; sonuç tick'te kayda GEÇİRİLMEZ, bekleyen öneri
    olur. Dönen: "" başladı · "busy" başka tarama sürüyor (sırada bekler) · diğerleri: neden başlatılamadı."""
    from . import kurallar
    if (_TH["t"] is not None and _TH["t"].is_alive()) or _TH["res"] is not None or kurallar.scanning("kyen"):
        return "busy"
    lv = (S or {}).get("lev") or {}
    if lv.get("auto", True) is False:
        return "Futures kendi ayarınla çalışıyor (otomatik kural kapalı); çekirdek kural kullanılmadığı için test edilmedi."
    coins = [c for c in (lv.get("coins") or []) if isinstance(c, str)][:30]
    if len(coins) < 3:
        return "Futures'ta en az 3 coin izlenmeli; test edilmedi."
    from . import kaldirac
    cur = {k: kaldirac.CORE[k] for k in KEYS}
    _TH["man"] = rid
    _TH["cur"] = dict(cur)  # 1.183.9: sınanan kural (sonuç gelince hâlâ aynı mı)
    _TH["t"] = threading.Thread(target=_run, args=(coins, cur), daemon=True)
    _TH["t"].start()
    return ""


def urgent(state):
    """Acil tetik: Futures gerçek masası bütçesinin URGENT_DD kadar altına indiyse (zarar büyüyor) True."""
    R = state.get("levr") if isinstance(state.get("levr"), dict) else {}
    try:
        f, e = float(R.get("funded") or 0), float(R.get("eq") or 0)
    except (TypeError, ValueError):
        return False
    return f > 0 and e > 0 and e <= f * (1 - URGENT_DD)


def due(state, now=None):
    k = state.get("kyen") if isinstance(state.get("kyen"), dict) else {}
    age = (now or time.time()) - float(k.get("ts") or 0)
    from . import kaldirac
    if k.get("ts") and k.get("lad") != kaldirac.LAD_VER:
        return True  # 1.185.1: son tarama eski kademe düzeniyle yapılmıştı; yeni kademeyle bir kez yeniden sınanır
    return bool(k.get("recheck")) or age >= EVERY or (age >= URGENT_GAP and urgent(state))


def tick(state, S, N=None):
    """Her tur: biten taramayı kayda geçirir (gerekirse kuralı değiştirir, bildirir); süresi geldiyse yenisini başlatır."""
    if _TH["res"] is not None:
        res, _TH["res"] = _TH["res"], None
        man, _TH["man"] = _TH.get("man"), None
        tested, _TH["cur"] = _TH.get("cur"), None
        from . import kaldirac
        same = tested is None or tested == {kk: kaldirac.CORE[kk] for kk in KEYS}
        if man:     # elle test: bot kendisi uygulamaz, öneri olarak bekler
            from . import kurallar
            kurallar.proposal(state, "kyen", man, res, N, stale=not same)
            k = state.get("kyen") if isinstance(state.get("kyen"), dict) else None
            cu = res.get("cur") if isinstance(res, dict) else None
            if k is not None and same and isinstance(cu, (list, tuple)) and len(cu) >= 3:
                # 1.183.9: kapı ŞİMDİKİ kuralın kendi sonucuna göre (aday bulunsa da; aday ancak onaylanınca uygulanır).
                # Tarama sürerken kural değiştiyse (geri dönüş, uygulama) sonuç eski kuralındır: kapıya dokunulmaz.
                ok = cu[1] > 0 and cu[2] > 0
                # kullanıcının seçtiği, henüz sınanmamış kural (yedekten dönüş, zorla uygulama) test sağlamsa beklemeden açılır
                was = ST["open"] is True or k.get("untested") is True    # 1.211.0: kapalı masayı elle test açmaz; haftalık test kâğıt üstünde deneyip açar
                k.update(cur=list(cu), curh=res.get("cur_hard"), weak=not ok, open=ok and was, untested=False,
                         why=(f"Elle test: şimdiki kural {DAYS} günde {_p(cu[0])} (yarılar {_p(cu[1])} / {_p(cu[2])}); "
                              + ("zayıf, yeni kripto girişi kapalı." if not ok else "sağlam, yeni giriş açık." if was
                                 else "sağlam; yeni giriş kâğıt üstündeki denemeden sonra açılır.")))
                apply(state)
        elif same:
            _record(state, res, N)
        else:
            _TH["try"] = 0  # tarama sürerken kural değişti: sonuç atılır, şimdiki kural hemen yeniden sınanır
    now = time.time()
    if not due(state, now) or (_TH["t"] is not None and _TH["t"].is_alive()) or now - _TH["try"] < RETRY:
        return
    from . import kurallar
    if kurallar.scanning("kyen"):
        return  # başka bir yenileyici tarıyor: iki ağır tarama aynı anda çalışmaz (bitince bu başlar)
    lv = (S or {}).get("lev") or {}
    if lv.get("auto", True) is False:
        return  # kullanıcı kendi ayarını kullanıyor: çekirdek kullanılmaz, taranmaz
    coins = [c for c in (lv.get("coins") or []) if isinstance(c, str)][:30]
    if len(coins) < 3:
        return
    from . import kaldirac
    cur = {k: kaldirac.CORE[k] for k in KEYS}
    _TH["try"] = now
    _TH["cur"] = dict(cur)  # 1.183.9: sınanan kural (sonuç gelince hâlâ aynı mı)
    _TH["t"] = threading.Thread(target=_run, args=(coins, cur, kagit.clean((state.get("kyen") or {}).get("trial"), clean)), daemon=True)
    _TH["t"].start()


def _run(coins, cur, trial=None):
    from . import kurallar
    rid = _TH.get("man")  # elle test kimliği: durdurulursa sonuç yazılmaz (kurallar.put_res)
    try:
        with tempfile.NamedTemporaryFile("w+", suffix=".json", delete=False) as f:
            out = f.name
        r = kurallar.run_scan(_TH, [sys.executable, "-m", "bot.kural_yen", "tarama", ",".join(coins), json.dumps(cur), out, json.dumps(trial)],
                           cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), timeout=3 * 3600,
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout or "?").strip().splitlines()[-1][:160])
        with open(out) as f:
            kurallar.put_res(_TH, rid, json.load(f))
        os.unlink(out)
    except Exception as e:
        print("Kural yenileyici taranamadı (sonra yeniden denenir):", str(e)[:160])


def _record(state, res, N):
    from . import kaldirac
    prev = {k: kaldirac.CORE[k] for k in KEYS}
    new = clean(res.get("pick"))
    old = state.get("kyen") if isinstance(state.get("kyen"), dict) else {}
    was = ST["open"] is True
    kapali = not was        # bildirim için gerçek önceki durum
    now, why = int(time.time()), res.get("why", "")
    weak, open_ = bool(res.get("weak")), not bool(res.get("weak"))
    cu = res.get("cur")
    cur_ok = not weak and isinstance(cu, (list, tuple)) and len(cu) >= 3 and cu[1] > 0 and cu[2] > 0
    tr0 = kagit.clean(old.get("trial"), clean)
    aday = new if new and new != prev else clean(prev) if not weak and not was else None
    if not was and tr0 and res.get("trial_ok") is True:
        aday = tr0["cfg"]       # denemedeki ayar hâlâ sağlam: aday her hafta değişip denemeyi sıfırlamasın
        new = aday if aday != prev else None
    if old.get("untested") is True and cur_ok and not was:
        aday, was = (new if new and new != prev else None), True    # kullanıcının seçtiği kural testte sağlam çıktı: beklemeden açılır
    passed, trial = kagit.step(tr0, aday, res.get("fwd"), lambda a, b: a == b, now)
    if aday:
        # 1.211.0: yeni kural (ya da kapalıyken yeniden sağlam çıkan şimdiki kural) gerçek parayla hemen kullanılmaz;
        # önce kagit.DAYS gün kâğıt üstünde denenir. Açık masada şimdiki kural hâlâ sağlamsa o sürer
        if passed:
            why, trial = f"{why}\nKâğıt üstündeki denemeyi de geçti: {kagit._p(trial['pct'])}.", None
        else:
            why, new, open_ = f"{why}\n{kagit.text(trial, now)}", None, was and cur_ok
    k = {"ts": now, "days": DAYS, "cur": cu, "best": res.get("best"), "why": why,
         "core": (state.get("kyen") or {}).get("core") or prev, "curh": res.get("cur_hard"), "trial": trial,
         "weak": weak, "open": open_, "untested": False, "lad": kaldirac.LAD_VER}
    if new and new != prev:
        from . import kurallar
        kurallar.auto_backup(state, "kyen")    # değişmeden hemen önce eski hâl yedeklenir
        k["core"], k["prev"], k["changed"] = {kk: new[kk] for kk in KEYS}, prev, k["ts"]
        k["pick"] = kurallar.nums_kyen(res.get("cand")) if clean((res.get("cand") or {}).get("core")) in (None, k["core"]) else None   # yeni kuralın test rakamları (cur: eski kuralınkiler)
        state["kyen"] = k
        kurallar.log(state, "kyen", "change", prev, k["core"], res=kurallar.nums_kyen(res.get("cand")), why=why)
        apply(state)
        msg = (f"Futures kuralı yenilendi: kırılım {prev['brk_h']}→{new['brk_h']} sa, stop {prev['sl_atr']:g}→{new['sl_atr']:g} ATR, "
               f"kâr al {prev['tp_atr']:g}→{new['tp_atr']:g} ATR. {why}")
        print(msg)
        if N:
            N.add("rules", "Kural yenileyici · kural değişti", msg, 3, ["arrows_counterclockwise"])
    else:
        state["kyen"] = k
        print("Kural yenileyici: kural değişmedi.", why)
        apply(state)
        if N and not weak and open_ and kapali:
            N.add("rules", "Kural yenileyici · yeni giriş açıldı", why, 3, ["white_check_mark"])
        elif N and was and not weak and not open_:
            N.add("rules", "Kural yenileyici · yeni giriş kapalı",
                  why + "\nŞimdiki kural zayıfladı: yeni Futures girişi durdu; açık pozisyonlar kurallarıyla yönetilir.", 4, ["warning"])
        elif N and trial and trial["ts"] == now:
            N.add("rules", "Kural yenileyici · kâğıt üstünde deneme", why, 2, ["memo"])
        if res.get("weak") and N and kapali:    # zaten kapalıydı: her testte "durdu" diye uyarmaz (Global / Spot ile aynı)
            N.add("rules", "Kural yenileyici · kapalı tutuyor", why, 2, ["lock"])
        elif res.get("weak") and N:
            N.add("rules", "Kural yenileyici · yeni giriş kapalı",
                  (res.get("why", "") + " Yeni Futures girişi durdu; açık pozisyonlar kurallarıyla yönetilir."), 4, ["warning"])
        elif res.get("weak"):
            print("Kural yenileyici: sağlam artı ayar yok; Futures yeni girişe kapalı.")


# ---------------- tarama (ayrı süreçte) ----------------

def _scan(coins, cur, trial=None):
    from . import kaldirac as K
    S = {}
    for c in coins:
        try:
            s = K.history(c, DAYS * 24 + 300)
            if len(s) >= DAYS * 24:
                S[c] = s
        except Exception:
            pass
        time.sleep(0.2)
    if len(S) < 3:
        raise RuntimeError("yeterli mum verisi yok")
    h = DAYS // 2
    first = {c: s[:len(s) - h * 24] for c, s in S.items()}
    base = {**K.DEFAULT, **K.CORE, "auto": True, "max_pos": 5, "coins": list(S)}

    def run(b, sl, tp):
        cfg = {**base, "brk_h": b, "sl_atr": sl, "tp_atr": tp}
        t = K.replay(S, cfg, DAYS)
        a = K.replay(first, cfg, DAYS - h)
        z = K.replay(S, cfg, h)
        return [round(t["pnl_pct"], 1), round(a["pnl_pct"], 1), round(z["pnl_pct"], 1), round(t["max_drawdown"], 1), int(t["trades"])]

    R = {}
    for b in BRK:
        for sl in SL:
            for tp in TP:
                R[(b, sl, tp)] = run(b, sl, tp)
    ck = (int(cur["brk_h"]), float(cur["sl_atr"]), float(cur["tp_atr"]))
    if ck not in R:
        R[ck] = run(*ck)
    ok = lambda k: k in R and R[k][1] > 0 and R[k][2] > 0

    def stable(k):
        b, sl, tp = k
        i, j = BRK.index(b), SL.index(sl)
        nb = [(BRK[x], sl, tp) for x in (i - 1, i + 1) if 0 <= x < len(BRK)] + [(b, SL[y], tp) for y in (j - 1, j + 1) if 0 <= y < len(SL)]
        return len(nb) >= 2 and all(ok(n) for n in nb)

    cands = sorted((k for k in R if k[0] in BRK and k[1] in SL and ok(k) and stable(k)),
                   key=lambda k: (-min(R[k][1], R[k][2]), -R[k][0]))
    cu = R[ck]
    cur_ok = cu[1] > 0 and cu[2] > 0
    pick, why, weak = None, "", False
    tk = (trial["cfg"]["brk_h"], trial["cfg"]["sl_atr"], trial["cfg"]["tp_atr"]) if trial else None
    first5 = cands[:5]
    if tk in cands and tk != ck:    # denemedeki ayar hâlâ şartları sağlıyorsa önce o: deneme yarıda başka ayara geçmez
        v = R[tk]
        if (not cur_ok) or (min(v[1], v[2]) >= min(cu[1], cu[2]) + 3 and v[0] >= cu[0] and v[3] <= cu[3] + 10):
            first5 = [tk] + [k for k in first5 if k != tk]
    for k in first5:
        v = R[k]
        better = (not cur_ok) or (min(v[1], v[2]) >= min(cu[1], cu[2]) + 3 and v[0] >= cu[0] and v[3] <= cu[3] + 10)
        if not better:
            break  # en sağlam aday bile şimdikinden açıkça iyi değil
        hard = K.replay(S, {**base, "brk_h": k[0], "sl_atr": k[1], "tp_atr": k[2], "fee_pct": base["fee_pct"] * 1.5}, DAYS)
        if hard["pnl_pct"] > 0:
            pick = {"brk_h": k[0], "sl_atr": k[1], "tp_atr": k[2]}
            why = (f"{DAYS} günlük test: yeni {_p(v[0])} (yarılar {_p(v[1])} / {_p(v[2])}, en büyük düşüş %{v[3]:.0f}), "
                   f"eski {_p(cu[0])} (yarılar {_p(cu[1])} / {_p(cu[2])}); 1,5 kat ücretle {_p(hard['pnl_pct'])}.")
            break
    if not pick:
        if cur_ok:
            why = f"Şimdiki kural hâlâ sağlam ({DAYS} gün {_p(cu[0])}, yarılar {_p(cu[1])} / {_p(cu[2])})."
        else:
            weak = True
            why = (f"Şimdiki Futures kuralı son {DAYS} günde zayıf (yarılar {_p(cu[1])} / {_p(cu[2])}) ve şartları sağlayan "
                   "daha iyi bir ayar bulunamadı; kural değiştirilmedi. Yeni giriş kapalı, açık pozisyonlar yönetilir.")
    best = R[cands[0]] if cands else None
    hard_of = lambda k: round(K.replay(S, {**base, "brk_h": k[0], "sl_atr": k[1], "tp_atr": k[2], "fee_pct": base["fee_pct"] * 1.5}, DAYS)["pnl_pct"], 1)
    fwd, trial_ok = None, False
    if trial:       # deneme: yalnız başladığından beri oluşan mumlar (seçimi etkilemeyen veri)
        d = min(DAYS, int((max(s[-1][0] for s in S.values()) / 1000 - trial["ts"]) // 86400))
        if d >= 1:
            t = K.replay(S, {**base, **trial["cfg"]}, d)
            trial_ok = cur_ok if tk == ck else tk in cands and hard_of(tk) > 0
            fwd = {"cfg": trial["cfg"], "ts": trial["ts"], "pct": round(t["pnl_pct"], 2), "n": int(t["trades"])}
    return {"pick": pick, "why": why, "weak": weak, "fwd": fwd, "trial_ok": trial_ok, "cur": cu, "best": best, "n": len(R), "coins": len(S),
            "cand": candidate(R, ck, cands, pick, hard_of), "cur_hard": hard_of(ck)}


def candidate(R, ck, cands, pick, hard_of):
    """Elle test için aday (seçimi ETKİLEMEZ; yalnız bilgi): seçim varsa o, yoksa şimdikinden başka en sağlam ayar ve
    sağlamadığı şartlar. R: {(kırılım, stop, kâr): [toplam, yarı1, yarı2, düşüş, işlem]}, cands: iki yarıda artı + komşuları
    sağlam olanlar. fails: "half" iki yarıda artı değil · "nb" komşular sağlam değil · "better" şimdikinden açıkça iyi
    değil · "fee" 1,5 kat ücretle artı değil."""
    low = lambda k: min(R[k][1], R[k][2])
    if pick:
        k = (pick["brk_h"], pick["sl_atr"], pick["tp_atr"])
    else:
        pool = [k for k in cands if k != ck] or sorted((k for k in R if k != ck and k[0] in BRK and k[1] in SL and k[2] in TP),
                                                       key=lambda k: (-low(k), -R[k][0], k))
        if not pool:
            return None
        k = pool[0]
    v, cu, fails = R[k], R[ck], []
    if not (v[1] > 0 and v[2] > 0):
        fails.append("half")
    elif k not in cands:
        fails.append("nb")
    if cu[1] > 0 and cu[2] > 0 and not (low(k) >= low(ck) + 3 and v[0] >= cu[0] and v[3] <= cu[3] + 10):
        fails.append("better")
    h = hard_of(k)
    if not h > 0:
        fails.append("fee")
    return {"core": {"brk_h": k[0], "sl_atr": k[1], "tp_atr": k[2]}, "res": list(v), "hard": h, "fails": fails}


if __name__ == "__main__" and len(sys.argv) >= 5 and sys.argv[1] == "tarama":
    res = _scan(sys.argv[2].split(","), json.loads(sys.argv[3]), kagit.clean(json.loads(sys.argv[5]), clean) if len(sys.argv) > 5 else None)
    with open(sys.argv[4], "w") as f:
        json.dump(res, f, ensure_ascii=False)
