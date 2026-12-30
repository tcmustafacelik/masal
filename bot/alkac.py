"""Al-kaç: hızlı giriş, hızlı kâr al, süre dolunca çık. Kilitli kâr ve ortak açık işlem sınırı.

Açıkken eski uzun tutan stratejiler yeni işlem açmaz. Eldeki pozisyonlar stopunu korur; kâr hedefi
ve süre, modun açıldığı andan sayılır (eski pozisyon ilk turda topluca satılmaz).
Kapılar: yenileyici ve test kapıları bu modda yeni alımı kapatmaz. Kullanıcı Ayarlar'dan kapatınca
eski kapılar geri gelir.
"""
import time

from . import port

DEF = {"on": True, "fix": 0, "desk_fix": 0, "lock_pct": 40, "cap_pct": 70}

# Ölçüm tools/alkac_olc.py: 180 gün (saatlik mum), 12 likit coin, seçim ilk 120 gün, doğrulama son 60 gün,
# ücret + kayma, vadelide fonlama. Sayılar DEVIR.md'de. Kural en az kötü doğrulama sonucudur.
RULES = {
    "spot": {"tp": 0.022, "sl": 0.016, "hold_h": 8, "look": 16, "mode": "mom", "coins": 3,
             "note": "en az kötü: doğrulama −%15,5; seçim −%39,7; hiçbiri artı değil"},
    "global": {"tp": 0.022, "sl": 0.016, "hold_h": 8, "look": 16, "mode": "mom", "coins": 3,
               "note": "en az kötü: doğrulama −%5,1; seçim −%19,1; hiçbiri artı değil"},
    "fut": {"tp": 0.035, "sl": 0.022, "hold_h": 16, "brk": 20, "lev": 3,
            "note": "en az kötü: doğrulama −%3,5; seçim −%15,1; fonlama dahil; hiçbiri artı değil"},
    "hisse": {"tp": 0.035, "sl": 0.022, "hold_h": 16, "brk": 20, "lev": 2,
              "note": "12 hisse: doğrulama −%5,8; seçim −%10,6; düşüş %9,7; hiçbiri artı değil"},
    "atilim": {"tp": 0.035, "sl": 0.022, "hold_h": 16,
               "note": "9 coin, 15 dk: kullanılan kural seçim −%8,6, doğrulama +%0,4; seçim yarısı eksi. Daha iyi aday %2,8 / %1,8 / 12 saat doğrulama +%1,3 ama seçim −%13,3; kural değişmedi"},
    "simya": {"tp_pct": 12, "sl_pct": 8, "hold_h": 2, "tp_part": 100,
              "note": "gidiş-dönüş kayma+ücret ~%3 (meme varsayılanı %1+%0,5, iki yön); kâr %12 bunun üstünde, pozisyonun tamamı satılır"},
}

MODE = {"on": False}
_STATE = {"v": None}


def bind(state):
    _STATE["v"] = state if isinstance(state, dict) else None
    try:
        from . import alkac_trade
        alkac_trade.bind_seen(state)
    except Exception:
        pass


def cfg(S):
    raw = (S or {}).get("alkac") if isinstance(S, dict) else None
    if not isinstance(raw, dict):
        # Ayar hiç yoksa eski davranış. settings.load varsayılanı birleştirir; canlı botta anahtar vardır.
        out = dict(DEF)
        out["on"] = False
        return out
    a = raw
    out = dict(DEF)
    out.update({k: a[k] for k in DEF if k in a})
    out["on"] = out.get("on") is True
    try:
        out["lock_pct"] = min(80.0, max(0.0, float(out.get("lock_pct") or 0)))
        out["cap_pct"] = min(95.0, max(20.0, float(out.get("cap_pct") or 70)))
    except (TypeError, ValueError):
        out["lock_pct"], out["cap_pct"] = 40.0, 70.0
    return out


def on(S=None):
    if S is None:
        return MODE["on"] is True
    return cfg(S)["on"]


