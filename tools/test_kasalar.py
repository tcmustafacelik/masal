"""Kasalar: yüzde aktarımı masa nakdini src bot iken tabana katar, bütçeden alınan kadar düşer.
Sahte borsa. Ağ yok, para taşınmaz. Çalıştır: python3 tools/test_kasalar.py"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import alkac, gspot, meme_aktar, transfer as T

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


class N:
    def add(self, *a, **k):
        pass


class Ex:
    ok = True

    def __init__(self, fund=0.0, avail=0.0, try_=0.0):
        self.fund, self.avail, self.try_ = fund, avail, try_
        self.ok = True

    def funding(self, ccy, total=False):
        if ccy == "USDT":
            return self.fund
        if ccy == "TRY":
            return self.try_
        return 0.0

    def trading(self, ccy):
        if ccy == "USDT":
            return self.avail
        return 0.0

    def chain(self):
        return "USDT-Arbitrum One", 0.0, 1.0

    def req(self, method, path, body=None):
        if "max-avail-size" in path:
            return [{"availBuy": str(self.avail)}]
        if "max-withdrawal" in path:
            return [{"maxWd": str(self.avail)}]
        return [{}]


def run(job, ex, state):
    X = {"jobs": [job], "log": [], "day_sum": 0}
    T._already = lambda *a, **k: False
    T._prepare = lambda *a, **k: True
    T._send = lambda ex, side, addr, dest, amt, job, X: job.update(stage="sent")
    T._run_jobs(X, {"g": ex, "tr": ex}, {"daily_max": 10000}, state, N(), time.time())
    return X["jobs"][0], X


# Al-kaç bölüştürme kapısı
alkac.MODE["on"] = True
chk(T._desk_live({"alkac": {"on": True}, "gspot": {"on": True, "real": False, "yen": True}, "lev": {"on": True}}, "gs") is True,
    "Al-kaç açıkken Global spot bölüştürmede açık sayılır")
chk(T._desk_live({"alkac": {"on": True}, "gspot": {"on": False}, "lev": {"on": True}}, "gs") is False,
    "sahibi kapattıysa bölüştürme Global spot'a gitmez")
alkac.MODE["on"] = False

T._rate = lambda: 40.0
gspot.PHYS.update(v=0.0, busy=False)
gspot.FUNDRES["v"] = 0.0

# TR: boşta 0, bot nakdi 400 TL. src bot yüzde tabanı bot nakdini içerir; bos içermez.
for pct, want in ((25, 2.47), (50, 4.95), (100, 9.90)):
    st = {"live": {"cash": 400.0}}
    job, X = run({"id": f"t{pct}", "dir": "tr2g", "amt": 1, "pct": pct, "src": "bot", "stage": "new", "ts": int(time.time() * 1000)},
                 Ex(try_=400.0), st)
    chk(job.get("stage") == "sent" and abs(job["amt"] - want) < 0.02, f"TR %{pct} masa nakdiyle {want}, gelen {job.get('amt')} {job.get('msg')}")
    chk(job.get("bot_tl", 0) > 1, f"TR %{pct} alınan masa payı yazılır {job.get('bot_tl')}")
    T._bot_withdrawn(X, st)
    chk(abs(st["live"].get("wd_off", 0) - job["bot_tl"]) < 0.02, f"TR %{pct} bütçe alınan kadar düşer {st['live'].get('wd_off')}")

job, _ = run({"id": "tb", "dir": "tr2g", "amt": 1, "pct": 50, "src": "bos", "stage": "new", "ts": int(time.time() * 1000)},
             Ex(try_=400.0), {"live": {"cash": 400.0}})
chk(job.get("stage") == "failed" and "boşta" in str(job.get("msg")), f"TR bos masa nakdine dokunmaz {job}")

# Global: fondaki 20 USDT Global spot'a ayrılmış. src bot yüzdeye katar, gs_wd alınan kadar.
for pct, want in ((25, 5.0), (50, 10.0), (100, 20.0)):
    gspot.FUNDRES["v"] = 20.0
    gspot.PHYS.update(v=0.0, busy=False)
    st = {"gspotr": {"cash": 20.0}}
    job, X = run({"id": f"g{pct}", "dir": "g2tr", "amt": 1, "pct": pct, "src": "bot", "rel": 1, "stage": "new",
                  "ts": int(time.time() * 1000)}, Ex(fund=20.0), st)
    chk(job.get("stage") == "sent" and abs(job["amt"] - want) < 0.02, f"Global %{pct} masa nakdiyle {want}, gelen {job.get('amt')} {job.get('msg')}")
    chk(abs(job.get("gs_wd", 0) - want) < 0.02, f"Global %{pct} gs_wd {job.get('gs_wd')}")
    T._bot_withdrawn(X, st)
    chk(abs(st["gspotr"].get("wd_off", 0) - want) < 0.02, f"Global %{pct} bütçe {st['gspotr'].get('wd_off')}")

gspot.FUNDRES["v"] = 20.0
job, _ = run({"id": "gb", "dir": "g2tr", "amt": 1, "pct": 100, "src": "bos", "rel": 1, "stage": "new", "ts": int(time.time() * 1000)},
             Ex(fund=20.0), {"gspotr": {"cash": 20.0}})
chk(not job.get("pct_ok") and "bırakınca" in str(job.get("msg")), f"Global bos Hepsi masa bırakmasını bekler {job}")

# g2m: via masa + src bot beklemez, yüzde masa nakdini içerir
gspot.FUNDRES["v"] = 16.0
gspot.PHYS.update(v=0.0, busy=False)
g = Ex(fund=16.0)
job = {"id": "m1", "dir": "g2m", "amt": 1, "pct": 50, "src": "bot", "wait": True, "via": "masa", "stage": "new",
       "ts": int(time.time() * 1000)}
usd = meme_aktar._g2m_plan(g, job, {"jobs": [job], "log": []}, 1.0, 1.0, lambda X, t: None)
chk(usd == 8.0 and job.get("gs_wd") == 8.0, f"g2m %50 masa nakdi {usd} {job}")

print("KALDI: " + " · ".join(bad) if bad else f"{ok} kontrol geçti")
sys.exit(1 if bad else 0)
