"""Para aktarımı (alıcı adı ve adresi OKX_ALICI / OKX_ALICI_ADRES gizli ayarlarından): OKX TR ↔ OKX Global ↔ KASA (soğuk cüzdan), USDT, Arbitrum One ağı.

Güvenlik:
  * Para yalnızca kendi hesaplarına gidebilir: KASA adresi yalnız GitHub gizli ayarından (MASAL_KASA) okunur, kodda ve
    depoda yoktur (uygulamadan ya da ayardan değiştirilemez; gizli ayar yoksa / bozuksa KASA'ya gönderim yapılmaz);
    borsalar arası gönderim OKX iç transferidir, alıcı hesap numarası (UID) her gönderimde karşı hesabın kendi
    anahtarıyla okunur, okunamazsa ya da gönderenle aynıysa gönderim yapılmaz.
  * Günlük toplam gönderim sınırı vardır (ayarlardan, varsayılan 10.000 USDT).
  * Soğuk cüzdanın anahtarı sistemde yoktur; bot oraya sadece gönderebilir, oradan bir şey çekemez.
Akış (uygulamadaki istekler `xfer_req` listesinde gelir; her biri bir kez işlenir):
  tr2g   TR → Global  : TR'deki boş TL/USDT (ya da bottan, bütçe uygulamada düşürülür) USDT'ye çevrilip gönderilir
  g2tr   Global → TR  : gelince USDT TL'ye çevrilip TR'de "Nakit"e (fon hesabı) konur; bankaya çekim kullanıcıdadır
  tr2k   TR → KASA     g2k   Global → KASA
Kâr süpürme: Global'deki değer, Global'e giren net paranın üstüne çıkınca, belirlenen aralıkla kârın bir kısmı KASA'ya gider.
Otomatik bölüştürme (xfer.auto_split):
  "split"  OKX TR'ye dışarıdan gelen yeni yatırma aynı tr2g yoluyla Global'e gider; ulaşınca yarısı Futures, yarısı
           Global spot masasının bütçesine eklenir (bkz. _split_step). Global spot gerçek masası kapalıysa tamamı Futures'a.
  "simya"  aynı yol; ulaşan tutarın tamamı tek g2m işiyle Simya'ya gider (Futures ve Global spot pay almaz).
  "off"    yeni yatırma OKX TR'de kalır.
Simya payı (xfer.meme_on + xfer.meme_pct): "split"te dışarıdan gelen her yeni yatırmanın yüzdesi Global fon hesabında
  biriktirilir, MPAY_MIN'i (5 USDT) ya da borsanın en az SOL çekimini geçince tek g2m işiyle SOL olarak Simya'ya gider.
"""
import base64
import copy
import hashlib
import hmac
import json
import math
import os
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta

from . import cevir
from .config import usdt

def _addr(name):
    """Cüzdan adresleri yalnız GitHub gizli ayarından okunur (depo herkese açık; adres kodda yok).
    Ayardan ya da uygulamadan değiştirilemez. Gizli ayar yoksa ya da bozuksa boş kalır: KASA'ya gönderim yapılmaz."""
    v = (os.environ.get(name) or "").strip()
    return v if re.fullmatch(r"0x[0-9a-fA-F]{40}", v) else ""


KASA = _addr("MASAL_KASA")      # Trust Wallet "KASA" (Arbitrum)
G_DEP = _addr("MASAL_G_DEP")    # OKX Global USDT yatırma adresi (Arbitrum One)
TR_DEP = _addr("MASAL_TR_DEP")  # OKX TR USDT yatırma adresi (Arbitrum One)
ADDR_SRC = "gizli" if KASA and G_DEP and TR_DEP else "eksik"
ROUTES = {  # yön: (kaynak, hedef adres, hedef borsa ya da None)
    "tr2g": ("tr", G_DEP, "g"), "g2tr": ("g", TR_DEP, "tr"), "tr2k": ("tr", KASA, None), "g2k": ("g", KASA, None)}
NAMES = {"tr": "OKX TR", "g": "OKX Global", None: "KASA", "m": "Simya"}
# Simya cüzdanı (Solana) ile Global arası: kullanıcının elle isteğiyle ya da Simya payıyla (_mpay_step; src "pay").
# Otomatik bölüştürmenin masa payları ve kâr süpürme bu yöne para göndermez. SOL ile yapılır, ayrıntı meme_aktar.py
MEME_DIRS = {"g2m": ("g", "m"), "m2g": ("m", "g")}
FUNDING, TRADING = "6", "18"
JOB_TICK = 5  # sn: süren aktarım işlerine bakma aralığı
NET_WAIT = 120  # sn: gönderimde bağlantı hatasından sonra borsaya yeniden sormadan önce beklenir (çift gönderim olmasın)
HARD_DAILY_MAX = 10000  # USDT: güvenlik tavanı — ayardan daha yükseği girilse de günlük aktarım bunu aşamaz
# Borsanın geçici "meşgul" cevapları: istek işlenmeden reddedilir, yeniden denemek güvenlidir
BUSY = {"50011", "50013", "50001", "50061"}
UNKNOWN = {"50004", "50026"}  # borsanın "zaman aşımı / sistem hatası" kodları: istek işlenmiş olabilir, ret değildir
DEFAULT = {"daily_max": 10000, "sweep_on": True, "sweep_pct": 50, "sweep_days": 7, "sweep_min": 10, "use_bot": False, "wd_on": False,
           "auto_split": "split"}
SPLIT_MIN = 10.0   # USDT: bundan küçük yatırma bekletilir, biriktikçe birlikte gider
SPLIT_TRIES = 3    # başarısız bölüştürme aktarımı en çok bu kadar denenir (aynı kimlikle; para olduğu yerde kalır)
SIM_MIN = 1.0      # USDT: "simya" bölüştürmesinde bundan küçük yatırma OKX TR'de bekler (Global'e gelince birikime yazılır)
MPAY_MIN = 5.0     # USDT: Simya birikimi buna ulaşınca tek g2m işi açılır (1.234.0: 1 → 5, Mustafa'nın kararı: sabit ağ ücretinin payı
#                    %1,5'ten %0,4'e iner). Elle gönderimi bekletmez. Borsanın en az SOL çekimi daha yüksekse
#                    o tutar kayda yazılır (mpay.min) ve birikim ona ulaşmadan SOL alınmaz (meme_aktar._g2m).
MPAY_MAX_PCT = 50  # Simya payı yüzdesinin tavanı (ayarda daha büyüğü girilse de)
MPAY_RETRY = 3600  # sn: gönderilemeyen pay bu kadar sonra yeniden denenir; art arda başarısızlıkta ikiye katlanır
MPAY_RETRY_MAX = 86400  # sn: bekleme en çok bu kadar uzar (günde bir deneme)
MRES = {"v": 0.0}  # Global fon hesabında Simya payı için ayrılan USDT (birikim + henüz SOL'a çevrilmemiş pay işi):
#                    Futures bütçe eşitlemesi ve elle aktarımlar bu paraya dokunmaz (gspot.FUNDRES ile aynı mantık)
REQ_SRC = ("bos", "bot", "fut")  # uygulamadan gelen isteğin kaynağı: boştaki para · masaların parası da · futures bütçesinden
SPLIT_SHORT_S = 600  # sn: bekleyen yatırma OKX TR'deki boş paradan bu kadar süre fazla kalırsa para başka yere gitmiştir (bkz. _split_true_up)
_UNSURE = ("bağlantı hatası", "gönderim kontrolü")  # iş "new" ama istek borsaya ulaşmış olabilir (bkz. _run_jobs)


# Uç başına istek aralığı (sn): OKX sınırlarının biraz altında. Bot, Global spot, futures, aktarım ve bakiye
# okuması aynı anahtarla aynı anda istek atar; hepsi bu sıradan geçer, borsa "çok fazla istek" demez.
_GAP = {"/api/v5/asset/asset-valuation": 2.1, "/api/v5/asset/balances": 0.2, "/api/v5/account/balance": 0.22,
        "/api/v5/asset/transfer": 1.05, "/api/v5/asset/withdrawal": 0.2, "/api/v5/asset/withdrawal-history": 0.2,
        "/api/v5/asset/deposit-history": 0.2, "/api/v5/trade/order": 0.04, "/api/v5/account/positions": 0.22,
        "/api/v5/asset/convert/estimate-quote": 0.1, "/api/v5/asset/convert/trade": 0.1}
_RL = {"lock": threading.Lock(), "next": {}}


def _pace(base, path):
    """Aynı uca arka arkaya istek gerekiyorsa sıradaki zamana kadar bekler (iş parçacıkları arasında ortak)."""
    k = (base, path.split("?")[0])
    gap = _GAP.get(k[1], 0.1)
    with _RL["lock"]:
        now = time.time()
        at = max(now, _RL["next"].get(k, 0.0))
        _RL["next"][k] = at + gap
    if at > now:
        time.sleep(at - now)


_FON = {}  # (borsa, para birimi) -> Fon hesabında son okunan bakiye (Ex.funding: boş yanıt doğrulansın diye)
FON_SEEN = {}  # OKX Global Fon hesabı: para birimi -> (soru anı, bakiye)
PASS = {"v": 0.0}  # bu ana kadar İşlem hesabından başkasının parası geçiyor (Simya'nın SOL satışı): Futures bakiyesini okumaz


class Ex:
    def __init__(self, base, pre):
        self.base = base
        self.key, self.sec, self.pas = (os.environ.get(pre + s, "") for s in ("_API_KEY", "_API_SECRET", "_API_PASSPHRASE"))

    @property
    def ok(self):
        return bool(self.key and self.sec and self.pas)

    def req(self, method, path, body=None, _try=0):
        _pace(self.base, path)
        now = datetime.now(timezone.utc)
        ts = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
        payload = json.dumps(body, separators=(",", ":")) if body else ""
        sign = base64.b64encode(hmac.new(self.sec.encode(), (ts + method + path + payload).encode(), hashlib.sha256).digest()).decode()
        r = urllib.request.Request(self.base + path, data=payload.encode() if body else None, method=method, headers={
            "OK-ACCESS-KEY": self.key, "OK-ACCESS-SIGN": sign, "OK-ACCESS-TIMESTAMP": ts, "OK-ACCESS-PASSPHRASE": self.pas,
            "Content-Type": "application/json", "User-Agent": "masal/1.0"})
        st = 200
        try:
            with urllib.request.urlopen(r, timeout=15) as f:
                raw = f.read()
        except urllib.error.HTTPError as e:
            st, raw = e.code, e.read()
        try:
            d = json.loads(raw)
        except ValueError:
            d = None
        if not isinstance(d, dict) or d.get("code") in (None, "") or str(d["code"]) in UNKNOWN:
            # Borsanın açık yanıtı yok (502 sayfası, boş yanıt, "zaman aşımı"): istek işlenmiş de olabilir, işlenmemiş de.
            # Ret sayılmaz (OSError: bağlantı hatasıyla aynı yol, sonuç kendi kimliğiyle borsaya sorulur).
            if method == "GET" and _try < 1:  # okuma: yinelemenin zararı yok, bir kez hemen yeniden denenir
                time.sleep(0.7)
                return self.req(method, path, body, _try + 1)
            raise OSError(f"borsadan yanıt alınamadı (HTTP {st}" + (f", kod {d['code']})" if isinstance(d, dict) and d.get("code") else ")"))
        if d.get("code") in BUSY and _try < 3:
            # borsa "çok fazla istek / meşgul" dedi: istek işlenmedi, kısa bekleyip yeniden denenir
            time.sleep(1.5 * (_try + 1))
            return self.req(method, path, body, _try + 1)
        if d.get("code") != "0":
            d0 = (d.get("data") or [{}])[0]
            if _try and str(d0.get("sCode")) == "51016":
                # "meşgul" yanıtından sonra yeniden denendi ve borsa "bu emir kimliği zaten var" dedi: ilk istek işlenmiş.
                # Ret değildir; sonucu emir kimliğiyle sorulur (emir "verilmedi" sanılıp yenisi gönderilmesin)
                raise OSError("emir ilk istekte işlenmiş; sonucu kimliğiyle sorulacak")
            if method == "POST" and path.endswith("/asset/withdrawal") and _DUP.search(f"{d.get('msg')} {d0.get('sMsg', '')}"):
                # çekimde de aynı: bu kimlikle bir istek borsada var (yanıtı kaybolmuş / "meşgul" denmiş olabilir). Ret sayılırsa
                # kullanıcı yeniden ister, para iki kez gider; sonucu çekim geçmişinden aranır (geçmiş geç güncellenebilir)
                raise OSError("çekim ilk istekte işlenmiş; sonucu kimliğiyle sorulacak")
            raise RuntimeError(f"{d.get('code')}: {d.get('msg') or ''} {d0.get('sMsg', '')}".strip() + ("" if d.get("msg") else f" {json.dumps(d)[:200]}")
                               + (f" [{d0['sCode']}]" if d.get("msg") and str(d0.get("sCode") or "0") != "0" else ""))  # asıl sebep kodu kaybolmasın (51008, 51280...)
        return d["data"]

    def trading(self, ccy):
        for x in self.req("GET", f"/api/v5/account/balance?ccy={ccy}")[0].get("details", []):
            if x["ccy"] == ccy:
                return float(x.get("availBal") or 0)
        return 0.0

    def funding(self, ccy, total=False):
        # OKX TR fon hesabında "availBal" çekilebilir parayı 0 gösterebiliyor (çekim yine de yapılabiliyor);
        # bu yüzden kullanılabilir = bakiye − dondurulan alınır
        t0 = time.time()  # soru anı: o sırada gelen para "yok" sayılmasın
        d = self.req("GET", f"/api/v5/asset/balances?ccy={ccy}")
        if not d and _FON.get((self.base, ccy), 1.0) > 0.01:  # (oturumun ilk okuması da doğrulanır)
            # 1.208.6: az önce para vardı, yanıt boş: gerçekten bitmiş de olabilir, eksik gelmiş de olabilir. Bir kez daha sorulur
            time.sleep(0.7)
            d = self.req("GET", f"/api/v5/asset/balances?ccy={ccy}")
        _FON[(self.base, ccy)] = float(d[0].get("bal") or 0) if d else 0.0
        if self.base == "https://www.okx.com":
            FON_SEEN[ccy] = (t0, _FON[(self.base, ccy)])
        if not d:
            return 0.0
        return float(d[0].get("bal") or 0) - (0 if total else float(d[0].get("frozenBal") or 0))

    def move(self, ccy, amt, frm, to, cid=None):
        if amt > 0:
            body = {"ccy": ccy, "amt": f"{math.floor(amt * 1e6) / 1e6:f}", "from": frm, "to": to, "type": "0"}
            if cid:
                body["clientId"] = cid  # kendi kimliğimiz: yanıt kaybolursa aktarım bu kimlikle sorulur (moved)
            self.req("POST", "/api/v5/asset/transfer", body)

    def moved(self, cid):
        """Bu kimlikle yapılmış hesaplar arası aktarım tamamlanmış mı? True: evet; None: bilinmiyor / kayıt yok."""
        try:
            rows = self.req("GET", f"/api/v5/asset/transfer-state?clientId={cid}&type=0")
        except Exception:
            return None
        return True if any(r.get("clientId") == cid and r.get("state") == "success" for r in rows or []) else None

    def move_state(self, cid):
        """Kimlikli aktarımın durumu: "success" / "failed" / "pending" / "none" (borsada böyle bir kayıt yok);
        None: sorulamadı (bilinmiyor). Yalnız "failed" ve "none" kesin "yapılmadı" sayılır."""
        try:
            rows = self.req("GET", f"/api/v5/asset/transfer-state?clientId={cid}&type=0")
        except Exception:
            return None
        rows = [r for r in rows or [] if r.get("clientId") == cid]
        if not rows:
            return "none"
        st = rows[0].get("state")
        return st if st in ("success", "failed") else "pending"

    def move_done(self, cid):
        """Bu kimlikle hesaplar arası aktarım yapılmış mı? Kesin yanıt: True / False. Sürüyorsa ya da sorulamadıysa OSError
        (kayıt kaybolmuşken "bilinmiyor" yanıtı "yapılmadı" sayılıp aynı para ikinci kez taşınmasın)."""
        try:
            rows = self.req("GET", f"/api/v5/asset/transfer-state?clientId={cid}&type=0")
        except RuntimeError as e:
            if str(e)[:5] in BUSY:
                raise OSError("hesaplar arası aktarımın durumu okunamadı")
            return False  # borsa açıkça "böyle bir kayıt yok" dedi
        st = next((r.get("state") for r in rows or [] if r.get("clientId") == cid), "failed")
        if st not in ("success", "failed"):
            raise OSError("hesaplar arası aktarım sürüyor")
        return st == "success"

    def chain(self):
        """USDT'nin Arbitrum One ağı: tam ağ adı, ücret, en az çekim."""
        for c in self.req("GET", "/api/v5/asset/currencies?ccy=USDT"):
            if "arbitrum" in c["chain"].lower() and c.get("canWd"):
                return c["chain"], float(c.get("fee") or c.get("minFee") or 0), float(c.get("minWd") or 0)
        raise RuntimeError("Arbitrum One ağında USDT çekimi şu an kapalı")

    def market(self, inst, side, sz, quote=False, cl=None):
        body = {"instId": inst, "tdMode": "cash", "side": side, "ordType": "market", "sz": sz}
        if quote:
            body["tgtCcy"] = "quote_ccy"
        if cl:
            body["clOrdId"] = cl  # kendi emir kimliğimiz: yanıt kaybolursa emir bu kimlikle bulunur (iki kez verilmez)
        return self.req("POST", "/api/v5/trade/order", body)[0]

    def find_order(self, inst, cl):
        """clOrdId ile emri arar. Emir yoksa None; borsaya sorulamadıysa hata yükselir."""
        try:
            d = self.req("GET", f"/api/v5/trade/order?instId={inst}&clOrdId={cl}")
        except RuntimeError as e:
            if "51603" in str(e):  # emir yok
                return None
            raise
        return d[0] if d else None


FEES = {}      # aktarımın canlı ücretleri (fees); okunamayan alan eskisi gibi kalır, hiç okunmadıysa yoktur


def kasa_fee(g):
    """Zincirin KASA adımı için ayrılacak ağ ücreti (USDT): canlı okunur; okunamazsa bu oturumda son bilinen, o da yoksa 1."""
    try:
        return float(g.chain()[1])
    except Exception:
        return float(FEES.get("k", 1.0))


# ---------- aktarımın gerçek ücreti (1.233.0; ekranda gösterilir; tek istisna kasa_fee'nin yedeği) ----------
FEE_GAP = 300  # sn: ağ ücreti ve makas okuma aralığı
RATE_GAP = 6 * 3600  # sn: hesabın işlem ücreti oranı
_FEE_AT = {"net": 0.0, "g": 0.0, "tr": 0.0}


def _taker(ex, inst):
    """Hesabın spot piyasa emri ücreti (oran; 0,001 = %0,10)."""
    v = -float(ex.req("GET", f"/api/v5/account/trade-fee?instType=SPOT&instId={inst}")[0]["taker"])
    if not (math.isfinite(v) and 0 <= v < 0.02):
        raise ValueError("oran")
    return v


def _half(ex, inst):
    """(orta fiyat, alış satış makasının yarısı): piyasa emrinin ücret dışındaki gideri."""
    t = ex.req("GET", f"/api/v5/market/ticker?instId={inst}")[0]
    a, b = float(t["askPx"]), float(t["bidPx"])
    if not 0 < b <= a:
        raise ValueError("fiyat")
    return (a + b) / 2, (a - b) / (a + b)


def fees(C, now=None):
    """Kasalar'daki ücret satırı için canlı değerler: k KASA ağ ücreti (USDT), s SOL çekim ücreti (SOL), smin en az SOL çekimi,
    px SOL fiyatı, gt / tt Global ve TR'de piyasa emri oranı, gs / ts yarım makas. Yalnız okur."""
    now = now or time.time()
    if now - _FEE_AT["net"] >= FEE_GAP:
        _FEE_AT["net"] = now
        for k, f in (("k", lambda: {"k": C["g"].chain()[1]}), ("s", lambda: _sol_net(C["g"])),
                     ("gs", lambda: dict(zip(("px", "gs"), _half(C["g"], "SOL-USDT")))),
                     ("ts", lambda: {"ts": _half(C["tr"], "USDT-TRY")[1]})):
            try:
                FEES.update(f())
                FEES["at"] = int(now * 1000)
            except Exception as e:
                print("Aktarım ücreti okunamadı:", k, type(e).__name__)
    for k, side, inst in (("gt", "g", "SOL-USDT"), ("tt", "tr", "USDT-TRY")):
        if now - _FEE_AT[side] >= RATE_GAP and C[side].ok:
            _FEE_AT[side] = now - RATE_GAP + 900  # olmazsa 15 dk sonra yeniden
            try:
                FEES[k], _FEE_AT[side] = _taker(C[side], inst), now
            except Exception as e:
                print("İşlem ücreti okunamadı:", k, type(e).__name__)
    return dict(FEES)


