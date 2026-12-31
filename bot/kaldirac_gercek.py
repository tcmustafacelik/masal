"""Kaldıraç masası (GERÇEK): sinyal motorunun kararlarını OKX Global'de gerçek parayla uygular.

Güvenlik kuralları (ayarla gevşetilemez):
  - Yalnız "real_budget" kadar USDT fon hesabından işlem hesabına geçer; teminat bundan alınır
  - İzole marjin, 1–20x (varsayılan 3x, uygulamada seçilir); her emirle birlikte borsaya zarar durdur + kâr al bağlanır
    (bot dursa bile pozisyon borsada korunur)
  - Teminat pozisyon başına kasanın en fazla 1/max_pos'u (en az 3'e bölünür); işlem başına risk kasanın %risk_pct'si
  - Günlük zarar %daily_loss_pct'e ulaşırsa tüm pozisyonlar kapanır, o gün yeni işlem yok
  - Toplam zarar "max_loss" USDT'ye ulaşırsa masa tamamen durur (ayarlardan yeniden başlatılana kadar)
  - Çekim izni (xfer.wd_on) açıkken: pozisyon yokken bütçenin üstünde kalan kâr fon hesabına alınır (oradan KASA'ya
    süpürülür). Kapalıyken kâr masada kalır ve sonraki işlemlerin hesabına girer (bileşik); masayı durduran kayıp
    o zaman kâr zirvesinden ölçülür (_loss_floor)
Ağ işleri arka planda tek bir işçi iş parçacığında yapılır; ana tur beklemez.
"""
import calendar
import copy
import json
import math
import os
import queue
import re
import threading
import time

from . import akis, alkac, bolunme, config, transfer, haber

DEFAULT = {"real": False, "real_budget": 30.0, "real_lev": 3, "max_loss": 10.0, "real_reset": 0, "ret": 0, "hand_sync": True}
LEVS = (1, 2, 3, 5, 10, 20)  # 5: uygulamadaki kaldıraç seçenekleri (varsayılan 3x)


def lev_of(cfg, R):
    """Kullanılacak kaldıraç. Açık (ya da açılmakta olan) pozisyon varken ayar değişse de eski kaldıraç kalır;
    pozisyonlar kapanınca yeni seçim geçerli olur."""
    try:
        v = int(float(cfg.get("real_lev") or 3))
    except (TypeError, ValueError):
        v = 3
    v = max([x for x in LEVS if x <= max(1, v)])
    if (not R.get("pos") and not R.get("opening")) or not R.get("lev_cur"):
        R["lev_cur"] = v
    return int(R.get("lev_cur") or v)
TITLE = "Futures"
SYNC = 10
CL = "mslf"  # masanın açma emirlerinin kimlik öneki (clOrdId): emir ve ondan doğan pozisyon bu önekle tanınır
GHOST_MS = 10 * 60_000  # ms: çekirdekte olup gerçek masada bu süre sonra hâlâ olmayan pozisyon bırakılır (_release)
_GHOST = {}  # coin -> çekirdekte olup gerçek masada olmadığının ilk görüldüğü an (ms)
_SWEPT = {}  # masa öneki -> bir daha bakılacak an
MAKER_WAIT = 8  # sn: ucuz giriş emri kuyrukta en çok bu kadar bekler; masanın kilidi bu sürede tutulduğu için kısa
ORD_END = ("filled", "canceled", "mmp_canceled")  # borsada sonuçlanmış emir durumları
OPEN_WAIT = 20_000  # ms: yanıtı kaybolan açma emri borsada bu süre bulunamazsa "ulaşmamış" sayılır
ADD_MAX_LEV = 20  # elle eklemede en yüksek kaldıraç (5x üstü uygulamada uyarıyla, kullanıcının elle kararı; botun açtığı işlemde 5x aynı)
_Q = queue.Queue()
_LOCK = threading.Lock()
_W = {"t": None, "R": None, "cfg": {}}
_LEV_SET = {}  # (sözleşme, yön) -> borsada en son ayarlanan kaldıraç; Atılım masasıyla ortak (OKX'te kaldıraç coin başına tek ayardır)
# Gerçek masanın açmadığı (engel / borsa reddi) girişler: sinyal motorundaki karşılıksız kayıt bir sonraki turda silinir,
# yoksa motor o coini açık sayar, pozisyon hakkı tutar ve gerçekte olmayan pozisyonu "kapatır".
_REJ = queue.Queue()
# 1.178.0: aktarımın İşlem hesabından aldığı boş USDT (transfer.take_trade): para çıkmadan ÖNCE buraya yazılır,
# masa bir sonraki eşitlemede başlangıcını (funded) ve gün başını o kadar düşürür; zarar ya da "hesaptan çıkmış"
# sanılmaz, aynı çıkış iki kez düşülmez. Eksi değer: aktarım borsada reddedildi, para hesapta kaldı.
_OUT = {"v": 0.0, "lock": threading.Lock()}


def note_out(amt):
    with _OUT["lock"]:
        _OUT["v"] = round(_OUT["v"] + float(amt), 4)


def _take_out(R, d):
    """Masadan d USDT çıktı (çekim / aktarım): önce masada duran gerçekleşmiş kârdan sayılır (taken), kalanı
    başlangıçtan (funded) düşer; gün başı da o kadar iner. Eksi d: geri giren (reddedilen aktarım)."""
    if d > 0:
        took = min(d, max(0.0, (R.get("eq") or 0.0) + d - R["funded"]),
                   max(0.0, R.get("realized", 0.0) - R["harvest"] - R.get("taken", 0.0))) if R["funded"] > 0 else 0.0
        if took > 0:
            R["taken"] = round(R.get("taken", 0.0) + took, 4)
        R["funded"] = round(max(0.0, R["funded"] - (d - took)), 4)
        R["day_eq"] = max(0.0, float(R.get("day_eq") or 0) - d)
    elif d < 0:
        R["funded"] = round(R["funded"] - d, 4)
        R["day_eq"] = round(float(R.get("day_eq") or 0) - d, 4)


def _new(cfg):
    return {"funded": 0.0, "harvest": 0.0, "eq": 0.0, "avail": 0.0, "pos": {}, "trades": [], "log": [], "equity": [],
            "day": "", "day_eq": 0.0, "halt": "", "dead": "", "err": "", "sync": 0, "reset": cfg.get("real_reset", 0)}


def _note(R, kind, text):
    print("[" + __name__.split(".")[-1] + "]", text)  # günlükte izlemek için (anahtar/tutar dışı bilgi)
    R["log"].append([int(time.time() * 1000), kind, text])
    if kind in ("buy", "exit") or text.startswith(("MASA DURDU", "Günlük zarar")):
        R.setdefault("out", []).append([kind, text])  # telefona bildirim (ana turda gönderilir)
    R["log"] = R["log"][-80:]


def _fmt(x, step):
    d = max(0, -int(math.floor(math.log10(step)))) if step < 1 else 0
    return f"{round(x / step) * step:.{d}f}"


class _Desk:
    mk = None  # son açılışta ucuz giriş: True kuyrukta doldu, False piyasadan alındı, None denenmedi

    def __init__(self):
        self.ex = transfer.Ex("https://www.okx.com", "OKXG")
        self.spec = {}
        self.lev_set = _LEV_SET
        self.pos_mode = None

    def specs(self):
        if not self.spec:
            for x in self.ex.req("GET", "/api/v5/public/instruments?instType=SWAP"):
                if x["instId"].endswith("-USDT-SWAP"):
                    self.spec[x["instId"]] = {k: float(x[k]) for k in ("ctVal", "lotSz", "minSz", "tickSz")}
                    self.spec[x["instId"]]["lever"] = float(x.get("lever") or 0)  # sözleşmenin en yüksek kaldıracı (hisse vadelisinde 10x olabilir)
        return self.spec

    def mode(self):
        if self.pos_mode is None:
            self.pos_mode = self.ex.req("GET", "/api/v5/account/config")[0].get("posMode", "net_mode")
        return self.pos_mode

    def balance(self):
        for x in self.ex.req("GET", "/api/v5/account/balance?ccy=USDT")[0].get("details", []):
            if x["ccy"] == "USDT":
                # İşlem hesabındaki USDT'nin bir kısmı Global spot masasının: futures onu kendi parası saymaz
                from . import gspot
                g = gspot.PHYS["v"]
                return max(0.0, float(x.get("eq") or 0) - g), max(0.0, float(x.get("availBal") or 0) - g)
        return 0.0, 0.0

    def positions(self):
        """Borsadaki USDT vadeli pozisyonlar. 1.181.0: çapraz (cross) teminatlı pozisyonlar da okunur (elle açılan
        pozisyon çoğu zaman çapraz olur); her coinin teminat türü hatırlanır, kapatma/stop emirleri o türle verilir.
        Aynı coinde hem izole hem çapraz pozisyon varsa izole olan (masanın açabileceği tür) seçilir."""
        out = {}
        for p in self.ex.req("GET", "/api/v5/account/positions?instType=SWAP"):
            if float(p.get("pos") or 0) != 0 and p["instId"].endswith("-USDT-SWAP"):
                c = p["instId"].split("-")[0]
                if c in out and out[c].get("mgnMode", "isolated") == "isolated":
                    continue
                out[c] = p
        self.mm = {c: (p.get("mgnMode") or "isolated") for c, p in out.items()}
        return out

    def md(self, c):
        """Coinin borsadaki teminat türü (izole / çapraz); bilinmiyorsa izole (masanın kendi pozisyonları)."""
        return (getattr(self, "mm", None) or {}).get(c, "isolated")

    def _ps(self, side):
        return {"posSide": "long" if side > 0 else "short"} if self.mode() == "long_short_mode" else {}

    def lever(self, c, side, lev):
        """Kaldıracı ayarlar (emirden önce; burada hata olursa hiçbir emir gönderilmemiştir)."""
        inst = f"{c}-USDT-SWAP"
        # Borsadaki SON ayar hatırlanır. Eskiden "bu kaldıraç bir kez ayarlandı" diye tutuluyordu: oturum içinde 3x → 10x → 3x
        # yapılınca üçüncüsü borsaya gönderilmiyor, borsa 10x'te kalırken bot 3x'e göre hesap yapıyordu.
        lk = (inst, side if self.mode() == "long_short_mode" else 0)
        if lev is None:
            return  # elle ekleme: pozisyonun borsadaki kaldıracı değiştirilmez
        if self.lev_set.get(lk) != lev:
            self.ex.req("POST", "/api/v5/account/set-leverage",
                        {"instId": inst, "lever": str(lev), "mgnMode": "isolated", **self._ps(side)})
            self.lev_set[lk] = lev

    def _maker(self, c, side, body, tick):
        """Ucuz giriş (Al-kaç): emir önce alış / satış kuyruğunun başına "yalnız kuyruk" (post_only) olarak konur, en çok
        MAKER_WAIT sn beklenir, dolmazsa iptal edilir. Dönen: (ortalama fiyat, dolan sözleşme); hiç dolmadıysa None (çağıran
        aynı işlemi piyasa emriyle açar). Borsa sonucu bildirmezse OSError: piyasa emri VERİLMEZ, emir kimliğiyle (cl + "m",
        bkz. find) izlenir; aynı işlem iki kez açılmaz."""
        inst, oid = body["instId"], None
        k = self.ex.req("GET", f"/api/v5/market/ticker?instId={inst}")[0]
        px = float(k["bidPx"] if side > 0 else k["askPx"])
        try:
            oid = self.ex.req("POST", "/api/v5/trade/order",
                              {**body, "ordType": "post_only", "px": _fmt(px, tick), "clOrdId": body["clOrdId"] + "m"})[0]["ordId"]
        except RuntimeError as e:
            if not _rejected(e):
                raise OSError(f"{c} kuyruk emri: {e}")
            # borsa almadı: yine de kendi kimliğiyle sorulur (ret yazısının altında "sistem hatası" olabilir); yoksa piyasa emri verilir
            try:
                time.sleep(0.5)
                oid = self.ex.req("GET", f"/api/v5/trade/order?instId={inst}&clOrdId={body['clOrdId']}m")[0]["ordId"]
            except RuntimeError as e2:
                if "51603" in str(e2):
                    return None
                raise OSError(f"{c} kuyruk emri doğrulanamadı: {e2}")
            except Exception as e2:
                raise OSError(f"{c} kuyruk emri doğrulanamadı: {e2}")
        o, end = {}, time.time() + MAKER_WAIT
        while time.time() < end and o.get("state") not in ORD_END:
            time.sleep(0.8)
            try:
                o = self.ex.req("GET", f"/api/v5/trade/order?instId={inst}&ordId={oid}")[0]
            except Exception:
                o = {}  # okunamadı: süre dolana kadar yeniden sorulur, sonunda her durumda iptal edilir
        if o.get("state") not in ORD_END:
            try:
                o = self._cancel(inst, oid)
            except Exception as e:
                raise OSError(f"{c} kuyruk emrinin sonucu okunamadı: {e}")
        got = float(o.get("accFillSz") or 0)
        if got <= 0:
            return None
        return float(o["avgPx"]), got

    def _cancel(self, inst, oid):
        """Kuyruktaki emri iptal eder ve kesinleşmiş son durumunu döndürür; kesinleşmediyse OSError."""
        try:
            self.ex.req("POST", "/api/v5/trade/cancel-order", {"instId": inst, "ordId": oid})
        except RuntimeError:
            pass  # o arada dolmuş ya da iptal olmuş olabilir: durumu aşağıda okunur
        for _ in range(6):
            time.sleep(0.4)
            o = self.ex.req("GET", f"/api/v5/trade/order?instId={inst}&ordId={oid}")[0]
            if o["state"] in ORD_END:
                return o
        raise OSError("iptal kesinleşmedi")

    def sweep(self, prefix, opening):
        """Bot yeniden başlayınca bir kez: önceki süreçten kalmış, kayıtta izi olmayan kuyruk emirleri iptal edilir
        (saatler sonra dolup sahipsiz pozisyon açmasın). Yalnız masanın kendi kimliği; kullanıcının emirlerine dokunulmaz."""
        mine = {str(w.get("cl") or "") + "m" for w in (opening or {}).values()}
        for o in self.ex.req("GET", "/api/v5/trade/orders-pending?instType=SWAP&ordType=post_only&limit=100"):
            k = str(o.get("clOrdId") or "")
            if k.startswith(prefix) and k.endswith("m") and len(k) == len(prefix) + 25 and k not in mine:
                self._cancel(o["instId"], o["ordId"])

    def open(self, c, side, contracts, stop, tp, lev, cl=None, maker=False):
        inst = f"{c}-USDT-SWAP"
        sp = self.specs()[inst]
        self.lever(c, side, lev)
        if stop is not None:  # masanın kendi (izole) pozisyonu: koruma, kullanıcının eski çapraz pozisyonuna kurulmasın
            self.mm = {**(getattr(self, "mm", None) or {}), c: "isolated"}
        body = {
            "instId": inst, "tdMode": "isolated", "side": "buy" if side > 0 else "sell", "ordType": "market",
            "sz": _fmt(contracts, sp["lotSz"]), **self._ps(side)}
        if stop is not None:  # elle eklemede bağlı TP/SL yok: koruma ekleme sonrası pozisyonun tamamına kurulur (protect)
            body["attachAlgoOrds"] = [{"tpTriggerPx": _fmt(tp, sp["tickSz"]), "tpOrdPx": "-1", "tpTriggerPxType": "last",
                                       "slTriggerPx": _fmt(stop, sp["tickSz"]), "slOrdPx": "-1", "slTriggerPxType": "last"}]
        if cl:
            body["clOrdId"] = cl  # kendi emir kimliğimiz: yanıt kaybolursa emir (ve pozisyonu) bu kimlikle bulunur
        if maker and cl and stop is not None:
            try:
                done = self._maker(c, side, body, sp["tickSz"])
            except (KeyError, IndexError, TypeError, ValueError) as e:
                raise OSError(f"{c} kuyruk emri: beklenmeyen yanıt {e}")
            self.mk = bool(done)
            if done:
                return done
        d = self.ex.req("POST", "/api/v5/trade/order", body)
        oid = d[0]["ordId"]
        o = {"state": "?"}
        try:
            for _ in range(5):
                time.sleep(0.6)
                o = self.ex.req("GET", f"/api/v5/trade/order?instId={inst}&ordId={oid}")[0]
                if o["state"] == "filled":
                    return float(o["avgPx"]), float(o["accFillSz"])
        except Exception as e:
            # emir borsaya ulaştı (kimliği var): durumu okunamadı diye reddedilmiş sayılmaz (ör. borsa emri henüz
            # listelemedi: 51603); sonucu kendi kimliğiyle izlenir, dolmuşsa masaya alınır
            raise OSError(f"{c} emir durumu okunamadı: {e}")
        raise OSError(f"{c} emri dolmadı ({o['state']})")  # emir borsada: sonucu kimliğiyle izlenir (reddedilmiş sayılmaz)

    def find(self, c, cl):
        """Açma emrini kendi kimliğiyle arar. Emir yoksa None; borsaya sorulamadıysa hata yükselir."""
        inst = f"{c}-USDT-SWAP"
        for k in (cl, cl + "m"):  # "m": aynı işlemin kuyruk (post_only) denemesi
            try:
                d = self.ex.req("GET", f"/api/v5/trade/order?instId={inst}&clOrdId={k}")
            except RuntimeError as e:
                if "51603" in str(e):
                    continue
                raise
            if not d:
                continue
            o = d[0]
            if k != cl and o.get("state") not in ORD_END:
                o = self._cancel(inst, o["ordId"])  # sahipsiz kalan kuyruk emri borsada beklemesin
            if float(o.get("accFillSz") or 0) > 0 or k == cl:
                return o
        return None  # hiç dolmamış kuyruk emri "sonuç" değildir: ardından verilen piyasa emri henüz listelenmemiş olabilir

    def ours(self, c, since):
        """Bu coinde masanın kendi kimliğiyle (CL) verilmiş, `since` (ms) sonrasında dolmuş açma emri var mı?
        Varsa emri döndürür. Kayıtta olmayan bir pozisyonun masaya ait olduğunu kanıtlamak için kullanılır."""
        for o in self.ex.req("GET", f"/api/v5/trade/orders-history?instType=SWAP&instId={c}-USDT-SWAP&limit=20"):
            if (str(o.get("clOrdId") or "").startswith(CL) and float(o.get("accFillSz") or 0) > 0
                    and str(o.get("reduceOnly")) != "true" and int(o.get("fillTime") or o.get("uTime") or 0) >= since):
                return o
        return None

    def reduce(self, c, side, contracts):
        """Kademeli kâr alma: pozisyonun bir kısmını piyasa emriyle kapatır (yalnız azaltır, yön değiştiremez).
        Dönen: (ortalama fiyat, dolan sözleşme, ücret USDT; ücret borsadan eksi gelir)."""
        inst = f"{c}-USDT-SWAP"
        sp = self.specs()[inst]
        d = self.ex.req("POST", "/api/v5/trade/order", {
            "instId": inst, "tdMode": self.md(c), "side": "sell" if side > 0 else "buy", "ordType": "market",
            "sz": _fmt(contracts, sp["lotSz"]), "reduceOnly": "true", **self._ps(side)})
        oid = d[0]["ordId"]
        o = {"state": "?"}
        for _ in range(5):
            time.sleep(0.6)
            try:
                o = self.ex.req("GET", f"/api/v5/trade/order?instId={inst}&ordId={oid}")[0]
            except (RuntimeError, IndexError) as e:
                o = {"state": str(e)[:60]}  # emir verildi, durumu okunamadı: ret değildir
                continue
            if o["state"] == "filled":
                return float(o["avgPx"]), float(o["accFillSz"]), float(o.get("fee") or 0)
        raise OSError(f"{c} kademe emri dolmadı ({o['state']}); borsadaki miktar eşitlemede alınır")

    def close(self, c, side):
        self.ex.req("POST", "/api/v5/trade/close-position",
                    {"instId": f"{c}-USDT-SWAP", "mgnMode": self.md(c), "autoCxl": True, **self._ps(side)})

    def algos(self, c, typ, side=None):
        """Bu coinde masanın pozisyonuna ait bekleyen TP/SL emirleri. 1.218.1: kullanıcının aynı coindeki öteki teminat türünde
        (ör. elle açtığı çapraz) ya da çift yön modunda ters yöndeki pozisyonunun emirleri masanın sayılmaz, silinmez."""
        md, ps = self.md(c), self._ps(side).get("posSide") if side else None
        return [a for a in self.ex.req("GET", f"/api/v5/trade/orders-algo-pending?instType=SWAP&instId={c}-USDT-SWAP&ordType={typ}")
                if (a.get("tdMode") or md) == md and not (ps and a.get("posSide") in ("long", "short") and a["posSide"] != ps)]

    def move_stop(self, c, stop, side=None):
        """Borsadaki bağlı zarar durdurmayı yeni seviyeye taşır (iz süren stop)."""
        inst = f"{c}-USDT-SWAP"
        sp = self.specs()[inst]
        for typ in ("oco", "conditional"):
            for a in self.algos(c, typ, side):
                if a.get("slTriggerPx"):
                    self.ex.req("POST", "/api/v5/trade/amend-algos",
                                {"instId": inst, "algoId": a["algoId"], "newSlTriggerPx": _fmt(stop, sp["tickSz"]), "newSlOrdPx": "-1"})
                    return True
        return False

    def has_stop(self, c, side=None):
        for typ in ("oco", "conditional"):
            for a in self.algos(c, typ, side):
                if a.get("slTriggerPx"):
                    return True
        return False

    def has_algo(self, c):
        """Bu coinde bekleyen TP/SL (oco / conditional) var mı? Elle katılan pozisyonda kullanıcının emri silinmesin diye."""
        inst = f"{c}-USDT-SWAP"
        for typ in ("oco", "conditional"):
            if self.ex.req("GET", f"/api/v5/trade/orders-algo-pending?instType=SWAP&instId={inst}&ordType={typ}"):
                return True
        return False

    def place_stop(self, c, side, stop):
        """Borsada zarar durdur yoksa ekler (pozisyonun tamamını kapatır)."""
        inst = f"{c}-USDT-SWAP"
        sp = self.specs()[inst]
        self.ex.req("POST", "/api/v5/trade/order-algo", {
            "instId": inst, "tdMode": self.md(c), "side": "sell" if side > 0 else "buy", "ordType": "conditional",
            "closeFraction": "1", "reduceOnly": "true", "slTriggerPx": _fmt(stop, sp["tickSz"]), "slOrdPx": "-1",
            "slTriggerPxType": "last", **self._ps(side)})

    def protect(self, c, side, stop, tp):
        """Elle eklemeden sonra: bu coindeki bekleyen TP/SL emirleri (her biri yalnız kendi açılış miktarını kapatır)
        kaldırılır, yerine pozisyonun TAMAMINI kapatan tek zarar durdur + kâr al kurulur."""
        inst = f"{c}-USDT-SWAP"
        ids = [a["algoId"] for typ in ("oco", "conditional") for a in self.algos(c, typ, side)]
        if ids:
            self.ex.req("POST", "/api/v5/trade/cancel-algos", [{"instId": inst, "algoId": i} for i in ids])
        self._oco(c, side, stop, tp)

    def _oco(self, c, side, stop, tp):
        """Pozisyonun tamamını kapatan zarar durdur + kâr al."""
        inst = f"{c}-USDT-SWAP"
        sp = self.specs()[inst]
        self.ex.req("POST", "/api/v5/trade/order-algo", {
            "instId": inst, "tdMode": self.md(c), "side": "sell" if side > 0 else "buy", "ordType": "oco",
            "closeFraction": "1", "reduceOnly": "true", "tpTriggerPx": _fmt(tp, sp["tickSz"]), "tpOrdPx": "-1",
            "tpTriggerPxType": "last", "slTriggerPx": _fmt(stop, sp["tickSz"]), "slOrdPx": "-1",
            "slTriggerPxType": "last", **self._ps(side)})

    def retarget(self, c, side, old, new, n):
        """1.219.0: masanın borsadaki [zarar durdur, kâr al] emrini old'dan new'e taşır; pozisyon hiçbir an stopsuz kalmaz.
        Masanın emri kayıttaki yerinden tanınır; kullanıcının aynı pozisyona elle koyduğu ya da yerini değiştirdiği emre dokunulmaz. Tek emir
        n sözleşmenin tamamını kapatıyorsa yerinde değiştirilir; değilse önce yenisi konur, sonra eskileri kaldırılır.
        False: bekleyen emirler var ama hiçbiri masanın kaydına uymuyor (kullanıcı değiştirmiş olabilir), dokunulmadı."""
        inst = f"{c}-USDT-SWAP"
        sp = self.specs()[inst]

        def at(a, key, want):
            v = float(a.get(key) or 0)
            return bool(v and want and abs(v - want) <= max(want * 0.001, float(sp["tickSz"]) * 1.01))

        def whole(a):
            return str(a.get("closeFraction") or "") == "1" or (n > 0 and float(a.get("sz") or 0) >= n * 0.999)

        rows = [a for typ in ("oco", "conditional") for a in self.algos(c, typ, side)]
        done = [a for a in rows if at(a, "slTriggerPx", new[0]) and at(a, "tpTriggerPx", new[1]) and whole(a)]
        own = [a for a in rows if a not in done and (a.get("slTriggerPx") or a.get("tpTriggerPx"))
               and (not float(a.get("slTriggerPx") or 0) or at(a, "slTriggerPx", old[0]))
               and (not float(a.get("tpTriggerPx") or 0) or at(a, "tpTriggerPx", old[1]))]
        if rows and not own and not done:
            return False
        if not done and len(own) == 1 and own[0].get("slTriggerPx") and own[0].get("tpTriggerPx") and whole(own[0]):
            self.ex.req("POST", "/api/v5/trade/amend-algos", {
                "instId": inst, "algoId": own[0]["algoId"], "newSlTriggerPx": _fmt(new[0], sp["tickSz"]), "newSlOrdPx": "-1",
                "newTpTriggerPx": _fmt(new[1], sp["tickSz"]), "newTpOrdPx": "-1"})
            return True
        cancel = [{"instId": inst, "algoId": a["algoId"]} for a in own]
        if not done:
            try:
                self._oco(c, side, *new)
            except RuntimeError as e:
                if not cancel or not _rejected(e) or re.search(r"5127\d|5128\d", str(e)):
                    raise  # yeni yer fiyat yüzünden reddedildi (51276-51280...): eski emirler durur
                # borsa ikinci korumayı eskisi dururken kabul etmedi: eskisi kalkar, yenisi hemen konur
                self.ex.req("POST", "/api/v5/trade/cancel-algos", cancel)
                try:
                    self._oco(c, side, *new)
                except Exception:
                    self.place_stop(c, side, old[0])  # yenisi yine olmadı: stop eski yerine
                    raise
                return True
        if cancel:
            self.ex.req("POST", "/api/v5/trade/cancel-algos", cancel)
        return True

    def last_closed(self, c):
        d = self.ex.req("GET", f"/api/v5/account/positions-history?instType=SWAP&instId={c}-USDT-SWAP&limit=1")
        return d[0] if d else None


