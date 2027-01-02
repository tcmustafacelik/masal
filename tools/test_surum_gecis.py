#!/usr/bin/env python3
"""1.260.0: yeni sürüm açık telefona kendiliğinden geçer; yarıda kalacak iş varken geçmez, döngüye girmez. Derlenmiş app.js'ten alınan bölüm node'da sahte sayfayla çalışır."""
import json
import os
import subprocess
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
js = open(os.path.join(R, "docs/app.js"), encoding="utf-8").read()
i, j = js.index("let upV = ''") if "let upV = ''" in js else js.index("let upV"), js.index("let splashT0")
k = js.index("const vcmp")
kod = """
let T=1e12,giden=[],dinle={},kutu={},saklama={},guncel=0,durum={v:'1.2.0'};Date.now=()=>T;
const eller={};for(const q of ['qsh','setv','histv','kuralv','masav'])eller[q]={hidden:true};
const document={hidden:false,activeElement:null,acik:'',querySelector:s=>document.acik&&s.includes(document.acik)?{}:null,getElementById:q=>eller[q]||null,addEventListener:(n,f)=>dinle[n]=f};
const addEventListener=(n,f)=>dinle['w_'+n]=f,localStorage={getItem:q=>saklama[q]??null,setItem:(q,v)=>{saklama[q]=String(v)}},location={href:'https://x.y/masal/',replace:u=>giden.push(u)};
const C={controller:{},addEventListener:(n,f)=>{kutu[n]=f},getRegistrations:async()=>[{active:C.controller,installing:null,waiting:null,update:async function(){guncel++;this.installing={state:'installed',addEventListener(){}};kutu.controllerchange()}}]};
Object.defineProperty(globalThis,'navigator',{value:{serviceWorker:C},configurable:true});
const setInterval=()=>0,updLine=()=>0;let APP_VERSION='1.1.0',remoteVer=null,VIEW='home',KV_MODE='q',KV_GS=false,DU=null,KV_BUSY='',DN_BUSY=false,KM_BUSY=false,nBusy=false,AS={busy:false,h:[]},DN_ON=false,dnEdit=()=>true,dnDirty=()=>true,netW=0,netWT=0;
async function checkVersion(){remoteVer={version:durum.v}}
""" + js[k:js.index("async function checkVersion", k)] + js[i:j] + """
const bekle=()=>new Promise(r=>setTimeout(r,5));
(async()=>{await bekle();const o={};
const dene=async(ad,kur,coz)=>{giden.length=0;saklama={};T+=1e7;upTouch=T-60000;kur();await upAuto();await bekle();o[ad]=giden.length;coz()};
const bos=()=>{};
await dene('bosta',bos,bos);o.adres=giden[0]||'';
await dene('dokunuyor',()=>{upTouch=T-5000},bos);
await dene('pencere',()=>{eller.qsh.hidden=false},()=>{eller.qsh.hidden=true});
await dene('ayarlar',()=>{eller.setv.hidden=false},()=>{eller.setv.hidden=true});
await dene('pin',()=>{document.acik='.pinv'},()=>{document.acik=''});
await dene('yazi',()=>{document.activeElement={tagName:'INPUT'}},()=>{document.activeElement=null});
await dene('tutar',()=>{VIEW='kasa';KV_MODE='t'},()=>{VIEW='home';KV_MODE='q'});
await dene('giden',()=>{netW=1},()=>{netW=0});
await dene('yenigitti',()=>{netWT=T-60000},()=>{netWT=0});
await dene('taslak',()=>{DN_ON=true},()=>{DN_ON=false});
await dene('asistan',()=>{AS.busy=true},()=>{AS.busy=false});
await dene('arkada',()=>{document.hidden=true},()=>{document.hidden=false});
await dene('ayni',()=>{APP_VERSION='1.2.0'},()=>{APP_VERSION='1.1.0'});
giden.length=0;saklama={};T+=1e7;upTouch=T-6e4;await upAuto();await upAuto();T+=300000;await upAuto();o.dongu=giden.length;for(let q=0;q<6;q++){T+=700000;await upAuto()}o.encok=giden.length;
giden.length=0;saklama={};T+=1e7;upTouch=T-20000;document.hidden=true;dinle.visibilitychange();T+=10000;document.hidden=false;upTouch=T-30000+1000;dinle.visibilitychange();await bekle();o.donus=giden.length;
giden.length=0;saklama={};T+=1e7;netW=1;await applyUpdate();o.dugme=giden.length;netW=0;o.guncel=guncel;
console.log(JSON.stringify(o));process.exit(0)})()"""
r = subprocess.run(["node", "-e", kod], capture_output=True, text=True, timeout=60)
if r.returncode:
    sys.exit("node: " + r.stderr[-1500:])
o, bad = json.loads(r.stdout), []


def ok(c, t):
    if not c:
        bad.append(f"{t}: {o}")


ok(o["bosta"] == 1 and "v=1.2.0" in o["adres"], "boştayken kendisi geçmiyor")
for a in "dokunuyor pencere ayarlar pin yazi tutar giden yenigitti taslak asistan arkada ayni".split():
    ok(o[a] == 0, f"'{a}' varken sayfa yenilendi")
ok(o["dongu"] == 1 and o["encok"] == 3, "yenileme döngüsü sınırı")
ok(o["donus"] == 1, "uygulamaya dönünce beklemeden geçmiyor")
ok(o["dugme"] == 1, "Güncelle düğmesi her durumda çalışmalı")
ok(o["guncel"] == 1, "aynı sürüm bir kez indirilmeli")
# satış / aktarım komutu: daha yazma isteği çıkmadan (sırada, okurken) sayaç dolu olmalı
ok(js.count("return netBusy(p)") == 2, "komut ve ayar kaydı baştan sona sayılmıyor")
if bad:
    print("HATA:\n" + "\n".join(bad))
    sys.exit(1)
print("sürüm geçişi: 18 denetim geçti")
