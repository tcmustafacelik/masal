"""Haber yalnız yasak koyar (madde 2): al sinyali üretmez.

OKX duyurularında bir coin için hack / güvenlik olayı, delist ya da çekim durdurma geçiyorsa, ya da OKX Global'de
o coinin bütün ağlarında çekim kapalıysa, o coin 24 saat yeni alıma kapalıdır. Eldeki kademeler kendi kurallarıyla
satılmaya devam eder. Veri arka planda 10 dakikada bir okunur; ana tur beklemez. Okunamazsa eldeki yasaklar sürer.
"""
import json
import re
import threading
import time
import urllib.request

BAN_H = 24
EVERY = 600
_KW = re.compile(r"delist|hack|exploit|security incident|compromis|(suspen|halt|pause)\w*\b[^.]{0,40}withdraw|withdraw\w*\b[^.]{0,20}(suspen|halt|pause)", re.I)
_PAIR = re.compile(r"\b([A-Z][A-Z0-9]{1,11})\s*[/-]\s*(USDT|USDC|USD|BTC|ETH|EUR|TRY)\b")
_SUF = re.compile(r"^([A-Z][A-Z0-9]{1,11}?)(USDT|USDC|TRY|EUR)$")
_TOK = re.compile(r"\b[A-Z][A-Z0-9]{1,11}\b")
_SKIP = {"OKX", "USD", "USDT", "USDC", "EUR", "TRY", "API", "SPOT", "UTC", "AND", "THE", "FOR", "NFT", "DEX", "CEX", "KYC",
         "P2P", "AML", "EEA", "UK", "US", "AUS", "OTC", "ETF", "APY", "VIP", "PM", "AM", "GMT"}
BANS = {}      # coin -> (bitiş ms, sebep, kaynak)
_SEEN = {}     # coin -> çekim kapalılığının ilk görüldüğü an (ms)
_ST = {"t": None, "last": 0.0, "err": ""}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "masal-bot", "Accept-Language": "en-US"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def _why(title):
    t = title.lower()
    return ("hack / güvenlik olayı" if re.search(r"hack|exploit|security|compromis", t)
            else "çekim durdu" if "withdraw" in t else "delist")


def _scan(known):
    now = time.time() * 1000
    found, err = {}, ""
    try:
        _ann(known, now, found)
    except Exception as e:
        err = f"duyurular: {e}"[:120]
    _wd(known, now, found)
    return found, err


def _ann(known, now, found):
    for p in (1, 2):
        d = _get(f"https://www.okx.com/api/v5/support/announcements?page={p}")
        for x in ((d.get("data") or [{}])[0].get("details") or []):
            title, ts = str(x.get("title") or ""), float(x.get("pTime") or 0)
            if not _KW.search(title) or now - ts > BAN_H * 3600_000:
                continue
            pairs = _PAIR.findall(title)
            # "ABC/BTC paritesi" başlığında yalnız ABC (taban) yasaklanır; parite ekli tek kelime (ABCUSDT) de ABC sayılır
            quotes = {q for b, q in pairs}
            toks = {b for b, q in pairs} | {(_SUF.match(t).group(1) if _SUF.match(t) else t) for t in _TOK.findall(title)}
            toks -= quotes - {b for b, q in pairs}
            for c in toks - _SKIP:
                if c in known:
                    found[c] = (ts + BAN_H * 3600_000, _why(title), "OKX duyurusu: " + title[:90])


def _wd(known, now, found):
    try:  # OKX Global: coinin hiçbir ağında çekim açık değilse "çekim durdu"
        from . import transfer
        ex = transfer.Ex("https://www.okx.com", "OKXG")
        if ex.ok:
            ok = {}
            for r in ex.req("GET", "/api/v5/asset/currencies"):
                c = r.get("ccy")
                if c in known:
                    ok[c] = ok.get(c, False) or bool(r.get("canWd"))
            # yanlış alarmı azaltmak için: çekim kapalılığı en az 10 dk arayla iki taramada görülürse yasak konur
            for c, w in ok.items():
                if w:
                    _SEEN.pop(c, None)
                elif now - _SEEN.setdefault(c, now) >= 600_000:
                    found[c] = (now + BAN_H * 3600_000, "çekim durdu", "OKX Global çekim listesi: bütün ağlarda çekim kapalı")
    except Exception as e:
        _ST["err"] = f"çekim listesi: {e}"[:120]


def kick(known):
    """known: izlenen ve eldeki coinlerin kısaltmaları (BTC, ETH…)."""
    if (_ST["t"] and _ST["t"].is_alive()) or time.time() - _ST["last"] < EVERY:
        return

    def run(k=frozenset(known)):
        try:
            _ST["err"] = ""
            found, err = _scan(k)  # duyurular okunamasa da çekim listesinden bulunan yasaklar uygulanır
            for c, v in found.items():
                if v[0] > BANS.get(c, (0, ""))[0]:
                    BANS[c] = v
            _ST["err"] = err or _ST["err"]
        except Exception as e:
            _ST["err"] = str(e)[:120]
        _ST["last"] = time.time()
    _ST["t"] = threading.Thread(target=run, daemon=True)
    _ST["t"].start()


