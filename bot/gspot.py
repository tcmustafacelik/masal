"""Global spot masası: OKX Global'de USDT paritelerinde kademeli (grid) alım-satım.

İki kayıt vardır:
  gspot   yalnız tarama: alım adaylarını çıkarır (sanal işlem yok, herkese açık özette)
  gspotr  GERÇEK masa: kararlar OKX Global işlem hesabında gerçek emirle (kayıt şifreli saklanır)

Kurallar OKX TR spot botunun kademeli stratejisiyle aynıdır, ayarları ayrıdır (tutarlar $):
  1. kademe  fiyat son N saatin ortalamasının %step altına inince
  sonraki   son kademenin %step (3. kademeden sonra %step3) altına inince; tutarı 1. kademenin lot2/lot3 yüzdesi
  satış     her kademe kendi alışının %lot_tp üstünde satılır; ortalamanın %stop altında hepsi satılır
  süzgeç    48 saatlik ortalama hızla düşüyorsa yeni coin alınmaz; son mumun hacmi 24 saatlik ortalamanın
            k katını aşıyorsa (panik satışı) alım ertelenir
Çıkışlar bot tarafından izlenir (2-3 sn'de bir, alış/satış tahtası fiyatıyla); borsaya ayrıca emir konmaz.
Gerçek emirler arka plandaki tek bir iş parçacığında verilir (tur beklemez); her emir kendi kimliğiyle (clOrdId)
verilir, yanıt kaybolursa bu kimlikle borsada aranır, iki kez verilmez. Yalnız nakit (tdMode=cash) işlem yapılır.
Gerçek masa kapatılınca yeni alım yapmaz, eldeki kademeleri kurallarıyla satmaya devam eder.
"""
import math
import os
import queue
import re
import threading
import time

from . import alkac, config, gates, httpcache, okx, port, trend
from .engine import sma

BASE = "https://www.okx.com"
DEFAULT = {
    "on": True,
    "real": False,
    "budget": 50.0,         # gerçek masanın kullanacağı en fazla para ($, Global işlem hesabındaki USDT'den)
    "max_loss": 15.0,       # gerçek masada toplam zarar buna ulaşınca yeni alım durur ($)
    "lot_pct": 10.0,        # 1. kademe: kasanın yüzdesi
    "lot2_pct": 45.0,       # 2. kademe: 1. kademenin yüzdesi
    "lot3_pct": 77.0,       # 3. ve sonraki kademeler: 1. kademenin yüzdesi
    "step_pct": 3.3,
    "step3_pct": 6.6,
    "lot_tp_pct": 3.5,
    "stop_pct": 10.0,       # geçmiş testte %50 düşen coini çok uzun tutuyordu; %10 iki dönemde de en iyisi
    "max_lots": 5,
    "max_coins": 5,
    "use_pct": 85.0,        # coinlere yatırılan toplam para kasanın bu yüzdesini aşmaz
    "sma_hours": 72,
    "trend_filter_pct": 5.0,
    "vol_filter": 4.0,
    "coins": 30,            # en yüksek hacimli kaç coin izlenir
    "instant": True,        # anlık alım: fiyat alım seviyesine değdiği an alır; kapalıysa 15 dk mum kapanışı beklenir
}
FEE = 0.001                 # OKX Global spot alıcı (taker) ücreti
SLIP = 0.0005
MIN_ORDER = 5.0             # $: bundan küçük kademe alınmaz
BPH = 4                     # saatte 4 mum (15 dk)
WARM = 60 * BPH             # 60 saatlik veri birikmeden alım yapılmaz
EVERY = 0.8                 # fiyat okuma aralığı (sn): her turda (1 sn) taze fiyat; tek herkese açık istek
# SOL: Simya aktarımı (Global ↔ Simya) Global'de SOL alıp satar; Global spot SOL tutmaz (aynı coine iki iş dokunmasın)
STABLE = {"SOL", "USDT", "USDC", "DAI", "FDUSD", "TUSD", "PYUSD", "USDG", "RLUSD", "USDE", "EURT", "EUR", "XAUT", "PAXG",
          "BUSD", "USDP", "USD1", "USDQ", "SUSDE", "WBTC", "STETH", "WETH", "WSTETH", "CBBTC"}

_LOCK = threading.Lock()
_SNAP = {"ts": 0, "bid": {}, "ask": {}, "last": {}, "vol": {}, "c": {}, "v": {}, "uni": [], "err": "", "bar": 0}
_TH = {"t": None, "last": 0.0, "uni_t": 0.0}
_INST = {}                  # instId -> (lotSz, minSz)
_TICK = {}                  # instId -> tickSz (borsa stopunun tetik fiyatı bu adıma yuvarlanır)
GUARD_CL = "mgs"            # botun Global spotta koyduğu borsa stoplarının kimlik öneki (algoClOrdId)
GUARD_GAP = 0.01            # 13: borsa stopu botun zarar sınırının %1 altında; bot çalışırken satışı bot yapar,
                            # bot kapalıyken (yeniden başlama, kesinti) coin borsadaki stopla korunur
_GPLACED = set()            # konan ama sonucu henüz kayda geçmemiş borsa stoplarının kimlikleri (eşleştirme sahipsiz saymaz)
_GLIVE = {}                 # instId -> işçinin bu oturumda en son koyduğu stop (satış, ana turun kaydı eskiyse de onu kaldırır)


# ---------- piyasa verisi (herkese açık, anahtar gerekmez) ----------
def _get(path, timeout=10):
    d = httpcache.get_json(BASE + path, timeout=timeout, headers={"User-Agent": "masal/1.0"})
    if d.get("code") != "0":
        raise RuntimeError(d.get("msg"))
    return d["data"]


