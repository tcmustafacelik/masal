"""1.201.0: hisse bölünmesi / ters bölünme (OKX şirket olayları). Ağ yok. Çalıştır: python3 tools/test_bolunme.py
OKX bölünmede eski pozisyonu kapatıp yenisini açar (miktar ÷k, fiyat ×k) ve bekleyen TP/SL'yi siler.
1) Olay okuma, oran yönü, miktar eşleşmesi, mum ayarı.
2) Sinyal motoru: sıçrama zarar durdur / kâr al sayılmaz; giriş, stop, hedef, ATR aynı oranla ayarlanır.
3) Gerçek masa: stop eski fiyattan kurulmaz; yeni fiyat ve miktarla kurulur; sahte kısmi satış / ekleme yazılmaz;
   ayarlama sürerken beklenir; OKX'e sorulamazsa fiyat ve miktar aynı oranla değiştiyse yine ayarlanır."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bot.gspot as gs
from bot import bolunme as B, kaldirac as K, kaldirac_gercek as G

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


now = lambda: int(time.time() * 1000)
H = 3600_000


def olay(k_from, k_to, typ, st="COMPLETED", at=None, eid="e1"):
    at = at if at is not None else now() - 600_000
    iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at / 1000)) + ".000Z"
    return [{"dataStatus": "SUCCESS", "events": [{"caEventId": eid, "eventVersion": 1, "underlying": "SNXX",
             "actionType": typ, "caClass": "SPLIT", "ratioFrom": k_from, "ratioTo": k_to, "status": st,
             "plannedCutoverAt": iso, "instruments": [{"instId": "SNXX-USDT-SWAP", "state": "live"}]}]}]


def kur_olay(data, ok_=True):
    """Önbelleği doldurur; zorla okuma da aynı listeyi döndürür (ya da ok_=False: OKX'e ulaşılamıyor)."""
    B._C.clear()
    if ok_:
        ev = B._parse(data)
        B._C["SNXX"] = {"t": time.time(), "ok": True, "ev": ev}
        B._fetch = lambda c: B._parse(data)
    else:
        def hata(c):
            raise OSError("ağ yok")
        B._fetch = hata


B.watch = lambda *a, **k: None  # arka plan iş parçacığı açılmaz

# ---------- 1) modül ----------
e = B._parse(olay("8", "1", "REVERSE_STOCK_SPLIT"))[0]
chk(abs(e["k"] - 8) < 1e-9, f"1'e 8 ters bölünme: fiyat ×8 ({e['k']})")
e = B._parse(olay("1", "8", "REVERSE_STOCK_SPLIT"))[0]
chk(abs(e["k"] - 8) < 1e-9, "oran ters yazılsa da ters bölünmede fiyat artar")
e = B._parse(olay("1", "2", "STOCK_SPLIT"))[0]
chk(abs(e["k"] - 0.5) < 1e-9, f"2'ye 1 bölünme: fiyat ×0,5 ({e['k']})")
chk(not B._parse([{"events": [{"actionType": "CASH_DIVIDEND", "ratioFrom": "", "ratioTo": "", "plannedCutoverAt": "2026-12-03T01:00:00Z"}]}]),
    "temettü bölünme sayılmaz")
chk(B.fits(1.2, 10, 8, 0.1) and not B.fits(5, 10, 8, 0.1), "yeni miktar eski ÷ 8, adıma aşağı yuvarlanmış")
chk(B.fits(20, 10, 0.5, 1), "ileri bölünmede miktar ×2")
chk(abs(B.snap(8.07) - 8) < 1e-9 and abs(B.snap(0.668) - 2 / 3) < 1e-9, "gözlenen oran basit kesre yuvarlanır")
chk(B.double(8.1, 8.33) and not B.double(1.02, 2.0) and not B.double(8.0, 1.0), "fiyat ve miktar aynı oranla değişirse bölünme")
at = now() - 3 * H
kur_olay(olay("8", "1", "REVERSE_STOCK_SPLIT", at=at))
rows = [(at - (3 - i) * H, 101.0, 99.0, 100.0, 80.0) for i in range(3)] + [(at + i * H, 808.0, 792.0, 800.0, 10.0) for i in range(3)]
fx = B.fix_rows("SNXX", rows)
chk(abs(fx[0][3] - 800) < 1e-9 and abs(fx[0][4] - 10) < 1e-9 and fx[4] == rows[4], "ayarlanmamış eski mumlar ×8 (hacim ÷8)")
adj = [(r[0], r[1] * 8, r[2] * 8, r[3] * 8, r[4]) if r[0] < at else r for r in rows]
chk(B.fix_rows("SNXX", adj) == adj, "borsa mumları zaten ayarladıysa dokunulmaz")
chk(B.fix_rows("NVDA", rows) == rows, "olayı olmayan hisse aynı kalır")

# ---------- 2) sinyal motoru ----------
cfg = {**K.DEFAULT, **K.CORE, "sl_atr": 8.0, "tp_atr": 18.0, "lad_on": True}
K.HISSE = G.HISSE = {"SNXX"}


def motor(side=1, entry=100.0):
    L = K.new_state(cfg)
    L["lad_ver"] = K.LAD_VER
    L["positions"]["SNXX"] = {"side": side, "entry": entry, "atr": 1.0, "qty": 10.0, "margin": 333.0, "stop": entry - side * 8,
                              "tp": entry + side * 18, "ts": now() - 5 * H, "now": entry, "why": "t", "liq": 70.0}
    return L


def tur(L, x, ts=None):
    """step'teki çıkışçı döngüsünün aynısı (tek fiyat)."""
    ts = ts or now()
    for c, p in list(L["positions"].items()):
        if c in K.HISSE and K._split(L, c, p, x, ts):
            continue
        K._manage(L, c, p, x, ts, cfg)


for side, k, typ, fr, to in ((1, 8, "REVERSE_STOCK_SPLIT", "8", "1"), (-1, 8, "REVERSE_STOCK_SPLIT", "8", "1"),
                             (1, 0.5, "STOCK_SPLIT", "1", "2"), (-1, 0.5, "STOCK_SPLIT", "1", "2")):
    kur_olay(olay(fr, to, typ))
    L = motor(side)
    tur(L, 100.0 * k)
    p = L["positions"].get("SNXX")
    ad = f"{'uzun' if side > 0 else 'kısa'} ×{k:g}"
    chk(p is not None and not L.get("ev"), f"motor {ad}: pozisyon kapanmadı ({L.get('ev')})")
    if p:
        chk(abs(p["entry"] - 100 * k) < 1e-9 and abs(p["stop"] - (100 - side * 8) * k) < 1e-9
            and abs(p["tp"] - (100 + side * 18) * k) < 1e-9 and abs(p["atr"] - k) < 1e-9 and abs(p["qty"] - 10 / k) < 1e-9,
            f"motor {ad}: giriş/stop/hedef/ATR/miktar ayarlandı {p}")
        chk(p.get("ca") == ["e1"], "olay bir kez uygulanır")
        tur(L, 100.0 * k)
        chk(abs(p["entry"] - 100 * k) < 1e-9 and "SNXX" in L["positions"], "ikinci turda yeniden ayarlanmaz")
        tur(L, (100 - side * 9) * k)
        chk("SNXX" not in L["positions"], f"motor {ad}: ayarlanmış stop çalışır")

# ayarlama sürüyor, fiyat henüz değişmedi: beklenir (stop / hedef değerlendirilmez)
kur_olay(olay("8", "1", "REVERSE_STOCK_SPLIT", st="PROGRESSING", at=now() + 60_000))
L = motor(1)
tur(L, 50.0)  # eski düzeyde zarar durdurun altı: beklerken kapanmaz
chk("SNXX" in L["positions"], "ayarlama sürerken motor kapatmaz")
# olay yok (OKX olay listesi boş): gerçek fiyat hareketi olağan yönetilir
kur_olay([{"events": []}])
L = motor(1)
tur(L, 50.0)
chk("SNXX" not in L["positions"], "olay yoksa sert düşüş zarar durdurdur")
# OKX'e sorulamıyor: 30 dk beklenir, sonra olağan yönetim
kur_olay(None, ok_=False)
L = motor(1)
t0 = now()
tur(L, 800.0, t0)
chk("SNXX" in L["positions"], "OKX'e sorulamazken sıçramada beklenir")
tur(L, 800.0, t0 + 1_900_000)
chk("SNXX" not in L["positions"], "30 dk sonra olağan yönetim (kâr al)")
# pozisyon bölünmeden sonra açıldıysa ayarlanmaz
kur_olay(olay("8", "1", "REVERSE_STOCK_SPLIT", at=now() - 6 * H))
L = motor(1)
tur(L, 101.0)
chk(abs(L["positions"]["SNXX"]["entry"] - 100) < 1e-9, "bölünmeden sonra açılan pozisyon ayarlanmaz")

# ---------- 3) gerçek masa ----------
gs.PHYS.update(v=0, n=0, busy=None, adj=0.0)
G._opening = lambda *a: None
G._orphans = lambda *a: None


class D:
    def __init__(s, n, avg, mark=None):
        s.n, s.avg, s.mark = n, avg, mark or avg
        s.cash, s.stop, s.prot, s.placed, s.closed, s.moved, s.gone = 300.0, False, [], [], [], [], False
        s.ex = s  # fon hesabı (bütçe tamam: aktarım yok)

    def specs(s):
        return {"SNXX-USDT-SWAP": {"lotSz": 0.1, "minSz": 0.1, "ctVal": 1.0, "tickSz": .01, "lever": 10}}

    def balance(s):
        return s.cash, s.cash

    def funding(s, c):
        return 0.0

    def move(s, *a, **k):
        pass

    def positions(s):
        if s.gone or not s.n:
            return {}
        return {"SNXX": {"pos": str(s.n), "avgPx": str(s.avg), "markPx": str(s.mark), "upl": "0", "margin": "333",
                         "lever": "3", "mgnMode": "isolated", "liqPx": "0"}}

    def has_stop(s, c, side=None):
        return s.stop

    def has_algo(s, c):
        return s.stop

    def place_stop(s, c, side, st):
        s.placed.append(st)
        s.stop = True

    def protect(s, c, side, st, tp):
        s.prot.append((round(st, 6), round(tp, 6)))
        s.stop = True

    def move_stop(s, c, st, side=None):
        s.moved.append(st)
        return True

    def close(s, c, side):
        s.closed.append(c)

    def last_closed(s, c):
        return None


CF = {"real": True, "_held": ["SNXX"], "coins": ["SNXX"], "real_budget": 300, "max_loss": 200, "daily_loss_pct": 50,
      "_harvest": False, "auto": True, "_stops": {}}


def masa(side=1, n=10.0, entry=100.0, mark=105.0):
    R = G._new({})
    p = G.R_pos(side, entry, n, 1.0, 3, entry - side * 8, entry + side * 18, "t", ts=now() - 5 * H)
    p["now"], p["upl"] = mark, side * (mark - entry) * n  # bölünmeden önceki açık sonuç (bakiyenin içinde)
    R["pos"]["SNXX"] = p
    R.update(eq=300.0, avail=300.0, sync=1, funded=300.0 - p["upl"], day=G._day(), day_eq=300.0, day_pl=p["upl"], realized=0.0, pl_prev=p["upl"],
             trades=[{"ts": 1, "pnl": 0, "sym": "X"}])
    return R


# ters bölünme 1'e 8, uzun: 10 sözleşme → 1,2; OKX işaret fiyatı 105 → 840; TP/SL silindi
kur_olay(olay("8", "1", "REVERSE_STOCK_SPLIT"))
R, d = masa(1), D(1.2, 840.0)
G._sync(d, R, {**CF, "_stops": {"SNXX": 92.0}})
p = R["pos"].get("SNXX")
chk(p is not None and not d.closed, f"masa ters bölünmede pozisyonu kapatmaz ({d.closed})")
chk(d.prot == [(736.0, 944.0)] and not d.placed, f"stop ve hedef yeni fiyatla kuruldu, eskisiyle değil: {d.prot} {d.placed}")
chk(p and abs(p["contracts"] - 1.2) < 1e-9 and abs(p["entry"] - 840) < 1e-9 and abs(p["qty"] - 1.2) < 1e-9, f"miktar ve giriş borsadan: {p}")
chk(abs(R["realized"] - 50.0) < 1e-6, f"eski pozisyonun sonucu (105'te kapandı) bir kez yazıldı: {R['realized']}")
chk(not any("küçüldü" in str(t.get("reason")) or "kısmi" in str(t.get("reason")) for t in R["trades"]), "sahte kısmi satış yazılmadı")
chk(p and p.get("booked") == 0.0 and p.get("ca") == ["e1"], "yeni pozisyonun kademe kaydı sıfır, olay işaretli")
G._sync(d, R, {**CF, "_stops": {"SNXX": 92.0}})
chk(len(d.prot) == 1 and abs(R["realized"] - 50.0) < 1e-6, "ikinci eşitlemede yeniden ayarlanmaz")
# eski düzeyde gelen iz süren stop taşıması uygulanmaz; yeni düzeyde olanı uygulanır
G._trail(d, R, ["trail", "SNXX", 99.0])
chk(not d.moved, "eski fiyat düzeyindeki taşıma uygulanmaz")
G._trail(d, R, ["trail", "SNXX", 790.0])
chk(d.moved == [790.0], "yeni düzeydeki taşıma uygulanır")
# motorun stopu henüz eski düzeyde ve borsada stop yok: masanın ayarlanmış stopu kurulur
d.stop, p["stop_chk"] = False, 0
G._sync(d, R, {**CF, "_stops": {"SNXX": 92.0}})
chk(d.placed and abs(d.placed[-1] - p["stop"]) < 1e-9 and not d.closed, f"stop kontrolü eski düzeyi kullanmaz: {d.placed}")

# ileri bölünme 2'ye 1, kısa: 10 → 20 sözleşme, 105 → 52,5
kur_olay(olay("1", "2", "STOCK_SPLIT"))
R, d = masa(-1), D(20.0, 52.5)
G._sync(d, R, CF)
p = R["pos"].get("SNXX")
chk(p and not d.closed and d.prot == [(54.0, 41.0)], f"kısa ileri bölünme: stop 108→54, hedef 82→41 ({d.prot})")
chk(p and abs(p["contracts"] - 20) < 1e-9 and not any("EKLE" in str(x) for x in R["log"]), "ekleme sanılmadı")
chk(abs(R["realized"] + 50.0) < 1e-6, f"kısa pozisyonun eski sonucu -50: {R['realized']}")

# ayarlama sürüyor: borsa henüz eski miktarı gösteriyor ve TP/SL silinmiş: eski fiyattan stop kurulmaz
kur_olay(olay("8", "1", "REVERSE_STOCK_SPLIT", st="PROGRESSING", at=now() - 60_000))
R, d = masa(1), D(10.0, 100.0, 105.0)
G._sync(d, R, CF)
chk(not d.placed and not d.prot and not d.closed, f"ayarlama sürerken stop kurulmaz: {d.placed} {d.prot}")
d.gone = True
G._sync(d, R, CF)
chk("SNXX" in R["pos"] and len(R["trades"]) == 1, "ayarlama sırasında liste boş gelirse kapanış yazılmaz")
d.gone, d.n, d.avg, d.mark = False, 1.2, 840.0, 840.0
G._sync(d, R, CF)
chk(d.prot == [(736.0, 944.0)], f"ayarlama bitince yeni fiyatla kuruldu: {d.prot}")

# 1.202.0: ayarlama bitti ama miktar beklenen 20 değil (ör. arada kısmi tasfiye): beklenmez, eldeki miktar korunur
for st_ in ("COMPLETED", "PROGRESSING"):
    for n_ in (13.0, 10.0, 26.0):
        kur_olay(olay("1", "2", "STOCK_SPLIT", st=st_, at=now() - H))
        R, d = masa(1), D(n_, 52.5)
        G._sync(d, R, {**CF, "_stops": {"SNXX": 92.0}})
        p = R["pos"].get("SNXX")
        chk(p and not d.closed and d.prot == [(46.0, 59.0)] and p["contracts"] == n_, f"miktar tutmasa da koruma yeni fiyatla kurulur {st_} {n_}: {d.prot} {d.placed} {d.closed}")
        G._sync(d, R, {**CF, "_stops": {"SNXX": 92.0}})
        chk(len(d.prot) == 1 and not d.closed, "ikinci eşitlemede yeniden ayarlanmaz")
# giriş fiyatı değişmeden küçülme (bölünmeden hemen önce elle satış): ayarlama sayılmaz, beklenir
kur_olay(olay("1", "2", "STOCK_SPLIT", st="PROGRESSING", at=now() - 60_000))
R, d = masa(1), D(6.0, 100.0, 105.0)
G._sync(d, R, CF)
chk(not R["pos"]["SNXX"].get("ca") and not d.prot and not d.placed, "eski düzeydeki pozisyon bölünmüş sayılmaz")
chk(B.level(0.8, 0.8) and not B.level(0.93, 0.8) and not B.level(1.0, 0.8) and B.level(8.2, 8) and not B.level(1.3, 8), "yeni fiyat düzeyi sürüklenmeden ayrılır")
# olay "sürüyor"da takılı kaldı ya da tamamlandı ama pozisyon eski düzeyde duruyor: süresiz stopsuz kalmaz
for st_, h_ in (("PROGRESSING", 7), ("COMPLETED", 1)):
    kur_olay(olay("1", "2", "STOCK_SPLIT", st=st_, at=now() - h_ * H + 1000 * (h_ == 7)))
    R, d = masa(1), D(10.0, 100.0, 105.0)
    R["pos"]["SNXX"]["ts"] = now() - 20 * H
    G._sync(d, R, {**CF, "_stops": {"SNXX": 92.0}})
    chk(d.placed == [92.0] and not d.closed, f"{st_} {h_} sa: stop yeniden kurulur {d.placed}")

def sahne(k, giris, son, n, avg, mark, stop, st="COMPLETED", yas=1, side=1, motor_stop=None):
    """giris/son/stop: bölünmeden önceki masa; n/avg/mark: borsadaki şimdiki hâl."""
    a_, b_ = (1, 2) if k == .5 else (4, 5) if k == .8 else (2, 3) if k < 1 else (5, 4)
    kur_olay(olay(str(a_), str(b_), "STOCK_SPLIT" if k < 1 else "REVERSE_STOCK_SPLIT", st=st, at=now() - int(yas * H)))
    e_ = B._C["SNXX"]["ev"][0]["k"]
    assert abs(e_ - k) < 1e-6, (e_, k)
    R, d = masa(side, entry=giris, mark=son), D(n, avg, mark)
    R["pos"]["SNXX"].update(ts=now() - 20 * H, stop=stop, tp=son * (1 + side * .5))
    G._sync(d, R, {**CF, "_stops": {"SNXX": motor_stop or stop}})
    return R, d, R["pos"]["SNXX"]


# denetimde bulunanlar: bölünmeden ÖNCE elle ekleme / yarı satış bölünme sanılmaz (stop eski yerinde, sahte sonuç yok)
for k_, avg_, son_, n_ in ((.8, 103.0, 120.0, 11.0), (.5, 103.0, 160.0, 11.0), (.5, 100.0, 105.0, 5.0)):
    R, d, p = sahne(k_, 100.0, son_, n_, avg_, son_, son_ - 20, st="PRE_PAUSE", yas=-.5)
    chk(not p.get("ca") and p["stop"] == son_ - 20 and not d.closed and not d.prot and R["realized"] == 0, f"bölünmeden önceki elle işlem {k_} {n_}")
R, d, p = sahne(1.25, 100.0, 105.0, 8.0, 100.0, 105.0, 92.0, st="PRE_PAUSE", yas=-.5)
chk(not p.get("ca") and p["stop"] == 92.0 and not d.closed, "miktar rastlantıyla tutsa da fiyat değişmeden ayarlanmaz")
# yeni giriş eski girişe eşit çıktı, miktar farklı: sağlam pozisyon kapanmaz, koruma yeni fiyatla
for ms in (92.0, 46.0):
    R, d, p = sahne(.5, 50.0, 100.0, 13.0, 50.0, 50.0, 92.0, motor_stop=ms)
    chk(p.get("ca") and not d.closed and d.prot and d.prot[0][0] == 46.0, f"giriş aynı kalsa da ayarlanır {d.prot} {d.closed}")
# 5:4 ve kısa: motorun eski stopu kabul edilmez, koruma bir kez kurulamasa da pozisyon kapanmaz
for side_, st0, mst in ((1, 92.0, 92.0), (-1, 108.0, 108.0)):
    R, d, p = sahne(.8, 100.0, 100.0, 12.5, 80.0, 80.0, st0, side=side_)
    chk(abs(p["stop"] - st0 * .8) < 1e-9 and not d.closed, f"5:4 {side_}")
    d.stop, p["stop_chk"] = False, 0
    G._sync(d, R, {**CF, "_stops": {"SNXX": mst}})
    chk(not d.closed and abs(p["stop"] - st0 * .8) < 1e-9 and d.placed and abs(d.placed[-1] - st0 * .8) < 1e-9, f"5:4 motorun eski stopu kullanılmaz {d.placed} {d.closed}")
# 10 dk sonra gelen büyük ama gerçek stop taşıması reddedilmez
G._trail(d, R, ["trail", "SNXX", 96.0])
chk(not d.moved, "hemen sonra gelen eski düzey taşınmaz")
R, d, p = sahne(.8, 100.0, 100.0, 12.5, 80.0, 80.0, 92.0)
p["ca_t"] -= 700
G._trail(d, R, ["trail", "SNXX", 84.0])
chk(d.moved == [84.0], "sonraki gerçek taşıma uygulanır")
# fiyat pozisyondan önce geçti (olay penceresi dışında): kapatılmaz, pozisyon gelince ayarlanır
for st_, yas_ in (("PROGRESSING", 7), ("SCHEDULED", -.08)):
    R, d, p = sahne(.8, 100.0, 105.0, 10.0, 100.0, 84.0, 92.0, st=st_, yas=yas_)
    chk(not d.closed and not d.placed and not p.get("ca"), f"fiyat önce geçince beklenir {st_} {d.closed} {d.placed}")
    d.n, d.avg = 12.5, 84.0
    G._sync(d, R, {**CF, "_stops": {"SNXX": 92.0}})
    chk(p.get("ca") and not d.closed and abs(p["stop"] - 73.6) < 1e-9, "pozisyon gelince ayarlanır")
# olay listesi okunmamış, miktar değişmemiş: yine sorulur
R, d = masa(1), D(10.0, 84.0)
R["pos"]["SNXX"]["ts"] = now() - 20 * H
kur_olay(olay("4", "5", "STOCK_SPLIT", at=now() - H))
B._C.clear()
G._sync(d, R, {**CF, "_stops": {"SNXX": 92.0}})
chk(R["pos"]["SNXX"].get("ca") and not d.closed, f"yeni açılan bot olayı sorar {d.closed}")
# bot kapalıyken 5:4 + %12 yükseliş: miktar tam, giriş yeni düzeyde
R, d, p = sahne(.8, 100.0, 105.0, 12.5, 84.0, 94.0, 92.0, yas=8)
chk(p.get("ca") and not d.closed and abs(p["stop"] - 73.6) < 1e-9, f"kapalıyken geçen bölünme tanınır {d.closed}")

# beklerken fiyat sürüklenir, sonra 5:4 bölünür
kur_olay(olay("4", "5", "STOCK_SPLIT", st="PROGRESSING", at=now() - 60_000))
R, d = masa(1), D(10.0, 100.0, 105.0)
R["pos"]["SNXX"]["ts"] = now() - 20 * H
for m_ in (110.0, 115.0, 120.0):
    d.mark = m_
    G._sync(d, R, CF)
d.n, d.avg, d.mark = 11.0, 96.0, 96.0
G._sync(d, R, CF)
chk(R["pos"]["SNXX"].get("ca") and not d.closed and abs(R["pos"]["SNXX"]["stop"] - 73.6) < 1e-9, f"sürüklenmeden sonra 5:4 tanınır {d.prot}")
# motor: 5:4 ve sürüklenmiş 3:2
for fr_, to_, k_, xs in (("4", "5", .8, (100, 80)), ("2", "3", 2 / 3, (100, 104, 70)), ("4", "5", .8, (103, 82))):
    kur_olay(olay(fr_, to_, "STOCK_SPLIT", st="PROGRESSING", at=now() - 60_000))
    L = motor(1)
    for x_ in xs:
        tur(L, float(x_))
    p = L["positions"].get("SNXX")
    chk(p and p.get("ca") and abs(p["entry"] - 100 * k_) < 1e-9 and 92 * k_ - 1e-9 <= p["stop"] < p["now"], f"motor küçük oran {k_:.2f}: {p}")
kur_olay(olay("4", "5", "STOCK_SPLIT", at=now() - 10 * H))  # bot bölünme sırasında kapalıydı
L = motor(1)
L["positions"]["SNXX"]["ts"] = now() - 20 * H
tur(L, 80.0)
chk("SNXX" in L["positions"] and abs(L["positions"]["SNXX"]["stop"] - 73.6) < 1e-9, "motor kapalıyken geçen 5:4 tanınır")
kur_olay(olay("4", "5", "STOCK_SPLIT", st="PRE_PAUSE", at=now() + 40 * H))
chk(not B.waiting(B.cached("SNXX")[0]), "günler önceki olay için beklenmez")

# OKX'e sorulamıyor: fiyat ve miktar aynı oranla (×8) değiştiyse yine bölünme sayılır
kur_olay(None, ok_=False)
R, d = masa(1), D(1.2, 840.0)
G._sync(d, R, CF)
chk(d.prot == [(736.0, 944.0)] and not d.closed, f"OKX'e sorulamazken çift işaretle ayarlandı: {d.prot}")

# bölünme yok: hissede gerçek kısmi tasfiye eskisi gibi
kur_olay([{"events": []}])
R, d = masa(1), D(5.0, 100.0, 101.0)
G._sync(d, R, CF)
chk(R["pos"]["SNXX"]["contracts"] == 5.0 and any("küçüldü" in str(t.get("reason")) for t in R["trades"]),
    "bölünme olmayan küçülme eskisi gibi yazılır")
# kripto pozisyon bölünme kontrolüne girmez
G.HISSE = set()
kur_olay(olay("8", "1", "REVERSE_STOCK_SPLIT"))
R, d = masa(1), D(1.2, 840.0)
G._sync(d, R, CF)
chk(not R["pos"]["SNXX"].get("ca"), "hisse listesinde olmayan coin ayarlanmaz")

print("EKSİK", bad) if bad else None
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
