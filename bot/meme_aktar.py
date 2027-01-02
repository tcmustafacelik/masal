"""OKX Global ↔ Simya sıcak cüzdanı (Solana) para aktarımı. Tutarlar USDT karşılığıdır; aktarılan varlık SOL'dur.

g2m: Global'deki boş USDT ile SOL alınır, doğrulanmış Simya adresine (Solana ağı) çekilir. Önce Fon'daki boş USDT,
     yetmezse İşlem hesabındaki boş USDT kullanılır (1.178.0; açık pozisyon teminatı ve Global spot'un nakdi hariç,
     bkz. transfer.g_trade_free). Simya payı işi (src "pay") yalnız kendi ayrılmış fon parasını kullanır.
m2g: Simya cüzdanından Global'in SOL yatırma adresine SOL gönderilir (bot imzalar); varınca SOL satılıp
     USDT fon hesabına konur. Ücretler için Simya'da en az 0.02 SOL hep kalır.
"""
import base64
import json
import math
import struct
import time
import urllib.request

from . import meme_gercek as G
from . import transfer

SYSTEM = b"\0" * 32


def _px():
    r = urllib.request.Request("https://www.okx.com/api/v5/market/ticker?instId=SOL-USDT", headers={"User-Agent": "masal/1.0"})
    with urllib.request.urlopen(r, timeout=10) as f:
        return float(json.load(f)["data"][0]["last"])


def sol_floor(mn, fee, px):
    """En az SOL çekimi + ağ ücreti, %5 payla, USDT. Bunun altındaki tutarla SOL alınmaz."""
    return (float(mn) + float(fee)) * float(px) * 1.05


def sol_min_msg(usd, mn, need, where="Global fon hesabında"):
    """1 USDT kuralı borsanın çekim alt sınırının altındaysa: para harcanmadı, sebep düz Türkçe."""
    return (f"OKX Global en az {mn:g} SOL çekiyor (ağ ücretiyle yaklaşık {math.ceil(need)} USDT). "
            f"{float(usd):.2f} USDT gönderilmedi; para {where} duruyor")


def _cu16(n):
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out


def _sol_sign(key, to, lamports):
    """SOL gönderim işlemini hazırlar ve imzalar (göndermez). (işlem, işlem kodu) döner: kod gönderimden önce bilinir."""
    me = G._pub(key)
    bh = G.b58d(G._rpc("getLatestBlockhash", [{"commitment": "finalized"}])["value"]["blockhash"])
    msg = (bytes([1, 0, 1]) + _cu16(3) + me + G.b58d(to) + SYSTEM + bh + _cu16(1) +
           bytes([2]) + _cu16(2) + bytes([0, 1]) + _cu16(12) + struct.pack("<IQ", 2, int(lamports)))
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    sig = Ed25519PrivateKey.from_private_bytes(key).sign(msg)
    return base64.b64encode(_cu16(1) + sig + msg).decode(), G.b58e(sig)


def _sent_before(addr, dep, since_ms, used=()):
    """1.183.2: bu iş için daha önce (kayda geçmeden, ör. bot sert kapandı) gönderilmiş SOL var mı? Cüzdanın son
    işlemlerinden `since_ms`'ten sonra Global yatırma adresine giden başarılı SOL aktarımı aranır.
    Dönüş: (işlem kodu, lamport) ya da None. Sorulamazsa hata yükselir (gönderim yapılmaz, sonra yeniden denenir)."""
    sigs = G._rpc("getSignaturesForAddress", [addr, {"limit": 15, "commitment": "confirmed"}]) or []
    for x in sigs:
        if x.get("err") or (x.get("blockTime") or 0) * 1000 < since_ms - 60_000 or x.get("signature") in used:
            continue  # (başka işin kendi gönderimi bu işin sayılmaz)
        tx = G._rpc("getTransaction", [x["signature"], {"encoding": "jsonParsed", "commitment": "confirmed",
                                                         "maxSupportedTransactionVersion": 1}])
        for ins in ((((tx or {}).get("transaction") or {}).get("message") or {}).get("instructions") or []):
            inf = (ins.get("parsed") or {}).get("info") if isinstance(ins.get("parsed"), dict) else None
            if (ins.get("program") == "system" and (ins.get("parsed") or {}).get("type") == "transfer" and inf
                    and inf.get("source") == addr and inf.get("destination") == dep):
                return x["signature"], int(inf.get("lamports") or 0)
    return None


UNSURE_MS = 300_000  # imzalanan işlem ~1-2 dk geçerlidir; 5 dk sonra ağda hâlâ yoksa artık giremez


def _g_sol_chain(g):
    for c in g.req("GET", "/api/v5/asset/currencies?ccy=SOL"):
        if "solana" in c["chain"].lower():
            return c["chain"], float(c.get("fee") or c.get("minFee") or 0), float(c.get("minWd") or 0), bool(c.get("canWd")), bool(c.get("canDep"))
    raise RuntimeError("OKX Global'de SOL Solana ağı bulunamadı")


_cl = transfer.cl_id
_move_once = transfer.move_once  # iş başına tek hesap içi aktarım (yanıt kaybolursa kimlikle sorulur)
MASA_WAIT_MS = 60_000  # "Hepsini Simya'ya": Global spot bütçesi düşünce boş nakdini Fon'a bırakması için beklenir


