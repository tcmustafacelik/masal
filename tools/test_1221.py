"""1.221.0 · Spot ve Global günlükte izlenir (alım, satış, ret, engel sebebi; tutar gizli) ve oturum kapanışı çökmez.
python3 tools/test_1221.py"""
import contextlib, io, os, subprocess, sys, time
KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, KOK)
from bot import alkac, alkac_trade as AT, config, gspot, haber, okx
from bot.loop import _Mask
ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


# 1) tutarlar herkese açık günlükte gizli, neyin olduğu ve borsa kodu açık
for s, gizli, acik in (
        ("SAT ETH 5,25 USDT · −0,72 USDT · Al-kaç kâr", ("5,25", "0,72"), ("SAT ETH", "Al-kaç kâr")),
        ("1INCH: borsadaki stop tetiklendi, 12.5 1INCH 0.53 fiyattan satıldı", ("12.5",), ("stop tetiklendi", "0.53")),
        ("S: borsadaki stop tetiklendi, 1e-05 S 0.53 fiyattan satıldı", ("1e-05",), ("0.53",)),
        ("PEPE: borsadaki stop tetiklendi, 1.25e+06 PEPE 1.2e-05 fiyattan satıldı", ("1.25", "e+06"), ("1.2e-05",)),
        ("HATA satış ETH: 1: Insufficient balance [51008] (yeniden denenecek)", (), ("51008",)),
        ("Spot: ETH borsa stopu yerinde değiştirmedi: OKX 1/51000: Parameter error", (), ("OKX 1/51000",)),
        ("Simya payı uzlaştırıldı: birikim 12.40 → 3.10 USDT (fark)", ("12.40", "3.10"), ("birikim",)),
        ("HYPE: pozisyon borsada masa dışında değişti (14 → 9 sözleşme); kayıt", ("14", "9"), ("HYPE",)),
        ("GERÇEK X: bölünmeden sonra 14 sözleşme var, beklenen 28 sözleşme; koruma", ("14", "28"), ("beklenen",)),
        ("X: masa dışında değişti (1.5e+06 → 1.2e+06 sözleşme)", ("1.5", "1.2"), ("değişti",)),
        ("HYPE: zarar durdur 67.128 → 68.2 yapıldı", (), ("67.128", "68.2")),
        ("bakiye 12/340 var", ("12/340",), ("bakiye",)),
        ("İşlem hesabından fon hesabına 41.50 USDT geri döndü", ("41.50",), ("geri döndü",))):
    m = _Mask.mask(s)
    chk(not any(g in m for g in gizli) and all(a in m for a in acik), f"maske: {m}")


def yaz(f):
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        f()
    return o.getvalue()


# 2) Global notları günlüğe düşer; sanal tarayıcınınki düşmez
G = {"log": []}
chk("[gspot] SAT ETH" in yaz(lambda: gspot._note(G, "exit", "SAT ETH 5,00 USDT")) and G["out"], "Global satışı günlükte")
chk(yaz(lambda: gspot._note({"log": [], "scan": True}, "exit", "SAT ETH")) == "", "sanal tarama yazılmaz")

R0 = {"log": [], "positions": {}}
y = _Mask.mask(yaz(lambda: gspot._note(R0, "info", "Kayıt borsaya göre düzeltildi: ETH 0.51234 → 0.31234; SOLV 1234.57 → 1000.25; işlem hesabında 100.10 USDT var (kayıtta 123.45); boştaki para 300.00 → 276.65 USDT")))
z = _Mask.mask(yaz(lambda: gspot._note({"log": []}, "info", "Kayıt borsaya göre düzeltildi: işlem hesabında 100.10 USDT var (kayıtta 153.27)")))
chk("153" not in z and "100" not in z, f"kayıttaki bakiye {z!r}")
chk(not any(x in y for x in ("0.5", "0.3", "1234", "1000", "100.1", "123", "300", "276")) and "ETH" in y and "0.51234" in R0["log"][0][2], f"eşleştirme notu {y!r}")