def rule(desk, state=None):
    saved = ((state or {}).get("alkac") or {}).get("rules") if isinstance((state or {}).get("alkac"), dict) else None
    base = dict(RULES.get(desk) or RULES["spot"])
    if isinstance(saved, dict) and isinstance(saved.get(desk), dict):
        base.update({k: saved[desk][k] for k in base if k in saved[desk]})
    return base


def fix(S):
    """Bir kez açılır ve masalar bir kez açılır. Sonra kullanıcının Ayarlar'daki anahtarı geçerlidir."""
    if not isinstance(S, dict):
        return False
    a = S.get("alkac")
    if not isinstance(a, dict):
        a = {}
        S["alkac"] = a
    changed = False
    try:
        n = int(float(a.get("fix") or 0))
    except (TypeError, ValueError):
        n = 0
    if n < 1:
        a["on"] = True
        a.setdefault("lock_pct", 40)
        a.setdefault("cap_pct", 70)
        a["fix"] = 1
        changed = True
    try:
        d = int(float(a.get("desk_fix") or 0))
    except (TypeError, ValueError):
        d = 0
    MODE["on"] = a.get("on") is True
    return changed


def desk_once(S, state):
    """Masaları bir kez açar. Kayıtta desk_fix varsa kullanıcının kapattığı masa yeniden açılmaz."""
    if not isinstance(S, dict) or not isinstance(state, dict):
        return False
    a = S.get("alkac") if isinstance(S.get("alkac"), dict) else {}
    A = state.get("alkac") if isinstance(state.get("alkac"), dict) else {}
    try:
        done = int(float(a.get("desk_fix") or 0)) >= 1 or int(float(A.get("desk_fix") or 0)) >= 1
    except (TypeError, ValueError):
        done = False
    if done or a.get("on") is not True:
        if done:
            a["desk_fix"] = 1
            S["alkac"] = a
        return False
    for key, field in (("gspot", "on"), ("lev", "on"), ("hisse", "on"), ("meme", "on"), ("deneme", "on")):
        box = S.get(key)
        if isinstance(box, dict) and box.get(field) is False:
            box[field] = True
    mm = S.get("meme")
    if isinstance(mm, dict) and mm.get("wallet") and mm.get("real") is False:
        mm["real"] = True
    a["desk_fix"] = 1
    S["alkac"] = a
    A = dict(A)
    A["desk_fix"] = 1
    state["alkac"] = A
    return True


def _realized(state):
    """Defterdeki gerçekleşmiş kâr, USDT. Spot TL ise kurla çevrilir; kur yoksa Spot katılmaz."""
    P = ((state.get("pnl") or {}).get("d") or {}) if isinstance(state.get("pnl"), dict) else {}
    rate = port._usdtry(state)
    tot = 0.0
    for k, row in P.items():
        if not isinstance(row, dict):
            continue
        try:
            v = float(row.get("pnl") or 0)
        except (TypeError, ValueError):
            continue
        if k in ("spot", "trend_tr"):
            if rate <= 0:
                continue
            v /= rate
        tot += v
    return tot


def _lots_cost(pos):
    try:
        return sum(float(l.get("cost") or 0) for l in (pos.get("lots") or []))
    except (TypeError, ValueError, AttributeError):
        return 0.0


def _exposure(state):
    """Açık pozisyonların yaklaşık tutarı, USDT. Alan adları masanın kendi kaydından."""
    tot = 0.0
    rate = port._usdtry(state)
    L = state.get("live") if isinstance(state.get("live"), dict) else {}
    if rate > 0:
        for pos in (L.get("positions") or {}).values():
            if isinstance(pos, dict):
                tot += _lots_cost(pos) / rate
    G = state.get("gspotr") if isinstance(state.get("gspotr"), dict) else {}
    for pos in (G.get("positions") or {}).values():
        if isinstance(pos, dict):
            tot += _lots_cost(pos)
    for key in ("levr", "denr"):
        R = state.get(key) if isinstance(state.get(key), dict) else {}
        pos = R.get("pos") if isinstance(R.get("pos"), dict) else {}
        for p in pos.values():
            if not isinstance(p, dict):
                continue
            try:
                tot += max(0.0, float(p.get("margin") or 0))
            except (TypeError, ValueError):
                pass
    M = state.get("memer") if isinstance(state.get("memer"), dict) else {}
    pos = M.get("pos") if isinstance(M.get("pos"), dict) else {}
    for p in pos.values():
        if not isinstance(p, dict):
            continue
        try:
            tot += max(0.0, float(p.get("val") or p.get("cost") or 0))
        except (TypeError, ValueError):
            pass
    return tot


