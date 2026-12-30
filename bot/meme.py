"""Simya masası · sinyal motoru (ajanlar): Solana'daki tokenleri gerçek verilerle izler ve al/sat kararı verir.

Bu dosya para tutmaz: kararlar sanal bir kayıtta (100 $) yürütülür; gerçek alım-satımı meme_gercek.py Simya
cüzdanında aynı kararlarla yapar. Masa otomatik bölüştürmeden pay almaz; gerçek bütçe cüzdandaki tutardır.

Ajanlar:
  Gözcü        (scan)  DexScreener'da öne çıkan (boost), en çok desteklenen ve yeni profil açan Solana tokenleri
  Pump avcısı  (pump)  hacim patlaması + alıcı baskısı + henüz tepeye kaçmamış yükseliş: pump'ın başını yakalar
  Bekçi        (risk)  RugCheck raporu, kilitli likidite, likidite, yaş, piyasa değeri; tek kusurda geçirmez.
                       Tuzak kontrolleri (ayrı ayrı kapatılabilir): havuz kilitli/yakılmış mı (need_lp_lock), mint ya da
                       dondurma yetkisi duruyor mu (no_authority), ilk 10 cüzdanın payı (max_top10; havuz adresleri hariç)
  Ölçücü       (size)  cüzdandaki boş paranın belli yüzdesiyle girer, aynı anda en fazla N token
  Çıkışçı      (exit)  kademeli kâr al (ladder_on): +%be_pct'te stop alış fiyatına çekilir, +%tp1_pct'te pozisyonun
                       %tp1_part'ı, +%tp3_pct'te (ara) %tp3_part'ı, +%tp2_pct'te %tp2_part'ı satılır; kalan iz süren stopla pump'ı sürer (tavan yok).
                       %tp_pct kuralı kademelerle birleşiktir: o ana kadar satılan toplam %tp_part'a tamamlanır (çift satış yok).
                       Ayrıca zarar kes, süre dolumu, likidite çekilmesi (halı)
Elle alım / ekleme (uygulamadan): manual_buy isteği sıraya alır, veri arka planda gelir, aynı Bekçi kontrollerinden geçer.
Veri çekme arka planda yapılır; OKX turunu bekletmez.
"""
import math
import threading
import time
import urllib.parse
import zlib

from . import akis, config, httpcache

DS = "https://api.dexscreener.com"
RC = "https://api.rugcheck.xyz/v1/tokens/{}/report"  # tam rapor: yetkiler, ilk cüzdanlar ve havuz kilidi özet raporda yok
RC_MAX = 4_000_000  # bayt; daha büyük rapor okunmaz (çok havuzlu dev tokenler; rapor yok sayılır = girilmez)

DEFAULT = {
    "on": True,          # sinyal motoru (ajanlar) açık; gerçek alım-satım meme.real ile
    "bank": 100.0,       # sinyal kaydının sanal kasası (USD; yalnız karar kaydı için)
    "size_pct": 15,      # her girişte boş paranın yüzdesi (kâr masada kalır: kasa büyüdükçe girişler büyür)
    "max_pos": 10,       # aynı anda en fazla token (agresif: çok pump'a aynı anda girer)
    "min_liq": 10000,    # en az likidite (USD); liq_auto açıkken bot kendisi seçer (bkz. liq_now)
    "liq_auto": True,    # likidite sınırını deneme sayacına göre bot ayarlar (LIQ_LO – LIQ_HI arası)
    "max_fdv": 20_000_000,
    "min_age_min": 5,    # en az bu kadar dakikalık havuz (ilk dakikaların tuzaklarından kaçın)
    "max_age_h": 168,
    # Kazanç tavanı YOK (kullanıcı kararı: "10 dolar 100 milyon olabilsin"): %100'de yarısı satılır (ana para
    # geri alınır), kalan "ay torbası" süre sınırı olmadan iz süren stopla tutulur; kâr büyüdükçe stop gevşer
    # (3x'te %25, 10x'te %35, 50x'te %45 geri çekilmeye izin), böylece dev pump'larda erken satılmaz.
    "tp_pct": 100,       # kâr al: %100'de (2x) ilk satış
    "tp_part": 50,       # kâr alda satılan oran (%); kalanı iz süren stopla pump'ı sürer. 100 = hepsi satılır
    "trail_from": 30,    # bu kârdan sonra iz süren stop devreye girer
    "trail_pct": 18,     # zirveden bu kadar geri çekilirse sat (büyük kârda kendiliğinden genişler)
    "sl_pct": 15,        # zarar kes
    "max_hold_h": 6,     # en uzun tutma süresi: yalnız hiç yükselmeyen tokende (yükselen ve ay torbası süresiz tutulur)
    "slip_pct": 1.0,     # varsayılan kayma (her yön)
    "fee_pct": 0.5,      # DEX + işlem ücreti (her yön)
    "max_m5": 20,        # son 5 dk'da bundan fazla yükselmişse girilmez (tepeden alınmaz)
    "min_ratio": 1.2,    # son 5 dk'da alıcı sayısı satıcının en az bu katı olmalı (alıcı baskısı)
    "min_buys": 6,       # son 5 dk'da en az bu kadar alıcı (ölü havuzda tek tük alım sinyal sayılmaz)
    "max_h1": 0,         # son 1 saatte bundan fazla yükselmişse girilmez (patlamanın tepesi); 0 kapalı
    # Kademeli kâr alma (kullanıcı kararı, rug sonrası): kâr erken korunur, kalan yarı tavansız sürer
    "ladder_on": True,
    "be_pct": 15,        # bu kârdan sonra stop alış fiyatına çekilir (başa baş; halı çekme hariç zarar yok)
    "tp1_pct": 25,       # 1. kademe: bu kârda
    "tp1_part": 25,      #   pozisyonun (ilk tutarın) bu yüzdesi satılır
    "tp2_pct": 50,       # son kademe (ekranda "3. kademe")
    "tp2_part": 25,
    "tp3_pct": 35,       # ara kademe (ekranda "2. kademe"; kullanıcı kararı: 25'te satıp 50'ye varamadan dönen pump'ta arada kâr alınsın)
    "tp3_part": 15,
    # Bekçi tuzak kontrolleri (RugCheck tam raporu); her biri ayrı kapatılabilir
    "need_lp_lock": True,   # likidite havuzu kilitli / yakılmış değilse girme
    "no_authority": True,   # mint ya da dondurma (freeze) yetkisi duruyorsa girme
    "max_top10": 30,        # ilk 10 cüzdanın payı bu yüzdeyi geçiyorsa girme (havuz adresleri hariç); 0 kapalı
}
LP_MIN = 80  # havuzun en az bu yüzdesi kilitli / yakılmış olmalı
B58 = set("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")
EVERY = 5   # saniye: pump erken yakalansın (DexScreener sınırı dakikada 300 istek; bir tur ~7 istek)

_SNAP = {"ts": 0, "pairs": {}, "cands": [], "rug": {}, "err": "", "man": {}}
_LOCK = threading.Lock()
_THREAD = {"t": None, "last": 0.0}
_RUG_CACHE = {}  # mint -> (ts, rapor)
_RUG_FAIL = {}  # mint -> son başarısız deneme (sn): yavaş / yanıtsız rapor her turda yeniden istenip öteki adayları bekletmesin


def _get(url, timeout=8, limit=0):
    return httpcache.get_json(url, timeout=timeout, limit=limit,
                         headers={"User-Agent": "masal/1.0", "Accept": "application/json"})


# 1.191.1: ikinci aday kaynağı. DexScreener'ın reklam / yeni profil listeleri ~40 token verir ve çoğunun havuzu sınırın altındadır;
# GeckoTerminal'in hacme göre trend listesi aynı Bekçi kurallarından geçmek üzere en çok TREND_MAX aday ekler.
GT = "https://api.geckoterminal.com/api/v2/networks/solana/trending_pools"
TREND_Q = ("duration=1h&page=1", "duration=5m&page=1", "duration=1h&page=2")
TREND_EVERY, TREND_KEEP, TREND_MAX = 30, 600, 50  # sn: sırayla bir sayfa (dakikada 2 istek); 10 dk'dan eski sayfa kullanılmaz
_TREND = {"i": 0, "last": 0.0, "pages": {}}


