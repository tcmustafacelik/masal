"""Trend avcısı çevrimdışı testi (ağ yok, emir yok; yapay mumlar).  Çalıştır:  python3 tools/test_trend.py

Kanıtlananlar: sinyal, lot sınırları, iz süren stop / zarar sınırı, otomatik anahtar (geçmiş test artıdaysa açık),
benzetim (ücretler, piyasa anahtarı, sınırlar) ve iki masada (Spot: run.trend_buys / trend_sells, Global: gspot.decide)
bütün korumaların trend alımını da durdurduğu. Gerçek hesap sınıfı "armed=False" ile kullanılır: borsaya istek gitmez.
"""
import copy
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.pop("OKX_API_KEY", None)

from bot import backtest, config, engine, gates, gspot, haber, live as live_mod, okx, report, run, settings, trend  # noqa: E402

N_OK = [0]


def ok(cond, name):
    if not cond:
        raise AssertionError("BAŞARISIZ: " + name)
    N_OK[0] += 1
    print("  ✓", name)


def candles(n=300, brk=1.01, vol_last=30.0, slope=0.01, base=100.0):
    """Hafif yükselen n-1 mum + son mumda kırılım. (kapanışlar, hacimler)"""
    cl = [base + slope * i + (0.05 if i % 7 == 0 else 0.0) for i in range(n - 1)]
    cl.append(max(cl) * brk)
    return cl, [10.0] * (n - 1) + [vol_last]


# ---------------------------------------------------------------- 1. sinyal
print("1. Sinyal")
cl, vo = candles()
s = trend.signal(cl, vo)
ok(s and abs(s["vr"] - 3.0) < 1e-9 and s["level"] == max(cl[:-1]), "kırılım + hacim ×3 + ortalamanın üstü → sinyal")
ok(trend.signal(*candles(vol_last=19.9)) is None, "hacim 2 katın altında → sinyal yok")
ok(trend.signal(*candles(brk=0.999)) is None, "zirve aşılmadı → sinyal yok")
ok(trend.signal(*candles(brk=1.05)) is None, "tek mumda %5 fırlamış (kovalama sınırı %4) → sinyal yok")
dn = [200.0 - 0.3 * i for i in range(203)] + [110.0 + 0.1 * i for i in range(96)]  # uzun düşüş, sonra 24 saatlik toparlanma
dn.append(max(dn[-96:]) * 1.01)
ok(dn[-1] > max(dn[-97:-1]) and dn[-1] < sum(dn[-200:]) / 200 and trend.signal(dn, vo) is None,
   "24 sa zirvesi aşıldı ama 50 sa ortalamanın altında → sinyal yok")
ok(trend.signal(cl[-150:], vo[-150:]) is None and trend.signal(cl, vo[-5:]) is None and trend.signal([], []) is None,
   "veri yetersiz → sinyal yok")
ok(trend.signal(cl, [0.0] * 300) is None, "hacim verisi sıfır → sinyal yok")

# ---------------------------------------------------------------- 2. çıkış ve lot
print("2. Çıkış ve lot")
ok(trend.exit_why(100, 100, 99, 0.04, 0.10) is None, "alıştan %1 aşağıda → tut")
ok(trend.exit_why(100, 100, 96, 0.04, 0.10) == trend.WHY_TRAIL, "alıştan %4 aşağı (zirve = alış) → iz süren stop")
ok(trend.exit_why(100, 120, 116, 0.04, 0.10) is None and trend.exit_why(100, 120, 115.1, 0.04, 0.10) == trend.WHY_TRAIL,
   "zirve 120: 116 tut, 115,1 (zirvenin %4 altı) sat")
ok(trend.exit_why(100, 100, 89, 0.20, 0.10) == trend.WHY_STOP, "zarar sınırı iz süren stoptan önce gelir")
ok(trend.exit_why(100, 104, 104, 0.04, 0.10, tp=0.04) == trend.WHY_TP, "hedef kâr (yalnız verilirse)")
p = {"lots": [{"entry": 100.0}]}
ok(trend.track(p, 99) == 100 and trend.track(p, 107) == 107 and trend.track(p, 103) == 107 and p["tpk"] == 107, "zirve yalnız yukarı güncellenir")
ok(trend.lot(400) == 200, "lot = 1. kademenin yarısı")
ok(trend.lot(400, 250) == 250 and trend.lot(400, 400) == 400, "yarısı en küçük emre yetmiyorsa en küçük emir kadar")
ok(trend.lot(400, 401) == 0, "en küçük emir 1. kademeden büyükse alınmaz")
ok(trend.is_trend(trend.buy_why(2.4)) and trend.is_trend(trend.WHY_TRAIL) and not trend.is_trend("1. kademe")
   and not trend.is_trend("Trend döndü"), "sebep etiketi kademe / Trend takibi işlemlerinden ayrılır: " + trend.buy_why(2.4))
now = int(time.time() * 1000)
trs = [{"ts": now - 3600_000, "inst": "AAA-USDT", "side": "SAT", "reason": trend.WHY_TRAIL}]
ok(trend.cooling(trs, "AAA-USDT", now) and not trend.cooling(trs, "BBB-USDT", now)
   and not trend.cooling(trs, "AAA-USDT", now + 5 * 3600_000), "trend satışından sonra 4 saat aynı coine girilmez")

