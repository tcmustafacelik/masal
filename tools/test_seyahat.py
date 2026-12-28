"""1.205.0: seyahat kuralı — OKX TR çıkışında yeni alan (turkeyTransferDescribe) ve ISO ülke kodu; çift gönderim yok; kilitli gelen para.
Ağ yok. Çalıştır: python3 tools/test_seyahat.py"""
import copy, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import kaldirac_gercek as KG
from bot import transfer as T

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


class Ex:
    """kural(body) -> None (kabul) ya da hata"""
    def __init__(self, kural, lock=None):
        self.kural, self.b, self.lock, self.lk = kural, [], lock, 0

    def req(self, m, path, body=None):
        if path.endswith("get-locked"):
            self.lk += 1
            if isinstance(self.lock, Exception):
                raise self.lock
            return self.lock
        self.b.append(copy.deepcopy(body))
        e = self.kural(body)
        if e:
            raise e
        return [{"wdId": "9"}]


R = RuntimeError
INFO = {"walletType": "exchange", "exchId": "x", "rcvrFirstName": "Ali", "rcvrLastName": "Çınar", "rcvrCountry": "TR",
        "rcvrCountrySubDivision": "İzmir", "rcvrTownName": "Bornova", "rcvrStreetName": "Çiçek"}
NM = ["Ali", "Çınar"]


def body():
    return {"ccy": "USDT", "amt": "5.00", "dest": "3", "clientId": "abc"}


def wd(ex, tr=True, dest="g", info=INFO, nm=NM):
    try:
        return T._wd(ex, body(), dict(info), nm, dest, tr)
    except Exception as e:
        return e


# 1) borsanın bugünkü kuralı: alan yoksa 58237, ülke adı 58391
def yeni(b):
    i = b.get("rcvrInfo")
    if not i:
        return R("58237: According to local laws and regulations, please provide accurate recipient information (rcvrInfo).")
    if i.get("turkeyTransferDescribe") != "12":
        return R("58392: Missing turkeyTransferDescribe")
    if i.get("rcvrCountry") != "TR":
        return R("58391: Invalid country")


e = Ex(yeni)
chk(wd(e) == {"wdId": "9"} and len(e.b) == 2, f"yeni kural: ikinci istekte geçer {len(e.b)}")
chk(all(x["clientId"] == "abc" for x in e.b), "aynı kimlik")
e = Ex(yeni)
r = wd(e, tr=False)
chk(isinstance(r, R) and all("turkeyTransferDescribe" not in (x.get("rcvrInfo") or {}) for x in e.b), "Global çıkışına Türkiye alanı eklenmez")
# 2) bilgi istemeyen hesap: tek istek, alan eklenmez
e = Ex(lambda b: None)
chk(wd(e) == {"wdId": "9"} and len(e.b) == 1 and "rcvrInfo" not in e.b[0], "kural istenmezse eskisi gibi")
# 3) kendi cüzdanına (KASA) çıkış: 11
e = Ex(lambda b: None if (b.get("rcvrInfo") or {}).get("turkeyTransferDescribe") == "11" else R("58237: rcvrInfo"))
chk(wd(e, dest=None, info={"walletType": "private"}, nm=[]) == {"wdId": "9"}, "KASA: 11")
# 4) alan liste isterse
e = Ex(lambda b: None if (b.get("rcvrInfo") or {}).get("turkeyTransferDescribe") == ["12"] else R("51000: Parameter turkeyTransferDescribe error"))
chk(wd(e) == {"wdId": "9"} and len(e.b) == 3, "liste biçimi")
# 5) eski biçim hatası (58380, açıklamasız): sıradaki yazımlar
e = Ex(lambda b: None if (b.get("rcvrInfo") or {}).get("rcvrTownName") and b["rcvrInfo"]["rcvrLastName"] == "Cinar" else R("58380: rcvr") )
chk(wd(e) == {"wdId": "9"} and e.b[-1]["rcvrInfo"]["rcvrCountry"] == "TR", "Türkçe harfsiz yazım")
# 6) para güvenliği: yanıtsız istekten sonra yeniden gönderilmez
for kac in (1, 2, 3):
    n = [0]

    def k(b, n=n, kac=kac):
        n[0] += 1
        return OSError("yanıt yok") if n[0] == kac else R("58380: rcvr")
    e = Ex(k)
    r = wd(e)
    chk(isinstance(r, OSError) and len(e.b) == kac, f"yanıtsız {kac}. istek: durur")
