"""Geçmiş verilerle strateji yarışı. Sonuç: docs/data/backtest.json

Kullanım:  python -m bot.backtest [gün_sayısı]
"""
import json
import os
import sys
import time

from . import config, okx, settings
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
    series = {}
    for inst in insts:
        try:
            series[inst] = okx.history(inst, bars=bars_needed)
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
    lev = _old().get("lev")
    if lev:
        out["lev"] = lev  # Futures kural testinin sonucu Spot yarışı yenilenince silinmez
    _write(out)
    for k, r in results.items():
        print(f"{r['name']:<14} {r['pnl_pct']:>7}%  işlem {r['trades']:>3}  kazanma %{r['win_rate']}  "
              f"en büyük düşüş %{r['max_drawdown']}")
    print(f"Al-tut ortalaması: %{out['hold_pct']}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 30, "--custom" in sys.argv)
