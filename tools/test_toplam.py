#!/usr/bin/env python3
"""1.210.0: her masanın toplam kâr/zararı bütün ekranlarda tek yerden (deskNet) gelir. Kaynak denetimi + node'da hesap (kurgu rakamlar)."""
import json
import os
import re
import subprocess
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
app, mm = rd("src/app.ts"), rd("src/meme.ts")
bad, n = [], 0


def ok(c, t):
    global n
    n += 1
    if not c:
        bad.append(t)


js = rd("docs/app.js")
i = js.index("const ledR")
j = js.index("function dkTxt")
kod = "let S=null;const liveEquity=x=>x.equity,spotBase=x=>x.start_cash,liveG=x=>x,liveF=x=>x,isStk=s=>s==='NVDA',mmR=()=>S.memer,mmLocked=()=>false;" + js[i:j]
kod += """
const zc=v=>v,dnR=k=>k==='h'?S.denh:S.denr,USDTTRY=50,sellPrice=(i,p)=>i==='AAA'?p+1:p,spotMove=x=>(x.positions||[]).reduce((a,p)=>a+p.qty*(sellPrice(p.inst,p.price)-p.price),0)||0,mmPl=p=>(+p.val||(p.np?+p.cost:0)||0)-(+p.cost||0);const D={strategies:{live:{equity:100,start_cash:100,pending_cut:500,positions:[{inst:'AAA',qty:2,price:10,pnl:3}],recent:[]}},gspotr:{pnl:-9},levr:{pnl:2,coins:[{inst:'NVDA-USDT',realized:-1}],trades:[],positions:[{sym:'BTC',pnl:0.5},{sym:'NVDA',pnl:-0.25}]},
 memer:{start:1,pnl:0.01,coins:[],positions:[{val:3,cost:2},{val:0,cost:9,np:true}]},denr:{total:1,upl:-0.5},denh:{total:-2,upl:0.25},
 pnl:{spot:{n:4,pnl:-70},global:{n:5,pnl:0.07},fut:{n:10,pnl:1.5},hisse:{n:13,pnl:0.5},simya:{n:68,pnl:-40}}};
const K=['spot','global','fut','hisse','simya','atilim','ahis'],o=[];S=D;o.push(K.map(deskNet));
S={...D,pnl:{}};o.push(K.map(deskNet));S={strategies:{}};o.push(K.map(deskNet));console.log(JSON.stringify(o));"""
o = json.loads(subprocess.run(["node", "-e", kod], capture_output=True, text=True, check=True).stdout)
ok(o[0] == [-65, -9, 2, 0.25, -39, 0.5, -1.75], f"defterli toplamlar: {o[0]}")
ok(o[1] == [0, -9, 0.5, -1.25, 1, 0.5, -1.75], f"defter yokken masanın listesi: {o[1]}")
ok(all(v is None for v in o[2]), f"veri yoksa boş: {o[2]}")
ok(not re.search(r"R2\.pnl|MR\.pnl|\+GS\.pnl|fpS\[0\]=|liveEquity\(sp\)-spotBase\(sp\)", app), "ekran kendi toplamını hesaplıyor (deskNet kullan)")
ok(app.count("deskNet(") >= 6 and "deskNet('spot')" in rd('src/masa.ts') and "deskNet('simya')" in mm, "ekranlar deskNet kullanmıyor")
ok("tarihinden beri" not in app and "since: R.start" not in app, "Simya toplamı sıfırlama tarihinden sayılıyor")
ok("Masada 16 TL" not in rd("tools/en_src.py"), "çeviri örneğinde gerçek bakiye")
# 1.210.1: defter (bot) — kurgu rakamlar
sys.path.insert(0, R)
from bot import deneme, pnl  # noqa: E402
t = lambda s, v, ts=1, **k: {"ts": ts, "side": "SAT", "sym": s, "pnl": v, **k}
st = {"memer": {"trades": []}, "meme": {"trades": [t("SANAL", -25)]}, "live": {"trades": [t("AAA", -100, reason="Trend avcısı · stop"), t("BBB", 7, 2)]},
      "gspotr": {"trades": [t("CCC", -3, reason="Trend avcısı · stop")]}, "levr": {"trades": [{"ts": 5, "side": "UZUN", "sym": "ZZZ", "pnl": -2}]}, "hsec": {"all": ["ZZZ"]}}
L = pnl.public(st)
ok(L["simya"]["n"] == 0, "sanal Simya satışı gerçek deftere girdi")
ok(L["trend_tr"]["pnl"] == -100 and L["trend_gl"]["pnl"] == -3 and "pnl" not in L["trend"] and "pnl" not in L["all"], "TL ile USDT toplandı")
st["hsec"]["all"] = []
L = pnl.public(st)
ok(L["hisse"]["pnl"] == -2 and L["fut"]["n"] == 0, "hisse listeden çıkınca aynı işlem iki masaya yazıldı")
st["pnl"].pop("tsp")
st["pnl"]["d"].update(trend={"pnl": -103, "n": 2}, trend_tr=None, trend_gl=None)
st["pnl"]["seen"] = [x.replace("trend_tr|", "trend|").replace("trend_gl|", "trend|") for x in st["pnl"]["seen"]]
L = pnl.public(st)
ok(L["trend_tr"]["pnl"] == -100 and L["trend_gl"]["n"] == 1 and L["spot"]["n"] == 1, "eski trend kaydı ayrılmadı")
D = {**deneme.blank(), "trades": [{"ts": 1, "pnl": -4.0}, {"ts": 2, "pnl": 1.0}]}
a = deneme.public({"denr": D})
deneme._cut(D, D["trades"][:1])
D["trades"] = D["trades"][1:]
b = deneme.public({"denr": D})
ok((a["total"], a["closed"], a["win_rate"]) == (b["total"], b["closed"], b["win_rate"]) == (-3.0, 2, 50), f"Atılım toplamı geçmiş silinince değişti: {a['total']} → {b['total']}")
q = {}
for z in range(30):
    pnl.add(q, "simya", t("SIM", -1, z))
for z in range(4100):
    pnl.add(q, "fut", {"ts": z, "side": "UZUN", "sym": "BTC", "pnl": 1})
ok(not pnl.add(q, "simya", t("SIM", -1, 29)) and len(q["pnl"]["seen"]) <= pnl.KEEP_SEEN, "iz tavanı dolunca eski satış ikinci kez sayıldı")
print("KALDI: " + " · ".join(bad) if bad else f"{n} kontrol geçti")
sys.exit(1 if bad else 0)