def _equity(state):
    """Ortak sınırın paydası. port.equity Atılım'ı saymaz; marjı sayıp paydaya katmamak sınırı yanlış doldurur."""
    try:
        eq = float(port.equity(state) or 0)
    except Exception:
        eq = 0.0
    D = state.get("denr") if isinstance(state.get("denr"), dict) else {}
    try:
        eq += max(0.0, float(D.get("eq") or 0))
    except (TypeError, ValueError):
        pass
    return eq


def tick(state, S):
    """port.tick'ten SONRA. Kapı kapalıysa hiçbir şey tutmaz. Dönen: state['alkac']."""
    fix(S if isinstance(S, dict) else {})
    c = cfg(S)
    MODE["on"] = c["on"]
    prev = state.get("alkac") if isinstance(state.get("alkac"), dict) else {}
    A = dict(prev)  # desk_fix ve öteki kalıcı alanlar turda silinmez
    A.update(on=c["on"], hold=False, why="", locked=0.0, exposure=0.0,
             since=prev.get("since") or 0, base=prev.get("base"), rules=prev.get("rules") or RULES)
    try:
        if int(float((S or {}).get("alkac", {}).get("desk_fix") or 0)) >= 1:
            A["desk_fix"] = 1
    except (TypeError, ValueError, AttributeError):
        pass
    if not c["on"]:
        A["since"] = 0
        A["base"] = None
        A["on"] = False
        state["alkac"] = A
        _clear_hold(state)
        return A
    if not A["since"]:
        A["since"] = int(time.time())
        A["base"] = round(_realized(state), 4)
    try:
        base = float(A["base"])
    except (TypeError, ValueError):
        base = _realized(state)
        A["base"] = round(base, 4)
    gained = _realized(state) - base
    eq = _equity(state)
    locked = round(max(0.0, gained) * c["lock_pct"] / 100.0, 4)
    expo = round(_exposure(state), 4)
    A.update(locked=locked, exposure=expo, equity=round(eq, 4), gained=round(gained, 4))
    if eq > 1 and expo >= eq * c["cap_pct"] / 100.0:
        A.update(hold=True, why="Al-kaç: açık işlem sınırı doldu")
    elif eq > 1 and locked > 0 and eq - expo <= locked + 1.0:
        A.update(hold=True, why="Al-kaç: kilitli kâr yeni işleme ayrılmaz")
    state["alkac"] = A
    if A["hold"] and not port.stopped(state):
        P = state.get("port") if isinstance(state.get("port"), dict) else {}
        if not P.get("hold"):
            P["hold"] = True
            P["why"] = A["why"]
            P["alkac"] = True
            state["port"] = P
    elif not A["hold"]:
        _clear_hold(state)
    return A


def _clear_hold(state):
    P = state.get("port") if isinstance(state.get("port"), dict) else None
    if isinstance(P, dict) and P.get("alkac") and not port.stopped(state):
        # port.tick bir sonraki turda kendi hold'unu yeniden yazar; bu turda da Al-kaç tutması kalksın
        if str(P.get("why") or "").startswith("Al-kaç"):
            P["hold"] = False
            P["why"] = ""
        # alkac bayrağı tell "kalktı" başlığını seçene kadar durur


def public(state):
    A = state.get("alkac") if isinstance(state.get("alkac"), dict) else {}
    rules = A.get("rules") if isinstance(A.get("rules"), dict) else RULES
    # locked / gained USDT tutarıdır: açık özete yazılmaz, şifreli kutuda durur
    out = {"on": A.get("on") is True, "hold": A.get("hold") is True, "why": str(A.get("why") or "")[:80], "rules": rules}
    try:
        from . import alkac_test
        out.update(alkac_test.public(state))
    except Exception:
        pass
    return out
