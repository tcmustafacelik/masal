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
    B.append([any(a == "B" for a, _ in g), any(a == "A" for a, _ in g), k["vr"], k["atr"] / k["c"]])
code = "const nf=(v,d)=>v.toFixed(d);" + fn("dnRadCalc") + fn("dnRadRow") + """
const H=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(H.map(k=>{const x=dnRadCalc(k);return [dnRadRow(x,{brk:true})[3],dnRadRow(x,{vwap:true})[3],x.vr,x.atr/x.px]})));"""
out = json.loads(subprocess.run(["node", "-e", code], input=json.dumps(H), capture_output=True, text=True, check=True).stdout)
chk(all(a[0] == b[0] for a, b in zip(out, B)), "kırılım sonucu bottan farklı")
chk(all(a[1] == b[1] for a, b in zip(out, B)), "VWAP sonucu bottan farklı")
chk(all(abs(a[2] - b[2]) < 1e-9 for a, b in zip(out, B)), "hacim katı farklı")
chk(all(abs(a[3] - b[3]) < 1e-9 for a, b in zip(out, B)), "ATR farklı")
chk(sum(b[0] for b in B) > 30 and sum(b[1] for b in B) > 30, f"örneklerde yeterli sinyal yok: {sum(b[0] for b in B)} / {sum(b[1] for b in B)}")
from bot import deneme_h as TH
for M, c in ((T, "k"), (TH, "h")):
    m = re.search(r"\b%s: \{ set: '(\w+)', rec: '(\w+)', ak: '(\w+)'.*?coins: \[([^\]]+)" % c, js)
    chk(m and (m[1], m[2], m[3]) == (M.SET, M.KEY, M.AKD) and tuple(m[4].replace("'", "").split(", ")) == tuple(M.COINS), "ekrandaki masa bottan farklı: " + c)
for ad in ("dnRadCalc", "dnRadRow", "dnRadNo", "dnRadH", "dnRadar"):
    chk(not re.search(r"cloudPatch|cloudPut|localStore", fn(ad)), ad + " bir şey yazıyor")
# radar engelleri: en küçük işlem ve stop / tasfiye sınırı botun _open hesabıyla aynı; Global'de eldekine kısa açılmaz
H2 = []
for _ in range(4000):
    lev, sl = rnd.choice(T.LEVS), rnd.choice((0, 50, 125, 5, 3))
    sp = {"ct": rnd.choice((.01, .1, 1, 10)), "lot": rnd.choice((.01, .1, 1)), "lev": sl}; sp["min"] = sp["lot"]
    px = rnd.choice((.05, 1, 60, 800, 1500, 48000)); at = px * rnd.uniform(.001, .03); P = [{"sym": f"X{i}", "margin": rnd.uniform(1, 5), "pnl": rnd.uniform(-1, 1)} for i in range(rnd.randrange(5))]
    eq = rnd.uniform(5, 60); auto = rnd.random() < .5; L = T.lev_for({'lev': lev, 'lev_auto': auto}, at / px, sl); free = max(0.0, eq - sum(p["margin"] + p["pnl"] for p in P))
    want = "stop" if T.lad_sl(L, T.S_ATR * at / px) >= 0.8 / L else "pay" if T.math.floor(T._share(eq, free, L) * L / px / sp["ct"] / sp["lot"] + 1e-9) * sp["lot"] < sp["min"] else ""
    H2.append([{'lev': lev, 'lev_auto': auto}, sp, {"px": px, "atr": at}, P, eq, want])