def _sol_net(g):
    from . import meme_aktar
    _, fee, mn, _, _ = meme_aktar._g_sol_chain(g)
    return {"s": fee, "smin": mn}


USDT_ARB = "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9"  # Arbitrum'daki USDT (USDT0) sözleşmesi
RPC = "https://arb1.arbitrum.io/rpc"


def _rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    r = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json", "User-Agent": "masal/1.0"})
    with urllib.request.urlopen(r, timeout=10) as f:
        return json.load(f)["result"]


def kasa_balance():
    """Soğuk cüzdandaki USDT ve ETH (Arbitrum). Sadece okunur; cüzdanın anahtarı sistemde yoktur."""
    if not KASA:
        raise RuntimeError("MASAL_KASA gizli ayarı yok")
    data = "0x70a08231" + KASA[2:].lower().rjust(64, "0")
    usdt = int(_rpc("eth_call", [{"to": USDT_ARB, "data": data}, "latest"]), 16) / 1e6
    eth = int(_rpc("eth_getBalance", [KASA, "latest"]), 16) / 1e18
    try:
        r = urllib.request.Request("https://www.okx.com/api/v5/market/ticker?instId=ETH-USDT", headers={"User-Agent": "masal/1.0"})
        with urllib.request.urlopen(r, timeout=10) as f:
            px = float(json.load(f)["data"][0]["last"])
    except Exception:
        px = 0.0
    out = {"usdt": round(usdt, 2), "eth": round(eth, 6), "usd": round(usdt + eth * px, 2), "ts": int(time.time() * 1000)}
    try:  # KASA'dan gönderimin ağ ücreti (USDT karşılığı): ağa yalnız sorulur, işlem gönderilmez; alıcı yerine KASA'nın kendisi yazılır
        gas = int(_rpc("eth_estimateGas", [{"from": KASA, "to": USDT_ARB, "data": "0xa9059cbb" + KASA[2:].lower().rjust(64, "0") + "1".rjust(64, "0")}]), 16) + 20_000  # alıcıda USDT yoksa ağ ~20 bin birim fazla ister
        v = gas * int(_rpc("eth_gasPrice", []), 16) / 1e18 * px
        if 0 < v < 100:
            out["gas"] = round(v, 5)
    except Exception:
        pass
    return out


def _clients():
    return {"tr": Ex("https://tr.okx.com", "OKX"), "g": Ex("https://www.okx.com", "OKXG")}


def _day():
    return datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d")


def _note(X, text):
    X["log"] = ([[int(time.time() * 1000), text]] + X.get("log", []))[:60]
    codes = re.findall(r"(?<![\d.,])5\d{4}(?=:)", str(text))  # "58380: …"; tutarın ondalığı ("2.51234 SOL") kod sayılmaz
    if codes or str(text).startswith(("Aktarım başarısız", "HATA")):
        # borsanın hata yazısı alıcı adını / adresini yineleyebilir: herkese açık günlüğe yalnız hata kodu yazılır
        print("Aktarım: başarısız" + "".join(f" · kod {k}" for k in codes[:3]))
        return
    print("Aktarım:", re.sub(r"\d", "#", str(text)))  # herkese açık günlük: rakam yazılmaz (tutar/saat zincirde adresi ele vermesin)


def _rate():
    from . import okx
    return okx.rate("USDT")


def _desk_idle_g(state):
    """Global spot'un boş nakdi (coinler hariç). Yüzde tabanına yalnız src bot iken eklenir."""
    R = (state or {}).get("gspotr") if isinstance(state, dict) else None
    cash = max(0.0, float((R or {}).get("cash") or 0)) if isinstance(R, dict) else 0.0
    from . import gspot
    reserved = max(0.0, float(gspot.FUNDRES.get("v") or 0))
    if not gspot.PHYS.get("busy"):
        reserved += max(0.0, float(gspot.PHYS.get("v") or 0))
    if cash > 0 and reserved > 0:
        return min(cash, reserved)
    return cash or reserved


def g_trade_free_bot(g):
    """src bot: Global spot'un işlem hesabındaki boş nakdi de alınabilir. Emir sürerken alınmaz."""
    from . import gspot
    free = g_trade_free(g)
    if gspot.PHYS.get("busy"):
        return free
    return free + max(0.0, float(gspot.PHYS.get("v") or 0))


def _free_tr(ex, state):
    """TR'de bota ait olmayan boş para (TL karşılığı): TL + USDT (işlem + fon hesabı) − botun nakdi."""
    r = _rate()
    have = (ex.trading("TRY") + ex.funding("TRY")) + (ex.trading("USDT") + ex.funding("USDT")) * r
    bot = max(0.0, float((state.get("live") or {}).get("cash") or 0))
    return have - bot


def _locked_tr(ex):
    """OKX TR Fon hesabında çekime kapalı (kilitli) para var mı; okunamazsa var sayılır."""
    try:
        return any(ex.funding(c, total=True) - ex.funding(c) > m for c, m in (("USDT", 0.01), ("TRY", 1)))
    except Exception:
        return True


# ---------- Global'in iki cüzdanı: Fon (Funding) ve İşlem (Trading) ----------
# 1.178.0 (kullanıcı kararı 18.12): Global'den çıkan her aktarım (Simya, OKX TR, KASA) önce Fon'daki boş USDT'yi, yetmezse
# İşlem hesabındaki BOŞ USDT'yi kullanır. Boş = OKX'in kullanılabilir dediği (g_trade_free) − Global spot masasının nakdi (gspot.PHYS). Futures yalıtılmış
# teminatla (isolated) çalışır: açık pozisyonun teminatı availBal'da yoktur, alınmaz. Açık pozisyon yokken Futures'ın
# bütün boş USDT'si alınabilir. Alınan kısım Futures masasına önceden bildirilir (kaldirac_gercek.note_out: başlangıç
# ve gün başı o kadar düşer, zarar sayılmaz) ve masanın bütçesinden düşülür (fut_cut: masa parayı fondan geri çekmez).
HOLD = {"v": 0.0}  # Global fon hesabına gelmesi beklenen zincirleme aktarım parası (TR → Global → KASA/Simya): Futures almaz


WAY = []  # [(istek anı ms, tutar, sürüyor mu)]: elle istenen Global çıkışlarının Fon'daki parası (reserve kurar)


def way(start=0):
    """Atılım / Hisse'nin Fon'dan bütçe tamamlarken dokunmayacağı para: süren elle gönderimler ve son 24 saatte düşmüş Simya
    gönderimi. Kullanıcı masayı o istekten SONRA açtıysa / bütçesini yazdıysa düşmüş gönderimin parası serbesttir."""
    return sum(a for ts, a, live in WAY if live or ts > float(start or 0))


_ASK = {}  # sınır -> son okuma durumu (günlüğe yalnız durum değişince yazılır; tutar yazılmaz)


def _g_ask(g, path, key):
    """OKX'in kendi bildirdiği sınır (USDT). Okunamazsa / alan boşsa None: o sınır uygulanmaz (eski hesap kalır)."""
    v, st = None, "okunuyor"
    try:
        v = float(g.req("GET", path)[0][key])
        if not math.isfinite(v):
            v, st = None, "okunamadı (değer)"
    except Exception as e:
        st = f"okunamadı ({type(e).__name__})"
    if _ASK.get(key) != st:
        _ASK[key] = st
        print(f"Global kullanılabilir tutar · {key}: {st}")
    return None if v is None else max(0.0, v)


def g_buyable(g, avail=None, *, detail=None):
    """İşlem hesabında spot alıma OKX'in GERÇEKTEN izin verdiği USDT (Global spot'un nakdi hariç). availBal tek başına
    yetmez: açık pozisyonların zararı / çapraz teminatı ondan düşülmemiş olabilir ve emir "bakiye yetersiz" diye reddedilir."""
    from . import atilim, gspot
    a = g.trading("USDT") if avail is None else float(avail)
    b = _g_ask(g, "/api/v5/account/max-avail-size?instId=SOL-USDT&tdMode=cash", "availBuy")
    spot = max(0.0, gspot.PHYS.get("v", 0.0))
    futures = atilim.free()
    if detail is not None:
        detail.update(balance=a, limit=b, spot=spot, futures=futures)
    return max(0.0, (a if b is None else min(a, b)) - spot - futures)


def g_gap(g):
    """Masa paylarının (kayıt) İşlem hesabında OKX'in izin verdiği tutarı aşan kısmı (USDT). Fon'dan para taşınmadan ÖNCE okunur:
    kayıt farkı / OKX'in ayırdığı pay, sonradan taşınan paradan kesilmesin. Okunamazsa ya da Global emri sürerken 0 (eski hesap)."""
    from . import gspot
    if gspot.PHYS.get("busy"):
        return 0.0
    i = {}
    g_buyable(g, detail=i)
    if i.get("limit") is None:
        return 0.0
    return max(0.0, i["spot"] + i["futures"] - min(i["balance"], i["limit"]))


def g_trade_free(g, avail=None):
    """OKX Global işlem hesabındaki gerçekten boş USDT (Global spot'un ve Atılım masasının nakdi, açık pozisyondaki para hariç).
    1.194.1: bot kendi hesaplamaz, OKX'e sorar: bakiye, alınabilir (max-avail-size) ve hesaptan çıkarılabilir
    (max-withdrawal) tutarların EN KÜÇÜĞÜ. Ekrandaki "boşta" da budur. avail: az önce okunan availBal (yeniden sorulmaz).
    Global spot emri sürerken 0: o an okunan bakiye ara durumdadır."""
    from . import atilim, gspot
    if gspot.PHYS.get("busy"):
        return 0.0
    b = g_buyable(g, avail)
    w = _g_ask(g, "/api/v5/account/max-withdrawal?ccy=USDT", "maxWd")
    return b if w is None else min(b, max(0.0, w - max(0.0, gspot.PHYS.get("v", 0.0)) - atilim.free()))


def g_fund_free(g, pay=False, own=0.0):
    """Global fon hesabında bu aktarımın kullanabileceği USDT: Global spot'a ayrılan, (Simya payı işi değilse) Simya payı
    birikimi ve zincirleme aktarımların beklenen parası (HOLD) hariç. own: iş zincirin kendi adımıysa kendi tutarı —
    1.183.2: HOLD'dan yalnız bu kadarı düşülür (eskiden bütün HOLD yok sayılıp başka zincirin parası kullanılabiliyordu)."""
    from . import gspot
    hold = max(0.0, HOLD["v"] - max(0.0, float(own or 0)))
    return max(0.0, g.funding("USDT") - gspot.FUNDRES["v"] - (0.0 if pay else MRES["v"]) - hold)


def _desk_real(state):
    return bool((state or {}).get("levr", {}).get("on")) if isinstance((state or {}).get("levr"), dict) else False


def take_trade(job, amt, X, state=None, cut=True):
    """İşlem hesabından alınacak boş USDT'yi Futures masasına ÖNCEDEN bildirir (taşımadan önce: arada eşitleme olursa
    çıkış iki kez düşülmesin) ve bütçe düşüşüne yazar. Taşıma olmazsa untake ile geri alınır."""
    amt = round(float(amt), 2)
    if amt <= 0:
        return 0.0
    from . import kaldirac_gercek
    desk = state is None or _desk_real(state)
    if desk:  # Futures masası çalışıyorsa: çıkış önceden bildirilir (masa kapalıyken işlem hesabındaki para onun değil)
        kaldirac_gercek.note_out(amt)
        job["tnote"] = round(float(job.get("tnote") or 0) + amt, 2)
    job["tpull"] = round(float(job.get("tpull") or 0) + amt, 2)
    if cut and desk:
        job["tcut"] = round(float(job.get("tcut") or 0) + amt, 2)
        X["fcut_d"] = round(float(X.get("fcut_d") or 0) + amt, 2)
    return amt


def _g_take_back(ex, job, X):
    """1.183.2: gönderilmeden düşen / iptal edilen Global işi: İşlem hesabından Fon'a alınan USDT (tpull) İşlem'e geri
    konur ve Futures'a bildirilen çıkış geri alınır (yoksa Futures bütçesi boşuna düşük kalırdı). Dönen: geri konan."""
    amt = round(float(job.get("tpull") or 0), 2)
    if amt <= 0 or not (job.get("mv") or {}).get("t"):
        if amt > 0:
            untake_trade(job, amt, X)  # taşınmadan bildirilmiş: yalnız bildirim geri
        return 0.0
    try:
        back = round(min(amt, ex.funding("USDT")), 2)
        if back > 0.01:
            ex.move("USDT", back, FUNDING, TRADING)
        untake_trade(job, back, X)
        (job.get("mv") or {}).pop("t", None)
        return back
    except Exception as e:
        print("Aktarım: İşlem hesabına geri konamadı:", str(e)[:100])
        return 0.0


def untake_trade(job, amt, X):
    amt = round(min(float(amt), float(job.get("tpull") or 0)), 2)
    if amt <= 0:
        return
    from . import kaldirac_gercek
    n = round(min(amt, float(job.get("tnote") or 0)), 2)
    if n > 0:
        kaldirac_gercek.note_out(-n)
        job["tnote"] = round(float(job["tnote"]) - n, 2)
    job["tpull"] = round(float(job.get("tpull") or 0) - amt, 2)
    c = round(min(amt, float(job.get("tcut") or 0)), 2)
    if c > 0:
        job["tcut"] = round(float(job["tcut"]) - c, 2)
        X["fcut_d"] = round(float(X.get("fcut_d") or 0) - c, 2)


def cl_id(job, tag):
    """İş başına sabit kimlik (emir / hesap içi aktarım): tekrar denemede aynı kimlik kullanılır."""
    return tag + hashlib.md5(job["id"].encode()).hexdigest()[:30]


def move_once(g, job, tag, ccy, amt, frm, to):
    """Hesaplar arası (fon ↔ işlem) aktarımı iş başına BİR KEZ yapar. Yanıt ağda kaybolursa bir sonraki denemede
    aktarım körlemesine yinelenmez: önce kendi kimliğiyle borsaya sorulur, sonra fon hesabının bakiyesine bakılır
    (aktarım gerçekleştiyse fon bakiyesi tutar kadar değişmiştir)."""
    mv = job.setdefault("mv", {})
    rec = mv.get(tag)
    if rec and rec.get("ok"):
        return
    cid = cl_id(job, "v" + tag)
    fund = g.funding(ccy, total=True)
    if rec:  # önceki denemenin sonucu bilinmiyor
        delta = (fund - rec["f0"]) * (1 if to == FUNDING else -1)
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


def g_free_msg(fund, trade):
    return (f"OKX Global'de boşta {fund + trade:.2f} USDT var (Fon {fund:.2f} + İşlem {trade:.2f}); "
            "açık pozisyon teminatı ve Global spot'un parası kullanılmaz")


DESKN = {"k": "Atılım", "h": "Hisse"}
DESK_WAIT = 300  # sn: masa bu sürede boş parasını çıkaramazsa (işlem kapanıyor, emir sürüyor) gönderim düşer; hiçbir para oynamaz


def _held(j):
    """Bu turda iş parçacığına verilmeyecek iş: yeni açıldı ya da masanın parası henüz Fon'a çıkmadı."""
    return bool(j.get("hold") or j.get("desk") and j["stage"] == "new" and "pull" not in j)


DESK_LATE = 900  # sn: masadan alınan para Fon'da en çok bu kadar bekler; gönderilemezse iş düşer, para masaya döner


def desk_late(j, now=None):
    """Masadan gönderim: para Fon'da ve hiçbir şey başlamamışken süre doldu mu? (Başlamış iş kendi yolundan biter.)"""
    return bool(j.get("desk") and "pull" in j and j["stage"] == "new" and (now or time.time()) - float(j.get("pull_ts") or float(j["ts"]) / 1000) > DESK_LATE
                and not any(j.get(k) for k in ("moved", "bought", "ordId", "clOrd", "mv", "wd_ts", "net_ts", "txId")))


def _desk_held(X, j):
    """Fon'da duran ama başka gönderimleri bekleyen para: masadan gönderim bu tutarı kullanmaz."""
    return sum(1e9 if pct_of(q) and not q.get("pct_ok") else float(q.get("amt") or 0) for q in X["jobs"]
               if q is not j and q["stage"] == "new" and q["dir"] in ("g2m", "g2tr", "g2k") and q.get("src") != "pay" and not q.get("link")
               and not q.get("moved") and q.get("via") not in ("tr", "k") and not (q.get("desk") and "pull" not in q))


def _desk_step(X, cfg, N, now):
    """Masanın boş parasından gönderim: masa payını Fon'a çıkarana kadar iş bekler (hold: iş parçacığına verilmez). Sonra tutarı belli,
    olağan bir Global çıkışıdır. Hiçbir şey harcamadan düşerse masadan alınan pay masaya geri döner. Aynı anda tek gönderim: biri
    bitmeden ikincisi masadan para almaz (Fon'da bekleyen para yanlış gönderime gitmesin)."""
    from . import atilim
    busy = any(j.get("desk") and j["stage"] == "new" and "pull" in j for j in X["jobs"])
    for j in X["jobs"]:
        m = atilim.PULL.get(j.get("desk"))
        if not m:
            continue
        if j["stage"] == "failed" and j.get("pull") and j.get("gb") is None:
            spent = j.get("bought") or j.get("ordId") or j.get("txId") or j.get("net_ts") or any(x[1] in ("sent", "arriving") for x in j.get("steps") or [])
            j["gb"] = False if spent else m.pull_back(j["id"])
            busy = busy or j["gb"] is None  # dönecek para kayda geçmeden sonraki gönderim başlamaz
        if j["stage"] != "new" or "pull" in j:
            continue
        j["hold"] = 1
        why, r = "", None
        if busy:
            if now * 1000 - float(j["ts"]) < DESK_LATE * 1000 or "ask0" in j:
                j["msg"] = "önceki gönderim bitince başlar"
                continue
            why = "önceki gönderim bitmediği için başlatılmadı; biraz sonra yeniden dene"
        else:
            busy = True
            if "ask0" not in j:  # günlük sınır yalnız başta sorulur: sonradan dolarsa masadan çıkmış para sahipsiz kalmaz, iş süresi dolunca geri döner
                cap = round(float(cfg["daily_max"]) - float(X.get("day_sum", 0)), 2)
                if cap < 1 or not pct_of(j) and j["amt"] > cap:
                    why = "günlük sınır doldu; yarın yeniden gönder"
                else:
                    j.update(cap=cap, ask0=now)
            if not why:
                r = m.pull({"id": j["id"], "dir": j["dir"], "amt": j["amt"], "pct": pct_of(j), "cap": j["cap"], "held": _desk_held(X, j)})
                if r is None:
                    if now - float(j["ask0"]) < DESK_WAIT or not m.pull_stop(j["id"], "masa meşgul"):
                        continue
                    why = f"{DESKN[j['desk']]} masasında işlem sürdüğü için boş parası alınamadı; biraz sonra yeniden dene"
                else:
                    why = r.get("no") or ""
        if why:
            j.update(stage="failed", msg=f"{why} · masaya ve açık işlemlere dokunulmadı")
            _note(X, f"HATA Aktarım yapılamadı: {j['msg']}")
            N.add("alerts", "Aktarım yapılamadı", j["msg"], 4, ["warning"])
            continue
        j["pull"], j["pull_ts"] = r["amt"], now
        if r.get("tot"):
            j.update(amt=r["tot"], msg="sırada")
            if pct_of(j):
                j["pct_ok"] = 1
        if r["amt"]:
            _note(X, f"{DESKN[j['desk']]} masasının boş parasından {r['amt']:.2f} USDT Global fon hesabına geçti; bütçesi o kadar düştü")
        # hold bu turda kalır: tutar kayda yazıldıktan sonra gönderilir


def _fkey(S):
    lv = (S or {}).get("lev") or {}
    return [lv.get("real_budget"), lv.get("add_fold")]


def fut_cut(state, S):
    """Aktarımların İşlem hesabından aldığı, Futures bütçesinden düşülen tutar. Futures bütçesi ayarlarda değişince
    (kullanıcı ya da uygulama yeni bütçeyi yazdı) sıfırlanır: yeni yazılan bütçe zaten etkin olandır."""
    try:
        fc = ((state or {}).get("xfer") or {}).get("fcut") or {}
        amt = float(fc.get("amt") or 0)
        if amt <= 0 or (fc.get("key") is not None and fc.get("key") != _fkey(S)):
            return 0.0
        return round(amt, 2)
    except (TypeError, ValueError, AttributeError):
        return 0.0


