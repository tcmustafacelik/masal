"""Simya eşiği (1 USDT), Futures/Global → Simya bölüştürmesi ve Kasa kurallarının gerçekten işlemesi.
Çalıştır: python3 tools/test_kasa.py
Ağ yok: borsa ve cüzdan sahte."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_aktar as A
from bot import transfer as T

ok, bad = [], []


def chk(c, n):
    (ok if c else bad).append(n)


class N:
    def add(self, *a, **k):
        pass


# --- 1 USDT eşiği ---
chk(T.MPAY_MIN == 1.0, f"MPAY_MIN 1 olmalı, {T.MPAY_MIN}")
chk(abs(A.sol_floor(0.01, 0.001, 100) - 1.155) < 1e-6, "en az çekim + ücret %5 payla")
msg = A.sol_min_msg(1, 0.02, 3.2)
chk("SOL" in msg and "gönderilmedi" in msg and "fon hesabında" in msg, msg)

T._mpay_wallet = lambda: (True, "")


def mpay(acc, **extra):
    X = {"jobs": [], "log": [], "day_sum": 0, "mpay": {"acc": acc, "sent": 0, "n": 0, "keys": ["d1"], "ids": [],
                                                       "hist": [], "on_ts": 1, **extra}}
    T._mpay_step(X, {"money": {}}, {"meme_on": True, "meme_pct": 10, "daily_max": 10000},
                 {"g": type("E", (), {"ok": True})()}, N(), time.time(), False)
    return X


X = mpay(1.5)
jobs = [j for j in X["jobs"] if j["dir"] == "g2m" and j["src"] == "pay"]
chk(len(jobs) == 1 and jobs[0]["amt"] == 1.5, f"1,50 USDT birikim iş açmalı {X['jobs']} {X['mpay']}")
chk(X["mpay"]["acc"] == 0, "birikim işe yazılınca sıfırlanır")

X = mpay(0.4)
chk(not X["jobs"] and "1" in str(X["mpay"].get("why")), f"1 USDT altı bekler: {X['mpay'].get('why')}")

# Borsa alt sınırı: iş düşer, birikime döner, hemen yeniden açılmaz
now = time.time()
X = {"jobs": [{"id": "mp1", "dir": "g2m", "amt": 1.5, "src": "pay", "stage": "failed", "need": 8,
                "msg": A.sol_min_msg(1.5, 0.05, 8), "keys": ["d1"]}],
     "log": [], "day_sum": 0,
     "mpay": {"acc": 0, "sent": 0, "n": 1, "keys": [], "ids": ["d1"], "hist": [], "on_ts": 1, "job": "mp1"}}
T._mpay_step(X, {"money": {}}, {"meme_on": True, "meme_pct": 10, "daily_max": 10000},
             {"g": type("E", (), {"ok": True})()}, N(), now, False)
chk(X["mpay"]["acc"] == 1.5 and X["mpay"].get("min") == 8, f"alt sınır kayda yazılmalı {X['mpay']}")
chk(X["mpay"].get("job") is None and not any(j["stage"] == "new" for j in X["jobs"]), "hemen yeniden denenmez")
chk("8" in X["mpay"].get("why", "") and "fon hesabında" in X["mpay"].get("why", ""), X["mpay"].get("why"))
chk(T.use_bot_money({"src": "bot"}) and not T.use_bot_money({"src": "bos"}) and not T.use_bot_money({"src": "bot"}, auto=True),
    "masa parası yalnız bu isteğin düğmesiyle")

# --- bölüştürme ---
chk(T.desk_split(20, True, "split") == {"fut": 10.0, "gs": 10.0, "simya": 0.0}, "yarı yarıya")
chk(T.desk_split(20, False, "split")["fut"] == 20.0, "Global spot kapalıysa hepsi Futures")
chk(T.desk_split(8.02, True, "simya") == {"fut": 0.0, "gs": 0.0, "simya": 8.02}, "simya: tamamı")

X = {"jobs": [{"id": "as1", "dir": "tr2g", "amt": 8.02, "got": 8.02, "stage": "done", "src": "split",
               "dep": {"usdt": 8.02}}],
     "log": [], "split": {"job": "as1", "fut": 0, "gs": 0, "pend": [], "ids": [], "sigs": [], "done": [], "hist": [], "on_ts": 1}}
T._split_step(X, {"money": {}}, {"auto_split": "simya", "meme_on": True, "meme_pct": 10, "daily_max": 10000},
              {"g": type("E", (), {"ok": True})()}, N(), time.time(), False, {"gspot": {"on": True, "real": True}})
g2m = [j for j in X["jobs"] if j["dir"] == "g2m"]
chk(len(g2m) == 1 and g2m[0]["amt"] == 8.02 and g2m[0].get("link") and g2m[0].get("hold"), f"simya işi {g2m}")
chk(X["split"]["fut"] == 0 and X["split"]["gs"] == 0, "Futures ve Global spot pay almaz")
chk(X["mpay"]["acc"] == 0 if isinstance(X.get("mpay"), dict) else True, "simya modunda pay ayrıca ayrılmaz")

chk(T.g2m_wait({"dir": "g2m", "wait": True, "via": "masa"}) == "masa", "masa beklemesi")
chk(T.g2m_wait({"dir": "g2m", "wait": True, "via": "yok"}) == "", "bilinmeyen kaynak kabul edilmez")

# --- kâr süpürme: ekrandaki oran + çekim izni yeter, sweep_on kapalı olsa da ---
X = {"jobs": [], "log": [], "swept": 0}
cfg = {"sweep_on": False, "sweep_pct": 50, "sweep_days": 7, "sweep_min": 10, "wd_on": True}
T._sweep({"g": type("E", (), {"ok": True})()}, X, cfg, N(), {"levr": {"harvest": 40, "reset": 0}})
chk(len(X["jobs"]) == 1 and X["jobs"][0]["dir"] == "g2k" and X["jobs"][0]["amt"] == 20, f"süpürme {X['jobs']}")
chk(X.get("sweep_at", 0) > 0, "iş açılınca aralık başlar")

X = {"jobs": [], "log": [], "swept": 0}
T._sweep({"g": type("E", (), {"ok": True})()}, X, cfg, N(), {"levr": {"harvest": 4, "reset": 0}})
chk(not X["jobs"] and not X.get("sweep_at"), f"eşik altı aralığı yakmasın {X.get('sweep_at')} {X['jobs']}")

print("EKSİK", bad)
print(f"SONUÇ {len(ok)} / {len(ok) + len(bad)}")
sys.exit(1 if bad else 0)
