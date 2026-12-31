"""Panel için özet dosyası: docs/data/summary.json"""
import json
import os

from . import config, trend, vault
from .engine import Portfolio

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "data", "summary.json")


# Herkese açık özette gösterilmeyen ayarlar (para tutarları, cüzdan, kara liste, istekler): uygulama kilidi açınca
# şifreli kutudaki tam ayarları kullanır
BOT_VER = "1.228.1"
_PRIVATE = {"deneme", "denemeh", "budget", "kasa", "real_total", "target", "xfer", "ban", "fav", "notify", "sell", "buy", "convert", "liquidate",
            "xfer_req", "xfer_cancel", "dust", "desk_cmd", "kural_req", "test_req", "clear", "clear_all", "topup"}
_PRIVATE_SUB = {"lev": ("real_budget", "max_loss", "real", "real_reset", "cross_ok", "ret", "add_fold"),
                "gspot": ("budget", "max_loss", "real", "add_fold"), "meme": ("wallet", "max_loss", "real", "real_reset")}


def _design(state):
    """Yeni tasarımdan (1.111) beri her masanın kapanan işlemleri ve BTC değişimi (yatırma/çekme sonucu etkilemez)."""
    D = state.get("design")
    if not D:
        return None
    t0 = D["ts"]
    out = {"ts": t0, "btc0": D["btc"]}
    try:
        from . import gates
        out["btc"] = round(gates.MKT["px"], 2) if gates.MKT["px"] else None
    except Exception:
        out["btc"] = None
    for k, tr, f in (("spot", (state.get("live") or {}).get("trades") or [], "pnl"),
                     ("gs", (state.get("gspotr") or {}).get("trades") or [], "pnl"),
                     ("fut", (state.get("levr") or {}).get("trades") or [], "pnl"),
        ("simya", ((state.get("memer") or {}).get("trades") or (state.get("meme") or {}).get("trades") or []), "pnl")):
        done = [t for t in tr if t.get("ts", 0) >= t0 and (t.get("side") in ("SAT", "UZUN", "KISA"))]
        buys = [t for t in tr if t.get("ts", 0) >= t0 and t.get("side") == "AL"]
        pos_pnl = config.by_position(done, f)  # bir pozisyonun kısmi satışları ve kapanışı tek işlem
        out[k] = {"pnl": round(sum(pos_pnl), 2), "n": len(pos_pnl), "buys": len(buys),
                  "win": sum(1 for v in pos_pnl if v > 0)}
    # Trend: Spot + Global satışları, sebep "Trend avcısı…"
    trn = [t for t in ((state.get("live") or {}).get("trades") or []) + ((state.get("gspotr") or {}).get("trades") or [])
           if t.get("ts", 0) >= t0 and t.get("side") == "SAT" and str(t.get("reason") or "").startswith("Trend avcısı")]
    out["trend"] = {"pnl": round(sum(float(t.get("pnl") or 0) for t in trn), 2), "n": len(trn),
                    "buys": 0, "win": sum(1 for t in trn if float(t.get("pnl") or 0) > 0)}
    try:
        from . import pnl
        led = pnl.public(state)
        out["ledger"] = led  # 300 satır tavanından bağımsız kalıcı net defter
        for src, dst in (("spot", "spot"), ("global", "gs"), ("fut", "fut"), ("simya", "simya"), ("hisse", "hisse")):
            if led.get(src) and led[src]["n"] >= (out.get(dst) or {}).get("n", 0):
                out[dst] = {**(out.get(dst) or {}), "pnl": led[src]["pnl"], "n": led[src]["n"], "win": led[src]["win"],
                            "exp": led[src]["exp"], "gp": led[src]["gp"], "gl": led[src]["gl"]}
    except Exception:
        pass
    return out


def _pnl(state):
    try:
        from . import pnl
        return pnl.public(state)
    except Exception:
        return None


def _port(state):
    p = state.get("port")
    if not isinstance(p, dict):
        return None
    return {k: p.get(k) for k in ("hold", "stop", "why", "day_dd", "week_dd", "day_lim", "week_lim")}


