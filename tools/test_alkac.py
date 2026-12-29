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
chk(not A["hold"] and not st["port"].get("hold") and not st["port"].get("alkac"), f"sınır kalkınca tutma kalkar ({A} {st['port']})")

# Atılım marjı özkaynağa da eklenir: yalnız Atılım doluyken öteki masalar donmaz
st2 = {"pnl": {"d": {}}, "levr": {"funded": 10, "eq": 10, "pos": {}},
       "denr": {"eq": 20, "pos": {"ETH": {"margin": 12}}}, "xfer": {"usdtry": 40}, "port": {}}
A = alkac.tick(st2, S)
chk(A["exposure"] == 12 and A["equity"] >= 30 and not A["hold"], f"Atılım paydası ({A})")

# Global spot tutarı lot maliyetinden
st3 = {"pnl": {"d": {}}, "gspotr": {"eq": 40, "positions": {"SOL-USDT": {"lots": [{"cost": 8, "qty": 1}]}}},
       "xfer": {"usdtry": 40}, "port": {}}
chk(abs(alkac._exposure(st3) - 8) < 1e-6, "global lot maliyeti")

S2 = {"alkac": {"on": False, "fix": 1, "desk_fix": 1, "lock_pct": 40, "cap_pct": 70}}
st["port"] = {"hold": False}
A = alkac.tick(st, S2)
chk(not A["on"] and not st["port"].get("hold"), "kapalıyken sınır işlemez")

S3 = {"alkac": {"fix": 0}, "gspot": {"on": False}, "lev": {"on": True}, "hisse": {"on": False}, "meme": {"on": True, "real": False, "wallet": "x"}, "deneme": {"on": False, "budget": 0}}
st3 = {}
chk(alkac.fix(S3) and S3["alkac"]["on"] is True and S3["gspot"]["on"] is False, "ilk açılış masayı kendiliğinden açmaz")
chk(alkac.desk_once(S3, st3) and S3["gspot"]["on"] is True and S3["hisse"]["on"] is True and S3["deneme"]["on"] is True and S3["meme"]["real"] is True, "bir kez masalar açılır")
S3["alkac"]["on"] = False
S3["gspot"]["on"] = False
chk(not alkac.fix(S3) and not alkac.desk_once(S3, st3) and S3["alkac"]["on"] is False and S3["gspot"]["on"] is False, "sonra kullanıcının kapalı anahtarı kalır")
S3["alkac"]["on"] = True
S3["gspot"]["on"] = False
chk(not alkac.desk_once(S3, st3) and S3["gspot"]["on"] is False, "kapatılan masa yeniden açılmaz")

# canlı tur: ayar dosyası desk_fix taşımaz (bot dosyayı yazmaz); kayıt taşır
import copy
saved = {"alkac": {"on": True, "fix": 1, "lock_pct": 40, "cap_pct": 70},
         "gspot": {"on": False}, "lev": {"on": True}, "hisse": {"on": False},
         "meme": {"on": True, "real": False, "wallet": "x"}, "deneme": {"on": False, "budget": 0}}
live = {}
Sfile = copy.deepcopy(saved)
alkac.fix(Sfile)
chk(alkac.desk_once(Sfile, live) and Sfile["gspot"]["on"] is True, "ilk tur masayı açar")
Sfile["gspot"]["on"] = False  # sahip kapattı; dosyaya desk_fix yazılmamış gibi yeniden yükle
alkac.tick(live, Sfile)
chk(live.get("alkac", {}).get("desk_fix") == 1, f"tick desk_fix'i silmez ({live.get('alkac')})")
Sreload = copy.deepcopy(saved)  # dosyadan yeniden okundu: masa kapalı, desk_fix yok
Sreload["alkac"]["on"] = True
Sreload["alkac"]["fix"] = 1
alkac.desk_once(Sreload, live)
chk(Sreload["gspot"]["on"] is False and Sreload["hisse"]["on"] is False, "yeniden yüklemede kapatılan masa açılmaz")

# anahtar kapalı: yeniden başlatınca da kapalı kalır
off = {"alkac": {"on": False, "fix": 1, "desk_fix": 1, "lock_pct": 40, "cap_pct": 70}}
alkac.fix(off)
st_off = {"pnl": {"d": {}}, "port": {}}
alkac.tick(st_off, off)
off2 = copy.deepcopy(off)
alkac.fix(off2)
chk(off2["alkac"]["on"] is False and st_off["alkac"]["on"] is False, "Al-kaç kapalı yeniden başlatınca da kapalı")

chk(settings.DEFAULTS["alkac"]["fix"] == 0 and "alkac" in settings.DEFAULTS, "varsayılan ayarda tanımlı")
chk(port.stopped({"port": {"stop": True}}), "hepsini durdur ayrı durur")

src = open(os.path.join(os.path.dirname(__file__), "..", "bot", "settings.py"), encoding="utf-8").read()
chk("Al-kaç açıkken eski yenileyici kapısı" in src, "alkac açıkken global kapısı yenileyiciye bırakılmaz")

if bad:
    print("KALDI", len(bad))
    for b in bad:
        print(" -", b)
    sys.exit(1)
print(ok, "kontrol geçti")