def _fcut_step(X, S):
    """İş parçacığının biriktirdiği düşüşü (fcut_d) kayda katar; ayar değiştiyse düşüşü sıfırlar."""
    fc = X.get("fcut") if isinstance(X.get("fcut"), dict) else {}
    d = float(X.pop("fcut_d", 0) or 0)
    if fc.get("key") is not None and fc.get("key") != _fkey(S):
        if float(fc.get("amt") or 0) > 0:
            _note(X, "Futures bütçesi ayarlardan yeniden yazıldı; aktarım düşüşü ayara katıldı")
        fc = {}
    if d:
        fc["amt"] = round(max(0.0, float(fc.get("amt") or 0) + d), 2)
        fc.setdefault("key", _fkey(S))
    if float(fc.get("amt") or 0) > 0:
        X["fcut"] = fc
    else:
        X.pop("fcut", None)


PCT_OK = (25, 50, 100)


def pct_of(job):
    """İstek yüzdeli mi (%25 / %50 / Hepsi)? Tutar gönderim anında canlı boş bakiyeden hesaplanır."""
    try:
        p = int(job.get("pct") or 0)
    except (TypeError, ValueError):
        return 0
    return p if p in PCT_OK else 0


def pct_amt(free, pct, cap=None):
    """Canlı boş bakiyenin yüzdesi (kuruş aşağı yuvarlanır), günlük sınırdan kalanla sınırlı."""
    v = max(0.0, float(free)) * pct / 100.0
    if cap is not None:
        v = min(v, max(0.0, float(cap)))
    return math.floor(v * 100 + 1e-6) / 100


def _prepare(ex, side, amt, job, X=None, state=None):
    """Kaynakta `amt` USDT'yi fon hesabında hazırlar (TR'de gerekirse TL → USDT çevirir; Global'de Fon yetmezse
    İşlem hesabındaki boş USDT Fon'a alınır)."""
    need = amt
    res = 0.0
    mres = MRES["v"] if side == "g" else 0.0  # Simya payı birikimi: hiçbir aktarım (kâr süpürme, "masaların parası" dahil) kullanmaz
    if side == "g" and job.get("src") not in ("kar", "bot"):
        from . import gspot
        res = gspot.FUNDRES["v"]  # Global spot'un fon hesabında bekleyen parası elle aktarımda kullanılmaz
    elif side == "g" and job.get("src") == "bot" and "gs_wd" not in job:
        from . import gspot
        # "masaların parasını da kullan": boş para yetmezse eksik kısım Global spot'un ayırdığı paradan; gönderilince
        # masanın bütçesi o kadar düşer (kâr/zarar sayılmaz)
        job["gs_wd"] = round(max(0.0, amt - max(0.0, ex.funding("USDT") - gspot.FUNDRES["v"] - mres)), 2)
    if side == "g" and not job.get("link"):
        mres += HOLD["v"]  # zincirleme aktarımın (TR → Global → KASA/Simya) Global'e gelen parası başka aktarıma gitmez
    f = ex.funding("USDT") - res - mres
    if f >= need:
        return True
    if side == "g" and X is not None and job.get("src") != "kar":
        # 1.178.0: Fon yetmezse İşlem hesabındaki boş USDT (teminat ve Global spot'un nakdi hariç) Fon'a alınır
        t = g_trade_free_bot(ex) if job.get("src") == "bot" else g_trade_free(ex)
        if max(0.0, f) + t >= need - 0.005:
            pull = min(t, math.ceil((need - max(0.0, f)) * 100) / 100)
            first = not (job.get("mv") or {}).get("t")
            if first:
                take_trade(job, pull, X, state, cut=job.get("src") != "fut")  # "fut": bütçeyi uygulama zaten düşürdü
            try:
                move_once(ex, job, "t", "USDT", pull, TRADING, FUNDING)
            except RuntimeError:
                if first:
                    untake_trade(job, pull, X)
                raise
            return ex.funding("USDT") - res - mres >= need - 0.01
    if (res or mres) and ex.funding("USDT") >= need:
        kept = " ve ".join(x for x in (f"{usdt(res)} Global spot masasına" if res else "", f"{usdt(mres)} Simya payına" if mres else "") if x)
        job["msg"] = (f"Global fon hesabında {kept} ayrılmış; gönderilebilir {usdt(max(0.0, f))}"
                      + (" (masanın bütçesini düşürürsen açılır)" if res else ""))
        return False
    if ex.funding("USDT", total=True) >= need:
        # Para fon hesabında ama borsa henüz çekime açmamış (OKX TR'de yeni yatırılan TL ile alınanlarda bekleme süresi olur)
        job["msg"] = f"para {NAMES[side]} fon hesabında hazır; borsa çekim kilidi kalkınca otomatik gönderilecek"
        job["locked"] = True
        return False
    # Global'de İşlem hesabının boş kısmı yukarıda denendi; açık pozisyon teminatına aktarım dokunmaz
    t = ex.trading("USDT") if side == "tr" else 0.0
    if f + t < need and side == "tr":
        short = need - f - t
        tl_need = round(max(short, cevir.MIN_USDT * 1.03) * _rate() * 1.006 + 1, 2)  # borsanın en küçük emri 1 USDT
        # Spot masasının TL'si sayılmaz ("botun parasını kullan" seçiliyse sayılır): önce Nakit'teki boş TL geçer
        spot = 0.0 if use_bot_money(job, job.get("src") == "split") else max(0.0, float(((state or {}).get("live") or {}).get("cash") or 0))
        tl_f, tl_t = ex.funding("TRY"), ex.trading("TRY")
        eksik = tl_need - max(0.0, tl_t - spot)
        yok = tl_f < eksik  # boş TL gerçekten yetmiyor
        add = min(tl_f, math.ceil(eksik * 100) / 100 + 0.01) if eksik > 0 else 0.0  # kuruş fazlası: aktarım aşağı yuvarlanır, eksik kalmasın
        if add > 0:
            ex.move("TRY", add, FUNDING, TRADING)
            tl_t = ex.trading("TRY")
        if job.get("cvt") and yok and time.time() - job["cvt"] >= cevir.SETTLE and short <= max(cevir.MIN_USDT * 1.03, need * 0.03) and job["amt"] - short >= 1:
            # Çevirme bitti, kuruşluk eksik kaldı ama onu alacak boş TL yok: iş bekletilmez, tutar eldekine indirilir
            amt0, job["amt"] = job["amt"], math.floor((job["amt"] - short) * 100 + 1e-6) / 100
            need -= amt0 - job["amt"]
            if job.get("bot_tl"):
                job["bot_tl"] = round(max(0.0, job["bot_tl"] - (amt0 - job["amt"]) * _rate()), 2)
            for nx in (X or {}).get("jobs") or []:
                if job.get("next") and nx.get("id") == job["next"] and nx.get("stage") == "new":
                    nx["amt"] = job["amt"]
            ex.move("USDT", min(t, need - f + 0.000001), TRADING, FUNDING)
            return True
        if tl_t < tl_need * 0.997:  # %0,6 payın yarısı: kurun küçük oynaması işi bekletmesin
            job["msg"] = "TR'de yeterli boş TL/USDT yok; bekleniyor (bot coin sattıkça açılır)"
            return False
        # 1.234.0: önce limit emir (ücreti düşük), dolmayan kısım piyasa. Belirsiz emirde OSError: iş bekler, ikinci emir verilmez
        if not cevir.ready(job):
            return False
        want = t + cevir.buy(ex, job, short, min(tl_need, tl_t), max(0.0, tl_t - spot - tl_need)) * 0.99
        for _ in range(10):  # alınan USDT bakiyede görünene kadar (yoksa aynı eksik bir daha alınırdı)
            time.sleep(1)
            t = ex.trading("USDT")
            if t >= want:
                break
    if f + t < need and job.get("src") == "fut":
        # Futures'tan TR/KASA: bütçe düşürüldü, bot fazlayı fon hesabına geçirince gönderilir
        job["msg"] = f"Futures'tan Global fon hesabına geçmesi bekleniyor ({max(0.0, f):.2f} / {need:.2f})"
        return False
    if f + t < need:
        if side == "g" and X is not None:
            gt = g_trade_free(ex)
            job["msg"] = g_free_msg(max(0.0, f), gt) + f"; gereken {need:.2f}. Bekleniyor"
        else:
            job["msg"] = f"{NAMES[side]}'de yeterli USDT yok ({f + t:.2f} / {need:.2f}); bekleniyor"
        return False
    ex.move("USDT", min(t, need - f + 0.000001), TRADING, FUNDING)
    return True


def _cv_left(job):
    """İptal edilen / düşen işin yazısına: çevirme başladıysa alınan USDT nerede."""
    if float(job.get("ctot") or 0) >= 0.01:
        return f" · bu aktarım için TL'den çevrilen {job['ctot']:.2f} USDT OKX TR'de USDT olarak duruyor"
    return " · çevirme emrinin sonucu okunamadı; OKX TR'de USDT alınmış olabilir" if job.get("cvw") and job.get("net_ts") else ""


def _tr_back(ex, job):
    """Düşen TR gönderiminde hazırlanan para fon hesabında kalmasın; çevrilen USDT yazıya eklenir."""
    try:
        back = min(job["amt"], ex.funding("USDT", total=True))
        if back > 0.01:
            ex.move("USDT", back, FUNDING, TRADING)
            job["msg"] += f" · {back:.2f} USDT alım-satım hesabına geri kondu"
    except Exception:
        pass
    job["msg"] += _cv_left(job)


def _net_err(e):
    """Ağ/yanıt hatası mı (istek borsaya ulaşmış olabilir, sonucu bilinmiyor)? Borsanın açık reddi (RuntimeError) değildir."""
    import http.client
    return isinstance(e, (OSError, http.client.HTTPException, json.JSONDecodeError)) and not isinstance(e, RuntimeError)


def _uid(cl):
    return str(cl.req("GET", "/api/v5/account/config")[0].get("uid") or "")


def _already(ex, job, X):
    """Aynı istek daha önce gönderilmiş mi (bot yeniden başladıysa iki kez gönderilmesin)."""
    try:
        rows = ex.req("GET", f"/api/v5/asset/withdrawal-history?clientId={job['id'][:32]}")
    except Exception:
        return None  # bilinmiyor: bu tur gönderme
    rows = [r for r in rows if r.get("clientId") == job["id"][:32]]
    if not rows:
        return False
    job.update(stage="sent", wdId=rows[0].get("wdId"), sent_ts=int(rows[0].get("ts") or time.time() * 1000))
    if job.get("src") == "split" or job.get("pct"):  # 1.183.2: yüzdeli işte de tutar gönderimde canlı bakiyeden hesaplanıyordu
        # Otomatik bölüştürmede tutar kurdan hesaplanır: kayıt geri döndüyse (yeniden başlama) yeniden hesaplanan tutar
        # gönderilenden farklı olabilir. Gerçekte giden tutar borsanın kaydındadır; karşı hesaptaki yatırma onunla eşleşir
        # (yoksa iş "ulaşması bekleniyor"da kalır, pay masalara yazılmaz).
        try:
            a = float(rows[0].get("amt") or 0)
            if a > 0:
                job["amt"] = a
        except (TypeError, ValueError):
            pass
    if not job.get("link"):  # zincirin 2. adımı aynı para: günlük sınıra bir kez sayılır
        X["day_sum"] = round(X.get("day_sum", 0) + job["amt"], 2)
    return True


def _send(ex, side, addr, dest, amt, job, X):
    """Borsalar arası (TR ↔ Global): OKX iç transferi, ücretsiz ve anında; alıcı UID'si karşı hesabın kendi anahtarıyla okunur.
    KASA: Arbitrum One ağıyla, sabit adrese."""
    nm = os.environ.get("OKX_ALICI", "").split()
    if dest:
        cl = _clients()[dest]
        if not cl.ok:
            raise RuntimeError(f"{NAMES[dest]} anahtarı tanımlı değil")
        uid = _uid(cl)
        if not uid or uid == _uid(ex):
            raise RuntimeError(f"{NAMES[dest]} hesap numarası okunamadı; güvenlik için gönderilmedi")
        body = {"ccy": "USDT", "amt": f"{amt:.2f}", "dest": "3", "toAddr": uid, "toAddrType": "2", "clientId": job["id"][:32]}
        fee, chain = 0.0, "OKX iç transfer"
        info = {"walletType": "exchange", "exchId": "did:ethr:0xd2cdd38f986924dc26850e6ff998304d398559bb"}  # OKX (borsa listesi)
        if len(nm) >= 2:
            info.update(rcvrFirstName=" ".join(nm[:-1]), rcvrLastName=nm[-1])
        # Türkiye kuralı: alıcı adresi de istenir. GitHub gizli ayarı OKX_ALICI_ADRES = "İl|İlçe|Mahalle ve sokak"
        ad = [x.strip() for x in os.environ.get("OKX_ALICI_ADRES", "").split("|")]
        if len(ad) >= 3 and all(ad[:3]):
            info.update(rcvrCountry="TR", rcvrCountrySubDivision=ad[0], rcvrTownName=ad[1], rcvrStreetName=ad[2])
    else:
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}", addr or ""):
            raise RuntimeError("KASA adresi yok (GitHub gizli ayarı MASAL_KASA); güvenlik için gönderilmedi")
        chain, fee, min_wd = ex.chain()
        if amt < min_wd:
            raise RuntimeError(f"en az {min_wd} USDT gönderilebilir")
        body = {"ccy": "USDT", "amt": f"{amt:.2f}", "dest": "4", "toAddr": addr, "chain": chain,
                "fee": f"{fee:f}".rstrip("0").rstrip(".") or "0", "clientId": job["id"][:32]}
        info = {"walletType": "private"}
    try:
        res = _wd(ex, body, info, nm, dest, tr=side == "tr")
    except RuntimeError as e:
        if dest and _FMT.search(str(e)):
            raise RuntimeError(f"{NAMES[side]} alıcı bilgisini kabul etmedi; para gitmedi ({str(e)[:90]}). GitHub'daki OKX_ALICI ve "
                               f"OKX_ALICI_ADRES ayarlarını ve {NAMES[side]} adres defterindeki {NAMES[dest]} UID kaydını kontrol et")
        if dest and "58207" in str(e):
            # Borsalar arası (TR ↔ Global) yalnız OKX iç transferiyle (kullanıcı tercihi: zincir yok, ücret yok).
            # 58207: alıcı UID gönderen borsanın adres defterinde "OKX kullanıcısı (UID)" olarak doğrulanmış kayıtlı değil
            src_nm = "OKX TR" if dest == "g" else "OKX Global"
            raise RuntimeError(f"{src_nm} iç transferi kabul etmedi ({str(e)[:70]}). {src_nm} adres defterine {NAMES[dest]} UID'ni "
                               f"'OKX kullanıcısı · UID' olarak ekle ve API çekimi için doğrulamasız işaretle; sonra tekrar dene")
        raise
    job.update(stage="sent", wdId=res.get("wdId"), fee=round(fee + float(job.get("cfee") or 0), 4), chain=chain, sent_ts=int(time.time() * 1000))
    if not job.get("link"):  # zincirin 2. adımı günlük sınıra ikinci kez sayılmaz
        X["day_sum"] = round(X.get("day_sum", 0) + amt, 2)
    _note(X, f"{NAMES[side]} → {NAMES[dest]}: {amt:.2f} USDT gönderildi ({chain}, ücret {fee:g})")


_TRV = re.compile(r"\b58(237|38\d|39\d)\b|rcvr|travel|receiver|recipient|beneficiary|wallet type|local laws|turkeytransferdescribe|alıcı|seyahat kural", re.I)
_DUP = re.compile(r"duplicat|already exist|repeated", re.I)  # "bu kimlikle istek zaten var": ret sayılmaz, borsanın kaydına bakılır
_FMT = re.compile(r"\b(58380|58391)\b|rcvrCountry")  # alıcı bilgisinin biçimi (58391: ülke kodu ISO olmalı)


def _wd(ex, body, info, nm, dest, tr=False):
    """Çekim isteği. Borsa seyahat kuralı bilgisi isterse aynı clientId ile yeniden dener. Yalnız AÇIK ret (RuntimeError: para gitmedi)
    yeni denemeye geçer; yanıtsız kalan istek (OSError) hemen dışarı çıkar, çift gönderim olmaz.
    tr: gönderen OKX TR. 1.205.0: OKX TR her çekimde ve iç transferde transfer açıklaması ister (turkeyTransferDescribe:
    11 kendi cüzdanına, 12 başka kripto platformuna); ülke ISO koduyla gider (TR), ülke adı 58391 ile reddedilir."""
    try:
        return ex.req("POST", "/api/v5/asset/withdrawal", body)[0]
    except RuntimeError as e:
        if not _TRV.search(str(e)):
            raise
        # Seyahat kuralı: alıcı bilgisiyle tekrar dene
        if dest and len(nm) < 2:
            raise RuntimeError(f"OKX alıcı adı istiyor; GitHub'a OKX_ALICI (ad soyad) eklenmeli · {e}")
        if dest and "rcvrStreetName" in str(e) and "rcvrStreetName" not in info:
            raise RuntimeError("OKX TR alıcı adresi istiyor; GitHub'a OKX_ALICI_ADRES (İl|İlçe|Mahalle ve sokak) eklenmeli")
    if tr:
        info = {**info, "turkeyTransferDescribe": "12" if dest else "11"}
    # Ülke kodu ve Türkçe harfsiz yazım: yalnız biçim hatasında (58380 / 58391) sıradakine geçilir
    tr_ = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    forms = (("TR", False), ("TR", True), ("Turkey", True), ("Türkiye", False)) if "rcvrCountry" in info else ((None, False),)
    last = None
    for country, fold in forms:
        alt = {k: (v.translate(tr_) if fold and isinstance(v, str) else v) for k, v in info.items()}
        if country:
            alt["rcvrCountry"] = country
        fmt = False  # bu yazımda biçim hatası alındı mı: alındıysa sıradaki yazım denenir
        for lst in (False, True):  # açıklama alanı belgede tek değer; borsa bu alanın biçimini reddederse bir kez liste olarak
            if lst:
                alt["turkeyTransferDescribe"] = [alt["turkeyTransferDescribe"]]
            body["rcvrInfo"] = dict(alt)
            try:
                r = ex.req("POST", "/api/v5/asset/withdrawal", body)[0]
                print("Aktarım: alıcı bilgisi biçimi kabul edildi:", country or "-", "harfsiz" if fold else "", "liste" if lst else "")
                return r
            except RuntimeError as e:
                if _DUP.search(str(e)):
                    raise OSError("çekim isteği borsada kayıtlı görünüyor; sonucu kimliğiyle sorulacak")
                if not (lst and _FMT.search(str(last))):  # liste denemesi, asıl biçim hatasını (58380 / 58391) gizlemesin
                    last = e
                fmt = fmt or bool(_FMT.search(str(e)))
                if lst or not tr or not re.search(r"turkeytransferdescribe|\b58380\b", str(e), re.I):
                    break
        if not fmt:
            break
    if dest and "rcvrStreetName" in str(last) and "rcvrStreetName" not in info:
        raise RuntimeError("OKX TR alıcı adresi istiyor; GitHub'a OKX_ALICI_ADRES (İl|İlçe|Mahalle ve sokak) eklenmeli")
    raise last


LOCK_WAIT = 600  # sn: gelmeyen para bu kadar sonra borsanın "gönderici bilgisi bekleyen yatırmalar" listesinde aranır
LOCK_GAP = 300   # sn: bu listeye bakma aralığı


def locked(ex, job, amt, now=None, ccy="USDT"):
    """1.205.0: beklenen para borsada seyahat kuralı (gönderici bilgisi) yüzünden kilitli mi? Yalnız okur; kilidi bot açmaz
    (gönderici beyanı kullanıcınındır). True / False; bakılmadıysa ya da okunamadıysa son bilinen."""
    now = now or time.time()
    if now - float(job.get("sent_ts") or now * 1000) / 1000 < LOCK_WAIT or now - float(job.get("lk_ts") or 0) < LOCK_GAP:
        return bool(job.get("lk"))
    job["lk_ts"] = int(now)
    try:
        rows = ex.req("GET", "/api/v5/asset/travel-rule/get-locked") or []
        tx, ref = job.get("txId"), float(amt)
        rows = [r for r in rows if not r.get("ccy") or r["ccy"] == ccy]
        # işlem kodu iki tarafta da varsa yalnız ona bakılır; tutar ve zaman kodu olmayan iç transfer içindir
        job["lk"] = 1 if any(r["txId"] == tx if tx and r.get("txId") else (abs(float(r.get("amt") or 0) - ref) <= max(1e-6, ref * 0.001)
                             and int(r.get("ts") or 0) >= job.get("sent_ts", 0) - 120_000) for r in rows) else 0
        if job["lk"]:
            job["lock_ts"] = int(now * 1000)  # son kilitli görülme: kilit açılınca süreler buradan sayılır
    except Exception:
        pass  # uç bu hesapta yoksa / okunamadıysa: eskisi gibi beklenir
    return bool(job.get("lk"))