# ---------------------------------------------------------------- 3. otomatik anahtar
print("3. Otomatik anahtar (gate)")
good = {"n": 34, "win": 47.1, "pnl": 123.4, "pnl_pct": 1.23, "trail": 0.06, "ok_var": 2, "err": ""}
bt = {"generated": now - 86_400_000, "spot": dict(good), "gspot": dict(good, pnl_pct=-0.4, pnl=-4)}
g = trend.gate("auto", bt, "spot", now)
ok(g[0] and g[2] == {"n": 34, "win": 47.1, "pnl": 1.23} and g[3] == 0.06, "test artıda → açık; iz süren stop testten (%6): " + g[1])
g = trend.gate("auto", bt, "gspot", now)
ok(not g[0] and "ekside" in g[1], "test ekside → kapalı: " + g[1])
ok(not trend.gate("auto", None, "spot", now)[0] and not trend.gate("auto", {}, "spot", now)[0], "test sonucu yok → kapalı")
ok(not trend.gate("auto", {"generated": now, "spot": {"err": "mum verisi yok"}}, "spot", now)[0], "test hata verdi → kapalı")
g = trend.gate("auto", {"generated": now, "spot": dict(good, n=19)}, "spot", now)
ok(not g[0] and "19" in g[1], "işlem sayısı az (19 < 20) → kapalı: " + g[1])
ok(not trend.gate("auto", {"generated": now, "spot": dict(good, pnl_pct=0)}, "spot", now)[0], "net sonuç 0 → kapalı")
ok(not trend.gate("auto", {"generated": now, "spot": dict(good, ok_var=1)}, "spot", now)[0], "yalnız tek stop ayarında artı → kapalı")
ok(not trend.gate("auto", {"generated": now - 22 * 86_400_000, "spot": dict(good)}, "spot", now)[0], "test 21 günden eski → kapalı")
ok(not trend.gate("auto", {"generated": now, "spot": dict(good, pnl_pct="1.2")}, "spot", now)[0]
   and not trend.gate("auto", {"generated": now, "spot": dict(good, n=float("nan"))}, "spot", now)[0], "bozuk sayı → kapalı")
ok(not trend.gate("off", bt, "spot", now)[0] and trend.gate("on", None, "spot", now)[0] and not trend.gate("x", bt, "spot", now)[0],
   "ayar: off kapalı · on açık · tanınmayan kapalı")
ok(trend.gate("auto", {"generated": now, "spot": dict(good, trail=0.5)}, "spot", now)[3] == trend.TRAIL, "tanınmayan stop aralığı → varsayılan %4")
ok(trend.mode_of({"avci": {"on": "auto"}}) == "auto" and trend.mode_of({}) == "off" and trend.mode_of({"avci": {"on": True}}) == "off",
   "ayar okuma: eksik / metin olmayan değer → off")
ok(settings.DEFAULTS["avci"] == {"on": "auto"} and settings._merge(settings.DEFAULTS, {"avci": {"on": "off"}})["avci"]["on"] == "off",
   "ayar varsayılanı auto; off okunur")
bad = []
m = settings._merge(settings.DEFAULTS, {"avci": {"on": True}}, bad)
ok(bad == ["avci.on"] and settings._soft("avci.on"), "ayar türü bozuksa 'bozuk' sayılır (load → off), bot durmaz")

# ---------------------------------------------------------------- 4. benzetim
print("4. Benzetim (geçmiş test hesabı)")
T0 = 1_700_000_000_000


def coin(n_flat=300, up=40, down=30, vol_brk=40.0, t0=T0, start=100.0):
    """Yatay → hacimli kırılım → yükseliş → düşüş. [(ts, kapanış, en yüksek, en düşük, hacim)]"""
    cl = [start + 0.01 * i for i in range(n_flat)]
    cl.append(max(cl) * 1.01)
    for _ in range(up):
        cl.append(cl[-1] * 1.005)
    for _ in range(down):
        cl.append(cl[-1] * 0.99)
    vo = [10.0] * n_flat + [vol_brk] + [10.0] * (up + down)
    return [(t0 + 900_000 * i, c, c * 1.001, c * 0.999, v) for i, (c, v) in enumerate(zip(cl, vo))]


desk = dict(fee=0.0025, slip=0.001, base=10_000.0, lot_amt=200.0, max_pos=3, cap=4000.0, stop=0.07)
data = {"AAA-USDT": coin()}
r = trend.simulate(data, trail=0.04, **desk)
ent = data["AAA-USDT"][300][1] * 1.001
pk = data["AAA-USDT"][340][2]
got = 200.0 * (1 - 0.0025) / ent * (pk * 0.96) * (1 - 0.001) * (1 - 0.0025)
ok(r["n"] == 1 and r["trades"][0]["why"] == trend.WHY_TRAIL and abs(r["trades"][0]["pnl"] - (got - 200.0)) < 1e-6,
   f"tek kırılım: alım kapanış+kayma, satış zirvenin %4 altı, iki yönde ücret (net {r['trades'][0]['pnl']:+.2f} TL / 200 TL)")
ok(r["pnl"] > 0 and r["win"] == 100.0 and r["open"] == 0, "yükselişli kırılım kârla kapanır")
r0 = trend.simulate(data, trail=0.04, **dict(desk, fee=0.0, slip=0.0))
ok(r0["pnl"] > r["pnl"], "ücret ve kayma sonucu düşürür (ücretsiz %+.2f > ücretli %+.2f)" % (r0["pnl_pct"], r["pnl_pct"]))
fail = {"AAA-USDT": coin(up=0, down=30)}
r = trend.simulate(fail, trail=0.04, **desk)
ok(r["n"] == 1 and r["pnl"] < 0 and -200 * 0.06 < r["trades"][0]["pnl"] < 0, "sahte kırılım: zarar iz süren stopla sınırlı (%.2f TL)" % r["trades"][0]["pnl"])
gap = {"AAA-USDT": coin(up=0, down=0)}
last = gap["AAA-USDT"][-1]
gap["AAA-USDT"].append((last[0] + 900_000, last[1] * 0.80, last[1] * 0.81, last[1] * 0.79, 10.0))
r = trend.simulate(gap, trail=0.04, **desk)
ok(r["n"] == 1 and r["trades"][0]["why"] == trend.WHY_STOP and r["trades"][0]["pnl"] < -200 * 0.19,
   "boşlukla düşüş: satış stop fiyatından değil kapanıştan sayılır (iyimser değil)")
