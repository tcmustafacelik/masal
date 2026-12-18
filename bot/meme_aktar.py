"""OKX Global ↔ Simya sıcak cüzdanı (Solana) para aktarımı. Tutarlar USDT karşılığıdır; aktarılan varlık SOL'dur.

g2m: Global fon hesabındaki USDT ile SOL alınır, doğrulanmış Simya adresine (Solana ağı) çekilir.
     Global'in işlem hesabındaki USDT (futures teminatı) kullanılmaz.
m2g: Simya cüzdanından Global'in SOL yatırma adresine SOL gönderilir (bot imzalar); varınca SOL satılıp
     USDT fon hesabına konur. Ücretler için Simya'da en az 0.02 SOL hep kalır.
"""
import base64
import hashlib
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


def sol_min_msg(usd, mn, need):
    """1 USDT kuralı borsanın çekim alt sınırının altındaysa: para harcanmadı, sebep düz Türkçe."""
    return (f"OKX Global en az {mn:g} SOL çekiyor (ağ ücretiyle yaklaşık {math.ceil(need)} USDT). "
            f"{float(usd):.2f} USDT gönderilmedi; para Global fon hesabında duruyor")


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


UNSURE_MS = 300_000  # imzalanan işlem ~1-2 dk geçerlidir; 5 dk sonra ağda hâlâ yoksa artık giremez


def _g_sol_chain(g):
    for c in g.req("GET", "/api/v5/asset/currencies?ccy=SOL"):
        if "solana" in c["chain"].lower():
            return c["chain"], float(c.get("fee") or c.get("minFee") or 0), float(c.get("minWd") or 0), bool(c.get("canWd")), bool(c.get("canDep"))
    raise RuntimeError("OKX Global'de SOL Solana ağı bulunamadı")


def _cl(job, tag):
    """İş başına sabit kimlik (emir / hesap içi aktarım): tekrar denemede aynı kimlik kullanılır."""
    return tag + hashlib.md5(job["id"].encode()).hexdigest()[:30]


def _move_once(g, job, tag, ccy, amt, frm, to):
    """Hesaplar arası (fon ↔ işlem) aktarımı iş başına BİR KEZ yapar. Yanıt ağda kaybolursa bir sonraki denemede
    aktarım körlemesine yinelenmez: önce kendi kimliğiyle borsaya sorulur, sonra fon hesabının bakiyesine bakılır
    (aktarım gerçekleştiyse fon bakiyesi tutar kadar değişmiştir). İkinci kez aktarım, futures teminatından para
    kaydırır ve gerçek masada zarar gibi görünürdü."""
    mv = job.setdefault("mv", {})
    rec = mv.get(tag)
    if rec and rec.get("ok"):
        return
    cid = _cl(job, "v" + tag)
    fund = g.funding(ccy, total=True)
    if rec:  # önceki denemenin sonucu bilinmiyor
        delta = (fund - rec["f0"]) * (1 if to == transfer.FUNDING else -1)
        if g.moved(cid) or delta >= amt * 0.9:
            rec["ok"] = True
            return
    mv[tag] = rec = {"f0": fund}
    try:
        g.move(ccy, amt, frm, to, cid)
    except RuntimeError:
        mv.pop(tag, None)  # borsa açıkça reddetti: aktarım olmadı
        raise
    rec["ok"] = True


def _adj_start(usd, since=None):
    """Masanın başlangıç değeri, masa işçisinin kendi turunda düzeltilir (kilit beklenmez, düzeltme kaybolmaz).
    since: paranın gönderildiği an; başlangıç değeri bu andan SONRA kurulduysa para zaten içindedir, eklenmez."""
    G._ADJ.append((float(usd), since))


def run(job, X, C, N, note):
    g = C["g"]
    if not g.ok:
        raise RuntimeError("OKX Global anahtarı tanımlı değil")
    if job["dir"] == "g2m":
        _g2m(g, job, X, N, note)
    else:
        _m2g(g, job, X, N, note)


