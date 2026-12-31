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
chk(T.MPAY_MIN == 5.0, f"MPAY_MIN 5 olmalı, {T.MPAY_MIN}")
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


X = mpay(5.2)
jobs = [j for j in X["jobs"] if j["dir"] == "g2m" and j["src"] == "pay"]
chk(len(jobs) == 1 and jobs[0]["amt"] == 5.2, f"5,20 USDT birikim iş açmalı {X['jobs']} {X['mpay']}")
chk(X["mpay"]["acc"] == 0, "birikim işe yazılınca sıfırlanır")

X = mpay(4.9)
chk(not X["jobs"] and X["mpay"]["acc"] == 4.9 and "5 USDT" in str(X["mpay"].get("why")), f"5 USDT altı bekler: {X['mpay'].get('why')}")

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
# 1.178.0: Simya'ya giden yatırma tek kuyruğa (Simya birikimi) yazılır; 5 USDT (1.234.0) ya da borsanın SOL alt sınırı gelince gider
g2m = [j for j in X["jobs"] if j["dir"] == "g2m"]
chk(not g2m and X["mpay"]["acc"] == 8.02, f"simya: tamamı birikime {g2m} {X.get('mpay')}")
chk(X["split"]["fut"] == 0 and X["split"]["gs"] == 0, "Futures ve Global spot pay almaz")
T._split_step(X, {"money": {}}, {"auto_split": "simya", "meme_on": True, "meme_pct": 10, "daily_max": 10000},
              {"g": type("E", (), {"ok": True})()}, N(), time.time(), False, {"gspot": {"on": True, "real": True}})
chk(X["mpay"]["acc"] == 8.02, "aynı yatırma iki kez yazılmaz; simya modunda pay ayrıca ayrılmaz")
# Simya payı kapalı olsa da "simya" modunda birikim gönderilir
X2 = {"jobs": [], "log": [], "day_sum": 0, "mpay": {"acc": 6.5, "sent": 0, "n": 0, "keys": ["s"], "ids": [], "hist": []}}
T._mpay_step(X2, {"money": {}}, {"meme_on": False, "meme_pct": 10, "daily_max": 10000, "auto_split": "simya"},
             {"g": type("E", (), {"ok": True})()}, N(), time.time(), False)
chk(len([j for j in X2["jobs"] if j["dir"] == "g2m"]) == 1, f"simya modunda pay kapalıyken de gider {X2['mpay']}")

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

# --- Simya alım/satım: 10 USDT duvarı yok; en küçük alım 1 USDT, 0,02 SOL ücret payı kalır ---
from bot import meme_gercek as G

chk(G.MIN_TRADE == 1.0 and G.RESERVE == 0.02, f"taban {G.MIN_TRADE} USDT, pay {G.RESERVE} SOL")
chk(abs(G.entry_sol(0.05, 100, 15) * 100 - 1) < 1e-6, "5 USDT boşta yüzde 0,75 olsa da 1 USDT alınır")
chk(G.entry_sol(0.004, 100, 15) == 0, "0,40 USDT boşta alım yok")
chk(abs(G.entry_sol(0.20, 100, 15) * 100 - 3) < 1e-6, "20 USDT boşta pay yüzde 15 = 3 USDT")
chk(abs(G.entry_sol(0.09, 100, 15) * 100 - 1.35) < 1e-6, "9 USDT boşta pay 1 USDT'yi geçtiği için pay kadar")


def _buy_at(sol, px=100.0):
    R = {"dead": "", "sol": sol, "solpx": px, "pos": {}, "log": [], "addr": "A", "trades": []}
    hit = {"n": 0, "sol": 0.0}

    def swap(key, addr, src, dst, lamports):
        hit["n"] += 1
        hit["sol"] = lamports / 1e9
        return {"outAmount": "10", "priceImpact": 0.1}

    G._swap, G._execute = swap, (lambda key, o: {"outputAmountResult": "10", "signature": "sig"})
    G._buy("k", R, ("buy", "Mint111", "TOK", "sinyal"), {"size_pct": 15, "max_pos": 10, "max_slip": 50})
    return R, hit


R, hit = _buy_at(G.RESERVE + 0.05)  # 5 USDT boş SOL
chk(hit["n"] == 1 and abs(hit["sol"] * 100 - 1) < 1e-6 and "Mint111" in R["pos"], f"küçük kasa alındı {hit} {R['pos'].keys()}")
R, hit = _buy_at(G.RESERVE + 0.004)  # 0,40 USDT boş SOL
chk(hit["n"] == 0 and "Mint111" not in R["pos"] and any("1 USDT" in str(x[2]) for x in R["log"]), f"1 USDT altı engel {R['log']}")

# ~2 USDT pozisyon: kısmi satış kalanı 1 USDT'nin altına düşürecekse hepsi satılır, 10 USDT diye durmaz
Rs = {"addr": "A", "solpx": 100, "sol": 0.05, "trades": [], "log": [],
      "pos": {"m": {"sym": "T", "raw": 1000, "ts": 1, "cost": 1.8, "val": 1.8, "ui": 1, "sol_in": 0.018}}}
sold = {}
G._holdings = lambda addr: {"m": {"raw": 1000}}
G._swap = lambda key, addr, src, dst, amt: sold.__setitem__("amt", amt) or {"outAmount": str(int(0.02 * 1e9))}
G._execute = lambda key, o: {"outputAmountResult": o.get("outAmount"), "signature": "s"}
G._sol = lambda addr: 0.05
G.close_empty = lambda *a, **k: None
G._sell("k", Rs, "m", "kâr al", {}, 0.5)
chk(sold.get("amt") == 1000 and "m" not in Rs["pos"], f"küçük pozisyon satıldı {sold}")

print("EKSİK", bad)
print(f"SONUÇ {len(ok)} / {len(ok) + len(bad)}")
sys.exit(1 if bad else 0)
