"""Kurallar menüsü: dört yenileyicinin (kural_yen → Futures çekirdeği, global_yen → Global kapısı + kuralları, hisse_sec →
hisse seçimi, spot_yen → Spot kapısı + kuralları: TL ve USDT çiftleri ayrı) kalıcı geçmişi, yedekleri ve elle test / elle
uygulama istekleri. Emir vermez, paraya dokunmaz: yalnız yenileyicilerin kendi kayıtlarını (state.kyen / gyen / hsec / syen)
onların kendi uygulama işlevleriyle değiştirir.

Kayıt: state["krl"] (run.SEALED: yedek adları ve yedekteki şifreli ayar kutusu açıkta durmasın)
  hist  son HIST_MAX değişiklik: {t, d: kyen|gyen|hsec|syen|smy, a, by: oto|elle, old, new, res, why}  (para bilgisi yok)
        a: change · open · switch · close (otomatik) · apply · reject (elle test önerisi) · restore · on · off
        d "smy" = Simya bekçisi (meme_gercek._guard; yenileyici değil, yalnız geçmişe yazar): a cut · back, old/new {size}
  bak   yedekler: {id, t, name, auto, rules: {kyen, gyen, hsec, syen?}, set?}  (syen: eski yedeklerde yok → Spot'a dokunulmaz)  set: uygulamanın kullanıcının şifresiyle
        şifrelediği ayar kutusu (bot açmaz, aynen saklar; ayarı uygulama geri yükler)
  pend  bekleyen öneri (elle test sonucu; bot KENDİSİ UYGULAMAZ): {who: {id, t, old, new, ok, fails, res, cur, why}}
  q     sırada / süren elle test: {who: {id, ts, n}} (oturumlar arası kalır; tarama yeniden başlatılır)
  done  işlenmiş istek kimlikleri (aynı istek iki kez uygulanmaz) · sw: yenileyici açık / kapalı (değişince geçmişe)

İstek kanalı: ayarlar.json "kural_req" (şifreli kutuda; desk_cmd ile aynı kalıp): [{id, ts, act, ...}]
  test {who} · apply {who, pid, force} · reject {who, pid} · backup {name, set?} · restore {bid | rules} · del {bid}
Bozuk / eksik / eski / tanınmayan istek hiçbir şeyi değiştirmez. Uygulama: öneri yalnız test anındaki kural hâlâ
yürürlükteyse uygulanır (arada otomatik test değiştirdiyse düşer); şartları sağlamayan öneri yalnız force ile.

Yayın: özet "krl" (küçük: öneri, sıra, sonraki test; para yok → düz) ve docs/data/kurallar.json (geçmiş düz, yedekler
vault ile şifreli; yalnız değişince yazılır, uygulama Kurallar ekranı açılınca indirir)."""
import json
import math
import os
import subprocess
import time

from . import vault

WHO = ("kyen", "gyen", "hsec", "syen")
DESK = {"kyen": "Futures", "gyen": "Global", "hsec": "Hisse", "syen": "Spot"}
HIST_MAX = 200
AUTO_MAX = 12           # otomatik yedek: en eskisi düşer
MAN_MAX = 12            # elle yedek: dolunca yenisi alınmaz (kullanıcının yedeği sessizce silinmez)
SET_MAX = 60_000        # yedekteki şifreli ayar kutusunun en büyük boyutu (karakter)
REQ_AGE = 30 * 60       # sn: bundan eski istek işlenmez
Q_AGE = 6 * 3600        # sn: sırada bundan uzun bekleyen elle test düşer
PEND_AGE = 7 * 86400    # sn: bundan eski öneri düşer (test bayatladı)
TRIES = 6               # elle tarama en çok kaç kez başlatılır (oturum kapanınca yeniden)
OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "data", "kurallar.json")
_W = {}                 # son yazılan dosyanın imzası


def _k(state):
    k = state.get("krl")
    if not isinstance(k, dict):
        k = state["krl"] = {}
    for key, typ in (("hist", list), ("bak", list), ("done", list), ("pend", dict), ("q", dict), ("sw", dict), ("msg", dict)):
        if not isinstance(k.get(key), typ):
            k[key] = typ()
    if not isinstance(k.get("v"), int):
        k["v"] = 0
    return k


def _bump(k):
    k["v"] = int(k.get("v") or 0) + 1


def _mod(who):
    from . import global_yen, hisse_sec, kural_yen, spot_yen
    return {"kyen": kural_yen, "gyen": global_yen, "hsec": hisse_sec, "syen": spot_yen}[who]


