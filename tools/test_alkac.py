"""Al-kaç: kapı açılmaz, kâr kilitlenir, açık işlem sınırı yeni alımı durdurur. python3 tools/test_alkac.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bot import alkac, port, settings

ok, bad = 0, []

def chk(c, n):
    global ok
    ok, _ = (ok + 1, 0) if c else (ok, bad.append(n))

S = {"alkac": {"on": True, "fix": 1, "lock_pct": 40, "cap_pct": 70}, "risk": {"port_day_pct": 8, "port_week_pct": 15}}
st = {"pnl": {"d": {"fut": {"pnl": 10.0}}}, "levr": {"funded": 20, "eq": 20, "positions": []},
      "xfer": {"usdtry": 40}, "port": {"hold": False}}
# equity yaklaşık futures 20
A = alkac.tick(st, S)
chk(A["on"] and A["locked"] == 4.0, f"kârın %40'ı kilitlenir ({A})")
chk(not A["hold"], "küçük açık işlemde durmaz")

st["levr"]["positions"] = [{"margin": 16}]
st["port"] = {"hold": False}
A = alkac.tick(st, S)
chk(A["hold"] and "sınır" in A["why"] and st["port"]["hold"] and st["port"].get("alkac"), f"açık işlem sınırı ({A})")

S2 = {"alkac": {"on": False, "fix": 1, "lock_pct": 40, "cap_pct": 70}}
st["port"] = {"hold": False}
A = alkac.tick(st, S2)
chk(not A["on"] and not st["port"].get("hold"), "kapalıyken sınır işlemez")

S3 = {"alkac": {"fix": 0}}
chk(alkac.fix(S3) and S3["alkac"]["on"] is True and S3["alkac"]["fix"] == 1, "bir kez açılır")
S3["alkac"]["on"] = False
chk(not alkac.fix(S3) and S3["alkac"]["on"] is False, "sonra kullanıcının kapalı anahtarı kalır")

chk(settings.DEFAULTS["alkac"]["fix"] == 0 and "alkac" in settings.DEFAULTS, "varsayılan ayarda tanımlı")
chk(port.stopped({"port": {"stop": True}}), "hepsini durdur ayrı durur")

# kapı açılmaz: settings.apply yenileyici kapısını alkac yüzünden değiştirmez
src = open(os.path.join(os.path.dirname(__file__), "..", "bot", "settings.py"), encoding="utf-8").read()
chk("alkac" in src and "spot.hold" not in src.split("alkac")[1][:400], "alkac yenileyici kapısına dokunmaz")

if bad:
    print("KALDI", len(bad))
    for b in bad:
        print(" -", b)
    sys.exit(1)
print(ok, "kontrol geçti")
