/* ---------- Ayarlar ----------
 * Ayrı dosya (docs/ayar.js, app.js'ten önce yüklenir): app.js'teki ortak yardımcıları yalnız çalışırken kullanır.
 * Her masanın kendi sekmesi vardır; içinde aynı sıra: Kural · Para · Koruma. Masayı açıp kapatmak masanın kendi ekranındadır. Bütün masaları ilgilendiren
 * her şey (ortak sınırlar, kara liste, bildirim, yedek, bağlantılar) yalnız Genel sekmesindedir. Yeni alan: SECTIONS'a yaz. */
const P=(o,k)=>k.split('.').reduce((a,x)=>a?.[x],o);
const SETP=(o,k,v)=>{const ks=k.split('.');const last=ks.pop();ks.reduce((a,x)=>a[x],o)[last]=v};
/** Botun yayımladığı ayar kopyası ölçeklenmiştir (çekirdek kurallar + büyütülmüş "En fazla kayıp"). Ayar dosyası
 *  okunamayıp bu kopya düzenlenecekse kullanıcının kendi değerleri (bot: settings.scale "raw") geri konur; yoksa
 *  Kaydet, ölçeklenmiş değerleri kalıcı ayar olarak yazardı. */
function rawSet(st: any): any{if(!st)return null;const o=JSON.parse(JSON.stringify(st));if(o.gspot?.raw){Object.assign(o.gspot,o.gspot.raw);delete o.gspot.raw}return o}
const AK_DESKS=['spot','global','atilim','ahis','simya'],AK_AD: Record<string,string>={spot:'Spot',global:'Global',atilim:'Atılım',ahis:'Hisse',simya:'Simya'};
function gsEff(g: any): any{g=g||{};const b=+g.budget||0,a=splitAdd('gs',g),k=a>0&&b>0?(b+a)/b:1,r=(v: number)=>Math.round(v*100)/100;
  if(g.auto===false)return k>1?{...g,max_loss:r((+g.max_loss||0)*k)}:g;
  return {...g,max_loss:r(b>0?Math.max(+g.max_loss||0,.3*b)*k:Math.max(+g.max_loss||0,.3*a))}}
/** Global bütçe alanının açıklaması: otomatik bölüştürmeyle para eklendiyse etkin bütçe gösterilir; masadaki para azsa yanına yazılır */
function budgetHint(base: string): string{const st: any=(draft as any).gspot||{},a=splitAdd('gs',st),eff=(+st.budget||0)+a,R: any=(S as any)?.gspotr,f=R?gReal(R):null,
    low=f!=null&&eff>0&&f<eff*.9?` · masada şu an ${U(f,2)} var; bot bu kadarıyla çalışır`:'';
  return (a>0?`Otomatik bölüştürmeyle +${U(a,2)} eklendi; etkin bütçe ${U(eff,2)}`:base)+low}
const MIN_ORDER=10;
const pctTL=(p)=>tl((draft.budget||0)*p/100,0);
const sizeTL=(p)=>{const v=(draft.budget||0)*p/100;return v<MIN_ORDER?`${tl(v,2)} (${MIN_ORDER} TL altı, alım yapılamaz)`:tl(v,0)};
/** Spot para ayarlarının uyum denetimi (diff: kaydedince ne değişecek satırı da yazılır) */
function checks(d: Settings = draft, o: Settings = orig || ({} as Settings), diff = true): Check[] {
  const out=[],T=(v,dd=0)=>tl(v,dd),b=+d.budget||0,k=+d.kasa||0,per=b*(+d.grid.lot_pct||0)/100,add=(lv,t,dsc)=>out.push({lv,t,dsc});
  if(b>0&&b<50&&spotLow(S?.strategies?.live))add('info','Masadaki para yetersiz',`Masada ${T(b)} var; Spot 50 TL'nin altında yeni alım açmaz. Hata ya da zarar değildir. ${spotNext()}`);
  else if(per<MIN_ORDER&&b>0)add('bad','Hiç alım yapılmaz',`Her alım ${T(per,2)} çıkıyor; bot ${MIN_ORDER} TL'nin altındaki emirleri göndermez. Alım tutarını en az %${Math.ceil(MIN_ORDER*100/Math.max(b,1))} yap ya da masadaki parayı artır.`);
  const L=S?.strategies?.live,inv=L&&!L.locked?(L.positions||[]).reduce((a,p)=>a+(p.cost||0),0):0;
  if(d.live&&S?.okx&&S.okx.try!=null){
    const free=S.okx.try+(S.okx.usdt_tl||0); // TL + boştaki USDT/USDC/EUR'nun TL karşılığı
    if(free<1&&!inv)add('info','Masada para yok','OKX TR alım-satım hesabı boş; para gelene kadar Spot alım yapmaz. Hata ya da zarar değildir.');
    else if(free<per)add('bad','OKX\'te para yetmiyor',`Alım-satım hesabında ${T(free,2)} var; bir alım için ${T(per)} gerekir. Fonlama'dan Alım-satım'a aktar.`);
    else if(free+inv<b*0.97)add('warn2','OKX\'te para az',`Bot ${T(b)} ile çalışacak ama alım-satım hesabında ${T(free)} boşta${inv?` ve ${T(inv)} coinde`:''} var.`)}
  if(k<b)add('warn2','Üst sınır masadaki paradan küçük',`Üst sınır ${T(k)}, masada ${T(b)}. Kâr ettikçe ekleme hiç çalışmaz; üst sınırı en az ${T(b)} yap.`);
  else if(d.topup.amount>0&&k-b<d.topup.amount)add('info','Kâr ettikçe ekleme yapılamaz',`Üst sınıra ${T(k-b)} kalıyor; ${T(d.topup.amount)}'lik ekleme için yetmez.`);
  if(diff&&orig&&JSON.stringify(o)!==JSON.stringify(clean(d))){
    const ch=[];
    if(o.budget!==d.budget)ch.push(`Masadaki para ${T(o.budget)} → <b>${T(b)}</b>; fark ${b>o.budget?'kullanılabilir paraya eklenir':'kullanılabilir paradan düşülür'}, coinler satılmaz`);
    const oper=o.budget*(+o.grid?.lot_pct||0)/100;
    if(Math.abs(oper-per)>.005)ch.push(`Her alım ${T(oper,oper<10?2:0)} → <b>${T(per,per<10?2:0)}</b>`);
    const ok_=o.budget*(1-o.risk.kill_pct/100),nk=b*(1-d.risk.kill_pct/100);if(Math.abs(ok_-nk)>.5)ch.push(`Acil fren ${T(ok_)} altı → <b>${T(nk)} altı</b>`);
    const od=o.budget*o.risk.daily_loss_pct/100,nd=b*d.risk.daily_loss_pct/100;if(Math.abs(od-nd)>.5)ch.push(`Günlük kayıp sınırı ${T(od)} → <b>${T(nd)}</b>`);
    if((o.quote||'USDT')!==(d.quote||'USDT'))ch.push(`Yeni alımlar <b>${d.quote}</b> paritesinden yapılır; eldeki coinler kendi paritesinde satılır`);
    if(!!o.target?.on!==!!d.target?.on||(d.target?.on&&(o.target?.amount!==d.target?.amount||o.target?.mode!==d.target?.mode)))ch.push(d.target?.on?(d.target.mode==='total'?`Toplam para <b>${T(d.target.amount)}</b> olunca`:`Toplam kâr <b>${T(d.target.amount)}</b> olunca`)+' bütün coinler satılır ve masa durur':'Kâr hedefi kapanır; masa olduğu gibi devam eder');
    if(ch.length)add('info','Kaydedince ne olacak',ch.join('<br>'));
  }
  if(diff&&L&&!L.locked&&d.budget<(o.budget||0)){const cash=L.cash||0,cut=(o.budget||0)-d.budget;
    if(cut>cash)add('info','Bütçe yatırılmış paranın altına iniyor',`Boşta ${T(cash)} var; kalan ${T(cut-cash)} coinler satıldıkça düşülür. Hiçbir coin zorla satılmaz.`)}
  if(!out.some(x=>x.lv==='bad'||x.lv==='warn2'))out.unshift({lv:'ok',t:'Ayarlar uyumlu',dsc:`Her alım ${T(per,per<10?2:0)} · acil fren ${T(b*(1-d.risk.kill_pct/100))} altında · günlük kayıp sınırı ${T(b*d.risk.daily_loss_pct/100)}`});
  return out}
