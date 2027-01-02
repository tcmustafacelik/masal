"""1.223.0 Atılım kademeli kâr alma (kaldıraç 10x ve üstü): üç aralıklı satış, stopun girişe çekilmesi, iz süren stop.
Sahte borsa tools/test_deneme.py ile aynıdır. Çalıştır: python3 tools/test_atilim_kademe.py"""
import json, os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import alkac, deneme as T, kaldirac_gercek as G

_src = open(os.path.join(os.path.dirname(__file__), "test_deneme.py"), encoding="utf-8").read().split("# 1) varsayılan")[0]
H = type("H", (), {})()
H.__dict__["__file__"] = os.path.join(os.path.dirname(__file__), "test_deneme.py")
H.__dict__["__name__"] = "test_deneme_harness"
exec(_src, H.__dict__)
ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


O = "/api/v5/trade/order"


def ac(lev=20, sd=1, ak=True, coin="SOL", **kw):
    st, S, D = H.fresh(fund=60.0, lev=lev, stop_pct=100, **kw)
    if ak:
        S["alkac"] = {"on": True, "maker": False}
    T.AK = ak
    H.run(st, S, D, sec=40)
    H.nextbar()
    H.run(st, S, D, sec=10, bar=H.bar(**{coin: (sd, 8)}))
    return st, S, D, H.B["x"], T._W["R"]


def git(st, S, D, X, oran, sd=1, sec=12, c="SOL", e=None):
    """Fiyat girişe göre oran kadar kâr yönünde."""
    X.tick(c, (e or E0[c]) * (1 + sd * oran))
    H.run(st, S, D, sec=sec)


