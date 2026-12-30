"""Al-kaç işlemleri: eski strateji yeni alım açmaz; giriş kırılım, çıkış kâr / zarar / süre.

Emir, masanın kendi alım ve satış yolundan gider. Çift emir koruması o yollarda kalır.
"""
import time

from . import alkac, config


def _hour_rows(rows, close_ts, bar_ms, highs=None, vols=None):
    """15 dk mumları saatlik muma indirger: (saat, kapanış, hacim, en yüksek).
    Saat ancak kapanış dilimi geldiyse alınır; eksik son 15 dk ile saat kapanmış sayılmaz.
    close_ts: Spot mum zamanı kapanış anıdır. Global mum zamanı açılıştır."""
    buckets = {}
    for i, r in enumerate(rows or []):
        if not isinstance(r, (list, tuple)) or len(r) < 2:
            continue
        try:
            ts = int(r[0])
            px = float(r[1])
            hi = float(highs[i]) if highs is not None and i < len(highs) else (float(r[3]) if len(r) > 3 else px)
            vol = float(vols[i]) if vols is not None and i < len(vols) else (float(r[2]) if len(r) > 2 else 0.0)
        except (TypeError, ValueError, IndexError):
            continue
        open_ts = ts - bar_ms if close_ts else ts
        hour = open_ts // 3_600_000
        b = buckets.setdefault(hour, {"c": px, "h": hi, "v": 0.0, "slots": set()})
        b["c"] = px
        b["h"] = max(b["h"], hi)
        b["v"] += vol
        b["slots"].add(open_ts)
    now_h = int(time.time() * 1000) // 3_600_000
    out = []
    for h in sorted(buckets):
        if h >= now_h:
            continue
        last_open = h * 3_600_000 + 3_600_000 - bar_ms
        if last_open not in buckets[h]["slots"]:
            continue
        b = buckets[h]
        out.append((h * 3_600_000, b["c"], b["v"], b["h"]))
    return out


def _fire_h(hours, look, mode):
    """Ölçülen kural: kapanış önceki saatlerin en yükseğini aşar ve saatlik hacim ortalamanın 1,3 katıdır (dipte 0,8)."""
    if len(hours) < look + 1:
        return False
    window = hours[-(look + 1):-1]
    last = hours[-1]
    avg = sum(x[2] for x in window) / look
    if avg <= 0:
        return False
    if mode == "dip":
        sma = sum(x[1] for x in window) / look
        return last[1] < sma * 0.988 and last[2] > 0.8 * avg
    return last[1] > max(x[3] for x in window) and last[2] > 1.3 * avg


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
    """Sinyal geldi ama alım yapılmadı: sebebi o saat için bir kez günlüğe yazılır."""
    k = (desk, inst, bar)
    if k in _TOLD:
        return
    if len(_TOLD) > 500:
        for x in [x for x in _TOLD if len(x) > 1]:
            del _TOLD[x]
    _TOLD[k] = 1
    print(f"{desk} ENGEL {inst.split('-')[0]}: {why}")


def _bar(rows):
    if not rows:
        return 0
    r = rows[-1]
    try:
        return int(r[0]) if isinstance(r, (list, tuple)) else 0
    except (TypeError, ValueError):
        return 0


def _fresh(desk, coin, bar):
    """Bu saatte karar verilmiş mi. Kayıt ancak alım kabul edilince yazılır."""
    if not bar:
        return True
    return _SEEN.get((desk, coin)) != bar


def _age_h(ts_ms, since):
    start = max(int(ts_ms or 0) / 1000.0, float(since or 0))
    if start <= 0:
        return 0.0
    return max(0.0, (time.time() - start) / 3600.0)