function updateChecks(){const el=document.getElementById('checks');if(!el||!draft)return;
  const IC={bad:'i-stop',warn2:'i-info',info:'i-refresh',ok:'i-check'};
  const cl=checks(),bad=cl.filter(c=>c.lv==='bad'),wn=cl.filter(c=>c.lv==='warn2'),acc=el.closest('.acc') as HTMLElement,sum=document.getElementById('chkSum');
  if(sum)sum.textContent=bad.length?bad[0].t:wn.length?wn[0].t:'Ayarlar uyumlu';
  if(acc){acc.classList.toggle('c-red',!!bad.length);acc.classList.toggle('c-amber',!bad.length&&!!wn.length);acc.classList.toggle('c-violet',!bad.length&&!wn.length);if(bad.length)acc.classList.add('open')} // hata varsa kendiliğinden açılır
  el.innerHTML=cl.map(c=>`<div class="ck ${c.lv}"><span class="ci">${ic(IC[c.lv])}</span><div><b class="t">${c.t}</b><span class="d">${c.dsc}</span></div></div>`).join('')}

/** Bölüm: t başlık (sekme + başlık tekildir) · tab sekme · g öbek · sw anahtarlar [yol, ad, açıklama] · f sayı alanları · s kapalıyken görünen özet */
type Sec = {t: string, tab: string, g: string, i: string, c: string, xk?: string[], sw?: [string, string, string][], f: any[][], s: () => string};
const HSYNC='Açık: borsada elle alınan, satılan ya da dönüştürülen coin masaya katılır ("borsadan alındı" yazar), bot masanın kuralıyla yönetir';
const mmD=(): any=>(draft as any).meme||{};
const SECTIONS: Sec[]=[
 {t:'Masadaki para',tab:'spot',g:'para',i:'i-note',c:'teal',s:()=>`${tl(draft.budget,0)} masada · her alım ${tl((draft.budget||0)*(+draft.grid.lot_pct||0)/100,0)}`,f:[
  ['budget','Masadaki para','Spot masasının işlem yaptığı para','TL',100,100,1e7,0],
  ['grid.lot_pct','Alım tutarı',()=>`Masadaki paranın; şu an ${sizeTL(draft.grid.lot_pct)}`,'%',.5,.5,100,1],
  ['grid.use_pct','Toplam kullanım',()=>`Coinlere en fazla; şu an ${pctTL(draft.grid.use_pct??40)}`,'%',1,5,100,2]]},
 {t:'Kâr ettikçe ekleme',tab:'spot',g:'para',i:'i-grow',c:'green',s:()=>`+${tl(draft.topup.amount,0)} · ${pc(draft.topup.profit_pct)} kârda · üst sınır ${tl(draft.kasa,0)}`,f:[
  ['topup.amount','Ekleme tutarı','Her kâr hedefinde OKX TR\'deki boş paradan','TL',100,0,1e7,0],
  ['topup.profit_pct','Kâr hedefi','Son eklemeden beri','%',.5,.5,100,1],
  ['topup.days','Bekleme süresi','İki ekleme arasında en az','gün',1,0,365,0],
  ['kasa','Üst sınır','Masadaki para eklemelerle bunu geçmez','TL',500,500,1e8,0]]},
 {t:'Zarar sınırı',tab:'spot',g:'koruma',i:'i-dip',c:'red',s:()=>`Günlük ${pc(draft.risk.daily_loss_pct)} · acil fren ${pc(draft.risk.kill_pct)}`,sw:[['spot.hand_sync','Borsadaki elle işlemler',HSYNC]],f:[
  ['risk.daily_loss_pct','Günlük kayıp sınırı',()=>`Şu an ${pctTL(draft.risk.daily_loss_pct)}; aşılırsa o gün alım yok`,'%',.5,.5,50,1],
  ['risk.kill_pct','Acil fren',()=>`${tl(draft.budget*(1-draft.risk.kill_pct/100),0)} altında her şey satılır`,'%',1,1,90,0]]},
 {t:'Kâr hedefi',tab:'spot',g:'koruma',i:'i-target',c:'amber',xk:['target.on','target.mode'],s:()=>{const t=draft.target||{on:false,amount:20000},tot=t.mode==='total',a=tl(t.amount,0);
   return t.on?(tot?`Açık · toplam para ${a} olunca her şey satılır`:`Açık · +${a} kârda her şey satılır`):'Kapalı'},f:[
  ['target.amount','Hedef',()=>draft.target?.mode==='total'?'Masa + OKX TR\'deki yedek bu tutara ulaşınca her şey satılır':'Bu kârda her şey satılır, masa durur','TL',500,100,1e8,0]]},
 {t:'Masadaki para',tab:'gspot',g:'para',i:'i-note',c:'teal',s:()=>{const g=(draft as any).gspot||{};return `Bütçe ${U((+(g.budget??50)||0)+splitAdd('gs',g),0)} · en çok %${nf(+g.use_pct||0,0)} kullanılır`},f:[
  ['gspot.budget','Bütçe',()=>budgetHint('Masanın kullanacağı en fazla para; alım anında Global fon hesabından işlem hesabına geçer'),'USDT',10,0,100000,0],
  ['gspot.use_pct','Toplam kullanım','Coinlere yatırılan toplam, bütçenin bu kadarını aşmaz','%',5,5,100,0],
  ['gspot.coins','İzlenen coin','Hacmi en yüksek USDT pariteleri','adet',5,5,60,0]]},
 {t:'Zarar sınırı',tab:'gspot',g:'koruma',i:'i-dip',c:'red',s:()=>`En fazla kayıp ${U(+gsEff((draft as any).gspot||{}).max_loss||0,0)}`,sw:[['gspot.auto','Zarar sınırı bütçeyle büyüsün','Açık: En fazla kayıp, bütçenin %30\'undan küçük kalmaz; para ekleyince elle artırmak gerekmez'],['gspot.hand_sync','Borsadaki elle işlemler',HSYNC]],f:[
  ['gspot.max_loss','En fazla kayıp',()=>{const g=(draft as any).gspot||{},e=gsEff(g);return g.auto!==false&&+e.max_loss>(+g.max_loss||0)?`Otomatik: şu an ${U(e.max_loss,0)} (bütçeyle büyür)`:+e.max_loss>(+g.max_loss||0)?`Eklenen parayla şu an ${U(e.max_loss,0)} (bütçeyle aynı oranda büyür)`:'Toplam zarar buna ulaşınca yeni alım durur, elle yeniden başlatılır; eldeki coinler kurallarıyla satılır'},'USDT',5,1,100000,0]]},
 {t:'Giriş',tab:'meme',g:'para',i:'i-login',c:'teal',s:()=>`Her girişte %${nf(+mmD().size_pct||0,0)} · en çok ${nf(+mmD().max_pos||0,0)} token`,f:[
  ['meme.size_pct','Giriş payı','Her girişte cüzdandaki boş paranın. Pay 1 USDT altındaysa ve boş SOL yetiyorsa 1 USDT alınır; 0,02 SOL ücret payı kalır','%',1,1,100,0],
  ['meme.max_pos','En fazla açık pozisyon','Aynı anda elde tutulacak token sayısı','adet',1,1,50,0],
  ['meme.max_m5','Tepeden alma sınırı','Son 5 dk\'da bundan çok yükselmişse girmez','%',1,1,200,0],
  ['meme.max_slip','Fiyat etkisi sınırı','Alımda bundan büyük fiyat etkisi varsa almaz','%',.5,.5,20,1],
  ['meme.min_liq','En az likidite','','USDT',1000,1000,1e7,0]]},
 // Simya · Bekçi tuzak kontrolleri (bot/meme.py _trap): RugCheck raporu; rapor okunamazsa girilmez
 {t:'Bekçi kontrolleri',tab:'meme',g:'koruma',i:'i-filter',c:'coral',s:()=>{const m=mmD(),a=[m.need_lp_lock!==false?'havuz kilidi':'',m.no_authority!==false?'yetkiler':'',+m.max_top10>0?`ilk 10 cüzdan ${mmPct(+m.max_top10)}`:''].filter(Boolean);return a.length?a.join(' · '):'Tuzak kontrolleri kapalı'},
   sw:[['meme.need_lp_lock','Havuz kilidi şart','Açık: likidite havuzunun en az %80\'i kilitli ya da yakılmış değilse girmez (halı çekme)'],
   ['meme.no_authority','Yetkisi açık tokene girme','Açık: mint (yeni token basma) ya da dondurma yetkisi duruyorsa girmez']],f:[
  ['meme.max_top10','İlk 10 cüzdan sınırı',()=>+mmD().max_top10>0?'En büyük 10 cüzdanın payı bunu geçiyorsa girmez (havuz adresleri sayılmaz)':'Kapalı (0): cüzdan dağılımına bakılmaz','%',5,0,100,0],
  ['meme.min_age_min','En genç havuz','','dk',5,5,1440,0]]},
 {t:'Zarar sınırı',tab:'meme',g:'koruma',i:'i-dip',c:'red',s:()=>+mmD().max_loss>0?`${U(+mmD().max_loss,0)} zararda masa durur`:'Toplam zarar freni kapalı',sw:[['meme.hand_sync','Cüzdandaki elle işlemler','Açık: Simya cüzdanında elle alınan ya da gelen token masaya katılır ("cüzdandan alındı" yazar), bot masanın kuralıyla yönetir'],['meme.dust_auto','Küçük artıkları SOL\'a çevir','Açık: Simya cüzdanında 1 USDT\'nin altında kalan, masanın tutmadığı token artıkları 6 saatte bir kendiliğinden SOL\'a çevrilir, boşalan hesapların kirası geri alınır']],f:[
  ['meme.max_loss','Toplam zarar freni',()=>+mmD().max_loss>0?'Bu kadar zararda masa durur, tokenler satılır':'Kapalı (0): masa hiç durmaz','USDT',5,0,1e6,0]]},
 {t:'Yeni yatırılan para',tab:'kasa',g:'yatir',i:'i-in',c:'teal',xk:['xfer.auto_split'],s:()=>{const x: any=(draft as any).xfer||{};return (SPLIT_OPTS.find(o=>o[0]===(x.auto_split||'split'))||SPLIT_OPTS[1])[2]+(x.meme_on!==false&&+x.meme_pct>0?` · Simya payı ${pc(+x.meme_pct)}`:'')},
  sw:[['xfer.meme_on','Simya payı','Açık: OKX Global\'e dışarıdan yatırdığın ve (Bölüştür seçiliyken) OKX TR\'ye yatırdığın her paranın aşağıdaki yüzdesi SOL\'a çevrilip Simya cüzdanına gider. Simya öncelikli seçiliyse yatırmanın tamamı zaten Simya\'ya gider. Kapalı: pay ayrılmaz, birikim gönderilmez']],f:[
  ['xfer.meme_pct','Simya payı oranı','Her yeni yatırmadan Simya\'ya ayrılan pay; birikim 5 USDT olunca tek seferde gönderilir. Borsanın en az SOL çekimi daha yüksekse o tutar yazılır ve birikim ona ulaşınca gider (en çok %50)','%',1,0,50,0]]},
 {t:'Aktarım izinleri',tab:'kasa',g:'aktar',i:'i-send',c:'blue',s:()=>{const x: any=(draft as any).xfer||{};return `Günde en çok ${U(x.daily_max||10000,0)} · ${x.wd_on?'KASA çekimi açık':'KASA çekimi kapalı'}`},sw:[['xfer.wd_on','KASA\'ya çekim izni','Açık: borsalardan KASA\'ya çekim yapılabilir. Kapalı: çekim isteğini bot da reddeder; borsalar arası aktarım etkilenmez'],['xfer.use_bot','Aktarımda masa parasını kullan','Açık: Kasalar › Tutar gir masa parası açık başlar. Kapalı: yalnız boş parayla başlar. Tek dokunuşun kendi düğmesi var']],f:[
  ['xfer.daily_max','Günlük aktarım sınırı','Bir günde borsalardan en fazla gönderilecek','USDT',500,10,10000,0]]},
 {t:'Ortak sınırlar',tab:'app',g:'ortak',i:'i-gauge',c:'amber',s:()=>`Günlük ${pc(draft.risk.port_day_pct)} · haftalık ${pc(draft.risk.port_week_pct)} · açık ${pc((draft as any).alkac?.cap_pct??70)}`,f:[
  ['risk.port_day_pct','Günlük düşüş freni','Bütün masalar birlikte bu kadar düşünce yeni alım durur; açık işlemler korunur. 0 = kapalı','%',.5,0,50,1],
  ['risk.port_week_pct','Haftalık düşüş freni','Haftalık birleşik düşüş bu sınırı aşınca yeni alım durur. 0 = kapalı','%',.5,0,80,1],
  ['alkac.cap_pct','Açık işlem sınırı','Bütün masalar birlikte paranın bu kadarını aşınca yeni alım durur','%',5,20,95,0],
  ['alkac.lock_pct','Kilitlenen kâr','Gerçekleşen kârın yeni işleme ayrılmayan payı','%',5,0,80,0],
  ['alkac.dk','Karar süresi','Simya dışındaki bütün masalar girişe bu sıklıkta, mum kapanınca karar verir: 5 ya da 15','dk',10,5,15,0],
  ['alkac.ek','Botun açtığı ek sembol','Atılım ve Hisse\'de bot kendi listesine ek olarak hacmi en yüksek bu kadar sembolde de işlem açar; kalanını radardan yalnız sen açarsın. 51 = radarın tamamı','adet',5,0,51,0]]},
];
const secId=(s: Sec)=>s.tab+':'+s.t;
const STABS: [string,string,string][]=[['spot','i-coins','Spot'],['gspot','i-globe','Global'],['fut','i-flag','Atılım'],['viop','i-trend','Hisse'],['meme','i-bolt','Simya'],['kasa','i-vault','Kasalar'],['app','i-gear','Genel']];
/** Ayar sekmesi → masa (alım satım kuralı) */
const AK_OF: Record<string, string> = {spot: 'spot', gspot: 'global', fut: 'atilim', viop: 'ahis', meme: 'simya'};
const SET_G: Record<string,[string,string,string]>={kural:['i-rules','violet','Kural'],para:['i-wallet','teal','Para'],koruma:['i-shield','red','Koruma'],yatir:['i-bank','teal','Para girişi'],aktar:['i-out','blue','Aktarım'],ortak:['i-layers','amber','Bütün masalarda ortak'],uyg:['i-phone','blue','Uygulama'],kayit:['i-box','gray','Kayıtlar']};
let STAB='spot';