def ask_sender(job, N, name, what, sender):
    """Kilitli para için ekrandaki açıklama ve telefona tek bildirim."""
    job["msg"] = f"{name} gönderici bilgisi istiyor: {name} uygulamasında bildirime dokun, göndericiyi doldur; onaylayınca aktarım sürer"
    if not job.get("tr_asked"):
        job["tr_asked"] = 1
        N.add("money", f"{name} onayın gerekiyor", f"{what} {name}'{'ye' if name.endswith('TR') else 'e'} ulaştı ama kilitli. {name} uygulamasında bildirime dokun, gönderici olarak {sender} seç.", 5, ["key"])


WD_STATE = {"-3": "iptal ediliyor", "-2": "iptal edildi", "-1": "başarısız", "0": "sırada", "1": "zincire gönderiliyor",
            "2": "gönderildi", "7": "onaylandı", "10": "aktarım bekliyor", "4": "inceleniyor", "5": "inceleniyor",
            "6": "inceleniyor", "8": "inceleniyor", "9": "inceleniyor", "12": "inceleniyor", "15": "inceleniyor", "16": "inceleniyor"}


def _poll(C, job, X, N):
    src, addr, dest = ROUTES[job["dir"]]
    ex = C[src]
    if job["stage"] == "sent":
        rows = ex.req("GET", f"/api/v5/asset/withdrawal-history?wdId={job['wdId']}")
        if not rows:
            return
        w = rows[0]
        st = str(w.get("state"))
        job["msg"] = WD_STATE.get(st, f"durum {st}")
        if job.get("chain") == "OKX iç transfer" and st in ("1", "2"):
            job["msg"] = "OKX içinde karşı hesaba aktarılıyor"  # UID ile iç transfer: zincir yok
        job["txId"] = w.get("txId") or job.get("txId")
        if st in ("-1", "-2"):
            raise RuntimeError(f"OKX çekimi reddetti ({job['msg']})")
        if st == "2" and dest is None:
            # KASA'ya: OKX "gönderildi" dese de işlem Arbitrum zincirinde onaylanınca tamamlandı sayılır
            ok = None
            if job.get("txId"):
                try:
                    rc = _rpc("eth_getTransactionReceipt", [job["txId"]])
                    ok = None if not rc else (rc.get("status") == "0x1", int(rc.get("blockNumber") or "0x0", 16))
                except Exception:
                    ok = None
            if ok is None:
                job["msg"] = "OKX gönderdi; Arbitrum zincirinde onay bekleniyor"
                return
            if not ok[0]:
                raise RuntimeError("Arbitrum zincirinde işlem başarısız göründü; işlem kodu " + str(job["txId"])[:20])
            job["stage"] = "done"
            job["msg"] = f"KASA'ya ulaştı · zincirde onaylandı (blok {ok[1]})"
            N.add("money", "KASA'ya ulaştı", f"{job['amt']} USDT soğuk cüzdana ulaştı; Arbitrum zincirinde onaylandı.", 4, ["lock"])
            _note(X, f"KASA'ya ulaştı: {job['amt']:.2f} USDT (zincirde onaylı)")
            return
        if st == "2":
            job["stage"] = "arriving"
    if job["stage"] == "arriving":
        dex = C[dest]
        rows = dex.req("GET", "/api/v5/asset/deposit-history?ccy=USDT")
        hit = next((d for d in rows if job.get("txId") and d.get("txId") == job["txId"]), None)
        if not hit and job.get("depId"):  # daha önce eşleşen yatırma (onay beklerken her kontrolde aynı kayıt bulunur)
            hit = next((d for d in rows if d.get("depId") == job["depId"]), None)
        if not hit:  # iç transferde zincir kaydı olmaz: tutar ve zamanla eşleştirilir
            used = set(X.get("used_dep", []))
            hit = next((d for d in rows if d.get("depId") not in used and abs(float(d.get("amt") or 0) - job["amt"]) < 0.02
                        and int(d.get("ts") or 0) >= job.get("sent_ts", 0) - 120_000), None)
            if not hit:
                # eski sürümde eşleşip "kullanıldı" sayılan ama başka işe ait olmayan kayıt (bu iş onay beklerken kaybolmuştu)
                mine = {j.get("depId") for j in X.get("jobs", []) if j.get("depId") and j is not job}
                hit = next((d for d in rows if d.get("depId") in used and d.get("depId") not in mine
                            and abs(float(d.get("amt") or 0) - job["amt"]) < 0.02
                            and int(d.get("ts") or 0) >= job.get("sent_ts", 0) - 120_000), None)
            if hit:
                X["used_dep"] = (X.get("used_dep", []) + [hit.get("depId")])[-50:]
                job["depId"] = hit.get("depId")
        if not hit:
            job["msg"] = f"{NAMES[dest]}'e ulaşması bekleniyor"
            if locked(dex, job, job["amt"]):
                ask_sender(job, N, NAMES[dest], f"{job['amt']:.2f} USDT", f"kendini ({NAMES[src]})")
            return
        if str(hit.get("state")) not in ("1", "2"):
            job["lock_ts"] = int(time.time() * 1000)  # son "henüz açılmadı" görülmesi: açılınca geç sayılmasın
            if dest == "tr":
                # OKX TR gelen parayı gönderici bilgisi (seyahat kuralı) verilene kadar kilitler; bunu yalnız kullanıcı yapabilir
                job["msg"] = "OKX TR gönderici bilgisi istiyor: OKX TR'de bildirime dokun, gönderici kendin (OKX Global) seç; onaylayınca bot TL'ye çevirir"
                if not job.get("tr_asked"):
                    job["tr_asked"] = 1
                    N.add("money", "OKX TR onayın gerekiyor", f"{float(hit.get('amt') or job['amt']):.2f} USDT OKX TR'ye ulaştı ama kilitli. OKX TR uygulamasında bildirime dokun, gönderici olarak kendini (OKX Global) seç.", 5, ["key"])
            else:
                job["msg"] = f"{NAMES[dest]} onayı bekleniyor"
                if locked(dex, job, job["amt"]):
                    ask_sender(job, N, NAMES[dest], f"{job['amt']:.2f} USDT", f"kendini ({NAMES[src]})")
            return
        got = float(hit.get("amt") or 0)
        job["got"] = got
        if dest == "g":
            X["g_base"] = round(X.get("g_base", 0) + got, 2)
            job["stage"] = "done"
            if job.get("then") == "k" and not any(j.get("id") == job["id"] + "k" for j in X["jobs"]):
                # TR → KASA zinciri: Global'e gelen para aynı hatla KASA'ya (ağ ücreti Global fonundan)
                k_amt = math.floor((got - kasa_fee(C["g"])) * 100) / 100
                if k_amt >= 1:
                    X["jobs"].append({"id": job["id"] + "k", "dir": "g2k", "amt": k_amt, "src": "bos", "link": True,
                                      "ts": int(time.time() * 1000), "stage": "new", "msg": "OKX TR'den gelen para KASA'ya"})
            if job.get("src") != "split":  # otomatik bölüştürmede tek bildirim, masalara eklenince gider (_split_step)
                N.add("money", "OKX Global'e ulaştı", f"{got:.2f} USDT OKX Global'e geçti.", 4, ["globe_with_meridians"])
        else:  # TR'ye geldi: TL'ye çevrilip "Nakit"e konur
            if not job.get("gb"):  # çevirme yeniden denenirse ikinci kez düşülmez
                X["g_base"], job["gb"] = round(max(0.0, X.get("g_base", 0) - job["amt"]), 2), 1
            late = time.time() * 1000 - max(job.get("sent_ts") or job.get("ts") or time.time() * 1000, job.get("lock_ts") or 0) > 3 * 3600_000
            tl_net = None
            try:
                if late:  # saatler önce ulaşmış (takip geç yakaladı): para bu arada başka işte kullanılmış olabilir; çevrilmez
                    raise RuntimeError("geç fark edildi; USDT olarak bırakıldı")
                if not cevir.ready(job):
                    return
                if not (job.get("mv") or {}).get("r", {}).get("ok") and not cevir.sold_before(dex, job) and not dex.move_done(cl_id(job, "vr")):
                    move_once(dex, job, "r", "USDT", got, FUNDING, TRADING)
                    for _ in range(10):  # para işlem hesabında görünene kadar
                        time.sleep(0.5)
                        if dex.trading("USDT") >= got - 0.01:
                            break
                job["cvs"] = 1
                tl_net, left, why = cevir.sell(dex, job, got)
                if tl_net <= 0:
                    raise RuntimeError(why or "borsa emri almadı")
                for _ in range(5):  # satışın TL'si bakiyede görünene kadar
                    time.sleep(1)
                    tl = dex.trading("TRY")
                    if tl >= tl_net * 0.999:
                        break
                once = dex.move_done(cl_id(job, "vq"))  # sert kapanmadan önce Nakit'e konmuşsa ikinci kez taşınmaz
                tl_got = tl_net if once else min(tl, tl_net)  # yalnız bu satışın net TL'si (eskiden kurdan %1 fazlasıyla hesaplanıyor, Spot'un TL'sine taşabiliyordu)
                if not once:
                    move_once(dex, job, "q", "TRY", tl_got, TRADING, FUNDING)
                job["tl"], job["fee"] = round(tl_got, 2), job.get("cfee")
                N.add("money", "OKX TR'ye ulaştı", f"{got:.2f} USDT geldi, ~{tl_got:,.0f} TL'ye çevrilip Nakit'e kondu. Bankaya çekebilirsin.".replace(",", ".")
                      + (f" {left:.2f} USDT çevrilmedi, USDT olarak duruyor: {why}." if left >= 0.01 else ""), 4, ["moneybag"])
            except Exception as e:
                if not late and (_net_err(e) or str(e)[:5] in BUSY) and time.time() - job.setdefault("ct0", time.time()) < 900:
                    job["msg"] = f"TL'ye çevirme kontrol ediliyor: {str(e)[:100]}"  # sonucu belirsiz: 15 dk boyunca kimliğiyle sorulur, ikinci emir verilmez
                    return
                if late:
                    N.add("money", "OKX TR'ye ulaştı", f"{got:.2f} USDT OKX TR'de. Geç fark edildiği için TL'ye çevrilmedi, USDT olarak duruyor.", 4, ["moneybag"])
                elif tl_net:
                    N.add("alerts", "TL'ye çevrildi ama Nakit'e konamadı", f"{got:.2f} USDT geldi; ~{tl_net:,.0f} TL OKX TR alım-satım hesabında duruyor: {e}".replace(",", "."), 4, ["warning"])
                elif tl_net is None and job.get("cvs"):  # emir verilmiş olabilir: "duruyor" denmez
                    N.add("alerts", "TL'ye çevirmenin sonucu okunamadı", f"{got:.2f} USDT OKX TR'ye geldi; bir kısmı ya da tamamı satılmış olabilir, TL'si alım-satım hesabındadır. OKX TR'den bak: {e}", 4, ["warning"])
                else:
                    N.add("alerts", "TR'ye geldi ama TL'ye çevrilemedi", f"{got:.2f} USDT TR'de duruyor: {e}", 4, ["warning"])
            job["stage"] = "done"
        job["msg"] = "tamamlandı"
        _note(X, f"{NAMES[dest]}'e ulaştı: {got:.2f} USDT")


def _sweep(C, X, cfg, N, state):
    """Gerçek futures masasının fon hesabına aldığı kârın bir kısmını aralık dolunca KASA'ya gönderir.
    Kâr = futures masasının fona aldığı kâr − daha önce süpürülen; dışarıdan yatırılan para kâr sayılmaz.
    Ekrandaki kural (Ayarlar › Kâr süpürme oranı + Çekim izni) yeterlidir: eski sweep_on anahtarı arayüzde yoktur,
    kapalı kalsa da oran artı ve çekim izni açıkken süpürme yapılır."""
    if float(cfg.get("sweep_pct") or 0) <= 0 or not C["g"].ok:
        return
    if not cfg.get("wd_on"):  # süpürme de bir çekimdir: Çekim izni kapalıyken borsadan para çıkmaz, kâr işlemde kalır
        return
    now = time.time()
    if now - X.get("sweep_at", 0) < float(cfg.get("sweep_days") or 7) * 86400:
        return
    LR = state.get("levr") or {}
    if LR.get("reset", 0) != X.get("lev_reset", 0):  # masa yeniden başlatıldı: süpürülen kâr sayacı da sıfırlanır
        X["lev_reset"], X["swept"] = LR.get("reset", 0), 0.0
    harvest = float(LR.get("harvest") or 0)
    profit = harvest - float(X.get("swept", 0))
    if profit < float(cfg.get("sweep_min") or 0):
        # Aralık burada ilerlemez: kâr eşiğe gelince bir sonraki tur dener. Not yalnız kâr varken ve günde bir (kayıt dolmasın).
        if profit >= 0.01 and now - float(X.get("sweep_note") or 0) >= 86400:
            X["sweep_note"] = now
            _note(X, f"Kâr süpürme: futures'tan fona alınan yeni kâr {usdt(max(0, profit))}; en az {usdt(float(cfg.get('sweep_min') or 0))} olunca gönderilir")
        return
    amt = math.floor(profit * float(cfg["sweep_pct"]) / 100 * 100) / 100
    if amt < 1:
        return
    X["sweep_at"] = now
    X["jobs"].append({"id": f"sweep{int(now)}", "dir": "g2k", "amt": amt, "src": "kar", "ts": int(now * 1000), "stage": "new", "msg": "kâr süpürme"})
    X["swept"] = round(float(X.get("swept", 0)) + profit, 4)  # kârın tamamı sayılır, yüzdesi gönderilir (aynı kâr iki kez süpürülmez)


_JOBS = {}


class _NoteQ:
    """Arka plandaki iş bildirimleri: ana turda gerçek bildirim kuyruğuna aktarılır."""
    def __init__(self):
        self.items = []

    def add(self, *a, **k):
        self.items.append((a, k))


def _jobs_thread(Xc, C, cfg, state, now):
    q = _NoteQ()
    try:
        _run_jobs(Xc, C, cfg, state, q, now)
    except Exception as e:
        print("Aktarım işleri:", e)
    _JOBS["out"] = (Xc, q.items)


def quiesce(timeout=90):
    """Yeniden başlamadan önce: süren aktarım işi bitsin (yarım kalan SOL/USDT gönderimi tekrar edilmesin)."""
    th = _JOBS.get("t")
    if th and th.is_alive():
        cevir.S["stop"] = True  # limit emrin dolması beklenmez: iptal edilir, kalan piyasa emriyle biter
        th.join(timeout)
        if not th.is_alive():  # hâlâ sürüyorsa yeni limit emir de beklemesin; sonraki iş turu başlarken sıfırlanır (step)
            cevir.S["stop"] = False


def _track(X):
    """Her aktarımın aşama geçmişi: aşama ya da durum yazısı her değiştiğinde zamanıyla eklenir (uygulamada adım adım
    görünür). Bütün yönler (TR, Global, KASA) için aynı yerden tutulur."""
    now = int(time.time() * 1000)
    for j in X.get("jobs", []):
        st = j.setdefault("steps", [])
        if not st:
            st.append([j.get("ts") or now, "req", "istek alındı"])
        cur = [j.get("stage"), str(j.get("msg") or "")]
        if st[-1][1:] != cur:
            st.append([now] + cur)
            del st[:-20]


def _bot_withdrawn(X, state):
    """Masaların parasından gönderilen kısım: gönderim yapılınca o masanın bütçesinden düşülür (bir kez).
    OKX TR → Spot botu; OKX Global → Global spot masası."""
    G = state.get("gspotr")
    if G:
        gd = G.setdefault("wd_ids", [])
        for j in X["jobs"]:
            if j.get("gs_wd", 0) > 0 and j["stage"] in ("sent", "arriving", "done") and j["id"] not in gd:
                G["wd_off"] = round(G.get("wd_off", 0.0) + j["gs_wd"], 2)
                gd.append(j["id"])
                del gd[:-50]
    L = state.get("live")
    if not L:
        return
    done = L.setdefault("wd_ids", [])
    for j in X["jobs"]:
        if j.get("bot_tl", 0) > 0 and j["stage"] in ("sent", "arriving", "done") and j["id"] not in done:
            L["wd_off"] = round(L.get("wd_off", 0.0) + j["bot_tl"], 2)
            done.append(j["id"])
            del done[:-50]


def _merge_jobs(X, N):
    out = _JOBS.pop("out", None)
    if not out:
        return
    Xc, notes = out
    base = _JOBS.get("base") or {}
    ids = _JOBS.get("ids") or set()
    cur = {j["id"]: j for j in X["jobs"]}
    for j in Xc["jobs"]:
        old = cur.get(j["id"])
        if old is None:
            if j["id"] not in ids:  # yalnız iş parçacığının yeni açtığı iş (ör. kâr süpürmenin KASA adımı); budananlar geri gelmez
                X["jobs"].append(j)
        elif not (old["stage"] == "failed" and j["stage"] == "new"):  # bu arada iptal edildiyse iptal geçerli
            st = list(old.get("steps") or [])
            keep = {k: old[k] for k in ("karr",) if k in old and k not in j}  # ana turda yazılan (KASA yatırması eşleşmesi)
            old.clear()
            old.update(j)
            old.update(keep)
            have = {tuple(x[1:]) for x in st}
            old["steps"] = sorted(st + [x for x in (j.get("steps") or []) if tuple(x[1:]) not in have], key=lambda x: x[0])[-20:]
    seen = {tuple(x) for x in X.get("log", [])}
    new = [x for x in Xc.get("log", []) if tuple(x) not in seen]
    X["log"] = (new + X.get("log", []))[:60]
    for k in ("day_sum", "g_base", "fcut_d"):
        X[k] = round(float(X.get(k, 0)) + float(Xc.get(k, 0)) - float(base.get(k, 0)), 2)
    if Xc.get("used_dep"):
        X["used_dep"] = list(dict.fromkeys(list(X.get("used_dep", [])) + list(Xc["used_dep"])))[-50:]
    for a, k in notes:
        N.add(*a, **k)


