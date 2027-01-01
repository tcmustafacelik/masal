"""Kısa mum önbelleği (1.237.0): hızlı karar için 5 dakikalık (ya da daha kısa) kapanmış mumlar. Herkese açık veri; emir vermez, karar vermez.

Her sembolün mumları bellekte durur: ilk okuma 300 (kanal uzunsa daha çok) mum getirir, sonrakiler yalnız eksik mumları. Aralık bozuksa (bot uzun süre durmuş,
borsa mum atlamış) hepsi baştan okunur. Bütün istekler tek kapıdan geçer (gate): OKX mum ucu IP başına 2 saniyede 40 isteğe izin verir
ve OKX TR ile Global bu sınırı paylaşır (1 Ocak 2027 günlüğü: iki sunucuya ayrı ayrı 14 / sn istek 429 verdi). Karar bekleyen vadeli masalar
(acele) öne geçer, Spot ve Global'in arka plan okuması onları bekler.

Mum: (açılış ms, en yüksek, en düşük, kapanış, hacim). Hacim karşı para cinsindendir (USDT / TRY): kurallar yalnız oranına bakar."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import config, httpcache

OKX = "https://www.okx.com"
GAP = 0.07             # sn: istekler arası en az süre (bütün sunucular birlikte): 2 sn'de en çok 29 istek
KEEP = 300
WORK = 8
_R = {}                # (sunucu, sembol, dk) -> kapanmış mumlar, eskiden yeniye
_KISA = {}             # geçmişi kısa olan anahtar -> son tam okuma
_USED = {}             # aynı anahtar -> son kullanım (kullanılmayan silinir)
_NEXT = [0.0]          # sıradaki isteğin en erken anı
_ACELE = [0]           # sırada bekleyen öncelikli istek sayısı
_KEY = {}              # anahtar -> kilit: aynı mumu iki iş parçacığı birden istemez
_L = threading.Lock()
_BG = {}               # arka plan okuma: anahtar -> iş parçacığı
ERR = {}               # sunucu -> son arka plan okumasının hatası (boş: sorun yok)
_SAY = {}              # sunucu -> hatanın günlüğe son yazıldığı an


def gate(host=OKX, acele=False):
    """Sıradaki istek için sıra bekler. acele: öne geçer; öbürleri en çok 20 sn bekletilir."""
    son = time.monotonic() + 20
    while not acele and _ACELE[0] > 0 and time.monotonic() < son:
        time.sleep(0.05)
    with _L:
        _ACELE[0] += acele
        t = max(time.monotonic(), _NEXT[0])
        _NEXT[0] = t + GAP
    try:
        w = t - time.monotonic()
        if w > 0:
            time.sleep(w)
    finally:
        with _L:
            _ACELE[0] -= acele
    if host == config.BASE_URL:
        from . import okx
        okx._throttle()  # OKX TR'nin bütün istekleri ayrıca kendi sırasında


def _rest():
    """Hız sınırına takıldı: sıradaki mum istekleri en erken 2 sn sonra (aynı anda dönen birkaç ret beklemeyi uzatmaz)."""
    with _L:
        _NEXT[0] = max(_NEXT[0], time.monotonic() + 2)


def _ask(host, inst, dk, n, after=0, acele=False):
    gate(host, acele)
    try:
        d = httpcache.get_json(f"{host}/api/v5/market/candles?instId={inst}&bar={dk}m&limit={n}" + (f"&after={after}" if after else ""), timeout=8, headers={"User-Agent": "masal/1.0"})
    except Exception as e:
        if "429" in str(e):
            _rest()
        raise
    if d.get("code") != "0":
        if d.get("code") == "50011":
            _rest()
        raise RuntimeError(d.get("msg") or "mum okunamadı")
    return [(int(r[0]), float(r[2]), float(r[3]), float(r[4]), float(r[7] or 0)) for r in reversed(d["data"]) if r[8] == "1"]


def _all(host, inst, dk, n, acele=False):
    """Baştan okuma: en az n kapanmış mum (borsada o kadar varsa), 300'er 300'er."""
    out = _ask(host, inst, dk, KEEP, 0, acele)
    while out and len(out) < n:
        x = _ask(host, inst, dk, KEEP, out[0][0], acele)
        if not x:
            break
        out = x + out
    return out


def last(dk, now=None):
    """Kapanmış son mumun açılışı (ms)."""
    q = dk * 60_000
    return int((now or time.time()) * 1000) // q * q - q


def rows(inst, dk, host=OKX, n=0, acele=False):
    """Sembolün kapanmış mumları; eksikse borsadan tamamlar. Hata yükselir, eldeki kayıt bozulmaz."""
    k = (host, inst, dk)
    with _L:
        kilit = _KEY.setdefault(k, threading.Lock())
    with kilit:
        return _rows(k, n, acele)


def _rows(k, n, acele):
    host, inst, dk = k
    t0, q = last(dk), dk * 60_000
    _USED[k] = time.time()
    old = _R.get(k) or []
    n = max(n + 1, KEEP - 1)
    if len(old) < n and not (k in _KISA and time.time() - _KISA[k] < 3600):
        old = []
    if old and old[-1][0] >= t0:
        return old
    gap = (t0 - old[-1][0]) // q if old else KEEP
    new = _ask(host, inst, dk, gap + 2, 0, acele) if gap < 60 else None
    if new is not None and not new:
        return old
    if new and new[0][0] <= old[-1][0] + q:
        new = [x for x in old if x[0] < new[0][0]] + new
    else:
        new = _all(host, inst, dk, n, acele)  # ilk okuma ya da arada boşluk var
        if not new:
            return old
        if len(new) < n:
            _KISA[k] = time.time()  # yeni listelenmiş: geçmişi bu kadar, her turda baştan sorulmaz
    _R[k] = new = new[-max(n, KEEP):]
    return new


def many(insts, dk, host=OKX, n=0):
    """Birçok sembol aynı anda: {sembol: mumlar}, {sembol: hata}."""
    out, err = {}, {}

    def one(i):
        try:
            out[i] = rows(i, dk, host, n)
        except Exception as e:
            err[i] = str(e)[:160]
    if len(insts) == 1:
        one(insts[0])
    elif insts:
        with ThreadPoolExecutor(min(WORK, len(insts))) as p:
            list(p.map(one, insts))
    _trim()
    ERR[host] = f"{next(iter(err))}: {next(iter(err.values()))}" if err else ""
    if err and time.time() - _SAY.get(host, 0) > 600:
        _SAY[host] = time.time()
        print(f"Mum okunamadı ({len(err)}/{len(insts)} sembol): {ERR[host]}"[:200])
    return out, err


def _trim():
    old = time.time() - 3 * 3600
    for k in [k for k, t in list(_USED.items()) if t < old]:
        _USED.pop(k, None)
        _R.pop(k, None)
        _KISA.pop(k, None)


def have(inst, dk, host=OKX):
    """Bellekteki mumlar (borsaya sormaz)."""
    return _R.get((host, inst, dk)) or []


def kick(insts, dk, host=OKX, n=0):
    """Arka planda tamamlar: ana tur beklemez. Mum kapanışından 3 sn sonra başlar; gelmeyenler ilk 90 sn 5 sn'de, sonra dakikada bir yeniden
    sorulur (borsa o coinde mum kapatmamış olabilir; istek sırası boşuna dolmasın)."""
    now, key = time.time(), (host, dk)
    th = _BG.get(key)
    age = now - last(dk, now) / 1000 - dk * 60
    if age < 3 or th and (th[0].is_alive() or now - th[1] < 5):
        return
    t0 = last(dk, now)
    need = []
    for i in insts:
        _USED[(host, i, dk)] = now
        r = have(i, dk, host)
        if not r or r[-1][0] < t0 or len(r) < n + 1 and (host, i, dk) not in _KISA:
            need.append(i)
    if not need or th and age > 90 and now - th[1] < 60 and th[2] >= set(need):
        return
    t = threading.Thread(target=many, args=(need, dk, host, n), daemon=True, name="mum")
    _BG[key] = (t, now, set(need))
    t.start()