# 1.221.1: Spot'un eşleştirme notu ve borsanın İngilizce ret yazısı
from bot import live as LV
LP = LV.LivePortfolio.__new__(LV.LivePortfolio)
LP.log = []
for s, gizli in (("OKX'te ETH kalmamış (kayıtta 0.51234); pozisyon kayıttan çıkarıldı.", ("0.5",)),
                 ("OKX'te PEPE 1.25e+06, kayıtta 3.5e+06 görünüyordu; miktar düzeltildi", ("1.25", "3.5", "e+06"))):
    y = _Mask.mask(yaz(lambda: LP._note(0, s)))
    chk(not any(g in y for g in gizli) and "kayıt" in y and LP.log[-1][1] == s, f"Spot eşleştirme {y!r}")
y = _Mask.mask(yaz(lambda: LP._note(0, "SAT ETH 5,00 TL · fiyat 3400,5 · sonuç +1,00 TL")))
chk("3400,5" in y and "5,00" not in y, f"Spot satışı {y!r}")
for s, gizli in (("current order size: 120 contracts, position 40 contracts", ("120", "40")), ("Your available balance is 12.34", ("12.34",)),
                 ("Available: 12.34", ("12.34",)), ("Balance: 1.2e-05", ("1.2", "e-05")), ("Available USDT: -12.34", ("12.34",))):
    chk(not any(g in _Mask.mask(s) for g in gizli), f"borsa yazısı {_Mask.mask(s)}")

# 3) sinyal gelip alınmayınca sebep saatte bir kez, durum yalnız değişince
config.CROSS_OK = False
alkac.fix({"alkac": {"on": True, "fix": 1, "desk_fix": 1}})
haber.banned = lambda i: (False, "")
AT._fire_h = lambda h, l, m: bool(h)
now = int(time.time() * 1000)
sa = now // 3_600_000 * 3_600_000 - 3_600_000
glob = [[sa + k * 900_000, 10.0, 5.0, 10.0] for k in range(4)]
spot = [[sa + (k + 1) * 900_000, 10.0, 5.0, 10.0] for k in range(4)]
I = "ZZZ-USDT"
snap = lambda b=9.99: {"bid": {I: b}, "ask": {I: 10.0}, "uni": [I], "c": {I: glob}}
bos = lambda cash=100.0, **k: {"cash": cash, "positions": {}, "pending": {}, **k}


def glo(G, base=100, st=None, sn=None, avoid=()):
    AT._TOLD.clear()
    AT._SEEN.clear()
    a = []
    y = yaz(lambda: [a.append(AT.gspot_acts(G, {"use": .9}, sn or snap(), base, True, now, st or {}, avoid)) for _ in range(3)])
    return a[0], y


a, y = glo(bos())
chk(len(a) == 1 and a[0][0] == "buy" and y == "", f"engel yoksa alır, yazmaz {a} {y}")
for g, k, w in ((bos(2.0), {}, "nakit"), (bos(), {"sn": snap(9.0)}, "fark"), (bos(), {"avoid": (I,)}, "ters"), (bos(short_ts=1), {}, "eşitleniyor"),
                (bos(), {"st": {"denr": {"pos": {"ZZZ": {"side": -1}}}}}, "ters"),
                (bos(positions={"A-USDT": {"lots": [{"qty": 1, "cost": 85.0, "ts": now}]}}), {}, "payı dolu")):
    a, y = glo(g, **k)
    chk(not a and y.count("Global ENGEL ZZZ") == 1 and w in y, f"Global engeli {w}: {a} {y!r}")
AT._TOLD.clear()
y = yaz(lambda: [AT.durum("Global", w) for w in ("", "", "zarar sınırı durdurdu", "zarar sınırı durdurdu", "")])
chk(y.count("\n") == 3 and "kapalı · zarar" in y, f"durum yalnız değişince {y!r}")