def _run_jobs(X, C, cfg, state, N, now):
    """Aktarım işleri (arka planda, durumun kopyası üzerinde çalışır; sonuç ana turda birleştirilir)."""
    tr_ok = True
    if getattr(C.get("tr"), "ok", False):
        try:  # önceki oturumdan duran limit emir varsa önce iptal edilir (TL'yi tutar, boş para hesabını bozar)
            cevir.sweep(C["tr"])
            cevir.S.update(bad=0.0, told=False)
        except Exception as e:
            print("Aktarım: duran çevirme emri kontrol edilemedi:", type(e).__name__)
            cevir.S["bad"] = cevir.S.get("bad") or now
            tr_ok = now - cevir.S["bad"] > 900  # hep okunamıyorsa aktarımlar sonsuza dek beklemez: her iş kendi emirlerini kimliğiyle sorar
            if tr_ok and not cevir.S.get("told"):
                cevir.S["told"] = True
                N.add("alerts", "OKX TR'de duran emir kontrol edilemedi", "TL ↔ USDT çevirme emirleri 15 dakikadır okunamıyor. OKX TR'de açık USDT-TRY emri varsa iptal et.", 4, ["warning"])
    for job in X["jobs"]:
        if job["stage"] in ("done", "failed"):
            continue
        if desk_late(job, now):
            job.update(stage="failed", msg=f"15 dakikada gönderilemedi, para {'masaya dönüyor' if job.get('pull') else 'Global fon hesabında'} · son durum: {str(job.get('msg') or '')[:160]}")
            _note(X, f"Aktarım başarısız: {job['msg']}")
            N.add("money", "Aktarım başarısız", job["msg"][:200], 4, ["warning"])
            continue
        if job["dir"] in MEME_DIRS:
            try:
                from . import meme_aktar
                if (job["stage"] == "new" and not (pct_of(job) and not job.get("pct_ok"))
                        and X.get("day_sum", 0) + job["amt"] > float(cfg["daily_max"])):
                    job["msg"] = f"günlük sınır ({cfg['daily_max']:g} USDT) dolu; yarın gönderilecek"
                    continue
                if job["stage"] == "new":
                    # "hepsini gönder"de tutar cüzdandaki SOL'a göre sonradan belirlenir: günlük sınırdan kalan pay
                    # işe yazılır, gönderim onu aşamaz
                    job["cap"] = round(float(cfg["daily_max"]) - float(X.get("day_sum", 0)), 2)
                meme_aktar.run(job, X, C, N, _note, state)
            except Exception as e:
                if ((job["stage"] == "sent" and "reddetti" not in str(e) and "ulaşmadı" not in str(e))
                        or ((job.get("ordId") or job.get("clOrd") or job.get("mv") or job.get("wd_ts"))
                            and (not isinstance(e, RuntimeError) or str(e)[:5] in BUSY))):  # "meşgul" yanıtı ret değildir
                    # ağ hatası: SOL alındıysa, alım emri ya da hesap içi aktarım gönderilmiş olabilirse iş bırakılmaz, tekrar denenir
                    job["msg"] = f"kontrol edilemedi, tekrar denenecek: {str(e)[:120]}"
                else:
                    job.update(stage="failed", msg=str(e)[:300])
                    _note(X, f"Aktarım başarısız: {job['msg']}")
                    N.add("money", "Aktarım başarısız", job["msg"][:200], 4, ["warning"])
            continue
        if job["dir"] not in ROUTES:
            job.update(stage="failed", msg="bilinmeyen aktarım yönü")
            continue
        src, addr, dest = ROUTES[job["dir"]]
        ex = C[src]
        try:
            if not ex.ok:
                raise RuntimeError(f"{NAMES[src]} anahtarı tanımlı değil")
            if not tr_ok and (src == "tr" and job["stage"] == "new" or dest == "tr" and job["stage"] != "new"):
                job["msg"] = "OKX TR'deki çevirme emri kontrol ediliyor; birazdan sürecek"
                continue
            if job["stage"] == "new":
                if job.get("hold"):
                    continue  # bu turda açıldı: kayıt diske yazılmadan gönderilmez (bkz. _split_step)
                pct = pct_of(job)
                # src bot: masa nakdi yüzdeye girer, bütçe düşüşü botun kendisi yapar. 60 sn bırakma beklenmez.
                if pct and job.get("rel") and job.get("src") != "bot" and not job.get("pct_ok") and now * 1000 - float(job.get("ts") or 0) < 60_000:
                    job["msg"] = "Global spot boştaki nakdini bırakınca gönderilir"
                    continue
                if pct and not job.get("pct_ok") and not job.get("net_ts"):
                    # %25 / %50 / Hepsi: tutar şimdi, canlı boş bakiyeden (uygulamadaki tahmin değil)
                    cap = None if job.get("link") else float(cfg["daily_max"]) - float(X.get("day_sum", 0))
                    use_desk = job.get("src") == "bot"
                    if src == "g":
                        free0 = g_fund_free(ex) + g_trade_free(ex)
                        free = free0 + (_desk_idle_g(state) if use_desk else 0.0) - (ex.chain()[1] if dest is None else 0.0)
                    else:
                        r = _rate()
                        free_tl = max(0.0, _free_tr(ex, state))
                        if use_desk:
                            free_tl += max(0.0, float((state.get("live") or {}).get("cash") or 0))
                        free = (free_tl - 1) / (r * 1.006) - (ex.chain()[1] if dest is None else 0.0)
                        free0 = free
                    job["amt"] = pct_amt(free, pct, cap)
                    job["pct_ok"] = 1
                    if pct == 100 and src == "tr" and job["amt"] >= free - 0.02 and not _locked_tr(ex):
                        job["hep"] = int(now * 1000)  # o anda OKX TR'deki bütün para (sınıra takılmadı, kilitli para yok): bkz. _hand_all
                    if use_desk and src == "g":
                        job["gs_wd"] = round(max(0.0, job["amt"] - max(0.0, free0)), 2)
                    if use_desk and src == "tr":
                        job["bot_tl"] = round(max(0.0, job["amt"] * _rate() - max(0.0, _free_tr(ex, state))), 2)
                    if job["amt"] < 1:
                        raise RuntimeError(f"{NAMES[src]}'de boşta gönderilecek para yok ({max(0.0, free):.2f} USDT)")
                    for nx in X["jobs"]:
                        if job.get("next") and nx.get("id") == job["next"] and nx.get("stage") == "new":
                            nx["amt"] = job["amt"]  # zincirin sonraki adımı (TR → Global → Simya) aynı tutarı bekler
                    _note(X, f"{NAMES[src]} → {NAMES[dest]}: %{pct} = {job['amt']:.2f} USDT (canlı boş bakiyeden)")
                if job["amt"] < 1:
                    raise RuntimeError("tutar çok küçük")
                if job.get("net_ts"):
                    # önceki gönderimde bağlantı hatası oldu: para gitmiş olabilir. Önce borsaya sorulur (boş para / sınır
                    # denetimi gönderilmiş parayı "yok" sanıp işi bekletmesin ya da başarısız saymasın)
                    if now - float(job["net_ts"]) < NET_WAIT:
                        job["msg"] = "bağlantı hatası sonrası borsanın kaydı bekleniyor"
                        continue
                    done = _already(ex, job, X)
                    if done is None:
                        job["msg"] = "gönderim kontrolü yapılamadı; tekrar denenecek"
                        continue
                    if done:
                        continue
                    job.pop("net_ts", None)  # borsada yok: gönderilmemiş, olağan akışla yeniden denenir
                if not job.get("link") and X.get("day_sum", 0) + job["amt"] > float(cfg["daily_max"]):
                    job["msg"] = f"günlük sınır ({cfg['daily_max']:g} USDT) dolu; yarın gönderilecek"
                    if now * 1000 - job["ts"] > 3 * 86400_000:
                        raise RuntimeError("3 gün içinde günlük sınır açılmadı")
                    continue
                auto = job.get("src") == "split"  # otomatik bölüştürme: Spot botunun parasına hiçbir ayarda dokunulmaz
                # İstek "bos" derse ayar açık olsa da bu aktarımda masa parasına dokunulmaz (penceredeki düğme geçerli).
                # "bot" derse ayar kapalı olsa da bu aktarımda kullanılır. Ayar, pencerenin ilk hâlidir.
                use_bot = use_bot_money(job, auto)
                if src == "tr" and use_bot and "bot_tl" not in job:
                    # Ayarlar → Aktarım → "Botun parasını kullan": boş para yetmezse eksik kısım Spot botunun nakdinden
                    # alınır; gönderilince botun bütçesi o kadar düşer (kâr/zarar sayılmaz)
                    job["bot_tl"] = round(max(0.0, job["amt"] * _rate() - max(0.0, _free_tr(ex, state))), 2)
                if (src == "tr" and not auto and not use_bot and ex.funding("USDT", total=True) < job["amt"] - 0.01
                        and _free_tr(ex, state) < job["amt"] * _rate() * 0.97):
                    job["msg"] = "TR'de boşta yeterli para yok (botun parasına dokunulmaz); bekleniyor"
                    if now * 1000 - job["ts"] > 86400_000:
                        raise RuntimeError("24 saat içinde boş para oluşmadı")
                    continue
                if now - float(job.get("net_ts") or 0) < NET_WAIT:
                    # bağlantı hatasından hemen sonra borsanın çekim geçmişi gönderimi henüz göstermeyebilir: kayıt
                    # oturana kadar beklenir (yoksa "gönderilmemiş" sanılıp ikinci kez gönderilebilirdi)
                    job["msg"] = "bağlantı hatası sonrası borsanın kaydı bekleniyor"
                    continue
                done = _already(ex, job, X)
                if done is None:
                    job["msg"] = "gönderim kontrolü yapılamadı; tekrar denenecek"
                    continue
                if done:
                    continue
                if auto and ex.funding("USDT", total=True) < job["amt"] - 0.01:
                    # Yalnız boştaki para gider. TL yatırmasında çevirme payı (%0,6 + 1 TL, _prepare ile aynı) da boştaki
                    # paradan karşılanmalı; kur oynayıp sığmıyorsa tutar sığacak kadar (en çok %10) küçültülür, daha az
                    # boş para varsa beklenir (yatırılan para başka yerde kullanılmış).
                    free, r = _free_tr(ex, state), _rate()
                    conv = bool((job.get("dep") or {}).get("tl"))
                    if free < job["amt"] * r * (1.006 if conv else 1.0) + (1 if conv else 0):
                        fit = math.floor(max(0.0, free - 1) / (r * 1.006) * 100) / 100
                        if fit >= max(1.0, job["amt"] * 0.9):
                            job["amt"] = fit
                        else:
                            job["msg"] = "TR'de boşta yeterli para yok (botun parasına dokunulmaz); bekleniyor"
                            if now * 1000 - job["ts"] > 86400_000:
                                raise RuntimeError("24 saat içinde boş para oluşmadı")
                            if _short(job, now) < SPLIT_SHORT_S:
                                continue
                            # 10 dk'dır eksik. Para kilitliyse yerindedir, beklenir. Bir kısmı gitmişse kalanı gider. Hiç yoksa iş kapanır:
                            # uzun beklerse sonradan gelen başka parayı götürürdü
                            whole = free + sum((ex.funding(c, total=True) - ex.funding(c)) * k for c, k in (("USDT", r), ("TRY", 1.0)))
                            if whole >= job["amt"] * r * 0.97:
                                continue
                            if fit >= (SIM_MIN if cfg.get("auto_split") == "simya" else SPLIT_MIN):
                                job["amt"] = fit
                            else:
                                job.update(stage="failed", msg=f"iptal edildi: {GONE}")
                                _tr_back(ex, job)
                                continue
                    _short_off(job)
                need = job["amt"] + (ex.chain()[1] if dest is None else 0)
                if not _prepare(ex, src, need, job, X, state):
                    if pct and src == "g" and not job.get("mv") and not job.get("locked") and not job.get("pull"):
                        job.pop("pct_ok", None)  # boş tutar arada azaldı (para taşınmadı): %'li tutar canlı bakiyeden yeniden hesaplanır
                    if now * 1000 - job["ts"] > ((float(job["pull_ts"]) * 1000 - job["ts"] if job.get("pull_ts") else 0) + DESK_LATE * 1000 if job.get("desk") else 7 * 86400_000 if job.get("locked") else 86400_000):
                        raise RuntimeError(job["msg"])  # masadan gönderimde para Fon'da bekletilmez: 15 dk'da gidemezse masaya döner
                    continue
                _send(ex, src, addr, dest, job["amt"], job, X)
            else:
                _poll(C, job, X, N)
        except Exception as e:
            if job["stage"] in ("sent", "arriving") and "reddetti" not in str(e):
                job["msg"] = f"kontrol edilemedi, tekrar denenecek: {str(e)[:120]}"  # para yolda; iş bırakılmaz
                continue
            if job["stage"] == "new" and (_net_err(e) or str(e)[:5] in BUSY and now * 1000 - job["ts"] < 86400_000):
                # Bağlantı hatası: gönderim isteği borsaya ulaşmış olabilir. İş "başarısız" sayılmaz (kullanıcı yeniden
                # isteyip iki kez göndermesin); bir sonraki kontrolde borsadaki kayıtla (clientId) karşılaştırılır:
                # gönderildiyse "gönderildi" olur, gönderilmediyse yeniden denenir. Yanıtsız istekte işin yaşına bakılmaz (1.261.0):
                # çekim kilidi yüzünden bir günden uzun beklemiş işte de para gitmiş olabilir, "olmadı" denmez.
                job["msg"] = f"bağlantı hatası; gönderim kontrol edilip tekrar denenecek: {str(e)[:100]}"
                job["net_ts"] = now
                continue
            job.update(stage="failed", msg=str(e)[:300])
            if job["stage"] == "failed" and src == "tr" and ex.ok:
                _tr_back(ex, job)
            if job["stage"] == "failed" and src == "g" and ex.ok:
                _g_take_back(ex, job, X)
            _note(X, f"HATA {NAMES[src]} → {NAMES[dest]} {job['amt']} USDT: {job['msg']}")
            N.add("alerts", "Aktarım yapılamadı", f"{NAMES[src]} → {NAMES[dest]} {job['amt']} USDT: {job['msg']}", 5, ["warning"])


# ---------- otomatik bölüştürme ----------
# Karar (08.12): bankadan OKX TR'ye yatırılan yeni para kendiliğinden bölüştürülür: yarısı Futures, yarısı Global spot.
#
# Ne "yatırma" sayılır (yalnız bunlar tetikler):
#   * money.py'nin onaylanmış "Para yatırıldı" kaydı (borsanın kendi kimliğiyle: dep:<depId> / bill:<billId>),
#   * TL (banka) ya da zincirden gelen USDT (işlem kodu olan yatırma; ör. KASA'dan OKX TR'ye),
#   * özellik açıldıktan (on_ts) sonra gelmiş olan.
#   Tetiklemez: OKX iç transferi (botun Global → TR dönüşü dahil), botun g2tr işine eşleşen yatırma, satış geliri,
#   hesaplar arası aktarma, bakiye farkından sezilen değişiklik, özellik açılmadan önceki yatırmalar.
# Akış (yeni yol yok): tr2g işi (src "split") → _prepare TL'yi USDT'ye çevirir → OKX iç transferi → Global fon hesabı →
#   iş "done" olunca tutarın yarısı fut, yarısı gs toplamına yazılır. Global spot payı fon hesabında ona ayrılır
#   (gspot._budget: nakit ve başlangıç birlikte artar); Futures payını kendi eşitlemesi fon hesabından işlem hesabına
#   geçirir (kaldirac_gercek._sync: funded ve gün başı birlikte artar). İkisinde de kâr/zarar değişmez.
# Güvenlik:
#   * Spot botunun parası alınmaz: iş yalnız boştaki parayla çalışır ("botun parasını kullan" açık olsa da).
#   * Çift aktarım yok: işin kimliği yatırma kimliğinden türetilir, gönderimden önce borsaya bu kimlikle sorulur
#     (_already); iş açıldığı turda gönderilmez (kayıt önce yazılır); yeniden deneme aynı kimlikle yapılır.
#   * Günlük aktarım sınırı geçerlidir; SPLIT_MIN altı bekler; aynı anda tek bölüştürme işi yürür.
#   * Yatırma masalar kapalıyken bekler. Bu arada para elle gönderilir, çekilir ya da Spot'a verilirse bekleyen kayıt düşer
#     (_split_true_up, 1.261.0); yoksa masa açılınca çoktan gitmiş para için ikinci iş açılır, sonradan gelen parayı götürürdü.
#   * Hata: para OKX TR'de kalır; SPLIT_TRIES kez (saat arayla) denenir, sonra bırakılır (elle Kasalar › Aktar).
# Bütçe (ayar dosyasını bot yazamaz): eklenen tutar kayıtta (fut / gs toplamı) durur.
#   etkin bütçe = ayardaki bütçe + (toplam − ayardaki add_fold)        [Global spot'ta ayrıca − wd_off]
#   * Kullanıcı Ayarlar'da bütçeyi elle değiştirirse yalnız "ayardaki" kısım değişir; eklenen korunur
#     (ayar 30 → 40 ise etkin bütçe de 10 artar). Ayar ekranı etkin bütçeyi alanın altında gösterir.
#   * Uygulama bütçeyi etkin bütçeden yeniden yazdığında (Kasalar'da Futures ↔ Global, Eşleştir) yazdığı tutar yeni
#     toplamdır; o ana kadar eklenen toplamı add_fold olarak yanına yazar. Araya yeni yatırma girerse o yine eklenir.
#   * Zarar sınırı (max_loss) bütçeyle aynı oranda büyür (gspot._with_add, kaldirac_gercek._with_add).
#   * Masa zarar sınırında durmuşsa pay Global fon hesabında bekler; yeniden başlatma elle kalır.
# Kayıt (state["xfer"]["split"], şifreli):
#   on_ts   özelliğin açıldığı an (ms); bundan önceki yatırmalar tetiklemez
#   ids     işlenmiş yatırma kimlikleri (aynı yatırma iki kez sayılmaz) · sigs: kaynaklar arası eş (tutar+zaman)
#   pend    bekleyen yatırmalar [{key, ccy, amt, ts}] (küçük tutar birikir)
#   job     süren aktarım işinin kimliği (aynı anda tek iş) · done: masalara eklenmiş iş kimlikleri
#   fut/gs  masalara bugüne kadar eklenen toplam (USDT) · hist: son bölüştürmeler


def _split(X):
    sp = X.setdefault("split", {})
    for k, v in (("fut", 0.0), ("gs", 0.0), ("pend", []), ("ids", []), ("sigs", []), ("done", []), ("hist", [])):
        sp.setdefault(k, type(v)() if isinstance(v, list) else v)
    return sp


def split_add(state, S, desk):
    """Otomatik bölüştürmeyle masaya eklenmiş, ayardaki bütçeye henüz katılmamış tutar (USDT). desk: "fut" | "gs".
    Uygulama bütçeyi kendisi yeniden yazdığında (Kasalar'da aktarım, Eşleştir) yazdığı tutar etkin bütçedir; o ana
    kadarki toplamı "add_fold" olarak yanına yazar, bot yalnız ondan sonra eklenenleri üstüne koyar."""
    try:
        sp = ((state.get("xfer") or {}).get("split")) or {}
        total = float(sp.get(desk) or 0)
        fold = float(((S.get("lev" if desk == "fut" else "gspot") or {}).get("add_fold")) or 0)
        return round(max(0.0, total - max(0.0, fold)), 2)
    except (TypeError, ValueError, AttributeError):
        return 0.0


def _fmt_tl(v):
    return f"{v:,.0f}".replace(",", ".")


def _split_id(items):
    """İşin kimliği yatırma kimliklerinden türetilir: kayıt geri dönse de (oturum değişimi) aynı yatırma aynı kimlikle
    istenir, borsa o kimliği daha önce gördüyse ikinci kez göndermez (_already)."""
    return "as" + hashlib.sha1("|".join(sorted(str(i["key"]) for i in items)).encode()).hexdigest()[:28]


def _split_take(sp, dep, X):
    """Yatırma kaydı bölüştürmeyi tetikler mi? Yalnız dışarıdan gelen gerçek yeni yatırma: TL (banka) ya da zincirden
    gelen USDT (ör. KASA). OKX iç transferi (botun Global → TR dönüşü dahil) asla tetiklemez."""
    key, ccy = str(dep.get("key") or ""), dep.get("ccy")
    try:
        amt, ts = float(dep.get("amt") or 0), int(dep.get("ts") or 0)
    except (TypeError, ValueError):
        return False
    if not key or key in sp["ids"] or amt <= 0:
        return False
    sp["ids"] = (sp["ids"] + [key])[-300:]
    if ts < sp.get("on_ts", 0) or ccy not in ("TRY", "USDT"):
        return False  # özellik açılmadan önceki yatırma / başka para birimi
    if ccy == "USDT":
        if not dep.get("ext"):
            return False  # iç transfer ya da kaynağı bilinmeyen kayıt: botun kendi geri dönüşü olabilir
        if dep.get("dep") and (dep["dep"] in X.get("used_dep", []) or any(j.get("depId") == dep["dep"] for j in X.get("jobs", []))):
            return False
        if any(j.get("dir") == "g2tr" and j.get("stage") in ("sent", "arriving", "done") and abs(float(j.get("amt") or 0) - amt) < 0.02
               and ts >= (j.get("sent_ts") or j.get("ts") or 0) - 120_000 and ts - (j.get("sent_ts") or j.get("ts") or 0) < 6 * 3600_000
               for j in X.get("jobs", [])):
            return False  # botun Global → TR aktarımının TR'ye düşen kaydı
    # Aynı yatırma iki kaynakta ayrı kimlikle görünebilir (yatırma listesi "dep:", hesap hareketi "bill:"): tutar ve
    # zaman aynıysa ikincisi sayılmaz. Aynı kaynaktan gelen iki ayrı yatırma (kimlikleri farklı) ikisi de sayılır.
    pre = key.split(":")[0]
    if any(s[0] == ccy and abs(s[1] - amt) < 0.006 and abs(s[2] - ts) < 600_000 and s[3] != pre for s in sp["sigs"]):
        return False
    sp["sigs"] = (sp["sigs"] + [[ccy, amt, ts, pre]])[-60:]
    return True


def desk_split(rest, gs_live, mode, fut_live=True):
    """Yeni yatırmanın masalara dağılımı (USDT). "simya": tamamı Simya. "split": yalnız yeni alıma açık
    (yenileyicisi geçen / elle yönetilen) masalara gider. İkisi de kapalıysa tutar masalara yazılmaz
    (para Global fonda / OKX TR'de nakit kalır). Simya payı bu işlevden önce ayrılır."""
    rest = round(max(0.0, float(rest)), 2)
    if mode == "simya":
        return {"fut": 0.0, "gs": 0.0, "simya": rest}
    if not gs_live and not fut_live:
        return {"fut": 0.0, "gs": 0.0, "simya": 0.0}
    if not gs_live:
        return {"fut": rest, "gs": 0.0, "simya": 0.0}
    if not fut_live:
        return {"fut": 0.0, "gs": rest, "simya": 0.0}
    fut = math.floor(rest * 50) / 100
    return {"fut": fut, "gs": round(rest - fut, 2), "simya": 0.0}


