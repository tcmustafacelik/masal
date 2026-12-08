"""OKX TR hesabındaki para hareketlerini (yatırma, çekme, hesaplar arası aktarma) izler.

Her turda son hareketleri okur; daha önce görülmeyen tamamlanmış bir hareket varsa
bildirim gönderir ve gerçek hesabın kayıtlarına yazar. Sadece okuma yapar.
"""
import time

from . import config
from .live import para

# OKX fonlama hesabı hareket türleri
BILL_TYPES = {"1": "yatirma", "2": "cekme", "13": "iptal", "130": "fonlamaya", "131": "alimsatima"}


def _amt(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _fmt(ccy, amt):
    return f"{para(amt)} TL" if ccy == config.CASH else f"{amt:.8f}".rstrip("0").rstrip(".") + f" {ccy}"


def fetch_events(api):
    """Kaynaklardan gelen hareketleri tek biçime çevirir: (anahtar, tür, ccy, miktar, zaman)."""
    out = []
    floor = {"yatirma": 0, "cekme": 0}  # yatırma/çekme listesi doluysa (20 kayıt) en eskisinin zamanı
    try:
        rows = api._req("GET", "/api/v5/asset/deposit-history?limit=20")
        for r in rows:
            if str(r.get("state")) == "2":
                # 6. alan (otomatik bölüştürme için): ext = zincirden gelen yatırma (işlem kodu var, OKX iç transferi değil).
                # OKX iç transferde "from" (gönderen hesap) ve "fromWdId" (gönderenin çekim kimliği) dolu gelir; biri bile
                # doluysa zincir yatırması sayılmaz.
                out.append((f"dep:{r.get('depId')}", "yatirma", r.get("ccy"), _amt(r.get("amt")), int(r.get("ts") or 0),
                            {"ext": bool(r.get("txId")) and not r.get("from") and not r.get("fromWdId"), "dep": r.get("depId")}))
        if len(rows) >= 20:
            floor["yatirma"] = min(int(r.get("ts") or 0) for r in rows)
    except Exception as e:
        print("Yatırma geçmişi okunamadı:", e)
    try:
        rows = api._req("GET", "/api/v5/asset/withdrawal-history?limit=20")
        for r in rows:
            if str(r.get("state")) == "2":
                out.append((f"wd:{r.get('wdId')}", "cekme", r.get("ccy"), _amt(r.get("amt")), int(r.get("ts") or 0)))
        if len(rows) >= 20:
            floor["cekme"] = min(int(r.get("ts") or 0) for r in rows)
    except Exception as e:
        print("Çekme geçmişi okunamadı:", e)
    try:
        seen_dw = {(e[1], e[2], round(e[3], 6)) for e in out}
        for r in api._req("GET", "/api/v5/asset/bills?limit=30"):
            kind = BILL_TYPES.get(str(r.get("type")))
            if not kind or kind == "iptal":
                continue
            amt = abs(_amt(r.get("balChg")))
            # TL yatırma/çekme gibi diğer kaynakta görünmeyenler buradan yakalanır
            if kind in ("yatirma", "cekme") and (kind, r.get("ccy"), round(amt, 6)) in seen_dw:
                continue
            # Yatırma/çekme listesinin (son 20) gerisinde kalan hesap hareketi: eşi o listeden çıkmış olabilir, yukarıdaki
            # karşılaştırma artık tutmaz. Zamanında bildirilmiştir; yeniden "para yatırıldı" diye bildirilmez.
            if kind in floor and int(r.get("ts") or 0) < floor[kind]:
                continue
            out.append((f"bill:{r.get('billId')}", kind, r.get("ccy"), amt, int(r.get("ts") or 0)))
    except Exception as e:
        print("Hesap hareketleri okunamadı:", e)
    return out


def balances(api):
    """TL bakiyesi: fonlama ve alım-satım hesapları."""
    fund = trade = None
    try:
        rows = api._req("GET", f"/api/v5/asset/balances?ccy={config.CASH}")
        fund = sum(_amt(r.get("bal")) for r in rows)
    except Exception as e:
        print("Fonlama bakiyesi okunamadı:", e)
    try:
        trade = api.available(config.CASH)
    except Exception as e:
        print("Alım-satım bakiyesi okunamadı:", e)
    return fund, trade


MSG = {
    "yatirma": ("Para yatırıldı", "OKX TR hesabına {x} geldi (Fonlama hesabı). Botun kullanması için Alım-satım hesabına aktar.", ["moneybag"]),
    "cekme": ("Para çekildi", "OKX TR hesabından {x} çekildi.", ["outbox_tray"]),
    "alimsatima": ("Alım-satım hesabına aktarıldı", "{x} Alım-satım hesabına geçti; bot artık bu parayı kullanabilir.", ["arrow_right"]),
    "fonlamaya": ("Fonlama hesabına aktarıldı", "{x} Alım-satım hesabından Fonlama hesabına geçti; bot bu parayı kullanamaz.", ["arrow_left"]),
}
SIGN = {"yatirma": "+", "cekme": "−", "alimsatima": "", "fonlamaya": ""}


def fetch():
    """Ağ kısmı (arka planda çalışabilir): hareketler ve TL bakiyeleri. Anahtar yoksa None."""
    import os
    if not os.environ.get("OKX_API_KEY"):
        return None
    from .live import OkxPrivate
    api = OkxPrivate()
    events = sorted(fetch_events(api), key=lambda e: e[4])
    fund, trade = balances(api)
    return events, fund, trade


def scan(state, L, N, note, data=None):
    """Yeni hareketleri bulur, bildirir ve kaydeder. data verilmezse ağdan hemen okunur."""
    data = data if data is not None else fetch()
    if not data:
        return
    events, fund, trade = data
    mem = state.setdefault("money", {"seen": [], "init": False})
    seen = set(mem.get("seen", []))
    now = int(time.time() * 1000)
    fresh = [e for e in events if e[0] not in seen]
    found = False
    for ev in fresh:
        key, kind, ccy, amt, ts = ev[:5]
        # ilk çalıştırmada sadece son 6 saattekiler bildirilir; eskiler sessizce kaydedilir
        if not mem.get("init") and now - ts > 6 * 3600 * 1000:
            continue
        if ccy in ("USDT", "USDC") and abs(amt) < 0.01 or ccy == "TRY" and abs(amt) < 0.5:
            continue  # kuruş artıkları (ör. 0.000001 USDT) bildirilmez
        found = True
        if kind == "yatirma":
            # Onaylanmış yeni yatırma: otomatik bölüştürme (transfer._split_step) bu listeden okur. Kimlik borsanın kaydıdır;
            # aynı yatırma ikinci kez buraya düşse de orada bir kez sayılır.
            meta = ev[5] if len(ev) > 5 and isinstance(ev[5], dict) else {}
            mem["deps"] = (mem.get("deps") or [])[-49:] + [{"key": key, "ccy": ccy, "amt": amt, "ts": ts,
                                                           "ext": bool(meta.get("ext")), "dep": meta.get("dep")}]
        title, body, tags = MSG[kind]
        if kind == "yatirma" and ((state.get("xfer") or {}).get("split") or {}).get("on_ts"):
            # Otomatik bölüştürme açıkken para Spot botuna verilmez: "Alım-satım hesabına aktar" yönlendirmesi yanlış olurdu
            body = "OKX TR hesabına {x} geldi. Otomatik bölüştürme açık: yeni yatırma yarı yarıya Futures ve Global spot masalarına gönderilir."
        x = _fmt(ccy, amt)
        note(L, f"{title}: {SIGN[kind]}{x}")
        N.add("money", f"{title}: {SIGN[kind]}{x}", body.format(x=x), 4, tags)
    # Kaynaklardan biri TL hareketini göstermezse bakiye farkından yakalanır
    prev = mem.get("bal") or {}
    if mem.get("init") and not found:
        for name, cur, label in (("fund", fund, "Fonlama"), ("trade", trade, "Alım-satım")):
            old = prev.get(name)
            if cur is None or old is None or abs(cur - old) < 1:
                continue
            if name == "trade" and L.get("armed"):
                continue  # gerçek modda alım-satım bakiyesi botun işlemleriyle zaten değişir
            d = cur - old
            note(L, f"{label} hesabında TL değişti: {para(old)} → {para(cur)} TL")
            N.add("money", f"{label} hesabı: {'+' if d > 0 else '−'}{para(abs(d))} TL",
                  f"{label} hesabındaki TL {para(old)} → {para(cur)} TL oldu.", 3, ["bank"])
    mem["bal"] = {"fund": fund if fund is not None else prev.get("fund"),
                  "trade": trade if trade is not None else prev.get("trade"), "ts": now}
    # Görülenler: borsanın şu an döndürdüğü kayıtlar her zaman tutulur; artık dönmeyenlerden en son görülen 300'ü.
    # (Eskiden alfabetik sıralanıp son 300'ü alınıyordu: yatırma/çekme kayıtları ~270'i geçince borsanın hâlâ
    # döndürdüğü hesap hareketleri listeden düşüyor, aynı hareketler 30 sn'de bir yeniden bildiriliyordu.)
    cur = list(dict.fromkeys(e[0] for e in events))
    cs = set(cur)
    mem["seen"] = [k for k in mem.get("seen", []) if k not in cs][-300:] + cur
    mem["init"] = True