ok(trend.simulate(data, trail=0.04, market={}, btc="BTC-USDT", **desk)["n"] == 0, "piyasa verisi yok → alım yok (kapalı sayılır)")
mk_dn = {x[0]: True for x in data["AAA-USDT"]}
mk_up = {x[0]: False for x in data["AAA-USDT"]}
ok(trend.simulate(data, trail=0.04, market=mk_dn, btc="BTC-USDT", **desk)["n"] == 0
   and trend.simulate(data, trail=0.04, market=mk_up, btc="BTC-USDT", **desk)["n"] == 1, "piyasa anahtarı kapalıyken alım yok, açıkken var")
ok(trend.simulate(data, trail=0.04, banned={"AAA-USDT"}, **desk)["n"] == 0, "kara listedeki coin alınmaz")
many = {f"C{i}-USDT": coin(start=50.0 + i) for i in range(6)}
ok(trend.simulate(many, trail=0.04, **desk)["n"] == 3, "aynı anda 6 kırılım, en fazla 3 coin (max_coins)")
ok(trend.simulate(many, trail=0.04, **dict(desk, cap=300.0))["n"] == 1, "kullanım payı (cap) dolunca alınmaz")
ok(trend.simulate(many, trail=0.04, **dict(desk, base=150.0))["n"] == 0, "nakit lota yetmiyorsa alınmaz")
ok(trend.simulate(data, trail=0.04, start_ts=data["AAA-USDT"][-1][0] + 1, **desk)["n"] == 0, "test penceresinden önceki sinyal sayılmaz")
btc = [(T0 + 900_000 * i, 100.0 + (0.05 * i if i < 700 else 35.0 - 0.2 * (i - 700)), 0, 0, 1.0) for i in range(900)]
mm = trend.market_map(btc, 4)
ok(len(mm) == 900 - 480 and mm[btc[600][0]] is False and mm[btc[899][0]] is True, "piyasa anahtarı: BTC 5 günlük ortalamanın altına inince kapanır")
i = 650
ok(mm[btc[i][0]] == gates.below([btc[i - 4 * k][1] for k in range(120, 0, -1)], btc[i][1])[0], "piyasa haritası gates.below ile aynı hesap")
both = {"AAA-USDT": coin(), "BBB-USDT": coin(up=0, down=30, start=20.0)}
b = trend.backtest(both, days=30, **desk)
ok(b["err"] == "" and len(b["vars"]) == 3 and b["trail"] in trend.TRAILS and b["n"] == 2 and "trades" not in b
   and b["pnl_pct"] == max(v["pnl_pct"] for v in b["vars"]) and b["ok_var"] == sum(v["pnl_pct"] > 0 for v in b["vars"]),
   f"backtest: 3 stop aralığı denenir, en iyisi seçilir (%{b['trail'] * 100:g}; {b['ok_var']}/3 artıda)")
ok(trend.backtest({}, days=30, **desk)["err"] and trend.backtest(both, days=30, market={}, **desk)["err"], "veri / BTC yoksa err (gate kapalı kalır)")

# ---------------------------------------------------------------- 5. Spot masası (gerçek hesap sınıfı, emir gönderilmez)
print("5. Spot masası: run.trend_buys / trend_sells + bütün korumalar")
INST = "AAA-USDT"
settings.apply(copy.deepcopy(settings.DEFAULTS))
live_mod._MIN.update({INST: 0.0, "BBB-USDT": 0.0})
MKT = {"down": False}
gates.market_state = lambda: (True, "BTC 5 günlük ortalamanın altında") if MKT["down"] else (False, "")
haber.MODE = "yasak"
PX = {}
run._prices = lambda reuse=0.0: dict(PX)


def spot(cash=10_000.0, on=True, inst=INST, age_ms=30_000, **cand):
    """Taze kırılım mumuyla temiz bir Spot masası: (portföy, mum dizileri)."""
    run._AVSEEN.clear()
    run._ISELL.clear()
    haber.BANS.clear()
    config.BAN = {"spot": set(), "lev": set(), "gspot": set()}
    MKT["down"] = False
    L = engine.new_state("grid", cash=cash)
    L.update(armed=False, log=[], avci={"on": on, "why": "test", "bt": None, "trail": 0.04})
    p = live_mod.LivePortfolio(L, False)
    p.avci_trail = 0.04
    cl, vo = candles(**cand)
    t_end = int(time.time() * 1000) - age_ms
    series = {inst: [(t_end - 900_000 * (299 - i), c) for i, c in enumerate(cl)]}
    okx.VOL.clear(); okx.ASK.clear(); okx.BID.clear(); okx.SPREAD.clear(); PX.clear()
    okx.VOL[inst] = vo
    okx.ASK[inst], okx.BID[inst], okx.SPREAD[inst], PX[inst] = cl[-1] * 1.002, cl[-1] * 1.001, 0.001, cl[-1]
    return p, series


def bought(p):
    return [t for t in p.s["trades"] if t["side"] == "AL"]


p, ser = spot()
lot1 = p._lot(0)
run.trend_buys(p, ser)
t = bought(p)
pos = p.s["positions"].get(INST) or {}
ok(len(t) == 1 and trend.is_trend(t[0]["reason"]) and abs(t[0]["amount"] - lot1 / 2) < 0.01,
   f"kırılım → alım, tutar 1. kademenin yarısı ({t[0]['amount']} / {lot1:g} TL) · sebep: {t[0]['reason']}")
