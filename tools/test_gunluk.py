"""Futures günlük zarar sınırı: gün içi yatırma tabanı büyütür (18.12.2026 yanlış alarmı).
Ayrıca kayıt gönderiminde GitHub anahtarı push adresine yazılmaz.
Çalıştır: python3 tools/test_gunluk.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import kaldirac_gercek as G
import bot.gspot as gs
import bot.loop as loop

ok, bad = 0, []
gs.PHYS.update(v=0.0, n=0, busy=False, adj=0.0)


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


def base(**k):
    R = G._new({"real_reset": 0})
    R.update(funded=0.02, eq=0.02, day=G._day(), day_eq=0.02, day_pl=0.0, sync=1,
             realized=0.0, harvest=0.0, taken=0.0, pl_prev=0.0, log=[])
    R.update(k)
    return R


# --- sayılmamış giriş: sabah 0,02, gün içi 8 USDT, −0,01 zarar %10 değildir ---
R = base()
G._align_in(R, 8.01, -0.01)
chk(abs(R["day_eq"] - 8.02) < 1e-6, f"gün başı tabanı 8,02 olmalı ({R['day_eq']})")
chk(abs(R["funded"] - 8.02) < 1e-6, f"başlangıç 8,02 olmalı ({R['funded']})")
chk(not (-0.01 <= -R["day_eq"] * 10 / 100), "−0,01 USDT günlük sınırı doldurmaz")
chk(any("girmiş" in x[2] for x in R["log"]), "giriş güne yazılır")

# kâr tabanı büyütmez
R = base(funded=8, day_eq=8, eq=8, realized=5)
G._align_in(R, 13, 5)
chk(R["day_eq"] == 8 and R["funded"] == 8, f"kâr giriş sayılmaz ({R['day_eq']}, {R['funded']})")

# çekim zaten düşülmüşse geri eklenmez
R = base(funded=6, day_eq=6, eq=6)
G._align_in(R, 6, 0)
chk(R["day_eq"] == 6 and R["funded"] == 6, "çekilmiş taban durur")

# gürültü (0,30) eşik altı
R = base(funded=8, day_eq=8, eq=8)
G._align_in(R, 8.3, 0)
chk(R["day_eq"] == 8 and R["funded"] == 8, "küçük oynama giriş sayılmaz")

# botun kendi aktarımı doğrulanırken burada eklenmez (iki kez sayılmasın)
R = base(fund_try={"eq": 0.02, "amt": 8, "base": 0.02})
G._align_in(R, 8.02, 0)
chk(R["day_eq"] == 0.02 and R["funded"] == 0.02, "fund_try varken align karışmaz")

# ilk eşitleme (sync yok) gün başını bozmaz
R = base(sync=0)
G._align_in(R, 8, 0)
chk(R["day_eq"] == 0.02, "ilk eşitlemede align yok")

# gerçek %10 zarar hâlâ doldurur
R = base(funded=8.02, day_eq=8.02, eq=8.02)
G._align_in(R, 7.12, -0.90)
chk(abs(R["day_eq"] - 8.02) < 1e-6, "zarar tabanı düşürmez")
chk(-0.90 <= -R["day_eq"] * 10 / 100, "bakiyenin %10'u sınırı doldurur")


class Desk:
    def __init__(self, eq, upl="0", n="1"):
        self.eq, self.upl, self.n = eq, upl, n
        self.closed = []
        self.moved = None
        self.ex = self

    def balance(self):
        return self.eq, self.eq

    def positions(self):
        if self.n is None:
            return {}
        return {"BTC": {"pos": self.n, "avgPx": "100", "markPx": "100", "upl": self.upl, "margin": "0.88",
                        "lever": "5", "mgnMode": "isolated", "liqPx": "0"}}

    def has_stop(self, c, side=None):
        return True

    def close(self, c, side):
        self.closed.append(c)

    def funding(self, ccy):
        return 50.0

    def move(self, ccy, amt, a, b):
        self.moved = amt


def pos():
    return {"side": -1, "ts": int(time.time() * 1000) - 120_000, "entry": 100.0, "now": 100.0,
            "qty": 1.0, "contracts": 1.0, "margin": 0.88, "stop": 110.0, "tp": 90.0, "liq": 0.0,
            "upl": 0.0, "why": "test", "lev": 5, "stop_chk": time.time()}


CFG = {"real": True, "real_budget": 0.01, "max_loss": 100, "daily_loss_pct": 10, "coins": ["BTC"], "_harvest": True}

# eşitleme: 0,02 üstüne 8 USDT girmiş, −0,01 zarar pozisyonu kapatmaz
D = Desk(8.01, "-0.01")
R = base()
R["pos"]["BTC"] = pos()
G._sync(D, R, CFG)
chk(not R["halt"] and D.closed == [], f"yatırma sonrası −0,01 kapatmaz (halt={R['halt']}, kapalı={D.closed})")
chk(R["day_eq"] > 8, f"eşitlemede taban büyür ({R['day_eq']})")
chk(R["funded"] > 8, f"eşitlemede başlangıç büyür ({R['funded']})")

# eşitleme: taban 8,02 iken −0,90 (%10'dan fazla) kapatır
D = Desk(7.12, "-0.90")
R = base(funded=8.02, day_eq=8.02, eq=8.02)
R["pos"]["BTC"] = pos()
G._sync(D, R, CFG)
chk(R["halt"] == G._day() and D.closed == ["BTC"], f"%10 dolunca kapanır (halt={R['halt']}, kapalı={D.closed})")

# boş günde botun kendi bütçe aktarımı day_eq 0 olsa da tabana yazılır
D = Desk(0.0, n=None)
R = base(funded=0.0, day_eq=0.0, eq=0.0, realized=0.0)
G._sync(D, R, {**CFG, "real_budget": 10})
chk(D.moved == 10 and abs(R["day_eq"] - 10) < 1e-6 and abs(R["funded"] - 10) < 1e-6,
    f"boş günde bütçe aktarımı tabana girer (moved={D.moved}, day_eq={R['day_eq']}, funded={R['funded']})")

# pozisyon yokken yatırma (işlem geçmişi var: başlangıç kendiliğinden bakiyeye çekilmez)
D = Desk(8.02, n=None)
R = base()
R["trades"] = [{"ts": 1, "pnl": 0}]
G._sync(D, R, CFG)
chk(abs(R["day_eq"] - 8.02) < 1e-6 and abs(R["funded"] - 8.02) < 1e-6 and not R["halt"],
    f"pozisyonsuz yatırma tabanı büyütür ({R['day_eq']}, {R['funded']}, halt={R['halt']})")

# bot aktarımı doğrulanırken üstüne binen yatırma da tabana yazılır (align fund_try varken karışmaz)
D = Desk(10.02, n=None)
R = base(fund_try={"eq": 0.02, "amt": 5, "base": 0.02})
R["trades"] = [{"ts": 1, "pnl": 0}]
G._sync(D, R, CFG)
chk(abs(R["day_eq"] - 10.02) < 1e-6 and abs(R["funded"] - 10.02) < 1e-6 and not R.get("fund_try"),
    f"doğrulanan aktarım + fazla giriş ({R['day_eq']}, {R['funded']}, ft={R.get('fund_try')})")

# çekim hâlâ tabanı düşürür, align geri eklemez
D = Desk(6.02, n=None)
R = base(funded=8.02, day_eq=8.02, eq=8.02)
R["trades"] = [{"ts": 1, "pnl": 0}]
G._sync(D, R, CFG)
chk(abs(R["day_eq"] - 6.02) < 1e-6 and R["funded"] < 8.02,
    f"çekim tabanı düşürür ({R['day_eq']}, {R['funded']})")

# anahtar push adresinde değil
cmd = loop._push_cmd("tcmustafacelik/masal")
joined = " ".join(cmd)
chk("x-access-token:" not in joined and "ghp_" not in joined, "push adresinde anahtar yok")
chk("https://github.com/tcmustafacelik/masal.git" in cmd, "push adresi sade")
chk(any("$GH_TOKEN" in c for c in cmd), "anahtar credential helper ile okunur")

print("EKSİK", bad)
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
