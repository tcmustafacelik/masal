"""1.217.0 · Al-kaç masa başına kural ayarı, Simya yarım satış ve ucuz giriş (kuyruk emri). python3 tools/test_alkac_ayar.py"""
import json, os, re, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bot import alkac, deneme, kaldirac_gercek as K, meme, settings

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


# 1) kural ayarı
S = {"alkac": {"on": True, "fix": 1, "r": {"spot": {"tp": 1.5, "look": 8, "sl": None}, "fut": {"look": 6, "hold": 0.5}, "simya": {"tp": 20, "part": 100},
                                           "hisse": {"tp": "x", "sl": -1, "hold": 999, "look": True}}}}
alkac.fix(S)
r = alkac.rule("spot")
chk(r["tp"] == 0.015 and r["look"] == 8 and r["sl"] == alkac.RULES["spot"]["sl"], "Spot ayarı uygulanır, boş alan kodda kalır")
r = alkac.rule("fut")
chk(r["brk"] == 6 and r["hold_h"] == 0.5, "Futures kırılım ve yarım saat")
chk(alkac.rule("simya")["tp_pct"] == 20 and alkac.rule("simya")["tp_part"] == 100, "Simya ayarı")
chk(alkac.rule("hisse") == alkac.RULES["hisse"], "bozuk / sınır dışı değer kullanılmaz")
st = {"alkac": {"rules": {"spot": {"tp": 9}}, "since": 1, "base": 0}}
alkac.tick(st, S)
chk(st["alkac"]["rules"]["spot"]["tp"] == 0.015, "kayıttaki eski kural değil, geçerli kural yazılır")
chk(alkac.public(st)["rules"]["fut"]["brk"] == 6, "özet geçerli kuralı yazar")
m = settings._merge(settings.DEFAULTS, {"alkac": S["alkac"]})
chk(m["alkac"]["r"]["spot"]["tp"] == 1.5 and m["alkac"]["r"]["global"]["tp"] is None, "ayar dosyasından geçer")
src = open(os.path.join(os.path.dirname(__file__), "..", "src", "app.ts"), encoding="utf-8").read()
js = src[src.index("const AK_DEF"):]
js = js[js.index("= {") + 2:js.index("};") + 1]
chk(json.loads(re.sub(r"(\w+):", r'"\1":', js)) == {k: v for k, v in alkac.defaults().items() if k not in ("fut", "hisse")}, "ekrandaki varsayılan bottakiyle aynı")
alkac.fix({"alkac": {"on": True, "fix": 1}})
chk(alkac.rules() == alkac.RULES, "ayar silinince kodun kuralı")
chk(alkac.maker({"alkac": {"on": True}}) and not alkac.maker({"alkac": {"on": True, "maker": False}}) and not alkac.maker({"alkac": {"on": False}}), "ucuz giriş anahtarı")

# 2) Simya: yarısı satılır, kalan zirveden döner
c = {**meme.DEFAULT, "_alkac": True, "tp_pct": 12, "sl_pct": 8, "tp_part": 50, "ladder_on": False}
chk(meme.want_sold(c, 13) == 50, "kârda yarısı")
chk(meme.stop_of(c, {"entry": 1, "peak": 1.5})[1] == "sl", "satış öncesi iz yok")
chk(meme.stop_of(c, {"entry": 1, "peak": 1.5, "part": True}) == (38.0, "trail"), "kalan zirveden %8 dönünce")


# 3) ucuz giriş: sahte borsa
class Ex:
    """mode: fill (kuyrukta dolar) · none (dolmaz) · part (yarısı dolar) · reject (borsa almaz) · lost (yanıt yok) · badcancel"""
    def __init__(s, mode):
        s.mode, s.o, s.sent, s.cancels = mode, {}, [], 0

    def req(s, m, p, body=None):
        if "/market/ticker" in p:
            return [{"bidPx": "100", "askPx": "100.1"}]
        if p.endswith("/trade/order") and m == "POST":
            s.sent.append(body)
            mk = body["ordType"] == "post_only"
            if mk and s.mode == "belirsiz":
                s.o["1"] = {"ordId": "1", "clOrdId": body["clOrdId"], "state": "filled", "accFillSz": body["sz"], "avgPx": "100.0"}
                raise RuntimeError("1: All operations failed System error")
            if mk and s.mode == "reject":
                raise RuntimeError("51000: ret")
            i = str(len(s.sent))
            f = float(body["sz"])
            stt, got = ("filled", f) if not mk or s.mode == "fill" else ("live", 0.0)
            if mk and s.mode == "part":
                stt, got = "partially_filled", f / 2
            s.o[i] = {"ordId": i, "clOrdId": body.get("clOrdId"), "state": stt, "accFillSz": str(got), "avgPx": body.get("px", "100.1") if got else ""}
            if mk and s.mode == "lost":
                raise OSError("yanıt yok")
            return [{"ordId": i}]
        if p.endswith("/cancel-order"):
            s.cancels += 1
            if s.mode == "badcancel":
                raise OSError("bağlantı")
            if s.o[body["ordId"]]["state"] != "filled":
                s.o[body["ordId"]]["state"] = "canceled"
            return [{}]
        if "/orders-pending" in p:
            return s.pend
        if "/trade/order?" in p:
            if s.mode == "okunmaz" and not s.cancels:
                raise OSError("okunamadı")
            for o in s.o.values():
                if f"ordId={o['ordId']}" in p.split("&")[1:] or f"clOrdId={o['clOrdId']}" in p.split("&")[1:]:
                    return [o]
            raise RuntimeError("51603: yok")
        raise AssertionError(p)


