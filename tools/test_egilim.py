"""1.203.0: eğilim izleme (bot.egilim) parasız kayıttır: emir modüllerine dokunmaz, ileriye bakmaz, gün atlamaz, maliyeti sayar.
Ağ yok. Çalıştır: python3 tools/test_egilim.py"""
import math, os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import egilim as E

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


D = E.DAY
T0 = 20000 * D
rnd = random.Random(4)


def seri(n, drift):
    x, o = 100.0, []
    for i in range(n):
        x *= math.exp(drift + rnd.gauss(0, .02))
        o.append((T0 + i * D, x))
    return o


rows = {"AAA": seri(140, .01), "BBB": seri(140, -.01), "CCC": seri(140, 0)}
fund = {c: [(T0 + i * D + 8 * 3600_000 * k, .0001) for i in range(140) for k in (1, 2, 3)] for c in rows}
S = T0 + 100 * D
a = E.advance(E.new(S), rows, fund, S + 30 * D)
chk(a["days"] == 30 and a["last"] == S + 30 * D and len(a["h"]) == 31, "her gün bir kez işlenir")
b = E.new(S)
for i in range(0, 31):
    b = E.advance(b, rows, fund, S + i * D)
chk(abs(a["eq"] - b["eq"]) < 1e-9 and a["w"] == b["w"], "gün gün ya da topluca: aynı sonuç")
chk(all(abs(sum(abs(x) for x in w.values())) <= 1 + 1e-9 for w in a["w"].values()), "toplam ağırlık en çok 1 kat")
chk(a["w"]["40"]["AAA"] > 0 > a["w"]["40"]["BBB"], "yükselen uzun, düşen kısa")
fut = {c: [(t, p if t <= S + 10 * D else p * 7) for t, p in r] for c, r in rows.items()}
chk(E.advance(E.new(S), rows, fund, S + 10 * D) == E.advance(E.new(S), fut, fund, S + 10 * D), "ileriye bakmaz")
duz = {c: [(t, 100.0 * (1 + .001 * ((t // D) % 2))) for t, _ in r] for c, r in rows.items()}
z = E.advance(E.new(S), rows, {}, S + 1 * D)
g = sum(sum(w * (dict(rows[c])[S + D] / dict(rows[c])[S] - 1) for c, w in E.weights({k: [p for t, p in r if t <= S] for k, r in rows.items()}, n).items()) - .001 * sum(abs(w) for w in E.weights({k: [p for t, p in r if t <= S] for k, r in rows.items()}, n).values()) for n in E.LOOK) / 3
chk(abs(z["eq"] - 100 * (1 + g)) < 1e-9, "ilk gün: ağırlık önceki kapanıştan, giriş maliyeti düşer")
f1 = E.advance(E.new(S), rows, {"AAA": [(S + 2 * D, .01)]}, S + 1 * D)
chk(f1["eq"] < z["eq"], "uzun pozisyon artı fonlama öder")
eks = {**rows, "CCC": [r for r in rows["CCC"] if r[0] != S + 5 * D]}
chk(E.advance(E.new(S), eks, fund, S + 8 * D)["days"] == 8, "eksik mum kaydı düşürmez")
# tick: arka plan, tek okuma, tekrar deneme
now = (S + 31 * D) / 1000 + 600
chk(E.closed_day(now) == S + 30 * D and E.closed_day((S + 31 * D) / 1000 + 60) == S + 29 * D, "gün kapanmadan okunmaz")
cag = []
E._load = lambda last, upto: cag.append((last, upto)) or (rows, fund, [])
st = {"levr": {"x": 1}, "memer": {"y": 2}}


def bekle(t):
    E.tick(st, t)
    if E._TH["t"]:
        E._TH["t"].join()
    E.tick(st, t + 1)


bekle(now)
chk(st["egl"]["days"] == 0 and st["egl"]["last"] == S + 30 * D and st["egl"]["w"], "ilk gün yalnız başlar")
bekle(now + 3600)
chk(len(cag) == 1, "aynı gün yeniden okunmaz")
bekle(now + 2 * 86400)
chk(st["egl"]["days"] == 2 and cag[-1] == (S + 30 * D, S + 32 * D), "kaçan gün de sayılır")
chk(set(st) == {"levr", "memer", "egl"} and st["levr"] == {"x": 1}, "yalnız kendi kaydına yazar")


def bozuk(last, upto):
    raise RuntimeError("yok")


E._load = bozuk
bekle(now + 3 * 86400)
chk(st["egl"]["days"] == 2, "veri gelmezse kayıt durur, bozulmaz")
p = E.public(st)
chk(p["ret"] == round(st["egl"]["eq"] - 100, 2) and "w" not in p and E.public({}) is None, "özet")
src = open(os.path.join(os.path.dirname(__file__), "../bot/egilim.py")).read()
chk(not any(x in src for x in ("place_", "/trade/", "kaldirac_gercek", "live.", "transfer", "OKX_API", "Exchange")), "emir ve hesap koduna dokunmaz")
bot = os.path.join(os.path.dirname(__file__), "../bot")
chk([f for f in sorted(os.listdir(bot)) if f.endswith(".py") and "egilim" in open(os.path.join(bot, f)).read()] in (["report.py", "run.py"], ["egilim.py", "report.py", "run.py"]), "hiçbir masa bu kaydı okumaz")

print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
