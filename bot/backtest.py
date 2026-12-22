"""Geçmiş verilerle strateji yarışı. Sonuç: docs/data/backtest.json

Kullanım:  python -m bot.backtest [gün_sayısı]
"""
import json
import os
import sys
import time

from . import config, okx, settings, trend
from .engine import Portfolio, new_state, run_bars, WARMUP

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "data", "backtest.json")


DAYS = (7, 30, 90)  # uygulamadan seçilebilen test süreleri


def _old():
    try:
        with open(OUT, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _write(out):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"  # yarım dosya okunmasın diye önce geçici dosyaya yazılır
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    os.replace(tmp, OUT)


def lev_test(req, s, days, fetch=None):
    """Futures: kendi kuralın ile çekirdek (otomatik) kurallar aynı mumlarda, aynı ücret ve kaymayla yan yana.
    Sonuç backtest.json içinde "lev" alanına yazılır; Spot yarışının sonuçlarına dokunulmaz. fetch: test için veri kaynağı.
    Test yarıda hata verirse de istek "bitti" diye işaretlenir (sonuçsuz, açıklamalı): yoksa uygulama "Test çalışıyor…"da
    kalır ve bot aynı isteği her oturumda (saatte bir) yeniden başlatırdı."""
    try:
        return _lev_test(req, s, days, fetch)
    except Exception as e:
        print("Futures kural testi çalıştırılamadı:", type(e).__name__, e)
        out = _old()
        out["lev"] = {"ts": req.get("ts"), "generated": int(time.time() * 1000), "days": days, "symbols": [], "hold_pct": 0,
                      "results": {}, "err": "Test çalıştırılamadı; ayarları kontrol edip yeniden dene"}
        _write(out)
        return out["lev"]


def _lev_test(req, s, days, fetch=None):
    from . import kaldirac
    lv = dict(s.get("lev") or {})
    lv.pop("raw", None)
    settings.apply(s)  # kara liste (apply, "auto" açıksa s["lev"]i çekirdekle ezer; kullanıcının değerleri lv'de)
    base = {**kaldirac.DEFAULT, **lv}
    coins = [c for c in (base.get("coins") or []) if isinstance(c, str)]
    series, bars = {}, days * 24 + 300
    for c in coins:
        try:
            series[c] = (fetch or kaldirac.history)(c, bars)
        except Exception as e:
            print("Atlandı:", c, e)
    res = {"cekirdek": dict(kaldirac.replay(series, {**base, **kaldirac.CORE, "auto": True}, days), name="Otomatik kurallar")}
    mod, _ = kaldirac.sinyal_modu({**base, "auto": False, "kural_on": True})
    if mod == "kural":
        res["kural"] = dict(kaldirac.replay(series, {**base, "auto": False, "kural_on": True}, days), name="Kendi kuralım")
    hold = [r[-1][3] / r[-days * 24][3] - 1 for r in series.values() if len(r) > days * 24]
    out = _old()
    out["lev"] = {"ts": req.get("ts"), "generated": int(time.time() * 1000), "days": days, "symbols": sorted(series),
                  "hold_pct": round(sum(hold) / len(hold) * 100, 2) if hold else 0, "results": res,
                  "err": "" if mod == "kural" else "Kural okunamadı: giriş koşulu eksik ya da bozuk"}
    _write(out)
    for k, r in res.items():
        print(f"Futures {r['name']:<18} {r['pnl_pct']:>7}%  işlem {r['trades']:>3}  kazanma %{r['win_rate']}  en büyük düşüş %{r['max_drawdown']}")
    return out["lev"]


# ---------- trend avcısı (bot.trend): iki masa için ayrı benzetim, sonuç "avci" bölümünde ----------
def _global_data(days, n_coins, get=None, pause=0.12):
    """Global spot masasının izlediği coinler (gspot._fetch ile aynı süzgeç: USDT paritesi, kripto, normal kural, sabit
    coin / kaldıraçlı token değil, alış-satış farkı en çok %0,3; hacme göre ilk n) ve 15 dk'lık geçmiş mumları.
    {coin: [(ts, kapanış, en yüksek, en düşük, hacim)]}. Herkese açık veri; anahtar gerekmez. get: test için veri kaynağı."""
    from . import gspot
    if get is None:
        def get(path):  # tek tük ağ hatası coini testten düşürmesin: 3 deneme
            for n in range(3):
                try:
                    return gspot._get(path)
                except Exception:
                    if n == 2:
                        raise
                    time.sleep(1.5 * (n + 1))
    ok = {x["instId"] for x in get("/api/v5/public/instruments?instType=SPOT")
          if x.get("quoteCcy") == "USDT" and x.get("state") == "live" and str(x.get("instCategory") or "1") == "1"
          and x.get("ruleType", "normal") == "normal"}
    cand = []
    for t in get("/api/v5/market/tickers?instType=SPOT"):
        i = t["instId"]
        base = i.split("-")[0]
        if i not in ok or base in gspot.STABLE or base.endswith(("3L", "3S", "UP", "DOWN")):
            continue
        try:
            b, a, v = float(t.get("bidPx") or 0), float(t.get("askPx") or 0), float(t.get("volCcy24h") or 0)
        except ValueError:
            continue
        if a > 0 and b > 0 and (a - b) / a <= 0.003:
            cand.append((v, i))
    uni = [i for _, i in sorted(cand, reverse=True)[:max(5, min(60, int(n_coins)))]]
    if "BTC-USDT" not in uni:
        uni.append("BTC-USDT")  # piyasa anahtarı BTC mumlarından hesaplanır
    need, data = days * 96 + gspot.WARM, {}
    for inst in uni:
        try:
            rows, after = {}, None
            while len(rows) < need:
                page = get(f"/api/v5/market/history-candles?instId={inst}&bar=15m&limit=100" + (f"&after={after}" if after else ""))
                if not page:
                    break
                for r in page:
                    if r[8] == "1":
                        rows[int(r[0])] = (int(r[0]), float(r[4]), float(r[2]), float(r[3]), float(r[6]))
                after = page[-1][0]
                if pause:
                    time.sleep(pause)
            data[inst] = [rows[k] for k in sorted(rows)][-need:]
        except Exception as e:
            print("Atlandı (Global):", inst, e)
    return data


def avci_test(S, days, series, full, global_data=None):
    """Trend avcısının iki masadaki geçmiş testi (her masanın kendi ücreti, lotu ve sınırlarıyla). Canlı alım yalnız
    buradaki sonuç artıdaysa açılır (trend.gate). series/full: Spot yarışı için zaten indirilmiş OKX TR mumları.
    Bir masanın testi hata verirse o masaya "err" yazılır (alım kapalı kalır); diğer masa etkilenmez."""
    from . import engine, gspot
    out = {"generated": int(time.time() * 1000), "days": days,
           "p": {"brk_n": trend.BRK_N, "vol_n": trend.VOL_N, "vol_k": trend.VOL_K, "ma_n": trend.MA_N,
                 "max_ext": trend.MAX_EXT, "lot_k": trend.LOT_K, "trails": list(trend.TRAILS), "cool": trend.COOL_BARS}}
    try:  # Spot (OKX TR): tutarlar 10.000 TL tabanında, ücret ve kayma Spot yarışıyla aynı
        g = config.STRATEGIES["grid"]
        data = {i: [(ts, c, *full[i][ts]) for ts, c in rows if ts in full.get(i, {})] for i, rows in series.items()}
        data = {i: r for i, r in data.items() if len(r) >= trend.NEED}
        ref = engine.MARKET_REF
        base = config.START_CASH
        own_tp = (g.get("pos_tp") or 0) > 0 or g.get("trail", True)  # kâr tarafını bot yönetiyorsa borsada kâr al emri yok
        out["spot"] = trend.backtest(
            data, days=days, market=trend.market_map(data.get(ref) or [], config.BPH), btc=ref,
            banned={i for i in data if config.banned("spot", i)}, fee=config.FEE_RATE, slip=config.SLIPPAGE, base=base,
            lot_amt=trend.lot(g["lot"]), max_pos=int(g["max_coins"]), cap=(g.get("max_use") or 1) * base,
            stop=g["stop"], tp=None if own_tp else g["lot_tp"])
    except Exception as e:
        print("Trend avcısı testi (Spot) çalıştırılamadı:", type(e).__name__, e)
        out["spot"] = {"err": f"{type(e).__name__}: {e}"[:120]}
    try:  # Global spot (OKX Global): kendi mumları, kendi ücreti; tutarlar 1.000 USDT tabanında
        c = gspot.cfg_of(S)
        data = global_data if global_data is not None else _global_data(days, c["coins"])
        data = {i: r for i, r in data.items() if len(r) >= trend.NEED}
        base = 1000.0
        out["gspot"] = trend.backtest(
            data, days=days, market=trend.market_map(data.get("BTC-USDT") or [], gspot.BPH), btc="BTC-USDT",
            banned={i for i in data if config.banned("gspot", i)}, fee=gspot.FEE, slip=gspot.SLIP, base=base,
            lot_amt=trend.lot(base * c["lot"]), max_pos=c["max_coins"], cap=c["use"] * base, stop=c["stop"], tp=None)
    except Exception as e:
        print("Trend avcısı testi (Global) çalıştırılamadı:", type(e).__name__, e)
        out["gspot"] = {"err": f"{type(e).__name__}: {e}"[:120]}
    for k, name in (("spot", "Spot"), ("gspot", "Global spot")):
        r = out[k]
        if r.get("err"):
            print(f"Trend avcısı {name}: test yapılamadı ({r['err']})")
        else:
            print(f"Trend avcısı {name:<12} %{r['pnl_pct']:>6}  işlem {r['n']:>3}  kazanma %{r['win']}  en büyük düşüş %{r['dd']}"
                  f"  iz süren stop %{r['trail'] * 100:g}  ({r['ok_var']}/{len(trend.TRAILS)} ayar artıda)")
    return out


def main(days=30, custom=False):
    req = None
    if custom:  # uygulamadan "Bu ayarlarla test et": kayıtlı ayarlara dokunmadan, istenen ayarlarla test
        req = settings.peek("test_req")  # istek, ayarlarla birlikte şifreli kutuda durur
        req = req if isinstance(req, dict) else None
    if req and isinstance(req.get("s"), dict):
        s = settings._merge(settings.DEFAULTS, req["s"])
        if req.get("days") in DAYS:
            days = req["days"]  # istenen süre (7 / 30 / 90 gün); başka değer gelirse 30
        if req.get("desk") == "lev":
            return lev_test(req, s, days)
        settings.apply(s)
    else:
        req = None
        settings.load()
    bars_needed = days * 24 * config.BPH + WARMUP
    insts = okx.universe()
    series, full = {}, {}  # full: mum başına (en yüksek, en düşük, hacim) — trend avcısının testi için
    for inst in insts:
        try:
            series[inst] = okx.history(inst, bars=bars_needed, full_out=full.setdefault(inst, {}))
        except Exception as e:
            print("Atlandı:", inst, e)
    events = [(ts, inst, i) for inst, s in series.items() for i, (ts, _) in enumerate(s)]
    # Piyasa anahtarı testte canlı duruma bakmaz: o anki BTC mumlarından (15 dk → saatlik) hesaplanır
    from . import engine, gates
    def _mkt():
        w = engine._win(engine.MARKET_REF, 800)
        closed = w[::-config.BPH][::-1] if w else []
        b = gates.below(closed[:-1], w[-1] if w else None)
        return (False, "") if b is None else ((True, "BTC 5 günlük ortalamanın altında") if b[0] else (False, ""))
    gates.market_state = _mkt

    results = {}
    for key in config.STRATEGIES:
        p = Portfolio(new_state(key))
        run_bars([p], list(events), series)
        sells = [t for t in p.s["trades"] if t["side"] == "SAT"]
        wins = [t for t in sells if t["pnl"] > 0]
        eq = [e[1] for e in p.s["equity"]]
        peak, mdd = eq[0] if eq else config.START_CASH, 0.0
        for v in eq:
            peak = max(peak, v)
            mdd = max(mdd, (peak - v) / peak)
        final = p.equity()
        results[key] = {
            "name": config.STRATEGIES[key]["name"],
            "final": round(final, 2),
            "pnl": round(final - config.START_CASH, 2),
            "pnl_pct": round((final / config.START_CASH - 1) * 100, 2),
            "trades": len(sells),
            "win_rate": round(len(wins) / len(sells) * 100, 1) if sells else 0,
            "max_drawdown": round(mdd * 100, 2),
            "halted": p.s["halted"],
            "equity": p.s["equity"][::6 * config.BPH],  # 6 saatlik seyreltme
        }

    # Al ve tut karşılaştırması: aynı coinlere eşit para yatırıp hiç dokunmamak
    hold = []
    for s in series.values():
        if len(s) > WARMUP:
            hold.append(s[-1][1] / s[WARMUP][1] - 1)
    out = {
        "generated": int(time.time() * 1000),
        "days": days,
        "symbols": sorted(series),
        "hold_pct": round(sum(hold) / len(hold) * 100, 2) if hold else 0,
        "results": results,
        "custom": {"ts": req.get("ts"), "strategy": req["s"].get("strategy")} if req else None,
    }
    old = _old()
    lev = old.get("lev")
    if lev:
        out["lev"] = lev  # Futures kural testinin sonucu Spot yarışı yenilenince silinmez
    if isinstance(old.get(trend.BT_KEY), dict):
        out[trend.BT_KEY] = old[trend.BT_KEY]  # trend avcısının son testi (aşağıda yenilenene kadar / özel testte aynen kalır)
    _write(out)
    if not req:
        # Trend avcısı: kayıtlı ayarlarla, iki masa için (Global mumları ayrıca indirilir, birkaç dakika sürer).
        # Spot yarışının sonucu yukarıda yazıldı; burada hata olsa da o sonuç kaybolmaz.
        try:
            out[trend.BT_KEY] = avci_test(settings._GOOD.get("s") or settings.DEFAULTS, days, series, full)
            _write(out)
        except Exception as e:
            print("Trend avcısı testi yazılamadı:", type(e).__name__, e)
    for k, r in results.items():
        print(f"{r['name']:<14} {r['pnl_pct']:>7}%  işlem {r['trades']:>3}  kazanma %{r['win_rate']}  "
              f"en büyük düşüş %{r['max_drawdown']}")
    print(f"Al-tut ortalaması: %{out['hold_pct']}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 30, "--custom" in sys.argv)