def spot(live, series, state):
    """Spot: kademe alımı yok. Eldeki coin kâr, zarar ya da sürede satılır; boş yerde kırılım alınır."""
    if not alkac.on(desk="spot"):
        return
    live.s["ak"] = True
    r = alkac.rule("spot", state)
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
                # olmayan satış her turda yeniden denenmez: her deneme borsadaki stopu kaldırır (run.instant_sells ile aynı kural)
                _WAIT[inst] = time.monotonic() + 15
    durum("Spot", _spot_kapali(live, r))
    if live.s.get("halted") or live.s.get("paused") or live.s.get("port_hold") or live.s.get("blocked_today"):
        return
    if not live._can_open():
        return
    held = len(live.s.get("positions") or {})
    bar_ms = int(getattr(config, "BAR_MIN", 15) or 15) * 60_000
    for inst, bars in (series or {}).items():
        if held >= r["coins"] or inst in (live.s.get("positions") or {}):
            continue
        if config.banned("spot", inst):
            continue
        try:
            from . import okx
            hourly = _hour_rows(bars, True, bar_ms, okx.HI.get(inst), okx.VOL.get(inst))
        except Exception:
            hourly = _hour_rows(bars, True, bar_ms)
        if not _fire_h(hourly, int(r["look"]), r["mode"]):
            continue
        bar = hourly[-1][0] if hourly else 0
        if not _fresh("spot", inst, bar):
            continue
        why = "ters pozisyon var" if _opp_short(state, inst.split("-")[0]) else _why_spot(live, inst, r)
        if why:
            engel("Spot", inst, bar, why)
            continue
        try:
            from . import okx
            px = okx.ASK.get(inst) or hourly[-1][1]
        except Exception:
            px = hourly[-1][1]
        amt = live._lot(0) if live.s.get("key") == "grid" else float((live.risk or {}).get("trade_size") or 0)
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
                 ("blocked_today", "günlük zarar sınırı"), ("key_wait", "OKX anahtarı bekleniyor"), ("yen_hold", "yenileyici kapalı tutuyor")):
        if s.get(k):
            return t
    if len(s.get("positions") or {}) >= r["coins"]:
        return "coin sayısı dolu"
    return "" if live._can_open() else "masada yeterli nakit yok"


def _why_spot(live, inst, rule):
    """Al-kaç Spot: haber, eşitleme, fark ve ücret (boş: engel yok). 15 dk hacim kapısı ölçülen saatlik hacmin yerini tutmaz."""
    from . import gates, haber, okx
    if live.s.get("key_wait"):
        return "OKX anahtarı bekleniyor"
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
    """Futures veya Atılım bu coinde kısa mı? Al-kaç açıkken kayıtlı cross_ok bakılmaz."""
    for key in ("levr", "lev", "denr"):
        pos = ((state or {}).get(key) or {}).get("pos") or ((state or {}).get(key) or {}).get("positions") or {}
        p = pos.get(coin) if isinstance(pos, dict) else None
        if isinstance(p, dict) and (p.get("side") or 0) < 0:
            return True
    return False


def gspot_acts(G, c, snap, base, can_buy, ts, state, avoid=()):
    """Global spot kararları. Kademe ve trend alımı yok."""
    r = alkac.rule("global", state)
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
    for inst in list(snap.get("uni") or []):
        if held >= r["coins"] or (inst in (G.get("positions") or {}) and inst not in sold) or inst in (G.get("pending") or {}):
            continue
        if config.banned("gspot", inst):
            continue
        rows = (snap.get("c") or {}).get(inst) or []
        hourly = _hour_rows(rows, False, 900_000)
        a = ask.get(inst)
        b = (snap.get("bid") or {}).get(inst) or 0
        if not a or not _fire_h(hourly, int(r["look"]), r["mode"]):
            continue
        bar = hourly[-1][0] if hourly else 0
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