def _cost(job, order, net=0.0):
    """Aktarımın gerçekleşen ücreti (USDT; borsanın kestiği emir ücreti + ağ ücreti): yalnız ayrıntıda gösterilir, okunamazsa yazılmaz."""
    try:
        px = float(order.get("avgPx") or 0)
        v = abs(float(order.get("fee") or 0)) * (px if order.get("feeCcy") == "SOL" else 1.0) + float(net) * px
        if px > 0 and math.isfinite(v):
            job["fee"] = round(v, 4)
    except Exception:
        pass


def _adj_start(usd, since=None):
    """Masanın başlangıç değeri, masa işçisinin kendi turunda düzeltilir (kilit beklenmez, düzeltme kaybolmaz).
    since: paranın gönderildiği an; başlangıç değeri bu andan SONRA kurulduysa para zaten içindedir, eklenmez."""
    G._ADJ.append((float(usd), since))


def run(job, X, C, N, note, state=None):
    g = C["g"]
    if not g.ok:
        raise RuntimeError("OKX Global anahtarı tanımlı değil")
    if job["dir"] == "g2m":
        _g2m(g, job, X, N, note, state)
    else:
        _m2g(g, job, X, N, note)


def _g2m_plan(g, job, X, mn, need, note):
    """Global → Simya tutarı ve kaynağı (Fon / İşlem). None: bekleniyor (iş mesajı yazıldı). Hata: hiçbir şey harcanmadı."""
    pay = job.get("src") == "pay"
    via = job.get("via") if job.get("wait") else ""
    age = time.time() * 1000 - float(job.get("ts") or 0)
    if via == "masa" and job.get("src") != "bot" and age < MASA_WAIT_MS:
        job["msg"] = "Global spot boştaki nakdini bırakınca Simya'ya gider"
        return None
    if via == "tr":
        # 1.183.2: TR → Global → Simya zincirinde Simya adımı yalnız TR adımı Global'e ulaşınca yürür; TR adımı düştüyse
        # bu adım da düşer (eskiden 3 saat sonra Global'de boşta ne varsa Simya'ya gidiyordu)
        prev = next((j for j in X.get("jobs", []) if j.get("dir") == "tr2g" and j.get("next") == job.get("id")), None)
        if prev is not None and prev.get("stage") == "failed":
            raise RuntimeError("OKX TR → Global adımı yapılamadığı için Simya adımı iptal edildi; Global'deki paraya dokunulmadı")
        if prev is not None and prev.get("stage") != "done":
            job["msg"] = "OKX TR'den Global'e gelmesi bekleniyor"
            return None
    if via == "k" and not job.get("karr"):
        # 1.183.2: KASA'dan Global'e yatırma henüz görülmedi: Global'de duran başka paraya dokunulmaz
        if age < 3 * 3600_000:
            job["msg"] = "KASA'dan Global'e gelmesi bekleniyor"
            return None
        raise RuntimeError("KASA'dan Global'e beklenen para 3 saatte gelmedi; Global'deki başka paraya dokunulmadı. "
                           "Para geldiyse Simya'ya yeniden gönder")
    if via == "k" and float(job["karr"]) < float(job.get("amt") or 0):
        job["amt"] = float(job["karr"])  # gelen kadar gider (zincir ücreti düşülmüş)
    fund = transfer.g_fund_free(g, pay, own=float(job.get("amt") or 0) if via in ("tr", "k") else 0.0)
    trade = 0.0 if (pay or via in ("tr", "k")) else transfer.g_trade_free(g)  # gelecek para beklenirken masaya dokunulmaz
    free0 = fund + trade
    if job.get("src") == "bot" and not pay and via not in ("tr", "k"):
        # Masa nakdi: fondaki ayrılmış pay + işlem hesabındaki masa nakdi. Yüzde buna göre hesaplanır.
        from . import gspot
        fund = fund + max(0.0, float(gspot.FUNDRES.get("v") or 0))
        trade = transfer.g_trade_free_bot(g)
    pct = transfer.pct_of(job)
    if pct and not job.get("pct_ok"):
        job["amt"] = transfer.pct_amt(fund + trade, pct, job.get("cap"))
        job["pct_ok"] = 1
        if job.get("src") == "bot":
            job["gs_wd"] = round(max(0.0, float(job["amt"]) - max(0.0, free0)), 2)
    usd = float(job["amt"])
    if fund + trade < usd - 0.01:
        if pay:
            # Simya payı birikimi fon hesabında yok (kullanıcı elle aktarmış): hiçbir şey harcanmaz; _mpay_step birikimi
            # fondaki gerçek tutara indirir (eski kuyruk temizlenir, boşuna yeniden denenmez)
            job["have"] = math.floor(fund * 100) / 100
            raise RuntimeError(f"Simya payı birikimi ({usd:.2f} USDT) Global fon hesabında yok (fonda {fund:.2f} USDT); "
                               "para elle aktarılmış olabilir, birikim fondakine indirildi")
        if via in ("tr", "k") and fund >= usd * 0.97:
            pass  # gelen para çevirme/ücret payı kadar eksik: gelen kadarı aşağıda gider
        elif via in ("tr", "k") and age < 3 * 3600_000:
            who = {"k": "KASA", "tr": "OKX TR"}[via]
            job["msg"] = f"{who}'den Global'e gelmesi bekleniyor ({fund:.2f} / {usd:.2f} USDT)"
            return None
        elif via in ("tr", "k"):
            # 1.183.2: beklenen para 3 saatte gelmedi (gönderilmedi / önceki adım düştü): Global'deki başka paraya
            # dokunulmaz, iş düşer (eskiden fonda boşta ne varsa Simya'ya gönderiliyordu)
            who = {"k": "KASA", "tr": "OKX TR"}[via]
            raise RuntimeError(f"{who}'den Global'e beklenen para 3 saatte gelmedi; Global'deki başka paraya dokunulmadı. "
                               "Para geldiyse Simya'ya yeniden gönder")
        if via in ("masa", "tr", "k") or pct:  # (tr/k buraya yalnız gelen para istenenin %97'sini bulunca gelir)
            # gelen / boşta olan kadar gider; açık pozisyon teminatı ve coinler yerinde kalır. SOL henüz alınmadı.
            have = math.floor((fund + trade) * 100) / 100
            if have < 1:
                raise RuntimeError("Global'de Simya'ya gidecek boş USDT yok. " + transfer.g_free_msg(fund, trade))
            if have + 0.01 < usd:
                note(X, f"Simya'ya boşta olan {have:.2f} USDT gidiyor; kalan {usd - have:.2f} USDT pozisyon ya da masada kaldı")
            usd = job["amt"] = have
        else:
            raise RuntimeError(transfer.g_free_msg(fund, trade) + f"; {usd:.2f} USDT gönderilemedi")
    if usd < 1:
        raise RuntimeError("tutar 1 USDT'nin altında")
    if usd < need:
        # SOL almadan önce borsanın en az çekimi: yetmiyorsa hiçbir şey harcanmaz, iş bir kez düşer.
        # Simya payında birikim bu tutara yazılır ve o kadar birikince yeniden denenir (need).
        job["need"] = math.ceil(need)
        raise RuntimeError(sol_min_msg(usd, mn, need, "Global fon hesabında" if pay else "OKX Global'de"))
    f = round(min(usd, math.floor(fund * 100) / 100), 2)
    t = round(max(0.0, usd - f), 2)
    job["plan"] = {"f": f, "t": t}
    return usd


