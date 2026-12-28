"""1.209.0: ekrandaki sinyal radarı (src/deneme.ts dnRadCalc / dnRadRow) botun kurallarıyla (bot/deneme.py calc + signals) aynı sonucu verir;
radar ve hareket katmanı emir / ayar yazmaz (VWAP düğmesi yalnız vwap alanını, yalnız açık masada yazar).
Çalıştır: python3 tools/test_radar.py"""
import json, os, random, re, subprocess, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); sys.path.insert(0, R)
from bot import deneme as T
rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
js, bad, n = rd("docs/deneme.js"), [], 0


def chk(ok, ad):
    global n
    n += 1
    if not ok:
        bad.append(ad)


def fn(ad):
    i = js.index(f"function {ad}("); k = js.index("{", js.index(")", i)); d = 0
    for j in range(k, len(js)):
        d += (js[j] == "{") - (js[j] == "}")
        if not d:
            return js[i:j + 1]


rnd, H, B = random.Random(7), [], []
D0 = 1_798_000_000_000 // 86_400_000 * 86_400_000
for s in range(1500):
    px, rows, t0 = 100.0, [], D0 + rnd.randrange(96) * T.Q
    drift = rnd.choice((-.002, -.0005, 0, .0005, .002))
    for i in range(110):
        o = px; px *= 1 + rnd.gauss(drift if i < 109 or s % 2 else -drift * 14, .002)
        rows.append([t0 + (i - 109) * T.Q, max(o, px) * 1.0008, min(o, px) * .9992, px, rnd.uniform(50, 150) * (rnd.choice((1, 3, 9)) if i == 109 else 1)])
    H.append(rows)
    k = T.calc([tuple(r) for r in rows])
    g = {(a, b) for a, b, _ in T.signals(k, {"brk": True, "vwap": True})}
    B.append([any(a == "B" for a, _ in g), any(a == "A" for a, _ in g), k["vr"]])
code = "const nf=(v,d)=>v.toFixed(d);" + fn("dnRadCalc") + fn("dnRadRow") + """
const H=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(H.map(k=>{const x=dnRadCalc(k);return [dnRadRow(x,{brk:true})[3],dnRadRow(x,{vwap:true})[3],x.vr]})));"""
out = json.loads(subprocess.run(["node", "-e", code], input=json.dumps(H), capture_output=True, text=True, check=True).stdout)
chk(all(a[0] == b[0] for a, b in zip(out, B)), "kırılım sonucu bottan farklı")
chk(all(a[1] == b[1] for a, b in zip(out, B)), "VWAP sonucu bottan farklı")
chk(all(abs(a[2] - b[2]) < 1e-9 for a, b in zip(out, B)), "hacim katı farklı")
chk(sum(b[0] for b in B) > 30 and sum(b[1] for b in B) > 30, f"örneklerde yeterli sinyal yok: {sum(b[0] for b in B)} / {sum(b[1] for b in B)}")
chk(tuple(re.search(r"DN_COINS = \[([^\]]+)", js)[1].replace("'", "").split(", ")) == T.COINS, "coin listesi bottan farklı")
for ad in ("dnRadCalc", "dnRadRow", "dnRadH", "dnRadar"):
    chk(not re.search(r"cloudPatch|cloudPut|localStore", fn(ad)), ad + " bir şey yazıyor")
v = fn("dnVwap")
chk(v.count("cloudPatch") == 1 and re.search(r"if \(d\?\.on === true\) \{\s*d\.vwap = true;\s*if \(cloud\)\s*was = true;\s*\}", v) and len(re.findall(r"\bd\.\w+ = ", v)) == 1 and "DN_VARM" in v, "VWAP düğmesi yalnız açık masada, iki dokunuşla, yalnız vwap yazmalı")
h = rd("docs/hareket.js")
chk(not re.search(r"cloudPatch|cloudPut|tfetch|fetch\(|localStor|S\.settings", h), "hareket katmanı veri okuyor / yazıyor")
chk(re.search(r"function mvCount\(key, el\) \{\s*if \(LANG !== 'tr'\)\s*return;", h) and "n._s !== st.src" in h, "sayaç İngilizcede çalışmaz, yeni veride hemen bırakır")
chk("prefers-reduced-motion" in h and "mvLess.matches" in h, "hareketi azalt ayarı")
c = rd("docs/index.html")
chk(c.index('src="hareket.js') < c.index('src="app.js') and "hareket.js" in rd("docs/sw.js") and "hareket" in rd("tools/surum.py") and "docs/hareket.js" in rd(".github/workflows/denetim.yml"), "hareket.js yayın listelerinde")
g = c[c.index("1.209.0 · Gece"):c.index("1.209.0 · Küçük hareketler")]
chk(all(l.lstrip().startswith(("[data-theme=dark]", "/*", "--", "══", "açık temanın")) or not l.strip() or "══" in l or "──" in l for l in g.split("\n")[1:]), "gece katmanı açık temaya dokunuyor")
print("KALDI: " + " · ".join(bad) if bad else f"{n} kontrol geçti")
sys.exit(1 if bad else 0)
