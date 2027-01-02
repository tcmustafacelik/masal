"""1.261.0: Kasalar ekranı. Her aktarım tek düz cümle (kesik yazı, "0,00 USDT geri kondu" yok); Temizle yalnız biteni görünümden kaldırır,
süren ve sonucu belirsiz iş kalır; zaman buluta yazılır. Ağ yok, para taşınmaz; tutarlar uydurma. Çalıştır: python3 tools/test_1261.py"""
import json, os, re, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
from bot import settings, transfer as T
rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
# botun düşen işe yazabildiği bütün sabit yazılar (yeni yazı eklenince burada da sınansın)
MSG = [m for f in ("bot/transfer.py", "bot/meme_aktar.py") for m in re.findall(r'raise RuntimeError\(f?"([^"]{6,})"', rd(f))]
MSG = [re.sub(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", "5.25", m) for m in MSG]
JS = r"""
const h=require(process.argv[1])(undefined,{masal_pw:'x'}),out=[],ok=(c,n)=>out.push([!!c,n]),DEF=JSON.parse(process.argv[2]),MSG=JSON.parse(process.argv[3]),G=process.argv[4];
const N=1798742400000,J=(id,stage,msg,t,x={})=>({id,dir:'tr2g',amt:12.5,ts:N-t,stage,msg,steps:[[N-t,'req','istek alındı'],[N-t+1000,stage,msg]],...x});
h.g.__S={updated:N,fx:46,settings:{...DEF,meme:{...DEF.meme,wallet:'w'}},strategies:{live:{armed:true,cash:0,equity:0,start_cash:0,positions:[],recent:[]}},okx:{ok:true},haber:{bans:[]},port:{},
 xfer:{usdtry:46,g_fund:0,g_val:0,tr_total:0,free_tl:0,day_sum:0,daily_max:500,log:[[N-1000,'İptal: OKX TR 12.5 USDT · iptal edildi; 0.00 USDT alım-satım hesabına geri kondu'],[N-5000,'Yatırma bölüştürülecek: OKX TR → OKX Global 1234.50 USDT (19.500 TL)'],[N-9000,"Bölüştürme yapılmadı (iptal edildi): para gönderilmedi"]],
 jobs:[J('bitti','done',"OKX Global'e ulaştı",9000),J('iptal','failed','iptal edildi; 0.00 USDT alım-satım hesabına geri kondu',8000,{src:'split'}),J('olmadi','failed','Global → Simya: SOL emri verilmedi. İstenen 12.40 USDT, OKX sınırı ve masa rezervleri sonrası kullanılabilir 0.00 USDT. Global hesap geçmişini kontrol et.',7000,{dir:'g2m'}),
  J('belirsiz','failed',"SOL çekiminin sonucu 24 saattir öğrenilemedi; yeniden istemeden önce OKX Global'in çekim geçmişine bak",6000,{dir:'g2m'}),J('sira','new','sırada',5000),J('yol','sent','zincirde onay bekleniyor',4000)]}};
h.g.__K=[];h.g.__T=[];h.run("Date.now=()=>"+(N+7200000)+";S=__S;orig=JSON.parse(JSON.stringify(S.settings));draft=null;token='t';VIEW='kasa';sel='live';cloudPatch=async(f,m)=>{const o={notify:{topic:'t',cleared:5}};f(o,true);__K.push(o);S.settings.notify={...S.settings.notify,...o.notify};return true};toast=x=>__T.push(String(x))");
const ids=()=>h.run('kvJobs().map(j=>j.id)').join(),de=x=>x.replace(/&#0?39;/g,"'"),B=()=>{h.run('renderXfer()');return de(h.els.kvB.innerHTML)},L=()=>h.els.kvL.innerHTML;
(async()=>{
let b=B();
ok(!/\.\.\.|0[.,]00 USDT alım-satım/.test(b),'kesik yazı / sıfır tutar yok');ok((b.match(/data-xj=/g)||[]).length===6,'altı iş görünür');ok(b.includes('Temizle')&&L().includes('Temizle'),'iki Temizle düğmesi');
ok(b.includes('Para gönderilmedi')&&b.includes("SOL alınamadı; para OKX Global'de kaldı")&&!b.includes('SOL emri verilmedi'),'satırda kısa sonuç');
h.run("XJ_ON='olmadi'");ok(B().includes('SOL emri verilmedi'),'uzun sebep ayrıntıda');h.run("XJ_ON='sira'");ok((B().match(/Sırada/g)||[]).length===1,'aynı söz iki kez yazmaz');h.run("XJ_ON=''");
ok(L().includes('1.234,50')&&L().includes('19.500 TL'),'kayıtta tutar biçimi ');
for(const m of MSG){const w=h.run(`xjSay({dir:'g2m',stage:'failed',msg:${JSON.stringify(m)}})`);ok(w&&w.length<=170&&!/\.\.\.$/.test(w)&&!/undefined|NaN/.test(w),'sonuç cümlesi: '+m)}
ok(h.run(`xjSay({dir:'tr2g',stage:'failed',msg:"iptal edildi: ${G}"})`).includes('boşta yok'),'gitmiş para: yeri uydurulmaz');
ok(h.run(`xjSay({dir:'tr2g',stage:'failed',msg:'iptal edildi; 12.50 USDT alım-satım hesabına geri kondu'})`)==="Gönderilmedi; para OKX TR'de.",'geri konan para');
// yeniden denenecek iş, sonucu belirsiz ağ hatası, TL'ye dönüş yazısı, okunmamış bakiye
h.run("__A={...S.xfer.jobs[0],stage:'failed',msg:'x',again:1}");ok(h.run("xjOver(__A)")===false&&h.run("xjSay(__A)").includes('yeniden denenecek')&&h.run("xjTag(__A)")[0]==='TEKRAR','yeniden denenecek iş temizlenmez');
for(const m of ['yanıt alınamadı','<urlopen error timed out>','50004: x','50026: x'])ok(h.run(`xjOver({stage:'failed',msg:${JSON.stringify(m)}})`)===false,'belirsiz: '+m);
ok(h.run("xjSay({dir:'g2tr',stage:'done',msg:'',tl:500})").includes('TL oldu')&&h.run("xjSay({dir:'g2tr',stage:'done',msg:''})").includes('görülmedi'),'TL yalnız görüldüyse yazar');
// Temizle
await h.run("kvClear('xj_clr')");ok(ids()==='belirsiz,sira,yol','yalnız biten kalkar '+ids());
const k=h.g.__K[0];ok(k&&k.notify.xj_clr===N-7000+1000&&k.notify.cleared===5&&!k.xfer&&!k.xfer_cancel&&!k.clear,'buluta yalnız zaman yazılır '+JSON.stringify(k));
ok(k.notify.xj_clr<N,'telefon saati ileriyse yeni aktarım gizlenmez');ok(!B().includes('data-kvclr'),'temizlenecek kalmayınca düğme yok');
h.run("{const j=S.xfer.jobs.find(x=>x.id==='sira');j.stage='done';j.msg=\"OKX Global'e ulaştı\";j.steps.push([N0=Date.now(),'done',j.msg])}");ok(ids()==='belirsiz,sira,yol','temizlemeden sonra biten listede kalır');
ok(h.run("S.xfer.jobs.length")===6,'botun iş kaydına dokunulmaz');
await h.run("kvClear('xl_clr')");ok(!h.run('kvLog().length')&&!L().includes('xlr'),'kayıt temizlenir');h.run("S.xfer.log.unshift([Date.now(),'İstek: yeni'])");ok(h.run('kvLog().length')===1,'yeni kayıt görünür');
// öteki cihaz: yalnız buluttaki zamanla da aynı görünür
h.run("for(const k of ['xj_clr','xl_clr'])localStorage.removeItem('masal_'+k)");ok(h.run('kvLog().length')===1&&!ids().includes('bitti'),'öteki cihaz uyar');
// bulut yazılamazsa söylenir
h.run("cloudPatch=async()=>false");await h.run("kvClear('xl_clr')");ok(h.g.__T.at(-1).includes('öteki cihazlara yazılamadı'),'yazılamadıysa söyler');
// bekleyen aktarım denetimi temizlemeden etkilenmez
h.run("S.xfer.jobs.find(x=>x.id==='yol').ts=Date.now()");ok(h.run("xPending('tr2g')")===true,'süren aktarım varken ikincisi açılmaz');
// boş para yokken
h.run("KV_FROM='g';KV_TO='m';KV_MODE='q';renderXfer()");ok(h.els.kvQ.innerHTML.includes("gönderilecek boş para yok")&&!h.els.kvQ.innerHTML.includes('boş yok')&&(h.els.kvQ.innerHTML.match(/dokunulmaz/g)||[]).length===1,'boş para yazısı bir kez '+h.els.kvQ.innerHTML.replace(/<svg.*?<\/svg>/g,''));
console.log(JSON.stringify(out));process.exit(0)})().catch(e=>{console.error(e);process.exit(1)});
"""
r = subprocess.run(["node", "-e", JS, os.path.join(R, "tools/ekran_dene.cjs"), json.dumps(settings.DEFAULTS), json.dumps(MSG), T.GONE], capture_output=True, text=True)
if r.returncode:
    print(r.stderr[-1500:]); sys.exit(1)
out = json.loads(r.stdout.strip().split("\n")[-1])
# ayar: iki zaman bot ayarında tanımlı (yoksa _merge atar, öteki cihaz görmez), yedekten dönünce korunur, bozuk değer botu durdurmaz
out += [[all(settings.DEFAULTS["notify"].get(k) == 0 for k in ("xj_clr", "xl_clr")), "varsayılan ayar"],
        ["'xj_clr', 'xl_clr'" in rd("src/kurallar.ts"), "yedekte korunur"], [settings._soft("notify.xj_clr"), "bozuk değer zararsız"], [len(MSG) > 25, f"bot yazıları bulundu {len(MSG)}"]]
bad = [n for c, n in out if not c]
print(f"{len(out) - len(bad)} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