ok(pos.get("trend") is True and len(pos["lots"]) == 1 and pos["tpk"] == pos["lots"][0]["entry"], "pozisyon 'trend' işaretli, zirve = alış")
ok(abs(p.s["cash"] - (10_000 - lot1 / 2)) < 0.01, "tutar masanın nakdinden düşer (aynı bütçe)")
run.trend_buys(p, ser)
ok(len(bought(p)) == 1, "aynı mumda ikinci kez alınmaz / eldeki coin yeniden alınmaz")
w = engine.watch(p, ser)
ok(not any(x["i"] == INST for x in w["items"]), "kademe izleme listesinde yok → anlık / elle ek kademe alınmaz")
e0 = pos["lots"][0]["entry"]
p.on_bar(ser[INST][-1][0] + 900_000, INST, [c for _, c in ser[INST][-299:]] + [e0 * 0.975])
ok(len(p.s["positions"][INST]["lots"]) == 1 and len(bought(p)) == 1, "mum kapanışında %2,5 düşüş: ek kademe yok, kademe kuralı uygulanmaz")
run.instant_sells(p)
ok(INST in p.s["positions"], "kademe kârı / toplu kâr kontrolü trend coinine dokunmaz")
okx.BID[INST] = e0 * 1.10
run.trend_sells(p)
ok(INST in p.s["positions"] and abs(p.s["positions"][INST]["tpk"] - e0 * 1.10) < 1e-9, "fiyat %10 yükseldi: satılmaz, zirve güncellenir")
okx.BID[INST] = e0 * 1.10 * 0.97
run.trend_sells(p)
ok(INST in p.s["positions"], "zirveden %3 geri: tut")
okx.BID[INST] = e0 * 1.10 * 0.959
run.trend_sells(p)
sl = [t for t in p.s["trades"] if t["side"] == "SAT"]
ok(INST not in p.s["positions"] and len(sl) == 1 and sl[0]["reason"].startswith(trend.WHY_TRAIL) and sl[0]["pnl"] > 0,
   f"zirveden %4,1 geri → satış: {sl[0]['reason']} · sonuç {sl[0]['pnl']:+.2f} TL")
p._lot(0)
run._AVSEEN.clear()
run.trend_buys(p, ser)
ok(len(bought(p)) == 1, "trend satışından sonra 4 saat aynı coine girilmez")

p, ser = spot()
run.trend_buys(p, ser)
e0 = p.s["positions"][INST]["lots"][0]["entry"]
okx.BID[INST] = e0 * 0.925
p.avci_trail = 0.20  # iz süren stop çok geniş olsa bile masanın zarar sınırı (%7) geçerli
run.trend_sells(p)
sl = [t for t in p.s["trades"] if t["side"] == "SAT"]
ok(len(sl) == 1 and sl[0]["reason"].startswith(trend.WHY_STOP), "masanın coin başı zarar sınırı (%7) trend coininde de geçerli: " + sl[0]["reason"])
p, ser = spot()
run.trend_buys(p, ser)
p.s["avci"]["on"], p.s["paused"], p.s["halted"] = False, True, True
okx.BID[INST] = p.s["positions"][INST]["lots"][0]["entry"] * 0.95
run.trend_sells(p)
ok(INST not in p.s["positions"], "alım kapalı / bot durmuş / frende olsa da çıkış çalışır")
p, ser = spot()
run.trend_buys(p, ser)
p.s["last_prices"][INST] = 1.0
p.risk["kill_switch"] = 10_000.0
p.end_bar(int(time.time() * 1000))
ok(p.s["halted"] and not p.s["positions"] and p.s["trades"][-1]["reason"].startswith("Acil fren"), "acil fren trend coinini de satar, bot durur")


def blocked(name, prep, **kw):
    p, ser = spot(**kw)
    prep(p, ser)
    n0 = len(bought(p))
    run.trend_buys(p, ser)
    ok(len(bought(p)) == n0 and not any(q.get("trend") and i == INST for i, q in p.s["positions"].items() if n0 == 0),
       "ENGEL: " + name)
    return p


blocked("otomatik anahtar kapalı (geçmiş test artıda değil)", lambda p, s: None, on=False)
blocked("acil fren (halted)", lambda p, s: p.s.update(halted=True))
blocked("günlük zarar sınırı (blocked_today)", lambda p, s: p.s.update(blocked_today=True))
blocked("bot durduruldu (paused)", lambda p, s: p.s.update(paused=True))
blocked("strateji değişikliği bekliyor (key_wait)", lambda p, s: p.s.update(key_wait="dip"))
blocked("coin sayısı dolu (max_coins)", lambda p, s: p.s["positions"].update(
    {f"X{i}-USDT": {"lots": [{"qty": 1, "entry": 10, "cost": 10, "ts": 1}], "peak": 10, "bars": 0} for i in range(p.cfg["max_coins"])}))
blocked("kullanım payı dolu (_room)", lambda p, s: p.s["positions"].update(
    {"X0-USDT": {"lots": [{"qty": 1, "entry": 10, "cost": p.cfg["max_use"] * 10_000 - 100, "ts": 1}], "peak": 10, "bars": 0}}))
blocked("nakit yok", lambda p, s: None, cash=150.0)
blocked("kara liste", lambda p, s: config.BAN["spot"].add("AAA"))
blocked("haber yasağı", lambda p, s: haber.BANS.update({"AAA": (time.time() * 1000 + 3600_000, "kötü haber", "test")}))
blocked("piyasa anahtarı kapalı (BTC ortalamanın altında)", lambda p, s: MKT.update(down=True))
blocked("eşitleme bekleniyor (eldeki coinde eksik kayıt)", lambda p, s: (p.s["positions"].update(
    {"X0-USDT": {"lots": [{"qty": 1, "entry": 10, "cost": 10, "ts": 1}], "peak": 10, "bars": 0}}), p.s.update(missing={"X0-USDT": 1})))