def _trend(now):
    """Trend listesindeki tokenler. Kaynak yanıt vermezse eski sayfa (en çok 10 dk) sürer; hata taramayı durdurmaz."""
    if now - _TREND["last"] >= TREND_EVERY:
        _TREND["last"] = now
        q = TREND_Q[_TREND["i"] % len(TREND_Q)]
        _TREND["i"] += 1
        try:
            out = []
            for x in (_get(f"{GT}?{q}", timeout=4) or {}).get("data") or []:
                m = str((((x.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id") or "").removeprefix("solana_")
                if is_mint(m) and m not in out:
                    out.append(m)
            _TREND["pages"][q] = (now, out)
        except Exception:
            pass
    out = []
    for ts, L in list(_TREND["pages"].values()):
        if now - ts < TREND_KEEP:
            out += [m for m in L if m not in out]
    return out[:TREND_MAX]


def is_mint(s):
    return isinstance(s, str) and 32 <= len(s) <= 44 and all(c in B58 for c in s)


def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def rug_compact(r):
    """RugCheck tam raporundan Bekçi'nin baktığı alanlar (rapor MB'larca olabilir; bellekte yalnız bu özet tutulur).
    Okunamayan alan None kalır: Bekçi bilinmeyeni geçirmez (temkinli)."""
    if not isinstance(r, dict):
        return None
    tok = r.get("token") if isinstance(r.get("token"), dict) else {}
    mk = [m for m in (r.get("markets") or []) if isinstance(m, dict)] if isinstance(r.get("markets"), list) else None

    def auth(k):  # yetki alanı raporda varsa: dolu = duruyor, boş = bırakılmış; alan hiç yoksa bilinmiyor
        if k in r or k in tok:
            return bool(r.get(k) or tok.get(k))
        return None
    # havuz kilidi: toplam likiditenin kilitli / yakılmış kısmı (RugCheck özetindeki lpLockedPct ile aynı hesap)
    lp, pools = _num(r.get("lpLockedPct")), {}
    if mk is not None:
        tot = lock = 0.0
        for m in mk:
            l = m.get("lp") if isinstance(m.get("lp"), dict) else {}
            usd = (_num(l.get("quoteUSD")) or 0) + (_num(l.get("baseUSD")) or 0)
            tot += usd
            lock += _num(l.get("lpLockedUSD")) or 0
            if m.get("pubkey") and _num(l.get("lpLockedPct")) is not None:
                pools[str(m["pubkey"])] = [round(_num(l.get("lpLockedPct")), 1), round(usd)]
        if lp is None and tot > 0:
            lp = min(100.0, lock / tot * 100)
        pools = dict(sorted(pools.items(), key=lambda kv: -kv[1][1])[:6])
    # ilk 10 cüzdan: havuz (AMM) hesapları sayılmaz; borsa adresleri raporda işaretli değil, sayılır
    top = None
    th = r.get("topHolders")
    if isinstance(th, list):
        known = r.get("knownAccounts") if isinstance(r.get("knownAccounts"), dict) else {}
        amm = {a for a, v in known.items() if isinstance(v, dict) and str(v.get("type") or "").upper() == "AMM"}
        for m in mk or []:
            amm.update(str(m.get(k)) for k in ("pubkey", "liquidityA", "liquidityB") if m.get(k))
        pcs = sorted((_num(h.get("pct")) or 0 for h in th if isinstance(h, dict)
                      and h.get("address") not in amm and h.get("owner") not in amm), reverse=True)
        top = round(sum(pcs[:10]), 1)
    return {"v": 2, "score_normalised": _num(r.get("score_normalised")) or 0, "rugged": bool(r.get("rugged")),
            "risks": [{"name": str(x.get("name") or "")[:40], "level": x.get("level")} for x in (r.get("risks") or []) if isinstance(x, dict)][:12],
            "lp": None if lp is None else round(lp, 1), "pools": pools, "mint": auth("mintAuthority"), "freeze": auth("freezeAuthority"), "top10": top}


def _rug_get(m, now, fresh=False):
    """RugCheck raporu (özetlenmiş): önbellekte tazeyse oradan. Eksik alanlı rapor 5 dk, tam rapor 1 saat geçerli."""
    c = _RUG_CACHE.get(m)
    if c and now - c[0] < (60 if fresh else 3600 if _rug_full(c[1]) else 300):
        return c[1]
    r = rug_compact(_get(RC.format(m), timeout=3, limit=RC_MAX))
    if r:
        _RUG_CACHE[m] = (now, r)
    return r


def _rug_full(r):
    return bool(r) and all(r.get(k) is not None for k in ("lp", "mint", "freeze", "top10"))


def _man_fetch(req, pairs, rug, now):
    """Elle alım isteğinin verisi: token adresi (ya da adla arama; aynı adda en likit Solana havuzu), havuz, RugCheck."""
    q = str(req.get("q") or "")
    m, p = (q, pairs.get(q)) if is_mint(q) else (None, None)
    try:
        if not m:
            best = None
            for x in (_get(f"{DS}/latest/dex/search?q={urllib.parse.quote(q)}") or {}).get("pairs") or []:
                b = x.get("baseToken") or {}
                if (x.get("chainId") == "solana" and str(b.get("symbol") or "").lower() == q.lower() and is_mint(b.get("address"))
                        and (x.get("quoteToken") or {}).get("symbol") in ("SOL", "USDC", "USDT")
                        and (not best or ((x.get("liquidity") or {}).get("usd") or 0) > ((best.get("liquidity") or {}).get("usd") or 0))):
                    best = x
            if not best:
                return {"mint": None, "err": "token bulunamadı (adresini yaz)"}
            m, p = best["baseToken"]["address"], best
        if not p:
            for x in _get(f"{DS}/tokens/v1/solana/{m}") or []:
                if ((x.get("baseToken") or {}).get("address") == m and (x.get("quoteToken") or {}).get("symbol") in ("SOL", "USDC", "USDT")
                        and (not p or ((x.get("liquidity") or {}).get("usd") or 0) > ((p.get("liquidity") or {}).get("usd") or 0))):
                    p = x
        if not p:
            return {"mint": m, "err": "token için havuz bulunamadı"}
        pairs[m] = p
    except Exception:
        return {"mint": m, "err": "token verisi alınamadı"}
    try:
        r = _rug_get(m, now, fresh=True)
        if r:
            rug[m] = r
    except Exception:
        pass  # rapor yok: Bekçi geçirmez
    return {"mint": m}


def _fetch(held, man=()):
    """Arka plan: aday tokenler + tutulanların güncel havuz verisi + yeni adayların RugCheck raporu
    (+ uygulamadan gelen elle alım isteklerinin verisi)."""
    _SNAP["err"] = ""  # eski hata yazısı başarılı turdan sonra kalmasın; bu turdaki hata yeniden yazılır
    try:
        mints = []
        for path in ("/token-boosts/latest/v1", "/token-boosts/top/v1", "/token-profiles/latest/v1"):
            try:
                for x in _get(DS + path) or []:
                    if x.get("chainId") == "solana" and x.get("tokenAddress") not in mints:
                        mints.append(x["tokenAddress"])
            except Exception as e:
                _SNAP["err"] = f"{path}: {e}"
        rek = set(mints)
        mints += [m for m in _trend(time.time()) if m not in rek]
        want = list(dict.fromkeys(list(held) + [r["q"] for r in man if is_mint(r.get("q"))] + mints))[:170]
        pairs, asked = {}, set()  # asked: borsa verisi yanıt verdi (listede olup çifti gelmeyen token artık yok demektir)
        for i in range(0, len(want), 30):
            chunk = want[i:i + 30]
            try:
                for p in _get(f"{DS}/tokens/v1/solana/{','.join(chunk)}") or []:
                    m = (p.get("baseToken") or {}).get("address")
                    if not m or (p.get("quoteToken") or {}).get("symbol") not in ("SOL", "USDC", "USDT"):
                        continue
                    best = pairs.get(m)
                    if not best or ((p.get("liquidity") or {}).get("usd") or 0) > ((best.get("liquidity") or {}).get("usd") or 0):
                        pairs[m] = p  # token başına en likit havuz
                asked.update(chunk)
            except Exception as e:
                _SNAP["err"] = f"tokens: {e}"
        now = time.time()
        rug = {}
        t0 = time.time()
        for m in mints:
            c = _RUG_CACHE.get(m)
            if c and now - c[0] < (3600 if _rug_full(c[1]) else 300):
                rug[m] = c[1]
                continue
            if (((pairs.get(m) or {}).get("liquidity") or {}).get("usd") or 0) < GOLGE_MIN:
                continue  # havuzu yok ya da likiditesi en düşük sınırın altında: Bekçi zaten geçirmez, rapor indirilmez
            if now - _RUG_FAIL.get(m, 0) < 300:
                continue  # az önce yanıt vermedi: 5 dk sonra yeniden denenir
            if len([1 for v in _RUG_CACHE.values() if now - v[0] < 60]) + len([1 for v in _RUG_FAIL.values() if now - v < 60]) > 20:
                continue  # dakikada en fazla ~20 yeni rapor isteği (başarısızlar da sayılır; RugCheck'e yüklenmeyelim)
            if time.time() - t0 > 3:
                break  # fiyat görüntüsü RugCheck yüzünden eskimesin (stoplar taze fiyatla çalışsın); kalanı sonraki turda
            try:
                r = _rug_get(m, now)
                if r:
                    rug[m] = r
                else:
                    _RUG_FAIL[m] = time.time()
            except Exception:
                _RUG_FAIL[m] = time.time()
        for k in [k for k, v in _RUG_CACHE.items() if now - v[0] > 7200]:
            del _RUG_CACHE[k]
        for k in [k for k, v in _RUG_FAIL.items() if now - v > 600]:
            del _RUG_FAIL[k]
        done = {str(r.get("id")): _man_fetch(r, pairs, rug, now) for r in list(man)[:5]}
        with _LOCK:
            _SNAP.update(ts=int(now * 1000), pairs=pairs, cands=mints, rug=rug, man=done, asked=asked, rek=rek)
    except Exception as e:
        _SNAP["err"] = str(e)


def _sym(raw, mint):
    """Token sembolü dış kaynaktan (DexScreener) gelir: kayıtlara, bildirimlere ve uygulamaya yalnız yazdırılabilir,
    işaretleme karakteri içermeyen kısa bir ad girer (HTML/ayırıcı karakterleri ve satır sonları atılır)."""
    s = "".join(ch for ch in str(raw or "") if ch.isprintable() and ch not in "<>&\"'`·\\" and not ch.isspace())[:24]
    return s or str(mint)[:4]


def new_state(cfg):
    return {"cash": cfg["bank"], "start": cfg["bank"], "positions": {}, "trades": [], "log": [],
            "seen": {}, "equity": [], "stats": {"scanned": 0, "blocked": 0, "entered": 0}, "snap": 0}


def _note(M, ts, kind, text):
    M["log"].append([ts, kind, text])
    M["log"] = M["log"][-80:]


def _flag(cfg, k):
    """Koruma anahtarı: yalnız açıkça kapatılmışsa (False / 0) kapalı; eksik ya da bozuk değer açık sayılır (temkinli)."""
    v = cfg.get(k, True)
    return not (v is False or (isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0))


def _top10_max(cfg):
    """İlk 10 cüzdan sınırı (%): 0 = kontrol kapalı; bozuk / aralık dışı değer varsayılan (30)."""
    v = _num(cfg.get("max_top10"))
    if v is None or isinstance(cfg.get("max_top10"), bool) or v < 0 or v > 100:
        return float(DEFAULT["max_top10"])
    return v


def _trap(p, rug, cfg):
    """Bekçi tuzak kontrolleri (RugCheck): havuz kilidi, mint / dondurma yetkisi, ilk 10 cüzdan. Geçmezse kısa sebep.
    Bot raporu rug_compact ile özetler (v=2): orada okunamayan alan (None) geçirilmez. İşaretsiz ham rapor yalnız
    testlerde / eski kayıtta olur; onda bulunmayan alan atlanır, bulunan aynı kuralla denetlenir."""
    strict = rug.get("v") == 2
    r = rug if strict else (rug_compact(rug) or {})
    if _flag(cfg, "need_lp_lock"):
        lp = r.get("lp")
        own = (r.get("pools") or {}).get(str(p.get("pairAddress") or ""))  # alınacak havuzun kendi kilidi (raporda varsa)
        if own and lp is not None:
            lp = min(lp, own[0])
        if lp is None:
            if strict or "lpLockedPct" in rug or "markets" in rug:
                return "havuz kilidi okunamadı"
        elif lp < LP_MIN:
            return f"havuz kilitli değil (%{lp:.0f})"
    if _flag(cfg, "no_authority"):
        for k, name in (("mint", "mint"), ("freeze", "dondurma")):
            if r.get(k):
                return f"{name} yetkisi açık"
            if r.get(k) is None and strict:
                return f"{name} yetkisi okunamadı"
    lim = _top10_max(cfg)
    if lim > 0:
        t = r.get("top10")
        if t is None:
            if strict:
                return "cüzdan dağılımı okunamadı"
        elif t > lim:
            return f"ilk 10 cüzdan %{t:.0f}"
    return None


def _risk(m, p, rug, cfg, now_ms, manual=False):
    """Bekçi: geçmezse sebebini döndürür, geçerse None. manual (uygulamadan elle alım / ekleme): tuzak ve güvenlik
    kontrollerinin hepsi aynen geçerli; yalnız otomatik avın seçim ölçütleri (piyasa değeri tavanı, havuzun azami yaşı,
    son 5 dk alıcı sayısı) aranmaz."""
    liq = (p.get("liquidity") or {}).get("usd") or 0
    fdv = p.get("fdv") or 0
    age_min = (now_ms - (p.get("pairCreatedAt") or now_ms)) / 60000
    tx = (p.get("txns") or {}).get("m5") or {}
    if liq < cfg["min_liq"]:
        return f"likidite düşük ({liq:,.0f} USDT)"
    if fdv > cfg["max_fdv"] and not manual:
        return f"piyasa değeri yüksek ({fdv / 1e6:.1f} M USDT)"
    if age_min < cfg["min_age_min"]:
        return f"çok yeni ({age_min:.0f} dk)"
    if age_min > cfg["max_age_h"] * 60 and not manual:
        return f"eski havuz ({age_min / 60:.0f} sa)"
    if not rug:
        return "RugCheck raporu yok"  # RugCheck yanıt vermedi: temkinli, girilmez
    if rug.get("rugged"):
        return "RugCheck: halı çekilmiş"
    dangers = [r.get("name") for r in rug.get("risks") or [] if r.get("level") == "danger"]
    if dangers:
        return "RugCheck tehlike: " + ", ".join(dangers[:2])
    if (rug.get("score_normalised") or 0) > 30:
        return f"RugCheck risk puanı yüksek ({rug.get('score_normalised')})"
    bad = _trap(p, rug, cfg)
    if bad:
        return bad
    if (tx.get("buys") or 0) < 5 and not manual:
        return "son 5 dk'da alıcı az"
    return None


def ladder_of(cfg):
    """Kademeli kâr alma ayarı, temizlenmiş: {on, be, steps: [(kâr %, ilk tutarın satılacak toplam %'si), …]}.
    Bozuk / aralık dışı değer varsayılana döner; kademeler kâra göre sıralanır, toplam satış %100'ü geçmez."""
    def n(k, lo, hi):
        v = _num(cfg.get(k))
        return float(DEFAULT[k]) if v is None or isinstance(cfg.get(k), bool) or v < lo or v > hi else v
    on = _flag(cfg, "ladder_on")
    raw = sorted([(n("tp1_pct", 1, 1000), n("tp1_part", 1, 100)), (n("tp3_pct", 1, 1000), n("tp3_part", 1, 100)),
                  (n("tp2_pct", 1, 1000), n("tp2_part", 1, 100))])
    steps, tot = [], 0.0
    for g, part in raw:
        tot = min(100.0, tot + part)
        steps.append((g, tot))
    return {"on": on, "be": n("be_pct", 1, 1000), "steps": steps if on else []}


def tp_part_of(cfg):
    return max(1.0, min(100.0, _num(cfg.get("tp_part")) or 100.0))


def want_sold(cfg, gain):
    """Bu kârda pozisyonun (ilk tutarın) toplam yüzde kaçı satılmış olmalı: kademeler + %tp_pct kuralı tek hesap.
    Böylece kademelerle yarısı satılmış pozisyonda %tp_pct'te ikinci kez yarı satılmaz; fiyat bir turda birkaç
    kademeyi birden aşarsa tek satışta toplamı satılır."""
    w = 0.0
    for g, tot in ladder_of(cfg)["steps"]:
        if gain >= g:
            w = max(w, tot)
    if gain >= cfg["tp_pct"]:
        w = max(w, tp_part_of(cfg))
    return min(100.0, w)


def sold_of(cfg, pos):
    """Pozisyonun şimdiye kadar satılan kısmı (ilk tutarın %'si). Eski kayıt (yalnız "part"): %tp_part satılmış sayılır."""
    v = _num(pos.get("sold"))
    return max(0.0, min(100.0, v)) if v is not None else (tp_part_of(cfg) if pos.get("part") else 0.0)


def stop_of(cfg, pos):
    """Pozisyonun geçerli stopu: (kâr % olarak yeri, türü "sl" | "be" | "trail"). Uygulamadaki çubuk bunu çizer."""
    e = pos.get("entry") or 0
    pk = (pos["peak"] / e - 1) * 100 if e else 0
    g, kind = -float(cfg["sl_pct"]), "sl"
    if ladder_of(cfg)["on"] and pos.get("be"):
        g, kind = 0.0, "be"
    if cfg.get("_alkac"):
        t = ((1 + pk / 100) * (1 - float(cfg["sl_pct"]) / 100) - 1) * 100
        return (round(t, 1), "trail") if pos.get("part") and t > g else (round(g, 1), kind)
    if pk >= cfg["trail_from"]:
        t = ((1 + pk / 100) * (1 - trail_of(cfg, pos) / 100) - 1) * 100
        if t > g:
            g, kind = t, "trail"
    return round(g, 1), kind


def trail_of(cfg, pos):
    """İz süren stopun geri çekilme payı (%): kâr büyüdükçe genişler (dev pump'ta olağan sarsıntıda satılmasın)."""
    x = pos["peak"] / pos["entry"] if pos.get("entry") else 1
    base = float(cfg.get("trail_pct") or 18)
    return max(base, 45 if x >= 50 else 35 if x >= 10 else 25 if x >= 3 else base)


def _signal(p, max_m5=15, min_ratio=1.2, min_buys=5, max_h1=0):
    """Gözcü: hacim patlaması + alıcı baskısı + kovalamaya değmeyecek kadar yükselmemiş fiyat.
    Deneme sonuçları: zararların çoğu alıcı/satıcı oranı düşük (≈1,2-1,9) ya da 1 saatte %600+ uçmuş tokenlerden geldi."""
    v = p.get("volume") or {}
    ch = p.get("priceChange") or {}
    tx = (p.get("txns") or {}).get("m5") or {}
    b, s = tx.get("buys") or 0, tx.get("sells") or 0
    v5, v1h = v.get("m5") or 0, v.get("h1") or 0
    spike = v5 / (v1h / 12) if v1h > 0 else 0
    m5, h1 = ch.get("m5") or 0, ch.get("h1") or 0
    if (spike >= 2 and b >= max(5, min_buys) and b >= s * max(1.0, min_ratio) and 0 < m5 <= max_m5 and h1 > 0
            and not (max_h1 and h1 > max_h1)):
        # Türkçe yazım: ondalık virgül, işaret yüzdenin önünde ("+%6,0"; "%+6.0" değil)
        return f"hacim {spike:.1f}x".replace(".", ",") + f" · alıcı {b}/{s} · 5 dk {config.pct_s(m5, 1)} · 1 sa {config.pct_s(h1, 1)}"
    return None


def _metrics(p):
    v, ch, tx = p.get("volume") or {}, p.get("priceChange") or {}, (p.get("txns") or {}).get("m5") or {}
    v5, v1h = _num(v.get("m5")) or 0, _num(v.get("h1")) or 0
    return {"v": round(v5 / (v1h / 12), 1) if v1h > 0 else 0, "b": int(_num(tx.get("buys")) or 0), "s": int(_num(tx.get("sells")) or 0),
            "m5": round(_num(ch.get("m5")) or 0, 1), "h1": round(_num(ch.get("h1")) or 0, 1)}


# Deneme sayacı (1.166.0, kullanıcı kararı): likidite sınırını ölçmek için. Sinyal veren ve likidite dışındaki bütün
# Bekçi kurallarından geçen, havuzu GOLGE_MIN ve üstü her token kaydedilir (o anki sınırın altında kalıp
# elenen de, üstünde kalıp alınan da: "in"); 1 ve 6 saat sonraki fiyatı ve havuzu yazılır. Sayaç alım yapmaz.
GOLGE_MIN = 10_000
GOLGE_MAX = 25_000  # otomatik ayarın ve eski özetin (e10 / e15) baktığı bandın üstü; 1.187.0: üstü de kaydedilir (yalnız ekranda)
GOLGE_MARKS = ((1, 3600_000), (6, 6 * 3600_000))
GOLGE_KEEP = 400


FLOW = (("çok yeni", "çok yeni"), ("likidite", "havuz küçük"), ("havuz kili", "havuz kilitsiz"), ("ilk 10", "cüzdan yoğun"), ("cüzdan dağ", "cüzdan yoğun"),
        ("eski havuz", "eski havuz"), ("RugCheck raporu yok", "rapor yok"), ("RugCheck", "tehlike raporu"), ("mint yetkisi", "yetkisi açık"), ("dondurma yetkisi", "yetkisi açık"),
        ("piyasa değeri", "değeri yüksek"), ("son 5 dk", "alıcı az"))  # akış çubuğundaki kısa sebepler (akis.note)


def _safe(rug):
    """RugCheck güven puanı 0–100 (yüksek iyi); rapor yoksa None."""
    v = _num((rug or {}).get("score_normalised"))
    return None if v is None else int(max(0, min(100, 100 - v)))


def _young_at(p, cfg, ts):
    """Havuzu henüz çok genç token için "son bakış" zamanı: 15 dk'lık bekleme, yaş şartının dolduğu ana denk gelir
    (1.188.2: önceden 5. dakikasını dolduran token 15 dk boyunca hiç görülmüyordu)."""
    left = cfg["min_age_min"] * 60000 - (ts - (p.get("pairCreatedAt") or ts))
    return ts - 15 * 60000 + int(max(5000, min(15 * 60000, left + 1000)))


def _golge_add(M, m, p, rug, cfg, ts, sym, sig):
    liq = (p.get("liquidity") or {}).get("usd") or 0
    G = M.setdefault("golge", {"since": ts, "rows": {}, "seen": 0, "red": {}})
    if m in G["rows"] or liq < GOLGE_MIN:
        return
    gs = G.setdefault("gs", {})  # aynı token 15 dk içinde bir kez sayılır (masa doluyken her turda sayılmasın)
    if ts - gs.get(m, 0) < 15 * 60000:
        return
    gs[m] = ts
    if len(gs) > 300:
        G["gs"] = {k: v for k, v in gs.items() if ts - v < 6 * 3600_000}
    G["seen"] += 1  # sinyal verdi, havuzu deneme bandında
    wide = {**cfg, "min_liq": GOLGE_MIN, "min_age_min": AGE_EDGES[0]}  # kullanıcının sınırı daha sıkı olsa da ölçüm sürer
    bad = _risk(m, p, rug, wide, ts)
    if bad:
        if bad.startswith("çok yeni"):
            gs[m] = _young_at(p, wide, ts)
        k = bad.split(" (")[0].split(":")[0][:40]
        G["red"][k] = G["red"].get(k, 0) + 1
        return
    px = float(p.get("priceUsd") or 0)
    if px <= 0:
        return
    G["rows"][m] = {"sym": sym, "ts": ts, "liq": round(liq), "px": px, "why": sig, "in": liq >= cfg["min_liq"],
                    "age": int((ts - (p.get("pairCreatedAt") or ts)) / 60000), "src": 0 if m in (_SNAP.get("rek") or ()) else 1,
                    "s": {"entry": px * (1 + cfg["slip_pct"] / 100), "peak": px, "qty": 1.0, "got": 0.0}}
    if len(G["rows"]) > GOLGE_KEEP:
        for k in sorted(G["rows"], key=lambda k: G["rows"][k]["ts"])[:len(G["rows"]) - GOLGE_KEEP]:
            del G["rows"][k]


def _golge_due(M, ts):
    """Fiyatı yazılmayı bekleyen deneme kayıtları (en çok 45): veri çekiminde izlenen tokenlere eklenir."""
    G = M.get("golge") or {}
    out = []
    for m, r in (G.get("rows") or {}).items():
        for h, ms in GOLGE_MARKS:
            if f"p{h}" not in r and ts - r["ts"] < ms + 2 * 3600_000:
                out.append(m)
                break
        else:
            if isinstance(r.get("s"), dict) and ts - r["ts"] < GOLGE_MAXH + 2 * 3600_000:
                out.append(m)  # kademe satmış / yükselmiş deneme: bot gibi tutulur, sonucu yazılana kadar izlenir
    return out[:45]


GOLGE_MAXH = 48 * 3600_000  # deneme en çok bu kadar izlenir (kademe satıp uzun tutulan token)
GOLGE_GONE = 30 * 60_000   # veri yanıt verdiği hâlde token bu kadar süre hiç çıkmazsa yok olmuş sayılır: tam kayıp


def _exit_sig(cfg):
    """Çıkış kurallarının kısa imzası: ayar değişince eski kuralla ölçülen denemeler ortalamaya karışmaz."""
    k = [cfg.get(x) for x in ("sl_pct", "trail_from", "trail_pct", "tp_pct", "tp_part", "max_hold_h", "slip_pct", "fee_pct")]
    return zlib.crc32(repr([None if v is None else float(v) for v in k] + [ladder_of(cfg)]).encode())


def _golge_live(r, px, liq, cfg, age, gone=False):
    """Deneme kaydını Çıkışçı'nın kurallarıyla canlı fiyatta yürütür (step'teki sırayla aynı; para yok): likidite çekilmesi,
    zarar kes, başa baş, iz süren stop, kademeler. Bitince r["sn"] = kayma ve ücret dahil net %. age: denemenin yaşı (ms);
    yükselmeyen token süresi dolunca, ötekiler en geç GOLGE_MAXH'te o anki fiyatla kapanır. gone: token yok oldu, kalan sıfır."""
    s = r.get("s")
    if not isinstance(s, dict):
        return  # 1.188.0'dan önce başlayan ya da bitmiş kayıt
    slip, fee = cfg["slip_pct"] / 100, cfg["fee_pct"] / 100
    s["peak"] = max(s["peak"], px)
    gain, pg = (px / s["entry"] - 1) * 100, (s["peak"] / s["entry"] - 1) * 100
    L = ladder_of(cfg)
    if L["on"] and pg >= L["be"]:
        s["be"] = True
    sold, want = sold_of(cfg, s), want_sold(cfg, gain)
    out = (gone or age >= GOLGE_MAXH or (age > cfg["max_hold_h"] * 3600_000 and not s.get("part") and pg < cfg["trail_from"])
           or liq < r["liq"] * 0.6 or gain <= -cfg["sl_pct"] or (L["on"] and s.get("be") and gain <= 0)
           or (pg >= cfg["trail_from"] and px <= s["peak"] * (1 - trail_of(cfg, s) / 100)))
    frac = 1.0 if out else (want - sold) / (100 - sold) if want > sold + 0.01 and sold < 100 else 0.0
    if frac <= 0:
        return
    s["got"] += s["qty"] * frac * max(px, 0) * (1 - slip) * (1 - fee)
    s["qty"] *= 1 - frac
    if frac < 0.999:
        s["part"], s["sold"] = True, round(want, 2)
        return
    r["sg"] = _exit_sig(cfg)
    r["sn"] = round((s["got"] / s["entry"] * (1 - fee) - 1) * 100, 1)
    r.pop("s", None)


def _golge_mark(M, pairs, ts, cfg=None, asked=()):
    cfg = cfg or DEFAULT
    for m, r in ((M.get("golge") or {}).get("rows") or {}).items():
        if "p6" in r and not isinstance(r.get("s"), dict):
            continue  # sonucu yazılmış
        p = pairs.get(m) or {}
        px = float(p.get("priceUsd") or 0)
        liq = (p.get("liquidity") or {}).get("usd") or 0
        gone = False
        if px <= 0:
            if m not in asked:
                continue  # bu turda sorulmadı ya da veri yanıt vermedi: token hakkında bir şey söylemez
            r["mt"], r["mc"] = r.get("mt") or ts, (r.get("mc") or 0) + 1
            if ts - r["mt"] < GOLGE_GONE or r["mc"] < 20:
                continue
            gone, liq = True, 0
        else:
            r.pop("mt", None)
            r.pop("mc", None)
            r["lo"] = min(r.get("lo", px), px)
            r["hi"] = max(r.get("hi", px), px)
        for h, ms in GOLGE_MARKS:
            if f"p{h}" not in r and (gone or ts - r["ts"] >= ms):
                r[f"p{h}"] = -100.0 if gone else round((px / r["px"] - 1) * 100, 1)
                r[f"l{h}"] = round(liq)
        try:
            _golge_live(r, px, liq, cfg, ts - r["ts"], gone)
        except Exception as e:
            print("Deneme kaydı yürütülemedi:", e)


PAPER_N, PAPER_BACK, PAPER_UP = 30, 7 * 86400_000, 2.0


def paper_gate(M, cfg, ts):
    """Deneme kapısı (1.196.0): son 7 günde likidite sınırının üstündeki deneme kayıtlarının, ŞİMDİKİ çıkış kurallarıyla işlem
    başına net ortalaması eksiyse yeni otomatik alım durur; +%2'yi (PAPER_UP) geçince açılır. Kapalıyken de deneme kaydı sürer (para yok).
    PAPER_N kayıttan azsa (ör. çıkış ayarı yeni değişti) son karar geçerli kalır. Kayıt M["pgate"]. Dönen: karar değişti mi."""
    if cfg.get("gate", True) is False:  # kullanıcı kapıyı ayarlardan kapattı
        was = (M.get("pgate") or {}).get("on") is True
        if was:
            M["pgate"] = {**M["pgate"], "on": False, "ts": ts}
        return was
    sig, G = _exit_sig(cfg), M.get("pgate") if isinstance(M.get("pgate"), dict) else {}
    v = [r["sn"] for r in ((M.get("golge") or {}).get("rows") or {}).values()
         if isinstance(r, dict) and r.get("sg") == sig and isinstance(r.get("sn"), (int, float))
         and ts - (r.get("ts") or 0) <= PAPER_BACK and (r.get("liq") or 0) >= (cfg.get("min_liq") or 0)
         and (r.get("age") is None or r["age"] >= (cfg.get("min_age_min") or 0))]  # yalnız botun ayarıyla alınabilecekler
    was = G.get("on") is True
    avg = round(sum(v) / len(v), 1) if v else None
    if len(v) >= PAPER_N:
        on = avg <= (PAPER_UP if was else 0)  # açılmak için küçük bir pay: sıfır çevresinde aç / kapa ve bildirim yağmasın
        M["pgate"] = {"on": on, "avg": avg, "n": len(v), "ts": G.get("ts") if G and was == on else ts}
    elif G:
        G["wait"] = len(v)
    return (M.get("pgate") or {}).get("on", False) is not was


def paper_text(M):
    """Kapı kapalıysa sebebi, açıksa None."""
    if (M or {}).get("pgerr"):
        return "son denemeler okunamadı; yeni otomatik alım durdu"
    G = (M or {}).get("pgate")
    if not isinstance(G, dict) or G.get("on") is not True:
        return None
    w = f"; yeni ayar ölçülüyor ({G['wait']}/{PAPER_N})" if isinstance(G.get("wait"), int) else ""
    return (f"son 7 günde {G.get('n')} denemenin ortalaması {config.pct_s(G.get('avg') or 0, 1)}{w}; "
            "yeni otomatik alım durdu, ortalama %2'yi geçince kendiliğinden açılır")


def golge_public(M):
    """Deneme sayacının özeti (token adı ve adresi yok: herkese açık özete yalnız sayılar gider).
    e15: likidite 15.000 $ ve üstü (sınır 15.000 olsaydı girilecekler), e10: 10.000 $ ve üstü (sınır 10.000 olsaydı)."""
    G = (M or {}).get("golge")
    if not G:
        return None

    def agg(rows):
        o = {"n": len(rows)}
        for h, _ in GOLGE_MARKS:
            v = [r[f"p{h}"] for r in rows if f"p{h}" in r]
            o[f"n{h}"] = len(v)
            o[f"avg{h}"] = round(sum(v) / len(v), 1) if v else None
            o[f"win{h}"] = sum(1 for x in v if x > 0)
        o["rug"] = sum(1 for r in rows if (r.get("lo") and r["lo"] < r["px"] * 0.1)
                       or any(r.get(f"l{h}") is not None and r[f"l{h}"] < r["liq"] * 0.2 for h, _ in GOLGE_MARKS))
        o["peak"] = round(sum((r.get("hi", r["px"]) / r["px"] - 1) * 100 for r in rows) / len(rows), 1) if rows else None
        return o
    rows = [r for r in G["rows"].values() if r["liq"] < GOLGE_MAX]
    return {"since": G["since"], "seen": G["seen"], "red": G["red"],
            "e15": agg([r for r in rows if r["liq"] >= 15_000]), "e10": agg(rows)}


# Otomatik likidite sınırı (kullanıcı kararı, 1.167.0): sınır 15.000 USDT ile başlar; 2 gün sonra ve sonra her gün
# deneme sayacına bakılır. Son 7 günün 6 saatlik sonucu yazılmış kayıtları 5.000'lik bantlara (10–15k, 15–20k, 20–25k)
# ayrılır; bantta en az LIQ_N kayıt yoksa o bant hakkında karar verilmez (az veriyle sınır düşmez).
#  · Kötü: sınırın üstündeki (alınan) bantlardan biri kötüyse (orta değer %LIQ_BAD ve altı ya da halı oranı %LIQ_RUG ve
#    üstü) sınır hemen 25.000'e döner.
#  · İyi: sınırın hemen altındaki bant iyiyse (orta değer artı, halı oranı %LIQ_OK ve altı) sınır bir adım (5.000) iner;
#    10.000'in altına hiç inmez.
#  · Zayıf: en alttaki alınan bandın orta değeri artı değilse sınır bir adım çıkar.
# Öteki Bekçi kuralları değişmez. liq_auto kapalıysa uygulamadaki min_liq aynen kullanılır.
LIQ_LO, LIQ_HI, LIQ_START, LIQ_STEP = 10_000, 25_000, 15_000, 5_000
LIQ_FIRST, LIQ_EVERY, LIQ_BACK = 2 * 86400_000, 86400_000, 7 * 86400_000
LIQ_N, LIQ_BAD, LIQ_RUG, LIQ_OK = 8, -10.0, 0.35, 0.25


def _liq_clamp(v):
    try:
        v = int(round(float(v) / LIQ_STEP) * LIQ_STEP)
    except (TypeError, ValueError):
        v = LIQ_START
    return max(LIQ_LO, min(LIQ_HI, v))


def liq_now(M, cfg, ts):
    """Geçerli likidite sınırı (USDT). Otomatikte durum M["liq"]'te tutulur, ilk kez 15.000 ile başlar."""
    if cfg.get("liq_auto") is False:
        return int(cfg.get("min_liq") or DEFAULT["min_liq"])
    L = M.get("liq")
    if not isinstance(L, dict) or not isinstance(L.get("val"), (int, float)) or not isinstance(L.get("next"), (int, float)):
        L = M["liq"] = {"val": LIQ_START, "since": ts, "next": ts + LIQ_FIRST, "hist": []}
    L["val"] = _liq_clamp(L["val"])
    return L["val"]


def _liq_band(rows):
    v = sorted(r["p6"] for r in rows)
    n = len(v)
    if not n:
        return {"n": 0}
    med = v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2
    rug = sum(1 for r in rows if r["p6"] <= -90 or (r.get("lo") and r["lo"] < r["px"] * 0.1)
              or (r.get("l6") is not None and r["l6"] < r["liq"] * 0.2)) / n
    return {"n": n, "med": round(med, 1), "rug": round(rug, 2)}


LIQ_EDGES = (10_000, 15_000, 20_000, 25_000, 50_000)  # ölçülen aralıkların altı; sonuncusu 50.000 ve üstü


def _bands(M, ts, cfg, edges, val):
    """Son 7 günün deneme kayıtları val(kayıt) aralıklarında: {aralığın altı: {n, med, rug} (6 saatlik ham sonuç) + {kn, kavg}
    (botun ŞİMDİKİ çıkış kurallarıyla işlem başına ortalama net %)}."""
    rows = [r for r in ((M.get("golge") or {}).get("rows") or {}).values()
            if isinstance(r, dict) and (r.get("px") or 0) > 0 and isinstance(r.get("liq"), (int, float))
            and isinstance(val(r), (int, float)) and ts - (r.get("ts") or 0) <= LIQ_BACK]
    sig, out = _exit_sig(cfg or DEFAULT), {}
    for lo, hi in zip(edges, edges[1:] + (float("inf"),)):
        b = [r for r in rows if lo <= val(r) < hi]
        out[lo] = _liq_band([r for r in b if isinstance(r.get("p6"), (int, float))])
        v = [r["sn"] for r in b if isinstance(r.get("sn"), (int, float)) and r.get("sg") == sig]
        if v:
            out[lo].update(kn=len(v), kavg=round(sum(v) / len(v), 1))
    return out


def _liq_bands(M, ts, cfg=None):
    """Deneme sonuçları havuz aralıklarında (LIQ_EDGES). Otomatik ayar yalnız 25.000'in altındakilere bakar (_liq_tune);
    üsttekiler kullanıcının seçimi içindir. Kullanıcının yaş sınırından genç havuzlar sayılmaz (bot onları almaz)."""
    young = float((cfg or DEFAULT).get("min_age_min") or 0)
    return _bands(M, ts, cfg, LIQ_EDGES, lambda r: None if r.get("age") is not None and r["age"] < young else r.get("liq"))


AGE_EDGES = (5, 30, 60)  # dakika: havuzun sinyal anındaki yaşı (1.189.0)


def src_public(M, S=None):
    """Aday kaynağının deneme sonucu: "0" reklam / yeni profil, "1" trend listesi (yalnız sayılar; kullanıcının yaş sınırı geçerli)."""
    try:
        cfg = {**DEFAULT, **((S or {}).get("meme") or {})}
        return {str(k): v for k, v in _bands(M or {}, time.time() * 1000, cfg, (0, 1),
                                             lambda r: r.get("src") if (r.get("age") or 0) >= float(cfg["min_age_min"]) else None).items()}
    except Exception as e:
        print("Kaynak deneme sonuçları okunamadı:", e)
        return {}


def age_public(M, S=None):
    """Ayarlar › En genç havuz: yaş aralıklarının deneme sonucu (yalnız sayılar). Seçilen sınır ne olursa olsun 5 dk'dan ölçülür."""
    sm = (S or {}).get("meme") if isinstance(S, dict) else None
    try:
        cfg = {**DEFAULT, **(sm if isinstance(sm, dict) else {})}
        L = (M or {}).get("liq")
        lim = int(cfg["min_liq"]) if cfg.get("liq_auto") is False else (L.get("val") if isinstance(L, dict) else 0) or 0
        return {str(k): v for k, v in _bands(M or {}, time.time() * 1000, cfg, AGE_EDGES,  # havuzu geçerli sınırın altındakiler sayılmaz
                                             lambda r: r.get("age") if r["liq"] >= lim else None).items()}
    except Exception as e:
        print("Yaş deneme sonuçları okunamadı:", e)
        return {}


def _liq_tune(M, ts, cfg=None):
    """Zamanı gelince sınırı deneme sonuçlarına göre ayarlar (yukarıdaki kural). Hata verirse sınır olduğu gibi kalır."""
    L = M.get("liq")
    if not isinstance(L, dict) or ts < (L.get("next") or 0):
        return
    try:
        old = _liq_clamp(L.get("val"))
        band = {lo: b for lo, b in _liq_bands(M, ts, cfg).items() if lo < LIQ_HI}
        ok = lambda b: b["n"] >= LIQ_N
        new, why = old, ""
        bad = [lo for lo, b in band.items() if lo >= old and ok(b) and (b["med"] <= LIQ_BAD or b["rug"] >= LIQ_RUG)]
        below = band.get(old - LIQ_STEP)
        low_in = band.get(old)
        if bad:
            b = band[bad[0]]
            new, why = LIQ_HI, f"{bad[0] // 1000}k bandı kötü: orta %{b['med']:+.0f}, halı %{b['rug'] * 100:.0f}, {b['n']} token"
        elif below and ok(below) and below["med"] > 0 and below["rug"] <= LIQ_OK:
            new, why = old - LIQ_STEP, f"{(old - LIQ_STEP) // 1000}k bandı iyi: orta %{below['med']:+.0f}, halı %{below['rug'] * 100:.0f}, {below['n']} token"
        elif low_in and ok(low_in) and low_in["med"] <= 0:
            new, why = min(LIQ_HI, old + LIQ_STEP), f"{old // 1000}k bandı zayıf: orta %{low_in['med']:+.0f}, {low_in['n']} token"
        else:
            why = "veri az ya da sonuç kararsız" if not any(ok(b) for b in band.values()) else "sonuçlar sınırı değiştirmiyor"
        new = _liq_clamp(new)
        L["val"], L["next"] = new, ts + LIQ_EVERY
        L["hist"] = ((L.get("hist") or []) + [[ts, old, new, why]])[-20:]
        if new != old:
            _note(M, ts, "risk", f"Likidite sınırı {old:,} → {new:,} USDT ({why})".replace(",", ".", 2))
    except Exception as e:
        L["next"] = ts + LIQ_EVERY
        print("Likidite sınırı ayarlanamadı:", e)


def liq_public(M, S=None):
    """Uygulamadaki satır için: geçerli sınır, otomatik mi, sonraki bakış ve son kararlar (yalnız sayılar ve sebep)."""
    sm = (S or {}).get("meme") if isinstance(S, dict) else None
    auto = not (isinstance(sm, dict) and sm.get("liq_auto") is False)
    L = (M or {}).get("liq")
    try:  # Ayarlar'daki seçici: her havuz aralığında alınsaydı ne olurdu (deneme sayacı; elle kilitliyken de sürer)
        band = {str(k): v for k, v in _liq_bands(M or {}, time.time() * 1000, {**DEFAULT, **(sm if isinstance(sm, dict) else {})}).items()}
    except Exception as e:
        print("Likidite deneme sonuçları okunamadı:", e)
        band = {}
    if not auto:
        return {"val": int((sm or {}).get("min_liq") or DEFAULT["min_liq"]), "auto": False, "band": band,
                "was": L.get("val") if isinstance(L, dict) else None}  # was: otomatiğe dönülünce başlanacak sınır
    if not isinstance(L, dict):
        return None
    return {"val": L.get("val"), "auto": True, "next": L.get("next"), "hist": (L.get("hist") or [])[-5:], "band": band}


MAN_WAIT = 90_000  # ms: elle alım isteğinin verisi bu sürede gelmezse istek düşer (alım yapılmaz)
MAN_RESERVE = 0.02  # SOL (meme_gercek.RESERVE ile aynı): elle alımda da ücret payı kalır
# Elle alım tutarı (gerçek para) yalnız bellekte durur: sinyal kaydı (state["meme"]) şifresiz yayınlanır, oraya gerçek
# tutar yazılmaz. Bot istek ile alım arasında (en çok MAN_WAIT) yeniden başlarsa tutar kaybolur, istek alımsız düşer.
_MAN_USD = {}


def manual_buy(state, S, sym, amt, cid=""):
    """Uygulamadan "Elle al" / "Ekle": token adı ya da mint adresi + tutar (USDT karşılığı SOL). İstek sıraya alınır;
    havuz verisi ve RugCheck raporu arka planda gelince Bekçi'nin aynı kontrollerinden geçer (_manual_apply).
    Aynı istek kimliği bir kez işlenir; okunamayan istek hiçbir şey yapmaz. Yalnız gerçek masa açıkken çalışır."""
    sm = S.get("meme") if isinstance(S.get("meme"), dict) else {}
    cfg = {**DEFAULT, **sm}
    M = state.get("meme")
    if not cfg.get("on") or not isinstance(M, dict):
        return False
    ts = int(time.time() * 1000)
    q = str(sym).strip().lstrip("$") if isinstance(sym, str) else ""
    usd = None if isinstance(amt, bool) else _num(amt)
    if not q or len(q) > 44 or not all(ch.isalnum() for ch in q) or usd is None or usd < 1 or usd > 1_000_000:
        _note(M, ts, "risk", "ENGEL elle alım: istek okunamadı; alım yapılmadı")
        return False
    cid = str(cid or "")[:40] or f"m{ts}"
    if cid in (M.get("mdone") or []):
        return False  # aynı istek ikinci kez gelmiş: yok sayılır
    M["mdone"] = ((M.get("mdone") or []) + [cid])[-60:]
    label = _sym(q, q)[:8] + ("…" if len(q) > 8 else "")
    if sm.get("real") is not True:
        _note(M, ts, "risk", f"ENGEL {label}: elle alım yapılmadı · gerçek masa kapalı")
        return False
    if len(M.get("mreq") or []) >= 5:
        _note(M, ts, "risk", f"ENGEL {label}: elle alım yapılmadı · sırada bekleyen istek çok")
        return False
    if not is_mint(q):  # adla istek: eldeki token ise onun adresi (aynı adlı sahte tokene gitmesin)
        hit = [m for m, p in M["positions"].items() if str(p.get("sym") or "").lower() == q.lower()]
        if len(hit) == 1:
            q = hit[0]
    M.setdefault("mreq", []).append({"id": cid, "q": q, "ts": ts})
    _MAN_USD[cid] = round(usd, 2)
    _THREAD["last"] = 0.0  # veri hemen istensin
    return True


def _manual_apply(state, M, cfg, r, res, pairs, rug, ts):
    """Elle alım kararı: Bekçi (aynı tuzak kontrolleri) → sinyal kaydına yazılır → gerçek masaya "buy" olayı gider."""
    m = res.get("mint") if isinstance(res, dict) else None
    p = pairs.get(m) if m else None
    label = _sym(r.get("q"), "?")[:8]
    usd = _MAN_USD.pop(str(r.get("id")), None)  # her durumda bellekten silinir

    def no(why, sym=None):
        M["stats"]["blocked"] += 1
        M.setdefault("agents", {})["guard"] = {"last": ts, "sym": sym or label, "why": why}
        _note(M, ts, "risk", f"ENGEL {sym or label}: elle alım yapılmadı · {why}")
    if not m or not p:
        return no((res.get("err") if isinstance(res, dict) else None) or "token bulunamadı")
    sym = _sym((p.get("baseToken") or {}).get("symbol"), m)
    if config.banned("meme", sym, m):
        return no("kara listede", sym)
    bad = _risk(m, p, rug.get(m), cfg, ts, manual=True)
    if bad:
        return no(bad, sym)
    price = _num(p.get("priceUsd")) or 0
    if price <= 0:
        return no("fiyat alınamadı", sym)
    pos = M["positions"].get(m)
    if not pos and len(M["positions"]) >= cfg["max_pos"]:
        return no(f"en fazla {cfg['max_pos']} token", sym)
    if usd is None:
        return no("istek yarıda kaldı (bot yeniden başladı); yeniden iste", sym)
    R = state.get("memer") if isinstance(state.get("memer"), dict) else None
    if R and R.get("addr"):  # gerçek cüzdan biliniyorsa: tutar boş SOL − ücret payını aşamaz
        if R.get("dead"):
            return no("masa durdu", sym)
        free = max(0.0, (_num(R.get("sol")) or 0) - MAN_RESERVE) * (_num(R.get("solpx")) or 0)
        if free < 1:
            return no("boş SOL yetersiz", sym)
        usd = min(usd, free)
    slip, fee = cfg["slip_pct"] / 100, cfg["fee_pct"] / 100
    # sinyal kaydına sanal kasanın olağan payıyla yazılır (gerçek tutar şifresiz kayda girmez); gerçek tutar olayla gider
    if M["cash"] < 5:
        M["cash"] += cfg["bank"]  # sanal kasa tükendi: yenilenir (elle alım kararı kayıtsız kalmasın)
        M["start"] += cfg["bank"]
    size = max(1.0, M["cash"] * cfg["size_pct"] / 100)
    eff = price * (1 + slip)
    qty = size * (1 - fee) / eff
    M["cash"] -= size
    liq = (p.get("liquidity") or {}).get("usd") or 0
    if pos:
        # ekleme: ortalama maliyet yeniden hesaplanır; kademeler, başa baş stopu ve zirve yeni ortalamaya göre baştan kurulur
        pos["qty"] += qty
        pos["cost"] += size
        pos["entry"] = pos["cost"] * (1 - fee) / pos["qty"]
        pos.update(now=price, peak=price, liq0=liq or pos.get("liq0") or 0, sold=0, adds=int(pos.get("adds") or 0) + 1)
        if pos.pop("part", None):
            pos["add_ts"] = ts  # yarısı satılmış kalana ekleme yeni işlemdir: süre buradan sayılır, yoksa eski yaşıyla hemen satılırdı (1.218.1)
        pos.pop("part_ts", None)
        pos.pop("be", None)
        pos.pop("nr", None)
        why = "elle eklendi"
    else:
        M["positions"][m] = {"sym": sym, "ts": ts, "entry": eff, "now": price, "peak": price, "qty": qty, "cost": size,
                             "liq0": liq, "why": "elle alındı", "url": p.get("url"), "man": True, "mk": _metrics(p), "safe": _safe(rug.get(m))}
        M["stats"]["entered"] += 1
        why = "elle alındı"
    M["trades"].append({"ts": ts, "sym": sym, "mint": m, "side": "AL", "usd": round(size, 2), "reason": why})
    _note(M, ts, "buy", f"AL {sym} {size:.2f} USDT · {why}")
    M.setdefault("ev", []).append(["buy", m, sym, why, {"usd": round(usd, 2), "id": str(r.get("id"))}])


GHOST = 10 * 60000


def _ghosts(state, M, snap, ts):
    """Sinyal kaydında durup gerçek masada olmayan token yer kaplamasın (1.191.1): gerçek masanın reddettiği, satışı masa dışında
    olan ya da borsadan kalkan token kayıtta kalıp token sınırını dolduruyor, yeni sinyali kesiyordu. Satış emri üretmez;
    gerçek masanın elindeki tokene dokunmaz."""
    R = state.get("memer")
    live = isinstance(R, dict) and R.get("on") and isinstance(R.get("pos"), dict)
    for m, p in list(M["positions"].items()):
        if live and (m in R["pos"] or m in (R.get("buy_pend") or {})):
            p.pop("nr", None)
            continue
        gone = m in (snap.get("asked") or ()) and m not in snap["pairs"]
        if not live and not gone:
            p.pop("nr", None)
            continue
        if ts - p.setdefault("nr", ts) < (GHOST if live else 3 * GHOST):
            continue
        del M["positions"][m]
        M["cash"] += 0 if gone else p["cost"]
        M["seen"][m] = ts


def step(state, S):
    """Her OKX turunda çağrılır; ağ işi arka planda, burada sadece karar verilir."""
    step._state = state
    cfg = {**DEFAULT, **(S.get("meme") or {})}
    from . import alkac
    if alkac.live(state, "simya"):
        cfg["_alkac"] = True
        cfg["_ak_since"] = alkac.since(state, "simya")
    if not cfg.get("on"):
        return
    M = state.get("meme")
    if not M:
        M = state["meme"] = new_state(cfg)
    now = time.time()
    if cfg.get("liq_auto") is not False:
        _liq_tune(M, int(now * 1000), cfg)
    cfg = {**cfg, "min_liq": liq_now(M, cfg, int(now * 1000))}  # geçerli sınır (otomatik ya da uygulamadaki)
    th = _THREAD["t"]
    if (th is None or not th.is_alive()) and now - _THREAD["last"] >= EVERY:
        _THREAD["last"] = now
        held = list(M["positions"]) + [m for m in _golge_due(M, now * 1000) if m not in M["positions"]]
        _THREAD["t"] = threading.Thread(target=_fetch, args=(held, [dict(r) for r in M.get("mreq") or []]), daemon=True)
        _THREAD["t"].start()
    with _LOCK:
        snap = dict(_SNAP)
    if not snap["ts"] or snap["ts"] == M.get("snap"):
        return
    M["snap"] = snap["ts"]
    ts = snap["ts"]
    pairs, rug = snap["pairs"], snap["rug"]
    slip, fee = cfg["slip_pct"] / 100, cfg["fee_pct"] / 100

    # Çıkışçı: tutulan tokenler
    for m, pos in list(M["positions"].items()):
        p = pairs.get(m)
        if not p:
            continue
        price = float(p.get("priceUsd") or 0)
        liq = (p.get("liquidity") or {}).get("usd") or 0
        if price <= 0:
            continue
        pos["now"] = price
        pos["peak"] = max(pos["peak"], price)
        pos["mk"] = _metrics(p)  # uygulamadaki satır: hacim, alıcı/satıcı, 5 dk ve 1 sa değişimi (herkese açık piyasa verisi)
        gain = (price / pos["entry"] - 1) * 100
        peak_gain = (pos["peak"] / pos["entry"] - 1) * 100
        L = ladder_of(cfg)
        if L["on"] and peak_gain >= L["be"]:
            pos["be"] = True  # stop alış fiyatına çekildi (geri alınmaz)
        sold = sold_of(cfg, pos)
        want = want_sold(cfg, gain)
        reason = None
        if liq < pos["liq0"] * 0.6:
            reason = f"likidite çekildi ({pos['liq0']:,.0f} USDT → {liq:,.0f} USDT)"
        elif gain <= -cfg["sl_pct"]:
            reason = f"zarar kes %{gain:.0f}"
        elif L["on"] and pos.get("be") and gain <= 0:
            reason = f"başa baş stopu (zirve {config.pct_s(peak_gain)}, fiyat alışa döndü)"
        elif cfg.get("_alkac") and pos.get("part") and price <= pos["peak"] * (1 - cfg["sl_pct"] / 100):
            # Al-kaç: kârda satılmayan kısım koşar; zirveden zarar kes kadar dönünce ya da rest_h dolunca satılır
            reason = f"iz süren stop (zirveden %{(1 - price / pos['peak']) * 100:.0f} geri)"
        elif cfg.get("_alkac") and pos.get("part") and ts - max(pos.setdefault("part_ts", ts), int(cfg.get("_ak_since") or 0) * 1000) > float(cfg.get("rest_h") or 24) * 3600_000:
            reason = f"kalan kısmın süresi doldu ({cfg.get('rest_h') or 24} sa)"
        elif not cfg.get("_alkac") and peak_gain >= cfg["trail_from"] and price <= pos["peak"] * (1 - trail_of(cfg, pos) / 100):
            reason = f"iz süren stop (zirveden %{(1 - price / pos['peak']) * 100:.0f} geri)"
        elif want > sold + 0.01:
            reason = f"kâr al %{gain:.0f}"
        elif ts - max(pos["ts"], pos.get("add_ts") or 0, int(cfg.get("_ak_since") or 0) * 1000) > cfg["max_hold_h"] * 3600_000 and not pos.get("part") and (cfg.get("_alkac") or peak_gain < cfg["trail_from"]):
            reason = f"süre doldu ({cfg['max_hold_h']} sa)"
        frac = (want - sold) / (100 - sold) if want > sold and sold < 100 else 1.0
        if reason and reason.startswith("kâr al") and frac < 0.999:
            # kademeli kâr al: bir kısmı satılır, kalanı tutulur. "sold" (ilk tutarın satılan %'si) hemen yazılır:
            # aynı kademe ikinci kez satılmaz; gerçek masa aynı oranı (elde kalanın frac kadarı) bir kez satar
            got = pos["qty"] * frac * price * (1 - slip) * (1 - fee)
            c = pos["cost"] * frac
            pnl = got - c
            M["cash"] += got
            pos["qty"] *= 1 - frac
            pos["cost"] -= c
            pos["part"], pos["part_ts"] = True, ts
            pos["sold"] = round(want, 2)
            n = sum(1 for g, _ in L["steps"] if gain >= g)
            last = gain >= cfg["tp_pct"] or n >= len(L["steps"])
            reason = (f"{reason} · " + (f"{n}. kademe · " if n and gain < cfg["tp_pct"] else "") + f"%{want - sold:.0f}'i satıldı, "
                      + ("kalanı iz süren stopla tutuluyor" if last else "kalanı sonraki kademeyi bekliyor"))
            M["trades"].append({"ts": ts, "sym": pos["sym"], "mint": m, "side": "SAT", "usd": round(got, 2),
                                "pnl": round(pnl, 2), "pct": round(pnl / c * 100, 1) if c else 0, "reason": reason})
            _note(M, ts, "exit", f"SAT {pos['sym']} {got:.2f} USDT · {'+' if pnl >= 0 else ''}{pnl:.2f} USDT · {reason}")
            M.setdefault("ev", []).append(["sell", m, reason, frac])  # gerçek masa aynı oranı satar
            continue
        if reason:
            M.setdefault("agents", {})["exit"] = {"last": ts, "sym": pos["sym"], "why": reason}
            got = pos["qty"] * price * (1 - slip) * (1 - fee)
            pnl = got - pos["cost"]
            M["cash"] += got
            M["trades"].append({"ts": ts, "sym": pos["sym"], "mint": m, "side": "SAT", "usd": round(got, 2),
                                "pnl": round(pnl, 2), "pct": round(pnl / pos["cost"] * 100, 1), "reason": reason})
            _note(M, ts, "exit", f"SAT {pos['sym']} {got:.2f} USDT · {'+' if pnl >= 0 else ''}{pnl:.2f} USDT · {reason}")
            del M["positions"][m]
            M["seen"][m] = ts  # satıştan hemen sonra aynı tokene yeniden girilmez (15 dk)
            M.setdefault("ev", []).append(["sell", m, reason])  # gerçek masa aynı kararı uygular

    _ghosts(state, M, snap, ts)

    # Elle alım / ekleme istekleri (uygulamadan): verisi geldiyse Bekçi'den geçer, geçerse alınır
    for r in list(M.get("mreq") or []):
        res = (snap.get("man") or {}).get(str(r.get("id")))
        if res is None:
            if ts - (r.get("ts") or 0) > MAN_WAIT:
                M["mreq"].remove(r)
                _MAN_USD.pop(str(r.get("id")), None)
                _note(M, ts, "risk", f"ENGEL {_sym(r.get('q'), '?')[:8]}: elle alım yapılmadı · token verisi alınamadı")
            continue
        M["mreq"].remove(r)
        _manual_apply(state, M, cfg, r, res, pairs, rug, ts)

    # Gözcü + Bekçi + Ölçücü: yeni girişler
    for m in snap["cands"]:
        if m in M["positions"]:
            continue
        if len(M["positions"]) >= cfg["max_pos"]:
            # masa dolu: alım yok, ama deneme sayacı sinyal veren tokenleri yine yazar (sınır ayarı yalnız boş
            # zamanlara bakmasın); kayıt, istatistik ve 15 dk'lık bakış süresi değişmez
            p = pairs.get(m)
            if p and not config.banned("meme", _sym((p.get("baseToken") or {}).get("symbol"), m), m):
                sig = _signal(p, cfg.get("max_m5", 8), float(cfg.get("min_ratio") or 1.2), int(cfg.get("min_buys") or 5),
                              float(cfg.get("max_h1") or 0))
                if sig:
                    try:
                        _golge_add(M, m, p, rug.get(m), cfg, ts, _sym((p.get("baseToken") or {}).get("symbol"), m), sig)
                    except Exception as e:
                        print("Deneme sayacı yazılamadı:", e)
            continue
        if ts - M["seen"].get(m, 0) < 15 * 60000:
            continue  # aynı tokene 15 dk içinde tekrar bakılmaz (karar tekrarlanmasın)
        p = pairs.get(m)
        if not p:
            continue
        sym = _sym((p.get("baseToken") or {}).get("symbol"), m)
        if config.banned("meme", sym, m):
            continue  # kara listede
        M["stats"]["scanned"] += 1
        ag = M.setdefault("agents", {})
        ag["scan"] = {"n": len(snap["cands"]), "last": ts}
        sig = _signal(p, cfg.get("max_m5", 8), float(cfg.get("min_ratio") or 1.2), int(cfg.get("min_buys") or 5),
                      float(cfg.get("max_h1") or 0))
        if not sig:
            continue
        M["seen"][m] = ts
        ag["pump"] = {"last": ts, "sym": sym, "why": sig}
        bad = _risk(m, p, rug.get(m), cfg, ts)
        if bad and bad.startswith("çok yeni"):
            M["seen"][m] = _young_at(p, cfg, ts)  # yaşı dolunca yeniden bakılır (sinyal ve bütün kontroller baştan)
        try:
            _golge_add(M, m, p, rug.get(m), cfg, ts, sym, sig)  # deneme sayacı: yalnız kayıt, alım yok
        except Exception as e:
            print("Deneme sayacı yazılamadı:", e)
        if not bad:
            try:
                from . import port
                st = getattr(step, "_state", None)
                if isinstance(st, dict) and port.hold(st):
                    bad = port.why(st) or "portföy düşüş freni"
            except Exception:
                pass
        # 1.188.2: toplam zarar freni burada YOK. Bu kayıt 100 USDT'lik sanal kasadır; kullanıcının gerçek para sınırıyla
        # (max_loss) karşılaştırılınca sanal zarar 15 USDT'yi geçtiğinde sinyal kalıcı kesiliyordu (alım olmayınca satış da
        # olmaz, toplam hiç düzelmez). Gerçek frenler gerçek masada: meme_gercek max_loss (dead), _edge_bad, _guard.
        akis.note(M, m, ts, bad, FLOW)
        if bad:
            M["stats"]["blocked"] += 1
            ag["guard"] = {"last": ts, "sym": sym, "why": bad}
            _note(M, ts, "risk", f"ENGEL {sym}: {bad}")
            continue
        if M["cash"] * cfg["size_pct"] / 100 < 1:
            M["cash"] = cfg["bank"]  # sanal kasa tükendi: yenilenir. Elde sanal token varken yenilenmiyor, sinyal sessizce kesiliyordu (1.191.1)
        size = M["cash"] * cfg["size_pct"] / 100 if M["cash"] > 0 else 0
        size = min(size, M["cash"])
        if size < 1:
            continue
        price = float(p.get("priceUsd") or 0)
        if price <= 0:
            continue
        eff = price * (1 + slip)
        qty = size * (1 - fee) / eff
        M["cash"] -= size
        M["positions"][m] = {"sym": sym, "ts": ts, "entry": eff, "now": price, "peak": price, "qty": qty, "cost": size,
                             "liq0": (p.get("liquidity") or {}).get("usd") or 0, "why": sig, "url": p.get("url"), "mk": _metrics(p), "safe": _safe(rug.get(m))}
        M["stats"]["entered"] += 1
        ag["size"] = {"last": ts, "sym": sym, "pct": cfg["size_pct"]}
        M["trades"].append({"ts": ts, "sym": sym, "mint": m, "side": "AL", "usd": round(size, 2), "reason": sig})
        _note(M, ts, "buy", f"AL {sym} {size:.2f} USDT · {sig}")
        M.setdefault("ev", []).append(["buy", m, sym, sig])

    try:
        _golge_mark(M, pairs, ts, cfg, snap.get("asked") or ())
    except Exception as e:
        print("Deneme sayacı güncellenemedi:", e)

    # temizlik ve kasa seyri
    M["seen"] = {k: v for k, v in M["seen"].items() if ts - v < 6 * 3600_000}
    M["trades"] = M["trades"][-300:]
    eq = M["cash"] + sum(pp["qty"] * pp["now"] for pp in M["positions"].values())
    if not M["equity"] or ts - M["equity"][-1][0] >= 15 * 60000:
        M["equity"].append([ts, round(eq, 2)])
        M["equity"] = M["equity"][-700:]


def manual_sell(state, mint, reason="elle satıldı"):
    """Uygulamadan 'Sat': deneme masasında satılır, olay gerçek masaya da gider."""
    M = state.get("meme") or {}
    pos = (M.get("positions") or {}).get(mint)
    ts = int(time.time() * 1000)
    if pos:
        got = pos["qty"] * pos["now"]
        pnl = got - pos["cost"]
        M["cash"] += got
        M["trades"].append({"ts": ts, "sym": pos["sym"], "mint": mint, "side": "SAT", "usd": round(got, 2),
                            "pnl": round(pnl, 2), "pct": round(pnl / pos["cost"] * 100, 1), "reason": reason})
        _note(M, ts, "exit", f"SAT {pos['sym']} {got:.2f} USDT · {reason}")
        del M["positions"][mint]
    M.setdefault("ev", []).append(["sell", mint, reason])


def public(state, S=None):
    """Uygulamaya gidecek özet (deneme verisi; gerçek para yok, şifrelenmez)."""
    M = state.get("meme")
    if not M:
        return None
    eq = M["cash"] + sum(p["qty"] * p["now"] for p in M["positions"].values())
    sells = [t for t in M["trades"] if t["side"] == "SAT"]
    wins = [t for t in sells if t["pnl"] > 0]
    cfg = {**DEFAULT, **(S.get("meme") or {})} if isinstance(S, dict) and isinstance(S.get("meme") or {}, dict) else dict(DEFAULT)

    def row(m, p):
        try:  # stop yeri ve satılan kısım: uygulamadaki stop ↔ hedef çubuğu için (kural tek yerde, botta)
            sg, sk = stop_of(cfg, p)
            sold = round(sold_of(cfg, p), 1)
        except Exception:
            sg, sk, sold = None, "sl", 0
        return {"mint": m, **{k: p[k] for k in ("sym", "ts", "entry", "now", "peak", "cost", "why", "url")},
                "value": round(p["qty"] * p["now"], 2), "part": bool(p.get("part")), "be": bool(p.get("be")), "sold": sold,
                "sg": sg, "sk": sk, "mk": p.get("mk") or None, "safe": p.get("safe"), "man": bool(p.get("man"))}
    return {"cash": round(M["cash"], 2), "equity": round(eq, 2), "start": M["start"], "stats": M["stats"],
            "positions": [row(m, p) for m, p in M["positions"].items()],
            "mreq": [{"q": str(r.get("q"))[:44], "ts": r.get("ts")} for r in M.get("mreq") or []],
            "trades": M["trades"][-40:][::-1], "log": M["log"][-40:][::-1], "equity_series": M["equity"][-200:], "fav": config.top_earners(M["trades"]),
            "sells": len(sells), "win_rate": round(len(wins) / len(sells) * 100) if sells else None,
            "updated": M.get("snap"), "err": _SNAP.get("err") or "", "agents": M.get("agents") or {}, "golge": golge_public(M),
            "liq": liq_public(M, S), "yas": age_public(M, S), "kay": src_public(M, S), "flow": akis.public(M, None, state.get("memer"))}