K.MAKER_WAIT = 0.01
K.time = type("T", (), {"sleep": staticmethod(lambda s: None), "time": staticmethod(time.time)})


def desk(mode):
    D = K._Desk.__new__(K._Desk)
    D.ex, D.spec, D.lev_set, D.pos_mode = Ex(mode), {"BTC-USDT-SWAP": {"ctVal": 1, "lotSz": 1, "minSz": 1, "tickSz": 0.1, "lever": 50}}, {("BTC-USDT-SWAP", 0): 3}, "net_mode"
    return D


def go(mode, maker=True):
    D = desk(mode)
    try:
        return D, D.open("BTC", 1, 4, 98, 103, 3, "mslfab", maker=maker)
    except OSError as e:
        return D, e


D, r = go("fill")
chk(r == (100.0, 4.0) and len(D.ex.sent) == 1 and D.ex.sent[0]["px"] == "100.0" and D.ex.sent[0]["attachAlgoOrds"], "kuyrukta doldu: tek emir, koruma bağlı")
D, r = go("none")
chk(r == (100.1, 4.0) and [b["ordType"] for b in D.ex.sent] == ["post_only", "market"] and D.ex.cancels == 1, "dolmadı: iptal, sonra piyasa")
D, r = go("part")
chk(r == (100.0, 2.0) and len(D.ex.sent) == 1, "kısmen doldu: ikinci emir yok")
D, r = go("reject")
chk(r == (100.1, 4.0), "kuyruk emri reddedildi: piyasa")
D, r = go("lost")
chk(isinstance(r, OSError) and len(D.ex.sent) == 1, "yanıt kayboldu: piyasa emri verilmez")
o = D.find("BTC", "mslfab")
chk(o is None and D.ex.cancels == 1 and D.ex.o["1"]["state"] == "canceled", "sahipsiz kuyruk emri bulunup iptal edilir")
D, r = go("belirsiz")
chk(r == (100.0, 4.0) and len(D.ex.sent) == 1, "ret yanıtına rağmen emir borsadaysa ikinci emir yok")
D, r = go("okunmaz")
chk(r == (100.1, 4.0) and D.ex.cancels == 1, "ara okuma hatası: yine iptal edilir, sonra piyasa")
D = desk("none")
D.ex.o = {"9": {"ordId": "9", "clOrdId": "mslf" + "a" * 24 + "m", "state": "canceled", "accFillSz": "0"}}
chk(D.find("BTC", "mslf" + "a" * 24) is None, "dolmamış kuyruk emri sonuç sayılmaz: piyasa emri beklenir")
D.ex.pend = [{"instId": "BTC-USDT-SWAP", "ordId": "1", "clOrdId": "mslf" + "b" * 24 + "m"}, {"instId": "BTC-USDT-SWAP", "ordId": "2", "clOrdId": "mslf" + "c" * 24 + "m"},
             {"instId": "BTC-USDT-SWAP", "ordId": "3", "clOrdId": "benim"}, {"instId": "BTC-USDT-SWAP", "ordId": "4", "clOrdId": "msld" + "b" * 24 + "m"}]