def scanning(me=None):
    """Yenileyicilerden biri (me dışında) şu an ağır tarama yapıyor mu? Dördü de 90–180 günlük geçmişi ayrı süreçte
    sınar; aynı anda başlarlarsa işlemciyi paylaşıp birbirini (ve botun turunu) yavaşlatır. Her biri kendi taramasını
    başlatmadan önce buna bakar: süren tarama varsa sıradaki tura / oturuma kalır (takvimine dokunulmaz)."""
    for who in WHO:
        if who == me:
            continue
        try:
            t = _mod(who)._TH["t"]
            if t is not None and t.is_alive():
                return True
        except Exception:
            pass
    try:
        from . import alkac_test
        if alkac_test.busy():
            return True
    except Exception:
        pass
    return False


def _say(k, who, txt, ok=False, tone=None):
    """Ekrandaki durum satırı (son elle isteğin sonucu). tone (1.183.19, uygulama rengi metinden tahmin etmesin):
    "ok" başarı (yeşil) · "info" bilgi, değişiklik yok (gri) · "warn" yapılamadı/dikkat (turuncu). Verilmezse ok'tan."""
    tone = tone or ("ok" if ok else "warn")
    k["msg"][who] = {"t": int(time.time()), "txt": str(txt)[:300], "ok": bool(ok), "tone": tone}
    _bump(k)
    print("Kurallar ·", DESK.get(who, who), "·", txt)


# ---------------- sonuç rakamları (yalnız yüzde / sayı) ----------------

def _f(v):
    try:
        v = round(float(v), 1)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def nums_kyen(c):
    """kural_yen adayı {res: [toplam, yarı1, yarı2, düşüş, işlem], hard} → {tot, h1, h2, dd, n, fee}"""
    if not isinstance(c, dict) or not isinstance(c.get("res"), (list, tuple)) or len(c["res"]) < 5:
        return None
    r = c["res"]
    return {"tot": _f(r[0]), "h1": _f(r[1]), "h2": _f(r[2]), "dd": _f(r[3]), "n": _f(r[4]), "fee": _f(c.get("hard"))}


def nums_gyen(r):
    """global_yen sonucu [toplam, yarı1, yarı2, düşüş, 1,5 kat ücretle, satış] → aynı biçim"""
    if not isinstance(r, (list, tuple)) or len(r) < 6:
        return None
    return {"tot": _f(r[0]), "h1": _f(r[1]), "h2": _f(r[2]), "dd": _f(r[3]), "n": _f(r[5]), "fee": _f(r[4])}


def nums_syen(res):
    """spot_yen sonucu {tl: [toplam, yarı1, yarı2, düşüş, 1,5 kat ücretle, satış], usdt: [...]} → {tl: {tot…}, usdt: {tot…}}
    (yalnız rakamı olan türler); hiçbiri yoksa None."""
    out = {k: nums_gyen(res.get(k)) for k in ("tl", "usdt")} if isinstance(res, dict) else {}
    return {k: v for k, v in out.items() if v} or None


# ---------------- şimdiki kurallar / yedek içeriği ----------------

def current(state, who):
    try:
        if who == "kyen":
            from . import kaldirac, kural_yen
            return {x: kaldirac.CORE[x] for x in kural_yen.KEYS}
        if who == "gyen":
            from . import global_yen
            g = global_yen._rec(state)
            c = global_yen._clean(g.get("cfg"))
            return {"open": bool(g.get("open") is True and c), "cfg": c}
        if who == "syen":
            from . import spot_yen
            return spot_yen.current(state)
        from . import hisse_sec
        return {"pick": hisse_sec.picks(state)}
    except Exception as e:
        print("Kurallar: şimdiki kural okunamadı:", e)
        return None


def snapshot(state):
    """Yedek içeriği: dört yenileyicinin şu an yürürlükteki kaydı (para bilgisi yok)."""
    out = {w: current(state, w) for w in WHO}
    if any(v is None for v in out.values()):
        return None
    try:
        from . import global_yen
        out["gyen"]["ts"] = int(global_yen._ts(global_yen._rec(state)))
    except Exception:
        out["gyen"]["ts"] = 0
    try:
        from . import spot_yen
        out["syen"]["ts"] = int(spot_yen._ts(spot_yen._rec(state)))
    except Exception:
        out["syen"]["ts"] = 0
    return out