let OPEN=new Set(['kasa:Yeni yatırılan para','kasa:Aktarım izinleri']);
function accOpen(id,title,icon,color,sum,dirty){return `<section class="acc c-${color}${OPEN.has(id)?' open':''}" data-acc="${id}"><button class="acch" type="button"><span class="aic">${ic(icon)}</span><span class="att"><b>${title}</b><small>${sum}</small></span>${dirty?'<i class="dot"></i>':''}<svg class="i chev"><use href="#i-back"/></svg></button><div class="accb">`}
const ACC_END='</div></section>';
/** Açılır bölümle aynı ölçüde, dokununca iş yapan satır */
const setRow=(id: string,icon: string,color: string,title: string,sum: string,end: string,act=0): string=>`<div class="acc c-${color}"><button class="acch${act?' sact':''}" type="button" id="${id}"><span class="aic">${ic(icon)}</span><span class="att"><b>${title}</b><small>${sum}</small></span><span class="aen">${ic(end)}</span></button></div>`;
function secDirty(keys){return keys.some(k=>JSON.stringify(P(draft,k))!==JSON.stringify(P(orig,k)))}
const pc=v=>'%'+String(v).replace('.',',');
/** Açık pozisyon özeti: kaç kârda, kaç zararda, kaç başa baş (|k/z| < 0,005) — renkli, kısa */
function kzd(v: number[]): string {
  const up = v.filter(x => x >= 0.005).length, dn = v.filter(x => x <= -0.005).length, fl = v.length - up - dn;
  const q = [up ? `<b style="color:var(--green)">${up} kâr</b>` : '', dn ? `<b style="color:var(--red)">${dn} zarar</b>` : '', fl ? `<b>${fl} düz</b>` : ''].filter(Boolean);
  return q.length ? `<span class="kzd">${q.join(' · ')}</span>` : '';
}
/** Simya en az likidite (1.186.0): Otomatik ya da elle kilitli değer. Kutulardaki rakam izleme sayacından gelir (bot/meme.py
 *  _liq_bands): havuzu o aralıkta olan tokenlerin 6 saat sonraki tipik sonucu, son 7 gün; elle kilitliyken de ölçülür. */
const pctH=(v: number)=>`${v>0?'+':v<0?'−':''}%${nf(Math.abs(v),0)}`;
const hamBot=(b: any)=>{const n=+b?.n||0,i=(v: number)=>`<i class="${v>=0?'up':'dn'}">${pctH(v)}</i>`;
  return `<small>${n?`ham ${i(+b.med)} · ${nf(n,0)}`:'ham ölçülüyor'}</small><small>${+b?.kn?`botla ${i(+b.kavg)} · ${nf(+b.kn,0)}`:'botla ölçülüyor'}</small>`};
/** Simya en genç havuz (1.189.0): havuzu bundan genç token alınmaz. Rakamlar deneme sayacından (bot/meme.py age_public);
 *  hangi sınır seçilirse seçilsin 5 dakikadan başlayarak ölçülür. */