E0 = {}
for sd in (1, -1):
    ad = "UZUN" if sd > 0 else "KISA"
    st, S, D, X, R = ac(sd=sd)
    p = R["pos"].get("SOL")
    chk(p and p["lev"] == 20, f"{ad}: 20x açıldı {R['log'][-3:]}")
    E0["SOL"] = e = p["entry"]
    n0, c0 = abs(X.pos["SOL"]["n"]), p["contracts"]
    chk(abs(X.algo["SOL"]["tp"] / (e * (1 + sd * .06)) - 1) < 1e-4, f"{ad}: 20x'te açılış hedefi son kademenin üstünde")
    git(st, S, D, X, .006, sd)
    chk(abs(X.pos["SOL"]["n"]) == n0 and abs(p["stop"] / (e * (1 - sd * .022)) - 1) < .001, f"{ad}: +%12'de hiçbir şey değişmez")
    git(st, S, D, X, .0127, sd)
    chk(abs(X.pos["SOL"]["n"]) == n0 and p["stop"] == p["stop"] and sd * (X.algo["SOL"]["sl"] - e) < 0, f"{ad}: +%25'te daha satış yok, stop yerinde")
    git(st, S, D, X, .0202, sd)
    chk(abs(abs(X.pos["SOL"]["n"]) / n0 - .75) < .01 and X.red == 1 and abs(X.algo["SOL"]["sl"] / (e * (1 - sd * .022)) - 1) < .001, f"{ad}: +%40'ta dörtte biri satıldı, stop daha yerinde {X.algo}")
    git(st, S, D, X, .0202, sd, sec=60)
    chk(X.red == 1, f"{ad}: aynı kademe ikinci kez satılmaz")
    git(st, S, D, X, .0352, sd)
    x = 1 + .0352 * 20
    chk(abs(abs(X.pos["SOL"]["n"]) / n0 - .60) < .01 and X.red == 2 and abs(X.algo["SOL"]["sl"] / (e * (1 + sd * (x * .82 - 1) / 20)) - 1) < 1e-4, f"{ad}: +%70'te toplam %40, stop kâra çekilir ve izler {X.algo}")
    git(st, S, D, X, .0502, sd)
    chk(abs(abs(X.pos["SOL"]["n"]) / n0 - .35) < .01 and X.red == 3, f"{ad}: +%100'de toplam %65")
    x = 1 + .0502 * 20
    chk(abs(X.algo["SOL"]["sl"] / (e * (1 + sd * (x * .82 - 1) / 20)) - 1) < 1e-4, f"{ad}: stop zirveden %18 geride {X.algo}")
    chk(abs(X.algo["SOL"]["tp"] / (e * (1 + sd * .10)) - 1) < 1e-4, f"{ad}: üç kademeden sonra hedef uzakta {X.algo}")
    git(st, S, D, X, .062, sd)
    chk("SOL" in X.pos and X.red == 3, f"{ad}: açılış hedefi geçilince kalan kapanmaz, koşar")
    pub = T.public(st)["positions"][0]
    chk(len(pub["lad"]) == 3 and pub["sold"] == .65 and abs(pub["got"] - .65) < .01 and pub["tr"] and abs(pub["tp"] / (e * (1 + sd * .10)) - 1) < 1e-3, f"{ad}: ekran bilgisi {pub}")
    sl = X.algo["SOL"]["sl"]
    git(st, S, D, X, .058, sd)
    chk(X.algo["SOL"]["sl"] == sl, f"{ad}: geri çekilmede stop gevşemez")
    git(st, S, D, X, sd * (sl / e - 1) - .0005, sd, sec=50)
    chk("SOL" not in R["pos"], f"{ad}: iz süren stop kalanı kapattı")
    tr = R["trades"]
    chk(len(tr) == 4 and abs(sum(t["pnl"] for t in tr) - R["realized"]) < .001 and R["realized"] > 0, f"{ad}: satırların toplamı masanın sonucu {[t['pnl'] for t in tr]} {R['realized']}")
    chk(abs(X.t - (R["funded"] + R["realized"])) < .01 and abs(R["eq"] - X.eq()) < .01, f"{ad}: borsadaki para = kayıt {X.t} {R['funded'] + R['realized']}")
    q = T.public(st)
    chk(q["closed"] == 1 and q["win_rate"] == 100 and abs(q["total"] - R["realized"]) < .01, f"{ad}: tek kapanış sayılır {q['closed']} {q['win_rate']}")
    T._cut(R, list(tr))
    chk(R["cut"]["n"] == 1 and R["cut"]["win"] == 1 and abs(R["cut"]["pnl"] - R["realized"]) < .001, f"{ad}: geçmiş silinince toplam ve sayı aynı")

# düşük kaldıraçta hiçbir şey değişmez
st, S, D, X, R = ac(lev=5)
E0["SOL"] = R["pos"]["SOL"]["entry"]
git(st, S, D, X, .034)
chk(getattr(X, "red", 0) == 0 and abs(X.algo["SOL"]["sl"] / (E0["SOL"] * .978) - 1) < .001, "5x: kademe yok, stop yerinde")
git(st, S, D, X, .036, sec=40)
chk("SOL" not in R["pos"], "5x: hedefte tamamı kapanır")

# 10x: kademeler %2,5 / %3,5 / %5; bütün pozisyonu kapatan hedef son kademenin üstünde
st, S, D, X, R = ac(lev=10)
p = R["pos"]["SOL"]; E0["SOL"] = p["entry"]; n0 = X.pos["SOL"]["n"]
chk(abs(X.algo["SOL"]["tp"] / (p["entry"] * 1.12) - 1) < 1e-3, f"10x: açılış hedefi %12 {X.algo}")
git(st, S, D, X, .071)
chk(abs(X.pos["SOL"]["n"] / n0 - .6) < .01 and X.red == 1, "10x: iki kademe birden aşılınca tek satışta %40")

# açık işlem (eski kayıt, kademe alanı yok) kapanmadan sisteme girer
st, S, D, X, R = ac()
p = R["pos"]["SOL"]; E0["SOL"] = p["entry"]; n0 = X.pos["SOL"]["n"]
for k in ("pk", "lad", "c0", "trailed"):
    p.pop(k, None)