def valid_rules(r):
    """Yedekten / dosyadan gelen kurallar: bölümlerin hepsi geçerliyse temiz kopya, değilse None (hiçbiri uygulanmaz).
    "syen" (Spot) eski yedeklerde yoktur: yoksa None kalır ve geri dönüşte Spot'a dokunulmaz; varsa geçerli olmalıdır."""
    try:
        from . import global_yen, kural_yen
        if not isinstance(r, dict):
            return None
        core = kural_yen.clean(r.get("kyen"))
        g = r.get("gyen")
        h = r.get("hsec")
        if not core or not isinstance(g, dict) or not isinstance(h, dict) or g.get("open") not in (True, False):
            return None
        cfg = global_yen._clean(g.get("cfg"))
        if (g.get("cfg") is not None and not cfg) or (g["open"] and not cfg):
            return None
        ts = g.get("ts", 0)
        if isinstance(ts, bool) or not isinstance(ts, (int, float)) or not math.isfinite(ts) or ts < 0:
            return None
        pick = h.get("pick")
        if not isinstance(pick, list) or len(pick) > 40:
            return None
        for x in pick:
            if not (isinstance(x, str) and 1 <= len(x) <= 16 and x.isalnum() and x == x.upper()):
                return None
        sy = None
        if r.get("syen") is not None:
            from . import spot_yen
            y = r["syen"]
            sy = spot_yen.valid(y)
            sts = y.get("ts", 0) if isinstance(y, dict) else None
            if not sy or isinstance(sts, bool) or not isinstance(sts, (int, float)) or not math.isfinite(sts) or sts < 0:
                return None
            sy["ts"] = int(sts)
        return {"kyen": core, "gyen": {"open": g["open"], "cfg": cfg, "ts": int(ts)}, "hsec": {"pick": list(dict.fromkeys(pick))},
                "syen": sy}
    except Exception:
        return None


# ---------------- geçmiş ----------------

def log(state, who, act, old=None, new=None, res=None, why="", by="oto"):
    """Kalıcı geçmişe bir satır. Hata fırlatmaz (yenileyiciyi düşürmesin)."""
    try:
        k = _k(state)
        k["hist"].append({"t": int(time.time()), "d": who, "a": act, "by": by, "old": old, "new": new,
                          "res": res if isinstance(res, dict) else None, "why": str(why or "")[:400]})
        del k["hist"][:-HIST_MAX]
        _bump(k)
    except Exception as e:
        print("Kurallar: geçmiş yazılamadı:", e)


# ---------------- yedekler ----------------

def _name(v, default="Yedek"):
    v = " ".join(str(v).split())[:40] if isinstance(v, str) else ""
    return "".join(ch for ch in v if ch.isprintable() and ch not in "<>") or default


def _box(b):
    """Uygulamanın şifrelediği ayar kutusu: biçimi doğruysa aynen, değilse None (bot açmaz, yalnız saklar)."""
    if not (vault.is_sealed(b) and all(isinstance(b.get(x), str) for x in ("salt", "iv", "ct"))):
        return None
    if isinstance(b.get("iter"), bool) or not isinstance(b.get("iter", 150000), int) or len(json.dumps(b)) > SET_MAX:
        return None
    return {x: b[x] for x in ("enc", "iter", "salt", "iv", "ct") if x in b}


def _add_backup(state, name, auto, box=None, bid=None):
    k = _k(state)
    rules = snapshot(state)
    if not rules:
        return None
    now = int(time.time())
    if auto and k["bak"] and k["bak"][-1].get("auto") and k["bak"][-1].get("rules") == rules:
        return k["bak"][-1]     # aynı hâl az önce yedeklendi (art arda iki değişiklik)
    b = {"id": bid or f"y{now:x}{len(k['bak']):x}{k['v'] % 4096:x}", "t": now, "name": name, "auto": bool(auto), "rules": rules}
    if box:
        b["set"] = box
    k["bak"].append(b)
    autos = [x for x in k["bak"] if x.get("auto")]
    for x in autos[:-AUTO_MAX]:
        k["bak"].remove(x)
    _bump(k)
    return b


def auto_backup(state, who):
    """Bot bir kuralı değiştirmeden HEMEN ÖNCE çağırır. Hata fırlatmaz."""
    try:
        return _add_backup(state, f"otomatik · {DESK.get(who, who)} değişmeden önce", True)
    except Exception as e:
        print("Kurallar: otomatik yedek alınamadı:", e)
        return None


# ---------------- elle test → bekleyen öneri ----------------

def proposal(state, who, rid, res, N=None, stale=False):
    """Elle istenen tarama bitti (yenileyicinin tick'i çağırır). Kural DEĞİŞMEZ: sonuç bekleyen öneri olarak yazılır.
    res None / bozuk: test sonuçsuz. stale: test sürerken kural değişti (sonuç eski kuralın), öneri yazılmaz. Hata fırlatmaz."""
    try:
        k = _k(state)
        if (k["q"].get(who) or {}).get("id") == rid:
            k["q"].pop(who, None)
        if stale:
            _say(k, who, "Test sürerken kural değişti; sonuç eski kuralındı, öneri yazılmadı. Yeniden test et.", tone="warn")
            return
        p = _propose(state, who, res)
        if not p:
            _say(k, who, "Test sonuç vermedi; kural değişmedi.")
            return
        p.update(id=str(rid), t=int(time.time()), who=who)
        k["pend"][who] = p
        _say(k, who, "Test bitti: öneri hazır." if p["new"] is not None else "Test bitti: değişiklik önerisi yok.", ok=True,
             tone="ok" if p["new"] is not None else "info")
        if N:
            N.add("rules", "Kurallar · test bitti",
                  f"{DESK[who]}: " + ("öneri hazır (şartları sağlıyor). " if p["new"] is not None and p["ok"] else
                                     "öneri var ama şartları sağlamıyor. " if p["new"] is not None else "değişiklik önerisi yok. ")
                  + "Kurallar menüsünden bak; sen onaylamadan uygulanmaz.", 3, ["test_tube"])
    except Exception as e:
        print("Kurallar: öneri yazılamadı:", e)


