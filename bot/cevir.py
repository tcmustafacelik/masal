"""Aktarım içindeki TL ↔ USDT çevirmesi (OKX TR, USDT-TRY): önce limit emir (ücreti düşük), dolmayan kısım piyasa emriyle. 1.234.0

Yalnız transfer.py'nin aktarım işlerinden, aktarım iş parçacığında çağrılır (ana turu, açık pozisyonların bakımını bekletmez).
Spot masasının kendi çevirmeleri (live.py) bu kodu kullanmaz.

Güvenlik kuralları:
  * Her turun iki emir kimliği iştendir (limit "a<n>", piyasa "b<n>" + iş özeti): kayıt kaybolsa da aynı emir ikinci kez verilmez.
  * Limit emrin borsada bittiği (doldu / iptal) OKUNMADAN piyasa emri verilmez; okunamazsa OSError: iş beklemeye geçer,
    sonuç sonra kimliğiyle sorulur.
  * Piyasa emri yalnız limitin doldurmadığı kısım içindir. Fiyat baştakinden KAY kadar kötüleştiyse piyasa emri verilmez.
  * Önceki oturumdan (sert kapanma) kalan limit emir, yeni emirden ve boş para hesabından önce iptal edilir (sweep).
"""
import math
import re
import time
from decimal import Decimal

INST = "USDT-TRY"
WAIT = 45        # sn: limit emrin dolması en çok bu kadar beklenir
POLL = 2.0       # sn: emrin durumuna bakma aralığı
KAY = 0.003      # fiyat baştakinden bu orandan fazla kötüleştiyse dolmayan kısım piyasa emriyle alınmaz / satılmaz
SETTLE = 30      # sn: biten turdan sonra yeni tur açılmadan önce bakiyenin oturması beklenir
MIN_USDT = 1.0   # piyasa emrinin en küçüğü (USDT; borsanın alt sınırının üstünde)
ROUNDS = 10      # bir işte en çok bu kadar tur
END = ("filled", "canceled", "mmp_canceled")
_OWN = re.compile(r"[ab]\d[0-9a-f]{30}")
S = {"clean": False, "unsure": 0.0, "stop": False, "try": 0.0}  # clean: borsada bize ait duran limit emir olmadığı biliniyor


def _ids(job, n):
    from .transfer import cl_id
    return cl_id(job, f"a{n}"), cl_id(job, f"b{n}")


def _busy(e):
    """Borsa "meşgul" dedi: ret değildir, istek işlenmiş de olabilir."""
    from .transfer import BUSY
    return str(e)[:5] in BUSY


def _find(ex, cl):
    """Emir ya da None (borsada böyle bir emir yok). Borsa başka bir şey derse sonuç bilinmiyordur: OSError."""
    try:
        return ex.find_order(INST, cl)
    except RuntimeError as e:
        raise OSError(f"çevirme emri kontrol edilemedi: {str(e)[:80]}")


def _unsure(why):
    S.update(clean=False, unsure=time.time())
    return OSError(why)


def _finish(ex, cl):
    """Limit emri kesinleştirir: duruyorsa iptal eder ve bittiğini okur. None: emir hiç oluşmamış. Kesinleşmezse OSError."""
    o = _find(ex, cl)
    if o is None or o.get("state") in END:
        return o
    try:
        ex.req("POST", "/api/v5/trade/cancel-order", {"instId": INST, "clOrdId": cl})
    except (RuntimeError, OSError):
        pass  # o arada dolmuş olabilir ya da yanıt kayboldu: durumu aşağıda okunur
    for _ in range(10):
        time.sleep(0.5)
        try:
            o = _find(ex, cl)
        except OSError:
            continue
        if o is not None and o.get("state") in END:
            return o
    raise _unsure("limit emrin iptali kesinleşmedi; piyasa emri verilmedi")


def sweep(ex):
    """Önceki oturumdan / belirsiz istekten kalmış limit emirler iptal edilir (yalnız bu dosyanın kimliği; kullanıcının ve
    masaların emirlerine dokunulmaz). True: duran emir yok."""
    if S["clean"]:
        return True
    for o in ex.req("GET", f"/api/v5/trade/orders-pending?instType=SPOT&instId={INST}") or []:
        cl = str(o.get("clOrdId") or "")
        if _OWN.fullmatch(cl):
            _finish(ex, cl)
    # yanıtsız kalan istek borsaya birazdan ulaşabilir: bir dakika boyunca yeniden bakılır
    S["clean"] = time.time() - S["unsure"] > 60
    return True


def _book(ex):
    """(en iyi satış, en iyi alış)"""
    t = ex.req("GET", f"/api/v5/market/ticker?instId={INST}")[0]
    a, b = Decimal(str(t["askPx"])), Decimal(str(t["bidPx"]))
    if not 0 < b <= a:
        raise OSError("USDT-TRY fiyatı okunamadı")
    return a, b


