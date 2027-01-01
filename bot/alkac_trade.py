"""Spot ve Global masalarının Al-kaç kararları: giriş kırılım (her alkac.dk dakikada bir, kapanan mumla), çıkış
kâr / zarar / süre. Kanal `look` saattir; karar saat başını beklemez (mumlar mum.py'de, arka planda okunur).

Emir, masanın kendi alım ve satış yolundan gider. Çift emir koruması o yollarda kalır.
"""
import time

from . import alkac, config, mum


def _kirilim(inst, dk, look, host, sonraki=False):
    """Kapanan dk'lık mumda kırılım: (mumun kapanışı, kapanış, kırıldı mı, kanalın tepesi, hacim katı); son mum henüz gelmediyse None.
    Kapanış son `look` saatin en yükseğini aşar, mumun hacmi o saatlerin mum ortalamasının 1,3 katıdır."""
    n, r = look * 60 // dk, mum.have(inst, dk, host)
    if len(r) < n + 1 or r[-1][0] != mum.last(dk) and not (sonraki and r[-1][0] == mum.last(dk) - dk * 60_000):
        return None
    w, x = r[-n - 1:-1], r[-1]
    avg, top = sum(y[4] for y in w) / n, max(y[1] for y in (r[-n:] if sonraki else w))
    return x[0] + dk * 60_000, x[3], avg > 0 and x[3] > top and x[4] > 1.3 * avg, top, x[4] / avg if avg > 0 else None


_SEEN = {}  # (masa, coin) -> son karar verilen mum. Aynı mumda kapanan coin yeniden alınmaz.
_SEEN_MAX = 80
_ST = {"v": None}
_WAIT = {}  # Spot: satışı olmayan coin -> yeniden denenebileceği an (time.monotonic)


def bind_seen(state):
    """Yeniden başlamada aynı mum koruması kaybolmasın. Kayıt state.alkac.seen, en çok _SEEN_MAX."""
    _ST["v"] = state if isinstance(state, dict) else None
    bag = ((state or {}).get("alkac") or {}).get("seen") if isinstance(state, dict) else None
    if not isinstance(bag, dict):
        return
    for k, v in bag.items():
        if isinstance(k, str) and "|" in k:
            desk, coin = k.split("|", 1)
            try:
                _SEEN[(desk, coin)] = int(v)
            except (TypeError, ValueError):
                pass


def _remember(desk, coin, bar):
    _SEEN[(desk, coin)] = bar
    st = _ST["v"]
    if not isinstance(st, dict):
        return
    A = st.get("alkac")
    if not isinstance(A, dict):
        A = st["alkac"] = {}
    bag = A.get("seen")
    if not isinstance(bag, dict):
        bag = A["seen"] = {}
    bag[f"{desk}|{coin}"] = int(bar)
    if len(bag) > _SEEN_MAX:
        for old in sorted(bag, key=lambda x: bag[x])[: len(bag) - _SEEN_MAX]:
            bag.pop(old, None)


_TOLD = {}  # günlüğe yazılanlar: (masa,) -> son durum · (masa, coin, saat) -> 1


def durum(desk, why):
    """Masanın yeni alıma açık mı kapalı mı olduğu, yalnız değişince günlüğe yazılır (günlük herkese açık: tutar yazılmaz)."""
    if _TOLD.get((desk,)) != why:
        _TOLD[(desk,)] = why
        print(f"{desk}: Al-kaç yeni alıma " + (f"kapalı · {why}" if why else "açık"))


def engel(desk, inst, bar, why):
    """Sinyal geldi ama alım yapılmadı: sebebi o mum için bir kez günlüğe yazılır."""
    k = (desk, inst, bar)
    if k in _TOLD:
        return
    if len(_TOLD) > 500:
        for x in [x for x in _TOLD if len(x) > 1]:
            del _TOLD[x]
    _TOLD[k] = 1
    print(f"{desk} ENGEL {inst.split('-')[0]}: {why}")


def _fresh(desk, coin, bar):
    """Bu mumda karar verilmemiş mi. Kayıt mumun kapanış anıdır (karar süresi değişse de aynı kapanışa ikinci kez girilmez) ve
    ancak alım kabul edilince yazılır."""
    if not bar:
        return True
    return bar > _SEEN.get((desk, coin), 0)


def _age_h(ts_ms, since):
    start = max(int(ts_ms or 0) / 1000.0, float(since or 0))
    if start <= 0:
        return 0.0
    return max(0.0, (time.time() - start) / 3600.0)


