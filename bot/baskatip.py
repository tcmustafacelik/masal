"""Başkatip: günde iki kez (sabah 09:00, akşam bildirim saatinde, varsayılan 21:00 Türkiye saati) tek bildirimle
bütün masaların özeti. Al-sat yapmaz, emir vermez; yalnız kayıtlı durumu okur. Bildirim türü "daily" (Ayarlar ›
Bildirimler › Günün özeti) kapalıysa gönderilmez.

Özet: masa değerleri (Spot TL, Global / Futures / Simya USDT), son 12 saatte kapanan işlemlerin sonucu, açık
pozisyon sayısı ve dikkat isteyenler (durmuş masa, günlük zarar sınırı, hata)."""
from datetime import datetime, timedelta, timezone

from . import config

MORNING = 9


def _u(v):
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _sg(v):
    return ("+" if v >= 0 else "−") + _u(abs(v))


def _closed(trades, since_ms, pnl_key="pnl", side_ok=None):
    n, s = 0, 0.0
    for t in trades or []:
        if (t.get("ts") or 0) < since_ms or (side_ok and not side_ok(t)):
            continue
        n += 1
        s += float(t.get(pnl_key) or 0)
    return n, s


def build(state, spot_eq_tl=None, spot_pos=0, now_ms=None, S=None):
    """Bildirim metni: (başlık, gövde). Para birimi masanın kendi birimi; boş/kapalı masa yazılmaz."""
    import time
    now_ms = now_ms or int(time.time() * 1000)
    since = now_ms - 12 * 3600_000
    lines, warn, n_tr, n_pos = [], [], 0, 0
    if spot_eq_tl is not None and spot_eq_tl >= 1:
        lines.append(f"Spot {_u(spot_eq_tl)} TL")
        n_pos += spot_pos
    G = state.get("gspotr") or {}
    if G:
        n, s = _closed(G.get("trades"), since, side_ok=lambda t: t.get("side") == "SAT")
        lines.append(f"Global {_u(float(G.get('eq', G.get('cash', 0)) or 0))} USDT" + (f" · {n} satış {_sg(s)}" if n else ""))
        n_tr += n
        n_pos += len(G.get("positions") or {})
        if G.get("halt"):
            warn.append("Global durdu")
        gs = (S or {}).get("gspot") if isinstance(S, dict) else None
        if isinstance(gs, dict) and gs.get("on", True) is not False and not gs.get("real") and not G.get("halt"):
            lines[-1] += " · yeni alım kapalı"  # yenileyici kapalı tutuyor (settings.apply etkin real'i kapattı)
    R = state.get("levr") or {}
    if R.get("pos"):  # eski Futures: yalnız kalan açık işlem varken
        n, s = _closed(R.get("trades"), since)
        pos = R.get("pos") or {}
        lv = (S or {}).get("lev") if isinstance(S, dict) else None
        gate = " · yalnız kapanışı bekleniyor" if isinstance(lv, dict) and lv.get("hold") and not R.get("dead") else ""  # gerçek kapı (settings/run)
        lines.append(f"Eski Futures {_u(float(R.get('eq') or 0))} USDT" + (f" · {n} kapanış {_sg(s)}" if n else "") + gate)
        n_tr += n
        n_pos += len(pos)
        if R.get("dead"):
            warn.append(f"Eski Futures durdu: {R['dead']}")
        elif R.get("halt"):
            warn.append("Eski Futures bugün durdu (günlük zarar sınırı)")
        elif R.get("err"):
            warn.append(f"Eski Futures hata: {str(R['err'])[:60]}")
    for dk, ad in (("denr", "Atılım"), ("denh", "Atılım · Hisse")):
        E = state.get(dk) or {}
        if E and (E.get("funded") or E.get("pos")):
            n, s = _closed(E.get("trades"), since)
            lines.append(f"{ad} {_u(float(E.get('eq') or 0))} USDT" + (f" · {n} kapanış {_sg(s)}" if n else ""))
            n_tr += n
            n_pos += len(E.get("pos") or {})
            if E.get("dead"):
                warn.append(f"{ad} durdu: {E['dead']}")
    M = state.get("memer") or {}
    if M and float(M.get("value") or 0) >= 0.01:
        n, s = _closed(M.get("trades"), since, pnl_key="pnl", side_ok=lambda t: t.get("side") == "SAT")
        try:
            from . import meme_gercek
            mg = " · yeni alım kapalı" if not M.get("dead") and meme_gercek.gate_text(state) else ""
        except Exception:
            mg = ""
        lines.append(f"Simya {_u(float(M.get('value') or 0))} USDT" + (f" · {n} satış {_sg(s)}" if n else "") + mg)
        n_tr += n
        n_pos += len(M.get("pos") or {})
        if M.get("dead"):
            warn.append("Simya durdu")
    body = "\n".join(lines) or "Masalarda para yok"
    body += f"\nSon 12 saat: {n_tr} kapanan işlem · şu an {n_pos} açık pozisyon"
    body += ("\nDikkat: " + " · ".join(warn)) if warn else "\nDikkat isteyen bir şey yok"
    return body


def tick(state, N, spot_eq_tl=None, spot_pos=0, S=None):
    """Her tur çağrılır; sabah ve akşam saatinde günde birer kez gönderir (kayıt: state["bkt"])."""
    if not N or not getattr(N, "on", False):
        return
    now = datetime.now(timezone(timedelta(hours=config.TZ_OFFSET_HOURS)))
    today = now.strftime("%Y-%m-%d")
    eve = int(getattr(N, "daily_hour", 21) or 21)
    B = state.setdefault("bkt", {})
    slot = "pm" if now.hour >= eve else "am" if now.hour >= MORNING else None
    if not slot or B.get(slot) == today:
        return
    if slot == "am" and now.hour >= eve:
        return
    B[slot] = today
    if slot == "pm":
        B["am"] = today  # akşam özeti gittiyse aynı günün sabahı artık gönderilmez
    title = "Masal · sabah özeti" if slot == "am" else "Masal · akşam özeti"
    N.add("daily", title, build(state, spot_eq_tl, spot_pos, S=S), 2, ["bar_chart"])