BUY_RES = 0.005   # alımda bırakılan pay: OKX piyasa alımında ücret payını da arar; boş paranın son kuruşu kabul edilmez
NEED_OK = 0.97    # pay düşülünce tutar en az çekim eşiğinin (sol_floor: %5 paylı) en çok bu kadar altına inebilir; SOL yine çekilebilir
BUY_WAIT = 6      # normal bakiye okuma sayısı


def _shrink(job, usd, v, X, note):
    """Alım tutarını usd'den v'ye indirir. Alınmayacak kısım İşlem hesabında kalır; Futures'a bildirilen çıkış o kadar geri alınır."""
    d = round(usd - v, 2)
    if d <= 0:
        return usd
    transfer.untake_trade(job, d, X)
    job["amt"] = v
    note(X, f"Simya'ya {v:.2f} USDT gidiyor; {d:.2f} USDT alım payı olarak OKX Global'de kaldı")
    return v


def _buy_reason(info, usd):
    if not info:
        return ""
    reasons = []
    if info["balance"] < usd - 0.02:
        reasons.append("İşlem bakiyesi düşük")
    if info["limit"] is None:
        reasons.append("OKX alım sınırı okunamadı")
    elif info["limit"] < usd - 0.02:
        reasons.append("OKX alım sınırı düşük")
    if info["spot"] > 0:
        reasons.append("Spot rezervi var")
    if info["futures"] > 0:
        reasons.append("vadeli rezervi var")
    return " · ".join(reasons or ["ücret payı veya çekim alt sınırı"]) + ". "


def _fit_buy(g, job, usd, need, X, note):
    """Emirden hemen önce OKX'e alınabilir tutar sorulur; emir hep onun biraz altında verilir. Fon'dan taşınan para henüz
    görünmüyorsa kısa süre beklenir. Fark büyükse (%3'ten çok) emir verilmez: RuntimeError (para geri konur)."""
    # Fon'dan İşlem'e taşınan tutarda geç yansıma payı (nereden geldiği fark etmez). Yalnız bakiye okunur; aktarım ve emir yinelenmez.
    f = float((job.get("plan") or {}).get("f") or 0)
    tr = bool(job.get("moved")) and f > 0
    gap = float(job.get("gap") or 0) if tr else 0.0  # taşımadan önce de var olan masa payı farkı: taşınan paradan kesilmez
    info = {}
    delays = (0,) + (1,) * (BUY_WAIT - 1) + ((2, 3, 5) if tr else ())
    for i, delay in enumerate(delays):
        if delay:
            time.sleep(delay)
        free = transfer.g_buyable(g, detail=info) if tr else transfer.g_buyable(g)
        if gap > 0 and info.get("limit") is not None:
            # masaların İşlem'deki parası taşımadan önceki kadar kalır: en çok taşınan tutar kullanılır
            free = min(f, max(0.0, min(info["balance"], info["limit"]) - info["spot"] - info["futures"] + gap))
        if i >= BUY_WAIT and info.get("limit") is None:
            free = 0.0  # ek gözlemde sınır okunamazsa yeni alım izni üretme
            continue
        if free >= usd - 0.02:
            break
        if i == BUY_WAIT - 1 and tr:
            usable = math.floor((free - max(0.02, free * BUY_RES)) * 100 + 1e-6) / 100
            if usable >= max(usd * 0.97, need * NEED_OK):
                break
    v = min(usd, math.floor((free - max(0.02, free * BUY_RES)) * 100 + 1e-6) / 100)
    if v < usd * 0.97 or v < need * NEED_OK:
        print("Simya alım ön kontrolü geçmedi · " + (_buy_reason(info, usd) or "sebep okunamadı"))  # tutar yazılmaz
        raise RuntimeError(f"Global → Simya: SOL emri verilmedi. İstenen {usd:.2f} USDT, "
                           f"OKX sınırı ve masa rezervleri sonrası kullanılabilir {free:.2f} USDT. "
                           f"{_buy_reason(info, usd)}Global hesap geçmişini kontrol et.")
    return _shrink(job, usd, v, X, note)