def _bar_ts(now=None):
    now = now or time.time()
    return int(now // 900 * 900 * 1000)


def _fetch(held, n_coins):
    """Tek istek: bütün spot fiyatları. Yeni 15 dk'lık mum kapanınca (ya da hiç yoksa) izlenen coinlerin mumları."""
    try:
        rows = _get("/api/v5/market/tickers?instType=SPOT")
        bid, ask, last, vol = {}, {}, {}, {}
        for t in rows:
            i = t["instId"]
            if not i.endswith("-USDT"):
                continue
            try:
                b, a, la = float(t.get("bidPx") or 0), float(t.get("askPx") or 0), float(t.get("last") or 0)
                v = float(t.get("volCcy24h") or 0)
            except ValueError:
                continue
            if la > 0:
                bid[i], ask[i], last[i], vol[i] = b or la, a or la, la, v
        now = time.time()
        uni = _SNAP["uni"]
        if not uni or now - _TH["uni_t"] > 3600:
            if not _INST:
                for x in _get("/api/v5/public/instruments?instType=SPOT"):
                    # yalnız kripto (instCategory 1; hisse senedi tokenleri hariç), normal işlem kuralı
                    if (x.get("quoteCcy") == "USDT" and x.get("state") == "live" and str(x.get("instCategory") or "1") == "1"
                            and x.get("ruleType", "normal") == "normal"):
                        _INST[x["instId"]] = (float(x.get("lotSz") or 0), float(x.get("minSz") or 0))
                        _TICK[x["instId"]] = float(x.get("tickSz") or 0)
            cand = []
            for i, v in vol.items():
                base = i.split("-")[0]
                if base in STABLE or i not in _INST or base.endswith(("3L", "3S", "UP", "DOWN")):
                    continue
                if ask[i] <= 0 or bid[i] <= 0 or (ask[i] - bid[i]) / ask[i] > 0.003:
                    continue  # alış-satış farkı %0,3'ten büyükse alınmaz
                cand.append((v, i))
            uni = [i for _, i in sorted(cand, reverse=True)[:max(5, min(60, int(n_coins)))]]
            _TH["uni_t"] = now
        with _LOCK:
            _SNAP.update(bid=bid, ask=ask, last=last, vol=vol, uni=uni, ts=int(now * 1000))
        want = list(dict.fromkeys(list(uni) + list(held)))
        bar = _bar_ts(now - 3)  # mum kapandıktan 3 sn sonra
        need = [i for i in want if (_SNAP["c"].get(i) or [[0]])[-1][0] < bar - 900_000]
        if need:
            from concurrent.futures import ThreadPoolExecutor
            out, errs = {}, []

            def one(i):
                try:
                    have = _SNAP["c"].get(i)
                    lim = 300 if not have or len(have) < WARM else 10
                    r = _get(f"/api/v5/market/candles?instId={i}&bar=15m&limit={lim}")
                    r = [x for x in r if x[8] == "1"]  # yalnız kapanmış mumlar
                    out[i] = [(int(x[0]), float(x[4]), float(x[6]), float(x[2])) for x in reversed(r)]  # (ts, kapanış, hacim, en yüksek)
                except Exception as e:
                    errs.append(f"{i}: {e}")
            with ThreadPoolExecutor(6) as pool:
                list(pool.map(one, need))
            with _LOCK:
                for i, rows in out.items():
                    if not rows:
                        continue  # boş yanıt eldeki mumları silmesin
                    old = [x for x in (_SNAP["c"].get(i) or []) if x[0] < (rows[0][0] if rows else 0)]
                    _SNAP["c"][i] = (old + rows)[-400:]
                for i in list(_SNAP["c"]):
                    if i not in want:
                        del _SNAP["c"][i]
                _SNAP["err"] = errs[0] if errs else ""
                _SNAP["bar"] = bar
    except Exception as e:
        _SNAP["err"] = str(e)[:200]


def _kick(held, n_coins):
    th = _TH["t"]
    now = time.time()
    if (th is None or not th.is_alive()) and now - _TH["last"] >= EVERY:
        _TH["last"] = now
        _TH["t"] = threading.Thread(target=_fetch, args=(held, n_coins), daemon=True)
        _TH["t"].start()


# ---------- kurallar ----------
def _int(v):
    try:
        return max(0, int(float(v or 0)))
    except (TypeError, ValueError, OverflowError):
        return 0


def cfg_of(S):
    g = {**DEFAULT, **(S.get("gspot") or {})}
    # Global yenileyici (bot.global_yen) yönetiyorsa ve bir seçimi varsa dört kural + izlenen coin sayısı ondan gelir
    # (sınanan model: anlık alım, izleyen stop kapalı). Bütçe, en fazla kayıp, kademe tutarları kullanıcının ayarıdır.
    # Kapı ("real") burada değil settings.apply'da kurulur; kayıtlı ayar (S) değişmez.
    from . import global_yen
    y = global_yen.over(g)
    if y:
        g.update(y)

    def f(k, lo, hi):
        try:
            return max(lo, min(hi, float(g.get(k))))
        except (TypeError, ValueError):
            return DEFAULT[k]
    return {"on": bool(g.get("on", True)), "real": bool(g.get("real")),
            "budget": f("budget", 0, 1e6), "max_loss": f("max_loss", 1, 1e6),
            "lot": f("lot_pct", 1, 100) / 100, "lot2": f("lot2_pct", 10, 100) / 100, "lot3": f("lot3_pct", 10, 100) / 100,
            "step": f("step_pct", .5, 30) / 100, "step3": max(f("step_pct", .5, 30), f("step3_pct", .5, 40)) / 100,
            "tp": f("lot_tp_pct", .3, 50) / 100, "stop": f("stop_pct", 1, 90) / 100,
            "max_lots": int(f("max_lots", 1, 10)), "max_coins": int(f("max_coins", 1, 20)), "use": f("use_pct", 5, 100) / 100,
            "sma_n": int(f("sma_hours", 4, 72)) * BPH, "cf": f("trend_filter_pct", 0, 50) / 100,
            "vol_k": f("vol_filter", 0, 50) or None, "coins": int(f("coins", 5, 60)),
            "instant": bool(g.get("instant", DEFAULT["instant"])), "trail": bool(g.get("trail", False)),
            "reset": _int(g.get("reset")), "yen": bool(y)}


def new_state(cash):
    return {"cash": round(cash, 2), "start": round(cash, 2), "positions": {}, "trades": [], "log": [], "equity": [],
            "seen": {}, "pending": {}, "stats": {"buys": 0, "sells": 0}, "halt": ""}


def _note(G, kind, text, ts=None):
    G["log"].append([ts or int(time.time() * 1000), kind, text])
    G["log"] = G["log"][-80:]
    if not G.get("scan"):
        # öteki masalar gibi günlükte izlensin: herkese açık, tutar ve coin miktarını loop._Mask gizler (birimine bakar).
        # Eşleştirme notu birimsiz miktar ve bakiye taşır: sayıları burada hepten gizlenir
        print("[gspot]", config.gizle(text) if "→" in text or "(kayıtta" in text else text)
    if kind in ("buy", "exit") and not G.get("scan"):
        G.setdefault("out", []).append([kind, text])  # telefona alım/satım bildirimi (step'te gönderilir)


def lot_size(c, base, n, k=1.0):
    """Sıradaki kademe tutarı: 2. ve 3. kademe 1.'den büyük olmaz (15); k: günlük ücret sayımının lot çarpanı (17)."""
    a = base * c["lot"] * k
    amt = a if n <= 0 else a * min(1.0, c["lot2"] if n == 1 else c["lot3"])
    # küçük bütçede sonraki kademe (ya da yarım lot günü) en küçük emrin altına düşüp hiç alınmamasın: 1. kademe
    # tam haliyle en küçük emri karşılıyorsa tutar en küçük emre yükseltilir (yine de 1. kademeden büyük olmaz)
    if amt < MIN_ORDER <= base * c["lot"]:
        amt = MIN_ORDER
    # Ölçek (küçük kasa): 1. kademe bile en küçük emrin altındaysa (ör. bütçe 50 USDT'nin altında) masa hiç alım
    # yapamıyordu. Kullanılabilir bütçe (bütçe × kullanım oranı) en küçük emri karşılıyorsa kademe en küçük emir kadar
    # alınır; kaç coin/kademe alınacağını zaten "kullanılabilir bütçe" ve nakit sınırı belirler (küçük kasada az,
    # kasa büyüdükçe kendiliğinden çok). Yarım lot günlerinde (k < 1) yükseltilmez: ücret koruması geçerli kalır.
    if amt < MIN_ORDER and k >= 1 and base * c["lot"] < MIN_ORDER <= base * c.get("use", 0):
        amt = MIN_ORDER
    return amt


def gate_why(G, c, snap, inst, rows):
    """Yeni kademe kapıları (1, 2, 8, 10, 11, 13, 14): kapalıysa (anahtar, sebep), açıksa None."""
    from . import haber
    if G.get("short_ts"):
        return "esitleme", "borsadaki adet/para kayıttan az, eşitleme bekleniyor"
    hb, why = haber.banned(inst)
    if hb:
        return "haber", why
    # hacim kapısı yalnız son VOL_N+1 mumun hacmine bakar; kapanış listesi kapılarda kullanılmaz
    return gates.check(None, [x[2] for x in rows[-gates.VOL_N - 1:]],
                       is_btc=inst == "BTC-USDT", tp=c["tp"], fee=FEE, slip=SLIP,
                       market=True)  # 1.151.3: BTC 5 günlük ortalamanın altındayken yeni kademe yok (Spot'la tek rejim).
    # 90 günlük testte (BTC −%38) kapısız −%24 / −%56, kapılı −%21 / −%17; 20 rastgele coin kümesinin 15'inde iki yarıda
    # da iyi. Yalnız yeni kademeyi durdurur: eldeki kademelerin kâr al / stop / borsa stopu aynen çalışır.


def _entry_ok(c, rows, add, spike=True):
    """Hacim patlaması (her alımda) ve düşen bıçak süzgeci (yalnız yeni coinde).
    spike=False: hacim patlaması atlanır (trend avcısı: yukarı kırılımda yüksek hacim aranan şeydir)."""
    if spike and c["vol_k"] and len(rows) >= 25:
        v = [x[2] for x in rows]  # mum hacmi (USDT)
        prev = v[-97:-1]
        avg = sum(prev) / len(prev) if prev else 0
        if avg > 0 and v[-1] / avg > c["vol_k"]:
            return False
    if not add and c["cf"]:
        closes = [x[1] for x in rows]
        n, lag = 48 * BPH, 24 * BPH
        now, prev = sma(closes, n), sma(closes[:-lag], n)
        if now and prev and now < prev * (1 - c["cf"]):
            return False
    return True


def _target(c, rows, pos):
    """Bu coinde bir sonraki alımın fiyatı; alım yapılamazsa None."""
    if pos and pos.get("trend"):
        return None  # trend avcısının coini: ek kademe alınmaz (otomatik, anlık ve elle alım bu fiyata bakar)
    if pos:
        n = len(pos["lots"])
        if n >= c["max_lots"]:
            return None
        return pos["lots"][-1]["entry"] * (1 - (c["step3"] if n >= 2 else c["step"]))
    m = sma([x[1] for x in rows], c["sma_n"])
    return m * (1 - c["step"]) if m else None


def _used(G):
    return sum(l["cost"] for p in G["positions"].values() for l in p["lots"])


def _equity(G, px):
    return G["cash"] + sum(sum(l["qty"] for l in p["lots"]) * px.get(i, p["lots"][-1]["entry"])
                           for i, p in G["positions"].items())


def _fut_short(state):
    """Futures masasının KISA olduğu coinler (gerçek masa varsa onun, yoksa sinyal motorunun): Global spot bu coinlerde
    alım yapmaz; biri yükselişe biri düşüşe oynayıp kâr ve zararı birbirini götürmesin, ücret iki kez ödenmesin."""
    R = (state or {}).get("levr") or {}
    pos = R.get("pos") if R.get("pos") else ((state or {}).get("lev") or {}).get("positions") or {}
    den, denh = (((state or {}).get(k) or {}).get("pos") or {} for k in ("denr", "denh"))  # Atılım masalarının kısaları da
    return {f"{c}-USDT" for q, d in ((pos, "fut"), (den, "atilim"), (denh, "ahis")) if not alkac.cross("global", d)
            for c, p in q.items() if (p.get("side") or 0) < 0}


def decide(G, c, snap, base, can_buy, ts, avoid=()):
    """Bir masanın bu turdaki kararları: [("sell", inst, lots, sebep, fiyat), ("buy", inst, $, sebep, fiyat)].
    Satışlar alış tahtası (bid), alımlar satış tahtası (ask) fiyatıyla kontrol edilir."""
    acts = []
    try:
        from . import alkac, alkac_trade
        st = c.get("_state") or {}
        if alkac.live(st, "global"):
            return alkac_trade.gspot_acts(G, c, snap, base, can_buy, ts, st, avoid)
    except Exception as e:
        print("Al-kaç Global:", e)
        st = c.get("_state") or {}
        if alkac.live(st, "global"):
            try:
                return alkac_trade.gspot_acts(G, {**c, "port_hold": True}, snap, base, False, ts, st, avoid)
            except Exception as e2:
                print("Al-kaç Global çıkış:", e2)
                return []
    bid, ask = snap["bid"], snap["ask"]
    cool = G.get("cool") or {}
    for k in [k for k, v in cool.items() if v <= ts]:
        del cool[k]
    for inst, pos in G["positions"].items():
        if inst in G["pending"] or inst in cool or not pos["lots"]:
            continue
        b = bid.get(inst)
        if not b:
            continue
        if pos.get("trend"):
            # trend avcısının coini: kademe kârı yerine iz süren stop; zarar sınırı masanın kendi sınırı (borsadaki
            # stop da aynı seviyeye göre durur). Alım kapalıyken / masa durmuşken de çalışır.
            w = trend.exit_why(pos["lots"][0]["entry"], trend.track(pos, b), b, c.get("avci_trail") or trend.TRAIL, c["stop"])
            if w:
                acts.append(("sell", inst, list(pos["lots"]), w, b))
            continue
        if c.get("trail", True):  # 16: hedefin yarısında stop başa başa, hedefte hemen satılmaz (zirveden geri gelince)
            done, why = [], ""
            for l in pos["lots"]:
                w = gates.trail_exit(l, b, c["tp"], FEE)
                if w:
                    done.append(l)
                    why = w
        else:
            done, why = [l for l in pos["lots"] if b >= l["entry"] * (1 + c["tp"])], "Kademe kârı"
        qty = sum(l["qty"] for l in pos["lots"])
        avg = sum(l["cost"] for l in pos["lots"]) / qty if qty else 0
        if avg and b <= avg * (1 - c["stop"]):
            acts.append(("sell", inst, list(pos["lots"]), "Zarar sınırı", b))
        elif done:
            acts.append(("sell", inst, done, why, b))
    if not can_buy:
        return acts
    room = c["use"] * base - _used(G)
    cash = G["cash"] - sum(a[2] for a in acts if a[0] == "buy")
    n_coins = len(G["positions"])
    cands = []
    for inst in list(dict.fromkeys(list(snap["uni"]) + list(G["positions"]))):
        if inst in G["pending"] or inst in cool or inst in avoid or config.banned("gspot", inst):
            continue
        rows = snap["c"].get(inst) or []
        a = ask.get(inst)
        if len(rows) < WARM or not a:
            continue
        pos = G["positions"].get(inst)
        if not pos and inst not in snap["uni"]:
            continue
        t = _target(c, rows, pos)
        if not t or a > t * (1 if c["instant"] else 1.005):
            continue
        if not c["instant"]:
            # mum kapanışı beklenir: son kapanan 15 dk mum alım seviyesinde/altında kapanmış olmalı ve karar o mum
            # kapandıktan sonraki 3 dakika içinde verilir (eski bir kapanışa bakıp geç alım yapılmaz)
            if rows[-1][1] > t or ts - (rows[-1][0] + 900_000) > 180_000:
                continue
        cands.append((a / t, inst, pos, rows, a))
    for _, inst, pos, rows, a in sorted(cands):
        if any(x[1] == inst for x in acts):
            continue
        n = len(pos["lots"]) if pos else 0
        amt = lot_size(c, base, n, float(G.get("lot_k") or 1.0))
        if not pos and n_coins >= c["max_coins"]:
            continue
        if amt < MIN_ORDER and float(G.get("lot_k") or 1.0) < 1:
            gates.note_block(G, inst, "ucret", "yarım lot en küçük emrin altında", ts)
            continue
        if amt < MIN_ORDER or amt > room + 0.01 or amt > cash:
            continue
        if not _entry_ok(c, rows, bool(pos)):
            gates.note_block(G, inst, "bicak", "düşen bıçak / hacim patlaması", ts)
            continue
        g = gate_why(G, c, snap, inst, rows)
        if g:
            gates.note_block(G, inst, g[0], g[1], ts)
            continue
        acts.append(("buy", inst, round(amt, 2), f"{n + 1}. kademe", a))
        room -= amt
        cash -= amt
        n_coins += 0 if pos else 1
    if c.get("avci_on"):  # trend avcısı: kademe alımlarından SONRA, kalan yer ve parayla
        acts += _avci_buys(G, c, snap, base, ts, avoid, room, cash, n_coins, {x[1] for x in acts})
    return acts


_AVSEEN = {}  # coin -> trend için değerlendirilmiş son mum (aynı mumda ikinci kez alım denenmez)


def _avci_buys(G, c, snap, base, ts, avoid, room, cash, n_coins, busy):
    """Trend avcısı (bot.trend): yeni kapanan 15 dk mumda hacimli yükseliş kırılımı olan coini küçük lotla alır.
    decide'ın alım bölümünden çağrılır (masa kapalı / durmuş / beklemedeyse oraya hiç gelinmez) ve kademe alımının
    bütün sınırlarından geçer: coin sayısı, kullanım payı (room), nakit, en küçük emir, kara liste, futures kısa
    çakışması, bekleyen emir / bekleme süresi, düşen bıçak, haber yasağı, eşitleme, hacim, ücret; ayrıca piyasa
    anahtarı (BTC 5 günlük ortalamanın altındayken trend alımı yok). Elde olan coin yeniden alınmaz."""
    out, cands = [], []
    bid, ask = snap["bid"], snap["ask"]
    cool = G.get("cool") or {}
    for inst in snap["uni"]:
        rows = snap["c"].get(inst) or []
        if not rows or _AVSEEN.get(inst) == rows[-1][0]:
            continue
        t_bar = rows[-1][0]  # mumun başlangıcı; kapanışı 15 dk sonra
        if ts - (t_bar + 900_000) > trend.FRESH_MS:
            _AVSEEN[inst] = t_bar  # eski kırılım kovalanmaz
            continue
        if inst in G["pending"] or inst in busy:
            continue  # bu coinde iş sürüyor: bir sonraki turda
        if (inst in G["positions"] or inst in cool or inst in avoid or config.banned("gspot", inst) or len(rows) < WARM):
            _AVSEEN[inst] = t_bar
            continue
        sig = trend.signal([x[1] for x in rows[-300:]], [x[2] for x in rows[-300:]])
        if not sig:
            _AVSEEN[inst] = t_bar
            continue
        cands.append((-sig["vr"], inst, t_bar, rows, sig))
    for k in [k for k in _AVSEEN if k not in snap["c"]]:
        del _AVSEEN[k]
    lot_k = float(G.get("lot_k") or 1.0)
    for _, inst, t_bar, rows, sig in sorted(cands):  # hacmi en güçlü kırılım önce
        _AVSEEN[inst] = t_bar
        a, b = ask.get(inst), bid.get(inst)
        if not a or a < sig["level"] or a > rows[-1][1] * (1 + trend.CHASE):
            gates.note_block(G, inst, "avci", "trend: fiyat kırılım aralığının dışında", ts)
            continue
        if b and (a - b) / a > 0.003:
            gates.note_block(G, inst, "avci", "trend: alış-satış farkı yüksek", ts)
            continue
        if n_coins >= c["max_coins"]:
            gates.note_block(G, inst, "avci", "trend: coin sayısı dolu", ts)
            continue
        if trend.cooling(G["trades"], inst, ts):
            continue
        # yarım lot; en küçük emre yetmiyorsa en küçük emir kadar (1. kademeyi aşmaz). Yarım lot günlerinde yükseltilmez.
        amt = trend.lot(lot_size(c, base, 0, lot_k), MIN_ORDER if lot_k >= 1 else 0.0)
        if amt < MIN_ORDER or amt > room + 0.01 or amt > cash:
            gates.note_block(G, inst, "avci", "trend: bütçede yer yok ya da lot en küçük emrin altında", ts)
            continue
        if not _entry_ok(c, rows, False, spike=False):
            gates.note_block(G, inst, "bicak", "düşen bıçak", ts)
            continue
        g = gate_why(G, c, snap, inst, rows)
        if not g and inst != "BTC-USDT":
            md, why = gates.market_state()
            g = ("piyasa", why) if md else None
        if g:
            gates.note_block(G, inst, g[0], g[1], ts)
            continue
        out.append(("buy", inst, round(amt, 2), trend.buy_why(sig["vr"]), a))
        room -= amt
        cash -= amt
        n_coins += 1
    return out


def _book_buy(G, inst, qty, cost, px, reason, ts, fee=None):
    pos = G["positions"].setdefault(inst, {"lots": [], "ts": ts})
    pos["lots"].append({"qty": qty, "entry": cost / qty, "cost": cost, "ts": ts})
    if trend.is_trend(reason) and len(pos["lots"]) == 1:
        pos["trend"], pos["tpk"] = True, cost / qty  # trend avcısının açtığı pozisyon: iz süren stopla yönetilir
    G["cash"] = round(G["cash"] - cost, 6)
    G["stats"]["buys"] += 1
    G["trades"].append({"ts": ts, "inst": inst, "sym": inst.split("-")[0], "side": "AL", "price": px, "qty": qty,
                        "usd": round(cost, 2), "reason": reason, **({"fee": round(fee, 6)} if fee is not None else {})})
    _note(G, "buy", f"AL {inst.split('-')[0]} {config.usdt(cost)} · fiyat {px:.6g} · {reason}", ts)


def _book_sell(G, inst, lots, got, px, reason, ts, fee=None):
    pos = G["positions"].get(inst)
    if not pos:
        return
    cost = sum(l["cost"] for l in lots)
    pnl = got - cost
    _rp(G, pnl)
    G["cash"] = round(G["cash"] + got, 6)
    G["stats"]["sells"] += 1
    gone = {id(l) for l in lots}
    pos["lots"] = [l for l in pos["lots"] if id(l) not in gone]
    if not pos["lots"]:
        del G["positions"][inst]
    G["trades"].append({"ts": ts, "inst": inst, "sym": inst.split("-")[0], "side": "SAT", "price": px,
                        "usd": round(got, 2), "pnl": round(pnl, 2), "pct": round(pnl / cost * 100, 1) if cost else 0,
                        "reason": reason, **({"fee": round(fee, 6)} if fee is not None else {})})
    if len(G["trades"]) > 300:  # listeden düşen satışların sonucu ayrı tutulur (ekranda "listeden düşen satışlar")
        cut = sum(t.get("pnl") or 0 for t in G["trades"][:-300] if t.get("side") == "SAT")
        G["rp_cut"] = round(float(G.get("rp_cut") or 0.0) + cut, 6)
    G["trades"] = G["trades"][-300:]
    _note(G, "exit", f"SAT {inst.split('-')[0]} {config.usdt(got)} · {config.usdt(pnl, True)} · {reason}", ts)


def _out(R, ts, usd, why):
    """Eşleştirmede masadan çıktığı görülen para (kâr/zarar sayılmaz): ekranda son 10'u görünür."""
    if usd >= 0.05:
        R["outs"] = (R.get("outs") or [])[-9:] + [{"ts": ts, "usd": round(usd, 2), "why": why}]


def _rp(G, pnl):
    """Kapanan işlemin sonucu kalıcı toplama eklenir (defter: işlem listesi budansa / silinse de kaybolmaz; _ledger)."""
    if "rpnl" in G:  # eski kayıtta alan yoksa önce _ledger kurar
        G["rpnl"] = round(float(G["rpnl"] or 0.0) + pnl, 6)


def _ledger(R, ts):
    """Defter denetimi (her tur): masanın kâr/zararı yalnız işlemlerden gelir.

    Sağlam kayıtta  nakit = başlangıç + rpnl − eldeki coinlerin maliyeti  eşitliği tutar (rpnl: kapanan işlemlerin
    toplam sonucu). Tutmuyorsa aradaki para işlemle değil başka yoldan çıkmıştır / girmiştir (borsada elle satılan
    coin, küsurat olarak kayıttan düşen kademe, kayıtta olmayan coinin borsa stopundan gelen para): başlangıç o kadar
    düzeltilir, kâr/zarar ve masayı durduran kayıp bundan etkilenmez.
    Eski kayıt (rpnl yok): toplam, kayıttaki satışlardan kurulur. 1.117.1 öncesi eşleştirme, borsada elle satılan
    coini başlangıcı düşürmeden kayıttan siliyordu; o fark "geçmiş sonuç" zararı olarak kalmıştı. Kayıtta karşılığı
    (satış işlemi) olmayan fark böylece bir kez başlangıçtan düşülür (göç). İşlem listesi sınırına (300) dayanmış
    kayıtta eski satışlar listede olmadığından mevcut sonuç aynen korunur."""
    cost = _used(R)
    if "rpnl" not in R:
        if len(R["trades"]) >= 300:
            R["rpnl"] = round(R["cash"] + cost - R["start"], 6)
        else:
            R["rpnl"] = round(sum(t.get("pnl") or 0 for t in R["trades"] if t.get("side") == "SAT"), 6)
    if "outs_mig" not in R:  # 1.176.2: eşleştirme notlarındaki "boştaki para a → b" çıkışları bir kez kayda geçer
        for t, _k, txt in R.get("log") or []:
            m = re.search(r"boştaki para ([0-9.]+) → ([0-9.]+) USDT", str(txt))
            if m and float(m.group(1)) - float(m.group(2)) >= 0.05:
                _out(R, t, float(m.group(1)) - float(m.group(2)), "USDT borsadaki hesaplarda yok")
        R["outs_mig"] = 1
    if "rp_mig2" not in R:
        # 1.176.6 düzeltme: 1.176.1 göçü listede olmayan bütün sonucu "eşleştirme farkı" saymıştı; oysa "Tüm geçmişi sil"
        # işlem listesini boşaltıyor (rpnl korunuyor), o satışlar da bu farka düşüyordu. Göçün yazdığı değer geri alınır:
        # listede olmayan kısım ekranda "listede olmayan satışlar" olarak görünür (1.175.7'den sonraki eşleştirme farkları
        # ve bundan sonrakiler yine rp_adj'de sayılır). Masa boşken göçten bu yana yeni eşleştirme farkı oluşamaz.
        if R.get("rp_mig") and not R.get("positions"):
            R["rp_adj"] = 0.0
        seen, outs = set(), []
        for o in R.get("outs") or []:  # aynı çıkış hem eşleştirmede hem göçte yazıldıysa bir kez kalır
            k = (round(float(o.get("usd") or 0), 2), int(o.get("ts") or 0) // 600_000)
            if k not in seen:
                seen.add(k)
                outs.append(o)
        if R.get("outs") is not None:
            R["outs"] = outs
        R["rp_mig"] = R["rp_mig2"] = 1
    miss = R["start"] + R["rpnl"] - cost - R["cash"]
    if abs(miss) < 0.01:
        return
    R["start"] = round(R["start"] - miss, 2)
    if abs(miss) >= 0.5:
        _note(R, "info", f"Defter düzeltildi: {abs(miss):.2f} USDT işlemle değil başka yoldan masa" +
              ("dan çıkmış" if miss > 0 else "ya girmiş") + " (aktarım / elle satış); kâr-zarar sayılmaz, başlangıç "
              f"{R['start']:.2f} USDT oldu", ts)


# ---------- gerçek emirler (arka plan) ----------
_Q = queue.Queue()
_RES = []
_W = {"t": None}


def _ex():
    from .transfer import Ex
    return Ex(BASE, "OKXG")


def _floor(q, step):
    if step <= 0:
        return q
    return math.floor(q / step + 1e-9) * step


def _fmt(q, step):
    d = max(0, -int(math.floor(math.log10(step)))) if step > 0 else 8
    return f"{q:.{d}f}"


def _fill(ex, inst, oid=None, cl=None):
    """Emrin sonucu: (durum, dolan miktar, ortalama fiyat, ücret, ücret birimi). Emir yoksa None."""
    for _ in range(8):
        if oid:
            d = ex.req("GET", f"/api/v5/trade/order?instId={inst}&ordId={oid}")[0]
        else:
            d = ex.find_order(inst, cl)
            if d is None:
                return None
        st = d.get("state")
        if st in ("filled", "canceled", "mmp_canceled"):
            return st, float(d.get("accFillSz") or 0), float(d.get("avgPx") or 0), float(d.get("fee") or 0), d.get("feeCcy")
        time.sleep(0.4)
    return "live", 0.0, 0.0, 0.0, ""


class _Unsure(Exception):
    """Emir gönderildi (ya da gönderilmiş olabilir) ama sonucu öğrenilemedi: emir "olmadı" sayılmaz, kayıt bekler ve
    emir kendi kimliğiyle (clOrdId) yeniden sorulur. Böylece dolmuş bir emir kayıtsız kalmaz, ikinci kez de verilmez."""


def _rejected(e):
    """Borsa emri açıkça reddetti mi (emir kesinlikle yok)? Ağ hatası, bozuk/boş yanıt ve borsanın "sonuç belirsiz"
    kodları (50xxx: sistem meşgul / zaman aşımı) ret sayılmaz (kaldirac_gercek._rejected ile aynı kural)."""
    m = re.match(r"(\d+):", str(e)) if isinstance(e, RuntimeError) else None
    return bool(m) and not m.group(1).startswith("50")


def _place(ex, inst, side, sz, cl, quote):
    """Piyasa emri ve sonucu. Borsa açıkça reddettiyse (RuntimeError) emir verilmemiştir. Ağ hatasında emir verilmiş
    olabilir: kendi kimliğiyle (clOrdId) aranır; borsa "yok" derse verilmemiş sayılır. Borsaya sorulamıyorsa (bağlantı
    hâlâ yok) _Unsure yükselir: emir beklemede kalır, sonra yeniden sorulur."""
    o = None
    try:
        o = ex.market(inst, side, sz, quote=quote, cl=cl)
    except Exception as e:
        if _rejected(e):
            raise
    try:
        if o is not None:
            return _fill(ex, inst, oid=o.get("ordId"))
        time.sleep(1.5)
        f = _fill(ex, inst, cl=cl)
        if f is None:  # borsa emri geç listeleyebilir: "yok" yanıtı bir kez daha sorulmadan verilmedi sayılmaz
            time.sleep(1.5)
            f = _fill(ex, inst, cl=cl)
    except Exception as e:
        raise _Unsure(str(e)[:120])
    if f is None:
        raise RuntimeError("emir yanıtı alınamadı; borsada da bulunamadı (verilmedi)")
    return f


def _check(ex, job):
    """Bot yeniden başladı / sonuç kayboldu: kimliğiyle emir aranır; dolmuşsa sonucu kayda geçer."""
    inst, base = job["inst"], job["inst"].split("-")[0]
    f = _fill(ex, inst, cl=job["cl"])
    if f is None or f[1] <= 0:
        return {"ok": False, "gone": True, "fail": "emir borsada yok (verilmemiş)"}
    st, sz, px, fee, fccy = f
    if job["act"] == "buy":
        return {"ok": True, "qty": sz + (fee if fccy == base else 0), "cost": sz * px, "px": px}
    want = sum(l["qty"] for l in job["lots"])
    return {"ok": True, "got": sz * px + (fee if fccy == "USDT" else 0), "px": px, "ratio": min(1.0, sz / want) if want else 1.0}


def _algo(ex, aid=None, cl=None):
    """Borsa stopunun durumu (kimliğiyle). Borsa "böyle emir yok" derse None; sorulamazsa hata yükselir."""
    try:
        d = ex.req("GET", "/api/v5/trade/order-algo?" + (f"algoId={aid}" if aid else f"algoClOrdId={cl}"))
    except RuntimeError as e:
        if _rejected(e):
            return None
        raise
    return d[0] if d else None


def _guard_fired(ex, inst, a):
    """Tetiklenmiş borsa stopunun satış sonucu {done, px, got, fee}. Satış emri henüz okunamıyorsa hata yükselir."""
    oid = a.get("ordId") or next(iter(a.get("ordIdList") or []), "")
    f = _fill(ex, inst, oid=oid) if oid else None
    if not f or f[0] == "live":
        raise RuntimeError("borsa stopu tetiklendi, satış sonucu henüz okunamadı")
    st, done, px, fee, fccy = f
    return {"aid": a.get("algoId"), "done": done, "px": px, "got": done * px + (fee if fccy == "USDT" else 0),
            "fee": abs(fee) * (1 if fccy == "USDT" else px)}


def _guard_off(ex, inst, g):
    """Borsa stopunu kaldırır. None: kalktı ya da zaten yoktu. Stop o arada tetiklendiyse satış sonucu döner.
    Kaldırılamazsa hata yükselir (stop borsada durur; satış yapılmaz, sonra yeniden denenir)."""
    if not g or not (g.get("id") or g.get("cl")):
        return None
    if g.get("was"):
        r = _guard_off(ex, inst, {"id": g["was"]})
        if r:
            return r
    a = _algo(ex, aid=g.get("id"), cl=None if g.get("id") else g.get("cl"))
    if a and a.get("state") in ("live", "pause", "partially_effective"):
        try:
            ex.req("POST", "/api/v5/trade/cancel-algos", [{"algoId": a["algoId"], "instId": inst}])
        except RuntimeError:
            pass  # iptal reddedildi: stop o anda tetiklenmiş olabilir, durumu aşağıda yeniden okunur
        a = _algo(ex, aid=a["algoId"])
        if a and a.get("state") in ("live", "pause", "partially_effective"):
            raise RuntimeError("borsa stopu kaldırılamadı")
    if a and a.get("state") == "effective":
        return _guard_fired(ex, inst, a)
    return None


def _guard_on(ex, inst, qty, px, cl):
    """Bütün kademeler için tek borsa stopu (piyasa fiyatından satış). Dönüş: algoId."""
    lot_sz, min_sz = _INST.get(inst, (0, 0))
    tick = _TICK.get(inst) or 0
    sz = _floor(qty, lot_sz)
    trig = _floor(px, tick) if tick else float(f"{px:.6g}")
    if sz <= 0 or (min_sz and sz < min_sz) or trig <= 0:
        return None
    _GPLACED.add(cl)
    body = {"instId": inst, "tdMode": "cash", "side": "sell", "ordType": "conditional", "sz": _fmt(sz, lot_sz),
            "slTriggerPx": _fmt(trig, tick) if tick else f"{trig:.6g}", "slOrdPx": "-1", "slTriggerPxType": "last",
            "algoClOrdId": cl}
    try:
        return ex.req("POST", "/api/v5/trade/order-algo", body)[0]["algoId"]
    except Exception as e:
        if _rejected(e):
            raise
        a = _algo(ex, cl=cl)  # yanıt kayboldu: emir kimliğiyle aranır (iki kez konmaz)
        if a is None:
            raise RuntimeError("borsa stopu konamadı (yanıt yok, borsada da bulunamadı)")
        return a["algoId"]


def _guard_amend(ex, inst, g, px):
    """1.220.0: miktar aynıysa stop kaldırılmadan yerinde taşınır; coin hiçbir an stopsuz kalmaz. Dönüş: "" taşındı (borsadan
    okunup doğrulandı) · yazı: yeni yer fiyat yüzünden reddedildi, eski stop duruyor · None: borsa yerinde değiştirmedi
    (kaldır-koy yolu denenir). Sonucu öğrenilemezse hata yükselir; eski ya da yeni yerdeki stop borsada durur."""
    tick = _TICK.get(inst) or 0
    trig = _floor(px, tick) if tick else float(f"{px:.6g}")
    try:
        ex.req("POST", "/api/v5/trade/amend-algos", {"instId": inst, "algoId": g["id"], "newSlTriggerPx": _fmt(trig, tick) if tick else f"{trig:.6g}",
                                                     "newSlOrdPx": "-1"})
    except Exception as e:
        if _rejected(e):
            if re.search(r"512(7[6-9]|80)\b", str(e)):
                return str(e)[:90]
            print(f"Global spot: {inst.split('-')[0]} borsa stopu yerinde değiştirmedi, kaldırılıp yeniden konuyor:", str(e)[:120])
            return None
        print(f"Global spot: {inst.split('-')[0]} stop taşıma yanıtı belirsiz, borsadan okunuyor:", str(e)[:120])  # işlenmiş de olabilir
    for n in range(4):
        a = _algo(ex, aid=g["id"])
        if not a or a.get("state") not in ("live", "pause"):
            return None  # tetiklenmiş / kalkmış: kaldırma yolu sonucu kayda geçirir
        if abs(float(a.get("slTriggerPx") or 0) - trig) <= max(tick, trig * 1e-5):
            print(f"Global spot: {inst.split('-')[0]} borsa stopu yerinde taşındı")
            return ""
        time.sleep(0.4)
    return None


def _guard_job(ex, job):
    """Borsa stopunu güncel miktar/fiyata getirir: yalnız yeri değiştiyse yerinde taşınır, değilse eskisi kaldırılır, yenisi konur."""
    inst = job["inst"]
    old, want = dict(job.get("old") or {}), job.get("want")
    if want and old.get("id") and abs(old["qty"] - want[0]) <= max(_INST.get(inst, (0, 0))[0], want[0] * 0.005):
        try:
            if (old.get("px") or 0) <= 0:  # önceki taşımanın sonucu okunamamıştı: gerçek yeri öğrenilir
                a = _algo(ex, aid=old["id"])
                if a and a.get("state") in ("live", "pause"):
                    old["px"] = float(a.get("slTriggerPx") or 0) or -1.0
                if old["px"] > 0 and job.get("keep"):  # Al-kaç yerine taşınamıyor: duran stop gevşetilmez, yalnız yeri öğrenilir
                    return {"ok": True, "guard": old}
                tick = _TICK.get(inst) or 0
                if tick and abs(old["px"] - _floor(want[1], tick)) < tick / 2:
                    return {"ok": True, "guard": {**old, "px": want[1]}}
            r = _guard_amend(ex, inst, old, want[1])
        except Exception as e:
            return {"ok": False, "fail": str(e), "bare": True, "yer": True}  # stop borsada, yeri okunamadı: kayıtta yeri bilinmiyor sayılır
        if r is not None:
            g = {**old, "px": want[1]} if not r else dict(old)
            return {"ok": True, "guard": g, **({"back": r} if r else {})}
    try:
        fired = _guard_off(ex, inst, job.get("old"))
    except Exception as e:
        if "kaldırılamadı" in str(e):
            raise  # stop borsada duruyor
        return {"ok": False, "fail": str(e), "bare": True}  # kalkmış olabilir, sonucu okunamadı: çabuk yeniden denenir
    _GLIVE.pop(inst, None)
    if fired:
        return {"ok": True, "fired": fired}
    if not job.get("want"):
        return {"ok": True, "guard": None}
    q, px = job["want"]
    back = ""
    try:
        try:
            aid = _guard_put(ex, inst, q, px, job["gcl"])
        except RuntimeError as e:
            # yeni yer reddedildi (ör. fiyat o arada altına indi): coin stopsuz kalmasın, stop eski yerine konur
            px0 = float(old.get("px") or 0)
            if not _rejected(e) or px0 <= 0 or abs(px0 / px - 1) < 0.0005:
                raise
            aid, px, back = _guard_put(ex, inst, q, px0, job["gcl"]), px0, str(e)[:90]
    except Exception as e:
        return {"ok": False, "fail": str(e), "bare": True}  # eski stop kalktı, yenisi konamadı: çabuk yeniden denenir
    if aid:
        _GLIVE[inst] = aid
        print(f"Global spot: {inst.split('-')[0]} borsa stopu kondu" + (" (yeni yer reddedildi, eski yerinde)" if back else ""))
    return {"ok": True, "guard": {"id": aid, "cl": job["gcl"], "qty": q, "px": px} if aid else None, **({"back": back} if back else {})}


def _guard_put(ex, inst, q, px, cl):
    """Az önce kaldırılan stopun tuttuğu coin borsada geç serbest kalabilir (51008): kısa aralıkla yeniden denenir."""
    for n in range(4):
        try:
            return _guard_on(ex, inst, q, px, cl)
        except RuntimeError as e:
            if n == 3 or "51008" not in str(e):
                raise
            time.sleep(0.5)


def _guard_orphans(ex, known, inst=None):
    """Botun koyup kaydını kaybettiği borsa stopları (ör. konduğu anda bot yeniden başladı) kaldırılır.
    inst verilirse (satış öncesi): o coindeki bütün bot stopları kaldırılır. Kullanıcının emirlerine dokunulmaz."""
    rows = ex.req("GET", "/api/v5/trade/orders-algo-pending?instType=SPOT&ordType=conditional&limit=100"
                  + (f"&instId={inst}" if inst else ""))
    sent = {}
    for r in rows or []:
        cl = str(r.get("algoClOrdId") or "")
        if inst and r.get("instId") != inst:
            continue
        if cl.startswith(GUARD_CL) and r.get("algoId") not in known and cl not in known and (inst or cl not in _GPLACED):
            try:
                ex.req("POST", "/api/v5/trade/cancel-algos", [{"algoId": r["algoId"], "instId": r["instId"]}])
                sent[r["algoId"]] = r["instId"].split("-")[0]
            except Exception as e:
                print("Global spot: sahipsiz borsa stopu kaldırılamadı:", e)
    if not sent:
        return []
    # borsa iptali satır içinde reddedebilir (yanıt yine "başarılı" görünür): yalnız gerçekten kalkanlar bildirilir
    try:
        left = {r.get("algoId") for r in ex.req("GET", "/api/v5/trade/orders-algo-pending?instType=SPOT&ordType=conditional&limit=100"
                                                 + (f"&instId={inst}" if inst else "")) or []}
    except Exception:
        left = set()
    return [b for a, b in sent.items() if a not in left]


def _coin(ex, base):
    """İşlem hesabındaki coin: (serbest, toplam). Bekleyen emirdeki (borsa stopu) coin toplamda vardır, serbest değildir."""
    for x in ex.req("GET", f"/api/v5/account/balance?ccy={base}")[0].get("details", []):
        if x["ccy"] == base:
            have = float(x.get("availBal") or 0)
            return have, max(have, float(x.get("cashBal") or 0))
    return 0.0, 0.0


def _work():
    """Tek iş parçacığı: sıradaki gerçek emri verir, sonucu ana tura bırakır. Hata yükselmez, sonuca yazılır."""
    ex = _ex()
    while True:
        job = _Q.get()
        res = dict(job)
        try:
            inst, base = job["inst"], job["inst"].split("-")[0]
            lot_sz, min_sz = _INST.get(inst, (0, 0))  # eşleştirme işinde inst "RECON-USDT" (kullanılmaz)
            if job.get("act") == "ret":
                # Bütçe düştü: masanın işlem hesabındaki fazla USDT'si (phys > nakit) fon hesabına geri döner
                # (Kasalar › Global spot'tan geri → sonra KASA'ya çekilebilir). Yanıt kaybolursa kimlikle sorulur.
                _ret_job(ex, job, res)
            elif job.get("act") == "recon":
                # Borsayla eşleştirme: masadaki coinlerin işlem hesabındaki gerçek miktarı + USDT (işlem / fon)
                bal = {}
                # bütün coinler okunur: borsada elle alınan / dönüştürülen coin de görülsün (masaya katılır)
                need = {i.split("-")[0] for i in job.get("insts") or []} | ({"USDT"} if (job.get("usdt") or 0) > 0.5 else set())
                for n in range(3):  # masanın coini listede yoksa hemen "satılmış" sanılmaz: 1 sn arayla yeniden okunur
                    for x in okx.acct_rows(ex.req("GET", "/api/v5/account/balance")):
                        bal[x["ccy"]] = float(x.get("cashBal") or x.get("availBal") or 0)
                    if need <= set(bal) or n == 2:
                        break
                    time.sleep(1)
                for c in sorted(need - set(bal))[:20]:  # listede yok: tek başına da sorulur (toplamın küçük bir parçası eksik gelmiş olabilir)
                    q = _coin(ex, c)[1]
                    if q > 0:
                        bal[c] = q
                res.update(ok=True, bal=bal, fund=ex.funding("USDT"))
                try:  # 1.183.2: elle satışın kanıtı borsanın satış dolumları (nakit farkı tek başına yetmez)
                    res["sfills"] = ex.req("GET", "/api/v5/trade/fills?instType=SPOT&limit=100") or []
                except Exception as e:
                    print("Global spot: dolumlar okunamadı:", e)
                    res["sfills"] = None
                extra = [c for c, q in bal.items() if q > 0 and c not in HAND_CASH and c not in STABLE]  # SOL / nakit katılmaz
                if extra:
                    try:
                        tk = ex.req("GET", "/api/v5/market/tickers?instType=SPOT")
                        px = {t["instId"].split("-")[0]: float(t.get("bidPx") or t.get("last") or 0) for t in tk or [] if t.get("instId", "").endswith("-USDT")}
                        res["hpx"] = {c: px.get(c, 0.0) for c in extra}
                    except Exception as e:
                        print("Global spot: elle alım fiyatı okunamadı:", e)
                    try:  # tek istek: son dolumlar; yoksa maliyet katılma anı fiyatına düşer (kayıtta yazılır)
                        res["hfills"] = ex.req("GET", "/api/v5/trade/fills?instType=SPOT&limit=100") or []
                    except Exception as e:
                        print("Global spot: elle alım dolum fiyatı okunamadı:", e)
                        res["hfills"] = []
                # borsa stopları: tetiklenen (bot kapalıyken satılan) coin kayda satış olarak geçer
                fired, gone = {}, []
                for gi, g in (job.get("guards") or {}).items():
                    try:
                        a = _algo(ex, aid=g.get("id"), cl=None if g.get("id") else g.get("cl"))
                        if g.get("was") and (a is None or a.get("state") in ("canceled", "order_failed", "partially_failed")):
                            a = _algo(ex, aid=g["was"])  # yerinde taşınırken bot yeniden başladı: eski emir duruyor ya da satmış olabilir
                        if a is None or a.get("state") in ("canceled", "order_failed", "partially_failed"):
                            gone.append((gi, g.get("id"), g.get("cl")))
                        elif a.get("state") == "effective":
                            fired[gi] = {**_guard_fired(ex, gi, a), "gid": g.get("id"), "gcl": g.get("cl")}
                    except Exception as e:
                        print("Global spot: borsa stopu okunamadı:", gi, e)
                res.update(fired=fired, ggone=gone)
                try:
                    res["orphan"] = _guard_orphans(ex, set(job.get("known") or ()))
                except Exception as e:
                    print("Global spot: borsa stopları listelenemedi:", e)
            elif job.get("act") == "guard":
                res.update(_guard_job(ex, job))
            elif job.get("check"):
                try:
                    res.update(_check(ex, job))
                except Exception as e:  # borsaya sorulamadı: sonuç hâlâ bilinmiyor (emir "yok" sayılmaz)
                    raise _Unsure(str(e)[:120])
            elif job["act"] == "buy":
                # İşlem hesabındaki USDT futures masasıyla ortak: Global spot yalnız kendi parasını (phys: fon
                # hesabından kendisinin geçirdiği + satışlardan gelen − alımlara giden) kullanır, futures'ınkine dokunmaz
                own = job.get("phys", 0.0)
                if own < job["amt"] * 0.999:
                    try:  # eksik kısım fon hesabında varsa işlem hesabına geçirilir (Kasalar'dan Global'e gelen para)
                        need = round(job["amt"] - max(0.0, own) + 0.2, 2)
                        from . import transfer
                        # Simya payı birikimi (transfer.MRES) fon hesabında ayrılmış durur: Global spot da ona dokunmaz
                        if ex.funding("USDT") - transfer.MRES["v"] >= need:
                            ex.move("USDT", need, "6", "18", "gs" + os.urandom(8).hex())
                            res["moved"] = need
                            own += need
                            time.sleep(1.0)
                    except Exception as e:
                        print("Global spot: fon hesabından aktarım olmadı:", e)
                usdt = min(own, ex.trading("USDT"))
                if usdt < job["amt"] * 0.999:
                    res.update(ok=False, fail=f"Global işlem hesabında yeterli USDT yok ({config.usdt(usdt)})", nousd=True)
                else:
                    f = _place(ex, inst, "buy", f"{job['amt']:.2f}", job["cl"], True)
                    st, sz, px, fee, fccy = f
                    if sz <= 0:
                        res.update(ok=False, fail=f"emir dolmadı ({st})")
                    else:
                        net = sz + (fee if fccy == base else 0)  # ücret coinden kesilir (eksi)
                        res.update(ok=True, qty=net, cost=sz * px, px=px, fee=abs(fee) * (px if fccy == base else 1))
            else:
                fired = _guard_off(ex, inst, job.get("guard"))  # borsa stopu satıştan önce kalkar (coin serbest kalır)
                last = _GLIVE.get(inst)
                if not fired and last and last != (job.get("guard") or {}).get("id"):
                    # satış sıraya girdiğinde stop işi henüz bitmemişti (kayıt eskiydi): yeni konan stop da kalkar
                    fired = _guard_off(ex, inst, {"id": last})
                _GLIVE.pop(inst, None)
                if fired:  # stop o arada tetiklenmiş: coin borsada satıldı, satış onun sonucuyla kayda geçer
                    res.update(ok=True, fired=fired)
                    with _LOCK:
                        _RES.append(res)
                    continue
                res["gdrop"] = True
                want = sum(l["qty"] for l in job["lots"])
                for n in range(6):
                    # Borsa stopu coin'i tutar; kaldırıldıktan sonra serbest kalması gecikebilir. Coin hesapta durduğu
                    # hâlde serbest değilse beklenir (yoksa "küsurat" sanılıp kayıttan silinirdi).
                    have, tot = _coin(ex, base)
                    if tot > 0 and have >= min(want, tot) * 0.98:
                        break
                    if n == 0:
                        try:  # kaydı olmayan bir bot stopu coin'i tutuyor olabilir (ör. önceki oturumdan kalan)
                            _guard_orphans(ex, set(), inst)
                        except Exception as e:
                            print("Global spot: satış öncesi borsa stopları listelenemedi:", e)
                    time.sleep(0.5)
                sz = _floor(min(want, have), lot_sz)
                szt = _floor(min(want, tot), lot_sz)
                if (sz <= 0 or (min_sz and sz < min_sz)) and szt > 0 and szt >= min_sz:
                    # coin hesapta var ama serbest değil (bekleyen bir emirde): kayıt silinmez, satış yeniden denenir
                    res.update(ok=False, fail=f"{base} borsada serbest değil (bekleyen bir emirde duruyor)")
                elif tot <= 0:
                    # coin borsa yanıtında hiç yok: elle satılmış da olabilir, liste eksik de gelmiş olabilir. Kayıt burada
                    # silinmez; borsayla karşılaştırma (en az 5 dk arayla iki ölçüm) karar verir
                    res.update(ok=False, fail=f"{base} borsa bakiyesinde görünmüyor; yeniden denenecek")
                elif sz <= 0 or (min_sz and sz < min_sz):
                    res.update(ok=False, dust=True, fail=f"hesapta satılabilecek {base} yok ya da en küçük emrin altında")
                else:
                    f = _place(ex, inst, "sell", _fmt(sz, lot_sz), job["cl"], False)
                    st, done, px, fee, fccy = f
                    if done <= 0:
                        res.update(ok=False, fail=f"emir dolmadı ({st})")
                    else:
                        got = done * px + (fee if fccy == "USDT" else 0)
                        res.update(ok=True, got=got, px=px, ratio=min(1.0, done / want) if want else 1.0,
                                   fee=abs(fee) * (1 if fccy == "USDT" else px))
        except _Unsure as e:
            res.update(ok=False, unsure=True, fail=str(e)[:160])
        except Exception as e:
            res.update(ok=False, fail=str(e)[:160], err=True)
        with _LOCK:
            _RES.append(res)


def recon(R, force=False):
    """Masayı borsayla karşılaştırma isteği (10 dk'da bir kendiliğinden, uygulamadan "Eşleştir" ile hemen)."""
    if not R or R.get("pending") or R.get("gpend"):
        return  # emir / borsa stopu işi sürerken bakiye ara durumda olur; sonra denenir
    now = time.time()
    last = (R.get("recon") or {}).get("ts", 0)
    # Oturumun ilk eşleştirmesi beklemez: bot kapalıyken tetiklenen borsa stopunun parası işlem hesabındadır ve kayda
    # geçene kadar futures masası onu kendi parası görür
    boot = bool(R.get("guard")) and last < _BOOT
    # fiyat borsa stopunun tetiğine indiyse (bot çalışırken boşlukla düşüş) en geç 1 dk'da bir bakılır
    with _LOCK:
        bid = dict(_SNAP["bid"])
    hit = any(g.get("id") and bid.get(i) and bid[i] <= g["px"] for i, g in (R.get("guard") or {}).items())
    # 1.182.0: 30 sn (borsada elle yapılan işlem çabuk yansısın; eskiden 2 dk). Fiyat stop tetiğindeyse 15 sn
    if not force and not boot and now - last / 1000 < (15 if hit else 30):
        return
    R.setdefault("recon", {})["ts"] = int(now * 1000)
    _start_worker()
    G = R.get("guard") or {}
    known = {x for g in G.values() for x in (g.get("id"), g.get("cl"), g.get("was")) if x}
    _Q.put({"act": "recon", "inst": "RECON-USDT", "insts": list(R["positions"]), "usdt": R.get("phys", 0.0), "force": force,
            "guards": {i: dict(g) for i, g in G.items()}, "known": sorted(known)})


def _recon_apply(R, r, ts):
    """Kendiliğinden kontrolde yalnız karşılaştırılır (uygulamada "Tutmuyor"); "Eşleştir"e basılınca:
    borsadaki gerçek miktar kayıttakinden azsa (elle satıldı / çekildi) kayıt borsaya indirilir; fazlası senin
    kendi coinin sayılır, masaya katılmaz. Fon hesabında masaya ayrılandan az USDT varsa ayrılan para borsadakine iner
    (kâr/zarar sayılmaz: başlangıç da aynı kadar düşer)."""
    if not r.get("ok"):
        R["recon"] = {"ts": ts, "err": str(r.get("fail") or "")[:120]}
        return
    G = R.setdefault("guard", {})
    for inst, f in (r.get("fired") or {}).items():
        g = G.get(inst) or {}
        if (f.get("gid") and g.get("id") == f["gid"]) or (not f.get("gid") and g.get("cl") == f.get("gcl")):
            G.pop(inst, None)
        _book_fired(R, inst, f, ts)
    for inst, gid, gcl in r.get("ggone") or []:
        g = G.get(inst) or {}
        if (gid and g.get("id") == gid) or (not gid and g.get("cl") == gcl):
            G.pop(inst, None)  # stop borsada yok (elle kaldırıldı / reddedildi): sonraki turda yeniden konur
    if r.get("orphan"):
        _note(R, "info", "Kaydı olmayan borsa stopu kaldırıldı: " + ", ".join(r["orphan"]), ts)
    bal, items, fixed = r["bal"], [], []
    usdt, fund = bal.get("USDT", 0.0), r.get("fund", 0.0)
    # Borsada kayıttakinden az para/coin varsa (elle çekildi / satıldı) kendiliğinden yapılan kontrol de düzeltir;
    # yanlış ölçüm olmasın diye fark ardışık iki kontrolde (10 dk arayla) görülmeli. Kayıt yalnız aşağı çekilir.
    short = (R.get("phys", 0.0) > usdt + 0.5 or max(0.0, R["cash"] - R.get("phys", 0.0)) > fund + 0.5
             or any(sum(l["qty"] for l in p["lots"]) > 0 and bal.get(i.split("-")[0], 0.0) < sum(l["qty"] for l in p["lots"]) * 0.98
                    for i, p in R["positions"].items() if i not in R["pending"]))
    # o anda satış denenen (bekleyen) coin karşılaştırılmaz ama eksikliği sürüyorsa 5 dk'lık sayaç sıfırlanmaz
    wait = any(sum(l["qty"] for l in p["lots"]) > 0 and bal.get(i.split("-")[0], 0.0) < sum(l["qty"] for l in p["lots"]) * 0.98
               for i, p in R["positions"].items() if i in R["pending"])
    if r.get("force"):
        fix = True
    elif short and R.get("short_ts") and ts - R["short_ts"] >= 300_000:
        fix = True
    else:
        fix = False
        if short:
            R.setdefault("short_ts", ts)
    if fix or not (short or wait):
        R.pop("short_ts", None)
    for inst, pos in list(R["positions"].items()):
        if inst in R["pending"]:
            continue
        b = inst.split("-")[0]
        mine = sum(l["qty"] for l in pos["lots"])
        ex = bal.get(b, 0.0)
        items.append({"sym": b, "bot": mine, "ex": ex})
        if fix and mine > 0 and ex < mine * 0.98 and _hand_sale(R, inst, pos, mine, ex, usdt, ts, r.get("sfills")):
            fixed.append(f"{b} borsada elle satıldı")
        elif fix and mine > 0 and ex < mine * 0.98:
            k = max(0.0, ex / mine)
            # coin borsadan elle satıldı / çekildi: masadan çıkan değer kâr/zarar sayılmaz, başlangıç o kadar düşer
            # (o ana kadarki kâr/zarar korunur: çıkan miktar şimdiki fiyatla değerlenir, fiyat yoksa maliyetle)
            with _LOCK:
                px = (_SNAP.get("bid") or {}).get(inst) or 0.0
            gone = sum(l["cost"] for l in pos["lots"]) * (1 - k)
            out = (mine - max(0.0, ex)) * px if px > 0 else gone
            _rp(R, out - gone)  # çıkan coinin o ana kadarki değer farkı işlem sonucu olarak kalır (defter tutsun)
            R["rp_adj"] = round(float(R.get("rp_adj") or 0.0) + out - gone, 6)  # ekranda "eşleştirme farkı" ayrı görünsün
            R["start"] = round(R["start"] - out, 2)
            R["eq"] = round(R.get("eq", 0.0) - out, 2)
            _out(R, ts, out, f"{b} borsada bulunamadı")
            if k < 0.02:
                del R["positions"][inst]
                fixed.append(f"{b} borsada yok, kayıttan çıkarıldı")
            else:
                for l in pos["lots"]:
                    l["qty"] *= k
                    l["cost"] *= k
                fixed.append(f"{b} {mine:.6g} → {ex:.6g}")
    if fix:
        # masanın parası = işlem hesabındaki payı (phys) + fon hesabında ona ayrılan; ikisi de borsadakini aşamaz
        phys0, res0 = R.get("phys", 0.0), max(0.0, R["cash"] - R.get("phys", 0.0))
        phys1, res1 = min(max(0.0, phys0), usdt), min(res0, fund)
        cash1 = min(R["cash"], phys1 + res1)
        if phys1 < phys0 - 0.05:
            R["phys"] = round(phys1, 6)
            fixed.append(f"işlem hesabında {usdt:.2f} USDT var (kayıtta {phys0:.2f})")
        if cash1 < R["cash"] - 0.05:
            d = R["cash"] - cash1  # para borsadan çıkmış (çekim / elle aktarım): kâr/zarar sayılmaz, başlangıç da düşer
            R["cash"] = round(cash1, 6)
            R["start"] = round(R["start"] - d, 2)
            R["eq"] = round(R.get("eq", 0.0) - d, 2)
            _out(R, ts, d, "USDT borsadaki hesaplarda yok")
            fixed.append(f"boştaki para {cash1 + d:.2f} → {cash1:.2f} USDT")
    for f_ in _hand_adopt(R, bal, r.get("hpx") or {}, usdt, ts, r.get("hfills") or []):
        fixed.append(f_)
    free = max(0.0, fund - max(0.0, R["cash"] - R.get("phys", 0.0)))  # fon hesabında hiçbir masaya ayrılmamış USDT
    R["recon"] = {"ts": ts, "items": items, "usdt": round(usdt, 2), "fund": round(fund, 2), "free": round(free, 2), "fixed": fixed, "force": bool(r.get("force"))}
    if fixed:
        _note(R, "info", ("Borsayla eşleştirildi: " if r.get("force") else "Kayıt borsaya göre düzeltildi (para/coin borsadan çıkmış): ") + "; ".join(fixed), ts)
    elif r.get("force"):
        _note(R, "info", "Borsayla eşleştirildi: kayıt borsayla aynı", ts)


def _sold_fills(fills, inst, since_ms):
    """Borsanın son dolumlarında bu paritede `since_ms`'ten sonraki satışlar: (miktar, tutar USDT)."""
    q = v = 0.0
    for f in fills or []:
        try:
            if f.get("instId") == inst and f.get("side") == "sell" and int(f.get("ts") or f.get("fillTime") or 0) >= since_ms:
                sz, px = float(f.get("fillSz") or 0), float(f.get("fillPx") or 0)
                q += sz
                v += sz * px
        except (TypeError, ValueError):
            continue
    return q, v


def _hand_sale(R, inst, pos, mine, ex, usdt, ts, fills=None):
    """Borsada elle satış / dönüştürme: coin kayıttakinden az ve işlem hesabındaki USDT masanın payından en az satışın
    değeri kadar fazlaysa coin satılmıştır: satış "borsadan satıldı" etiketiyle kayda geçer (sonuç kâr/zarara girer),
    para masada kalır ve bot onunla devam eder. USDT artmadıysa False (eski yol: coin masadan çıkmış sayılır)."""
    with _LOCK:
        px = (_SNAP.get("bid") or {}).get(inst) or 0.0
    gone_q = mine - max(0.0, ex)
    got = gone_q * px
    if px <= 0 or got < 0.5 or usdt - R.get("phys", 0.0) < got * 0.8:
        return False
    # 1.183.2: işlem hesabındaki USDT'nin geri kalanı Futures masasının da olabilir; nakit farkı satış kanıtı değildir.
    # Borsanın satış dolumları kaybolan miktarı karşılamıyorsa (çekim / fona aktarım) satış sayılmaz (eski yol: masadan çıktı)
    # pencere: kademenin alımından (ya da botun bu paritedeki son satışından) sonra — botun kendi satışı kanıt sayılmasın
    since = int(max([min([l.get("ts") or ts for l in pos["lots"]])]
                    + [t.get("ts") or 0 for t in R.get("trades", [])[-60:] if t.get("inst") == inst and t.get("side") == "SAT"]))
    fq, fv = _sold_fills(fills, inst, since)
    if fills is None or fq < gone_q * 0.8:
        return False
    if fq > 0:
        got = gone_q * (fv / fq)  # gerçek satış fiyatıyla
    share = min(1.0, gone_q / mine)
    lots = list(pos["lots"])
    if share >= 0.98:
        _book_sell(R, inst, lots, got, px, "borsadan satıldı (Masal'dan satılmadı)", ts)
    else:
        cost = sum(l["cost"] for l in lots) * share
        pnl = got - cost
        _rp(R, pnl)
        R["cash"] = round(R["cash"] + got, 6)
        R["stats"]["sells"] += 1
        for l in lots:
            l["qty"] *= 1 - share
            l["cost"] *= 1 - share
        R["trades"].append({"ts": ts, "inst": inst, "sym": inst.split("-")[0], "side": "SAT", "price": px, "usd": round(got, 2),
                            "pnl": round(pnl, 2), "pct": round(pnl / cost * 100, 1) if cost else 0,
                            "reason": f"borsadan kısmen satıldı (%{share * 100:.0f}, Masal'dan satılmadı)"})
        R["trades"] = R["trades"][-300:]
        _note(R, "exit", f"SAT {inst.split('-')[0]} %{share * 100:.0f} {config.usdt(got)} · {config.usdt(pnl, True)} · borsadan satıldı", ts)
    t = R["trades"][-1]
    t["hand"], t["est"] = True, True
    R["phys"] = round(R.get("phys", 0.0) + got, 6)  # satış parası işlem hesabında: masanın payı
    return True


def _fill_avg(fills, inst, qty, side="buy"):
    """Son dolumlardan bu miktarı karşılayan ortalama fiyat. Yetmezse None (katılma anı fiyatına düşülür)."""
    got = cost = 0.0
    for f in fills or []:
        if f.get("instId") != inst or f.get("side") != side:
            continue
        q, px = float(f.get("fillSz") or 0), float(f.get("fillPx") or 0)
        if q <= 0 or px <= 0:
            continue
        take = min(q, max(0.0, qty - got))
        got += take
        cost += take * px
        if got >= qty * 0.95:
            return cost / got
    return None


def _hand_adopt(R, bal, hpx, usdt, ts, fills=None):
    """Borsada elle alınan / dönüştürülen coin (işlem hesabında olup kayıtta olmayan) masaya katılır: "borsadan alındı"
    etiketiyle kademe olarak yazılır, borsa stopu kurulur ve bot kendi kuralıyla yönetir. Maliyet borsa dolum fiyatı
    bulunursa odur; yoksa katıldığı andaki fiyattır ve kayıtta açıkça yazılır. Masanın payı (phys) işlem hesabındaki
    USDT'den fazlaysa alım masanın parasıyla yapılmıştır (nakit o kadar düşer); kalanı dışarıdan gelmiştir (başlangıç
    artar, kâr sayılmaz). Aktarım sürerken ya da hand_sync kapalıyken yok. SOL ve diğer STABLE coinler katılmaz
    (Simya aktarımı Global'de SOL tutar)."""
    out = []
    if HAND["busy"] or HAND.get("off") or R.get("halt") or not hpx:
        return out
    recent = {t.get("inst") for t in R.get("trades", [])[-40:] if (t.get("ts") or 0) >= ts - 900_000}
    for b, px in hpx.items():
        if b in STABLE or b in HAND_CASH:
            continue
        inst = f"{b}-USDT"
        q = float(bal.get(b) or 0)
        px = float(px or 0)
        v = q * px
        if inst in R["positions"]:
            q -= sum(l["qty"] for l in R["positions"][inst]["lots"])  # elde olan coine elle ekleme: yalnız fazlası
            v = q * px
        if v < HAND_MIN or inst in (R.get("pending") or {}) or inst in recent:
            continue
        fill = _fill_avg(fills, inst, q)
        est = fill is None
        if fill:
            px, v = fill, q * fill
        use = min(v, max(0.0, R.get("phys", 0.0) - usdt))  # masanın payı borsadakini aşıyor: alım bu parayla yapıldı
        R["phys"] = round(R.get("phys", 0.0) - use, 6)
        R["cash"] = round(R["cash"] - use, 6)
        if v - use > 0.01:
            R["start"] = round(R["start"] + v - use, 2)
            R["eq"] = round(R.get("eq", 0.0) + v - use, 2)
        pos = R["positions"].setdefault(inst, {"lots": [], "ts": ts})
        pos["lots"].append({"qty": q, "entry": px, "cost": round(v, 6), "ts": ts, "hand": True, "est": est})
        pos["hand"] = True
        why = "borsadan alındı (Masal'dan alınmadı)" + (" · maliyet katılma anı fiyatı" if est else " · maliyet borsa dolum fiyatı")
        R["trades"].append({"ts": ts, "inst": inst, "sym": b, "side": "AL", "price": px, "qty": q, "usd": round(v, 2),
                            "reason": why, "hand": True, "est": est})
        R["trades"] = R["trades"][-300:]
        _note(R, "buy", f"AL {b} {config.usdt(v)} · {why}; masaya katıldı, bot kendi kuralıyla yönetir", ts)
        out.append(f"{b} borsadan alınmış, masaya katıldı")
    return out


def _book_fired(R, inst, f, ts):
    """13: borsadaki stop tetiklendi (coin borsada satıldı): satış kayda geçer. Aynı tetiklenme iki kez sayılmaz."""
    seen = R.setdefault("gfired", [])
    if f.get("aid") and f["aid"] in seen:
        return
    if f.get("aid"):
        seen.append(f["aid"])
        R["gfired"] = seen[-30:]
    sym = inst.split("-")[0]
    R["phys"] = R.get("phys", 0.0) + f["got"]
    PHYS["adj"] = PHYS.get("adj", 0.0) + f["got"]
    PHYS["n"] = PHYS.get("n", 0) + 1  # futures bu turda okuduğu bakiyeyi kullanmaz (pay değişti)
    pos = R["positions"].get(inst)
    if not pos or f["done"] <= 0:
        R["cash"] = round(R["cash"] + f["got"], 6)
        _note(R, "risk", f"{sym}: borsa stopu sattı ({f['got']:.2f} USDT); kayıtta coin yoktu, nakde eklendi", ts)
        return
    tot = sum(l["qty"] for l in pos["lots"])
    k = min(1.0, f["done"] / tot) if tot else 1.0
    lots = list(pos["lots"])
    if k < 0.98:  # kısmi: her kademenin satılan kısmı kapanır, kalanı kayıtta durur
        parts = []
        for l in lots:
            part = {"qty": l["qty"] * k, "entry": l["entry"], "cost": l["cost"] * k, "ts": l["ts"], "part": 1}
            l["qty"] *= 1 - k
            l["cost"] *= 1 - k
            pos["lots"].append(part)
            parts.append(part)
        lots = parts
    _book_sell(R, inst, lots, f["got"], f["px"], "Borsa stopu", ts, f.get("fee"))
    _note(R, "risk", f"{sym}: borsadaki stop tetiklendi, {f['done']:.6g} {sym} {f['px']:.6g} fiyattan satıldı", ts)


_BOOT = int(time.time() * 1000)  # bu oturumun başlangıcı: önceki oturumdan kalan yarım iş tanınır


def _guard_want(c, pos, bid=None):
    """13: borsada durması gereken stop (miktar, tetik fiyatı): bütün kademeler, botun zarar sınırının %1 altı.
    1.219.0: masada Al-kaç açıksa sınır Al-kaç'ın zarar yüzdesidir (alkac.stop_px: hemen altı). Anlık fiyat bilinmiyor
    ya da o yeri geçmişse masanın kendi sınırı döner, üçüncü değer True olur: duran stop yerinde kalır, satışı bot yapar."""
    q = sum(l["qty"] for l in (pos or {}).get("lots", []))
    if q <= 0:
        return None
    avg = sum(l["cost"] for l in pos["lots"]) / q
    old = avg * (1 - c["stop"]) * (1 - GUARD_GAP)  # ücret yuvarlaması: borsadaki miktarı aşmasın
    if not alkac.live(c.get("_state"), "global"):
        return (q * 0.999, old)
    ak = alkac.stop_px("global", avg)
    return (q * 0.999, ak) if bid and bid > ak * 1.0005 else (q * 0.999, old, True)


def _guard_sync(R, c, ts, bid=None):
    """Elde coin varken borsada da stop dursun (bot kapalıyken de çalışır); miktar/fiyat değişince güncellenir.
    bid: anlık alış fiyatları. Al-kaç açılınca / kapanınca ya da zarar yüzdesi değişince stop yeni yerine taşınır."""
    ak = alkac.live(c.get("_state"), "global")
    G, P, cool = R.setdefault("guard", {}), R.setdefault("gpend", {}), R.setdefault("gcool", {})
    for inst in [i for i, p in P.items() if p["ts"] < _BOOT]:
        # önceki oturumda yarım kalan iş: konmuş olabilecek stop kimliğiyle tanınır, sonraki adımda kaldırılır/yenilenir
        # yerinde taşınırken kalan işte eski stop borsada olabilir: onun kimliği de tutulur (was)
        p = P.pop(inst)
        G[inst] = {"id": None, "cl": p["gcl"], "qty": -1.0, "px": -1.0, **({"was": p["old"]} if p.get("old") else {})}
    for inst in sorted(set(G) | set(R["positions"])):
        if inst in R["pending"] or inst in P or cool.get(inst, 0) > ts:
            continue
        pos = R["positions"].get(inst)
        want = _guard_want(c, pos, (bid or {}).get(inst))
        keep = bool(want and len(want) > 2)  # Al-kaç yerine taşınamıyor: duran stop kalır
        want = want and want[:2]
        if want and inst not in _INST:
            continue  # emir ölçüleri henüz okunmadı
        lot_sz, min_sz = _INST.get(inst, (0, 0))
        if want and (_floor(want[0], lot_sz) <= 0 or (min_sz and _floor(want[0], lot_sz) < min_sz)):
            want = None  # en küçük emrin altında: borsada stop konamaz (bot kendi stopuyla korur)
        g = G.get(inst)
        if not g and not want:
            continue
        if (g and want and abs(g["qty"] - want[0]) <= max(lot_sz, want[0] * 0.005)
                and ((keep and g["px"] > 0) or abs(g["px"] - want[1]) <= want[1] * (0.0005 if ak else 0.003))):
            continue
        gcl = GUARD_CL + os.urandom(12).hex()
        P[inst] = {"ts": ts, "gcl": gcl, **({"old": g.get("id") or g["was"]} if g and (g.get("id") or g.get("was")) else {})}
        _start_worker()
        _Q.put({"act": "guard", "inst": inst, "old": dict(g) if g else None, "want": want, "gcl": gcl, "keep": keep})


def _start_worker():
    if _W["t"] is None or not _W["t"].is_alive():
        _W["t"] = threading.Thread(target=_work, daemon=True)
        _W["t"].start()


def _apply_results(R):
    with _LOCK:
        res, _RES[:] = list(_RES), []
    for r in res:
        inst, ts = r["inst"], int(time.time() * 1000)
        if r.get("act") == "recon":
            _recon_apply(R, r, ts)
            continue
        if r.get("act") == "ret":
            if r.get("unk") and R.get("ret"):
                R["ret"].update(q=0, ts=ts)  # sonucu belirsiz: kayıt durur, 1 dk sonra aynı kimlikle sorulur
                R["ret"]["n"] = R["ret"].get("n", 0) + 1
                if R["ret"]["n"] == 1:
                    _note(R, "risk", f"Fon hesabına aktarımın sonucu belli değil, kimlikle yeniden sorulacak: {r.get('fail') or ''}", ts)
                continue
            R.pop("ret", None)
            if r.get("ok"):
                R["phys"] = round(max(0.0, R.get("phys", 0.0) - r["amt"]), 6)
                _note(R, "info", f"İşlem hesabından fon hesabına {r['amt']:.2f} USDT geri döndü (bütçe düştü)", ts)
            else:
                R["ret_cool"] = ts + 300_000
                _note(R, "risk", f"İşlem hesabından fon hesabına aktarılamadı, 5 dk sonra yeniden denenecek: {r.get('fail') or ''}", ts)
            continue
        if r.get("act") == "guard":
            G = R.setdefault("guard", {})
            R.setdefault("gpend", {}).pop(inst, None)
            _GPLACED.discard(r.get("gcl"))  # sonuç kayda geçti: bundan sonra stopu kayıt tanır (kayıtsız kalırsa sahipsizdir)
            if r.get("ok") and r.get("fired"):
                G.pop(inst, None)
                _book_fired(R, inst, r["fired"], ts)
            elif r.get("ok"):
                if r.get("guard"):
                    G[inst] = r["guard"]
                    if r.get("back"):  # yeni yer reddedildi, stop eski yerinde: 5 dk sonra yeniden denenir
                        R.setdefault("gcool", {})[inst] = ts + 300_000
                else:
                    G.pop(inst, None)
            else:
                if r.get("yer") and inst in G:
                    G[inst]["px"] = -1.0
                # stop konamadı/kaldırılamadı: 5 dk sonra yeniden denenir (eski kayıt durur: kaldırma yeniden denenir)
                R.setdefault("gcool", {})[inst] = ts + (20_000 if r.get("bare") else 300_000)
                if ts - (R.get("gerr_ts") or {}).get(inst, 0) > 3600_000:
                    R.setdefault("gerr_ts", {})[inst] = ts
                    _note(R, "risk", f"{inst.split('-')[0]}: borsa stopu güncellenemedi ({str(r.get('fail') or '')[:90]}); bot kendi stopuyla korur", ts)
            continue
        if ((R["pending"].get(inst) or {}).get("job") or {}).get("cl") != r.get("cl"):
            continue  # bu emrin sonucu zaten işlendi (ör. kimlikle sorgu ve asıl yanıt ikisi de geldi)
        sym = inst.split("-")[0]
        if r.get("act") == "sell" and (r.get("gdrop") or r.get("fired")):
            R.setdefault("guard", {}).pop(inst, None)  # satıştan önce borsa stopu kalktı (ya da tetiklenmişti)
        if r.get("moved"):  # fon hesabından geçen para emrin sonucundan bağımsız olarak işlem hesabındadır
            R["phys"] = R.get("phys", 0.0) + r["moved"]
            _note(R, "info", f"Fon hesabından işlem hesabına {r['moved']:.2f} USDT geçti", ts)
        if r.get("unsure"):
            # Emir verilmiş olabilir ama sonucu öğrenilemedi (bağlantı): kayıt beklemede kalır (bu coinde yeni emir yok),
            # emir 30 sn sonra kendi kimliğiyle yeniden sorulur. Eskiden "hata" sayılıp bırakılıyordu: dolmuş alım
            # kayıtsız kalıyor ve 1 dk sonra aynı alım ikinci kez veriliyordu.
            p = R["pending"][inst]
            p["ts"] = ts - 60_000
            p.pop("asked", None)
            if not p.get("unsure"):
                p["unsure"] = 1
                _note(R, "risk", f"{sym}: emrin sonucu öğrenilemedi (bağlantı); borsadan doğrulanacak, emir iki kez verilmez", ts)
            continue
        R["pending"].pop(inst, None)
        if not r.get("ok") and not r.get("gone"):
            # başarısız emir her turda (2-3 sn) yeniden denenmesin: 1 dk (USDT yoksa 5 dk) bekler
            # borsanın en küçük emir tutarının altında kalan alım her dakika yeniden denenmesin: 30 dk bekler
            small = bool(re.search(r"minimum (order )?(amount|size)|less than the minimum|51020", str(r.get("fail") or ""), re.I))
            R.setdefault("cool", {})[inst] = ts + (300_000 if r.get("nousd") else 1_800_000 if small else 60_000)
        if r["act"] == "buy":
            if r.get("ok"):
                R["phys"] = R.get("phys", 0.0) - r["cost"]
                _book_buy(R, inst, r["qty"], r["cost"], r["px"], r["why"], ts, r.get("fee"))
                from . import haber
                w = haber.buy_warn(inst)  # haber "yalnız uyarı" modunda kötü haberli coin alındı: günlüğe (bildirim ana turda, bir kez)
                if w:
                    _note(R, "info", w, ts)
            elif r.get("gone"):
                pass
            elif r.get("nousd"):
                if ts - R.get("nousd_ts", 0) > 3600_000:
                    R["nousd_ts"] = ts
                    _note(R, "risk", f"ENGEL {sym}: {r['fail']}", ts)
            else:
                _note(R, "risk", f"HATA alım {sym}: {r['fail']}", ts)
        else:
            pos = R["positions"].get(inst)
            lots = [l for l in (pos or {}).get("lots", []) if l["ts"] in r["lot_ts"]]
            if r.get("ok") and r.get("fired"):
                _book_fired(R, inst, r["fired"], ts)
            elif r.get("ok") and pos:
                rest = sum(l["qty"] for l in lots) * (1 - r["ratio"]) * (r.get("px") or 0)
                if r["ratio"] < 0.999 and rest >= 1.0:  # kısmi doldu: her kademenin satılan kısmı kapanır, kalanı kayıtta durur
                    # (kalan 1 USDT'nin altındaysa satılamayan küsurattır: kademe bütün kapanır, kayıtta artık bırakılmaz)
                    k, parts = r["ratio"], []
                    for l in lots:
                        part = {"qty": l["qty"] * k, "entry": l["entry"], "cost": l["cost"] * k, "ts": l["ts"], "part": 1}
                        l["qty"] *= 1 - k
                        l["cost"] *= 1 - k
                        pos["lots"].append(part)
                        parts.append(part)
                    lots = parts
                R["phys"] = R.get("phys", 0.0) + r["got"]
                _book_sell(R, inst, lots, r["got"], r["px"], r["why"], ts, r.get("fee"))
            elif r.get("gone"):
                pass
            elif r.get("dust") and pos:
                for l in lots:
                    pos["lots"].remove(l)
                if not pos["lots"]:
                    del R["positions"][inst]
                _note(R, "risk", f"{sym}: {r['fail']}; kayıttan düşüldü", ts)
            elif pos and not r.get("ok"):
                _note(R, "risk", f"HATA satış {sym}: {r['fail']} (yeniden denenecek)", ts)


# Global spot'un işlem hesabındaki USDT'si: futures masası kendi bakiyesinden bunu düşer.
# busy / n: emir sürerken (ve sonucu kayda geçene kadar) "v" borsadaki gerçek paydan farklıdır (alımda USDT çıkmış ama
# v henüz düşmemiştir); futures masası o sırada okuduğu bakiyeyi kullanmaz. n her yeni emirde artar (okuma sırasında
# başlayıp biten emir de fark edilsin).
PHYS = {"v": 0.0, "busy": True, "n": 0, "adj": 0.0}  # 1.183.2: açılışta, Global spot kaydı okunana kadar "meşgul" (nakdi boş sanılmasın)
HAND_CASH = set(STABLE) | {"TRY", "USD"}  # nakit + SOL: elle katılıma alınmaz (SOL Simya aktarımında geçiş parası)
HAND_MIN = 5.0  # USDT: işlem hesabında olup kayıtta olmayan coin bu değerin üstündeyse masaya katılır
HAND = {"busy": False}  # aktarım sürüyor (SOL / USDT geçişte): elle alım katılmaz, geçişteki para masaya alınmasın


def _hand_busy(X0):
    """Aktarım gerçekten sürüyor mu? Bitmiş / başarısız işler 7 gün kayıtta durur; onlar meşgul sayılmaz.
    Son aktarım kaydından sonra 10 dk pay bırakılır (geçişteki SOL / USDT masaya alınmasın)."""
    X0 = X0 or {}
    if any((j.get("stage") or "") not in ("done", "failed") for j in (X0.get("jobs") or [])):
        return True
    lastx = max([l[0] for l in (X0.get("log") or [])[-5:] if isinstance(l, (list, tuple)) and l] + [0])
    return time.time() * 1000 - float(lastx or 0) < 600_000
# adj: borsa stopunun sattığı ve sonradan kayda geçen USDT (toplam). Tetiklenmeyle kayda geçiş arasında bu para işlem
# hesabında sahipsiz durur; kayda geçince futures'ın bakiyesi o kadar düşer. Futures bu düşüşü "hesaptan para çıktı"
# sanmasın diye farkı adj ile ayırır.
FUNDRES = {"v": 0.0}  # Global spot'un fon hesabında bekleyen (henüz kullanmadığı) parası: elle aktarımlar buna dokunmaz


def _send(R, acts):
    _start_worker()
    if acts:
        PHYS["busy"], PHYS["n"] = True, PHYS["n"] + 1  # emir sıraya girmeden önce: futures bu sırada okuduğu bakiyeyi kullanmaz
    free = R.get("phys", 0.0) - sum(p["job"].get("amt", 0) for p in R["pending"].values() if p["act"] == "buy")
    ts = int(time.time() * 1000)
    for a in acts:
        inst = a[1]
        cl = "g" + os.urandom(11).hex()
        if a[0] == "buy":
            job = {"act": "buy", "inst": inst, "amt": a[2], "why": a[3], "cl": cl, "phys": round(max(0.0, free), 6)}
            free -= a[2]
        else:
            g = (R.get("guard") or {}).get(inst)
            job = {"act": "sell", "inst": inst, "lots": [dict(l) for l in a[2]], "lot_ts": [l["ts"] for l in a[2]],
                   "why": a[3], "cl": cl, "guard": dict(g) if g else None}
        R["pending"][inst] = {"ts": ts, "act": a[0], "job": job}  # kayıtta durur: bot yeniden başlarsa emir kimlikle sorulur
        _Q.put(job)


# ---------- tur ----------
def _mark(G, snap, ts):
    px = snap["bid"]
    eq = _equity(G, px)
    if not G["equity"] or ts - G["equity"][-1][0] >= 15 * 60000:
        G["equity"].append([ts, round(eq, 2)])
        G["equity"] = G["equity"][-700:]
    G["eq"] = round(eq, 2)


def manual_sell(state, inst):
    """Uygulamadan elle sat: o coinin bütün kademeleri satılır (gerçek masada emirle)."""
    G = state.get("gspotr")
    if not G or inst not in G["positions"] or inst in G["pending"]:
        return
    with _LOCK:
        b = _SNAP["bid"].get(inst)
    if not b:
        return
    _send(G, [("sell", inst, list(G["positions"][inst]["lots"]), "elle satıldı", b)])


def manual_buy(state, S, inst, amt=None):
    """Uygulamadan elle al: tutar verilmezse sıradaki kademe tutarı. Masanın bütün güvenlik kuralları geçerli
    (kara liste, futures kısa çakışması, nakit, kullanım payı, coin ve kademe sınırı, zarar durdurması)."""
    c = cfg_of(S)
    G = state.get("gspotr")
    ts = int(time.time() * 1000)
    if not G:
        return
    inst = inst if inst.endswith("-USDT") else f"{inst}-USDT"
    sym = inst.split("-")[0]

    def no(why):
        _note(G, "risk", f"{sym}: elle alım yapılmadı · {why}", ts)
    if not (c["real"] and c["on"]):
        from . import global_yen
        return no("Global yenileyici masayı yeni alıma kapalı tutuyor" if c["on"] and global_yen.managing(S.get("gspot") or {})
                  else "gerçek masa kapalı")
    if G.get("halt"):
        return no(G["halt"])
    if S.get("paused"):
        return no("bot beklemede")
    if port.stopped(state):
        return no(port.why(state))
    if config.banned("gspot", inst):
        return no("kara listede")
    if inst in _fut_short(state):
        return no("vadeli bir masa bu coinde KISA; ters pozisyon açılmaz")
    if inst in G["pending"]:
        return no("önceki emri sürüyor")
    with _LOCK:
        a = _SNAP["ask"].get(inst)
    if not a:
        return no("fiyat alınamadı")
    pos = G["positions"].get(inst)
    n = len(pos["lots"]) if pos else 0
    if n >= c["max_lots"]:
        return no(f"en çok {c['max_lots']} kademe")
    with _LOCK:
        rows = list(_SNAP["c"].get(inst) or [])
    t = _target(c, rows, pos) if len(rows) >= WARM else None
    if not t or a > t:  # 3: fiyat bot hedefinin üstündeyse elle alım da yapılmaz ("yine de al" yok)
        return no("fiyat bot hedefinin üstünde" + (f" ({a:.6g} > {t:.6g})" if t else " (hedef yok)"))
    if not pos and len(G["positions"]) >= c["max_coins"]:
        return no(f"en çok {c['max_coins']} coin")
    try:
        amt = float(amt) if amt else lot_size(c, G["start"], n, float(G.get("lot_k") or 1.0))
    except (TypeError, ValueError):
        return no("tutar okunamadı")
    if amt < MIN_ORDER:
        return no(f"tutar {amt:.2f} USDT; en az {MIN_ORDER} USDT olmalı")
    room = c["use"] * G["start"] - _used(G)
    amt = round(min(amt, G["cash"], room), 2)
    if amt < MIN_ORDER:
        return no(f"kullanılabilir para {MIN_ORDER} USDT'nin altında")
    _send(G, [("buy", inst, amt, f"elle · {n + 1}. kademe", a)])


def _with_add(c, S, add):
    """Otomatik bölüştürmeyle eklenen tutar (transfer.split_add) bütçeye katılır; zarar sınırı bütçeyle aynı oranda
    büyür (bütçe ayarı 0 ise otomatik kuraldaki oran). Böylece para eklendikçe sınır oransal olarak küçülmez."""
    c["add"] = add
    if add > 0:
        if c["budget"] > 0:
            c["max_loss"] = round(c["max_loss"] * (c["budget"] + add) / c["budget"], 2)
        elif (S.get("gspot") or {}).get("auto", True) is not False:
            from . import settings
            c["max_loss"] = round(max(c["max_loss"], settings.GSPOT_MAX_LOSS * add), 2)
    return c


def step(state, S, N=None):
    from . import transfer
    c = _with_add(cfg_of(S), S, transfer.split_add(state, S, "gs"))
    P = state.get("gspot")
    R = state.get("gspotr")
    X0 = state.get("xfer") or {}
    HAND["busy"] = _hand_busy(X0)  # yalnız süren iş veya son aktarımdan sonraki 10 dk
    HAND["off"] = (S.get("gspot") or {}).get("hand_sync") is False
    PHYS["v"] = max(0.0, (R or {}).get("phys", 0.0))  # futures masası her eşitlemede bunu kendi bakiyesinden düşer
    PHYS["busy"] = bool((R or {}).get("pending") or _ret_live(R or {}))
    # gerçek masa açıkken fon hesabında onun için ayrılan: boştaki nakdi − işlem hesabına geçirdiği
    FUNDRES["v"] = max(0.0, (R or {}).get("cash", 0.0) - PHYS["v"]) if (R and c["real"]) else 0.0
    if R and c["real"] and c["add"] > 0:
        # Otomatik bölüştürmeyle eklenip henüz nakde yazılmamış pay da ayrılır: bu tur aşağıda erken biterse (fiyatlar
        # henüz okunmadı / masa kapalı) futures masası o parayı boşta sanıp kendi eksiğine çekmesin
        FUNDRES["v"] += max(0.0, min(c["add"], c["budget"] + c["add"] - R.get("wd_off", 0.0) - R.get("funded", R["start"])))
    if not c["on"] and not (R and (R["positions"] or R["pending"] or R.get("gpend"))):
        # (masa kapatılırken sonucu beklenen emir / borsa stopu işi varsa tur sürer: dolan alım kayda geçmeden bırakılırsa
        # coin kayıtsız ve stopsuz kalır, masanın işlem hesabındaki payı da yanlış kalıp futures bakiyesini bozardı)
        return
    if not P or not P.get("scan"):
        # deneme masası kaldırıldı: bu kayıt yalnız tarama sonucunu (alım adayları) taşır, sanal işlem yapmaz
        P = state["gspot"] = new_state(0.0)
        P["scan"] = True
    held = set(P["positions"]) | set((R or {}).get("positions") or {})
    _kick(held, c["coins"])
    with _LOCK:
        snap = {"ts": _SNAP["ts"], "bid": dict(_SNAP["bid"]), "ask": dict(_SNAP["ask"]), "uni": list(_SNAP["uni"]),
                "c": dict(_SNAP["c"]), "err": _SNAP["err"]}
    if not snap["ts"]:
        return
    ts = int(time.time() * 1000)
    # Alım adayları gerçek masanın elindekilere göre (eldeki coinin bir sonraki kademesi)
    if c["on"]:
        P["watch"] = watch(R or P, c, snap, _fut_short(state))
        P["err"] = snap["err"]
    # Gerçek masa
    if c["real"] and not R and _ex().ok:
        R = state["gspotr"] = new_state(c["budget"])
        R["funded"] = c["budget"]
        _note(R, "info", f"Gerçek Global spot masası açıldı · bütçe {config.usdt(c['budget'])}", ts)
    if R:
        from datetime import datetime, timedelta, timezone
        gates.day_roll(R, datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d"), R["trades"], FEE, "usd")
        _apply_results(R)
        if c["real"] or R["positions"]:
            recon(R)
        for inst, p in list(R["pending"].items()):
            if ts - p["ts"] > 90_000 and _Q.empty() and not p.get("asked"):
                # sonucu gelmeyen istek (ör. bot yeniden başladı): emir kendi kimliğiyle borsada aranır
                p["asked"] = ts
                _start_worker()
                _Q.put({**p["job"], "check": True})
            elif p.get("asked") and ts - p["asked"] > 120_000:
                # sorgunun yanıtı gelmedi (ör. bot o sırada yeniden başladı): emir doğrulanmadan kayıt bırakılmaz,
                # yeniden sorulur (borsa "emir yok" ya da "doldu" diyene kadar bu coinde yeni emir verilmez)
                p.pop("asked", None)
        _budget(R, c, ts)
        _ret_excess(R, ts)
        _ledger(R, ts)
        eq = _equity(R, snap["bid"])
        if c["reset"] and c["reset"] != R.get("reset", 0) and "reset" not in R and ts - c["reset"] > 600_000:
            # Ayardaki istek bu kayıttan eski (1.114–1.160 arasında "reset" ayarı bota hiç ulaşmıyordu; bkz. settings.DEFAULTS):
            # eski bir basış şimdi durmuş masayı kendiliğinden açmasın, yalnız görüldü sayılır. Yeni basış aşağıda işlenir.
            R["reset"] = c["reset"]
        if c["reset"] and c["reset"] != R.get("reset", 0):
            # 8: elle yeniden başlatma (Ayarlar › Global spot): o ana kadarki kayıp sayılmaz, sınır yeniden başlar
            R["reset"], R["halt"] = c["reset"], ""
            R["loss_off"] = round(max(0.0, R["start"] - eq), 2)
            _note(R, "info", "Global spot yeniden başlatıldı; kayıp sayacı sıfırlandı", ts)
        if R.get("loss_off"):  # yeniden başlatmada sayılmayan kayıp, fiyat toparlandıkça azalır (geri gelen kayıp yine sayılır)
            R["loss_off"] = round(min(R["loss_off"], max(0.0, R["start"] - eq)), 2)
        if not R["halt"] and eq <= R["start"] - R.get("loss_off", 0.0) - c["max_loss"]:
            # 8: zarar sınırı dolunca masa kendiliğinden açılmaz (fiyat geri gelse de); yalnız elle yeniden başlatılır
            R["halt"] = f"toplam zarar {config.usdt(c['max_loss'], nd=0)} sınırına ulaştı; yeni alım yok"
            _note(R, "risk", "DUR: " + R["halt"], ts)
            if N:
                N.add("alerts", "Global spot: yeni alım durdu", R["halt"].capitalize() + ". Eldeki coinler kurallarıyla satılır; Ayarlar › Global spot › Yeniden başlat ile açılır.", 4, ["warning"])
        # Trend avcısı: canlı alım yalnız bu masanın geçmiş testi artıdaysa açık (bot.trend.gate); karar kayıtta durur
        try:
            on, why, bt, trail = trend.gate(trend.mode_of(S), trend.bt_read(), "gspot")
        except Exception as e:
            on, why, bt, trail = False, "Trend avcısı denetimi yapılamadı", None, trend.TRAIL
            print("Trend avcısı (Global) denetimi yapılamadı:", e)
        A = R.get("avci") or {}
        if A.get("on") != on or A.get("why") != why:
            _note(R, "info", f"Trend avcısı {'açık' if on else 'kapalı'}: {why}", ts)
        if A != {"on": on, "why": why, "bt": bt, "trail": trail}:
            R["avci"] = {"on": on, "why": why, "bt": bt, "trail": trail}
        c["avci_on"], c["avci_trail"] = on, trail
        c["_state"] = state
        can = c["real"] and not R["halt"] and not S.get("paused") and not (isinstance(state.get("port"), dict) and state["port"].get("hold"))
        if alkac.live(state, "global"):
            from . import alkac_trade
            alkac_trade.durum("Global", "" if can else "masa kapalı" if not c["real"] else "zarar sınırı durdurdu" if R["halt"] else "duraklatıldı ya da portföy freni")
        acts = decide(R, c, snap, R["start"], can, ts, _fut_short(state))
        if acts:
            _send(R, acts)
        _guard_sync(R, c, ts, snap["bid"])
        _mark(R, snap, ts)
        R["watch"] = None
        _tell(R, N)
        PHYS["v"] = max(0.0, R.get("phys", 0.0))
        PHYS["busy"] = bool(R["pending"] or _ret_live(R))  # sonuçlar kayda geçti, pay güncel: bekleyen emir yoksa bakiye yeniden güvenilir
        if c["real"]:
            # bütçe bu turda arttıysa (ör. otomatik bölüştürme) fon hesabındaki payı hemen ayrılır: aynı turda futures
            # masası o parayı boşta sanıp kendi eksiğine çekmesin
            FUNDRES["v"] = max(0.0, R["cash"] - PHYS["v"])


def _tell(R, N):
    """Gerçek masanın alım/satımları telefona bildirilir (borsa stopunun sattıkları dahil)."""
    for kind, text in R.pop("out", [])[-10:]:
        if N:
            loss = kind == "exit" and ("· −" in text or "· -" in text)  # yeni yazım "−0,72 USDT"; eski kayıt "-0.72$"
            N.add("trades", "Global spot · " + ("Al" if kind == "buy" else "Sat"), text, 4,
                  ["shopping_cart"] if kind == "buy" else ["chart_with_downwards_trend"] if loss else ["moneybag"])


def _ret_job(ex, job, res):
    """Çalışanda geri aktarım (işlem hesabı 18 → fon 6)."""
    # Kimlik (cid) iş boyunca aynı kalır: sonucu belirsiz aktarım önce kimlikle sorulur, yalnız borsada
    # kesin "yok / başarısız" ise aynı kimlikle yeniden gönderilir (aynı para iki kez taşınmaz).
    st = ex.move_state(job["cid"]) if job.get("check") else "none"
    if st == "success":
        res.update(ok=True)
    elif st in ("none", "failed"):
        try:
            ex.move("USDT", job["amt"], "18", "6", job["cid"])
            res.update(ok=True)
        except Exception as e:
            st2 = ex.move_state(job["cid"])
            res.update(ok=st2 == "success", unk=st2 not in ("success", "failed"), fail=str(e)[:120])
    else:
        res.update(ok=False, unk=True, fail="aktarımın sonucu henüz belli değil")


def _ret_live(R):
    """Süren (ya da sonucu henüz belirsiz) geri aktarım var mı? Varsa futures o sırada okuduğu bakiyeyi kullanmaz."""
    T = R.get("ret")
    return bool(T) and not T.get("dead")


def _ret_excess(R, ts):
    """Bütçe düşünce nakit, işlem hesabındaki payın (phys) altına inebilir: aradaki fazla USDT masanın değildir,
    fon hesabına geri gönderilir (orada "boşta" görünür, KASA'ya çekilebilir). Bekleyen emir varken yapılmaz."""
    T = R.get("ret")
    if T:
        # Süren ya da sonucu belirsiz aktarım: yeni aktarım başlamaz; aynı kimlikle sorulur (bot yeniden başladıysa
        # kuyruk boşalmıştır, kayıttaki iş 5 dk sonra yeniden kuyruğa girer). 30 dk belirsiz kalırsa durur, uyarı verir.
        if T.get("dead"):
            return
        if ts - (T.get("t0") or T.get("ts") or ts) > 1_800_000:
            T.update(dead=1, q=0)
            PHYS["busy"] = bool(R.get("pending"))
            _note(R, "risk", f"Fon hesabına {T['amt']:.2f} USDT aktarımının sonucu 30 dk'dır öğrenilemedi; otomatik geri aktarım durdu. "
                  "OKX'te Fon/İşlem bakiyesine bak; bütçeyi yeniden kaydedince yeniden denenir.", ts)
            return
        if ts - (T.get("ts") or 0) > (300_000 if T.get("q") else 60_000):
            _start_worker()
            T.update(q=1, ts=ts)
            _Q.put({"act": "ret", "inst": "RET-USDT", "amt": T["amt"], "cid": T["cid"], "check": 1})
        return
    ex = round(R.get("phys", 0.0) - max(0.0, R.get("cash", 0.0)), 2)
    if ex < 0.5 or R.get("pending") or R.get("ret") or ts < R.get("ret_cool", 0):
        return
    _start_worker()
    PHYS["busy"], PHYS["n"] = True, PHYS["n"] + 1  # futures o sırada okuduğu bakiyeyi kullanmaz
    cid = "gr" + os.urandom(8).hex()
    R["ret"] = {"amt": ex, "ts": ts, "t0": ts, "cid": cid, "q": 1}
    _Q.put({"act": "ret", "inst": "RET-USDT", "amt": ex, "cid": cid})


def _budget(R, c, ts):
    """Bütçe ayarı masaya yansır: fark nakde eklenir / nakitten düşülür (kâr/zarar değişmez)."""
    # aktarımda masanın parasından gönderilen kısım bütçeden düşülür; bütçe ayarı değişince sıfırlanır
    if R.get("budget_set") is not None and abs(c["budget"] - R["budget_set"]) > 0.005:
        R["wd_off"] = 0.0
        if (R.get("ret") or {}).get("dead"):
            R["ret"].update(dead=0, t0=ts, ts=0, q=0)  # takılı aktarım: bütçe yeniden kaydedildi, aynı kimlikle yeniden sorulur
    R["budget_set"] = c["budget"]
    budget = max(0.0, c["budget"] + c.get("add", 0.0) - R.get("wd_off", 0.0))  # add: otomatik bölüştürmeyle eklenen
    if c["real"] and abs(budget - R.get("funded", R["start"])) > 0.005:
        d = budget - R.get("funded", R["start"])  # bütçe değişti: fark nakde eklenir / nakitten düşülür
        # Masadan çıkmış para (eşleştirme / defter başlangıcı zaten düşürdü; "funded" eski tutarda kalır) ikinci kez
        # düşülmez: düşürme önce o çıkmış paradan (funded − başlangıç) karşılanır, yalnız kalanı
        # masadan alınır; o da en fazla masadaki nakit + coinlere yatırılan kadardır. Yoksa boş masada bütçeyi
        # düşürmek nakdi eksiye çeker ya da (bütçe masadaki paraya eşitlenirken) masadaki gerçek parayı da silerdi.
        have = max(0.0, R["cash"]) + sum(l["cost"] for p in R["positions"].values() for l in p["lots"])
        if d < 0:
            out = max(0.0, R.get("funded", R["start"]) - R["start"])
            d = max(min(0.0, d + out), -have)
        R["cash"] = round(R["cash"] + d, 6)
        R["start"] = round(R["start"] + d, 2)
        R["funded"] = budget
        _note(R, "info", f"Bütçe {config.usdt(budget)} oldu", ts)


def watch(G, c, snap, avoid=()):
    """Uygulama için: alım şartına en yakın coinler (fiyatın alım fiyatına uzaklığı, %)."""
    out = []
    for inst in snap["uni"]:
        if config.banned("gspot", inst):
            continue
        rows = snap["c"].get(inst) or []
        a = snap["ask"].get(inst)
        if len(rows) < WARM or not a:
            continue
        pos = G["positions"].get(inst)
        t = _target(c, rows, pos)
        if not t:
            continue
        gw = gate_why(G, c, snap, inst, rows)
        out.append({"i": inst, "p": a, "t": t, "g": round((a / t - 1) * 100, 2), "h": len(pos["lots"]) if pos else 0,
                    "f": not _entry_ok(c, rows, bool(pos)), "fs": inst in avoid, "k": gw[0] if gw else "", "kw": gw[1] if gw else ""})
    out.sort(key=lambda x: x["g"])
    return out[:12]


def public(G):
    if not G:
        return None
    with _LOCK:
        bid = dict(_SNAP["bid"])
        warm = sum(1 for r in _SNAP["c"].values() if len(r) >= WARM)
        n = len(_SNAP["uni"])
    pos = []
    for inst, p in G["positions"].items():
        qty = sum(l["qty"] for l in p["lots"])
        cost = sum(l["cost"] for l in p["lots"])
        b = bid.get(inst) or p["lots"][-1]["entry"]
        pos.append({"inst": inst, "sym": inst.split("-")[0], "lots": len(p["lots"]), "qty": qty, "cost": round(cost, 2),
                    "val": round(qty * b, 2), "pnl": round(qty * b - cost, 2), "avg": cost / qty if qty else 0, "px": b,
                    "pending": inst in G["pending"], "ts": p.get("ts"), "trend": bool(p.get("trend")), "hand": any(l.get("hand") for l in p["lots"]),
                    "est": any(l.get("hand") and l.get("est") for l in p["lots"]),
                    "gs": gd["px"] if (gd := (G.get("guard") or {}).get(inst) or {}).get("id") and gd["px"] > 0 else None})
    sells = [t for t in G["trades"] if t["side"] == "SAT"]
    wins = [t for t in sells if t["pnl"] > 0]
    eq = G.get("eq", G["cash"])
    agg = {}  # coin bazında: alım/satım sayısı, alınan tutar, gerçekleşen kâr/zarar (Spot'taki "Coin bazında kâr/zarar")
    for t in G["trades"]:
        a = agg.setdefault(t["inst"], {"inst": t["inst"], "buys": 0, "sells": 0, "bought": 0.0, "realized": 0.0})
        if t["side"] == "AL":
            a["buys"] += 1
            a["bought"] = round(a["bought"] + (t.get("usd") or 0), 2)
        else:
            a["sells"] += 1
            a["realized"] = round(a["realized"] + (t.get("pnl") or 0), 2)
    return {"cash": round(G["cash"], 2), "equity": eq, "start": G["start"], "pnl": round(eq - G["start"], 2),
            "funded": G.get("funded"), "halt": G["halt"], "err": G.get("err", ""),
            "positions": sorted(pos, key=lambda x: -x["val"]), "trades": G["trades"][-40:][::-1], "log": G["log"][-40:][::-1],
            "equity_series": G["equity"][-200:], "sells": len(sells), "realized": round(sum(t["pnl"] for t in sells), 2),
            "win_rate": round(len(wins) / len(sells) * 100) if sells else None, "watch": G.get("watch"),
            "fav": config.top_earners(G["trades"]), "warm": warm, "uni": n, "stats": G["stats"],
            "rp_adj": round(float(G.get("rp_adj") or 0.0), 2), "rpnl": round(float(G.get("rpnl") or 0.0), 2),
            "rp_cut": round(float(G.get("rp_cut") or 0.0), 2), "tn": len(G["trades"]), "outs": (G.get("outs") or [])[-10:],
            "phys": round(max(0.0, G.get("phys", 0.0)), 2), "fund_res": round(max(0.0, G["cash"] - G.get("phys", 0.0)), 2), "nousd": bool(G.get("cool") and G.get("nousd_ts")),
            "coins": list(agg.values()), "recon": G.get("recon"),
            "blk": (G.get("blk") or [])[-60:][::-1], "dlog": G.get("dlog") or [], "lot_k": G.get("lot_k", 1.0),
            "drift": bool(G.get("short_ts")),
            # Trend avcısı ajan kartı (yalnız gerçek masada dolu): {on, why, bt: {n, win, pnl}|null, pos, trail}
            "trend": trend.public(G.get("avci"), G["positions"]) if not G.get("scan") else None}
