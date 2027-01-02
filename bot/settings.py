"""Uygulamadaki Ayarlar ekranının kaydettiği docs/ayarlar.json dosyasını okur ve bota uygular.

Tutarlar yüzde olarak tutulur; böylece bottaki para değiştikçe hepsi kendiliğinden ölçeklenir.
"""
import copy
import json
import math
import os

from . import config

PATH = os.path.join(os.path.dirname(__file__), "..", "docs", "ayarlar.json")

DEFAULTS = {
    "live": False,          # eski anahtar: apply her zaman True yapar (deneme modu yok; masalar "on" ile açılıp kapanır)
    "lang": "",             # uygulama ve bildirim dili (bulutta; boşsa Türkçe ve cihaz seçimi geçerli)
    "theme": "",            # uygulama teması (bulutta; boşsa cihaz seçimi geçerli)
    "accent": "",           # vurgu rengi (kehribar, okyanus, zümrüt, ametist, grafit)
    "paused": False,        # True: gerçek hesapta yeni alım yapılmaz (açık pozisyonlar korunur)
    "stop_all": False,      # True: bütün masalarda (Spot, Global, Futures, Hisse, Simya) yeni giriş ve elle alım durur (port.tick)
    "live_reset": 0,        # zaman damgası değişince Spot acil freni kalkar, bot girilen bütçeyle yeniden başlar
    "liquidate": 0,         # zaman damgası; yeniyse gerçek hesaptaki her şey satılır
    "sell": {"ts": 0, "insts": []},
    "clear": 0,  # zaman damgası yeniyse eski kayıtlar (akış, aktarım geçmişi, masa günlükleri, bildirimler) temizlenir
    "clear_all": 0,  # zaman damgası yeniyse (clear ile birlikte) işlem geçmişleri de silinir
    "xfer": {"daily_max": 10000, "sweep_on": True, "sweep_pct": 50, "sweep_days": 7, "sweep_min": 10, "use_bot": False, "wd_on": False,
             "auto_split": "split",  # "off" | "split" (kalan Global spota) | "simya" (yeni yatırmanın tamamı Simya'ya)
             # Simya payı (transfer._mpay_step): dışarıdan gelen her yeni yatırmanın meme_pct yüzdesi SOL olarak Simya'ya gider
             "meme_on": True, "meme_pct": 10},
    "dust": [],
    "gspot": {"hand_sync": True, "on": True, "real": False, "auto": True, "budget": 50.0, "max_loss": 15.0, "use_pct": 85.0, "coins": 30,
              "reset": 0,  # zaman damgası değişince zarar sınırında durmuş masa yeniden başlar (gspot.step; eskiden burada yoktu, _merge atıyordu)
              "add_fold": 0.0},  # Global spot masası ($) · add_fold: otomatik bölüştürmeyle eklenenlerden bütçe ayarına katılmış kısım (uygulama yazar)
    "ban": {"spot": [], "lev": [], "gspot": [], "meme": []},  # kara liste: masa başına yeni işlem açılmayacak coinler
    "haber_mode": "yasak",  # haber denetimi: "yasak" = kötü haberli coinde 24 saat yeni alım yok; "uyari" = alım engellenmez, yalnız uyarılır
    "buy": [],  # uygulamadan elle alım istekleri [{id, ts, inst, amt (TL)}]
    "desk_cmd": [],  # futures elle kapat/aç, Simya elle sat, eşleştir istekleri
    "kural_req": [],  # Kurallar menüsü istekleri (bot.kurallar): elle test, öneriyi uygula / reddet, yedek al / geri dön / sil
    # Simya masası (Solana, Simya cüzdanı): otomatik bölüştürmeden pay almaz; bütçe cüzdandaki tutardır, kâr masada kalır.
    # on: sinyal motoru (ajanlar) · real: gerçek alım-satım (uygulamadaki masa anahtarı) · max_loss 0 = toplam zarar freni kapalı (1.183.0 varsayılan 15 USDT)
    "meme": {"hand_sync": True, "dust_auto": True, "on": True, "real": False, "wallet": "", "size_pct": 15, "max_pos": 10, "min_liq": 10000, "liq_auto": True, "max_fdv": 20000000,
             "min_age_min": 5, "max_age_h": 168, "max_m5": 20, "min_ratio": 1.2, "min_buys": 6, "max_h1": 0, "max_slip": 3.0, "max_loss": 15.0, "safe_fix": 0, "real_reset": 0,
             # Bekçi tuzak kontrolleri (varsayılan açık): havuz kilidi, mint / dondurma yetkisi, ilk 10 cüzdan payı (0 = kapalı)
             "need_lp_lock": True, "no_authority": True, "max_top10": 30},
    "xfer_cancel": [],  # iptal edilecek aktarım istekleri (id listesi)
    "xfer_req": [],  # uygulamadan aktarım istekleri [{id, ts, dir, amt, src}]; her biri bir kez işlenir
    "convert": {"ts": 0},
    "target": {"on": False, "amount": 20000, "mode": "profit"},  # açıksa hedefe ulaşınca her şey satılır ve bot durur
    # Atılım masası (bot.deneme): videodaki giriş fikirlerinin yorumu, kendi bütçesiyle. Kapalı ve bütçesiz gelir; açmak ve
    # bütçeyi yazmak kullanıcınındır. start: "Aç" anı (yeni çalışma). Bozuk değer: masa kapalı sayılır
    "deneme": {"on": False, "budget": 0.0, "lev": 3, "brk": True, "vwap": False, "fund": False, "stop_pct": 50, "start": 0, "lev_auto": True},
    # Atılım · Hisse (bot.deneme_h): aynı masa, hisselerde; ayrı bütçe
    "denemeh": {"on": False, "budget": 0.0, "lev": 3, "brk": True, "vwap": False, "fund": False, "stop_pct": 50, "start": 0, "lev_auto": True},
    # KALDIRILAN eski Futures (1.228.0): hep kapalı; yalnız aktarım kodunun okuduğu iki alan durur
    "lev": {"on": False, "real": False, "real_budget": 0.0, "add_fold": 0.0},
    # sell: seçili coinleri elle sat (zaman damgası yeniyse listedekiler bir kez satılır) · convert: zaman damgası yeniyse
    # alım-satım hesabındaki boş TL'nin tamamı seçili pariteye çevrilir · target.mode: "profit" = toplam kâr bu tutara
    # ulaşınca; "total" = bottaki para + kasadaki yedek toplamı bu tutara ulaşınca
    "quote": "USDT",        # yeni alımların paritesi: TRY, USDT ya da USDC
    "budget": 2000,         # bottaki başlangıç parası (TL)
    "kasa": 10000,          # hesaptaki toplam kasa (TL)
    "topup": {"amount": 250, "profit_pct": 5, "days": 7},
    "risk": {"daily_loss_pct": 3, "kill_pct": 15,
             "port_day_pct": 8, "port_week_pct": 15,  # portföy düşüş freni (%); 0 = o ufuk kapalı
             "port_fix": 0},  # 1.211.1 frenlerin bir kerelik düzeltmesi yapıldı mı (RISK_FIX; uygulama yazar)
    "grid": {"lot_pct": 4, "use_pct": 40},  # Spot: alım tutarı ve kullanım payı (bottaki paranın yüzdesi)
    "spot": {"hand_sync": True},
    "notify": {"enabled": False, "topic": "", "trades": True, "alerts": True, "daily": True, "money": True, "rules": True, "daily_hour": 21, "cleared": 0,
               "xj_clr": 0, "xl_clr": 0},  # Kasalar: Aktarımlar / Kayıt listesinin temizlendiği an (ms; yalnız ekran, bot kaydı silmez)
    # Al-kaç: bütün masaların kuralı. r: masa başına kullanıcının değerleri (None = kodun kuralı, alkac.RULES; sınırlar alkac.FIELDS)
    "alkac": {"lock_pct": 40, "cap_pct": 70, "maker": True, "dk": 15, "ek": 51,
              "r": {d: dict.fromkeys(("tp", "sl", "hold", "look", "coins", "part", "rest")) for d in ("spot", "global", "atilim", "ahis", "simya")}},
}