def _undo_buy(g, job, usd, X):
    """SOL alınmadı: Futures'a bildirilen çıkış geri alınır, Fon'dan İşlem'e taşınan kısım Fon'a döner."""
    plan = job.get("plan") or {"f": usd, "t": 0.0}
    transfer.untake_trade(job, float(job.get("tpull") or 0), X)  # yalnız kayıt: aşağıdaki aktarım takılsa da geri alınır
    returned = False
    try:
        if job.get("moved") and plan["f"] >= 0.01:
            g.move("USDT", plan["f"], transfer.TRADING, transfer.FUNDING)
            returned = True
        (job.get("mv") or {}).pop("u", None)
        job.pop("moved", None)
    except Exception:
        print("Aktarım: USDT fon dönüşü doğrulanamadı")
        _return_note(X, plan["f"], False)
        return
    if returned:
        _return_note(X, plan["f"], True)


def _return_note(X, amount, accepted):
    """İstek yanıtı kesin bakiye doğrulaması değildir. Kaydın hatası iş akışını etkilemez."""
    try:
        status = "İade isteği kabul edildi" if accepted else "HATA · İade isteği doğrulanamadı"
        transfer._note(X, f"{status} · Global İşlem → Global Fon {amount:.2f} USDT. "
                          "Yeniden göndermeden önce OKX hesap geçmişini kontrol et.")
    except Exception:
        pass


def _buy_sol(g, job, usd, need, X, note):
    """SOL alımı. Borsa "bakiye yetersiz" diye reddederse yalnız BİR kez, %2 azıyla ve AYNI emir kimliğiyle yeniden denenir
    (aynı kimlikle iki emir oluşamaz). RuntimeError: alım kesin olmadı. OSError: sonucu bilinmiyor, kimlikle aranır."""
    cl = job["clOrd"]
    usd = _fit_buy(g, job, usd, need, X, note)
    try:
        return g.market("SOL-USDT", "buy", f"{usd:.2f}", quote=True, cl=cl)
    except RuntimeError as e:
        v = math.floor(usd * 98 + 1e-6) / 100
        if "insufficient" not in str(e).lower() or v < max(1.0, need * NEED_OK):
            raise
    usd = _shrink(job, usd, v, X, note)
    time.sleep(1)
    try:
        return g.market("SOL-USDT", "buy", f"{usd:.2f}", quote=True, cl=cl)
    except RuntimeError:
        try:
            o = g.find_order("SOL-USDT", cl)  # "bu kimlik zaten var" reddi de olabilir: emir borsada mı?
        except RuntimeError as e:
            raise OSError(f"alım emri kontrol edilemedi: {str(e)[:80]}")
        if o:
            return o
        raise