blocked("borsanın işleme kapattığı coin (blocked)", lambda p, s: p.s.update(blocked={INST: 1}))
blocked("alış-satış farkı yüksek (Bekçi)", lambda p, s: okx.SPREAD.update({INST: 0.02}))
blocked("fiyat sinyalden %1'den fazla kaçmış", lambda p, s: okx.ASK.update({INST: s[INST][-1][1] * 1.02}))
blocked("fiyat kırılım seviyesinin altına dönmüş", lambda p, s: okx.ASK.update({INST: s[INST][-1][1] * 0.98}))
blocked("mum eski (5 dakikadan önce kapanmış)", lambda p, s: None, age_ms=400_000)
blocked("hacim listesi mumlarla hizalı değil", lambda p, s: okx.VOL.update({INST: okx.VOL[INST][:-1]}))
blocked("sinyal yok (hacimsiz kırılım)", lambda p, s: None, vol_last=12.0)
blocked("düşen bıçak süzgeci (48 sa ortalama düşüyor)", lambda p, s: p.cfg.update(coin_filter=-0.5))
blocked("borsanın en küçük emri 1. kademeden büyük", lambda p, s: live_mod._MIN.update({INST: 1e9}))
live_mod._MIN[INST] = 0.0
blocked("Kademeli dışındaki stratejide çalışmaz", lambda p, s: p.s.update(key="dip"))
p, ser = spot()
live_mod._MIN[INST] = 300.0 / ser[INST][-1][1] / 1.03 / 1.002
run.trend_buys(p, ser)
t = bought(p)
ok(len(t) == 1 and lot1 / 2 < t[0]["amount"] <= lot1, f"yarım lot borsanın alt sınırına yetmiyorsa alt sınır kadar, 1. kademeyi aşmadan ({t[0]['amount']} TL)")
live_mod._MIN[INST] = 0.0
p, ser = spot()
p.s["lot_k"] = 0.5
run.trend_buys(p, ser)
ok(abs(bought(p)[0]["amount"] - lot1 / 4) < 0.01, "yarım lot gününde (lot_k 0,5) trend lotu da yarıya iner")
p, ser = spot()
p.cfg["vol_k"] = 2  # kademe alımında "hacim patlaması" süzgeci; trend kırılımında hacim aranan şeydir
ok(not p._entry_ok([c for _, c in ser[INST]], ser[INST][-1][1], False, INST) and p._entry_ok([c for _, c in ser[INST]], ser[INST][-1][1], False, INST, spike=False),
   "hacim patlaması süzgeci kademe alımını durdurur, trend alımında atlanır (bilinçli tek fark)")

# gerçek hesap sınıfının kendi alımı: kademe pozisyonu işaretlenmez
p, ser = spot()
p._buy(1, "BBB-USDT", 10.0, 400.0, "1. kademe")
ok("trend" not in p.s["positions"]["BBB-USDT"], "kademe alımı trend olarak işaretlenmez")
p._buy(2, "BBB-USDT", 9.0, 200.0, trend.buy_why(2.0))
ok("trend" not in p.s["positions"]["BBB-USDT"] and len(p.s["positions"]["BBB-USDT"]["lots"]) == 2, "var olan kademeli pozisyon sonradan trend'e dönmez")

# Gerçek emir yolu (armed=True) sahte borsayla: emir fonksiyonları masanın kendi fonksiyonları, yeni emir yolu yok
class FakeApi:
    def __init__(self, px):
        self.px, self.calls, self.bal = px, [], {"USDT": 1e6}

    def available(self, ccy):
        return self.bal.get(ccy, 0.0)

    def instrument(self, inst):
        return 0.0001, 0.001, 0.0001

    def market(self, inst, side, sz, quote=False):
        self.calls.append(("market", side, sz, quote))
        base = inst.split("-")[0]
        if side == "buy":
            f = float(sz) / self.px
            self.bal[base] = self.bal.get(base, 0.0) + f * 0.999
            return {"ordId": "o1", "state": "filled", "accFillSz": str(f), "avgPx": str(self.px), "fee": str(-f * 0.001), "feeCcy": base}
        f = float(sz)
        return {"ordId": "o2", "state": "filled", "accFillSz": str(f), "avgPx": str(self.px), "fee": str(-f * self.px * 0.001), "feeCcy": "USDT"}

    def protect(self, inst, qty, tp=None, sl=None):
        self.calls.append(("protect", tp, sl))
        return "algo1"

    def cancel_algos(self, items):
        self.calls.append(("cancel", items))


okx.tl_factor = lambda inst: 1.0
live_mod.time.sleep = lambda s: None
p, ser = spot()
p.armed, p.api = True, FakeApi(okx.ASK[INST])
run.trend_buys(p, ser)
pos = p.s["positions"].get(INST) or {}
calls = p.api.calls
ok([x[0] for x in calls] == ["market", "protect"] and calls[0][1:] == ("buy", "200.00", True),
   "gerçek emir yolu: tek piyasa alımı (200,00, tutar cinsinden) + borsa koruması; başka emir yok")
e0 = pos["lots"][0]["entry"]
ok(pos.get("trend") is True and pos["lots"][0].get("algo") == "algo1" and calls[1][1] is None and abs(calls[1][2] - e0 * (1 - p.cfg["stop"])) < 1e-9,
   "borsada yalnız zarar durdur, masanın sınırında (%7); kâr al emri yok")