def _day():
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 3 * 3600))


def _coins(done):
    """Coin bazında kâr/zarar (Spot'taki bölüm): kapanan işlem sayısı, kârlı olan, toplam gerçekleşen."""
    by = {}
    for t in done:
        by.setdefault(t["sym"], []).append(t)
    out = []
    for c, L in by.items():
        p = config.by_position(L)  # bir pozisyonun kademe satışları ve kapanışı tek işlem (1.192.2)
        out.append({"inst": f"{c}-USDT", "sells": len(p), "w": sum(1 for v in p if v > 0), "realized": round(sum(p), 2)})
    return out


def _record(R, c, p, pnl, px, reason):
    pct = pnl / p["margin"] * 100 if p.get("margin") else 0
    R["trades"].append({"ts": int(time.time() * 1000), "sym": c, "side": "UZUN" if p["side"] > 0 else "KISA",
                        "pnl": round(pnl, 2), "pct": round(pct, 1), "reason": reason, "open": p["ts"], "real": True})
    R["trades"] = R["trades"][-300:]
    R["realized"] = round(R.get("realized", 0.0) + pnl, 4)
    _note(R, "exit", f"GERÇEK KAPAT {c} · {config.usdt(pnl, True)} (teminata göre {config.pct_s(pct)}) · {reason}")


def _booked(R, c, p):
    """Bu pozisyonun kademelerinde gerçekleşene yazılmış kâr. 1.184.4 öncesi açılmış pozisyonda alan yoktur:
    işlem listesindeki kendi kısmi satışlarından bir kez kurulur."""
    if "booked" not in p:
        p["booked"] = round(sum(float(t.get("pnl") or 0) for t in R["trades"]
                                if t.get("part") and t.get("sym") == c and t.get("open") == p["ts"]), 6)
    return float(p["booked"] or 0)


def _lad_sz(n, c0, cum, frac, lot, mn, first):
    """Kademede satılacak sözleşme. cum (o kademede satılmış olması gereken toplam oran) varsa hedef, ilk miktarın
    (c0) o oranına en yakın birimdir: küçük pozisyonda %25 sıfıra yuvarlanıp hiç satılmaması yerine ilk kademede en
    az bir birim satılır (1.185.0). Kalan her zaman en az borsanın en küçük miktarı kadardır. 0: satılamaz."""
    if cum is None:
        sz = math.floor(n * frac / lot + 0.5 + 1e-9) * lot  # kalan miktarın oranı, en yakın birim
        if first and sz <= 0:
            sz = lot
    else:
        done = max(0.0, c0 - n)
        tgt = math.floor(c0 * cum / lot + 0.5 + 1e-9) * lot
        if first and tgt <= done + 1e-9:
            tgt = done + lot
        sz = tgt - done
    sz = math.floor(min(sz, n - mn) / lot + 1e-9) * lot
    return sz if sz >= mn and sz > 0 else 0.0


def _part(D, R, c, frac, why, cum=None):
    """Sinyal motorunun kademeli kâr alma kararı: pozisyonun bir kısmı borsada kapanır, kalanın tamamına
    zarar durdur + kâr al yeniden kurulur (bağlı stop ilk miktara göreydi). Borsanın en küçük miktarına inemiyorsa
    ya da kalan en küçük miktarın altına düşecekse satılmaz (pozisyon bütün olarak sürer; motor bu coinde sıkı
    kademe izini ve başa başı kullanmaz: kaldirac.LAD_SKIP)."""
    p = R["pos"][c]
    _booked(R, c, p)  # satış satırı eklenmeden önce
    sp = D.specs()[f"{c}-USDT-SWAP"]
    n = float(p["contracts"])
    lot = sp["lotSz"]
    if "c0" not in p and p.get("lad_n"):
        cum = None  # 1.185.0 öncesi kademe satmış pozisyon: ilk miktar bilinmiyor, kalan miktarın oranıyla satılır
    c0 = float(p.setdefault("c0", n))
    sz = _lad_sz(n, c0, cum, frac, lot, sp["minSz"], not p.get("lad_n"))
    if not sz:
        if not p.get("lad_n"):
            from . import kaldirac
            kaldirac.LAD_SKIP.add(c)
            p["lad_skip"] = True
        _note(R, "info", f"{c}: {why} için miktar borsanın en küçük miktarına inmiyor; pozisyon bütün olarak sürüyor")
        return
    p["red_try"], p["red_sz"] = int(time.time() * 1000), sz  # yanıt kaybolursa eşitleme küçülmeyi bu satışa bağlar (miktar tutarsa)
    px, filled, fee = D.reduce(c, p["side"], sz)
    p.pop("red_try", None), p.pop("red_sz", None)
    p["red_ok"] = int(time.time() * 1000)
    p["lad_n"] = p.get("lad_n", 0) + 1
    if p.pop("lad_skip", None):
        from . import kaldirac
        kaldirac.LAD_SKIP.discard(c)  # sonraki kademe satılabildi: motor yeniden kademe izini kullanır
    ct = p["qty"] / n if n else 0.0
    q = filled * ct
    f = filled / n
    m = p["margin"] * f
    pnl = p["side"] * (px - p["entry"]) * q + fee
    p.update(contracts=n - filled, qty=p["qty"] - q, margin=p["margin"] - m)
    pct = pnl / m * 100 if m else 0
    R["trades"].append({"ts": int(time.time() * 1000), "sym": c, "side": "UZUN" if p["side"] > 0 else "KISA",
                        "pnl": round(pnl, 2), "pct": round(pct, 1), "reason": why, "open": p["ts"], "real": True, "part": True})
    R["trades"] = R["trades"][-300:]
    p["booked"] = round(float(p.get("booked") or 0) + pnl, 6)
    R["realized"] = round(R.get("realized", 0.0) + pnl, 4)
    _note(R, "exit", f"GERÇEK KADEME {c} · %{f * 100:.0f}'i satıldı · {config.usdt(pnl, True)} (teminata göre {config.pct_s(pct)}) · {why}")
    _protect(D, R, c, p)


def _trail(D, R, ev):
    """İz süren stop: borsadaki stop ileri taşınır. Kademe borsada hiç satılamadıysa (lad_n yok) tam pozisyon
    sıkı kademe stopuyla değil, olağan stop mesafesiyle (ev[3]) izlenir."""
    p = R["pos"][ev[1]]
    if p.get("hand") and p.get("keep_prot"):
        return  # kullanıcının kendi stopu borsada: bot taşımaz (1.183.2)
    ns = ev[2] if p.get("lad_n") or len(ev) < 4 or ev[3] is None else ev[3]
    if _eski(p, ns):
        return  # 1.201.0: bölünmeden önce (eski fiyat düzeyinde) verilmiş taşıma: uygulanmaz
    if p["side"] * (ns - p["stop"]) > abs(p["stop"]) * 0.002:  # anlamlı ilerleme varsa
        if D.move_stop(ev[1], ns, p["side"]):
            p["stop"], p["trailed"] = ns, True
            head = f"{ev[1]} borsadaki stop "  # aynı coinin eski taşıma notu yenisiyle değişir (notlar dolmasın)
            R["log"] = [x for x in R["log"] if not (str(x[2]).startswith(head) and "taşındı" in str(x[2]))]
            _note(R, "info", f"{head}{ns:.6g} seviyesine taşındı (iz süren)")


def _close_all(D, R, reason):
    for c, p in list(R["pos"].items()):
        if p.get("hand"):
            continue  # 1.183.2: kullanıcının elle açtığı pozisyon masanın sınırlarıyla kapatılmaz (kendi kararı)
        try:
            D.close(c, p["side"])
            p["closing"] = reason
        except Exception as e:
            _note(R, "risk", f"{c} kapatılamadı: {e}")


def _align_in(R, eq, pl):
    """Gün içi sayılmamış girişi gün başı tabanına (day_eq) ve masanın başlangıcına (funded) ekler.

    Günlük zarar sınırı bugünkü işlem sonucunu (pl − day_pl) gün başı bakiyesinin yüzdesiyle ölçer.
    Para gün içinde girerse (yatırma, elle aktarım) ve taban sabahki küçük bakiyede kalırsa sınır o
    bakiyeye göre dolar: 18.12.2026'da gün başı 0,02 USDT idi, sonra hesap 8,02 USDT oldu, −0,01 USDT
    zarar %10 sayıldı ve yeni açılan pozisyonlar kapandı. Çekim ayrıca düşülür. İşlem kârı/zararı giriş
    değildir. Botun kendi fon aktarımı (fund_try) bu hesabın ardından day_eq'ye yazılır; o sırada burada
    eklenmez (iki kez sayılmasın)."""
    if R.get("day_pl") is None or not R.get("sync") or R.get("fund_try") or R.get("harv_try"):
        return
    base = eq - (pl - R["day_pl"])
    deq = float(R.get("day_eq") or 0)
    gap = base - deq
    lim = max(0.5, 0.03 * max(abs(base), deq, 0.01))
    upl = pl - float(R.get("realized") or 0)
    explained = (float(R.get("funded") or 0) + float(R.get("realized") or 0)
                 - float(R.get("harvest") or 0) - float(R.get("taken") or 0) + upl)
    extra = eq - explained
    told = 0.0
    if gap > lim:
        R["day_eq"] = round(deq + gap, 4)
        told = gap
    if extra > lim:
        R["funded"] = round(float(R.get("funded") or 0) + extra, 4)
        if extra > told:
            told = extra
    if told:
        _note(R, "info", f"Hesaba {told:.2f} USDT girmiş (yatırma/aktarım); kâr sayılmadı")