def _piyasa():
    try:
        from . import gates
        return gates.market_public()
    except Exception:
        return None


def _haber():
    try:
        from . import haber
        return haber.public()
    except Exception:
        return None


def _no_viop_secret(S):
    """Eski VİOP (Deniz Yatırım) ayarı kaldırıldı: buluttaki eski ayarda kalmışsa özete hiç yazılmaz."""
    return {k: v for k, v in (S or {}).items() if k != "viop"}


def public_settings(S):
    out = {k: v for k, v in (_no_viop_secret(S) or {}).items() if k not in _PRIVATE}
    for k, subs in _PRIVATE_SUB.items():
        if isinstance(out.get(k), dict):
            out[k] = {a: b for a, b in out[k].items() if a not in subs}
            if isinstance(out[k].get("raw"), dict):  # settings.scale'in sakladığı ham değerler (ör. max_loss tutarı) de gizli
                out[k]["raw"] = {a: b for a, b in out[k]["raw"].items() if a not in subs}
    out["ban"] = {}
    return out


def tr(v):
    return f"{v:,.0f}".replace(",", ".")


def _xfer(state, S):
    try:
        from . import transfer
        return transfer.public(state, S)
    except Exception:
        return None


def _lev(state):
    try:
        from . import kaldirac
        return kaldirac.public(state)
    except Exception:
        return None


def _gs(state, k):
    try:
        from . import gspot
        return gspot.public(state.get(k))
    except Exception as e:
        print("Global spot özeti:", e)
        return None


def _hsec(state):
    """Aylık hisse testi (yalnız piyasa testi; para bilgisi yok): uygulama seçim ekranında gösterir."""
    h = state.get("hsec")
    if not isinstance(h, dict):
        return None
    from . import hisse_sec
    return {**{k: h.get(k) for k in ("ts", "days", "r", "pick", "hwhy", "hres", "fwd")}, "hbrk": hisse_sec.hbrk(state), "closed": not hisse_sec.fwd_ok(h)}


def _kyen(state, S=None):
    """Kural yenileyici (yalnız piyasa testi; para bilgisi yok): uygulama Ajan masasında gösterir."""
    k = state.get("kyen")
    if not isinstance(k, dict):
        return None
    o = {x: k.get(x) for x in ("ts", "core", "prev", "changed", "cur", "curh", "pick", "best", "why", "weak", "open", "untested")}
    try:
        from . import kagit, kural_yen as ky
        o["trial"] = kagit.public(kagit.clean(k.get("trial"), ky.clean))
    except Exception:
        pass
    try:
        from . import kural_yen
        lv = (S or {}).get("lev") if isinstance(S, dict) else None
        lv = lv if isinstance(lv, dict) else {}
        # 1.183.7: rozet gerçek kapıyla aynı: yalnız gerçek masa ve botun kuralı (auto) kullanılırken
        o["closed"] = kural_yen.ST.get("open") is False and bool(lv.get("real")) and lv.get("auto", True) is not False
    except Exception:
        pass
    return o


def _gyen(state):
    """Global yenileyici (yalnız piyasa testi; para bilgisi yok): uygulama Ajan masasında ve Global sekmesinde gösterir."""
    try:
        from . import global_yen
        return global_yen.public(state)
    except Exception:
        return None


def _syen(state):
    """Spot yenileyici (yalnız piyasa testi; para bilgisi yok): uygulama Ajan masasında ve Spot sekmesinde gösterir."""
    try:
        from . import spot_yen
        return spot_yen.public(state)
    except Exception:
        return None


def _krl(state):
    """Kurallar menüsü (bekleyen öneri, sıra, sonraki test; para bilgisi yok). Geçmiş ve yedekler ayrı dosyada: kurallar.json"""
    try:
        from . import kurallar
        return kurallar.public(state)
    except Exception:
        return None


def _bkt(state):
    b = state.get("bkt")
    return {x: b.get(x) for x in ("am", "pm")} if isinstance(b, dict) else None