# 7) ilgisiz ret (bakiye, adres defteri): yeniden denenmez
for m in ("58350: Insufficient balance", "58207: Withdrawal address isn't on the verified address list", "58203: amount 58380 x"):
    e = Ex(lambda b, m=m: R(m))
    wd(e)
    chk(len(e.b) == 1 or "58380" in m, f"ilgisiz ret: {m[:20]}")
# 8) ret sayısı sınırlı
e = Ex(lambda b: R("58380: rcvr turkeyTransferDescribe"))
chk(isinstance(wd(e), R) and len(e.b) <= 9, f"deneme sınırlı {len(e.b)}")
# 9) ad / adres yoksa açık söz
chk("OKX_ALICI" in str(wd(Ex(yeni), nm=[])), "ad yok")
az = {k: v for k, v in INFO.items() if not k.startswith("rcvrC") and k not in ("rcvrTownName", "rcvrStreetName")}
chk("OKX_ALICI_ADRES" in str(wd(Ex(lambda b: R("58237: rcvrInfo") if not b.get("rcvrInfo") else R("58237: rcvrStreetName")), info=az)), "adres yok")


# kilitli gelen para
class N:
    def __init__(self): self.a = []
    def add(self, *a, **k): self.a.append(a)


t0 = 1_800_000_000.0
J = lambda **k: {"id": "j", "amt": 5.0, "sent_ts": int(t0 * 1000), **k}
L = [{"depId": "1", "txId": "", "ccy": "USDT", "amt": "5", "ts": str(int(t0 * 1000) + 5000)}]
j, e = J(), Ex(None, L)
chk(not T.locked(e, j, 5.0, t0 + 60) and e.lk == 0, "ilk 10 dk sorulmaz")
chk(T.locked(e, j, 5.0, t0 + 700) and T.locked(e, j, 5.0, t0 + 701) and e.lk == 1, "kilit bulunur, 5 dk'da bir sorulur")
e.lock = []
chk(not T.locked(e, j, 5.0, t0 + 1100) and e.lk == 2, "kilit açılınca düşer")
chk(not T.locked(Ex(None, [{**L[0], "amt": "7"}]), J(), 5.0, t0 + 700), "başka tutar eşleşmez")
chk(not T.locked(Ex(None, [{**L[0], "ts": str(int(t0 * 1000) - 10**7)}]), J(), 5.0, t0 + 700), "eski yatırma eşleşmez")
chk(T.locked(Ex(None, [{**L[0], "amt": "4.9", "txId": "T"}]), J(txId="T"), 5.0, t0 + 700), "işlem koduyla eşleşir")
chk(not T.locked(Ex(None, R("404")), J(), 5.0, t0 + 700), "uç yoksa eskisi gibi")

# _poll: TR → Global, para listede hiç görünmüyor, kilitli
n, X = N(), {"jobs": [], "used_dep": []}
j = {"id": "p", "dir": "tr2g", "amt": 5.0, "stage": "arriving", "wdId": "1", "chain": "OKX iç transfer", "sent_ts": int((time.time() - 900) * 1000)}


class G(Ex):
    def req(self, m, path, body=None):
        return [] if "deposit-history" in path else super().req(m, path, body)


g = G(None, [{"txId": "", "amt": "5.0", "ts": str(j["sent_ts"] + 1000)}])
for _ in range(3):
    T._poll({"g": g, "tr": g}, j, X, n)
chk(j["stage"] == "arriving" and "OKX Global gönderici bilgisi istiyor" in j["msg"] and len(n.a) == 1, f"Global kilidi: ekranda yazı, tek bildirim {j['msg'][:50]} {len(n.a)}")
src = open(os.path.join(os.path.dirname(__file__), "../bot/transfer.py")).read() + open(os.path.join(os.path.dirname(__file__), "../bot/meme_aktar.py")).read()
chk("travel-rule/unlock" not in src, "bot kilidi kendisi açmaz")
chk("onay istiyor" in KG._say(R("54092: Action Required")) and KG._say(R("51008: x")) == "51008: x", "hisse onayı düz Türkçe")
print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
