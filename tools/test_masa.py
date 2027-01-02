"""1.231.0: ortak masa kalıbı (kapılar, ajanlar, kısa durum), ayarlar ve ekranda eski sözcük kalmaması. Çalıştır: python3 tools/test_masa.py"""
import json, os, re, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
from bot import settings
rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
JS = r"""
const h=require(process.argv[1])(undefined,{masal_pw:'x'}),out=[],ok=(c,n)=>out.push([!!c,n]);
const DEF=JSON.parse(process.argv[2]),n=Date.now(),taban=()=>({updated:n,fx:46,settings:{...DEF,budget:2000,risk:{...DEF.risk,daily_loss_pct:5},gspot:{...DEF.gspot,on:true,budget:50,max_loss:15},meme:{...DEF.meme,wallet:'w',on:true,real:true,max_loss:15,max_pos:10,size_pct:15},deneme:{...DEF.deneme,on:true,brk:true,stop_pct:95,budget:25,lev_auto:true,start:1},denemeh:{...DEF.denemeh,on:false,stop_pct:95,budget:0}},
 strategies:{live:{armed:true,cash:1200,equity:1200,start_cash:1000,positions:[],recent:[],watch:{items:[{i:'BTC-USDT',p:100,g:1,vr:1.5},{i:'SOL-USDT',p:5,g:-2,vr:.4}]}}},
 gspotr:{phys:20,cash:20,positions:[],trades:[]},memer:{addr:'w',value:20,sol:.1,solpx:150,positions:[],trades:[]},denr:{start:1,on:true,funded:25,equity:25,positions:[],trades:[],sync:n},haber:{bans:[]},port:{hold:false}});
h.g.J=x=>JSON.parse(JSON.stringify(x));let s=taban();
const kur=f=>{s=taban();f&&f(s);h.g.__S=s;h.run("S=__S;orig=J(S.settings);draft=null")};
const kap=k=>h.run(`msGates('${k}').filter(g=>!g[1]).map(g=>g[0]).join()`),st=k=>h.run(`msState('${k}')[0]`),K=['spot','global','simya'];
kur();for(const k of K){ok(kap(k)==='',k+': her şey yolundayken bütün kapılar açık '+kap(k));ok(st(k)==='ÇALIŞIYOR',k+' çalışıyor '+st(k))}
ok(st('ahis')==='KAPALI'&&kap('ahis').includes('Masa'),'kapalı Hisse');
kur(s=>s.strategies.live.cash=16);ok(st('spot')==='PARA YETERSİZ'&&kap('spot')==='Para','16 TL alıma yetmez '+kap('spot'));
kur(s=>s.strategies.live.cash=50);ok(kap('spot')==='','50 TL yeter');
kur(s=>s.strategies.live.cash=0);ok(st('spot')==='PARA YOK','0 TL');
kur(s=>{s.gspotr.phys=4.9});ok(kap('global')==='Para'&&st('global')==='PARA YETERSİZ','Global 5 altı');
kur(s=>s.strategies.live.paused=true);ok(kap('spot')==='Masa'&&st('spot')==='KAPALI','Spot kapalı');
kur(s=>Object.assign(s.strategies.live,{halted:true,halt_reason:'x'}));ok(kap('spot').includes('Zarar sınırı')&&st('spot')==='DURDU','acil fren');
kur(s=>s.strategies.live.blocked_today=true);ok(st('spot')==='BUGÜN DURDU','günlük sınır');
kur(s=>s.port={hold:true,why:'x'});for(const k of [...K,'atilim'])ok(kap(k).includes('Ortak sınırlar')&&st(k)!=='ÇALIŞIYOR',k+': portföy freni her masada görünür '+st(k));
kur(s=>s.settings.stop_all=true);for(const k of [...K,'atilim'])ok(kap(k).includes('Ortak sınırlar'),k+': Hepsini durdur her masada görünür');
kur(s=>s.haber.bans=[{sym:'DOGE'}]);ok(kap('spot')==='Haber'&&kap('global')==='Haber'&&kap('atilim')==='Haber'&&kap('simya')==='','haber yasağı ilgili masalarda');
kur(s=>s.haber.bans=[{sym:'DOGE'}]);{const g=h.run("msGateH('spot')");ok(g.includes('hepsi açık')&&g.includes('1 COIN')&&!g.includes('KAPALI'),'haber yalnız coini keser: kapı kapalı sayılmaz')}
kur(s=>s.gspotr.halt='x');ok(kap('global').includes('Zarar sınırı')&&kap('spot')==='','Global zarar sınırı yalnız kendi masasında');
kur(s=>s.settings.gspot.on=false);ok(st('global')==='KAPALI'&&kap('spot')==='','kapalı Global öteki masayı etkilemez');
kur(s=>s.gspotr.drift=true);ok(kap('global')==='Borsa eşleşmesi','eşleşmeyen kayıt');
kur(s=>s.strategies.live.positions=[1,2,3].map(i=>({inst:'A'+i+'-USDT',qty:1,avg:1,price:1,cost:1})));ok(kap('spot').includes('Yer'),'coin sınırı doldu '+kap('spot'));
kur();for(const k of ['spot','global','atilim','ahis','simya']){const a=h.run(`msAgents('${k}')`);ok(a.length>=4&&a.every(x=>x.length===5&&x[1]&&x[2]),k+' ajanları')}
ok(h.run("msRadarH('spot')").includes('mum kapanışı bekleniyor')&&h.run("msRadarH('spot')").includes('zirveye %2,0'),'radar satırları');
kur(s=>s.strategies.live.watch={items:[{i:'BTC-USDT',p:1}]});ok(!h.run("msRadarH('spot')").includes('BTC'),'eski botun özetinde radar iskelet gösterir');
ok(['Al-kaç kâr','Al-kaç: 16 sa','elle satış'].map(x=>h.run(`rsn(${JSON.stringify(x)})`)).join()==='kâr al,16 sa,elle satış','gerekçe yazısı');
// her sayfa hatasız çizilir ve eski sözcük geçmez
const kotu=/al-kaç|yenileyici|strateji|geçmiş test|kural testi|test kapısı|\bdeneme\b|futures|memecoin/i,duz=t=>String(t).replace(/<style[\s\S]*?<\/style>/g,'').replace(/<[^>]+>/g,' ');
for(const [ad,kod] of [['spot','msSpot()'],['global','msGlobal()'],['özet',"renderHome();__els.homeBody.innerHTML"],['ajan masası',"masaOn=true;renderMasa();__els.masaBody.innerHTML"]]){let t='';h.g.__els=h.els;try{t=h.run(kod);ok(t&&duz(t).length>200,ad+' çizilir')}catch(e){ok(false,ad+' '+e.stack.slice(0,200))}const m=kotu.exec(duz(t));ok(!m,ad+' eski sözcük: '+(m&&duz(t).slice(Math.max(0,m.index-40),m.index+40)))}
for(const t of ['spot','gspot','fut','viop','meme','kasa','app']){h.g.__els=h.els;try{const x=h.run(`draft=J(orig);STAB='${t}';SECTIONS.forEach(q=>OPEN.add(q.tab+':'+q.t));['spot','gspot','fut','viop','meme'].forEach(q=>OPEN.add('rule:'+q));renderForm();__els.setForm.innerHTML`);ok(duz(x).length>80,'ayar '+t);const m=kotu.exec(duz(x));ok(!m,'ayar '+t+' eski sözcük: '+(m&&duz(x).slice(Math.max(0,m.index-40),m.index+40)))}catch(e){ok(false,'ayar '+t+' '+e.stack.slice(0,300))}}
// 1.258.0: emir günlüğü bütün masaları gösterir; yazı ile sayı ayrı kutulara bölünmez, satırlar tek ölçü
kur(s=>{s.denr={on:true,trades:[{ts:3e12,sym:'SOL',side:'UZUN',pnl:-1,reason:'zarar durdur'},{ts:2e12,sym:'ETH',side:'KISA',pnl:1,reason:'hedef',part:true}],log:[[1e12,'buy','AÇ SOL UZUN 20x · kırılım']]};s.memer={...(s.memer||{}),trades:[{ts:9e11,sym:'PEPE',side:'SAT',pnl:2,usd:5}]}});
{const r=h.run('journalRows(msX())').map(x=>[x[1],x[2].split('-')[0],x[3],x[4]].join());ok(r[0]==='AT,SOL,KAPAT,stop'&&r.includes('AT,ETH,SAT,kademe')&&r.includes('AT,SOL,AL,giriş')&&r.includes('SM,PEPE,SAT,kâr'),'emir günlüğü '+r.slice(0,5).join(' | '))}
kur();h.g.__els=h.els;{h.run('masaOn=true;renderMasa()');const t=h.els.masaBody.innerHTML;ok((t.match(/class="card ozk"/g)||[]).length===5&&!/<header/.test(t),'Ajan masası: beş kart, yapışan başlık yok')}
{const t=h.run("draft=J(orig);STAB='app';OPEN=new Set();renderForm();__els.setForm.innerHTML");ok((t.match(/class="stb/g)||[]).length===7&&t.includes('id="openKural"')&&t.includes('id="clrOld"')&&!t.includes('setIntro'),'Ayarlar: yedi sekme, kayıt satırları')}
// misafir / kilitli: bakiye ve düğme yok
kur(s=>s.strategies.live={locked:true});const g=h.run("lockCard('x')");ok(!/data-(sell|al|ms|desk)=/.test(g),'kilit kartında işlem düğmesi yok');
console.log(JSON.stringify(out));process.exit()
"""
r = subprocess.run(["node", "-e", JS, f"{R}/tools/ekran_dene.cjs", json.dumps(settings.DEFAULTS)], capture_output=True, text=True, timeout=120)
assert r.returncode == 0 and r.stdout.strip(), r.stderr[-1500:]
o = json.loads(r.stdout.strip().split("\n")[-1])
o.append([(lambda s: "cloudPatch" in s and "msArm" in s)(rd("src/masa.ts")), "aç / sat düğmeleri iki dokunuş ister"])
en = json.loads(rd("docs/en.json"))
o.append([not re.search(r'data-al="(?!1")', rd("src/masa.ts") + rd("src/deneme.ts") + rd("src/meme.ts")), "data-al yalnız uyarıda: düğmede kullanılırsa bölüm kapanmaz"])
for f in ("ayar", "masa"):
    o.append([f'src="{f}.js' in rd("docs/index.html") and f"{f}.js" in rd("docs/sw.js") and f in rd("tools/surum.py") and f"docs/{f}.js" in rd(".github/workflows/denetim.yml"), f"{f}.js yayın listelerinde"])
for x in ("spot_yen", "global_yen", "kagit", "trend", "backtest", "alkac_test", "alkac_olc", "egilim"):
    o.append([not os.path.exists(f"{R}/bot/{x}.py") and not re.search(rf"import .*\b{x}\b", rd("bot/loop.py") + rd("bot/run.py")), f"{x} silindi"])
bad = [n for c, n in o if not c]
print("KALDI: " + "\n  ".join(bad) if bad else f"{len(o)} kontrol geçti")
sys.exit(1 if bad else 0)
