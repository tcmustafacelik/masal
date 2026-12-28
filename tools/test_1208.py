"""1.208.0: videodan düzeltmeler + oturum değişimi.  python3 tools/test_1208.py"""
import json, os, re, subprocess, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, R)
rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
F = []
def chk(c, n):
    print("ok  " if c else "HATA", n)
    if not c: F.append(n)

A, CSS, Y = rd("src/app.ts"), rd("docs/index.html"), rd(".github/workflows/bot.yml")
JS = rd("docs/app.js")

def js(names, expr, pre=""):
    out = []
    for n in names:
        m = re.search(r"^(?:const|function) %s\b" % n, JS, re.M); assert m, n
        rest = JS[m.start():]
        k = re.search(r"\n(?=(?:const|let|function|/\*\*|addEventListener|document)\b|/\*\*)", rest)
        out.append(rest[:k.start()])
    r = subprocess.run(["node", "-e", pre + "\n".join(out) + "\nconsole.log(JSON.stringify(" + expr + "))"], capture_output=True, text=True)
    if r.returncode: print(r.stderr[-600:])
    return json.loads(r.stdout or "null")

# sayı yazımı
r = js(["trNum"], "['Kasa 35.48 USDT','fiyat etkisi %5.6','28.12 16:30','1,234.50 USDT','%-3.2','v1.20 sürüm'].map(trNum)")
chk(r == ["Kasa 35,48 USDT", "fiyat etkisi %5,6", "28.12 16:30", "1.234,50 USDT", "%-3,2", "v1.20 sürüm"], "botun noktalı sayıları Türkçe, tarih bozulmaz")

# zarar sınırı: her ekranda aynı ve masadaki paradan büyük değil
pre = """let orig=null,draft=null;const levLoss=l=>+l.max_loss;let S;"""
def lr(levr, form=None):
    o = {"max_loss": 7, "real_budget": 10, "auto": True}
    return js(["levRisk"], "(S=%s,levRisk(%s))" % (json.dumps({"settings": {"lev": o}, "levr": levr}), json.dumps(form or o)), pre)
chk(lr({"loss_left": 2.8, "loss_max": 2.8, "funded": .8, "equity": .2, "pnl": -.6}) == [.2, .8], "sınır masadaki parayla sınırlı")
chk(lr({"loss_left": 5, "loss_max": 7, "funded": 10, "equity": 8, "pnl": -2}) == [5, 7], "olağan durumda botun değeri")
chk(lr({"loss_left": 5, "loss_max": 7, "funded": 10, "equity": 8, "pnl": -2}, {"max_loss": 4, "real_budget": 10, "auto": True}) == [2, 4], "formda değişince önizleme")
chk(A.count("levRisk(") >= 4 and "levRisk(" in rd("src/hisse.ts"), "üst kart, Ayarlar ve Hisse aynı hesabı kullanır")

# ekran
chk("else if(syHold())st=['amb','i-lock','Yeni alım kapalı'" in A, "yenileyici kapalıyken 'Fırsat kolluyor' yazılmaz")
chk(".now .st>div{flex:1 1 0;min-width:0}" in CSS, "durum cümlesi karttan taşmaz")
chk("en.json" not in rd("docs/sw.js").split("const SHELL")[1].split("];")[0], "sözlük yalnız İngilizcede iner")
chk("Math.max(0,450-" in A, "açılış ekranı veri hazırsa bekletmez")

chk('Özet › Tümünü eşleştir' not in A, 'bütçeyi değiştirmeyen düğme bütçe için önerilmez')

# sıradaki oturum: erken istek, tek kez; istek gitmezse iş akışı eskisi gibi ister
from bot import loop
import urllib.request
calls = []
class Rsp:
    def close(self): pass
real = urllib.request.urlopen
os.environ.pop("GH_TOKEN", None); os.environ.pop("GITHUB_REPOSITORY", None)
urllib.request.urlopen = lambda q, timeout=0: calls.append((q.full_url, q.get_method())) or Rsp()
chk(loop.ask_next() is False and not calls, "GitHub dışında istek atılmaz")
os.environ.update(GH_TOKEN="x", GITHUB_REPOSITORY="a/b")
chk(loop.ask_next() is True and calls == [("https://api.github.com/repos/a/b/actions/workflows/bot.yml/dispatches", "POST")], "sıradaki oturum istenir")
def bad(*a, **k): raise OSError("ağ")
urllib.request.urlopen = bad
chk(loop.ask_next() is False, "istek hatası botu düşürmez")
urllib.request.urlopen = real
chk(loop.NEXT_LEAD < 600 and "cancel-in-progress: false" in Y and "group: masal-bot" in Y, "aynı anda iki bot çalışmaz (concurrency)")
i, j = Y.index("Sıradaki oturum zaten bekliyor"), Y.index("for round in 1 2 3")
chk(i < j and "startup_failure" in Y[j:], "bekleyen yoksa eski yol sürer")
print("\nHATA:" if F else "\nHepsi geçti", F or "")
sys.exit(bool(F))