ok(p.s["trades"][-1]["reason"] == trend.buy_why(3.0) and p.s["trades"][-1].get("real") is True, "işlem kaydı trend sebebiyle")
p.api.px = okx.BID[INST] = e0 * 1.06
run.trend_sells(p)
ok(len(calls) == 2, "yükselirken emir yok")
p.api.px = okx.BID[INST] = e0 * 1.06 * 0.95
run.trend_sells(p)
sl = p.s["trades"][-1]
ok([x[0] for x in calls[2:]] == ["cancel", "market"] and calls[3][1] == "sell" and INST not in p.s["positions"]
   and sl["side"] == "SAT" and sl["reason"] == trend.WHY_TRAIL, "iz süren stop: önce borsadaki koruma iptal, sonra tek piyasa satışı; kayıt: " + sl["reason"])
p, ser = spot()
p.armed, p.api = True, FakeApi(okx.ASK[INST])
p.s["unsure"] = [{"inst": INST, "side": "buy", "cl": "x", "ts": 1}]
run.trend_buys(p, ser)
ok(p.api.calls == [], "bu coinde sonucu doğrulanmamış emir varken trend emri verilmez")
p, ser = spot()
p.armed, p.api = True, FakeApi(okx.ASK[INST])
run.trend_buys(p, ser)
p.s["unsure"] = [{"inst": INST, "side": "sell", "cl": "x", "ts": 1}]
okx.BID[INST] = 1.0
n = len(p.api.calls)
run.trend_sells(p)
ok(len(p.api.calls) == n, "doğrulanmamış emir varken trend satışı da beklemede kalır (çift emir yok)")

# trend_gate: backtest.json'dan okur, günlüğe bir kez yazar
tmp = tempfile.mkdtemp()
btp = os.path.join(tmp, "backtest.json")
trend.BT_PATH = btp
L = engine.new_state("grid", cash=1000.0)
on = run.trend_gate(L, {"avci": {"on": "auto"}})
ok(on is False and L["avci"]["on"] is False and "henüz yok" in L["avci"]["why"] and len(L["log"]) == 1 and "Trend avcısı kapalı" in L["log"][0][1],
   "test dosyası yok → kapalı, günlüğe not: " + L["log"][0][1])
run.trend_gate(L, {"avci": {"on": "auto"}})
ok(len(L["log"]) == 1, "aynı sebep her turda yeniden yazılmaz (tek not)")
with open(btp, "w", encoding="utf-8") as f:
    json.dump({"avci": {"generated": int(time.time() * 1000), "spot": good, "gspot": dict(good, pnl_pct=-1)}}, f)
on = run.trend_gate(L, {"avci": {"on": "auto"}})
ok(on is True and L["avci"]["bt"] == {"n": 34, "win": 47.1, "pnl": 1.23} and L["avci"]["trail"] == 0.06 and len(L["log"]) == 2,
   "test artıda → açık: " + L["log"][-1][1])
ok(run.trend_gate(L, {"avci": {"on": "off"}}) is False and "Ayarlardan kapalı" in L["log"][-1][1], "ayardan kapatılınca kapalı")
L["key"] = "dip"
ok(run.trend_gate(L, {"avci": {"on": "auto"}}) is False, "Kademeli dışı stratejide kapalı")
pub = trend.public(L["avci"], {"A": {"trend": True}, "B": {}})
ok(set(pub) == {"on", "why", "bt", "pos", "trail"} and pub["pos"] == 1 and pub["on"] is False, "özet alanı: " + json.dumps(pub, ensure_ascii=False))
ok(trend.public(None, {}) == {"on": False, "why": "Henüz denetlenmedi", "bt": None, "pos": 0, "trail": 4.0}, "özet: kayıt yokken güvenli varsayılan")

# ---------------------------------------------------------------- 6. Global spot masası
print("6. Global spot masası: gspot.decide + bütün korumalar")
GI = "AAA-USDT"


def gdesk(cash=1000.0, age_ms=30_000, **cand):
    gspot._AVSEEN.clear()
    haber.BANS.clear()
    config.BAN = {"spot": set(), "lev": set(), "gspot": set()}
    config.CROSS_OK = True
    MKT["down"] = False
    G = gspot.new_state(cash)
    c = gspot.cfg_of({"gspot": dict(settings.DEFAULTS["gspot"], real=True, on=True)})
    c["avci_on"], c["avci_trail"] = True, 0.04
    cl, vo = candles(**cand)
    t_last = int(time.time() * 1000) - age_ms - 900_000  # son mumun başlangıcı
    rows = [(t_last - 900_000 * (299 - i), x, v) for i, (x, v) in enumerate(zip(cl, vo))]
    snap = {"ts": 1, "bid": {GI: cl[-1] * 1.001}, "ask": {GI: cl[-1] * 1.002}, "uni": [GI], "c": {GI: rows}, "err": ""}
    return G, c, snap


def gbuys(G, c, snap, can=True, avoid=()):
    return [a for a in gspot.decide(G, c, snap, G["start"], can, int(time.time() * 1000), avoid) if a[0] == "buy"]


G, c, snap = gdesk()
first = gspot.lot_size(c, G["start"], 0, 1.0)
a = gbuys(G, c, snap)
ok(len(a) == 1 and a[0][1] == GI and trend.is_trend(a[0][3]) and abs(a[0][2] - first / 2) < 0.01,
   f"kırılım → alım kararı, tutar 1. kademenin yarısı (${a[0][2]} / ${first:g}) · {a[0][3]}")