def _propose(state, who, res):
    if not isinstance(res, dict):
        return None
    old = current(state, who)
    if old is None:
        return None
    why = str(res.get("why") or "")[:400]
    if who == "kyen":
        from . import kural_yen
        cand = res.get("cand") if isinstance(res.get("cand"), dict) else {}
        pick = kural_yen.clean(res.get("pick"))
        new = pick or kural_yen.clean(cand.get("core"))
        cur = res.get("cur")
        out = {"old": old, "new": new if new != old else None, "ok": bool(pick), "res": nums_kyen(cand),
               "fails": [] if pick else [x for x in (cand.get("fails") or []) if isinstance(x, str)][:6],
               "cur": nums_kyen({"res": cur}) if isinstance(cur, (list, tuple)) else None, "why": why}
        return out
    if who == "gyen":
        from . import global_yen as Y
        cand = res.get("cand") if isinstance(res.get("cand"), dict) else {}
        pick, r = Y._clean(res.get("pick")), Y._nums(res.get("res"), 6)
        if pick and not (r and r[1] > 0 and r[2] > 0 and r[4] > 0 and r[3] <= Y.MAX_DD):
            pick = None     # süreçten gelen seçim kendi rakamlarıyla tutmuyorsa (global_yen._record ile aynı kural)
        if pick:
            new = {"open": True, "cfg": pick}
            return {"old": old, "new": new if new != old else None, "ok": True, "fails": [], "res": nums_gyen(r), "cur": None, "why": why}
        cc, cr = Y._clean(cand.get("cfg")), Y._nums(cand.get("res"), 6)
        fl = [x for x in (cand.get("fails") or []) if isinstance(x, str)][:6]
        if old["open"]:     # açıkken şartlar bozuldu: kurala uygun olan kapatmak (otomatik test de bunu yapar)
            return {"old": old, "new": {"open": False, "cfg": old["cfg"]}, "ok": True, "fails": fl, "res": nums_gyen(cr), "cur": None, "why": why}
        new = {"open": True, "cfg": cc} if cc and cr else None
        return {"old": old, "new": new, "ok": False, "fails": fl or ["none"], "res": nums_gyen(cr), "cur": None, "why": why}
    if who == "syen":
        # Tür başına Global'deki kural; ikisi tek öneride. Kurala uygun bir değişiklik (şartları sağlayan seçim / bozulan
        # türü kapatma) varsa öneri yalnız onlardır; hiç yoksa şartları sağlamayan adaylar önerilir (yalnız açık onayla).
        from . import spot_yen as Y
        conf, forced, rs, fl, whys = {}, {}, {}, [], []
        for kind in Y.KINDS:
            r = res.get(kind) if isinstance(res.get(kind), dict) else {}
            o = old[kind]
            cand = r.get("cand") if isinstance(r.get("cand"), dict) else {}
            pick, n = Y.checked_pick(r)     # süreçten gelen seçim kendi rakamlarıyla tutmuyorsa kullanılmaz (_record ile aynı kural)
            whys.append(f"{Y.LABEL[kind]}: {str(r.get('why') or r.get('err') or 'test sonuç vermedi')}")
            if pick:
                rs[kind] = n
                if {"open": True, "cfg": pick} != o:
                    conf[kind] = {"open": True, "cfg": pick}
            elif o["open"]:
                rs[kind] = Y._nums(cand.get("res"), 6)
                conf[kind] = {"open": False, "cfg": o["cfg"]}
            else:
                cc, cr = Y._clean(cand.get("cfg")), Y._nums(cand.get("res"), 6)
                rs[kind] = cr
                if cc and cr:
                    forced[kind] = {"open": True, "cfg": cc}
                    fl += [x for x in (cand.get("fails") or ["none"]) if isinstance(x, str) and x not in fl]
        chg = conf or forced
        new = {kind: chg.get(kind) or dict(old[kind]) for kind in Y.KINDS} if chg else None
        return {"old": old, "new": new, "ok": bool(conf) or not forced, "fails": [] if conf else fl[:6], "res": nums_syen(rs), "cur": None,
                "why": "\n".join(whys)[:400]}
    pick = res.get("pick")
    if not (isinstance(res.get("r"), dict) and isinstance(pick, list) and all(isinstance(x, str) for x in pick)):
        return None
    new = {"pick": list(pick)}
    return {"old": old, "new": new if new != old else None, "ok": True, "fails": [], "res": None, "cur": None,
            "why": f"{res.get('days', 90)} günlük test: iki yarıda ve 1,5 kat ücretle artı olan {len(pick)} hisse.", "_raw": res}