def _eski(p, st):
    """Motorun verdiği stop bölünmeden önceki fiyat düzeyinde mi (motor henüz ayarlanmadı): kullanılmaz."""
    if not p.get("ca") or not p.get("stop") or not st:
        return False
    r = st / p["stop"]
    # oran denetimi yalnız ayarlamadan sonraki ilk dakikalarda: motor saniyeler içinde ayarlanır, sonraki büyük taşıma gerçektir
    return not bolunme.near(r, 1, 1.4) or time.time() - (p.get("ca_t") or 0) < 600 and bolunme.level(r, 1 / (p.get("ca_k") or 1))


def _split(D, R, c, p, x):
    """1.201.0: hisse bölünmesi / ters bölünme. OKX eski pozisyonu ayarlanmamış işaret fiyatıyla kapatır, yenisini
    ayarlanmış fiyatla açar (miktar ÷k, fiyat ×k), bekleyen TP/SL'yi siler. Masa bunu elle ekleme / kısmi satış sanıp
    stopu eski fiyattan kurmasın: OKX'in şirket olaylarında doğrulanan (ya da OKX'e sorulamazsa fiyat ve miktarı aynı
    oranla değişen) pozisyon ayarlanır. x: borsadaki pozisyon (yoksa None). Dönen: "hold" (ayarlama sürüyor, bu
    eşitlemede bu pozisyona dokunulmaz), "done" (ayarlandı) ya da "" (bölünme yok)."""
    if c not in HISSE:
        return ""
    try:
        n_live = abs(float(x.get("pos") or 0)) if x else 0.0
        avg = float(x.get("avgPx") or 0) if x else 0.0
        moved = bool(x) and abs(n_live - p["contracts"]) > 1e-9
        now = time.time() * 1000
        ev = bolunme.cached(c)
        e = bolunme.pending(ev, p["ts"], p.get("ca"), now)
        last = float(p.get("now") or 0)
        mark = float(x.get("markPx") or x.get("last") or avg or 0) if x else 0.0
        # olay listesi henüz okunmadıysa (bot yeni açıldı) belirgin fiyat değişimi de sorulur
        jump = ev is None and bool(last and mark) and (abs(mark / last - 1) > 0.1 or bool(avg) and abs(avg / p["entry"] - 1) > 0.1)
        if (moved or jump) and not e:
            ev = bolunme.get(c, force=True)
            e = bolunme.pending(ev, p["ts"], p.get("ca"), now)
        lot = float((D.specs().get(f"{c}-USDT-SWAP") or {}).get("lotSz") or 0)
        lv = bool(e and last and mark) and bolunme.level(mark / last, e["k"])  # piyasa fiyatı yeni düzeyde mi
        new = bool(e and last and avg) and bolunme.level(avg / last, e["k"])  # borsadaki giriş yeni düzeyde mi
        chg = bool(avg) and abs(avg / p["entry"] - 1) > 0.001
        # bot bölünme sırasında kapalıydı ve fiyat o arada yürüdü: miktar tam beklenen kadar ve giriş yeni düzeydeyse yeter
        late = new and chg and moved and now >= e["at"] and bolunme.fits(n_live, p["contracts"], e["k"], lot)
        if lv and new and (moved or chg) or late:
            # OKX yeni pozisyonu açtı. 1.202.0: miktar beklenenle tutmasa da (arada kısmi tasfiye, elle işlem) koruma hemen kurulur
            if not bolunme.fits(n_live, p["contracts"], e["k"], lot):
                _note(R, "risk", f"GERÇEK {c}: bölünmeden sonra {n_live:g} sözleşme var, beklenen {p['contracts'] / e['k']:g} sözleşme; "
                                 f"koruma borsadaki miktara göre kuruluyor, OKX geçmişinden kontrol et")
            _split_apply(D, R, c, p, x, e["k"], e["id"])
            return "done"
        if lv and now - p.setdefault("lv_ts", now) < bolunme.SOON * 1000:
            return "hold"  # fiyat yeni düzeye geçti, pozisyon henüz geçmedi: eski stop yeni fiyatla karşılaştırılıp kapatılmaz
        if e and x and not lv and e["st"] == "COMPLETED" and now >= e["at"] + bolunme.SOON * 1000:
            return ""  # olay bitti, fiyat ve pozisyon eski düzeyde: olağan yönetim (stop kontrolü) sürsün
        if e and bolunme.waiting(e, now, moved):
            if p.get("ca_told") != e["id"]:
                p["ca_told"] = e["id"]
                _note(R, "risk", f"GERÇEK {c}: hisse bölünmesi için OKX ayarlaması bekleniyor; bitince zarar durdur ve "
                                 f"kâr al yeni fiyat düzeyiyle kurulacak")
            if not moved:
                bolunme.watch([c], force=True)
            if mark and not lv:
                p["now"] = mark  # beklerken son fiyat tazelenir (bolunme.level)
            return "hold"
        r = avg / p["now"] if avg and p.get("now") else 1.0
        if moved and ev is None and n_live and bolunme.double(r, p["contracts"] / n_live):
            _split_apply(D, R, c, p, x, bolunme.snap(r), f"gozlem:{int(now)}")  # OKX'e sorulamadı: fiyat ve miktar aynı oranla değişti
            return "done"
    except Exception as e:
        R["err"] = f"{c} bölünme kontrolü: {e}"[:200]
    return ""


def _split_apply(D, R, c, p, x, k, eid):
    n_live = abs(float(x.get("pos") or 0))
    avg = float(x.get("avgPx") or 0) or p["entry"] * k
    mark = float(x.get("markPx") or x.get("last") or avg)
    ct = p["qty"] / p["contracts"] if p["contracts"] else 1.0
    # OKX eski pozisyonu ayarlanmamış işaret fiyatıyla (yeni giriş ÷ k) kapattı: kalan miktarın sonucu o anda gerçekleşti.
    # Yeni pozisyonun kapanış kaydı yalnız kendi sonucunu taşır: kademelerde yazılan (booked) sıfırlanır.
    pnl = p["side"] * (avg / k - p["entry"]) * p["qty"]
    R["realized"] = round(R.get("realized", 0.0) + pnl, 4)
    kind = "bölünmesi" if k < 1 else "ters bölünmesi"
    R["trades"].append({"ts": int(time.time() * 1000), "sym": c, "side": "UZUN" if p["side"] > 0 else "KISA",
                        "pnl": round(pnl, 2), "pct": round(pnl / p["margin"] * 100, 1) if p.get("margin") else 0,
                        "reason": f"hisse {kind}: OKX eski pozisyonu kapatıp yenisini açtı (tahmini)",
                        "open": p["ts"], "real": True, "part": True})
    R["trades"] = R["trades"][-300:]
    p.update(entry=avg, now=mark, contracts=n_live, qty=n_live * ct, stop=p["stop"] * k, tp=p["tp"] * k,
             liq=float(x.get("liqPx") or 0) or float(p.get("liq") or 0) * k, upl=float(x.get("upl") or 0),
             margin=float(x.get("margin") or x.get("imr") or p["margin"]), booked=0.0)
    if p.get("c0"):
        p["c0"] = float(p["c0"]) / k
    for f in ("red_try", "red_sz", "add_chk", "past_told", "keep_prot", "keep_told", "ca_told", "prot", "lv_ts"):
        p.pop(f, None)
    p.setdefault("ca", []).append(eid)
    p["ca_k"], p["ca_t"] = k, time.time()
    s = p["side"]
    p["stop_chk"] = 0  # eşitlemenin stop kontrolü hemen bakar (elle katılan pozisyonda kullanıcının yeni emri korunur)
    if not p.get("hand") and s * (mark - p["stop"]) > 0:
        if s * (mark - p["tp"]) >= 0:
            D.place_stop(c, s, p["stop"])  # hedef ayarlamada geçildi: yalnız stop (motor kâr alı uygular)
            p["stop_chk"] = time.time()
        else:
            _protect(D, R, c, p)
            if not p.get("prot"):
                p["stop_chk"] = time.time()
    _note(R, "risk", f"GERÇEK {c}: hisse {kind} (fiyat ×{k:.4g}) · {n_live:g} sözleşme · yeni giriş {avg:.6g} · zarar durdur "
                     f"{p['stop']:.6g} / kâr al {p['tp']:.6g} yeni fiyatla kuruldu · eski kısmın sonucu "
                     f"{config.usdt(pnl, True)} (tahmini, OKX geçmişinden kontrol et)")


