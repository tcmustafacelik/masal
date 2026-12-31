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
    return f"{para(amt)} TL" if ccy == config.CASH else f"{amt:.8f}".rstrip("0").rstrip(".").replace(".", ",") + f" {ccy}"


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
                out.append((f"wd:{r.get('wdId')}", "cekme", r.get("ccy"), _amt(r.get("amt")), int(r.get("ts") or 0),
                            {"wd": r.get("wdId"), "cid": r.get("clientId")}))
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


_SON = {"tl": 0.0}  # Fonlama hesabında son okunan TL


def balances(api):
    """TL bakiyesi: fonlama ve alım-satım hesapları."""
    fund = trade = None
    try:
        rows = api._req("GET", f"/api/v5/asset/balances?ccy={config.CASH}")
        if not rows and _SON["tl"] > 1:  # boş yanıt: "para çekildi" denmeden önce bir kez daha sorulur
            time.sleep(0.7)
            rows = api._req("GET", f"/api/v5/asset/balances?ccy={config.CASH}")
        fund = sum(_amt(r.get("bal")) for r in rows)
        _SON["tl"] = fund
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


HAND = "Sen yapmadıysan hemen kontrol et."


def _own_wd(state, wd, cid):
    """Çekim Masal'ın bir aktarım işine mi ait (borsanın çekim kimliği ya da bizim verdiğimiz kimlik)."""
    for j in (state.get("xfer") or {}).get("jobs") or []:
        if wd and str(j.get("wdId") or "") == str(wd) or cid and str(j.get("id") or "")[:32] == str(cid):
            return True
    return False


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
            body = "OKX TR hesabına {x} geldi. Otomatik bölüştürme açık: yeni yatırma Global spot masasına gönderilir (Simya payı açıksa önce o ayrılır)."
        x = _fmt(ccy, amt)
        if kind == "cekme":  # Masal'ın kendi aktarımı değilse (kimlikle bilinir; TL çekimi hep elle) uyarı eklenir
            meta = ev[5] if len(ev) > 5 and isinstance(ev[5], dict) else None
            if (meta and not _own_wd(state, meta.get("wd"), meta.get("cid"))) or (meta is None and ccy == config.CASH):
                body, tags = body + " " + HAND, ["rotating_light"]
        note(L, f"{title}: {SIGN[kind]}{x}")
        N.add("money", f"{title}: {SIGN[kind]}{x}", body.format(x=x), 5 if HAND in body else 4, tags)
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


# --- OKX Global'e doğrudan gelen yatırma (ör. KASA'dan elle gönderim) ---
# Bildirim: masalara, otomatik bölüştürmeye ve deftere dokunmaz. Tek istisna Simya payı (xfer.meme_on): zincirden gelen
# yeni USDT "gdeps" listesine de yazılır, payını transfer._mpay_step ayırır. Botun kendi TR → Global aktarımı
# (işlem kodu bir aktarım işinde kayıtlı) zaten "OKX Global'e ulaştı" diye bildirildiği için atlanır.

def gfetch():
    """Global yatırma geçmişi (arka planda). Global anahtarı yoksa None. [(anahtar, ccy, miktar, zaman, txId)]"""
    from .transfer import Ex
    ex = Ex("https://www.okx.com", "OKXG")
    if not ex.ok:
        return None
    out = []
    for r in ex.req("GET", "/api/v5/asset/deposit-history?limit=20"):
        if str(r.get("state")) == "2":
            # 6. alan (Simya payı için, TR'deki ile aynı ölçü): ext = zincirden gelen yatırma (işlem kodu var; OKX iç
            # transferi değil: iç transferde "from" / "fromWdId" dolu gelir, biri bile doluysa dışarıdan sayılmaz)
            out.append((f"gdep:{r.get('depId')}", r.get("ccy"), _amt(r.get("amt")), int(r.get("ts") or 0), r.get("txId") or "",
                        {"ext": bool(r.get("txId")) and not r.get("from") and not r.get("fromWdId"), "dep": r.get("depId")}))
    return sorted(out, key=lambda e: e[3])


