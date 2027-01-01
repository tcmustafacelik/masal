"""Geniş liste (1.236.0): Atılım ve Hisse'nin ölçülen listesinin yanında radarda görünen ve elle açılabilen coinler / hisseler, hacim sırasıyla.

Bot bunların ilk alkac.ek kadarında kendisi de işlem açar (auto; 0 = yalnız ölçülen liste, 51 = radarın tamamı). Aynı mumda masanın
kendi listesi önce girer (deneme.decide). İşlemi kim açarsa açsın masa yönetir (stop, hedef, kademe, süre). Listeye yalnız masanın yönetebileceği sözleşme girer: OKX USDT vadelisi, canlı,
en az AGE gündür işlem görüyor, günlük hacmi ve alış-satış farkı yeterli, bakım teminatı okunmuş ve MMR'yi geçmiyor.

Kaldıraç (lev_top): en çok HI (20x). Küçük coinlerde OKX'in bakım teminatı büyük olduğundan stop, tasfiyeye kalan yolun en çok %80'inde
kalacak en yüksek kaldıraç seçilir. Veri herkese açık; arka planda okunur, ana tur beklemez. Okunamazsa liste boştur ya da eskisi kalır."""
import re
import threading
import time

from . import httpcache

LIMIT = 60             # masada en çok bu kadar sembol (kendi listesi dahil)
VOL = {"k": 5e6, "h": 1e6}   # USDT: günlük en az hacim
SPREAD = 0.001         # en çok alış-satış farkı
AGE = 30               # gün: yeni listelenen alınmaz
MMR = 0.02             # ilk basamak bakım teminatı en çok
FEE = 0.001            # kapanış ücreti + kayma payı
EVERY, TIER_T, OLD = 3600, 24 * 3600, 6 * 3600
CAT = {"1": "k", "3": "h"}   # OKX instCategory: kripto / hisse
STABLE = {"USDC", "USDT", "DAI", "FDUSD", "TUSD", "USDE", "USDG", "PYUSD", "EURC"}
_S = {"t": 0.0, "k": (), "h": (), "sp": {}}  # tek parça değişir (_S = {...}); okuyan işlev bir kez alır, iki tarama karışmaz
_TIER = {}             # coin -> (okunduğu an, ilk basamağın bakım teminatı oranı, o basamağın en çok sözleşmesi)
_TH = {"t": None, "try": 0.0, "eksik": False}


def _get(path):
    d = httpcache.get_json("https://www.okx.com/api/v5/" + path, timeout=10, headers={"User-Agent": "masal/1.0"})
    if d.get("code") != "0":
        raise RuntimeError(d.get("msg") or "okunamadı")
    return d["data"]