X.calls.clear()
git(st, S, D, X, -.008, sec=30)
chk(X.pos["SOL"]["n"] == n0 and not [c for c in X.calls if c[0] == "POST"], f"eksideki açık işleme emir verilmez {[c for c in X.calls if c[0] == 'POST']}")
R2 = json.loads(json.dumps(R)); T._W["R"] = R = R2  # bot yeniden başladı
git(st, S, D, X, .021)
chk(abs(X.pos["SOL"]["n"] / n0 - .75) < .01 and X.red == 1, "yeniden başlamadan sonra kademe çalışır")
R2 = json.loads(json.dumps(R)); T._W["R"] = R = R2
git(st, S, D, X, .021, sec=40)
chk(X.red == 1, "yeniden başlayınca kademe tekrarlanmaz")
git(st, S, D, X, .0005, sec=50)
chk("SOL" in R["pos"] and abs(X.algo["SOL"]["sl"] / (E0["SOL"] * .978) - 1) < .001, "ilk kademeden sonra dönen işlem erken kapanmaz, stop yerinde")
git(st, S, D, X, .036); git(st, S, D, X, .0005, sec=50)
chk("SOL" not in R["pos"] and R["realized"] > 0, f"ikinci kademeden sonra dönen işlem kârla biter {R['realized']}")

# yanıtı kaybolan satış iki kez verilmez
st, S, D, X, R = ac()
p = R["pos"]["SOL"]; E0["SOL"] = p["entry"]; n0 = X.pos["SOL"]["n"]
X.fail[O] = "lost"
git(st, S, D, X, .0202, sec=5)
chk(X.red == 1, "satış borsada işlendi, yanıt kayboldu")
X.fail.clear()
H.run(st, S, D, sec=60)
chk(X.red == 1 and abs(X.pos["SOL"]["n"] / n0 - .75) < .01 and p["lad"] == 1 and "red_try" not in p, f"yanıt kayboldu: tek satış {getattr(X, 'red', 0)} {p.get('lad')}")
chk(sum(1 for t in R["trades"] if t.get("part")) == 1 and p["entry"] * .977 < X.algo["SOL"]["sl"] < p["entry"], "satır yazıldı, stop kalanın tamamında")
# hiç ulaşmayan satış yeniden denenir
st, S, D, X, R = ac()
p = R["pos"]["SOL"]; E0["SOL"] = p["entry"]
X.fail[O] = "drop"
git(st, S, D, X, .0202, sec=5)
chk(p.get("red_try"), "satış yolda kayboldu")
X.fail.clear()
H.run(st, S, D, sec=10)
chk(getattr(X, "red", 0) == 0, "30 sn beklenir")
H.run(st, S, D, sec=40)
chk(X.red == 1 and p["lad"] == 1, "ulaşmayan satış bir kez yeniden verilir")
# borsa reddederse
st, S, D, X, R = ac()
p = R["pos"]["SOL"]; E0["SOL"] = p["entry"]
X.fail[O] = "reject"
git(st, S, D, X, .0202, sec=6)
chk(sum(1 for c in X.calls if c[0] == "POST" and c[1] == O and (c[2] or {}).get("reduceOnly")) == 1, "ret: 30 sn'de bir denenir")
X.fail.clear()
H.run(st, S, D, sec=60)
chk(X.red == 1, "ret kalkınca satılır")

# kademe sonrası koruma kurulamazsa pozisyon stopsuz kalmaz
st, S, D, X, R = ac()
p = R["pos"]["SOL"]; E0["SOL"] = p["entry"]
X.algo["SOL"]["att"] = n0 = X.pos["SOL"]["n"]  # açılışa bağlı emir: yalnız ilk miktarı kapatır, yerinde değiştirilmez
X.fail["/api/v5/trade/order-algo"] = "drop"
git(st, S, D, X, .0202, sec=5)
chk(X.red == 1 and X.algo.get("SOL") and abs(p["stop"] / X.algo["SOL"]["sl"] - 1) < 1e-6 and p.get("lad_prot"), f"yeni koruma konamadı: eskisi borsada durur, kayıt onu yazar {X.algo} {p['stop']}")
X.fail.clear()
H.run(st, S, D, sec=12)
chk(X.algo.get("SOL") and X.algo["SOL"]["sl"] > p["entry"] * .977, f"stop yeniden kondu {X.algo}")
H.run(st, S, D, sec=120)
chk(X.algo["SOL"].get("tp") and not X.algo["SOL"].get("att") and "lad_prot" not in p, f"hedef de yeniden kuruldu {X.algo} {p.get('ak_r')}")