D.ex.o = {str(i): {"ordId": str(i), "clOrdId": "x", "state": "live", "accFillSz": "0"} for i in (1, 2, 3, 4)}
D.sweep("mslf", {"BTC": {"cl": "mslf" + "c" * 24}})
chk([D.ex.o[str(i)]["state"] for i in (1, 2, 3, 4)] == ["canceled", "live", "live", "live"], "yalnız masanın kayıtsız kuyruk emri iptal edilir")
D, r = go("badcancel")
chk(isinstance(r, OSError) and len(D.ex.sent) == 1, "iptal belirsiz: piyasa emri verilmez")
D, r = go("fill", False)
chk(r == (100.1, 4.0) and D.ex.sent[0]["ordType"] == "market", "anahtar kapalı: eskisi gibi piyasa")
chk(desk("none").find("BTC", "mslfyok") is None, "hiç emir yoksa None")

# 4) Simya kalan yarı: sanal masada olmayan token da zirveden dönünce satılır
from bot import meme_gercek as MG
cfg = {"_alkac": True, "sl_pct": 8}
P = {"pos": {"H": {"ui": 1, "px": 3.0, "part": True, "hand": True}, "B": {"ui": 1, "px": 3.0, "part": True}, "Y": {"ui": 1, "px": 3.0}}}
MG._ak_rest(P, cfg, {"H": 3.0, "B": 3.0, "Y": 3.0})
for p in P["pos"].values():
    p["px"] = 2.7
MG._ak_rest(P, cfg, {"H": 2.7, "B": 2.7, "Y": 2.7})
chk("iz süren" in P["pos"]["H"].get("closing", "") and not P["pos"]["B"].get("closing") and not P["pos"]["Y"].get("closing"), "elle token −%10'da satılır; ötekinde 5 puan pay; satılmamış yarıda iz yok")
P["pos"]["B"]["px"] = 2.6
MG._ak_rest(P, cfg, {"B": 2.6})
chk("iz süren" in P["pos"]["B"].get("closing", ""), "sanal masa görmese de −%13'te satılır")
P = {"pos": {"Z": {"ui": 1, "px": 1.0, "part": True, "px_ts": time.time() - 7 * 3600}}}
MG._ak_rest(P, cfg, {})
chk(P["pos"]["Z"].get("closing"), "fiyatı kesilen kalan süresiz tutulmaz")
S = {"alkac": {"on": True, "fix": 1, "r": {"spot": {"tp": 0.5}, "fut": {"tp": 0.5}}}}
alkac.fix(S)
chk(alkac.rule("spot")["tp"] == alkac.RULES["spot"]["tp"] and alkac.rule("fut")["tp"] == 0.005, "Spot'ta ücreti karşılamayan hedef kullanılmaz")
lv = deneme._levels({"alkac": {"on": True}}, {"entry": 100, "side": 1, "stop": 99, "tp": 110, "rule": "A"})
chk(lv["stop"] == 99 and abs(lv["tp"] - 103.5) < 1e-9, "ekranda önce çalışacak stop ve hedef")

# 5) masa başına anahtar (1.218.0)
S = {"alkac": {"on": True, "fix": 1, "desk_fix": 1, "d": {"spot": False}}}
alkac.fix(S)
chk(alkac.on(S) and not alkac.on(S, "spot") and alkac.on(S, "fut") and not alkac.on(desk="spot") and alkac.on(desk="global"), "yalnız kapatılan masa kapanır")
st = {}
alkac.tick(st, S)
chk(not alkac.live(st, "spot") and alkac.live(st, "simya") and alkac.public(st)["d"]["spot"] is False, "tur kaydı masayı yazar")
st["alkac"]["since"] = 5
S["alkac"]["d"] = {}
alkac.tick(st, S)
chk(alkac.live(st, "spot") and alkac.since(st, "spot") > time.time() - 5 and alkac.since(st, "fut") == 5, "yeniden açılan masada süre o andan sayılır")
S["alkac"]["d"] = {k: False for k in alkac.DESKS}
alkac.fix(S)
chk(not alkac.on(S) and not alkac.on(), "hepsi kapalıysa mod kapalı")
chk(alkac.on({"alkac": {"on": True, "d": {"fut": "x"}}}, "fut"), "bozuk alan masayı kapatmaz")
m = settings._merge(settings.DEFAULTS, {"alkac": {"on": True, "d": {"spot": False}}})
chk(m["alkac"]["d"] == {"spot": False, "global": True, "fut": True, "atilim": True, "ahis": True, "simya": True}, "ayar dosyasından geçer (anahtar)")

