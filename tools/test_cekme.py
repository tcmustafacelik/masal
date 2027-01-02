"""1.257.0: kullanıcı parayı OKX'ten elle çekince masanın kaydı gerçeğe iner (zarar sayılmaz, geri çekilmez); yoldaki ve düşmüş
Simya gönderiminin Fon'daki parasını masa almaz; kapanan masa öbürünün parasını götürmez. Ağ yok (test_deneme'nin sahte borsası).
Çalıştır: python3 tools/test_cekme.py"""
import os
import sys
import time
import types

_d = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_d, ".."))
H = types.ModuleType("h")
H.__dict__["__file__"], H.__dict__["__name__"] = os.path.join(_d, "test_deneme.py"), "test_deneme_harness"
src = open(os.path.join(_d, "test_deneme.py"), encoding="utf-8").read()
exec(compile(src[:src.index("# 1) varsayılan")], "test_deneme.py", "exec"), H.__dict__)
T, B, run, fresh, bar, nextbar, CLOCK = H.T, H.B, H.run, H.fresh, H.bar, H.nextbar, H.CLOCK
from bot import deneme_h as TH, gspot, transfer
ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


def ac(**k):
    transfer.WAY.clear()
    TH.FREE["v"] = 0.0
    st, S, D = fresh(fund=80, **k)
    run(st, S, D)
    return st, S, D, B["x"], T._W["R"]


# 1) elle çekim: 5 dk ve üç okumadan sonra kayıt iner; zarar yazılmaz, masa durmaz, Fon'dan geri çekilmez
st, S, D, X, R = ac()
X.t -= 20
run(st, S, D, sec=200)
chk(R["funded"] == 50, "5 dk dolmadan kayıt değişmez")
run(st, S, D, sec=300)
chk(abs(R["eq"] - 30) < .02 and abs(T.FREE["v"] - X.t) < .02, f"kayıt gerçeğe indi {R['eq']} {X.t}")
chk(abs(R["eq"] - R["funded"]) < .02 and not R["dead"], f"zarar sayılmadı {R['funded']} {R['eq']}")
run(st, S, D, sec=900)
chk(abs(X.f - 30) < 1e-6 and not R["mv"], f"çekilen para Fon'dan geri tamamlanmaz {X.f}")
chk(sum("elle çekilmiş" in l[2] for l in R["log"]) == 1, "bir kez söylenir")
# bütçeyi yeniden yazınca (masa yeniden açılınca) ayar geçerli
S2 = {**S, "deneme": {**S["deneme"], "start": 5}}
run(st, S2, D, sec=60)
chk(abs(R["funded"] - 50) < .02 and abs(X.f - 10) < .02, f"yeniden açınca bütçe tamamlanır {R['funded']} {X.f}")

# 2) açık pozisyon varken ve zarardayken: pozisyon, stop ve zarar yüzdesi aynı; masa yanlış yere durmaz
st, S, D, X, R = ac()
nextbar()
run(st, S, D, bar=bar(SOL=(1, 9)))
chk("SOL" in X.pos, "pozisyon açık")
R["realized"] -= 15
X.t -= 15
T._refresh(R)
run(st, S, D, sec=6)
pct, stop, n = 1 - R["eq"] / R["funded"], R["pos"]["SOL"]["stop"], X.pos["SOL"]["n"]
X.t -= 20
run(st, S, D, sec=600)
chk(abs(R["eq"] - X.eq()) < .05, f"değer borsayla aynı {R['eq']} {X.eq()}")
chk(abs(1 - R["eq"] / R["funded"] - pct) < .003 and not R["dead"], f"zarar yüzdesi aynı {pct} {1 - R['eq'] / R['funded']}")
chk(R["pos"]["SOL"]["stop"] == stop and X.pos["SOL"]["n"] == n, "pozisyon ve stop aynı")

# 3) geçici düşük okuma ve küçük fark kaydı bozmaz
st, S, D, X, R = ac()
X.t -= 20
run(st, S, D, sec=180)
X.t += 20
run(st, S, D, sec=600)
chk(R["funded"] == 50 and "short" not in R, "geçici fark düzeltilmez")
X.t -= .3
run(st, S, D, sec=900)
chk(R["funded"] == 50, "kuruşluk fark düzeltilmez")
gspot.PHYS["busy"] = True
X.t -= 20
run(st, S, D, sec=900)
chk(R["funded"] == 50, "Global emri sürerken bakılmaz")
gspot.PHYS["busy"] = False

# 4) Simya'ya giden / gidememiş para: masa Fon'dan tamamlarken almaz; masa sonradan açılırsa serbest
ms = lambda: int(time.time() * 1000)
job = lambda **k: {"id": "a", "dir": "g2m", "amt": 30.0, "src": "bos", "stage": "new", "ts": ms(), **k}


def way(*jobs, start=0):
    transfer.reserve({"xfer": {"jobs": list(jobs)}})
    return transfer.way(start)


chk(way(job()) == 30 and way(job(pct=100)) >= 1e8 and way(job(moved=True)) == 0, "süren gönderim korunur")
chk(way(job(via="tr", wait=True)) == 0 and transfer.HOLD["v"] == 30, "zincir parası eskisi gibi HOLD'da (iki kez sayılmaz)")
chk(way(job(stage="failed")) == 30 and way(job(stage="failed"), start=ms() + 1) == 0, "düşmüş gönderim: masa sonradan açılırsa serbest")
chk(way(job(stage="failed", msg="iptal edildi")) == 0 and way(job(stage="failed", bought=1)) == 0, "iptal / SOL alınmış: ayrılmaz")
chk(way(job(stage="failed", ts=ms() - 1000), {**job(stage="done"), "id": "b"}) == 0, "sonra başarılı gönderim varsa ayrılmaz")
chk(way(job(stage="failed", ts=ms() - 90_000_000)) == 0 and way(job(src="pay")) == 0, "24 saatten eski / otomatik pay ayrılmaz")
transfer.HOLD["v"] = transfer.MRES["v"] = 0.0
transfer.WAY[:] = [(ms() + 10**9, 60.0, False)]
TH.FREE["v"] = 0.0
st, S, D = fresh(fund=80)
run(st, S, D)
chk(B["x"].f >= 60 - 1e-6, f"masa Simya'nın parasını almadı {B['x'].f}")
transfer.WAY.clear()

# 5) kapanan masa öbür masanın ve Global spot'un İşlem'deki parasını götürmez
st, S, D, X, R = ac()
X.t += 25 - 10             # öbür masa 25, bu masadan elle 10 çekilmiş
TH.FREE["v"], TH._W["R"] = 25.0, None
run(st, {**S, "deneme": {**S["deneme"], "on": False}}, D, sec=60)
chk(X.t >= 25 - 1e-6, f"öbür masanın parası yerinde {X.t}")
TH.FREE["v"] = 0.0

print(f"{ok} geçti" + (f", {len(bad)} KALDI:\n- " + "\n- ".join(bad) if bad else ""))
sys.exit(1 if bad else 0)