# elle ekleme: kademeler yeni ortalamaya göre baştan
st, S, D, X, R = ac()
p = R["pos"]["SOL"]; E0["SOL"] = p["entry"]
git(st, S, D, X, .0202)
from bot import run as RUN
S["desk_cmd"] = [{"id": "e1", "ts": H.CLOCK["t"] * 1000, "desk": "deneme", "act": "add", "sym": "SOL"}]
RUN.desk_commands(st, S)
H.run(st, S, D, sec=6)
n1, e1 = X.pos["SOL"]["n"], p["entry"]
chk(p.get("lad") in (None, 0) and e1 > E0["SOL"], f"ekleme sonrası baştan {p.get('lad')}")
git(st, S, D, X, .0202, e=e1)
chk(abs(X.pos["SOL"]["n"] / n1 - .75) < .01, "yeni ortalamadan ilk kademe")

# kullanıcı OKX'te bir kısmı kendisi kapatırsa o kısım satılmış sayılır
st, S, D, X, R = ac()
p = R["pos"]["SOL"]; E0["SOL"] = p["entry"]; q = X.pos["SOL"]; n0 = q["n"]
q.update(n=round(n0 * .5, 2), m=q["m"] * .5)
H.run(st, S, D, sec=12)
git(st, S, D, X, .0352)
chk(getattr(X, "red", 0) == 0 and p["lad"] == 2, "yarısı elle kapatılmış: %40'a kadar yeni satış yok")
git(st, S, D, X, .0502)
chk(X.red == 1 and abs(X.pos["SOL"]["n"] / n0 - .35) < .02, "üçüncü kademe toplamı tamamlar")

# OKX'te elle ekleme: ortalama değişince eski zirve kullanılmaz, pozisyon kapanmaz
st, S, D, X, R = ac()
p = R["pos"]["SOL"]; E0["SOL"] = e = p["entry"]
git(st, S, D, X, .030); git(st, S, D, X, .0265)
q = X.pos["SOL"]; n0, px = q["n"], X.px["SOL"]
q.update(n=n0 * 3, avg=(q["avg"] + 2 * px) / 3, m=q["m"] * 3)
H.run(st, S, D, sec=30)
chk("SOL" in R["pos"] and not p.get("closing") and not p.get("lad") and X.pos["SOL"]["n"] == n0 * 3, f"elle ekleme: pozisyon sürer, kademe baştan {p.get('closing')} {p.get('lad')}")
# kullanıcının OKX'te sıkılaştırdığı stop gevşetilmez
st, S, D, X, R = ac()
p = R["pos"]["SOL"]; E0["SOL"] = e = p["entry"]
git(st, S, D, X, .034)
X.algo["SOL"]["sl"] = e * 1.03
git(st, S, D, X, .036)
chk(X.red == 2 and abs(X.algo["SOL"]["sl"] / (e * 1.03) - 1) < 1e-9, f"kademe satışında sıkı stop korunur {X.algo}")
H.run(st, S, D, sec=30)
chk(abs(X.algo["SOL"]["sl"] / (e * 1.03) - 1) < 1e-9 and abs(p["stop"] / (e * 1.03) - 1) < 1e-9, f"sıkı stop kayda alınır {X.algo} {p['stop']}")
git(st, S, D, X, .049)
chk(X.algo["SOL"]["sl"] > e * 1.03, "iz süren stop onu geçince yine ilerler")