const AGES=[5,30,60];
function agePick(){const m: any=(draft as any).meme||{},cur=+m.min_age_min||5,B: any=(S as any)?.meme?.yas||{};
  return `<div class="field lvf"><div class="lb"><b>En genç havuz</b><span>Havuzu bu yaştan genç tokene girmez; yaşı dolunca yeniden bakar</span></div>
    <div class="lvt lqt">${AGES.map(v=>`<button type="button" data-ag="${v}" class="${v===cur?'on':''}"><b>${v} dk</b>${hamBot(B[v])}</button>`).join('')}</div>
    ${AGES.includes(cur)?'':`<div class="lqn"><b>Şu anki sınır ${nf(cur,0)} dk</b></div>`}<div class="lqn">Rakamlar: 5–30 dk, 30–60 dk ve 60 dk üstü havuzların sonucu, son 7 gün; ham ve botla, En az likidite ile aynı anlamda</div></div>`}
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('[data-ag]') as HTMLButtonElement;if(!b||!draft)return;
  ((draft as any).meme||((draft as any).meme={})).min_age_min=+b.dataset.ag;renderForm()});
const LIQS=[10000,15000,20000,25000,50000];
function liqPick(){const m: any=(draft as any).meme||{},auto=m.liq_auto!==false,cur=+m.min_liq||10000,Q: any=(S as any)?.meme?.liq||{},B: any=Q.band||{};
  const now=+(Q.auto?Q.val:Q.was)||0,k=(v: number)=>`${nf(v/1000,0)}k`;
  const top=(i: number)=>LIQS[i+1]||Infinity,own=(v: number)=>(+B[v]?.kn||0)>=8, // botla ölçüm yeterliyse uyarı ona, değilse ham çöküş oranına bakar
    bad=auto?[]:LIQS.filter((v,i)=>top(i)>cur&&(own(v)?+B[v].kavg<0:(+B[v]?.n||0)>=8&&(+B[v].med<=-10||+B[v].rug>=.35)));
  return `<div class="field lvf"><div class="lb"><b>En az likidite</b><span>${auto?'Otomatik: bot izlediği havuzların sonucuna göre 10k–25k arasında seçer':'Kilitli: bot bu sınırı değiştirmez'}</span></div>
    <div class="lvt lqt"><button type="button" data-lq="0" class="${auto?'on':''}"><b>Otomatik</b><small>${now?`şu an ${k(now)}`:'bot seçer'}</small></button>
    ${LIQS.map(v=>{const b=B[v];return `<button type="button" data-lq="${v}" class="${!auto&&v===cur?'on':''}${bad.includes(v)?' hi':''}"><b>${k(v)}</b>${hamBot(b)}</button>`}).join('')}</div>
    <div class="lqn">Havuzu o değerle bir üstündeki arasında olan tokenler, son 7 gün. Ham: 6 saat sonraki tipik fiyat değişimi. Botla: zarar kes, kâr al ve ücret sayılınca işlem başına ortalama. Yanındaki token sayısı; 8’den azı fikir vermez</div>
    ${bad.length?`<div class="lqw">${bad.map(v=>{const w=own(v)?`botla işlem başına ortalama ${pctH(+B[v].kavg)}`:`çöken ya da halı çekilen %${nf(+B[v].rug*100,0)}`;return v===50000?`<div>50k üstü: ${w}</div>`:`<div>${k(v)}–${k(top(LIQS.indexOf(v)))}: ${w}</div>`}).join('')}<div>Bu sınırla bot bu tokenleri de alabilir</div></div>`:''}</div>
    ${auto?'':numField(['meme.min_liq','Kilitli değer','Kutulardan seç ya da başka bir değer yaz','USDT',1000,10000,1e7,0])}`}
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('[data-lq]') as HTMLButtonElement;if(!b||!draft)return;
  const v=+b.dataset.lq,m: any=(draft as any).meme||((draft as any).meme={});m.liq_auto=!v;if(v)m.min_liq=v;draft._bad?.delete('meme.min_liq');renderForm()});
function numField([k,label,hint,u,step,min,max,dec]: any[]){
  const v=PV(draft,k),h=typeof hint==='function'?hint():hint;
  return `<div class="field" data-k="${k}"><div class="lb"><b>${label}</b><span class="h">${h}</span><em></em></div>
   <div class="step"><button data-d="-1" aria-label="Azalt">${ic('i-minus')}</button>
   <label class="sv"><input inputmode="decimal" value="${fv(v,dec)}" data-step="${step}" data-min="${min}" data-max="${max}" data-dec="${dec}">
   ${u?`<span class="u">${u}</span>`:''}</label><button data-d="1" aria-label="Artır">${ic('i-plus')}</button></div></div>`}
// En çok coin bulunan pariteler (OKX TR): USDT ~300, EUR ~270, USDC ~270, TRY ~130
const QUOTES: [string,string,string][]=[['USDT','₮','Önerilen'],['USDC','$','Düşük fark'],['EUR','€','Düşük fark'],['TRY','₺','Fark yüksek']];
function tile(on: boolean, key: string, icon: string, name: string, sub?: string): string {return `<button class="tile ${on?'on':''}" data-t="${key}"><span class="ic">${ic(icon)}</span><span class="nm">${name}</span>${sub?`<span class="pc" style="color:var(--muted);font-weight:500">${sub}</span>`:''}</button>`}
/** Al-kaç kuralı masa başına (bot/alkac.py RULES ile aynı değerler; test: tools/test_alkac_ayar.py). Kullanıcı yazmadıysa bu geçerlidir. */
const AK_DEF: Record<string, Record<string, number>> = {
  spot: {tp: 2.2, sl: 1.6, hold: 8, look: 16, coins: 3}, global: {tp: 2.2, sl: 1.6, hold: 8, look: 16, coins: 3},
  atilim: {tp: 3.5, sl: 2.2, hold: 16, coins: 5}, ahis: {tp: 3.5, sl: 2.2, hold: 16, coins: 5}, simya: {tp: 12, sl: 8, hold: 2, part: 50, rest: 24}};
const AK_F: Record<string, [string, string, string, number, number, number, number]> = {
  tp: ['Kâr al', 'Bu kârda satılır', '%', .1, .3, 50, 1], sl: ['Zarar kes', 'Bu zararda satılır; borsadaki stop da buna göre taşınır', '%', .1, .3, 30, 1],
  hold: ['En uzun süre', 'Kâr da zarar da gelmezse satılır', 'saat', .5, .25, 72, 2], look: ['Kırılım', 'Fiyat son kaç saatin en yükseğini aşınca alınır', 'saat', 1, 2, 48, 0],
  rest: ['Kalanın süresi', 'Satılmayan kısım en çok bu kadar tutulur', 'saat', 1, .5, 720, 1],
  coins: ['En fazla açık pozisyon', 'Aynı anda elde tutulacak coin veya hisse', 'adet', 1, 1, 50, 0], part: ['Kârda satılan', 'Kalanı zirveden dönünce satılır; %100 yazarsan hepsi satılır', '%', 10, 10, 100, 0]};
/** Ayar değeri: Al-kaç kuralında boşsa kodun değeri */
/** Bütün masaların ortak girişi (bot: alkac.DEF): karar süresi (dakika) ve Atılım / Hisse'de botun açtığı ek sembol sayısı */
const AK_ORT: Record<string, number> = {'alkac.dk': 15, 'alkac.ek': 51};
/** Botun kullandığı karar süresi; bot henüz yazmadıysa ayardaki */
const akDk = (): number => {const v = +((S as any)?.alkac?.dk ?? PV(orig || (S as any)?.settings || {}, 'alkac.dk')); return v === 5 ? 5 : 15};
/** Karara kalan dakika (mum kapanışı) */
const akLeft = (): string => {const ms = akDk() * 6e4, sec = Math.max(0, Math.ceil((ms - Date.now() % ms) / 1000)); return `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`};
function PV(o: any, k: string): any {const v = P(o, k); if (v != null) return v; if (k in AK_ORT) return AK_ORT[k]; if (!k.startsWith('alkac.r.')) return v; const [, , d, f] = k.split('.'); return akBase(o, d, f)}
/** Yazılmamış alanın değeri: Hisse, Atılım'ın aynısı olduğu için önce Atılım'da yazdığını izler (bot: alkac.rule) */
function akBase(o: any, d: string, f: string): any {return (d === 'ahis' ? P(o, `alkac.r.atilim.${f}`) : null) ?? AK_DEF[d]?.[f]}
/** Kodun değeriyle aynı yazılan alan kayda girmez: kod kuralı ileride değişirse dokunulmamış alan onu izler */
function akSet(k: string, v: number): void {const [, , d, f] = k.split('.'), a: any = (draft as any).alkac || ((draft as any).alkac = {}), r = a.r || (a.r = {}), q = r[d] || (r[d] = {});
  if (akBase(draft, d, f) === v) delete q[f]; else q[f] = v; akPrune(a);
  const l = document.getElementById('akLine'), b = document.getElementById('akBack'); if (l) l.textContent = akRuleLine(d); if (b) b.hidden = !a.r?.[d]; const w = document.getElementById('akLiq'); if (w) w.hidden = !akTight(d);}
