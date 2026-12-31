"""Atılım elle kapat / ekle / aç: komut ana turda emir vermez, işçi kilidinde bir kez uygulanır.
Eski komut düşer, işçi yoksa görünür sebep yazılır, elle kapatılan coin aynı mumda yeniden açılmaz.
Sınırlar: bütçe, boş teminat, en küçük işlem, en çok 5 pozisyon, Futures meşgul, Global spot ters yön,
Hepsini durdur, portföy freni, Al-kaç açık işlem sınırı.
Çalıştır: python3 tools/test_deneme_elle.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import deneme as T, kaldirac_gercek as G, run as RUN

# Sahte borsa ve saat tools/test_deneme.py ile aynı; o dosya çalışınca sınamayı da koşturur, burada yalnız kurulumu alınır.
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


def candles(c):
    px = H.B["x"].px[c]
    t0 = int(H.CLOCK["t"] * 1000) // T.Q * T.Q - T.Q
    rows = []
    for i in range(120):
        t = t0 - (119 - i) * T.Q
        rows.append((t, px * 1.002, px * 0.998, px, 1000.0))
    return rows


T._candles = candles


def ready(**kw):
    st, S, D = H.fresh(**kw)
    H.run(st, S, D)
    return st, S, D


def send(st, S, D, **cmd):
    cmd.setdefault("id", "c" + str(int(H.CLOCK["t"] * 1000)))
    cmd.setdefault("ts", H.CLOCK["t"] * 1000)
    cmd.setdefault("desk", "deneme")
    S["desk_cmd"] = list(S.get("desk_cmd") or []) + [cmd]
    RUN.desk_commands(st, S)
    H.run(st, S, D, sec=4)


# ana tur Atılım komutunu kendisi işlemez ve bitmiş saymaz
st, S, D = H.fresh(on=False, budget=0.0)
S["desk_cmd"] = [{"id": "z1", "ts": H.CLOCK["t"] * 1000, "desk": "deneme", "act": "close", "sym": "SOL"}]
RUN.desk_commands(st, S)
chk("z1" not in (st.get("desk_done") or []), "ana tur Atılım komutunu desk_done'a yazmaz")
chk(not H.B["x"].calls, "ana tur Atılım için borsaya gitmez")

# işçi yok: kapalı masa, görünür sebep
H.run(st, S, D, sec=2)
log = " ".join(l[2] for l in (st.get("denr") or {}).get("log") or [])
chk("işçi" in log or "kapalı" in log, f"işçi yokken sebep yazılır {log}")
chk("z1" in ((st.get("denr") or {}).get("cmd_done") or []), "görülen komut bir kez kapanır")

# açık masa: sinyal ile pozisyon, sonra elle kapat
st, S, D = ready()
H.nextbar()
H.run(st, S, D, bar=H.bar(SOL=(1, 9)))
chk("SOL" in H.B["x"].pos, "önce sinyal pozisyonu")
n_close = sum(1 for c in H.B["x"].calls if c[1].endswith("/close-position"))
send(st, S, D, id="k1", act="close", sym="SOL")
H.run(st, S, D, sec=20)
chk("SOL" not in H.B["x"].pos, "elle kapat borsada kapatır")
chk(any("elle kapatıldı" in (t.get("reason") or "") for t in (T._W["R"].get("trades") or [])), "kapanış sebebi elle")
# aynı komut ikinci kez
send(st, S, D, id="k1", act="close", sym="SOL")
chk(sum(1 for c in H.B["x"].calls if c[1].endswith("/close-position")) == n_close + 1, "aynı komut iki kez kapatmaz")
# aynı mumda yeniden açılmaz
H.run(st, S, D, bar=H.bar(SOL=(1, 9)))
chk("SOL" not in H.B["x"].pos, "elle kapatılan coin aynı mumda açılmaz")
H.nextbar()
H.run(st, S, D, bar=H.bar(SOL=(1, 9)))
chk("SOL" in H.B["x"].pos, "sonraki mumda sinyal yeniden açabilir")

# süresi dolmuş komut
st, S, D = ready()
H.nextbar()
H.run(st, S, D, bar=H.bar(ETH=(1, 9)))
send(st, S, D, id="old", ts=(H.CLOCK["t"] - 700) * 1000, act="close", sym="ETH")
chk("ETH" in H.B["x"].pos, "eski komut pozisyonu kapatmaz")
chk(any("süresi doldu" in l[2] for l in T._W["R"]["log"]), "eski komut notu")

# elle aç
st, S, D = ready()
send(st, S, D, id="o1", act="open", sym="BTC", side=1)
chk("BTC" in H.B["x"].pos and T._W["R"]["pos"]["BTC"]["rule"] == "M", f"elle aç {list(H.B['x'].pos)}")
chk(H.B["x"].algo.get("BTC"), "elle açılışta stop ve hedef borsada")
# aynı coinde ikinci açılış yok
send(st, S, D, id="o2", act="open", sym="BTC", side=-1)
chk(T._W["R"]["pos"]["BTC"]["side"] > 0, "açık coinde ikinci açılış yok")

# elle ekle: aynı yön, ortalama, koruma bütün pozisyonda
m0 = H.B["x"].pos["BTC"]["m"]
q0 = abs(H.B["x"].pos["BTC"]["n"])
send(st, S, D, id="a1", act="add", sym="BTC")
chk(abs(H.B["x"].pos["BTC"]["n"]) > q0 and H.B["x"].pos["BTC"]["m"] > m0, "ekleme miktarı artar")
chk(H.B["x"].algo.get("BTC"), "eklemeden sonra koruma durur")
chk(any(l[2].startswith("EKLE BTC") for l in T._W["R"]["log"]), "ekleme notu")
send(st, S, D, id="a1", act="add", sym="BTC")
chk(abs(H.B["x"].pos["BTC"]["n"]) > q0, "aynı ekleme komutu yinelenmez")

# sınırlar
st, S, D = ready()
st["port"] = {"hold": True, "why": "fren"}
send(st, S, D, id="p1", act="open", sym="SOL", side=1)
chk("SOL" not in H.B["x"].pos and any("fren" in l[2] for l in T._W["R"]["log"]), "portföy freninde elle açılmaz")

st, S, D = ready()
S["stop_all"] = True
send(st, S, D, id="s1", act="open", sym="SOL", side=1)
chk("SOL" not in H.B["x"].pos, "Hepsini durdur elle açmayı keser")

st, S, D = ready()
G._W["R"] = {"pos": {"SOL": {}}, "opening": {}}
send(st, S, D, id="f1", act="open", sym="SOL", side=1)
chk("SOL" not in H.B["x"].pos and any("eski sistemde açık" in l[2] for l in T._W["R"]["log"]), "Futures açıkken aynı coin açılmaz")
G._W["R"] = None

st, S, D = ready()
S["desk_cmd"] = []
st["gspotr"] = {"positions": {"SOL-USDT": {}}}
# cfg spot listesi step içinde gspotr'dan
send(st, S, D, id="g1", act="open", sym="SOL", side=-1)
chk("SOL" not in H.B["x"].pos, "Global spot eldeyken kısa açılmaz")

# Al-kaç sınırı port.hold ile gelir
st, S, D = ready()
st["port"] = {"hold": True, "why": "Al-kaç: açık işlem sınırı doldu", "alkac": True}
send(st, S, D, id="c1", act="open", sym="ETH", side=1)
chk("ETH" not in H.B["x"].pos, "Al-kaç sınırı elle açmayı keser")

# 5 pozisyon doluyken açılmaz
st, S, D = ready()
H.nextbar()
H.run(st, S, D, bar=H.bar(BTC=(1, 9), ETH=(1, 9), SOL=(1, 9), HYPE=(1, 9), XRP=(1, 9)))
chk(len(H.B["x"].pos) == 5, f"beş pozisyon {list(H.B['x'].pos)}")
send(st, S, D, id="m5", act="open", sym="DOGE", side=1)
chk("DOGE" not in H.B["x"].pos, "altıncı pozisyon açılmaz")

print("KALDI: " + " · ".join(bad) if bad else f"{ok} kontrol geçti")
sys.exit(1 if bad else 0)