def _g2m(g, job, X, N, note, state=None):
    addr = (G._W.get("R") or {}).get("addr")
    if not addr:
        raise RuntimeError("Simya cüzdanı bağlı değil")
    cid = job["id"][:32]
    if job["stage"] == "new":
        for w in g.req("GET", "/api/v5/asset/withdrawal-history?ccy=SOL"):
            if w.get("clientId") == cid:
                # önceki denemenin yanıtı kaybolmuş ama çekim gitmiş: günlük sınır ve Global tabanı burada işlenir
                job.update(stage="sent", wdId=w.get("wdId"), sent_ts=int(time.time() * 1000), msg="gönderildi; ağda")
                X["day_sum"] = round(X.get("day_sum", 0) + job["amt"], 2)
                X["g_base"] = round(max(0.0, X.get("g_base", 0) - job["amt"]), 2)
                return
        wd_age = time.time() * 1000 - float(job.get("wd_ts") or 0)  # çekim isteğinin yanıtı kaybolduysa: o andan beri geçen süre
        if wd_age < transfer.NET_WAIT * 1000:
            job["msg"] = "çekim isteğinin sonucu borsada aranıyor"
            return
        if job.get("wd_ts0") and time.time() * 1000 - job["wd_ts0"] > 24 * 3600_000:
            raise RuntimeError("SOL çekiminin sonucu 24 saattir öğrenilemedi; yeniden istemeden önce OKX Global'in çekim geçmişine bak")
        chain, fee, mn, can_wd, _ = _g_sol_chain(g)
        if not can_wd:
            job["msg"] = "OKX Global'de SOL çekimi şu an kapalı; bekleniyor"
            return
        if not job.get("bought"):
            need = sol_floor(mn, fee, _px())
            if not (job.get("moved") or job.get("ordId") or job.get("clOrd") or (job.get("plan") and job.get("mv"))):
                # plan bir kez kurulur: Fon → İşlem aktarımının sonucu bilinmiyorsa (ağ hatası) yeniden hesaplanmaz
                if _g2m_plan(g, job, X, mn, need, note) is None:
                    return
            usd = float(job["amt"])
            if not job.get("ordId"):
                cl = job.get("clOrd") or (_cl(job, "g") if job.get("moved") else None)  # kayıt kaybolsa da sabit kimlikle aranır
                if cl:
                    # önceki denemede alım emri gönderildi ama yanıtı alınamadı: önce borsada aranır (ikinci kez SOL alınmaz)
                    try:
                        o = g.find_order("SOL-USDT", cl)
                    except RuntimeError as e:
                        job["msg"] = f"alım emri kontrol edilemedi; tekrar denenecek: {str(e)[:80]}"
                        return
                    if o:
                        job["ordId"] = o["ordId"]
            if not job.get("ordId"):
                plan = job.get("plan") or {"f": usd, "t": 0.0}  # eski kayıt: hepsi Fon'dan
                if not job.get("moved"):
                    if plan["f"] >= 0.01:
                        if not (job.get("mv") or {}).get("u"):  # taşıma henüz denenmedi: masa payı farkı şimdi okunur
                            job["gap"] = round(transfer.g_gap(g), 4)
                            if job["gap"] > 0:
                                print("Simya: masa payları OKX'in izin verdiğinden fazla görünüyor; taşınan paradan kesilmeyecek")
                        _move_once(g, job, "u", "USDT", plan["f"], transfer.FUNDING, transfer.TRADING)
                    if plan["t"] >= 0.01 and not job.get("tpull"):
                        # İşlem hesabındaki boş USDT yerinde kullanılır (taşınmaz); Futures masasına önceden bildirilir
                        transfer.take_trade(job, plan["t"], X, state)
                    job["moved"] = True
                job["clOrd"] = cl = _cl(job, "g")  # iş başına tek emir kimliği
                try:
                    o = _buy_sol(g, job, usd, need, X, note)
                except RuntimeError:
                    # borsa emri açıkça reddetti (alım olmadı): Fon'dan gelen kısım fona geri, İşlem'deki kısım zaten yerinde.
                    # Ağ hatasında geri alınmaz; emir verilmiş olabilir, bir sonraki kontrolde clOrd ile aranır.
                    job.pop("clOrd", None)
                    _undo_buy(g, job, usd, X)
                    raise
                job["ordId"] = o["ordId"]
                time.sleep(2)
            d = g.req("GET", f"/api/v5/trade/order?instId=SOL-USDT&ordId={job['ordId']}")[0]
            got = float(d.get("accFillSz") or 0) - abs(float(d.get("fee") or 0) if d.get("feeCcy") == "SOL" else 0)
            if got <= 0:
                if str(d.get("state")) in ("canceled", "mmp_canceled"):
                    # 1.183.2: alım olmadı: Fon'dan İşlem'e taşınan kısım fona geri, Futures'a bildirilen çıkış geri alınır
                    _undo_buy(g, job, usd, X)
                    raise RuntimeError("SOL alınamadı (emir iptal edildi)")
                job["msg"] = "SOL alımı doluyor; bekleniyor"
                return
            _move_once(g, job, "s", "SOL", math.floor(got * 1e6) / 1e6, transfer.TRADING, transfer.FUNDING)
            job["bought"] = round(got, 6)
            _cost(job, d, fee)
            time.sleep(1)
        sol_f = g.funding("SOL")
        if sol_f <= 0 and time.time() - job.setdefault("sol_ts", time.time()) < 600 and wd_age >= 24 * 3600_000:
            job["msg"] = "alınan SOL fon hesabında henüz görünmüyor; bekleniyor"  # tek boş yanıtla iş düşmesin (SOL alındı)
            return
        amt = math.floor((min(job["bought"], sol_f) - fee) * 1e6) / 1e6
        if amt < mn and wd_age < 24 * 3600_000:
            job["msg"] = "çekim isteğinin sonucu borsada aranıyor"  # SOL fondan çıkmış görünüyor: gitmiş olabilir, "başarısız" denmez
            return
        if amt < mn:
            raise RuntimeError(f"tutar en az çekimin ({mn} SOL) altında")
        body = {"ccy": "SOL", "amt": f"{amt:f}", "dest": "4", "toAddr": addr, "chain": chain,
                "fee": f"{fee:f}".rstrip("0").rstrip("."), "clientId": cid}
        try:
            try:
                r = g.req("POST", "/api/v5/asset/withdrawal", body)[0]
            except RuntimeError as e:
                if "58207" in str(e):
                    # SOL zaten alındı: iş düşürülmez (yeniden istekte ikinci kez SOL alınmasın); adres eklenince aynı
                    # kimlikle çekim yeniden denenir
                    if time.time() * 1000 - job["ts"] < 24 * 3600_000:
                        job["msg"] = ("Simya adresi OKX Global adres defterinde yok; ekleyince gönderilecek "
                                      f"(alınan {job['bought']:g} SOL Global fon hesabında bekliyor)")
                        return
                    raise RuntimeError(f"Simya adresi adres defterinde doğrulanmadı; {job['bought']:g} SOL Global fon hesabında kaldı")
                body["rcvrInfo"] = {"walletType": "private"}
                r = g.req("POST", "/api/v5/asset/withdrawal", body)[0]
        except Exception as e:
            if transfer._net_err(e):
                job.setdefault("wd_ts0", int(time.time() * 1000))
                job["wd_ts"] = int(time.time() * 1000)  # istek borsaya ulaşmış olabilir: önce çekim geçmişi beklenir
            raise
        job.update(stage="sent", wdId=r.get("wdId"), sol=amt, sent_ts=int(time.time() * 1000), msg=f"{amt:g} SOL gönderildi; ağda")
        X["day_sum"] = round(X.get("day_sum", 0) + job["amt"], 2)
        X["g_base"] = round(max(0.0, X.get("g_base", 0) - job["amt"]), 2)  # Global'den çıkan para Global'in zararı sayılmasın
        note(X, f"OKX Global → Simya: {amt:g} SOL (~{job['amt']:.2f} USDT) gönderildi")
    else:
        for w in g.req("GET", "/api/v5/asset/withdrawal-history?ccy=SOL"):
            if w.get("clientId") == cid:
                st = str(w.get("state"))
                if st == "2":
                    job.update(stage="done", msg="Simya cüzdanına ulaştı")
                    _adj_start(job["amt"], job.get("sent_ts"))  # yatırılan para masanın kârı sayılmasın
                    note(X, f"Simya'ya ulaştı: {job.get('sol', '')} SOL")
                    N.add("money", "Simya cüzdanına SOL ulaştı", f"~{job['amt']:.2f} USDT değerinde SOL", 3, ["x"])
                elif st in ("-1", "-2", "-3"):
                    raise RuntimeError(f"OKX çekimi reddetti/iptal etti (durum {st})")
                else:
                    job["msg"] = "ağda; onay bekleniyor"
                return
        if time.time() * 1000 - (job.get("sent_ts") or job["ts"]) > 24 * 3600_000:
            raise RuntimeError("Simya'ya ulaşmadı: 24 saattir çekim kaydı bulunamadı; OKX Global çekim geçmişini kontrol et")


