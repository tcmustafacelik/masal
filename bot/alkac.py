"""Al-kaç: hızlı giriş, hızlı kâr al, süre dolunca çık. Bütün masaların tek kuralı (1.231.0: eski stratejiler silindi).
Kilitli kâr ve bütün masalara ortak açık işlem sınırı da buradadır. Emir vermez.
"""
import time

from . import port

DEF = {"lock_pct": 40, "cap_pct": 70, "dk": 15, "ek": 51}

# 1.237.0 tek sistem (Mustafa'nın kararı, 1 Ocak 2027: "Tek sistem olacak ayrı gayrı yok"): Simya dışındaki bütün masalar girişe aynı
# sürede bir karar verir (alkac.dk, dakika; kapanan mumla). alkac.ek: Atılım ve Hisse'de botun ölçülen listeye ek olarak kendisinin de işlem
# açtığı sembol sayısı (hacim sırasıyla; 51 = radarın tamamı, kalanı elle açılır). İkisi de ortak ayardır, masa başına yazılmaz. Ölçüm: DEVIR.md.
DKS = (5, 15)
EK_MAX = 51

# Ölçüm (30.12.2026): 180 gün (saatlik mum), 12 likit coin, seçim ilk 120 gün, doğrulama son 60 gün,
# ücret + kayma, vadelide fonlama. Sayılar DEVIR.md'de. Kural en az kötü doğrulama sonucudur.
RULES = {
    "spot": {"tp": 0.022, "sl": 0.016, "hold_h": 8, "look": 16, "coins": 3},
    "global": {"tp": 0.022, "sl": 0.016, "hold_h": 8, "look": 16, "coins": 3},
    "atilim": {"tp": 0.035, "sl": 0.022, "hold_h": 16, "coins": 5},
    "ahis": {"tp": 0.035, "sl": 0.022, "hold_h": 16, "coins": 5},
    "simya": {"tp_pct": 12, "sl_pct": 8, "hold_h": 2, "tp_part": 50, "rest_h": 24},
}

def bind(state):
    try:
        from . import alkac_trade
        alkac_trade.bind_seen(state)
    except Exception:
        pass


def cfg(S):
    a = (S or {}).get("alkac") if isinstance(S, dict) else None
    out = {**DEF, **{k: a[k] for k in DEF if k in a}} if isinstance(a, dict) else dict(DEF)
    try:
        return {"lock_pct": min(80.0, max(0.0, float(out["lock_pct"] or 0))), "cap_pct": min(95.0, max(20.0, float(out["cap_pct"] or 70))),
                "dk": int(out["dk"]) if out["dk"] in DKS else DEF["dk"], "ek": int(min(EK_MAX, max(0, float(out["ek"]))))}
    except (TypeError, ValueError):
        return {"lock_pct": 40.0, "cap_pct": 70.0, "dk": DEF["dk"], "ek": DEF["ek"]}


def dk():
    """Karar mumu (dakika), bütün masalarda."""
    return _ORT["dk"]


def ek():
    """Atılım ve Hisse'de botun ölçülen listeye ek olarak kendisinin açtığı sembol sayısı."""
    return _ORT["ek"]


DESKS = ("spot", "global", "atilim", "ahis", "simya")


def since(state, desk):
    """O masada Al-kaç'ın açıldığı an (sn): eldeki pozisyonun süresi bundan önce sayılmaz."""
    A = (state or {}).get("alkac")
    if not isinstance(A, dict):
        return 0
    return max(int(A.get("since") or 0), int((A.get("ds") or {}).get(desk) or 0))


# Kullanıcının kural ayarı (Ayarlar › Al-kaç; settings alkac.r.<masa>): yüzdeler ekrandaki gibi, süre saat.
# alan: (kuraldaki ad, çarpan, en az, en çok). Sınır dışı ya da bozuk değer kullanılmaz, kodun kuralı geçerli kalır.
FIELDS = {
    "tp": ("tp", 0.01, 0.3, 50), "sl": ("sl", 0.01, 0.3, 30), "hold": ("hold_h", 1, 0.25, 72),
    "rest": ("rest_h", 1, 0.5, 720), "look": ("look", 1, 2, 48), "coins": ("coins", 1, 1, 50), "part": ("tp_part", 1, 10, 100),
}
MIN_TP = {"spot": 0.8, "global": 0.4}  # daha küçük kâr hedefi gidiş-dönüş ücreti karşılamaz; ücret kapısı (gates.fee_ok) alımı keserdi
_USER = {}
_ORT = {k: DEF[k] for k in ("dk", "ek")}


