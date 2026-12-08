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
    "live_reset": 0,        # zaman damgası değişince Spot acil freni kalkar, bot girilen bütçeyle yeniden başlar
    "liquidate": 0,         # zaman damgası; yeniyse gerçek hesaptaki her şey satılır
    "sell": {"ts": 0, "insts": []},
    "clear": 0,  # zaman damgası yeniyse eski kayıtlar (akış, aktarım geçmişi, masa günlükleri, bildirimler) temizlenir
    "clear_all": 0,  # zaman damgası yeniyse (clear ile birlikte) işlem geçmişleri de silinir
    "xfer": {"daily_max": 10000, "sweep_on": True, "sweep_pct": 50, "sweep_days": 7, "sweep_min": 10, "use_bot": False, "wd_on": False,
             "auto_split": "split"},  # para aktarımı ve kâr süpürme · auto_split: "off" | "split" (OKX TR'ye yeni yatırma yarı yarıya Futures + Global spot)
    "dust": [],
    "gspot": {"on": True, "real": False, "auto": True, "trail": False, "bank": 100.0, "budget": 50.0, "max_loss": 15.0, "lot_pct": 10.0, "lot2_pct": 45.0,
              "lot3_pct": 77.0, "step_pct": 3.3, "step3_pct": 6.6, "lot_tp_pct": 3.5, "stop_pct": 10.0, "max_lots": 5,
              "max_coins": 5, "use_pct": 85.0, "sma_hours": 72, "trend_filter_pct": 5.0, "vol_filter": 4.0, "coins": 30, "instant": True,
              "add_fold": 0.0},  # Global spot masası ($) · add_fold: otomatik bölüştürmeyle eklenenlerden bütçe ayarına katılmış kısım (uygulama yazar)
    "ban": {"spot": [], "lev": [], "gspot": []},  # kara liste: masa başına yeni işlem açılmayacak coinler
    "haber_mode": "yasak",  # haber denetimi: "yasak" = kötü haberli coinde 24 saat yeni alım yok; "uyari" = alım engellenmez, yalnız uyarılır
    "buy": [],  # uygulamadan elle alım istekleri [{id, ts, inst, amt (TL)}]
    "desk_cmd": [],  # futures elle kapat/aç, eşleştir istekleri
    "xfer_cancel": [],  # iptal edilecek aktarım istekleri (id listesi)
    "xfer_req": [],  # uygulamadan aktarım istekleri [{id, ts, dir, amt, src}]; her biri bir kez işlenir
    "convert": {"ts": 0},
    "target": {"on": False, "amount": 20000, "mode": "profit"},  # açıksa hedefe ulaşınca her şey satılır ve bot durur
    "lev": {"on": True, "bank": 100.0, "lev": 3, "risk_pct": 1.0, "max_pos": 3, "sl_atr": 6.0, "tp_atr": 24.0, "auto": True, "daily_loss_pct": 5, "fee_pct": 0.05, "slip_pct": 0.05, "coins": ["BTC", "ETH", "SOL", "XRP", "DOGE", "HYPE", "ZEC", "PEPE"], "brk_h": 20, "trend_h": 200, "trend_on": True, "real": False, "real_budget": 30.0, "real_lev": 3, "max_loss": 10.0, "real_reset": 0, "cross_ok": True, "ret": 0,
            "kural_on": False, "kural": {"dir": "both", "long_in": [], "long_out": [], "short_in": [], "short_out": []},
            "add_fold": 0.0},  # futures masası (OKX Global); kural: kendi kuralım (kaldirac.kural_lev)
    # sell: seçili coinleri elle sat (zaman damgası yeniyse listedekiler bir kez satılır) · convert: zaman damgası yeniyse
    # alım-satım hesabındaki boş TL'nin tamamı seçili pariteye çevrilir · target.mode: "profit" = toplam kâr bu tutara
    # ulaşınca; "total" = bottaki para + kasadaki yedek toplamı bu tutara ulaşınca
    "strategy": "grid",
    "quote": "USDT",        # yeni alımların paritesi: TRY, USDT ya da USDC
    "budget": 2000,         # bottaki başlangıç parası (TL)
    "kasa": 10000,          # hesaptaki toplam kasa (TL)
    "topup": {"amount": 250, "profit_pct": 5, "days": 7},
    "risk": {"trade_pct": 10, "max_positions": 5, "stop_pct": 5, "daily_loss_pct": 3, "kill_pct": 15},
    "grid": {"step_pct": 3, "lot_pct": 4, "lot_tp_pct": 4, "max_lots": 3, "max_coins": 3, "stop_pct": 7, "use_pct": 40, "trend_filter_pct": 1, "instant": True, "step3_pct": 4, "lot2_pct": 100, "lot3_pct": 100, "sma_hours": 20, "vol_filter": 2, "pos_tp_pct": 0, "trail": True},
    "dip": {"dip_pct": 3, "rsi_max": 35, "take_profit_pct": 4, "max_hold_hours": 48},
    "trend": {"trailing_pct": 4},
    "kural": {"long_in": [], "long_out": []},  # kendi kuralım (şema: config.STRATEGIES["kural"]); boş liste = varsayılan örnek
    "notify": {"enabled": False, "topic": "", "trades": True, "alerts": True, "daily": True, "money": True, "daily_hour": 21, "cleared": 0},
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
        if c is _BAD:
            if bad is not None:
                bad.append(path + k)
        else:
            out[k] = c
    return out