function akPrune(a: any): void {for (const d in a.r || {}) if (!Object.keys(a.r[d] || {}).length) delete a.r[d]; if (a.r && !Object.keys(a.r).length) delete a.r}
const akVal = (d: string, f: string): number => +PV(draft || orig || (S as any)?.settings || {}, `alkac.r.${d}.${f}`);
const hrs = (h: number): string => String(+(+h).toFixed(2)).replace('.', ','); // İngilizcede sayı biçimini tx çevirir
/** Kayıtlı kuralın çıkışı (ayar ekranı dışındaki yazılar): kullanıcı değiştirdiyse onun değeri */
function akSaved(desk: string, f: string): number {return +PV(orig || (S as any)?.settings || {}, `alkac.r.${desk}.${f}`)}
function akEnd(desk: string): string {const p = (f: string) => '%' + String(+akSaved(desk, f).toFixed(1)).replace('.', ','); return `kâr ${p('tp')} · zarar ${p('sl')} · en\u00a0çok\u00a0${hrs(akSaved(desk, 'hold'))}\u00a0saat`}
function akRuleLine(desk: string): string {
  const v = (f: string) => akVal(desk, f), pc = (f: string) => '%' + nf(v(f), 1), end = `kâr ${pc('tp')} · zarar ${pc('sl')} · en\u00a0çok\u00a0${hrs(v('hold'))}\u00a0saat`;
  if (desk === 'simya') return `kâr %${nf(v('tp'), 0)} · zarar %${nf(v('sl'), 0)} · en çok ${hrs(v('hold'))} saat · kârda ${v('part') >= 100 ? 'tamamı' : `%${nf(v('part'), 0)} kadarı`} satılır`;
  const s = dnSet(akK(desk));
  return akDn(desk) ? (akLad(desk) ? `3 kademeli kâr +%${DN_LAD[0][0]} / +%${DN_LAD[1][0]} / +%${DN_LAD[2][0]} · ${s.lev_auto ? 'zarar kaldıraca göre' : `zarar %${nf(dnSl(s.lev, v('sl') / 100) * 100, s.lev > DN_HI ? 2 : 1)}`} · en\u00a0çok\u00a0${hrs(v('hold'))}\u00a0saat` : end) : `${nf(v('look'), 0)} saatlik kırılım · ${end}`;
}
/** Kapalı satırdaki kısa özet: tek satıra sığar, tamamı açılınca yazar */
const akShort = (d: string): string => akDn(d) && akLad(d) ? `3 kademeli kâr · en çok ${hrs(akVal(d, 'hold'))} saat` : `kâr %${nf(akVal(d, 'tp'), 1)} · zarar %${nf(akVal(d, 'sl'), 1)} · en çok ${hrs(akVal(d, 'hold'))} saat`;
/** Ucuz giriş sayacı: Atılım ve Hisse birlikte */
const mkSay = (): string => {const a = [dnR('k')?.mk, dnR('h')?.mk].filter(Array.isArray), n = a.reduce((x, y) => x + (+y[0] || 0), 0), h = a.reduce((x, y) => x + (+y[1] || 0), 0); return n ? `Şimdiye kadar ${n} emrin ${h} tanesi ucuz doldu` : ((draft as any)?.alkac?.maker === false ? '' : 'Henüz denenmedi: ilk işlem bekleniyor')};
/** Zarar kes, kaldıraçta tasfiyeye çok yakın mı (bot: stop / fiyat ≥ 0,8 / kaldıraç ise açmaz) */
function akTight(d: string): boolean {const o: any = draft, b = o?.[DN_M[akK(d)].set], lv = akDn(d) ? Math.min(20, b?.lev_auto !== false ? 20 : +b?.lev || 3) : 0; return lv > 0 && akVal(d, 'sl') * lv >= 80}
/** Atılım'da kâr kademeyle mi alınıyor (otomatik ya da 10× ve üstü) */
const akLad = (d: string): boolean => {const s = dnSet(akK(d)); return s.lev_auto || s.lev >= DN_LADLEV};
const akK = (d: string): DnK => d === 'ahis' ? 'h' : 'k', akDn = (d: string): boolean => d === 'atilim' || d === 'ahis';
/** Masanın alım satım kuralı kartı: şu anki kural, alanlar, varsayılana dön; vadeli masalarda bütçe ve kaldıracın yeri */
function ruleSec(): string {
  const d = AK_OF[STAB]; if (!d) return '';
  const own = !!(draft as any)?.alkac?.r?.[d], dn = akDn(d);
  const F = Object.keys(AK_DEF[d]).map(f => {const [n, h0, u, st, mn, mx, dc] = AK_F[f],
      h = f === 'sl' && d === 'simya' ? 'Bu zararda satılır' : dn && f === 'tp' && akLad(d) ? 'Son hedef en az bu uzaklıkta; kâr önce kademelerde alınır' : dn && f === 'sl' ? '20× ve altında geçerli; üstünde kaldıraca göre daha yakına kurulur' : h0;
    return numField([`alkac.r.${d}.${f}`, n, h, u, st, f === 'tp' && d === 'spot' ? .8 : f === 'tp' && d === 'global' ? .4 : mn, mx, dc])}).join('');
  return accOpen('rule:' + d, dn ? 'Çıkış kuralı' : 'Alım satım kuralı', dn ? 'i-exit' : 'i-sliders', 'violet', akShort(d), ruleDirty(d)) + `<div class="card">
    <div class="akrule"><div><span>${AK_AD[d]} şu an</span><b id="akLine">${akRuleLine(d)}</b></div></div>${F}
    <div class="warn" id="akLiq"${akTight(d) ? '' : ' hidden'}>${ic('i-info')}<div>Bu zarar yüzdesi kaldıraca göre çok geniş: tasfiyeye yakın olduğu için masa hiç işlem açmaz. Yüzdeyi ya da kaldıracı düşür.</div></div>
    ${dn ? `<div style="margin:8px 0">${swRow('sw_alkac_maker', swOn('alkac.maker'), 'Ucuz giriş', 'Emir önce 8 saniye kuyrukta bekler; dolarsa daha az ücret ödenir, dolmazsa hemen piyasadan alır. Atılım ve Hisse\'de ortak')}<p class="hint" style="margin:4px 2px 0">${mkSay()}</p></div>` : ''}
    <button type="button" class="btn sm akback" id="akBack" data-akdef="${d}"${own ? '' : ' hidden'}>${ic('i-refresh')}Varsayılana dön</button></div>` + ACC_END;
}
const ruleDirty = (d: string): boolean => secDirty(['alkac.r.' + d, ...(akDn(d) ? ['alkac.maker'] : [])]);
/** Atılım / Hisse: giriş, bütçe ve kaldıraç masanın ekranında ayarlanır; burada özeti ve kısa yolu durur */
function dnSec(k: DnK): string {
  const s = dnSet(k), g = [s.brk ? 'Kırılım' : '', s.vwap ? 'VWAP' : '', s.fund ? 'Fonlama' : ''].filter(Boolean).join(' · ') || 'seçilmedi';
  return `<section><h2><span class="hb c-teal">${ic('i-wallet')}</span>Bütçe, kaldıraç ve giriş</h2><div class="sgrp spad">
    ${[['Bütçe', U(+s.budget || 0, 2)], ['Kaldıraç', s.lev_auto ? 'Otomatik' : s.lev + '×'], ['Giriş', g], ['Zarar sınırı', `bütçenin %${nf(+s.stop_pct || 0, 0)} kadarı`]].map(([a, b]) => `<div class="kmd"><span>${a}</span><b>${b}</b></div>`).join('')}
    <button type="button" class="btn swide" data-akdn="${k}">${ic(DN_M[k].ak === 'ahis' ? 'i-trend' : 'i-flag')}${DN_M[k].nm} ekranında değiştir</button>
    <p class="hint">Risk notu: geçmiş ölçümde bu giriş kuralları kaldıraçla ücretten sonra zarar etti; kaldıraç büyüdükçe kayıp büyür.</p></div></section>`;
}
document.addEventListener('click', e => {const t = e.target as HTMLElement, g = t.closest?.('[data-akdn]') as HTMLElement, d = t.closest?.('[data-akdef]') as HTMLElement;
  if (g) {if (!document.getElementById('savebar')?.hidden) {toast('Önce değişikliği kaydet ya da geri al'); return} const v = DN_M[g.dataset.akdn as DnK].v; showSettings(false); showView(v)}
  else if (d && draft) {const a: any = (draft as any).alkac; if (a?.r) {for (const f of Object.keys(AK_F)) draft._bad?.delete(`alkac.r.${d.dataset.akdef}.${f}`); delete a.r[d.dataset.akdef!]; akPrune(a)} renderForm()}});