def defaults():
    """Kodun kuralı, ayar ekranının birimiyle (settings.DEFAULTS alkac.r)."""
    out = {}
    for desk, r in RULES.items():
        d = {"tp": r.get("tp_pct", round(r.get("tp", 0) * 100, 4)), "sl": r.get("sl_pct", round(r.get("sl", 0) * 100, 4)), "hold": r["hold_h"]}
        for k, n in (("look", r.get("look")), ("coins", r.get("coins")), ("part", r.get("tp_part")), ("rest", r.get("rest_h"))):
            if n is not None:
                d[k] = n
        out[desk] = d
    return out


def _user(S):
    """Ayardaki kurallar → {masa: {kural alanı: değer}}; yalnız sınır içindeki sayılar."""
    r, out = ((S or {}).get("alkac") or {}).get("r"), {}
    for desk, base in RULES.items():
        d = r.get(desk) if isinstance(r, dict) else None
        if not isinstance(d, dict):
            continue
        for k, (name, mul, lo, hi) in FIELDS.items():
            v = d.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not (MIN_TP.get(desk, lo) if k == "tp" else lo) <= v <= hi:
                continue
            if desk == "simya" and k in ("tp", "sl"):
                name, mul = k + "_pct", 1
            if name in base:
                out.setdefault(desk, {})[name] = int(v) if k in ("look", "coins") else round(v * mul, 6)
    return out


def rule(desk):
    """Masanın geçerli kuralı: kodun kuralı + kullanıcının ayarı. Kayıttaki eski kopya okunmaz (1.217.0: kod ya da
    ayar değişse de canlıda ilk günkü kural kalıyordu)."""
    # Atılım · Hisse, Atılım'ın aynısıdır: kendine yazılmamış alan Atılım'da yazdığını izler
    base = _USER.get("atilim") or {} if desk == "ahis" else {}
    return {**RULES[desk], **base, **(_USER.get(desk) or {})}


def view(desk):
    """Geçerli kural, ayar ekranının birimiyle (yüzde / saat): geçmişe böyle yazılır."""
    r, inv = rule(desk), {}
    for k, (name, mul, _, _) in FIELDS.items():
        if desk == "simya" and k in ("tp", "sl"):
            name, mul = k + "_pct", 1
        if name in r:
            v = round(r[name] / mul, 4)
            inv[k] = int(v) if v == int(v) else v
    return inv


def maker(S):
    """Ucuz giriş: vadeli masalarda emir önce kuyruğa konur (kaldirac_gercek._maker)."""
    return ((S or {}).get("alkac") or {}).get("maker") is not False


def rules():
    return {d: rule(d) for d in RULES}


STOP_GAP = 0.25  # borsadaki yedek stop, botun zarar satışının hemen altında durur: zarar yüzdesinin dörtte biri, en çok %1


def stop_px(desk, avg):
    """Spot ve Global: borsada duran yedek stopun yeri (ortalama alıştan). Bot çalışırken satışı tam yüzdede bot yapar;
    ikisi aynı anda satmasın diye borsadaki biraz aşağıdadır. Bot kapalıysa zararı bu emir keser."""
    sl = rule(desk)["sl"]
    return avg * (1 - sl) * (1 - min(0.01, sl * STOP_GAP))


def fix(S):
    """Kullanıcının kural ayarlarını okur (her ayar okumasında)."""
    global _USER
    if isinstance(S, dict):
        _USER = _user(S)
        c = cfg(S)
        _ORT.update(dk=c["dk"], ek=c["ek"])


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
    for key in ("levr", "denr", "denh"):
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
    for key in ("denr", "denh"):
        D = state.get(key) if isinstance(state.get(key), dict) else {}
        try:
            eq += max(0.0, float(D.get("eq") or 0))
        except (TypeError, ValueError):
            pass
    return eq


def tick(state, S):
    """port.tick'ten SONRA: kilitli kâr ve açık işlem sınırı. Dönen: state['alkac']."""
    fix(S)
    c = cfg(S)
    A = state.get("alkac") if isinstance(state.get("alkac"), dict) else {}
    A = {k: v for k, v in A.items() if k in ("since", "base", "ds", "seen")}
    A.update(on=True, hold=False, why="", locked=0.0, exposure=0.0, rules=rules())  # on: eski uygulama sürümü okur
    if not A.get("since"):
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
    A.update(locked=locked, exposure=expo, equity=round(eq, 4), gained=round(gained, 4), dk=c["dk"])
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
    # locked / gained USDT tutarıdır: açık özete yazılmaz, şifreli kutuda durur
    return {"on": True, "hold": A.get("hold") is True, "why": str(A.get("why") or "")[:80], "rules": rules(), "dk": dk()}