def _eski(state):
    """Kaldırılan eski Futures'tan kalan iş (yalnız var / para / yok; ad ve tutar yok). "yok" olunca eski motorun kodu silinebilir."""
    R = state.get("levr") if isinstance(state.get("levr"), dict) else {}
    return "var" if R.get("pos") or R.get("opening") else "para" if R and not R.get("son_ok") else "yok"


def _simya_kapi(state):
    """Simya yeni otomatik alım kapısı: yalnız açık / kapalı (tutar yok; herkese açık özet)."""
    try:
        from . import alkac, meme_gercek
        if alkac.live(state, "simya") and not meme_gercek.gate_text(state):
            return "açık"
        return "kapalı" if meme_gercek.gate_text(state) else "açık"
    except Exception:
        return "?"


def _simya_st():
    try:
        from . import meme_gercek
        return meme_gercek.status()
    except Exception:
        return "?"


def _etkin(state, S):
    """Ayarlar ekranı için: botun şu an kayıtlı ayardan FARKLI kullandığı değerler {yol: [değer, kaynak]}.
    Kaynaklar: Futures otomatik kural (kaldirac.CORE, kural yenileyici), Spot / Global yenileyici seçimi, Simya
    otomatik likidite. Şifreli kutuya girer; uygulama bu alanları kilitli ve gerçek değeriyle gösterir."""
    E = {}
    try:
        from . import spot_yen
        for k, v in (spot_yen.over(S) or {}).items():
            E["grid." + k] = [v, "Spot yenileyici"]
    except Exception:
        pass
    try:
        from . import global_yen
        for k, v in (global_yen.over(S.get("gspot") or {}) or {}).items():
            if k in ("step_pct", "lot_tp_pct", "stop_pct", "max_coins", "coins"):
                E["gspot." + k] = [v, "Global yenileyici"]
    except Exception:
        pass
    lv = S.get("lev") or {}
    if lv.get("auto", True) is not False and not lv.get("kural_on"):
        from . import kaldirac
        for k, v in kaldirac.CORE.items():
            E["lev." + k] = [v, "Otomatik kural"]
    mm = S.get("meme") or {}
    L = (state.get("meme") or {}).get("liq")
    if mm.get("liq_auto") is not False and isinstance(L, dict) and isinstance(L.get("val"), (int, float)):
        E["meme.min_liq"] = [L["val"], "Bekçi · otomatik"]
    return E


def _meme(state, S=None):
    try:
        from . import meme
        return meme.public(state, S)
    except Exception:
        return None


def _memer(state):
    try:
        from . import meme_gercek
        return meme_gercek.public(state)
    except Exception:
        return None


def _egl(state):
    try:
        from . import egilim
        return egilim.public(state)
    except Exception:
        return None


def _levr(state):
    try:
        from . import kaldirac_gercek
        return kaldirac_gercek.public(state)
    except Exception:
        return None


def _kiyas(state, S, lv, G, F, M, D, P, H=None):
    """"Hiç dokunmasaydım" satırı: masalardaki para USDT'de ya da BTC'de dursaydı (yalnız sayım; şifreli kutuda)."""
    try:
        from . import gates, kiyas
        if gates.market_stale():
            return kiyas.public(state)
        return kiyas.update(state, {"spot": lv, "gspotr": G, "levr": F, "memer": M, "denr": D, "denh": H, "pnl": P, "quote": (S or {}).get("quote") or "TRY"},
                            (state.get("xfer") or {}).get("usdtry"), gates.MKT["px"])
    except Exception as e:
        print("Karşılaştırma yazılamadı:", str(e)[:80])
        return None


def _denr(state):
    try:
        from . import deneme
        return deneme.public(state)
    except Exception:
        return None


def _denh(state):
    try:
        from . import deneme_h
        return deneme_h.public(state)
    except Exception:
        return None


def equity_series(s):
    """Uygulamadaki bakiye seyri: son 30 günün saatlik noktaları ve en güncel nokta.
    Kayıt saatlik tutuluyorsa (eq_h, run.thin_equity) olduğu gibi; eski kayıtta (her mum bir nokta) dörtte biri."""
    eq = s["equity"]
    if not s.get("eq_h"):
        return eq[-24 * 30 * config.BPH:][::config.BPH]
    out = [p for p in eq if p[0] % 3_600_000 == 0][-24 * 30:]
    if eq and (not out or out[-1][0] != eq[-1][0]):
        out.append(eq[-1])
    return out