def lev(L, state, snap, px, ts, cfg):
    """Futures ve Hisse: eski çekirdek sinyal yeni işlem açmaz."""
    from . import kaldirac
    r_f = alkac.rule("fut", state)
    r_h = alkac.rule("hisse", state)
    since = alkac.since(state, "fut")
    for c, p in list((L.get("positions") or {}).items()):
        x = px.get(c)
        if not x:
            continue
        if c in kaldirac.HISSE and kaldirac._split(L, c, p, x, ts):
            continue  # bölünme ayarı sürerken sıçrama kâr ya da zarar sayılmaz
        r = r_h if c in kaldirac.HISSE else r_f
        side = p.get("side") or 1
        entry = float(p.get("entry") or 0)
        if entry <= 0:
            continue
        if p.get("hand_hold"):
            stop = float(p.get("stop") or 0)
            if stop and side * (x - stop) > 0:
                p.pop("hand_hold", None)
            else:
                p["now"] = x
                continue  # elle katılırken stop zaten geçmişti: hemen kapatılmaz
        p["now"] = x
        if p.get("ak"):
            st = entry * (1 - side * r["sl"])  # kural değiştiyse ekran ve borsa (ak_moves) izler; iz sürerek sıkılaşmış stop gevşemez
            if p.get("trailed") and side * (float(p.get("stop") or st) - st) > 0:
                st = p["stop"]
            else:
                p.pop("trailed", None)
            p["stop"], p["tp"] = st, entry * (1 + side * r["tp"])
        move = side * (x / entry - 1)
        why = ""
        if move <= -r["sl"]:
            why = "Al-kaç zarar"
        elif move >= r["tp"]:
            why = "Al-kaç kâr"
        elif _age_h(p.get("ts"), since) >= r["hold_h"]:
            why = "Al-kaç süre"
        if why:
            kaldirac._close(L, c, x, ts, why, cfg)
    if cfg.get("hold"):
        return
    if L.get("halt") or cfg.get("port_hold"):
        return
    coins = list(cfg.get("coins") or [])
    for c in coins:
        if c in (L.get("positions") or {}) or config.banned("lev", c):
            continue
        if c in (((state.get("denr") or {}).get("pos") or {})):
            continue
        try:
            from . import haber
            if haber.banned(c)[0]:
                continue
        except Exception:
            continue
        hisse = c in kaldirac.HISSE
        if hisse and cfg.get("hisse_hold"):
            continue
        r = r_h if hisse else r_f
        rows = (snap.get("c") or {}).get(c) or []
        if len(rows) < int(r["brk"]) + 2:
            continue
        window = rows[-(int(r["brk"]) + 1):-1]
        last = rows[-1]
        hi = max(x[1] for x in window)
        lo = min(x[2] for x in window)
        close = last[3]
        side = 1 if close > hi else -1 if close < lo else 0
        if not side or not px.get(c):
            continue
        if kaldirac.full(L, c, cfg)[0]:
            continue
        if not hisse and sum(1 for k2, q in (L.get("positions") or {}).items()
                             if k2 not in kaldirac.HISSE and q.get("side") == side) >= kaldirac.SIDE_MAX:
            continue
        if kaldirac._seans(c, None if not L.get("replay") else ts):
            continue
        # ters pozisyon izni burada bakılmaz: Futures'ta Al-kaç açık (alkac.cross)
        held_tr = {i.split("-")[0] for i in ((state.get("live") or {}).get("positions") or {})}
        if side < 0 and (f"{c}-USDT" in ((state.get("gspotr") or {}).get("positions") or {}) or c in held_tr):
            continue
        other = ((state.get("denr") or {}).get("pos") or {}) if not hisse else {}
        op = other.get(c) if isinstance(other, dict) else None
        if isinstance(op, dict) and (op.get("side") or 0) * side < 0:
            continue
        bar = _bar(rows)
        if not _fresh("lev", c, bar):
            continue
        k = {"atr": max(px[c] * r["sl"], 1e-9)}
        # kaldıraç masanın kendi ayarı (real_lev); RULES içindeki lev yalnız ölçüm notudur
        lev_n = cfg.get("real_lev") or cfg.get("lev") or 3
        kaldirac._enter(L, c, side, k, px[c], {**cfg, "sl_atr": 1, "tp_atr": r["tp"] / r["sl"]}, lev_n, ts, "Al-kaç kırılım")
        p = (L.get("positions") or {}).get(c)
        if p:
            _remember("lev", c, bar)
            p["stop"] = p["entry"] * (1 - side * r["sl"])
            p["tp"] = p["entry"] * (1 + side * r["tp"])
            p["ak"] = True
