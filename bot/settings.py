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
             "auto_split": "split",  # "off" | "split" (yarı Futures, yarı Global spot) | "simya" (yeni yatırmanın tamamı Simya'ya)
             # Simya payı (transfer._mpay_step): dışarıdan gelen her yeni yatırmanın meme_pct yüzdesi SOL olarak Simya'ya gider
             "meme_on": True, "meme_pct": 10},
    "dust": [],
    "gspot": {"hand_sync": True, "on": True, "real": False, "yen": True, "auto": True, "trail": False, "preset": 0, "budget": 50.0, "max_loss": 15.0, "lot_pct": 10.0, "lot2_pct": 45.0,
              "lot3_pct": 77.0, "step_pct": 3.3, "step3_pct": 6.6, "lot_tp_pct": 3.5, "stop_pct": 10.0, "max_lots": 5,
              "max_coins": 5, "use_pct": 85.0, "sma_hours": 72, "trend_filter_pct": 5.0, "vol_filter": 4.0, "coins": 30, "instant": True,
              "reset": 0,  # zaman damgası değişince zarar sınırında durmuş masa yeniden başlar (gspot.step; eskiden burada yoktu, _merge atıyordu)
              "add_fold": 0.0},  # Global spot masası ($) · add_fold: otomatik bölüştürmeyle eklenenlerden bütçe ayarına katılmış kısım (uygulama yazar)
    "ban": {"spot": [], "lev": [], "gspot": [], "meme": []},  # kara liste: masa başına yeni işlem açılmayacak coinler
    "haber_mode": "yasak",  # haber denetimi: "yasak" = kötü haberli coinde 24 saat yeni alım yok; "uyari" = alım engellenmez, yalnız uyarılır
    "buy": [],  # uygulamadan elle alım istekleri [{id, ts, inst, amt (TL)}]
    "desk_cmd": [],  # futures elle kapat/aç, Simya elle sat, eşleştir istekleri
    "kural_req": [],  # Kurallar menüsü istekleri (bot.kurallar): elle test, öneriyi uygula / reddet, yedek al / geri dön / sil
    # Simya masası (Solana, Simya cüzdanı): otomatik bölüştürmeden pay almaz; bütçe cüzdandaki tutardır, kâr masada kalır.
    # on: sinyal motoru (ajanlar) · real: gerçek alım-satım (uygulamadaki masa anahtarı) · max_loss 0 = toplam zarar freni kapalı (1.183.0 varsayılan 15 USDT)
    "meme": {"hand_sync": True, "dust_auto": True, "gate": True, "on": True, "real": False, "wallet": "", "size_pct": 15, "max_pos": 10, "min_liq": 10000, "liq_auto": True, "max_fdv": 20000000,
             "min_age_min": 5, "max_age_h": 168, "tp_pct": 100, "tp_part": 50, "trail_from": 30, "trail_pct": 18, "sl_pct": 15,
             "max_hold_h": 6, "max_m5": 20, "min_ratio": 1.2, "min_buys": 6, "max_h1": 0, "max_slip": 3.0, "max_loss": 15.0, "safe_fix": 0,
             "real_reset": 0,
             # Kademeli kâr alma (varsayılan açık): +%be_pct'te stop alışa, +%tp1_pct'te %tp1_part, +%tp2_pct'te %tp2_part satılır
             "ladder_on": True, "be_pct": 15, "tp1_pct": 25, "tp1_part": 25, "tp2_pct": 50, "tp2_part": 25, "tp3_pct": 35, "tp3_part": 15,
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
    "lev": {"loss_fix": 0, "hand_sync": True, "on": True, "preset": 0, "bank": 100.0, "lev": 3, "risk_pct": 1.0, "max_pos": 3, "sl_atr": 6.0, "tp_atr": 24.0, "auto": True, "daily_loss_pct": 5, "fee_pct": 0.05, "slip_pct": 0.05, "coins": ["BTC", "ETH", "SOL", "XRP", "DOGE", "HYPE", "ZEC", "PEPE"], "brk_h": 20, "trend_h": 200, "trend_on": True, "real": False, "real_budget": 30.0, "real_lev": 3, "max_loss": 10.0, "real_reset": 0, "cross_ok": False, "ret": 0,
            "kural_on": False, "kural": {"dir": "both", "long_in": [], "long_out": [], "short_in": [], "short_out": []},
            "add_fold": 0.0, "lad_on": True},  # futures masası (OKX Global); kural: kendi kuralım (kaldirac.kural_lev). 1.183.0: ters pozisyon varsayılan kapalı; 1.185.0: kademe varsayılan açık
    # sell: seçili coinleri elle sat (zaman damgası yeniyse listedekiler bir kez satılır) · convert: zaman damgası yeniyse
    # alım-satım hesabındaki boş TL'nin tamamı seçili pariteye çevrilir · target.mode: "profit" = toplam kâr bu tutara
    # ulaşınca; "total" = bottaki para + kasadaki yedek toplamı bu tutara ulaşınca
    "strategy": "grid",
    "quote": "USDT",        # yeni alımların paritesi: TRY, USDT ya da USDC
    "budget": 2000,         # bottaki başlangıç parası (TL)
    "kasa": 10000,          # hesaptaki toplam kasa (TL)
    "topup": {"amount": 250, "profit_pct": 5, "days": 7},
    "risk": {"trade_pct": 10, "max_positions": 5, "stop_pct": 5, "daily_loss_pct": 3, "kill_pct": 15,
             "port_day_pct": 8, "port_week_pct": 15,  # portföy düşüş freni (%); 0 = o ufuk kapalı
             "port_fix": 0},  # 1.211.1 frenlerin bir kerelik düzeltmesi yapıldı mı (RISK_FIX; uygulama yazar)
    "grid": {"step_pct": 3, "lot_pct": 4, "lot_tp_pct": 4, "max_lots": 3, "max_coins": 3, "stop_pct": 7, "use_pct": 40, "trend_filter_pct": 1, "instant": True, "step3_pct": 4, "lot2_pct": 100, "lot3_pct": 100, "sma_hours": 20, "vol_filter": 2, "pos_tp_pct": 0, "trail": True},
    "dip": {"dip_pct": 3, "rsi_max": 35, "take_profit_pct": 4, "max_hold_hours": 48},
    "trend": {"trailing_pct": 4},
    # Trend avcısı (bot.trend; Spot + Global spot ortak): "auto" = yalnız son geçmiş test artıdaysa alır · "off" = kapalı ·
    # "on" = test şartı aranmadan açık. Metin olmalı; bozuk / tanınmayan değer "off" sayılır. ("trend" anahtarı Trend
    # takibi stratejisinin ayarıdır, o yüzden ayrı anahtar.)
    "avci": {"on": "auto"},
    # Hisse masası (OKX Global hisse/fon vadelisi, ör. NVDA-USDT-SWAP): açıkken "list"teki semboller Futures masasının
    # izlediği coinlere eklenir; aynı sinyal motoru, aynı bütçe, kaldıraç ve zarar sınırları (bkz. hisse_coins). Kapalı gelir.
    "hisse": {"on": False, "auto": True, "gate": True, "list": [], "pct": 50, "max_pos": 5, "kripto_max": 5},  # pct: Futures parasının hisseye ayrılan yüzdesi (10–90; 0 = ortak)
    # Spot yenileyici (bot.spot_yen): yen açıkken (varsayılan) Spot'un yeni alım kapısını ve dört kademe kuralını haftalık
    # test yönetir (yalnız Kademeli stratejide, TL ya da USDT paritesinde); kapalıysa masa kullanıcının kendi ayarıyla çalışır
    "spot": {"yen": True, "hand_sync": True},
    "kural": {"long_in": [], "long_out": []},  # kendi kuralım (şema: config.STRATEGIES["kural"]); boş liste = varsayılan örnek
    "notify": {"enabled": False, "topic": "", "trades": True, "alerts": True, "daily": True, "money": True, "rules": True, "daily_hour": 21, "cleared": 0},
    # Al-kaç: kilitli kâr ve ortak açık işlem sınırı. Kapıları açmaz (90 günlük test eksi). fix 1 olunca kullanıcının anahtarı geçerli.
    "alkac": {"on": True, "fix": 0, "desk_fix": 0, "lock_pct": 40, "cap_pct": 70, "maker": True,
              "d": {k: True for k in ("spot", "global", "fut", "atilim", "ahis", "simya")},  # Al-kaç anahtarı masa başına (Hisse, Futures ile)
              # masa başına kural (Ayarlar › Al-kaç): None = kodun kuralı (alkac.RULES); kullanıcı yazarsa o geçerli (alkac.FIELDS)
              "r": {d: dict.fromkeys(("tp", "sl", "hold", "look", "coins", "part", "rest")) for d in ("spot", "global", "fut", "hisse", "atilim", "ahis", "simya")}},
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
MEME_GUARD_SW = ("gate", "ladder_on", "need_lp_lock", "no_authority")
MEME_GUARD_NUM = {"be_pct": (1, 1000), "tp1_pct": (1, 1000), "tp1_part": (1, 100), "tp2_pct": (1, 1000), "tp2_part": (1, 100), "tp3_pct": (1, 1000), "tp3_part": (1, 100), "max_top10": (0, 100), "min_age_min": (5, 1440)}
# Bozuk gelirse varsayılanı zararsız olan alanlar (görünüm, bildirim, tek seferlik istek listeleri)
_SOFT = {"deneme", "denemeh", "spot", "hisse", "meme", "avci", "alkac", "clear_all", "ban", "haber_mode", "lang", "theme", "accent", "notify", "dust", "buy", "desk_cmd", "kural_req", "xfer_cancel", "xfer_req", "sell", "convert", "clear", "liquidate", "kural"}
# ("kural" bozuk gelirse bot durmaz: strateji "grid"e düşer, bkz. kural_rules · "haber_mode" bozuk gelirse temkinli olan "yasak" geçerlidir)
_SOFT_PATHS = ("lev.kural", "lev.kural_on", "xfer.auto_split", "xfer.meme_on", "xfer.meme_pct", "lev.add_fold", "gspot.add_fold", "gspot.yen", "gspot.reset", "lev.lad_on", "risk.port_fix")  # Futures kendi kuralım: türü bozuk gelirse bot durmaz, kural kullanılmaz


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


def kural_rules(k):
    """Ayarlardaki "kural" bölümünü config varsayılanıyla birleştirir: boş bırakılan liste varsayılan örnekten gelir.
    Sonuç geçerliyse temiz şema, bozuk ya da eksikse None döner (hata fırlatmaz)."""
    from . import engine
    k = k if isinstance(k, dict) else {}
    merged = {key: k.get(key) or copy.deepcopy(config.KURAL_VARSAYILAN[key]) for key in ("long_in", "long_out")}
    return engine.kural_temiz(merged)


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
    if not isinstance(s["hisse"].get("gate"), bool) or any(p.split(".")[0] == "hisse" for p in bad):
        s["hisse"]["gate"] = True  # bozuk değer: temkinli olan geçerli (test kapısı açık kalır)
    if "gspot.yen" in bad:
        s["gspot"]["yen"] = True  # bozuk değer: temkinli olan geçerli (kapıyı Global yenileyici yönetir; testi geçmeyen masa açılmaz)
    if any(p.split(".")[0] == "spot" for p in bad) or not isinstance(s["spot"].get("yen"), bool):
        s["spot"] = {"yen": True}  # bozuk değer: temkinli olan geçerli (kapıyı Spot yenileyici yönetir; testi geçmeyen parite açılmaz)
    if any(p.split(".")[0] == "avci" for p in bad) or s["avci"].get("on") not in ("auto", "on", "off"):
        s["avci"]["on"] = "off"  # bozuk / tanınmayan değer: alım başlatan özellik kapalı sayılır
    for k in ("deneme", "denemeh"):
        if any(p.split(".")[0] == k for p in bad):
            s[k] = copy.deepcopy(DEFAULTS[k])  # bozuk değer: Atılım masası kapalı sayılır
    if s["strategy"] not in config.STRATEGIES:
        s["strategy"] = "grid"
    # Kendi kuralım seçiliyken kural şeması bozuk / eksikse (ya da türü yanlış gelip atlandıysa) bot çökmez,
    # varsayılan örnekle de işlem açmaz: strateji "grid"e düşer
    kural_bad = any(p.split(".")[0] == "kural" for p in bad)
    if s["strategy"] == "kural" and (kural_bad or kural_rules(s.get("kural")) is None):
        if not _GOOD.get("warn_kural"):  # _warn tek metin tutar; ayrı anahtar, iki uyarı her turda sırayla yazılmasın
            _GOOD["warn_kural"] = True
            print("Kendi kuralım şeması kullanılamıyor; strateji Kademeli olarak çalışıyor")
        s["strategy"] = "grid"
    else:
        _GOOD.pop("warn_kural", None)
    # Futures kendi kuralım: bir alanının türü bozuk geldiyse son geçerli / varsayılan değerle karışık bir kural
    # çalıştırılmaz; kural kullanılamaz sayılır (kaldirac: "kural_bozuk" → yeni işlem açılmaz, eldekiler korunur)
    if any(p == "lev.kural" or p.startswith("lev.kural.") for p in bad) and isinstance(s.get("lev"), dict):
        s["lev"]["kural"] = None
    apply(s)
    if kural_bad or kural_rules(s.get("kural")) is None:
        # Kural okunamıyorsa eldeki "Kendi kuralım" coinleri kullanıcının yazmadığı hazır örnekle satılmaz / alınmaz:
        # koşulsuz kural hiçbir zaman sağlanmaz, pozisyonu zarar sınırı (bot + borsadaki zarar durdur) korur
        config.STRATEGIES["kural"]["rules"] = {"long_in": [], "long_out": []}
    _GOOD["s"] = copy.deepcopy(s)
    return s


def _warn(text):
    if _GOOD.get("warn") != text:  # her turda (2 sn) değil, uyarı değişince yazılır
        _GOOD["warn"] = text
        print(text)


# Kazanç ayarı (11.12.2026, kullanıcı onayıyla): daha sık giriş, daha hızlı kâr al, ulaşılabilir 3. kademe.
# Kayıtlı ayarda preset bu sürümden küçükse bir kez uygulanır; uygulama da aynısını gösterir ve kaydedince kalıcı olur
# (src/app.ts GS_PRESET). Zarar sınırı, en fazla kayıp ve kademe tutarları değişmez.
GSPOT_PRESET = (2, {"max_coins": 6, "lot_tp_pct": 1.8, "step_pct": 2.5, "step3_pct": 6.0, "use_pct": 95.0, "stop_pct": 10.0, "vol_filter": 2.0,
                    "max_loss": 20.0})  # 2: kullanıcı isteği (12.12): en fazla kayıp 151 → 20 USDT (bütçeyle büyüme aynı)
LEV_PRESET = (1, {"real_lev": 5})  # kaldıraç en fazla 5x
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
      - Futures "auto" açıksa geçmiş testle seçilen çekirdek kurallar (kaldirac.CORE) ayarların üstüne yazılır;
        kaldıraç seçimine dokunulmaz.
      - "En fazla kayıp" sabit USDT tutarıdır; bütçe büyüyünce oransal olarak çok küçük kalıp masayı ilk dalgalanmada
        durdururdu. Etkin sınır = max(ayardaki tutar, bütçe × oran). Küçültmez, yalnız bütçeyle birlikte büyütür.
    Uygulama aynı hesabı gösterir (src/app.ts: levEff / gsMaxLoss)."""
    from . import kaldirac
    lv = s.get("lev")
    if isinstance(lv, dict) and int(float(lv.get("preset") or 0)) < LEV_PRESET[0]:
        lv.update(LEV_PRESET[1])
        lv["preset"] = LEV_PRESET[0]
    if isinstance(lv, dict) and lv.get("auto", True) is not False:
        # Kullanıcının kendi değerleri "raw" altında saklanır: uygulama ayar dosyasını okuyamayıp bu (ölçeklenmiş) kopyayı
        # düzenlerse Kaydet, çekirdek değerleri ve büyütülmüş sınırı kalıcı ayar olarak yazmasın (src/app.ts: rawSet)
        lv.setdefault("raw", {k: lv.get(k) for k in (*kaldirac.CORE, "max_loss")})
        lv.update(kaldirac.CORE)
        try:
            lv["max_loss"] = round(max(float(lv.get("max_loss") or 0), kaldirac.CORE_MAX_LOSS * float(lv.get("real_budget") or 0)), 2)
        except (TypeError, ValueError):
            pass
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
            m["sl_pct"] = min(float(m.get("sl_pct") or 25), 25)
            if not m.get("safe_fix"):
                m["max_loss"] = float(m.get("max_loss") or 0) or 10.0
        except (TypeError, ValueError):
            pass
    g = s.get("gspot")
    if isinstance(g, dict) and int(float(g.get("preset") or 0)) < GSPOT_PRESET[0]:
        g.update(GSPOT_PRESET[1])
        if isinstance(g.get("raw"), dict):  # kullanıcının ham değeri de güncellenir (uygulama "raw"dan geri yazmasın)
            g["raw"].update({k: v for k, v in GSPOT_PRESET[1].items() if k in g["raw"]})
        g["preset"] = GSPOT_PRESET[0]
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
    try:
        from . import alkac
        alkac.fix(s)
        if alkac._STATE["v"] is not None:
            alkac.desk_once(s, alkac._STATE["v"])
        alkac.MODE["on"], alkac.MODE["d"] = alkac.cfg(s)["on"], alkac.flags(s)
    except Exception as e:
        print("Al-kaç ayarı okunamadı:", e)
    # ("Masa açık" anahtarı gerçek masayı açar/kapatır: kapalı futures pozisyonlarını kapatır, Global yeni alım yapmaz)
    for k in ("gspot", "lev"):
        if isinstance(s.get(k), dict):
            s[k]["real"] = s[k].get("on", True) is not False
    # Global yenileyici (gspot.yen, varsayılan açık; bot.global_yen): masa açıkken yeni alım kapısını aylık test yönetir.
    # Şartları sağlayan ayar yoksa, kayıt yoksa / bozuksa ya da bir hata olursa KAPALI: yeni alım yok, eldeki coinler
    # kurallarıyla satılır, yeni yatırmanın tamamı Futures'a gider (transfer._split_step "real"e bakar).
    # gspot.yen kapalıysa masa eskisi gibi yalnız "Masa açık" anahtarına bağlıdır.
    g = s.get("gspot")
    if isinstance(g, dict) and g["real"] and g.get("yen", True) is not False:
        try:
            from . import global_yen
            g["real"] = global_yen.allow(g) is True
        except Exception as e:
            g["real"] = False
            print("Global yenileyici okunamadı; Global yeni alıma kapalı sayıldı:", e)
    try:
        from . import alkac
        if alkac.on(desk="global") and isinstance(g, dict) and g.get("on", True) is not False:
            g["real"] = True  # Al-kaç açıkken eski yenileyici kapısı yeni alımı kapatmaz
    except Exception:
        pass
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
    # Global spot (uzun) ile futures (kısa) aynı coinde ters pozisyon tutabilir mi (Ayarlar → Futures)
    config.CROSS_OK = bool((s.get("lev") or {}).get("cross_ok", False))
    from . import engine
    engine.MARKET_REF = f"BTC-{config.QUOTE}"
    config.RISK.update(risk_cfg(s["risk"], base))
    g, d, t = s["grid"], s["dip"], s["trend"]
    # Spot yenileyici (spot.yen, varsayılan açık; bot.spot_yen): Kademeli stratejide, seçili parite türünde (TL / USDT) yeni
    # alım kapısını ve dört kuralı (adım, kademe kârı, zarar sınırı, coin sayısı) haftalık test yönetir. Şartları sağlayan
    # ayar yoksa, kayıt yoksa / bozuksa ya da bir hata olursa KAPALI ("hold"): yeni alım yok, eldeki coinler kurallarıyla
    # satılır (run.setup_live → live["yen_hold"]). spot.yen kapalıysa ya da başka strateji / paritede karışmaz.
    sp = s.get("spot") if isinstance(s.get("spot"), dict) else {}
    s["spot"] = sp
    sp["hold"] = False
    try:
        from . import spot_yen
        if spot_yen.managing(s):
            sp["hold"] = spot_yen.allow(s) is not True
            ov = spot_yen.over(s)
            if ov:
                g = {**g, **ov}  # yalnız motora giden kopya: kayıtlı / yayımlanan ayar kullanıcının kendi değerleriyle kalır
    except Exception as e:
        sp["hold"] = sp.get("yen", True) is not False
        print("Spot yenileyici okunamadı; Spot yeni alıma kapalı sayıldı:", e)
    try:
        from . import alkac
        if alkac.on(desk="spot"):
            sp["hold"] = False
    except Exception:
        pass
    config.STRATEGIES["grid"].update(grid_cfg(g, base))
    config.STRATEGIES["dip"].update(dip_pct=d["dip_pct"] / 100, rsi_max=d["rsi_max"],
                                    take_profit=d["take_profit_pct"] / 100, max_hold_bars=int(d["max_hold_hours"]) * config.BPH)
    config.STRATEGIES["trend"].update(trailing=t["trailing_pct"] / 100)
    # Kendi kuralım: geçerli şema motora yazılır; bozuksa varsayılan örnek kalır (load zaten "grid"e düşürür)
    config.STRATEGIES["kural"]["rules"] = kural_rules(s.get("kural")) or copy.deepcopy(config.KURAL_VARSAYILAN)
    # Futures yenileyici: sağlam artı kural yoksa yeni giriş durur (eldeki pozisyonlar yönetilir)
    lv = s.get("lev")
    if isinstance(lv, dict):
        lv["hold"] = False
        try:
            from . import kural_yen
            if lv.get("real") and lv.get("auto", True) is not False:
                lv["hold"] = kural_yen.allow(lv) is not True
        except Exception as e:
            lv["hold"] = lv.get("auto", True) is not False
            print("Kural yenileyici okunamadı; Futures yeni işleme kapalı sayıldı:", e)
    try:
        from . import alkac
        if alkac.on(desk="fut") and isinstance(lv, dict):
            lv["hold"] = False
    except Exception:
        pass


def risk_cfg(r, base=None):
    """Ayarların "risk" bölümü (yüzdeler) → motorun risk tutarları (config.RISK alanları). Saf işlev."""
    base = config.START_CASH if base is None else base
    return {
        "trade_size": base * r["trade_pct"] / 100,
        "max_positions": int(r["max_positions"]),
        "stop_loss": r["stop_pct"] / 100,
        "daily_loss_limit": base * r["daily_loss_pct"] / 100,
        "kill_switch": base * (1 - r["kill_pct"] / 100),
    }


def grid_cfg(g, base=None):
    """Ayarların "grid" bölümü (yüzdeler) → motorun Kademeli ayarı (config.STRATEGIES["grid"] alanları). Saf işlev:
    settings.apply ve Spot yenileyicinin geçmiş testi (bot.spot_yen) aynı çeviriyi kullanır."""
    base = config.START_CASH if base is None else base
    return dict(step=g["step_pct"] / 100, lot=base * g["lot_pct"] / 100,
                lot_tp=g["lot_tp_pct"] / 100, max_lots=int(g["max_lots"]),
                pos_tp=max(0.0, float(g.get("pos_tp_pct") or 0)) / 100,
                max_coins=int(g["max_coins"]), stop=g["stop_pct"] / 100,
                max_use=g.get("use_pct", 40) / 100,
                coin_filter=g.get("trend_filter_pct", 0) / 100,
                vol_k=float(g.get("vol_filter") or 0) or None,
                instant=bool(g.get("instant", False)), trail=bool(g.get("trail", True)),
                step3=max(g["step_pct"], g.get("step3_pct") or g["step_pct"]) / 100,
                lot2=min(100, max(10, g.get("lot2_pct") or 100)) / 100,
                lot3=min(100, max(10, g.get("lot3_pct") or 100)) / 100,
                sma_h=int(min(72, max(4, g.get("sma_hours") or 20))))


HISSE_MAX = 40  # hisse masasında aynı anda izlenen en fazla sembol
# Her tur run.py doldurur: aylık otomatik seçim (hisse_sec), OKX'teki hisse sembolleri ve açık Futures pozisyonları
AUTO_PICK, STOCKS, HELD = [], set(), set()


def hisse_coins(S):
    """Hisse masası açıksa seçili hisse/fon sembolleri (temizlenmiş: büyük harf, harf/rakam, en çok HISSE_MAX); değilse boş.
    Bu liste kayıtlı ayara yazılmaz: yalnız bu turun Futures motoruna verilen kopyaya eklenir (run.lev_view)."""
    h = S.get("hisse") if isinstance(S.get("hisse"), dict) else {}
    if h.get("on") is not True:
        return []
    return hisse_list(S)


def hisse_list(S):
    """Hisse listesindeki semboller (temizlenmiş), masa açık olsun olmasın: masa kapalıyken açık kalan hisse
    pozisyonu da hisse olarak tanınır (seans bekçisi, bildirim başlığı, pay hesabı)."""
    h = S.get("hisse") if isinstance(S.get("hisse"), dict) else {}
    out = []
    manual = h.get("list") if isinstance(h.get("list"), list) else []
    # Otomatik seçim (varsayılan açık): aylık testin seçtikleri; test artı hisse bulamadıysa elle liste geçerli
    base = list(AUTO_PICK) if h.get("auto", True) is not False and AUTO_PICK else manual
    try:
        from . import alkac
        if alkac.on(desk="fut") and h.get("auto", True) is not False:
            from . import alkac_olc
            base = [x.replace("-USDT-SWAP", "") for x in alkac_olc.HISSE]
    except Exception:
        pass
    # Açık pozisyonu olan hisse listeden çıksa da hisse sayılır (pay, hak, seans bekçisi); kripto sanılmasın
    held = sorted(c for c in HELD if c in STOCKS or c in manual)
    for x in list(base) + held:  # liste değilse (bozuk ayar) harf harf sembol sayılmasın
        x = str(x).strip().upper() if isinstance(x, str) else ""
        if 1 <= len(x) <= 16 and x.isalnum() and x not in out:
            out.append(x)
    return out[:HISSE_MAX]


def hisse_pct(S):
    """Hisse payı (0–0.9): Futures kasasının hisselere ayrılan oranı. Bozuk ya da yoksa %50; 0 ortak bütçe demektir."""
    h = S.get("hisse") if isinstance(S.get("hisse"), dict) else {}
    try:
        v = float(h.get("pct", 50))
    except (TypeError, ValueError):
        v = 50.0
    return 0.0 if v <= 0 else min(90.0, max(10.0, v)) / 100


def hisse_max(S, key="max_pos"):
    """Ayrı pozisyon hakkı (1–10, varsayılan 5): key="max_pos" hisseler, "kripto_max" kripto. Bozuksa 5.
    Hisse payı 0 (ortak) ise ayrım yok: 0."""
    if hisse_pct(S) <= 0:
        return 0
    h = S.get("hisse") if isinstance(S.get("hisse"), dict) else {}
    try:
        v = int(h.get(key, 5))
    except (TypeError, ValueError, OverflowError):
        v = 5
    return min(10, max(1, v)) if v > 0 else 5