function openSettingsTab(t: string){STAB=t;document.getElementById('openSet').click()}
const swKey=(k: string)=>'sw_'+k.replace('.','_');
const secKeys=(s: Sec): string[]=>[...s.f.map(x=>x[0]),...(s.xk||[]),...(s.sw||[]).map(x=>x[0])];
function tabDirty(t: string): boolean{const d=AK_OF[t];
  return SECTIONS.some(s=>s.tab===t&&secDirty(secKeys(s)))||!!d&&ruleDirty(d)||t==='spot'&&secDirty(['quote'])||t==='app'&&secDirty(['notify','ban','haber_mode'])}
/** Bölümün kartı: özel parçalar (bölüştürme, fren kaldırma, hedef türü) + anahtarlar + sayı alanları */
function secCard(s: Sec): string{const id=secId(s);let x='';
  if(id==='kasa:Yeni yatırılan para')x=splitExtra();
  else if(id==='spot:Zarar sınırı')x=spotExtra();
  else if(id==='gspot:Zarar sınırı')x=gspotExtra();
  else if(id==='spot:Kâr hedefi')x=`<div style="margin-bottom:4px">${swRow('tgtSw',!!draft.target.on,'Hedefte dur','Hedefte her şey satılır, masa durur')}</div>
        <div class="field"><div class="lb"><b>Hedef türü</b><span>${draft.target.mode==='total'?'Masadaki para + OKX TR\'deki yedek':'Yalnız kâr (başlangıç parasının üstü)'}</span></div>
        <div class="seg" id="tgtMode"><button type="button" data-m="profit" class="${draft.target.mode!=='total'?'on':''}">Kâr</button><button type="button" data-m="total" class="${draft.target.mode==='total'?'on':''}">Toplam</button></div></div>`;
  return accOpen(id,s.t,s.i,s.c,s.s(),secDirty(secKeys(s)))+`<div class="card">${x}${(s.sw||[]).map(([k,a,b])=>`<div style="margin-bottom:8px">${swRow(swKey(k),swOn(k),a,b)}</div>`).join('')}${s.f.map(field).join('')}</div>`+ACC_END}
function field(a: any[]){return a[0]==='meme.min_liq'?liqPick():a[0]==='meme.min_age_min'?agePick():numField(a)}
const setGrp=(g: string,h: string): string=>h?`<section><h2><span class="hb c-${SET_G[g][1]}">${ic(SET_G[g][0])}</span>${SET_G[g][2]}</h2><div class="sgrp">${h}</div></section>`:'';
function quoteSec(): string{return accOpen('quote','İşlem paritesi','i-pair','blue',`Yeni alımlar ${draft.quote||'USDT'} ile`,secDirty(['quote']))+`<div class="card"><div class="tiles qtiles" data-g="quote">${QUOTES.map(([q,g,sub])=>`<button class="tile ${(draft.quote||'USDT')===q?'on':''}" data-t="${q}"><span class="ic"><b class="qg">${g}</b></span><span class="nm">${q}</span><span class="pc" style="color:var(--muted);font-weight:500">${sub}</span></button>`).join('')}</div>
   <div class="hint" style="margin:8px 2px 0">Yeni alımlar bu paritede yapılır; gereken para TL'den otomatik çevrilir. Eldeki coinler kendi paritesinde satılır. Bütün tutarlar TL karşılığıyla görünür.</div></div>`+ACC_END}
function bindSettingFinder(root: HTMLElement) {
    const input = root.querySelector<HTMLInputElement>('input[type="search"]'), results = root.querySelector<HTMLElement>('.settingHits');
    if (!input || !results)
        return;
    const fold = (s) => s.toLocaleLowerCase('tr').replaceAll('ı', 'i').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    const items: [string, string, string, string][] = [];
    for (const [tab, , name] of STABS) {
        const add = (id, title, words = '') => items.push([tab, id, name + ' · ' + title, fold(name + ' ' + title + ' ' + words)]);
        const d = AK_OF[tab];
        if (tab === 'fut' || tab === 'viop')
            add('budget', 'Bütçe, kaldıraç ve giriş', 'zarar sınırı vwap kırılım fonlama');
        if (d)
            add('rule:' + d, akDn(d) ? 'Çıkış kuralı' : 'Alım satım kuralı', Object.keys(AK_DEF[d]).map(key => AK_F[key]?.[0] || '').join(' '));
        for (const sec of SECTIONS) {
            if (sec.tab === tab)
                add(secId(sec), sec.t, [...sec.f, ...(sec.sw || [])].map(x => x[1]).join(' ') + (tab === 'meme' ? ' solana' : ''));
        }
        if (tab === 'spot') {
            add('quote', 'İşlem paritesi', 'TL USDT');
            add('chk', 'Para denetimi');
        }
        if (tab === 'app')
            add('ban_all', 'Kara liste', 'yasak coin');
    }
    input.oninput = () => {
        const q = fold(input.value.trim());
        results.replaceChildren();
        results.hidden = !q;
        if (!q)
            return;
        const words = q.split(/\s+/);
        for (const [tab, id, label, index] of items) {
            if (!words.every(w => index.includes(w)))
                continue;
            const button = document.createElement('button');
            button.type = 'button';
            button.textContent = label;
            button.onclick = () => {
                STAB = tab;
                if (id !== 'budget')
                    OPEN.add(id);
                renderForm();
                navSave();
                const target = id === 'budget' ? root.querySelector<HTMLElement>('[data-akdn]') : root.querySelector<HTMLElement>(`[data-acc="${id}"] .acch`);
                if (target) {
                    target.focus({ preventScroll: true });
                    target.scrollIntoView({ block: 'center' });
                }
            };
            results.append(button);
        }
        if (!results.childElementCount)
            results.textContent = 'Eşleşen bölüm yok. Masa adını veya ayar adını dene.';
    };
}
function renderForm(){
  delete draft._bad;if(!STABS.some(s=>s[0]===STAB))STAB='spot';
  if(!draft.target)draft.target={on:false,amount:20000,mode:'profit'};
  for(const id of ['linkSec','connSec']){const e=document.getElementById(id);if(e)e.hidden=STAB!=='app'}
  const cards=(g: string)=>SECTIONS.filter(s=>s.tab===STAB&&s.g===g).map(secCard).join('');
  let h=`<div class="stabs" style="--n:${STABS.length}" role="tablist" aria-label="Ayar alanı">${STABS.map(([k,i,n])=>`<button type="button" role="tab" aria-selected="${STAB===k}" class="stb ${STAB===k?'on':''}" data-stab="${k}"><span class="ic">${ic(i)}</span><span class="nm">${n}</span>${tabDirty(k)?'<i class="dot"></i>':''}</button>`).join('')}</div><div class="settingFinder"><label>${ic('i-search')}<input type="search" aria-label="Ayar bölümü ara" placeholder="Ayar ara" autocomplete="off"></label><div class="settingHits" hidden></div></div>`;
  h+=STAB==='fut'?dnSec('k'):STAB==='viop'?dnSec('h'):'';
  h+=setGrp('kural',ruleSec());
  h+=setGrp('para',cards('para')+(STAB==='spot'?quoteSec():''));
  h+=setGrp('koruma',cards('koruma')+(STAB==='spot'?accOpen('chk','Para denetimi','i-rules','violet','<span id="chkSum">değiştirdikçe güncellenir</span>',false)+`<div class="card chk" id="checks"></div>`+ACC_END:''));
  for(const g of ['yatir','aktar'])h+=setGrp(g,cards(g));
  if(STAB==='app')h+=setGrp('ortak',cards('ortak')+banSec())+setGrp('uyg',notifySection()+installSection())
    +setGrp('kayit',setRow('openKural','i-history','teal','Kural geçmişi ve yedekler','Değişiklikler, geri dönüş ve yedek alma','i-chev')
    +setRow('clrOld','i-trash','red','Eski kayıtları temizle','İşlem geçmişi ve kâr/zarar hesabı korunur','i-chev',1)+'<p class="hint sgn">Temizlenenler: canlı akış, aktarım geçmişi, masa günlükleri ve bildirimler.</p>');
  const f=document.getElementById('setForm');f.innerHTML=h;
    bindSettingFinder(f);
  const on=(id: string,fn: ()=>void)=>{const e=document.getElementById(id);if(e)e.onclick=fn};
  f.querySelectorAll<HTMLElement>('[data-stab]').forEach(b=>b.onclick=()=>{STAB=b.dataset.stab;renderForm();window.scrollTo(0,0);navSave()});
  on('openKural',()=>{if(!document.getElementById('savebar').hidden){toast('Önce değişikliği kaydet ya da geri al');return}showSettings(false);showKural(true)});
  on('clrOld',async()=>{if(!token){toast('Önce GitHub bağlantısını kur');return}const t=Date.now(),top=Math.ceil(t/1000);
    const ok=await cloudPatch(o=>{(o as any).clear=t;o.notify={...(o.notify||{} as any),cleared:top}},'Eski kayıtlar temizlendi');
    if(ok){localStore('masal_nclr',String(top));NOTES.length=0;nBadge()}
    toast(ok?'Eski kayıtlar temizleniyor; bot birkaç saniyede uygular':'Temizleme isteği gönderilemedi, tekrar dene',ok?'':patchWhy())});
  f.querySelectorAll<HTMLElement>('[data-acc]>.acch').forEach(b=>b.onclick=()=>{const sec=b.parentElement,id=sec.dataset.acc;sec.classList.toggle('open');
    if(sec.classList.contains('open'))OPEN.add(id);else{OPEN.delete(id);renderForm()}});
  f.querySelectorAll<HTMLElement>('[data-g=quote] .tile').forEach(b=>b.onclick=()=>{draft.quote=b.dataset.t;renderForm()});
  f.querySelectorAll<HTMLElement>('[data-g=asplit] .tile').forEach(b=>b.onclick=()=>{SETP(draft,'xfer.auto_split',b.dataset.t);renderForm()});
  on('tgtSw',()=>{draft.target.on=!draft.target.on;renderForm()});
  document.querySelectorAll<HTMLElement>('#tgtMode button').forEach(b=>b.onclick=()=>{draft.target.mode=b.dataset.m;renderForm()});
  for(const k of ['alkac.maker',...SECTIONS.flatMap(s=>(s.sw||[]).map(x=>x[0]))])on(swKey(k),()=>{SETP(draft,k,!swOn(k));renderForm()});
  on('gsReset',()=>{SETP(draft,'gspot.reset',Date.now());renderForm()});
  on('spotReset',()=>{(draft as any).live_reset=Date.now();renderForm()});
  bindNotify();bindInstall();bindBan();
  f.querySelectorAll<HTMLElement>('.field[data-k]').forEach(bindField);
  refresh();
}
/** Sayı alanı: yazma, − / + düğmeleri, sınır denetimi */
function bindField(el: HTMLElement){const k=el.dataset.k,inp=el.querySelector('input');if(!inp)return;
  // kutu sabit genişlikte; rakam kendi uzunluğu kadar yer kaplar, birimle birlikte ortada durur (yazarken boşluk açılmaz)
  const fit=()=>{inp.style.width=(Math.max(1,inp.value.length)+.4)+'ch'};fit();
  const set = (raw: string, fromBtn?: boolean) => {const mn=+inp.dataset.min,mx=+inp.dataset.max,dc=+inp.dataset.dec;
    const r0=String(raw).trim();let v=dc>0?parseFloat(r0.replace(',','.')):parseFloat(r0.replace(/[.,\s]/g,''));
    const em=el.querySelector('em');
    if(isNaN(v)||v<mn||v>mx){el.querySelector('.step').classList.add('bad');em.textContent=`${nf(mn,dc)} ile ${nf(mx,dc)} arasında olmalı`;draft._bad=(draft._bad||new Set()).add(k)}
    else{el.querySelector('.step').classList.remove('bad');em.textContent='';draft._bad?.delete(k);v=+v.toFixed(dc);if(k==='alkac.dk')v=v<10?5:15;if(k.startsWith('alkac.r.'))akSet(k,v);else SETP(draft,k,v);if(fromBtn)inp.value=fv(v,dc)}
    fit();refresh()};
  inp.oninput=()=>set(inp.value);inp.onblur=()=>{if(!draft._bad?.has(k))inp.value=fv(PV(draft,k),+inp.dataset.dec);fit()};
  el.querySelectorAll<HTMLElement>('button[data-d]').forEach(b=>b.onclick=()=>{const st=+inp.dataset.step;let v=PV(draft,k)+(+b.dataset.d)*st;
    v=Math.min(+inp.dataset.max,Math.max(+inp.dataset.min,v));set(String(+v.toFixed(+inp.dataset.dec)).replace('.',','),true)});
}
/** Kara liste: bütün masalarda ortak; listedeki coinde yeni işlem açılmaz (yeni alım, kademe, elle alım/açma).
 *  Eldeki pozisyon kendi kurallarıyla (kâr al, zarar durdur) satılmaya devam eder. Silmek: satırı sola kaydır. */