def _apply(state, who, new, why, res=None, ts=None, raw=None, forced=False):
    """Tek uygulama yolu (elle uygulama ve geri dönüş): yenileyicinin kendi işlevi. Dönen: değişti mi."""
    m = _mod(who)
    if who == "kyen":
        ok = (not forced and isinstance(res, dict) and (res.get("h1") or 0) > 0 and (res.get("h2") or 0) > 0
              and (res.get("tot") or 0) > 0 and res.get("fee") is not None and res.get("fee") >= 0)  # fee 1 haneye yuvarlı: 0,0 = 0..0,05 artı  # 1.183.8: zorla uygulama ve bilinmeyen ücret testi açmaz
        return m.set_core(state, new, why, ok)
    if who == "gyen":
        r = [res.get(x) for x in ("tot", "h1", "h2", "dd", "fee", "n")] if isinstance(res, dict) else None
        return m.set_manual(state, new.get("open"), new.get("cfg"), r, ts, why)
    if who == "syen":
        r = {k: [v.get(x) for x in ("tot", "h1", "h2", "dd", "fee", "n")] for k, v in res.items() if isinstance(v, dict)} if isinstance(res, dict) else None
        return m.set_manual(state, new, r, ts, why)
    return m.set_pick(state, new.get("pick"), raw)


# ---------------- durdurulabilir tarama ----------------

def run_scan(th, args, cwd=None, timeout=None, **_):
    """Yenileyici tarama alt süreci (subprocess.run yerine): süreç th["proc"]'ta tutulur, stop() onu kapatabilir.
    Durdurulursa RuntimeError: tarama sonuç yazmaz, son geçerli kural ve sonuç olduğu gibi kalır."""
    th["stop"] = False
    p = subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    th["proc"] = p
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise
    finally:
        th["proc"] = None
    if th.get("stop"):
        raise RuntimeError("test elle durduruldu")
    return subprocess.CompletedProcess(args, p.returncode, out, err)


def put_res(th, rid, res):
    """Tarama sonucu yalnız durdurulmadıysa ve aynı (elle / otomatik) iş için yazılır: elle durdurulan testin geç gelen
    sonucu otomatik sonuç sanılıp uygulanmasın."""
    if not th.get("stop") and th.get("man") == rid:
        th["res"] = res


def _stop_one(k, who, why="Test durduruldu; kural ve son sonuç aynı kaldı."):
    """Elle istenmiş (sırada ya da süren) testi durdurur. Otomatik haftalık teste ve takvimine dokunmaz. Dönen: durdu mu."""
    q = k["q"].pop(who, None)
    hit = q is not None
    try:
        th = _mod(who)._TH
        if th.get("man") and (q is None or th.get("man") == q.get("id")):
            th["man"] = None
            th["stop"] = True
            th["res"] = None
            p = th.get("proc")
            if p is not None and p.poll() is None:
                p.terminate()
            hit = True
    except Exception as e:
        print("Kurallar: test durdurulamadı:", who, str(e)[:120])
    if hit:
        _say(k, who, why, ok=True, tone="info")
    return hit


STOP_ONCE = 1  # 1.185.1: kullanıcı ("mevcuttakileri durdur şimdi") isteğiyle sıradaki / süren elle testler bir kez durdurulur


def _stop_once(k):
    """Tek seferlik: bu sürüme geçince sıradaki ve süren elle testler durur, eski kademeyle çıkmış bekleyen öneriler
    geçersiz sayılır (1.185.0 öncesi taramalar kademeyi hiç saymıyordu). Kayıtta stop_v: yeniden başlamada tekrar etmez."""
    if k.get("stop_v") == STOP_ONCE:
        return
    for who in list(k["q"]):
        _stop_one(k, who)
    for who in list(k["pend"]):
        k["pend"].pop(who, None)
        _say(k, who, "Bekleyen öneri eski kademe düzeniyle hesaplanmıştı; geçersiz sayıldı. Gerekirse yeniden test et.", tone="info")
    k["stop_v"] = STOP_ONCE
    _bump(k)


# ---------------- istekler ----------------