# 6) kural değişince borsadaki koruma yenilenir
sent = []
R = {"log": [], "pos": {"BTC": {"side": 1, "entry": 100.0, "now": 101.0, "stop": 97.8, "tp": 103.5}, "EL": {"side": 1, "entry": 100.0, "now": 101.0, "stop": 90, "tp": 120, "hand": True}}}
rl = {"sl": 0.022, "tp": 0.035}
pr = lambda c, p: sent.append((c, round(p["stop"], 4), round(p["tp"], 4)))
K.ak_moves(None, R, lambda c: rl, pr)
chk(sent == [], "koruma zaten kuralın yerindeyse emir yok")
rl = {"sl": 0.03, "tp": 0.05}
K.ak_moves(None, R, lambda c: rl, pr)
K.ak_moves(None, R, lambda c: rl, pr)
chk(sent == [("BTC", 97.0, 105.0)], "bir kez yenilenir; elle açılana dokunulmaz")
rl = {"sl": 0.005, "tp": 0.008}
K.ak_moves(None, R, lambda c: rl, pr)
chk(len(sent) == 1, "fiyat yeni hedefi geçmişse koruma oynatılmaz")

BTC = R["pos"]["BTC"]
BTC.update(lev=10, now=101.0)
rl = {"sl": 0.12, "tp": 0.2}
K.ak_moves(None, R, lambda c: rl, pr)
K.ak_moves(None, R, lambda c: rl, pr)
chk(len(sent) == 1 and BTC["stop"] == 97.0 and sum("tasfiyeye" in n[2] for n in R["log"]) == 1, "stop tasfiyenin ötesine taşınmaz, bir kez söylenir")
rl, n0 = {"sl": 0.04, "tp": 0.06}, len(R["log"])
for f in ("lv_ts", "ca_told", "gone_ts"):
    BTC[f] = 1
    K.ak_moves(None, R, lambda c: rl, pr)
    del BTC[f]
chk(len(sent) == 1, "bölünme / kapanış beklerken dokunulmaz")


class Bad:
    n = 0
    def protect(self, *a): raise RuntimeError("x")
    retarget = protect
    def has_stop(self, c, side=None): return False
    def place_stop(self, c, s, st): self.n += 1


B = Bad()
K.ak_moves(B, R, lambda c: rl, lambda c, p: K.ak_put(B, R, c, p))
chk(BTC.get("prot") and B.n == 1 and len(R["log"]) == n0, "Futures: kurulamazsa yalnız stop konur, 'yapıldı' yazılmaz")
del BTC["prot"]
from bot import deneme
BTC.update(ak_r=[1, 1], stop=97.0, tp=105.0)
K.ak_moves(B, R, lambda c: rl, lambda c, p: deneme._reprot(B, R, c, p))
chk(B.n == 2 and BTC["ak_r"] is None and not any("yapıldı" in n[2] for n in R["log"][n0:]), "Atılım: kurulamazsa hemen stop, sonraki tur yeniden")
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bot", "kaldirac_gercek.py"), encoding="utf-8").read()
i = src.index("_sync(D, R, cfg)\n                    if cfg.get(\"ak\")")
chk(src.count("ak_moves(D, R, lambda") == 1 and "time.time() - last >= SYNC" in src[i - 400:i], "Futures'ta her düzenli eşitlemede bakılır")

# 7) gereken para, sayaç, kalan süresi
R = {}
K._need(R, {"risk_pct": 2}, "BTC", 1, 5, 3, 0.6, 4.0)
chk(R["need"]["k"][0] == 12.37, "gereken para teminattan")
K._need(R, {"risk_pct": 1}, "ETH", 0.5, 5, 3, 0.3, 0.1)
chk(R["need"]["k"][0] == 12.37, "en az tutan coin kalır")
D = desk("fill")
D.open("BTC", 1, 4, 98, 103, 3, "mslfab", maker=True)
K._mk(D, R)
D = desk("none")
D.open("BTC", 1, 4, 98, 103, 3, "mslfab", maker=True)
K._mk(D, R)
K._mk(D, R)
chk(R["mk"] == [2, 1], "ucuz giriş sayacı")
P = {"pos": {"T": {"ui": 1, "px": 1.0, "part": True, "part_ts": time.time() - 25 * 3600}}}
MG._ak_rest(P, {"_alkac": True, "sl_pct": 8, "rest_h": 24}, {"T": 1.0})
chk("süresi doldu" in P["pos"]["T"].get("closing", ""), "kalan kısım rest_h dolunca satılır")
P = {"pos": {"T": {"ui": 1, "px": 1.0, "part": True, "part_ts": time.time() - 90 * 3600}}}
MG._ak_rest(P, {"_alkac": True, "sl_pct": 8, "rest_h": 24, "_state": {"alkac": {"on": True, "since": 5, "ds": {"simya": int(time.time()) - 60}}}}, {"T": 1.0})
chk(not P["pos"]["T"].get("closing"), "yeni açılan masada kalan kısım hemen satılmaz")

print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