def spot(live, series, state):
    """Spot: eldeki coin kâr, zarar ya da sürede satılır; boş yerde kırılım alınır."""
    r = alkac.rule("spot")
    since = alkac.since(state, "spot")
    ts = int(time.time() * 1000)
    prices = {}
    try:
        from . import okx
        prices = okx.BID or {}
    except Exception:
        prices = {}
    for inst, pos in list((live.s.get("positions") or {}).items()):
        lots = pos.get("lots") or []
        if not lots:
            continue
        px = prices.get(inst) or (live.s.get("last_prices") or {}).get(inst)
        if not px:
            continue
        qty = sum(float(l.get("qty") or 0) for l in lots)
        cost = sum(float(l.get("cost") or 0) for l in lots)
        if qty <= 0 or cost <= 0:
            continue
        entry = cost / qty
        born = min(int(l.get("ts") or ts) for l in lots)
        why = ""
        if px <= entry * (1 - r["sl"]):
            why = "Al-kaç zarar"
        elif px >= entry * (1 + r["tp"]):
            why = "Al-kaç kâr"
        elif _age_h(born, since) >= r["hold_h"]:
            why = "Al-kaç süre"
        if why and time.monotonic() >= _WAIT.get(inst, 0):
            n0 = len(lots)
            live._sell_lots(ts, inst, px, list(lots), why)
            if getattr(live, "armed", False) and len(((live.s.get("positions") or {}).get(inst) or {}).get("lots") or []) == n0:
                # olmayan satış her turda yeniden denenmez: her deneme borsadaki stopu kaldırır 
                _WAIT[inst] = time.monotonic() + 15
    durum("Spot", _spot_kapali(live, r))
    if live.s.get("halted") or live.s.get("paused") or live.s.get("port_hold") or live.s.get("blocked_today"):
        return
    if not live._can_open():
        return
    held = len(live.s.get("positions") or {})
    dk = alkac.dk()
    mum.kick(list(series or {}), dk, config.BASE_URL, int(r["look"]) * 60 // dk)
    for inst in list(series or {}):
        if held >= r["coins"] or inst in (live.s.get("positions") or {}):
            continue
        if config.banned("spot", inst):
            continue
        k = _kirilim(inst, dk, int(r["look"]), config.BASE_URL)
        if not k or not k[2]:
            continue
        bar = k[0]
        if not _fresh("spot", inst, bar):
            continue
        why = "ters pozisyon var" if _opp_short(state, inst.split("-")[0]) else _why_spot(live, inst, r)
        if why:
            engel("Spot", inst, bar, why)
            continue
        try:
            from . import okx
            px = okx.ASK.get(inst) or prices.get(inst)
        except Exception:
            px = prices.get(inst)
        if not px:
            continue
        amt = live._lot()
        if round(amt, 2) < 10:  # live._buy bu tutarı sessizce geçer
            engel("Spot", inst, bar, "alım tutarı 10 TL'nin altında (masadaki para ya da alım yüzdesi küçük)")
            continue
        if not live._room(amt):
            engel("Spot", inst, bar, "masanın kullanım payı dolu")
            continue
        if live._buy(ts, inst, px, amt, "Al-kaç kırılım"):
            _remember("spot", inst, bar)
            pos = live.s["positions"].get(inst)
            if pos:
                pos["ak"] = True
            held += 1
        else:
            engel("Spot", inst, bar, "alım kabul edilmedi")


def _spot_kapali(live, r):
    """Spot neden yeni alım yapamaz (boş: yapabilir). Kararı vermez, live._can_open ile aynı şartları yazıya döker."""
    s = live.s
    for k, t in (("halted", "zarar sınırı durdurdu"), ("paused", "masa duraklatıldı"), ("port_hold", "portföy freni"),
                 ("blocked_today", "günlük zarar sınırı")):
        if s.get(k):
            return t
    if len(s.get("positions") or {}) >= r["coins"]:
        return "coin sayısı dolu"
    return "" if live._can_open() else "masada yeterli nakit yok"


def _why_spot(live, inst, rule):
    """Al-kaç Spot: haber, eşitleme, fark ve ücret (boş: engel yok). 15 dk hacim kapısı ölçülen saatlik hacmin yerini tutmaz."""
    from . import gates, haber, okx
    if any(k in (live.s.get("positions") or {}) for k in (live.s.get("missing") or {})):
        return "kayıt borsayla eşitleniyor"
    if haber.banned(inst)[0]:
        return "haber yasağı"
    if okx.SPREAD.get(inst, 0) > config.MAX_BUY_SPREAD:
        return "alış satış farkı yüksek"
    return "" if gates.fee_ok(float(rule.get("tp") or 0), config.FEE_RATE, config.SLIPPAGE) else "kâr yüzdesi ücreti karşılamıyor"


def _why_gspot(G, inst, rule):
    from . import gates, haber
    if G.get("short_ts"):
        return "kayıt borsayla eşitleniyor"
    if haber.banned(inst)[0]:
        return "haber yasağı"
    return "" if gates.fee_ok(float(rule.get("tp") or 0), 0.001, 0.0005) else "kâr yüzdesi ücreti karşılamıyor"


def _opp_short(state, coin):
    """Atılım bu coinde kısa mı? (ters pozisyon açılmaz)"""
    for key in ("denr",):
        pos = ((state or {}).get(key) or {}).get("pos") or ((state or {}).get(key) or {}).get("positions") or {}
        p = pos.get(coin) if isinstance(pos, dict) else None
        if isinstance(p, dict) and (p.get("side") or 0) < 0:
            return True
    return False


def gspot_acts(G, c, snap, base, can_buy, ts, state, avoid=()):
    """Global spot kararları."""
    r = alkac.rule("global")
    since = alkac.since(state, "global")
    acts = []
    bid, ask = snap.get("bid") or {}, snap.get("ask") or {}
    for inst, pos in list((G.get("positions") or {}).items()):
        if inst in (G.get("pending") or {}) or not pos.get("lots"):
            continue
        b = bid.get(inst)
        if not b:
            continue
        qty = sum(l["qty"] for l in pos["lots"])
        cost = sum(l["cost"] for l in pos["lots"])
        if qty <= 0 or cost <= 0:
            continue
        entry = cost / qty
        born = min(int(l.get("ts") or ts) for l in pos["lots"])
        why = ""
        if b <= entry * (1 - r["sl"]):
            why = "Al-kaç zarar"
        elif b >= entry * (1 + r["tp"]):
            why = "Al-kaç kâr"
        elif _age_h(born, since) >= r["hold_h"]:
            why = "Al-kaç süre"
        if why:
            acts.append(("sell", inst, list(pos["lots"]), why, b))
    if not can_buy:
        return acts
    sold = {a[1] for a in acts}
    held = len([i for i in (G.get("positions") or {}) if i not in sold])
    cash = float(G.get("cash") or 0)
    room = float(c.get("use") or 0.85) * float(base or 0)
    used = sum(l["cost"] for i, p in (G.get("positions") or {}).items() if i not in sold for l in p.get("lots") or [])
    dk = alkac.dk()
    mum.kick(list(snap.get("uni") or []), dk, mum.OKX, int(r["look"]) * 60 // dk)
    for inst in list(snap.get("uni") or []):
        if held >= r["coins"] or (inst in (G.get("positions") or {}) and inst not in sold) or inst in (G.get("pending") or {}):
            continue
        if config.banned("gspot", inst):
            continue
        a = ask.get(inst)
        b = (snap.get("bid") or {}).get(inst) or 0
        k = _kirilim(inst, dk, int(r["look"]), mum.OKX)
        fire, bar = bool(k and k[2]), k[0] if k else 0
        if not a or not fire:
            continue
        if not _fresh("gspot", inst, bar):
            continue
        amt = max(5.0, round(float(base or 0) * 0.12, 2))
        why = "ters pozisyon var" if inst in avoid or _opp_short(state, inst.split("-")[0]) else \
            "alış satış farkı yüksek" if b and (a - b) / a > 0.01 else _why_gspot(G, inst, r) or \
            ("masada yeterli nakit yok" if amt > cash else "masanın kullanım payı dolu" if used + amt > room + 0.01 else "")
        if why:
            engel("Global", inst, bar, why)
            continue
        _remember("gspot", inst, bar)
        acts.append(("buy", inst, amt, "Al-kaç kırılım", a))
        cash -= amt
        used += amt
        held += 1
    return acts


def adaylar(desk, uni, px_of, held, why_of, n=60):
    """Ekrandaki sinyal radarı: kırılıma en yakın coinler. Kararın baktığı mumların aynısı; yalnız gösterir, karar vermez.
    t: kırılım yeri (son `look` saatin en yükseği) · g: fiyatın ona uzaklığı (%, 0 ve üstü: aştı) · vr: son kapanan mumun hacmi / ortalama."""
    look, dk, out = int(alkac.rule(desk)["look"]), alkac.dk(), []
    host = config.BASE_URL if desk == "spot" else mum.OKX
    mum.kick(list(uni), dk, host, look * 60 // dk)
    for inst in uni:
        px, k = px_of(inst), _kirilim(inst, dk, look, host, True)
        if not px or not k or not k[3]:
            continue
        top = k[3]
        if desk == "spot":
            from . import okx
            try:
                top *= okx.tl_factor(inst)  # Spot'ta fiyatlar TL karşılığıyla tutulur
            except Exception:
                continue  # kuru okunamayan parite listede görünmez, öbürleri kalır
        out.append({"i": inst, "p": px, "t": top, "g": round((px / top - 1) * 100, 2), "vr": None if k[4] is None else round(k[4], 1), "h": held.get(inst, 0), "kw": why_of(inst)})
    out.sort(key=lambda x: -x["g"])
    return out[:n]