# Al-kaç kapalıyken de çalışır; masa kapatılınca kalan kendi stopuyla biter (1.259.0)
st, S, D, X, R = ac(ak=False)
p = R["pos"]["SOL"]; E0["SOL"] = p["entry"]
git(st, S, D, X, .0202)
git(st, S, D, X, .036)
chk(X.red == 2 and p["stop"] > p["entry"], "Al-kaç kapalı: kademe ve stop")
S["deneme"]["on"] = False
H.run(st, S, D, sec=30)
chk("SOL" in X.pos, "kapatınca kalan pozisyon durur")
X.tick("SOL", X.algo["SOL"]["sl"] * .9999)
H.run(st, S, D, sec=90)
chk(not X.pos and abs(X.f + X.t - 60 - R["trades"][-1].get("all", 0)) < .05, f"kapatınca bütün para döner {X.f} {X.t}")

# çok yüksek kaldıraç: kademeler ücretin altında kalmaz, sıra bozulmaz
for lv in (10, 20, 50, 100, 125):
    m = T.lad_moves(lv)
    chk(m == sorted(m) and m[0] >= .003 and T.LAD_FEE < m[0], f"{lv}x kademeler {m}")
    chk(all(T.lad_stop({"lev": lv, "pk": m[0], "lad": k, "entry": 100.0, "side": 1}) is None for k in (0, 1)), "2. kademeden önce stop oynamaz")
    for k in (2, 3):
        for pk in (m[1], m[2], m[2] * 2, .2):
            s = T.lad_stop({"lev": lv, "pk": pk, "lad": k, "entry": 100.0, "side": 1})
            chk(s is not None and 100 < s < 100 * (1 + pk), f"{lv}x stop girişle fiyat arasında {pk} {s}")

# 1.224.0 · 20x üstü: stop tasfiyenin önünde, gerçek girişe göre; coin sınırı geçilmez
H.LEVER.update(SOL=100, DOGE=50, BTC=100, ZEC=75)
for lv, mm in ((30, .0065), (50, .0065), (70, .004), (100, .004)):
    for sd in (1, -1):
        st, S, D, X, R = ac(lev=lv, sd=sd)
        p = R["pos"].get("SOL")
        chk(p and p["lev"] == lv and X.lev["SOL"] == lv, f"{lv}x açıldı {R['log'][-2:]}")
        if not p:
            continue
        E0["SOL"] = e = p["entry"]
        sl = T.lad_sl(lv, .022)
        chk(abs(X.algo["SOL"]["sl"] / (e * (1 - sd * sl)) - 1) < 2e-5 and sl < 1 / lv - mm - .0009, f"{lv}x stop tasfiyeden önce {X.algo} {sl}")
        chk(R["eq"] - p["margin"] > 0 and p["margin"] * lv * .0005 < R["eq"] / 5, "ücret payı kalır")
        n0 = abs(X.pos["SOL"]["n"])
        m = T.lad_moves(lv)
        git(st, S, D, X, m[0] + .0001, sd); git(st, S, D, X, m[2] + .0002, sd)
        chk(abs(abs(X.pos["SOL"]["n"]) / n0 - .35) < .02 and sd * (X.algo["SOL"]["sl"] - e) > 0, f"{lv}x üç kademe {X.pos['SOL']['n'] / n0} {X.algo}")
        git(st, S, D, X, -.001, sd, sec=50)
        chk("SOL" not in R["pos"] and R["realized"] > 0, f"{lv}x dönüşte kârla biter {R['realized']}")
        st, S, D, X, R = ac(lev=lv, sd=sd)
        E0["SOL"] = R["pos"]["SOL"]["entry"]
        git(st, S, D, X, -sl - .0001, sd, sec=50)
        chk("SOL" not in R["pos"] and R["eq"] > 38, f"{lv}x stop: kasanın küçük kısmı gider {R['eq']}")