class L:
    armed, cfg, risk = False, {}, {"trade_size": 60}

    def __init__(s, oda=True, al=True, **k):
        s.s = {"key": "x", "positions": {}, "cash": 100.0, **k}
        s.oda, s.al, s.n = oda, al, 0

    def _can_open(s):
        return not any(s.s.get(k) for k in ("halted", "paused", "port_hold", "blocked_today", "key_wait", "yen_hold")) and s.s["cash"] >= 50 and len(s.s["positions"]) < 3

    def _room(s, a):
        return s.oda

    def _buy(s, *a):
        s.n += 1
        if s.al:
            s.s["positions"][a[1]] = {"lots": []}
        return s.al


okx.HI[I], okx.VOL[I], okx.ASK[I] = [10.0] * 4, [5.0] * 4, 10.0


def spo(l, st=None):
    AT._TOLD.clear()
    AT._SEEN.clear()
    return yaz(lambda: [AT.spot(l, {I: spot}, {"alkac": {"on": True, "since": 1}, **(st or {})}) for _ in range(3)])


l = L()
y = spo(l)
chk(l.n == 1 and "Spot: Al-kaç yeni alıma açık" in y and "ENGEL" not in y, f"Spot alır {y!r}")
for l, st, w in ((L(oda=False), None, "Spot ENGEL ZZZ: masanın kullanım payı dolu"), (L(al=False), None, "Spot ENGEL ZZZ: alım kabul edilmedi"),
                 (L(), {"denr": {"pos": {"ZZZ": {"side": -1}}}}, "Spot ENGEL ZZZ: ters pozisyon var"),
                 (L(cash=10.0), None, "kapalı · masada yeterli nakit yok"), (L(paused=True), None, "kapalı · masa duraklatıldı"),
                 (L(yen_hold=True), None, "kapalı · yenileyici kapalı tutuyor")):
    y = spo(l, st)
    chk(y.count(w) == 1 and not l.s["positions"] and "10.0" not in y, f"Spot {w}: {y!r}")
l = L()
l.risk = {"trade_size": 6}
y = spo(l)
chk(l.n == 0 and "alım tutarı 10 TL'nin altında" in y, f"Spot küçük tutar {y!r}")
l = L()
l.risk = {"trade_size": 9.996}
spo(l)
chk(l.n == 1, "9,996 TL yuvarlanınca 10: eskisi gibi alınır")
chk(_Mask.mask("ETH-USDT 3400,5 · HTTP 429 · OKX 1/51008: x · 18:05") == "ETH-USDT 3400,5 · HTTP 429 · OKX 1/51008: x · 18:05", "fiyat ve kodlar açık")
okx.SPREAD[I] = 1.0
chk("alış satış farkı yüksek" in spo(L()), "Spot farkı")

# 3b) kural k1'de olmadı, k2 yerine oturdu, k1'e dönüldü: eski bekleme engel olmaz
from bot import kaldirac_gercek as KG
p = {"side": 1, "entry": 100.0, "now": 100.0, "stop": 90.0, "tp": 110.0, "lev": 2, "ak_n": 6, "ak_next": time.time() + 999, "ak_fk": [.05, .05]}
git = []
tasi = lambda sl, tp: KG.ak_moves(None, {"pos": {"Q": p}, "log": []}, lambda c: {"sl": sl, "tp": tp}, lambda c, q: git.append(q["stop"]))
yaz(lambda: (tasi(.02, .03), tasi(.05, .05)))
chk([round(x, 6) for x in git] == [98.0, 95.0], f"eski kurala dönüş beklemez {git}")

