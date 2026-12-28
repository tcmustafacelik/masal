"""1.205.1: adı adres parçası kalan Simya tokenlerinin adı sonradan bulunup kayda işlenir; ekranda ad kesilmez; binlik ayırıcılı sonuç doğru okunur.
Ağ yok. Çalıştır: python3 tools/test_isim.py"""
import copy, json, os, re, subprocess, sys
R0 = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, R0)
from bot import meme
from bot import meme_gercek as G

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


A, B, C, D = "Ffyv" + "A" * 40, "3umH" + "B" * 40, "Same" + "C" * 40, "Same" + "D" * 40
R = {"pos": {A: {"sym": "Ffyv…", "cost": 5, "raw": 7}}, "trades": [{"mint": A, "sym": "Ffyv…", "pnl": -.63}, {"mint": B, "sym": "3umH…"}, {"mint": C, "sym": "Same…"},
     {"mint": D, "sym": "Same…"}, {"mint": "J" * 44, "sym": "JESUS"}, {"sym": "ESKI"}],
     "log": [[1, "buy", "GERÇEK AL Ffyv… (7,68 USDT)"], [2, "exit", "GERÇEK SAT Same… (1 USDT)"]]}
cag = []


def get(url, **k):
    cag.append(url)
    if "dexscreener" in url:
        return [{"baseToken": {"address": A, "symbol": "KÜÇÜK"}, "liquidity": {"usd": 1}}, {"baseToken": {"address": A, "symbol": "UZUNADLITOKEN<b>X"}, "liquidity": {"usd": 9}},
                {"baseToken": {"address": C, "symbol": "BIR"}}]
    return [{"id": B, "symbol": "DELTA"}, {"id": "yabanci", "symbol": "X"}]


meme._get = get
G._name_fix(R, 1e6)
G._NTH["t"].join()
once = copy.deepcopy(R)
G._name_fix(R, 1e6 + 1)
chk(R["pos"][A]["sym"] == "UZUNADLITOKENbX", f"en likit havuzun adı, temizlenmiş {R['pos'][A]['sym']}")
chk(R["trades"][0]["sym"] == R["pos"][A]["sym"] and R["trades"][1]["sym"] == "DELTA", "eski kayıtlar da düzelir (Jupiter yedeği)")
chk("UZUNADLITOKENbX" in R["log"][0][2], "not düzelir")
chk(R["log"][1][2] == once["log"][1][2] and R["trades"][2]["sym"] == "BIR" and R["trades"][3]["sym"] == "Same…", "aynı dört harfli iki tokende not karışmaz")
chk(R["trades"][4]["sym"] == "JESUS" and R["trades"][5] == {"sym": "ESKI"}, "adı olanlara dokunulmaz")
chk(R["pos"][A]["cost"] == 5 and R["pos"][A]["raw"] == 7, "para alanları aynı")
n = len(cag)
G._name_fix(R, 1e6 + 1000)
chk(len(cag) == n, "bulunmayan token hemen yeniden sorulmaz")
G._name_fix(R, 1e6 + G.NAME_RETRY + 1)
G._NTH["t"].join()
chk(len(cag) > n and D in cag[n] and A not in cag[n], "6 saat sonra yalnız eksik olan sorulur")


def patla(*a, **k):
    raise OSError("yok")


meme._get = patla
G._name_fix(R, 1e9)
G._NTH["t"].join()
chk(R["trades"][3]["sym"] == "Same…", "ağ yoksa kayıt bozulmaz")
# ekran: binlik ayırıcı
s = open(os.path.join(R0, "src/app.ts"), encoding="utf-8").read()
f = re.search(r"const notePnl = \(t: string\): number => (\{.*?\}); //", s, re.S)[1]
g = re.search(r"function coinTag\(s: string\): string (\{.*?\})\n", s)[1]
js = f"const p=(t)=>{f};const c=(s)=>{g};console.log(JSON.stringify([p('X · −1.240,55 USDT · zarar'),p('X · +2,10 USDT'),p('X +$1.52'.replace('$','')+' $'),p('yok'),c('PENGU'),c('ANTHROPIC'),c('')]))"
o = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True).stdout or "null")
chk(o == [-1240.55, 2.1, 1.52, 0, "PENGU", "A", "?"], f"notePnl / coinTag {o}")
print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