def gscan(state, L, N, note, rows):
    if rows is None:
        return
    mem = state.setdefault("money", {"seen": [], "init": False})
    seen = set(mem.get("gseen") or [])
    first = not mem.get("ginit")
    own = {j.get("txId") for j in (state.get("xfer") or {}).get("jobs", []) if j.get("txId")}
    now = int(time.time() * 1000)
    for row in rows:
        key, ccy, amt, ts, tx = row[:5]
        if key in seen or first and now - ts > 6 * 3600 * 1000:
            continue
        if tx and tx in own or ccy in ("USDT", "USDC") and amt < 0.01:
            continue
        meta = row[5] if len(row) > 5 and isinstance(row[5], dict) else {}
        if ccy == "USDT" and meta.get("ext"):
            # Dışarıdan (zincirden) Global'e gelen yeni USDT: Simya payı (transfer._mpay_step) bu listeden okur. Kimlik
            # borsanın kaydıdır; aynı yatırma ikinci kez buraya düşse de orada bir kez sayılır.
            mem["gdeps"] = (mem.get("gdeps") or [])[-49:] + [{"key": key, "ccy": ccy, "amt": amt, "ts": ts, "ext": True,
                                                             "dep": meta.get("dep")}]
        x = _fmt(ccy, amt)
        note(L, f"OKX Global'e para geldi: +{x}")
        N.add("money", f"OKX Global'e para geldi: +{x}", f"OKX Global fon hesabına {x} yatırıldı.", 4, ["globe_with_meridians"])
    cur = [r[0] for r in rows]
    mem["gseen"] = [k for k in (mem.get("gseen") or []) if k not in set(cur)][-100:] + cur
    mem["ginit"] = True


# --- Elle çıkan para uyarısı (1.192.6): OKX Global çekimleri ve KASA (yalnız okur, para göndermez) ---

def gwfetch():
    """Global çekim geçmişi (arka planda). Global anahtarı yoksa None. [(anahtar, ccy, miktar, zaman, wdId, clientId)]"""
    from .transfer import Ex
    ex = Ex("https://www.okx.com", "OKXG")
    if not ex.ok:
        return None
    return sorted(((f"gwd:{r.get('wdId')}", r.get("ccy"), _amt(r.get("amt")), int(r.get("ts") or 0), r.get("wdId"), r.get("clientId"))
                   for r in ex.req("GET", "/api/v5/asset/withdrawal-history?limit=20")
                   if str(r.get("state")) not in ("-1", "-2", "-3")), key=lambda e: e[3])  # reddedilen / iptal sayılmaz


def gwscan(state, L, N, note, rows):
    """Masal'ın aktarımı olmayan yeni Global çekimi: telefona uyarı. Tamamlanması beklenmez (erken haber verilsin)."""
    if rows is None:
        return
    mem = state.setdefault("money", {"seen": [], "init": False})
    first, seen = "gwseen" not in mem, set(mem.get("gwseen") or [])
    now = int(time.time() * 1000)
    for key, ccy, amt, ts, wd, cid in rows:
        if key in seen or first and now - ts > 6 * 3600 * 1000 or _own_wd(state, wd, cid) or ccy in ("USDT", "USDC") and amt < 0.01:
            continue
        x = _fmt(ccy, amt)
        note(L, f"OKX Global'den para çıktı: −{x}")
        N.add("alerts", f"OKX Global'den para çıktı: −{x}", f"OKX Global'den {x} çekildi; bunu Masal yapmadı. {HAND}", 5, ["rotating_light"])
    cur = [r[0] for r in rows]
    mem["gwseen"] = [k for k in (mem.get("gwseen") or []) if k not in set(cur)][-100:] + cur


KASA_MIN = {"usdt": 0.5, "eth": 0.002}  # bundan küçük azalma (ağ ücreti) bildirilmez


def kscan(state, L, N, note):
    """KASA bakiyesi azaldıysa uyarı. Masal KASA'dan para gönderemez (anahtarı yok): her azalma elledir. Zincir düğümü bazen
    eski bakiye verir: azalma iki ayrı okumada görülmeden bildirilmez."""
    k = (state.get("xfer") or {}).get("kasa")
    if not isinstance(k, dict) or not k.get("ts"):
        return
    mem = state.setdefault("money", {"seen": [], "init": False})
    m = mem.get("kasa")
    if not isinstance(m, dict):
        mem["kasa"] = {"ts": k["ts"], **{c: _amt(k.get(c)) for c in KASA_MIN}, "low": 0}
        return
    if k["ts"] == m.get("ts"):
        return
    m["ts"] = k["ts"]
    down = {c: round(m.get(c, 0) - _amt(k.get(c)), 6) for c in KASA_MIN}
    if any(down[c] >= KASA_MIN[c] for c in KASA_MIN):
        m["low"] = int(m.get("low") or 0) + 1
        if m["low"] < 2:
            return
        x = " ve ".join(_fmt(c.upper(), round(down[c], 2 if c == "usdt" else 6)) for c in KASA_MIN if down[c] >= KASA_MIN[c])
        note(L, f"KASA'dan para çıktı: −{x}")
        N.add("alerts", f"KASA'dan para çıktı: −{x}", f"KASA cüzdanından {x} çıktı; Masal KASA'dan para gönderemez. {HAND}", 5, ["rotating_light"])
    m.update({c: _amt(k.get(c)) for c in KASA_MIN}, low=0)