def build(state, S=None):
    strategies = {}
    items = [("live", state["live"])] if state.get("live") else []  # yalnız gerçek hesap (sanal stratejiler kaldırıldı)
    for key, s in items:
        p = Portfolio(s)
        eq = p.equity() - s.get("pending_cut", 0.0)
        sells = [t for t in s["trades"] if t["side"] == "SAT"]
        wins = [t for t in sells if t["pnl"] > 0]
        positions = []
        for inst, pos in s["positions"].items():
            qty = sum(l["qty"] for l in pos["lots"])
            cost = sum(l["cost"] for l in pos["lots"])
            px = s["last_prices"].get(inst, 0)
            value = qty * px
            positions.append({
                "inst": inst, "lots": len(pos["lots"]), "qty": qty, "cost": round(cost, 2),
                "avg": cost / qty if qty else 0, "price": px, "value": round(value, 2),
                "pnl": round(value - cost, 2), "pnl_pct": round((value / cost - 1) * 100, 2) if cost else 0,
                "since": pos["lots"][0]["ts"],
                "tp": pos["lots"][0].get("tp"), "sl": pos["lots"][0].get("sl"),
                "protected": all(l.get("algo") for l in pos["lots"]) if s.get("armed") else None,
                "trend": bool(pos.get("trend")),  # trend avcısının aldığı coin (iz süren stopla yönetilir)
                "hand": any(l.get("hand") for l in pos["lots"]),  # borsada elle alınıp masaya katılan (bot kuralları geçerli)
                "est": any(l.get("hand") and l.get("est") for l in pos["lots"]),  # maliyet katılma anı fiyatı (dolum yok)
                "tpk": pos.get("tpk") if pos.get("trend") else None,
            })
        coins = {k: dict(v) for k, v in s.get("coin_arch", {}).items()}
        for t in s["trades"]:
            c = coins.setdefault(t["inst"], {"pnl": 0.0, "sells": 0, "wins": 0, "buys": 0, "bought": 0.0})
            if t["side"] == "SAT":
                c["pnl"] += t.get("pnl", 0); c["sells"] += 1; c["wins"] += t.get("pnl", 0) > 0
            else:
                c["buys"] += 1; c["bought"] += t.get("amount", 0)
        coin_list = []
        for inst, c in coins.items():
            op = next((x for x in positions if x["inst"] == inst), None)
            coin_list.append({"inst": inst, "realized": round(c["pnl"], 2), "sells": c["sells"], "wins": int(c["wins"]),
                              "buys": c["buys"], "bought": round(c["bought"], 2),
                              "open_qty": op["qty"] if op else 0, "open_cost": op["cost"] if op else 0,
                              "open_pnl": op["pnl"] if op else 0, "price": op["price"] if op else None})
        coin_list.sort(key=lambda x: -(x["realized"] + x["open_pnl"]))
        cfg = config.STRATEGIES[s["key"]]
        start = s.get("start_cash", config.START_CASH)
        live = True
        strategies[key] = {
            "name": "Gerçek hesap",
            "desc": (f"{cfg['name']} stratejisi gerçek OKX TR hesabında, {tr(start)} TL bütçeyle. "
                     + ("Emirler gerçek." if s.get("armed") else "OKX anahtarı tanımlı değil: emir gönderilmiyor.")),
            "live": live, "armed": bool(s.get("armed")), "start_cash": start, "log": s.get("log", [])[-20:][::-1],
            "paused": bool(s.get("paused")), "target_done": s.get("target_done"), "kasa": s.get("kasa"), "real_total": s.get("real_total"), "cash_gap": s.get("cash_gap"), "base": s.get("base"), "topups": s.get("topups", 0),
            "last_topup": s.get("last_topup"), "checkpoint": s.get("checkpoint"),
            "risk": dict(p.risk, lot=p.cfg.get("lot")),
            "equity": round(eq, 2), "cash": round(s["cash"], 2),
            "pnl": round(eq - start, 2),
            "pnl_pct": round((eq / start - 1) * 100, 2) if start else 0,  # bütçe 0 girilmişse özet yine yazılır
            "today_pnl": round(eq - s["day"]["start_equity"], 2),
            "trades": len(sells), "win_rate": round(len(wins) / len(sells) * 100, 1) if sells else None,
            "realized": round(sum(t["pnl"] for t in sells), 2),
            "positions": sorted(positions, key=lambda x: -x["value"]),
            "coins": coin_list,
            "recent": s["trades"][-40:][::-1],
            "equity_series": equity_series(s),
            "halted": s["halted"], "halt_reason": s["halt_reason"], "blocked_today": s["blocked_today"],
            "yen_hold": bool(s.get("yen_hold")),  # Spot yenileyici yeni alımı kapalı tutuyor (Ajan masası da bunu okur)
            "watch": s.get("watch") if live else None,
            # emir günlüğü (9) ve Ajan nöbeti (7): engellenen alımlar, günlük sayım, lot çarpanı, bekleyen kilitler
            "blk": (s.get("blk") or [])[-60:][::-1] if live else None,
            "dlog": s.get("dlog") or [], "lot_k": s.get("lot_k", 1.0), "key_wait": s.get("key_wait"),
            "drift": sorted((s.get("missing") or {}).keys()),
            "design": _design(state) if live else None,
            "trend": trend.public(s.get("avci"), s["positions"]),  # Trend avcısı ajan kartı: {on, why, bt: {n, win, pnl}|null, pos}
            "notifs": s.get("notifs", [])[-150:] if live else None,
            "cfg": {k: p.cfg.get(k) for k in ("step", "lot", "lot_tp", "max_lots", "max_coins", "stop", "max_use", "coin_filter", "instant", "step3", "lot2", "lot3", "sma_h")}
            if s["key"] == "grid" else None,
        }
    out = {
        "updated": state.get("updated"), "created": state.get("created"),
        "start_cash": config.START_CASH,
        "risk": config.RISK, "fee": config.FEE_RATE, "slippage": config.SLIPPAGE,
        "universe": state.get("universe", []), "strategies": strategies, "settings": _no_viop_secret(S), "okx": state.get("okx"), "perf": state.get("perf"), "bot_ver": BOT_VER, "hsec": _hsec(state), "kyen": _kyen(state, S), "gyen": _gyen(state), "syen": _syen(state), "krl": _krl(state), "egl": _egl(state), "bkt": _bkt(state), "lev": _lev(state), "xfer": _xfer(state, S), "levr": _levr(state), "meme": _meme(state, S), "memer": _memer(state),
        "gspot": _gs(state, "gspot"), "gspotr": _gs(state, "gspotr"), "haber": _haber(), "piyasa": _piyasa(),
        "pnl": _pnl(state), "port": _port(state), "alkac": __import__("bot.alkac", fromlist=["public"]).public(state),
    }
    if "live" in strategies:  # şifre yoksa kutu boş kalır (vault.seal None): gerçek hesap bilgisi açıkta yazılmaz
        # Gerçek hesap bilgileri herkese açık sayfada şifreli durur; uygulama OKX şifresiyle çözer
        lv = strategies.pop("live")
        okx_, xfer_, levr_ = state.get("okx"), out.pop("xfer", None), out.pop("levr", None)
        gsr_, memr_ = out.pop("gspotr", None), out.pop("memer", None)
        # Simya sinyal kaydı (token adresi, saat, elle istekler) ve Global aday listesi (gerçek masanın lotları, hedef
        # fiyatlar) da şifreli kutuya: açıkta yalnız sayaçlar kalır (misafirin "Canlı" bölümü)
        mm_, gs_ = out.pop("meme", None), out.pop("gspot", None)
        # Futures sinyal çekirdeği (kasa, pozisyon, işlem, izleme listesi) levr gibi şifreli. Açıkta yalnız tarama
        # sayacı kalır; kilit açılınca uygulama kutudaki tam lev'i kullanır (eski özet: lev zaten açıktaysa kutu boş, ekran bozulmaz)
        lev_ = out.pop("lev", None)
        pnl_, port_ = out.pop("pnl", None), out.pop("port", None)  # 1.183.2: net defter ve portföy (bakiye) yalnız kutuda
        alk_ = state.get("alkac") if isinstance(state.get("alkac"), dict) else None
        if isinstance(mm_, dict):
            out["meme"] = {"stats": mm_.get("stats"), "golge": mm_.get("golge"), "liq": mm_.get("liq"), "yas": mm_.get("yas"), "kay": mm_.get("kay")}  # deneme sayacı: yalnız sayılar, token adı yok
        if isinstance(gs_, dict):
            out["gspot"] = {"warm": gs_.get("warm"), "uni": gs_.get("uni")}
        if isinstance(lev_, dict):
            out["lev"] = {"stats": lev_.get("stats") or {}, "updated": lev_.get("updated"), "err": lev_.get("err") or ""}
        # Sıkıştırılıp şifrelenen tam kutu (uygulama 1.82+ bunu okur): şifreli veri sıkışmadığı için önce sıkıştırılır
        denr_, denh_ = _denr(state), _denh(state)
        out["live_z"] = vault.seal({"kiyas": _kiyas(state, S, lv, gsr_, levr_, memr_, denr_, pnl_, denh_), "strategy": lv, "okx": okx_, "xfer": xfer_, "lev": lev_, "levr": levr_, "gspotr": gsr_, "memer": memr_, "meme": mm_, "gspot": gs_,
                                    "settings": _no_viop_secret(S), "etkin": _etkin(state, S), "pnl": pnl_, "port": port_, "denr": denr_, "denh": denh_, "alkac": alk_}, z=True, level=1)  # her turda yazılır: en hızlı sıkıştırma
        out["settings"] = public_settings(S)  # tam ayarlar şifreli kutuda; açıkta yalnız gizli olmayan alanlar
        # Eski biçimdeki yedek kutu (live_enc) artık yazılmıyor: uygulama 1.82'den beri sıkıştırılmış kutuyu okuyor; özet ~%30 küçüldü
        from .transfer import ADDR_SRC  # adres değil, yalnız nereden okunduğu ("gizli" / "kod")
        out["live_public"] = {"armed": lv["armed"], "paused": lv["paused"], "addr": ADDR_SRC, "simya": _simya_st(), "simya_kapi": _simya_kapi(state), "eski": _eski(state)}
        out["okx"] = None
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False, separators=(",", ":")))  # dumps: C kodlayıcı (json.dump ~3 kat yavaş)
    try:  # Kurallar menüsünün kalıcı geçmişi ve yedekleri (yalnız değişince yazılır)
        from . import kurallar
        kurallar.write(state)
    except Exception as e:
        print("Kurallar dosyası yazılamadı:", e)
    # Tüm işlem geçmişi ayrı dosyada (uygulama sadece "Tümünü gör" açılınca indirir). Yalnız işlem listesi değişince
    # yeniden yazılır (her turda aynı liste yeniden kodlanıp şifrelenmez); kutu özet gibi sıkıştırılıp şifrelenir.
    trades = {key: s.get("trades", []) for key, s in items}
    path = os.path.join(os.path.dirname(OUT), "trades.json")
    # liste yalnız sona eklenir / baştan budanır / boşaltılır: uzunluk ve uç kayıtlar değişikliği gösterir
    raw = [(k, len(t), t[0].get("ts") if t else 0, json.dumps(t[-1], sort_keys=True) if t else "") for k, t in trades.items()]
    if _HIST.get("raw") == raw and _HIST.get("pw") == vault.password() and _HIST.get("path") == path and os.path.exists(path):
        return
    hist = {"updated": state.get("updated"), "strategies": trades}
    if "live" in trades:  # şifre yoksa kutu boş (vault.seal None)
        hist["live_enc"] = vault.seal(trades.pop("live"), z=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(hist, ensure_ascii=False, separators=(",", ":")))
    _HIST.update(raw=raw, pw=vault.password(), path=path)


_HIST = {}  # son yazılan işlem geçmişinin imzası: değişmediyse trades.json yeniden yazılmaz