def _desk_live(S, desk):
    """Otomatik bölüştürme için masa açık mı."""
    S = S or {}
    if desk == "gs":
        g = S.get("gspot") or {}
        return g.get("on", True) is not False
    if desk == "fut":
        lv = S.get("lev") or {}
        if lv.get("on", True) is False:
            return False
        return lv.get("hold") is not True
    return True


GONE = "bu para OKX TR'de boşta yok; başka yere gönderilmiş ya da kullanılmış"
GONE_HAND = "bu para elle gönderildi"


def _hand_all(X, val, ts):
    """Yatırma bize bildirildikten (ts, ms) sonra elle istenen "Hepsi" OKX TR'deki bütün parayı götürdü mü? val: yatırmanın
    USDT karşılığı. Yalnız gerçekten gönderilmiş iş ve o an duran paranın tamamını alan tutar (hep: hesaplandığı an) sayılır."""
    return any(j.get("hep") and j.get("src") != "split" and ROUTES.get(j.get("dir"), ("",))[0] == "tr"
               and j.get("stage") in ("sent", "arriving", "done") and float(j["hep"]) >= ts
               and float(j.get("amt") or 0) >= val * 0.97 for j in X["jobs"])


def _born(i):
    """Yatırmanın kesin olarak hesapta göründüğü an (ms): borsanın ts'i kaydın açıldığı andır, para saatler sonra açılabilir."""
    return max(float(i.get("ts") or 0), float(i.get("at") or 0) * 1000)


def _short(o, now, gap=180):
    """Eksik okuma sayacı: ne kadar süredir KESİNTİSİZ eksik (sn). Arada gap'ten uzun okumasız süre varsa (bot kapalıydı) baştan sayar."""
    if not o.get("short") or now - float(o.get("short_at") or 0) > gap:
        o["short"] = now
    o["short_at"] = now
    return now - float(o["short"])


def _short_off(o):
    o.pop("short", None)
    o.pop("short_at", None)


def _split_true_up(X, sp, now, r):
    """Bekleyen yatırmaları OKX TR'de gerçekten duran boş parayla uzlaştırır. Kayıt yalnız aşağı iner: sonradan gelen para
    (ör. Global → TR dönüşü) gitmiş bir yatırmanın yerine geçmez. Tek ya da kısa süreli eksik okuma silmez: eksik
    SPLIT_SHORT_S boyunca her okumada sürmelidir (o arada elle gönderim yapıldıysa 1 dk yeter).
    Dönüş: şimdi yeni iş açılabilir mi."""
    val = lambda i: float(i["amt"]) * (r if i["ccy"] == "USDT" else 1.0)  # TL
    left = []
    for i in sp["pend"]:
        same = [x for x in sp["pend"] if x["ts"] <= i["ts"]]  # o ana kadar bekleyenlerin toplamı birlikte gitmiş olmalı
        if not _hand_all(X, sum(map(val, same)) / r, _born(i)):
            left.append(i)
    if len(left) < len(sp["pend"]):
        sp["pend"] = left
        _note(X, f"Bekleyen yatırma bölüştürülmeyecek: {GONE_HAND}")
    if not sp["pend"]:
        _short_off(sp)
        return False
    free, at = X.get("free_all_tl"), float(X.get("free_at") or 0)
    born = max(float(i.get("at") or 0) for i in sp["pend"])
    if free is None or at <= born or now - at > 300:
        # Bakiye yatırmadan sonra (ya da son 5 dk'da) okunmadı. Yeni gelen yatırma beklemez (iş gönderimden önce bakiyeye kendisi bakar);
        # uzun süre beklemiş olanın parası gitmiş olabilir: okunmadan iş açılmaz.
        return not sp.get("short") and all(now - float(i.get("at") or 0) < SPLIT_SHORT_S for i in sp["pend"])
    job = next((j for j in X["jobs"] if j["id"] == sp.get("job") and j["stage"] == "new"), None) if sp.get("job") else None
    have = max(0.0, float(free) - (float(job["amt"]) * r if job else 0.0))  # süren bölüştürmenin parası bekleyenlere sayılmaz
    if have >= sum(map(val, sp["pend"])) * 0.97 - 1:
        _short_off(sp)
        return True
    dur = _short(sp, at)
    sent = any(j.get("src") != "split" and ROUTES.get(j.get("dir"), ("",))[0] == "tr" and j.get("stage") in ("sent", "arriving", "done")
               and float(j.get("sent_ts") or 0) >= (float(sp["short"]) - 120) * 1000 for j in X["jobs"])  # eksik bu gönderimle başladı
    if dur < (60 if sent else SPLIT_SHORT_S):
        return False
    keep = []  # para ayırt edilemez: en yeni yatırmalar durur, eskiler düşer
    for i in sorted(sp["pend"], key=lambda x: -x["ts"]):
        v = min(val(i), have)
        if v >= r:  # 1 USDT'den küçük artık tutulmaz
            keep.append({**i, "amt": i["amt"] if v >= val(i) else math.floor(v / (r if i["ccy"] == "USDT" else 1.0) * 100) / 100})
        have -= v
    sp["pend"] = keep[::-1]
    _short_off(sp)
    _note(X, f"Bekleyen yatırma bölüştürülmeyecek: {GONE}" if not keep else "Bekleyen yatırmanın bir kısmı bölüştürülmeyecek: " + GONE)
    return bool(keep)


def _split_where(X, job, now):
    """Yapılmayan bölüştürmede para nerede: yalnız bilinen yazılır (bakiye okunmadıysa "OKX TR'de kaldı" denmez)."""
    msg = str(job.get("msg") or "")
    if GONE_HAND in msg:
        return GONE_HAND
    if GONE in msg:
        return GONE
    free, r = X.get("free_all_tl"), float(X.get("usdtry") or 0)
    if free is None or r <= 0 or now - float(X.get("free_at") or 0) > 300:
        return "para gönderilmedi"
    return "para gönderilmedi, OKX TR'de duruyor" if float(free) >= float(job["amt"]) * r * 0.97 - 1 else GONE


def _split_step(X, state, cfg, C, N, now, busy, S=None):
    """Yeni yatırmaları sıraya alır, sıradakini tr2g işi olarak açar, Global'e ulaşan işi iki masaya böler."""
    sp = _split(X)
    on = cfg.get("auto_split") in ("split", "simya")
    mem = state.get("money") or {}
    deps = mem.pop("deps", None) or []
    if on and not sp.get("on_ts"):
        sp["on_ts"] = int(now * 1000)
        _note(X, "Otomatik bölüştürme açık: bundan sonra OKX TR'ye yatırılan para "
                 + ("Simya'ya gider" if cfg.get("auto_split") == "simya" else "Global spot masasına gider (masa kapalıysa fonda nakit kalır)"))
    elif not on and sp.get("on_ts"):
        sp.pop("on_ts", None)
        if sp["pend"]:
            _note(X, "Otomatik bölüştürme kapatıldı: bekleyen yatırmalar gönderilmeyecek")
        sp["pend"] = []
        _short_off(sp)
    for d in deps:
        if on and isinstance(d, dict) and _split_take(sp, d, X):
            sp["pend"].append({"key": str(d["key"]), "ccy": d["ccy"], "amt": float(d["amt"]), "ts": int(d.get("ts") or 0), "at": now})
            del sp["pend"][:-40]
    # 1) süren iş
    jid = sp.get("job")
    job = next((j for j in X["jobs"] if j["id"] == jid), None) if jid else None
    if jid and job is None:
        sp["job"] = None  # iş listeden çıkmış (temizlik): para olduğu yerde, yeniden istenmez
    elif job and not on and not busy and job["stage"] == "new" and not job.get("net_ts") and not str(job.get("msg") or "").startswith(_UNSURE):
        # Özellik kapatıldı, iş henüz gönderilmedi: gönderilmez (para OKX TR'de kalır). Gönderilmiş / sonucu belirsiz iş
        # sürer: yoldaki para masalara yazılır.
        job.update(stage="failed", msg="iptal edildi: otomatik bölüştürme kapatıldı")
        sp["job"] = None
        _note(X, "Otomatik bölüştürme kapatıldı: gönderilmemiş aktarım durduruldu")
    elif (job and not busy and job["stage"] in ("new", "failed") and not job.get("net_ts") and not str(job.get("msg") or "").startswith(("iptal edildi",) + _UNSURE)
          and _hand_all(X, float(job["amt"]), float((job.get("dep") or {}).get("born") or job["ts"]))):
        # İş beklerken kullanıcı bütün boş parayı elle gönderdi: bu yatırma için gönderilecek para kalmadı
        job.update(stage="failed", msg=f"iptal edildi: {GONE_HAND}")
        sp["job"] = None
        _note(X, f"Bölüştürme yapılmadı: {GONE_HAND}")
    elif job and job["stage"] == "done" and jid not in sp["done"]:
        got = float(job.get("got") or job["amt"])
        gs_live = S is None or _desk_live(S, "gs")
        fut_live = S is None or _desk_live(S, "fut")
        mode = "simya" if cfg.get("auto_split") == "simya" else "split"
        # Simya payı (açıksa, yalnız "split"): Global'e ulaşan tutarın yüzdesi önce ayrılır, kalan eskisi gibi bölünür.
        # "simya"da tutarın tamamı Simya'ya gider; pay ayrıca ayrılmaz (aynı para iki kez gitmesin).
        pay = 0.0 if mode == "simya" else _mpay_take(X, cfg, got, "job:" + jid)
        parts = desk_split(round(got - pay, 2), gs_live, mode, fut_live)
        fut, gs, sim = parts["fut"], parts["gs"], parts["simya"]
        sp["fut"], sp["gs"] = round(sp["fut"] + fut, 2), round(sp["gs"] + gs, 2)
        sp["done"] = (sp["done"] + [jid])[-100:]
        sp["job"] = None
        dep = job.get("dep") or {}
        src = " + ".join(x for x in (f"{_fmt_tl(dep['tl'])} TL" if dep.get("tl") else "", f"{dep['usdt']:.2f} USDT" if dep.get("usdt") else "") if x) or f"{got:.2f} USDT"
        if mode == "simya":
            text = f"{src} yatırıldı → Simya {sim:.2f} USDT"
            job["msg"] = f"Simya'ya aktarılacak: {sim:.2f} USDT (Simya birikimine yazıldı)"
        else:
            if not fut_live and not gs_live:
                text = f"{src} yatırıldı → masalara yazılmadı (Global yeni alıma kapalı); para fonda nakit"
                job["msg"] = "bölüştürülmedi: açık masa yok, para fonda duruyor"
            else:
                text = f"{src} yatırıldı → Futures {fut:.2f} USDT, Global {gs:.2f} USDT" + (f", Simya payı {pay:.2f} USDT" if pay else "")
                job["msg"] = f"bölüştürüldü: Futures {fut:.2f} · Global spot {gs:.2f} USDT" + (f" · Simya payı {pay:.2f} USDT" if pay else "")
        sp["hist"] = (sp["hist"] + [{"ts": int(now * 1000), "tl": dep.get("tl", 0), "usdt": dep.get("usdt", 0), "fut": fut, "gs": gs,
                                     **({"mp": pay} if pay else {}), **({"simya": sim} if sim else {})}])[-10:]
        _note(X, ("Simya'ya ayrıldı: " if mode == "simya" else "Bölüştürüldü: ") + text)
        N.add("money", "Yatırılan para Simya'ya ayrıldı" if mode == "simya" else "Yatırılan para bölüştürüldü",
              text + (". Global fon hesabından SOL olarak gidecek." if mode == "simya" else ". Masaların bütçesi o kadar arttı; kâr/zarar sayılmaz."), 4, ["moneybag"])
        if sim >= 0.01:
            # 1.178.0: Simya'ya gidecek para Simya payı birikimine yazılır (tek kuyruk): MPAY_MIN'i ya da borsanın en az
            # SOL çekimini geçince tek g2m işiyle gider; küçük yatırmalar boşa düşmez, birikip gider
            _mpay_add(X, sim, "simya:" + jid)
    elif job and job["stage"] == "failed" and not busy:
        n = int(job.get("tries") or 1)
        if str(job.get("msg") or "").startswith("iptal edildi") or n >= SPLIT_TRIES or not on:
            sp["job"] = None
            if GONE in str(job.get("msg") or ""):
                N.add("money", "Yatırma bölüştürülmedi", GONE[0].upper() + GONE[1:] + ".", 3, ["information_source"])
            _note(X, f"Bölüştürme yapılmadı ({'özellik kapalı' if not on and n < SPLIT_TRIES else 'iptal edildi' if n < SPLIT_TRIES else f'{n} denemede olmadı'}): {_split_where(X, job, now)}")
        elif now * 1000 - job.get("fail_ts", 0) >= 3600_000 and job.get("fail_ts"):
            # yeniden deneme AYNI kimlikle: borsa bu kimliği gördüyse (istek aslında ulaşmışsa) ikinci kez göndermez
            job.pop("fail_ts")
            job.update(stage="new", ts=int(now * 1000), tries=n + 1, msg=f"yeniden deneniyor ({n + 1}/{SPLIT_TRIES})", hold=1)
            job.pop("locked", None)
            _short_off(job)
        elif not job.get("fail_ts"):
            job["fail_ts"] = int(now * 1000)
    # 2) bekleyenler gerçekten duran parayla uzlaştırılır (masalar kapalıyken de), sonra sıradaki için yeni iş
    r = float(X.get("usdtry") or 0)
    if on and sp["pend"] and r <= 0:
        try:
            r = float(_rate())
        except Exception:
            return
    if not on or r <= 0 or not sp["pend"]:
        return
    free_ok = _split_true_up(X, sp, now, r)
    if not free_ok or sp.get("job") or not sp["pend"] or not C["g"].ok:
        return
    # 1.183.0: Global kapalıysa para OKX TR'de kalır (Spot kullanır)
    if cfg.get("auto_split") != "simya" and S is not None and not _desk_live(S, "gs") and not _desk_live(S, "fut"):
        return
    val = lambda i: i["amt"] if i["ccy"] == "USDT" else i["amt"] / r
    lim = SIM_MIN if cfg.get("auto_split") == "simya" else SPLIT_MIN  # Simya'ya giden yatırma 1 USDT'den gider
    big = next((i for i in sp["pend"] if val(i) >= lim), None)
    batch = [big] if big else []
    if not big:
        # Küçükler geliş sırasıyla, toplam SPLIT_MIN'e ulaşana kadar alınır (hepsi değil): grup her zaman aynı
        # yatırmalardan oluşur. Kayıt geri dönüp arada yeni küçük yatırma geldiyse de önceki grup aynı kimlikle istenir,
        # borsa onu tanır (_already); "hepsi birlikte" yeni bir kimlik üretip aynı parayı ikinci kez isterdi.
        acc = 0.0
        for n_, i in enumerate(sp["pend"]):
            acc += val(i)
            if acc >= lim:
                batch = list(sp["pend"][:n_ + 1])
                break
    if not batch:
        return  # küçük tutar: biriktikçe gider
    tl = round(sum(i["amt"] for i in batch if i["ccy"] == "TRY"), 2)
    usdt = round(sum(i["amt"] for i in batch if i["ccy"] == "USDT"), 2)
    # TL kısmı _prepare'in çevirme payıyla (%0,6 + 1 TL) hesaplanır: iş, yatırılandan fazlasını isteyemez
    amt = math.floor((usdt + max(0.0, tl - 1) / (r * 1.006)) * 100) / 100
    cap = float(cfg["daily_max"])
    if amt < 1:
        return
    keep = []
    if amt > cap:  # günlük sınırdan büyük yatırma: sınır kadarı şimdi, kalanı sonraki iş (ertesi gün)
        k = cap / amt
        keep = [{"key": batch[0]["key"] + "+" + c[0], "ccy": c, "amt": round(v * (1 - k), 2), "ts": batch[0]["ts"], "at": now}
                for c, v in (("TRY", tl), ("USDT", usdt)) if v * (1 - k) >= 0.01]
        tl, usdt, amt = round(tl * k, 2), round(usdt * k, 2), math.floor(cap * 100) / 100
    ids = {id(i) for i in batch}
    jid = _split_id(batch)
    sp["pend"] = [i for i in sp["pend"] if id(i) not in ids] + keep
    if jid in sp["done"] or any(j["id"] == jid for j in X["jobs"]):
        return  # bu yatırma(lar) zaten işlendi
    X["jobs"].append({"id": jid, "dir": "tr2g", "amt": amt, "src": "split", "ts": int(now * 1000), "stage": "new", "msg": "sırada",
                      "hold": 1, "tries": 1, "dep": {"tl": tl, "usdt": usdt, "keys": [i["key"] for i in batch][:10], "born": max(map(_born, batch))}})
    sp["job"] = jid
    _note(X, f"Yatırma bölüştürülecek: OKX TR → OKX Global {amt:.2f} USDT ({' + '.join(x for x in (f'{_fmt_tl(tl)} TL' if tl else '', f'{usdt:.2f} USDT' if usdt else '') if x)})")


# ---------- Simya payı ----------
# Karar (15.12): OKX TR'ye ya da OKX Global'e DIŞARIDAN gelen her yeni yatırmanın yüzdesi (xfer.meme_pct, varsayılan 10)
# Simya'ya gider; xfer.meme_on ile elle açılıp kapanır (kapalıyken hiçbir yatırmadan pay ayrılmaz, birikim gönderilmez).
#
# Ne sayılır (her yatırma bir kez; kimlik borsanın kaydından):
#   * OKX TR: otomatik bölüştürmenin saydığı yatırma (_split_take: banka TL'si, zincirden USDT; iç transfer değil).
#     Pay, TR → Global işinin SONUNDA (para Global'e ulaşınca, _split_step) ulaşan tutardan ayrılır; kalan eskisi gibi
#     masalara bölünür. Otomatik bölüştürme kapalıysa TR yatırması Global'e gitmez; ondan pay da ayrılmaz.
#   * OKX Global: zincirden gelen USDT (money.gscan "gdeps"; işlem kodu var, OKX iç transferi değil; ör. KASA'dan).
#     Kalan kısım eskisi gibi Global fon hesabında durur.
#   Sayılmaz: OKX iç transferi (botun TR ↔ Global işleri, kullanıcının uygulamadan yaptığı iç transfer), Simya'dan dönen
#   SOL, hesaplar arası aktarma, satış geliri, özellik açılmadan önceki yatırmalar, "KASA → Global → Simya" isteğinin
#   (g2m, wait, via k) beklediği yatırma (o paranın tamamı zaten Simya'ya gidiyor).
# Akış (yeni gönderim yolu yok): pay Global fon hesabında kalır ve ayrılır (MRES: Futures eşitlemesi ve elle aktarımlar
#   dokunmaz). Birikim MPAY_MIN'i (ya da borsanın en az SOL çekimini) geçince TEK g2m işi açılır (src "pay");
#   meme_aktar._g2m SOL alır, doğrulanmış Simya adresine çeker, ulaşınca masanın başlangıcına ekler (kâr sayılmaz).
# Gönderilmez, birikimde tutulur (sebep uygulamada görünür): özellik kapalı · Simya cüzdanı bağlı değil / adres tutmuyor ·
#   Global anahtarı yok · günlük aktarım sınırı dolu · önceki deneme başarısız (MPAY_RETRY sonra yeniden; art arda başarısızlıkta
#   bekleme ikiye katlanır, en çok MPAY_RETRY_MAX) · özellik kapatılınca henüz bir şey harcamamış iş de durur, tutarı birikime döner.
# Çift gönderim yok: işin kimliği birikimi oluşturan yatırma kimliklerinden + iş sayacından türetilir (kayıt geri dönse de
#   aynı kimlik; borsa çekimi clientId ile tanır), iş açıldığı turda gönderilmez (hold), aynı anda tek pay işi yürür.
#   SOL alındıktan sonra düşen işin parası birikime GERİ YAZILMAZ (USDT harcandı; SOL Global'de, elle gönderilir).
# Kayıt (state["xfer"]["mpay"], şifreli): acc birikim (USDT) · keys birikimi oluşturan kimlikler · ids sayılmış yatırmalar ·
#   job süren iş · n açılan iş sayısı · sent gönderilen toplam · why gönderilmeme sebebi · min en az gönderim · hist ·
#   stop kullanıcı pay işini iptal etti (özellik kapatılıp açılana kadar yeni iş açılmaz) ·
#   half son iş SOL alındıktan sonra düştü (uyarı; bir sonraki başarılı gönderimde silinir)