def _f(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def pick(ins, tick, now):
    """Uygun sözleşmeler, hacmi büyükten küçüğe: {"k": [(coin, sözleşme)], "h": [...]}. Saf işlev."""
    T, out = {t.get("instId"): t for t in tick}, {"k": [], "h": []}
    for x in ins:
        i, kind = str(x.get("instId") or ""), CAT.get(str(x.get("instCategory") or ""))
        c, t = i.split("-")[0], T.get(i)
        if not kind or not t or i != f"{c}-USDT-SWAP" or x.get("state") != "live" or x.get("ruleType", "normal") != "normal" or c in STABLE or not re.fullmatch("[A-Z0-9]{1,16}", c) or _f(x.get("ctMult") or 1) != 1:
            continue
        last, bid, ask = _f(t.get("last")), _f(t.get("bidPx")), _f(t.get("askPx"))
        vol = _f(t.get("volCcy24h")) * last
        sp = {"ct": _f(x.get("ctVal")), "lot": _f(x.get("lotSz")), "min": _f(x.get("minSz")), "lever": _f(x.get("lever"))}
        if vol < VOL[kind] or not 0 < bid < ask or ask / bid - 1 > SPREAD or not min(sp.values()) > 0:
            continue
        if not 0 < _f(x.get("listTime")) <= (now - AGE * 86400) * 1000:
            continue
        out[kind].append((vol, c, sp))
    return {k: [(c, sp) for _, c, sp in sorted(v, key=lambda z: -z[0])] for k, v in out.items()}


def stop_max(lev, mmr):
    """Bu kaldıraç ve bakım teminatında stopun girişe en çok uzaklığı (tasfiyeye kalan yolun %80'i); eksiyse yer yok."""
    return 0.8 * (1 / max(1, int(lev or 1)) - mmr - FEE)


def tier(c):
    """(bakım teminatı, ilk basamağın en çok sözleşmesi) ya da None."""
    t = _TIER.get(c)
    return t[1:] if t else None


def lev_top(c, base, sp=None):
    """Bu coinde masanın kullanabileceği en yüksek kaldıraç; stop (base) tasfiyeden güvenli uzakta kalmıyorsa 0."""
    from .deneme import HI, LEVS
    sp, t, n = sp or _S["sp"].get(c), tier(c), 0
    if sp and t and base > 0:
        for x in LEVS:
            if x <= min(sp["lever"], HI) and base <= stop_max(x, t[0]):
                n = x
    return n


def coins(kind, own=(), S=None):
    """Listedeki ek semboller (masanın kendi listesi hariç). Çok eskiyse boş: hacmi bilinmeyen coin açılmaz."""
    S = S or _S
    if time.time() - S["t"] > OLD:
        return ()
    return tuple(c for c in S[kind] if c not in own)


def auto(kind, own=(), S=None):
    """Botun kendiliğinden de işlem açtığı ekler: listenin ilk alkac.ek sembolü."""
    from . import alkac
    return coins(kind, own, S)[:alkac.ek()]


def view(kind, own, base):
    """Ekrana: [[sembol, en yüksek kaldıraç, sözleşme büyüklüğü, miktar adımı, en az miktar, bot kendisi de açar mı (1 / 0)]]."""
    S, out = _S, []
    oto = auto(kind, own, S)
    for c in coins(kind, own, S):
        sp = S["sp"][c]
        t = lev_top(c, base, sp)
        if t:
            out.append([c, t, sp["ct"], sp["lot"], sp["min"], int(c in oto)])
    return out


def scan(now=None):
    global _S
    from . import deneme, deneme_h
    now = now or time.time()
    P = pick(_get("public/instruments?instType=SWAP"), _get("market/tickers?instType=SWAP"), now)
    res, spec, eksik = {}, {}, False
    for kind, own in (("k", deneme.COINS), ("h", deneme_h.COINS)):
        L = []
        for c, sp in P[kind]:
            if c in own:
                continue
            if len(L) >= LIMIT - len(own):
                break
            if now - (_TIER.get(c) or (0,))[0] > TIER_T:
                try:
                    r = _get(f"public/position-tiers?instType=SWAP&tdMode=isolated&instFamily={c}-USDT")
                    L1 = [(_f(x.get("mmr")), _f(x.get("maxSz"))) for x in r if str(x.get("tier")) == "1"]
                    if L1 and min(min(x) for x in L1) > 0:
                        _TIER[c] = (now, max(m for m, _ in L1), min(z for _, z in L1))
                except Exception as e:
                    eksik = True
                    print(f"Geniş liste: {c} bakım teminatı okunamadı: {e}"[:140])
                time.sleep(0.25)  # OKX sınırı: 2 sn'de 10 istek
            if c in _TIER and _TIER[c][1] <= MMR:
                L.append(c)
                spec[c] = sp
        res[kind] = tuple(L)
    _S, _TH["eksik"] = {**res, "sp": spec, "t": now}, eksik


def kick():
    """Saatte bir arka planda yeniler; olmazsa ya da bir coin eksik okunduysa 5 dk sonra yeniden dener."""
    now = time.time()
    if now - _S["t"] < (300 if _TH["eksik"] else EVERY) or now - _TH["try"] < 300 or (_TH["t"] and _TH["t"].is_alive()):
        return
    _TH["try"] = now

    def run():
        try:
            scan()
            print(f"Geniş liste: {len(_S['k'])} coin, {len(_S['h'])} hisse uygun")
        except Exception as e:
            print("Geniş liste okunamadı:", e)
    _TH["t"] = threading.Thread(target=run, daemon=True, name="genis")
    _TH["t"].start()
