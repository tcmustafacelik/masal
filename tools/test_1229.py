"""1.229.0 ve 1.230.0: eski Futures / Hisse motoru bütünüyle silindi, geçmiş sonucu kalır; yedekler silinen
bölümler olmadan da okunur. Ağ yok. Çalıştır: python3 tools/test_1229.py"""
import os, sys, time
KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, KOK)
from bot import kaldirac_gercek as G, kurallar as KR, report, run
ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


chk(not any(os.path.exists(os.path.join(KOK, "bot", f)) for f in ("kural_yen.py", "hisse_sec.py", "kaldirac.py")), "eski motor ve yenileyiciler silindi")
chk(not any(hasattr(G, f) for f in ("_sync", "_open", "_loop", "step", "_add")), "eski gerçek masa silindi")
chk(all(hasattr(G, f) for f in ("_Desk", "_LOCK", "_LEV_SET", "stock_closed", "ak_moves")), "Atılım ve Hisse'nin ortak parçası duruyor")
now = int(time.time() * 1000)

# Kurallar: yeni yedek iki bölümlü; eski yedekteki silinen bölümler yok sayılır
g = {"open": False, "cfg": None, "ts": 0}
chk(KR.valid_rules({"gyen": g}) == {"gyen": {"open": False, "cfg": None, "ts": 0}, "syen": None}, "yalnız Global bölümlü yedek geçerli")
chk(KR.valid_rules({"gyen": g, "kyen": {"brk_h": 36}, "hsec": {"pick": ["NVDA"]}}) == KR.valid_rules({"gyen": g}), "eski yedek okunur")
chk(KR.valid_rules({"kyen": {}}) is None and KR.WHO == ("gyen", "syen"), "bozuk yedek reddedilir")
st = {"krl": {"hist": [{"t": 1, "d": "kyen", "a": "change"}], "pend": {"kyen": {"id": "a", "t": time.time()}}, "q": {"hsec": {"id": "b", "ts": time.time()}}}}
KR.step(st, {"gspot": {}, "kural_req": [{"id": "z", "ts": now, "act": "test", "who": "kyen"}, {"id": "y", "ts": now, "act": "apply", "who": "hsec", "pid": "a"}]})
chk(not st["krl"]["pend"] and not st["krl"]["q"] and len(st["krl"]["hist"]) == 1, f"eski öneri ve sıra düşer, geçmiş kalır {st['krl']['q']}")
chk(set(KR.public(st)["next"]) <= {"gyen", "syen"}, "özet yalnız iki yenileyici")

# kayıt geçişi: hisse / kripto ayrımı kaybolmaz
st = {"kyen": {"ts": 1}, "hsec": {"ts": 1, "all": ["NVDA", "NFLX"], "r": {"NVDA": [1]}, "fwd": {}}, "levr": {"pos": {"NFLX": {}}}}
run.hisse_state(st)
chk("kyen" not in st and st["hsec"] == {"all": ["NVDA", "NFLX"]} and report._hsec(st) == {"r": {"NVDA": 1, "NFLX": 1}}, "eski kayıt sadeleşir")
run.hisse_state(st)
chk(st["hsec"] == {"all": ["NVDA", "NFLX"]}, "ikinci turda değişmez")
run.hisse_state({})
chk(report._hsec({}) is None, "kayıt yoksa boş")
# oturum içi güncelleme denetimi: loop'un "yeni kod açılıyor mu" satırı var olan modülleri ister ve gerçekten açılır
import re, subprocess
lp = open(os.path.join(KOK, "bot", "loop.py"), encoding="utf-8").read()
sat = re.search(r'"-c", "(import bot\.loop[^"]+)"', lp)[1]
mods = re.findall(r"bot\.(\w+)", sat)
chk(all(os.path.exists(os.path.join(KOK, "bot", m + ".py")) for m in mods), "güncelleme denetimi silinen dosyayı istemez")
z = subprocess.run([sys.executable, "-c", sat], cwd=KOK, capture_output=True, text=True, timeout=100)
chk(z.returncode == 0, "güncelleme denetimi yeni kodu açar " + z.stderr[-200:])
import ast
for f in os.listdir(os.path.join(KOK, "bot")):  # silinen / olmayan modüle hiçbir yerde bağ yok
    if f.endswith(".py"):
        for d in ast.walk(ast.parse(open(os.path.join(KOK, "bot", f), encoding="utf-8").read())):
            if isinstance(d, ast.ImportFrom) and d.level == 1 and d.module is None:
                for a in d.names:
                    chk(os.path.exists(os.path.join(KOK, "bot", a.name + ".py")), f"{f}: bot.{a.name} yok")
# 1.229.2 ekran ölçüsü: kapanan satırda rozetler alt alta, test kutuları satırı doldurur, masa kartları aynı iç boşlukta
css, dn = (open(os.path.join(KOK, *y), encoding="utf-8").read() for y in (("docs", "index.html"), ("src", "deneme.ts")))
chk(".end:has(>.sellst){display:flex;flex-direction:column" in css and "grid-auto-columns:minmax(0,1fr)" in css, "rozetler ve kutular")
chk("#denv .card:not(.mdesk){padding-left:15px" in css and "DNX === 'h' ? 3 : 4" in dn and "left, lim || 1" not in dn, "kart kenarı, 3x3 kaldıraç, kapalı masada risk çubuğu yok")
print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
os._exit(1 if bad else 0)