def _m2g(g, job, X, N, note):
    W = G._W
    key, addr = W.get("key"), (W.get("R") or {}).get("addr")
    if not key or not addr:
        raise RuntimeError("Simya cüzdanı bağlı değil")
    if job["stage"] == "new":
        px = _px()
        if job.get("all") or job.get("solall"):
            # "solall" (Yalnız SOL): tokenlere dokunulmaz, boştaki SOL'un hepsi gönderilir (ücret payı RESERVE kalır)
            # "all" (Hepsi): önce masa işçisi tokenleri satar, kayıt dışı tokenleri (USDC/USDT dahil) SOL'a çevirir
            # (meme_gercek._sweep). Bitince eldeki SOL gönderilir; 15 dk içinde bitmezse eldeki SOL yine gönderilir.
            if job.get("all") and not job.get("sweep_ts"):
                job["sweep_ts"] = time.time()
                G.request_sweep()
                job["msg"] = "Simya'daki tokenler SOL'a çevriliyor"
                return
            if job.get("all") and (W.get("sweep_done") or 0) < job["sweep_ts"] and time.time() - job["sweep_ts"] < 15 * 60:
                job["msg"] = "Simya'daki tokenler SOL'a çevriliyor; bekleniyor"
                return
            clean = job.get("all") and (W.get("sweep_done") or 0) >= job["sweep_ts"] and not W.get("sweep_left")
            free = G._sol(addr) - (0.002 if clean else G.RESERVE)  # tokenler bittiyse yalnız ağ ücreti payı; token kaldıysa (ya da Yalnız SOL) satış ücreti payı kalır
            pct = transfer.pct_of(job)
            if pct and pct < 100 and job.get("solall"):
                free = free * pct / 100.0  # %25 / %50: boştaki SOL'un o kadarı (ücret payı yine kalır)
            if free * px < 1:
                raise RuntimeError(f"Simya'da gönderilecek SOL kalmadı ({max(0, free):.4f} SOL)")
            cap = job.get("cap")
            if cap is not None and free * px > cap:
                # cüzdandaki SOL günlük aktarım sınırından kalan paydan fazla: yalnız kalan pay kadar gönderilir
                if cap < 1:
                    job["msg"] = "günlük aktarım sınırı dolu; yarın gönderilecek"
                    return
                free = cap / px
                note(X, f"Simya → OKX Global: günlük sınır nedeniyle yalnız {cap:.2f} USDT gönderiliyor; kalanı için yarın yeniden iste")
            job["amt"] = math.floor(free * px * 100) / 100
            sol = free
        else:
            sol = job["amt"] / px
            free = G._sol(addr) - G.RESERVE
        if sol > free:
            raise RuntimeError(f"Simya'da boşta {max(0, free):.4f} SOL var (~{max(0, free) * px:.2f} USDT); daha fazlası gönderilemez")
        chain, _, _, _, can_dep = _g_sol_chain(g)
        if not can_dep:
            job["msg"] = "OKX Global'de SOL yatırma şu an kapalı; bekleniyor"
            return
        dep = next((x["addr"] for x in g.req("GET", "/api/v5/asset/deposit-address?ccy=SOL") if "solana" in x["chain"].lower()), None)
        if not dep:
            raise RuntimeError("Global SOL yatırma adresi alınamadı")
        prev = _sent_before(addr, dep, float(job.get("ts") or 0),
                            {j.get("txId") for j in X.get("jobs", []) if j is not job and j.get("txId")})  # sert kapanmadan kalan gönderim iki kez gitmesin
        if prev:
            psig, plam = prev
            job["amt"] = round(plam / 1e9 * px, 2)
            _adj_start(-job["amt"])
            job.update(stage="sent", txId=psig, sol=round(plam / 1e9, 6), sent_ts=int(time.time() * 1000), unsure=True,
                       msg="önceki gönderim ağda bulundu; ikinci kez gönderilmedi")
            X["day_sum"] = round(X.get("day_sum", 0) + job["amt"], 2)
            note(X, "Simya → OKX Global: bu iş için önceki gönderim ağda bulundu; ikinci kez gönderilmedi")
            return
        tx, sig = _sol_sign(key, dep, round(sol * 1e9))  # burada hata olursa hiçbir şey gönderilmemiştir
        _adj_start(-job["amt"])  # çıkan para masanın zararı sayılmasın (göndermeden önce: arada eşitleme zarar sanmasın)
        # İşlem kodu gönderimden ÖNCE kayda geçer: yanıt gelmese de (zaman aşımı) işlem ağa çıkmış olabilir.
        # O durumda taban geri eklenmez, iş "başarısız" sayılmaz; sonuç ağdan işlem koduyla öğrenilir.
        job.update(stage="sent", txId=sig, sol=round(sol, 6), sent_ts=int(time.time() * 1000), unsure=True,
                   msg=f"{sol:.4f} SOL gönderiliyor")
        X["day_sum"] = round(X.get("day_sum", 0) + job["amt"], 2)
        try:
            G._rpc("sendTransaction", [tx, {"encoding": "base64", "preflightCommitment": "confirmed"}])
            job.pop("unsure", None)
            job["msg"] = f"{sol:.4f} SOL gönderildi; ağda"
            note(X, f"Simya → OKX Global: {sol:.4f} SOL (~{job['amt']:.2f} USDT) gönderildi")
        except Exception as e:
            job["msg"] = "gönderim yanıtı alınamadı; işlem ağda kontrol ediliyor"
            note(X, f"Simya → OKX Global: {sol:.4f} SOL gönderim yanıtı alınamadı ({str(e)[:80]}); ağda kontrol edilecek")
    elif job["stage"] == "sent" and job.get("unsure"):
        st = (G._rpc("getSignatureStatuses", [[job["txId"]], {"searchTransactionHistory": True}]).get("value") or [None])[0]
        if st is None:
            if time.time() * 1000 - job["sent_ts"] > UNSURE_MS:
                _adj_start(job["amt"])  # işlem ağa hiç girmedi: SOL cüzdanda, taban geri alınır
                X["day_sum"] = round(max(0.0, X.get("day_sum", 0) - job["amt"]), 2)  # günlük sınır da geri (1.183.2)
                raise RuntimeError("SOL gönderimi ağa ulaşmadı; para Simya cüzdanında duruyor")
            job["msg"] = "gönderim yanıtı alınamadı; işlem ağda kontrol ediliyor"
            return
        if st.get("confirmationStatus") not in ("confirmed", "finalized") and not st.get("err"):
            job["msg"] = "ağda; onay bekleniyor"
            return
        if st.get("err"):
            _adj_start(job["amt"])  # işlem ağda reddedildi: SOL cüzdanda
            X["day_sum"] = round(max(0.0, X.get("day_sum", 0) - job["amt"]), 2)  # günlük sınır da geri (1.183.2)
            raise RuntimeError("SOL gönderimi ağa ulaşmadı (işlem reddedildi); para Simya cüzdanında duruyor")
        job.pop("unsure", None)  # işlem ağda: bundan sonra Global'e ulaşması beklenir
        job["msg"] = "ağda; Global'e ulaşması bekleniyor"
        note(X, f"Simya → OKX Global: {job.get('sol', 0):.4f} SOL (~{job['amt']:.2f} USDT) gönderildi")
    elif job["stage"] == "sent":
        listed = False
        for d in g.req("GET", "/api/v5/asset/deposit-history?ccy=SOL"):
            if d.get("txId") == job["txId"]:
                if str(d.get("state")) in ("1", "2"):  # 1: hesaba geçti (işlemde kullanılabilir), 2: tamam
                    amt = float(d.get("amt") or 0)
                    if not job.get("sold"):
                        cl = job.get("sellCl")
                        if cl:
                            # önceki denemede satış emri gönderildi ama yanıtı alınamadı: önce aynı kimlikle borsada
                            # aranır (SOL ikinci kez satılmaz, satılmış emir kayıtsız kalmaz)
                            try:
                                o = g.find_order("SOL-USDT", cl)
                            except RuntimeError as e:
                                job["msg"] = f"satış emri kontrol edilemedi; tekrar denenecek: {str(e)[:80]}"
                                return
                            if o:
                                job["sold"] = o["ordId"]
                        if not job.get("sold"):
                            if not job.get("in_trading"):
                                _move_once(g, job, "s", "SOL", amt, transfer.FUNDING, transfer.TRADING)
                                job["in_trading"] = True
                            job["sellCl"] = cl = _cl(job, "s")  # iş başına tek satış emri kimliği
                            transfer.PASS["v"] = time.time() + 30  # satışın USDT'si İşlem hesabından geçerken Futures onu kendi parası sanmasın
                            o = g.market("SOL-USDT", "sell", f"{math.floor(amt * 1e6) / 1e6:f}", cl=cl)
                            job["sold"] = o["ordId"]
                            time.sleep(2)
                    if not job.get("usd"):
                        od = g.req("GET", f"/api/v5/trade/order?instId=SOL-USDT&ordId={job['sold']}")[0]
                        job["usd"] = float(od.get("accFillSz") or 0) * float(od.get("avgPx") or 0) - abs(float(od.get("fee") or 0))
                        _cost(job, od)
                    if job["usd"] <= 0:  # satış henüz dolmadı: bir sonraki kontrolde tekrar bakılır
                        job.pop("usd")
                        job["msg"] = "SOL satışı bekleniyor"
                        return
                    usd = job["usd"]
                    if time.time() - job.setdefault("pass_ts", time.time()) < 1800:  # taşıma bitene kadar; takılı iş 30 dk sonra Futures bakiyesini yine okutur
                        transfer.PASS["v"] = time.time() + 30
                    _move_once(g, job, "u", "USDT", math.floor(usd * 100) / 100, transfer.TRADING, transfer.FUNDING)
                    transfer.PASS["v"] = time.time() + 3  # az önce okunmuş ara bakiye de kullanılmasın
                    job.update(stage="done", msg=f"Global'e ulaştı; {usd:.2f} USDT olarak fon hesabında")
                    # 1.233.0: Fon'a kuruşu atılmış tutar geçti; KASA'ya gidecek tutar + ağ ücreti ona sığmalı (yoksa iş "Bekleniyor"da takılıyordu)
                    k_amt = math.floor((math.floor(usd * 100) / 100 - transfer.kasa_fee(g)) * 100 + 1e-6) / 100
                    if job.get("then") == "k" and k_amt >= 1:  # Global'den KASA'ya devam (kâr süpürme ya da elle Simya → KASA)
                        X["jobs"].append({"id": job["id"] + "k", "dir": "g2k", "amt": k_amt, "src": "kar", "link": True,
                                          "ts": int(time.time() * 1000), "stage": "new", "msg": "Simya kârı KASA'ya" if job.get("src") == "kar" and not job.get("all") else "Simya'dan gelen para KASA'ya"})
                    tr_amt = math.floor(usd * 100) / 100  # Global → TR iç transfer ücretsiz
                    if job.get("then") == "tr" and tr_amt >= 1:
                        X["jobs"].append({"id": job["id"] + "t", "dir": "g2tr", "amt": tr_amt, "src": "bos", "link": True,
                                          "ts": int(time.time() * 1000), "stage": "new", "msg": "Simya'dan gelen para OKX TR'ye"})
                    X["g_base"] = round(X.get("g_base", 0) + usd, 2)
                    note(X, f"Global'e ulaştı: {usd:.2f} USDT")
                    N.add("money", "Simya'dan Global'e ulaştı", f"{usd:.2f} USDT", 3, ["x"])
                if str(d.get("state")) in ("1", "2"):
                    return
                job["lock_ts"] = int(time.time() * 1000)
                listed = True  # borsa parayı gördü ama henüz açmadı (onay ya da gönderici bilgisi bekliyor)
                break
        age = time.time() * 1000 - job["sent_ts"]
        lk = bool(job.get("sol")) and transfer.locked(g, job, job["sol"], ccy="SOL")
        if lk or listed:  # para borsada: iş düşürülmez (açılınca SOL satılıp aktarım tamamlanır)
            if age > 72 * 3600_000:
                raise RuntimeError("SOL OKX Global'e vardı ama 72 saattir açılmadı, fon hesabına ulaşmadı; açılınca Global fon hesabında SOL olarak kalır, elle USDT'ye çevir")
            if lk:
                transfer.ask_sender(job, N, "OKX Global", f"{float(job['sol']):.4f} SOL", "kendi cüzdanını")
            else:
                job["msg"] = "OKX Global'e vardı; borsanın onayı bekleniyor"
            return
        if time.time() * 1000 - max(job["sent_ts"], job.get("lock_ts") or 0) > 3 * 3600_000:
            raise RuntimeError("3 saattir Global'e ulaşmadı; işlem kodu uygulamadaki aktarım ayrıntısında")
        job["msg"] = "ağda; Global'e ulaşması bekleniyor"