def _front(ex, side, a, b):
    """Limit fiyatı: makasın içinde, karşı tarafın bir adım önünde (sıranın başı). Kuyruğun sonuna konan emir dolmuyor:
    en iyi fiyatta on binlerce USDT'lik sıra var (ölçüm: tools/ucret.py)."""
    if not S.get("tick"):
        S["tick"] = Decimal(str(ex.req("GET", f"/api/v5/public/instruments?instType=SPOT&instId={INST}")[0]["tickSz"]))
    return max(b, a - S["tick"]) if side == "buy" else min(a, b + S["tick"])


def _fill(o):
    """(dolan USDT, TL karşılığı, ücret USDT, ücret TL)"""
    if not o:
        return 0.0, 0.0, 0.0, 0.0
    q = float(o.get("accFillSz") or 0)
    fee = abs(float(o.get("fee") or 0))
    return q, q * float(o.get("avgPx") or 0), fee if o.get("feeCcy") == "USDT" else 0.0, fee if o.get("feeCcy") == "TRY" else 0.0


def _limit(ex, side, usdt, px, cl):
    """Limit emri koyar (post_only: yalnız düşük ücretli taraf), dolmasını bekler, bitirir. Dönen: bitmiş emir ya da None (borsa almadı)."""
    was, S["clean"] = S["clean"], False  # başka işin sonucu bilinmeyen emri varsa bu emrin bitmesi onu "temiz" yapmaz (yalnız sweep yapar)
    try:
        ex.req("POST", "/api/v5/trade/order", {"instId": INST, "tdMode": "cash", "side": side, "ordType": "post_only",
                                               "sz": f"{usdt:.2f}", "px": f"{px:f}", "clOrdId": cl})
    except RuntimeError as e:
        time.sleep(0.5)  # borsa almadı: yine de kimliğiyle sorulur
        o = _finish(ex, cl)
        if o is None and _busy(e):
            raise _unsure("borsa meşgul; limit emrin sonucu kimliğiyle sorulacak")
        S["clean"] = was
        return o
    except OSError as e:
        raise _unsure(f"limit emrin yanıtı gelmedi; sonucu kimliğiyle sorulacak ({str(e)[:60]})")
    son, k = time.time() + WAIT, 0
    while time.time() < son and not S["stop"]:
        time.sleep(POLL)
        k += 1
        try:
            o = _find(ex, cl)
            if o is not None and o.get("state") in END:
                S["clean"] = was
                return o
            if k % 3 == 0:  # fiyat bizden uzaklaştıysa boşuna beklenmez
                a, b = map(float, _book(ex))
                if (b > float(px) * (1 + KAY / 3)) if side == "buy" else (a < float(px) * (1 - KAY / 3)):
                    break
        except (OSError, RuntimeError, ValueError, KeyError, IndexError):
            continue  # okunamadı: süre dolunca aşağıda kesinleştirilir
    o = _finish(ex, cl)
    if o is None:  # borsa emri kabul etmişti ama "yok" diyor: sonucu bilinmiyor
        raise _unsure("limit emir borsada görünmüyor; piyasa emri verilmedi")
    S["clean"] = was
    return o


def _market(ex, side, sz, cl, quote):
    """Dolmayan kısmın piyasa emri. Dönen: bitmiş emir. RuntimeError: kesin alınmadı. OSError: sonucu bilinmiyor."""
    try:
        ex.market(INST, side, sz, quote=quote, cl=cl)
    except RuntimeError as e:
        o = _find(ex, cl)  # "bu kimlik zaten var" reddi de olabilir
        if o is None:
            if _busy(e):
                raise OSError("borsa meşgul; piyasa emrinin sonucu kimliğiyle sorulacak")
            raise
    for _ in range(10):
        time.sleep(0.5)
        o = _find(ex, cl)
        if o is not None and o.get("state") in END:
            return o
    raise OSError("piyasa emrinin sonucu okunamadı; kimliğiyle sorulacak")


def _round(ex, job):
    """Bu turun numarası. Kayıt geri dönmüşse (sert kapanma) borsada bitmiş turlar atlanır: piyasa emri görülen tur kapanmıştır.
    Dönen: (n, turun limit emri ya da None)."""
    n, son = int(job.get("cvn") or 0), ROUNDS * int(job.get("tries") or 1)  # bölüştürmenin yeniden denemesi yeni tur hakkı açar
    while n < son:
        a, b = _ids(job, n)
        if _find(ex, b) is None:
            return n, _finish(ex, a)
        n += 1
        job["cvn"] = n
    raise RuntimeError(f"TL ↔ USDT çevirmesi {son} turda tamamlanmadı")


def _done(job, n, fee, lim, tot):
    job["cvn"], job["cvt"] = n + 1, time.time()
    job["cfee"] = round(float(job.get("cfee") or 0) + fee, 4)
    job["clim"] = round(float(job.get("clim") or 0) + lim, 2)
    job["ctot"] = round(float(job.get("ctot") or 0) + tot, 2)


