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

# Kurallar: kural değişikliği geçmişe yazılır, yedek yalnız ayar kutusuyla alınır, silinen yenileyicilerin kaydı düşer
from bot import alkac
chk(not any(os.path.exists(os.path.join(KOK, "bot", f)) for f in ("spot_yen.py", "global_yen.py", "kagit.py", "trend.py", "backtest.py", "alkac_test.py")), "eski stratejiler ve yenileyiciler silindi")
st = {"krl": {"hist": [{"t": 1, "d": "kyen", "a": "change"}], "pend": {"x": 1}, "q": {"y": 1}, "bak": [{"id": "o", "auto": True, "rules": {}}]}}
alkac.fix({})
KR.step(st, {})
k = st["krl"]
chk(len(k["hist"]) == 1 and "pend" not in k and "q" not in k and k["bak"] == [] and set(k["now"]) == {*alkac.DESKS, "ortak"}, "eski geçmiş kalır, öneri ve sıra düşer, ilk turda yanlış değişiklik yazılmaz")
g = {"krl": {"now": {d: alkac.view(d) for d in alkac.DESKS}}}
alkac.fix({"alkac": {"dk": 5, "ek": 20}})
KR.step(g, {})
KR.step(g, {})
chk([(x["d"], x["by"], x["old"], x["new"]) for x in g["krl"]["hist"]] == [("ortak", "oto", {"dk": 15, "ek": 0}, {"dk": 5, "ek": 20})], f"tek sisteme geçiş geçmişe bir kez yazılır {g['krl']['hist']}")
alkac.fix({})
alkac.fix({"alkac": {"r": {"atilim": {"hold": 4}, "simya": {"tp": 20}}}})
KR.step(st, {})
KR.step(st, {})
h = {x["d"]: x for x in k["hist"][1:]}
chk(set(h) == {"atilim", "ahis", "simya"} and h["atilim"]["old"] == {"hold": 16} and h["atilim"]["new"] == {"hold": 4} and h["simya"]["new"] == {"tp": 20}, f"değişiklik bir kez yazılır; Hisse Atılım'ı izler {h}")
alkac.fix({})
box = {"enc": 1, "iter": 150000, "salt": "a", "iv": "b", "ct": "c"}
KR.vault.is_sealed = lambda b: isinstance(b, dict) and "ct" in b
rq = [{"id": "z", "ts": now, "act": "test", "who": "gyen"}, {"id": "y", "ts": now, "act": "backup", "name": "ilk"}, {"id": "x", "ts": now, "act": "backup", "name": "ayar <b>", "set": box}, {"id": "w", "ts": now - 9e6, "act": "backup", "set": box}]
KR.step(st, {"kural_req": rq})
KR.step(st, {"kural_req": rq})
chk([b["name"] for b in k["bak"]] == ["ayar b"] and KR.public(st)["nb"] == 1, f"yedek bir kez, yalnız ayar kutusuyla {k['bak']}")
KR.step(st, {"kural_req": [{"id": "v", "ts": now, "act": "del", "bid": "ex"}]})
chk(k["bak"] == [] and KR.public(st)["msg"]["yedek"]["ok"], "yedek silinir")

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
chk("#denv .card:not(.mdesk){padding-left:15px" in css and "DNX === 'h' ? ' n9' : ''" in dn and ".dnlev-grid.n9{" in css and "left, lim || 1" not in dn, "kart kenarı, dokuz kutulu kaldıraç, kapalı masada risk çubuğu yok")
print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
os._exit(1 if bad else 0)
