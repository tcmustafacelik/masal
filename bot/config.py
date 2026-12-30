"""Botun bütün ayarları tek yerde. Değiştirmek için sadece bu dosyayı düzenle."""

BASE_URL = "https://tr.okx.com"

# Hesap tabanı: ayarlardaki yüzdeler bu tutara göre TL'ye çevrilir, motor bottaki paraya oranlar (settings.apply);
# geçmiş testte her strateji bu bakiyeyle başlar
START_CASH = 10_000.0

# İşlem maliyeti: komisyon + kayma payı (tek yön). OKX TR alıcı komisyonu ~%0,22.
FEE_RATE = 0.0025
SLIPPAGE = 0.001

# Hesap TL ile tutulur; coinler USDT paritesinden alınıp satılır (kullanıcı isteği: derin piyasa, düşük fark).
# Bütün tutarlar ve fiyatlar uygulamada TL karşılığıyla gösterilir (USDT fiyatı x USDT-TRY kuru).
CASH = "TRY"
QUOTE = "USDT"             # yeni alımların paritesi; uygulamadaki Ayarlar'dan seçilir
QUOTES = ("TRY", "USDT", "USDC", "EUR")
MIN_VOLUME_TRY = 100_000   # günlük en az bu kadar TL karşılığı hacim
MAX_SYMBOLS = 60           # hacmi en yüksek 60 coin izlenir (kullanıcı seçimi)
MAX_BUY_SPREAD = 0.005  # Bekçi: alım anında alış-satış farkı %0,5'ten büyükse alınmaz (kayma koruması)
MAX_SPREAD = 0.008  # alış-satış farkı %0,8'den büyük (sığ) coinler alınmaz
EXCLUDED = {"USDT", "USDC", "XAUT", "PAXG", "EURT", "DAI", "FDUSD", "TUSD", "PYUSD", "USDG", "RLUSD", "USDE",
            "EURC", "EUROC", "USD1", "BUSD", "USDP", "USDD", "TRY", "EUR", "WBTC", "STETH", "WETH", "BETH", "OKSOL"}

import os as _os
import re as _re
BAR_MIN = int(_os.environ.get("MASAL_BAR_MIN", "15"))  # mum süresi (dakika): kararlar bu aralıkla verilir
BAR = {15: "15m", 30: "30m", 60: "1H"}[BAR_MIN]
BPH = 60 // BAR_MIN  # saatteki mum sayısı; göstergeler saat cinsinden aynı kalsın diye pencereler bununla çarpılır

# Risk kuralları (dengeli profil)
RISK = {
    "trade_size": 1_000.0,      # işlem başına en fazla TL
    "max_positions": 5,         # aynı anda en fazla açık pozisyon
    "stop_loss": 0.05,          # işlem başına zarar sınırı %5
    "daily_loss_limit": 300.0,  # gün içi toplam kayıp bu tutarı geçerse o gün yeni işlem yok
    "kill_switch": 8_500.0,     # toplam bakiye bunun altına inerse her şey kapanır, bot durur
}

STRATEGIES = {
    "dip": {
        "name": "Düşüşte al",
        "sma": 20 * BPH, "rsi": 14, "dip_pct": 0.03, "rsi_max": 35,
        "take_profit": 0.04, "max_hold_bars": 48 * BPH,
    },
    "trend": {
        "name": "Trend takibi",
        "fast": 12 * BPH, "slow": 26 * BPH, "base": 50 * BPH, "trailing": 0.04,
    },
    "grid": {
        "name": "Kademeli",
        "step": 0.02, "lot": 400.0, "max_lots": 3, "lot_tp": 0.025, "max_coins": 3, "max_use": 0.4,
        "stop": 0.07,  # ortalama maliyetin %7 altında tüm kademeler satılır
    },
    # Kendi kuralım (görsel kural yapıcı): giriş/çıkış koşullarını kullanıcı kurar. Şema:
    #   rules = {"long_in": [koşul, ...], "long_out": [koşul, ...]}; aynı listedeki koşullar VE ile bağlanır.
    #   koşul = {"a": {"ind": "ema", "n": 9}, "op": "cross_up", "b": {"ind": "ema", "n": 21}}
    #   ind: ema | sma | rsi | price (price'ta n yok) · op: cross_up | cross_down | gt | lt
    #   b bir gösterge ({"ind", "n"}) ya da sabit sayı ({"num": 50}) olabilir. n MUM sayısıdır (BPH ile çarpılmaz).
    # Zarar sınırı ortak risk ayarından (RISK["stop_loss"]) gelir. Denetim: engine.kural_temiz.
    "kural": {
        "name": "Kendi kuralım",
        "rules": {
            "long_in": [
                {"a": {"ind": "ema", "n": 9}, "op": "cross_up", "b": {"ind": "ema", "n": 21}},
                {"a": {"ind": "rsi", "n": 14}, "op": "gt", "b": {"num": 50}},
            ],
            "long_out": [
                {"a": {"ind": "ema", "n": 9}, "op": "cross_down", "b": {"ind": "ema", "n": 21}},
            ],
        },
    },
}