def _g2m(g, job, X, N, note):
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
        chain, fee, mn, can_wd, _ = _g_sol_chain(g)
        if not can_wd:
            job["msg"] = "OKX Global'de SOL çekimi şu an kapalı; bekleniyor"
            return
        if not job.get("bought"):
            usd = job["amt"]
            need = sol_floor(mn, fee, _px())
            if not (job.get("moved") or job.get("ordId") or job.get("clOrd") or job.get("bought")) and usd < need:
                # SOL almadan önce borsanın en az çekimi: yetmiyorsa hiçbir şey harcanmaz, iş bir kez düşer.
                # Simya payında birikim bu tutara yazılır ve o kadar birikince yeniden denenir (need).
                job["need"] = math.ceil(need)
                raise RuntimeError(sol_min_msg(usd, mn, need))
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
                if not job.get("moved"):
                    from . import gspot
                    # Global spot'a ayrılan para kullanılmaz; elle istek Simya payı birikimine de dokunmaz (pay işi kendi parasını kullanır)
                    free = g.funding("USDT") - gspot.FUNDRES["v"] - (0.0 if job.get("src") == "pay" else transfer.MRES["v"])
                    if free < usd - 0.01:
                        wait_ms = 90_000 if job.get("via") == "masa" else 3 * 3600_000
                        if job.get("wait") and time.time() * 1000 - job["ts"] < wait_ms:
                            who = {"k": "KASA", "tr": "OKX TR", "masa": "Futures ve Global spot"}.get(job.get("via"), "kaynak")
                            job["msg"] = f"{who} boştaki para Fon'a geçince Simya'ya gider ({max(0.0, free):.2f} / {usd:.2f} USDT)"
                            return
                        if job.get("via") == "masa":
                            # Süre doldu: gelen kadar gider, gelmeyen (açık pozisyon, coin) yerinde kalır. SOL henüz alınmadı.
                            usd = math.floor(max(0.0, free) * 100) / 100
                            if usd < 1:
                                raise RuntimeError("Futures ve Global spot'tan Fon'a boş USDT gelmedi; açık pozisyon ya da coin varsa yerinde kaldı")
                            if usd + 0.01 < job["amt"]:
                                note(X, f"Simya'ya Fon'da hazır olan {usd:.2f} USDT gidiyor; kalan {job['amt'] - usd:.2f} USDT masa ya da pozisyonda kaldı")
                            job["amt"] = usd
                            if usd < need:
                                job["need"] = math.ceil(need)
                                raise RuntimeError(sol_min_msg(usd, mn, need))
                        else:
                            raise RuntimeError(f"Global fon hesabında {usd:.2f} USDT yok (futures teminatına dokunulmaz)")
                    _move_once(g, job, "u", "USDT", usd, transfer.FUNDING, transfer.TRADING)
                    job["moved"] = True
                job["clOrd"] = cl = _cl(job, "g")  # iş başına tek emir kimliği
                try:
                    o = g.market("SOL-USDT", "buy", f"{usd:.2f}", quote=True, cl=cl)
                except RuntimeError:
                    # borsa emri açıkça reddetti (alım olmadı): para fona geri. Ağ hatasında geri alınmaz;
                    # emir verilmiş olabilir, bir sonraki kontrolde clOrd ile aranır.
                    job.pop("clOrd", None)
                    try:
                        g.move("USDT", usd, transfer.TRADING, transfer.FUNDING)
                        job.pop("moved", None)
                        (job.get("mv") or {}).pop("u", None)
                    except Exception as e2:
                        print("Aktarım: USDT fona geri alınamadı:", str(e2)[:120])
                    raise
                job["ordId"] = o["ordId"]
                time.sleep(2)
            d = g.req("GET", f"/api/v5/trade/order?instId=SOL-USDT&ordId={job['ordId']}")[0]
            got = float(d.get("accFillSz") or 0) - abs(float(d.get("fee") or 0) if d.get("feeCcy") == "SOL" else 0)
            if got <= 0:
                if str(d.get("state")) in ("canceled", "mmp_canceled"):
                    raise RuntimeError("SOL alınamadı (emir iptal edildi)")
                job["msg"] = "SOL alımı doluyor; bekleniyor"
                return
            _move_once(g, job, "s", "SOL", math.floor(got * 1e6) / 1e6, transfer.TRADING, transfer.FUNDING)
            job["bought"] = round(got, 6)
            time.sleep(1)
        amt = math.floor((min(job["bought"], g.funding("SOL")) - fee) * 1e6) / 1e6
        if amt < mn:
            raise RuntimeError(f"tutar en az çekimin ({mn} SOL) altında")
        body = {"ccy": "SOL", "amt": f"{amt:f}", "dest": "4", "toAddr": addr, "chain": chain,
                "fee": f"{fee:f}".rstrip("0").rstrip("."), "clientId": cid}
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
                raise RuntimeError("SOL gönderimi ağa ulaşmadı; para Simya cüzdanında duruyor")
            job["msg"] = "gönderim yanıtı alınamadı; işlem ağda kontrol ediliyor"
            return
        if st.get("confirmationStatus") not in ("confirmed", "finalized") and not st.get("err"):
            job["msg"] = "ağda; onay bekleniyor"
            return
        if st.get("err"):
            _adj_start(job["amt"])  # işlem ağda reddedildi: SOL cüzdanda
            raise RuntimeError("SOL gönderimi ağa ulaşmadı (işlem reddedildi); para Simya cüzdanında duruyor")
        job.pop("unsure", None)  # işlem ağda: bundan sonra Global'e ulaşması beklenir
        job["msg"] = "ağda; Global'e ulaşması bekleniyor"
        note(X, f"Simya → OKX Global: {job.get('sol', 0):.4f} SOL (~{job['amt']:.2f} USDT) gönderildi")
    elif job["stage"] == "sent":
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
                            o = g.market("SOL-USDT", "sell", f"{math.floor(amt * 1e6) / 1e6:f}", cl=cl)
                            job["sold"] = o["ordId"]
                            time.sleep(2)
                    if not job.get("usd"):
                        od = g.req("GET", f"/api/v5/trade/order?instId=SOL-USDT&ordId={job['sold']}")[0]
                        job["usd"] = float(od.get("accFillSz") or 0) * float(od.get("avgPx") or 0) - abs(float(od.get("fee") or 0))
                    if job["usd"] <= 0:  # satış henüz dolmadı: bir sonraki kontrolde tekrar bakılır
                        job.pop("usd")
                        job["msg"] = "SOL satışı bekleniyor"
                        return
                    usd = job["usd"]
                    _move_once(g, job, "u", "USDT", math.floor(usd * 100) / 100, transfer.TRADING, transfer.FUNDING)
                    job.update(stage="done", msg=f"Global'e ulaştı; {usd:.2f} USDT olarak fon hesabında")
                    try:
                        k_fee = float(g.chain()[1])
                    except Exception:
                        k_fee = 1.0
                    k_amt = math.floor((usd - k_fee) * 100) / 100  # zincir ücreti Global fonundan düşer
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
                return
        if time.time() * 1000 - job["sent_ts"] > 3 * 3600_000:
            raise RuntimeError("3 saattir Global'e ulaşmadı; işlem kodu uygulamadaki aktarım ayrıntısında")
        job["msg"] = "ağda; Global'e ulaşması bekleniyor"