def _mpay(X):
    mp = X.get("mpay")
    if not isinstance(mp, dict):
        mp = X["mpay"] = {}
    for k, v in (("acc", 0.0), ("sent", 0.0), ("n", 0), ("keys", []), ("ids", []), ("hist", [])):
        ok = isinstance(mp.get(k), list) if isinstance(v, list) else (isinstance(mp.get(k), (int, float)) and not isinstance(mp.get(k), bool))
        if not ok:
            mp[k] = [] if isinstance(v, list) else v
    return mp


G2M_VIA = ("tr", "k", "masa")


def use_bot_money(job, auto=False):
    """Bu aktarımda masa parası kullanılır mı? Yalnız isteğin kendisi "bot" derse.
    Ayarın açık olması yetmez: penceredeki düğme kapatıldıysa istek "bos" gelir ve boştaki para gider."""
    return (not auto) and isinstance(job, dict) and job.get("src") == "bot"


def g2m_wait(r):
    """Global → Simya isteği bekleyerek mi gidecek? Dönüş: tr / k / masa, değilse boş."""
    if isinstance(r, dict) and r.get("dir") == "g2m" and r.get("wait") and r.get("via") in G2M_VIA:
        return r["via"]
    return ""


def mpay_cfg(cfg):
    """(açık mı, yüzde). Açık yalnız meme_on tam olarak True ve yüzde geçerli bir artı sayıysa; yüzde MPAY_MAX_PCT'yi aşamaz."""
    try:
        pct = float((cfg or {}).get("meme_pct") or 0)
    except (TypeError, ValueError):
        return False, 0.0
    if not math.isfinite(pct) or pct <= 0:
        return False, 0.0
    return (cfg or {}).get("meme_on") is True, min(pct, float(MPAY_MAX_PCT))


def _mpay_add(X, amt, key):
    """Simya'ya gidecek tutarı birikime yazar (otomatik bölüştürme "simya"). Aynı kimlik bir kez sayılır."""
    mp = _mpay(X)
    try:
        amt = round(float(amt), 2)
    except (TypeError, ValueError):
        return 0.0
    if not key or key in mp["ids"] or not math.isfinite(amt) or amt < 0.01:
        return 0.0
    mp["ids"] = (mp["ids"] + [key])[-300:]
    mp["acc"] = round(mp["acc"] + amt, 2)
    mp["keys"] = (mp["keys"] + [key])[-40:]
    return amt


def _mpay_take(X, cfg, amt, key):
    """Yeni yatırmadan Simya payını ayırır (birikime yazar), ayrılan tutarı döndürür. Aynı kimlik bir kez sayılır."""
    on, pct = mpay_cfg(cfg)
    mp = _mpay(X)
    try:
        amt = float(amt)
    except (TypeError, ValueError):
        return 0.0
    if not on or not key or key in mp["ids"] or not math.isfinite(amt) or amt <= 0:
        return 0.0
    mp["ids"] = (mp["ids"] + [key])[-300:]
    pay = math.floor(amt * pct + 1e-9) / 100
    if pay < 0.01:
        return 0.0
    mp["acc"] = round(mp["acc"] + pay, 2)
    mp["keys"] = (mp["keys"] + [key])[-40:]
    return pay


def reserve(state):
    """MRES'i kayıttan kurar (her tur, masalardan önce): birikim + henüz SOL'a çevrilmemiş pay işinin tutarı."""
    try:
        X = state.get("xfer") or {}
        mp = X.get("mpay") or {}
        v = float(mp.get("acc") or 0)
        for j in X.get("jobs", []):
            # "failed" + hâlâ mp["job"]: iş düştü ama _mpay_step henüz birikime geri yazmadı (iş parçacığı sürerken bekler);
            # o arada da ayrılmış kalır
            # (birikime yalnız hiçbir şey harcamamış iş döner: _mpay_step ile aynı ölçü)
            live = j.get("stage") == "new" or (j.get("stage") == "failed" and j.get("id") and j.get("id") == mp.get("job")
                                               and not (j.get("clOrd") or j.get("mv")))
            if j.get("src") == "pay" and live and not (j.get("moved") or j.get("ordId") or j.get("bought")):
                v += float(j.get("amt") or 0)
        MRES["v"] = round(max(0.0, v), 2)
        # Zincirleme aktarımın Global'e gelecek / gelmiş parası (TR → Global → KASA/Simya, KASA → Global → Simya):
        # sonraki adım gönderene kadar Futures bütçe eşitlemesi bunu fondan almaz
        h = 0.0
        for j in X.get("jobs", []):
            if j.get("stage") in ("done", "failed"):
                if j.get("dir") == "tr2g" and j.get("stage") == "done" and (j.get("then") or j.get("next")):
                    nxt = j["id"] + "k" if j.get("then") else j.get("next")
                    if not any(x.get("id") == nxt for x in X.get("jobs", [])):
                        h += float(j.get("got") or j.get("amt") or 0)  # sonraki adım henüz açılmadı
                continue
            if j.get("dir") == "g2k" and j.get("link") and j.get("stage") == "new":
                h += float(j.get("amt") or 0)
            elif j.get("dir") == "g2m" and j.get("wait") and j.get("via") in ("tr", "k") and not j.get("moved"):
                h += float(j.get("amt") or 0)
        HOLD["v"] = round(max(0.0, h), 2)
        now, out = time.time() * 1000, []
        jobs = [j for j in X.get("jobs", []) if j.get("dir") in ("g2m", "g2tr", "g2k") and j.get("src") != "pay" and not j.get("link")]
        for j in jobs:
            ts, amt = float(j.get("ts") or 0), max(0.0, float(j.get("amt") or 0))
            pulled = j.get("desk") and "pull" in j  # masadan alınmış para: iş bitene / geri dönene kadar başka masa almaz
            if pulled and j.get("stage") == "failed" and j["pull"] and j.get("gb") is None:
                out.append((ts, float(j["pull"]), True))
            if j.get("stage") == "new" and not j.get("moved") and j.get("via") not in ("tr", "k") and (pulled or now - ts < 900_000):
                out.append((ts, 1e9 if pct_of(j) and not j.get("pct_ok") else amt, True))  # "Hepsi": tutar belli olana kadar Fon'a dokunulmaz
        fail = [j for j in jobs if j.get("dir") == "g2m" and j.get("stage") == "failed" and now - float(j.get("ts") or 0) < 86400_000
                and not (j.get("bought") or j.get("ordId")) and not str(j.get("msg") or "").startswith("iptal")
                and not (j.get("desk") and j.get("pull") and j.get("gb") is None)]
        if fail:
            j = max(fail, key=lambda q: float(q.get("ts") or 0))  # yalnız sonuncusu: aynı para yeniden denenmiş olabilir
            if not any(float(q.get("ts") or 0) > float(j.get("ts") or 0) for q in jobs):
                out.append((float(j.get("ts") or 0), max(0.0, float(j.get("amt") or 0) - (float(j.get("pull") or 0) if j.get("gb") else 0.0)), False))  # masadan alınan kısım masaya döner
        WAY[:] = out
    except (TypeError, ValueError, AttributeError):
        pass  # okunamadıysa son bilinen değer kalır (ayrılan para serbest bırakılmaz)
    return MRES["v"]


def _mpay_wallet():
    """Simya cüzdanı gönderime hazır mı? (hazır, sebep)"""
    try:
        from . import meme_gercek as G
        if G._W.get("key") and (G._W.get("R") or {}).get("addr"):
            return True, ""  # anahtar ayardaki adresle eşleşmiş (meme_gercek.step)
        st = G.status()
        return False, {"tutmadı": "Simya cüzdanının adresi tutmuyor", "anahtar yok": "Simya cüzdanı bağlı değil (gizli ayar yok)",
                       "anahtar bozuk": "Simya cüzdanı bağlı değil (gizli ayar okunamıyor)"}.get(st, "Simya cüzdanı bağlı değil")
    except Exception:
        return False, "Simya cüzdanı bağlı değil"


def _mpay_wait(mp):
    """Başarısız denemeden sonra bekleme (sn): 1, 2, 4 … saat, en çok MPAY_RETRY_MAX. Her deneme yeni iş + bildirim demek;
    kalıcı bir engelde (ör. ayrılan para fon hesabından elle alınmış) saat başı yinelenmesin."""
    try:
        k = max(1, min(30, int(mp.get("fails") or 1)))
    except (TypeError, ValueError):
        k = 30
    return min(MPAY_RETRY_MAX, MPAY_RETRY * 2 ** (k - 1))


def _mpay_step(X, state, cfg, C, N, now, busy):
    """Global'e dışarıdan gelen yatırmalardan payı ayırır; biten / düşen pay işini işler; birikim yetince yeni iş açar."""
    mp = _mpay(X)
    on, pct = mpay_cfg(cfg)
    # Gönderim: Simya payı açıkken ya da yeni yatırma Simya'ya yönlendirilmişken (auto_split "simya") birikim gider
    send_on = on or cfg.get("auto_split") == "simya"
    gdeps = (state.get("money") or {}).pop("gdeps", None) or []
    if on and not mp.get("on_ts"):
        mp["on_ts"] = int(now * 1000)
        mp.pop("stop", None)  # elle iptalden sonra kapatıp açmak gönderimi yeniden başlatır
        mp.pop("fail_ts", None)  # ... ve başarısız denemelerin beklemesini sıfırlar
        mp.pop("fails", None)
        _note(X, f"Simya payı açık: bundan sonra dışarıdan yatırılan paranın %{pct:g}'i Simya'ya gider")
    elif not on and mp.get("on_ts"):
        mp.pop("on_ts", None)
        _note(X, "Simya payı kapatıldı: yeni yatırmalardan pay ayrılmaz"
                 + (f"; birikim {mp['acc']:.2f} USDT Global fon hesabında bekliyor" if mp["acc"] >= 0.01 else ""))
    waitk = any(j.get("dir") == "g2m" and j.get("wait") and j.get("via") == "k" and j.get("stage") == "new" for j in X["jobs"])
    # 1.183.2: "KASA → Global → Simya": KASA'dan gelen (zincir) yatırma bekleyen işe eşlenir; Simya adımı yalnız bu para
    # gelince yürür (Global'de zaten duran boş paraya dokunmaz). Eşlenen yatırma bir daha kullanılmaz (kdeps).
    kj = sorted([j for j in X["jobs"] if j.get("dir") == "g2m" and j.get("wait") and j.get("via") == "k"
                 and j.get("stage") == "new" and not j.get("karr")], key=lambda j: j.get("ts") or 0)
    used_k = X.setdefault("kdeps", [])
    for d in gdeps if kj else []:
        if not isinstance(d, dict) or d.get("ccy") != "USDT" or not d.get("ext"):
            continue
        k = str(d.get("key") or "")
        try:
            amt, ts = float(d.get("amt") or 0), int(d.get("ts") or 0)
        except (TypeError, ValueError):
            continue
        if not k or k in used_k:
            continue
        j = next((j for j in kj if ts >= int(j.get("ts") or 0) - 60_000 and not j.get("karr")), None)
        if j:
            j["karr"] = round(amt, 2)
            X["kdeps"] = used_k = (used_k + [k])[-100:]
    for d in gdeps:
        if not on or not isinstance(d, dict) or d.get("ccy") != "USDT" or not d.get("ext"):
            continue
        key = str(d.get("key") or "")
        try:
            amt, ts = float(d.get("amt") or 0), int(d.get("ts") or 0)
        except (TypeError, ValueError):
            continue
        if not key or key in mp["ids"]:
            continue
        if ts < mp.get("on_ts", 0) or waitk or (d.get("dep") and (d["dep"] in X.get("used_dep", []) or any(j.get("depId") == d["dep"] for j in X["jobs"]))):
            # özellik açılmadan önceki yatırma / "KASA → Global → Simya" isteğinin parası / botun kendi aktarımına eşleşmiş kayıt
            mp["ids"] = (mp["ids"] + [key])[-300:]
            continue
        pay = _mpay_take(X, cfg, amt, key)
        if pay:
            _note(X, f"Simya payı ayrıldı: OKX Global'e gelen {amt:.2f} USDT'nin %{pct:g}'i ({pay:.2f} USDT) · birikim {mp['acc']:.2f} USDT")
    # 1) süren iş
    jid = mp.get("job")
    job = next((j for j in X["jobs"] if j["id"] == jid), None) if jid else None
    if (job and not send_on and not busy and job["stage"] == "new"
            and not (job.get("moved") or job.get("ordId") or job.get("clOrd") or job.get("bought") or job.get("mv"))):
        # Özellik kapatıldı, iş henüz hiçbir şey harcamadı (ör. günlük sınırı / SOL çekiminin açılmasını bekliyor):
        # gönderilmez, tutar aşağıda birikime döner. SOL alımı başlamış iş sürer (para yarıda kalmasın).
        job.update(stage="failed", msg="iptal edildi: Simya payı kapatıldı")
    if jid and job is None:
        mp["job"] = None  # iş listeden çıkmış (temizlik): yeniden istenmez
    elif job and job["stage"] == "done":
        mp["job"] = None
        mp.pop("fails", None)
        mp["sent"] = round(mp["sent"] + float(job["amt"]), 2)
        mp["hist"] = (mp["hist"] + [{"ts": int(now * 1000), "usdt": float(job["amt"]), "sol": job.get("sol")}])[-10:]
        mp.pop("why", None)
        mp.pop("half", None)
        mp.pop("fail_ts", None)
        _note(X, f"Simya payı gönderildi: {float(job['amt']):.2f} USDT SOL olarak Simya cüzdanına ulaştı")
    elif job and job["stage"] == "failed" and not busy:
        mp["job"] = None
        amt = float(job.get("amt") or 0)
        if job.get("moved") or job.get("ordId") or job.get("clOrd") or job.get("bought") or job.get("mv"):
            # USDT harcanmış olabilir (SOL alındı / alım emri gitti): birikime geri yazılmaz, yoksa aynı para iki kez ayrılırdı
            mp["half"] = "son gönderim yarıda kaldı: alınan SOL OKX Global'de; Kasalar'dan elle gönder"
            _note(X, f"Simya payı gönderilemedi ({amt:.2f} USDT): {str(job.get('msg') or '')[:160]} · alınan SOL OKX Global'de kaldı")
            N.add("alerts", "Simya payı yarıda kaldı", f"{amt:.2f} USDT ile alınan SOL OKX Global'de duruyor: {str(job.get('msg') or '')[:160]}", 4, ["warning"])
        elif job.get("have") is not None:
            # 1.178.0: birikim fon hesabında yoktu (kullanıcı parayı elle aktarmış): eski kuyruk temizlenir. Birikime
            # yalnız fonda gerçekten duran kadar döner; gerisi silinir, aynı hata saat başı yinelenmez.
            try:
                have = max(0.0, float(job.get("have") or 0))
            except (TypeError, ValueError):
                have = 0.0
            back = round(min(amt, have), 2)
            mp["acc"] = round(mp["acc"] + back, 2)
            mp["drop"] = round(float(mp.get("drop") or 0) + amt - back, 2)
            mp.pop("fail_ts", None)
            mp.pop("fails", None)
            mp["why"] = (f"eski birikimden {amt - back:.2f} USDT silindi: para fon hesabında yoktu (elle aktarılmış)"
                         + (f"; kalan {mp['acc']:.2f} USDT fondan gönderilecek" if mp["acc"] >= 0.01 else ""))
            _note(X, f"Simya payı uzlaştırıldı: birikim {amt:.2f} → {back:.2f} USDT (fark Global fon hesabında yoktu; elle aktarılmış)")
            N.add("money", "Simya payı birikimi temizlendi", mp["why"][:200], 3, ["broom"])
        else:
            mp["acc"] = round(mp["acc"] + amt, 2)  # hiçbir şey harcanmadı: para fon hesabında, birikime döner
            mp["keys"] = ([str(k) for k in (job.get("keys") or [])] + mp["keys"])[-40:]
            mp["fail_ts"] = int(now * 1000)
            mp["fails"] = min(30, int(mp.get("fails") or 0) + 1)
            mp["why"] = str(job.get("msg") or "gönderilemedi")[:200]
            if mp["why"].startswith("iptal edildi"):
                mp["stop"] = True  # kullanıcı işi iptal etti: kendiliğinden yeniden açılmaz
            try:
                if float(job.get("need") or 0) > 0:
                    mp["min"] = round(min(1000.0, float(job["need"])), 2)  # borsanın en az SOL çekimi: birikim buna ulaşınca gider
            except (TypeError, ValueError):
                pass
            _note(X, f"Simya payı gönderilemedi, birikimde ({mp['acc']:.2f} USDT): {mp['why']}")
    _mpay_true_up(X, mp, now)
    reserve({"xfer": X})
    # 2) birikim yettiyse yeni iş
    if mp.get("job"):
        return
    amt = math.floor(mp["acc"] * 100 + 1e-6) / 100
    need = max(MPAY_MIN, float(mp.get("min") or 0))
    why = ""
    if amt < 0.01:
        mp.pop("why", None)
        return
    if not send_on:
        why = "Simya payı kapalı; birikim bekliyor"
    elif mp.get("stop"):
        why = "gönderim iptal edildi; yeniden başlatmak için Simya payını kapatıp aç"
    elif amt < need:
        extra = ". OKX Global'in en az SOL çekimi bu kadar; para fon hesabında duruyor, SOL alınmadı" if need > MPAY_MIN + 0.01 else ""
        mp["why"] = f"birikim {need:g} USDT olunca gönderilir" + extra
        return
    elif not C["g"].ok:
        why = "OKX Global anahtarı tanımlı değil"
    else:
        ok, why = _mpay_wallet()
        if ok and mp.get("fail_ts") and now * 1000 - mp["fail_ts"] < _mpay_wait(mp) * 1000:
            return  # son denemenin sebebi ekranda kalır; bekleme dolunca yeniden denenir
        if ok and float(X.get("day_sum", 0)) + amt > float(cfg["daily_max"]):
            why = f"günlük aktarım sınırı ({float(cfg['daily_max']):g} USDT) dolu; yarın gönderilir"
    if why:
        mp["why"] = why
        return
    keys = list(mp["keys"])
    jid = "mp" + hashlib.sha1(("|".join(sorted(keys)) + "#" + str(int(mp["n"]))).encode()).hexdigest()[:28]
    if any(j["id"] == jid for j in X["jobs"]):
        return  # bu birikim için iş zaten var
    X["jobs"].append({"id": jid, "dir": "g2m", "amt": amt, "src": "pay", "ts": int(now * 1000), "stage": "new", "msg": "sırada",
                      "hold": 1, "keys": keys[:10]})
    mp.update(job=jid, n=int(mp["n"]) + 1, acc=round(mp["acc"] - amt, 2), keys=[])
    mp.pop("why", None)
    mp.pop("fail_ts", None)
    reserve({"xfer": X})
    _note(X, f"Simya payı gönderiliyor: OKX Global → Simya {amt:.2f} USDT (SOL olarak)")


MPAY_SHORT_S = 600  # sn: birikim fon hesabındaki paradan bu kadar süre fazla kalırsa fondakine indirilir


def _mpay_true_up(X, mp, now):
    """Eski birikim kuyruğunu canlı bakiyeyle uzlaştırır (iş yokken). Birikim, Global fon hesabındaki bütün USDT'den
    (Global spot'a ayrılan hariç) 10 dk boyunca fazlaysa para elle aktarılmıştır: birikim fondakine indirilir.
    Bakiye okuması 15 sn'de bir (_balances); yalnız okuma birikimden SONRA yapıldıysa ve fark sürüyorsa indirilir."""
    if mp.get("job") or float(mp.get("acc") or 0) < 0.01 or X.get("g_fund_all") is None:
        mp.pop("short_ts", None)
        return
    try:
        have = max(0.0, float(X["g_fund_all"]) - float(X.get("g_res") or 0))
    except (TypeError, ValueError):
        return
    acc = float(mp["acc"])
    if acc <= have + 0.01:
        mp.pop("short_ts", None)
        return
    if not mp.get("short_ts"):
        mp["short_ts"] = int(now)
        return
    if now - mp["short_ts"] < MPAY_SHORT_S or float(X.get("bal_at") or 0) < mp["short_ts"]:
        return
    back = math.floor(have * 100) / 100
    mp["drop"] = round(float(mp.get("drop") or 0) + acc - back, 2)
    mp["acc"] = round(back, 2)
    mp.pop("short_ts", None)
    mp.pop("fail_ts", None)
    mp.pop("fails", None)
    mp["why"] = f"eski birikimden {acc - back:.2f} USDT silindi: para fon hesabında yoktu (elle aktarılmış)"
    _note(X, f"Simya payı uzlaştırıldı: birikim {acc:.2f} → {back:.2f} USDT (fark Global fon hesabında yoktu)")


