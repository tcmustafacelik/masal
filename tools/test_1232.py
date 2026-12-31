"""1.232.0: Kasalar tek pencere. Her yolun gönderdiği istek sabit, formlar alt pencere (qsh) açmaz, yenileme tutarı ve kimliği korur.
Ağ yok, para taşınmaz. Çalıştır: python3 tools/test_1232.py"""
import json, os, re, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
from bot import settings
rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
JS = r"""
const h=require(process.argv[1])(undefined,{masal_pw:'x'}),out=[],ok=(c,n)=>out.push([!!c,n]),DEF=JSON.parse(process.argv[2]);
const N=1798742400000,A='0x'+'a'.repeat(40),B='0x'+'b'.repeat(40);
h.g.__S={updated:N,fx:46,settings:{...DEF,budget:4000,gspot:{...DEF.gspot,on:true,budget:100},xfer:{wd_on:true,daily_max:500},meme:{...DEF.meme,wallet:'w',on:true,real:true}},strategies:{live:{armed:true,cash:1200,equity:1200,start_cash:1000,positions:[],recent:[],watch:{items:[]}}},
 gspotr:{phys:20,cash:20.37,fund_res:15,positions:[],trades:[]},memer:{addr:'w'.repeat(30),value:80,sol:.4,solpx:150,positions:[],trades:[],dust:[{ccy:'m1',usd:.4}]},
 xfer:{usdtry:46,g_fund:60.5,g_tfree:12.25,g_val:140,tr_total:90,free_tl:2300,day_sum:20,daily_max:500,kasa:{usd:75,usdt:70.12,eth:.001},dep:{g:A,tr:B},jobs:[],log:[],dust:{tr:[{ccy:'AAA',usd:.3},{ccy:'CCC',usd:.7}],g:[]}},haber:{bans:[]},port:{}};
h.g.__K=[];h.g.__T=[];h.run("Date.now=()=>"+N+";S=__S;orig=JSON.parse(JSON.stringify(S.settings));draft=null;token='t';VIEW='kasa';cloudPatch=async(f,m)=>{const o={gspot:{budget:100}};f(o,true);__K.push(o);return true};toast=x=>__T.push(String(x))");
const val=(id,v)=>{h.run(`document.getElementById('${id}')`).value=v},J=JSON.stringify,son=()=>{const k=h.g.__K.splice(0);return k};
for(const i of ["xfGo","mxGo","gbGo","dGo"])h.run(`document.getElementById("${i}")`).lastChild={};
const cl=()=>{h.run("kvClose();KV_DESK=false;XF_BOT=false;S.xfer.jobs=[]");h.els.xfAmt&&(h.els.xfAmt.value='',h.els.xfAmt.disabled=false);h.els.xfGo&&(h.els.xfGo.disabled=false,h.els.xfGo.lastChild={});h.els.mxGo&&(h.els.mxGo.disabled=false);h.els.mxAmt&&(h.els.mxAmt.value='');son()};
const id=x=>String(x).replace(/^(kv|x|d)[0-9a-z]+?(t?)$/,(m,a)=>a+(m.endsWith('t')?'#t':'#'));
const req=k=>(k.xfer_req||[]).map(({ts,...r})=>({...r,id:id(r.id),...(r.next?{next:id(r.next)}:{})}));
(async()=>{
// tek dokunuş
const Q={'tr>g':[{amt:25,src:'bos',pct:50,id:'kv#',dir:'tr2g'}],'tr>k':[{amt:24.8,src:'bos',pct:50,id:'kv#',dir:'tr2g',then:'k'}],'tr>m':[{amt:25,src:'bos',pct:50,id:'kv#t',dir:'tr2g',next:'kv#'},{id:'kv#',dir:'g2m',amt:25,src:'bos',wait:true,via:'tr'}],
 'g>tr':[{amt:36.37,src:'bos',pct:50,id:'kv#',dir:'g2tr'}],'g>m':[{amt:36.37,src:'bos',pct:50,id:'kv#',dir:'g2m'}],'g>k':[{amt:36.17,src:'bos',pct:50,id:'kv#',dir:'g2k'}],
 'm>g':[{amt:28.5,src:'bos',pct:50,id:'kv#',dir:'m2g'}],'m>tr':[{amt:28.5,src:'bos',pct:50,id:'kv#',dir:'m2g',then:'tr'}],'m>k':[{amt:28.3,src:'bos',pct:50,id:'kv#',dir:'m2g',then:'k'}],'k>m':[{id:'kv#',dir:'g2m',amt:35.06,src:'bos',wait:true,via:'k'}]};
for(const y in Q){cl();const [f,t]=y.split('>');h.run(`KV_FROM='${f}';KV_TO='${t}'`);await h.run('kvSend(50)');const k=son();ok(k.length===1&&J(req(k[0]))===J(Q[y]),`%50 ${y} `+J(k.map(req)));ok(k.every(x=>x.gspot.budget===100),y+' masa bütçesi aynı')}
for(const t of ['g','tr']){cl();h.run(`KV_FROM='k';KV_TO='${t}'`);await h.run('kvSend(50)');ok(!son().length,'KASA istek yazmaz, sayfa açar: '+t);ok(h.run('KV_MODE')==='t'&&h.els.kvForm.innerHTML.includes('trust://send')&&h.els.kvForm.innerHTML.includes((t==='g'?A:B)+'&amount=35.06'),'KASA sayfası adres ve tutar '+t)}
cl();h.run("KV_FROM='g';KV_TO='m'");await h.run('kvSend(100)');{const k=son();ok(J(req(k[0]))===J([{amt:93.12,src:'bos',pct:100,id:'kv#',dir:'g2m',wait:true,via:'masa'}])&&k[0].gspot.budget===79.63,'Global hepsi: masa boş nakdi bütçeden düşer '+J(k))}
// tutar gir
const M={'tr>g':{dir:'tr2g',amt:12.5,src:'bos'},'g>tr':{dir:'g2tr',amt:12.5,src:'bos'},'g>k':{dir:'g2k',amt:12.5,src:'bos'}};
for(const y in M){cl();const [f,t]=y.split('>');h.run(`KV_FROM='${f}';KV_TO='${t}';KV_MODE='t';renderXfer()`);val('xfAmt','12.5');const i0=h.run('xfId');h.run('renderXfer();renderXfer()');ok(h.run('xfId')===i0&&h.els.xfAmt.value==='12.5','yenileme tutarı ve kimliği korur '+y);await h.els.xfGo.onclick();await 0;const k=son();ok(k.length===1&&J(req(k[0]))===J([{id:'x#',...M[y]}]),`tutar ${y} `+J(k.map(req)));ok(h.run('KV_MODE')==='q','gidince form kapanır '+y)}
const G={'g>m':[{id:'x#',dir:'g2m',amt:12.5,src:'bos'}],'tr>m':[{id:'x#t',dir:'tr2g',amt:12.5,src:'bos'},{id:'x#',dir:'g2m',amt:12.5,src:'bos',wait:true,via:'tr'}],'k>m':[{id:'x#',dir:'g2m',amt:12.5,src:'bos',wait:true,via:'k'}],
 'm>g':[{id:'x#',dir:'m2g',amt:57,src:'bos',solall:true}],'m>tr':[{id:'x#',dir:'m2g',amt:57,src:'bos',solall:true,then:'tr'}],'m>k':[{id:'x#',dir:'m2g',amt:57,src:'bos',solall:true,then:'k'}]};
for(const y in G){cl();const [f,t]=y.split('>');h.run(`KV_FROM='${f}';KV_TO='${t}';KV_MODE='t';renderXfer()`);if(f!=='m')val('mxAmt','12.5');h.run('renderXfer()');await h.els.mxGo.onclick();const k=son();ok(k.length===1&&J(req(k[0]))===J(G[y]),`tutar ${y} `+J(k.map(req)))}
// yol değişince önceki yolun seçimi kalmaz
cl();h.run("KV_MODE='t';KV_FROM='m';KV_TO='k';renderXfer();KV_FROM='g';KV_TO='m';renderXfer()");val('mxAmt','9');await h.els.mxGo.onclick();ok(J(req(son()[0]))===J([{id:'x#',dir:'g2m',amt:9,src:'bos'}]),'yol değişince form baştan kurulur');
// istek giderken yol değişirse: istek dokunulan yolun, yanlış yolun Trust Wallet sayfası açılmaz
{const cp=h.run('cloudPatch');let ac;h.g.__cp=cp;h.g.__bek=()=>new Promise(r=>ac=r);h.run('cloudPatch=async(f,m)=>{await __bek();return __cp(f,m)}');
cl();h.run("KV_FROM='g';KV_TO='m';KV_MODE='t';renderXfer()");val('mxAmt','12.5');let p=h.els.mxGo.onclick();h.run("KV_FROM='k';renderXfer()");ac();await p;ok(J(req(son()[0]))===J([{id:'x#',dir:'g2m',amt:12.5,src:'bos'}])&&!h.els.kvForm.innerHTML.includes('trust://'),'giderken KASA seçilirse gönderme sayfası çıkmaz');
cl();h.run("KV_FROM='k';KV_TO='m'");p=h.run('kvSend(50)');h.run("KV_TO='tr'");ac();await p;ok(son().length===1&&!h.els.kvForm.innerHTML.includes('trust://')&&h.g.__T.some(x=>x.includes('Trust Wallet')),'yol değiştiyse yalnız uyarı');h.run('cloudPatch=__cp')}
// kapalı yollar form açmaz
cl();h.run("orig.xfer.wd_on=false;KV_MODE='t';KV_FROM='m';KV_TO='k';renderXfer()");ok(h.els.kvForm.innerHTML.includes('Çekim izni kapalı')&&!h.els.kvForm.innerHTML.includes('mxGo'),'çekim izni kapalıyken form yok');h.run("orig.xfer.wd_on=true");
cl();h.run("S.xfer.dep={};KV_MODE='t';KV_FROM='k';KV_TO='g';renderXfer()");ok(h.els.kvForm.innerHTML.includes('Adres henüz gelmedi'),'adres yokken uyarı');h.run("S.xfer.dep={g:'"+A+"',tr:'"+B+"'}");
// geri al, küçük bakiye
cl();h.run('KV_GS=true;openGsBack()');val('gbAmt','5');h.run('renderXfer()');await h.els.gbGo.onclick();{const k=son();ok(k.length===1&&k[0].gspot.budget===95&&!k[0].xfer_req,'Global spot geri al '+J(k))}ok(!h.run('KV_GS'),'geri al kapanır');
cl();h.els.dGo&&(h.els.dGo.disabled=false);h.run("openDust('tr');renderXfer()");await h.els.dGo.onclick();{const k=son(),d=k[0]?.dust?.[0];ok(k.length===1&&d.ex==='tr'&&d.to==='TRY'&&J(d.ccys)===J(['AAA','CCC']),'küçük bakiye '+J(k))}ok(h.run('DU')===null,'küçük bakiye kapanır');
// başka ekrana geçince ve geri tuşunda form kapanır
h.run("KV_MODE='t';renderXfer();S=null;showView('home')");ok(h.run('KV_MODE')==='q','ekran değişince form kapanır');
console.log(JSON.stringify(out))})().catch(e=>{ok(false,e.stack);console.log(JSON.stringify(out))});
"""
r = subprocess.run(["node", "-e", JS, os.path.join(R, "tools", "ekran_dene.cjs"), json.dumps(settings.DEFAULTS)], capture_output=True, text=True, timeout=60)
if r.returncode or not r.stdout.strip():
    sys.exit("node: " + (r.stderr or "")[-1500:])
L = json.loads(r.stdout.strip().split("\n")[-1])
app, mem = rd("src/app.ts"), rd("src/meme.ts")
kas = app[app.index("/* ---------- Para aktarımı"):app.index("/* ---------- Coin ayrıntısı")]
sim = mem[mem.index("function mmXfer("):]
L += [["qsh" not in kas and "qText" not in kas and "qHead" not in kas, "Kasalar alt pencere kullanmaz"], ["qsh" not in sim and "qText" not in sim, "Simya formu alt pencere kullanmaz"],
      ["VIEW === 'kasa' && (KV_MODE === 't'" in app[app.index("function backLayer"):app.index("history.pushState({masal: 1}")], "geri tuşu formu kapatır"],
      [all(kas.count(f'id="{i}"') == 1 for i in ("kvForm", "kvGsM", "kvDuM", "kvX")), "form yerleri tek"]]
bad = [n for c, n in L if not c]
print("\n".join("EKSİK " + b for b in bad) or f"{len(L)} kontrol geçti")
sys.exit(1 if bad else 0)