def _sync(D, R, cfg):
    R["err"] = ""  # bu eşitlemede yeniden oluşmayan eski uyarı kalmasın
    from . import atilim, gspot
    pre = D.positions() if atilim.active() else None  # Atılım masası boşken buradaki yol eskisiyle birebir aynıdır
    g_n, g_busy, g_adj = gspot.PHYS.get("n", 0), gspot.PHYS.get("busy"), gspot.PHYS.get("adj", 0.0)
    eq, avail = D.balance()
    live = D.positions()
    # 1.208.4: bakiye satırı eksik gelirse okuma 0 olur. Pozisyonun teminatı borsadayken hesap 0 olamaz: ne kadar sürerse sürsün
    # bu okuma kullanılmaz. Pozisyon yokken 0 gerçek olabilir (hepsi çekildi): 1 dk boyunca hep 0 gelirse kabul edilir.
    # Eskiden tek bir 0 "para çekildi" sayılıp başlangıç ve zarar sınırı düşüyor, pozisyon kapatılabiliyordu.
    bos, now_ = False, time.time()
    if eq <= 0 and (R.get("eq") or 0) > 0.5:
        if any(c in live for c in R["pos"]):
            bos = True
            R.pop("zero_ts", None)  # pozisyonsuz 1 dk'lık süre, pozisyon kapandıktan sonra baştan sayılır (1.208.5)
            if now_ - R.setdefault("zero_pos", now_) >= 60 and not R.get("zero_told"):
                R["zero_told"] = True
                _note(R, "risk", "Borsa hesabın bakiyesini göndermiyor: düzelene kadar yeni işlem açılmaz; açık pozisyonların stopu borsada, zarar sınırları çalışıyor")
        else:
            bos = now_ - R.setdefault("zero_ts", now_) < 60
    else:
        for k_ in ("zero_ts", "zero_pos", "zero_told"):
            R.pop(k_, None)
    oth = atilim.share(live, pre)
    if oth:  # aynı işlem hesabındaki Atılım masası: parası ve pozisyonları bu masanın değildir
        eq, avail, live = max(0.0, eq - oth[0]), max(0.0, avail - oth[1]), oth[3]
    # İşlem hesabındaki USDT Global spot masasıyla ortak. Onun emri sürerken (ya da sonucu henüz kayda geçmemişken)
    # okunan bakiye ara durumdadır: alımda USDT çıkmış ama masanın payı henüz düşmemiştir, futures'ın parası alım tutarı
    # kadar az görünür. Bu okuma kullanılmaz (en çok 60 sn; sonra eski davranış): yoksa 20 $'lık masada 5 $'lık bir
    # Global spot alımı "günlük zarar sınırı" sanılıp pozisyonlar kapatılıyor, pozisyon yokken "hesaptan para çıkmış"
    # sanılıp bütçe düşülüyor ve fon hesabından fazladan para çekiliyordu.
    stale = bool((g_busy or gspot.PHYS.get("busy") or gspot.PHYS.get("n", 0) != g_n or (oth and oth[2]))
                 and R.get("sync") and time.time() - R.get("bal_ok", 0) < 60)
    # Simya'nın SOL satışı bu hesaptan geçiyor (PASS en çok 30 sn, taşıma yinelendikçe uzar): 60 sn sınırı burada işlemez
    stale = stale or bos or bool(R.get("sync") and time.time() < transfer.PASS["v"])
    if stale:
        eq, avail = R.get("eq") or 0.0, 0.0 if bos else R.get("avail") or 0.0  # bakiye bilinmiyorken yeni teminat ayrılmaz
    else:
        R["bal_ok"] = time.time()
    for c, p in R["pos"].items():
        # 1.183.2: kayıttaki pozisyon yalnız aynı teminat türündeki borsa pozisyonuyla eşlenir. Masanın izole pozisyonu
        # kapanınca aynı coindeki kullanıcının çapraz pozisyonu masanınki sanılıp kapatılmasın / yönetilmesin
        if c in live and (live[c].get("mgnMode") or "isolated") != (p.get("mgn") or "isolated"):
            live = {k: v for k, v in live.items() if k != c}
    prev = R.get("eq") or 0.0
    seen = R.get("g_adj")
    if seen is None or g_adj < seen:
        seen = g_adj  # ilk okuma / bot yeniden başladı (sayaç sıfırdan başlar)
    if not stale and g_adj > seen:
        # Global spotun borsa stopu satmıştı: o USDT kayda geçene kadar bu masanın bakiyesinde görünüyordu.
        # Kayda geçince bakiye o kadar düşer; bu ne zarar ne çekimdir, karşılaştırma tabanı da o kadar iner.
        prev = max(0.0, prev - (g_adj - seen))
        R["eq"] = round(prev, 4)
    if not stale:
        R["g_adj"] = g_adj
    out_d = 0.0
    if not stale:  # bayat okumada bekler: taban bu okumaya yazılırsa sonraki eşitleme aynı çıkışı ikinci kez düşerdi
        with _OUT["lock"]:
            out_d, _OUT["v"] = _OUT["v"], 0.0
    if out_d and R.get("sync"):
        # aktarım İşlem hesabından boş USDT aldı (önceden bildirildi): taban ve başlangıç o kadar iner
        prev = max(0.0, prev - out_d)
        R["eq"] = round(prev, 4)
        _take_out(R, out_d)
        if out_d > 0:
            _note(R, "info", f"Aktarım İşlem hesabından {out_d:.2f} USDT boş parayı aldı; zarar sayılmadı, bütçe o kadar düştü")
    if (prev - eq > 0.5 and not R["pos"] and not live and not R.get("opening") and not R.get("fund_try")
            and not R.get("harv_try") and R.get("sync")):
        # Pozisyon yokken bakiye düştü: bu zarar değil, para hesaptan çıkmış (çekim / elle aktarım).
        # Masanın başlangıcı da o kadar düşer; masa "toplam zarar" sanıp durmaz.
        d = prev - eq
        # Önce masada duran gerçekleşmiş kâr çıkmış sayılır (bileşikte kâr masada birikir): başlangıç (funded) yalnız
        # kârı aşan kısım kadar düşer. Yoksa çekilen kâr "eksilen bütçe" sanılıp fon hesabından geri çekiliyor, kârdan
        # büyük çekimde başlangıç sıfırlanıp masa her eşitlemede bir durup bir açılıyordu.
        took = min(d, max(0.0, prev - R["funded"]), max(0.0, R.get("realized", 0.0) - R["harvest"] - R.get("taken", 0.0))) if R["funded"] > 0 else 0.0
        if took > 0:
            R["taken"] = round(R.get("taken", 0.0) + took, 4)
        R["funded"] = round(max(0.0, R["funded"] - (d - took)), 4)
        R["day_eq"] = max(0.0, R["day_eq"] - d)
        _note(R, "info", f"Hesaptan {d:.2f} USDT çıkmış (çekim/aktarım); zarar sayılmadı")
    R["eq"], R["avail"] = round(eq, 4), round(avail, 4)
    sweep_once(D, CL, R)
    _opening(D, R, cfg, live)  # yanıtı kaybolan açma emirleri: önce onlar kayda geçer
    for c, p in list(R["pos"].items()):
        _booked(R, c, p)
        if c in live:
            p.pop("gone_ts", None)  # liste bir tur eksik gelmişti: bekleme süresi gerçek kapanışta baştan başlar
            x = live[c]
            if _split(D, R, c, p, x) == "hold":
                continue  # 1.201.0: hisse bölünmesi sürüyor: eski fiyattan stop kurulmaz, miktar değişimi satış sayılmaz
            if time.time() - p.get("stop_chk", 0) > 60 and not p.get("closing") and (not p.get("hand") or p.get("core")):
                p["stop_chk"] = time.time()
                try:
                    if p.get("hand") and D.has_algo(c):
                        p["keep_prot"] = True  # kullanıcının TP/SL'si duruyor: bot kendi stopunu yazmaz, emirleri silmez
                    elif not D.has_stop(c, p["side"]):
                        p.pop("keep_prot", None)  # kullanıcı kendi stopunu kaldırdı: bot koruması kurulabilir
                        avg = float(x.get("avgPx") or p["entry"])
                        own = p["stop"] if p.get("stop") and p["stop"] not in (avg, p.get("tp")) else 0  # stop = hedef = giriş: sahiplenilen pozisyonda "bilinmiyor"
                        # 1.218.1: Al-kaç'ta geçerli yer masanın kendi kaydıdır (ak_moves); motordaki, eski kuralın uzak stopu olabilir
                        st = (own if cfg.get("ak") and p.get("ak_r") else 0) or cfg.get("_stops", {}).get(c) or own or avg * (1 - p["side"] * 0.03)
                        if p.get("stop") and _eski(p, st):
                            st = p["stop"]  # bölünmeden sonra motorun stopu henüz eski fiyat düzeyinde: masanın ayarlanmış stopu
                        mark = float(x.get("markPx") or avg)
                        if p["side"] * (mark - st) <= 0:  # fiyat stopu zaten geçmiş
                            if p.get("hand"):
                                if not p.get("past_told"):
                                    p["past_told"] = True
                                    _note(R, "risk", f"{c} (borsadan alındı): borsada stop yoktu ve fiyat bot zarar durdurunu "
                                          f"({st:.6g}) geçmiş; pozisyon kapatılmadı. İstersen kendin kapat veya stop koy.")
                            else:
                                D.close(c, p["side"])
                                p["closing"] = "borsada stop yoktu ve fiyat stopu geçti"
                        else:
                            D.place_stop(c, p["side"], st)
                            p["stop"] = st
                            _note(R, "risk", f"{c}: borsada zarar durdur yoktu; {st:.6g} seviyesine eklendi")
                except Exception as e:
                    R["err"] = f"{c} stop kontrolü: {e}"[:200]
            # elle açılıp katılan pozisyon sinyal motoruna bağlanana kadar "sinyal kapandı" sayılmaz
            gone = (c not in cfg.get("_held", [c]) and time.time() * 1000 - p["ts"] > 60000
                    and (not p.get("hand") or p.get("core")))
            lockd = R["dead"].startswith("kayıt açılamadı")  # şifre değişti: pozisyonlar borsadaki stop/hedefle kalır
            if (gone or p.get("force") or R["halt"] or (R["dead"] and not lockd) or not cfg.get("real")) and time.time() - p.get("close_try", 0) > 30:
                p["close_try"] = time.time()
                try:
                    D.close(c, p["side"])
                    p["closing"] = p.get("closing") or ("sinyal kapandı" if gone else "zarar sınırı")
                except Exception as e:
                    R["err"] = f"{c} kapatılamadı, yeniden denenecek: {e}"[:200]
            n_live = abs(float(x.get("pos") or 0))
            if x.get("lever"):
                p["lev_x"] = float(x["lever"])  # borsadaki gerçek kaldıraç (eklemede 5x sınırı buna göre)
            nw = time.time() * 1000
            if (n_live > p["contracts"] + 1e-9 and nw - p.get("red_ok", 0) < 15000) or (0 < n_live < p["contracts"] - 1e-9 and nw - p.get("add_ts", 0) < 15000):
                pass  # 1.210.5: az önce kademe satıldı / ekleme yapıldı; liste bir süre eski miktarı verebilir, sonraki eşitlemede bakılır
            elif n_live > p["contracts"] + 1e-9 and p["contracts"] > 0 and not p.get("closing"):
                # borsada kayıttan büyük: yanıtı kaybolan (ya da yeniden başlamadan önce verilmiş) elle ekleme.
                # Miktar ve ortalama borsadan alınır, koruma pozisyonun tamamına kurulur.
                ct = p["qty"] / p["contracts"]
                p.update(contracts=n_live, qty=n_live * ct, entry=float(x.get("avgPx") or p["entry"]))
                p.pop("add_chk", None)
                _protect(D, R, c, p)
                _note(R, "buy", f"GERÇEK EKLE {c}: ekleme borsada doğrulandı · {n_live:g} sözleşme · ortalama {p['entry']:.6g}")
            elif 0 < n_live < p["contracts"] - 1e-9 and not p.get("closing"):
                # borsada kayıttan küçük: yanıtı kaybolan kademe satışı. Miktar borsadan alınır, satılan kısmın sonucu
                # anlık fiyattan tahmin edilip gerçekleşene yazılır (yoksa günlük sınır bunu zarar sanar), koruma kalanın tamamına
                ct = p["qty"] / p["contracts"]
                dq = (p["contracts"] - n_live) * ct
                f = (p["contracts"] - n_live) / p["contracts"]
                mk = float(x.get("markPx") or x.get("last") or p["entry"])
                pnl = p["side"] * (mk - p["entry"]) * dq
                p["booked"] = round(float(p.get("booked") or 0) + pnl, 6)
                R["realized"] = round(R.get("realized", 0.0) + pnl, 4)
                # botun yanıtı kaybolan kademe satışı mı: son 15 dk'da denendi VE küçülme o satışın miktarıyla aynı
                # (farklıysa tasfiye / otomatik küçültme ya da elle satış karışmıştır: kademe sayılmaz, uyarı verilir)
                lot = (D.specs().get(f"{c}-USDT-SWAP") or {}).get("lotSz") or 0
                mine = (time.time() * 1000 - p.get("red_try", 0) < 900_000
                        and abs((p["contracts"] - n_live) - float(p.get("red_sz") or -1)) <= max(lot * 0.5, 1e-9))
                R["trades"].append({"ts": int(time.time() * 1000), "sym": c, "side": "UZUN" if p["side"] > 0 else "KISA",
                                    "pnl": round(pnl, 2), "pct": round(pnl / (p["margin"] * f) * 100, 1) if p["margin"] else 0,
                                    "reason": "kısmi kapanış (tahmini)" if mine else "borsada küçüldü (tahmini)",
                                    "open": p["ts"], "real": True, "part": True})
                p.update(contracts=n_live, qty=n_live * ct, margin=p["margin"] * (1 - f))
                if mine:
                    p["lad_n"] = p.get("lad_n", 0) + 1
                p.pop("red_try", None), p.pop("red_sz", None)
                _protect(D, R, c, p)
                if mine:
                    _note(R, "exit", f"GERÇEK {c}: kısmi kapanış borsada doğrulandı · {n_live:g} sözleşme kaldı")
                else:
                    _note(R, "risk", f"GERÇEK {c}: pozisyon bot satmadan borsada küçüldü (kısmi tasfiye, otomatik küçültme ya da elle) · "
                          f"{n_live:g} sözleşme kaldı; sonucu anlık fiyattan tahmin edildi, OKX geçmişinden kontrol et")
            elif p.get("add_chk") and time.time() * 1000 - p.get("add_ts", 0) > OPEN_WAIT:
                p.pop("add_chk", None)  # ekleme emri borsaya ulaşmamış
            elif p.get("prot") and not p.get("closing"):
                if p.get("hand"):
                    _hand_prot(D, R, c, p, float(x.get("markPx") or x.get("last") or p.get("now") or p["entry"]))
                else:
                    _protect(D, R, c, p)
            p.update(now=float(x.get("markPx") or x.get("last") or p["entry"]), upl=float(x.get("upl") or 0),
                     liq=float(x.get("liqPx") or 0) or p.get("liq"), margin=float(x.get("margin") or x.get("imr") or p["margin"]))
            continue
        if not p.get("closing") and time.time() * 1000 - p["ts"] < 15000:
            continue  # yeni açıldı, borsa listesi henüz güncellenmedi
        if _split(D, R, c, p, None) == "hold":
            continue  # 1.201.0: bölünmede OKX pozisyonu kapatıp yeniden açarken liste bir süre boş gelebilir
        h, herr = None, False
        try:
            h = D.last_closed(c)
        except Exception:
            herr = True  # kapanış kaydı okunamadı (ağ): sonuç 0 yazılmaz, 10 dk boyunca yeniden sorulur
        if h and int(h.get("uTime") or 0) < p["ts"]:
            h = None  # eski bir pozisyonun kaydı
        kismi = bool(h) and str(h.get("type") or "") in ("1", "4", "5")  # tam kapanış henüz yazılmadı: 10 dk beklenir, sonra eldeki kayıt
        if (h is None or kismi) and time.time() - p.setdefault("gone_ts", time.time()) < (600 if herr or kismi else 20):
            continue  # borsanın kapanış kaydı birkaç saniye gecikebilir; kâr/zarar 0 yazılmasın
        pnl = float(h.get("realizedPnl") or h.get("pnl") or 0) if h else 0.0
        if h:
            pnl -= float(p.get("booked") or 0)  # borsanın sonucu pozisyonun tamamıdır; kademelerde yazılan düşülür
        reason = p.get("closing") or ("borsadaki zarar durdur / kâr al" if h else "borsada kapanmış")
        _record(R, c, p, pnl, float(h.get("closeAvgPx") or 0) if h else 0, reason)
        del R["pos"][c]
    # kayıtta olmayan pozisyon (ör. bot emir verdikten hemen sonra yeniden başladı): masa sahiplenir, yönetmeye devam eder
    for c, x in live.items():
        if (c not in R["pos"] and c in cfg.get("coins", []) and x.get("mgnMode", "isolated") == "isolated"
                and cfg.get("real") and c in cfg.get("_held", []) and c not in (R.get("opening") or {})):
            # yalnız masanın açmış olabileceği pozisyon sahiplenilir; elle açılan pozisyona dokunulmaz
            pos = float(x.get("pos") or 0)
            side = (1 if x.get("posSide") == "long" else -1) if x.get("posSide") in ("long", "short") else (1 if pos > 0 else -1)
            avg = float(x.get("avgPx") or 0)
            ctv = float((D.specs().get(f"{c}-USDT-SWAP") or {}).get("ctVal") or 1)  # 1.183.2: miktar = sözleşme × sözleşme değeri
            R["pos"][c] = {"side": side, "ts": int(float(x.get("cTime") or time.time() * 1000)), "entry": avg, "now": avg,
                           "qty": abs(pos) * ctv, "contracts": abs(pos), "margin": float(x.get("margin") or x.get("imr") or 0),
                           "stop": avg, "tp": avg, "liq": float(x.get("liqPx") or 0), "upl": float(x.get("upl") or 0),
                           "why": "borsada bulundu, sahiplenildi", "lev": int(float(x.get("lever") or 2))}
            _note(R, "info", f"{c} pozisyonu borsada bulundu; masa yönetimine alındı")
    _orphans(D, R, cfg, live)
    # gün başı ve zarar sınırları
    total = eq + R["harvest"] + R.get("taken", 0.0)  # taken: masadan elle çekilmiş kâr (fona alınan kâr gibi sayılır)
    want = float(cfg["real_budget"])
    if R["funded"] > 0 and not R["trades"] and not R["pos"] and not R["harvest"] and not R.get("realized"):
        # ilk işlemden önce taban = hesaptaki gerçek tutar (artık küçük USDT kâr sayılmaz). "Tüm geçmişi sil" işlem
        # listesini boşaltır ama masa işlem yapmıştır (realized ≠ 0): o zaman taban değişmez. Yoksa başlangıç, kâr/zarar
        # eklenmiş bakiyeye çekiliyor; zarardaki masada eksik kalan kısım fon hesabından yeniden tamamlanıyordu.
        R["funded"] = round(eq, 4)
    # 1.155.0: işlemlerin sonucu (gerçekleşen + açık) — hesaptan para çekilmesi bunu değiştirmez
    pl = R.get("realized", 0.0) + sum(p.get("upl", 0) for p in R["pos"].values())
    pl_prev = R.get("pl_prev")
    # karşılaştırma tabanı: bu eşitlemenin başındaki kayıtlı bakiye (botun kendi bütçe/kâr aktarımları ve Global spot
    # düzeltmesi bu tabana zaten yansıtılmıştır: prev)
    if (pl_prev is not None and prev > 0 and not stale and R["pos"] and not R.get("opening") and not R.get("fund_try")
            and not R.get("harv_try") and R.get("sync")):
        # Pozisyon AÇIKKEN hesaptan para çekildi mi: bakiyedeki düşüş işlemlerin sonucuyla açıklanamıyorsa
        # (fonlama ücreti / kur farkı payı: 0,5 USDT ya da bakiyenin %3'ü) fark çekim/aktarım sayılır; zarar sayılmaz,
        # masanın başlangıcı ve gün başı o kadar düşer. Eskiden bu düşüş günlük zarar sınırını tetikleyip bütün
        # pozisyonları kapatıyordu (kullanıcı Global'den para çekti, 15.12.2026).
        d = (prev - eq) - (pl_prev - pl)
        if d > max(0.5, 0.03 * prev):
            R["funded"] = round(max(0.0, R["funded"] - d), 4)
            R["day_eq"] = max(0.0, R["day_eq"] - d)
            _note(R, "info", f"Hesaptan {d:.2f} USDT çıkmış (çekim/aktarım; pozisyonlar açıkken); zarar sayılmadı")
    if not stale:  # 1.208.4: bakiye eski okumada dururken açık zarar büyür; aradaki fark "para girdi" sanılıp sınır gevşemesin
        R["pl_prev"] = round(pl, 4)
    if R["day"] != _day() or R.get("day_pl") is None:
        if R["day"] != _day():
            R["day"], R["day_eq"], R["halt"] = _day(), eq, ""
        R["day_pl"] = round(pl, 4)
    # Sayılmamış yatırma/aktarım: taban sabahki bakiyede kalmasın (günlük zarar sınırı küçük bakiyeye göre dolmasın)
    if not stale:
        _align_in(R, eq, pl)
    # Günlük zarar sınırı bakiyeye değil işlemlerin bugünkü sonucuna bakar: hesaptan para çekmek sınırı doldurmaz
    if (R["pos"] and not R["halt"] and R["day_eq"] > 0
            and pl - R["day_pl"] <= -R["day_eq"] * cfg["daily_loss_pct"] / 100):
        R["halt"] = R["day"]
        _note(R, "risk", f"Günlük zarar sınırı (%{cfg['daily_loss_pct']}) doldu; pozisyonlar kapatılıyor, bugün yeni işlem yok")
        _close_all(D, R, "günlük zarar sınırı")
    loss = R.get("realized", 0.0) + sum(p.get("upl", 0) for p in R["pos"].values() if not p.get("hand"))  # yalnız işlemlerden gelen sonuç (1.183.2: elle pozisyonun açık zararı masayı durdurmaz)
    floor, limit = _loss_floor(R, cfg, loss)
    R["loss_left"] = round(max(0.0, loss - floor), 2)  # uygulama: masayı durduran kayba kalan tutar
    R["loss_max"] = round(limit, 2)                     # uygulama: masayı durduran kayıp (masadaki gerçek paraya göre)
    if R["dead"].startswith("toplam zarar") and not R["pos"] and loss > floor and _false_stop(R, loss):
        # durma, hesaptan para çıkışı zarar sanıldığı için olmuştu (işlemlerin sonucu sınırın içinde):
        # başlangıç, borsadaki tutara göre yeniden kurulur ve masa açılır
        R["dead"], R["funded"] = "", round(max(0.0, total - loss), 4)
        _note(R, "info", "Masa yeniden açıldı: durma, hesaptan para çıkışı zarar sanıldığı için olmuştu")
    if not R["dead"] and cfg.get("son") != "bosalt" and ((R["funded"] > 0 and total - R["funded"] <= floor) or loss <= floor):
        R["dead"] = (f"toplam zarar {config.usdt(limit)} sınırına ulaştı" if floor == -limit
                     else f"toplam zarar sınırına ulaştı (kâr zirvesinden {config.usdt(limit)} geri verildi)")
        R.pop("dead_at", None)
        if loss <= floor:
            R["dead_at"] = round(loss, 4)  # gerçek zararla durdu: sınır sonradan gevşese de kendiliğinden açılmaz (_false_stop)
        _note(R, "risk", f"MASA DURDU: {R['dead']}. Ayarlardan yeniden başlatılana kadar işlem yok")
        _close_all(D, R, "toplam zarar sınırı")
    if stale:
        return  # bakiye bu turda güvenilir değil: para aktarımı (bütçe / kâr / geri alma) bir sonraki eşitlemede
    # bütçe: fon hesabından işlem hesabına (yalnız bir kez / bütçe artınca); kâr: pozisyon yokken fona geri
    ht = R.pop("harv_try", None)
    if ht and (R["pos"] or time.time() - ht.get("ts", 0) > 300):
        ht = None  # yalnız hemen sonraki eşitlemelerde ve pozisyon yokken geçerli (sonraki bir zarar "kâr alındı" sanılmasın)
    # Doğrulama kaydı her eşitlemede kaldırılır (eskiden yalnız "bütçe hâlâ eksik" iken kaldırılıyordu: para ulaşıp bütçe
    # tamamlanınca kayıt kalıcı kalıyor, hesaptan para çıkışı algılaması (not R.get("fund_try")) bir daha çalışmıyordu)
    # Para ulaşmışsa bütçe ayarı o arada değişmiş ya da masa durmuş olsa da kayda geçer (yoksa gelen para kâr sanılırdı).
    ft = R.pop("fund_try", None)
    rt = R.get("ret_try")
    if rt and time.time() - rt["ts"] >= 60:
        # Futures → Global geçişinin yanıtı kaybolmuştu: sonuç önce aktarımın kendi kimliğiyle borsaya sorulur (bakiye o
        # arada başka yoldan artmış olabilir). Yapılmadıysa istek yeniden açılır; yapıldıysa ("Hesaptan … çıkmış" diye
        # kayda geçti) ikinci kez gönderilmez. Borsa 30 dk yanıt veremezse eski bakiye karşılaştırmasına dönülür.
        st = D.ex.move_state(rt["cid"]) if rt.get("cid") and hasattr(D.ex, "move_state") else None
        if st in ("failed", "none"):
            R.pop("ret_try", None)
            if R.get("ret") == rt["id"]:
                R["ret"] = rt["old"]
        elif st == "success":
            R.pop("ret_try", None)
        elif not rt.get("cid") or time.time() - rt["ts"] >= 1800:
            R.pop("ret_try", None)
            if R.get("ret") == rt["id"] and not R["pos"] and eq > rt["eq"] - rt["amt"] * 0.1:
                R["ret"] = rt["old"]
    if time.time() < R.get("move_wait", 0):
        # borsa az önce bir aktarımı reddetti: aktarım 5 dk denenmez (her eşitlemede yeniden istenmesin); doğrulama kayıtları korunur
        if ft:
            R["fund_try"] = ft
        if ht:
            R["harv_try"] = ht
    else:
        try:
            if ft and eq >= ft["eq"] + ft["amt"] * 0.9:
                # Önceki bütçe aktarımının yanıtı ağda kaybolmuştu ama para işlem hesabına ulaşmış: ikinci kez gönderilmez
                R["funded"] = round(ft["base"] + ft["amt"], 4)
                _note(R, "info", f"{config.usdt(ft['amt'])} fon hesabından işlem hesabına geçmiş (doğrulandı; gerçek masa bütçesi {config.usdt(R['funded'])})")
                R["day_eq"] = round(float(R.get("day_eq") or 0) + ft["amt"], 4)
                # Aynı anda hesaba ayrıca para girdiyse (doğrulanan aktarımın üstü) o da tabana yazılır
                over = eq - (ft["eq"] + ft["amt"])
                if over > max(0.5, 0.03 * max(eq, 0.01)):
                    R["funded"] = round(R["funded"] + over, 4)
                    R["day_eq"] = round(R["day_eq"] + over, 4)
                    _note(R, "info", f"Hesaba {over:.2f} USDT girmiş (yatırma/aktarım); kâr sayılmadı")
            elif cfg.get("real") and not cfg.get("son") and not R["dead"] and R["funded"] < want:  # emekli masa (son) Fon'dan para çekmez
                from . import gspot
                # Global spot'a ayrılan para ve Simya payı birikimi (transfer.MRES) futures bütçesine alınmaz
                free = max(0.0, D.ex.funding("USDT") - gspot.FUNDRES["v"] - transfer.MRES["v"] - transfer.HOLD["v"] - atilim.wait())  # Atılım'ın beklediği ve Atılım'dan dönen para alınmaz
                base = eq if R["funded"] <= 0 else R["funded"]
                amt = min(max(0.0, want - base), free)
                if R["funded"] <= 0 and amt < 1 and base >= 1:
                    R["funded"] = round(min(base, want), 4)
                if amt < 1 and base < 1 and not R.get("nofund"):
                    # bütçe ayarlı ama aktarılacak para yok: masa işlem açamaz; sebep bir kez yazılır (para gelince silinir)
                    R["nofund"] = True
                    _note(R, "risk", "Futures bütçesi aktarılamıyor: Global fon hesabında futures için boş USDT yok; para gelince otomatik aktarılır")
                if amt >= 1 or base >= 1:
                    R.pop("nofund", None)
                if amt >= 1:
                    R["funded"] = base
                    R["fund_try"] = {"eq": eq, "amt": amt, "base": base}  # yanıt kaybolursa: bir sonraki eşitlemede bakiyeden doğrulanır
                    try:
                        D.ex.move("USDT", amt, transfer.FUNDING, transfer.TRADING)
                    except RuntimeError:
                        R.pop("fund_try", None)  # borsa açıkça reddetti: para gitmedi
                        raise
                    R.pop("fund_try", None)
                    R["funded"] = round(R["funded"] + amt, 4)
                    _note(R, "info", f"{config.usdt(amt)} fon hesabından işlem hesabına geçti (gerçek masa bütçesi {config.usdt(R['funded'])})")
                    R["eq"], R["avail"] = round(eq + amt, 4), round(avail + amt, 4)
                    # gün başı 0 olsa da (boş hesap) giren bütçe günlük sınırın tabanıdır
                    R["day_eq"] = round(float(R.get("day_eq") or 0) + amt, 4)
            elif (cfg.get("ret") and cfg["ret"] != R.get("ret") and not R["pos"] and not R.get("opening")
                  and (R["funded"] > want + 0.5 or cfg.get("son") == "bosalt")):
                # 6: Futures → Global aktarımı: bütçe düşürüldü, fazlası (yalnız masanın kendi parası) fon hesabına döner
                old, R["ret"] = R.get("ret"), cfg["ret"]
                son = cfg.get("son") == "bosalt"  # 1.228.1: emekli masanın artan parasının tamamı (kârı da) Fon'a döner
                amt = math.floor(min(1e9 if son else R["funded"] - want, max(0.0, eq - want), avail) * 100) / 100
                if amt >= 0.5:
                    cid = "fr" + os.urandom(8).hex()
                    R["ret_try"] = {"eq": eq, "amt": amt, "id": cfg["ret"], "old": old, "ts": time.time(), "cid": cid}
                    try:
                        D.ex.move("USDT", amt, transfer.TRADING, transfer.FUNDING, cid)
                    except RuntimeError:
                        R.pop("ret_try", None)
                        R["ret"] = old  # borsa açıkça reddetti: istek kaybolmasın, 5 dk sonra yeniden denenir
                        raise
                    R.pop("ret_try", None)
                    R["funded"] = round(R["funded"] - amt, 4)
                    R["eq"], R["avail"] = round(eq - amt, 4), round(avail - amt, 4)
                    R["day_eq"] = max(0.0, R["day_eq"] - amt)
                    _note(R, "info", f"{config.usdt(amt)} futures'tan Global fon hesabına geçti" + ("" if son else f" (bütçe {config.usdt(R['funded'])})"))
                elif not son:
                    _note(R, "info", "Futures'tan geri alınacak boş para yok (pozisyon ya da zarar)")
            elif ht and eq <= ht["eq"] - ht["amt"] * 0.9:
                # Önceki kâr aktarımının yanıtı kaybolmuştu ama para fona geçmiş: kâr sayılır (zarar sanılıp masa durmasın)
                amt = ht["amt"]
                R["harvest"] = round(R["harvest"] + amt, 4)
                _note(R, "info", f"Kâr {amt:.2f} USDT fon hesabına alınmış (doğrulandı; KASA süpürmesine dahil olur)")
                R["day_eq"] = max(0.0, R["day_eq"] - amt)
            elif cfg.get("_harvest", True) and not cfg.get("son") and not R["pos"] and R.get("realized", 0) - R["harvest"] - R.get("taken", 0.0) >= 1 and eq > want + 1:
                # Kâr fona yalnız KASA'ya süpürme açıkken (Çekim izni) alınır. Kapalıyken kâr masada kalır: sonraki işlemlerin
                # risk ve teminat hesabı büyüyen kasaya göre yapılır (bileşik büyüme). İzin sonradan açılırsa birikmiş kâr
                # (pozisyon yokken) buradan fona alınır; başlangıç (funded) ikisinde de değişmez.
                amt = math.floor(min(eq - want, R.get("realized", 0) - R["harvest"] - R.get("taken", 0.0)) * 100) / 100  # yalnız gerçekleşen kâr
                if amt >= 1 and avail >= amt:
                    R["harv_try"] = {"eq": eq, "amt": amt, "ts": time.time()}
                    try:
                        D.ex.move("USDT", amt, transfer.TRADING, transfer.FUNDING)
                    except RuntimeError:
                        R.pop("harv_try", None)
                        raise
                    R.pop("harv_try", None)
                    R["harvest"] = round(R["harvest"] + amt, 4)
                    _note(R, "info", f"Kâr {amt:.2f} USDT fon hesabına alındı (KASA süpürmesine dahil olur)")
                    R["eq"] = round(eq - amt, 4)
                    R["day_eq"] = max(0.0, R["day_eq"] - amt)
        except RuntimeError as e:
            # borsa aktarımı açıkça reddetti (para gitmedi): eşitlemenin geri kalanı (kasa seyri, eşitleme zamanı,
            # hayalet kayıt temizliği) yarıda kalmasın; 5 dk sonra yeniden denenir
            R["move_wait"] = time.time() + 300
            msg = str(e)[:120]
            if msg != R.get("move_err"):
                R["move_err"] = msg
                _note(R, "risk", f"Para aktarımı borsada reddedildi: {msg}; 5 dk sonra yeniden denenecek")
        else:
            R.pop("move_err", None)
    if not R["equity"] or time.time() * 1000 - R["equity"][-1][0] >= 15 * 60000:
        R["equity"].append([int(time.time() * 1000), round(R["eq"] + R["harvest"], 2)])
        R["equity"] = R["equity"][-700:]


