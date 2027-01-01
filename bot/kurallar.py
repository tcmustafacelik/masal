"""Kurallar menüsü: masaların Al-kaç kuralındaki her değişikliğin kalıcı geçmişi ve ayar yedekleri. Emir vermez, paraya dokunmaz,
kural değiştirmez (kuralı kullanıcı Ayarlar'dan yazar).

Kayıt: state["krl"] (run.SEALED: yedekteki şifreli ayar kutusu açıkta durmasın)
  hist  son HIST_MAX değişiklik: {t, d: masa, a, by: oto|elle, old, new, why}  (para bilgisi yok; değerler ekrandaki birimle)
        a: change (kullanıcı kuralı değiştirdi) · d "smy": Simya bekçisi (meme_gercek._guard) cut · back, old/new {size}
        kyen / gyen / hsec / syen: 1.231.0'da silinen yenileyicilerin eski satırları, yalnız okunur
  now   masaların son görülen kuralı (değişiklik buna bakılarak bulunur)
  bak   yedekler: {id, t, name, set}  set: uygulamanın kullanıcının şifresiyle şifrelediği ayar kutusu (bot açmaz, aynen saklar;
        ayarı uygulama geri yükler)
  done  işlenmiş istek kimlikleri (aynı istek iki kez uygulanmaz)

İstek kanalı: ayarlar.json "kural_req" (şifreli kutuda): [{id, ts, act, ...}]  backup {name, set} · del {bid}
Bozuk / eksik / eski / tanınmayan istek hiçbir şeyi değiştirmez.
Yayın: özet "krl" (küçük, düz) ve docs/data/kurallar.json (geçmiş düz, yedekler vault ile şifreli; yalnız değişince yazılır)."""
import json
import os
import time

from . import vault

HIST_MAX = 200
MAN_MAX = 12            # dolunca yenisi alınmaz (kullanıcının yedeği sessizce silinmez)
SET_MAX = 60_000        # yedekteki şifreli ayar kutusunun en büyük boyutu (karakter)
REQ_AGE = 30 * 60       # sn: bundan eski istek işlenmez
OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "data", "kurallar.json")
_W = {}                 # son yazılan dosyanın imzası


def _k(state):
    k = state.get("krl")
    if not isinstance(k, dict):
        k = state["krl"] = {}
    for key in ("pend", "q", "sw", "stop_v"):
        k.pop(key, None)  # silinen yenileyicilerin kaydı
    for key, typ in (("hist", list), ("bak", list), ("done", list), ("msg", dict), ("now", dict)):
        if not isinstance(k.get(key), typ):
            k[key] = typ()
    if any(not isinstance(b, dict) or not b.get("set") for b in k["bak"]):
        k["bak"] = [b for b in k["bak"] if isinstance(b, dict) and b.get("set")]  # ayar kutusu olmayan eski kural yedekleri
    if not isinstance(k.get("v"), int):
        k["v"] = 0
    return k


def _bump(k):
    k["v"] = int(k.get("v") or 0) + 1


def clear(state, wipe=False):
    """Geçmişi siler; wipe: yedekleri de."""
    k = _k(state)
    k["hist"] = []
    if wipe:
        k["bak"] = []
    _bump(k)


def _say(k, txt, ok=False):
    """Ekrandaki durum satırı (son yedek isteğinin sonucu)."""
    k["msg"]["yedek"] = {"t": int(time.time()), "txt": str(txt)[:300], "ok": bool(ok), "tone": "ok" if ok else "warn"}
    _bump(k)


def log(state, who, act, old=None, new=None, why="", by="oto"):
    """Kalıcı geçmişe bir satır. Hata fırlatmaz."""
    try:
        k = _k(state)
        k["hist"].append({"t": int(time.time()), "d": who, "a": act, "by": by, "old": old, "new": new, "why": str(why or "")[:400]})
        del k["hist"][:-HIST_MAX]
        _bump(k)
    except Exception as e:
        print("Kurallar: geçmiş yazılamadı:", e)


def _watch(state, k):
    """Kullanıcı bir masanın kuralını ya da ortak girişi (karar süresi, listeye eklenen) değiştirdiyse geçmişe yazılır."""
    from . import alkac
    eski = set(k["now"])
    for d in (*alkac.DESKS, "ortak"):
        new, old = {"dk": alkac.dk(), "ek": alkac.ek()} if d == "ortak" else alkac.view(d), k["now"].get(d)
        ilk = d == "ortak" and old is None and "spot" in eski  # 1.237.0'a geçiş: o güne kadar 15 dk ve masanın kendi listesiydi
        if ilk:
            old = {"dk": 15, "ek": 0}
        k["now"][d] = new
        if new == old:
            continue
        if isinstance(old, dict):
            c = [x for x in new if new[x] != old.get(x)]
            if c:
                log(state, d, "change", {x: old.get(x) for x in c}, {x: new[x] for x in c}, by="oto" if ilk else "elle")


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


def step(state, S, N=None):
    """Her tur. Hata fırlatmaz."""
    try:
        k, now = _k(state), time.time()
        _watch(state, k)
        reqs = (S or {}).get("kural_req")
        for r in reqs if isinstance(reqs, list) else []:
            if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not r["id"] or len(r["id"]) > 40:
                continue    # bozuk kayıt turu düşürmesin
            try:
                age = now - float(r.get("ts") or 0) / 1000
            except (TypeError, ValueError):
                continue
            if r["id"] in k["done"] or not (-300 <= age <= REQ_AGE):
                continue
            k["done"].append(r["id"])
            del k["done"][:-100]
            _do(k, r)
    except Exception as e:
        print("Kurallar çalışmadı:", str(e)[:160])


def _do(k, r):
    if r.get("act") == "backup":
        if len(k["bak"]) >= MAN_MAX:
            return _say(k, f"En çok {MAN_MAX} yedek tutulur; önce birini sil.")
        box = _box(r.get("set"))
        if not box:
            return _say(k, "Yedekteki ayar kutusu okunamadı; yedek alınmadı.")
        k["bak"].append({"id": "e" + r["id"], "t": int(time.time()), "name": _name(r.get("name")), "set": box})
        _say(k, "Yedek alındı.", ok=True)
    elif r.get("act") == "del":
        n = len(k["bak"])
        k["bak"] = [b for b in k["bak"] if b.get("id") != r.get("bid")]
        if len(k["bak"]) != n:
            _say(k, "Yedek silindi.", ok=True)


def public(state):
    """Özet için (para bilgisi yok)."""
    k = state.get("krl")
    if not isinstance(k, dict):
        return None
    out = {"v": k.get("v", 0), "msg": k.get("msg") or {}, "nb": len(k.get("bak") or []), "nh": len(k.get("hist") or [])}
    try:  # Simya bekçisi: giriş payını küçülttü mü (yalnız yüzde / sayı)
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