# 4) kapanış: arka planda süren iş parçacığı beklenmez, çıkış kodu korunur, son satır kaybolmaz
KOD = """
import sys, threading, time, runpy
sys.path.insert(0, %r)
from bot import loop, hata
hata.install = lambda: None
src = open(loop.__file__, encoding="utf-8").read().split('if __name__ == "__main__":')[1]
def main():
    threading.Thread(target=time.sleep, args=(30,), daemon=False).start()
    print("son satır", end="")
    %s
g = {**vars(loop), "main": main, "__name__": "bot.loop", "__package__": "bot"}
exec("if True:" + src, g)
"""
for son, kod in (("pass", 0), ("raise RuntimeError('x')", 1), ("sys.exit(3)", 3), ("raise KeyboardInterrupt", 130)):
    t = time.time()
    p = subprocess.run([sys.executable, "-c", KOD % (KOK, son)], capture_output=True, text=True, timeout=25)
    chk(p.returncode == kod and "son satır" in p.stdout and time.time() - t < 20 and (kod != 1 or "RuntimeError" in p.stderr), f"kapanış {son}: {p.returncode} {p.stdout!r} {p.stderr[-300:]}")

# 5) 1.221.2: oturum sonunda GitHub üst üste hata verirse son kayıt ısrarla gönderilir; hiç olmazsa süre dolunca bırakılır
import tempfile
from bot import loop
for kac, sure, son, en_az in ((2, 0, True, 3), (5, 0, False, 3), (5, loop.SON_PUSH, True, 6), (10 ** 6, loop.SON_PUSH, False, 3)):
    d, u = tempfile.mkdtemp(), tempfile.mkdtemp()
    sayac, saat, istek = [0], [0.0], []

    def sh_(*a, cwd=None, timeout=None, env=None):
        if "push" not in a:
            return subprocess.CompletedProcess(a, 0, "", "")
        sayac[0] += 1
        istek.append(timeout)
        saat[0] += 1 if kac < 100 else timeout  # zaman aşımı: bütün süreyi yer
        return subprocess.CompletedProcess(a, 0 if sayac[0] > kac else 1, "", "Internal Server Error")
    eski = loop.sh, loop.time
    loop.sh = sh_
    loop.time = type("T", (), {"time": time.time, "monotonic": lambda: saat[0], "strftime": time.strftime, "gmtime": time.gmtime,
                               "sleep": lambda s: saat.__setitem__(0, saat[0] + s)})
    yaz(lambda: loop._push_dir(d, "x", "a/b", sure=sure))
    loop.sh, loop.time = eski
    chk(loop._PUSH["ok"] is son and (sayac[0] >= en_az if sure and not son else sayac[0] == en_az) or (kac > 100 and not loop._PUSH["ok"] and 3 <= sayac[0]),
        f"son kayıt {kac} ret, süre {sure}: {loop._PUSH['ok']} {sayac[0]}")
    chk(saat[0] <= 135 and not os.path.exists(d), f"süre sınırı {saat[0]}")
loop._PUSH["ok"] = True

# 6) iki iş parçacığı aynı anda parçalı yazınca tutar birimiyle birlikte süzülür
import threading
o = io.StringIO()
M = _Mask(o)
sys.setswitchinterval(1e-6)
T = [threading.Thread(target=lambda k: [print("bakiye", f"{k}7.31", "USDT", "tamam", file=M) for _ in range(3000)], args=(k,)) for k in (1, 2, 3, 4)]
[t.start() for t in T]
[t.join() for t in T]
sys.setswitchinterval(0.005)
L_ = o.getvalue().splitlines()
chk(len(L_) == 12000 and set(L_) == {"bakiye ••• USDT tamam"}, f"parçacıklar {len(L_)} {list(set(L_))[:4]}")
for s in ("insufficient lamports 1234567, need 7654321", "Available margin: 12.34", "balance (12.34)", "size=12.34", "available: USDT 12.34"):
    chk(not any(c.isdigit() for c in _Mask.mask(s)), f"borsa yazısı {_Mask.mask(s)}")

print(ok, "geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.stdout.flush()
os._exit(1 if bad else 0)