def loss_cap(ml, base):
    """1.192.1: masadaki paraya eşit ya da ondan büyük sınır hiç tetiklenmez (kaybedilemeyecek tutar); yerine paranın
    CORE_MAX_LOSS oranı kullanılır. Yalnız küçültür; paradan küçük sınıra dokunmaz. Uygulama: levLoss."""
    from . import kaldirac
    return round(kaldirac.CORE_MAX_LOSS * base, 4) if base > 0 and ml >= base else ml


def _loss_floor(R, cfg, loss):
    """Masayı tamamen durduran sonuç seviyesi (işlemlerin toplam kâr/zararı bunun altına inerse masa durur) ve sınır.
    Eski kural: başlangıçtan "max_loss" kadar zarar (floor = −max_loss). Kâr masada bileşirken bu kural kazanılmış
    kârın tamamını da geri verirdi (30 USDT'lik masa 300 olduktan sonra ancak 9'a inince dururdu). Otomatik kurallar
    + bileşik kâr açıkken sınır kâr zirvesinden ölçülür: sınır = max(max_loss, zirvedeki kasa × CORE_MAX_LOSS).
    Hiç kâr yokken (zirve 0) eski kuralla birebir aynıdır. Para ekleme/çıkarma zirveyi değiştirmez (yalnız işlem sonucu).
    Geçmiş test (bileşik, 54 koşu: 3/5/10x, 13 coin kümesi, 6 başlangıç): zirveden %70 yalnız 2 koşuda tetiklendi,
    %60 10, %50 37 koşuda (olağan düşüşlerde durdurur); başlangıçtan %70 hiç tetiklenmedi (kâr sonrası korumuyor)."""
    ml = abs(cfg["max_loss"])
    # Sınır ayardaki bütçeye göre girilir/ölçeklenir; masaya bütçeden az para geçtiyse (fon hesabında o kadar yoktu)
    # aynı oranla küçülür. Yoksa 5 USDT'lik masada 28 USDT'lik sınır hiç tetiklenmez (masa hiç durmaz).
    want = float(cfg.get("real_budget") or 0)
    if 0 < R["funded"] < want:
        ml = ml * R["funded"] / want
    from . import kaldirac
    if cfg.get("_harvest", True) or cfg.get("auto", True) is False:
        ml = loss_cap(ml, R["funded"])
        return -ml, ml
    R["peak"] = round(max(float(R.get("peak") or 0.0), loss), 4)
    # zirvedeki kasa = başlangıç + zirve kâr − masadan çıkmış kâr (fona alınan / elle çekilen): masada olmayan para
    # sayılmaz (yoksa Çekim izni açık→kapalı geçişinde sınır masadaki paradan büyük çıkar, masa hiç durmazdı)
    base = max(0.0, R["funded"] + R["peak"] - R["harvest"] - R.get("taken", 0.0))
    if base <= 0 and not R.get("fund_try") and not any(p.get("hand") for p in R["pos"].values()):
        # (yanıtı beklenen bütçe aktarımında gelen para, elle pozisyonda açık kâr henüz kayıtta değildir: taban yanıltır, eski kural)
        # 1.208.2: çekilen para kayıttaki başlangıç + kârı aşmış, kayıt sıfıra inmiş: eskiden ayardaki büyük sınır aynen
        # kalıyordu. Masada gerçekten duran paraya göre küçülür. 1 USDT'nin altında işlem açılamaz: durma da tetiklenmez.
        eq, dd = max(0.0, float(R.get("eq") or 0)), R["peak"] - loss
        # 1 USDT altında işlem açılamaz: durma tetiklenmesin diye sınır çekilmenin hemen üstünde kalır.
        # 1 USDT ve üstünde sınır, zirvedeki paranın %70'i. İki kural 1 USDT'de aynı sayıya yaklaşır (kopukluk yok).
        raw = kaldirac.CORE_MAX_LOSS * (eq + dd)
        limit = min(ml, raw if eq >= 1 else max(raw, dd + max(0.01, kaldirac.CORE_MAX_LOSS * eq)))
        if eq < 1:
            limit = min(ml, dd + max(0.01, kaldirac.CORE_MAX_LOSS * eq))
            # kopukluk: 1 USDT'nin hemen altında sınır, 1 USDT'deki sınırdan birden gevşemesin
            at1 = min(ml, kaldirac.CORE_MAX_LOSS * (1 + dd))
            if dd < at1:
                limit = min(limit, at1)
        return R["peak"] - limit, limit
    limit = max(loss_cap(ml, base), kaldirac.CORE_MAX_LOSS * base)
    return R["peak"] - limit, limit


def _false_stop(R, loss):
    """Durmuş masa kendiliğinden yalnız durma yanlış alarmsa açılır (para çıkışı zarar sanılmış, işlem sonucu sınırın
    içinde). İşlem zararıyla durmuşsa sınır sonradan gevşese de (En fazla kayıp artırıldı / bütçeyle ölçeklendi, Çekim
    izni açılıp kapandı) durmuş kalır: yalnız Ayarlar'daki "Yeniden başlat" açar. Eski kayıtta (dead_at yok) durma
    anındaki sınır durma metninden okunur."""
    if R.get("dead_at") is not None:
        return False
    # eski kayıt "toplam zarar 12.5 $ …", yenisi "toplam zarar 12,50 USDT …" (ondalık virgül)
    m = re.match(r"toplam zarar ([0-9.,e+]+) (?:\$|USDT)", R["dead"])
    try:
        return not m or loss > -float(m.group(1).replace(",", "."))
    except ValueError:
        return True


# Fonlama bekçisi: pozisyon tutulurken her 8 saatte bir ödenen fonlama yüksekse o yöne yeni giriş yapılmaz.
# Fonlama +%0,05'in üstündeyse uzun, −%0,05'in altındaysa kısa açılmaz (uzun/kısa taraf o kadar fazla öder).
# Yalnız giriş engeller; açık pozisyona, stoplara ve kapatmaya dokunmaz. Veri okunamazsa engel konmaz (eski davranış).
FUND_MAX = 0.0005
_FUND = {}  # coin -> (okuma anı, oran)


def funding(c):
    v = _FUND.get(c)
    if v and time.time() - v[0] < 300:
        return v[1]
    try:
        from . import httpcache
        d = (httpcache.get_json(f"https://www.okx.com/api/v5/public/funding-rate?instId={c}-USDT-SWAP",
                           timeout=4, headers={"User-Agent": "masal/1.0"}).get("data") or [{}])[0]
        rate = float(d.get("fundingRate") or 0)
    except Exception:
        return None
    _FUND[c] = (time.time(), rate)
    return rate


# Seans bekçisi (hisse masası): ABD borsası hafta sonu kapalı; OKX'te hisse vadelisi 7/24 işlem görse de fiyat ince
# ve pazartesi açılışında sıçrayabilir (stop beklenen fiyattan uzakta çalışabilir). Cuma kapanışı (16:00 New York) –
# pazartesi açılışı (09:30 New York) arası hisselerde yeni giriş açılmaz; açık pozisyonlara, stoplara ve kapatmaya
# dokunmaz. UTC karşılığı ABD yaz saatinde cuma 20:00 – pazartesi 13:30, kış saatinde cuma 21:00 – pazartesi 14:30
# (eskiden yıl boyu yaz saati kullanılıyordu: kışın pazartesi açılıştan bir saat önce giriş serbest kalıyordu).
# HISSE: run.lev_view doldurur.
HISSE = set()
# Hisse payı (Futures parasının yüzdesi, Ayarlar › Hisse): hisse masası açıkken para iki kese gibi ayrılır. Hisseler
# kasanın bu payıyla, kripto kalanıyla boyutlanır; bir tarafın açık teminatı kendi payını aşamaz (biri ötekinin parasını
# kullanmaz). Para eklendikçe iki pay da birlikte büyür. 0 = ayrım yok (eski ortak bütçe). run.lev_view doldurur.
HISSE_PCT = 0.0


def _share(R, c):
    """Bu coinin tarafına ayrılan kasa oranı ve o tarafın şu an bağlı teminatı: (oran, kullanılan)."""
    if HISSE_PCT <= 0:
        return 1.0, 0.0
    stock = c in HISSE
    used = sum(float(p.get("margin") or 0) for k, p in R["pos"].items() if (k in HISSE) == stock)
    return (HISSE_PCT if stock else 1.0 - HISSE_PCT), used


def us_dst(now):
    """ABD yaz saati mi (mart'ın 2. pazarı 07:00 UTC – kasım'ın 1. pazarı 06:00 UTC arası)."""
    y = time.gmtime(now).tm_year

    def sunday(month, nth, hour):
        first = calendar.timegm((y, month, 1, hour, 0, 0))
        return first + (((6 - time.gmtime(first).tm_wday) % 7) + 7 * (nth - 1)) * 86400
    return sunday(3, 2, 7) <= now < sunday(11, 1, 6)


# ABD borsası (NYSE) tam gün tatilleri: 2026–2028 (NYSE resmî takvimi). Liste biterse yalnız hafta sonları geçerli kalır.
US_HOLIDAYS = {
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
    "2028-01-17", "2028-02-21", "2028-04-14", "2028-05-29", "2028-06-19", "2028-07-04", "2028-09-04", "2028-11-23", "2028-12-25"}


def _trading_day(ny_ts):
    t = time.gmtime(ny_ts)
    return t.tm_wday < 5 and time.strftime("%Y-%m-%d", t) not in US_HOLIDAYS


def stock_closed(now=None):
    """ABD borsası kapalı arası mı (New York saati; yaz/kış saati hesaba katılır): işlem günü olmayan gün (hafta sonu,
    resmî tatil) ile bir önceki işlem gününün 16:00'ı ve bir sonraki işlem gününün 09:30'u arası. Hafta içi geceler açık sayılır."""
    now = now if now is not None else time.time()
    ny = now - (4 if us_dst(now) else 5) * 3600  # New York duvar saati
    t = time.gmtime(ny)
    m = t.tm_hour * 60 + t.tm_min
    if not _trading_day(ny):
        return True
    return m >= 16 * 60 and not _trading_day(ny + 86400) or m < 9 * 60 + 30 and not _trading_day(ny - 86400)


