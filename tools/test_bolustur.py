"""1.261.0 · Bekleyen yatırma: parası başka yere gitmişse otomatik bölüştürme ikinci iş açmaz, "para OKX TR'de kaldı" demez.
Senaryo: masalar kapalıyken gelen yatırma kayıtta bekler, para elle gönderilir, sonra masa açılır: aynı para için iş açılmamalı.
Tutarlar uydurmadır.
Çalıştır: python3 tools/test_bolustur.py   (ağ yok: borsa sahte, saat sanal)"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import transfer as T

ok, bad = [], []
R = 50.0
T0 = 1_800_000_000.0
CFG = {"auto_split": "split", "meme_on": False, "meme_pct": 10, "daily_max": 10000}
C = {"g": type("E", (), {"ok": True})()}
SENT = []


def chk(c, n):
    (ok if c else bad).append(n)
    if not c:
        print("  ✗", n)


class N:
    def add(self, *a, **k):
        SENT.append(a)


T._rate = lambda: R
T._note.__globals__["print"] = lambda *a, **k: None


class Hesap:
    """OKX TR'deki boş para (TL) + bölüştürme kaydı. `tur` bir tur attırır; iş açılırsa para varsa gönderilir."""
    def __init__(self, acik=False, free=0.0):
        self.t, self.free, self.acik, self.cfg = T0, free, acik, dict(CFG)
        self.X = {"jobs": [], "log": [], "usdtry": R, "seen": []}
        self.st = {"money": {}, "xfer": self.X}
        self.n = 0
        self.oku()
        self.tur()

    def oku(self, v=None):
        self.X["free_all_tl"], self.X["free_at"] = (self.free if v is None else v), self.t

    def yatir(self, tl, gorunur=True):
        self.n += 1
        self.free += tl if gorunur else 0
        self.st["money"]["deps"] = [{"key": f"bill:{self.n}", "ccy": "TRY", "amt": tl, "ts": int(self.t * 1000), "ext": False}]

    def tur(self, sn=5, oku=True):
        self.t += sn
        if oku:
            self.oku()
        T._split_step(self.X, self.st, self.cfg, C, N(), self.t, False, {"gspot": {"on": self.acik}, "lev": {"on": False}})

    def bekle(self, sn, adim=30):
        for _ in range(int(sn // adim)):
            self.tur(adim)

    def elle(self, tutar=None, d="tr2g"):
        """Kullanıcının elle gönderimi; tutar yoksa "Hepsi"."""
        a = (self.free - 1) / (R * 1.006) if tutar is None else tutar
        self.X["jobs"].append({"id": f"e{len(self.X['jobs'])}", "dir": d, "amt": round(a, 2), "src": "bos", "stage": "done",
                               "ts": int(self.t * 1000), "sent_ts": int(self.t * 1000), **({"pct": 100, "hep": int(self.t * 1000)} if tutar is None else {})})
        self.free = max(0.0, self.free - a * R * 1.006)

    @property
    def isler(self):
        return [j for j in self.X["jobs"] if j.get("src") == "split"]

    @property
    def log(self):
        return " | ".join(x[1] for x in self.X["log"])


# 1) Yatırma → masalar kapalı → elle "Hepsi" → sonra Global açılır
h = Hesap()
h.yatir(12000)
h.tur()
chk(h.X["split"]["pend"] and not h.isler, "masalar kapalıyken yatırma bekler")
h.bekle(180)
h.elle()
h.bekle(5400)
h.acik = True
h.bekle(900)
chk(not h.isler, f"elle gönderilmiş yatırma için ikinci iş açılmaz {h.isler}")
chk(not h.X["split"]["pend"] and T.GONE_HAND in h.log and "OKX TR'de kaldı" not in h.log, f"kayıt düşer, doğru yazılır: {h.log}")

# 2) Sonradan TR'ye dönen başka para, gitmiş yatırmanın yerine geçmez (Hepsi: hemen; tutarla: 1 dk)
for tutar, ara in ((None, 10), (238.0, 120)):
    h = Hesap()
    h.yatir(12000)
    h.bekle(120)
    h.elle(tutar)
    h.bekle(ara, 10)
    h.free += 15000  # Global → TR dönüşü
    h.bekle(60)
    h.acik = True
    h.bekle(1800)
    chk(not h.isler, f"dönen para bölüştürülmez (tutar {tutar}) {h.isler} {h.log}")

# 3) Elle çekilen (Masal dışı) para: 10 dk'da düşer, yarım saat sonra açılan masa iş açmaz
h = Hesap()
h.yatir(12000)
h.bekle(120)
h.free = 0
h.bekle(300)
chk(h.X["split"]["pend"], "kısa süreli eksik okuma kaydı silmez")
h.bekle(600)
chk(not h.X["split"]["pend"] and T.GONE in h.log, "10 dk süren eksik: kayıt düşer")

# 4) Kısa süreli eksik / sıfır okuma: yatırma kaybolmaz
h = Hesap()
h.yatir(12000)
h.bekle(120)
for _ in range(15):
    h.tur(30, oku=False)
    h.oku(0)
h.bekle(60)
h.acik = True
h.bekle(60)
chk(len(h.isler) == 1 and abs(h.isler[0]["amt"] - 11999 / (R * 1.006)) < 0.02, f"7 dk'lık hatalı okumadan sonra bölüştürülür {h.isler}")

# 5) Olağan yol değişmedi: masa açıkken yatırma hemen işe döner (bakiye henüz yeni okunmamış olsa da)
for kw in ({}, {"oku": False}):
    h = Hesap(acik=True)
    h.yatir(12000)
    h.tur(5, **kw)
    chk(len(h.isler) == 1 and h.X["split"]["job"] == h.isler[0]["id"], f"masa açıkken hemen iş açılır {kw}")
h = Hesap(acik=True)
del h.X["free_all_tl"], h.X["free_at"]
h.yatir(12000)
h.tur(5, oku=False)
chk(len(h.isler) == 1, "bakiye hiç okunmadıysa yeni yatırma yine eskisi gibi işe döner")

# 6) Masalar kapalıyken bekleyen, parası duran yatırma masa açılınca gider
h = Hesap()
h.yatir(12000)
h.bekle(7200)
h.acik = True
h.tur()
chk(len(h.isler) == 1, "parası duran yatırma kaybolmaz")

# 7) Bir kısmı elle gönderildi: yalnız duran kısım gider; en yeni yatırma korunur
h = Hesap()
h.yatir(12000)
h.bekle(60)
h.elle(150)
h.bekle(300)
h.acik = True
h.bekle(60)
chk(len(h.isler) == 1 and h.isler[0]["amt"] * R <= h.free and h.isler[0]["amt"] * R > h.free * 0.97, f"yalnız duran kısım {h.isler} {h.free}")
h = Hesap()
h.yatir(7000)
h.bekle(60)
h.elle()
h.bekle(60)
h.yatir(4000)
h.bekle(700)
h.acik = True
h.bekle(60)
chk(len(h.isler) == 1 and h.isler[0]["dep"]["tl"] == 4000, f"eski düşer, yeni yatırma bölüştürülür {h.isler} {h.log}")

# 8) Açılmış iş beklerken kullanıcı hepsini elle gönderirse iş kapanır, para yeri uydurulmaz
h = Hesap(acik=True)
h.yatir(12000)
h.tur()
h.elle()
h.tur()
j = h.isler[0]
chk(j["stage"] == "failed" and j["msg"].startswith("iptal edildi") and not h.X["split"]["job"] and "OKX TR'de" not in h.X["log"][0][1], f"{j} {h.X['log'][0]}")
# sonucu belirsiz (borsaya gitmiş olabilir) iş elle gönderimle kapatılmaz
h = Hesap(acik=True)
h.yatir(12000)
h.tur()
h.isler[0].update(net_ts=h.t, msg="bağlantı hatası; gönderim kontrol edilip tekrar denenecek")
h.elle()
h.tur()
chk(h.isler[0]["stage"] == "new", "belirsiz gönderim kapatılmaz")

# 9) Kullanıcı iptal etti: para yerindeyse öyle yazar, değilse iddia etmez
for free, want in ((12000, "OKX TR'de duruyor"), (0, T.GONE)):
    h = Hesap(acik=True)
    h.yatir(12000)
    h.tur()
    h.isler[0].update(stage="failed", msg="iptal edildi; para gönderilmedi")
    h.free = free
    h.tur()
    chk(want in h.X["log"][0][1], f"iptal yazısı ({free}): {h.X['log'][0][1]}")


# 10) Gönderim adımı: boş para yoksa iş 24 saat beklemez (o arada gelen başka parayı götürürdü), 10 dk sonra kapanır
class Ex:
    ok = True

    def funding(self, c, total=False):
        return 0.0

    def trading(self, c):
        return self.tl if c == "TRY" else 0.0

    def req(self, *a, **k):
        return []

    def chain(self):
        return ("", 0.0)

    def move(self, *a, **k):
        raise AssertionError("para taşınmamalı")


ex = Ex()
ex.tl = 0.0
T.cevir.sweep = lambda *a: None
X = {"jobs": [{"id": "as" + "1" * 28, "dir": "tr2g", "amt": 238.0, "src": "split", "stage": "new", "ts": int(T0 * 1000), "msg": "sırada",
               "dep": {"tl": 12000, "usdt": 0}}], "log": [], "day_sum": 0}
for dk in range(0, 9):
    T._run_jobs(X, {"tr": ex, "g": ex}, {**T.DEFAULT, **CFG}, {}, N(), T0 + dk * 60)
chk(X["jobs"][0]["stage"] == "new" and "bekleniyor" in X["jobs"][0]["msg"], f"8 dk bekler {X['jobs'][0]}")
T._run_jobs(X, {"tr": ex, "g": ex}, {**T.DEFAULT, **CFG}, {}, N(), T0 + 11 * 60)
chk(X["jobs"][0]["stage"] == "failed" and X["jobs"][0]["msg"] == f"iptal edildi: {T.GONE}", f"10 dk sonra kapanır {X['jobs'][0]}")
ex.tl = 99999.0
T._run_jobs(X, {"tr": ex, "g": ex}, {**T.DEFAULT, **CFG}, {}, N(), T0 + 12 * 60)
chk(X["jobs"][0]["stage"] == "failed", "sonradan gelen para kapanmış işi yürütmez")



class Ex2(Ex):
    """Fon/alım-satım hesabı ayrı, kilitli para var (kilit: çekime kapalı TL)."""
    def __init__(self, tl=0.0, kilit=0.0, hata=None):
        self.tl, self.kilit, self.hata, self.moves = tl, kilit, hata, []

    def funding(self, c, total=False):
        if self.hata:
            raise self.hata
        return self.kilit if c == "TRY" and total else 0.0

    def move(self, *a, **k):
        self.moves.append(a)
        raise RuntimeError("deneme: burada durur")


def is_ac(**k):
    return {"jobs": [{"id": "as" + "2" * 28, "dir": "tr2g", "amt": 238.0, "src": "split", "stage": "new", "ts": int(T0 * 1000), "msg": "sırada",
                      "dep": {"tl": 12000, "usdt": 0}, **k}], "log": [], "day_sum": 0}


def kos(X, ex, t):
    T._run_jobs(X, {"tr": ex, "g": ex}, {**T.DEFAULT, **CFG}, {}, N(), t)
    return X["jobs"][0]


# 12) Kilitli (çekime kapalı) yatırma yerindedir: iş kapanmaz, para açılana kadar bekler
X, ex = is_ac(), Ex2(kilit=12000.0)
for dk in range(0, 40):
    j = kos(X, ex, T0 + dk * 60)
chk(j["stage"] == "new" and T.GONE not in j["msg"], f"kilitli para beklenir {j}")
chk(T._locked_tr(ex) and not T._locked_tr(Ex2()) and T._locked_tr(Ex2(hata=RuntimeError("x"))), "kilitli para varken ya da okunamazken 'Hepsi' sayılmaz")

# 13) Bot kapalı kaldıysa eksik sayacı baştan başlar; eksik sayılması için okumalar kesintisiz olmalı
X, ex = is_ac(), Ex2()
kos(X, ex, T0)
chk(kos(X, ex, T0 + 3600)["stage"] == "new", "aradaki kapalı süre eksik sayılmaz")
o = {}
chk([T._short(o, t) for t in (0.1, 100, 200, 500, 560)] == [0.0, 99.9, 199.9, 0.0, 60.0], f"_short {o}")

# 14) Bir kısmı gitmiş: kalanı gider, iş bütünüyle düşmez
X, ex = is_ac(), Ex2(tl=6000.0)
for dk in range(0, 12):
    j = kos(X, ex, T0 + dk * 60)
chk(100 < j["amt"] < 120 and T.GONE not in j["msg"], f"kalan kısım {j}")

# 15) Yanıtsız istek: iş bir günden yaşlı olsa da "olmadı" denmez, belirsiz kalır
X = is_ac(ts=int((T0 - 90000) * 1000))
j = kos(X, Ex2(hata=TimeoutError("timed out")), T0)
chk(j["stage"] == "new" and j.get("net_ts"), f"yaşlı işte bağlantı hatası belirsizdir {j}")

# 16) Bölüştürme kapatılınca yarım sayaç kalmaz; düşen iş yeniden denenecekse ekrana bildirilir
h = Hesap()
h.yatir(12000)
h.bekle(120)
h.free = 0
h.bekle(300)
chk(h.X["split"].get("short"), "eksik sayılıyor")
h.cfg["auto_split"] = "off"
h.tur()
chk(not h.X["split"].get("short") and not h.X["split"]["pend"], "kapatınca sayaç silinir")

# 17) Yatırma bildirilmeden önce yapılmış "Hepsi" o yatırmayı götürmüş sayılmaz (para saatler sonra açılabilir)
h = Hesap(free=12000)
h.bekle(300)
ts0 = int(h.t * 1000)
h.elle()
h.bekle(300)
h.yatir(11000)
h.st["money"]["deps"][0]["ts"] = ts0 - 60000  # borsanın ts'i eski
h.bekle(60)
h.acik = True
h.bekle(60)
chk(len(h.isler) == 1, f"sonradan görünen yatırma bölüştürülür {h.log}")

# 11) Rastgele: bölüştürme hiçbir zaman yatırılandan fazlasını ya da yatırmadan kalan dışında para istemez
rnd = random.Random(7)
for k in range(1500):
    h = Hesap(acik=rnd.random() < 0.3)
    kalan = 0.0  # bir hesap muhasebecisinin gözüyle: yatırmalardan hâlâ OKX TR'de durabilecek en çok para
    for _ in range(rnd.randint(3, 9)):
        e = rnd.choice(("yatir", "hepsi", "tutar", "cek", "don", "ac", "kapa", "bekle"))
        once = len(h.isler)
        if e == "yatir":
            v = rnd.choice((300, 2000, 6000, 12000))
            h.yatir(v)
            kalan += v
        elif e == "hepsi" and h.free > 100:
            h.elle()
            kalan = 0.0
        elif e == "tutar" and h.free > 500:
            h.elle(round(h.free / R * rnd.uniform(0.1, 0.9), 2))
        elif e == "cek":
            h.free *= rnd.uniform(0, 1)
        elif e == "don":
            h.free += rnd.choice((500, 4000))
        elif e in ("ac", "kapa"):
            h.acik = e == "ac"
        kalan = min(kalan, h.free)
        h.tur()
        for _ in range(rnd.choice((30, 60))):  # olaylar arasında en az 15 dk: kalıcı eksik uzlaşsın
            h.tur(30)
            for j in h.isler:
                if j["stage"] == "new":
                    if j["amt"] * R > kalan + 1 and j["amt"] * R <= h.free and not j.get("_s"):
                        chk(False, f"#{k}: gitmiş paranın yerine iş açıldı {j['amt'] * R:.0f} > {kalan:.0f} ({h.log[:200]})")
                    j["_s"] = 1
                    if j["amt"] * R * 1.006 + 1 <= h.free + 0.5:
                        h.free -= j["amt"] * R * 1.006
                        kalan = max(0.0, kalan - j["amt"] * R * 1.006 - 1)
                        j.update(stage="done", got=j["amt"])
                    else:
                        j.update(stage="failed", msg=f"iptal edildi: {T.GONE}")
chk(True, "rastgele")

print(f"{len(ok)} kontrol geçti, {len(bad)} hata")
sys.exit(1 if bad else 0)
