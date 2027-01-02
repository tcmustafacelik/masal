"""1.235.0: radardaki ve pozisyon satırlarındaki düğmeler gerçekten bir iş yapar (UZUN / KISA 1.209.0'dan beri basılınca hiçbir şey yapmıyordu:
.ladd yakalayıcısı basışı durduruyor, işi yapacak dinleyici de düğmeyi tanımıyordu). Basış yalnız onay penceresini açar, istek yazmaz.
Çalıştır: python3 tools/test_dugme.py"""
import json, os, re, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
from bot import settings
rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
JS = r"""
const h=require(process.argv[1])(undefined,{masal_pw:'x'}),out=[],ok=(c,n)=>out.push([!!c,n]),DEF=JSON.parse(process.argv[2]),n=Date.now();
const pos=(s)=>({sym:s,side:'UZUN',lev:20,entry:2,now:2.01,stop:1.9,tp:2.2,margin:5,pnl:.1,ts:n-1e6,why:'kırılım'});
const ada=q=>['BTC','SOL','DOGE'].map((c,i)=>({i:c+q,p:5,g:-i,vr:.5,t:5.1,h:i===1?1:0,kw:i===2?'ters pozisyon var':''}));
h.g.__S={updated:n,fx:46,settings:{...DEF,budget:2000,gspot:{...DEF.gspot,on:true,budget:50,max_loss:15},deneme:{...DEF.deneme,on:true,brk:true,budget:25,lev_auto:true,start:1},denemeh:{...DEF.denemeh,on:true,brk:true,budget:25,start:1}},
 strategies:{live:{armed:true,cash:1200,equity:1200,start_cash:1000,positions:[{inst:'ETH-TRY',qty:1,avg:1,price:1,cost:1,since:n,lots:1}],recent:[],watch:{items:ada('-TRY')}}},gspot:{uni:60,warm:60,watch:ada('-USDT')},
 gspotr:{phys:20,cash:20,positions:[{inst:'ETH-USDT',sym:'ETH',qty:1,avg:1,px:1,val:1,cost:1,pnl:0,ts:n,lots:1}],trades:[]},denr:{start:1,on:true,funded:25,equity:25,positions:[pos('XRP')],trades:[],sync:n},denh:{start:1,on:true,funded:25,equity:25,positions:[pos('AMD')],trades:[],sync:n},haber:{bans:[]},port:{hold:false}};
h.g.J=x=>JSON.parse(JSON.stringify(x));h.run("S=__S;orig=J(S.settings);draft=null;token='t'");
h.g.__K=[];h.run("cloudPatch=async()=>{__K.push('YAZDI');return true};hsShut=()=>false;const __o=openDnOpen;openDnOpen=(c,s)=>__K.push('aç '+c+' '+s);openDnAdd=c=>__K.push('ekle '+c);openAl=(k,i)=>__K.push('al '+k+' '+i)");
// sahte öğe: yalnız bu düğmenin sınıfı ve data-* alanları; dinleyiciler tarayıcı sırasıyla (önce yakalama) çalışır
const el=s=>{const at={},d={};for(const m of s.matchAll(/([\w-]+)="([^"]*)"/g))at[m[1]]=m[2];for(const k in at)if(k.startsWith('data-'))d[k.slice(5)]=at[k];
  const e={dataset:d,disabled:/ disabled/.test(s),classList:{contains:c=>(at.class||'').split(' ').includes(c)},getAttribute:k=>at[k]??null,parentElement:null,textContent:'',
    closest:q=>q.split(',').some(p=>{p=p.trim();if(/[\s>:#]/.test(p))return false;const t=p.match(/^[a-z]+/)?.[0],c=[...p.matchAll(/\.([\w-]+)/g)].map(x=>x[1]),a=[...p.matchAll(/\[([\w-]+)(?:="([^"]*)")?\]/g)];
      return (!t||t==='button')&&(t||c.length||a.length)&&c.every(x=>e.classList.contains(x))&&a.every(x=>at[x[1]]!==undefined&&(x[2]===undefined||at[x[1]]===x[2]))})?e:null,matches:()=>false};return e};
const bas=s=>{const t=el(s);h.g.__K.length=0;let dur=false;const ev={target:t,preventDefault(){},stopPropagation(){dur=true},stopImmediatePropagation(){dur=true},type:'click'},L=h.lis.click||[],c=L.cap||new Set();
  for(const f of [...L.filter(x=>c.has(x)),null,...L.filter(x=>!c.has(x))]){if(f===null){if(dur)break;continue}try{f(ev)}catch(e){h.g.__K.push('HATA '+e.message)}}return h.g.__K.slice()};
const dug=t=>[...t.matchAll(/<button[^>]*>/g)].map(m=>m[0]);
for(const [v,k] of [['fut','k'],['viop','h']]){h.run(`RD_ALL.${k}=true;showView('${v}');for(const c of DN_M.${k}.coins){DN_RD.v[c]={vr:1,up:.003,dn:.02,vw:0,turn:0,px:100,atr:.2};DN_SP[c]={ct:.001,lot:.01,min:.01,lev:50}}`);
  const B=dug(h.run('dnRadH()')).filter(x=>x.includes('data-dnopen')),c0=h.run(`DN_M.${k}.coins.length`);ok(B.length===2*(c0-1)-(k==='k'?1:0),v+': açık olmayan her coinde UZUN ve KISA (Spot\'ta elde olan ETH\'de yalnız UZUN) '+B.length);
  for(const b of B){const c=b.match(/data-dnopen="(\w+)"/)[1],s=b.match(/data-sd="(-?1)"/)[1],r=bas(b);ok(r.join()===`aç ${c} ${s}`,`${v} ${c} ${s}: onay penceresi bir kez açılır → ${r.join()||'hiçbir şey'}`)}
  const P=dug(h.run(`dnPosH(dnR('${k}').positions[0])`)).filter(x=>x.includes('data-dnadd'));ok(P.length===1&&bas(P[0])[0]?.startsWith('ekle '),v+': Ekle');
  ok(!h.run('dnRadH()').match(new RegExp(`data-dnopen="${k==='k'?'XRP':'AMD'}"`)),v+': açık coinde UZUN / KISA yok')}
for(const k of ['spot','global']){const B=dug(h.run(`msRadarH('${k}')`)).filter(x=>x.includes('ladd'));ok(B.length===3,k+' radarında Al');for(const b of B)ok(bas(b).join()===`al ${k} ${b.match(/data-in="([^"]+)"/)[1]}`,k+': Al '+b);
  const P=dug(h.run(`msPosH('${k}',msPos('${k}')[0],'')`)).filter(x=>x.includes('ladd'));ok(P.length===1&&bas(P[0])[0]?.startsWith('al '),k+': Ekle')}
// onay penceresi açılırken de istek yazılmaz
h.g.__K.length=0;h.run("__o('BTC',1)");ok(!h.g.__K.length,'pencere açmak istek yazmaz');
// yakın olan üstte, yüzde ve "az kaldı" doğru
h.run("showView('fut');DN_RD.v.DOGE={vr:5.5,up:.001,dn:.05,vw:0,turn:0,px:100,atr:.2};DN_RD.v.SOL={vr:0,up:.03,dn:.05,vw:0,turn:0,px:100,atr:.2};DN_RD.v.CL={vr:6.5,up:-.001,dn:.05,vw:0,turn:0,px:100,atr:.2}");
const t=h.run('dnRadH()'),ad=[...t.matchAll(/<div><b>([^<]+)</g)].map(x=>x[1]);ok(ad[0]==='Petrol (CL)'&&ad[1]==='DOGE'&&ad[ad.length-1]==='SOL','sıra: '+ad.join());ok(t.includes('%100')&&t.includes('şart tamam')&&t.includes('az kaldı')&&t.includes('2 yakın'),'yakınlık yazıları');
h.run("S.denr.funded=0");ok(!h.run('dnRadH()').includes('data-dnopen')&&h.run('dnRadH()').includes('henüz para yok'),'parasız masada düğme yerine sebep');h.run("S.denr.funded=25;S.settings.paused=true;orig=J(S.settings)");ok(h.run("msState('global')[0]")==='BEKLEMEDE'&&h.run("msGates('global')[0][1]")===false,'Spot beklemedeyken Global de beklemede görünür');h.run("S.settings.paused=false;orig=J(S.settings)");ok(h.run("msState('global')[0]")==='ÇALIŞIYOR','Global çalışıyor');
h.run("S.strategies.live.paused=true");ok(h.run("msState('spot')[0]")==='KAPALI'&&h.run("msGates('spot')[0][1]")===false&&h.run("msActH('spot')").includes('Masa KAPALI'),'Spot kapalıyken üst durum, kapılar ve masa düğmesi aynı');ok(h.run("msGates('spot')[0][2]").startsWith('Kapalı:'),'Spot kapalı açıklaması beklemede demiyor');h.run("S.strategies.live.paused=false");ok(h.run("msState('spot')[0]")==='ÇALIŞIYOR','Spot yeniden açıkken çalışıyor görünür');
// geniş liste: radarda görünür, elle açılır; botun kendisinin de açtıkları (6. değer 1) işaretlenir, hepsi açılıyorsa işaret kalkar
h.run("S.denr.wide=[['PEPE',20,10,.1,.1],['SUI',10,1,.1,.1],['BTC',5,1,1,1]];for(const c of ['PEPE','SUI'])DN_RD.v[c]={vr:c==='SUI'?9:.5,up:c==='SUI'?-.001:.02,dn:.05,vw:0,turn:0,px:1,atr:.002};S.denr.equity=1e4");
ok(h.run("dnSyms('k').join()")==='BTC,ETH,SOL,HYPE,XRP,ZEC,DOGE,CL,BZ,PEPE,SUI','semboller '+h.run("dnSyms('k').join()"));
{const t=h.run('dnRadH()'),B=dug(t);for(const c of ['PEPE','SUI'])for(const s of [1,-1]){const b=B.find(x=>x.includes(`data-dnopen="${c}"`)&&x.includes(`data-sd="${s}"`));ok(b&&bas(b).join()===`aç ${c} ${s}`,'geniş liste elle açma '+c+s)}
 ok(t.includes('bot açmaz, elle açabilirsin')&&t.includes('İşaretli 9 coinde')&&t.includes('dakikada bir, mum kapanınca'),'bot açmaz yazısı');h.run("S.denr.wide[1][5]=1");ok(h.run('dnRadH()').includes('İşaretli 10 coinde')&&!h.run('dnRadH()').includes('bot açmaz'),'botun açtığı ek coin işaretli');h.run("S.denr.wide[0][5]=1");ok(!h.run('dnRadH()').includes('İşaretli')&&h.run("msAgents('atilim')[0][3]")==='11 coini izliyor','hepsini bot açıyorsa ayrım yok '+h.run("msAgents('atilim')[0][3]"));h.run("S.denr.wide.forEach(w=>w.length=5)");ok(h.run("msAgents('atilim')[0][3]")==='9 coini izliyor · radarda 11','avcı sayısı');ok(h.run("dnSp('SUI').lev")===10&&h.run("dnCoinLev('PEPE',DN_RD.v.PEPE)")<=20&&h.run("dnSp('BTC').lev")===50,'kaldıraç bottan gelen sınırı geçmez');
 h.g.__K.length=0;h.run("__o('PEPE',-1)");ok(!h.g.__K.length&&h.els.qText.innerHTML.includes('en çok 20×'),'geniş listede onay penceresi')}
// artımlı mum okuma: son 3 mum eskilerin üstüne yazılır, boşluk varsa baştan okunur
(async()=>{const Q=9e5,T=Math.floor(Date.now()/Q)*Q,mum=(i,v)=>[String(T-i*Q),'1','2','0.5','1','1','1',String(v),'0'];let U=[];
 h.g.__cev=(u)=>{if(!u.includes('AAA'))return new Promise(()=>{});U.push(u);const m=+u.match(/limit=(\d+)/)[1];return Promise.resolve({json:()=>({data:Array.from({length:m},(_,i)=>mum(i,U.length*1000+i))})})};h.run("tfetch=u=>__cev(u)");
 await h.run("dnRow('AAA')");await h.run("dnRow('AAA')");const k=h.run("DN_RW.AAA.k");ok(U.length===2&&U[0].includes('limit=110')&&U[1].includes('limit=3'),'ikinci okuma yalnız 3 mum '+U.map(x=>x.slice(-9)));
 ok(k.length===110&&k[109][4]===2000&&k[107][4]===2002&&k[106][4]===1003&&k.every((r,i)=>!i||r[0]-k[i-1][0]===Q),'mumlar eksiksiz ve sıralı');
 h.run("DN_RW.AAA.k=DN_RW.AAA.k.slice(0,105)");await h.run("dnRow('AAA')");ok(U[U.length-1].includes('limit=110')&&h.run("DN_RW.AAA.k.length")===110,'boşluk varsa baştan okunur');
console.log(JSON.stringify(out));process.exit()})();
"""
r = subprocess.run(["node", "-e", JS, f"{R}/tools/ekran_dene.cjs", json.dumps(settings.DEFAULTS)], capture_output=True, text=True, timeout=120)
assert r.returncode == 0 and r.stdout.strip(), r.stderr[-1500:]
o = json.loads(r.stdout.strip().split("\n")[-1])
# yerinde güncelleme (morphN): iş sürerken kilitlenen düğme, iş bitince açılır
js = rd("docs/app.js")
i = js.index("function morphN(")
kod = js[i:js.index("\n}", i) + 2] + r"""
const el=(at)=>({nodeType:1,nodeName:'BUTTON',dataset:{},childNodes:[],at,get attributes(){return Object.entries(this.at).map(([name,value])=>({name,value}))},getAttribute(k){return this.at[k]??null},setAttribute(k,v){this.at[k]=v},hasAttribute(k){return k in this.at},removeAttribute(k){delete this.at[k]}});
const a={childNodes:[el({class:'btn'})]},o=[];for(const at of [{class:'btn',disabled:''},{class:'btn on'}]){morphN(a,{childNodes:[el(at)]});o.push('disabled' in a.childNodes[0].at)}console.log(JSON.stringify([o,a.childNodes[0].at.class]))"""
o.append([json.loads(subprocess.run(["node", "-e", kod], capture_output=True, text=True, check=True).stdout) == [[True, False], "btn on"], "iş bitince düğme kilitli kalıyor"])
# her düğmenin data-* alanını dinleyen bir yer var mı (bütün ekranlar)
src = {f: rd(f"src/{f}.ts") for f in ("app", "masa", "ayar", "deneme", "meme", "kurallar", "ofis", "hisse", "hareket")}
hep = "\n".join(src.values())
ladd = next(l for l in src["app"].split("\n") if "'.ladd'" in l)
swb = "\n".join(l for l in src["app"].split("\n") if l.startswith("swipeBox("))
for f, s in src.items():
    for b in set(re.findall(r"<button\b[^>]*", s)):
        ad = re.findall(r"\bdata-([a-z]+)", b)
        if not ad or " id=" in b:
            continue
        cl = (re.search(r'class="([^"]*)', b) or ["", ""])[1]
        yer = ladd if "ladd" in cl else hep
        sec = any(re.search(rf"\[data-{a}[\]=]|dataset\.{a}\b", hep) for a in ad)
        o.append([any(f"dataset.{a}" in yer for a in ad) if "ladd" in cl else sec or ("swb" in cl and any(f"dataset.{a}" in swb for a in ad)), f"{f}: düğmeyi dinleyen yok: {b[:110]}"])
bad = [n for c, n in o if not c]
print("KALDI: " + "\n  ".join(bad) if bad else f"{len(o)} kontrol geçti")
sys.exit(1 if bad else 0)
