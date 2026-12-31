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
    "ahis": {"tp": 0.035, "sl": 0.022, "hold_h": 16,
             "note": "12 hisse, 9 ay, 2.670 sinyal: 10x kademeli işlem başına −%0,5 (16 sa) / −%1,0 (72 sa), otomatik kaldıraç −%1,1 / −%2,0; hiçbiri artı değil"},
    "simya": {"tp_pct": 12, "sl_pct": 8, "hold_h": 2, "tp_part": 50, "rest_h": 24,
              "note": "gidiş-dönüş kayma+ücret ~%3; kâr %12'de yarısı satılır, kalan zirveden zarar kes kadar dönünce ya da en çok 24 saatte satılır; geçmişle ölçülemedi"},
}

MODE = {"on": False, "d": {}}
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
    out["on"] = out.get("on") is True and any(flags(S).values())
    try:
        out["lock_pct"] = min(80.0, max(0.0, float(out.get("lock_pct") or 0)))
        out["cap_pct"] = min(95.0, max(20.0, float(out.get("cap_pct") or 70)))
    except (TypeError, ValueError):
        out["lock_pct"], out["cap_pct"] = 40.0, 70.0
    return out


DESKS = ("spot", "global", "fut", "atilim", "ahis", "simya")  # Al-kaç anahtarı masa başına (ayar alkac.d); Hisse, Futures ile aynı motorda: "fut"


def flags(S):
    """Masa anahtarları: yalnız açık bir false kapatır (eksik / bozuk alan açık sayılır, eski kayıtla aynı davranış)."""
    d = ((S or {}).get("alkac") or {}).get("d") if isinstance((S or {}).get("alkac"), dict) else None
    d = d if isinstance(d, dict) else {}
    return {k: d.get(k) is not False for k in DESKS}


def on(S=None, desk=None):
    """Al-kaç açık mı; desk verilirse o masada açık mı. S yoksa son okunan ayar."""
    if S is None:
        return MODE["on"] is True and (desk is None or MODE["d"].get(desk, True))
    return cfg(S)["on"] and (desk is None or flags(S)[desk])


def cross(*desks):
    """Bu masalar aynı coinde ters pozisyon tutabilir mi: kullanıcının izni (Ayarlar › Futures) açık ve hiçbirinde Al-kaç
    açık değil. Al-kaç açık masada izin uygulanmaz (ölçülen kural, 1.215.2); 1.220.0'dan beri masa başına."""
    from . import config
    return config.CROSS_OK and not any(on(desk=d) for d in desks)


def live(state, desk):
    """Bu turun kaydına göre o masada Al-kaç açık mı (tick yazar)."""
    A = (state or {}).get("alkac")
    return isinstance(A, dict) and A.get("on") is True and (A.get("d") or {}).get(desk) is not False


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
    "rest": ("rest_h", 1, 0.5, 720), "look": ("look", 1, 2, 48), "coins": ("coins", 1, 1, 6), "part": ("tp_part", 1, 10, 100),
}
MIN_TP = {"spot": 0.8, "global": 0.4}  # daha küçük kâr hedefi gidiş-dönüş ücreti karşılamaz; ücret kapısı (gates.fee_ok) alımı keserdi
_USER = {}


def defaults():
    """Kodun kuralı, ayar ekranının birimiyle (settings.DEFAULTS alkac.r)."""
    out = {}
    for desk, r in RULES.items():
        d = {"tp": r.get("tp_pct", round(r.get("tp", 0) * 100, 4)), "sl": r.get("sl_pct", round(r.get("sl", 0) * 100, 4)), "hold": r["hold_h"]}
        for k, n in (("look", r.get("look", r.get("brk"))), ("coins", r.get("coins")), ("part", r.get("tp_part")), ("rest", r.get("rest_h"))):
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
            elif k == "look" and "brk" in base:
                name = "brk"
            if name in base:
                out.setdefault(desk, {})[name] = int(v) if k in ("look", "coins") else round(v * mul, 6)
    return out


def rule(desk, state=None):
    """Masanın geçerli kuralı: kodun kuralı + kullanıcının ayarı. Kayıttaki eski kopya okunmaz (1.217.0: kod ya da
    ayar değişse de canlıda ilk günkü kural kalıyordu)."""
    # Atılım · Hisse, Atılım'ın aynısıdır: kendine yazılmamış alan Atılım'da yazdığını izler
    base = _USER.get("atilim") or {} if desk == "ahis" else {}
    return {**(RULES.get(desk) or RULES["spot"]), **base, **(_USER.get(desk) or {})}


def maker(S, desk="fut"):
    """Ucuz giriş: vadeli masalarda emir önce kuyruğa konur (kaldirac_gercek._maker). Yalnız Al-kaç açıkken."""
    return on(S, desk) and ((S or {}).get("alkac") or {}).get("maker") is not False


def rules():
    return {d: rule(d) for d in RULES}


STOP_GAP = 0.25  # borsadaki yedek stop, botun zarar satışının hemen altında durur: zarar yüzdesinin dörtte biri, en çok %1


def stop_px(desk, avg):
    """Spot ve Global: borsada duran yedek stopun yeri (ortalama alıştan). Bot çalışırken satışı tam yüzdede bot yapar;
    ikisi aynı anda satmasın diye borsadaki biraz aşağıdadır. Bot kapalıysa zararı bu emir keser."""
    sl = rule(desk)["sl"]
    return avg * (1 - sl) * (1 - min(0.01, sl * STOP_GAP))


def fix(S):
    """Bir kez açılır ve masalar bir kez açılır. Sonra kullanıcının Ayarlar'daki anahtarı geçerlidir."""
    if not isinstance(S, dict):
        return False
    a = S.get("alkac")
    if not isinstance(a, dict):
        a = {}
        S["alkac"] = a
    global _USER
    _USER = _user(S)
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
    MODE["on"], MODE["d"] = cfg(S)["on"], flags(S)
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
    """port.tick'ten SONRA. Kapı kapalıysa hiçbir şey tutmaz. Dönen: state['alkac']."""
    fix(S if isinstance(S, dict) else {})
    c = cfg(S)
    MODE["on"] = c["on"]
    prev = state.get("alkac") if isinstance(state.get("alkac"), dict) else {}
    A = dict(prev)  # desk_fix ve öteki kalıcı alanlar turda silinmez
    A.update(on=c["on"], hold=False, why="", locked=0.0, exposure=0.0,
             since=prev.get("since") or 0, base=prev.get("base"), rules=rules())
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
    was, now_d = prev.get("d") if isinstance(prev.get("d"), dict) else {}, flags(S)
    ds = dict(prev.get("ds") or {})
    for k in DESKS:
        if now_d[k] and was.get(k) is False:
            ds[k] = int(time.time())  # masa yeniden Al-kaç'a geçti: eldeki pozisyon ilk turda süreden satılmaz
    A["d"], A["ds"] = now_d, ds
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
    # locked / gained USDT tutarıdır: açık özete yazılmaz, şifreli kutuda durur
    out = {"on": A.get("on") is True, "hold": A.get("hold") is True, "why": str(A.get("why") or "")[:80], "rules": rules(), "d": A.get("d") or {}}
    try:
        from . import alkac_test
        out.update(alkac_test.public(state))
    except Exception:
        pass
    return out