def _slots(cfg, c, share):
    """Teminat paydası: taraf başına pozisyon hakkı (hisse payı ve ayrı haklar açıkken), yoksa Futures max_pos; en az 3."""
    from . import kaldirac as _k
    n = cfg.get("max_pos")
    if share < 1 and _k.HISSE_MAX:
        n = _k.HISSE_MAX if c in HISSE else (_k.KRIPTO_MAX or n)
    return max(3, int(n or 3))


def entry_block(c, side):
    """Yeni girişi engelleyen haber, fonlama ya da seans sebebi; yoksa None. Yalnız okuma, emir vermez."""
    if c in HISSE and stock_closed():
        return "seans: ABD borsası kapalı (hafta sonu / tatil)"
    hb, why = haber.banned(f"{c}-USDT")
    if hb:
        return f"haber: {why}"
    f = funding(c)
    if f is not None and side * f > FUND_MAX:
        return f"fonlama %{f * 100:.3f} ({'uzun' if side > 0 else 'kısa'} taraf öder)"
    return None


def _other(c):
    """Aynı coinde Atılım masasının pozisyonu var mı? OKX aynı coindeki pozisyonları birleştirir: ikisi birden tutamaz."""
    from . import atilim
    return atilim.holds(c)


def _say(e):
    """Borsanın kullanıcıdan iş istediği retler düz Türkçe (1.205.0); ötekiler borsanın yazdığı gibi."""
    s = str(e)
    if "54092" in s:  # hisse / emtia vadelisi: hesap başına bir kez, yalnız uygulamadan onaylanır
        return "OKX hisse vadelisi için onay istiyor: OKX Global uygulamasında bir hisse vadelisini açıp emir ekranında çıkan uyarıyı kabul et (54092)"
    if "59113" in s:
        return "OKX emir için 2. seviye kimlik doğrulaması istiyor: OKX Global uygulamasında kimlik doğrulamasını tamamla (59113)"
    return s


def ak_moves(D, R, rule_of, move):
    """Al-kaç açılınca ya da kuralı ekrandan değişince açık işlemlerin borsadaki zarar durdur ve hedefi kuralın yerine taşınır
    (1.219.0: eski stratejiyle açılmış, Al-kaç'ı ilk kez gören işlem de; 1.217-1.218.1'de yalnız not ediliyordu). Emir zaten
    oradaysa borsaya gidilmez. Elle açılmış, kapanan, bölünme bekleyen ya da koruması yeniden kurulan işleme dokunulmaz; fiyat
    yeni seviyeyi geçmişse de dokunulmaz: masa o işlemi zaten kendi kuralıyla kapatır. Yeni stop tasfiyeye yakınsa (açılıştaki
    0,8 / kaldıraç sınırı) eski yerinde kalır. İz sürerek taşınmış ya da kâra geçmiş stop yeni kuraldan sıkıysa korunur:
    kilitlenen kâr gevşetilmez. "yapıldı" notu yalnız emir kurulduysa yazılır. move False dönerse borsadaki emirler masanın
    değildir: dokunulmadı, bir kez yazılır."""
    for c, p in list(R["pos"].items()):
        r = rule_of(c)
        if not r or p.get("hand") or p.get("closing") or p.get("prot") or p.get("add_chk") or not p.get("entry") \
                or p.get("gone_ts") or p.get("lv_ts") or p.get("ca_told") or (p.get("ak_fk") == [r["sl"], r["tp"]] and time.time() < (p.get("ak_next") or 0)):
            continue
        k = [r["sl"], r["tp"]]
        same = p.get("ak_r") == k
        if same and p.get("ak_v"):
            continue
        sd, e, x = p["side"], p["entry"], float(p.get("now") or 0)
        st, tp = e * (1 - sd * r["sl"]), e * (1 + sd * r["tp"])
        old = [p["stop"], p["tp"]]
        won = old[0] != old[1] and sd * (old[0] - e) > e * 0.0005  # stop girişin kâr tarafında (stop = hedef: bilinmiyor)
        keep = (p.get("trailed") or won) and sd * (old[0] - st) > 0
        if keep:
            st = old[0]
        tol = 0.005 if same else 0.0002  # bu kuralla açılan işlemde stop sinyal fiyatından kurulur, giriş az farklı dolar
        if not p.get("ak_redo") and all(a and abs(a / b - 1) <= tol for a, b in ((old[0], st), (old[1], tp))):
            p["ak_r"], p["ak_v"] = k, 1
            for f in ("ak_n", "ak_next", "ak_fk"):
                p.pop(f, None)
            continue
        if not x or sd * (x - st) <= 0 or sd * (tp - x) <= 0:
            continue
        if r["sl"] >= 0.8 / float(p.get("lev") or 1) and not keep:
            if p.get("ak_far") != k:
                p["ak_far"] = k
                _note(R, "risk", f"{c}: yeni zarar kes bu kaldıraçta tasfiyeye çok yakın; borsadaki zarar durdur eski yerinde kaldı")
            continue
        p["ak_old"] = old  # borsadaki emir bu yerden tanınır; taşınamazsa kayıt buraya döner
        p["stop"], p["tp"], p["ak_r"], p["ak_v"] = st, tp, k, 1
        if p.get("ak_fk") != k:
            p.pop("ak_n", None)  # yeni kural: bekleme baştan sayılır
        res = move(c, p)
        p.pop("ak_old", None)
        if p.get("prot") or p["ak_r"] != k:
            p.pop("ak_v", None)
            p["ak_fk"] = k  # bekleme yalnız bu kural için: kullanıcı kuralı değiştirirse hemen denenir
            continue  # kurulamadı: Futures'ta _sync, Atılım'da sonraki tur yeniden dener
        for f in ("ak_redo", "ak_n", "ak_next", "ak_fk"):  # yerinde: eski kuralın beklemesi, ona dönülünce engel olmasın
            p.pop(f, None)
        if res is False:
            p["stop"], p["tp"] = old
            _note(R, "risk", f"{c}: borsadaki zarar durdur / kâr al botun kaydıyla uyuşmuyor; emirlerine dokunulmadı, Al-kaç yüzdesinde satışı bot yapar")
            continue
        if not keep:
            p.pop("trailed", None)  # stop artık kuralın yeri: kullanıcı sonra genişletirse izler
        _note(R, "info", f"{c}: Al-kaç kuralı uygulandı; borsadaki zarar durdur {st:.6g}, kâr al {tp:.6g} yapıldı")


def ak_later(p):
    """Taşınamadı: 1 dk sonra, üst üste olmuyorsa gittikçe seyrek (en çok saatte bir) yeniden denenir."""
    p["ak_n"] = min(6, p.get("ak_n", 0) + 1)
    p["ak_next"] = time.time() + min(3600, 30 * 2 ** p["ak_n"])


def ak_off(R):
    """Al-kaç kapalıyken kural notu silinir: yeniden açılınca eldeki işlemlerin koruması yine kuralın yerine taşınsın."""
    for p in R["pos"].values():
        for f in ("ak_r", "ak_v", "ak_far", "ak_next", "ak_n", "ak_fk"):
            p.pop(f, None)


def ak_put(D, R, c, p):
    """ak_moves'un borsa adımı (Futures ve Hisse). Taşınamazsa: eski emir duruyorsa kayıt eski yerine döner ve 1 dk sonra
    yeniden denenir; stop kalmadıysa koruma hemen yeniden kurulur."""
    try:
        return D.retarget(c, p["side"], p["ak_old"], [p["stop"], p["tp"]], float(p.get("contracts") or 0))
    except Exception as e:
        try:
            kept = D.has_stop(c, p["side"])
        except Exception:
            kept = True  # sorulamadı: kayıt eski yerde kalır
        if kept:
            p["stop"], p["tp"] = p["ak_old"]
            p["ak_r"] = None
            ak_later(p)
        else:
            _protect(D, R, c, p)
        R["err"] = f"{c} koruması taşınamadı, yeniden denenecek: {e}"[:200]


def _mk(D, R):
    """Ucuz giriş sayacı: [denenen, kuyrukta dolan]."""
    if getattr(D, "mk", None) is not None:
        a = R.setdefault("mk", [0, 0])
        a[0], a[1] = a[0] + 1, a[1] + bool(D.mk)
        D.mk = None


def _ak_r(cfg, c, why, sl, tp):
    """Emrin kurulduğu Al-kaç kuralı [zarar, kâr]: açılışla ilk eşitleme arasında kural değişirse ak_moves fark eder. Al-kaç girişi değilse None."""
    r = (cfg.get("ak") or {}).get("hisse" if c in HISSE else "fut")
    if not r or not str(why).startswith("Al-kaç"):
        return None
    return [a if abs(a - b) < 1e-6 else round(b, 6) for a, b in ((r["sl"], sl), (r["tp"], tp))]


def _need(R, cfg, c, share, slots, lev, loss, mrg):
    """En küçük işlem için masada gereken en az para (USDT); ekranda gösterilir, karara girmez."""
    try:
        eq = max(mrg / 0.97 * min(slots, 3), loss * 100 / (3 * cfg["risk_pct"])) / (share or 1)
        k, now = "h" if c in HISSE else "k", int(time.time() * 1000)
        N = R.setdefault("need", {})
        old = N.get(k)
        if not old or now - old[1] > 86400_000 or eq <= old[0] or old[2] == c:
            N[k] = [round(eq, 2), now, c]
    except (TypeError, ValueError, ZeroDivisionError, KeyError):
        pass


def _open(D, R, cfg, ev):
    _, c, side, px, dist, tpd, why = ev
    name = "UZUN" if side > 0 else "KISA"
    bad = ("masa durdu" if R["dead"] else "günlük zarar sınırı dolu" if R["halt"] else
           "kural yenileyici yeni girişi kapattı" if cfg.get("hold") and c not in HISSE else
           "kural yenileyici hisse girişini kapattı" if cfg.get("hisse_hold") and c in HISSE and why != "elle açıldı" else
           (cfg.get("port_why") or "portföy düşüş freni") if cfg.get("port_hold") else
           "zaten açık" if c in R["pos"] else "önceki emrin sonucu doğrulanıyor" if c in (R.get("opening") or {})
           else "Atılım masasında açık" if _other(c)
           else "bütçe henüz aktarılmadı" if R["funded"] <= 0 else None)
    if bad:
        _note(R, "risk", f"GERÇEK ENGEL {c} {name}: {bad}")
        return
    blk = entry_block(c, side)
    if blk:
        _note(R, "risk", f"GERÇEK ENGEL {c} {name}: {blk}")
        return
    lev = lev_of(cfg, R)
    sp = D.specs().get(f"{c}-USDT-SWAP")
    if not sp:
        _note(R, "risk", f"GERÇEK ENGEL {c}: sözleşme bilgisi yok")
        return
    if sp.get("lever") and lev > sp["lever"]:
        lev = max(1, int(sp["lever"]))  # sözleşmenin sınırı seçilen kaldıraçtan düşükse (ör. 10x'lik hisse) o kullanılır
    if dist / px >= 0.8 / lev:
        # zarar durdur, tasfiye fiyatına çok yakın (ya da ötesinde): bu kaldıraçla stop çalışmadan pozisyon tasfiye olur
        _note(R, "risk", f"GERÇEK ENGEL {c} {name}: stop %{dist / px * 100:.1f} uzakta, {lev}x kaldıraçta tasfiyeye çok yakın")
        return
    eq0 = R["eq"] or R["funded"]
    share, used = _share(R, c)
    eq = eq0 * share  # hisse payı açıkken bu tarafın kesesi (kapalıyken bütün kasa)
    free = min(R["avail"], max(0.0, eq - used)) if share < 1 else R["avail"]  # öteki tarafın payına dokunulmaz
    if free <= 0:
        # Açık pozisyon yokken boş teminat sıfırsa sebep pay değil, masada para olmamasıdır (bütçe fon hesabından gelmedi)
        why = ("masada boş USDT yok (bütçe Global fon hesabından aktarılamadı)" if not R["pos"] and R["avail"] <= 0
               else f"{'hisse' if c in HISSE else 'kripto'} payı dolu")
        _note(R, "risk", f"GERÇEK ENGEL {c} {name}: {why}")
        return
    # teminat pozisyon başına kasanın 1/en fazla pozisyon'u (en az 1/3'ten büyük değil): pozisyon sayısı artınca
    # her biri küçülür, aynı kasayla daha çok işlem açılabilir
    slots = _slots(cfg, c, share)  # taraf başına hak
    cap = min(eq / slots, free) * 0.97  # ücret ve yuvarlama payı
    risk = eq * cfg["risk_pct"] / 100
    qty = min(risk / dist, cap * lev / px)
    n = math.floor(qty / sp["ctVal"] / sp["lotSz"] + 1e-9) * sp["lotSz"]
    if n < sp["minSz"]:
        n = sp["minSz"]  # en küçük sözleşme: teminata sığıyor ve risk hedefin 3 katını aşmıyorsa kabul
        # Ölçek (küçük kasa): kasa/pozisyon sayısı payı en küçük sözleşmeye yetmiyorsa pay kasanın 1/3'üne kadar
        # genişler (eski alt sınır; kullanılabilir teminatı aşamaz). Risk sınırı (hedefin 3 katı) aynen geçerlidir.
        cap = max(cap, min(eq / 3, free) * 0.97)
        if n * sp["ctVal"] * px / lev > cap or n * sp["ctVal"] * dist > 3 * risk:
            _need(R, cfg, c, share, slots, lev, n * sp["ctVal"] * dist, n * sp["ctVal"] * px / lev)
            _note(R, "risk", f"GERÇEK ENGEL {c} {name}: en küçük işlem bile bütçe/risk sınırını aşıyor")
            return
    stop, tp = px - side * dist, max(px + side * tpd, sp["tickSz"])  # kısa yönde uzak kâr al (24 ATR) sıfırın altına inmesin: borsa emri reddederdi
    D.lever(c, side, lev)  # burada hata olursa emir gönderilmemiştir (bekleyen kayıt açılmaz)
    cl = CL + os.urandom(12).hex()
    # Emir kimliği gönderimden ÖNCE kayda geçer: yanıt kaybolsa da (ya da bot o an yeniden başlasa da) emir ve
    # pozisyonu bu kimlikle bulunur; pozisyon sahipsiz kalmaz, emir ikinci kez verilmez.
    R.setdefault("opening", {})[c] = {"cl": cl, "side": side, "ts": int(time.time() * 1000), "stop": stop, "tp": tp,
                                      "lev": lev, "why": why, "ct": sp["ctVal"], "ak_r": _ak_r(cfg, c, why, dist / px, tpd / px)}
    try:
        avg, filled = D.open(c, side, n, stop, tp, lev, cl, maker=bool(cfg.get("maker")))
    except Exception as e:
        if _rejected(e):
            R["opening"].pop(c, None)  # borsa emri açıkça reddetti: pozisyon yok
            raise
        R["opening"][c]["ask"] = int(time.time() * 1000)  # "ulaşmamış" sayma süresi belirsizliğin başladığı andan ölçülür
        _note(R, "risk", f"GERÇEK {c} {name}: açma emrinin sonucu öğrenilemedi (bağlantı); borsadan doğrulanacak, emir iki kez verilmez")
        return
    w = R["opening"].pop(c, None) or {}
    _book(R, c, R_pos(side, avg, filled, sp["ctVal"], lev, stop, tp, why))
    if w.get("ak_r"):
        R["pos"][c]["ak_r"] = w["ak_r"]
    (R.get("need") or {}).pop("h" if c in HISSE else "k", None)
    _mk(D, R)
    if filled < n - 1e-9:
        _protect(D, R, c, R["pos"][c])  # kuyruk emri kısmen doldu: koruma eldeki miktarın tamamına yeniden kurulur


def manual_add(sym):
    """Uygulamadan "Ekle": açık gerçek pozisyona aynı yönde, aynı kaldıraçla en çok bir giriş büyüklüğü kadar ekler."""
    _Q.put(("add", str(sym)))


