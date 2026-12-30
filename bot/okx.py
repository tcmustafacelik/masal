"""OKX TR herkese açık piyasa verisi. Anahtar gerektirmez."""
import gzip
import http.client
import json
import random
import ssl
import threading
import time
import urllib.parse
import urllib.request

from . import config, httpcache

BAR_MS = config.BAR_MIN * 60_000  # mum süresi


_GATE = threading.Lock()
_LAST = [0.0]
MIN_GAP = 0.07  # istekler arası en az 70 ms (~14 istek/sn): OKX mum sınırının (40 istek/2 sn) rahatça altında


def _throttle():
    with _GATE:
        wait = _LAST[0] + MIN_GAP - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _LAST[0] = time.monotonic()


def _get(path, params=None, retries=3, timeout=15, throttle=True):
    url = config.BASE_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(retries):
        try:
            if throttle:
                _throttle()
            body = httpcache.get_json(url, timeout=timeout, headers={"User-Agent": "masal/1.0"})
            if body.get("code") != "0":
                raise RuntimeError(f"OKX hata {body.get('code')}: {body.get('msg')}")
            return body["data"]
        except Exception as e:  # ağ hatasında kısa bekleyip tekrar dene
            last = e
            if getattr(e, "code", None) == 429 or "50011" in str(e):
                # hız sınırı: yalnız bu istek değil, bütün istekler 2-2,5 sn bekler (öteki işçiler aynı pencereye yüklenmesin)
                with _GATE:
                    _LAST[0] = max(_LAST[0], time.monotonic()) + 2 + random.random() / 2
            if attempt + 1 < retries:  # son denemeden sonra boşuna beklenmez
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Veri alınamadı: {url} ({last})")


_KA = {"c": None, "lock": threading.Lock(), "n": 0}  # kalıcı bağlantı (yalnız her turda okunan fiyat listesi için)
_KA_RETRY = (http.client.RemoteDisconnected, http.client.CannotSendRequest, http.client.ResponseNotReady,
             BrokenPipeError, ConnectionResetError, ConnectionAbortedError, ssl.SSLEOFError, ssl.SSLZeroReturnError)


def _ka_close():
    c, _KA["c"] = _KA["c"], None
    if c is not None:
        try:
            c.close()
        except Exception:
            pass


