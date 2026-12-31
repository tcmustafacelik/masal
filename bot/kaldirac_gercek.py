"""OKX Global vadeli tarafının ortak parçası: Atılım ve Hisse masaları (deneme.py, deneme_h.py) borsaya buradan dokunur.

  - _Desk: emir, kapanış, borsadaki zarar durdur / kâr al, kaldıraç (yalıtılmış teminat; her emirle birlikte stop ve hedef bağlanır)
  - _LOCK: iki masanın ortak kilidi · _LEV_SET: ortak kaldıraç kaydı (OKX'te kaldıraç coin başına tek ayardır)
  - ak_moves: açık işlemin korumasını Al-kaç kuralının yerine taşır · stock_closed: ABD borsası kapalı mı
1.230.0: aynı dosyadaki eski Futures masası (eşitleme, açma, işçi) silindi; o masanın geçmiş sonucu state["levr"] ve defterdedir.
"""
import calendar
import math
import re
import threading
import time

from . import transfer



CL = "mslf"  # masanın açma emirlerinin kimlik öneki (clOrdId): emir ve ondan doğan pozisyon bu önekle tanınır
_SWEPT = {}  # masa öneki -> bir daha bakılacak an
MAKER_WAIT = 8  # sn: ucuz giriş emri kuyrukta en çok bu kadar bekler; masanın kilidi bu sürede tutulduğu için kısa
ORD_END = ("filled", "canceled", "mmp_canceled")  # borsada sonuçlanmış emir durumları
OPEN_WAIT = 20_000  # ms: yanıtı kaybolan açma emri borsada bu süre bulunamazsa "ulaşmamış" sayılır
_LOCK = threading.Lock()
_W = {}  # held2: kilidi yeniden başlatmadan önce masalardan biri aldı · quit: yeni emir başlatılmaz
_LEV_SET = {}  # (sözleşme, yön) -> borsada en son ayarlanan kaldıraç; Atılım masasıyla ortak (OKX'te kaldıraç coin başına tek ayardır)
# 1.178.0: aktarımın İşlem hesabından aldığı boş USDT (transfer.take_trade): para çıkmadan ÖNCE buraya yazılır,
# masa bir sonraki eşitlemede başlangıcını (funded) ve gün başını o kadar düşürür; zarar ya da "hesaptan çıkmış"
# sanılmaz, aynı çıkış iki kez düşülmez. Eksi değer: aktarım borsada reddedildi, para hesapta kaldı.
_OUT = {"v": 0.0, "lock": threading.Lock()}


def note_out(amt):
    with _OUT["lock"]:
        _OUT["v"] = round(_OUT["v"] + float(amt), 4)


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


def _mk(D, R):
    """Ucuz giriş sayacı: [denenen, kuyrukta dolan]."""
    if getattr(D, "mk", None) is not None:
        a = R.setdefault("mk", [0, 0])
        a[0], a[1] = a[0] + 1, a[1] + bool(D.mk)
        D.mk = None


def R_pos(side, avg, filled, ct, lev, stop, tp, why, ts=None):
    qty = filled * ct
    return {"side": side, "ts": int(ts or time.time() * 1000), "entry": avg, "now": avg, "qty": qty, "contracts": filled,
            "margin": qty * avg / lev, "stop": stop, "tp": tp, "liq": avg * (1 - side * (1 / lev - 0.005)),
            "upl": 0.0, "why": why, "lev": lev}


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






def quiesce():
    """Yeniden başlamadan önce: masalar bu andan sonra yeni emir başlatmaz (kilidi ve son kaydı deneme.quiesce alır)."""
    _W["quit"] = True


def resume():
    """Yeniden başlama olmadıysa masalar çalışmaya devam etsin."""
    _W.pop("quit", None)