def step(state, S, N=None):
    """Her tur (yenileyicilerin tick'lerinden sonra). Hata fırlatmaz."""
    try:
        k = _k(state)
        _stop_once(k)
        _switches(k, S)
        now = time.time()
        for who in [w for w, p in k["pend"].items() if not isinstance(p, dict) or now - float(p.get("t") or 0) > PEND_AGE or w not in WHO]:
            k["pend"].pop(who, None)
            _bump(k)
        reqs = (S or {}).get("kural_req")
        for r in reqs if isinstance(reqs, list) else []:
            if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not r["id"] or len(r["id"]) > 40:
                continue    # bozuk kayıt turu düşürmesin, bir şeyi de değiştirmesin
            try:
                age = now - float(r.get("ts") or 0) / 1000
            except (TypeError, ValueError):
                continue
            if r["id"] in k["done"] or not (-300 <= age <= REQ_AGE):
                continue
            k["done"].append(r["id"])
            del k["done"][:-100]
            try:
                _do(state, S, k, r, N)
            except Exception as e:
                print("Kurallar: istek işlenemedi:", str(e)[:160])
        _queue(state, S, k)
    except Exception as e:
        print("Kurallar çalışmadı:", str(e)[:160])


def _switches(k, S):
    try:
        from . import global_yen
        if not isinstance(S, dict) or not all(isinstance(S.get(x), dict) for x in ("lev", "gspot", "hisse")):
            return      # eksik / bozuk ayar: açık-kapalı durumu bilinmiyor, geçmişe bir şey yazılmaz
        sw = {"kyen": (S.get("lev") or {}).get("auto", True) is not False, "gyen": bool(global_yen.managing(S.get("gspot"))),
              "hsec": (S.get("hisse") or {}).get("auto", True) is not False}
        if isinstance(S.get("spot"), dict):     # eski / eksik ayarda Spot anahtarı yoksa Spot için geçmişe bir şey yazılmaz
            from . import spot_yen
            sw["syen"] = bool(spot_yen.managing(S))
    except Exception:
        return
    for who, on in sw.items():
        if who in k["sw"] and k["sw"][who] is not on:
            k["hist"].append({"t": int(time.time()), "d": who, "a": "on" if on else "off", "by": "elle", "old": None, "new": None, "res": None,
                              "why": "Ayarlardan açıldı." if on else "Ayarlardan kapatıldı."})
            del k["hist"][:-HIST_MAX]
            _bump(k)
        k["sw"][who] = on


OLD = ("kyen", "hsec")  # 1.228.0: eski Futures / Hisse kuralları kalktı; geçmişleri okunur, test ve uygulama yok
AK_OF = {"kyen": "fut", "hsec": "fut", "gyen": "global", "syen": "spot", "atilim": "atilim", "ahis": "ahis", "simya": "simya"}  # masanın Al-kaç anahtarı