def _mpay_public(X, cfg):
    mp = X.get("mpay") or {}
    on, pct = mpay_cfg(cfg)
    job = next((j for j in X.get("jobs", []) if j.get("id") == mp.get("job")), None) if mp.get("job") else None
    return {"on": on, "pct": pct, "acc": round(float(mp.get("acc") or 0), 2), "min": max(MPAY_MIN, float(mp.get("min") or 0)),
            "busy": round(float(job["amt"]), 2) if job and job.get("stage") not in ("done", "failed") else 0,
            "sent": round(float(mp.get("sent") or 0), 2), "why": str(mp.get("why") or mp.get("half") or ""), "last": (mp.get("hist") or [None])[-1],
            "drop": round(float(mp.get("drop") or 0), 2)}


def step(state, S, N):
    cfg = {**DEFAULT, **(S.get("xfer") or {})}
    cfg["daily_max"] = min(float(cfg.get("daily_max") or HARD_DAILY_MAX), HARD_DAILY_MAX)
    X = state.setdefault("xfer", {"jobs": [], "seen": [], "log": [], "g_base": 0})
    C = _clients()
    if not C["tr"].ok:
        return
    now = time.time()
    if X.get("day") != _day():
        X["day"], X["day_sum"] = _day(), 0
    for j in X["jobs"]:
        j.pop("hold", None)  # önceki turda açılan iş kayda yazıldı: artık gönderilebilir
    # yeni istekler
    for r in (S.get("xfer_req") or []):
        if not isinstance(r, dict):
            continue
        rid = str(r.get("id") or "")
        if not rid or rid in X["seen"] or (r.get("dir") not in ROUTES and r.get("dir") not in MEME_DIRS):
            continue
        X["seen"] = (X["seen"] + [rid])[-100:]
        try:
            if now * 1000 - float(r.get("ts") or 0) > 3600_000:
                continue  # bir saatten eski istek (bot kapalıyken kalmış) işlenmez
            amt = round(float(r.get("amt") or (1 if r.get("dir") == "m2g" and (r.get("all") or r.get("solall")) else 0)), 2)  # "hepsi": tutar sonra
        except (TypeError, ValueError):
            continue
        pct = pct_of(r)
        if pct:
            amt = max(1.0, amt)  # tutar gönderim anında canlı bakiyeden hesaplanır (uygulamadaki yalnız tahmin)
        if not (1 <= amt <= 1e6):
            continue
        if r["dir"] in ROUTES and ROUTES[r["dir"]][2] is None and not ((S.get("xfer") or {}).get("wd_on")):
            # 6: çekim (borsadan KASA'ya) ayrı anahtarla açılır; kapalıyken istek işlenmez
            _note(X, f"Çekim yapılmadı: {NAMES[ROUTES[r['dir']][0]]} → KASA {amt:.2f} USDT · Çekim izni kapalı (Ayarlar › Kasalar)")
            continue
        # İstek kaynağı yalnız uygulamanın gönderdiği üç değerden biri olabilir. "kar" / "split" / "pay" botun kendi
        # işlerinin etiketidir (masaya ayrılan parayı ve Simya payı birikimini kullanma hakkı verir); istekte gelse de
        # geçmez, "boştaki para" sayılır.
        job = {"id": rid, "dir": r["dir"], "amt": amt, "src": r.get("src") if r.get("src") in REQ_SRC else "bos",
               "ts": int(float(r.get("ts") or now * 1000)), "stage": "new", "msg": "sırada"}
        if pct:
            job["pct"] = pct
            if r.get("rel") and r["dir"] in ROUTES:
                job["rel"] = 1  # Global "Hepsi": Global spot bütçesi düştü, boş nakdini Fon'a bırakması beklenir (60 sn)
            if r["dir"] == "m2g":
                job["solall"] = True  # Simya'dan yüzde: boştaki SOL'un yüzdesi; tokenlere dokunulmaz
        if r.get("desk") in ("k", "h") and r["dir"] in ("g2m", "g2tr", "g2k") and not r.get("wait"):
            # Atılım / Hisse'nin boş parasından: önce masa payını Fon'a çıkarır (_desk_step), iş ondan sonra olağan yoldan yürür
            job.update(desk=r["desk"], src="bos", msg=f"{DESKN[r['desk']]} masasının boş parası alınıyor")
            job.pop("rel", None)
        if r["dir"] == "tr2g" and r.get("next"):
            job["next"] = str(r["next"])[:40]  # TR → Global → Simya: Global'e gelince Simya adımı aynı tutarla
        if r["dir"] == "tr2g" and r.get("then") == "k":
            if (S.get("xfer") or {}).get("wd_on"):
                job["then"] = "k"  # TR → Global → KASA: OKX TR zincire çekemediği için Global üzerinden
            else:
                _note(X, "TR → KASA yapılmadı: çekim izni kapalı (Ayarlar › Kasalar); para OKX TR'de kalır")
                continue
        if r["dir"] == "m2g" and r.get("solall"):
            job["solall"] = True  # Yalnız SOL: boştaki SOL'un hepsi, tokenlere dokunulmaz
        if r["dir"] == "m2g" and r.get("all"):
            job["all"] = True  # Simya'daki bütün SOL (tokenler satıldıktan sonra)
        if r["dir"] == "m2g" and r.get("then") in ("k", "tr"):
            if r["then"] == "k" and not ((S.get("xfer") or {}).get("wd_on")):
                _note(X, "Simya → KASA yapılmadı: çekim izni kapalı (Ayarlar › Kasalar); para Global'de kalır")
            else:
                job["then"] = r["then"]  # Global'e gelince satılıp KASA'ya / OKX TR'ye devam eder
        via = g2m_wait(r)
        if via:
            # tr: önce TR → Global. k: kullanıcı Trust Wallet'tan yollar. masa: Futures/Global spot bütçesi düşürüldü,
            # boş USDT Fon'a geçince (en çok 90 sn) Simya'ya gider; açık pozisyon ve coinlere dokunulmaz.
            via_msg = {"tr": "OKX TR'den Global'e gelmesi bekleniyor", "k": "KASA'dan Global'e gelmesi bekleniyor",
                       "masa": "Global spot boştaki nakdini bırakınca Simya'ya gider"}
            job.update(wait=True, via=via, msg=via_msg[via])
        X["jobs"].append(job)
        a, b = MEME_DIRS.get(r["dir"]) or (ROUTES[r["dir"]][0], ROUTES[r["dir"]][2])
        _note(X, f"İstek: {NAMES[a]} → {NAMES[b]} " + (("hepsi" if pct == 100 else f"%{pct}") + " (tutar canlı boş bakiyeden)" if pct else f"{amt:.2f} USDT"))
    # iptal istekleri: henüz gönderilmemiş işler durdurulur, fon hesabına ayrılan para alım-satım hesabına geri döner
    _th = _JOBS.get("t")
    busy = bool(_th and _th.is_alive())  # iş parçacığı gönderim yaparken iptal edilmez (sonraki turda yeniden bakılır)
    if not busy:
        _merge_jobs(X, N)  # biten işin sonucu önce işlenir (gönderilmiş iş iptal sanılmasın)
    from . import atilim
    for rid in ([] if busy else (S.get("xfer_cancel") or [])):
        job = next((j for j in X["jobs"] if j["id"] == str(rid) and j["stage"] == "new"), None)
        if not job:
            continue
        if job.get("desk") and "pull" not in job:
            if not atilim.PULL[job["desk"]].pull_stop(job["id"], "iptal edildi"):
                continue  # masanın parası yolda: önce Fon'a ulaşır, iptal sonraki turda işlenir
            job.update(stage="failed", msg="iptal edildi; para masada kaldı")
            _note(X, f"İptal: {NAMES['g']} → {job['msg']}")
            continue
        if job["dir"] not in ROUTES:
            if job.get("ordId") or job.get("clOrd") or job.get("mv"):
                continue  # SOL alımı başladı: yarıda iptal edilmez (para yolda kalmasın)
            job.update(stage="failed", msg="iptal edildi")
            _note(X, f"İptal: {job['dir']} {job['amt']} USDT")
            continue
        src = ROUTES[job["dir"]][0]
        if job.get("net_ts"):
            # gönderimde bağlantı hatası olmuştu: para gitmiş olabilir; borsaya sorulmadan iptal edilmez (borsanın
            # kaydı geç oturabildiği için önce NET_WAIT beklenir; iptal isteği o arada bekler)
            if time.time() - float(job["net_ts"]) < NET_WAIT:
                continue
            try:
                done = _already(C[src], job, X) if C[src].ok else None
            except Exception:
                done = None
            if done is None:
                continue  # sorulamadı: iptal isteği sonraki turda yeniden denenir
            if done:
                _note(X, f"İptal yapılamadı: {NAMES[src]} {job['amt']} USDT zaten gönderilmiş (bağlantı hatası sırasında gitmiş)")
                continue
        try:
            ex = C[src]
            back = min(job["amt"], ex.funding("USDT", total=True)) if src == "tr" else 0.0
            if back > 0 and ex.ok:
                ex.move("USDT", back, FUNDING, TRADING)
            if src == "g" and ex.ok:
                back = _g_take_back(ex, job, X)
            job.update(stage="failed", msg=("iptal edildi; para gönderilmedi" if back < 0.01 else f"iptal edildi; {back:.2f} USDT alım-satım hesabına geri kondu") + _cv_left(job))
        except Exception as e:
            job.update(stage="failed", msg=f"iptal edildi; para fon hesabında kaldı ({str(e)[:80]})")
        _note(X, f"İptal: {NAMES[src]} {job['amt']} USDT · {job['msg']}")
        N.add("money", "Aktarım iptal edildi", job["msg"], 3, ["x"])
    try:
        _sweep(C, X, cfg, N, state)
    except Exception as e:
        print("Kâr süpürme hatası:", e)
    # işler (en fazla 15 sn'de bir; arka planda: borsa istekleri ana turu bekletmez)
    th = _JOBS.get("t")
    alive = bool(th and th.is_alive())  # önce bakılır: iş parçacığı bu arada biterse sonucu aşağıda birleşir, ikinci kez başlamaz
    _merge_jobs(X, N)
    _fcut_step(X, S)
    try:
        _desk_step(X, cfg, N, now)
    except Exception as e:
        print("Masadan gönderim hatası:", e)
    try:
        _split_step(X, state, cfg, C, N, now, alive, S)
    except Exception as e:
        print("Otomatik bölüştürme hatası:", e)
    try:
        _mpay_step(X, state, cfg, C, N, now, alive)
    except Exception as e:
        print("Simya payı hatası:", e)
    _track(X)
    _bot_withdrawn(X, state)
    # 1.178.0: süren aktarım 5 sn'de bir ilerletilir (eskiden 15 sn); istekler uç başına sıradan geçer (_pace), borsa sınırının altında
    ilk = not cevir.S["clean"] and now - cevir.S["try"] >= 30  # iş yokken de: önceki oturumdan duran çevirme emri aranır
    if now - X.get("tick", 0) >= JOB_TICK and not alive and (ilk or any(j["stage"] not in ("done", "failed") and not _held(j) for j in X["jobs"])):
        X["tick"] = cevir.S["try"] = now
        cevir.S["stop"] = False
        snap = copy.deepcopy(X)
        snap["jobs"] = [j for j in snap["jobs"] if not _held(j)]  # bu turda açılan iş kayıt yazılmadan işlenmez
        _JOBS["base"] = {k: snap.get(k, 0) for k in ("day_sum", "g_base", "fcut_d")}
        _JOBS["ids"] = {j["id"] for j in snap["jobs"]}
        _JOBS["t"] = threading.Thread(target=_jobs_thread, args=(snap, C, cfg, state, now), daemon=True)
        _JOBS["t"].start()
        X["jobs"] = [j for j in X["jobs"] if j["stage"] not in ("done", "failed") or now * 1000 - j["ts"] < 7 * 86400_000][-30:]
    # uygulama için bakiye özeti (dakikada bir, arka planda: ana turu bekletmez)
    if now - X.get("bal_at", 0) >= (15 if X.get("dust_at", 1) else 5) and not (_BAL.get("t") and _BAL["t"].is_alive()):
        if not X.get("dust_at", 1):
            _BAL["force"] = True  # küçük bakiye çevrildi: liste hemen yenilensin
        X["bal_at"], X["dust_at"] = now, 1
        o = state.get("okx") or {}
        bot_cash = max(0.0, float((state.get("live") or {}).get("cash") or 0))
        _BAL["t"] = threading.Thread(target=_balances, args=(C, o, bot_cash), daemon=True)
        _BAL["t"].start()
    if _BAL.get("out"):
        X.update(_BAL.pop("out"))


_BAL = {}


_GUID = {}


def _balances(C, o, bot_cash):
    out = {}
    if "v" not in _GUID and C["g"].ok:
        try:  # OKX Global hesap numarası (UID): uygulamada OKX TR'den iç transferde alıcı olarak kopyalanır
            _GUID["v"] = _uid(C["g"])
        except Exception as e:
            print("Global UID okunamadı:", e)
    if "tr" not in _GUID and C["tr"].ok:
        try:
            _GUID["tr"] = _uid(C["tr"])
        except Exception as e:
            print("TR UID okunamadı:", e)
    if _GUID.get("v"):
        out["g_uid"] = _GUID["v"]
    if _GUID.get("tr"):
        out["tr_uid"] = _GUID["tr"]
    try:
        r = _rate()
        out["usdtry"] = round(r, 4)
        # botun okuduğu hesap bilgisi tekrar istenmez: işlem hesabı boş TL+USDT (check_okx) + fon hesabı
        cash = float(o.get("try") or 0) + float(o.get("usdt_tl") or 0) + float(o.get("fund_tl") or 0)
        out["free_tl"] = round(cash - bot_cash, 2) if o.get("ok") else None
        if o.get("ok") and not o.get("eksik") and o.get("fund_all_tl") is not None and o.get("cash_tl") is not None:
            # OKX TR'de masaya ait olmayan bütün nakit (kilitli olan dahil) ve okunduğu an; okunamayan turda eskisi kalır
            out["free_all_tl"] = round(float(o["cash_tl"]) + float(o["fund_all_tl"]) - bot_cash, 2)
            out["free_at"] = float(o.get("ts") or 0) / 1000
        # 0 da geçerli bir değerdir (hesap boşaldı): yalnız okunamadıysa (None) eski değer kalır.
        # Eskiden "if total_tl" yazıyordu; hesap sıfırlanınca eski bakiye (ör. 33 USDT) ekranda takılı kalıyordu.
        if o.get("total_tl") is not None and r:
            out["tr_total"] = round(float(o["total_tl"]) / r, 2)
    except Exception as e:
        print("TR bakiye özeti:", e)
    if C["g"].ok:
        try:
            # Üç okuma ayrı uçlar: aynı anda sorulur, yazı eski sırayla yapılır. Biri düşerse öncekiler yazılmış kalır.
            got, bad = {}, {}

            def _gget(item):
                key, path = item
                try:
                    got[key] = C["g"].req("GET", path)
                except Exception as e:
                    bad[key] = e

            with ThreadPoolExecutor(3) as ex:
                list(ex.map(_gget, (("val", "/api/v5/asset/asset-valuation?ccy=USDT"),
                                    ("bal", "/api/v5/asset/balances?ccy=USDT"),
                                    ("trd", "/api/v5/account/balance?ccy=USDT"))))
            if "val" in bad:
                raise bad["val"]
            out["g_val"] = round(float(got["val"][0].get("totalBal") or 0), 2)
            if "bal" in bad:
                raise bad["bal"]
            from . import gspot
            fb = got["bal"]  # tek okuma (eskiden aynı bakiye iki kez soruluyordu)
            f_all = float(fb[0].get("bal") or 0) if fb else 0.0
            f_free = f_all - (float(fb[0].get("frozenBal") or 0) if fb else 0.0)
            out["g_fund"] = round(max(0.0, f_free - gspot.FUNDRES["v"] - MRES["v"] - HOLD["v"]), 2)  # gönderilebilir: fondaki boş USDT
            out["g_fund_all"] = round(f_all, 2)  # fon (Funding) hesabındaki bütün USDT
            out["g_res"] = round(max(0.0, gspot.FUNDRES["v"]), 2)  # fon hesabında Global spot'a ayrılmış (henüz kullanmadığı)
            if "trd" in bad:
                raise bad["trd"]
            for x in got["trd"][0].get("details", []):
                if x.get("ccy") == "USDT":
                    out["g_trade"] = round(float(x.get("eq") or 0), 2)  # işlem (Trading) hesabı: futures/hisse teminatı + kâr/zarar, Global spot'un boş USDT'si
                    # İşlem hesabındaki boş USDT (teminat ve Global spot'un nakdi hariç): aktarımlar bunu da kullanabilir
                    if not gspot.PHYS.get("busy"):
                        out["g_tfree"] = math.floor(g_trade_free(C["g"], x.get("availBal") or 0) * 100 + 1e-6) / 100
        except Exception as e:
            print("Global bakiye okunamadı:", e)
    if not (_BAL.get("ft") and _BAL["ft"].is_alive()):  # ücretler ayrı iş parçacığında: bakiyeyi geciktirmez, sonucu sonraki turda gider
        _BAL["ft"] = threading.Thread(target=fees, args=(C,), daemon=True)
        _BAL["ft"].start()
    if FEES:
        out["fees"] = dict(FEES)
    # küçük bakiye listesi ve KASA (Arbitrum) daha seyrek: dakikada bir (borsa bakiyeleri 15 sn'de bir)
    slow = time.time() - _BAL.get("slow", 0) >= 55 or _BAL.get("force")
    if slow:
        _BAL["slow"], _BAL["force"] = time.time(), False
        try:
            from . import dust
            out["dust"] = dust.scan(C)
        except Exception as e:
            print("Küçük bakiyeler okunamadı:", e)
        try:
            out["kasa"] = kasa_balance()
        except Exception as e:
            print("KASA bakiyesi okunamadı:", e)
    _BAL["out"] = out


def public(state, S=None):
    X = state.get("xfer")
    if not X:
        return None
    cfg = {**DEFAULT, **((S or {}).get("xfer") or {})}
    cfg["daily_max"] = min(float(cfg.get("daily_max") or HARD_DAILY_MAX), HARD_DAILY_MAX)
    sjob = (X.get("split") or {}).get("job")
    again = lambda j: {"again": 1} if j["id"] == sjob and j["stage"] == "failed" and not str(j.get("msg") or "").startswith("iptal edildi") and int(j.get("tries") or 1) < SPLIT_TRIES else {}
    return {"jobs": [{**{k: j.get(k) for k in ("id", "dir", "amt", "src", "desk", "ts", "stage", "msg", "got", "tl", "steps", "txId", "chain", "fee")}, **again(j)}
                     for j in X["jobs"]][::-1][:10],  # again: düşen bölüştürme işi bir saat sonra yeniden denenecek
            "log": X.get("log", [])[:20], "free_tl": X.get("free_tl"), "g_val": X.get("g_val"), "g_fund": X.get("g_fund"), "g_res": X.get("g_res"), "g_trade": X.get("g_trade"), "g_fund_all": X.get("g_fund_all"), "kasa": X.get("kasa"),
            "tr_total": X.get("tr_total"), "usdtry": X.get("usdtry"), "g_uid": X.get("g_uid"), "tr_uid": X.get("tr_uid"), "g_base": X.get("g_base", 0),
            "day_sum": X.get("day_sum", 0), "daily_max": cfg["daily_max"], "sweep": {k: cfg[k] for k in ("sweep_on", "sweep_pct", "sweep_days")},
            "sweep_at": int(X.get("sweep_at", 0) * 1000), "dust": X.get("dust"), "split": _split_public(X, state, S or {}, cfg),
            "mpay": _mpay_public(X, cfg), "fcut": fut_cut(state, S or {}), "g_tfree": X.get("g_tfree"), "fees": X.get("fees"),
            "dep": {"g": G_DEP, "tr": TR_DEP}, "addr_src": ADDR_SRC}  # şifreli kayıtta: KASA'dan gönderim sayfası adresi buradan alır


def _split_public(X, state, S, cfg):
    sp = X.get("split") or {}
    pend = sp.get("pend") or []
    return {"mode": cfg.get("auto_split") if cfg.get("auto_split") in ("split", "simya") else "off", "min": SPLIT_MIN,
            "fut": split_add(state, S, "fut"), "gs": split_add(state, S, "gs"),  # ayardaki bütçenin üstüne eklenen
            "fut_total": float(sp.get("fut") or 0), "gs_total": float(sp.get("gs") or 0),  # bugüne kadarki toplam (add_fold için)
            "pend_tl": round(sum(i["amt"] for i in pend if i.get("ccy") == "TRY"), 2),
            "pend_usdt": round(sum(i["amt"] for i in pend if i.get("ccy") == "USDT"), 2),
            "busy": bool(sp.get("job")), "last": (sp.get("hist") or [None])[-1]}
