"""1.236.0: geniş liste (bot/genis.py). Bot bu coinlerde kendiliğinden işlem açmaz; elle açılanı stop, hedef, kademe, süre ve yeniden başlamada
eksiksiz yönetir; yönetemeyeceği coin açılamaz. Sahte OKX, ağ yok. Çalıştır: python3 tools/test_genis.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import config, deneme as T, deneme_h as TH, genis as W, haber, kaldirac_gercek as G, run as RUN
_d = os.path.dirname(os.path.abspath(__file__))
H = type("H", (), {})()
H.__dict__["__file__"], H.__dict__["__name__"] = os.path.join(_d, "test_deneme.py"), "test_deneme_harness"
exec(open(os.path.join(_d, "test_deneme.py"), encoding="utf-8").read().split("# 1) varsayılan")[0], H.__dict__)
ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


W.kick = lambda: None
FETCH = T.fetch
# ---- seçim (saf) ----
NOW = H.CLOCK["t"]


def ins(c, cat="1", **k):
    return {"instId": f"{c}-USDT-SWAP", "instCategory": cat, "state": "live", "ctVal": "10", "ctMult": "1", "lotSz": "0.1", "minSz": "0.1", "lever": "50", "listTime": str(int((NOW - 90 * 86400) * 1000)), **k}


def tik(c, vol=50e6, px=2.0, spr=.0002, **k):
    return {"instId": f"{c}-USDT-SWAP", "last": str(px), "bidPx": str(px), "askPx": str(px * (1 + spr)), "volCcy24h": str(vol / px), **k}


I = [ins("PEPE"), ins("SUI"), ins("AZ"), ins("SIG"), ins("YENI", listTime=str(int((NOW - 5 * 86400) * 1000))), ins("DUR", state="suspend"), ins("USDC"), ins("GOLD", "4"), ins("ONCE", ruleType="pre_market"),
     ins("LOTSUZ", lotSz=""), ins("PLTR", "3"), {**ins("BTC"), "instId": "BTC-USD-SWAP"}, ins("TIKSIZ"), ins("TARIHSIZ", listTime=""), ins("币"), ins("KATLI", ctMult="10")]
K = [tik("PEPE", 30e6), tik("SUI", 90e6), tik("AZ", 1e6), tik("SIG", spr=.004), tik("YENI"), tik("DUR"), tik("USDC"), tik("GOLD"), tik("ONCE"), tik("LOTSUZ"), tik("PLTR", 2e6), tik("BTC"), tik("TARIHSIZ"), tik("币"), tik("KATLI")]
P = W.pick(I, K, NOW)
chk([c for c, _ in P["k"]] == ["SUI", "PEPE"] and [c for c, _ in P["h"]] == ["PLTR"], f"yalnız uygun sözleşmeler, hacme göre {P}")
# ---- okuma + bakım teminatı ----
TI = {"SUI": ".01", "PEPE": ".015", "PLTR": ".01", "RISK": ".05", "BOS": ""}
REQ = []


def get(path):
    REQ.append(path)
    if path.startswith("public/instruments"):
        return I + [ins("RISK"), ins("BOS"), ins("SOL")]
    if path.startswith("market/tickers"):
        return K + [tik("RISK"), tik("BOS"), tik("SOL")]
    c = path.split("instFamily=")[1].split("-")[0]
    return [{"tier": "2", "mmr": ".03", "maxSz": "1e6"}, {"tier": "1", "mmr": TI[c], "maxSz": "1000"}]


W._get = get
W.scan()
from bot import alkac
alkac.fix({"alkac": {"ek": 51}})
chk(W.coins("k", T.COINS) == ("SUI", "PEPE") and W.coins("h", TH.COINS) == ("PLTR",), f"bakım teminatı büyük ya da okunamayan coin girmez; masanın kendi listesi tekrar etmez {W._S}")
n = sum("position-tiers" in r for r in REQ)
W.scan()
chk(sum("position-tiers" in r for r in REQ) == n + 1, "bakım teminatı günde bir okunur (yalnız okunamayan yeniden sorulur)")
chk(W.lev_top("SUI", .022) == 20 and W.lev_top("PEPE", .03) == 10 and W.lev_top("PEPE", .2) == 3 and W.lev_top("SUI", .9) == 0 and W.lev_top("YOK", .02) == 0 and W.lev_top("SUI", 0) == 0, "kaldıraç: stop tasfiyenin %80'inden yakın, en çok 20x")
for m in (.004, .01, .02):
    W._TIER["SUI"] = (NOW, m, 1000)
    for sl in (.005, .01, .022, .035, .05, .1):
        t = W.lev_top("SUI", sl)
        chk(t <= 20 and (t == 0 or sl < 1 / t - m), f"stop tasfiyeden önce çalışır {m} {sl} {t}")
W._TIER["SUI"] = (NOW, .01, 1000)
chk(W.view("k", T.COINS, .022) == [["SUI", 20, 10.0, .1, .1, 1], ["PEPE", 20, 10.0, .1, .1, 1]], f"ekran satırı {W.view('k', T.COINS, .022)}")
W._S["t"] -= W.OLD + 1
chk(W.coins("k") == () and W.view("k", (), .02) == [], "6 saatten eski liste kullanılmaz")
W._S["t"] = NOW
# ---- masa ----
H.CT.update(SUI=10, PEPE=10, RISK=10)
H.PX0.update(SUI=2.0, PEPE=2.0, RISK=2.0)


def candles(c, dk=15):
    q, n = dk * 60_000, T.PEN[dk] + 24
    px, t0 = H.B["x"].px[c], int(H.CLOCK["t"] * 1000) // q * q - q
    return [(t0 - (n - 1 - i) * q, px * 1.002, px * .998, px, 1000.0) for i in range(n)]


T._candles = candles
from bot import alkac
T.AK = True


def ready(**kw):
    st, S, D = H.fresh(**kw)
    S["alkac"] = {**S.get("alkac", {}), "ek": 51}
    alkac.fix(S)
    H.run(st, S, D)
    W._S["t"] = H.CLOCK["t"]
    return st, S, D


def send(st, S, D, **cmd):
    S["desk_cmd"] = list(S.get("desk_cmd") or []) + [{"ts": H.CLOCK["t"] * 1000, "desk": "deneme", **cmd}]
    RUN.desk_commands(st, S)
    H.run(st, S, D, sec=4)


not_ = lambda: " | ".join(l[2] for l in T._W["R"]["log"])
from bot import alkac


def ort(S, **k):
    S["alkac"] = {**S.get("alkac", {}), **k}
    alkac.fix(S)


chk(alkac.cfg({}) == {"lock_pct": 40.0, "cap_pct": 70.0, "dk": 15, "ek": 51} and alkac.cfg({"alkac": {"lock_pct": 40, "cap_pct": 70}})["ek"] == 51, "varsayılan: 15 dk, radarın tamamı (Mustafa, 1 Ocak 2027)")
# radardaki bütün liste elle açılır; bot kendi listesi + ilk `ek` sembolde kendisi açar
st, S, D = ready(lev_auto=True)
ort(S, ek=0)
H.nextbar()
H.run(st, S, D, bar=H.bar(SUI=(1, 20), PEPE=(-1, 30), SOL=(1, 9)))
oto = lambda: {w[0]: w[5] for w in T.public(st)["wide"]}
chk(set(H.B["x"].pos) == {"SOL"} and oto() == {"SUI": 0, "PEPE": 0}, f"ek=0: bot açmaz, radarda durur {list(H.B['x'].pos)} {oto()}")
send(st, S, D, id="w0", act="open", sym="PEPE", side=1)
chk("PEPE" in H.B["x"].pos, "ek=0: elle açılır")
send(st, S, D, id="w00", act="close", sym="PEPE")
ort(S, ek=1)
H.nextbar()
H.run(st, S, D, bar=H.bar(SUI=(1, 20), PEPE=(-1, 30)))
chk(set(H.B["x"].pos) == {"SOL", "SUI"} and oto() == {"SUI": 1, "PEPE": 0}, f"ek=1: bot yalnız ilk eklenende açar {list(H.B['x'].pos)} {oto()}")
q = T._W["R"]["pos"]["SUI"]
chk(q["rule"] == "B" and q["lev"] <= 20 and q.get("mmr") and H.B["x"].algo["SUI"]["sl"], f"bot açınca da kaldıraç sınırı ve borsada stop {q['lev']}")
# aynı mumda masanın kendi listesi önce girer; yer dolunca tek satır not
st, S, D = ready(lev_auto=True)
ort(S, ek=51)
H.nextbar()
n0 = len(T._W["R"]["log"])
H.run(st, S, D, bar=H.bar(SUI=(1, 90), PEPE=(-1, 80), BTC=(1, 7), ETH=(1, 7), SOL=(1, 7), HYPE=(1, 7)))
eng = [l[2] for l in T._W["R"]["log"][n0:] if "en fazla" in l[2]]
chk(set(H.B["x"].pos) == {"BTC", "ETH", "SOL", "HYPE", "SUI"} and eng == ["ENGEL PEPE: en fazla 5 pozisyon"], f"kendi listesi öncelikli, kalan yere eklenen {list(H.B['x'].pos)} {eng}")
# eklenende yalnız kırılım işler (VWAP ve fonlama orada ölçülmedi)
st, S, D = ready(lev_auto=True, vwap=True)
ort(S, ek=51)
H.nextbar()
B = H.bar()
for c in ("SUI", "SOL"):
    B[1][c] = {**(B[1].get(c) or H.bar(**{c: (1, 1)})[1][c]), "vr": 3, "n": 30, "side": [False] * 30 + [True]}
H.run(st, S, D, bar=B)
chk(set(H.B["x"].pos) == {"SOL"}, f"eklenende VWAP girişi yok {list(H.B['x'].pos)}")
# elle açma: kaldıraç, stop, hedef
send(st, S, D, id="w1", act="open", sym="SUI", side=1)
p = T._W["R"]["pos"].get("SUI")
chk(p and p["rule"] == "M" and p["lev"] <= 20 and H.B["x"].algo.get("SUI"), f"elle açılır, stop ve hedef borsada {p}")
chk(p and .02 < 1 - H.B["x"].algo["SUI"]["sl"] / 2.0 < .024, f"stop kuralın yerinde {H.B['x'].algo.get('SUI')}")
# üç kademe + iz süren stop
c0, lev = H.B["x"].pos["SUI"]["n"], p["lev"]
for g in T.lad_moves(lev):
    H.B["x"].tick("SUI", 2.0 * (1 + g + .0005))
    H.run(st, S, D, sec=40)
q = T._W["R"]["pos"].get("SUI")
chk(q and q["lad"] == 3 and abs(H.B["x"].pos["SUI"]["n"] / c0 - .35) < .02 and q["stop"] > 2.0, f"üç kademe satılır, stop kâra çekilir {q and (q['lad'], q['stop'])}")
H.B["x"].tick("SUI", 2.0 * 1.001)
H.run(st, S, D, sec=40)
chk("SUI" not in H.B["x"].pos and any(t["sym"] == "SUI" and not t.get("part") for t in T._W["R"]["trades"]), "iz süren stopla kapanır, kayda geçer")
# zarar durdur ve süre
st, S, D = ready(lev_auto=True)
send(st, S, D, id="w2", act="open", sym="PEPE", side=-1)
chk("PEPE" in H.B["x"].pos, "kısa açılır")
# liste boşalsa / coin listeden çıksa da eldeki yönetilir ve eklenir
W._S["k"] = ()
m0 = H.B["x"].pos["PEPE"]["m"]
send(st, S, D, id="w3", act="add", sym="PEPE")
chk(H.B["x"].pos["PEPE"]["m"] > m0, "listeden çıkan coinde açık işleme ekleme sürer")
H.CLOCK["t"] += 17 * 3600
H.run(st, S, D, sec=20)
chk("PEPE" not in H.B["x"].pos, "süre dolunca kapanır")
W._S.update(k=("SUI", "PEPE"), t=H.CLOCK["t"])
# engeller
st, S, D = ready()
send(st, S, D, id="e1", act="open", sym="RISK", side=1)
chk("RISK" not in H.B["x"].pos and "listesinde değil" in not_(), "listede olmayan coin açılmaz")
W._S["t"] -= W.OLD + 9
send(st, S, D, id="e2", act="open", sym="SUI", side=1)
chk("SUI" not in H.B["x"].pos, "bayat listeyle açılmaz")
W._S["t"] = H.CLOCK["t"]
b0, haber.banned = haber.banned, lambda i: (i.startswith("SUI"), "delist")
send(st, S, D, id="e3", act="open", sym="SUI", side=1)
haber.banned = b0
chk("SUI" not in H.B["x"].pos and "haber" in not_(), "haber yasağı geçerli")
b0, config.banned = config.banned, lambda d, *n: "SUI" in n
send(st, S, D, id="e4", act="open", sym="SUI", side=1)
config.banned = b0
chk("SUI" not in H.B["x"].pos and "kara listede" in not_(), "kara liste geçerli")
W._TIER["SUI"] = (NOW, .99, 1000)
send(st, S, D, id="e5", act="open", sym="SUI", side=1)
chk("SUI" not in H.B["x"].pos and "tasfiyeye çok yakın" in not_(), "stop tasfiyeye yakın kalacaksa açılmaz")
W._TIER["SUI"] = (NOW, .01, 1000)
H.nextbar()
H.run(st, S, D, bar=H.bar(BTC=(1, 9), ETH=(1, 9), SOL=(1, 9), HYPE=(1, 9), XRP=(1, 9)))
send(st, S, D, id="e6", act="open", sym="SUI", side=1)
chk(len(H.B["x"].pos) == 5 and "SUI" not in H.B["x"].pos, "en çok 5 pozisyon")
# yeniden başlama: kayıt varsa sürer; kaydı olmayan kendi emrimiz kapatılır, kullanıcının pozisyonuna dokunulmaz
st, S, D = ready()
send(st, S, D, id="r1", act="open", sym="SUI", side=1)
T._W.update(R=None, t=None, sync=0.0, orph=0.0)
H.run(st, S, D, sec=30)
chk("SUI" in H.B["x"].pos and "SUI" in T._W["R"]["pos"], "yeniden başlayınca işlem sürer")
del T._W["R"]["pos"]["SUI"]
H.B["x"].pos["PEPE"] = {"n": 1, "avg": 2.0, "m": 1, "lev": 5, "ts": int(H.CLOCK["t"] * 1000), "r": 0}
T._W["orph"] = 0.0
H.run(st, S, D, sec=80)
chk("SUI" not in H.B["x"].pos and "PEPE" in H.B["x"].pos, f"sahipsiz kendi emrimiz kapanır, elle açılmış pozisyona dokunulmaz {list(H.B['x'].pos)}")
# kural açık işlemde gevşetilse de stop tasfiyenin gerisine düşmez; ekleme de
st, S, D = ready(lev_auto=True)
W._TIER["SUI"] = (NOW, .02, 1000)
send(st, S, D, id="g1", act="open", sym="SUI", side=1)
send(st, S, D, id="g2", act="open", sym="SOL", side=1)
lv = T._W["R"]["pos"]["SUI"]["lev"]
W._S["k"] = ()  # liste boşalsa da sınır pozisyonda kayıtlı
S["alkac"]["r"] = {"atilim": {"sl": 3.9}}
alkac.fix(S)
H.run(st, S, D, sec=200)
d = 1 - H.B["x"].algo["SUI"]["sl"] / H.B["x"].pos["SUI"]["avg"]
chk(lv == 20 and d <= W.stop_max(lv, .02) + 1e-4 < 1 / lv - .02, f"gevşeyen kural stopu tasfiyenin gerisine taşımaz {lv} {d}")
d2 = 1 - H.B["x"].algo["SOL"]["sl"] / H.B["x"].pos["SOL"]["avg"]
chk(d2 == d2 and T._W["R"]["pos"]["SOL"].get("mmr") is None, "masanın kendi coininde sınır eskisi gibi")
send(st, S, D, id="g3", act="add", sym="SUI")
d = 1 - H.B["x"].algo["SUI"]["sl"] / H.B["x"].pos["SUI"]["avg"]
chk(d <= W.stop_max(lv, .02) + 1e-4, f"eklemeden sonra da {d}")
chk(1 - T.public(st)["positions"][0]["stop"] / 2.0 <= W.stop_max(lv, .02) + 2e-3, "ekranda da aynı stop")
S["alkac"]["r"] = {}
alkac.fix(S)
W._S["k"] = ("SUI", "PEPE")
# ilk teminat basamağını aşan miktar açılmaz
st, S, D = ready(lev_auto=True)
W._TIER["SUI"] = (NOW, .01, 1)
send(st, S, D, id="b1", act="open", sym="SUI", side=1)
chk("SUI" not in H.B["x"].pos and "fazla büyük" in not_(), "ikinci basamağa taşan miktar açılmaz")
W._TIER["SUI"] = (NOW, .01, 1000)
# bir sembolün emir geçmişi okunamazsa eşitleme sürer
H.B["x"].pos["PEPE"] = {"n": 1, "avg": 2.0, "m": 1, "lev": 5, "ts": int(H.CLOCK["t"] * 1000), "r": 0}
m0, T.mine = T.mine, lambda *a: 1 / 0
T._W["orph"] = 0.0
send(st, S, D, id="b2", act="open", sym="SUI", side=1)
T.mine = m0
chk("SUI" in H.B["x"].pos, "tek sembolün hatası komutu ve eşitlemeyi durdurmaz")
# eldeki geniş liste coininin mumu gelmezse masanın kendi kararı beklemez
H.nextbar()
n0, cn = time.time(), T._candles
T._candles = lambda c, dk=15: (_ for _ in ()).throw(OSError("yok")) if c == "SUI" else cn(c)
T._W["R"]["bar"], T._W["try"] = 0, 0.0
k = FETCH(T._W["R"], T._W["cfg"])
T._candles = cn
chk(k and set(k[1]) == set(T.COINS) | {"PEPE"}, f"karar gecikmez {k and sorted(k[1])}")
# 5 dakikalık karar: bütün liste okunur, kanal 24 saat; süre değişince açık işlem kendi kuralıyla sürer
st, S, D = ready(lev_auto=True)
ort(S, dk=15)
H.nextbar()
H.run(st, S, D, bar=H.bar(SOL=(1, 9)))
p0 = dict(T._W["R"]["pos"]["SOL"])
ort(S, dk=5)
H.run(st, S, D, sec=30)
p1 = T._W["R"]["pos"]["SOL"]
chk(all(p0[x] == p1[x] for x in ("entry", "stop", "tp", "lev", "bar", "contracts")), "süre değişince açık işlemin stopu, hedefi ve saati aynı kalır")
H.CLOCK["t"] = (H.CLOCK["t"] // 300 + 7) * 300 + 4
R, W._S["t"] = T._W["R"], H.CLOCK["t"]
T._W["try"] = 0.0
SINYAL = {"PEPE"}
T._candles = lambda c, dk=15: (lambda r: r[:-1] + [(*r[-1][:3], r[-1][1] * 1.01, 9000.0)] if c in SINYAL else r)(cn(c, dk))
k = FETCH(R, T._W["cfg"])
chk(k and set(k[1]) == set(T.COINS) | {"SUI", "PEPE"} and k[0] == int(H.CLOCK["t"]) // 300 * 300_000 - 300_000 and k[1]["PEPE"]["q"] == 300_000, f"5 dk: bütün liste, son kapanan mum {k and (k[0], sorted(k[1]))}")
T.decide(D, R, T._W["cfg"], k, D.positions())
chk(R["pos"].get("PEPE") and R["pos"]["PEPE"]["bar"] == k[0] + 300_000 and R["bar"] == k[0], f"5 dk mumda kırılım işlemi açılır {list(R['pos'])}")
T._W["try"] = 0.0
chk(FETCH(R, T._W["cfg"]) is None, "aynı mumda ikinci karar yok: kapanan coin yeniden alınmaz")
H.CLOCK["t"] += 300
T._W["try"] = 0.0
k = FETCH(R, T._W["cfg"])
H.CLOCK["t"] += 70
n1 = len(R["pos"])
del R["pos"]["PEPE"]
H.B["x"].pos.pop("PEPE", None)
T.decide(D, R, T._W["cfg"], k, D.positions())
chk("PEPE" not in R["pos"] and "sinyal gecikti" in R["log"][-1][2], "5 dk: 60 saniyeden eski sinyale girilmez")
ks = T.K.stock_closed
T.STOCK, T.K.stock_closed = True, lambda *a: True
H.CLOCK["t"] = (H.CLOCK["t"] // 300 + 1) * 300 + 4
T._W["try"] = 0.0
k = FETCH(R, T._W["cfg"])
T.STOCK, T.K.stock_closed = False, ks
chk(k and set(k[1]) == set(R["pos"]), f"hissede borsa kapalıyken yalnız eldeki okunur {k and sorted(k[1])}")
# 15 dk'ya dönünce de ilk kapanan mumda sürer
ort(S, dk=15, ek=0)
H.nextbar()
H.CLOCK["t"] += 900
T._W["try"] = 0.0
k = FETCH(R, T._W["cfg"])
chk(k and set(k[1]) == set(T.COINS) | set(R["pos"]) and k[1]["BTC"]["q"] == 900_000, "15 dk ve yalnız masanın listesi: eski düzen")
ort(S, ek=51)
T._candles = cn
# borsa boş yanıt verir de eldeki mum eskiyse elle açma beklenir, eski fiyattan emir verilmez
T._candles = lambda c, dk=15: [(r[0] - 40 * T.Q, *r[1:]) for r in cn(c, dk)]
chk(T._live_k("SUI") is None, "eski mumla elle açılmaz")
T._candles = cn
chk(T._live_k("SUI"), "güncel mumla açılır")
st, S, D = ready()
chk([T._px(x) for x in (4.4e-6, 1.2345678e-9, 90000, .15)] == ["0.0000044", "0.00000000123457", "90000", "0.15"], "küçük fiyat notlarda okunur yazılır")
v = T.public(st)
chk([w[0] for w in v["wide"]] == ["SUI", "PEPE"], f"özette liste {v['wide']}")
# Hisse masası: kendi listesi, kendi kapıları
from bot import bolunme
TH._W["R"] = {**TH.blank(), "filled": True, "funded": 50.0}
W._S.update(h=("PLTR",), t=H.CLOCK["t"])
b0, c0, TH.K.stock_closed, bolunme.cached = TH.K.stock_closed, bolunme.cached, lambda *a: False, lambda c: None
q = lambda c: TH._manual_block(TH._W["R"], {"on": True}, c, 1, {}, False)
chk(TH.GEN == "h" and "bölünme takvimi" in q("PLTR") and "listesinde değil" in q("SUI"), f"hisse: takvim okunmadan açılmaz, kripto açılmaz {q('PLTR')}")
bolunme.cached = lambda c: []
chk(q("PLTR") is None, f"hisse: takvim okununca açılır {q('PLTR')}")
TH.K.stock_closed = lambda *a: True
chk("borsası kapalı" in q("PLTR"), "hisse: borsa kapalıyken açılmaz")
TH.K.stock_closed, bolunme.cached = b0, c0
chk("genis" in open(os.path.join(_d, "..", "bot", "loop.py"), encoding="utf-8").read() and 'genis.coins("k")' in open(os.path.join(_d, "..", "bot", "run.py"), encoding="utf-8").read(), "güncelleme denetimi ve haber taraması listeyi bilir")
print("KALDI: " + "\n  ".join(bad) if bad else f"{ok} kontrol geçti")
sys.exit(1 if bad else 0)
