"""Hisse bölünmesi / ters bölünme (OKX şirket olayları, 1.201.0).

OKX bir hisse vadelisinde bölünme ya da ters bölünme yapınca (ör. SNXX 1'e 8 ters bölünme, 8 Ara 2026): eski pozisyonu
ayarlanmamış işaret fiyatıyla kapatır (kâr/zararı o anda gerçekleşir), yenisini ayarlanmış işaret fiyatıyla açar; miktar
oranla bölünür ya da çarpılır (aşağı yuvarlanır), bekleyen kâr al / zarar durdur emirleri SİLİNİR, sözleşme değeri aynı
kalır. Bu modül olayları OKX'in herkese açık uç noktasından okur (GET /api/v5/public/corporate-actions, IP başına 2 sn'de
1 istek) ve fiyat çarpanını (k) verir: fiyat ×k, miktar ÷k. İleri bölünmede k < 1, ters bölünmede k > 1.

Sinyal motoru (kaldirac) ve gerçek masa (kaldirac_gercek) bunu kullanır: ayarlama bitene kadar eski fiyattan stop
kurulmaz ve fiyat sıçraması zarar durdur / kâr al sayılmaz; bitince giriş, stop ve hedef aynı oranla ayarlanır.
Emir vermez, hesaba dokunmaz; yalnız okur."""
import calendar
import math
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


def pending(ev, since, done, now=None):
    """`since` (ms) anında açılmış pozisyonu etkileyen, henüz uygulanmamış ilk bölünme: olay o pozisyondan sonra ve
    başladı ya da başlamak üzere (ayarlama sürüyor ya da saatine EARLY sn kaldı). Yoksa None."""
    now = now if now is not None else time.time() * 1000
    for e in ev or []:
        if e["id"] in (done or []) or e["at"] <= since or now - e["at"] > KEEP * 1000:
            continue
        if e["st"] in BUSY or e["st"] == "COMPLETED" or now >= e["at"] - EARLY * 1000:
            return e
    return None


def waiting(e, now=None, jump=False):
    """Bu olay için ayarlama beklenir mi: ayarlama sürüyor, saatinden bu yana HOLD dolmadı ya da (jump) saatine
    EARLY sn kala fiyat / miktar sıçradı."""
    now = now if now is not None else time.time() * 1000
    if now >= e["at"] + HOLD * 1000:
        return False  # 1.202.0: olay kaydı "sürüyor"da takılı kalsa da pozisyon süresiz stopsuz beklemez
    return e["st"] in BUSY or e["at"] - (EARLY * 1000 if jump else 0) <= now


def moved_to(avg, entry, last, k):
    """Borsadaki giriş fiyatı bölünmenin yeni düzeyine geçmiş mi: giriş değişmiş ve son görülen eski fiyata oranı 1'den çok
    k'ya yakın. Miktar beklenenle tutmasa da (ayarlamada kısmi tasfiye, elle ekleme / satış) ayarlamanın bittiğini gösterir."""
    if not (avg > 0 and entry > 0 and last > 0 and k > 0) or abs(avg / entry - 1) < 0.02:
        return False
    r = avg / last
    return near(r, k) and abs(math.log(r / k)) < abs(math.log(r))


def near(r, k, tol=1.3):
    return r > 0 and k > 0 and abs(math.log(r / k)) < math.log(tol)


def fits(n_new, n_old, k, lot):
    """Borsadaki yeni miktar bölünmenin beklediği miktar mı (eski ÷ k, borsanın adımına aşağı yuvarlanmış)?"""
    if not n_new or not n_old or not k:
        return False
    exp = n_old / k
    lot = lot or 0
    fl = math.floor(exp / lot + 1e-9) * lot if lot > 0 else exp
    return abs(n_new - fl) <= max(lot * 0.5, 1e-9) or abs(n_new / exp - 1) < 0.02


def snap(r):
    """Gözlenen oranı en yakın basit kesre yuvarlar (2:1, 3:2, 1:8 ...); %3'ten yakın kesir yoksa olduğu gibi."""
    best = None
    for a in range(1, 51):
        for b in range(1, 51):
            q = a / b
            d = abs(math.log(r / q))
            if a != b and d < math.log(1.03) and (best is None or d < best[0]):
                best = (d, q)
    return best[1] if best else r


def double(r, q):
    """OKX'e sorulamadığında: fiyat (r) ve miktar (q = eski / yeni) aynı oranla ve büyük ölçüde değiştiyse bölünmedir
    (elle ekleme / kısmi tasfiye fiyatı böyle oynatmaz)."""
    return (r > JUMP or r < 1 / JUMP) and near(r, q, 1.15)


def fix_rows(c, rows):
    """Bilinen bölünmeden önceki mumlar borsada ayarlanmamışsa (bölünme anında fiyat k kat sıçrıyor) aynı oranla
    ayarlanır: kırılım, ortalama ve ATR yeni fiyat düzeyiyle hesaplansın. Ayarlanmışsa dokunulmaz. Yalnız önbellek."""
    with _LOCK:
        x = _C.get(c)
    if not rows or not x or not x["ok"]:
        return rows
    for e in x["ev"]:
        i = next((j for j, r in enumerate(rows) if r[0] >= e["at"]), None)
        if not i:
            continue  # olay mumların dışında (ya da en başında)
        q = rows[i][3] / rows[i - 1][3] if rows[i - 1][3] and rows[i][3] else 1.0
        if abs(math.log(q / e["k"])) < abs(math.log(q)):  # sıçrama k'ya 1'den yakın: ayarlanmamış
            k = e["k"]
            rows = [(r[0], r[1] * k, r[2] * k, r[3] * k, r[4] / k) for r in rows[:i]] + list(rows[i:])
    return rows


def scale_engine(p, k):
    """Sinyal motorundaki pozisyonu bölünmeye göre ayarlar (fiyatlar ×k, miktar ÷k; değer ve teminat aynı)."""
    for f in ("entry", "now", "stop", "tp", "liq", "atr"):
        if p.get(f):
            p[f] = float(p[f]) * k
    if p.get("qty"):
        p["qty"] = float(p["qty"]) / k