_GOOD = {}
# Bozuk gelirse varsayılanı zararsız olan alanlar (görünüm, bildirim, tek seferlik istek listeleri)
_SOFT = {"clear_all", "ban", "haber_mode", "lang", "theme", "accent", "notify", "dust", "buy", "desk_cmd", "xfer_cancel", "xfer_req", "sell", "convert", "clear", "liquidate", "kural"}
# ("kural" bozuk gelirse bot durmaz: strateji "grid"e düşer, bkz. kural_rules · "haber_mode" bozuk gelirse temkinli olan "yasak" geçerlidir)
_SOFT_PATHS = ("lev.kural", "lev.kural_on", "xfer.auto_split", "lev.add_fold", "gspot.add_fold")  # Futures kendi kuralım: türü bozuk gelirse bot durmaz, kural kullanılmaz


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
        from . import vault
        if vault.is_sealed(data.get("sec")):
            data = _deep(vault.unseal(data["sec"]), {k: v for k, v in data.items() if k != "sec"})
        return data.get(key)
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
            with open(PATH, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("beklenmeyen biçim")
            from . import vault
            if vault.is_sealed(data.get("sec")):
                # Ayarlar uygulamada OKX şifresiyle şifrelenir (herkese açık depoda okunmasın); düz yazılmış alanlar
                # (ör. elle düzeltme) şifreli olanın üstüne yazılır, uygulama bir sonraki kayıtta onları da şifreler
                plain = {k: v for k, v in data.items() if k != "sec"}
                data = _deep(vault.unseal(data["sec"]), plain)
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
    if "xfer.auto_split" in bad or s["xfer"].get("auto_split") not in ("off", "split"):
        s["xfer"]["auto_split"] = "off"  # bozuk / tanınmayan değer: para aktarımı başlatan özellik kapalı sayılır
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


GSPOT_MAX_LOSS = 0.30  # Global spot: yeni alımı durduran toplam zarar en az bütçenin bu oranı (varsayılan 15/50 ile aynı oran)


def scale(s):
    """Kasaya göre ölçeklenen kurallar (kullanıcı para ekledikçe elle ayar gerekmesin):
      - Futures "auto" açıksa geçmiş testle seçilen çekirdek kurallar (kaldirac.CORE) ayarların üstüne yazılır;
        kaldıraç seçimine dokunulmaz.
      - "En fazla kayıp" sabit USDT tutarıdır; bütçe büyüyünce oransal olarak çok küçük kalıp masayı ilk dalgalanmada
        durdururdu. Etkin sınır = max(ayardaki tutar, bütçe × oran). Küçültmez, yalnız bütçeyle birlikte büyütür.
    Uygulama aynı hesabı gösterir (src/app.ts: levEff / gsMaxLoss)."""
    from . import kaldirac
    lv = s.get("lev")
    if isinstance(lv, dict) and lv.get("auto", True) is not False:
        # Kullanıcının kendi değerleri "raw" altında saklanır: uygulama ayar dosyasını okuyamayıp bu (ölçeklenmiş) kopyayı
        # düzenlerse Kaydet, çekirdek değerleri ve büyütülmüş sınırı kalıcı ayar olarak yazmasın (src/app.ts: rawSet)
        lv.setdefault("raw", {k: lv.get(k) for k in (*kaldirac.CORE, "max_loss")})
        lv.update(kaldirac.CORE)
        try:
            lv["max_loss"] = round(max(float(lv.get("max_loss") or 0), kaldirac.CORE_MAX_LOSS * float(lv.get("real_budget") or 0)), 2)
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
    # ("Masa açık" anahtarı gerçek masayı açar/kapatır: kapalı futures pozisyonlarını kapatır, Global yeni alım yapmaz)
    for k in ("gspot", "lev"):
        if isinstance(s.get(k), dict):
            s[k]["real"] = s[k].get("on", True) is not False
    scale(s)
    base = config.START_CASH
    if s.get("quote") not in config.QUOTES:
        s["quote"] = "USDT"
    config.QUOTE = s["quote"]
    b = s.get("ban") if isinstance(s.get("ban"), dict) else {}
    # kara liste üç masada ortak: herhangi bir masadaki coin hepsinde yeni işlem açmaz
    allb = {config.ban_key(x) for k in ("spot", "lev", "gspot") for x in (b.get(k) or []) if isinstance(x, str) and x.strip()}
    config.BAN = {k: set(allb) for k in ("spot", "lev", "gspot")}
    # Global spot (uzun) ile futures (kısa) aynı coinde ters pozisyon tutabilir mi (Ayarlar → Futures)
    config.CROSS_OK = bool((s.get("lev") or {}).get("cross_ok", True))
    from . import engine
    engine.MARKET_REF = f"BTC-{config.QUOTE}"
    r = s["risk"]
    config.RISK.update({
        "trade_size": base * r["trade_pct"] / 100,
        "max_positions": int(r["max_positions"]),
        "stop_loss": r["stop_pct"] / 100,
        "daily_loss_limit": base * r["daily_loss_pct"] / 100,
        "kill_switch": base * (1 - r["kill_pct"] / 100),
    })
    g, d, t = s["grid"], s["dip"], s["trend"]
    config.STRATEGIES["grid"].update(step=g["step_pct"] / 100, lot=base * g["lot_pct"] / 100,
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
    config.STRATEGIES["dip"].update(dip_pct=d["dip_pct"] / 100, rsi_max=d["rsi_max"],
                                    take_profit=d["take_profit_pct"] / 100, max_hold_bars=int(d["max_hold_hours"]) * config.BPH)
    config.STRATEGIES["trend"].update(trailing=t["trailing_pct"] / 100)
    # Kendi kuralım: geçerli şema motora yazılır; bozuksa varsayılan örnek kalır (load zaten "grid"e düşürür)
    config.STRATEGIES["kural"]["rules"] = kural_rules(s.get("kural")) or copy.deepcopy(config.KURAL_VARSAYILAN)