def dump():
    """Kayda yazılacak hâl: yasaklar ve çekim kapalılığının ilk görüldüğü anlar (bot yeniden başlayınca kaybolmasın)."""
    now = time.time() * 1000
    return {"bans": {c: list(v) for c, v in dict(BANS).items() if v[0] > now}, "seen": dict(_SEEN),
            **({"warned": dict(_WARNED)} if _WARNED else {})}  # uyarısı verilmiş haberler: oturum değişince yinelenmesin


def load(d):
    """Oturum başında kayıttaki yasaklar geri yüklenir: yasak oturum değişince 10 dk boşa düşmez."""
    if not isinstance(d, dict):
        return
    now = time.time() * 1000
    for c, v in (d.get("bans") or {}).items():
        try:
            if float(v[0]) > now and float(v[0]) > BANS.get(c, (0,))[0]:
                BANS[c] = (float(v[0]), str(v[1]), str(v[2]) if len(v) > 2 else "")
        except (TypeError, ValueError, IndexError):
            continue
    for c, t in (d.get("warned") or {}).items() if isinstance(d.get("warned"), dict) else []:
        try:
            _WARNED.setdefault(c, [float(t[0]), str(t[1])])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
    for c, t in (d.get("seen") or {}).items():
        try:
            if now - float(t) < 6 * 3600_000:  # çok eski gözlem yeniden doğrulanır
                _SEEN.setdefault(c, float(t))
        except (TypeError, ValueError):
            continue


MODE = "yasak"  # "uyari": kötü haber alımı engellemez, yalnız ekranda ve günlükte uyarı olur (ayar: haber_mode)


def flagged(inst):
    """Coin için geçerli kötü haber var mı (moddan bağımsız): (True, sebep) / (False, '')."""
    c = str(inst).split("-")[0].upper()
    v = BANS.get(c)
    if not v or v[0] <= time.time() * 1000:
        return False, ""
    return True, v[1]


_WARNED = {}   # coin -> [uyarı anındaki haber bitişi (ms), haberin kimliği]: aynı haber için coin başına bir uyarı (bildirim seli olmaz)
PENDING = []   # gönderilmeyi bekleyen "haberli coin alındı" bildirimleri (ana tur drain() ile alır)


def buy_warn(inst):
    """Alım kayda geçerken çağrılır. Uyarı modunda kötü haberli coin alındıysa günlüğe yazılacak metni döndürür ve
    bildirimi sıraya koyar; değilse '' döner. Aynı haber süresince aynı coin için yalnız ilk alımda uyarır
    (sonraki kademeler ve öbür masa yeniden bildirim üretmez)."""
    try:
        if MODE != "uyari":
            return ""
        hb, why = flagged(inst)
        c = str(inst).split("-")[0].upper()
        if not hb:
            return ""
        # Haberin kimliği sebep + kaynaktır, bitiş anı değil: çekim listesinden gelen haber her taramada (10 dk) bitişini
        # ileri alır; bitişe bakılsaydı aynı haber için her yeni kademede yeniden bildirim giderdi.
        v, now = BANS[c], time.time() * 1000
        sig = f"{v[1]}|{v[2] if len(v) > 2 else ''}"
        w = _WARNED.get(c)
        if w and w[1] == sig and now < w[0]:
            return ""
        _WARNED[c] = [v[0], sig]
        for k in [k for k in _WARNED if k not in BANS]:
            del _WARNED[k]
        text = f"Haberli coin alındı: {c} ({why}). Haber denetimi yalnız uyarı modunda olduğu için alım engellenmedi."
        PENDING.append(text)
        return text
    except Exception:
        return ""  # uyarı yazılamasa da alım kaydı bozulmaz


def drain():
    """Sıradaki uyarı bildirimlerini verir ve sırayı boşaltır."""
    out = PENDING[:]
    del PENDING[:len(out)]
    return out


def banned(inst):
    """Coin şu an haber yasağında mı: (True, sebep) / (False, ''). Uyarı modunda hiçbir coin yasaklı sayılmaz."""
    if MODE == "uyari":
        return False, ""
    c = str(inst).split("-")[0].upper()
    v = BANS.get(c)
    if not v:
        return False, ""
    if v[0] <= time.time() * 1000:
        BANS.pop(c, None)
        return False, ""
    return True, v[1]


def public():
    now = time.time() * 1000
    return {"bans": [{"sym": c, "until": int(v[0]), "why": v[1], "src": v[2] if len(v) > 2 else ""}
                     for c, v in sorted(BANS.items()) if v[0] > now],
            "err": _ST["err"], "at": int(_ST["last"] * 1000), "mode": MODE}
