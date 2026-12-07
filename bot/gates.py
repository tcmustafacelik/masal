"""Alım kapıları — Spot TR ve Global spot ortak kullanır.

Hepsi yalnız YENİ kademeyi durdurur: eldeki kademelerin kâr al ve zarar durdur kuralları çalışmaya devam eder.
Her kapı (kapalı mı, kısa sebep) döndürür; sebep emir günlüğüne ve Ajan nöbeti kartına yazılır.

  1  Rejim       fiyat 20 saatlik ortalamanın altında VE ortalama düşüyor → coinde yeni kademe yok
  10 BTC bağı    aynı şart BTC'de → hiçbir altcoine yeni kademe yok
  14 Hacim       son mumun hacmi önceki 15 mumun ortalamasının altında → yeni alım yok
  11 Birlikte    elde BTC ile %80+ birlikte giden 3 coin varken, aynı şekilde giden 4.'sü alınmaz
  13 Ücret       kademe kârı, gidiş-dönüş ücret + kaymadan büyük değilse kademe alınmaz
"""

REGIME_H = 20      # saat
VOL_N = 15         # mum
CORR_K = 0.8
CORR_N = 3


def _sma(xs, n):
    return sum(xs[-n:]) / n if n > 0 and len(xs) >= n else None


def regime_closed(closes, bph, h=REGIME_H):
    """Fiyat son h saatin ortalamasının altında ve ortalama bir saat öncekinden düşük."""
    n = int(h * bph)
    m, m0 = _sma(closes, n), _sma(closes[:-int(bph)] if bph >= 1 else closes, n)
    return bool(m and m0 and closes[-1] < m and m < m0)


def vol_dry(vols, n=VOL_N):
    """Son kapanmış mumun hacmi, ondan önceki n mumun ortalamasının altında mı. Veri yetmezse kapı açık."""
    v = [float(x or 0) for x in (vols or [])]
    if len(v) < n + 1:
        return False
    avg = sum(v[-n - 1:-1]) / n
    return avg > 0 and v[-1] < avg


def _rets(xs, n):
    xs = [float(x) for x in xs[-(n + 1):] if x]
    return [b / a - 1 for a, b in zip(xs, xs[1:]) if a > 0]


def corr(a, b, n=96):
    """İki fiyat dizisinin son n mumdaki getiri korelasyonu (−1…1). Veri yetmezse None."""
    x, y = _rets(a, n), _rets(b, n)
    k = min(len(x), len(y))
    if k < 24:
        return None
    x, y = x[-k:], y[-k:]
    mx, my = sum(x) / k, sum(y) / k
    sx = sum((v - mx) ** 2 for v in x) ** 0.5
    sy = sum((v - my) ** 2 for v in y) ** 0.5
    if sx == 0 or sy == 0:
        return None
    return sum((p - mx) * (q - my) for p, q in zip(x, y)) / (sx * sy)


def herd_full(cand, held, btc, k=CORR_K, n=CORR_N):
    """cand: aday coinin kapanışları; held: eldeki coinlerin kapanış listeleri; btc: BTC kapanışları.
    Elde BTC ile birlikte giden en az n coin varsa ve aday da öyleyse True."""
    if not btc or len(held) < n:
        return False
    c = corr(cand, btc)
    if c is None or c < k:
        return False
    tied = sum(1 for h in held if (corr(h, btc) or 0) >= k)
    return tied >= n


def fee_ok(tp, fee, slip):
    """Kademe kâr hedefi gidiş-dönüş ücret ve kaymadan büyük mü."""
    return tp > 2 * fee + 2 * slip


def check(closes, vols, bph, btc=None, held=(), is_btc=False, tp=None, fee=0.001, slip=0.0005):
    """Yeni kademe için kapıları sırayla dener; ilk kapalı kapının (anahtar, sebep) çiftini, hepsi açıksa None döndürür."""
    if tp is not None and not fee_ok(tp, fee, slip):
        return "ucret", "kâr hedefi ücreti karşılamıyor"
    if btc and not is_btc and regime_closed(btc, bph):
        return "btc", "BTC ortalamanın altında ve düşüyor"
    if regime_closed(closes, bph):
        return "rejim", "ortalamanın altında ve düşüyor"
    if vols is not None and vol_dry(vols):
        return "hacim", "hacim kuru"
    if btc and not is_btc and held and herd_full(closes, list(held), btc):
        return "birlikte", "elde BTC ile birlikte giden 3 coin var"
    return None


def note_block(S, inst, key, why, ts, keep=120):
    """Engellenen alımı emir günlüğüne bir kez yazar (aynı coin + kapı için saatte bir)."""
    blk = S.setdefault("blk", [])
    last = S.setdefault("blk_last", {})
    k = f"{inst}|{key}"
    if ts - last.get(k, 0) < 3_600_000:
        return
    last[k] = ts
    if len(last) > 400:
        for x in sorted(last, key=last.get)[:200]:
            last.pop(x, None)
    blk.append({"ts": ts, "inst": inst, "gate": key, "why": why})
    del blk[:-keep]


# ---------- 16: kârı izleyen stop ----------
def trail_exit(lot, price, tp, fee):
    """Kademe hedefin yarısına gelince stop alışa (ücretler dahil başa baş) çekilir; hedefte hemen satılmaz,
    zirveden hedefin yarısı kadar geri gelince satılır. Satılacaksa sebep, değilse None. lot['pk'] güncellenir."""
    e = lot["entry"]
    pk = max(float(lot.get("pk") or e), price)
    lot["pk"] = pk
    if pk >= e * (1 + tp / 2):
        lot["be"] = True
    be = e * (1 + 2 * fee)
    if pk >= e * (1 + tp):
        if price <= max(be, pk * (1 - tp / 2)):
            return "Kâr izleyen stop"
    elif lot.get("be") and price <= be:
        return "Başa baş stop"
    return None


# ---------- 17: günde bir kez say ----------
def day_roll(S, day, trades, fee, cost_key="amount"):
    """Gün değişince dünün sayımı yapılır: kademe (alım), stop, ücret toplamı, net kâr.
    Ücret kârdan büyükse ertesi gün lot yarıya iner (S['lot_k']=0,5), değilse 1."""
    st = S.get("dstat") or {}
    if st.get("day") == day:
        return
    prev = st.get("day")
    if prev:
        from datetime import datetime, timedelta, timezone
        tz = timezone(timedelta(hours=3))
        rows = [t for t in trades if datetime.fromtimestamp(t["ts"] / 1000, tz).strftime("%Y-%m-%d") == prev]
        buys = [t for t in rows if t.get("side") == "AL"]
        sells = [t for t in rows if t.get("side") == "SAT"]
        stops = [t for t in sells if any(w in str(t.get("reason", "")) for w in ("Zarar", "stop", "Acil", "Başa baş"))
                 and "Kâr izleyen" not in str(t.get("reason", ""))]
        fees = sum(float(t.get("fee") if t.get("fee") is not None else (t.get(cost_key) or t.get("usd") or 0) * fee) for t in rows)
        net = sum(float(t.get("pnl") or 0) for t in sells)
        gross = net + fees  # pnl ücret düşülmüş tutardır
        k = 0.5 if rows and fees > gross else 1.0
        S["lot_k"] = k
        S["dlog"] = ((S.get("dlog") or []) + [{"day": prev, "lots": len(buys), "stops": len(stops),
                                               "fees": round(fees, 2), "net": round(net, 2), "lot_k": k}])[-14:]
    S["dstat"] = {"day": day}