function banList(): string[]{return banAll(draft)}
/** Öneriler: masaların elindekileri, zarar ettirenler ve izlenenler (zarar ettiren önce) */
function banSugg(): string[]{const L: any=S?.strategies?.live,have=new Set(banList());
  const c=[...(L?.coins||[]).filter((x: any)=>x.realized+x.open_pnl<0).map((x: any)=>sym(x.inst)),...(L?.positions||[]).map((p: any)=>sym(p.inst)),
    ...[...(((S as any)?.gspotr?.positions)||[])].map((p: any)=>p.sym||sym(p.inst||'')),...[...(dnR('k')?.positions||[]),...(dnR('h')?.positions||[])].map((p: any)=>p.sym)];
  return [...new Set(c.map(banKey))].filter(x=>x&&!have.has(x)).slice(0,12)}
const banTile=(x: string,k: string)=>`<button type="button" class="tile" ${k}="${escH(x)}">${cico(x+'-USDT')}<span class="nm">${escH(x)}</span></button>`;
function banSec(): string{const list=banList(),sg=banSugg();
  const rows=list.map(x=>`<div class="swr${swOpen==='ban:'+x?' open':''}" data-i="ban:${escH(x)}"><button class="swb" type="button" data-unban="${escH(x)}">${ic('i-trash')}Sil</button>
    <div class="row swc">${cico(x+'-USDT')}<div class="mid"><b>${escH(x)}</b><span class="bnd"><i>Spot</i><i>Global</i><i>Atılım</i><i>Hisse</i></span></div><div class="end"><em class="lk wn">YENİ İŞLEM YOK</em></div></div></div>`).join('');
  const hw=draft.haber_mode==='uyari';
  return accOpen('ban_all','Kara liste','i-ban','red',(list.length?`${list.length} coin`:'Liste boş')+(hw?' · haberde yalnız uyarı':' · haberde alım durur'),secDirty(['ban','haber_mode']))+`<div class="card banc">
    ${swRow('haberWarn',hw,'Haberde yalnız uyar','Açık: kötü haberli coin (çekim durdu, borsadan çıkarılıyor vb.) alınabilir, yalnız uyarı gösterilir. Kapalı: 24 saat yeni alım yok')}
    ${rows?`<div class="list banl" id="banList">${rows}</div>`:`<div class="bne">${ic('i-ban')}<span>Liste boş. Eklediğin coinde hiçbir masa yeni işlem açmaz.</span></div>`}
    <div class="banadd"><input class="inp" id="banIn" type="text" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="Coin ara, ör. IRYS"><button class="btn primary" type="button" id="banAdd">${ic('i-plus')}Ekle</button></div>
    <div class="bant coins4" id="banSug" hidden></div>
    ${sg.length?`<div class="bnh">${ic('i-plus')}<span>ÖNERİLER</span><small>dokun, ekle</small></div><div class="bant coins4">${sg.map(x=>banTile(x,'data-ban')).join('')}</div>`:''}
    <p class="hint bnp">Elindeki coin kendi kuralıyla satılır. Silmek için satırı sola kaydır; <b>Kaydet</b>'e basınca geçerli olur.</p></div>`+ACC_END}
