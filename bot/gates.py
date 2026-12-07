"""Alım kapıları — Spot TR ve Global spot ortak kullanır (tasarım 2, geçmiş veriyle seçildi).

Hepsi yalnız YENİ kademeyi durdurur: eldeki kademelerin kâr al ve zarar durdur kuralları çalışmaya devam eder.
Her kapı (anahtar, kısa sebep) döndürür; sebep emir günlüğüne ve Ajan nöbeti kartına yazılır.

  Piyasa      BTC son 5 günün (120 saat) ortalamasının altındaysa hiçbir coinde yeni kademe yok (BTC'nin kendisi hariç)
  Hacim       son mumun hacmi önceki 15 mumun ortalamasının altında → yeni alım yok
  Ücret       kademe kârı, gidiş-dönüş ücret + kaymadan büyük değilse kademe alınmaz

Neden böyle: iki ayrı 60 günlük dönemde (BTC −%42 ve +%35) 30 coinle yarıştırıldı. Eski kurallar düşüşte −%15,2,
yükselişte +%5,6; coin başına 20 saatlik rejim kapısı ve 20 saatlik BTC kapısı düşüşte −%3,1 ama yükselişte −%0,6
(kademe stratejisi düşüşte alır; kısa rejim kapısı tam o anlarda kapanıyordu). 5 günlük piyasa anahtarı + hacim +
izleyen stop + yarım lot + %4 kâr/%3 aralık: düşüşte −%4,8, yükselişte +%5,2 (yarım lot açık), en büyük düşüş
%5,4 / %1,4. Bağımsız denetim (40 rastgele coin kümesi, başlangıç kaydırma): iki dönem toplamı ort. −%1,2 (önceki
kapılar −%2,4, eski −%11,8); kazancın kaynağı piyasa anahtarı, kademe ayarı kısmen şans. Beklenti: sıfıra yakın,
düşüşte belirgin korunma. Global spot masası ayrı test edilmediği için eski kapılarla (coin 20 sa rejim + BTC 20 sa)
devam eder (check_global).
"""
import json
import threading
import time
import urllib.request

MKT_H = 120        # saat: piyasa anahtarının BTC ortalaması
VOL_N = 15         # mum
MKT = {"down": None, "px": 0.0, "ma": 0.0, "at": 0.0, "err": "", "t": None}


def below(closed, now_px=None, h=MKT_H):
    """Saf hesap: kapanmış saatlik kapanışların son h tanesinin ortalaması ve anlık fiyat. (altında mı, fiyat, ortalama)
    ya da veri yetmezse None. Geriye dönük test de bunu kullanır."""
    if len(closed) < h:
        return None
    ma = sum(closed[-h:]) / h
    px = now_px if now_px else closed[-1]
    return px < ma, px, ma


def _market_fetch():
    try:
        req = urllib.request.Request("https://www.okx.com/api/v5/market/candles?instId=BTC-USDT&bar=1H&limit=300",
                                     headers={"User-Agent": "masal-bot"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode())["data"]
        closed = [float(x[4]) for x in reversed(data) if x[8] == "1"]
        now_px = float(data[0][4]) if data else None  # açık mumun son fiyatı: ani düşüşe saat kapanışını beklemeden tepki
        b = below(closed, now_px)
        if b is None:
            raise ValueError(f"yalnız {len(closed)} saatlik mum")
        MKT.update(down=b[0], px=b[1], ma=b[2], at=time.time(), err="")
    except Exception as e:
        MKT["err"] = str(e)[:120]


def market_kick(every=300):
    """BTC saatlik mumları arka planda 5 dakikada bir okunur; ana tur beklemez."""
    if (MKT["t"] and MKT["t"].is_alive()) or time.time() - MKT["at"] < every:
        return
    if MKT["err"] and time.time() - MKT.get("try", 0) < 30:
        return
    MKT["try"] = time.time()
    MKT["t"] = threading.Thread(target=_market_fetch, daemon=True)
    MKT["t"].start()


def market_stale():
    return MKT["down"] is None or time.time() - MKT["at"] > 1800


def market_state():
    """(kapalı mı, sebep). Hiç okunamadıysa ya da 30 dakikadır güncel değilse temkinli: kapalı, sebebi ayrı yazılır.
    Geriye dönük test bu fonksiyonu kendi hesabıyla değiştirir (canlı duruma ve saate bakmasın)."""
    if market_stale():
        return True, "BTC verisi yok ya da eski (temkinli bekleme)"
    return (True, "BTC 5 günlük ortalamanın altında") if MKT["down"] else (False, "")


def market_down():
    return market_state()[0]


def market_public():
    return {"down": market_down(), "stale": market_stale(), "px": round(MKT["px"], 2), "ma": round(MKT["ma"], 2),
            "h": MKT_H, "at": int(MKT["at"] * 1000), "err": MKT["err"]}


def vol_dry(vols, n=VOL_N):
    """Son kapanmış mumun hacmi, ondan önceki n mumun ortalamasının altında mı. Veri yetmezse kapı açık."""
    v = [float(x or 0) for x in (vols or [])]
    if len(v) < n + 1:
        return False
    avg = sum(v[-n - 1:-1]) / n
    return avg > 0 and v[-1] < avg


def fee_ok(tp, fee, slip):
    """Kademe kâr hedefi gidiş-dönüş ücret ve kaymadan büyük mü."""
    return tp > 2 * fee + 2 * slip


def check(closes, vols, bph, btc=None, held=(), is_btc=False, tp=None, fee=0.001, slip=0.0005):
    """Yeni kademe için kapıları sırayla dener; ilk kapalı kapının (anahtar, sebep) çiftini, hepsi açıksa None döndürür.
    (btc ve held artık kullanılmıyor; çağıranlar bozulmasın diye imzada duruyor.)"""
    if tp is not None and not fee_ok(tp, fee, slip):
        return "ucret", "kâr hedefi ücreti karşılamıyor"
    if not is_btc:
        md, why = market_state()
        if md:
            return "piyasa", why
    if vols is not None and vol_dry(vols):
        return "hacim", "hacim kuru"
    return None


def regime_closed(closes, bph, h=20):
    """Fiyat son h saatin ortalamasının altında ve ortalama bir saat öncekinden düşük (Global masanın kapısı)."""
    n, k = int(h * bph), max(1, int(bph))
    if len(closes) < n + k:
        return False
    m, m0 = sum(closes[-n:]) / n, sum(closes[-n - k:-k]) / n
    return closes[-1] < m and m < m0


def check_global(closes, vols, bph, btc=None, is_btc=False, tp=None, fee=0.001, slip=0.0005):
    """Global spot masası: ayarları farklı (stop %50, 5 kademe) ve yeni tasarımla ayrıca test edilmedi; bu yüzden
    önceki kapılarla devam eder (ücret, BTC 20 sa, coin 20 sa rejim, hacim)."""
    if tp is not None and not fee_ok(tp, fee, slip):
        return "ucret", "kâr hedefi ücreti karşılamıyor"
    if btc and not is_btc and regime_closed(btc, bph):
        return "btc", "BTC ortalamanın altında ve düşüyor"
    if regime_closed(closes, bph):
        return "rejim", "ortalamanın altında ve düşüyor"
    if vols is not None and vol_dry(vols):
        return "hacim", "hacim kuru"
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