st, S, D, X, R = ac(lev=100, coin="DOGE")
chk(R["pos"]["DOGE"]["lev"] == 50, "DOGE 100x seçilse de 50x açılır")
st, S, D, X, R = ac(lev=100, ak=False)
chk(R["pos"].get("SOL") and abs(1 - R["pos"]["SOL"]["stop"] / R["pos"]["SOL"]["entry"]) <= T.lad_sl(100, .022) + 1e-6, "Al-kaç kapalı 100x: stop yine dar")
# giriş sinyal fiyatından kötü dolarsa stop girişten sayılır (sinyalden sayılsa tasfiyenin gerisinde kalırdı)
st, S, D = H.fresh(fund=60.0, lev=100, stop_pct=100); S["alkac"] = {"on": True, "maker": False}; T.AK = True
H.run(st, S, D, sec=40); H.nextbar()
b = H.bar(SOL=(1, 8)); H.B["x"].tick("SOL", H.B["x"].px["SOL"] * 1.003)
H.run(st, S, D, sec=6, bar=b)
p = T._W["R"]["pos"]["SOL"]
chk(abs(H.B["x"].algo["SOL"]["sl"] / (p["entry"] * (1 - T.lad_sl(100, .022))) - 1) < 2e-5, f"kaymalı giriş {p['entry']} {H.B['x'].algo}")
# masa çalışırken kaldıraç değişir: açık işlem kendi kaldıracıyla sürer, yenisi yeniyle açılır
st, S, D, X, R = ac(lev=20)
a0, n0 = dict(X.algo["SOL"]), X.pos["SOL"]["n"]
S["deneme"]["lev"] = 100
H.run(st, S, D, sec=70)
chk(X.pos["SOL"]["n"] == n0 and X.algo["SOL"]["sl"] == a0["sl"] and R["pos"]["SOL"]["lev"] == 20 and X.lev["SOL"] == 20, "açık 20x işleme dokunulmaz")
H.nextbar(); H.run(st, S, D, sec=10, bar=H.bar(BTC=(1, 8)))
R = T._W["R"]
chk(R["pos"].get("BTC", {}).get("lev") == 100 and "SOL" in R["pos"], f"yeni işlem 100x {R['log'][-2:]}")
chk(T.cfg_of({"deneme": {"on": True, "budget": 50, "lev": 120, "brk": True}})["lev"] == 100, "120 yazılsa da en çok 100x")
for lv in T.LEVS:
    chk(T.lad_sl(lv, .022) == .022 or lv > 20, f"{lv}x kural stopu aynı")

# otomatik kaldıraç: sakin coin yüksek, oynak coin düşük; aynı anda farklı kaldıraçlar; kapatınca seçilen kaldıraç
A = {"lev": 20, "lev_auto": True, "ak": True, "ak_sl": .022}
prev = 101
for at in (.0002, .0008, .0015, .002, .003, .004, .006, .02):
    v = T.lev_for(A, at, 100)
    chk(v in T.LEVS and 10 <= v <= prev and (v == 10 or T.lad_sl(v, .022) >= min(.022, T.LEV_K * at)), f"oynaklık {at}: {v}x")
    prev = v