_BAD = object()


def _coerce(d, v):
    """Dosyadaki değeri varsayılanın türüne getirir; getirilemiyorsa (boş, bozuk, yanlış tür) _BAD döner."""
    if isinstance(d, bool):
        return bool(v) if isinstance(v, (bool, int)) else _BAD
    if isinstance(d, (int, float)):
        if isinstance(v, str):
            try:
                v = float(v.replace(",", "."))
            except ValueError:
                return _BAD
        if isinstance(v, bool):
            return int(v)
        return v if isinstance(v, (int, float)) and math.isfinite(v) else _BAD
    if isinstance(d, str):
        return v if isinstance(v, (str, dict)) else _BAD  # şifreli alanlar (bildirim konusu) sözlük olarak durur
    if isinstance(d, list):
        return v if isinstance(v, list) else _BAD
    if isinstance(d, dict):
        return v if isinstance(v, dict) else _BAD
    return v


def _merge(base, extra, bad=None, path="", _own=False):
    out = base if _own else copy.deepcopy(base)  # _own: iç içe çağrıda taban zaten bu çağrıya ait kopyadır
    for k, v in (extra or {}).items():
        if k not in out:
            continue
        if isinstance(v, dict) and isinstance(out[k], dict):
            out[k] = _merge(out[k], v, bad, path + k + ".", True)
            continue
        c = _coerce(out[k], v)
        if k == "gate" and not isinstance(v, bool):
            c = _BAD  # koruma kapısı yalnız açık bir false ile kapanır (0 / "0" bozuk sayılır)
        if c is _BAD:
            if bad is not None:
                bad.append(path + k)
        else:
            out[k] = c
    return out