import copy as _copy
KURAL_VARSAYILAN = _copy.deepcopy(STRATEGIES["kural"]["rules"])  # ayar boş / bozuk gelirse dönülen örnek (settings.kural_rules)

TZ_OFFSET_HOURS = 3  # Türkiye saati


# Kara liste (uygulamadan): masa başına, bu coinlerde YENİ işlem açılmaz. Eldeki pozisyon kendi kurallarıyla
# (kâr al, zarar durdur) satılmaya devam eder; yeni kademe / yeni pozisyon / elle alım yapılmaz.
BAN = {"spot": set(), "lev": set(), "gspot": set(), "meme": set()}


def ban_key(x):
    """'irys', 'IRYS-USDT', ' Irys ' -> 'IRYS'; Solana token adresi (uzun) olduğu gibi kalır."""
    x = str(x or "").strip()
    if len(x) >= 30:
        return x
    x = x.replace("İ", "I").replace("ı", "I").replace("i", "I")  # Türkçe klavye: "İRYS" / "ırys" → "IRYS"
    return x.upper().split("-")[0].split("/")[0]


CROSS_OK = False  # aynı coinde Global spot uzun + futures kısa serbest mi (settings.apply günceller; 1.183.0 varsayılan kapalı)


def banned(desk, *names):
    b = BAN.get(desk)
    if not b:
        return False  # liste boş (çoğu zaman): her coin için ad dönüştürmesi yapılmaz
    return any(n and ban_key(n) in b for n in names)


def by_position(trades, f="pnl"):
    """Kapanan işlemleri pozisyona göre birleştirir: bir pozisyonun kısmi satışları ve kapanışı tek işlem sayılır
    (aynı coin, yön ve açılış zamanı). Açılış zamanı olmayan eski kayıt ve spot satışı kendi başına bir işlemdir.
    Dönen: her pozisyonun toplam kâr/zararı (ilk görülme sırasıyla)."""
    out, at = [], {}
    for t in trades or []:
        v = float(t.get(f) or 0)
        o = t.get("open")
        if not o:
            out.append(v)
            continue
        k = (t.get("sym") or t.get("inst"), t.get("side"), o)
        if k in at:
            out[at[k]] += v
        else:
            at[k] = len(out)
            out.append(v)
    return out


def top_earners(trades, n=5):
    """Favoriler: kapanan işlemlerden en çok toplam kâr getiren coin/tokenler (yalnız toplamda kârda olanlar).
    [{"sym", "pnl", "n" (işlem), "w" (kârlı işlem)}], kârı büyükten küçüğe."""
    agg = {}
    for t in trades or []:
        if t.get("pnl") is None or t.get("side") == "AL":
            continue
        k = t.get("sym") or t.get("inst")
        if not k:
            continue
        a = agg.setdefault(k, {"sym": t.get("sym") or str(t.get("inst", "")).split("-")[0], "pnl": 0.0, "n": 0, "w": 0})
        a["pnl"] += float(t["pnl"] or 0)
        a["n"] += 1
        a["w"] += 1 if (t["pnl"] or 0) > 0 else 0
    out = sorted((dict(a, pnl=round(a["pnl"], 2)) for a in agg.values() if a["pnl"] > 0.005), key=lambda a: -a["pnl"])
    return out[:n]


def _tr_num(v, nd):
    """(işaret eksi mi, "0,32"): Türkçe ondalık virgül; yuvarlanınca sıfır olan değer eksi sayılmaz."""
    s = f"{abs(float(v)):.{nd}f}"
    return float(v) < 0 and float(s) != 0, s.replace(".", ",")


def gizle(text):
    """Herkese açık günlük için: yazıdaki bütün sayılar gizlenir (birimsiz miktar taşıyan eşleştirme notları)."""
    return _re.sub(r"\d[\d.,]*(?:e[+\-]?\d+)?", "•••", text)


def usdt(v, sign=False, nd=2):
    """Bildirim ve notlardaki tutar yazımı ("$" yazılmaz): 0.32 → "0,32 USDT" · sign: "+0,32 USDT" / "−0,32 USDT"."""
    neg, s = _tr_num(v, nd)
    return ("−" if neg else "+" if sign else "") + s + " USDT"


def pct_s(v, nd=0):
    """İşaretli yüzde, işaret yüzdenin önünde: 8 → "+%8" · -2.4 → "−%2"."""
    neg, s = _tr_num(v, nd)
    return ("−" if neg else "+") + "%" + s
