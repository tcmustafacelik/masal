"""Al-kaç: kâr mod açıldığından sayılır, Atılım marjı paydayla birlikte, kapı Al-kaç açıkken kapanmaz.
python3 tools/test_alkac.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bot import alkac, port, settings

ok, bad = 0, []

def chk(c, n):
    global ok
    ok, _ = (ok + 1, 0) if c else (ok, bad.append(n))

S = {"alkac": {"on": True, "fix": 1, "desk_fix": 1, "lock_pct": 40, "cap_pct": 70}, "risk": {"port_day_pct": 8, "port_week_pct": 15}}
st = {"pnl": {"d": {"fut": {"pnl": -50.0}}}, "levr": {"funded": 20, "eq": 20, "pos": {}},
      "xfer": {"usdtry": 40}, "port": {"hold": False}}
A = alkac.tick(st, S)
chk(A["on"] and A["locked"] == 0 and A.get("base") == -50.0, f"eski zarar kilit tabanı olur, kilit 0 ({A})")
chk("locked" not in alkac.public(st) and "gained" not in alkac.public(st), "açık özette kilit tutarı yok")
chk(not A["hold"], "küçük açık işlemde durmaz")

st["pnl"]["d"]["fut"]["pnl"] = -40.0  # moddan sonra +10
st["port"] = {"hold": False}
A = alkac.tick(st, S)
chk(A["locked"] == 4.0 and A["gained"] == 10.0, f"moddan sonraki kârın %40'ı ({A})")

st["levr"]["pos"] = {"BTC": {"margin": 16}}
st["port"] = {"hold": False}
A = alkac.tick(st, S)
chk(A["hold"] and "sınır" in A["why"] and st["port"]["hold"] and st["port"].get("alkac"), f"açık işlem sınırı ({A})")

# sınır kalkınca tutma da kalkar
st["levr"]["pos"] = {}
st["pnl"]["d"]["fut"]["pnl"] = -50.0
st["port"] = {"hold": True, "why": "Al-kaç: açık işlem sınırı doldu", "alkac": True}
A = alkac.tick(st, S)
chk(not A["hold"] and not st["port"].get("hold") and st["port"].get("alkac"), f"sınır kalkınca tutma kalkar ({A} {st['port']})")

# Atılım marjı özkaynağa da eklenir: yalnız Atılım doluyken öteki masalar donmaz
st2 = {"pnl": {"d": {}}, "levr": {"funded": 10, "eq": 10, "pos": {}},
       "denr": {"eq": 20, "pos": {"ETH": {"margin": 12}}}, "xfer": {"usdtry": 40}, "port": {}}
A = alkac.tick(st2, S)
chk(A["exposure"] == 12 and A["equity"] >= 30 and not A["hold"], f"Atılım paydası ({A})")

# Global spot tutarı lot maliyetinden
st3 = {"pnl": {"d": {}}, "gspotr": {"eq": 40, "positions": {"SOL-USDT": {"lots": [{"cost": 8, "qty": 1}]}}},
       "xfer": {"usdtry": 40}, "port": {}}
chk(abs(alkac._exposure(st3) - 8) < 1e-6, "global lot maliyeti")

c = alkac.cfg({"alkac": {"lock_pct": 900, "cap_pct": "x"}})
chk(c["lock_pct"] == 40.0 and c["cap_pct"] == 70.0 and c["dk"] in alkac.DKS and alkac.cfg({})["cap_pct"] == 70 and alkac.cfg({"alkac": {"lock_pct": 900}})["lock_pct"] == 80, f"bozuk sınır varsayılana döner ({c})")
A = alkac.tick({"pnl": {"d": {}}, "port": {}, "alkac": {"since": 5, "base": 0, "ds": {"spot": 9}, "seen": {"spot|A": 1}, "meas": {"x": 1}}}, {"alkac": {"on": False, "d": {"spot": False}}})
chk(A["on"] is True and A["since"] == 5 and alkac.since({"alkac": A}, "spot") == 9 and A["seen"] and "meas" not in A, "eski kapalı anahtar tek kuralı kapatmaz; süre ve mum kaydı kalır, ölçüm kaydı düşer")
chk(port.stopped({"port": {"stop": True}}), "hepsini durdur ayrı durur")

if bad:
    print("KALDI", len(bad))
    for b in bad:
        print(" -", b)
    sys.exit(1)
print(ok, "kontrol geçti")