_GOOD = {}
_FILE = {"key": None, "data": None}  # açılmış ayar dosyası: mtime/boyut değişmediyse yeniden okunup çözülmez
MEME_GUARD_SW = ("need_lp_lock", "no_authority")
MEME_GUARD_NUM = {"max_top10": (0, 100), "min_age_min": (5, 1440)}
# Bozuk gelirse varsayılanı zararsız olan alanlar (görünüm, bildirim, tek seferlik istek listeleri)
_SOFT = {"deneme", "denemeh", "spot", "meme", "alkac", "clear_all", "ban", "haber_mode", "lang", "theme", "accent", "notify", "dust", "buy", "desk_cmd", "kural_req", "xfer_cancel", "xfer_req", "sell", "convert", "clear", "liquidate"}
# ("haber_mode" bozuk gelirse temkinli olan "yasak" geçerlidir)
_SOFT_PATHS = ("xfer.auto_split", "xfer.meme_on", "xfer.meme_pct", "lev.add_fold", "gspot.add_fold", "gspot.reset", "risk.port_fix")


def _soft(path):
    return path.split(".")[0] in _SOFT or any(path == p or path.startswith(p + ".") for p in _SOFT_PATHS)


def _get(d, path):
    for k in path.split("."):
        d = d[k]
    return d


def _put(d, path, v):
    ks = path.split(".")
    for k in ks[:-1]:
        d = d[k]
    d[ks[-1]] = v


PUB = ("lang", "theme", "accent")  # ayar dosyasında şifresiz durabilen alanlar (uygulamadaki SET_PUB ile aynı)


def _open(data):
    """Ayar dosyasını açar. Şifreli kutunun (sec) dışında yalnız PUB alanları kabul edilir: depoya yazabilen ama şifreyi
    bilmeyen biri düz alan ekleyerek bota komut (aktarım, alım, satış) veremesin (güvenlik taraması 1.164.0).
    Şifre tanımlıyken kutusuz dosya da kabul edilmez (ValueError): bot bu ayarla çalışmaz, son geçerli ayar kullanılır."""
    from . import vault
    if vault.is_sealed(data.get("sec")):
        return _deep(vault.unseal(data["sec"]), {k: v for k, v in data.items() if k in PUB})
    if vault.password() and any(k not in PUB for k in data):
        raise ValueError("ayar dosyası şifresiz; düz yazılmış ayar kabul edilmez")
    return data