function bindBan(){
  const hw=document.getElementById('haberWarn');if(hw)hw.onclick=()=>{draft.haber_mode=draft.haber_mode==='uyari'?'yasak':'uyari';OPEN.add('ban_all');renderForm()};const add=(v: string)=>{v=banKey(v);if(!v||v.length>64){toast('Geçerli bir ad yaz');return}
    if(banList().includes(v)){toast(v+' zaten listede');return}banSet(draft,v,true);OPEN.add('ban_all');renderForm()};
  const i=document.getElementById('banIn') as HTMLInputElement,b=document.getElementById('banAdd');
  if(b)b.onclick=()=>add(i.value);if(i)i.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();add(i.value)}};
  document.querySelectorAll<HTMLElement>('[data-ban]').forEach(t=>t.onclick=()=>add(t.dataset.ban));
  // yazmaya başlayınca borsalardaki coinlerden eşleşenler simgeleriyle listelenir (dokun, ekle)
  if(i){const box=document.getElementById('banSug') as HTMLElement;let pool: string[]|null=null;
    const draw=()=>{const v=banKey(i.value);if(!box)return;if(!v){box.innerHTML='';box.hidden=true;return}
      const have=new Set(banList()),src=pool||[];
      const m=[...src.filter(x=>x.startsWith(v)),...src.filter(x=>!x.startsWith(v)&&x.includes(v))].filter(x=>!have.has(x)).slice(0,8);
      box.hidden=false;box.innerHTML=m.length?m.map(x=>banTile(x,'data-bs')).join('')
        :`<div class="hint" style="grid-column:1/-1;margin:0">${pool?`"${escH(v)}" bulunamadı; yine de Ekle ile eklenebilir`:'Coin listesi yükleniyor…'}</div>`;
      box.querySelectorAll<HTMLElement>('[data-bs]').forEach(t=>t.onclick=()=>add(t.dataset.bs))};
    i.oninput=()=>{draw();if(!pool)Promise.all([banPool('spot'),banPool('gspot')]).then(([a,c])=>{pool=[...new Set([...a,...c])].sort();draw()})};}
}
/** Kara liste önerileri için borsadaki bütün coinler: Spot OKX TR, Global OKX Global (yalnız kripto) */
async function banPool(d: string): Promise<string[]>{
  let l: string[]=[];
  if(d==='spot'){l=Object.keys(LP).map(sym);if(!l.length)try{const j=await tfetch('https://tr.okx.com/api/v5/market/tickers?instType=SPOT',{cache:'no-store'},8000).then(r=>r.json());l=(j?.data||[]).map((t: any)=>t.instId.split('-')[0])}catch(e){}}
  else{const c=await gcat('g');l=c?[...c]:[]}
  return [...new Set(l.map(banKey))].sort()}
/** Acil fren: Spot durduysa Ayarlar › Koruma'dan yeniden başlatılır (kaydedince fren kalkar, bot girilen bütçeyle başlar) */
function spotExtra(){const L: any=S?.strategies?.live;if(!L?.halted)return '';
  const set=!!(draft as any).live_reset&&(draft as any).live_reset!==(orig as any)?.live_reset;
  return `<div style="margin:4px 0 8px"><button class="btn xsync${set?' on':''}" type="button" id="spotReset">${ic('i-refresh')}${set?'Kaydedince yeniden başlar':'Acil freni kaldır, yeniden başlat'}</button>
    <p class="hint">Fren devrede: ${escH(String(L.halt_reason||''))}. OKX TR'ye para yatırdıysan bütçeyi (Kasa) yatırdığın tutara göre gir, sonra buna dokunup kaydet. Bot bu bütçeyle temiz başlar.</p></div>`}
/** Ayarlar › Kasalar: OKX TR'ye yeni yatırılan paranın ne olacağı (karolarla seçilir) */
const SPLIT_OPTS: [string,string,string,string][]=[['simya','i-bolt','Simya öncelikli','hepsi Simya\'ya'],['split','i-layers','Bölüştür','Global spot\'a'],['off','i-bank','OKX TR\'de kalsın','elle aktarırsın']];
function splitExtra(): string{const x: any=(draft as any).xfer||{},v=x.auto_split==='simya'?'simya':x.auto_split==='off'?'off':'split',sp: any=(S as any)?.xfer?.split,l=sp?.last;
  const pend=sp&&(+sp.pend_tl>0||+sp.pend_usdt>0)?[+sp.pend_tl>0?tl(+sp.pend_tl,0):'',+sp.pend_usdt>0?U(+sp.pend_usdt,2):''].filter(Boolean).join(' + '):'';
  const body=v==='simya'?'Yatırma onaylanınca para OKX Global\'e geçer, Simya birikimine yazılır ve 5 USDT olunca (borsanın en az SOL çekimi daha yüksekse o tutara ulaşınca) SOL olarak Simya cüzdanına gider. Global spot bu yatırmadan pay almaz. Bölüştürme Spot botunun parasını almaz.'
    :v==='split'?`Yatırma onaylanınca para OKX Global'e geçer. Simya payı açıksa önce o ayrılır; kalan Global spot bütçesine eklenir (kâr/zarar sayılmaz). Atılım ve Hisse'nin bütçesini kendi ekranında sen yazarsın. Spot botunun parası alınmaz. ${nf(+sp?.min||10,0)} USDT altı bekler, biriktikçe gider.`
    :'Yatırılan para OKX TR\'de boşta kalır; Kasalar\'dan kendin gönderirsin.';
  const last=v==='simya'&&l?.simya?` <span>Son: Simya +${U(+l.simya,2)}.</span>`:v==='split'&&l?` <span>Son: Global spot +${U(+l.gs||0,2)}.</span>`:'';
  return `<p class="hint spt">Bankadan OKX TR'ye yatırdığın para nereye gitsin?</p>
   <div class="tiles spl" data-g="asplit">${SPLIT_OPTS.map(([k,i,n,sub])=>tile(v===k,k,i,n,sub)).join('')}</div>
   <p class="hint" style="margin:0 2px 12px">${body}${pend?` <span>Bekleyen: ${pend}.</span>`:''}${last}</p>${mpayHint()}`}
/** Simya payı (bot/transfer._mpay_step): birikim, yoldaki tutar ve gönderilmeme sebebi. Kayıt şifreli (kilit kapalıyken yok). */
const mpayP=(): any=>{const m=(S as any)?.xfer?.mpay;return m&&typeof m==='object'?m:null};
/** [birikim yazısı, sebep] */
function mpayTxt(): [string,string]{const m=mpayP();if(!m)return ['',''];
  const acc=+m.acc||0,busy=+m.busy||0;
  return [(busy>0||!(+m.min>0)?U(acc,2):nf(acc,2)+' / '+U(+m.min,2))+(busy>0?` · ${U(busy,2)} yolda`:''),m.why?String(m.why):'']}
function mpayHint(): string{const m=mpayP();if(!m)return '';const [t,why]=mpayTxt(),x: any=(draft as any)?.xfer||{},on=x.meme_on!==false&&+x.meme_pct>0;
  return `<p class="hint" style="margin:0 2px 12px"><span>Simya payı birikimi: ${t}.</span>${why?` <span>${escH(noteNum(why))}</span>`:''}${on&&x.auto_split==='off'?' <span>Otomatik bölüştürme kapalıyken OKX TR yatırmasından pay ayrılmaz (para Global\'e gitmez); yalnız OKX Global\'e gelen yatırmadan ayrılır.</span>':''}${+m.sent>0?` <span>Bugüne kadar gönderilen: ${U(+m.sent,2)}.</span>`:''}</p>`}
function gspotExtra(){const g=(draft as any).gspot||{};let h='';
  {const G: any=(S as any)?.gspotr,b=+((orig as any)?.gspot?.budget)||0;  // ayardaki bütçe ile masadaki para neden farklı
    if(G&&g.on!==false&&b-(+G.start||0)>0.5&&b-gReal(G)>0.5)h+=`<div class="warn">${ic('i-info')}<div>Masada şu an ${U(gReal(G),2)} var. Bütçe ayarındaki ${U(b,0)} eski tutar: masadan çıkan para ayardan kendiliğinden düşmez, bot yalnız masadaki parayla çalışır (zarar sayılmaz). ${splitOn()?'Yeni yatırdığın para otomatik bölüştürmeyle kendiliğinden eklenir. ':''}Ayarı masadaki paraya indirmek için Global › Eşleştir.</div></div>`}
  const use=(+g.budget||0)*(+g.use_pct||0)/100;if(use<5)h+=`<div class="warn">${ic('i-info')}<div>Kullanılabilir bütçe ${U(use,2)}; 5 USDT'nin altında emir verilemez. Masa bütçe artana kadar bekler.</div></div>`;
  const GR: any=(S as any)?.gspotr;if(GR?.halt){const set=!!g.reset&&g.reset!==(orig as any)?.gspot?.reset;
    h+=`<div style="margin:4px 0 8px"><button class="btn xsync${set?' on':''}" type="button" id="gsReset">${ic('i-refresh')}${set?'Kaydedince yeniden başlar':'Yeniden başlat'}</button><p class="hint">Masa durdu: ${escH(String(GR.halt))}. Yeniden başlatınca kayıp sayacı sıfırlanır.</p></div>`}
  return h}
function clean(o){const c=JSON.parse(JSON.stringify(o,(k,v)=>k==='_bad'?undefined:v));return c}
function refresh(){
  const d=clean(draft),ch=JSON.stringify(orig)!==JSON.stringify(d);
  document.getElementById('savebar').hidden=!ch;document.getElementById('dirtyTag').hidden=!ch;updateChecks();
  document.querySelectorAll<HTMLElement>('.field[data-k]').forEach(el=>{const k=el.dataset.k;
    const st=el.querySelector('.step');if(!st)return;
    st.classList.toggle('changed',P(orig,k)!==P(d,k));
    const all=SECTIONS.flatMap(s=>s.f).find(f=>f[0]===k);
    if(all&&typeof all[2]==='function')el.querySelector('.h').textContent=all[2]()});
}