def _add(D, R, cfg, c):
    """Elle ekleme. Koruma sınırları aynen geçerli: masa durmuşsa (toplam zarar sınırı / acil fren), günlük zarar sınırı
    doluysa ya da gerçek masa kapalıysa eklenmez; kaldıraç pozisyonunkiyle aynı ve izole (5x üstü yalnız uygulamadaki
    uyarıyla, elle); pozisyonun teminatı en çok iki giriş
    payı, stopa kadar toplam risk en çok iki işlem riski olur. Stop yeri değişmez; borsadaki koruma pozisyonun
    tamamına yeniden kurulur."""
    p = R["pos"].get(c)
    lev = int(p.get("lev") or 0) if p else 0
    bad = ("gerçek masa kapalı" if not cfg.get("real") else (cfg.get("port_why") or "bütün masalar durduruldu") if cfg.get("port_stop") else "masa durdu" if R["dead"] else "günlük zarar sınırı dolu" if R["halt"]
           else "açık pozisyon yok" if not p else "pozisyon kapanıyor" if p.get("closing")
           else "önceki emrin sonucu doğrulanıyor" if c in (R.get("opening") or {}) or p.get("add_chk")
           else f"pozisyon {lev}x, eklemede en fazla {ADD_MAX_LEV}x" if not 0 < lev <= ADD_MAX_LEV
           else "borsadaki kaldıraç kayıttan farklı" if p.get("lev_x") and abs(float(p["lev_x"]) - lev) > 1e-9
           else "zarar durdur / kâr al yeri bilinmiyor" if p["stop"] == p["entry"] or p["tp"] == p["entry"]
           else "pozisyonun koruması yeniden kuruluyor" if p.get("prot") else None)
    name = ("UZUN" if p["side"] > 0 else "KISA") if p else ""
    if bad:
        _note(R, "risk", f"GERÇEK EKLEME ENGEL {c} {name}: {bad}")
        return
    side, px, stop = p["side"], float(p.get("now") or p["entry"]), float(p["stop"])
    sp = D.specs().get(f"{c}-USDT-SWAP")
    dist = side * (px - stop)
    if not sp or dist <= 0:
        _note(R, "risk", f"GERÇEK EKLEME ENGEL {c} {name}: " + ("sözleşme bilgisi yok" if not sp else "fiyat stopa ulaşmış"))
        return
    # Hisse payı açıkken ekleme de kendi tarafının kesesiyle ölçülür ve o tarafın boş payını aşamaz (_open ile aynı):
    # eskiden ekleme bütün kasaya göre hesaplanıyor, bir taraf elle eklemeyle ötekinin payını kullanabiliyordu.
    share, s_used = _share(R, c)
    eq = (R["eq"] or R["funded"]) * share
    free = min(R["avail"], max(0.0, eq - s_used)) if share < 1 else R["avail"]
    slots = _slots(cfg, c, share)
    risk = eq * cfg["risk_pct"] / 100
    room = 2 * eq / slots - float(p.get("margin") or 0)  # pozisyon en çok iki giriş payı teminat
    cap = min(eq / slots, free, room) * 0.97
    used = p["qty"] * side * (p["entry"] - stop)  # stopa kadar mevcut risk (stop kârdaysa eksi)
    qty = min(risk / dist, (2 * risk - used) / dist, cap * lev / px)
    n = math.floor(max(0.0, qty) / sp["ctVal"] / sp["lotSz"] + 1e-9) * sp["lotSz"]
    if n < sp["minSz"]:
        _note(R, "risk", f"GERÇEK EKLEME ENGEL {c} {name}: pozisyon izin verilen en büyük boyutta ya da kasa en küçük ekleme için yetmiyor")
        return
    q_new = p["qty"] + n * sp["ctVal"]
    avg = (p["entry"] * p["qty"] + px * n * sp["ctVal"]) / q_new
    if side * (avg - stop) / avg >= 0.8 / lev:
        _note(R, "risk", f"GERÇEK EKLEME ENGEL {c} {name}: eklenince stop {lev}x kaldıraçta tasfiyeye çok yakın kalır")
        return
    cl = CL + os.urandom(12).hex()
    p["add_chk"], p["add_ts"] = cl, int(time.time() * 1000)  # sonucu öğrenilemezse eşitleme borsadaki miktarı alır ve korumayı yeniden kurar
    try:
        fill, got = D.open(c, side, n, None, None, None, cl)
    except Exception as e:
        if _rejected(e):
            p.pop("add_chk", None)
            raise
        _note(R, "risk", f"GERÇEK EKLEME {c} {name}: emrin sonucu öğrenilemedi (bağlantı); borsadan doğrulanacak, emir iki kez verilmez")
        return
    p.pop("add_chk", None)
    q_add = got * sp["ctVal"]
    if p.get("c0"):
        p["c0"] = float(p["c0"]) + got  # kademe hedefi eklenen miktarla birlikte hesaplanır
    p.update(entry=(p["entry"] * p["qty"] + fill * q_add) / (p["qty"] + q_add), qty=p["qty"] + q_add,
             contracts=p["contracts"] + got, margin=float(p.get("margin") or 0) + q_add * fill / lev, added=int(p.get("added") or 0) + 1)
    _protect(D, R, c, p)
    _note(R, "buy", f"GERÇEK EKLE {c} {name} {lev}x · +{got:g} sözleşme @ {fill:.6g} · yeni ortalama {p['entry']:.6g} · "
                    f"teminat {config.usdt(p['margin'])} · zarar durdur {stop:.6g} (pozisyonun tamamı)")


def _protect(D, R, c, p):
    if p.get("hand"):
        # 1.183.2: elle katılan pozisyonda kullanıcının borsadaki TP/SL emirleri silinmez (ekleme / kısmi kapanış sonrası da)
        try:
            if p.get("keep_prot") or D.has_algo(c):
                p["keep_prot"] = True
                p.pop("prot", None)
                return
        except Exception:
            return  # sorulamadı: emirlere dokunulmaz, sonraki eşitleme yeniden bakar
        if not p.get("core"):
            return  # sinyal motoruna bağlanmadan bot stopu kurulmaz (stop = giriş olurdu)
    try:
        D.protect(c, p["side"], p["stop"], p["tp"])
        p.pop("prot", None)
    except Exception as e:
        p["prot"] = True  # eşitleme her turda yeniden kurar (eski bağlı stop yalnız ilk miktarı kapatır)
        p["stop_chk"] = 0
        R["err"] = f"{c} ekleme sonrası koruma kurulamadı, yeniden denenecek: {e}"[:200]
        try:
            if not D.has_stop(c, p["side"]):
                D.place_stop(c, p["side"], p["stop"])
        except Exception:
            pass


def _hand_prot(D, R, c, p, mark):
    """Elle katılan pozisyon: borsada kullanıcının TP/SL'si varsa silinmez. Yoksa bot koruması kurulur; fiyat bot
    stopunu geçmişse piyasa kapatması yapılmaz, durum bildirilir ve fiyat toparlanınca koruma yeniden denenir."""
    try:
        if D.has_algo(c):
            p.pop("prot", None)
            p["keep_prot"] = True
            if not p.get("keep_told"):
                p["keep_told"] = True
                _note(R, "risk", f"{c} (borsadan alındı): borsadaki kendi zarar durdur / kâr al emirlerin duruyor; bot bunları silmedi")
            return
        if p["side"] * (mark - p["stop"]) <= 0:
            if not p.get("past_told"):
                p["past_told"] = True
                _note(R, "risk", f"{c} (borsadan alındı): fiyat botun zarar durdurunu ({p['stop']:.6g}) geçmiş; pozisyon "
                      f"kapatılmadı. Borsada koruma yok, istersen kendin kapat veya stop koy.")
            return  # prot durur: fiyat toparlanırsa sonraki eşitlemede bot koruması kurulur
        _protect(D, R, c, p)
    except Exception as e:
        p["prot"] = True
        R["err"] = f"{c} elle koruma: {e}"[:200]


def R_pos(side, avg, filled, ct, lev, stop, tp, why, ts=None):
    qty = filled * ct
    return {"side": side, "ts": int(ts or time.time() * 1000), "entry": avg, "now": avg, "qty": qty, "contracts": filled,
            "margin": qty * avg / lev, "stop": stop, "tp": tp, "liq": avg * (1 - side * (1 / lev - 0.005)),
            "upl": 0.0, "why": why, "lev": lev}


def _book(R, c, p, extra=""):
    R["pos"][c] = p
    _note(R, "buy", f"GERÇEK AÇ {c} {'UZUN' if p['side'] > 0 else 'KISA'} {p['lev']}x · {p['contracts']:g} sözleşme · teminat {config.usdt(p['margin'])} · "
                    f"borsada zarar durdur {p['stop']:.6g} / kâr al {p['tp']:.6g}{extra}")


def _rejected(e):
    """Borsa emri açıkça reddetti mi (emir kesinlikle yok)? Ağ hatası, zaman aşımı, bozuk yanıt ve borsanın
    "sonuç belirsiz" kodları (50xxx: sistem meşgul / zaman aşımı) ret sayılmaz."""
    m = re.match(r"(\d+):", str(e)) if isinstance(e, RuntimeError) else None
    return bool(m) and not m.group(1).startswith("50")


def sweep_once(D, prefix, R):
    """Süreç başına bir kez; borsaya sorulamazsa sonraki eşitlemede yeniden denenir, eşitlemeyi durdurmaz."""
    if time.time() < _SWEPT.get(prefix, 0):
        return
    try:
        D.sweep(prefix, R.get("opening"))
        _SWEPT[prefix] = float("inf")
    except Exception as e:
        _SWEPT[prefix] = time.time() + 60
        print("[kaldirac_gercek] bekleyen kuyruk emirleri okunamadı:", str(e)[:120])


def _opening(D, R, cfg, live):
    """Sonucu öğrenilemeyen açma emirlerini kendi kimliğiyle borsaya sorar. Dolmuşsa pozisyon masaya alınır; motor
    masası o pozisyonu bu arada kapattıysa (ya da masa durduysa) borsadaki pozisyon da hemen kapatılır. Emir borsaya
    hiç ulaşmamışsa kayıt bırakılır. Borsaya sorulamıyorsa kayıt bekler (o coinde yeni emir verilmez)."""
    for c, w in list((R.get("opening") or {}).items()):
        try:
            o = D.find(c, w["cl"])
        except Exception:
            continue
        age = time.time() * 1000 - w.get("ask", w["ts"])
        if o is None:
            if age > OPEN_WAIT:
                del R["opening"][c]
                _note(R, "info", f"{c}: açma emri borsaya ulaşmamış (doğrulandı)")
            continue
        filled = float(o.get("accFillSz") or 0)
        if o.get("state") not in ORD_END:
            continue  # emir henüz sonuçlanmadı
        del R["opening"][c]
        if filled <= 0:
            _note(R, "info", f"{c}: açma emri dolmadan iptal olmuş (doğrulandı)")
            continue
        if c in R["pos"]:
            continue  # pozisyon zaten masada
        p = R_pos(w["side"], float(o.get("avgPx") or 0), filled, w.get("ct") or 1, w.get("lev") or 2, w["stop"], w["tp"],
                  w.get("why") or "", ts=w["ts"])
        if w.get("ak_r"):
            p["ak_r"] = w["ak_r"]
        _book(R, c, p, " · emir borsadan doğrulandı")
        why = (w.get("close") or ("sinyal kapandı" if c not in cfg.get("_held", [c]) else "")
               or ("masa kapalı" if not cfg.get("real") else "") or ("zarar sınırı" if R["halt"] or R["dead"] else ""))
        if why:
            _shut(D, R, c, why, c in live)


def _shut(D, R, c, why, now=True):
    """Pozisyonu kapatılacak diye işaretler ve (borsa listesinde görünüyorsa) kapatma emrini hemen gönderir.
    Emir gitmezse ya da pozisyon listede henüz görünmüyorsa eşitleme yeniden dener (force)."""
    p = R["pos"][c]
    p["closing"] = why
    p["force"] = True
    if not now:
        return
    try:
        p["close_try"] = time.time()
        D.close(c, p["side"])
        _note(R, "info", f"GERÇEK kapatma emri {c} · {why}")
    except Exception as e:
        R["err"] = f"{c} kapatılamadı, yeniden denenecek: {e}"[:200]


def _trial(D, c, since):
    from . import atilim
    try:
        return atilim.mine(D, c, since)
    except Exception:
        return True  # sorulamadı: bir dakika sonra yeniden bakılır


_ORPH = {}  # coin -> son sorgu zamanı (kayıtta olmayan pozisyon için emir geçmişi dakikada bir sorulur)


def _orphans(D, R, cfg, live):
    """Borsada olup masanın kaydında olmayan izole pozisyon. Sinyal motoru o coini tutuyorsa `_sync` sahiplenir
    (değişmedi). Tutmuyorsa pozisyona yalnız, masanın kendi emir kimliğiyle (CL) açıldığı borsanın emir geçmişinden
    kanıtlanırsa dokunulur: masaya alınıp hemen kapatılır. Elle açılan pozisyonun böyle bir emri olmaz; dokunulmaz."""
    if R["dead"].startswith("kayıt açılamadı"):
        return  # şifre değişti: pozisyonlar borsadaki stop/hedefle kalır
    chk = _ORPH
    for c in [c for c in chk if c not in live]:
        del chk[c]
    for c, x in live.items():
        if c in R["pos"] or c in (R.get("opening") or {}) or (cfg.get("real") and c in cfg.get("_held", [])):
            continue
        if time.time() - chk.get(c, 0) < 60:
            continue  # coin başına dakikada bir sorulur
        chk[c] = time.time()
        ct = int(float(x.get("cTime") or 0))
        try:
            o = D.ours(c, ct - 10_000) if ct else None
        except Exception:
            chk[c] = time.time() - 50  # sorulamadı: 10 sn sonra yeniden
            continue
        if not o:
            if _hand_ok(R, cfg) and _trial(D, c, ct - 10_000):
                continue  # Atılım masasının emriyle açılmış: elle açılmış sayılmaz, kendi masası kapatır
            if _hand_ok(R, cfg) and f"{c}-USDT-SWAP" in D.specs():
                _hand(R, c, x, float(D.specs()[f"{c}-USDT-SWAP"].get("ctVal") or 1))
                del chk[c]
            continue
        pos = float(x.get("pos") or 0)
        side = (1 if x.get("posSide") == "long" else -1) if x.get("posSide") in ("long", "short") else (1 if pos > 0 else -1)
        avg = float(x.get("avgPx") or 0)
        ctv = float((D.specs().get(f"{c}-USDT-SWAP") or {}).get("ctVal") or 1)
        R["pos"][c] = {"side": side, "ts": ct, "entry": avg, "now": avg, "qty": abs(pos) * ctv, "contracts": abs(pos),
                       "margin": float(x.get("margin") or x.get("imr") or 0), "stop": avg, "tp": avg,
                       "liq": float(x.get("liqPx") or 0), "upl": float(x.get("upl") or 0),
                       "why": "masanın emriyle açılmış, kayıtta yoktu", "lev": int(float(x.get("lever") or 2))}
        _note(R, "risk", f"{c}: masanın açtığı pozisyon kayıtta yoktu (emir kimliğiyle doğrulandı); kapatılıyor")
        _shut(D, R, c, "sahipsiz pozisyon (kayıtta yoktu)")
        del chk[c]


def _hand_ok(R, cfg):
    """Elle açılan pozisyon şimdi masaya katılabilir mi? Gerçek masa açık, eşitleme anahtarı açık ve masa durmamış
    olmalı (günlük/toplam zarar sınırında katılan pozisyon hemen kapatılırdı: sınır kalkınca katılır)."""
    return bool(cfg.get("real")) and cfg.get("hand_sync") is not False and not R["halt"] and not R["dead"]


def _hand(R, c, x, ctv=1.0):
    """1.181.0: borsada elle açılmış (masanın emir kimliği olmayan) pozisyon masaya katılır: "borsadan alındı" yazar.
    Zarar durdur ve kâr al, sinyal motoruna bağlanınca botun kendi kuralıyla (ATR) kurulur (step → _hand_link);
    o zamana kadar borsadaki emirlerine dokunulmaz. Katılma anına kadarki kâr/zarar masanın sonucuna yazılmaz
    (gerçekleşenden düşülür; kapanışta borsanın tam sonucu eklenince yalnız katıldıktan sonraki kısım kalır).
    Kaldıraç ve teminat türü değiştirilmez."""
    pos = float(x.get("pos") or 0)
    side = (1 if x.get("posSide") == "long" else -1) if x.get("posSide") in ("long", "short") else (1 if pos > 0 else -1)
    avg = float(x.get("avgPx") or 0)
    upl = float(x.get("upl") or 0)
    ct = int(float(x.get("cTime") or 0)) or int(time.time() * 1000)
    R["pos"][c] = {"side": side, "ts": ct, "entry": avg, "now": float(x.get("markPx") or avg), "qty": abs(pos) * ctv,
                   "contracts": abs(pos), "margin": float(x.get("margin") or x.get("imr") or 0), "stop": avg, "tp": avg,
                   "liq": float(x.get("liqPx") or 0), "upl": upl, "why": "borsadan alındı (Masal'dan açılmadı)",
                   "lev": int(float(x.get("lever") or 1)), "hand": True, "core": False, "upl0": round(upl, 4),
                   "mgn": x.get("mgnMode") or "isolated"}
    R["realized"] = round(R.get("realized", 0.0) - upl, 4)
    _note(R, "buy", f"GERÇEK KATIL {c} {'UZUN' if side > 0 else 'KISA'} {x.get('lever') or ''}x · borsada elle açılmış pozisyon "
                    f"masaya alındı (Masal'dan açılmadı) · {abs(pos):g} sözleşme · giriş {avg:.6g}")


def _hand_link(L, R, cfg):
    """Katılan elle pozisyonu sinyal motoruna bağlar: motor ATR'ye göre zarar durdur / kâr al hesaplayınca (kaldirac.
    _hand_take) aynı seviyeler borsaya kurulur (bu coindeki eski TP/SL emirleri kaldırılır, tek koruma pozisyonun
    tamamına). Masada artık olmayan katılım isteği ve motorda kalmış eski elle kayıt temizlenir."""
    if not isinstance(L.get("positions"), dict):
        return  # sinyal motoru kapalı: pozisyon borsadaki emirleriyle kalır
    req = L.setdefault("hand_req", {})
    for c, p in R["pos"].items():
        if not p.get("hand") or p.get("core") or p.get("closing"):
            continue
        q = L["positions"].get(c)
        if q:
            p.update(stop=q["stop"], tp=q["tp"], core=True, prot=True, stop_chk=0)
            req.pop(c, None)
            cfg["_held"] = list(dict.fromkeys(list(cfg.get("_held") or []) + [c]))
            cfg.setdefault("_stops", {})[c] = q["stop"]
            _note(R, "risk", f"{c} (borsadan alındı): bot kuralları uygulanıyor · zarar durdur {q['stop']:.6g} / kâr al {q['tp']:.6g}"
                  + (" · fiyat stopu geçmiş, pozisyon kapatılmadı" if q.get("hand_hold") else ""))
        else:
            req[c] = {"side": p["side"], "entry": p["entry"], "qty": p["qty"], "margin": p["margin"], "ts": p["ts"],
                      "liq": p.get("liq") or 0}
    for c in [c for c in req if not (R["pos"].get(c) or {}).get("hand")]:
        del req[c]
    for c in [c for c, q in L["positions"].items() if q.get("hand") and c not in R["pos"] and c not in (R.get("opening") or {})]:
        del L["positions"][c]  # borsada kapandı (elle ya da stop): motorda hak tutmasın