def _get_keepalive(path, params, timeout=5):
    """Fiyat listesi her turda (saniyede bir) okunur. urllib her istekte yeni bağlantı kurar (TCP + TLS el sıkışması:
    3 gidiş-dönüş); burada bağlantı açık tutulur, sonraki turlar tek gidiş-dönüşle okur.
    Tek deneme kuralı korunur: yalnız "sunucu boştaki bağlantıyı kapatmış" durumunda (hata anında gelir, beklemez)
    yeni bağlantıyla bir kez daha denenir; zaman aşımında yeniden denenmez. Vekil sunucu (proxy) tanımlıysa ya da
    bağlantı başka bir iş parçacığında kullanılıyorsa None döner (çağıran eski yolu kullanır)."""
    u = urllib.parse.urlsplit(config.BASE_URL)
    if u.scheme != "https" or urllib.request.getproxies().get("https") or not _KA["lock"].acquire(False):
        return None
    url = path + "?" + urllib.parse.urlencode(params)
    try:
        for attempt in (0, 1):
            fresh = _KA["c"] is None
            if fresh:
                _KA["c"] = http.client.HTTPSConnection(u.netloc, timeout=timeout)
                _KA["n"] += 1
            c = _KA["c"]
            try:
                c.request("GET", url, headers={"User-Agent": "masal/1.0", "Accept-Encoding": "gzip", "Connection": "keep-alive"})
                r = c.getresponse()
                raw = r.read()
            except _KA_RETRY:
                _ka_close()
                if fresh or attempt:
                    raise
                continue  # boşta bekleyen bağlantı kapanmış: yenisiyle bir kez daha
            except Exception:
                _ka_close()
                raise
            if r.will_close:
                _ka_close()
            if r.status != 200:
                _ka_close()
                raise RuntimeError(f"HTTP {r.status}")
            if r.getheader("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            body = json.loads(raw)
            if body.get("code") != "0":
                raise RuntimeError(f"OKX hata {body.get('code')}: {body.get('msg')}")
            return body["data"]
    except Exception as e:
        raise RuntimeError(f"Veri alınamadı: {config.BASE_URL + url} ({e})")
    finally:
        _KA["lock"].release()


FAST_T, FAST_REST = 3, 4  # sn
_FAST = {"until": 0.0}


def tickers(fast=False):
    """fast: her turda çağrılan anlık fiyat okuması. Tek deneme, kısa zaman aşımı; mum çekimlerinin hız sınırı
    sırasını beklemez (fiyat listesinin sınırı ayrıdır). Olmazsa tur beklemez, bir sonraki turda yeniden okunur.
    Bağlantı turlar arasında açık tutulur (_get_keepalive)."""
    if fast:
        # OKX TR gecikirse bütün masalar aynı turda bekler: en çok FAST_T sn beklenir, sonra FAST_REST sn sorulmaz
        # (bu arada Spot'un anlık alım/satışı durur, öbür masalar tam hızda sürer; borsadaki korumalar etkilenmez)
        if time.monotonic() < _FAST["until"]:
            raise RuntimeError("OKX TR fiyat listesi gecikti; birkaç saniye sonra yeniden okunacak")
        try:
            rows = _get_keepalive("/api/v5/market/tickers", {"instType": "SPOT"}, timeout=FAST_T)
            if rows is None:
                rows = _get("/api/v5/market/tickers", {"instType": "SPOT"}, retries=1, timeout=FAST_T, throttle=False)
            return rows
        except Exception:
            _FAST["until"] = time.monotonic() + FAST_REST
            raise
    return _get("/api/v5/market/tickers", {"instType": "SPOT"})


_RATE = {"t": 0.0, "v": None}
_USDC = {"t": 0.0, "v": None}
_EUR = {"t": 0.0, "v": None}
_PAIRS = {"USDT-TRY": _RATE, "USDC-USDT": _USDC, "USDT-EUR": _EUR}


def _pair(inst, box):
    """Kur (1 dk önbellek). Her turda okunan fiyat listesi kurları da tazeler (note_rates); ayrı istek çoğu zaman gerekmez."""
    if box["v"] is None or time.time() - box["t"] > 60:
        if time.time() - box.get("fail", 0) < 60:
            raise RuntimeError(f"Kur okunamadı: {inst} (1 dk sonra yeniden denenecek)")  # her turda 1,5 sn bekletmesin
        try:
            v = float(_get("/api/v5/market/ticker", {"instId": inst}, retries=2, timeout=6)[0]["last"])
        except Exception:
            box["fail"] = time.time()
            raise
        box["v"], box["t"] = v, time.time()
    return box["v"]


def note_rates(rows):
    """Fiyat listesindeki kur pariteleri önbelleğe yazılır: kur için ayrı (bekleten) istek atılmaz, kur hep tazedir."""
    now = time.time()
    for t in rows:
        box = _PAIRS.get(t.get("instId"))
        if box is not None:
            try:
                v = float(t.get("last") or 0)
            except (TypeError, ValueError):
                v = 0
            if v > 0:
                box["v"], box["t"] = v, now


def usdt_try():
    """USDT'nin TL kuru (1 dk önbellek)."""
    return _pair("USDT-TRY", _RATE)


def usdc_usdt():
    """USDC'nin USDT karşılığı (1 dk önbellek)."""
    return _pair("USDC-USDT", _USDC)


def usdt_eur():
    """1 USDT kaç EUR (1 dk önbellek)."""
    return _pair("USDT-EUR", _EUR)


def rate(ccy):
    """1 birim paranın TL karşılığı. USDC, farkı düşük olan USDC-USDT ve USDT-TRY üzerinden hesaplanır."""
    if ccy == "TRY":
        return 1.0
    if ccy == "USDT":
        return usdt_try()
    if ccy == "USDC":
        return usdc_usdt() * usdt_try()
    if ccy == "EUR":  # EUR-TL paritesi yok; USDT üzerinden
        return usdt_try() / usdt_eur()
    raise ValueError("Desteklenmeyen parite: " + ccy)


def tl_factor(inst):
    """Paritenin fiyatını TL'ye çeviren çarpan (TL paritesinde 1)."""
    return rate(inst.split("-")[1])


VOL = {}  # coin başına kapanmış mumların hacmi (Bekçi'nin hacim patlaması kontrolü)
HI = {}  # coin başına kapanmış mumların en yükseği (Al-kaç saatlik kırılımı)
SPREAD = {}  # son fiyat çekiminde her paritenin alış-satış farkı (oran); Bekçi kayma kontrolünde kullanır
ASK = {}     # anlık en iyi satış fiyatı (TL karşılığı): alım bu fiyattan olur
BID = {}     # anlık en iyi alış fiyatı (TL karşılığı): satış bu fiyattan olur
BID_T = {"v": 0.0}  # BID'in son okunduğu an (time.monotonic): bayat fiyatla borsa stopu taşınmasın


def prices_tl():
    """TL, USDT ve USDC paritelerinin anlık fiyatı, TL karşılığı olarak (alış-satış farkı ve satış fiyatı da saklanır).
    Tek istek: kurlar aynı listeden alınır. Kuru okunamayan paritenin coinleri listeye girmez (yanlış kurla fiyat verilmez)."""
    rows = tickers(fast=True)
    note_rates(rows)
    k = {}
    for q in config.QUOTES:
        try:
            k[q] = rate(q)
        except Exception as e:
            print("Kur okunamadı:", q, e)
    out = {}
    for t in rows:
        inst, last = t["instId"], float(t.get("last") or 0)
        q = inst.rpartition("-")[2]
        if last and q in k:
            out[inst] = last * k[q]
            bid, ask = float(t.get("bidPx") or 0), float(t.get("askPx") or 0)
            if bid > 0 and ask > 0:
                SPREAD[inst] = (ask - bid) / ask
                ASK[inst] = ask * k[q]
                BID[inst] = bid * k[q]
            else:  # tahta boş: eski satış fiyatıyla alım kararı verilmesin (Bekçi "fark yüksek" diye geçirmez)
                SPREAD[inst] = 1.0
                ASK.pop(inst, None)
                BID.pop(inst, None)
    for inst in (set(SPREAD) | set(BID)) - set(out):  # listede yok ya da kuru okunamadı: eski fiyat taze sayılmasın
        BID.pop(inst, None)
        ASK.pop(inst, None)
        SPREAD[inst] = 1.0  # tahta bilinmiyor: Bekçi bu coini aldırmaz
    BID_T["v"] = time.monotonic()
    return out


_CRYPTO = {"t": 0.0, "v": set()}


def crypto_ids():
    """İşleme açık kripto pariteleri (tokenize hisse, emtia vb. hariç; 1 sa önbellek)."""
    if not _CRYPTO["v"] or time.time() - _CRYPTO["t"] > 3600:
        rows = _get("/api/v5/public/instruments", {"instType": "SPOT"})
        _CRYPTO["v"] = {r["instId"] for r in rows if r.get("instCategory") == "1" and r.get("state") == "live"}
        _CRYPTO["t"] = time.time()
    return _CRYPTO["v"]


def universe(q=None):
    """Hacmi yeterli pariteleri (config.QUOTE; q verilirse o parite: Spot yenileyicinin testi) hacme göre sıralı döndürür."""
    q = q or config.QUOTE
    rows = []
    ok = crypto_ids()
    rows_t = tickers()
    note_rates(rows_t)
    for t in rows_t:
        inst = t["instId"]
        base, _, quote = inst.partition("-")
        if quote != q or base in config.EXCLUDED or inst not in ok:
            continue
        vol = float(t.get("volCcy24h") or 0) * rate(quote)  # TL karşılığı
        try:
            bid, ask = float(t.get("bidPx") or 0), float(t.get("askPx") or 0)
            spread = (ask - bid) / ask if ask > 0 and bid > 0 else 1
        except ValueError:
            spread = 1
        if vol >= config.MIN_VOLUME_TRY and spread <= config.MAX_SPREAD:
            rows.append((vol, inst))
    rows.sort(reverse=True)
    return [inst for _, inst in rows[: config.MAX_SYMBOLS]]


def candles(inst, limit=100, retries=3, vol_out=None, hi_out=None):
    """Son kapanmış mumlar, eskiden yeniye. Her öğe: (ts_ms, close).
    vol_out / hi_out verilirse hacim ve en yüksek VOL / HI yerine oraya yazılır (arka plan çekimi)."""
    data = _get("/api/v5/market/candles", {"instId": inst, "bar": config.BAR, "limit": limit}, retries=retries)
    k = tl_factor(inst)  # fiyatlar TL karşılığıyla tutulur
    closed = [r for r in sorted(data, key=lambda r: int(r[0])) if r[8] == "1"]
    out = [(int(r[0]) + BAR_MS, float(r[4]) * k) for r in closed]  # zaman = kapanış
    (VOL if vol_out is None else vol_out)[inst] = [float(r[5]) for r in closed]
    (HI if hi_out is None else hi_out)[inst] = [float(r[2]) * k for r in closed]
    return out


def history(inst, bars=720, full_out=None):
    """Geçmiş mumlar (sayfalı), eskiden yeniye. full_out (sözlük) verilirse her mumun {zaman: (en yüksek, en düşük, hacim)}
    değeri de oraya yazılır (trend avcısının geçmiş testi; dönen liste değişmez)."""
    out, after = [], None
    k = tl_factor(inst)
    while len(out) < bars:
        params = {"instId": inst, "bar": config.BAR, "limit": 100}
        if after:
            params["after"] = after
        data = _get("/api/v5/market/history-candles", params)
        if not data:
            break
        out.extend((int(r[0]) + BAR_MS, float(r[4]) * k) for r in data if r[8] == "1")
        if full_out is not None:
            for r in data:
                if r[8] == "1":
                    full_out[int(r[0]) + BAR_MS] = (float(r[2]) * k, float(r[3]) * k, float(r[5]))
        after = data[-1][0]
        time.sleep(0.12)
    return sorted(set(out))[-bars:]


def acct_rows(data):
    """1.208.5: /account/balance (para birimi süzülmeden) yanıtının coin satırları. Yanıt boşsa ya da satırların toplamı OKX'in
    aynı yanıtta verdiği hesap toplamının (totalEq) yarısını bulmuyorsa liste eksiktir: hata yükselir, kayıt buna göre
    düzeltilmez. (OKX sıfır bakiyeli coini listeye yazmaz; eksik satır "coin yok" sanılıp pozisyon kayıttan silinebiliyordu.)"""
    if not data or not isinstance(data[0], dict) or data[0].get("details") is None:
        raise RuntimeError("borsa bakiye yanıtı boş")
    rows = data[0]["details"]
    if not rows and "totalEq" in data[0] and str(data[0]["totalEq"] or "").strip() == "":
        raise RuntimeError("borsa bakiye listesini eksik gönderdi")  # ne satır ne toplam
    try:
        tot = float(data[0].get("totalEq") or 0)
        got = sum(abs(float(x.get("eqUsd") or 0)) for x in rows)
    except (TypeError, ValueError):
        return rows  # toplam okunamadı: eski davranış
    if tot > 1 and got < tot * 0.5 and tot - got > 1 and (not rows or any(x.get("eqUsd") for x in rows)):
        raise RuntimeError("borsa bakiye listesini eksik gönderdi")
    return rows
