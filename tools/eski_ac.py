"""Yalnız testler: silinen Futures motorunun açma olayı. Gerçek masa (kaldirac_gercek) testleri açık pozisyonu bununla kurar; bot kullanmaz."""
from bot import config, kaldirac


def enter(L, c, side, k, x, cfg, lev, ts, why):
    entry = x * (1 + side * cfg["slip_pct"] / 100)
    dist = cfg["sl_atr"] * k["atr"]
    qty = min(L["bank"] * cfg["risk_pct"] / 100 / dist, L["bank"] / max(3, int(cfg.get("max_pos") or 3)) * lev / entry)
    margin = qty * entry / lev
    L["bank"] -= entry * qty * cfg["fee_pct"] / 100
    kaldirac.LAD_SKIP.discard(c)
    L["positions"][c] = {"side": side, "ts": ts, "entry": entry, "now": x, "qty": qty, "margin": margin, "atr": k["atr"],
                         "stop": entry - side * dist, "tp": entry + side * cfg["tp_atr"] * k["atr"], "liq": entry * (1 - side * (1 / lev - 0.005)), "why": why}
    L.setdefault("ev", []).append(["open", c, side, x, dist, cfg["tp_atr"] * k["atr"], why])
    kaldirac._note(L, ts, "buy", f"AÇ {c} {lev:g}x · teminat {config.usdt(margin)} · {why}")
    return True