ok(gbuys(G, c, snap) == [], "aynı mum için ikinci karar yok")
gspot._book_buy(G, GI, a[0][2] / a[0][4], a[0][2], a[0][4], a[0][3], int(time.time() * 1000))
pos = G["positions"][GI]
ok(pos.get("trend") is True and pos["tpk"] == pos["lots"][0]["entry"] and trend.is_trend(G["trades"][-1]["reason"]), "kayıtta 'trend' işaretli")
ok(gspot._target(c, snap["c"][GI], pos) is None and gspot.watch(G, c, snap) == [], "ek kademe hedefi yok (otomatik / elle ek alım yapılmaz)")
e0 = pos["lots"][0]["entry"]
gw = gspot._guard_want(c, pos)
ok(abs(gw[1] - e0 * (1 - c["stop"]) * (1 - gspot.GUARD_GAP)) < 1e-9, "borsadaki stop masanın zarar sınırında kalır (değişmedi)")
snap["bid"][GI] = e0 * 0.97
ok(gspot.decide(G, c, snap, G["start"], False, int(time.time() * 1000)) == [], "alıştan %3 aşağı: tut (kademe olsa ek alım olurdu; trend'de yok)")
snap["bid"][GI] = e0 * 1.08
ok(gspot.decide(G, c, snap, G["start"], False, int(time.time() * 1000)) == [] and abs(pos["tpk"] - e0 * 1.08) < 1e-9,
   "%8 yukarı: kademe kârıyla (%1,8-3,5) satılmaz, zirve güncellenir")
snap["bid"][GI] = e0 * 1.08 * 0.955
acts = gspot.decide(G, c, snap, G["start"], False, int(time.time() * 1000))
ok(len(acts) == 1 and acts[0][0] == "sell" and acts[0][3] == trend.WHY_TRAIL and acts[0][2] == pos["lots"],
   "zirveden %4,5 geri → satış kararı (alım kapalıyken de): " + acts[0][3])
snap["bid"][GI] = e0 * 0.89
c["avci_trail"] = 0.5
acts = gspot.decide(G, c, snap, G["start"], False, int(time.time() * 1000))
ok(acts[0][3] == trend.WHY_STOP, "masanın zarar sınırı (%10) trend coininde de geçerli")
gspot._book_sell(G, GI, list(pos["lots"]), 4.0, e0 * 0.89, acts[0][3], int(time.time() * 1000))
G2, c2, snap2 = gdesk()
G2["trades"] = G["trades"]
ok(gbuys(G2, c2, snap2) == [], "trend satışından sonra 4 saat aynı coine girilmez")


def gblocked(name, prep, can=True, avoid=(), **kw):
    G, c, snap = gdesk(**kw)
    prep(G, c, snap)
    ok(not [a for a in gbuys(G, c, snap, can, avoid) if trend.is_trend(a[3])], "ENGEL: " + name)


gblocked("otomatik anahtar kapalı", lambda G, c, s: c.update(avci_on=False))
gblocked("masa kapalı / zarar sınırı doldu (halt) / bot beklemede → can_buy False", lambda G, c, s: None, can=False)
gblocked("coin sayısı dolu", lambda G, c, s: G["positions"].update(
    {f"X{i}-USDT": {"lots": [{"qty": 1, "entry": 1, "cost": 1, "ts": i}], "ts": 1} for i in range(c["max_coins"])}))
gblocked("kullanım payı dolu", lambda G, c, s: G["positions"].update(
    {"X0-USDT": {"lots": [{"qty": 1, "entry": 1, "cost": c["use"] * 1000 - 10, "ts": 1}], "ts": 1}}))
gblocked("nakit yok", lambda G, c, s: G.update(cash=10.0))
gblocked("kara liste", lambda G, c, s: config.BAN["gspot"].add("AAA"))
gblocked("haber yasağı", lambda G, c, s: haber.BANS.update({"AAA": (time.time() * 1000 + 3600_000, "kötü haber", "test")}))
gblocked("piyasa anahtarı kapalı (kademe alır, trend almaz)", lambda G, c, s: MKT.update(down=True))
gblocked("futures masası bu coinde KISA", lambda G, c, s: None, avoid={GI})
gblocked("bu coinde bekleyen emir var", lambda G, c, s: G["pending"].update({GI: {"ts": 1, "act": "buy", "job": {}}}))
gblocked("başarısız emir sonrası bekleme (cool)", lambda G, c, s: G.update(cool={GI: time.time() * 1000 + 60_000}))
gblocked("eşitleme bekleniyor (short_ts)", lambda G, c, s: G.update(short_ts=1))
gblocked("eldeki (kademeli) coin", lambda G, c, s: G["positions"].update(
    {GI: {"lots": [{"qty": 1, "entry": s["ask"][GI], "cost": 100.0, "ts": 1}], "ts": 1}}))
gblocked("alış-satış farkı yüksek", lambda G, c, s: s["bid"].update({GI: s["ask"][GI] * 0.99}))
gblocked("fiyat sinyalden %1'den fazla kaçmış", lambda G, c, s: s["ask"].update({GI: s["c"][GI][-1][1] * 1.02}))
gblocked("mum eski", lambda G, c, s: None, age_ms=400_000)
gblocked("sinyal yok (hacimsiz)", lambda G, c, s: None, vol_last=12.0)
gblocked("izleme listesinde olmayan coin", lambda G, c, s: s.update(uni=[]))
gblocked("yarım lot günü + lot en küçük emrin altında", lambda G, c, s: G.update(lot_k=0.5, start=60.0, cash=60.0))
G, c, snap = gdesk(cash=60.0)
a = gbuys(G, c, snap)
ok(len(a) == 1 and a[0][2] == gspot.MIN_ORDER == gspot.lot_size(c, 60.0, 0, 1.0) * (5 / 6),
   f"küçük bütçe (60 USDT): yarım lot 3 USDT en küçük emrin altında → 5 USDT (1. kademe 6 USDT'yi aşmaz)")
