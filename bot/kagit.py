"""Kâğıt üstünde deneme: haftalık yenileyicinin (kural_yen, global_yen, spot_yen) bulduğu yeni ayar gerçek parayla hemen
kullanılmaz; önce seçildiği andan SONRAKİ en az DAYS günün mumlarında parasız sınanır.

Neden: yenileyici her seferinde 24-45 ayarı aynı geçmişte dener. Bu kadar denemede şans eseri iyi görünen bir ayar çıkabilir;
seçimden sonra oluşan mumlar seçimi etkilemediği için şansı ayırır. Emir vermez: tarama süreci her hafta, denemedeki ayarı
yalnız deneme başladığından beri oluşan mumlarda aynı benzetimle çalıştırır ("fwd").

Kayıt (yenileyicinin kendi kaydında "trial"): {cfg, ts, pct, n, k}  ts: başlangıç (sn) · pct: o günden beri % · n: satış /
işlem sayısı · k: kaçıncı deneme. Geçme: en az DAYS gün, en az MIN_N satış ve sonuç artı. Eksi biten deneme baştan başlar
(yeni mumlarla). Satış azsa süre uzar. Ayar bir hafta şartları kaçırırsa deneme durmaz (miss: 1), iki hafta üst üste
kaçırırsa düşer; kaçırdığı hafta geçemez. u: denemenin başındaki coin listesi (sonradan öne çıkan coin ölçüme girmesin;
listeden düşenler eksik kalır: sonuç bir miktar iyimser olabilir). Kullanıcının elle uyguladığı ayar beklemez (karar onundur); açık masa sürer."""
import math
import time

DAYS = 30
MIN_N = 8


def clean(t, cfg_clean):
    """Kayıttaki deneme geçerliyse temiz kopya, değilse None."""
    if not isinstance(t, dict):
        return None
    c = cfg_clean(t.get("cfg"))
    try:
        ts = float(t.get("ts"))
    except (TypeError, ValueError):
        return None
    if not c or not math.isfinite(ts) or not 0 < ts <= time.time() + 3600:
        return None
    out = {"cfg": c, "ts": int(ts), "pct": t.get("pct"), "n": t.get("n"), "k": int(t.get("k") or 1), "last": t.get("last")}
    if t.get("miss"):
        out["miss"] = 1
    if isinstance(t.get("u"), list) and all(isinstance(x, str) for x in t["u"]):
        out["u"] = t["u"][:100]
    return out


def step(t, cfg, fwd, same, now=None, u=None):
    """Haftalık sonuçtan sonra bir adım. t: temiz deneme ya da None · cfg: şartları sağlayan ve denenmesi gereken aday (yoksa None) · fwd: taramanın ölçümü
    {cfg, ts, pct, n} · same(a, b): iki ayar aynı mı. Dönen: (geçti mi, yeni kayıt)."""
    now = int(now or time.time())
    yeni = lambda **k: {"cfg": cfg, "ts": now, "pct": None, "n": None, "k": 1, **({"u": sorted(u)} if u else {}), **k}
    hit = bool(t and cfg and same(t["cfg"], cfg))
    if not hit and (not t or t.get("miss")):
        return False, yeni() if cfg else None
    t = dict(t)
    t.pop("miss", None)
    if not hit:
        t["miss"] = 1
    ok = isinstance(fwd, dict) and fwd.get("ts") == t["ts"] and isinstance(fwd.get("cfg"), dict) and same(fwd["cfg"], t["cfg"])
    try:
        pct, n = float(fwd["pct"]), int(fwd["n"])
        ok = ok and math.isfinite(pct)
    except (TypeError, ValueError, KeyError):
        ok = False
    if not ok:
        return False, t     # ölçüm yok: süre dolsa da geçmez
    t["pct"], t["n"] = round(pct, 1), n
    if not hit or now - t["ts"] < DAYS * 86400 or n < MIN_N:
        return False, t
    if pct > 0:
        return True, t
    return False, yeni(k=t["k"] + 1, last=t["pct"])


def _p(v):
    return ("+" if v >= 0 else "−") + "%" + f"{abs(v):.1f}".replace(".", ",")


def text(t, now=None):
    """Tek cümle: denemenin durumu (yalnız yüzde ve sayı)."""
    if not t:
        return ""
    d = max(0, int(((now or time.time()) - t["ts"]) // 86400))
    if t.get("last") is not None and t.get("pct") is None:
        return f"Kâğıt üstündeki deneme zararda bitti: {_p(t['last'])}. Yeni {DAYS} günlük deneme başladı."
    if t.get("pct") is None:
        return f"Ayar şimdi {DAYS} gün kâğıt üstünde deneniyor; artıda biterse gerçek parayla kullanılır."
    if d >= DAYS:
        return f"Kâğıt üstündeki deneme uzadı: {t['n']} satış karar için az. Şimdiye dek {_p(t['pct'])}."
    return f"Kâğıt üstünde deneniyor: {d} / {DAYS} gün, şimdiye dek {_p(t['pct'])}, {t['n']} satış."


def public(t):
    return {"cfg": t["cfg"], "ts": t["ts"], "days": DAYS, "pct": t.get("pct"), "n": t.get("n"), "k": t.get("k", 1), "last": t.get("last")} if t else None