FLOW = (("masa durdu", "masa durdu"), ("günlük zarar", "günlük sınır"), ("kural yenileyici", "yenileyici kapalı"), ("zaten açık", "zaten açık"),
        ("bütçe henüz", "bütçe bekliyor"), ("masada boş", "boş para yok"), ("hisse payı", "pay dolu"), ("kripto payı", "pay dolu"),
        ("seans", "seans kapalı"), ("haber", "haber yasağı"), ("fonlama", "fonlama yüksek"), ("stop %", "stop çok uzak"),
        ("en küçük", "tutar küçük"), ("borsa", "borsa almadı"), ("sözleşme", "sözleşme yok"))  # akış çubuğundaki kısa sebepler


def _last(R):
    return R["log"][-1] if R.get("log") else None


def _flow(R, ev, had, n0):
    """Akış sayımı (akis.real): açma isteğinin sonucu masanın kendi notundan okunur. Elle açma sayılmaz; karar vermez, hata vermez."""
    try:
        if str(ev[6]).startswith("elle"):
            return
        n = _last(R)
        t = str(n[2]) if n is not None and n is not n0 else ""
        akis.real(R, ev[1], had, t.split(": ", 1)[1] if t.startswith("GERÇEK ENGEL ") and ": " in t else "borsa almadı", FLOW)
    except Exception as e:
        print("Akış sayımı yazılamadı:", e)


def _loop():
    D = _Desk()
    last = 0.0
    while True:
        try:
            ev = _Q.get(timeout=1)
        except queue.Empty:
            ev = None
        R, cfg = _W["R"], _W["cfg"]
        try:
            with _LOCK:
                if ev and ev[0] == "open" and cfg.get("real"):
                    if time.time() - last >= 3:
                        _sync(D, R, cfg)
                        last = time.time()
                    had, n0 = ev[1] in R["pos"], _last(R)
                    try:
                        _open(D, R, cfg, ev)
                    finally:
                        _flow(R, ev, had, n0)
                        if ev[1] not in R["pos"] and ev[1] not in (R.get("opening") or {}):
                            _REJ.put((ev[1], ev[2]))
                elif ev and ev[0] == "add":
                    _sync(D, R, cfg)  # güncel fiyat, bakiye ve pozisyon
                    last = time.time()
                    _add(D, R, cfg, ev[1])
                elif ev and ev[0] == "close" and ev[1] in R["pos"] and R["pos"][ev[1]].get("hand") and "sınır" in str(ev[2]):
                    pass  # 1.183.2: sinyal motorunun (sanal) zarar sınırı kullanıcının elle açtığı pozisyonu kapatmaz
                elif ev and ev[0] == "close" and ev[1] in R["pos"]:
                    p = R["pos"][ev[1]]
                    D.close(ev[1], p["side"])
                    p["closing"] = ev[2]
                    _note(R, "info", f"GERÇEK kapatma emri {ev[1]} · {ev[2]}")
                elif ev and ev[0] == "close" and ev[1] in (R.get("opening") or {}):
                    # açma emrinin sonucu henüz bilinmiyor: pozisyon doğrulanınca hemen kapatılır (sahipsiz kalmaz)
                    R["opening"][ev[1]]["close"] = ev[2]
                    _note(R, "info", f"GERÇEK {ev[1]}: kapatma isteği alındı; açma emri doğrulanınca kapatılacak · {ev[2]}")
                elif ev and ev[0] == "part" and ev[1] in R["pos"] and not R["pos"][ev[1]].get("closing"):
                    _part(D, R, ev[1], float(ev[2]), ev[3], float(ev[4]) if len(ev) > 4 and ev[4] is not None else None)
                elif ev and ev[0] == "trail" and ev[1] in R["pos"]:
                    _trail(D, R, ev)
                elif ev and ev[0] == "kill":
                    for w in (R.get("opening") or {}).values():
                        w["close"] = w.get("close") or "masa kapatıldı"
                    _close_all(D, R, "masa kapatıldı")
                if time.time() - last >= SYNC or (ev and ev[0] in ("close", "kill", "sync")):
                    last = time.time()  # eşitleme hata verse de bir sonraki deneme SYNC kadar sonra (her saniye değil)
                    _sync(D, R, cfg)
                    if cfg.get("ak") and cfg.get("real") and not R.get("dead"):
                        ak_moves(D, R, lambda c: cfg["ak"]["hisse" if c in HISSE else "fut"], lambda c, p: ak_put(D, R, c, p))
                    elif not cfg.get("ak"):
                        ak_off(R)
                    R["sync"] = int(time.time() * 1000)
                R["err"] = "" if not R["err"].startswith(tuple(cfg.get("coins", []))) else R["err"]
        except Exception as e:
            with _LOCK:
                R["err"] = str(e)[:200]
                if ev and ev[0] in ("open", "add"):
                    _note(R, "risk", f"GERÇEK {ev[1]} {'eklenemedi' if ev[0] == 'add' else 'açılamadı'}: {_say(e)}")


def request_sync():
    """Uygulamadan "Eşleştir": masa borsayla hemen eşitlenir (bakiye, pozisyonlar, stop emirleri); borsada elle açılan
    pozisyona da beklemeden bakılır."""
    _ORPH.clear()
    _Q.put(("sync",))


def _with_add(cfg, add):
    """Otomatik bölüştürmeyle eklenen tutar (transfer.split_add) bütçeye katılır: _sync farkı fon hesabından işlem
    hesabına geçirir (funded ve gün başı aynı kadar artar; kâr/zarar sayılmaz). Zarar sınırı bütçeyle aynı oranda
    büyür (bütçe ayarı 0 ise otomatik kuraldaki oran): para eklendikçe sınır oransal olarak küçülmez."""
    if add > 0:
        b0 = float(cfg["real_budget"] or 0)
        cfg["real_budget"] = round(b0 + add, 2)
        if b0 > 0:
            cfg["max_loss"] = round(float(cfg["max_loss"]) * (b0 + add) / b0, 2)
        elif cfg.get("auto", True) is not False:
            from . import kaldirac
            cfg["max_loss"] = round(max(float(cfg["max_loss"]), kaldirac.CORE_MAX_LOSS * add), 2)
    return cfg


def _drop_rejected(L):
    """Gerçek masa açmayı reddettiyse sinyal motorundaki aynı yöndeki kaydı siler (hak tutmasın)."""
    from . import kaldirac as _k
    while True:
        try:
            c, side = _REJ.get_nowait()
        except queue.Empty:
            return
        p = (L.get("positions") or {}).get(c)
        if p and p.get("side") == side:
            del L["positions"][c]
            st = L.get("stats") or {}
            if st.get("entered"):
                st["entered"] -= 1
            _k._note(L, int(time.time() * 1000), "risk", f"SİL {c}: gerçek masa açmadı, motordaki kayıt kaldırıldı (pozisyon hakkı boşaldı)")


def step(state, S, paper_cfg, N=None):
    cfg = {**paper_cfg, **DEFAULT, **{k: v for k, v in (S.get("lev") or {}).items() if k in DEFAULT}}
    cfg["maker"] = alkac.maker(S)
    cfg["ak"] = {k: alkac.rule(k) for k in ("fut", "hisse")} if alkac.on(S, "fut") else None
    L = state.get("lev") or {}
    evs = L.pop("ev", [])
    _drop_rejected(L)
    if not cfg["real"] and not state.get("levr"):
        return
    if not transfer.Ex("https://www.okx.com", "OKXG").ok:
        return
    if _W["R"] is None:
        _W["R"] = copy.deepcopy(state.get("levr")) or _new(cfg)
        if (state.get("locked") or {}).get("levr") and not state.get("levr"):
            _W["R"]["dead"] = "kayıt açılamadı (şifre değişmiş olabilir); ayarlardan yeniden başlat"
    R = _W["R"]
    if cfg.get("real_reset", 0) != R.get("reset", 0) and _LOCK.acquire(False):  # ayarlardan yeniden başlat: durma kaldırılır
        (state.get("locked") or {}).pop("levr", None)
        try:
            R["reset"], R["dead"], R["halt"] = cfg.get("real_reset", 0), "", ""
            R["funded"], R["harvest"], R["realized"], R["peak"], R["taken"] = R["eq"], 0.0, 0.0, 0.0, 0.0
            R.pop("dead_at", None)
            _note(R, "info", "Masa ayarlardan yeniden başlatıldı")
        finally:
            _LOCK.release()
    _with_add(cfg, transfer.split_add(state, S, "fut"))
    cut = transfer.fut_cut(state, S)
    if cut > 0:  # aktarımın İşlem hesabından aldığı para: masa onu fondan geri çekmesin (bütçe o kadar düşük)
        cfg["real_budget"] = round(max(0.0, float(cfg["real_budget"] or 0) - cut), 2)
    if cfg.get("son"):  # emekli masa: Fon'dan bütçe tamamlamaz
        cfg["real_budget"] = 0.0 if cfg["son"] == "bosalt" else min(float(cfg["real_budget"] or 0), float(R.get("funded") or 0))
    cfg["_harvest"] = bool((S.get("xfer") or {}).get("wd_on"))  # Çekim izni kapalı: kâr masada kalır (bileşik)
    cfg["_held"] = list(L.get("positions") or {})
    cfg["_stops"] = {c: p.get("stop") for c, p in (L.get("positions") or {}).items()}
    _W["cfg"] = cfg
    if _W["t"] is None or not _W["t"].is_alive():
        _W["t"] = threading.Thread(target=_loop, daemon=True)
        _W["t"].start()
    was = (state.get("levr") or {}).get("on")
    if was and not cfg["real"] and R["pos"]:
        _Q.put(["kill"])
    for e in evs:
        if cfg["real"] or e[0] in ("close", "trail", "part"):
            _Q.put(e)
    if not _LOCK.acquire(False):
        return  # işçi borsayla konuşuyor: bu tur bir önceki kayıt geçerli
    try:
        R["on"] = bool(cfg["real"])
        _hand_link(L, R, cfg)
        _release(L, R, cfg)
        for kind, text in R.pop("out", []):
            if N:
                t = text.replace("GERÇEK ", "")
                N.add("trades" if kind != "risk" else "alerts", _title(t), t, 4,
                      ["chart_with_upwards_trend" if kind == "buy" else "moneybag" if "+" in t else "warning"])
        state["levr"] = json.loads(json.dumps(R))
    finally:
        _LOCK.release()


def _title(t):
    """Bildirim başlığı: hisse işlemi kendi adıyla ("Hisse · Aç"), ötekiler masanın adıyla. Sembol ilk üç sözcükten
    biridir: "AÇ NVDA …", "EKLEME ENGEL NVDA …", "NVDA: …" (eskiden yalnız ikinci sözcüğe bakılıyordu)."""
    w = t.split(" ")
    return f"{'Hisse' if any(x.rstrip(':') in HISSE for x in w[:3]) else TITLE} · {w[0].capitalize()}"


def _release(L, R, cfg):
    """Gerçek masa kapalıyken sinyal çekirdeğinin açtığı pozisyonlar gerçek masada yoktur, ama çekirdekte yer tutar:
    çekirdek doluyken (en fazla pozisyon) yeni sinyal çıkmaz ve gerçek masa hiç işlem açamaz. Masa açıldığında, masa
    kapalıyken açılmış ve gerçek masada karşılığı olmayan çekirdek pozisyonları bırakılır (kâr/zarar yazılmaz; sanal
    kayıttı). Kırılım sürüyorsa sonraki saatlik mumda güncel fiyat ve güncel stopla yeniden sinyal verir."""
    if not cfg["real"]:
        R["on_at"] = 0
        return
    now = int(time.time() * 1000)
    if not R.get("on_at"):
        R["on_at"] = now
    held = set(R["pos"]) | set(R.get("opening") or {})
    pos = L.get("positions") or {}
    for c in [c for c, p in pos.items() if c not in held and int(p.get("ts") or 0) < R["on_at"]]:
        del pos[c]
        L.setdefault("log", []).append([now, "info", f"{c}: gerçek masada karşılığı yok (masa kapalıyken açılmıştı), sinyal çekirdeğinden bırakıldı"])
        L["log"] = L["log"][-80:]
    # 1.165.0: masa açıkken de çekirdekte kalan karşılıksız kayıt (gerçek masa açmamış, borsada kapanmış ya da masa kaydı
    # sıfırlanmış) bırakılır: yoksa hak ve "aynı yönde en fazla 3" sınırını doldurur, o coinde yeni sinyal de çıkmaz.
    # Karşılıksızlık bu süreçte ilk görüldüğü andan GHOST_MS boyunca sürerse ve o arada masa borsayla eşitlendiyse
    # bırakılır (yolda olan emir silinmez; kaydın zamanı mum saati olabildiği için ona bakılmaz). Emir verilmez.
    sync = int(R.get("sync") or 0)
    for c in [c for c in _GHOST if c not in pos or c in held]:
        del _GHOST[c]
    if R.get("dead") or not sync or now - sync > 120_000:
        return
    for c in [c for c in pos if c not in held]:
        first = _GHOST.setdefault(c, now)
        if now - first > GHOST_MS and sync > first:
            del pos[c], _GHOST[c]
            L.setdefault("log", []).append([now, "info", f"{c}: gerçek masada pozisyon yok, sinyal çekirdeğindeki kayıt bırakıldı (hak boşaldı)"])
            L["log"] = L["log"][-80:]


def trim_log(trades=False):
    """Eski kayıtları temizle: günlük son 5 satırına iner; trades=True ise işlem geçmişi de silinir (bakiye ve kâr/zarar korunur)."""
    if _LOCK.acquire(timeout=1):
        try:
            if _W["R"]:
                del _W["R"]["log"][:max(0, len(_W["R"]["log"]) - (0 if trades else 5))]
                if trades:  # 1.183.14: son 2 gün korunur (güvenlik kuralları son işlemlere bakar; run.clear_old ile aynı)
                    lim = (time.time() - 2 * 86400) * 1000
                    _W["R"]["trades"] = [t for t in _W["R"]["trades"] if (t.get("ts") or 0) >= lim]
        finally:
            _LOCK.release()


def quiesce(timeout=20):
    """Yeniden başlamadan önce: sıradaki emirler bitsin, işçi yeni emir başlatmasın; son kayıt döner."""
    t = time.time()
    _W["quit"] = True  # Atılım bu andan sonra yeni emir başlatmaz (kilidi uzun tutmasın)
    while not _Q.empty() and time.time() - t < timeout:
        time.sleep(0.2)
    if _W["R"] is None:
        return None
    if not _LOCK.acquire(timeout=timeout):  # işçi meşgul: yarım kayıt yazılmaz, son tur kaydı geçerli
        return None
    _W["held"] = True  # bırakılmaz: süreç birazdan yeniden başlıyor (başlamazsa resume())
    return json.loads(json.dumps(_W["R"]))


def resume():
    """Yeniden başlama olmadıysa masa çalışmaya devam etsin."""
    _W.pop("quit", None)
    if _W.pop("held", None):
        _LOCK.release()


def _lad_pub(state, c, p):
    """1.185.0: pozisyon çubuğu için kademe fiyatları [[fiyat, o kademede satılmış toplam oran], ...] ve satılan oran.
    Sinyal motorunun aynı coindeki pozisyonundan (ATR, satılan) hesaplanır; motor pozisyonu yoksa boş."""
    try:
        from . import kaldirac as K
        q = ((state.get("lev") or {}).get("positions") or {}).get(c) or {}
        atr = float(q.get("atr") or 0)
        if not atr or int(q.get("side") or 0) != p["side"]:
            return [], 0.0
        e = float(q.get("entry") or p["entry"])
        steps = K.lad_of({}, c)[0]
        return [[round(e + p["side"] * lv * atr, 8), tot] for lv, tot in steps], float(q.get("sold") or 0)
    except Exception:
        return [], 0.0


def _got(state, c, p):
    """Borsada gerçekten satılan pay (ekrandaki "%.. alındı"). Satışsız geçilen kademede (geçiş, katılma, tek birim) 0."""
    if not p.get("lad_n"):
        return 0.0
    c0 = float(p.get("c0") or 0)
    return round(max(0.0, 1 - p["contracts"] / c0), 2) if c0 > 0 else _lad_pub(state, c, p)[1]


def public(state):
    R = state.get("levr")
    if not R:
        return None
    done = R["trades"]
    pos_pnl = config.by_position(done)  # kısmi satışlar ve kapanış: tek işlem
    wins = [v for v in pos_pnl if v > 0]
    upl = sum(p.get("upl", 0) for p in R["pos"].values())
    return {"on": R.get("on"), "equity": round(R["eq"], 2), "funded": R["funded"], "harvest": R["harvest"], "lev_cur": R.get("lev_cur"),
            "pnl": round(R.get("realized", 0.0) + upl, 2), "upl": round(upl, 2),
            # bugünkü işlem sonucu (gün başından beri gerçekleşen + açık; para giriş/çıkışı sayılmaz): Özet'te "bugün"
            "today": round(R.get("realized", 0.0) + upl - R["day_pl"], 2) if R.get("day_pl") is not None and R.get("day") == _day() else None, "loss_left": R.get("loss_left"), "loss_max": R.get("loss_max"),
            "halt": R["halt"], "dead": R["dead"], "err": R["err"], "sync": R.get("sync"), "need": R.get("need") or {}, "mk": R.get("mk") or [0, 0],
            "positions": [{"sym": c, "side": "UZUN" if p["side"] > 0 else "KISA", "ts": p["ts"], "entry": p["entry"],
                           "now": p["now"], "stop": p["stop"], "tp": p["tp"], "liq": p["liq"], "margin": round(p["margin"], 4),
                           "pnl": round(p.get("upl", 0), 4), "why": p["why"], "lev": p.get("lev"), "trailed": bool(p.get("trailed")),
                           "hand": bool(p.get("hand")),
                           **dict(zip(("lad", "sold"), _lad_pub(state, c, p))), "got": _got(state, c, p)} for c, p in R["pos"].items()],
            "trades": done[-40:][::-1], "log": R["log"][-40:][::-1], "equity_series": R["equity"][-200:], "fav": config.top_earners(done),
            "closed": len(pos_pnl), "win_rate": round(len(wins) / len(pos_pnl) * 100) if pos_pnl else None, "coins": _coins(done)}
