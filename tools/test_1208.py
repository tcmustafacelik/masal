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
# 1.208.3: kalan yerler
chk(len(re.findall(r"levLoss\(", A)) == 3 and "function levLoss(" in A, "zarar sınırı yazan her yer levRisk kullanır (levLoss yalnız onun içinde)")
chk("row('at', 'Atılım'" in A, "Ajan masası karşılaştırmasında Atılım var")
r = js(["atRow"], "(S={denr:{trades:[{ts:5,pnl:2},{ts:9,pnl:-1},{ts:1,pnl:7}]}},atRow(4))", "let S;")
chk(r == {"n": 2, "win": 1, "pnl": 1}, "Atılım: yalnız başlangıçtan sonraki işlemler")
chk("Aktarımlar ${U(cut,2)} aldı" in A, "Futures bütçe farkının nedeni yazar")

D = json.loads(rd("docs/en.json"))
chk("{0} coini izliyor ama yeni alım yapmıyor; eldeki coinler kurallarıyla satılır." in D and "Aktarımlar {0} {1} aldı; etkin bütçe {2} {3}" in D, "sayılı yeni yazılar İngilizcede kalıp olarak bulunur")

# 1.208.2: para masadan çıkınca zarar sınırı kalan paraya göre
from bot import kaldirac_gercek as K
def lim(loss=2.0, want=20, ml=70, **k):
    r = K._new({}); r.update(k)
    fl, li = K._loss_floor(r, {"max_loss": ml, "real_budget": want, "_harvest": False, "auto": True}, loss)
    return round(li, 3), round(loss - fl, 3), loss <= fl
Z = dict(funded=1.0, taken=3.5, realized=2.0, peak=2.0)
chk(lim(eq=.2, **Z) == (.14, .14, False), "kayıt sıfırın altında, masada kırıntı: sınır onun %70'i, masa durmaz")
chk(lim(eq=10.0, **Z) == (3.5, 3.5, False) and lim(eq=2.0, **Z)[0] == 1.4, "sınır masadaki paranın %70'ini aşmaz")
chk(lim(loss=-6.0, ml=700, eq=2.0, **Z)[2] is True, "paranın %70'i kaybedilince durur")
chk(lim(loss=0.0, eq=0.0, **Z)[2] is False, "boş masa yanlışlıkla durmaz")
N = dict(funded=100.0, taken=0.0, realized=0.0, peak=0.0)
chk(lim(loss=0.0, want=100, eq=100.0, **N) == (70, 70, False) and lim(loss=-70.0, want=100, eq=30.0, **N)[2] is True, "olağan masada kural değişmedi")

# 1.208.3: bağımsız denetimin bulguları
Q = dict(funded=0.0, peak=0.0, realized=0.0, taken=0.0)
chk(lim(loss=-8.0, want=100, eq=3.0, fund_try={"eq": 0}, **Q)[2] is False, "yanıtı beklenen bütçe aktarımında masa yanlışlıkla durmaz")
chk(lim(loss=-8.0, want=100, eq=3.0, pos={"BTC": {"hand": True}}, **Q)[2] is False, "elle pozisyon varken eski kural")

class Desk:
    def __init__(s, eq): s.eq, s.kapat = eq, []; s.ex = s
    def balance(s): return s.eq, s.eq
    def positions(s): return {"BTC": {"pos": "1", "avgPx": "100", "markPx": "90", "last": "90", "upl": "-10", "margin": "30", "mgnMode": "isolated"}}
    def close(s, c, side): s.kapat.append(c)
    def funding(s, c): return 0.0
    def __getattr__(s, k): return lambda *a, **kw: True
import time as _t
def masa():
    r = K._new({}); r.update(funded=100.0, eq=90.0, day=K._day(), day_eq=100.0, day_pl=0.0, sync=1, realized=0.0, pl_prev=-10.0, trades=[{"ts": 1, "pnl": 0}],
        pos={"BTC": {"side": 1, "ts": 1, "entry": 100.0, "now": 90.0, "qty": 1, "contracts": 1, "margin": 30.0, "stop": 80.0, "tp": 130.0, "upl": -10.0, "prot": True, "stop_chk": _t.time()}})
    return r