k2 = "const DN_HI=20,dnSl=(l,b)=>l<=20?b:Math.min(b,.7*(1/l-(l<=50?.0065:.004)-.001));let SET,R,S={};const DN_SP={},dnSet=()=>SET,dnR=()=>R,DN_LADLEV=10,DN_LV=[1,2,3,5,10,20,30,40,50,60,70,80,90,100],kmSt=()=>({lev:{cross_ok:S.cr}}),banAll=()=>[],banKey=x=>x,DNX='k',hsShut=()=>false,dnAk=()=>false;" + js[js.index("const DN_LEVK"):js.index("const dnCoinLev")] + fn("dnRadNo") + """
const H=JSON.parse(require('fs').readFileSync(0,'utf8'));const o=H.map(([lev,sp,x,P,eq])=>{SET=lev;DN_SP.A=sp;R={equity:eq,positions:P};return dnRadNo('A',1,x)});
SET={lev:1};R={equity:1e6,positions:[]};S.gspotr={positions:[{sym:'A'}]};const x={px:1,atr:.001};DN_SP.A={ct:1,lot:1,min:1,lev:0};
const g=[dnRadNo('A',-1,x),dnRadNo('A',1,x)];S.cr=true;g.push(dnRadNo('A',-1,x));console.log(JSON.stringify([o,g]))"""
o2, g2 = json.loads(subprocess.run(["node", "-e", k2], input=json.dumps(H2), capture_output=True, text=True, check=True).stdout)
chk(all((a[:4] == "stop") == (h[5] == "stop") and (a[:5] == "tutar") == (h[5] == "pay") for a, h in zip(o2, H2)), "en küçük işlem / stop engeli bottan farklı")
chk(min(sum(h[5] == w for h in H2) for w in ("", "pay", "stop")) > 200, "engel örnekleri yetersiz")
chk(g2[0].startswith("Spot") and g2[1] == "" and g2[2] == "", f"Global spot kısa engeli {g2}")
s = rd("src/deneme.ts"); s = s[s.index("DN_TEST: "):s.index("const dnTest =")]
chk(all(len(json.loads("[" + m[1] + "]")) == 6 for m in re.finditer(r"\b[bvf]+: \[((?:\[\d+, \d+, -?\d+, \d+, \d+, \d+\](?:, )?)+)\]", s)) and len(re.findall(r"\b[bvf]+: \[\[", s)) == 7, "test tablosu 7 birleşim × 6 kaldıraç")
j3 = subprocess.run(["node", "-e", js[js.index("const DN_LV"):js.index("const DN_RULE")] + "console.log(JSON.stringify([dnTest({brk:true},7),dnTest({brk:true},5),dnTest({brk:true,vwap:true},3),dnTest({},3),dnTest({fund:true},20)]))"], capture_output=True, text=True, check=True).stdout
chk([x and x[:5] for x in json.loads(j3)] == [[63, 41, -23, 26, 71], [63, 41, -23, 26, 71], [80, 46, -56, 20, 70], None, [100, 100, -96, 81, 99]], "test tablosu seçimi " + j3)
v = fn("dnVwap")
chk(v.count("cloudPatch") == 1 and "if (on && !DN_VARM)" in v and re.search(r"if \(y\)\s*d\.vwap = on;", v) and len(re.findall(r"\bd\.\w+ = ", v)) == 1, "VWAP düğmesi yalnız vwap yazmalı; açmak iki dokunuş")
kod = "const DNX='k',DN_M={k:{set:'deneme',nm:'Atılım'}};let DN_VARM=1,DN_BUSY=false,DN_ON=false,S=null,SET,MSG;const dnSet=()=>SET,dnDraw=()=>{},toast=x=>{MSG=x},patchWhy=()=>'';let BUL,DENE;const cloudPatch=async f=>{for(let i=0;i<=DENE;i++)f({deneme:BUL[i]},true);return true};async " + v + """
(async()=>{const o=[];for(const [s,b,d,a] of JSON.parse(process.argv[1])){SET=s;BUL=b;DENE=d;DN_VARM=a;MSG='';await dnVwap();o.push([BUL,MSG,DN_VARM])}console.log(JSON.stringify(o))})()"""
on, off = {"on": True, "brk": True, "vwap": False, "start": 7, "budget": 20}, {"on": True, "brk": True, "vwap": True, "start": 7, "budget": 20}
tek, kap = {"on": True, "brk": False, "fund": False, "vwap": True}, {"on": False, "brk": True, "vwap": False}
q = json.loads(subprocess.run(["node", "-e", kod, json.dumps([[on, [on], 0, 0], [on, [on], 0, 1], [off, [off], 0, 0], [tek, [tek], 0, 0], [on, [kap], 0, 1], [on, [on, kap], 1, 1]])], capture_output=True, text=True, check=True).stdout)
chk(q[0][0][0]["vwap"] is False and q[0][2] == 1, "ilk dokunuş yazmaz")
chk(q[1][0][0] == {**on, "vwap": True} and "VWAP açık" in q[1][1], "ikinci dokunuş yalnız vwap açar")
chk(q[2][0][0] == {**off, "vwap": False} and "VWAP kapalı" in q[2][1], "kapatmak tek dokunuş")
chk(q[3][0][0] == tek, "tek kural VWAP ise kapatılmaz (masa kuralsız kalmaz)")
chk(q[4][0][0] == kap and "Masa kapalı" in q[4][1], "masa kapanmışsa yazılmaz, doğru söylenir")
chk(q[5][0][1] == kap and "Masa kapalı" in q[5][1], "kayıt çakışıp yinelenince de son hâl söylenir")
h = rd("docs/hareket.js")
chk(not re.search(r"cloudPatch|cloudPut|tfetch|fetch\(|localStor|S\.settings", h), "hareket katmanı veri okuyor / yazıyor")
chk("mvCount" not in h and "mvNum" not in h, "para tutarı saydırılmaz (yarı yolda yanlış tutar görünür)")
chk("prefers-reduced-motion" in h and "mvLess.matches" in h, "hareketi azalt ayarı")
c = rd("docs/index.html")
chk(c.index('src="hareket.js') < c.index('src="app.js') and "hareket.js" in rd("docs/sw.js") and "hareket" in rd("tools/surum.py") and "docs/hareket.js" in rd(".github/workflows/denetim.yml"), "hareket.js yayın listelerinde")
g = c[c.index("1.209.0 · Gece"):c.index("1.209.0 · Küçük hareketler")]
chk(all(l.lstrip().startswith(("[data-theme=dark]", "/*", "--", "══", "açık temanın")) or not l.strip() or "══" in l or "──" in l for l in g.split("\n")[1:]), "gece katmanı açık temaya dokunuyor")
print("KALDI: " + " · ".join(bad) if bad else f"{n} kontrol geçti")
sys.exit(1 if bad else 0)