def _do(state, S, k, r, N):
    act, who = r.get("act"), r.get("who")
    if act == "stop":
        # 1.185.1: elle testi durdur (who: bir masa ya da "all"); otomatik haftalık test ve takvimi etkilenmez
        for w in (list(WHO) if who == "all" else [who] if who in WHO else []):
            _stop_one(k, w)
        try:
            from . import alkac_test
            alkac_test.stop(state)
        except Exception:
            pass
        _bump(k)
        return
    if who in OLD and act in ("test", "apply"):
        k["pend"].pop(who, None)
        _say(k, who, "Eski Futures sistemi kalktı; bu kural artık kullanılmıyor.", tone="info")
        return
    if act == "test" and who in WHO + ("atilim", "ahis", "simya"):
        from . import alkac
        if alkac.on(S, AK_OF[who]):
            from . import alkac_test
            why = alkac_test.queue(state, who)
            _say(k, who, "Al-kaç ölçümü sıraya alındı; sonuç yalnız gösterilir, kural değişmez." if not why else why, ok=not why, tone="info")
            _bump(k)
            return
        if who not in WHO:
            return
        if who not in k["q"]:
            k["q"][who] = {"id": r["id"], "ts": int(time.time()), "n": 0}
            k["msg"].pop(who, None)
            _bump(k)
    elif act in ("apply", "reject") and who in WHO:
        from . import alkac
        if alkac.on(S, AK_OF[who]) and act == "apply":
            _say(k, who, "Al-kaç açıkken eski kural önerisi uygulanmaz; canlı kural değişmedi.", tone="warn")
            return
        p = k["pend"].get(who)
        if not isinstance(p, dict) or p.get("id") != r.get("pid"):
            return      # öneri yok / başka öneri: hiçbir şey değişmez
        if act == "reject":
            k["pend"].pop(who, None)
            if p.get("new") is not None:
                log(state, who, "reject", p.get("old"), p.get("new"), p.get("res"), p.get("why"), "elle")
            _say(k, who, "Öneri uygulanmadı; kural aynı kaldı.", ok=True, tone="info")
            return
        if p.get("new") is None:
            k["pend"].pop(who, None)
            _bump(k)
            return
        if not p.get("ok") and r.get("force") is not True:
            return      # şartları sağlamayan öneri yalnız açık onayla (force) uygulanır
        if current(state, who) != p.get("old"):
            k["pend"].pop(who, None)
            _say(k, who, "Kural testten sonra değişmiş; öneri uygulanmadı. Yeniden test et.")
            return
        forced = not p.get("ok")
        pw = str(p.get("why") or "")
        why = ("Elle uygulandı (şartları sağlamıyordu)." if forced else "Elle uygulandı.") + ("\n" if "\n" in pw else " ") + pw  # çok satırlı açıklama (Spot) satır satır kalır
        _add_backup(state, f"otomatik · {DESK[who]} değişmeden önce", True)
        if not _apply(state, who, p["new"], why, p.get("res"), p.get("t"), p.get("_raw"), forced):
            _say(k, who, "Öneri geçersiz; kural değişmedi.")
            k["pend"].pop(who, None)
            return
        k["pend"].pop(who, None)
        log(state, who, "apply", p.get("old"), p["new"], p.get("res"), why, "elle")
        _say(k, who, "Öneri uygulandı.", ok=True)
        if N:
            N.add("rules", "Kurallar · elle uygulandı", f"{DESK[who]} kuralı senin onayınla değişti." +
                  (" Şartları sağlamıyordu; haftalık otomatik test izlemeye devam eder." if forced else ""), 3, ["white_check_mark"])
    elif act == "backup":
        if sum(1 for b in k["bak"] if not b.get("auto")) >= MAN_MAX:
            _say(k, "yedek", f"En çok {MAN_MAX} elle yedek tutulur; önce birini sil.")
            return
        box = _box(r.get("set")) if r.get("set") is not None else None
        if r.get("set") is not None and not box:
            _say(k, "yedek", "Yedekteki ayar kutusu okunamadı; yedek alınmadı.")
            return
        b = _add_backup(state, _name(r.get("name")), False, box, "e" + r["id"])
        _say(k, "yedek", "Yedek alındı." if b else "Yedek alınamadı.", ok=bool(b))
    elif act == "del":
        n = len(k["bak"])
        k["bak"] = [b for b in k["bak"] if b.get("id") != r.get("bid")]
        if len(k["bak"]) != n:
            _say(k, "yedek", "Yedek silindi.", ok=True)
    elif act == "restore":
        from . import alkac
        if alkac.on(S):
            _say(k, "yedek", "Al-kaç açıkken yedek kuralları geri yüklenmez; Al-kaç kuralı aynı kaldı.", tone="warn")
            return
        if "rules" in r:
            rules, name = valid_rules(r.get("rules")), _name(r.get("name"), "dosya")
        else:
            b = next((x for x in k["bak"] if x.get("id") == r.get("bid") and isinstance(r.get("bid"), str)), None)
            rules, name = (valid_rules(b.get("rules")), b.get("name")) if b else (None, "")
        if not rules:
            _say(k, "yedek", "Yedek bulunamadı ya da bozuk; hiçbir şey değişmedi.")
            return
        _restore(state, k, rules, name, N)


def _restore(state, k, rules, name, N):
    """Geri dönüş: önce şimdiki hâl yedeklenir, sonra farklı olan her kural yenileyicinin kendi yoluyla yazılır."""
    todo = [(w, current(state, w)) for w in WHO]
    if any(old is None for _, old in todo):
        _say(k, "yedek", "Şimdiki kurallar okunamadı; hiçbir şey değişmedi.")
        return
    _add_backup(state, "otomatik · geri dönüşten önce", True)
    why, done = f"Yedekten geri dönüldü: {name}.", []
    for who, old in todo:
        if rules.get(who) is None:
            continue    # yedekte bu bölüm yok (Spot yenileyiciden önce alınmış yedek): o kurala dokunulmaz
        new = {x: rules[who][x] for x in rules[who] if x != "ts"}
        if new == old:
            continue
        ts = rules["gyen"].get("ts") or None if who == "gyen" and new.get("open") else None
        if who == "gyen" and new.get("open") and not ts:
            new = {"open": False, "cfg": new["cfg"]}    # test zamanı bilinmeyen yedek Global'i yeni alıma AÇMAZ; yalnız seçim döner
            if new == old:
                continue
        if who == "syen" and any(v.get("open") for v in new.values()):
            ts = rules["syen"].get("ts") or None
            if not ts:  # test zamanı bilinmeyen yedek Spot'u yeni alıma AÇMAZ; yalnız seçimler döner
                new = {k: {"open": False, "cfg": v["cfg"]} for k, v in new.items()}
                if new == old:
                    continue
        if _apply(state, who, new, why, None, ts):
            log(state, who, "restore", old, current(state, who), None, why, "elle")
            done.append(DESK[who])
    _say(k, "yedek", f"Geri dönüldü: {len(done)} kural değişti." if done else "Geri dönüldü: kurallar zaten aynıydı.", ok=True,
         tone="ok" if done else "info")
    if N and done:
        N.add("rules", "Kurallar · geri dönüldü", f"Yedekten geri dönüldü: {len(done)} kural değişti. Haftalık otomatik test sürer.", 3,
              ["leftwards_arrow_with_hook"])