chk(T.lev_for(A, .0002, 100) == 100 and T.lev_for(A, .02, 100) <= 20, "uçlar")
chk(T.lev_for(A, .0002, 50) == 50 and T.lev_for(A, .0002, 75) == 70 and T.lev_for(A, 0, 100) == 10 and T.lev_for(A, .0002, 5) == 5, "coin sınırı, oynaklık yoksa 10x")
chk(T.lev_for({**A, "lev_auto": False, "lev": 40}, .0002, 100) == 40, "kapalıyken seçilen kaldıraç")
chk(T.cfg_of({"deneme": {"on": True, "budget": 50, "brk": True}})["lev_auto"] is True and T.cfg_of({"deneme": {"lev_auto": False}})["lev_auto"] is False, "varsayılan otomatik, kapatılabilir")
st, S, D = H.fresh(fund=60.0, lev=20, stop_pct=100); S["alkac"] = {"on": True, "maker": False}; T.AK = True; S["deneme"]["lev_auto"] = False
H.run(st, S, D, sec=40); H.nextbar(); H.run(st, S, D, sec=10, bar=H.bar(XRP=(1, 8)))
S["deneme"]["lev_auto"] = True
H.nextbar(); b = H.bar(SOL=(1, 9), BTC=(1, 8), DOGE=(1, 7))
b[1]["SOL"]["atr"] = b[1]["SOL"]["c"] * .0004; b[1]["BTC"]["atr"] = b[1]["BTC"]["c"] * .0035; b[1]["DOGE"]["atr"] = b[1]["DOGE"]["c"] * .0004
H.run(st, S, D, sec=10, bar=b)
R, X = T._W["R"], H.B["x"]
L4 = {c: p["lev"] for c, p in R["pos"].items()}
chk(L4 == {"XRP": 20, "SOL": 100, "BTC": 40, "DOGE": 50} and L4 == {c: int(v) for c, v in X.lev.items() if c in L4}, f"aynı anda farklı kaldıraçlar {L4}")
S["deneme"]["lev_auto"] = False
H.run(st, S, D, sec=70)
chk({c: p["lev"] for c, p in T._W["R"]["pos"].items()} == L4 and len(X.pos) == 4, "otomatik kapanınca açık işlemler sürer")
S["desk_cmd"] = [{"id": "e9", "ts": H.CLOCK["t"] * 1000, "desk": "deneme", "act": "add", "sym": "SOL"}]
n0 = X.pos["SOL"]["n"]; RUN.desk_commands(st, S); H.run(st, S, D, sec=6)
chk(X.pos["SOL"]["n"] > n0 and T._W["R"]["pos"]["SOL"]["lev"] == 100 and abs(X.algo["SOL"]["sl"] / (T._W["R"]["pos"]["SOL"]["entry"] * (1 - T.lad_sl(100, .022))) - 1) < 1e-4, f"100x'e elle ekleme: aynı kaldıraç, dar stop {X.algo['SOL']}")

# kaldıraç 1x'e inince bütçe yetmese de açık işlem kapanmaz, yalnız yeni giriş durur
st, S, D, X, R = ac(lev=20, budget=20.0)
S["deneme"]["lev"] = 1
H.run(st, S, D, sec=70)
chk("SOL" in X.pos and "SOL" in R["pos"], "bütçe az: açık işlem sürer")
H.nextbar(); H.run(st, S, D, sec=10, bar=H.bar(BTC=(1, 8)))
chk("BTC" not in X.pos, "bütçe az: yeni işlem yok")
# borsa bir coinin kaldıracını reddederse sıradaki coin yine açılır
st, S, D, X, R = ac(coin="XRP")
eski = G._Desk.lever
def red(self, c, side, lev):
    if c == "SOL":
        raise RuntimeError("59102: Leverage exceeds the maximum limit")
    return eski(self, c, side, lev)
G._Desk.lever = red
H.nextbar(); H.run(st, S, D, sec=10, bar=H.bar(SOL=(1, 9), DOGE=(1, 8)))
G._Desk.lever = eski
chk("SOL" not in X.pos and "DOGE" in X.pos, f"ret yalnız o coini geçer {R['log'][-3:]}")
# kullanıcı OKX'te kaldıracı yükseltirse stop tasfiyenin önüne çekilir
st, S, D, X, R = ac(lev=20)
X.pos["SOL"]["lev"] = 100
H.run(st, S, D, sec=40)
p = R["pos"]["SOL"]
chk(p["lev"] == 100 and abs(X.algo["SOL"]["sl"] / (p["entry"] * (1 - T.lad_sl(100, .022))) - 1) < 1e-4, f"borsada 100x yapıldı {p['lev']} {X.algo}")

# borsa bir kez yanlış düşük kaldıraç gösterirse stop gevşemez; iki kez aynıysa kabul edilir
st, S, D, X, R = ac(lev=100)
p = R["pos"]["SOL"]; sl0 = X.algo["SOL"]["sl"]
X.pos["SOL"]["lev"] = 20
for _ in range(40):
    H.run(st, S, D, sec=2)
    if p.get("lev_lo") == 20:
        break