def ready(job):
    """Yeni tur açılabilir mi? İlk çağrıda ekrana ne yapılacağı yazılır; tur bitince bakiyenin oturması beklenir."""
    if not job.get("cvw"):
        job["cvw"] = 1
        job["msg"] = "TL ↔ USDT çevriliyor: önce limit emir (en çok 1 dk), dolmazsa piyasa"
        return False
    return time.time() - float(job.get("cvt") or 0) >= SETTLE


def buy(ex, job, short, budget, spare=0.0):
    """TL ile `short` USDT alır, en çok `budget` TL harcar. spare: kalan, borsanın en küçük emrinden azsa bütçenin üstüne
    çıkılabilecek boş TL (Spot masasının parası sayılmaz). Dönen: alınan net USDT (eksik kalabilir; çağıran karar verir)."""
    n, o = _round(ex, job)
    a0, b0 = _book(ex)
    if o is None:
        px = _front(ex, "buy", a0, b0)
        sz = math.floor(min(budget / float(px), short * 1.006 + 0.02) * 100) / 100
        if sz >= MIN_USDT:
            o = _limit(ex, "buy", sz, px, _ids(job, n)[0])
    q, tl, fu, _ = _fill(o)
    net, left = q - fu, budget - tl
    if net < short - 1e-6:
        a1 = float(_book(ex)[0])
        if a1 > float(a0) * (1 + KAY):
            _done(job, n, fu, q, q)
            job["msg"] = "TL kuru hızla oynadı; çevirme birazdan yeniden denenecek"
            return net
        low = MIN_USDT * a1 * 1.02  # borsanın en küçük emri: eksik ondan azsa o kadar alınır (fazlası USDT olarak OKX TR'de kalır)
        want = max(low, min((short - net) * a1 * 1.006 + 1, left))
        if want > left + spare:
            _done(job, n, fu, q, q)
            return net
        try:
            m = _market(ex, "buy", f"{math.floor(want * 100) / 100:.2f}", _ids(job, n)[1], True)
        except RuntimeError:
            _done(job, n, fu, q, q)  # kesin ret: limitin aldığı kısım kayda geçer (iptal / hata yazısında söylenir)
            raise
        q2, _, f2, _ = _fill(m)
        net, fu = net + q2 - f2, fu + f2
        _done(job, n, fu, q, q + q2)
    else:
        _done(job, n, fu, q, q)
    return net


def sold_before(ex, job):
    """Bu işin satışı daha önce başlamış mı (sert kapanmadan sonra USDT ikinci kez taşınmasın)?"""
    a, b = _ids(job, 0)
    return _find(ex, a) is not None or _find(ex, b) is not None


def sell(ex, job, usdt):
    """`usdt` kadar USDT'yi TL'ye çevirir. Dönen: (ele geçen net TL, satılmadan kalan USDT, kalanın sebebi). Tek tur; aynı işte
    yeniden çağrılırsa önceki emirlerin sonucunu okur, satılmış kısmı bir daha satmaz."""
    a, b = _ids(job, 0)
    m, o = _find(ex, b), _finish(ex, a)
    if m is not None and m.get("state") not in END:
        raise OSError("piyasa emrinin sonucu bekleniyor")
    a0, b0 = _book(ex)
    if o is None and m is None and usdt >= MIN_USDT:
        o = _limit(ex, "sell", math.floor(usdt * 100) / 100, _front(ex, "sell", a0, b0), a)
    q, tl, _, ft = _fill(o)
    left, why = usdt - q, ""
    if m is None and left >= 0.01:
        for _ in range(5):  # iptal edilen emrin tuttuğu USDT bakiyeye dönene kadar
            if ex.trading("USDT") >= left - 0.01:
                break
            time.sleep(1)
        left = math.floor(min(left, ex.trading("USDT")) * 100 + 1e-6) / 100
        if left < MIN_USDT:
            why = "kalan tutar borsanın en küçük emrinin altında"
        elif float(_book(ex)[1]) < float(b0) * (1 - KAY):
            why = "kur hızla düştü"
        else:
            try:
                m = _market(ex, "sell", f"{left:.2f}", b, False)
            except RuntimeError as e:
                why = f"borsa piyasa emrini almadı ({str(e)[:80]})"
    q2, tl2, _, f2 = _fill(m)
    px = (tl + tl2) / (q + q2) if q + q2 > 0 else 0
    if not job.get("cvt"):
        _done(job, 0, (ft + f2) / px if px else 0.0, q, q + q2)
    rem = math.floor(max(0.0, usdt - q - q2) * 100 + 1e-6) / 100
    return max(0.0, tl + tl2 - ft - f2), rem, why or ("bakiyede görünmedi" if rem >= 0.01 else "")
