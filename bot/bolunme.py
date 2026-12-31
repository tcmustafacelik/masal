"""Hisse bölünmesi / ters bölünme (OKX şirket olayları, 1.201.0).

OKX bir hisse vadelisinde bölünme ya da ters bölünme yapınca (ör. SNXX 1'e 8 ters bölünme, 8 Ara 2026): eski pozisyonu
ayarlanmamış işaret fiyatıyla kapatır (kâr/zararı o anda gerçekleşir), yenisini ayarlanmış işaret fiyatıyla açar; miktar
oranla bölünür ya da çarpılır (aşağı yuvarlanır), bekleyen kâr al / zarar durdur emirleri SİLİNİR, sözleşme değeri aynı
kalır. Bu modül olayları OKX'in herkese açık uç noktasından okur (GET /api/v5/public/corporate-actions, IP başına 2 sn'de
1 istek) ve fiyat çarpanını (k) verir: fiyat ×k, miktar ÷k. İleri bölünmede k < 1, ters bölünmede k > 1.

Hisse masası (deneme_h) bunu kullanır: bölünme yakınken yeni işlem açmaz, açık işlemi bölünmeden önce kapatır.
Emir vermez, hesaba dokunmaz; yalnız okur."""
import calendar
import threading
import time

from . import httpcache

BASE = "https://www.okx.com"
PATH = "/api/v5/public/corporate-actions"
GAP = 2.2          # uç nokta sınırı: IP başına 2 sn'de 1 istek
EVERY = 6 * 3600   # her hissenin olay listesi bu sıklıkla yenilenir (arka planda)
FORCE_GAP = 120    # şüphede (fiyat / miktar sıçradı) zorla yenileme en sık
HOLD = 6 * 3600    # bölünme saatinden sonra ayarlama en çok bu kadar beklenir (olay "sürüyor" görünse de); sonra olağan yönetim
SOON = 1800        # olay "tamamlandı" ama borsadaki pozisyon hâlâ eski fiyat düzeyinde: en çok bu kadar beklenir
KEEP = 30 * 86400  # tamamlanmış olay bu kadar süre mumlar için hatırlanır
EARLY = 2 * 3600   # olay saatinden bu kadar önce görülen sıçrama da bölünme sayılır (kayıt birkaç dk eski olabilir)
JUMP = 1.5         # fiyat bir okumadan ötekine bu kattan fazla değişirse bölünme şüphesi
BUSY = ("PRE_PAUSE", "PROGRESSING")
TYPES = {"STOCK_SPLIT": -1, "REVERSE_STOCK_SPLIT": 1}

_C = {}  # coin -> {"t": son okuma (sn), "ok": okundu mu, "ev": [olay]}
_LOCK = threading.Lock()
_GATE = threading.Lock()
_LAST = [0.0]
_TH = {"t": None}


def _ms(s):
    return calendar.timegm(time.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S")) * 1000


def _parse(data):
    out = []
    for blk in data or []:
        for e in blk.get("events") or []:
            sign = TYPES.get(e.get("actionType"))
            if not sign:
                continue
            try:
                a, b = float(e.get("ratioFrom") or 0), float(e.get("ratioTo") or 0)
                at = _ms(e["plannedCutoverAt"])
            except Exception:
                continue
            if a <= 0 or b <= 0 or a == b:
                continue
            r = max(a, b) / min(a, b)
            # oranın yazılış yönüne güvenilmez: ileri bölünmede fiyat düşer (k < 1), ters bölünmede yükselir (k > 1)
            out.append({"id": str(e.get("caEventId") or f"{e.get('underlying')}:{at}"), "k": r if sign > 0 else 1 / r,
                        "at": at, "st": str(e.get("status") or "")})
    return sorted(out, key=lambda e: e["at"])


def _fetch(c):
    with _GATE:
        wait = _LAST[0] + GAP - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _LAST[0] = time.monotonic()
    d = httpcache.get_json(f"{BASE}{PATH}?instId={c}-USDT-SWAP&limit=20", timeout=10, headers={"User-Agent": "masal/1.0"})
    if d.get("code") != "0":
        raise RuntimeError(f"OKX şirket olayları {d.get('code')}: {d.get('msg')}")
    return _parse(d.get("data"))


def get(c, force=False):
    """Coinin bölünme olayları (liste) ya da None (hiç okunamadı). Önbellek EVERY sn taze; force ile en geç FORCE_GAP sn."""
    now = time.time()
    with _LOCK:
        x = _C.get(c)
    if x and (now - x["t"] < (FORCE_GAP if force else EVERY)):
        return x["ev"] if x["ok"] else None
    try:
        ev = _fetch(c)
        with _LOCK:
            _C[c] = {"t": now, "ok": True, "ev": ev}
        return ev
    except Exception as e:
        print("bolunme:", c, e)
        with _LOCK:
            old = _C.get(c) or {}
            # okunamadı: eski liste varsa o kullanılır; yeniden deneme FORCE_GAP sonra
            _C[c] = {"t": now - EVERY + FORCE_GAP, "ok": bool(old.get("ok")), "ev": old.get("ev") or []}
        return old.get("ev") if old.get("ok") else None


def cached(c):
    """Önbellekteki olaylar (ağa çıkmaz); hiç okunmadıysa None."""
    with _LOCK:
        x = _C.get(c)
    return x["ev"] if x and x["ok"] else None


def _bg(coins, force):
    for c in coins:
        try:
            get(c, force)
        except Exception as e:
            print("bolunme:", c, e)


def watch(coins, force=False):
    """Hisseler için olay listesini arka planda tazeler (ana tur beklemez); force: en geç FORCE_GAP sn eski."""
    now = time.time()
    gap = FORCE_GAP if force else EVERY
    with _LOCK:
        due = [c for c in coins if now - (_C.get(c) or {}).get("t", 0) >= gap]
    if due and (_TH["t"] is None or not _TH["t"].is_alive()):
        _TH["t"] = threading.Thread(target=_bg, args=(due, force), daemon=True)
        _TH["t"].start()