chk(p["lev"] == 100 and p.get("lev_lo") == 20 and X.algo["SOL"]["sl"] == sl0, "tek düşük okuma beklenir")
X.pos["SOL"]["lev"] = 100
H.run(st, S, D, sec=30)
chk(p["lev"] == 100 and "lev_lo" not in p and X.algo["SOL"]["sl"] == sl0, "doğru okuma gelince iz kalmaz")
X.pos["SOL"]["lev"] = 20
H.run(st, S, D, sec=60)
chk(p["lev"] == 20 and X.algo["SOL"].get("sl") and "SOL" in X.pos, f"kalıcı düşüş kabul edilir, stop durur {p['lev']} {X.algo}")

# ekran ile bot aynı kademeleri kullanır
import re
ts = open(os.path.join(os.path.dirname(__file__), "..", "src", "deneme.ts"), encoding="utf-8").read()
m = re.search(r"DN_LAD: [^=]*= (\[\[.*?\]\]), DN_LADLEV = (\d+);", ts)
L = json.loads(re.sub(r"(?<![\d])\.(\d)", r"0.\1", m.group(1)))
chk(int(m.group(2)) == T.LAD_LEV and all(abs(a[0] / 100 - b[0]) < 1e-9 and abs(a[1] / 100 - b[1]) < 1e-9 and abs(a[2] / 100 - c) < 1e-9 for a, b, c in zip(L, T.LAD, T.LAD_MIN)), f"ekran = bot {L}")
chk("DN_LV = " + str(list(T.LEVS)) in ts and "lev <= DN_HI ? base : Math.min(base, .7 * (1 / lev - (lev <= 50 ? .0065 : .004) - .001))" in ts and "DN_HI = 20" in ts and T.HI == 20, "kaldıraç listesi ve dar stop ekranla aynı")

# rastgele yol: para kaydı borsayla aynı kalır, hiçbir pozisyon stopsuz kalmaz
random.seed(11)
st, S, D = H.fresh(fund=80.0, lev=20, stop_pct=100, budget=80.0)
S["alkac"] = {"on": True, "maker": False}; T.AK = True
X, stops = H.B["x"], 0
H.run(st, S, D, sec=40)
for i in range(700):
    b = None
    if i % 12 == 0:
        H.nextbar()
        b = H.bar(**{c: (random.choice((1, -1)), random.uniform(6, 20)) for c in random.sample(list(H.PX0), 3)})
    for c in H.PX0:
        X.tick(c, X.px[c] * (1 + random.gauss(0, .003)))
    if random.random() < .04:
        X.fail[O] = random.choice(("lost", "drop"))
    H.run(st, S, D, sec=4, bar=b)
    X.fail.clear()
    stops += sum(1 for c in X.pos if not (X.algo.get(c) or {}).get("sl"))
R = T._W["R"]
S["deneme"]["on"] = False
H.run(st, S, D, sec=30)
for c in list(X.pos):
    X.tick(c, X.algo[c]["sl"] * (.9999 if X.pos[c]["n"] > 0 else 1.0001))
H.run(st, S, D, sec=200)
kd = sum(1 for t in R["trades"] if t.get("part"))
chk(kd > 15 and stops == 0, f"yol anlamlı: {kd} kademe, stopsuz an {stops}")
chk(not X.pos and abs(X.f + X.t - 80 - (sum(t["pnl"] for t in R["trades"]) + (R.get("cut") or {}).get("pnl", 0))) < .1, f"toplam tutar: borsa {X.f + X.t - 80:.3f}, satırlar {sum(t['pnl'] for t in R['trades']):.3f}")
for b in bad:
    print("KALDI:", b)
print(f"{ok} geçti" + (f", {len(bad)} KALDI" if bad else ""))
sys.stdout.flush()
os._exit(1 if bad else 0)
