"""Al-kaç: hızlı kâr, kilitli kâr, ortak açık işlem sınırı.

90 günlük ölçüm (tools/alkac_olc.py, ücret + kayma dahil) hızlı giriş kurallarının hepsini eksi
gösterdi. Bu yüzden mod yenileyici ve test kapılarını AÇMAZ: kapalı masa kapalı kalır.
Açıkken yaptığı iş:
  - gerçekleşmiş kârın lock_pct kadarı kilitlenir; kilitli tutar yeni işleme ayrılmaz
  - bütün masaların açık işlemleri özkaynağın cap_pct kadarını aşınca yeni giriş durur
Satış, stop ve kâr al değişmez. "Hepsini durdur" ve portföy freni aynı kalır.
"""
from . import port

DEF = {"on": True, "fix": 0, "lock_pct": 40, "cap_pct": 70}


def cfg(S):
    a = (S or {}).get("alkac") if isinstance((S or {}).get("alkac"), dict) else {}
    out = dict(DEF)
    out.update({k: a[k] for k in DEF if k in a})
    out["on"] = out.get("on") is True
    try:
        out["lock_pct"] = min(80.0, max(0.0, float(out.get("lock_pct") or 0)))
        out["cap_pct"] = min(95.0, max(20.0, float(out.get("cap_pct") or 70)))
    except (TypeError, ValueError):
        out["lock_pct"], out["cap_pct"] = 40.0, 70.0
    return out


def fix(S):
    """Bir kez açılır. Sonra kullanıcının Ayarlar'daki anahtarı geçerlidir."""
    if not isinstance(S, dict):
        return False
    a = S.get("alkac")
    if not isinstance(a, dict):
        a = {}
        S["alkac"] = a
    try:
        if int(float(a.get("fix") or 0)) >= 1:
            return False
    except (TypeError, ValueError):
        pass
    a["on"] = True
    a.setdefault("lock_pct", 40)
    a.setdefault("cap_pct", 70)
    a["fix"] = 1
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


def _exposure(state):
    """Açık pozisyonların yaklaşık tutarı, USDT."""
    tot = 0.0
    rate = port._usdtry(state)
    L = state.get("live") if isinstance(state.get("live"), dict) else {}
    if rate > 0:
        for pos in (L.get("positions") or {}).values():
            try:
                qty = sum(float(l.get("qty") or 0) for l in pos.get("lots") or [])
                px = float((L.get("last_prices") or {}).get(pos.get("inst") or "", 0) or 0)
                tot += qty * px / rate
            except (TypeError, ValueError, AttributeError):
                pass
    for key, field in (("gspotr", "val"), ("levr", "margin"), ("denr", "margin"), ("memer", "val")):
        R = state.get(key) if isinstance(state.get(key), dict) else {}
        pos = R.get("positions") or R.get("pos") or {}
        rows = pos.values() if isinstance(pos, dict) else pos if isinstance(pos, list) else []
        for p in rows:
            if not isinstance(p, dict):
                continue
            try:
                tot += max(0.0, float(p.get(field) or p.get("val") or p.get("margin") or 0))
            except (TypeError, ValueError):
                pass
    return tot


def tick(state, S):
    """port.tick'ten SONRA. Kapı kapalıysa hiçbir şey tutmaz. Dönen: state['alkac']."""
    fix(S if isinstance(S, dict) else {})
    c = cfg(S)
    A = {"on": c["on"], "hold": False, "why": "", "locked": 0.0, "exposure": 0.0}
    if not c["on"]:
        state["alkac"] = A
        return A
    try:
        eq = float(port.equity(state) or 0)
    except Exception:
        eq = 0.0
    realized = _realized(state)
    locked = round(max(0.0, realized) * c["lock_pct"] / 100.0, 4)
    expo = round(_exposure(state), 4)
    A.update(locked=locked, exposure=expo, equity=round(eq, 4))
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
    return A


def public(state):
    A = state.get("alkac") if isinstance(state.get("alkac"), dict) else {}
    return {"on": A.get("on") is True, "hold": A.get("hold") is True, "why": str(A.get("why") or "")[:80]}