def _queue(state, S, k):
    """Sıradaki elle testler: yenileyicinin tarama yuvası boşsa başlatır (aynı anda tek tarama: otomatik test sürerken bekler)."""
    now = time.time()
    from . import alkac
    for who, q in list(k["q"].items()):
        if who not in WHO or not isinstance(q, dict) or not q.get("id"):
            k["q"].pop(who, None)
            continue
        if who in OLD:
            k["q"].pop(who, None)
            continue
        if alkac.on(S, AK_OF[who]):
            continue  # bu masada Al-kaç açık: eski yenileyicinin elle testi başlamaz
        m = _mod(who)
        th = m._TH
        if th.get("man") == q["id"]:
            if (th["t"] is not None and th["t"].is_alive()) or th["res"] is not None:
                continue        # sürüyor / sonuç bir sonraki turda öneriye yazılacak
            th["man"] = None    # tarama sonuçsuz bitti
            if int(q.get("n") or 0) >= TRIES:
                k["q"].pop(who, None)
                _say(k, who, "Test yapılamadı (piyasa verisi alınamadı); kural değişmedi. Sonra yeniden dene.")
            continue
        if now - float(q.get("ts") or 0) > Q_AGE or int(q.get("n") or 0) >= TRIES:
            k["q"].pop(who, None)
            _say(k, who, "Test yarıda kaldı (bot yeniden başladı); kural değişmedi. Yeniden deneyebilirsin." if int(q.get("n") or 0) >= TRIES
                 else "Test sırası gelmedi, istek düştü; kural değişmedi. Yeniden deneyebilirsin.")
            continue
        why = m.test_now(state, S, q["id"])
        if why == "":
            q["n"], q["st"] = int(q.get("n") or 0) + 1, int(now)
            _bump(k)
        elif why not in ("busy", "wait"):
            k["q"].pop(who, None)
            _say(k, who, why)
        elif q.get("w") != why:
            q["w"] = why        # "busy": başka tarama sürüyor · "wait": bir sonraki oturumda başlar
            _bump(k)


# ---------------- yayın ----------------

def public(state):
    """Özet için (para bilgisi yok): bekleyen öneriler, sıra, süren taramalar, sonraki test zamanı."""
    k = state.get("krl")
    if not isinstance(k, dict):
        return None
    out = {"v": k.get("v", 0), "pend": {}, "q": {}, "busy": {}, "next": {}, "msg": k.get("msg") or {},
           "nb": len(k.get("bak") or []), "nh": len(k.get("hist") or [])}
    for who in WHO:
        p = (k.get("pend") or {}).get(who)
        if isinstance(p, dict):
            out["pend"][who] = {x: p.get(x) for x in ("id", "t", "old", "new", "ok", "fails", "res", "cur", "why")}
        q = (k.get("q") or {}).get(who)
        if isinstance(q, dict):
            out["q"][who] = {x: q.get(x) for x in ("ts", "st", "w")}
        try:
            m = _mod(who)
            out["busy"][who] = bool(m._TH["t"] is not None and m._TH["t"].is_alive())
            rec = state.get(who) if isinstance(state.get(who), dict) else {}
            ts = float(rec.get("ts") or 0)
            # masa eridiyse test günde birdir (acil test): ekranda bir hafta sonrası yazmasın
            acil = hasattr(m, "urgent") and m.urgent(state)
            out["next"][who] = int(ts + (m.URGENT_GAP if acil else m.EVERY)) if ts > 0 else 0
        except Exception:
            pass
    try:  # Simya bekçisi (meme_gercek._guard): giriş payını küçülttü mü (yalnız yüzde / sayı)
        from . import meme_gercek
        g = meme_gercek.guard_public(state)
        if g:
            out["smy"] = g
    except Exception:
        pass
    return out


def write(state):
    """docs/data/kurallar.json: geçmiş (düz; para bilgisi yok) + yedekler (şifreli). Yalnız değişince yazılır."""
    k = state.get("krl")
    if not isinstance(k, dict):
        return
    sig = (k.get("v"), vault.password(), OUT)
    if _W.get("sig") == sig and os.path.exists(OUT):
        return
    bak = {"list": [b for b in (k.get("bak") or []) if isinstance(b, dict)]}
    out = {"v": k.get("v", 0), "hist": (k.get("hist") or [])[-HIST_MAX:], "bak": vault.seal(bak, z=True)}
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    os.replace(tmp, OUT)
    _W["sig"] = sig