G, c, snap = gdesk(cash=40.0)
a = gbuys(G, c, snap)
ok(len(a) == 1 and a[0][2] == gspot.lot_size(c, 40.0, 0, 1.0) == gspot.MIN_ORDER, "çok küçük bütçe (40 USDT): lot en küçük emir = 1. kademe; onu aşmaz")
G, c, snap = gdesk(cash=4.0)
ok(gbuys(G, c, snap) == [], "bütçe en küçük emre yetmiyorsa alım yok")
G, c, snap = gdesk()
G["avci"] = {"on": True, "why": "Test artıda", "bt": {"n": 30, "win": 50.0, "pnl": 2.0}, "trail": 0.04}
pub = gspot.public(G)
ok(pub["trend"] == {"on": True, "why": "Test artıda", "bt": {"n": 30, "win": 50.0, "pnl": 2.0}, "pos": 0, "trail": 4.0},
   "gspotr özeti: trend = " + json.dumps(pub["trend"], ensure_ascii=False))
P = gspot.new_state(0.0)
P["scan"] = True
ok(gspot.public(P)["trend"] is None, "tarama kaydında (herkese açık 'gspot') trend alanı boş")

# ---------------------------------------------------------------- 7. bot.backtest: avci bölümü
print("7. bot.backtest.avci_test (yapay mumlarla, ağ yok)")
settings.apply(copy.deepcopy(settings.DEFAULTS))
S = copy.deepcopy(settings.DEFAULTS)
ref = engine.MARKET_REF
rows_tr = {"AAA-USDT": coin(n_flat=600), "BBB-USDT": coin(n_flat=600, up=0, start=20.0),
           ref: [(T0 + 900_000 * i, 50_000.0 + 5 * i, 50_010.0 + 5 * i, 49_990.0 + 5 * i, 1.0) for i in range(671)]}
series = {i: [(r[0], r[1]) for r in rows] for i, rows in rows_tr.items()}
full = {i: {r[0]: (r[2], r[3], r[4]) for r in rows} for i, rows in rows_tr.items()}
gl = {i.replace(ref.split("-")[1], "USDT") if i == ref else i: rows for i, rows in rows_tr.items()}
gl["BTC-USDT"] = gl.pop(ref) if ref in gl and ref != "BTC-USDT" else gl["BTC-USDT"]
res = backtest.avci_test(S, 30, series, full, global_data=gl)
ok(set(res) == {"generated", "days", "p", "spot", "gspot"} and res["spot"]["err"] == "" and res["gspot"]["err"] == ""
   and res["spot"]["n"] == 2 and res["gspot"]["n"] == 2, "iki masa için sonuç (işlem, kazanma, net) yazılır")
ok(res["spot"]["pnl_pct"] != res["gspot"]["pnl_pct"], "her masa kendi ücreti ve lotuyla hesaplanır (Spot %s%% · Global %s%%)" % (res["spot"]["pnl_pct"], res["gspot"]["pnl_pct"]))
with open(btp, "w", encoding="utf-8") as f:
    json.dump({"generated": 1, "results": {}, "avci": res}, f)
g1, g2 = trend.gate("auto", trend.bt_read(btp), "spot"), trend.gate("auto", trend.bt_read(btp), "gspot")
ok(not g1[0] and "yalnız 2 işlem" in g1[1] and not g2[0], "yazılan sonuç gate tarafından okunur (2 işlem < 20 → kapalı): " + g1[1])
res2 = backtest.avci_test(S, 30, series, {}, global_data={})
ok(res2["spot"]["err"] and res2["gspot"]["err"], "mum yoksa iki masa da err (alım kapalı kalır): " + res2["spot"]["err"])


def fake_get(path):
    if "instruments" in path:
        return [{"instId": "AAA-USDT", "quoteCcy": "USDT", "state": "live", "instCategory": "1"},
                {"instId": "BTC-USDT", "quoteCcy": "USDT", "state": "live", "instCategory": "1"},
                {"instId": "USDC-USDT", "quoteCcy": "USDT", "state": "live", "instCategory": "1"}]
    if "tickers" in path:
        return [{"instId": "AAA-USDT", "bidPx": "1", "askPx": "1.001", "volCcy24h": "5"},
                {"instId": "USDC-USDT", "bidPx": "1", "askPx": "1", "volCcy24h": "99"},
                {"instId": "ZZZ-USDT", "bidPx": "1", "askPx": "1.5", "volCcy24h": "9"}]
    after = int(path.split("after=")[1]) if "after=" in path else 10_000 * 900_000
    return [[str(after - 900_000 * (k + 1)), "1", "1.2", "0.8", "1.1", "7", "8", "9", "1"] for k in range(100)] if after > 9_000 * 900_000 else []


gd = backtest._global_data(1, 30, get=fake_get, pause=0)
ok(set(gd) == {"AAA-USDT", "BTC-USDT"} and len(gd["AAA-USDT"]) == 96 + gspot.WARM and gd["AAA-USDT"][0][0] < gd["AAA-USDT"][-1][0]
   and gd["AAA-USDT"][-1][1:] == (1.1, 1.2, 0.8, 8.0), "Global mum indirme: süzgeç (sabit coin / geniş fark dışarıda), BTC eklenir, eskiden yeniye")
fo = {}
okx._get = lambda path, params=None, **kw: ([] if params.get("after") else [["900000", "1", "3", "0.5", "2", "7", "8", "9", "1"]])
okx.tl_factor = lambda inst: 1.0
h = okx.history("AAA-USDT", bars=5, full_out=fo)
ok(h == [(900000 + okx.BAR_MS, 2.0)] and fo == {900000 + okx.BAR_MS: (3.0, 0.5, 7.0)}, "okx.history: dönen liste aynı, full_out'a (en yüksek, en düşük, hacim)")

print(f"\nTAMAM: {N_OK[0]} kontrol geçti")