C = {"real": True, "real_budget": 100.0, "max_loss": 70, "daily_loss_pct": 50, "coins": ["BTC"], "_harvest": False, "auto": True}
r, d = masa(), Desk(0.0)
K._sync(d, r, C); r["bal_ok"] = r["bal_ok"] if r.get("bal_ok") else 0; K._sync(d, r, C)
chk(r["funded"] == 100.0 and r["eq"] == 90.0 and not r["dead"] and not d.kapat, "pozisyon açıkken gelen 0 bakiye çekim sayılmaz, pozisyon kapanmaz")
chk(r["avail"] == 0.0, "bakiye bilinmiyorken yeni işlem açılmaz")
r["zero_pos"] = 1; K._sync(d, r, C)
chk(r["funded"] == 100.0 and not d.kapat and r.get("zero_told") and "zero_ts" not in r, "uzun sürse de kabul edilmez, bir kez haber verilir")
d.eq = 90.0; K._sync(d, r, C)
chk(r["funded"] == 100.0 and not r["dead"] and "zero_ts" not in r and r["avail"] == 90.0, "sonraki doğru okumada masa kaldığı yerden sürer")
# bakiye hiç gelmezken zarar büyürse toplam ve günlük sınır yine zamanında çalışır, taban şişmez
def duser(gun):
    r, d = masa(), Desk(0.0); c = {**C, "daily_loss_pct": gun}
    x = d.positions()["BTC"]; d.positions = lambda: {"BTC": x}
    for z in range(10, 100):
        x["upl"] = str(-z); K._sync(d, r, c)
        if d.kapat: return z, r["funded"]
    return None, r["funded"]
chk(duser(999) == (70, 100.0), "bakiye gelmezken toplam zarar sınırı 70'te çalışır")
chk(duser(20) == (20, 100.0), "bakiye gelmezken günlük sınır 20'de çalışır")
r["zero_ts"] = 1
r, d = masa(), Desk(0.0); d.positions = lambda: {}; r.update(pos={}, realized=0.0, pl_prev=0.0, eq=100.0)
K._sync(d, r, C); chk(r["funded"] == 100.0, "pozisyon yokken tek 0 okuma hemen kabul edilmez")
r["zero_ts"] = 1; K._sync(d, r, C); chk(r["funded"] == 0.0 and not r["dead"], "1 dakika 0 kalırsa çekilmiş sayılır, masa zarardan durmaz")
chk(lr({"loss_left": .01, "loss_max": .01, "funded": 0, "equity": 0, "pnl": 0}) == [7, 7], "boş masada 0,01 yerine ayardaki sınır görünür")

# bakiye uzun süre gelmezken stop pozisyonu kapatırsa 1 dk'lık süre o anda başlar (yanlış "MASA DURDU" yok)
r, d = masa(), Desk(0.0); K._sync(d, r, C); r["zero_pos"] = 1; K._sync(d, r, C)
d.positions = lambda: {}; d.last_closed = lambda c: {"uTime": str(int(_t.time() * 1000) + 9), "realizedPnl": "-20", "closeAvgPx": "80", "type": "2"}
K._sync(d, r, C); K._sync(d, r, C)
chk("BTC" not in r["pos"] and not r["dead"] and r["funded"] == 100.0, f"stop kapanışından sonra masa yanlışlıkla durmaz {r['dead']}")
d.eq = 80.0; K._sync(d, r, C); chk(r["eq"] == 80.0 and not r["dead"], "bakiye gelince sürer")

# iş akışının son adımı: gerçek betik, sahte curl ile
import tempfile, textwrap
adim = textwrap.dedent(Y[Y.index("        run: |\n", Y.index("name: Sonraki oturumu başlat")) + len("        run: |\n"):])
adim = adim.replace("${{ job.status }}", "success").replace("${{ github.repository }}", "a/b").replace("${{ github.run_id }}", "1")
def son(runs, isaret):
    with tempfile.TemporaryDirectory() as t:
        open(t + "/runs", "w").write(runs)
        open(t + "/curl", "w").write('#!/bin/bash\ncase "$*" in *dispatches*) echo x >> "%s/istek";; *) cat "%s/runs";; esac\n' % (t, t))
        open(t + "/sleep", "w").write("#!/bin/bash\n")
        for f in ("curl", "sleep"): os.chmod(t + "/" + f, 0o755)
        if isaret: open(t + "/masal_sira", "w").close()
        q = subprocess.run(["bash", "-e", "-c", adim], env={**os.environ, "PATH": t + ":" + os.environ["PATH"], "RUNNER_TEMP": t, "GH_TOKEN": "x"}, capture_output=True, text=True)
        return q.returncode, os.path.exists(t + "/istek")
bek = json.dumps({"workflow_runs": [{"id": 2, "status": "pending", "conclusion": None}]})
chk(son(bek, True) == (0, False), "sıradaki oturum bekliyorsa ikinci kez istenmez")
chk(son(bek, False) == (0, True), "iş akışı değiştiyse bekleyen eski tanıma güvenilmez, yenisi istenir")
chk(son('{"message":"Server Error"}', True)[1] and son("<html>", True)[1], "GitHub bozuk yanıt verse de sonraki oturum istenir")

print("\nHATA:" if F else "\nHepsi geçti", F or "")
sys.exit(bool(F))