def _deep(base, over):
    """Düz yazılmış alanlar şifrelinin üstüne alan alan yazılır (ör. {"lev": {"brk_h": 6}} lev'in yalnız o alanını değiştirir)."""
    out = dict(base)
    for k, v in over.items():
        out[k] = _deep(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def peek(key):
    """Ayar dosyasındaki tek bir ham alan (DEFAULTS'ta olmayan, ör. uygulamanın "bu ayarlarla test et" isteği).
    Ayarlar şifreli kutuda (sec) durduğu için kutunun içine de bakılır; okunamazsa None."""
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
        return _open(data).get(key)
    except Exception:
        return None


def load():
    """Ayarları okur. Dosya bozuksa ya da bir değer kullanılamaz durumdaysa (boş/yanlış tür) işlem ayarlarında
    varsayılana DÖNÜLMEZ: varsayılanda gerçek mod kapalı, bütçe ve zarar sınırları farklıdır; gerçek hesap yanlış
    ayarla işlem yapardı. Bozuk alan için oturumda en son okunan değer kullanılır (diğer alanlar, ör. durdur / hepsini
    sat, güncel okunur); hiç okunmadıysa tur hata verir (bot işlem yapmaz, borsadaki korumalar çalışır, "bot durdu"
    uyarısı gelir)."""
    data, bad = {}, []
    if os.path.exists(PATH):
        try:
            from . import vault
            stt = os.stat(PATH)
            key = (PATH, stt.st_mtime_ns, stt.st_size, vault.password(),
                   (os.environ.get("OKX_API_PASSPHRASE") or ""))
            if _FILE["key"] == key and isinstance(_FILE["data"], dict):
                data = copy.deepcopy(_FILE["data"])
            else:
                with open(PATH, encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    raise ValueError("beklenmeyen biçim")
                # Ayarlar uygulamada şifrelenir (herkese açık depoda okunmasın); kutunun dışındaki düz alanlardan yalnız
                # dil / tema / renk alınır (bkz. _open)
                data = _open(data)
                _FILE["key"], _FILE["data"] = key, data
                data = copy.deepcopy(data)
        except Exception as e:
            if "d" not in _GOOD:
                raise RuntimeError(f"Ayar dosyası okunamadı; bot bu ayarlarla çalışmaz (docs/ayarlar.json düzeltilmeli): {e}")
            _warn(f"Ayar dosyası okunamadı, son okunan ayarlar kullanılıyor: {e}")
            data = _GOOD["d"]
    s = _merge(DEFAULTS, data, bad)
    for path in bad:
        if "s" in _GOOD:
            try:
                _put(s, path, copy.deepcopy(_get(_GOOD["s"], path)))
            except (KeyError, TypeError):
                if not _soft(path):  # (kural önceki turda kullanılamaz sayılıp boşaltılmış olabilir)
                    raise
        elif not _soft(path):
            raise RuntimeError(f"Ayar kullanılamıyor: {path}; bot bu ayarlarla çalışmaz (docs/ayarlar.json düzeltilmeli)")
    if bad:
        _warn("Kullanılamayan ayar değeri atlandı (son geçerli değer kullanılıyor): " + ", ".join(bad[:6]))
    else:
        _GOOD.pop("warn", None)
    _GOOD["d"] = data
    if "xfer.auto_split" in bad or s["xfer"].get("auto_split") not in ("off", "split", "simya"):
        s["xfer"]["auto_split"] = "off"  # bozuk / tanınmayan değer: para aktarımı başlatan özellik kapalı sayılır
    mp = s["xfer"].get("meme_pct")
    if ("xfer.meme_on" in bad or "xfer.meme_pct" in bad or isinstance(mp, bool) or not isinstance(mp, (int, float))
            or not math.isfinite(mp) or mp < 0):
        s["xfer"]["meme_on"] = False  # bozuk değer: para gönderen özellik kapalı sayılır (son geçerli değere de dönülmez)
        if "xfer.meme_pct" in bad or not isinstance(mp, (int, float)) or isinstance(mp, bool) or not math.isfinite(mp) or mp < 0:
            s["xfer"]["meme_pct"] = 0
    else:
        s["xfer"]["meme_pct"] = min(float(mp), 50.0)  # tavan (transfer.MPAY_MAX_PCT)
    # Simya korumaları: bozuk değer son geçerli değere değil temkinli varsayılana döner (anahtarlar açık, yüzdeler
    # varsayılan); aralık dışı yüzde de varsayılana çekilir
    mm = s["meme"]
    for k in MEME_GUARD_SW:
        if "meme." + k in bad or not isinstance(mm.get(k), bool):
            mm[k] = True
    for k, (lo, hi) in MEME_GUARD_NUM.items():
        v = mm.get(k)
        if "meme." + k in bad or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
            mm[k] = DEFAULTS["meme"][k]
    if any(p.split(".")[0] == "spot" for p in bad):
        s["spot"] = copy.deepcopy(DEFAULTS["spot"])
    for k in ("deneme", "denemeh"):
        if any(p.split(".")[0] == k for p in bad):
            s[k] = copy.deepcopy(DEFAULTS[k])  # bozuk değer: Atılım masası kapalı sayılır
    apply(s)
    _GOOD["s"] = copy.deepcopy(s)
    return s


def _warn(text):
    if _GOOD.get("warn") != text:  # her turda (2 sn) değil, uyarı değişince yazılır
        _GOOD["warn"] = text
        print(text)


GSPOT_MAX_LOSS = 0.30  # Global spot: yeni alımı durduran toplam zarar en az bütçenin bu oranı (varsayılan 15/50 ile aynı oran)


# 1.211.1 (Mustafa'nın isteği, 29.12.2026): çok genişletilmiş frenler bir kez daraltılır: portföy freni fabrika değerlerine, Spot
# günlük kayıp sınırı Futures'ınkiyle aynı orana. Üçü de yalnız YENİ alımı durdurur (port.py, engine._can_open): satış başlatmaz,
# stop oynatmaz. Daha sıkı değere dokunulmaz; kapalı (0) portföy freni açılır. Uygulama aynı değerleri ayara yazıp "port_fix"
# koyar (src/app.ts: riskSafe); ondan sonra kullanıcının yazdığı geçerlidir, gizli üst sınır yoktur.
RISK_FIX = (1, {"port_day_pct": 8.0, "port_week_pct": 15.0, "daily_loss_pct": 10.0})


def risk_fix(r):
    """Ayarların "risk" bölümünü yerinde düzeltir (port_fix yazılmışsa hiçbir şey yapmaz). Dönen: düzeltme uygulandı mı."""
    if not isinstance(r, dict):
        return False
    try:
        if int(float(r.get("port_fix") or 0)) >= RISK_FIX[0]:
            return False
    except (TypeError, ValueError, OverflowError):
        pass
    for k, lim in RISK_FIX[1].items():
        try:
            v = float(r.get(k))
        except (TypeError, ValueError):
            v = 0.0
        if not 0 < v <= lim:
            r[k] = lim
    return True


def scale(s):
    """Kasaya göre ölçeklenen kurallar (kullanıcı para ekledikçe elle ayar gerekmesin):
      - "En fazla kayıp" sabit USDT tutarıdır; bütçe büyüyünce oransal olarak çok küçük kalıp masayı ilk dalgalanmada
        durdururdu. Etkin sınır = max(ayardaki tutar, bütçe × oran). Küçültmez, yalnız bütçeyle birlikte büyütür.
    Uygulama aynı hesabı gösterir (src/app.ts: levEff / gsMaxLoss)."""
    risk_fix(s.get("risk"))
    try:
        from . import alkac
        alkac.fix(s)
    except Exception:
        pass
    m = s.get("meme")
    if isinstance(m, dict) and int(float(m.get("safe_fix") or 0)) < 2:
        # 1.192.2 (Mustafa'nın isteği): zarar kes en çok %25, toplam zarar freni kapalıysa 10 USDT. Uygulama aynı değerleri bir kez
        # ayara yazar ve "safe_fix" koyar (1.199.0'da bir kez daha, yalnız zarar kes: 2); ondan sonra kullanıcının yazdığı geçerlidir (src/app.ts: memeSafe)
        try:
            if not m.get("safe_fix"):
                m["max_loss"] = float(m.get("max_loss") or 0) or 10.0
        except (TypeError, ValueError):
            pass
    g = s.get("gspot")
    if isinstance(g, dict) and g.get("auto", True) is not False:
        g.setdefault("raw", {"max_loss": g.get("max_loss")})
        try:
            g["max_loss"] = round(max(float(g.get("max_loss") or 0), GSPOT_MAX_LOSS * float(g.get("budget") or 0)), 2)
        except (TypeError, ValueError):
            pass


def apply(s):
    """Yüzdeleri 10.000 TL tabanına çevirip config'e yazar; motor bunları bakiyeye göre ölçekler."""
    # Deneme modu kaldırıldı: bütün masalar gerçek parayla çalışır (masa kapatmak için "on" kullanılır)
    s["live"] = True
    # "Masa açık" anahtarı gerçek masayı açar / kapatır (kapalı Global yeni alım yapmaz, eldekiler kuralla satılır)
    if isinstance(s.get("gspot"), dict):
        s["gspot"]["real"] = s["gspot"].get("on", True) is not False
    scale(s)
    base = config.START_CASH
    if s.get("quote") not in config.QUOTES:
        s["quote"] = "USDT"
    config.QUOTE = s["quote"]
    b = s.get("ban") if isinstance(s.get("ban"), dict) else {}
    # kara liste üç masada ortak: herhangi bir masadaki coin hepsinde yeni işlem açmaz
    allb = {config.ban_key(x) for k in ("spot", "lev", "gspot") for x in (b.get(k) or []) if isinstance(x, str) and x.strip()}
    config.BAN = {k: set(allb) for k in ("spot", "lev", "gspot")}
    # Simya: kendi listesi (token adresi ya da sembol) + ortak liste (aynı sembolde de yeni alım yok)
    config.BAN["meme"] = set(allb) | {config.ban_key(x) for x in (b.get("meme") or []) if isinstance(x, str) and x.strip()}
    config.RISK.update(risk_cfg(s["risk"], base))
    config.STRATEGIES["grid"].update(lot=base * s["grid"]["lot_pct"] / 100, max_use=s["grid"].get("use_pct", 40) / 100)


def risk_cfg(r, base=None):
    """Ayarların "risk" bölümü (yüzdeler) → motorun risk tutarları (config.RISK alanları). Saf işlev."""
    base = config.START_CASH if base is None else base
    return {
        "daily_loss_limit": base * r["daily_loss_pct"] / 100,
        "kill_switch": base * (1 - r["kill_pct"] / 100),
    }
