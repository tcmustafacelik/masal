"""Al-kaç işlemleri: eski strateji yeni alım açmaz; giriş kırılım, çıkış kâr / zarar / süre.

Emir, masanın kendi alım ve satış yolundan gider. Çift emir koruması o yollarda kalır.
"""
import time

from . import alkac, config


def _closes(rows):
    out = []
    for r in rows or []:
        try:
            if isinstance(r, (list, tuple)):
                out.append(float(r[1] if len(r) == 2 else r[3] if len(r) >= 4 else r[1]))
            else:
                out.append(float(r))
        except (TypeError, ValueError, IndexError):
            continue
    return out


def _fire(closes, look, mode):
    if len(closes) < look + 1:
        return False
    window = closes[-(look + 1):-1]
    last = closes[-1]
    if mode == "dip":
        sma = sum(window) / len(window)
        return last < sma * 0.988
    return last > max(window)


_SEEN = {}  # (masa, coin) -> son karar verilen mum. Aynı mumda kapanan coin yeniden alınmaz.
_SEEN_MAX = 80
_ST = {"v": None}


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


def _bar(rows):
    if not rows:
        return 0
    r = rows[-1]
    try:
        return int(r[0]) if isinstance(r, (list, tuple)) else 0
    except (TypeError, ValueError):
        return 0


def _fresh(desk, coin, bar):
    if not bar:
        return True
    key = (desk, coin)
    if _SEEN.get(key) == bar:
        return False
    _remember(desk, coin, bar)
    return True


def _age_h(ts_ms, since):
    start = max(int(ts_ms or 0) / 1000.0, float(since or 0))
    if start <= 0:
        return 0.0
    return max(0.0, (time.time() - start) / 3600.0)


def spot(live, series, state):
    """Spot: kademe alımı yok. Eldeki coin kâr, zarar ya da sürede satılır; boş yerde kırılım alınır."""
    if not alkac.on():
        return
    live.s["ak"] = True
    r = alkac.rule("spot", state)
    since = ((state.get("alkac") or {}).get("since") or 0)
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
        if why:
            live._sell_lots(ts, inst, px, list(lots), why)
    if live.s.get("halted") or live.s.get("paused") or live.s.get("port_hold") or live.s.get("blocked_today"):
        return
    if not live._can_open():
        return
    held = len(live.s.get("positions") or {})
    for inst, bars in (series or {}).items():
        if held >= r["coins"] or inst in (live.s.get("positions") or {}):
            continue
        if config.banned("spot", inst):
            continue
        closes = [float(c) for _, c in bars] if bars and isinstance(bars[0], (list, tuple)) else _closes(bars)
        if not _fire(closes, int(r["look"]), r["mode"]):
            continue
        if not _fresh("spot", inst, _bar(bars)):
            continue
        try:
            from . import okx
            px = okx.ASK.get(inst) or closes[-1]
        except Exception:
            px = closes[-1]
        amt = live._lot(0) if live.s.get("key") == "grid" else float((live.risk or {}).get("trade_size") or 0)
        if live._buy(ts, inst, px, amt, "Al-kaç kırılım"):
            pos = live.s["positions"].get(inst)
            if pos:
                pos["ak"] = True
            held += 1


def gspot_acts(G, c, snap, base, can_buy, ts, state):
    """Global spot kararları. Kademe ve trend alımı yok."""
    r = alkac.rule("global", state)
    since = ((state.get("alkac") or {}).get("since") or 0)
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
        closes = [float(x[1]) for x in rows if isinstance(x, (list, tuple)) and len(x) > 1]
        a = ask.get(inst)
        if not a or not _fire(closes, int(r["look"]), r["mode"]):
            continue
        if not _fresh("gspot", inst, _bar(rows)):
            continue
        amt = max(5.0, round(float(base or 0) * 0.12, 2))
        if amt < 5 or amt > cash or used + amt > room + 0.01:
            continue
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
    since = ((state.get("alkac") or {}).get("since") or 0)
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
    if cfg.get("hold") and not cfg.get("ak_open"):
        return
    if L.get("halt") or cfg.get("port_hold"):
        return
    coins = list(cfg.get("coins") or [])
    for c in coins:
        if c in (L.get("positions") or {}) or config.banned("lev", c):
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
        if side < 0 and not config.CROSS_OK and f"{c}-USDT" in ((state.get("gspotr") or {}).get("positions") or {}):
            continue
        if not _fresh("lev", c, _bar(rows)):
            continue
        k = {"atr": max(px[c] * r["sl"], 1e-9)}
        # kaldıraç masanın kendi ayarı (real_lev); RULES içindeki lev yalnız ölçüm notudur
        lev_n = cfg.get("real_lev") or cfg.get("lev") or 3
        kaldirac._enter(L, c, side, k, px[c], {**cfg, "sl_atr": 1, "tp_atr": r["tp"] / r["sl"]}, lev_n, ts, "Al-kaç kırılım")
        p = (L.get("positions") or {}).get(c)
        if p:
            p["stop"] = p["entry"] * (1 - side * r["sl"])
            p["tp"] = p["entry"] * (1 + side * r["tp"])
            p["ak"] = True
