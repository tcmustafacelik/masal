const APP_VERSION='1.227.0';
const ICON={dip:'i-dip',trend:'i-trend',grid:'i-grid',kural:'i-list',live:'i-coins'};
const COLORS={dip:'#2F6FDE',trend:'#7A5AC8',grid:'#178A5B',kural:'#C2410C',live:'#7C8696'};
const AMBER='var(--acc)'; // seçili çizgi: tema vurgu rengi (kehribar)
let S: Summary = null, B: Backtest = null, sel = 'live' as StrategyKey, view: 'live' | 'bt' = 'live';

function localStore(k: string, v?: string): string | null {try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch(e){return null}}
const NF: Record<number, Intl.NumberFormat> = {}; // biçimleyici ondalık sayısına göre bir kez kurulur (her çizimde yüzlerce kez çağrılır)
const nf=(v,d=2)=>(NF[d]||(NF[d]=new Intl.NumberFormat('tr-TR',{minimumFractionDigits:d,maximumFractionDigits:d}))).format(v);
const tl=(v,d=2)=>nf(v,d)+'\u00a0TL'; // bölünmez boşluk: "TL" satır sonunda tek başına kalmasın
const U=(v,d=2)=>nf(v,d)+'\u00a0USDT';
/** bot kayıtlarındaki "$8.63" / "+0.38$" yazımları USDT olarak gösterilir */
const ut=(x: string)=>x.replace(/([+\-−]?)\$(\d[\d.,]*)/g,'$1$2\u00a0USDT').replace(/(\d[\d.,]*) ?\$/g,'$1\u00a0USDT').replace(/\u00a0USDT USDT/g,'\u00a0USDT'); // Global ve futures tutarları USDT olarak yazılır (yanında TL karşılığı)
/** Spot'ta kapanan işlem: üstteki 'Kazanma' kutusuyla aynı sayaç (liste); listede yoksa botun toplamı */
/** Atılım'ın kapanan işlemleri (aynı başlangıçtan beri) 'Test ve gerçek' listesi için */
const atRow=(t0: number)=>{const D: any=(S as any)?.denr; if(!t0&&D&&D.closed!=null){const n=+D.closed||0;return {n,win:Math.round((+D.win_rate||0)*n/100),pnl:+D.total||0}} const v=((D?.trades||[]) as any[]).filter(t=>+t.ts>=(+t0||0)).map(t=>+t.pnl||0);return {n:v.length,win:v.filter(x=>x>0).length,pnl:v.reduce((a,x)=>a+x,0)}};
const spotCnt=(x: any): number=>{let n=0;try{const d: any=deskData('sp');n=+(d?.cnt??d?.tr?.length)||0}catch(e){}return Math.max(n,+x?.trades||0)};
/** Küçük TL tutarı kuruşuyla: 10'un altı yuvarlanınca 0 ya da 1 görünüyordu ('1·0·0 TL') */
const tlk=(v: number)=>tl(v,Math.abs(v)<10&&Math.abs(v-Math.round(v))>.004?2:0),nfk=(v: number)=>nf(v,Math.abs(v)<10&&Math.abs(v-Math.round(v))>.004?2:0);
const sgn=v=>(v>0?'+':v<0?'−':'')+nf(Math.abs(v));
const spc=(v,d=2)=>(v>0?'+':v<0?'−':'')+'%'+nf(Math.abs(v),d); // işaretli yüzde: +%0,14 / −%1,86
const cls=v=>v>0?'up':v<0?'dn':'';
/** Fiyat yazımı. 1'in altındaki fiyatlarda en az 4 anlamlı basamak gösterilir (PEPE gibi çok küçük fiyatlar "0,00000" görünmesin). */
function px(v){const a=Math.abs(v);return nf(v,a>=1000?0:a>=10?2:a>=1?3:a>=0.01||!(a>0)?5:Math.min(14,3-Math.floor(Math.log10(a))))}
function fv(v,dec){return dec>0?String(Math.round(+v*100)/100).replace('.',','):Number(v).toLocaleString('tr-TR')} // en fazla 2 ondalık: kutudan taşmasın
function dt(ts: number, withYear?: boolean): string {const d=new Date(ts);const p=n=>String(n).padStart(2,'0');
  return p(d.getDate())+'.'+p(d.getMonth()+1)+(withYear?'.'+d.getFullYear():'')+' '+p(d.getHours())+':'+p(d.getMinutes())}
function ago(ts){const m=Math.round((Date.now()-ts)/60000);if(m<1)return 'az önce';if(m<60)return m+' dk önce';const h=Math.floor(m/60);return h<24?h+' sa önce':Math.floor(h/24)+' gün önce'}
const ic=(id,c='i')=>`<svg class="${c}"><use href="#${id}"/></svg>`;
const sym=inst=>inst.split('-')[0];
/** Dış kaynaktan gelen yazı (token adı, borsa hata mesajı) ekrana yazılmadan önce: HTML olarak yorumlanmaz */
const escH=(t: unknown)=>String(t??'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');

/* ---------- dil: varsayılan Türkçe; İngilizce seçilince ekrandaki yazılar sözlükle (docs/en.json) çevrilir ----------
   Kodda bütün yazılar Türkçe kalır. Çeviri, ekrana gelen her yazıya uygulanır: sayılar ve coin adları yer tutucu
   olur ({0}, {1}…), kalıp sözlükte aranır, sayılar İngilizce biçime (1,234.5 · 1.5%) çevrilerek geri konur. */
let LANG: 'tr' | 'en' = (localStore('masal_lang') === 'en' ? 'en' : 'tr');
let EN: Record<string, string> = {};
const I18N_TOK = /[+−-]?%?\d[\d.,:]*%?|\b[A-Z][A-Z0-9]{1,11}\b/g;
const I18N_MISS = new Set<string>();
// Botun büyük harfli işlem sözcükleri kalıpta "değer" sayılır (coin adı gibi); İngilizcede karşılığı yazılır.
// AL ve SAT yalnız satır başındaysa çevrilir (coin adı olabilir: tx() içinde).
const I18N_CAPS: Record<string, string> = {KAPAT: 'CLOSE', KISA: 'SHORT', UZUN: 'LONG'};
function enNum(v: string): string {
  if (I18N_CAPS[v]) return I18N_CAPS[v];
  if (/\d,$/.test(v)) return enNum(v.slice(0, -1)) + ','; // liste virgülü ("40, 60 ve 90") sayının parçası değil
  if (/^\d+\.$/.test(v)) return v.slice(0, -1); // sıra sayısı: "2." → "2"
  if (/\d\.$/.test(v)) return enNum(v.slice(0, -1)) + '.'; // cümle sonu noktası ("+%2,0.") binlik ayırıcı değil
  if (/\.(\d{1,2}|\d{4,})(?!\d)/.test(v)) return v; // nokta 3 haneyi ayırmıyorsa tarih (19.11), sayı değil
  if (!/\d/.test(v) || v.includes(':') || !/^[+−-]?%?[\d.,]+%?$/.test(v)) return v;
  const pct = v.includes('%'); let x = v.replace(/%/g, '');
  x = x.replace(/\./g, '\u0001').replace(/,/g, '.').replace(/\u0001/g, ',');
  return pct ? x + '%' : x;
}
function trKey(core: string): [string, string[]] { const vals: string[] = []; let n = 0;
  const key = core.replace(I18N_TOK, m => { vals.push(m); return '{' + (n++) + '}'; }); return [key, vals]; }
function tx(s: string, ctx = ''): string {
  if (LANG === 'tr' || !s) return s;
  const core = s.replace(/\s+/g, ' ').trim(); if (!core) return s;
  if (ctx && EN[core + ctx] != null) return s.replace(s.trim(), EN[core + ctx]); // yere özel kısa karşılık (sekme kutusu başlığı: "Özet#deck")
  if (EN[core] != null) return s.replace(s.trim(), /\S\n\S/.test(s) && !EN[core].includes('\n') ? EN[core].replace(/ (?=\S+$)/, '\n') : EN[core]); // iki satırlı sekme yazısı ("hazır\ndeğil" → "not\nready")
  const [key, vals] = trKey(core);
  // sıra sayılı kalıp ("1. kademe" → "Step 1") sayı kalıbından ("3 kademe" → "3 steps") ayrı aranır
  const e = !/[^\s{}0-9·/:()-]/.test(key) ? null : (vals.some(v => /^\d+\.$/.test(v)) ? EN[key + '#ord'] : null) ?? EN[key]; // yalnız yer tutucu olan anahtar her sayıyı çevirmesin
  if (/^(AL|SAT) [A-Z0-9%]/.test(core) && vals[0]) vals[0] = vals[0] === 'AL' ? 'BUY' : 'SELL'; // "AL CHIRP 0.038 SOL" → "BUY CHIRP…"
  if (e == null) {
    // sadece sayı/kısaltma olan yazılar (15.644 · %73 · ,04 TL): sayılar İngilizce biçime çevrilir
    if (!/[a-zçğıöşü]/.test(key)) { let n = 0; return s.replace(/^(\s*),(?=\d)/, '$1.').replace(I18N_TOK, m => enNum(n++ === 0 && (m === 'AL' || m === 'SAT') && vals[0] !== m ? vals[0] : m)); }
    if (/\S\n\S/.test(s)) { // botun çok satırlı notu: satır satır (bot da böyle çevirir: notify.to_en); bir satırın karşılığı yoksa bütün bırakılır
      const L = s.split('\n'), O = L.map(x => tx(x)); if (O.every((x, i) => x !== L[i] || !/[a-zçğıöşü]{2}/.test(x))) return O.join('\n'); }
    I18N_MISS.add(key); return s;
  }
  const lead = s.match(/^\s*/)[0], tail = s.match(/\s*$/)[0];
  const out = e.replace(/\{(\d+)\}/g, (_, i) => enNum(vals[+i] ?? '')).replace(/(?<![\d.,%])1 (day|coin|item|trade|close|token|stock|step|signal|position|row|sell|buy|trial|setting|run|desk)s\b/g, '1 $1'); // "1 days ago" → "1 day ago"
  // sekme kutusu iki satırdır ("5\nhisse"): çeviri de iki satır kalır ("5\nstocks"), tek satıra inip kesilmez
  return lead + (/\S\n\S/.test(s) && !out.includes('\n') ? out.replace(/ (?=\S+$)/, '\n') : out) + tail;
}
const I18N_DONE = new WeakMap<Node, string>();
function txNode(root: Node) {
  if (LANG === 'tr') return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  let n: Node | null = root;
  while (n) {
    if (n.nodeType === 3) {
      const p = n.parentElement?.tagName; const t = n as Text;
      if (p !== 'SCRIPT' && p !== 'STYLE' && I18N_DONE.get(t) !== t.data) { const v = tx(t.data, p === 'B' && t.parentElement.parentElement?.parentElement?.id === 'deck' ? '#deck' : ''); if (v !== t.data) t.data = v; I18N_DONE.set(t, t.data); }
    } else if (n.nodeType === 1) {
      const el = n as Element;
      for (const a of ['aria-label', 'placeholder', 'title']) { const v = el.getAttribute(a); if (v) { const nv = tx(v); if (nv !== v) el.setAttribute(a, nv); } }
    }
    n = w.nextNode();
  }
}
async function initLang() {
  document.documentElement.lang = LANG;
  if (LANG === 'tr') return;
  try { EN = await tfetch('en.json?v=' + APP_VERSION, {cache: 'no-cache'}).then(r => r.json()); } catch (e) { EN = {}; }
  txNode(document.body);
  new MutationObserver(ms => { for (const m of ms) { if (m.type === 'characterData') txNode(m.target); else m.addedNodes.forEach(a => txNode(a)); } })
    .observe(document.body, {subtree: true, childList: true, characterData: true});
}
(window as any).__miss = I18N_MISS;
function setLang(l: 'tr' | 'en') { localStore('masal_lang', l); location.reload(); }

/* ---------- şifreleme (bot ile aynı: PBKDF2-SHA256 + AES-GCM) ---------- */
const b64d=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0)),b64e=u=>btoa(String.fromCharCode(...new Uint8Array(u)));
async function deriveKey(pw,salt,iter){const km=await crypto.subtle.importKey('raw',new TextEncoder().encode(pw),'PBKDF2',false,['deriveKey']);
  return crypto.subtle.deriveKey({name:'PBKDF2',salt,iterations:iter,hash:'SHA-256'},km,{name:'AES-GCM',length:256},false,['encrypt','decrypt'])}
const KEYS=new Map<string,Promise<CryptoKey>>(); // aynı tuz için anahtar bir kez türetilir (bot oturum boyunca aynı tuzu kullanır)
async function unseal(box: Sealed, pw: string): Promise<any> {const id=pw+'|'+box.salt+'|'+(box.iter||150000);
  if(!KEYS.has(id)){if(KEYS.size>20)KEYS.clear();KEYS.set(id,deriveKey(pw,b64d(box.salt),box.iter||150000))}
  let k:CryptoKey;try{k=await KEYS.get(id)}catch(e){KEYS.delete(id);throw e}
  let raw: Uint8Array=new Uint8Array(await crypto.subtle.decrypt({name:'AES-GCM',iv:b64d(box.iv)},k,b64d(box.ct)));
  if(box.z)raw=await inflate(raw); // bot özeti şifrelemeden önce sıkıştırır (şifreli veri sıkışmaz: ~4 kat küçük indirme)
  return JSON.parse(new TextDecoder().decode(raw))}
/** zlib (deflate) açma: tarayıcının kendi açıcısı; yoksa (eski telefon) aşağıdaki küçük açıcı. */
async function inflate(u: Uint8Array): Promise<Uint8Array> {
  const DS=(window as any).DecompressionStream;
  if(DS){try{return new Uint8Array(await new Response(new Blob([u as any]).stream().pipeThrough(new DS('deflate'))).arrayBuffer())}catch(e){}}
  return inflateRaw(u.subarray(2))}
function inflateRaw(src: Uint8Array): Uint8Array {
  let pos=0,bit=0,out=new Uint8Array(src.length*6+64),n=0;
  const need=(k: number)=>{if(n+k>out.length){const o=new Uint8Array(Math.max(out.length*2,n+k));o.set(out);out=o}};
  const bits=(k: number)=>{let v=0;for(let i=0;i<k;i++){if(pos>=src.length)throw new Error('inflate');v|=((src[pos]>>bit)&1)<<i;if(++bit===8){bit=0;pos++}}return v};
  const build=(lens: Uint8Array)=>{const count=new Uint16Array(16),offs=new Uint16Array(16),sym=new Uint16Array(lens.length);
    for(let i=0;i<lens.length;i++)count[lens[i]]++;count[0]=0;for(let i=1;i<16;i++)offs[i]=offs[i-1]+count[i-1];
    for(let i=0;i<lens.length;i++)if(lens[i])sym[offs[lens[i]]++]=i;return {count,sym}};
  const decode=(h: {count: Uint16Array; sym: Uint16Array})=>{let code=0,first=0,index=0;
    for(let len=1;len<16;len++){code|=bits(1);const c=h.count[len];if(code-c<first)return h.sym[index+(code-first)];index+=c;first+=c;first<<=1;code<<=1}throw new Error('inflate')};
  const LB=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258],LE=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0];
  const DB=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577],DE=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13];
  const ORD=[16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15];
  let last=0;
  do{last=bits(1);const type=bits(2);
    if(type===0){if(bit){bit=0;pos++}const len=src[pos]|src[pos+1]<<8;pos+=4;need(len);out.set(src.subarray(pos,pos+len),n);n+=len;pos+=len}
    else if(type===3)throw new Error('inflate');
    else{let lh,dh;
      if(type===1){const l=new Uint8Array(288);l.fill(8,0,144);l.fill(9,144,256);l.fill(7,256,280);l.fill(8,280,288);lh=build(l);dh=build(new Uint8Array(30).fill(5))}
      else{const hlit=bits(5)+257,hdist=bits(5)+1,hclen=bits(4)+4,cl=new Uint8Array(19);for(let i=0;i<hclen;i++)cl[ORD[i]]=bits(3);
        const ch=build(cl),l=new Uint8Array(hlit+hdist);let i=0;
        while(i<hlit+hdist){const sy=decode(ch);if(sy<16)l[i++]=sy;else{let v=0,r=0;if(sy===16){v=l[i-1];r=3+bits(2)}else if(sy===17)r=3+bits(3);else r=11+bits(7);while(r--)l[i++]=v}}
        lh=build(l.subarray(0,hlit));dh=build(l.subarray(hlit))}
      for(;;){const sy=decode(lh);if(sy<256){need(1);out[n++]=sy}else if(sy===256)break;
        else{const len=LB[sy-257]+bits(LE[sy-257]),ds=decode(dh),dist=DB[ds]+bits(DE[ds]);if(dist>n)throw new Error('inflate');need(len);for(let i=0;i<len;i++,n++)out[n]=out[n-dist]}}}
  }while(!last);
  return out.subarray(0,n)}
async function seal(obj: unknown, pw: string, iter = 600000): Promise<Sealed> {const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12));
  const k=await deriveKey(pw,salt,iter);const ct=await crypto.subtle.encrypt({name:'AES-GCM',iv},k,new TextEncoder().encode(JSON.stringify(obj)));
  return {enc:1,iter,salt:b64e(salt),iv:b64e(iv),ct:b64e(ct)}}
let pw=localStore('masal_pw')||'';
/** 1.164.0: kayıtlar ayrı veri şifresine (MASAL_VERI_SIFRE) geçince eski şifre (OKX) bir kez saklanır: ayar dosyası
 *  eski şifreyle açılıp yeni şifreyle yeniden şifrelenir, sonra silinir. */
let pwOld=localStore('masal_pw_eski')||'';
/** Gelen özetin şifreli kısmını açar. Özet ekrana (S) ancak bu bittikten sonra verilir: çözme sürerken araya giren
 *  bir çizim "kilitli" ekranı bir an gösterip geri almasın. */
async function openLive(s: Summary){
  if(!s.live_z)return;
  const pub = s.live_public || {armed: false, paused: false};
  s.strategies.live = {locked: true,name:'Gerçek hesap',live:true,armed:pub.armed,paused:pub.paused,pnl_pct:0};
  if(!pw)return;
  try{const o=await unsealLive(s,pw);applyBox(s,o)}
  catch(e){if(pw&&!pwOld){pwOld=pw;localStore('masal_pw_eski',pw)}pw='';localStorage.removeItem('masal_pw');nKnown=true;nTopic='';nBadge();toast('Şifre uyuşmadı, gerçek hesap kilitli kaldı')}
  if(pw)setTimeout(()=>{sealUpgrade().then(lossFix)},8000);
}

/** Gerçek hesap kutusu: bot sıkıştırılıp şifrelenmiş tek kutu (live_z) yazar */
async function unsealLive(s: Summary, p: string): Promise<any> {
  return unseal(s.live_z,p)}
/** Kutudaki gerçek hesap alanları. lev (sinyal çekirdeği) levr gibi şifrelidir; eski özette lev kutuda yoksa açık özet kalır. */
function applyBox(s: Summary, o: any){
  s.strategies.live=o.strategy;s.okx=o.okx;(s as any).xfer=o.xfer;(s as any).levr=o.levr;(s as any).gspotr=o.gspotr;(s as any).memer=o.memer;(s as any).denr=o.denr;(s as any).kiyas=o.kiyas;
  if(o.lev)(s as any).lev=o.lev;if(o.pnl)(s as any).pnl=o.pnl;if(o.port)(s as any).port=o.port;if(o.alkac)(s as any).alkac=o.alkac;if(o.meme)(s as any).meme=o.meme;if(o.gspot)(s as any).gspot=o.gspot;(s as any).etkin=o.etkin;if(o.settings)s.settings=o.settings}

// Bot kayıtları ayrı "data" dalında tutulur (site her turda yeniden yayınlanmasın diye)
/** Süre sınırlı istek: VPN ya da zayıf bağlantıda askıda kalan istek sonsuza kadar beklenmez. */
async function tfetch(url: string, opt: RequestInit = {}, ms = 8000, retry = 1): Promise<Response> {
  const c = new AbortController(), t = setTimeout(() => c.abort(), ms);
  try { return await fetch(url, {...opt, signal: c.signal}); }
  catch (e) { // VPN açılıp kapanınca ağ bir an kopar: okuma isteği bir kez daha denenir (yazma istekleri tekrarlanmaz)
    if (retry > 0 && (!opt.method || opt.method === 'GET')) { await new Promise(r => setTimeout(r, 700)); return tfetch(url, opt, ms, retry - 1); }
    throw e;
  } finally { clearTimeout(t); }
}
const CACHE_KEY = 'masal_cache_';
/** Bot kayıtları sırayla üç kaynaktan denenir; hepsi başarısızsa telefonda saklanan son veri kullanılır. */
async function getData<T = any>(f: string): Promise<T> {
  const t = Date.now();
  const tries: [string, RequestInit][] = [];
  if (token && !ayarAyri()) tries.push([`https://api.github.com/repos/${REPO.o}/${REPO.r}/contents/docs/data/${f}?ref=data&t=${t}`, {headers: {Authorization: 'Bearer ' + token, Accept: 'application/vnd.github.raw+json'}, cache: 'no-store'}]);
  tries.push([`https://raw.githubusercontent.com/${REPO.o}/${REPO.r}/data/docs/data/${f}?t=${t}`, {cache: 'no-store'}]);
  for (const [u, o] of tries) {
    try { const r = await tfetch(u, o); if (r.ok) { const t = await r.text(), j = JSON.parse(t); try { localStorage.setItem(CACHE_KEY + f, t); } catch (e) {} return j; } } catch (e) {}
  }
  try { const c = localStorage.getItem(CACHE_KEY + f); if (c) { offlineData = true; return JSON.parse(c); } } catch (e) {}
  throw new Error('veri alınamadı');
}
let offlineData = false, retryTimer: ReturnType<typeof setTimeout> = null;
let lastLoad=0,dataSha='',dataTag='',lastB=0;
// Botun her kaydı "data" dalında yeni bir sürüm oluşturur; uygulama saniyede bir bakar, değiştiyse hemen yeniler
let watching=false,watchHold=0;
async function watchData(){if(document.hidden||!S||watching)return;watching=true;try{
  // ETag ile sorulur: değişiklik yoksa GitHub 304 döner ve bu, saatlik istek hakkından düşmez (saniyede bir bakmak güvenli)
  // GitHub isteği başarısızsa (anahtar süresi doldu, sınır, sunucu hatası) veriler yine 15 sn'de bir doğrudan yenilenir
  if(token&&!ayarAyri()&&Date.now()>=watchHold){try{const h:Record<string,string>={Authorization:'Bearer '+token,Accept:'application/vnd.github.sha'};if(dataTag)h['If-None-Match']=dataTag;
    const r=await tfetch(`https://api.github.com/repos/${REPO.o}/${REPO.r}/commits/data`,{headers:h,cache:'no-store'});
    if(r.status===304){syncMark(true);return}
    if(r.ok){dataTag=r.headers.get('ETag')||'';const sha=(await r.text()).trim();syncMark(true);if(dataSha&&sha!==dataSha)load(true);dataSha=sha;return}
    watchHold=Date.now()+(r.status===403||r.status===429?Math.max(60000,(+r.headers.get('Retry-After')||0)*1000):30000)}catch(e){watchHold=Date.now()+30000}}
  if(Date.now()-lastLoad>15000)load(true)}finally{watching=false}}
// otomatik eşitleme her zaman açık: saniyede bir buluta bakılır (ETag'li koşullu istek; değişiklik yoksa 304).
// Aynı turda canlı fiyat akışının (Global/Futures WebSocket) abonelikleri de ekrana ve açık pozisyonlara göre düzeltilir.
const fastWatch=()=>{};
(function tick(){watchData();try{lvSync()}catch(e){}setTimeout(tick,1000)})();
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&S)load(true)});
let loadP: Promise<void>|null=null;
function load(quiet?: boolean): Promise<void> {return loadP||(loadP=load_(quiet).finally(()=>{loadP=null}))}
async function load_(quiet?: boolean) {lastLoad=Date.now();offlineData=false;clearTimeout(retryTimer);
  const btn=document.getElementById('reload');if(!quiet&&S)btn.classList.add('spin'); // ilk açılışta bulut dönmez
  const err=document.getElementById('err');err.style.display='none';
  try{
    // açılışta son kayıtlı veri hemen gösterilir (bekleme yok), taze veri gelince yerine yazılır
    if(!S){try{const c=localStorage.getItem(CACHE_KEY+'summary.json');if(c){const s0: Summary=JSON.parse(c);await openLive(s0);S=s0;B=JSON.parse(localStorage.getItem(CACHE_KEY+'backtest.json')||'null');
      if(S.strategies.live)sel='live';if(!S.strategies[sel])sel=Object.keys(S.strategies)[0] as StrategyKey;render();hideSplash()}}catch(e){S=null}if(!S)hideSplash()}
    // geçmiş test haftada bir değişir: 10 dakikada bir yeterli
    const needB=!B||Date.now()-lastB>6e5||testPending(); // istenen test bitene kadar her yüklemede bakılır
    const [s,b]=await Promise.all([getData('summary.json'),needB?getData('backtest.json').catch(()=>null):Promise.resolve(B)]);
    if(needB)lastB=Date.now();
    const same=!!S&&+s?.updated>0&&+s.updated===+S.updated&&!needB;
    await openLive(s);S=s;B=b;
    if(same&&!offlineData){syncMark(true);return} // kayıt değişmediyse ekranı baştan çizme; çevrimdışıysa uyarı ve yeniden deneme kalır
    if(draft&&!document.getElementById('setv').hidden){updateChecks();levTestDraw()} // Ayarlar açıkken gelen test sonucu hemen görünür
    syncMark(!offlineData);
    // dil ve tema buluttan: başka cihazda değiştirildiyse bu cihaz da uyar (az önce burada değiştirildiyse bekler)
    {const st=S.settings as any,recent=Date.now()-+(localStore('masal_pref_ts')||0)<180000;
     if(st&&!recent){if(st.theme&&st.theme!==themeMode())setTheme(st.theme);if(st.lang&&st.lang!==LANG){localStore('masal_pref_ts',String(Date.now()));setLang(st.lang);return}}}
    nMerge();
    if(offlineData){err.innerHTML=`Bağlantı kurulamadı; <b>${dt(S.updated)}</b> tarihli son veri gösteriliyor. Kendiliğinden yeniden deneniyor…`;err.style.display='block';retryTimer=setTimeout(()=>load(true),15000)}if(S.strategies.live)sel='live';if(!S.strategies[sel])sel = Object.keys(S.strategies)[0] as StrategyKey;render();pollMarket();startNotes();try{tradeWatch()}catch(e){}if(token&&pw&&!(window as any)._setChk){(window as any)._setChk=1;setTimeout(()=>{if(!orig)loadSettings()},4000)} // düz ayarlar ilk açılışta şifrelenir
    
  }catch(e){syncMark(false);console.error(e);err.textContent='Veriler alınamadı (bağlantı ya da VPN). Kendiliğinden yeniden deneniyor…';err.style.display='block';mvFail(err.textContent);retryTimer=setTimeout(()=>load(true),10000)}
  finally{btn.classList.remove('spin');hideSplash();cloudUI()}
}

/** "Hepsini durdur" açık mı: ayardaki anahtar (yazılır yazılmaz), ayar okunamadıysa botun bildirdiği */
const stopAll=(): boolean=>{const v=(orig as any)?.stop_all;return typeof v==='boolean'?v:(S as any)?.port?.stop===true};
/** Bütün masaları tek dokunuşla durdurur / devam ettirir (Kaydet gerekmez: acil durum düğmesi) */
async function setStopAll(v: boolean){
  if(!token){toast('Önce GitHub bağlantısını kur');return}
  const ok=await cloudPatch(o=>{(o as any).stop_all=v},v?'Hepsini durdur':'Hepsini devam ettir');
  toast(ok?(v?'Bütün masalar durduruldu; bot birkaç saniyede uygular':'Bütün masalar yeniden başlatıldı'):'Durdurma isteği gönderilemedi, tekrar dene',ok?'':patchWhy());
  if(ok&&S)render()}
/** Masaların çalışma durumu: [görünüm, ad, simge, durum, not]. Durum: real | halt | pause | off (deneme modu yok) */
function deskModes(): [string,string,string,string,string][]{
  const st: any=orig||S?.settings||{},L: any=S?.strategies?.live;
  const one=(on: any): string=>on===false?'off':'real';
  const gs=st.gspot||{},lv=st.lev||{};
  if(stopAll())return [['spot','Spot','i-coins','stop','OKX TR · TL'],['gspot','Global','i-globe','stop','OKX Global · USDT spot'],['fut','Futures','i-layers','stop','OKX Global · hisse dahil'],['meme','Simya','i-bolt','stop','Solana · Simya cüzdanı']];
  return [
    ['spot','Spot','i-coins',L?.halted?'halt':L?.paused?'pause':spotEmpty(L)?'empty':syHold()?'hold':'real','OKX TR · TL'],
    ['gspot','Global','i-globe',gs.on!==false&&gyHold()?'hold':one(gs.on),'OKX Global · USDT spot'],
    ['fut','Futures','i-layers',lv.on!==false&&!akOn('fut')&&(S as any)?.kyen?.closed===true?'hold':one(lv.on),`OKX Global · kaldıraç ${(lv as any).real_lev||3}× · saatlik`],
    ['meme','Simya','i-bolt',st.meme?.on===false||st.meme?.real===false?'off':((S as any)?.memer?.dead)?'stop':((S as any)?.memer?.gate)?'hold':'real','Solana · Simya cüzdanı']]}
/** Üstteki durum düğmesi: her masanın durumu (çalışıyor / beklemede / kapalı); satıra dokununca o masa açılır */
function openModes(){
  const NM: Record<string,[string,string]>={real:['g','Çalışıyor'],hold:['a','Yeni giriş kapalı'],halt:['r','Acil fren'],pause:['a','Beklemede'],off:['m','Kapalı'],stop:['r','Durduruldu'],empty:['m','Para yok']};
  const q=document.getElementById('qsh');q.dataset.n='';qHead('i-coins','Kapat');
  document.getElementById('qTitle').textContent='Masaların durumu';
  document.getElementById('qText').innerHTML=`<div class="mdl">${deskModes().map(([v,n,i,st,no])=>`<button type="button" class="mdr ${st}" data-mv="${v}"><span class="mdi">${ic(i)}</span><span class="mdt"><b>${n}</b><small>${no}</small></span><span class="chip ${NM[st][0]}">${NM[st][1]}</span></button>`).join('')}</div>
    <button type="button" class="stpall${stopAll()?' go':''}" id="mdStop">${ic(stopAll()?'i-power':'i-pause')}<span><b>${stopAll()?'Hepsini devam ettir':'Hepsini durdur'}</b><small>${stopAll()?'Masalar kendi kurallarıyla yeniden işlem açar':'Hiçbir masa yeni işlem açmaz · eldekiler kâr al ve zarar durdurla korunur'}</small></span></button>
    <button type="button" class="more" id="mdSet">${ic('i-gear')}Ayarlarda değiştir</button>`;
  q.querySelectorAll<HTMLElement>('[data-mv]').forEach(b=>b.onclick=()=>{q.hidden=true;showView(b.dataset.mv)});
  {const b=document.getElementById('mdStop') as HTMLButtonElement;b.onclick=async()=>{b.disabled=true;await setStopAll(!stopAll());if(!q.hidden&&document.getElementById('mdStop')===b)openModes()}}
  (document.getElementById('mdSet') as HTMLElement).onclick=()=>{q.hidden=true;document.getElementById('openSet').click()};
  q.hidden=false}
/* ---------- misafir görünümü: bu cihazda ne GitHub bağlantısı ne şifre var ----------
   Uygulama herkese açık bir sayfadır. Bağlantısı ve şifresi olmayan kişi yalnız zaten herkese açık, para içermeyen özeti
   görür (bot çalışıyor mu, masalar açık mı, yenileyici testleri, hisse seçimi). Hiçbir işlem düğmesi çizilmez; kilitli
   kartlar yerine tek bir "Salt okunur görünüm" bilgisi durur. Sahibi "Giriş yap" ile eski kilit ekranlarına geçer
   (Spot › Kilidi aç, Ayarlar › Bağlantı): giriş yolu aynıdır. Yazma yolları (cloudPatch, cloudPut, ghPut) bağlantı
   yokken zaten hiçbir istek göndermez. */
let OWNER = false; // "Giriş yap"a basıldı: bu oturumda kilit ekranları gösterilir
function isGuest(): boolean {
  try { return !OWNER && !pw && !token } catch (e) { return !OWNER && !localStore('masal_pw') && !localStore('masal_token') } // token daha aşağıda tanımlı
}
function guestOn(): boolean {
  const g = isGuest(), d = document.documentElement;
  if ((d.dataset.guest === '1') !== g) { if (g) d.dataset.guest = '1'; else delete d.dataset.guest; document.getElementById('guestv').hidden = !g }
  return g;
}
function renderGuest() {
  const A: any = S, st: any = A.settings || {}, lp: any = A.live_public || {}, hs: any = A.hsec || {}, ky: any = A.kyen || {}, gy: any = A.gyen || {}, sy: any = A.syen || {}, py: any = A.piyasa || {}, hb: any = A.haber || {};
  const alive = !!S.updated && Date.now() - S.updated <= 180000;
  const akG = akOn('fut'), akS = akOn('spot'), akGl = akOn('global'); // her masanın kendi anahtarı
  const hOn = st.hisse?.on === true, auto = st.hisse?.auto !== false && (akG || (Array.isArray(hs.pick) && hs.pick.length > 0));
  const akHs = ['NVDA', 'TSM', 'AVGO', 'GOOGL', 'AAPL', 'MSFT', 'AMZN', 'META', 'TSLA', 'AMD', 'NFLX', 'COIN'];
  const picks: string[] = hOn ? ((auto ? (akG ? akHs : hs.pick) : st.hisse?.list) || []).filter((x: any) => typeof x === 'string').slice(0, 40) : [];
  const core: any = ky.core || {}, num = (v: any) => typeof v === 'number' && isFinite(v) ? nf(v, 1).replace(/,0$/, '') : '—';
  const strat: Record<string, string> = {grid: 'Kademeli', dip: 'Düşüşte al', trend: 'Trend takibi', kural: 'Kendi kuralım'};
  const spotOn_ = !!lp.armed && !lp.paused && !st.paused, gsOn = st.gspot?.on !== false, ftOn = st.lev?.on !== false, mmOn = st.meme?.on !== false;
  const gsHold = gsOn && st.gspot?.yen !== false && gy.open !== true, spHold = spotOn_ && st.spot?.hold === true;
  // [sekme, simge, ad, durum (on / wait / off), not]
  const desks: [string, string, string, string, string][] = [
    ['spot', 'i-coins', 'Spot', !spotOn_ ? 'off' : !akS && spHold ? 'wait' : 'on', !spotOn_ ? (lp.paused || st.paused ? 'Bot beklemede: yeni alım yok' : 'Masa kapalı')
      : akS ? 'Al-kaç · saatlik kırılım' : spHold ? 'Yenileyici yeni alımı kapalı tutuyor; eldekiler kurallarıyla satılır' : `<span>${strat[st.strategy] || 'Kademeli'}</span><span> · OKX TR</span>`],
    ['gspot', 'i-globe', 'Global', !gsOn ? 'off' : !akGl && gsHold ? 'wait' : 'on', !gsOn ? 'Masa kapalı' : akGl ? 'Al-kaç · saatlik kırılım' : gsHold ? 'Yenileyici yeni alımı kapalı tutuyor; eldekiler kurallarıyla satılır' : '<span>Kademeli alım</span><span> · OKX Global</span>'],
    ['fut', 'i-layers', 'Futures', !ftOn ? 'off' : !akG && ky.closed === true ? 'wait' : 'on', ftOn && akG ? 'Al-kaç · saatlik kırılım' : ftOn && ky.closed === true ? 'Kural testte eksi ya da sınanıyor: yeni kripto girişi kapalı; açık pozisyonlar kurallarıyla yönetilir' : ftOn ? (core.brk_h ? `Kırılım ${num(core.brk_h)} sa · stop ${num(core.sl_atr)} ATR · hedef ${num(core.tp_atr)} ATR` : '<span>Kırılım kuralı</span><span> · OKX Global</span>') : 'Masa kapalı'],
    ['viop', 'i-trend', 'Hisse', !(hOn && picks.length) ? 'off' : !akG && st.lev?.hisse_hold === true ? 'wait' : 'on', !(hOn && picks.length) ? 'Masa kapalı' : !akG && st.lev?.hisse_hold === true ? 'İleriye dönük test artıda değil: yeni giriş kapalı; açık pozisyonlar yönetilir' : picks.map(escH).join(', ')],
    ['meme', 'i-bolt', 'Simya', !mmOn ? 'off' : lp.simya === 'bağlı' && lp.simya_kapi !== 'kapalı' ? 'on' : 'wait', !mmOn ? 'Masa kapalı' : lp.simya === 'bağlı' && lp.simya_kapi === 'kapalı' ? 'Test kapısı yeni otomatik alımı kapalı tutuyor; eldekiler kurallarıyla satılır' : lp.simya === 'bağlı' ? '<span>Solana</span><span> · cüzdan bağlı</span>' : 'Cüzdan bağlı değil'],
  ];
  const lbl: Record<string, string> = {on: 'AÇIK', wait: 'BEKLİYOR', off: 'KAPALI'}, dk: Record<string, string> = {on: 'açık', wait: 'bekler', off: 'kapalı'};
  const set = (id: string, t: string) => { t = dkTxt(t); const e = document.getElementById(id) as any; if (e && e._t !== t) { e.textContent = t; e._t = t } };
  set('dkHome', alive ? 'canlı' : 'sessiz'); set('dkKasa', 'gizli');
  for (const [k, , , s2] of desks) set(({spot: 'dkSpot', gspot: 'dkG', fut: 'dkFut', viop: 'dkViop', meme: 'dkMeme'} as Record<string, string>)[k], dk[s2]);
  {const h = document.querySelector<HTMLElement>('#deck [data-v=home]'); if (h) { h.classList.remove('dneg', 'dpos'); document.querySelectorAll<HTMLElement>('#deck button').forEach(b => b.classList.toggle('on', b === h)) }}
  const when = (t: any) => typeof t === 'number' && t > 0 ? ago(t * 1000) : 'henüz test yok';
  const tests: [string, string, string][] = [
    ['Futures kuralı', when(ky.ts), escH(ky.why || '')],
    ['Global kuralı', when(gy.ts), escH(gy.why || '')],
    ['Spot kuralı', when(sy.ts), (() => {const one = (k: string) => {let w = String(sy[k]?.why || ''); const lab = k === 'tl' ? 'TL çiftleri' : 'USDT çiftleri', oth = k === 'tl' ? 'USDT çiftleri' : 'TL çiftleri'; if (w.includes(lab) && w.includes(oth)) {const i = w.indexOf(lab), j = w.indexOf(oth, i + lab.length); w = (w.slice(0, Math.min(w.indexOf(lab), w.indexOf(oth))).trim() + ' ' + w.slice(i, j > i ? j : undefined).trim()).trim()} const b = sy[k]?.best?.res; if (Array.isArray(b) && b.length && !w.includes(String(b[0]).replace('.', ',')) && !w.includes('en iyi sonuç')) w += ` Kayıttaki en iyi sonuç ${+b[0] >= 0 ? '+' : '−'}%${nf(Math.abs(+b[0]), 1)}.`; return w}; const a = one('tl'), b = one('usdt'); if (a && a === b) return `<span>${escH(a)}</span>`; return [['tl', a], ['usdt', b]].map(([k, w]) => w ? `<b>${k === 'tl' ? 'TL çiftleri' : 'USDT çiftleri'}</b> <span>${escH(w)}</span>` : '').filter(Boolean).join('\u0001')})()],
    ['Hisse seçimi', when(hs.ts), hs.hwhy ? escH(hs.hwhy) : Array.isArray(hs.pick) && hs.pick.length ? `<span>${hs.pick.length} hisse seçili</span>` + (typeof hs.hbrk === 'number' ? `<span> · kırılım ${hs.hbrk} sa</span>` : '') : ''],
  ];
  const bans: any[] = Array.isArray(hb.bans) ? hb.bans : [];
  // canlı akış (para yok): BTC ile ortalaması, tarama sayaçları; her saniye yeniden çizilir
  const cnt = (v: any) => typeof v === 'number' && isFinite(v) ? nf(v, 0) : '—';
  const lv: any = A.lev?.stats || {}, ms: any = A.meme?.stats || {};
  const px = typeof py.px === 'number' ? py.px : 0, ma = typeof py.ma === 'number' ? py.ma : 0, dv = px && ma ? (px / ma - 1) * 100 : NaN;
  const live: string[] = [];
  if (px) live.push(`<div class="gvr"><span class="gvn">${ic('i-coins')}<b>BTC</b></span><em class="gvb ${isFinite(dv) ? (dv >= 0 ? 'on' : 'dn') : 'off'}">${isFinite(dv) ? (dv >= 0 ? '+' : '−') + '%' + nf(Math.abs(dv), 1) : '—'}</em>
      <small><span>${nf(px, 0)}</span>${ma ? `<span> · 5 günlük ortalama ${nf(ma, 0)}</span>` : ''}${typeof py.at === 'number' && py.at > 0 ? `<span> · ${ago(py.at)}</span>` : ''}</small></div>`);
  if (lv.checked) live.push(`<div class="gvr"><span class="gvn">${ic('i-layers')}<b>Futures taraması</b></span>
      <small><span>${cnt(lv.checked)} kontrol</span><span> · ${cnt(lv.signals)} sinyal</span><span> · ${cnt(lv.entered)} giriş</span><span> · ${cnt(lv.blocked)} engel</span></small></div>`);
  if (ms.scanned) live.push(`<div class="gvr"><span class="gvn">${ic('i-bolt')}<b>Simya taraması</b></span>
      <small><span>${cnt(ms.scanned)} token tarandı</span><span> · ${cnt(ms.entered)} alım</span><span> · ${cnt(ms.blocked)} engel</span></small></div>`);
  const html = `<div class="card gvi"><span class="gvic">${ic('i-eye')}</span><div><b>Salt okunur görünüm</b>
      <p>Herkese açık özet. Bakiye ve işlemler şifreli; buradan işlem yapılamaz.</p></div></div>
    <h2>${ic('i-pnl')}Bot</h2>
    <div class="card gvl"><div class="gvr"><span class="gvn">${ic('i-power')}<b>Durum</b></span><em class="gvb ${alive ? 'on' : 'off'}">${alive ? 'ÇALIŞIYOR' : 'SESSİZ'}</em>
        <small><span>${S.updated ? 'Son tur ' + (alive ? Math.max(0, Math.round((Date.now() - S.updated) / 1000)) + ' sn önce' : ago(S.updated)) : 'Bot henüz çalışmadı'}</span>${A.bot_ver ? `<span> · sürüm ${escH(A.bot_ver)}</span>` : ''}</small></div>
      <div class="gvr"><span class="gvn">${ic('i-shield')}<b>Piyasa anahtarı</b></span><em class="gvb ${py.stale ? 'wait' : py.down ? 'off' : 'on'}">${py.stale ? 'VERİ BEKLİYOR' : py.down ? 'KAPALI' : 'AÇIK'}</em>
        <small>${py.stale ? 'BTC verisi bekleniyor' : py.down ? (akS && akGl ? 'BTC 5 günlük ortalamasının altında: Al-kaç yeni alımı bu kapıyla kesmez' : `BTC 5 günlük ortalamasının altında: ${akS ? 'Global' : akGl ? 'Spot' : 'Spot ve Global'} yeni kademe almaz`) : 'BTC 5 günlük ortalamasının üstünde'}</small></div>
      <div class="gvr"><span class="gvn">${ic('i-info')}<b>Haber denetimi</b></span><em class="gvb ${bans.length ? 'wait' : 'on'}">${bans.length ? bans.length + ' YASAK' : 'SAKİN'}</em>
        <small>${bans.length ? `<span>${bans.slice(0, 8).map(b => escH(b?.sym)).join(', ')}</span><span>: 24 saat yeni alım yok</span>` : 'Kötü haberli coin yok'}</small></div></div>
    ${live.length ? `<h2>${ic('i-chart')}Canlı</h2><div class="card gvl">${live.join('')}</div>` : ''}
    <h2>${ic('i-layers')}Masalar</h2>
    <div class="card gvl">${desks.map(([k, i, n, s2, note]) => `<div class="gvr" data-gd="${k}"><span class="gvn">${ic(i)}<b>${n}</b></span><em class="gvb ${s2}">${lbl[s2]}</em><small>${note}</small></div>`).join('')}</div>
    <h2>${ic('i-refresh')}Yenileyici testleri</h2>
    <div class="card gvl">${tests.map(([n, w, why]) => `<div class="gvr"><span class="gvn">${ic('i-rules')}<b>${n}</b></span><i class="gvw">${w}</i>${why ? why.split('\u0001').map(x => `<small>${x}</small>`).join('') : ''}</div>`).join('')}</div>
    <div class="card gvo"><div><b>Hesabın sahibi misin?</b><small>Şifreni ve bağlantını girince bütün ekranlar açılır.</small></div><button class="btn" id="gLogin">${ic('i-lock')}Giriş yap</button></div>`;
  if (setH(document.getElementById('guestBody'), html)) {
    document.getElementById('gLogin').onclick = () => { OWNER = true; guestOn(); S.strategies?.live ? showView('spot') : showView('home') };
  }
}
/** Spot ekranı görünür mü (başka sekme ya da tam ekran pencere açıkken ayrıntıları boşuna çizilmez) */
const spotOn=()=>VIEW==='spot'&&!document.getElementById('mainv').hidden;
function render(){mvReady();
  if(guestOn()){updLine();renderGuest();return} // misafir: yalnız herkese açık özet, işlem düğmesi yok
  updLine();homeChecks();renderMasa();renderDeck();xfRefresh();
  try{kmTick()}catch(e){}
  try{dnTick()}catch(e){}
  try{ofTick()}catch(e){}
  try{homeCmd()}catch(e){}
  fitGuard();
  const L=S.strategies.live;
  {const m=document.getElementById('mode'),halt=L&&L.halted;
   {const mc='mode'+(halt||stopAll()?' halt':' real');if(m.className!==mc)m.className=mc;try{localStorage.setItem('masal_mode',halt||stopAll()?'halt':'real')}catch(e){}}
   setH(m,halt?`<span class="mi">${ic('i-stop')}</span><span><b>Durdu</b><small>Acil fren</small></span>`
     :stopAll()?`<span class="mi">${ic('i-pause')}</span><span><b>Durduruldu</b><small>Bütün masalar</small></span>`
     :L&&L.paused?`<span class="mi">${ic('i-pause')}</span><span><b>Beklemede</b><small>Yeni alım yok</small></span>`
     :(()=>{const dm=deskModes(),n=dm.filter(d=>d[3]==='real').length;
       return `<span class="mi">${ic('i-power')}</span><span><b>Canlı</b><small>${n}/${dm.length} masa</small></span>`})());
   m.onclick=openModes}
  setH(document.getElementById('foot'),'Fiyatlar uygulama açıkken OKX TR\'den anlık güncellenir; bot kesintisiz çalışır, yarım saniyede bir kontrol eder.<br>'+'Ekrandaki rakamlar borsadaki gerçek işlemlerdir.');
  if(S.strategies.live&&sel!=='live')sel='live'; // her zaman gerçek hesap
  const x=S.strategies[sel];
  const locked=!!x.locked;
  document.getElementById('chartSec').hidden=locked;
  if(locked){
    document.getElementById('hero').className='hero';
    // setH: içerik aynıysa yeniden yazılmaz (veri yenilenirken yazılmakta olan şifre silinmesin)
    if(setH(document.getElementById('hero'),`<div class="hh"><span class="hn">${ic('i-lock')}Gerçek hesap</span></div><div class="lock" style="margin-top:10px"><b>${ic('i-lock')}Veriler şifreli</b>
      <p>Bakiye ve işlemlerin herkese açık sayfada şifreli duruyor. Görmek için veri şifreni gir (veri şifresi tanımlamadıysan OKX şifren). Şifre sadece bu cihazda saklanır.</p>
      <input class="inp" id="pwIn" type="password" placeholder="Veri şifresi" autocomplete="off"><button class="btn primary" id="pwBtn" style="width:100%">${ic('i-lock')}Kilidi aç</button></div>`))
    document.getElementById('pwBtn').onclick=async()=>{const v = (document.getElementById('pwIn') as HTMLInputElement).value;if(!v)return toast('Şifreyi gir');
      try{const o=await unsealLive(S,v);pw=v;localStore('masal_pw',v);applyBox(S,o);render();loadSettings();toast('Kilit açıldı')}
      catch(e){toast('Şifre yanlış')}};
    setH(document.getElementById('alerts'),'');
    ['positions','trades','coins'].forEach(id=>setH(document.getElementById(id),`<div class="empty">${ic('i-lock')}<div>Kilitli</div></div>`));
    document.getElementById('nowSec').hidden=true;setH(document.getElementById('kasa'),'');
    document.getElementById('logSec').hidden=true;
    renderBacktest();renderRules(x.risk||S.risk,null);renderMarket();
    {const k=document.getElementById('xfer');k.hidden=false;setH(k,`<div class="card"><div class="empty">${ic('i-lock')}<div>Kasalar için önce kilidi aç (Spot sekmesi)</div></div></div>`)}
    return;
  }
  let al='';
  if(x.halted)al+=`<div class="alert red">${ic('i-power')}<div><b>Acil fren devrede.</b> ${String(x.halt_reason||'').replace(/</g,'&lt;')}. Bot yeni işlem açmıyor. Kaldırmak için: Ayarlar › Spot › Koruma › <b>Acil freni kaldır</b>, sonra Kaydet.</div></div>`;
  if(x.key_wait)al+=`<div class="alert amb">${ic('i-clock')}<div><b>Strateji değişikliği bekliyor.</b> Eldeki coinler satılmadı; eski strateji onları kendi kurallarıyla yönetiyor. Yeni alım yok. Pozisyonları kapatınca yeni strateji başlar.</div></div>`;
  if(+x.lot_k<1)al+=`<div class="alert amb">${ic('i-info')}<div><b>Bugün yarım lot.</b> Dün ödenen ücret kârdan büyüktü; kademeler bugün yarı tutarla alınıyor.</div></div>`;
  setH(document.getElementById('alerts'),al);
  if(VIEW==='kasa')renderXfer();
  if(!spotOn())return; // Spot ekranı açık değilken ayrıntıları çizilmez; sekmeye geçince (showView) çizilir
  renderMetrics(x);
  renderNow(x);
  renderKasa(x);
  renderChart();
  renderPositions(x);renderCoins(x);
  const trA=x.recent.slice(0,40),tr=nCut('sptr',trA,(t: any)=>t.side==='SAT'?+t.pnl||0:null);
  // masada para, coin ve işlem yoksa boş kartlar (Elimdeki coinler, Son işlemler, Coin bazında) gizlenir; "Bot şimdi ne yapıyor" zaten durumu söyler
  {const bos=!(+(x as any).equity>0.5)&&!((x as any).positions||[]).length&&!trA.length&&!(+(x as any).trades>0);
   document.body.classList.toggle('spot-bos',bos)}
  setH(document.getElementById('trades'),trA.length?nBar('sptr',trA.length,true)+(tr.length?'':nNone('sptr'))+tr.map(t=>{const sell=t.side==='SAT';
    return `<div class="row">${cico(t.inst,t.side,t.pnl<0)}
      <div class="mid"><b>${sym(t.inst)}${pq(t.inst)} ${sell?'satıldı':'alındı'}</b><span>${dt(t.ts)} · <span class="rz">${String(t.reason||'').replace(/</g,'&lt;')}</span> · ${px(t.price)}</span></div>
      <div class="end"><b>${tl(t.amount,0)}</b>${sell?`<span class="pill ${cls(t.pnl)||'z'}"><i>${t.pnl>=0?'▲':'▼'}</i>${nf(Math.abs(t.pnl))} TL<small>${t.pnl>=0?'kâr':'zarar'}</small></span>`:`<span class="pill buy">${ic('i-coins')}Alım</span>`}</div></div>`}).join('')
    :`<div class="empty">${ic('i-list')}<div>${deskLack('spot')?'Henüz işlem yok; masadaki para alıma yetmiyor':'Henüz işlem yok. Bot fırsat bekliyor.'}</div></div>`);
  renderBacktest();
  renderLog(x);
  renderRules(x.risk||S.risk,x.cfg);
  renderMarket();
}

/* ---------- açıklamalar ("?" düğmeleri) ---------- */
const pp=(v,d=1)=>'%'+nf(v*100,Math.round(v*1000)%10?d:0);
function gloss(k: string): [string, string] {
  const L=S?.strategies?.live,c=(L&&!L.locked&&L.cfg)||null;
  const step=c?pp(c.step):'%1,5',tp=c?pp(c.lot_tp):'%4',stop=c?pp(c.stop):'%12',ml=c?c.max_lots:4,mc=c?c.max_coins:20,lot=c?tlk(+c.lot):'bir kademe',use=c?pp(c.max_use,0):'%40',cf=c?.coin_filter?pp(c.coin_filter):'%1',qt=S?.settings?.quote||S?.okx?.quote||'USDT';
  const G={
    nasil:['Bot nasıl alıp satar?', akOn('spot') ? `<p>Al-kaç açık. Spot ${hrs(akSaved('spot','look'))} saatlik kırılımda alır. Satış: ${akEnd('spot')}. Eski kademe alımı bu modda yeni alım açmaz.</p>` : `${c?.instant?'<p>Bot <b>saniyede bir</b> fiyatlara bakar; fiyat alım seviyesine değdiği an alır. Alım seviyesi son kapanan 15 dakikalık mumlara göre hesaplanır.</p>':'<p>Bot <b>2 saniyede bir</b> piyasaya bakar, kararını <b>15 dakikalık mum</b> kapanınca verir.</p>'}
      <ul><li><b>Alım:</b> Bir coin son ${c?.sma_h||20} saatin ortalamasından <b>${step}</b> aşağı inince ${lot}'lik bir parça (kademe) alır.</li>
      <li><b>Düşerse:</b> ${step} düşüşte 2. kademeyi${c?.step3&&c.step3>c.step?`, ${pp(c.step3)} daha düşüşte 3. kademeyi`:''} alır; bir coinde en fazla <b>${ml}</b> kademe.${c&&((c.lot2??1)<1||(c.lot3??1)<1)?` Kademe tutarları: ${tl(c.lot,0)} → ${tl(c.lot*(c.lot2??1),0)} → ${tl(c.lot*(c.lot3??1),0)}.`:''}</li>
      <li><b>Satış:</b> Her kademe kendi alış fiyatının <b>${tp}</b> üstüne çıkınca ayrı satılır.</li>
      <li><b>Zarar kesme:</b> Ortalama maliyetin <b>${stop}</b> altına inerse o coindeki her şey satılır.</li>
      <li><b>Düşüş filtresi:</b> Coin bir günde ${cf}'den fazla geriliyorsa "düşen bıçak" sayılır, yeni alım bekletilir.</li></ul>
      <p>${qt==='TRY'?'Coinler <b>TRY paritesinden</b> alınır.':`Coinler <b>${qt} paritesinden</b> alınır; TL gerekirse otomatik ${qt}'ye çevrilir.`} Uygulamadaki bütün fiyat ve tutarlar <b>TL karşılığıdır</b>.</p>
      <p>Aynı anda en fazla <b>${mc}</b> coin tutulur ve bütçenin en fazla <b>${use}</b>'ı coine yatırılır; kalanı güvenlik payıdır.</p>`],
    yakin:['Alıma yakın coinler',`<p>Her satır bir coinin <b>alım fiyatına ne kadar uzak</b> olduğunu gösterir.</p>
      <ul><li><span class="chip m">%0,8 düşerse</span> fiyat bu kadar daha inerse bot alır.</li>
      <li><span class="chip g st"><b>Şartta</b><small>alım hazır</small></span> fiyat alım seviyesinde; ${c?.instant?'bot birkaç saniye içinde alır':'15 dakikalık mum bu seviyede kapanırsa bot alır'}.</li>
      <li><span class="chip a">Düşüş filtresi</span> coin hızlı düşüyor ya da hacmi aniden patladı (panik satışı); sakinleşene kadar alım bekletiliyor.</li>
      <li><span class="chip a st"><b>Şartta</b><small>bütçe dolu</small></span> fiyat uygun ama coinlere ayrılan para dolu; bir kademe satılınca alır.</li>
      <li><span class="chip a st"><b>Şartta</b><small>coin sınırı dolu</small></span> fiyat uygun ama aynı anda tutulabilecek coin sayısı dolu; elindeki bir coin satılınca alır.</li>
      <li><b>Elle almak için</b> satırı sola kaydır ve yeşil <b>Al</b>'a dokun; tutarı seç. Bot birkaç saniye içinde piyasa fiyatından alır ve coini kendi kademesi gibi yönetir (kâr al, zarar durdur). Bütçe ya da coin sınırı dolu olsa da elle alım yapılır.</li>
      <li><b>Alım</b> fiyatı bir eşiktir: fiyat bunun altına inince bot <b>o anki (daha düşük) fiyattan</b> alır.</li>
      <li><i class="kd">1 kademe</i> coin zaten elde; mavi yüzde kadar daha düşerse bir sonraki kademe alınır (<b>2. alım</b> fiyatı).</li></ul>
      <p>Şartta görünüp alınmıyorsa: ${c?.instant?'':'mum henüz kapanmamıştır, ya da '}bütçe sınırı / coin sayısı dolmuştur.</p>`],
    pozisyon:['Elimdeki coinler',`<ul><li><b>Alış → şimdi:</b> ortalama alış fiyatın ve şu anki fiyat.</li>
      <li><b>Çubuk:</b> solda kırmızı <b>zarar durdur</b>, sağda yeşil <b>kâr al</b> fiyatı. Yuvarlak, fiyatın şu an nerede olduğunu gösterir; ince çizgi alış fiyatın. Yuvarlak sağa gittikçe kâra yaklaşırsın.</li>
      <li><span class="shd">${ic('i-shield')}</span> <b>Borsa korumalı:</b> bu satış emirleri OKX'te bekliyor; bot ya da telefon kapalı olsa bile çalışır.</li>
      <li><b>Sağdaki renkli kutu:</b> şimdi satılsa ne kadar kâr (yeşil) ya da zarar (kırmızı) edeceğin.</li>
      <li><b>Elle satmak için</b> satırı sola kaydır ve kırmızı <b>Sat</b> düğmesine dokun; bot birkaç saniye içinde piyasa fiyatından satar.</li></ul>`],
    coinkz:['Coin bazında kâr/zarar',`<p>Her coin için şimdiye kadar elde edilen sonuç:</p>
      <ul><li><b>Büyük rakam:</b> satılan kademelerin kesinleşmiş sonucu + elde duran kısmın şu anki sonucu.</li>
      <li><b>Kapandı:</b> coin tamamen satıldı, sonuç kesin. <b>Elde:</b> henüz hiç satılmadı. <b>Açıkta:</b> elde kalan kısmın henüz kesinleşmemiş kâr/zararı.</li></ul>
      <p>Başlıktaki rakam bütün coinlerin toplamıdır.</p>`],
    use:['Coinlere ayrılan sınır',`<p>Bot bütçenin en fazla <b>${use}</b>'ını aynı anda coine yatırır. Çubuk bunun ne kadarının dolu olduğunu gösterir.</p>
      <p>Çubuk dolunca bot yeni coin almaz; bir kademe kârla satılınca yer açılır ve yeniden alım yapar. Bu sınır sert düşüşte paranın tamamının coinde kalmasını engeller.</p>`],
    kasa:['Kasa',`<p><b>Kasa</b>, bu iş için ayırdığın toplam para. <b>Botta aktif</b> kısmı bot kullanır, <b>yedek</b> kısmı bekler.</p><p>Bot kâr ettikçe kasadan kademeli ekleme yapar; zarardayken ekleme yapmaz.</p>`]
  };
  return G[k]||['',''];
}
/* ---------- Ajan masası: botun her parçası bir "ajan" kartı; ne yaptığı ve neden yaptığı canlı görünür ----------
   Veriler botun gerçek kaydından gelir (izlenen coinler, koruma durumu, işlemler, bot kayıtları); uydurma rakam yok. */
let masaOn = false;
function showMasa(on: boolean) {
  masaOn = on; overlayView(on); mainShow(on); document.getElementById('masav').hidden = !on;
  document.querySelector('header').hidden = on; scrollTo(0, 0); if (on) renderMasa(); else pollMarket();
}
/** Süreyi kısa yazar: 45 sn, 12 dk, 3 sa 20 dk, 2 gün */
function dur(ms: number) { const m = Math.max(0, ms) / 60000; return m < 1 ? `${Math.round(m * 60)} sn` : m < 60 ? `${Math.round(m)} dk` : m < 1440 ? `${Math.floor(m / 60)} sa${m % 60 >= 1 ? ' ' + Math.floor(m % 60) + ' dk' : ''}` : `${Math.floor(m / 1440)} gün`; }
function masaClock(ts: number) { const d = new Date(ts), p = (n: number) => String(n).padStart(2, '0'); return `${p(d.getHours())}:${p(d.getMinutes())}`; }
function renderMasa() {
  if (!masaOn || !S) return;
  const box = document.getElementById('masaBody'); let x: any = S.strategies.live;
  const spOn = !!x && !x.locked, FR0: any = (S as any).levr, GR0: any = (S as any).gspotr;
  if (!spOn && !FR0 && !GR0) { setH(box, `<div class="empty">${ic('i-lock')}<div>Henüz çalışan masa yok</div></div>`); return; }
  if (!spOn) x = {cash: 0, positions: [], recent: [], log: [], today_pnl: 0, equity: 0, trades: 0, win_rate: null} as any;
  const rec = x.recent || [];
  // canlı akış: işlemler (sebebiyle) + bot notları, zamana göre
  const feed: [number, string, string, string][] = [];
  for (const t of rec.slice(0, 25)) feed.push([t.ts, t.side === 'AL' ? 'al' : (t.pnl || 0) >= 0 ? 'sat' : 'zar', t.side === 'AL' ? 'AL' : 'SAT',
    `<b>${sym(t.inst)}</b> ${tl(t.amount, 0)}${t.side === 'SAT' ? ` · <span class="${cls(t.pnl || 0)}">${sgn(t.pnl || 0)} TL</span>` : ''}${fChips('sebep: ' + (t.reason || '—').replace(/</g, '&lt;'))}`]);
  for (const [ts, msg] of (x.log || []).slice(0, 20)) if (!/^(AL|SAT|\[deneme\]) /.test(msg)) { const k = noteKind('', msg); feed.push([ts, k, NK[k][0], feedTxt(k === 'err' || k === 'blk' ? trErr(msg.replace(/^HATA:? ?/, '')) : msg)]); }
  if (!spOn) feed.length = 0;
  for (const f of feed) f[3] = `<i class="dk tr">TR</i>` + f[3];
  const FR: any = liveF((S as any).levr), GR: any = (S as any).gspotr;
  if (FR) {
    for (const t of (FR.trades || []).slice(0, 20)) feed.push([t.ts, (t.pnl || 0) >= 0 ? 'sat' : 'zar', 'KAPAT',
      `${ftDk(t.sym)}<b>${escH(t.sym)}</b> ${t.side === 'UZUN' ? 'uzun' : 'kısa'} · <span class="${cls(t.pnl || 0)}">${sgn(t.pnl || 0)} USDT</span>${pTL(t.pnl || 0)}${fChips('sebep: ' + escH(t.reason || '—') + (t.open ? ` · ${dur(t.ts - t.open)} tuttu` : ''))}`]);
    for (const [ts, k, msg] of (FR.log || []).slice(0, 20)) if (k === 'buy' && /^GERÇEK AÇ /.test(msg)) {
      const m = msg.replace(/^GERÇEK AÇ /, '').split(' · '); feed.push([ts, 'al', 'AÇ', `${ftDk(String(m[0] || '').split(' ')[0])}<b>${escH(m[0] || '')}</b>${fChips(escH(noteNum(opnShort(m.slice(1).join(' · ')))))}`]) }
  }
  if (GR) for (const t of (GR.trades || []).slice(0, 20)) feed.push([t.ts, t.side === 'AL' ? 'al' : (t.pnl || 0) >= 0 ? 'sat' : 'zar', t.side,
    `<i class="dk gl">GL</i><b>${escH(t.sym)}</b> ${U(t.usd || 0, 2)}${t.side === 'SAT' ? ` · <span class="${cls(t.pnl || 0)}">${sgn(t.pnl || 0)} USDT</span>${pTL(t.pnl || 0)}` : ''}${fChips('sebep: ' + escH(t.reason || '—'))}`]);
  const MR0: any = typeof mmR === 'function' && !(typeof mmLocked === 'function' && mmLocked()) ? mmR() : null;
  if (MR0) for (const t of (MR0.trades || []).slice(0, 20)) feed.push([+t.ts, t.side === 'AL' ? 'al' : (t.pnl || 0) >= 0 ? 'sat' : 'zar', t.side === 'AL' ? 'AL' : 'SAT',
    `<i class="dk mm">SM</i><b>${escH(t.sym || '?')}</b>${t.side === 'SAT' ? ` · <span class="${cls(t.pnl || 0)}">${sgn(t.pnl || 0)} USDT</span>` : ''}${fChips('sebep: ' + escH(t.reason || '—'))}`]);
  const DN0: any = (S as any)?.denr;
  if (DN0) for (const t of (DN0.trades || []).slice(0, 20)) feed.push([+t.ts, (t.pnl || 0) >= 0 ? 'sat' : 'zar', 'KAPAT',
    `<i class="dk dn">AT</i><b>${escH(t.sym || '?')}</b> · <span class="${cls(t.pnl || 0)}">${sgn(t.pnl || 0)} USDT</span>${fChips('sebep: ' + escH(t.reason || '—'))}`]);
  feed.sort((a, b) => b[0] - a[0]);
  const card = ([k, i, n, r, s, body]: any[]) => `<div class="agent a-${k}${/ast on/.test(s) ? ' alive' : ' aidle'}"><div class="ah2"><span class="aic">${ic(i as string)}</span><b>${n}</b></div>${s}<small class="arole">${r}</small>${body}</div>`;
  const units = deskUnits(x, FR, GR, spOn);
  setH(box, `
    ${feed[0] ? `<div class="mlast"><span class="mlp"><i></i></span><div><small>Son karar · ${masaClock(feed[0][0])}</small><div class="mlt">${feed[0][3]}</div></div></div>` : ''}
    <button type="button" class="more mask" id="masaAsk">${ic('i-spark')}Asistana sor: bot neden aldı, neden almadı</button>
    ${nobetH(x)}
    <h2 class="mh">${ic('i-grid')}Masalar<span class="hsum">toplam, kazanma, durum</span></h2>
    <div class="agrid">${units.map(card).join('')}</div>
    <h2 class="mh">${ic('i-list')}Canlı akış<span class="hsum">${['TR', 'Global', 'Futures', ...((FR?.positions || []).some((p: any) => isStk(p.sym)) || (FR?.trades || []).some((t: any) => isStk(t.sym)) || (typeof hsSet === 'function' && hsSet().on) ? ['Hisse'] : []), 'Simya', 'Atılım'].join(' · ')}</span></h2>
    <div class="card mfeed">${feed.length ? nBar('msf', feed.length) + feedRows(feed, nOf('msf') || 60) : `<div class="empty">${ic('i-list')}<div>Henüz kayıt yok</div></div>`}</div>`);
}
/** 1.183.0: Ajan masası masa / strateji birimleri (Spot, Global, Futures, Hisse, Simya, Trend, Nöbet). Eski boru hattı kartları kalktı. */
function deskUnits(x: any, FR: any, GR: any, spOn: boolean): any[] {
  const P: any = (S as any)?.pnl || {}, port: any = (S as any)?.port || {};
  const st = (on: boolean, a: string, b: string) => `<em class="ast ${on ? 'on' : 'off'}"><i></i>${on ? a : b}</em>`;
  const ln = (k: string, v: string) => `<div class="al"><span>${k}</span><b>${v}</b></div>`;
  const row = (k: string) => P[k] || {};
  const DD: Record<string, string> = {spot: 'sp', global: 'gl', fut: 'ft', hisse: 'hs', simya: 'mm'};
  const pnlL = (k: string, tl = false) => {const n = deskNet(k) ?? (+row(k).pnl || 0), r = +((S as any)?.xfer?.usdtry || USDTTRY || 0) || 1;
    return `<span class="${cls(n)}">${tl ? sgn(n) + ' TL' : sgn(n) + ' USDT'}</span>${tl && r > 1 && Math.abs(n) >= .5 ? `<small class="mtl"> ≈ ${U(Math.abs(n) / r, 2)}</small>` : ''}`};
  const wr = (k: string) => {const d = DD[k] ? deskData(DD[k]) : null, v = row(k); if (d) return d.cnt ? `%${nf(d.win || 0, 0)} · ${k === 'global' && cntOld(k) ? 'son ' : ''}${d.cnt} kapanış` : 'henüz kapanış yok'; return v.n ? `%${nf(v.wr != null ? v.wr : (v.win / v.n * 100), 0)} · ${v.n} işlem` : 'henüz kapanış yok'};
  const hold = stopAll() ? 'hepsini durdurdun' : port.hold ? (port.alkac ? 'al-kaç sınırı' : 'portföy freni') : '';
  const out: any[] = [];
  const sy = syHold() || (!akOn('spot') && !!x?.yen_hold);
  const gOff = (S?.settings as any)?.gspot?.on === false, fOff = !!FR && !FR.on && !FR.dead, day0 = !!x?.blocked_today && !(spOn && spotEmpty(x));
  const sL = spOn ? deskLack('spot') : null, gL = deskLack('global'), fL = deskLack('fut'), hL = deskLack('hisse'), spotPause = !spOn || x?.halted || x?.paused || sy || !!hold || day0 || !!sL;
  out.push(['spot', 'i-coins', 'Spot', akOn('spot') ? 'OKX TR · Al-kaç' : 'OKX TR kademeli masa',
    st(!spotPause, 'AÇIK', hold || x?.halted || x?.paused ? 'DURAKLADI' : day0 ? 'BUGÜN DURDU' : sy ? 'YENİLEYİCİ KAPATTI' : sL ? sL[1] : 'DURAKLADI'),
    ln('Toplam', pnlL('spot', true)) + ln('Kazanma', wr('spot')) + ln('Durum', spotPause ? (hold || (x?.halted ? 'zarar sınırında durdu' : x?.paused ? 'beklemede' : day0 ? 'günlük zarar sınırı' : sy ? 'yenileyici yeni alımı kapattı' : sL ? sL[0] : 'yeni alım yok')) : 'yeni alıma açık')]);
  const gHold = gyHold(), gPause = !GR || gOff || GR.halt || gHold || !!hold || !!gL;
  out.push(['global', 'i-globe', 'Global', akOn('global') ? 'OKX Global spot · Al-kaç' : 'OKX Global spot kademe',
    st(!!GR && !gPause, 'AÇIK', gOff ? 'KAPALI' : hold || GR?.halt ? 'DURAKLADI' : gHold ? 'YENİLEYİCİ KAPATTI' : gL ? gL[1] : 'DURAKLADI'),
    ln('Toplam', pnlL('global')) + ln('Kazanma', wr('global')) + ln('Durum', gPause ? (gOff ? 'masa kapalı' : hold || (GR?.halt ? 'zarar sınırında durdu' : gHold ? 'yenileyici yeni alımı kapattı' : gL ? gL[0] : 'yeni alım yok')) : 'yeni alıma açık')]);
  const ky: any = (S as any)?.kyen, fHold = futHold(), fPause = !FR || fOff || FR.dead || levHalt() || fHold || !!hold || !!fL;
  out.push(['fut', 'i-layers', 'Futures', 'OKX Global sürekli vadeli',
    st(!!FR && !fPause, 'AÇIK', fOff ? 'KAPALI' : FR?.dead ? 'DURDU' : hold ? 'DURAKLADI' : levHalt() ? 'BUGÜN DURDU' : fHold ? 'YENİLEYİCİ KAPATTI' : fL ? fL[1] : 'DURAKLADI'),
    ln('Toplam', pnlL('fut')) + ln('Kazanma', wr('fut')) + ln('Durum', fPause ? (fOff ? 'masa kapalı' : FR?.dead ? 'zarar sınırında durdu' : hold || (levHalt() ? 'günlük zarar sınırı' : fHold ? ((typeof ky?.untested === 'boolean' ? ky.untested : /^(Elle uygulandı|Yedek|yedek|Geri)/.test(String(ky?.why || ''))) ? 'kural sınanmadı; kripto girişi yok' : ky?.trial ? 'kâğıt üstünde deneniyor' : ky?.weak === false ? 'deneme bekleniyor' : 'testte eksi; kripto girişi yok') : fL ? fL[0] : 'yeni işlem yok')) : 'yeni işleme açık')]);
  const hv = typeof hsSet === 'function' ? hsSet() : {on: false, list: []};
  const hsOff = !hv.on || fOff || !hv.list?.length || !FR || FR.dead || levHalt() || !!hold || hsHold() || !!hL;
  out.push(['hisse', 'i-trend', 'Hisse', akOn('fut') ? 'OKX hisse vadelisi · Al-kaç' : 'OKX hisse vadelisi · Futures kuralı',
    st(!hsOff && !hsShut(), 'AÇIK', !hv.on || fOff ? 'KAPALI' : FR?.dead ? 'DURDU' : hold ? 'DURAKLADI' : levHalt() ? 'BUGÜN DURDU' : hsHold() ? 'TEST KAPATTI' : hsShut() ? (hsHoliday() ? 'TATİL' : 'HAFTA SONU') : hL && !hold && hv.list?.length ? hL[1] : 'DURAKLADI'),
    ln('Toplam', pnlL('hisse')) + ln('Kazanma', wr('hisse')) + ln('Hisseler', hv.list?.length ? escH(hv.list.slice(0, 4).join(' · ')) : '—')]);
  const mv = typeof mmSet === 'function' ? mmSet() : {on: false}, MR = typeof mmR === 'function' ? mmR() : null;
  const mGate = typeof MR?.gate === 'string' && MR.gate ? MR.gate : '', mPause = !mv.on || MR?.dead || !!hold || !!mGate;
  out.push(['simya', 'i-bolt', 'Simya', 'Solana · Simya cüzdanı',
    st(!!mv.on && !mPause, 'AÇIK', MR?.dead ? 'DURDU' : mGate ? 'KAPI KAPATTI' : 'DURAKLADI'),
    ln('Toplam', pnlL('simya')) + ln('Kazanma', wr('simya')) + (hold && !MR?.dead ? ln('Durum', hold) : mGate ? ln('Durum', (/deneme/.test(mGate) ? 'denemeler eksi; yeni otomatik alım yok' : 'son 14 gün eksi; yeni otomatik alım yok')) : ln('Fren', +mv.max_loss > 0 ? U(+mv.max_loss, 0) : 'kapalı'))]);
  const tOn = !!(x as any)?.trend?.on || !!(GR as any)?.trend?.on;
  const tLive = tOn && !hold && ((spOn && !akOn('spot') && !sy && !x?.halted && !x?.paused) || (!!GR && !akOn('global') && !GR.halt && !gyHold()));
  out.push(['trend', 'i-trend', 'Trend', 'Spot + Global kırılım avcısı',
    st(tLive, 'AVDA', tOn ? 'BEKLİYOR' : 'TESTTE'),
    ln('Toplam', pnlL('trend')) + ln('Kazanma', wr('trend')) + ln('Durum', akOn('spot') && akOn('global') ? 'Al-kaç açık: trend avcısı yeni alım açmaz' : tLive ? 'geçmiş test artı; canlı alım açık' : tOn ? 'test artı ama masalar yeni alıma kapalı' : 'geçmiş test bekleniyor / kapalı')]);
  const DN: any = (S as any)?.denr, dnOn = !!((S as any)?.settings?.deneme || (orig as any)?.deneme)?.on;
  const dnPause = !dnOn || !!DN?.dead || !!hold;
  out.push(['atilim', 'i-flag', 'Atılım', 'Ayrı bütçe · OKX Global vadeli',
    st(!!DN && !dnPause && +DN.funded > 0, 'AÇIK', DN?.dead ? 'DURDU' : !dnOn ? 'KAPALI' : 'DURAKLADI'),
    ln('Toplam', pnlL('atilim')) + ln('Kazanma', (() => {const a = atRow(0); return a.n ? `%${nf(a.win / a.n * 100, 0)} · ${a.n} kapanış` : 'henüz kapanış yok'})()) + ln('Durum', dnPause ? (hold || (DN?.dead ? 'zarar sınırında durdu' : 'yeni işlem yok')) : 'yeni işleme açık')]);
  const fren = [hold, x?.halted ? 'Spot acil fren' : '', x?.blocked_today ? 'Spot günlük sınır' : '', GR?.halt ? 'Global zarar sınırı' : '', FR?.dead ? 'Futures durdu' : '', levHalt() ? 'Futures günlük sınır' : '', MR?.dead ? 'Simya durdu' : '', DN?.dead ? 'Atılım durdu' : ''].filter(Boolean);
  out.push(['nobet', 'i-shield', 'Nöbet / Korumalar', 'Yalnız durdurur, al demez',
    st(!fren.length, 'SAKİN', 'DEVREDE'),
    ln('Portföy', port.hold ? escH(port.why || 'düşüş freni') : `gün %${nf(port.day_dd || 0, 1)} · hafta %${nf(port.week_dd || 0, 1)}`) +
    ln('Frenler', fren.length ? fren.join(' · ') : 'zarar sınırlarına uzak') +
    ln('Kural', 'açık pozisyonlar stop ve kâr al ile yönetilir')]);
  return out;
}
/** 7: Ajan nöbeti — altı bekçi, her biri durumunu tek satırda yazar (kapı kapalı / sakin / al demez / devrede).
 *  Veriler botun izleme listelerinden ve kayıtlarından gelir: Spot (OKX TR) ve Global spot birlikte. */
/* düşüş freni devrede mi ("Hepsini durdur" ayrı gösterilir) */
function pfHold(): boolean {const P: any = (S as any)?.port; return P?.hold === true && P.stop !== true}
/* bütün masalarda yeni alımı kesen neden (nöbetçi kartları); yoksa '' */
const allWhy = (): string => stopAll() ? 'Hepsini durdur açık: yeni alım yok' : pfHold() ? ((S as any)?.port?.alkac ? String((S as any).port.why || 'Al-kaç: yeni alım yok') : 'Portföy freni: yeni alım yok') : '';
function nobetRows(x: any, sc = 'all'): [string, string, string, string, string][] {
  if (sc === 'hs') return hsNobet();
  if (sc === 'mm') return typeof mmNobet === 'function' ? mmNobet() : [];
  if (sc === 'gl' || sc === 'ft') x = null;
  const GR: any = sc === 'all' || sc === 'gl' ? (S as any)?.gspotr : null, GP: any = sc === 'all' || sc === 'gl' ? (S as any)?.gspot : null, FR: any = sc === 'all' || sc === 'ft' ? (S as any)?.levr || {} : {}, HB: any = (S as any)?.haber, PY: any = (S as any)?.piyasa;
  const it: any[] = [...((x?.watch?.items || []) as any[]), ...((GP?.watch || []) as any[])];
  const kc = (k: string) => it.filter(i => i.k === k).length;
  const pos = [...(x?.positions || []), ...((GR?.positions || []) as any[])], lots = pos.reduce((a: number, p: any) => a + (+p.lots || (p.lots_n) || 1), 0);
  const half = +x?.lot_k < 1 || +GR?.lot_k < 1;
  const bans: any[] = HB?.bans || [];
  const fren = [allWhy(), x?.halted ? 'Spot acil fren' : '', x?.blocked_today ? 'Spot günlük sınır' : '', GR?.halt ? 'Global zarar sınırı' : '', FR.dead ? 'Futures durdu' : (sc === 'all' || sc === 'ft') && levHalt() ? 'Futures günlük sınır' : ''].filter(Boolean);
  const kil = [(x?.drift || []).length ? `Spot ${(x.drift as string[]).map(sym).join(', ')} eşitleme` : '', GR?.drift ? 'Global eşitleme' : '', x?.key_wait ? 'strateji bekliyor' : ''].filter(Boolean);
  const ak = sc === 'sp' ? akOn('spot') : sc === 'gl' ? akOn('global') : akOn('spot') && akOn('global'); // masa ekranında yalnız o masanın anahtarı
  const rows: [string, string, string, string, string][] = [
    ['rj', 'i-chart', 'Piyasa', ak ? 'Al-kaç' : !PY || PY.down ? 'kapı kapalı' : 'sakin',
      ak ? 'Al-kaç açık: piyasa anahtarı yeni alımı kesmez' : !PY || PY.stale ? 'BTC verisi yok ya da eski; gelene kadar temkinli: yeni kademe yok' : PY.down ? `BTC ${nf(PY.px, 0)} · 5 günlük ortalamanın (${nf(PY.ma, 0)}) altında: ${akOn('spot') ? "Global'de" : akOn('global') ? "Spot'ta" : "Spot ve Global'de"} yeni kademe yok` : `BTC ${nf(PY.px, 0)} · 5 günlük ortalamanın (${nf(PY.ma, 0)}) üstünde: alım serbest`],
    ['md', 'i-layers', 'Merdiven', ak ? 'Al-kaç' : half ? 'yarım lot' : lots ? 'kademede' : 'sakin',
      ak ? 'Al-kaç açık: kademe alımı yok; giriş saatlik kırılım' : `${pos.length} coinde ${lots} kademe${half ? ' · dün ücret kârı geçti, bugün lot yarı' : ''}${kc('hacim') ? ` · ${kc('hacim')} coinde hacim kuru` : ''}`],
    ['bc', 'i-stop', 'Bıçak', ak ? 'Al-kaç' : it.some(i => i.f) ? 'al demez' : 'sakin',
      ak ? 'Al-kaç açık: düşen bıçak süzgeci yeni alımı kesmez' : it.some(i => i.f) ? `${it.filter(i => i.f).length} coinde düşen bıçak / hacim patlaması: alım bekliyor` : 'Sert düşüş ya da panik hacmi yok'],
    ['hb', 'i-info', 'Haber', bans.length ? (HB?.mode === 'uyari' ? 'uyarı var' : 'yasak var') : 'sakin',
      bans.length ? bans.slice(0, 4).map(b => `${escH(b.sym)} (<span>${escH(b.why)}</span>${b.src ? ` · <span>${String(b.src).startsWith('OKX duyurusu') ? 'duyuru' : 'çekim listesi'}</span>` : ''})`).join(' · ') + (HB?.mode === 'uyari' ? ' <span>· yalnız uyarı, alım engellenmez</span>' : ' <span>· 24 saat yeni alım yok</span>') : HB?.err ? 'Duyurular okunamadı; eldeki yasaklar sürer' : 'OKX duyurularında hack, delist ya da çekim durması yok'],
    ['fr', 'i-power', 'Fren', fren.length ? 'devrede' : 'sakin', fren.length ? fren.map(f => `<span>${f}</span>`).join(' · ') : 'Zarar sınırlarına uzak'],
    ['kl', 'i-lock', 'Kilit', kil.length ? 'eşitleme bekler' : 'sakin', kil.length ? kil.join(' · ') + ': yeni alım yok' : 'Borsadaki adetler kayıtla aynı; elle alım hedefin üstünde kilitli'],
  ];
  if (sc === 'all' && typeof hsSet === 'function' && hsSet().on) rows.push(hsNobet()[0]); // hisse masası açıkken seans nöbetçisi Özet'te de
  return sc === 'ft' ? rows.filter(r => ['hb', 'fr'].includes(r[0])) : rows;
}
/** Hisse masasının nöbetçileri: seans (ABD borsası hafta sonu), fonlama, fren (Futures sınırları ortak) */
/** ABD yaz saati mi (mart'ın 2. pazarı 07:00 UTC – kasım'ın 1. pazarı 06:00 UTC); bot: kaldirac_gercek.us_dst */
function usDst(t: number): boolean {const y = new Date(t).getUTCFullYear(), sun = (mo: number, nth: number, h: number) => {const f = Date.UTC(y, mo, 1, h); return f + ((7 - new Date(f).getUTCDay()) % 7 + 7 * (nth - 1)) * 864e5}; return t >= sun(2, 2, 7) && t < sun(10, 1, 6)}
/** NYSE tam gün tatilleri (bot: kaldirac_gercek.US_HOLIDAYS ile aynı) */
const US_HOL = new Set(['2026-01-01','2026-01-19','2026-02-16','2026-04-03','2026-05-25','2026-06-19','2026-07-03','2026-09-07','2026-11-26','2026-12-25',
  '2027-01-01','2027-01-18','2027-02-15','2027-03-26','2027-05-31','2027-06-18','2027-07-05','2027-09-06','2027-11-25','2027-12-24',
  '2028-01-17','2028-02-21','2028-04-14','2028-05-29','2028-06-19','2028-07-04','2028-09-04','2028-11-23','2028-12-25']);
const usTrade = (ny: number) => {const d = new Date(ny); return d.getUTCDay() > 0 && d.getUTCDay() < 6 && !US_HOL.has(d.toISOString().slice(0, 10))};
/** ABD borsası kapalı arası: işlem günü olmayan gün (hafta sonu, tatil) ile çevresindeki 16:00 / 09:30 New York saati (bot: kaldirac_gercek.stock_closed ile aynı) */
function hsShut(t = Date.now()): boolean {const ny = t - (usDst(t) ? 4 : 5) * 3600e3, n = new Date(ny), m = n.getUTCHours() * 60 + n.getUTCMinutes();
  if (!usTrade(ny)) return true; return m >= 960 && !usTrade(ny + 864e5) || m < 570 && !usTrade(ny - 864e5)}
const hsHoliday = (t = Date.now()) => {const ny = t - (usDst(t) ? 4 : 5) * 3600e3, d = new Date(ny), m = d.getUTCHours() * 60 + d.getUTCMinutes(), k = (x: number) => new Date(x).toISOString().slice(0, 10);
  return US_HOL.has(k(ny)) || m >= 960 && US_HOL.has(k(ny + 864e5)) || m < 570 && US_HOL.has(k(ny - 864e5))};
function hsNobet(): [string, string, string, string, string][] {
  const FR: any = (S as any)?.levr || {}, day0 = new Date().setHours(0, 0, 0, 0), lg: any[] = (FR.log || []).filter((l: any) => l[0] >= day0 && /GERÇEK ENGEL/.test(l[2] || ''));
  const fb = lg.filter((l: any) => /fonlama/.test(l[2]) && hsIsStock(String(l[2]).replace(/^GERÇEK ENGEL /, '').split(/[ :]/)[0])), shut = hsShut();
  return [
    ['ss', 'i-clock', 'Seans', shut ? 'kapı kapalı' : 'sakin', shut ? (hsHoliday() ? 'ABD borsası resmî tatilde kapalı: hisselerde yeni işlem açılmaz, açık pozisyonlar korunur' : usDst(Date.now()) ? 'ABD borsası hafta sonu kapalı (Cuma 23:00 – Pazartesi 16:30): hisselerde yeni işlem açılmaz, açık pozisyonlar korunur' : 'ABD borsası hafta sonu kapalı (Cumartesi 00:00 – Pazartesi 17:30): hisselerde yeni işlem açılmaz, açık pozisyonlar korunur') : 'ABD borsası açık; hisselerde sinyal gelince işlem açılır'],
    ['fn', 'i-power', 'Fonlama', fb.length ? 'uyarı var' : 'sakin', fb.length ? `Bugün ${fb.length} hisse girişi fonlama yüksek diye engellendi` : 'Fonlama ±%0,05 sınırının içinde'],
    ['fr', 'i-stop', 'Fren', FR.dead || levHalt() || allWhy() ? 'devrede' : 'sakin', FR.dead ? 'Futures masası durdu (toplam zarar sınırı ortak)' : levHalt() ? 'Futures günlük zarar sınırı doldu (hisselerle ortak)' : allWhy() || 'Zarar sınırlarına uzak'],
  ];
}
function nobetH(x: any): string {
  const rows = nobetRows(x);
  const tone = (v: string) => v === 'sakin' || v === 'Al-kaç' ? 'ok' : v === 'devrede' ? 'bad' : 'wn';
  return `<h2 class="mh">${ic('i-shield')}Ajan nöbeti<span class="hsum">yalnız durdurur, al demez</span></h2>
    <div class="card nbt">${rows.map(([k, i, n, v, d]) => `<div class="nb ${k}"><span class="nbi">${ic(i)}</span><div><b>${n}</b><small>${d}</small></div><em class="${tone(v)}">${v.toLocaleUpperCase('tr-TR')}</em></div>`).join('')}</div>
    ${resultsH(x)}
    ${journalH(x)}`;
}
/** Sonuçlar: dünün sayımı ve yeni tasarımın gerçek sonucu tek kartta (Ajan masası kısa kalsın) */
function resultsH(x: any): string {
  return `<h2 class="mh">${ic('i-chart')}Sonuçlar<span class="hsum">tutarlar USDT</span></h2><div class="card rsc">${dayH(x)}${designH(x)}</div>`;
}
/** Test ve gerçek: yeni tasarımdan (1.111) beri her masanın kapanan işlemleri, BTC değişimi ve testteki beklenti.
 *  Yalnız kapanan işlemler sayılır: para yatırma/çekme sonucu etkilemez. */
function designH(x: any): string {
  const D: any = x?.design; if (!D) return '';
  const r = +((S as any)?.xfer?.usdtry || USDTTRY || 0) || 1, bc = D.btc && D.btc0 ? (D.btc / D.btc0 - 1) * 100 : null;
  const day = new Date(D.ts).toLocaleDateString(LANG === 'en' ? 'en-GB' : 'tr-TR', {day: 'numeric', month: 'long'});
  const tot = (sc: string, k: string, v: any) => {const d = deskData(sc), n = deskNet(k); return d && n != null ? {n: d.cnt || 0, win: Math.round((d.win || 0) * (d.cnt || 0) / 100), pnl: n} : v};
  const row = (d: string, n: string, v: any, k: number) => `<div class="dg"><i class="dk ${d}">${({mm:'SM',tv:'TA'} as Record<string,string>)[d]||d.toUpperCase()}</i><b>${n}</b>
    <span>${v?.n || 0} işlem${v?.n ? ` · %${nf(v.win / v.n * 100, 0)} kârlı` : ''}</span><em class="${cls(v?.pnl || 0)}">${sgn((v?.pnl || 0) / k)}</em></div>`;
  return `<div class="rsh">${ic('i-chart')}Masaların toplamı<small>kayıtlı bütün işlemler</small></div>
    <div class="dgc">
      <div class="dgb"><span>BTC</span><b class="${bc == null ? '' : cls(bc)}">${bc == null ? '—' : (bc >= 0 ? '+' : '−') + '%' + nf(Math.abs(bc), 1)}</b><small>${day} · ${nf(D.btc0, 0)} → ${D.btc ? nf(D.btc, 0) : '—'}</small></div>
      ${row('tr', 'Spot', tot('sp', 'spot', D.spot), r)}${row('gl', 'Global', tot('gl', 'global', D.gs), 1)}${row('ft', 'Futures', tot('ft', 'fut', D.fut), 1)}${row('hs', 'Hisse', tot('hs', 'hisse', D.hisse), 1)}${row('mm', 'Simya', tot('mm', 'simya', D.simya), 1)}${row('at', 'Atılım', {...atRow(0), pnl: deskNet('atilim') || 0}, 1)}${row('tv', 'Trend', {...((S as any)?.pnl?.trend || D.trend), pnl: deskNet('trend') || 0}, 1)}
      <p class="hint">Kapanan işlemler ve açık pozisyonlar; tutarlar masaların kendi sekmesindekiyle aynı. Trend satırı Spot ve Global'in içindedir. BTC satırı yalnız yazan tarihten beri; masalarla kıyaslama. Testteki beklenti: Spot ve Global BTC yükselirken kârda, sert düşüşte küçük zarar (eski kurallardaki zararın üçte biri); BTC 5 günlük ortalamanın altındayken işlem olmaması normaldir. Futures (1 saatlik mod) iki yönde de kâr edebilir ama ara düşüşleri %15–20'ye varabilir.</p></div>`;
}
/** 17: Günde bir kez say — dünün kademe, stop, ücret ve net sonucu; ücret kârdan büyükse bugün lot yarı */
function dayH(x: any): string {
  const GR: any = (S as any)?.gspotr, r = +((S as any)?.xfer?.usdtry || USDTTRY || 0) || 1;
  const rows: [string, any, number][] = [['TR', (x?.dlog || []).slice(-1)[0], r], ['GL', (GR?.dlog || []).slice(-1)[0], 1]];
  const has = rows.filter(([, d]) => d);
  if (!has.length) return `<div class="rsh">${ic('i-day')}Dünün sayımı<small>ilk sayım gece yarısı</small></div>`;
  return `<div class="rsh">${ic('i-day')}Dünün sayımı<small>${new Date(has[0][1].day + 'T12:00:00').toLocaleDateString(LANG === 'en' ? 'en-GB' : 'tr-TR', {day: 'numeric', month: 'long'})}</small></div>
    <div class="dsc">${has.map(([d, v, k]) => `<div class="ds"><i class="dk ${d.toLowerCase()}">${d}</i>
      <span><b>${v.lots}</b><small>kademe</small></span><span><b>${v.stops}</b><small>stop</small></span>
      <span><b>${nf(v.fees / k, 2)}</b><small>ücret</small></span><span><b class="${cls(v.net)}">${sgn(v.net / k)}</b><small>net</small></span>
      <em class="${v.lot_k < 1 ? 'wn' : 'ok'}">${v.lot_k < 1 ? 'LOT YARI' : 'LOT TAM'}</em></div>`).join('')}
      <p class="hint">Ücret kârdan büyükse ertesi gün kademeler yarı tutarla alınır.</p></div>`;
}
/** 9: Emir günlüğü — her dolum (saat, çift, sebep, ücret) ve kapıya takılan alımlar (rejim, bıçak…); CSV dışa aktarım */
function journalRows(x: any, spot?: any[]): [number, string, string, string, string, number, number][] {
  const GR: any = (S as any)?.gspotr, FR: any = (S as any)?.levr, fee = +((S as any)?.fee || 0.001);
  const cat = (side: string, r: string) => /elle/i.test(r) ? 'elle' : side === 'AL' ? 'kademe' : /acil|fren|günlük|toplam zarar/i.test(r) ? 'fren'
    : /zarar|stop|başa baş/i.test(r) && !/izleyen/i.test(r) ? 'stop' : 'kâr';
  const gk: Record<string, string> = {piyasa: 'rejim', rejim: 'rejim', btc: 'rejim', bicak: 'bıçak', hacim: 'hacim', haber: 'haber', esitleme: 'eşitleme', ucret: 'ücret', strateji: 'strateji'};
  const out: [number, string, string, string, string, number, number][] = [];
  const r = +((S as any)?.xfer?.usdtry || USDTTRY || 0) || 1, q = (_: string) => r; // Spot kayıtları TL tutarlıdır: USDT'ye çevrilir (tek birim)
  for (const t of (spot || x?.recent || []) as any[]) out.push([t.ts, 'TR', t.inst, t.side, cat(t.side, t.reason || ''), (+t.fee || (+t.amount || 0) * fee) / q(t.inst), (+t.amount || 0) / q(t.inst)]);
  for (const t of (GR?.trades || []) as any[]) out.push([t.ts, 'GL', t.inst, t.side, cat(t.side, t.reason || ''), +t.fee || (+t.usd || 0) * 0.001, +t.usd || 0]);
  for (const t of (FR?.trades || []) as any[]) out.push([t.ts, isStk(t.sym) ? 'HS' : 'FT', t.sym + '-USDT-SWAP', 'KAPAT', cat('SAT', t.reason || ''), +t.fee || 0, +t.pnl || 0]);
  for (const b of (x?.blk || []) as any[]) out.push([b.ts, 'TR', b.inst, 'ENGEL', gk[b.gate] || b.gate, 0, 0]);
  for (const b of (GR?.blk || []) as any[]) out.push([b.ts, 'GL', b.inst, 'ENGEL', gk[b.gate] || b.gate, 0, 0]);
  return out.sort((a, b) => b[0] - a[0]);
}
function journalH(x: any): string {
  const all = journalRows(x).slice(0, 60), r = nCut('jrn', all);
  let day = '';
  const dh = (ts: number) => {const k = new Date(ts).toDateString(); if (k === day) return ''; day = k;
    return `<div class="jd">${k === new Date().toDateString() ? 'Bugün' : new Date(ts).toLocaleDateString(LANG === 'en' ? 'en-GB' : 'tr-TR', {day: 'numeric', month: 'long'})}<span>ücret · USDT</span></div>`};
  return `<h2 class="mh">${ic('i-list')}Emir günlüğü<span class="hsum"><button class="mset" type="button" id="jExp">${ic('i-out')}Dışa aktar</button></span></h2>
    <div class="card jrn">${nBar('jrn', all.length)}${r.length ? r.map(([ts, d, inst, side, why, fee]) => `${dh(ts)}<div class="jr"><time>${masaClock(ts)}</time><i class="dk ${d.toLowerCase()}">${d}</i><b>${escH(sym(inst))}</b><em class="js ${side === 'AL' ? 'al' : side === 'ENGEL' ? 'en' : 'sat'}">${side}</em><span class="jw w-${why.replace(/[^a-zçğıöşü]/g, '')}">${escH(why)}</span><small>${fee ? nf(fee, fee < 1 ? 3 : 2) : '—'}</small></div>`).join('')
      + '<p class="hint" style="margin:6px 0 2px">Ücret borsanın kestiği gerçek tutardır; eski kayıtlarda tahmindir.</p>'
      : `<div class="empty">${ic('i-list')}<div>Henüz kayıt yok</div></div>`}</div>`;
}
document.addEventListener('click', async e => {
  if (!(e.target as HTMLElement).closest?.('#jExp')) return;
  const x: any = S?.strategies?.live;
  let spot: any[] | undefined;  // Spot'un bütün işlem geçmişi (yüklenemezse son kayıtlar)
  try { const d = await getData('trades.json'); spot = d.strategies?.live || (d.live_enc && pw ? await unseal(d.live_enc, pw) : undefined) } catch (er) { spot = undefined }
  const rows = journalRows(x, spot);
  const iso = (t: number) => { const d = new Date(t), p = (n: number) => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`; };
  const csv = 'saat;masa;cift;islem;sebep;ucret_usdt;tutar_usdt\n' + rows.map(([ts, d, inst, side, why, fee, amt]) => [iso(ts), d, inst, side, why, nf(fee, 4), nf(amt, 2)].join(';')).join('\n');
  if (!saveFile(`masal-emir-gunlugu-${iso(Date.now()).slice(0, 10)}.csv`, '\ufeff' + csv, 'text/csv')) { toast('Dosya kaydedilemedi'); return; }
  toast(`${rows.length} satır dışa aktarıldı`);
});
/** Masa kartı üst kısmı (Varlık özetiyle aynı dil): büyük değer + kâr/zarar rozeti + kalan risk çubuğu + küçük bilgiler */
/** Dolar tutarının TL karşılığı (OKX TR USDT kuru); kur yoksa boş */
const usdTL=(v: number)=>{const r=+((S as any)?.xfer?.usdtry||USDTTRY||0);return r&&isFinite(v)?tl(v*r,0):''};
/** USDT fiyatın TL karşılığı, fiyat hassasiyetinde ('4,1650 TL'); kur yoksa boş */
const pxTL=(v: number)=>{const r=+((S as any)?.xfer?.usdtry||USDTTRY||0);return r&&isFinite(v)&&v>0?px(v*r)+' TL':''};
/** Kâr/zarar USDT tutarının işaretli TL karşılığı (' · +30 TL'); kur yoksa boş */
const pTL=(v: number)=>{const t=usdTL(Math.abs(+v||0));return t?` · ${(+v||0)<0?'−':'+'}${t}`:''};
function deskHero(lbl: string, val: number, sub: string, pnl: number, base: number, left: number, ml: number, chips: [string,string][], tag=''): string {
  const usd = (v: number) => U(v, 2), pc = base > 0 ? pnl / base * 100 : 0, r = ml > 0 ? Math.max(0, Math.min(100, left / ml * 100)) : 0;
  const tv = usdTL(val), tp = usdTL(Math.abs(pnl));
  // base 0: masada para yok (para çıkmış); geçmiş sonuç yalnız tutar olarak yazılır, kalan birkaç kuruşa oranlanmaz
  return `<div class="dhero"><div><small>${lbl}</small><strong>${usd(val)}</strong>${tv ? `<em class="dtl">≈ ${tv}</em>` : ''}<span>${sub}</span></div>
    <div class="adf ${cls(pnl)}">${tag ? `<small>${tag}</small>` : ''}${base > 0 ? `${pnl >= 0 ? '▲' : '▼'} %${nf(Math.abs(pc), 1)}<small>${pnl < 0 ? '−' : '+'}${usd(Math.abs(pnl))}</small>` : `${pnl >= 0 ? '▲' : '▼'} ${usd(Math.abs(pnl))}`}${tp ? `<small>${pnl < 0 ? '−' : '+'}${tp}</small>` : ''}${base > 0 || Math.abs(pnl) < 0.005 ? '' : '<small>geçmiş sonuç</small>'}</div></div>
    <div class="drisk"><div><span>${ic('i-shield')}Kalan risk</span><b>${left > ml + 0.005 ? `${usd(left)}<small class="drk">sınır ${nf(ml, 2)} + kâr ${nf(left - ml, 2)}</small>` : `${usd(left)} / ${U(ml, Math.abs(ml - Math.round(ml)) > 0.005 ? 2 : 0)}`}</b></div><div class="rb"><i class="${r > 60 ? 'ok' : r > 25 ? 'mid' : 'low'}" style="width:${r.toFixed(1)}%"></i></div></div>
    <div class="dchips">${chips.map(([k, v]) => `<span>${k}<b>${v}</b></span>`).join('')}</div>`;
}
/** Global masa sonucunun dökümü: toplam = satışların sonucu + açık coinler + işlem dışı düzeltmeler (eşleştirmede
 *  kayıttan çıkan coinin o andaki değer farkı, elle satış, eski kayıt göçü). Coin listesiyle toplam tutmadığında görünür. */
function gsBreak(G: any): string {
  const tot=+G?.pnl||0,rs=+G?.realized||0,op=((G?.positions||[]) as any[]).reduce((a,p)=>a+(+p.pnl||0),0),ot=tot-rs-op;
  const outs=((G?.outs||[]) as any[]).slice(-3).reverse();
  if(Math.abs(ot)<0.5&&!outs.length)return '';
  const z=(v: number)=>Math.abs(v)>=0.05;
  // satır: [renk, simge, ad, açıklama (değişir / sabit), tutar]
  const rows: [string,string,string,string,number][]=[['g','i-sell','Satışlar','her satışta değişir',rs],['b','i-coins','Açık coinler','fiyatla anlık değişir',op]];
  if(G?.rpnl!=null){
    const adj=+G.rp_adj||0,cut=+G.rp_cut||0,old=(+G.rpnl)-rs-adj-cut;
    if(z(adj))rows.push(['a','i-refresh','Eşleştirme farkı','borsada bulunamayıp kayıttan çıkan coin',adj]);
    if(z(cut))rows.push(['n','i-trash','Silinen / listeden düşen satışlar','geçmiş silinince ya da 300 işlemi aşınca eklenir · sonra sabit',cut]);
    if(z(old))rows.push(['n','i-clock','Listede olmayan eski satışlar','sabit · geçmiş silinmeden önceki',old]);
  }else if(z(ot))rows.push(['n','i-clock','Önceki kayıt','sabit',ot]);
  const r=rows.map(([c,i,a,h,v])=>`<div class="gsb-r"><i class="gsb-i ${c}">${ic(i)}</i><span><b>${a}</b><small>${h}</small></span><em class="${cls(v)}">${sgnU(v)}</em></div>`).join('');
  const o=outs.map((x: any)=>`<div class="gsb-o"><span>${dt(x.ts)}</span><b>${U(+x.usd,2)}</b><small>${escH(String(x.why||''))}</small></div>`).join('');
  return `<div class="gsb"><div class="gsb-h">${ic('i-list')}<b>Sonucun dökümü</b></div>${r}
    <div class="gsb-r gsb-t"><span><b>Toplam sonuç</b></span><em class="${cls(tot)}">${sgnU(tot)}</em></div>
    ${o?`<div class="gsb-h gsb-h2">${ic('i-out')}<b>Masadan çıkan para</b><small>kâr/zarar sayılmaz</small></div>${o}`:''}</div>`;
}
/** Masa bakiye seyri (Spot'taki "Bakiye seyri" grafiğinin USDT'li küçük hâli): bot her turda bir nokta ekler */
function eqCard(ser: any[], base: number, sub = ''): string {
  const s = (ser || []).filter((p: any) => p && isFinite(+p[1])).map((p: any) => [+p[0], +p[1]]).sort((a: number[], b: number[]) => a[0] - b[0]);
  if (s.length < 3) return '';
  const W = 340, H = 120, pt = 8, pb = 16, pr = 46, b0 = +base || s[0][1];
  const xs = s.map((p: number[]) => p[0]), ys = s.map((p: number[]) => p[1]).concat([b0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs); let y0 = Math.min(...ys), y1 = Math.max(...ys); const pad = (y1 - y0) * .12 || 1; y0 -= pad; y1 += pad;
  const X = (t: number) => (t - x0) / (x1 - x0 || 1) * (W - pr), Y = (v: number) => pt + (1 - (v - y0) / (y1 - y0)) * (H - pt - pb);
  const last = s[s.length - 1][1], col = 'var(--acc)', ln = s.map((p: number[], i: number) => (i ? 'L' : 'M') + X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join(' ');
  const g = `<line x1="0" x2="${W - pr}" y1="${Y(b0).toFixed(1)}" y2="${Y(b0).toFixed(1)}" stroke="var(--zero)" stroke-dasharray="4 4"/>
    <path d="${ln} L${X(x1).toFixed(1)} ${H - pb} L0 ${H - pb}Z" fill="${col}" opacity=".08"/><path d="${ln}" fill="none" stroke="${col}" stroke-width="1.8" stroke-linejoin="round"/>
    <circle cx="${X(x1).toFixed(1)}" cy="${Y(last).toFixed(1)}" r="3" fill="${col}"/>
    <text x="${W - pr + 4}" y="${(Y(b0) + 3).toFixed(1)}" class="gt">${nf(b0, 2)}</text>
    <text x="0" y="${H - 3}" class="gt">${dt(x0).split(' ')[0]}</text><text x="${W - pr}" y="${H - 3}" text-anchor="end" class="gt">${dt(x1).split(' ')[0]}</text>`;
  return `<h2 class="mh">${ic('i-chart')}Bakiye seyri${sub}<span class="hsum">şu an ${U(last, 2)}</span></h2><div class="card"><svg class="cdc eqc" viewBox="0 0 ${W} ${H}">${g}</svg><p class="hint" style="margin-top:4px">Kesikli çizgi bütçe (${U(b0, 2)}). Para giriş çıkışı da çizgiyi oynatır; kâr/zarar üstteki kutuda.</p></div>`;
}
/* ---- Spot ekranındaki bölümlerin Global spot ve Futures için ortak hâli (USDT, yanında TL) ---- */
const DALL=new Set<string>();
const dMore=(id: string,n: number)=>n>5?`<button class="more" type="button" data-dall="${id}">${DALL.has(id)?'Daha az göster':`Tümünü göster (${n})`}</button>`:'';
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('[data-dall]') as HTMLElement;if(!b)return;const k=b.dataset.dall;if(DALL.has(k))DALL.delete(k);else DALL.add(k);renderDeck()});
/** Liste seçimi: son 5 / 10 / 20 / tümü ve (işlemlerde) kârlı / zararlı. Seçim cihazda saklanır, her liste kendi seçimini hatırlar. */
const nOf=(id: string): number=>{const v=localStore('masal_n_'+id);return v==null||v===''?5:+v||0};
const nfOf=(id: string): string=>localStore('masal_nf_'+id)||'';
function nBar(id: string,total: number,flt=false): string{
  if(total<=5&&!flt||!total)return '';const n=nOf(id),f=nfOf(id);
  return `<div class="nbar"><span class="nseg">${[[5,'5'],[10,'10'],[20,'20'],[0,'Tümü']].map(([v,t])=>`<button type="button" data-nn="${id}" data-v="${v}" class="${n===v?'on':''}">${t}</button>`).join('')}</span>${
    flt?`<span class="nseg nf">${[['','Hepsi'],['k','Kâr'],['z','Zarar']].map(([v,t])=>`<button type="button" data-nfl="${id}" data-v="${v}" class="${v?'n'+v+' ':''}${f===v?'on':''}">${t}</button>`).join('')}</span>`:''}</div>`}
/** Listeyi seçime göre keser. pnl verilirse kâr / zarar süzgeci de uygulanır */
function nCut<T>(id: string,a: T[],pnl?: (t: T)=>number|null): T[]{
  const f=pnl?nfOf(id):'',l=f?a.filter(t=>{const p=pnl(t);return p!=null&&(f==='k'?p>0:p<0)}):a,n=nOf(id);return n?l.slice(0,n):l}
const nNone=(id: string): string=>`<div class="empty nno">${nfOf(id)==='k'?'Kârlı işlem yok':'Zararlı işlem yok'}</div>`;
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('[data-nn],[data-nfl]') as HTMLElement;if(!b)return;
  if(b.dataset.nn!=null)localStore('masal_n_'+b.dataset.nn,b.dataset.v);else localStore('masal_nf_'+b.dataset.nfl,b.dataset.v);
  render();renderDeck();renderXfer();if(masaOn)renderMasa();if(typeof kmDraw==='function'&&!document.getElementById('kuralv')?.hidden)kmDraw()});
const dCut=(id: string,a: string[])=>(DALL.has(id)?a:a.slice(0,5)).join('')+dMore(id,a.length);
/** Coin bazında kâr/zarar: gerçekleşen + eldeki/açıktaki (Spot'taki bölümün aynısı) */
function deskCoins(id: string,coins: any[],open: Record<string,number>,kind: 'gspot'|'lev',favs: any[]=[]): string{
  const fv=new Set((favs||[]).map((f: any)=>banKey(f.sym)));
  const m: Record<string,any>={};for(const c of coins||[])m[c.inst]={...c};
  for(const k in open)if(!m[k])m[k]={inst:k,buys:1,sells:0,realized:0};
  const list=Object.values(m).map((c: any)=>({...c,op:open[c.inst],tot:(+c.realized||0)+(open[c.inst]||0)})).sort((a: any,b: any)=>b.tot-a.tot);
  if(!list.length)return '';
  const T=list.reduce((a: number,c: any)=>a+c.tot,0),ban=new Set(banAll(orig||S?.settings));
  const rows=list.map((c: any)=>{const parts: string[]=[];
    if(kind!=='gspot')parts.push(c.sells?`${c.sells} işlem · ${c.w||0} kârlı`:'ilk işlem');else{parts.push(c.sells?`${c.sells} satış`:`${c.buys||0} alım`);if(c.bought)parts.push(U(c.bought,0)+' alındı')}
    const det=c.op!=null?(c.sells?`açıkta ${sgnU(c.op)}`:(kind==='gspot'?'elde':'açık')):'kapandı',star=fv.has(banKey(c.inst));
    return `<div class="row">${cico(c.inst)}<div class="mid"><b>${escH(sym(c.inst))}${star?`<i class="fst" title="Favori: en çok kâr getirenlerden">${ic('i-star')}</i>`:''}${ban.has(banKey(c.inst))?'<em class="lk wn in">KARA LİSTE</em>':''}</b><span>${parts.join(' · ')}</span></div>
      <div class="end"><span class="pill lg ${cls(c.tot)||'z'}"><i>${c.tot>=0?'▲':'▼'}</i>${U(Math.abs(c.tot),2)}</span><span class="est">${det}${pTL(c.tot)}</span></div></div>`});
  return `<h2 class="mh">${ic('i-pnl')}Coin bazında kâr/zarar<span class="hsum ${cls(T)}">${sgnU(T)}</span></h2><div class="card list">${dCut(id,rows)}</div>`;
}
/** Son işlemler: coin simgeli satırlar (alındı / satıldı / kapandı), tutar ve kâr/zarar USDT + TL */
function deskTrades(id: string,trades: any[],kind: 'gspot'|'lev',empty='',bars=false): string{
  if(!(trades||[]).length)return empty?`<h2 class="mh">${ic('i-list')}Son işlemler<span class="hsum">0 işlem</span></h2><div class="card"><div class="empty">${ic('i-eye')}<div>${empty}</div></div></div>`:'';
  const pnlT=(t: any)=>t.side==='AL'?null:+t.pnl||0,bmx=Math.max(1e-9,...trades.slice(0,40).map((t: any)=>Math.abs(+t.pnl||0))),rows=nCut(id,trades.slice(0,40),pnlT).map((t: any)=>{const inst=t.inst||`${t.sym}-USDT`,pnl=+t.pnl||0,buy=t.side==='AL';
    const what=kind==='lev'?(t.part?`${t.side} kademe satıldı`:`${t.side} kapandı`):buy?'alındı':'satıldı',why=escH(String(t.reason||''));
    const end=buy?`<b>${U(+t.usd||0,2)}</b><small class="etl">${usdTL(+t.usd||0)}</small>`
      :`<span class="pill ${cls(pnl)||'z'}"><i>${pnl>=0?'▲':'▼'}</i>${U(Math.abs(pnl),2)}</span><span class="est ${cls(pnl)}">${t.pct!=null?spc(+t.pct,1)+pTL(pnl):pTL(pnl).replace(/^ · /,'')}</span>`;
    return `<div class="row">${cico(inst,kind==='lev'?undefined:(buy?'AL':'SAT'),!buy&&pnl<0)}<div class="mid"><b>${escH(sym(inst))} ${what}</b><span>${ago(t.ts)}${why?' · '+why:''}</span>${bars?`<i class="dnb ${cls(pnl)}"><u style="width:${Math.max(3,Math.abs(pnl)/bmx*100).toFixed(0)}%"></u></i>`:''}</div><div class="end">${end}</div></div>`});
  return `<h2 class="mh">${ic('i-list')}Son işlemler<span class="hsum">${(n=>n?`${trades.length-n} işlem · ${n} kademe`:`${trades.length} işlem`)(trades.filter((t: any)=>t.part).length)}</span></h2><div class="card list">${nBar(id,trades.length,true)}${rows.join('')||nNone(id)}</div>`;
}
/** Piyasa: OKX Global'in en yüksek hacimli USDT pariteleri (Global spot) / USDT vadeli sözleşmeleri (Futures); dokun: grafik */
const GMK: Record<string,{t:number,l:any[],busy?:boolean}>={g:{t:0,l:[]},sw:{t:0,l:[]}};
const GSTB=new Set(['USDC','DAI','FDUSD','TUSD','PYUSD','USDG','RLUSD','USDE','EURT','EUR','XAUT','PAXG','BUSD','USDP','USD1','USDQ']);
/** Yalnız kripto (OKX instCategory 1): hisse/emtia sözleşmeleri listelenmez. Liste günde bir alınır, cihazda saklanır. */
const GCAT: Record<string,Set<string>|null>={g:null,sw:null};
async function gcat(x: 'g'|'sw'): Promise<Set<string>|null>{
  if(GCAT[x])return GCAT[x];const k='masal_gcat_'+x;
  try{const c=JSON.parse(localStorage.getItem(k)||'null');if(c&&Date.now()-c.t<86400000){GCAT[x]=new Set(c.l);return GCAT[x]}}catch(e){}
  try{const j=await tfetch(`https://www.okx.com/api/v5/public/instruments?instType=${x==='g'?'SPOT':'SWAP'}`,{cache:'no-store'},12000).then(r=>r.json());
    const l=(j?.data||[]).filter((i: any)=>(i.instCategory??'1')==='1').map((i: any)=>i.instId.split('-')[0]);
    if(l.length){GCAT[x]=new Set(l);try{localStorage.setItem(k,JSON.stringify({t:Date.now(),l}))}catch(e){}}}catch(e){}
  return GCAT[x]}
function deskMarket(x: 'g'|'sw'): string{
  const M=GMK[x];
  if(Date.now()-M.t>30000&&!M.busy){M.busy=true; // tam liste (SPOT ≈ 107 KB, SWAP ≈ 40 KB): 30 sn'de bir yeter (hacim sıralı liste)
    gcat(x).then(()=>tfetch(`https://www.okx.com/api/v5/market/tickers?instType=${x==='g'?'SPOT':'SWAP'}`,{cache:'no-store'},8000).then(r=>r.json()).then(j=>{
      M.l=(j?.data||[]).filter((t: any)=>x==='g'?/-USDT$/.test(t.instId):/-USDT-SWAP$/.test(t.instId)).map((t: any)=>{const b=t.instId.split('-')[0],last=+t.last,o=+t.open24h;
        return {inst:b+'-USDT',last,ch:o?(last/o-1)*100:0,vol:x==='g'?+t.volCcy24h:(+t.volCcy24h||0)*last}}).filter((t: any)=>!GSTB.has(sym(t.inst))&&t.last>0&&(!GCAT[x]||GCAT[x].has(sym(t.inst)))).sort((a: any,b: any)=>b.vol-a.vol).slice(0,60);
      M.t=Date.now();M.busy=false;renderDeck()})).catch(()=>{M.busy=false;M.t=Date.now()-10000})}
  const vt=(v: number)=>v>=1e9?nf(v/1e9,1)+' Mr':v>=1e6?nf(v/1e6,1)+' Mn':nf(v/1e3,0)+' B';
  const rows=M.l.map((q: any)=>`<div class="row">${cico(q.inst)}<div class="mid"><b>${sym(q.inst)}</b><span>Hacim ${vt(q.vol)} USDT · 24 sa</span></div>
      <div class="end"><b>${px(q.last)}</b><span class="pill ${cls(q.ch)||'z'}"><i>${q.ch>=0?'▲':'▼'}</i>%${nf(Math.abs(q.ch))}</span></div></div>`);
  return `<h2 class="mh">${ic('i-chart')}Piyasa<span class="hsum">OKX Global ${x==='g'?'spot':'futures'} · canlı</span></h2><div class="card list mk">${rows.length?dCut('mk'+x,rows):`<div class="empty">${ic('i-pnl')}<div>Fiyatlar yükleniyor…</div></div>`}</div><p class="hint" style="margin:6px 2px 0">Grafiği görmek için coine dokun.</p>`;
}
/** 1.190.0 · Masa akışı (bot/akis.py): sinyal → kontrolden geçen → gerçek masanın aldığı (got null: masa kapalı); altında elenme ve masa ret sebepleri */
function flowCard(F: any, mid: string, last: string): string {
  if (!F || typeof F !== 'object') return '';
  const sig = +F.sig || 0, ok = +F.ok || 0, got = F.got == null ? null : +F.got || 0, g = Math.min(got || 0, ok);
  const st = (c: string, n: string, v: string) => `<div class="fl-${c}"><b>${v}</b><span>${n}</span></div>`;
  const why = (t: string, l: any, c = '') => Array.isArray(l) && l.length ? `<div class="flr${c}"><span>${t}</span>${l.slice(0, 4).map((x: any) => `<em>${escH(String(x[0]).slice(0, 40))} <b>${nf(+x[1] || 0, 0)}</b></em>`).join('')}</div>` : '';
  const w = why('Elenme sebebi', F.red) + why('Geçti ama masa almadı', F.no, ' no');
  return `<h2 class="mh">${ic('i-chart')}Akış<span class="hsum">${Date.now() - (+F.t0 || 0) < 864e5 ? `sayım ${new Date(+F.t0).toLocaleTimeString('tr-TR', {hour: '2-digit', minute: '2-digit'})} sonrası` : 'son 24 saat'}</span></h2><div class="card mflw">
    <div class="fls">${st('a', 'sinyal', nf(sig, 0))}${ic('i-chev')}${st('b', mid, nf(ok, 0))}${ic('i-chev')}${st('c', last, got == null ? '—' : nf(got, 0))}</div>
    <div class="flb"><i class="fl-c" style="flex:${g}"></i><i class="fl-b" style="flex:${ok - g}"></i><i class="fl-x" style="flex:${sig ? sig - ok : 1}"></i></div>
    ${w || `<p class="mnote">${sig ? 'Hiçbiri elenmedi' : 'Henüz sinyal yok'}</p>`}</div>`;
}
const levFlow = (stk: boolean) => flowCard((S as any)?.lev?.[stk ? 'flow_h' : 'flow'], 'geçen', 'açılan');
/** Elle verilen emirlerin canlı adımları (Simya, Futures, Hisse, Global); her emrin kendi kartı var, uygulama kapanıp açılınca sürer.
 *  st: çalışan adım; sonuç 20 sn görünür kalır. Simya'yı mmWatch, diğerlerini jobWatch ilerletir. seen: istek anındaki son
 *  bot notu (telefon saati değil, sıra) */
interface Job {desk: string, n: string, ts: number, st: number, seen: number, steps: string[][], sym?: string, end?: number, err?: string}
let JOBS: Job[] = (() => {try {return (JSON.parse(localStore('masal_jobs') || '[]') as Job[]).filter(j => j && j.desk && Array.isArray(j.steps) && Date.now() - j.ts < 270000)} catch (e) {return []}})();
const jobSave = () => localStore('masal_jobs', JSON.stringify(JOBS));
const jobOf = (d: string) => JOBS.find(j => j.desk === d && !j.end);
function jobAdd(j: Job) {JOBS = [...JOBS.filter(x => !(x.desk === j.desk && (j.desk === 'meme' || x.sym === j.sym))), j].slice(-4); jobSave()}
function jobEnd(J: Job|undefined, st: number, err?: string) {if (!J) return; J.st = st; J.end = Date.now(); if (err) J.err = err.slice(0, 90); jobSave()}
const jobLogs = (d: string): any[] => (d === 'lev' ? [...((S as any)?.lev?.log || []), ...((S as any)?.levr?.log || [])] : d === 'deneme' ? ((S as any)?.denr?.log || []) : (S as any)?.gspotr?.log || []).filter((l: any) => Array.isArray(l));
function jobStart(desk: string, sym: string, n: string, run: string) {
  jobAdd({desk, sym, n, ts: Date.now(), st: 1, seen: jobLogs(desk).reduce((m: number, l: any) => Math.max(m, +l[0] || 0), 0), steps: [['İstek', ''], ['Kontrol ve emir', run]]}); renderDeck();
}
function jobWatch() {
  for (const J of JOBS) if (!J.end && J.desk !== 'meme') jobStep(J);
}
function jobStep(J: Job) {
  const s = J.sym.replace(/[^A-Za-z0-9]/g, ''), no = (e: string) => {jobEnd(J, 1, e); toast(`${J.n} · emir yapılmadı`, J.err)};
  if (Date.now() - J.ts > 240000) return no('sonuç gelmedi; bot notlarına bak');
  for (const l of jobLogs(J.desk).filter((l: any) => +l[0] > J.seen).sort((a: any, b: any) => +a[0] - +b[0])) {
    const t = String(l[2]), bad = (J.desk === 'lev' ? new RegExp(`^(?:ENGEL ${s} \\S+ \\(elle\\)|GERÇEK (?:EKLEME )?ENGEL ${s}(?: \\S+)?|GERÇEK ${s} (?:eklenemedi|açılamadı)): (.+)$`)
      : J.desk === 'deneme' ? new RegExp(`^ENGEL ${s}(?: \\S+)? \\(elle\\): (.+)$`)
      : new RegExp(`^(?:${s}: elle alım yapılmadı ·|ENGEL ${s}:|HATA alım ${s}:) (.+)$`)).exec(t);
    if (bad) return no(bad[1]);
    if (new RegExp(J.desk === 'lev' ? `^GERÇEK (?:AÇ|EKLE) ${s}[ :]` : J.desk === 'deneme' ? `^(?:AÇ|EKLE) ${s} |^Kapatma emri ${s} ` : `^AL ${s} `).test(t)) {jobEnd(J, 1); return toast(`${J.n} · emir gerçekleşti`)}
  }
}
function jobCard(desk: string, stk?: boolean): string {
  const now = Date.now(), keep = JOBS.filter(J => !(J.end && now - J.end > 20000) && now - J.ts < 270000);
  if (keep.length !== JOBS.length) {JOBS = keep; jobSave()}
  return JOBS.filter(J => J.desk === desk && (stk == null || (typeof hsIsStock === 'function' && hsIsStock(J.sym)) === stk)).map(J => `<div class="card mjob${J.end ? J.err ? ' bad' : ' good' : ''}"><div class="mjt"><b>${escH(J.n)}</b><span>elle emir</span></div>${J.steps.map(([t, d], i) => {
    const s = J.err && i === J.st ? 'no' : i < J.st || (i === J.st && J.end) ? 'ok' : i === J.st ? 'run' : 'w';
    return `<div class="js ${s}"><i>${s === 'ok' ? ic('i-check') : s === 'no' ? '!' : ''}</i><b>${escH(t)}</b><span>${s === 'run' ? escH(d) : s === 'ok' ? 'tamam' : s === 'no' ? escH(J.err) : 'sırada'}</span></div>`}).join('')}</div>`).join('');
}
/** Yeni gelen satır 4 sn vurgulanır; sekme ilk açıldığında elde olanlar vurgulanmaz. Dönen işlev satırın style'ını verir */
const FRESH: Record<string, Map<string, number>> = {};
function freshFx(k: string, ids: string[]): (id: string) => string {
  const now = Date.now(), old = FRESH[k], m = new Map(ids.map(i => [i, old ? old.get(i) ?? now : 0] as [string, number]));
  FRESH[k] = m;
  return id => {const a = now - (m.get(id) || 0); return a < 4000 ? ` style="--nd:-${a}ms"` : ''};
}
/** Futures (ve Hisse) pozisyon satırı: giriş → şimdi, stop ↔ hedef çubuğu; sola kaydır: Kapat, dokun: grafik + Ekle */
function levRow(p: any, fx = ''): string {const usd = (v: number, d = 2) => U(v, d), esc = escH, pf = (v: number) => nf(v, v >= 100 ? 2 : v >= 1 ? 4 : Math.min(8, 2 - Math.floor(Math.log10(v || 1))));
  const g = p.margin ? p.pnl / p.margin * 100 : 0, up = p.side === 'UZUN', now = +p.now || +p.entry;
    // 1.185.0: kademeli kâr al çubukta yeşil çentik; sıradaki kademenin fiyatı ve o kademede satılacak pay altta
    const lad: any[] = ((orig as any) || (S as any)?.settings || {})?.lev?.lad_on === false ? [] : (Array.isArray(p.lad) ? p.lad : []), sold = +p.sold || 0, got = p.got == null ? sold : +p.got || 0; // sold: geçilen kademe · got: borsada gerçekten satılan
    const nx = lad.find((t: any) => +t[1] > sold + 1e-6), prv = nx ? Math.max(sold, ...lad.filter((t: any) => +t[1] < +nx[1]).map((t: any) => +t[1])) : 0;
    const k = (v: number) => Math.max(0, Math.min(100, (v - p.stop) / ((p.tp - p.stop) || 1) * 100)), key = 'lev:' + p.sym, busy = DESK_BUSY[key] && Date.now() - DESK_BUSY[key] < 60000;
    const row = `<div class="row pos swc">${cico(p.sym + '-USDT')}
      <div class="mid"><b><span class="sy">${esc(p.sym)}</span><i class="kd ${up ? 'lu' : 'ls'}">${p.side} ${p.lev || ''}x</i>${p.hand ? '<i class="kd hd">borsadan alındı</i>' : ''}</b><span>Giriş ${pf(p.entry)} → şimdi ${pf(now)}<br><span class="nw1">${ago(p.ts)} açıldı</span> <span class="nw1">teminat ${usd(p.margin)}</span></span>
        <div class="rng">${lad.map((t: any) => `<i class="tk${got > 0 && +t[1] <= sold + 1e-6 ? ' ok' : ''}" style="left:${k(+t[0]).toFixed(1)}%"></i>`).join('')}<i class="av" style="left:${k(p.entry).toFixed(1)}%"></i><i class="mk ${cls(p.pnl)}" style="left:${k(now).toFixed(1)}%"></i></div>
        <div class="rngl"><em class="dn">Stop ${pf(p.stop)}</em><em class="up">Hedef ${pf(p.tp)}</em></div>${nx ? `<div class="rngk">${ic('i-target')}Kâr al ${pf(+nx[0])} · %${nf((+nx[1] - prv) * 100, 0)}${got > 0 ? ` <span>%${nf(got * 100, 0)} satıldı</span>` : ''}</div>` : got > 0 ? `<div class="rngk">${ic('i-check')}Kâr alındı · %${nf(got * 100, 0)}<span>kalan iz süren stopla</span></div>` : ''}</div>
      <div class="end"><b>${usd((+p.margin || 0) + (+p.pnl || 0))}</b><small class="etl">${usdTL((+p.margin || 0) + (+p.pnl || 0))}</small>${busy ? `<span class="sellst"><i class="spn"></i>Kapanıyor</span>` : `<span class="pill ${cls(p.pnl) || 'z'}"><i>${p.pnl >= 0 ? '▲' : '▼'}</i>${usd(Math.abs(p.pnl))}</span><span class="est ${cls(p.pnl)}">${spc(g, 1)}${pTL(p.pnl)}</span><button type="button" class="ladd" data-add="${esc(p.sym)}">${ic('i-plus')}Ekle</button>`}</div></div>`;
    return `<div class="swr${swOpen === 'f:' + p.sym ? ' open' : ''}${busy ? ' busy' : ''}" data-i="f:${esc(p.sym)}"${fx}><button class="swb" type="button" data-desk="lev" data-sym="${esc(p.sym)}">${ic('i-sell')}${busy ? 'Kapanıyor' : 'Kapat'}</button>${row}</div>`}

function renderLevR(part?: boolean): string {
  const R = liveF((S as any)?.levr);
  if (!R) return (S as any)?.live_z && !pw ? `<div class="warn">${ic('i-lock')}<div>Gerçek futures masasını görmek için kilidi aç.</div></div>` : '';
  const usd = (v: number, d = 2) => U(v, d), esc = escH;
  const lv = levEff((orig || S?.settings as any)?.lev), [left, ml] = levRisk((orig || S?.settings as any)?.lev); // bileşik kârda sınır kâr zirvesinden ölçülür (bot: _loss_floor)
  // Açık pozisyonlar: Spot ekranındaki satırın aynısı (coin simgesi, giriş → şimdi, stop ↔ hedef çubuğu, sola kaydır: Kapat; dokun: mum grafiği)

  // Kripto burada; hisse pozisyonları Hisse sekmesinde
  const PS = R.positions || [], isS = (p: any) => typeof hsIsStock === 'function' && hsIsStock(p.sym);
  // Hisse payı açıkken bu sekme yalnız kripto kesesini gösterir (Hisse kendi sekmesinde); hesap aynı olduğu için zarar sınırı ortak
  const hp = typeof hsPct === 'function' ? hsPct() : 0, fpn = futPnlSplit();
  const cc = ((R.coins || []) as any[]).filter((c: any) => !isStk(String(c.inst || '').split('-')[0])), cN = cc.reduce((a, c) => a + (+c.sells || 0), 0), cW = cc.reduce((a, c) => a + (+c.w || 0), 0);
  const pc = PS.filter((p: any) => !isS(p)), ph = PS.filter(isS), fsp = futSplit(), split = fsp[1] > 0 || ph.length > 0, cU = pc.reduce((a: number, p: any) => a + (+p.pnl || 0), 0);
  // Hisse pozisyonları kendi sekmesinde (tam satır, kapat/ekle orada); burada yalnız kripto + Hisse'ye bağlantı
  const fr = freshFx('lev', pc.map((p: any) => p.sym)), pos = pc.map((p: any) => levRow(p, fr(p.sym))).join(''); // Hisse pozisyonları yalnız Hisse sekmesinde (kullanıcı isteği: Futures'ta kısayol yok)
  const st = R.dead ? `<b class="dn" data-al="1">Durdu: ${esc(R.dead)}. Ayarlar → Futures → Yeniden başlat.</b>` : R.halt ? `<b class="dn" data-al="1">Bugün durduruldu: günlük zarar sınırı.</b>` : !R.on ? '<b>Kapalı.</b> Ayarlar → Futures\'tan açılır.' : !akOn('fut') && (S as any)?.kyen?.closed === true ? ((typeof (S as any)?.kyen?.untested === 'boolean' ? (S as any).kyen.untested : /^(Elle uygulandı|Yedek|yedek|Geri)/.test(String((S as any)?.kyen?.why || ''))) ? '<b>Yeni kripto girişi kapalı:</b> uygulanan kural henüz sınanmadı, bot şimdi sınıyor (birkaç saat); açık' : (S as any)?.kyen?.trial?'<b>Yeni kripto girişi kapalı:</b> kural kâğıt üstünde deneniyor; açık':(S as any)?.kyen?.weak===false?'<b>Yeni kripto girişi kapalı:</b> kural testte sağlam, kâğıt üstünde deneme bekleniyor; açık':'<b>Yeni kripto girişi kapalı:</b> kural son 180 günlük testte eksi; açık')+' pozisyonlar kurallarıyla yönetilir, testi ve denemeyi geçince kendiliğinden açılır.'+(hsHold()?' Yeni hisse girişi de kapalı.':' Hisse açık.') : '';
  // hero/sum/pos: canlı fiyat geldikçe yalnız bu üç parça (ve üstteki kutucuklar) yerinde güncellenir (bkz. lvDraw)
  const hero = `
      ${split ? deskHero('Kripto masası', fsp[0], `kripto payı %${Math.round((1 - hp) * 100)} · ${lv.real_lev ?? 3}x izole<br>hisse ${usd(fsp[1])} ayrı · hesap ${usd(R.equity)}`, fpn[0], (+R.funded || 0) * (1 - hp), left, ml,
        [['Pozisyon', String(pc.length)], ['İşlem', String(cN)], ['Kazanma', cN ? '%' + Math.round(cW / cN * 100) : '—'], ...(R.harvest ? [['Fona alınan', usd(R.harvest)]] as [string,string][] : [])])
      : deskHero('Masa', R.equity, `bütçe ${usd(R.funded)} · ${lv.real_lev ?? 3}x izole`, fpn[0] + fpn[1], R.funded, left, ml,
        [['Pozisyon', String(pc.length)], ['İşlem', String(R.closed ?? (R.trades || []).length)], ['Kazanma', R.win_rate == null ? '—' : '%' + R.win_rate], ...(R.harvest ? [['Fona alınan', usd(R.harvest)]] as [string,string][] : [])])}
      ${split ? `<p class="mnote">${ic('i-shield')}Kalan risk ve zarar sınırları hisseyle ortak (aynı borsa hesabı).</p>` : ''}
      <p class="mnote">${ic('i-lock')}Zarar durdur borsada kayıtlı. ${st}</p>${R.on ? levNeedH('k') : ''}
      ${deskReal('levr')}
    `, sum = `${ic('i-coins')}Açık pozisyonlar<span class="hsum ${cls(ph.length ? cU : +R.upl || 0)}">${pc.length} açık · ${sgnU(ph.length ? cU : +R.upl || 0)}</span>`;
  if (part) return [cmdScoped('ft', true), hero, sum, pos].join('\u0001');
  // Hisse notları (ör. "UNITREE: seans…") Hisse sekmesinde; Futures'ta yalnız kripto notları
  const hsNote = (t: string) => { const m = /^GERÇEK (?:(?:AÇ|KAPAT|ENGEL) )?([A-Z0-9]+)/.exec(t || '') || /^([A-Z0-9]+) borsadaki stop /.exec(t || ''); return !!m && typeof hsIsStock === 'function' && hsIsStock(m[1]); };
  const feed = noteFeed((R.log || []).filter((l: any) => l[1] !== 'buy' && l[1] !== 'exit' && !hsNote(l[2])), /^GERÇEK (?:(?:AÇ|KAPAT|ENGEL) )?/, 'ftn');
  return `${cmdScoped('ft')}<h2 class="mh">${ic('i-layers')}Futures<span class="hsum"><em class="rbadge">GERÇEK</em>OKX Global</span><button class="mset" type="button" data-sett="fut">${ic('i-gear')}Ayarlar</button></h2>
    <div class="card mdesk lvh">${hero}</div>${jobCard('lev', false)}${dnEntry()}
    ${pos ? `<h2 class="mh lvs">${sum}</h2><div class="card list gpos lvp">${pos}</div><p class="hint" style="margin:6px 2px 0">Kapatmak için satırı sola kaydır; grafiği görmek için dokun. Çubuk: soldaki uç stop, sağdaki uç hedef.</p>` : ''}
    ${levFlow(false)}${eqCard(R.equity_series, R.funded, split ? ' · hisse dahil' : '')}
    ${deskTrades('ltr', (R.trades || []).filter((t: any) => !isS(t)), 'lev', 'Henüz kapanan gerçek işlem yok; sinyal gelince açılır')}${deskCoins('lco', (R.coins || []).filter((c: any) => !isStk(String(c.inst || '').split('-')[0])), Object.fromEntries(pc.map((p: any) => [p.sym + '-USDT', +p.pnl || 0])), 'lev', (R.fav && R.fav.length ? R.fav : (S as any)?.lev?.fav) || [])}
    ${feed ? `<h2 class="mh">${ic('i-info')}Bot notları<span class="hsum">engel · bilgi · uyarı</span></h2><div class="card mfeed">${feed}</div>` : ''}${levWatch()}${deskMarket('sw')}`;
}
/** Kara liste adı: 'irys', 'IRYS-USDT' -> 'IRYS' */
const banKey = (x: string) => {x = String(x || '').trim(); return x.replace(/[İıi]/g, 'I').toUpperCase().split(/[-/]/)[0]}; // Türkçe klavye: "İRYS" → "IRYS"

/* ---------- Basılı tutma menüsü: Spot, Global ve Futures'taki her coin satırı / aday kutusu ----------
 * Yarım saniye basılı tutunca alttan menü açılır: Favori · Kara liste · Grafik · Elle al/aç. Değişiklik buluta hemen yazılır.
 * Favoriler ve kara listedekiler bütün listelerde işaretlenir (coin simgesinde yıldız / kırmızı çizgi). */
const LPD: Record<string,string>={mainv:'spot',gspotv:'gspot',futv:'lev'};
/** Ayar anahtarı: "hand_sync" (elle işlem eşitlemesi) kayıtta yoksa açık sayılır (bot da öyle okur) */
const swOn=(k: string): boolean=>/\.(hand_sync|dust_auto|maker)$/.test(k)?P(draft,k)!==false:!!P(draft,k);
const LPN: Record<string,string>={spot:'Spot · OKX TR',gspot:'Global spot',lev:'Futures'};
function lpRow(t: EventTarget|null): [HTMLElement,string,string]|null{
  const e=t as HTMLElement;if(!e?.closest||e.closest('button,a,input,.swb,.more,.mset'))return null;
  const v=e.closest('#mainv,#gspotv,#futv') as HTMLElement;if(!v)return null;
  const r=e.closest('[data-sb],[data-gb],[data-lo],.row') as HTMLElement;if(!r||r.closest('.swr.open'))return null;
  const raw=r.dataset.sb||r.dataset.gb||r.dataset.lo||r.querySelector<HTMLElement>('[data-coin]')?.dataset.coin||'';
  return raw?[r,LPD[v.id],raw]:null}
const lpSet=(k: 'ban'|'fav',d: string): string[]=>k==='ban'?banAll(orig||S?.settings):((((orig||S?.settings) as any)?.[k]||{})[d]||[]).map(banKey);
/** Kara liste üç masada (Spot TR · Global spot · Futures) ortak: biri eklenince/çıkınca hepsine yazılır */
const BAN_DS=['spot','gspot','lev'];
function banAll(o: any): string[]{const b=o?.ban||{};return [...new Set(BAN_DS.flatMap(d=>(Array.isArray(b[d])?b[d]:[]).map(banKey)))].filter(Boolean)}
function banSync(o: any){if(!o)return;const l=banAll(o);o.ban={...(o.ban||{})};for(const d of BAN_DS)o.ban[d]=[...l]}
function banSet(o: any,sy: string,on: boolean){if(!o)return;const l=banAll(o).filter(x=>x!==sy);if(on)l.push(sy);o.ban={...(o.ban||{})};for(const d of BAN_DS)o.ban[d]=[...l]}
let LP_T=0,LP_X=0,LP_Y=0,LP_FIRED=0;
document.addEventListener('pointerdown',e=>{const h=lpRow(e.target);clearTimeout(LP_T);if(!h)return;LP_X=e.clientX;LP_Y=e.clientY;
  LP_T=setTimeout(()=>{LP_FIRED=Date.now();try{navigator.vibrate?.(12)}catch(_){}openCoinMenu(h[1],h[2])},480)},{passive:true});
document.addEventListener('pointermove',e=>{if(Math.abs(e.clientX-LP_X)+Math.abs(e.clientY-LP_Y)>10)clearTimeout(LP_T)},{passive:true});
for(const ev of ['pointerup','pointercancel','scroll'])document.addEventListener(ev,()=>clearTimeout(LP_T),{passive:true,capture:true});
// menü açıldıktan sonra parmak kalkınca gelen tıklama satırın kendi işini (grafik vb.) açmasın
document.addEventListener('click',e=>{if(LP_FIRED&&Date.now()-LP_FIRED<900){LP_FIRED=0;e.stopPropagation();e.preventDefault()}},true);
document.addEventListener('contextmenu',e=>{if(lpRow(e.target))e.preventDefault()});
function openCoinMenu(d: string,raw: string){
  const sy=banKey(sym(raw)),inst=raw.includes('-')?raw.replace(/-SWAP$/,''):sy+'-USDT',q=document.getElementById('qsh');
  const fav=lpSet('fav',d).includes(sy),ban=lpSet('ban',d).includes(sy);
  q.dataset.n='';qHead('i-coins','Kapat');document.getElementById('qTitle').textContent=LPN[d];
  const t=(k: string,c: string,i: string,b: string,sm: string,on=false)=>`<button type="button" class="lpt ${c}${on?' on':''}" data-lp="${k}"><span>${ic(i)}</span><b>${b}</b><small>${sm}</small></button>`;
  document.getElementById('qText').innerHTML=`<div class="lph">${cico(inst)}<div class="lpn"><b>${escH(sy)}</b><small>${fav||ban?'':'Basılı tutma menüsü'}</small></div>${fav?`<em class="lk am">FAVORİ</em>`:''}${ban?`<em class="lk wn">KARA LİSTE</em>`:''}</div>
    <div class="lpg">${t('fav','lam','i-star',fav?'Favoriden çıkar':'Favoriye al',fav?'yıldız kalkar':'listelerde yıldızla görünür',fav)}
      ${t('ban','lrd','i-ban',ban?'Listeden çıkar':'Kara listeye al',ban?'yeniden işlem açılabilir':'bot yeni işlem açmaz',ban)}
      ${t('chart','lbl','i-chart','Grafik','mumlar · canlı fiyat')}
      ${t('go','lgr',d==='lev'?'i-layers':'i-buy',d==='lev'?'Elle aç':'Elle al',ban?'kara listede: kapalı':d==='lev'?'uzun ya da kısa':'piyasa fiyatından')}</div>
    <p class="hint">Kara liste bütün masalarda ortaktır: listedeki coinde bot hiçbir masada yeni işlem açmaz; elindekini kendi kuralıyla satar. Favori yalnız işarettir, botun kararını değiştirmez.</p>`;
  q.querySelectorAll<HTMLElement>('[data-lp]').forEach(b=>b.onclick=async()=>{const k=b.dataset.lp;
    if(k==='chart'){q.hidden=true;openCoin(d==='lev'?sy+'-USDT':inst,d==='spot'?'tr':d==='lev'?'sw':'g');return}
    if(k==='go'){if(ban){toast(`${sy} kara listede; önce listeden çıkar`);return}q.hidden=true;d==='spot'?openBuy(inst):d==='gspot'?openGBuy(inst):openLevOpen(sy,1);return}
    if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
    const key=k as 'ban'|'fav',had=key==='fav'?fav:ban;b.classList.add('busy');
    const upd=(o: any)=>{if(key==='ban'){banSet(o,sy,!had);return}const m=o[key]=o[key]||{},l: string[]=(m[d]||[]).filter((x: string)=>banKey(x)!==sy);m[d]=had?l:[...l,sy]};
    const ok=await cloudPatch(upd,`${sy} ${key==='fav'?'favori':'kara liste'} ${had?'çıkarıldı':'eklendi'} (${key==='fav'?d:'tüm masalar'})`);
    if(ok){for(const o of [orig,draft,S?.settings])if(o)upd(o);q.hidden=true;lpMark();
      toast(key==='fav'?(had?`${sy} favorilerden çıkarıldı`:`${sy} favorilere eklendi`):(had?`${sy} kara listeden çıkarıldı (tüm masalar)`:`${sy} kara listede: Spot, Global ve Futures'ta yeni işlem açılmaz`))}
    else{b.classList.remove('busy');toast('Kaydedilemedi, tekrar dene',patchWhy())}});
  q.hidden=false}
/** Favori ve kara listedekileri bütün coin satırlarında / kutularında işaretler (ekran her yenilendiğinde) */
function lpMark(){for(const [id,d] of Object.entries(LPD)){const v=document.getElementById(id);if(!v||v.hidden)continue;
  const F=new Set(lpSet('fav',d)),B=new Set(lpSet('ban',d));
  v.querySelectorAll<HTMLElement>('[data-sb],[data-gb],[data-lo],.row').forEach(r=>{const raw=r.dataset.sb||r.dataset.gb||r.dataset.lo||r.querySelector<HTMLElement>('[data-coin]')?.dataset.coin||'';
    if(!raw)return;const k=banKey(sym(raw));r.classList.toggle('isfav',F.has(k));r.classList.toggle('isban',B.has(k))})}}
{let lpQ=0;const mo=new MutationObserver(()=>{if(!lpQ)lpQ=requestAnimationFrame(()=>{lpQ=0;lpMark()})});
  for(const id of Object.keys(LPD)){const v=document.getElementById(id);if(v)mo.observe(v,{childList:true,subtree:true})}}
/** Futures: izlenen coinler ve sinyale uzaklık */
function levWatch(): string {
  const L = (S as any)?.lev; if (!L) return '';
  const RP: any[] | null = (S as any)?.levr ? ((S as any).levr.positions || []) : null;  // gerçek masa; yoksa sinyal çekirdeği
  const lv = levEff((orig || S?.settings as any)?.lev);
  const pf = (v: number) => nf(v, v >= 100 ? 2 : v >= 1 ? 4 : Math.min(8, 2 - Math.floor(Math.log10(v || 1))));
  // en çok kırılan (fark açılan) en üstte, sonra sinyale en yakın olanlar
  const pk = (r: any) => {const v = r.dist || 0; return (r.side === 'UZUN' ? v <= 0 : v >= 0) ? -Math.abs(v) - 1000 : Math.abs(v)};
  const w = (L.watch || []).filter((r: any) => !isStk(r.sym)).slice().sort((a: any, b: any) => pk(a) - pk(b)).map((r: any) => {const d = Math.abs(r.dist || 0), up = r.side === 'UZUN', past = up ? (r.dist || 0) <= 0 : (r.dist || 0) >= 0, near = Math.max(4, Math.min(100, 100 - d * 12));
    const ps = pf(r.px), sig = r.open && RP != null && !RP.some((p: any) => p.sym === r.sym); r = sig ? {...r, open: false, sig: true} : r;
    return `<div class="swr wsw${swOpen==='t:${escH(r.sym)}'?' open':''}" data-i="t:${escH(r.sym)}"><button class="swb buy" type="button" data-nb="${escH(r.sym)}" data-ls="${up ? 1 : -1}">${ic(up ? 'i-buy' : 'i-sell')}Pozisyon aç</button><div class="wr swc ${up ? 'wu' : 'wd'}${r.open ? ' ws-o' : r.sig ? ' ws-s' : past ? ' ws-k' : ''}" data-lo="${escH(r.sym)}" data-ls="${up ? 1 : -1}" role="button"><div><b>${escH(r.sym)}</b><em>${r.open ? 'AÇIK' : r.sig ? 'SİNYAL' : up ? '↑ UZUN' : '↓ KISA'}</em>${volHot(r) ? `<span class="vsp" title="Hacim ortalamanın ${nf(r.vr, 1)} katı">${ic('i-bolt')}×${nf(r.vr, 1)}</span>` : ''}</div><div class="wpx"><span>${ps}</span><small>${pxTL(r.px)}</small></div><div class="wfk"><small class="${past && !r.open ? 'up' : ''}">Fark ${past ? '−' : '+'}%${nf(d, 1)}</small><small class="wst">${r.open ? 'pozisyon açık' : r.sig ? 'masada yok' : past ? 'kırıldı' : 'sinyale'}</small></div><i style="width:${(r.open || past ? 100 : near).toFixed(0)}%"></i></div></div>`}).join('');
  return `<h2 class="mh">${ic('i-eye')}İzlenen coinler<span class="hsum">sinyale uzaklık · saatlik</span></h2>
    <div class="card"><div class="wgrid wlev">${w || `${skChart()}`}</div>
    <p class="hint">${levSrc(lv)==='kural'?'Kendi kuralın açık: işlemler senin giriş koşulların sağlanınca açılır; aşağıdaki çubuklar yalnız kırılım seviyesine uzaklığı gösterir. ':''}Elle açmak için coine dokun. Çubuk dolu = sinyale yakın. Fiyat son ${lv.brk_h??20} saatin zirvesini aşınca UZUN, dibini kırınca KISA açılır (${lv.trend_on===false?'eğilim filtresi kapalı':`${lv.trend_h??200} saatlik ortalamanın yönünde`}).</p></div>
`;
}
/** Hacim patlaması: coinin son mum hacmi kendi ortalamasının 3 katını VE izlenen coinlerin ortanca oranının 2 katını aşmalı.
 *  Böylece bütün piyasa aynı anda hareketlenince her satır yanmaz; yalnız o coine özgü sıçrama işaretlenir. */
function volHot(r: any): boolean{const v = r?.vr || 0; if (v < 3) return false;
  const a = ((S as any)?.lev?.watch || []).map((w: any) => w.vr || 0).sort((x: number, y: number) => x - y), m = a.length ? a[a.length >> 1] : 0;
  return v >= 2 * m}
/** Futures elle açma: izlenen coine dokun → yön seç → aç. Sonrası botun kuralıyla yönetilir. */
function openLevOpen(sym: string, side0: number){
  const L: any=(S as any)?.lev,R: any=(S as any)?.levr,lv: any=levEff((orig||S?.settings as any)?.lev),r: any=(L?.watch||[]).find((w: any)=>w.sym===sym);
  if(r?.open||((S as any)?.levr?.positions||[]).some((x: any)=>x.sym===sym)){openLevAdd(sym);return}if(!r)return;
  let side=side0;const real=!!(R&&+R.funded>0),lev=+(real?(lv.real_lev??3):lv.lev)||3,eq=real?(+R.equity||+R.funded||0):(+L?.equity||+L?.bank||0),risk=+lv.risk_pct||1;
  const q=document.getElementById('qsh');q.dataset.n='';qHead('i-layers','Vazgeç');document.getElementById('qTitle').textContent=`${sym} · futures`;
  const draw=()=>{const up=side>0,against=r.up!=null&&r.up!==up;
    const ak=akOn('fut'), rr: any=((S as any)?.alkac?.rules||{})[typeof hsIsStock==='function'&&hsIsStock(sym)?'hisse':'fut']||{};
    const atr=+r.atr||0,dist=ak?r.px*(+rr.sl||0.022):(+lv.sl_atr||6)*atr,tpd=ak?r.px*(+rr.tp||0.035):(+lv.tp_atr||24)*atr,qty=(ak?r.px:atr)?Math.min(eq*risk/100/dist,eq/Math.max(3,+lv.max_pos||3)*lev/r.px):0,nt=qty*r.px,mg=nt/lev;
    const calc=(ak?r.px:atr)&&nt?`<div class="pavg"><div><span>Teminat</span><b>${U(mg,2)}</b></div><div><span>İşlem büyüklüğü</span><b>${U(nt,2)}</b></div><div><span>Kaldıraç</span><b>${lev}x</b></div></div>
      ${pnlCalc({u:'USDT',now:0,size:nt,side,ref:mg,min:-15,max:15,what:'Fiyat',marks:[['Kâr al',side*tpd/r.px*100,tpd*qty],['Zarar durdur',-side*dist/r.px*100,-dist*qty]]})}`:'';
    document.getElementById('qText').innerHTML=`<div class="xfs">
      <div class="seg lseg"><button type="button" data-sd="1" class="${up?'on up':''}">${ic('i-buy')}<b>UZUN</b><small>yükselişe</small></button><button type="button" data-sd="-1" class="${!up?'on dn':''}">${ic('i-sell')}<b>KISA</b><small>düşüşe</small></button></div>
      ${!ak&&against?`<div class="warn">${ic('i-info')}<div>Kısa vadeli eğilim (20/50 ortalaması) şu an <b>${r.up?'yukarı':'aşağı'}</b>. Ters yönde açarsan eğilim 2 saat böyle kalırsa bot “eğilim döndü” kuralıyla kapatır.</div></div>`:''}
      <div class="xinfo">
        <div>${ic('i-chart')}<span>Fiyat</span><b>${nf(r.px,r.px>=100?2:4)} USDT</b></div>
        <div>${ic('i-layers')}<span>Kaldıraç</span><b>${lev}x · izole</b></div>
        <div>${ic('i-shield')}<span>Risk</span><b>en fazla %${nf(risk,1)} · ≈ ${U(eq*risk/100,2)}</b></div>
        <div>${ic('i-stop')}<span>Zarar durdur</span><b>${ak?`Al-kaç %${nf((+rr.sl||0.022)*100,1)} (borsada kurulur)`:`${nf(+lv.sl_atr||6,1)} ATR geride (borsada kurulur)`}</b></div>
        <div>${ic('i-target')}<span>Kâr al</span><b>${ak?`Al-kaç %${nf((+rr.tp||0.035)*100,1)} · en çok ${+rr.hold_h||16} saat`:`${nf(+lv.tp_atr||24,1)} ATR ileride`}</b></div>
      </div>
      ${calc}
      <p class="hint">${ak?'Açtıktan sonra Al-kaç yönetir: kâr, zarar ve süre. Eski ATR hedefi ve iz süren stop bu modda çalışmaz.':'Açtıktan sonra bot kendi kuralıyla yönetir: kâr al, zarar durdur, iz süren stop; eğilim 2 saat ters kalırsa kapatır.'} İstersen Pozisyonlar'dan elle kapatırsın.</p>
      <button class="btn primary xgo lgo ${up?'up':'dn'}" id="loGo">${ic(up?'i-buy':'i-sell')}${up?'UZUN':'KISA'} aç</button></div>`;
    pcInit();document.querySelectorAll<HTMLElement>('[data-sd]').forEach(b=>b.onclick=()=>{side=+b.dataset.sd;draw()});
    const go=document.getElementById('loGo') as HTMLButtonElement;go.onclick=async()=>{
      if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}go.disabled=true;fastWatch();
      const req={id:'o'+Date.now().toString(36),ts:Date.now(),desk:'lev',act:'open',sym,side};
      const ok=await cloudPatch(o=>{(o as any).desk_cmd=[...((o as any).desk_cmd||[]).filter((x: any)=>Date.now()-(x.ts||0)<600000),req]},'Futures elle aç: '+sym+' '+(side>0?'UZUN':'KISA'));
      if(ok){q.hidden=true;jobStart('lev',sym,`${sym} ${side>0?'UZUN':'KISA'}`,'bot açıyor');toast(`${sym} ${side>0?'UZUN':'KISA'} açma isteği gönderildi; bot birkaç saniyede açar`)}else{go.disabled=false;toast('İstek gönderilemedi, tekrar dene',patchWhy())}}};
  draw();q.hidden=false;
}
/** Futures elle ekleme: açık gerçek pozisyona aynı yön ve kaldıraçla bir giriş payı kadar eklenir. Bot sınırları uygular
 *  (en çok 5x, günlük zarar sınırı, masa durdu, teminat en çok iki giriş payı, toplam risk en çok iki işlem riski). */
function openLevAdd(sym: string){
  const R: any=(S as any)?.levr,p: any=(R?.positions||[]).find((x: any)=>x.sym===sym);
  if(!p){toast(`${sym} gerçek masada açık değil; ekleme yalnız gerçek pozisyona yapılır`);return}
  const lv: any=levEff((orig||S?.settings as any)?.lev),lev=+p.lev||0,eq=+R.equity||+R.funded||0,slots=Math.max(3,+lv.max_pos||3);
  const mg=Math.max(0,Math.min(eq/slots,+R.available||eq,2*eq/slots-(+p.margin||0))*0.97),up=p.side==='UZUN';
  const why=R.dead?'masa durdu':R.halt?'günlük zarar sınırı dolu':lev>20?`pozisyon ${lev}x, eklemede en fazla 20x`:mg<0.5?'pozisyon izin verilen en büyük boyutta':'',hi=!why&&lev>5;
  const q=document.getElementById('qsh');q.dataset.n='';qHead('i-layers','Vazgeç');document.getElementById('qTitle').textContent=`${sym} · pozisyona ekle`;
  document.getElementById('qText').innerHTML=`<div class="xfs"><div class="xinfo">
      <div>${ic(up?'i-buy':'i-sell')}<span>Pozisyon</span><b>${up?'↑ UZUN':'↓ KISA'} · ${lev}x · izole</b></div>
      <div>${ic('i-chart')}<span>Giriş / şimdi</span><b>${nf(+p.entry,+p.entry>=100?2:4)} / ${nf(+p.now,+p.now>=100?2:4)}</b></div>
      <div>${ic('i-layers')}<span>Teminat</span><b>${U(+p.margin||0,2)}</b></div>
      <div>${ic('i-plus')}<span>Eklenebilir</span><b>≈ ${U(mg,2)}</b></div>
      <div>${ic('i-stop')}<span>Zarar durdur</span><b>${akOn('fut')?`Al-kaç · ${nf(akStop(p),+p.entry>=100?2:4)}`:nf(+p.stop,+p.stop>=100?2:4)}</b></div></div>
    ${levChartH(p)}
    ${why?`<div class="warn">${ic('i-info')}<div>Şu an eklenemez: ${why}.</div></div>`:''}
    ${hi?`<div class="warn">${ic('i-info')}<div>Dikkat: pozisyon ${lev}x. Önerilen en çok 5x; eklersen ${lev}x kaldıraçla eklenir, tasfiye fiyatı daha yakın olur.</div></div>`:''}
    <p class="hint">${akOn('fut')?'Aynı yön ve kaldıraçla eklenir. Al-kaç açıkken çıkış kâr, zarar ve süredir; eski ATR hedefi kullanılmaz.':'Aynı yön ve kaldıraçla eklenir; zarar durdurun yeri değişmez, pozisyonun tamamına kurulur.'} Sınırlar: teminat en çok iki giriş payı, stopa kadar toplam risk en çok iki işlem riski; günlük zarar sınırı dolunca ya da masa durunca eklenmez.</p>
    <button class="btn primary xgo lgo ${why?'off':up?'up':'dn'}" id="laGo"${why?' disabled':''}>${ic('i-layers')}Pozisyona ekle</button></div>`;
  const go=document.getElementById('laGo') as HTMLButtonElement;go.onclick=async()=>{
    if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}go.disabled=true;fastWatch();
    const req={id:'a'+Date.now().toString(36),ts:Date.now(),desk:'lev',act:'add',sym};
    const ok=await cloudPatch(o=>{(o as any).desk_cmd=[...((o as any).desk_cmd||[]).filter((x: any)=>Date.now()-(x.ts||0)<600000),req]},'Futures elle ekle: '+sym);
    if(ok){q.hidden=true;jobStart('lev',sym,sym+' · ekle','bot ekliyor');toast(`${sym} ekleme isteği gönderildi; bot birkaç saniyede ekler`)}else{go.disabled=false;toast('İstek gönderilemedi, tekrar dene',patchWhy())}};
  q.hidden=false;
}
document.addEventListener('click',e=>{const t=(e.target as HTMLElement).closest?.('[data-lo]') as HTMLElement;if(!t||swBusy(t))return;const sy=t.dataset.lo,sd=+t.dataset.ls;
  const r: any=(((S as any)?.lev?.watch)||[]).find((w: any)=>w.sym===sy);
  if(r?.open){openLevOpen(sy,sd);return}
  openCoin(sy+'-USDT','sw',[],r?[['Sinyal',`${r.side==='UZUN'?'↑ UZUN':'↓ KISA'} · sinyale %${nf(Math.abs(r.dist||0),1)}`]]:undefined,['Elle aç',()=>openLevOpen(sy,sd)])});
/** Global spot elle alım: aday kutusuna ya da "Coin al"a dokun → coin + tutar seç → al. Sonrası botun kademe
 *  kuralıyla yönetilir (kâr al, zarar sınırı). Bot da aynı güvenlik kurallarını uygular; uymazsa kayda ENGEL yazar. */
function openGBuy(inst0: string){
  const gs: any=gsLive((orig||S?.settings as any)?.gspot),P: any=(S as any)?.gspot,RR: any=(S as any)?.gspotr;
  const G: any=RR,desk='gspotr';  // yalnız gerçek masa: sanal deneme defterine elle işlem yazılmaz
  if(!G){toast('Global masası henüz hazır değil');return}
  if(gs.on===false){toast('Global masası kapalı; Ayarlar → Global\'den aç');return}
  let inst=inst0||'',amt=0;
  const q=document.getElementById('qsh');q.dataset.n='';qHead('i-globe','Vazgeç');
  const base=+G.start||0,used=(G.positions||[]).reduce((a: number,p: any)=>a+(+p.cost||0),0);
  const free=Math.max(0,Math.min(+G.cash||0,(+(gs.use_pct??90))/100*base-used));
  const draw=()=>{
    const sy=inst.replace(/-USDT$/,''),p=(G.positions||[]).find((x: any)=>x.inst===inst),n=p?+p.lots||0:0;
    const l1=base*(+(gs.lot_pct??12))/100,nxt=n<=0?l1:l1*(+(n===1?(gs.lot2_pct??70):(gs.lot3_pct??100)))/100;
    if(!amt)amt=Math.round(Math.min(nxt,free)*100)/100;
    const w=(P?.watch||[]).find((x: any)=>x.i===inst),banned=!!sy&&banAll(orig||S?.settings).includes(banKey(sy));
    const full=!p&&(G.positions||[]).length>=+(gs.max_coins??5),maxl=n>=+(gs.max_lots??5);
    const why=!sy?'':banned?'Bu coin Global kara listesinde.':!w?'Bu coin için bot hedefi yok; elle alım kilitli.':w.g>0?`Alım kilitli: fiyat botun alım hedefinin %${nf(w.g,1)} üstünde. Fiyat hedefe inince açılır.`:w?.fs?'Futures masası bu coinde KISA; ters pozisyon açılmaz.':full?`En çok ${gs.max_coins??5} coin tutulur; önce birini sat.`:maxl?`Bu coinde en çok ${gs.max_lots??5} kademe alınır.`:free<5?'Kullanılabilir para 5 USDT\'nin altında.':'';
    document.getElementById('qTitle').textContent=sy?`${sy} · Global elle al`:'Global elle al';
    document.getElementById('qText').innerHTML=`<div class="xfs">
      <label class="gbin">${ic('i-coins')}<input id="gbSym" type="text" inputmode="text" autocapitalize="characters" autocomplete="off" spellcheck="false" placeholder="Coin (ör. BTC)" value="${escH(sy)}"><span>/USDT</span></label>
      <div class="xinfo">
        ${w?`<div>${ic('i-chart')}<span>Fiyat</span><b>${nf(w.p,w.p>=100?2:w.p>=1?4:6)} USDT</b></div>`:''}
        <div>${ic('i-layers')}<span>Kademe</span><b>${n+1}. kademe${p?` · elde ${U(+p.val||0,2)}`:''}</b></div>
        <div>${ic('i-wallet')}<span>Kullanılabilir</span><b>${U(free,2)}${usdTL(free)?` · ${usdTL(free)}`:''}</b></div>
        <div>${ic('i-target')}<span>Kâr al</span><b>alışın %${nf(+(gs.lot_tp_pct??3.5),1)} üstünde</b></div>
      </div>
      <div class="xq gbq">${[[nxt,'Kademe'],[10,''],[20,''],[free,'Hepsi']].map(([v,t])=>{const x=Math.round(Math.min(+v,free)*100)/100;return `<button type="button" data-ga="${x}"${Math.abs(x-amt)<0.005?' class="on"':''}${x<5?' disabled':''}>${t||nf(x,0)}<small>${t?nf(x,2):usdTL(x)}</small></button>`}).join('')}</div>
      <div class="gbam"><span>Tutar</span><b>${U(amt,2)}</b><small>${usdTL(amt)}</small></div>
      ${why?`<div class="warn">${ic('i-info')}<div>${why}</div></div>`:''}
      <p class="hint">Gerçek parayla piyasa fiyatından alınır. Sonrasını bot kendi kademe kuralıyla yönetir; istersen satırı sola kaydırıp satarsın.</p>
      <button class="btn primary xgo" id="gbGo"${!sy||why||amt<5?' disabled':''}>${ic('i-buy')}${sy?`${escH(sy)} al · ${U(amt,2)}`:'Coin seç'}</button></div>`;
    const inp=document.getElementById('gbSym') as HTMLInputElement;
    inp.onchange=()=>{const v=inp.value.trim().toUpperCase().replace(/[^A-Z0-9]/g,'');inst=v?v+'-USDT':'';amt=0;draw()};
    document.querySelectorAll<HTMLElement>('[data-ga]').forEach(b=>b.onclick=()=>{amt=+b.dataset.ga;draw()});
    const go=document.getElementById('gbGo') as HTMLButtonElement;go.onclick=async()=>{
      if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}go.disabled=true;fastWatch();
      const req={id:'b'+Date.now().toString(36),ts:Date.now(),desk,act:'buy',sym:inst,amt};
      const ok=await cloudPatch(o=>{(o as any).desk_cmd=[...((o as any).desk_cmd||[]).filter((x: any)=>Date.now()-(x.ts||0)<600000),req]},'Global elle al: '+sy+' '+amt);
      if(ok){q.hidden=true;jobStart('gspotr',sy,sy,'bot alıyor');toast(`${sy} alım isteği gönderildi; bot birkaç saniyede alır`)}else{go.disabled=false;toast('İstek gönderilemedi, tekrar dene',patchWhy())}};
  };
  draw();q.hidden=false;
}
document.addEventListener('click',e=>{const t=(e.target as HTMLElement).closest?.('[data-gb]') as HTMLElement;if(!t||swBusy(t))return;const i=t.dataset.gb;
  if(!i||!t.classList.contains('wr')){openGBuy(i);return}
  // aday kutusu: önce mumlu grafik (alım seviyesi çizgisiyle), altında "Al" düğmesi
  const w: any=(((S as any)?.gspot?.watch)||[]).find((x: any)=>x.i===i),tg=w&&w.g!=null?w.p/(1+w.g/100):0;
  openCoin(i,'g',tg?[[tg,'Alım seviyesi','#3B6FD8']]:[],w?[['Durum',w.fs?'Futures kısa · alınmaz':w.f?'Filtrede · bekliyor':w.g<=0?'Alım seviyesinde':'Alım seviyesine %'+nf(w.g,1)]]:undefined,['Elle al',()=>openGBuy(i)])});
/** Global spot masası (OKX Global, USDT pariteleri, kademeli strateji): gerçek masa; alım adayları botun taramasından. */
/** Gerçek Global masasında borsadaki gerçek para: kendi USDT'si + eldeki coinlerin değeri (bütçe değil) */
const gReal=(G: any)=>(+G?.phys||0)+(+G?.fund_res||0)+((G?.positions||[]) as any[]).reduce((a,p)=>a+(+p.val||0),0);
/** İşaretli tutar; kuruşun altı işaretsiz ve renksiz ("−0,00" yazmaz) */
const zc=(v: number): number=>Math.abs(v)<0.005?0:v;
const sgnU=(v: number)=>(zc(v)?v<0?'−':'+':'')+U(Math.abs(v),2);
function renderGspot(part?: boolean): string {
  const gs: any = gsLive((orig || S?.settings as any)?.gspot), P: any = (S as any)?.gspot, RR: any = liveG((S as any)?.gspotr);
  const real = !!RR, G: any = RR, desk = 'gspotr', hold = gyHold(), GY: any = (S as any)?.gyen;
  if (gs.on === false && !(RR?.positions || []).length) return `<h2 class="mh">${ic('i-globe')}Global spot<span class="hsum">kapalı</span><button class="mset" type="button" data-sett="gspot">${ic('i-gear')}Ayarlar</button></h2>
    <div class="card moff"><span class="moi">${ic('i-globe')}</span><b>Global spot masası kapalı</b><p>Ayarlar → Global'den açılır.</p></div>`;
  if (!G) return (S as any)?.live_z && !pw ? `<div class="warn">${ic('i-lock')}<div>Gerçek Global masasını görmek için kilidi aç.</div></div>`
    : `<div class="empty">${ic('i-globe')}<div>Global spot masası hazırlanıyor; ilk veriler birkaç dakika içinde gelir</div></div>`;
  const usd = (v: number, d = 2) => U(v, d), esc = escH, tp = +(gs.lot_tp_pct ?? 3.5);
  const pf = (v: number) => nf(v, v >= 100 ? 2 : v >= 1 ? 4 : Math.min(8, 2 - Math.floor(Math.log10(v || 1))));
  const ml = real ? +(gs.max_loss ?? 15) : 0, left = real ? Math.max(0, ml + Math.min(0, G.pnl)) : 0;
  // Eldeki coinler: Spot ekranındaki satırın aynısı (coin simgesi, alış → şimdi, kâr al / zarar sınırı çubuğu, sola kaydır: Sat)
  const tpP = tp / 100, slP = +(gs.stop_pct ?? 10) / 100;
  const fr = freshFx('gl', (G.positions || []).map((p: any) => p.inst));
  const pos = (G.positions || []).map((p: any) => {const g = p.cost ? p.pnl / p.cost * 100 : 0, sl = p.avg * (1 - slP), tpx = p.avg * (1 + tpP), lg = (pf(sl) + pf(tpx)).length > 14; // uzun fiyatta kısa ad (Spot satırıyla aynı kural)
    const k = (v: number) => Math.max(0, Math.min(100, (v - sl) / (tpx - sl) * 100)), busy = p.pending || (DESK_BUSY[desk + ':' + p.inst] && Date.now() - DESK_BUSY[desk + ':' + p.inst] < 60000);
    const row = `<div class="row pos swc">${cico(p.inst)}
      <div class="mid"><b><span class="sy">${esc(p.sym)}</span>${pq(p.inst)}${p.lots > 1 ? `<i class="kd">${p.lots} kademe</i>` : ''}${p.hand ? `<i class="kd hd">borsadan alındı</i>` : ''}</b><span>Alış ${pf(p.avg)} → şimdi ${pf(p.px)}<br>${ago(p.ts)} alındı<br>maliyet ${usd(p.cost)}${p.est ? ' · katılma anı fiyatı' : ''}${p.gs ? `<br><i class="gst">${ic('i-shield')}Borsada stop ${pf(p.gs)}</i>` : ''}</span>
        <div class="rng"><i class="av" style="left:${k(p.avg).toFixed(1)}%"></i><i class="mk ${cls(p.pnl)}" style="left:${k(p.px).toFixed(1)}%"></i></div>
        <div class="rngl"><em class="dn">${lg ? 'Zarar' : 'Zarar sınırı'} ${pf(sl)}</em><em class="up">${lg ? 'Kâr' : 'Kâr al'} ${pf(tpx)}</em></div></div>
      <div class="end"><b>${usd(p.val)}</b><small class="etl">${usdTL(p.val)}</small>${busy ? `<span class="sellst"><i class="spn"></i>Satılıyor</span>` : `<span class="pill ${cls(p.pnl) || 'z'}"><i>${p.pnl >= 0 ? '▲' : '▼'}</i>${usd(Math.abs(p.pnl))}</span><span class="est ${cls(p.pnl)}">${spc(g, 1)}${pTL(p.pnl)}</span><button type="button" class="ladd" data-g="${esc(p.inst)}">${ic('i-plus')}Ekle</button>`}</div></div>`;
    return `<div class="swr${swOpen === 'g:' + p.inst ? ' open' : ''}${busy ? ' busy' : ''}" data-i="g:${esc(p.inst)}"${fr(p.inst)}><button class="swb" type="button" data-desk="${desk}" data-sym="${esc(p.inst)}">${ic('i-sell')}${busy ? 'Satılıyor' : 'Sat'}</button>${row}</div>`}).join('');
  const full = (G.positions || []).length >= +(gs.max_coins ?? 5);
  const W = (P?.watch || []).slice().sort((a: any, b: any) => ((a.f || a.fs) ? 1 : 0) - ((b.f || b.fs) ? 1 : 0) || a.g - b.g).slice(0, 8).map((w: any) => {const d = w.g, ok = d <= 0 && !w.f && !w.fs && !hold && (w.h || !full), yen = hold && d <= 0 && !w.f && !w.fs, near = Math.max(4, Math.min(100, 100 - Math.max(0, d) * 12));
    return `<div class="swr wsw${swOpen==='t:${esc(w.i)}'?' open':''}" data-i="t:${esc(w.i)}"><button class="swb buy" type="button" data-nb="${esc(w.i)}">${ic('i-buy')}Al</button><div class="wr swc ${ok ? 'wu' : 'wd'} ${stc(String(w.fs ? 'FUTURES KISA' : w.f ? 'FİLTRE' : yen ? 'YENİLEYİCİ' : ok ? 'ŞART TAMAM' : d <= 0 && full && !w.h ? 'SINIR DOLU' : w.h ? (w.h + 1) + '. KDM' : 'ADAY'))}" data-gb="${esc(w.i)}" role="button"><div><b>${esc(sym(w.i))}</b><em>${w.fs ? 'FUTURES KISA' : w.f ? 'FİLTRE' : yen ? 'YENİLEYİCİ' : ok ? 'ŞART TAMAM' : d <= 0 && full && !w.h ? 'SINIR DOLU' : w.h ? (w.h + 1) + '. KDM' : 'ADAY'}</em></div><div class="wpx"><span>${pf(w.p)}</span><small>${pxTL(w.p)}</small></div><div class="wfk"><small class="${d <= 0 ? 'up' : ''}">Fark ${d <= 0 ? '−' : '+'}%${nf(Math.abs(d), 1)}</small><small>${d <= 0 ? 'hedefin altında' : 'hedefe'}</small></div><i style="width:${(ok ? 100 : near).toFixed(0)}%"></i></div></div>`}).join('');
  const warm = P && P.uni && P.warm < P.uni ? `<p class="hint">Mumlar yükleniyor: ${P.warm}/${P.uni} coin hazır. Bir coin, 60 saatlik verisi tamamlanınca alınabilir.</p>` : '';
  const empty = real && gReal(G) < 0.5;
  const ready = Math.min(+G.fund_res || 0, G.start);
  const st = real ? (hold ? `<b>Yenileyici kapalı tutuyor:</b> ${GY?.ts ? GY.trial ? 'yeni ayar kâğıt üstünde deneniyor' : 'son test şartları sağlamadı' : 'ilk test sürüyor'}; yeni alım yok, eldeki coinler kurallarıyla satılır. Haftada bir yeniden sınar; ${GY?.trial ? 'deneme 30 günün sonunda artıdaysa kendisi açar' : 'sağlam ayar bulursa önce 30 gün kâğıt üstünde dener, artıda biterse kendisi açar'}.` : empty ? (splitOn() ? `<b>Masada para yok.</b> Hata ya da zarar değil. OKX TR'ye yatırdığın para kendiliğinden bölüştürülür; yarısı bu masaya eklenir. Elle göndermek için Kasalar › Aktar, sonra Eşleştir.` : `<b>Masada para yok.</b> Hata ya da zarar değil. Kasalar'dan Global'e USDT gönder, sonra aşağıdaki Eşleştir'e dokun: boştaki para masaya eklenir.`) : !(G.positions || []).length && !(+G.phys > 0.5) && (+G.fund_res || 0) > 0.5 ? `<b>Alım bekleniyor.</b> Fon hesabında ${usd(ready)} bu masaya ayrıldı; ilk alımda işlem hesabına geçer. Elle aktarımlar ve diğer masalar bu paraya dokunmaz.` : G.halt ? `<b class="dn">Yeni alım durdu: ${esc(G.halt)}.</b>` : !gs.real ? '<b>Gerçek mod kapalı:</b> yeni alım yok, eldeki coinler kurallarıyla satılır.' : 'Para Global fon hesabından alım anında işlem hesabına geçer; futures masasının parasına dokunulmaz.')
    : '';
  const hero = `
      ${((h: string) => real && !empty ? h : h.replace(/<div class="drisk">[\s\S]*?<\/div><\/div>\s*/, ''))(deskHero('Masada gerçek para',
        real ? gReal(G) : G.equity,
        empty ? (splitOn() ? 'masa boş · yeni yatırma kendiliğinden gelir' : 'masa boş · para gelince başlar') : real ? `bütçe ${usd(G.start)} · coin ${usd((G.positions || []).reduce((a: number, p: any) => a + (+p.val || 0), 0))} · boşta ${usd((+G.phys || 0) + (+G.fund_res || 0))}` : `boşta ${usd(G.cash)} · başlangıç ${usd(G.start)}`, G.pnl, empty ? 0 : G.start, left, ml,
        [['Coin', String((G.positions || []).length)], ['Satış', String(G.sells || 0)], ['Kazanma', G.win_rate == null ? '—' : '%' + G.win_rate], ['Kâr', '%' + nf(tp, 1)]]))}
      <p class="mnote">${ic('i-lock')}${st}${G.err ? ` <b class="dn">Uyarı: ${esc(G.err).slice(0, 90)}</b>` : ''}</p>
      ${gsBreak(G)}
      ${real ? deskReal('gspotr') : ''}
    `, sum = `${ic('i-coins')}Eldeki coinler<span class="hsum ${cls((G.positions || []).reduce((a: number, p: any) => a + (+p.pnl || 0), 0))}">${(G.positions || []).length} coin · ${sgnU((G.positions || []).reduce((a: number, p: any) => a + (+p.pnl || 0), 0))}</span>`;
  if (part) return [cmdScoped('gl', true), hero, sum, pos].join('\u0001');
  const feed = noteFeed((G.log || []).filter((l: any) => l[1] !== 'buy' && l[1] !== 'exit'), /^(?:AL|SAT|HATA|ENGEL:?|DUR:) ?/, 'gln');
  return `${cmdScoped('gl')}<h2 class="mh">${ic('i-globe')}Global<span class="hsum"><em class="rbadge">GERÇEK</em>${hold ? 'yeni alım kapalı' : 'OKX Global'}</span><button class="mset" type="button" data-sett="gspot">${ic('i-gear')}Ayarlar</button></h2>
    <div class="card mdesk lvh">${hero}</div>${jobCard('gspotr')}
    ${pos ? `<h2 class="mh lvs">${sum}</h2><div class="card list gpos lvp">${pos}</div><p class="hint" style="margin:6px 2px 0">Satmak için satırı sola kaydır. ${akOn('global') ? 'Al-kaç: kâr, zarar ve süre dolunca satılır.' : `Her kademe alışının %${nf(tp, 1)} üstünde satılır; çubuk ortalamaya göre.`} Grafiği görmek için dokun.</p>` : ''}
    ${eqCard(G.equity_series, G.start)}
    ${deskTrades('gtr', G.trades, 'gspot', hold ? 'Henüz işlem yok; yeni alım kapalı' : 'Henüz işlem yok; fiyat alım hedefine inince alır')}${deskCoins('gco', G.coins, Object.fromEntries((G.positions || []).map((p: any) => [p.inst, +p.pnl || 0])), 'gspot', (G.fav && G.fav.length ? G.fav : P?.fav) || [])}
    ${feed ? `<h2 class="mh">${ic('i-info')}Bot notları<span class="hsum">engel · bilgi · uyarı</span></h2><div class="card mfeed">${feed}</div>` : ''}
    <h2 class="mh">${ic('i-eye')}Alım adayları<span class="hsum">${P?.uni || 0} coin · 15 dk</span><button class="mset" type="button" data-gb="">${ic('i-buy')}Elle al</button></h2>
    <div class="card"><div class="wgrid">${W || `${skChart()}`}</div>
    <p class="hint">Hacmi en yüksek ${gs.coins ?? 30} USDT paritesi izlenir. ${akOn('global') ? `Al-kaç açık: ${hrs(akSaved('global','look'))} saatlik kırılımda alınır; ${akEnd('global')}. Kademe ayarı kullanılmaz.` : `Fiyat son ${gs.sma_hours ?? 72} saatin ortalamasının %${nf(+(gs.step_pct ?? 3.3), 1)} altına inince 1. kademe alınır; her kademe alışının %${nf(tp, 1)} üstünde satılır. Çubuk dolu = hedefe yakın.`} Grafik ve elle alım için coine dokun.</p>${warm}</div>${deskMarket('g')}`;
}
/** Futures pozisyonunu elle kapatma düğmesi: istek ayarlara yazılır, bot birkaç saniyede uygular */
const DESK_BUSY: Record<string, number> = {};
document.addEventListener('click', async e => {
  const b = (e.target as HTMLElement).closest?.('[data-desk]') as HTMLButtonElement; if (!b) return;
  if (!token) { toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return; }
  const desk = b.dataset.desk, sym = b.dataset.sym, lbl = b.textContent; DESK_BUSY[desk + ':' + sym] = Date.now(); swOpen = ''; {const r = b.closest('.swr'); if (r) {r.classList.remove('open', 'drag', 'sx'); r.classList.add('busy')}} b.disabled = true; // satır yerine döner, 'Kapanıyor' rozetiyle bekler if (b.classList.contains('swb')) b.innerHTML = '<i class="spn"></i>Gönderildi'; else b.textContent = 'Gönderildi…';
  const req = {id: 'c' + Date.now().toString(36), ts: Date.now(), desk, act: desk === 'lev' || desk === 'deneme' ? 'close' : 'sell', sym};
  const ok = await cloudPatch(o => { (o as any).desk_cmd = [...((o as any).desk_cmd || []).filter((r: any) => r.id !== req.id && Date.now() - (r.ts || 0) < 600000), req]; }, 'Masa komutu: ' + desk + ' ' + sym);
  toast(ok ? 'İstek gönderildi; bot birkaç saniyede piyasa fiyatından kapatır' : 'İstek gönderilemedi, tekrar dene', ok ? '' : patchWhy());
  // kaydırılan satır geri kayar ("Kapanıyor" durumu satırın kendisinde görünür); başka satır açıldıysa ona dokunulmaz
  const w = b.closest('.swr') as HTMLElement; if (w && swOpen === w.dataset.i) swOpen = '';
  document.querySelectorAll<HTMLElement>('.swr.open').forEach(x => { if (x.dataset.i !== swOpen) x.classList.remove('open'); });
  if (ok) renderDeck();
  // liste bu arada yeniden çizilmiş olabilir (eski düğme ekranda değil): durum kayıttan silinir ve masa yeniden çizilir
  if (!ok) { delete DESK_BUSY[desk + ':' + sym]; b.disabled = false; b.textContent = lbl; renderDeck(); }
});
document.getElementById('masaBtn').onclick = () => showMasa(true);
document.addEventListener('click', e => { if ((e.target as HTMLElement).closest?.('.masaGo')) showMasa(true); });
document.getElementById('closeMasa').onclick = () => showMasa(false);
/* ---------- bulut: verilerin GitHub'la eşitlenme durumu (üst çubuktaki bulut simgesi) ----------
   Bot her değişiklikte (en geç 10 sn'de bir) kayıtları buluta yedekler; uygulama birkaç saniyede bir kontrol eder. */
let syncOk = 0, syncBad = false;
function syncMark(ok: boolean) { if (ok) { syncOk = Date.now(); syncBad = false; } else syncBad = true; cloudUI(); }
function cloudUI() {
  const b = document.getElementById('reload'); if (!b) return;
  const wait = !syncOk && !syncBad; // ilk eşitleme bitmeden kırmızıya dönme
  const off = syncBad || (!wait && Date.now() - syncOk > 90000);
  b.classList.toggle('cok', !off); b.classList.toggle('coff', off);
  b.querySelector('use').setAttribute('href', off ? '#i-cloud-off' : '#i-cloud');
  b.setAttribute('aria-label', off ? 'Bulut: bağlantı yok' : 'Bulut: eşitlendi');
}
setInterval(cloudUI, 5000);
function openCloud() {
  const q = document.getElementById('qsh'); q.dataset.n = ''; qHead('i-cloud', 'Kapat');
  const wait = !syncOk && !syncBad, off = syncBad || (!wait && Date.now() - syncOk > 90000), p = (n: number) => String(n).padStart(2, '0');
  const tm = (t: number) => { if (!t) return '—'; const d = new Date(t); return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`; };
  document.getElementById('qTitle').textContent = 'Bulut eşitleme';
  document.getElementById('qText').innerHTML = `<div class="cld ${off ? 'off' : 'ok'}">${ic(off ? 'i-cloud-off' : 'i-cloud')}<b>${off ? 'Bağlantı yok, son veri gösteriliyor' : 'Eşitlendi'}</b></div>
    <div class="kvl"><span>Son eşitleme</span><b>${tm(syncOk)}</b></div>
    <div class="kvl"><span>Botun son kaydı</span><b>${tm(S?.updated || 0)}</b></div>
    <div class="kvl"><span>Otomatik eşitleme</span><b class="up">Her zaman açık · ${token?2:15} sn</b></div>
    ${(S as any)?.perf?.turn?`<div class="kvl"><span>Botun tur süresi</span><b>${nf((S as any).perf.turn,1)} sn</b></div>`:''}
    <p class="cldn">Bot her işlemde ve en geç 10 saniyede bir bütün kayıtları buluta (GitHub) yedekler. Uygulama buluta sürekli bakar, değişiklik olunca hemen yeniler; fiyatlar 2 saniyede bir borsadan canlı gelir. Ayarlar <b>Kaydet</b>'e basınca buluta yazılır.</p>
    <button class="btn" id="syncNow" style="width:100%;margin-bottom:10px">${ic('i-refresh')}Şimdi eşitle</button>`;
  q.hidden = false;
  document.getElementById('syncNow').onclick = async () => { q.hidden = true; await load(); toast(syncBad ? 'Eşitlenemedi, bağlantını kontrol et' : 'Eşitlendi'); };
}
/* ---------- bildirimler: telefona giden ntfy mesajları uygulama içinde de anlık görünür ----------
   Konu adı ayarlarda şifreli durur; gerçek hesabın kilidi açıksa (şifre bu cihazdaysa) çözülür ve
   ntfy'ın canlı akışına (SSE) bağlanılır. Son 24 saat listelenir, yeni gelen mesaj ekranda da belirir. */
type NMsg = {id: string; time: number; title: string; message: string; tags?: string[]};
/* Bildirimler buluttan gelir: bot gönderdiği her bildirimi gerçek hesabın şifreli kaydına yazar (her cihaz aynı listeyi görür).
   Uygulama açıkken ntfy canlı akışından gelenler de anında eklenir. Süre seçimi 1/6/12/24 saat. */
const NOTES: NMsg[] = [];
let nES: EventSource | null = null, nTopic = '', nKnown = false, nHours = +(localStore('masal_nh') || 24), nCat = '';
/** Kural bildirimi mi (botun "rules" türü: yenileyiciler ve Kurallar menüsü; başlıktan tanınır) */
const nRule = (m: {title: string}) => /^(?:(?:Kural yenileyici|Global yenileyici|Spot yenileyici|Kurallar|Rule refresher|Global refresher|Spot refresher|Rules) ·|Hisse yeni girişi (?:açıldı|kapandı)|Simya yeni alımı (?:açıldı|durdu)|Simya bekçisi |Stocks: new entries |Simya: new buys |Simya guard)/.test(String(m.title));
const nSeen = () => +(localStore('masal_nseen') || 0);
const nClr = () => Math.max(+(S?.settings?.notify?.cleared || 0), +(localStore('masal_nclr') || 0)); // temizleme zamanı bulutta (ayarlarda)
const nKey = (m: {title: string; message: string}) => m.title + '|' + m.message;
/** Buluttaki listeyi (bot kaydı) canlı akıştan gelenlerle birleştirir; aynı bildirim iki kez görünmez. */
function nMerge() {
  const cloud = ((S?.strategies?.live as any)?.notifs || []) as {t: number; title: string; message: string; tags?: string[]}[];
  for (const c of cloud) {
    const time = Math.round(c.t / 1000);
    if (NOTES.some(x => nKey(x) === nKey(c) && Math.abs(x.time - time) < 120)) continue;
    NOTES.push({id: 'c' + c.t + c.title, time, title: c.title, message: c.message, tags: c.tags});
  }
  NOTES.sort((a, b) => b.time - a.time); if (NOTES.length > 200) NOTES.length = 200; nBadge();
}
// eski kayıtlarda kalan eski masa adı (MEME / Memecoin) ve $ ekranda görünmez: Simya / USDT
const nClean = (t: string) => String(t || '').replace(/\bMEME\b|\bMemecoin\b|\bmemecoin\b/g, 'Simya').replace(/\(~([\d.,]+) \$\)/g, '(~$1 USDT)');
const nVisible = () => NOTES.filter(m => m.time > nClr() && m.time > Date.now() / 1000 - 86400).map(m => ({...m, title: nClean(m.title), message: nClean(m.message)}));
function nKind(t?: string[]): [string, string] {
  const g = t || [];
  if (g.includes('rotating_light') || g.includes('warning')) return ['i-info', 'r'];
  if (g.includes('shopping_cart')) return ['i-coins', 'b'];
  if (g.includes('moneybag') || g.includes('trophy') || g.includes('white_check_mark')) return ['i-check', 'g'];
  return ['i-bell', 'm'];
}
function nBadge() {
  const b = document.getElementById('bellBtn'), n = document.getElementById('bellN'); if (!b) return;
  // Konu henüz çözülmediyse hatırlanan zil yerinde kalır: nMerge ve erken dokunuş zili gizlemez.
  if (!nKnown) {
    let keep = false; try { keep = localStorage.getItem('masal_bell') === '1' && !!pw && !isGuest(); } catch (e) {}
    if (keep) b.hidden = false;
    const k = keep ? nVisible().filter(m => m.time > nSeen()).length : 0;
    if (n) { n.hidden = !k; n.textContent = k > 9 ? '9+' : String(k); }
    return;
  }
  const on = !!nTopic && !!pw && !isGuest();
  b.hidden = !on; const k = on ? nVisible().filter(m => m.time > nSeen()).length : 0;
  if (n) { n.hidden = !k; n.textContent = k > 9 ? '9+' : String(k); }
  try { if (on) localStorage.setItem('masal_bell', '1'); else localStorage.removeItem('masal_bell'); } catch (e) {}
  if (on) document.documentElement.dataset.bell = '1'; else delete document.documentElement.dataset.bell;
}
let nBusy = false;
async function startNotes() {
  if (!pw) { nKnown = true; nTopic = ''; nBadge(); return; }
  if (nES || nBusy) return;
  nBusy = true; // aynı anda iki çağrı iki canlı bağlantı açmasın
  try {
    // konu adı botun özetindeki ayarlarda zaten var (şifreli): her veri yenilemesinde ayrı istek atılmaz
    const st = (S?.settings?.notify ? S.settings : await setOpen(await tfetch(await ayarRaw()).then(r => r.json()))) as Settings;
    const tp = st?.notify?.topic; if (!st?.notify?.enabled || !tp) { nKnown = true; nTopic = ''; nBadge(); return; }
    nTopic = typeof tp === 'object' ? await unseal(tp as any, pw) : String(tp);
    nKnown = true;
  } catch (e) { return; } finally { nBusy = false; }
  if (nES || !nTopic) return;
  const t0 = Date.now() / 1000;
  nES = new EventSource(`https://ntfy.sh/${encodeURIComponent(nTopic)}/sse?since=24h`);
  nES.onmessage = ev => {
    let m: any; try { m = JSON.parse(ev.data); } catch (e) { return; }
    if (m.event !== 'message' || NOTES.some(x => x.id === m.id || (nKey(x) === nKey({title: m.title || 'Masal', message: m.message || ''}) && Math.abs(x.time - m.time) < 120))) return;
    NOTES.push({id: m.id, time: m.time, title: m.title || 'Masal', message: m.message || '', tags: m.tags});
    NOTES.sort((a, b) => b.time - a.time); if (NOTES.length > 200) NOTES.length = 200;
    if (m.time >= t0 - 5) { toast(`${m.title || 'Masal'} · ${(m.message || '').split('\n')[0]}`); setTimeout(() => load(true), 1500); }
    nBadge(); if (!document.getElementById('qsh').hidden && document.getElementById('qsh').dataset.n) openNotes();
  };
  nBadge();
}
function qHead(i: string, b: string) {document.querySelector('#qIco use').setAttribute('href', '#' + i); const k = document.getElementById('qOk'); k.textContent = b; k.hidden = false;}
function openNotes() {
  const q = document.getElementById('qsh'); q.dataset.n = '1'; qHead('i-bell', 'Kapat');
  document.getElementById('qTitle').textContent = 'Bildirimler';
  const from = Date.now() / 1000 - nHours * 3600, all = nVisible().filter(m => m.time > from), list = nCat ? all.filter(nRule) : all, p = n => String(n).padStart(2, '0');
  const bar = `<div class="nbar"><div class="seg" id="nRange">${[1, 6, 12, 24].map(h => `<button type="button" data-h="${h}" class="${h === nHours ? 'on' : ''}">${h} sa</button>`).join('')}</div>
    <button type="button" class="nclr" id="nClear"${all.length ? '' : ' disabled'}>${ic('i-trash')}Temizle</button></div>
    <div class="seg ncat" id="nCat">${[['', 'i-bell', 'Tümü', all.length], ['r', 'i-rules', 'Kurallar', all.filter(nRule).length]].map(([k, i, n, c]) => `<button type="button" data-c="${k}" class="${k === nCat ? 'on' : ''}">${ic(i as string)}${n}<em>${c}</em></button>`).join('')}</div>`;
  document.getElementById('qText').innerHTML = bar + (list.length ? `<div class="nlist">${list.map(m => {const [i, c] = nKind(m.tags), d = new Date(m.time * 1000);
    return `<div class="nrow${m.time > nSeen() ? ' new' : ''}"><span class="ni ${c}">${ic(i)}</span><div><b>${escH(m.title)}</b><p>${escH(m.message)}</p>${/^Bot (durdu|stopped)/.test(String(m.title)) && S?.updated && Date.now() - S.updated < 120000 ? `<p class="nok">${ic('i-check')}Bot şu an çalışıyor (son tur ${Math.max(1, Math.round((Date.now() - S.updated) / 1000))} sn önce). Bildirim servisi nabzı alamadığı için bu uyarı yanlış düşmüş olabilir.</p>` : ''}</div><time>${p(d.getHours())}:${p(d.getMinutes())}</time></div>`}).join('')}</div>`
    : `<div class="empty">${ic('i-bell')}<div>${nCat ? `Son ${nHours} saatte kural bildirimi yok` : `Son ${nHours} saatte bildirim yok`}</div></div>`);
  q.hidden = false;
  document.querySelectorAll<HTMLElement>('#nRange button').forEach(b => b.onclick = () => {nHours = +b.dataset.h; localStore('masal_nh', String(nHours)); openNotes()});
  document.querySelectorAll<HTMLElement>('#nCat button').forEach(b => b.onclick = () => {nCat = b.dataset.c; openNotes()});
  document.getElementById('nClear').onclick = async () => {const top = Math.ceil(Date.now() / 1000);
    localStore('masal_nclr', String(top)); NOTES.length = 0; openNotes();
    // temizleme bütün cihazlarda geçerli olsun: zaman ayarlara (buluta) yazılır
    await cloudPatch(o => { o.notify = {...(o.notify || {} as any), cleared: top}; }, 'Bildirim geçmişi temizlendi');
    toast('Bildirim geçmişi temizlendi')};
  const v = nVisible(); if (v.length) localStore('masal_nseen', String(v[0].time)); nBadge();
}
document.getElementById('bellBtn').onclick = openNotes;
function openGloss(k: string){const [t,h]=gloss(k);if(!t)return;
  document.getElementById('qsh').dataset.n='';qHead('i-info','Anladım');document.getElementById('qTitle').textContent=t;document.getElementById('qText').innerHTML=h;document.getElementById('qsh').hidden=false}
document.addEventListener('click',e=>{const q=(e.target as HTMLElement).closest<HTMLElement>('.qm');if(q){e.preventDefault();e.stopPropagation();openGloss(q.dataset.q)}});
document.getElementById('qOk').onclick=()=>document.getElementById('qsh').hidden=true;
// alt pencere her açılışta baştan başlar (uzun pencere kendi içinde kayar; önceki pencerenin kaydırma konumu kalmasın)
new MutationObserver(()=>{const q=document.getElementById('qsh');if(!q.hidden)(q.firstElementChild as HTMLElement).scrollTop=0}).observe(document.getElementById('qsh'),{attributes:true,attributeFilter:['hidden']});
document.getElementById('qsh').onclick=e=>{if(e.target===e.currentTarget)(e.currentTarget as HTMLElement).hidden=true};
document.querySelectorAll<HTMLElement>('.adv .acch').forEach(b=>b.onclick=()=>b.parentElement.classList.toggle('open'));

/* ---------- "Bot şimdi ne yapıyor" ---------- */
let nowAll=false;
function nextBar(){const m=15*6e4,t=Math.ceil((Date.now()+1000)/m)*m,d=new Date(t);return String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0')}
let NOWX: any=null;
function renderNow(x: Strategy){NOWX=x;
  const sec=document.getElementById('nowSec'),box=document.getElementById('now');
  if(!x.live){sec.hidden=true;return}
  sec.hidden=false;if(swDrag)return;
  const w=x.watch,c=x.cfg,used=w?w.used:x.positions.reduce((a,p)=>a+p.cost,0);
  let st:[string,string,string,string];
  if(x.halted)st=['red','i-power','Durdu: acil fren devrede',`${String(x.halt_reason||'').replace(/</g,'&lt;')}. Yeni işlem açılmıyor.`];
  else if(x.target_done)st=['','i-flag','Kâr hedefi tuttu',`${tl(parseFloat(x.target_done),0)} hedefine ulaşıldı; bütün coinler satıldı, bot durdu. Devam etmek için Ayarlar'dan hedefi kapat ya da yükselt.`];
  else if(x.paused)st=['amb','i-pause','Beklemede: yeni alım yapmıyor','Ayarlardan durdurdun. Elindeki coinlerin kâr al / zarar durdur koruması sürüyor.'];
  else if(spotEmpty(x))st=['amb','i-wallet','Masada para yok',splitMode()==='simya'?'OKX TR alım-satım hesabında bota ait para yok; hata ya da zarar değil. Yeni yatırdığın para Simya\'ya gider.':splitOn()?'OKX TR alım-satım hesabında bota ait para yok; hata ya da zarar değil. Yeni yatırdığın para otomatik bölüştürmeyle Futures ve Global spota gider. Spot için para ayıracaksan Ayarlar › Kasalar\'da bölüştürmeyi kapatıp yatır, sonra Spot › Eşleştir.':'OKX TR alım-satım hesabında bota ait para yok; hata ya da zarar değil. Para yatırınca Spot › Eşleştir ile bütçe güncellenir.'];
  else if(spotLow(x))st=['amb','i-wallet','Masadaki para yetersiz','Spot 50 TL\'nin altında yeni alım açmaz. Hata ya da zarar değildir. '+spotNext()];
  else if(x.blocked_today)st=['amb','i-stop','Bugünlük durdu','Günlük zarar sınırına ulaşıldı; yarın yeniden alım yapar. Satışlar sürüyor.'];
  else if(w&&!w.room)st=['amb','i-layers','Bütçe sınırı dolu',`Coinlere ayrılan ${tl(w.cap,0)}'nin ${tl(used,0)}'si kullanımda. Bir kademe kârla satılınca yeniden alır.`];
  else if(w&&w.coins>=w.max_coins)st=['amb','i-layers','Coin sayısı dolu',`Aynı anda en fazla ${w.max_coins} coin tutuluyor. Biri satılınca yeni coin alır.`];
  else if(syHold())st=['amb','i-lock','Yeni alım kapalı',`${w?w.items.length+' coini':'Coinleri'} izliyor ama yeni alım yapmıyor; eldeki coinler kurallarıyla satılır.`];
  else st=['','i-target','Fırsat kolluyor',
    c?`${w?w.items.length+' coini':'Coinleri'} izliyor. Bir coin ${c.sma_h||20} saatlik ortalamasının ${pp(c.step)} altına inince ${tlk(+c.lot)} alır, ${pp(c.lot_tp)} kârda satar.`
     :'Coinleri izliyor; strateji şartı oluşunca alım yapar.'];
  let h=`<div class="st ${st[0]}"><span class="si">${ic(st[1])}</span><div><b>${st[2]}</b><p>${st[3]}</p></div></div>`;
  // Spot yenileyici seçili parite türünü kapalı tutuyorsa kısa bilgi (masa silinmez / durmaz: yalnız yeni alım bekler)
  if(syHold()&&!x.halted){const Y: any=(S as any)?.syen,kd=syKind(),ot=kd==='tl'?'usdt':'tl';
    h+=`<p class="kmn bad synote">${ic('i-lock')}<span><b>Yenileyici yeni alımı kapalı tutuyor:</b> ${Y?.ts?`${kd==='tl'?'TL':'USDT'} çiftlerinde ${Y[kd]?.trial?'yeni ayar kâğıt üstünde deneniyor':'son test şartları sağlamadı'}`:'ilk test sürüyor'}; eldeki coinler kurallarıyla satılır. Haftada bir yeniden sınar.${Y?.[ot]?.open?` ${ot==='tl'?'TL':'USDT'} çiftleri şartları sağlıyor: pariteyi Ayarlar'dan değiştirirsen açılır.`:''}</span></p>`}
  if(w&&w.items.length){
    const items=w.items.map(it=>{const cur=livePrice(it.i,it.p);return {...it,cur,gap:(cur/it.t-1)*100}}).sort((a,b)=>(a.f?1:0)-(b.f?1:0)||a.gap-b.gap);
    const show=nowAll?items:items.slice(0,6);
    // alım şartı var ama alım yapılamıyorsa gerçek sebep yazılır (elde olan coine kademe eklemeyi coin sınırı engellemez)
    const why=(it:{h?:number;k?:string})=>x.halted?'acil fren':x.paused?'beklemede':stopAll()||(S as any)?.port?.hold?'alım durduruldu':spotLow(x)||(+x.cash||0)<(it.h?10:50)?'para yetersiz':syHold()?'yenileyici':x.blocked_today&&!spotEmpty(x)?'bugünlük durdu':!w.room?'bütçe dolu':(!it.h&&w.coins>=w.max_coins)?'coin sınırı dolu':GATE_TR[it.k||'']||(it.k?'kapı kapalı':'');
    h+=`<div class="wh">${ic('i-list')}Alıma en yakın coinler<button class="qm" data-q="yakin" aria-label="Açıklama">?</button></div><div class="wgrid swg">`;
    // Global/Futures ile aynı kutu düzeni: ad + durum, şimdi | alım, fark + sebep; dokununca grafik ve elle al
    h+=show.map(it=>{const r=it.gap<=0&&!it.f?why(it):'',bz=BUYING[it.i],ok=it.gap<=0&&!it.f&&!r;
      const tag=bz?'ALINIYOR':it.f?'FİLTRE':it.gap<=0?(r?r.toLocaleUpperCase('tr'):'ŞART TAMAM'):it.h?`${it.h+1}. KDM`:'ADAY';
      const near=it.f?8:it.gap<=0?100:Math.max(4,Math.min(100,100-it.gap*20));
      return `<div class="swr wsw${swOpen==='t:${it.i}'?' open':''}" data-i="t:${it.i}"><button class="swb buy" type="button" data-nb="${it.i}">${ic('i-buy')}Al</button><div class="wr swc ${ok||bz?'wu':it.gap<=0&&!it.f?'wa':'wd'} ${stc(tag)}" data-sb="${it.i}" role="button"><div><b>${sym(it.i)}</b><em>${tag}</em></div><div class="wpx"><span>${px(it.cur)}</span><small>${it.h?`${it.h+1}. alım`:'alım'} ${px(it.t)}</small></div><div class="wfk"><small class="${it.gap<=0?'up':''}">Fark ${it.gap<=0?'−':'+'}%${nf(Math.abs(it.gap),Math.abs(it.gap)<10?1:0)}</small><small>${it.f?'düşüş filtresi':it.gap<=0?'şartta':'düşerse alır'}</small></div><i style="width:${near.toFixed(0)}%"></i></div></div>`}).join('');
    h+='</div>';
    if(items.length>6)h+=`<button class="more" id="nowMore">${nowAll?'Daha az göster':`Tümünü göster (${items.length} coin)`}</button>`;
  }
  if(spotLow(x)||x.halted||x.paused||syHold()){/* alım yapılamıyor: karar zamanı yazısı yanıltır */}
  else h+=c?.instant?`<div class="nf">${ic('i-clock')}Anlık alım açık: fiyat alım seviyesine değdiği an alır (yarım saniyede bir kontrol)</div>`
    :`<div class="nf">${ic('i-clock')}Sonraki karar ${nextBar()}'te (15 dakikalık mum kapanışı) · fiyatlar saniyede bir kontrol edilir</div>`;
  if(setH(box,h)){const mb=document.getElementById('nowMore');if(mb)mb.onclick=()=>{nowAll=!nowAll;renderNow(x)}}
}

function updLine(){
  const p=(n,l=2)=>String(n).padStart(l,'0');
  const lt=Math.max(lastTick,lvTick,+((()=>{try{return localStorage.getItem('masal_live')||0}catch(e){return 0}})())),live=lt?(()=>{const d=new Date(lt);try{localStorage.setItem('masal_live',String(lt))}catch(e){}return `<b class="up">● Canlı ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}</b> · `})():'<b class="up">● Canlı --:--:--</b> · ';
  let bot='Bot henüz çalışmadı';
  if(S?.updated){const sec=Math.max(0,Math.round((Date.now()-S.updated)/1000));
    bot=sec<=180?`Bot çalışıyor · son tur ${sec<60?sec+' sn':Math.round(sec/60)+' dk'} önce`
      :`<b class="dn">Bot sessiz · ${ago(S.updated)}</b>`}
  setH(document.getElementById('updated'),live+bot);
}
function volTxt(inst){const v=LP[inst]?.vol;return v==null?'':v>=1e9?nf(v/1e9,1)+'\u00a0Mr\u00a0TL':v>=1e6?nf(v/1e6,1)+'\u00a0Mn\u00a0TL':nf(v/1e3,0)+'\u00a0B\u00a0TL'}
function livePrice(inst,fallback){return LP[inst]?.last??fallback}
// Elde tutulan coinin değeri: şimdi satılsa alınacak fiyat (alıcıların en iyi teklifi). Az işlem gören TL paritelerinde son işlem fiyatı yanıltır.
function sellPrice(inst,fallback){return LP[inst]?.bid||LP[inst]?.last||fallback}
/** Spot'ta botun son yazdığından bu yana açık pozisyonların fiyat farkı (TL). Bakiye farkı değil: bakiyeden bekleyen bütçe kesintisi (pending_cut) de düşülüdür */
const spotMove=(x: any): number=>(x?.positions||[]).reduce((a: number,p: any)=>a+(+p.qty||0)*(sellPrice(p.inst,p.price)-(+p.price||0)),0)||0;
/** Simya tokeninin açık kâr/zararı: ilk fiyatı gelmemiş token (np) zarar sayılmaz */
const mmPl=(p: any): number=>(+p.val||+p.value||(p.np?+p.cost:0)||0)-(+p.cost||0);
function liveEquity(x){return (+x.cash||0)+(x.positions||[]).reduce((a,p)=>a+p.qty*sellPrice(p.inst,p.price),0)}
/** Spot'ta kâr/zararın ölçüldüğü başlangıç: bütçeden borsada olmayan kısım (aktarıldı / çekildi / hiç gelmedi; bot: cash_gap)
 *  düşülür. Masadan çıkan para zarar sayılmaz. */
const spotGap=(x: any): number=>Math.max(0,+x?.cash_gap||0);
const spotBase=(x: any): number=>Math.max(0,(+x?.start_cash||0)-spotGap(x));
/** Gerçek Spot masasında para yok (coin de yok): bot alım yapamaz; "acil fren" değil "para yok" gösterilir */
/** Otomatik bölüştürme açık mı (yeni yatırma kendiliğinden Futures + Global spota gider) */
const splitMode=(): string=>{const m=(S as any)?.xfer?.split?.mode??((S?.settings as any)?.xfer?.auto_split??'split');return m==='simya'||m==='off'?m:'split'};
const splitOn=(): boolean=>splitMode()==='split';
const spotEmpty=(x: any): boolean=>!!x&&!x.locked&&!!x.armed&&!(x.positions||[]).length&&(+x.cash||0)<1;
/** Para var ama botun en küçük emrine (engine._can_open: 50 TL) yetmiyor: masa işlem açamaz, "çalışıyor" yazılmaz */
/** Yeni yatırılan para nereye gider (bölüştürme açıksa Spot'ta kalmaz) */
const spotNext=(): string=>splitMode()==='simya'?'Yeni yatırdığın para Simya\'ya gider.':splitOn()?'Yeni yatırdığın para otomatik bölüştürmeyle Futures ve Global spota gider.':'Para gelince kendiliğinden başlar.';
/** Masada yeni işleme yetecek para var mı (elde işlem varken sorulmaz): null = var. [ekran sözü, etiket, açıklama].
 *  Bütün ekranlar buradan okur (sekme, Özet kutusu, Ajan masası, dikkat kartı). En küçük tutarlar botunki: Spot 50 TL, Global 5 USDT, vadeli levNeed */
function deskLack(k: 'spot'|'global'|'fut'|'hisse'): [string,string,string]|null{const s: any=S||{},no=(t: string): [string,string,string]=>['para yok','PARA YOK',t],az=(t: string): [string,string,string]=>['para yetersiz','PARA YETERSİZ',t];
  if(k==='spot'){const x=s.strategies?.live;return spotEmpty(x)?no('Masada para yok; hata ya da zarar değil'):spotLow(x)?az("Spot 50 TL'nin altında yeni alım açmaz. Hata ya da zarar değildir."):null}
  if(k==='global'){const G=s.gspotr;if(!G||s.settings?.gspot?.on===false||(G.positions||[]).length)return null;const v=gReal(G);return v<.5?no('Masada para yok; hata ya da zarar değil'):v<5?az('Global 5 USDT\'nin altında yeni alım açmaz. Hata ya da zarar değildir.'):null}
  const F=s.levr;if(!F||!F.on)return null;if(!(+F.funded>0)&&!(F.positions||[]).length)return no('Masada para yok; hata ya da zarar değil');
  const v=levShort(k==='hisse'?'h':'k');return v?az(`En küçük işlem için masada en az ${U(v,0)} olmalı`):null}
/** Futures kural testi yeni kripto girişini kapalı mı tutuyor (Al-kaç açıkken kapı kullanılmaz) */
function futHold(): boolean{const y: any=(S as any)?.kyen;return !akOn('fut')&&(typeof y?.closed==='boolean'?y.closed:y?.open===false||y?.weak===true)}
/** Vadeli masada bugünkü zarar sınırı: gerçek masanın ya da sinyal motorunun kendi sınırı (ikisi ayrı dolabilir, ikisi de yeni girişi keser) */
const levHalt=(): boolean=>!!((S as any)?.levr?.halt||(S as any)?.lev?.halt);
/** Masanın kısa durumu ('' = çalışıyor); sekme ve Özet kutusu aynı sözü yazar. Sıra: tam duruş → bütün masaları durduran fren → günlük sınır → test kapısı → para */
function deskShort(k: 'spot'|'global'|'fut'|'hisse'): string{const s: any=S||{},x=s.strategies?.live,F=s.levr,v=k==='fut'||k==='hisse';
  if(k==='spot'&&x?.halted||k==='global'&&s.gspotr?.halt||v&&F?.dead)return 'durdu';if(k==='spot'&&x?.paused)return 'beklemede';
  if(allWhy())return 'alım durduruldu';if(k==='spot'&&x?.blocked_today&&!spotEmpty(x)||v&&levHalt())return 'bugün durdu';
  if(k==='spot'?syHold():k==='global'&&gyHold())return 'yeni alım kapalı';if(k==='fut'?futHold():k==='hisse'&&hsHold())return 'yeni giriş kapalı';
  return deskLack(k)?.[0]||''}
/** Özet kutusunun durum satırı: masa kapalıysa eldeki sayı da yazar */
const deskPill=(k: 'spot'|'global'|'fut'|'hisse',n: string): [string,string]|null=>{const t=deskShort(k);return t?[t==='beklemede'?'pp':'',/kapalı$/.test(t)?`${t} · ${n}`:t]:null};
/** Yeni girişi durduran test ya da para eksiği, "dikkat" kartının satırı olarak: "Her şey sakin" ile "yeni giriş kapalı" yan yana durmasın */
function deskStop(sc: string): [string,string,string,string,string][]{const k=({sp:'spot',gl:'global',ft:'fut',hs:'hisse'} as Record<string,any>)[sc],o: [string,string,string,string,string][]=[];
  if(sc==='all'){const st: any=(S as any)?.settings||{},F=(S as any)?.levr,L=[['spot','Spot',true],['global','Global',st.gspot?.on!==false],['fut','Futures',!!F?.on],['hisse','Hisse',!!F?.on&&!!hsSet().on]] as any[],sm=typeof mmState==='function'&&/^Para (yetersiz|yok)$/.test(mmState()[0])?mmState()[0]:'',
      m=[...L.filter(([d,,on])=>on&&deskLack(d)).map(([,n])=>`<span>${n}</span>`),...(sm?['<span>Simya</span>']:[])],
      g=L.filter(([d,,on])=>on&&(d==='spot'?syHold():d==='global'?!!(S as any)?.gspotr&&gyHold():d==='fut'?futHold():hsHold())).map(([,n])=>`<span>${n}</span>`);
    if(g.length)o.push(['yk','i-lock','Test kapısı','kapı kapalı',`${g.join(' · ')}<span>: test yeni otomatik girişi kapalı tutuyor</span>`]);
    if(m.length)o.push(['pr','i-wallet','Masadaki para',m.length===L.filter(([d,,on])=>on&&deskLack(d)?.[0]==='para yok').length+(sm==='Para yok'?1:0)?'para yok':'para yetersiz',`${m.join(' · ')}<span>: yeni işleme yetecek para yok</span>`])}
  if(!k)return o;
  if((k==='fut'||k==='hisse')&&(!(S as any)?.levr?.on||(k==='hisse'&&!hsSet().on)))return o;
  if(k==='fut'&&futHold())o.push(['yk','i-lock','Kural testi','kapı kapalı','Futures kuralı testte artıda değil ya da sınanıyor: yeni kripto girişi yok']);
  if(k==='hisse'&&hsHold())o.push(['yk','i-lock','Test kapısı','kapı kapalı',(S as any)?.hsec?'İleriye dönük test artıda değil: yeni otomatik giriş yok':'İlk test henüz bitmedi: yeni otomatik giriş yok']);
  if(k==='global'&&(S as any)?.gspotr&&gyHold()||k==='spot'&&syHold())o.push(['yk','i-lock','Yenileyici','kapı kapalı','Yenileyicinin testi artıda değil: yeni alım yok, eldekiler kurallarıyla satılır']);
  const l=deskLack(k);if(l)o.push(['pr','i-wallet','Masadaki para',l[0],l[2]]);return o}
const spotLow=(x: any): boolean=>!!x&&!x.locked&&!!x.armed&&!(x.positions||[]).length&&(+x.cash||0)<50;

function renderMetrics(x: Strategy){
  const eq=liveEquity(x),base=spotBase(x),gap=spotGap(x),pnl=eq-base,pct=base>0?(eq/base-1)*100:0,today=x.today_pnl+spotMove(x);
  const stx=`başlangıç ${tl(base,0)}`+(gap>=1?` · bütçenin ${tl(gap,0)}'si borsada yok`:'');
  const inCoins=eq-x.cash,live=sel==='live';
  const hero=document.getElementById('hero');hero.className='hero'+(live?'':' virt');
  const tag=`<span class="pill real"><i></i>Gerçek para</span>`;
  const big=nf(eq,2).split(',');
  let h=`<div class="hh"><span class="hn">${ic(live?'i-wallet':ICON[sel])}${live?'Gerçek hesap':x.name}</span>${tag}
    </div>
    <div class="big">${big[0]}<small>,${big[1]} TL</small></div>
    <div class="chg"><span class="${cls(pnl)}"><em>Toplam</em>${sgn(pnl)} TL · ${spc(pct)}</span><span class="${cls(today)}"><em>Bugün</em>${sgn(today)} TL</span></div>
    <div class="hk"><div><span>Boşta nakit</span><b>${tl(x.cash,0)}</b></div><div><span>Coinlerde</span><b>${tl(inCoins,0)}</b></div>
      <div><span>Kazanma</span><b>${x.win_rate==null?'—':'%'+nf(x.win_rate,0)}</b></div></div>`;
  const w=x.watch;
  if(live&&w&&w.cap){const used=x.positions.reduce((a,p)=>a+p.cost,0),r=Math.min(100,used/w.cap*100);
    h+=`<div class="use"><div class="ul">Coinlere ayrılan sınır<button class="qm" data-q="use" aria-label="Açıklama">?</button><b>${tl(used,0)} / ${tl(w.cap,0)}</b></div>
      <div class="ub"><i class="${w.room?'':'full'}" style="width:${r.toFixed(1)}%"></i></div>
      <div class="uh">${x.positions.length>w.max_coins?`${x.positions.length} coin · sınır ${w.max_coins}, yeni coin alınmaz`:`${x.positions.length}/${w.max_coins} coin`} · ${spotCnt(x)} kapanan işlem · ${stx}</div></div>`}
  else h+=`<div class="use">${live?'':`<div class="uh" style="color:var(--text);font-size:12.5px;line-height:1.45">${x.desc}</div>`}<div class="uh">${spotCnt(x)} kapanan işlem · ${stx}</div></div>`;
  h+=assetsExtra(x,eq);
  if(setH(hero,h)){const sb=document.getElementById('syncBtn');if(sb)sb.onclick=()=>syncReal()}
}
/** Gerçek hesap kartının alt kısmı (eski ayrı "Varlık özeti" kartı birleştirildi; aynı rakamlar iki kez gösterilmez):
 *  kasada yedek varsa kasa dahil toplam, OKX TR'deki gerçek toplamla eşleşme ve hedef çubuğu. */
function assetsExtra(x: Strategy, eq: number): string {
  const kasa=+((x as any).kasa||S?.settings?.kasa||0);
  if(sel!=='live'||!kasa)return '';
  const reserve=Math.max(0,kasa-x.start_cash),now=eq+reserve;
  const T=S?.settings?.target as any;
  let h='<div class="hx">';
  if(reserve>=1)h+=`<div class="hres">${ic('i-vault')}<span>Kasada yedek <b>${tl(reserve,0)}</b></span><span>Kasa dahil toplam <b>${tl(now,0)}</b></span></div>`;
  h+=realLine(x,now);
  if(T?.on&&T.amount>0){const total=T.mode==='total',cur=total?now:now-kasa,goal=+T.amount,r=Math.max(0,Math.min(100,cur/goal*100));
    h+=`<div class="atg"><div class="tl">${ic('i-target')}<span>${total?'Hedef (kasa dahil)':'Kâr hedefi'}</span><b>%${nf(r,0)}</b></div>
      <div class="tb"><i style="width:${r.toFixed(1)}%"></i></div><div class="th"><span>${tl(cur,0)}</span><span>${r>=100?'Hedefe ulaşıldı':tl(Math.max(0,goal-cur),0)+' kaldı'}</span><span>${tl(goal,0)}</span></div></div>`}
  return h+'</div>';
}

/** Global fon hesabında hiçbir masaya ayrılmamış USDT: borsa kontrolündeki fon − Global spot'un ayırdığı (yoksa bot özeti) */
/** Global spot masasının etkin bütçesi: ayardaki bütçe − aktarımla masadan çıkan para (bot: funded). Uygulama bütçeyi
 *  buna göre yeniden yazar; ayardaki eski tutara göre yazarsa çıkan para bütçeye geri eklenmiş olur. */
function gsBudget(): number{const f=(S as any)?.gspotr?.funded,g=((orig||S?.settings as any)?.gspot||{}),b=(+g.budget||0)+splitAdd('gs',g);return f!=null&&isFinite(+f)?Math.min(b,Math.max(0,+f)):b}
/** Otomatik bölüştürme (bot: transfer.split_add): masaya eklenmiş, bütçe ayarına henüz katılmamış tutar.
 *  Etkin bütçe = ayardaki bütçe + bu tutar. `st`: o masanın ayarı (yazılmakta olan ayar verilirse onun add_fold'u geçerlidir). */
function splitAdd(d: 'fut'|'gs',st?: any): number{const sp: any=(S as any)?.xfer?.split;if(!sp)return 0;
  st=st||((orig||S?.settings) as any)?.[d==='fut'?'lev':'gspot']||{};return Math.max(0,Math.round(((+sp[d+'_total']||0)-Math.max(0,+st.add_fold||0))*100)/100)}
/** Uygulama bir masanın bütçesini etkin bütçeden yeniden yazdığında o ana kadar eklenen toplamı yanına yazar; bot yalnız
 *  sonradan eklenenleri üstüne koyar (aynı para iki kez sayılmaz). */
function splitFold(st: any,d: 'fut'|'gs'){const t=+((S as any)?.xfer?.split?.[d+'_total'])||0;if(t>0)st.add_fold=t}
/** Futures masasının etkin bütçesi: ayardaki bütçe + otomatik bölüştürmeyle eklenen */
function futBudget(l?: any): number{l=l||((orig||S?.settings) as any)?.lev||{};return Math.max(0,Math.round(((+l.real_budget||0)+splitAdd('fut',l)-(+(S as any)?.xfer?.fcut||0))*100)/100)} // fcut: aktarımın İşlem hesabından aldığı (bot bütçeden düşer)
/** Bütçe ayarı masadaki paradan büyük kalmışsa (para masadan çıkmış) Eşleştir'in yazacağı tutar: masanın gerçek
 *  başlangıcı (bot: start). Bot düşürmeyi önce masadan çıkmış paradan karşılar; masadaki paraya dokunmaz. Bayat değilse null. */
function gsStale(): number|null{const G: any=(S as any)?.gspotr;if(!G||G.start==null)return null;
  const st=Math.max(0,Math.round((+G.start||0)*100)/100);return gsBudget()-st>0.5?st:null}
function gFree(): number{const G: any=(S as any)?.gspotr,r: any=G?.recon;
  if(r?.free!=null&&Date.now()-(r.ts||0)<300000)return Math.max(0,+r.free);
  return Math.max(0,+((S as any)?.xfer?.g_fund)||0)}
/** Eşleştir düğmesi üç hâlde, renkle ayrılır: mavi Eşleştir · turuncu Gönderildi (bekliyor) · yeşil Eşleştirildi */
function syncBtnH(desk: string,st: ''|'sent'|'ok',id=''): string{
  return `<button class="btn xsync${st?' '+st:''}" type="button"${desk?` data-dsync="${desk}"`:''}${id?` id="${id}"`:''}${st==='sent'?' disabled':''} aria-label="Borsayla eşleştir">${st==='sent'?'<i class="spn"></i>Gönderildi':st==='ok'?ic('i-check')+'Eşleştirildi':ic('i-refresh')+'Eşleştir'}</button>`}
/** Botun masayı borsayla en son karşılaştırdığı an */
function syncDone(desk: string): number{const o: any=(S as any)?.[desk];return desk==='gspotr'?+(o?.recon?.ts||0):+(o?.sync||0)}
/** Global spot / Futures için "OKX'te gerçek" satırı ve Eşleştir düğmesi (Spot'taki satırın aynısı) */
function deskReal(desk: 'gspotr'|'levr'): string{
  const bt=DESK_BUSY['sync:'+desk]||0,sy=bt&&Date.now()-bt<60000;
  let lbl='',val='',small='',ok=true,warn='',info='';
  if(desk==='levr'){const R: any=(S as any)?.levr;if(!R)return '';const age=R.sync?(Date.now()-R.sync)/1000:1e9;
    lbl='Futures hesabında gerçek';val=U(+R.equity||0,2);small=R.sync?`son eşitleme ${ago(R.sync)}`:'eşitleme bekleniyor';ok=age<120&&!R.err;
    if(!ok)warn=R.err?`Borsa uyarısı: ${escH(String(R.err)).slice(0,90)}`:'Bot bir süredir borsayla eşitlenmedi; Eşleştir\'e bas.'}
  else{const G: any=(S as any)?.gspotr;if(!G)return '';const r: any=G.recon||{},it: any[]=r.items||[],bad=it.filter((x: any)=>x.ex<x.bot*.98);
    lbl='OKX Global\'de gerçek';val=r.ts?`${it.length-bad.length}/${it.length} coin borsada`:'kontrol bekleniyor';
    small=r.usdt!=null?`işlem ${nf(+r.usdt,2)} · fon ${nf(+r.fund,2)} USDT · ${ago(r.ts)}`:'';ok=!bad.length&&!r.err;
    if(bad.length)warn=`Borsada kayıttakinden az: ${bad.map((x: any)=>escH(x.sym)).join(', ')}. Eşleştir'e basınca kayıt borsadakine iner.`;else if(r.err)warn='Kontrol yapılamadı: '+escH(r.err);
    const fr=gFree();if(fr>=1)info=`Fon hesabında masaya ayrılmamış ${U(fr,2)} var; Eşleştir'e basınca bütçeye eklenir.`}
  return `<div class="areal${ok?'':' bad'}">${ic('i-bank')}<div><span>${lbl}</span><b>${val}</b>${small?`<small>${small}</small>`:''}</div>
    <em>${ok?ic('i-check')+'Eşleşik':'Tutmuyor'}</em>${syncBtnH(desk,sy?(syncDone(desk)>bt?'ok':'sent'):'')}</div>${warn?`<div class="xw dn">${warn}</div>`:''}${info?`<div class="xw">${info}</div>`:''}`;
}
document.addEventListener('click',async e=>{const b=(e.target as HTMLElement).closest?.('[data-dsync]') as HTMLButtonElement;if(!b)return;
  if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}const desk=b.dataset.dsync;DESK_BUSY['sync:'+desk]=Date.now();b.disabled=true;fastWatch();
  const req={id:'s'+Date.now().toString(36),ts:Date.now(),desk,act:'sync',sym:''};
  // Global spot: fon hesabında hiçbir masaya ayrılmamış USDT (ör. yeni gelen aktarım) bütçeye eklenir; masa onu da kullanır
  const free=desk==='gspotr'?Math.floor(gFree()*100)/100:0,cur=gsBudget(),stale=desk==='gspotr'&&free<1?gsStale():null,nb=stale!=null?stale:Math.round((cur+free)*100)/100;
  const ok=await cloudPatch(o=>{(o as any).desk_cmd=[...((o as any).desk_cmd||[]).filter((x: any)=>Date.now()-(x.ts||0)<600000),req];
    if(free>=1||stale!=null){(o as any).gspot={...((o as any).gspot||{}),budget:nb};splitFold((o as any).gspot,'gs')}},'Borsayla eşleştir: '+desk+(free>=1||stale!=null?` · bütçe ${nb}`:''));
  toast(ok?(free>=1?`Eşleştirildi: boştaki ${U(free,2)} masaya eklendi, bütçe ${U(nb,2)}. Bot birkaç saniyede uygular`:stale!=null?`Eşleştirildi: bütçe ayarı masadaki paraya indirildi (${U(nb,2)}). Kâr/zarar değişmez`:'Eşleştirme isteği gönderildi; bot birkaç saniyede borsayla karşılaştırır'):'İstek gönderilemedi, tekrar dene',ok?'':patchWhy());if(!ok){delete DESK_BUSY['sync:'+desk];b.disabled=false}});
/** Borsadaki gerçek toplam: uygulamadaki kayıtla tutmuyorsa açıkça gösterilir (bot fazlasını kullanmaz). */
function realLine(x: any, now: number): string {
  const o: any = S?.okx||{},real=+(o.total_tl||x.real_total||0);if(!real)return '';
  const gap=now-real,f=+(o.fund_tl||0),bad=Math.abs(gap)>Math.max(50,real*.01);
  const more=bad&&gap<0; // borsada fazla para: hata değil, bota verilmemiş
  const warn=more?`<div class="xw">Borsada bota verilmemiş ${tl(-gap,0)} var; bot ona dokunmaz.</div>`:bad?`<div class="xw dn">Uygulamadaki hesap borsadan ${tl(Math.abs(gap),0)} fazla. Kasa/bütçe borsadakinden yüksek girilmiş olabilir; bot olmayan parayı kullanmaz.</div>`:'';
  return `<div class="areal${bad&&!more?' bad':''}">${ic('i-bank')}<div><span>OKX TR'de gerçek</span><b>${tl(real,0)}</b>${f>=1?`<small>fon hesabında ${tl(f,0)}</small>`:''}</div>
    <em>${more?'Boşta para':bad?'Tutmuyor':ic('i-check')+'Eşleşik'}</em>${syncBtnH('',SYNC_AT&&Date.now()-SYNC_AT<60000?(S.updated>SYNC_AT+5000?'ok':'sent'):'','syncBtn')}</div>${warn}`;
}
/** "Borsayla eşleştir": bütçe ve kasa borsadaki gerçek paraya göre ayarlanır.
 *  Bütçe öyle seçilir ki bottaki nakit = alım-satım hesabındaki gerçek boş para olur (kâr/zarar geçmişi bozulmaz);
 *  kasa = bütçe + fon hesabındaki nakit (yedek). */
let SYNC_AT=0,SYNCALL_AT=0;
/** Özet: "Tümünü eşleştir" — her masayı borsayla / cüzdanla hemen okutur. Bütçe ve kasa yazılmaz;
 *  onları değiştirmek için masanın kendi Eşleştir düğmesi kullanılır. Renk: mavi hazır · turuncu gönderildi · yeşil tamam */
function syncAllH(): string{
  const st=SYNCALL_AT&&Date.now()-SYNCALL_AT<90000?(['gspotr','levr','memer'].every(d=>!(S as any)?.[d]||syncDone(d)>SYNCALL_AT)&&S.updated>SYNCALL_AT+5000?'ok':'sent'):'';
  return `<button type="button" id="syncAll" class="sall${st?' '+st:''}"${st==='sent'?' disabled':''}>${st==='sent'?'<i class="spn"></i>Gönderildi':st==='ok'?ic('i-check')+'Eşleştirildi':ic('i-refresh')+'Tümünü eşleştir'}</button>`}
async function syncAll(){
  if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
  const x: any=S?.strategies?.live;
  // 1.182.0: her masa borsayı / cüzdanı hemen okur; elle yapılan alım, satım ve futures pozisyonu beklemeden katılır
  // 1.182.1: bütçe / kasa bu düğmeyle yazılmaz (beklenmedik üzerine yazma olmasın)
  const now=Date.now(),desks=['gspotr','levr','memer'].filter(d=>(S as any)?.[d]),all=[...desks,...(x?['spot']:[])],reqs=all.map((d,i)=>({id:'s'+(now+i).toString(36),ts:now,desk:d,act:'sync',sym:''}));
  SYNCALL_AT=now;for(const d of desks)DESK_BUSY['sync:'+d]=now;renderOverview();fastWatch();
  const ok=await cloudPatch(c=>{(c as any).desk_cmd=[...((c as any).desk_cmd||[]).filter((r: any)=>Date.now()-(r.ts||0)<600000),...reqs]},'Tümünü eşleştir');
  if(ok){toast('Eşleştirme gönderildi: borsalar ve Simya cüzdanı hemen okunuyor. Bütçe ve kasa değişmez.')}
  else{SYNCALL_AT=0;for(const d of desks)delete DESK_BUSY['sync:'+d];toast('Eşleştirilemedi, tekrar dene',patchWhy())}
  renderOverview()}
async function syncReal(){
  const x: any=S?.strategies?.live,o: any=S?.okx;
  if(!x||!o||o.try==null){toast('Borsa bilgisi henüz gelmedi, biraz sonra dene');return}
  if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
  if((x.recent||[]).some((t: any)=>t.ts>(o.ts||0)-5000)){toast('Az önce işlem oldu; borsa bilgisi yenilensin, 1 dk sonra dene');return}
  const free=o.cash_tl!=null?+o.cash_tl:(+o.try||0)+(+o.usdt_tl||0),base=+(x.base??x.start_cash)||0,b=Math.max(0,Math.round(base+free-(+x.cash||0)-(+x.cash_gap||0))),k=Math.round(b+(+o.fund_tl||0));
  const btn=document.getElementById('syncBtn') as HTMLButtonElement;if(btn)btn.disabled=true;
  const ok=await cloudPatch(o=>{o.budget=b;o.kasa=k;(o as any).desk_cmd=[...((o as any).desk_cmd||[]).filter((r: any)=>Date.now()-(r.ts||0)<600000),{id:'s'+Date.now().toString(36),ts:Date.now(),desk:'spot',act:'sync',sym:''}]},'Borsayla eşleştir: bütçe '+b+' · kasa '+k);if(ok){SYNC_AT=Date.now();render()}
  toast(ok?`Eşleştirildi: botta ${tl(b,0)}, kasa ${tl(k,0)}. Bot birkaç saniyede uygular.`:'Eşleştirilemedi, tekrar dene',ok?'':patchWhy());
  if(btn)btn.disabled=false;
}
/* ---------- Para aktarımı: TR ↔ Global ↔ KASA (USDT, Arbitrum One). İstek bulut ayar dosyasına yazılır, bot gönderir. ---------- */
/* Uçlar: her kasanın simgesi, rengi ve kısa adı (kartlarda ve pencerede aynı standart) */
const XEND: Record<string, [string, string, string]> = {tr:['OKX TR','i-bank','e1'], g:['OKX Global','i-globe','e2'], k:['KASA','i-vault','e3'], f:['Futures','i-layers','e6'], gs:['Global spot','i-globe','e7'], m:['Simya','i-bolt','e8']};
const XDIR: Record<string, [string, string, string]> = {f2g:['f','g','İşlem → Fon'], g2f:['g','f','Fon → İşlem'], gs2f:['gs','f','Global spot payından'], gs2g:['gs','g','Global spot\'tan geri'], tr2g:['tr','g','Uygulamadan'], g2tr:['g','tr','TL olur'], tr2k:['tr','k','Uygulamadan'], g2k:['g','k','Soğuk cüzdan'], k2g:['k','g','Trust Wallet'], k2tr:['k','tr','Trust Wallet'], g2m:['g','m','Solana · SOL'], m2g:['m','g','SOL → USDT']};
const xName=(d: string)=>`${XEND[XDIR[d][0]][0]} → ${XEND[XDIR[d][1]][0]}`;
/** Aktarım aşamaları: İstek → Gönderim → Onay → Ulaştı. Her aktarımın zaman damgalı adımları bot tarafından tutulur. */
const XJ_STEPS=['İstek','Gönderim','Onay','Ulaştı'];
function xjName(j: any): string {return XDIR[j.dir]?xName(j.dir):escH(j.dir)}
function xjIdx(j: any): number {const m=String(j.msg||'');return j.stage==='done'?3:j.stage==='arriving'||(j.stage==='sent'&&/onay|gönderildi|zincir/i.test(m))?2:j.stage==='sent'?1:0}
function xjBar(j: any): string {const k=xjIdx(j),bad=j.stage==='failed';
  return `<span class="xpg${bad?' bad':''}">${XJ_STEPS.map((_n,i)=>`<i class="${i<k||j.stage==='done'?'ok':i===k?(bad?'no':'on'):''}"></i>`).join('')}</span>`}
/** Bugünse saat, değilse gün ve saat */
function xjTime(t: number): string {const d=new Date(t),n=new Date();return d.toDateString()===n.toDateString()?masaClock(t):d.toLocaleDateString(LANG==='en'?'en-GB':'tr-TR',{day:'numeric',month:'short'})+' '+masaClock(t)}
function xjSheet(j: any): string {const k=xjIdx(j),bad=j.stage==='failed',sol=/m/.test(String(j.dir).slice(0,3))||j.sol;
  const link=j.txId?`<a class="xtx" href="${sol?'https://solscan.io/tx/':'https://arbiscan.io/tx/'}${encodeURIComponent(j.txId)}" data-ext="1">${ic('i-link')}Zincirde gör · ${escH(String(j.txId).slice(0,10))}…</a>`:'';
  const cap=(x: string)=>x?x.charAt(0).toLocaleUpperCase('tr-TR')+x.slice(1):x;
  const steps=((j.steps||[]) as [number,string,string][]).slice().reverse().map(([t,sg,m],i)=>`<div class="xst${i===0?' cur':''}${sg==='failed'?' bad':sg==='done'?' ok':''}"><time>${xjTime(t)}</time><i></i><div><b>${escH(cap(m)||(XST[sg]||[sg])[0])}</b>${sg!=='req'?`<small>${escH((XST[sg]||[sg])[0])}</small>`:''}</div></div>`).join('');
  return `<div class="xsh"><div class="xsum"><b>${nf(+j.amt||0,2)} USDT</b><span>${xjTime(j.ts)}${j.chain?' · '+escH(j.chain):''}${j.fee?` · ücret ${nf(+j.fee,2)}`:''}${j.got?` · ulaşan ${nf(+j.got,2)}`:''}${j.src==='split'?'<span> · otomatik bölüştürme</span>':''}</span></div>
    <div class="xbig${bad?' bad':''}">${XJ_STEPS.map((n,i)=>`<div class="${i<k||j.stage==='done'?'ok':i===k?(bad?'no':'on'):''}"><i>${i<k||j.stage==='done'?ic('i-check'):i===k&&bad?ic('i-stop'):i+1}</i><span>${n}</span></div>`).join('')}</div>
    ${link}<div class="xsteps">${steps||'<p class="hint">Adım kaydı yok (eski aktarım)</p>'}</div>
    <p class="hint">Borsalar arası aktarımda "Ulaştı", karşı borsanın yatırma kaydında para görülünce; KASA'ya aktarımda Arbitrum zincirinde onaylanınca işaretlenir.</p></div>`}
function openXJob(id: string){const X: any=(S as any)?.xfer,j=(X?.jobs||[]).find((x: any)=>x.id===id);if(!j)return;
  const q=document.getElementById('qsh');q.dataset.n='';q.dataset.xjob=id;qHead('i-refresh','Kapat');
  document.getElementById('qTitle').textContent=xjName(j).replace(/<[^>]+>/g,'');document.getElementById('qText').innerHTML=xjSheet(j);q.hidden=false}
document.addEventListener('click',e=>{const t=e.target as HTMLElement;if(t.closest('.xc'))return;const r=t.closest?.('[data-xj]') as HTMLElement;if(r)openXJob(r.dataset.xj)});
const XST: Record<string, [string, string, string]> = {new:['Sırada','i-clock','w'],sent:['Yolda','i-out','w'],arriving:['Ulaşıyor','i-in','w'],done:['Tamam','i-check','ok'],failed:['Olmadı','i-stop','bad']};
function xEnd(k: string){const e=XEND[k];return `<span class="xe ${e[2]}">${ic(e[1])}</span>`}
/* ---------- 1.178.0 Kasalar: dört ana kasa, tek aktarım hattı ----------
   OKX TR · OKX Global · Simya · KASA. Kaynak kasaya dokun, hedefi seç, %25 / %50 / Hepsi'ye bir kez dokun: istek gider,
   bot tutarı gönderim anında CANLI boş bakiyeden hesaplar ve Fon/İşlem/SOL dönüşümlerini kendisi yapar. Açık pozisyon
   teminatı, Spot botunun ve Global spot'un coinleri satılmaz. Global "Hepsi": Global spot'un boş nakdi de (bütçesi o
   kadar düşer). KASA'nın anahtarı sistemde yok: KASA'dan gönderim Trust Wallet'ta kullanıcı onayıyla. */
const KVS=['tr','g','m','k'];
const KVN: Record<string,string>={tr:'OKX TR',g:'OKX Global',m:'Simya',k:'KASA'};
const KVI: Record<string,string>={tr:'i-bank',g:'i-globe',m:'i-bolt',k:'i-vault'};
let KV_FROM='g',KV_TO='m',KV_BUSY='',KV_DESK=false;
const XOPEN=new Set<string>();
type KVD={tot:number|null,free:number|null,sub:string};
/** Global spot'un boş nakdi (gerçek masa): Global "Hepsi"de bütçesi o kadar düşürülüp Simya/TR/KASA'ya gider */
function gsIdle(): number{const st: any=(orig||S?.settings) as any,G: any=(S as any)?.gspotr,g=st?.gspot||{};
  if(!G||g.on===false)return 0;
  if(!akOn('global')&&g.real===false&&g.yen!==false)return 0; // yenileyici kapattıysa boş nakit masanın; Al-kaç açıkken kapı yeni alımı kesmez
  return Math.floor(Math.max(0,+G.cash||0)*100)/100}
function spotIdleUsd(): number{const r=+((S as any)?.xfer?.usdtry||USDTTRY||0),c=+((S?.strategies?.live as any)?.cash)||0;return r>0?Math.floor(c/r*100)/100:0}
function kvHold(f: string): string{
  const X: any=(S as any)?.xfer||{},L: any=S?.strategies?.live,G: any=(S as any)?.gspotr,R: any=(S as any)?.levr,D: any=(S as any)?.denr;
  if(f==='tr'){const cash=+L?.cash||0,coins=(L?.positions||[]).length;return cash>1||coins?`Spot botunda ${tl(cash,0)} nakit${coins?` ve ${coins} coin`:''} var; boşta görünen, bot nakdi düşülmüş tutardır.`:''}
  if(f==='g'){const bits=[];if(+X.g_res>0.5)bits.push(`Global spot'a ayrılmış ${U(+X.g_res,2)}`);if(+G?.cash>0.5)bits.push(`Global spot boş nakdi ${U(+G.cash,2)}`);if((R?.positions||[]).length)bits.push(`Futures/Hisse açık pozisyon ${(R.positions||[]).length}`);if(+D?.equity>0.5)bits.push(`Atılım ${U(+D.equity,2)}`);if(+X.g_tfree<0.5&&+R?.equity>1)bits.push('İşlem hesabındaki boş USDT Futures masasında');return bits.length?bits.join(' · ')+'. Açık pozisyon teminatına dokunulmaz.':''}
  if(f==='m')return 'Yalnız boş SOL gider; eldeki tokenler satılmaz.';
  if(f==='k'){const u=X.kasa?.usdt;return u!=null?`Gönderilebilir USDT ${U(+u,2)}; ETH yalnız ağ ücretidir, tutara katılmaz.`:''}
  return ''}
/** Dört kasanın değeri ve şu an gönderilebilir boş parası (USDT) */
function kvData(): Record<string,KVD>{
  const X: any=(S as any)?.xfer||{},r=+(X.usdtry||USDTTRY||0),o: any=S?.okx||{};
  const M: any=typeof mmR==='function'&&!(typeof mmLocked==='function'&&mmLocked())?mmR():null;
  const trT=X.tr_total!=null?+X.tr_total:(o.total_tl&&r?o.total_tl/r:null),trF=X.free_tl!=null&&r?Math.max(0,+X.free_tl/r):null;
  const gF=X.g_fund!=null?Math.max(0,+X.g_fund)+Math.max(0,+X.g_tfree||0):null;
  const mF=M?Math.max(0,(+M.sol||0)-0.02)*(+M.solpx||0):null;
  return {tr:{tot:trT,free:trF,sub:'boşta'},g:{tot:X.g_val!=null?+X.g_val:null,free:gF,sub:'boşta'},
    m:{tot:M?mmVal():null,free:mF,sub:'boş SOL'},k:{tot:X.kasa?.usd!=null?+X.kasa.usd:null,free:X.kasa?.usdt!=null?+X.kasa.usdt:null,sub:'USDT'}};
}
/** Kasa kartları (2'li ızgara) + ince pastel dağılım çubuğu. sel: seçili kaynak (Kasalar) ya da boş (Özet: dokununca Kasalar açılır) */
function kvCards(sel: string, hide=false): string{
  const D=kvData(),r=+((S as any)?.xfer?.usdtry||USDTTRY||0),sum=KVS.reduce((a,k)=>a+Math.max(0,D[k].tot||0),0);
  const hv=(v: number)=>hide?'••••':U(v,2);
  return `<div class="kvg">${KVS.map(k=>{const d=D[k],pc=sum>0&&d.tot!=null?Math.max(0,d.tot)/sum*100:0;
    return `<button type="button" class="kvc c-${k}${sel===k?' on':''}" ${sel?'data-kvf':'data-goto'}="${sel?k:'kasa'}">
      <span class="kvi">${ic(KVI[k])}</span><span class="kvn">${KVN[k]}</span>
      <b class="kvv">${d.tot==null?'—':hide?'••••':nf(d.tot,2)}<em>${d.tot==null||hide?'':'USDT'}</em></b>
      <small class="kvs">${d.tot!=null&&r&&!hide?tl(d.tot*r,0):'&nbsp;'}</small>
      <span class="kvb"><i style="width:${pc.toFixed(1)}%"></i></span>
      <small class="kvf">${sel&&d.free!=null&&k!=='k'?`${d.sub} <b>${hv(d.free)}</b>`:sel&&k==='k'?`soğuk cüzdan · %${nf(pc,0)}`:`%${nf(pc,0)} pay`}</small></button>`}).join('')}</div>`;
}
/** Bu yön bot ile mi gider? [tür, not]. tür: bot · tw (Trust Wallet, kullanıcı onaylar) · off (kapalı, neden yazılır) */
function kvRoute(f: string,t: string): [string,string]{
  const st: any=(orig||S?.settings) as any,wd=!!st?.xfer?.wd_on,mw=!!(st?.meme||{}).wallet;
  if((f==='m'||t==='m')&&!mw)return ['off','Simya cüzdanı bağlı değil (Simya sekmesi).'];
  if(t==='k'&&f!=='k'&&!wd)return ['off','Çekim izni kapalı: Ayarlar › Aktarım ve KASA › Çekim izni.'];
  if(f==='k')return ['tw',t==='m'?'KASA\'nın anahtarı sistemde yok: Trust Wallet\'ta OKX Global\'e gönderirsin, gelince bot Simya\'ya geçirir.':'KASA\'nın anahtarı sistemde yok: gönderimi Trust Wallet\'ta sen onaylarsın; tutar ve adres hazır gelir.'];
  const n: Record<string,string>={
    'tr>g':'OKX TR\'deki boş TL/USDT gider; Spot botunun parası ve coinleri kalır.',
    'tr>m':'OKX TR → OKX Global → SOL olarak Simya. Spot botunun parasına dokunulmaz.',
    'tr>k':'OKX TR zincire çekim yapamıyor: para OKX Global üzerinden KASA\'ya gider (ağ ücreti Global\'den).',
    'g>tr':'Fon ve İşlem hesabındaki boş USDT; varınca TL\'ye çevrilip Nakit\'e konur.',
    'g>m':'Fon ve İşlem hesabındaki boş USDT SOL\'a çevrilip gider. Açık pozisyon teminatı kalır.',
    'g>k':'Fon ve İşlem hesabındaki boş USDT, Arbitrum ağıyla KASA\'ya.',
    'm>g':'Simya\'daki boş SOL satılıp USDT olur; tokenlere dokunulmaz.',
    'm>tr':'Simya\'daki boş SOL → OKX Global → TL olarak OKX TR.',
    'm>k':'Simya\'daki boş SOL → OKX Global → USDT olarak KASA.'};
  return ['bot',n[f+'>'+t]||''];
}
/** Bir dokunuşun tahmini tutarı (bot gönderirken canlı bakiyeden yeniden hesaplar) */
function kvEst(f: string,t: string,pct: number): number|null{
  const X: any=(S as any)?.xfer||{},d=kvData()[f];if(d.free==null)return null;
  let v=d.free+(f==='g'&&(pct===100||KV_DESK)?gsIdle():0)+(f==='tr'&&KV_DESK?spotIdleUsd():0);v=v*pct/100;
  if(t==='k'&&f!=='k')v-=0.2; // zincir ücreti payı (bot gerçeğini düşer)
  if(f!=='k')v=Math.min(v,Math.max(0,(+X.daily_max||10000)-(+X.day_sum||0)));
  return Math.max(0,Math.floor(v*100)/100);
}
/** %25 / %50 / Hepsi: tek dokunuş, istek buluta yazılır */
async function kvSend(pct: number){
  const f=KV_FROM,t=KV_TO,[kind,why]=kvRoute(f,t),est=kvEst(f,t,pct);
  if(kind==='off'){toast(why);return}
  if(est==null||est<1){toast(`${KVN[f]}'de boşta gönderilecek para yok`);return}
  if(kind==='tw'){
    if(t==='m'){if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
      const id='kv'+Date.now().toString(36);
      const ok=await cloudPatch(o=>{const L: any[]=(o as any).xfer_req||[];if(!L.some(r=>r.id===id))(o as any).xfer_req=[...L.filter(r=>Date.now()-(r.ts||0)<3600000),{id,ts:Date.now(),dir:'g2m',amt:est,src:'bos',wait:true,via:'k'}]},`KASA → Simya: ${est} USDT`);
      if(!ok){toast('İstek gönderilemedi, tekrar dene',patchWhy());return}}
    openKasaSend(t==='tr'?'k2tr':'k2g',est);return}
  const main=f==='tr'?'tr2g':f==='m'?'m2g':t==='m'?'g2m':t==='tr'?'g2tr':'g2k';
  if(xPending(main))return;
  if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
  const id='kv'+Date.now().toString(36),ts=Date.now(),amt=Math.max(1,est),reqs: any[]=[],useDesk=KV_DESK&&(f==='tr'||f==='g'),rel=f==='g'&&gsIdle()>=1&&pct===100&&!useDesk;
  const b={ts,amt,src:useDesk?'bot':'bos',pct};
  if(f==='tr'){if(t==='g')reqs.push({...b,id,dir:'tr2g'});
    else if(t==='m'){reqs.push({...b,id:id+'t',dir:'tr2g',next:id});reqs.push({id,ts,dir:'g2m',amt,src:'bos',wait:true,via:'tr'})}
    else reqs.push({...b,id,dir:'tr2g',then:'k'})}
  else if(f==='g')reqs.push({...b,id,dir:main,...(rel?(t==='m'?{wait:true,via:'masa'}:{rel:1}):{})});
  else reqs.push({...b,id,dir:'m2g',...(t!=='g'?{then:t}:{})});
  KV_BUSY=String(pct);renderXfer();
  const idle=rel?gsIdle():0;
  const ok=await cloudPatch(o=>{
    if(idle>=1&&!useDesk){const g: any=(o as any).gspot=(o as any).gspot||{};g.budget=Math.max(0,Math.round((gsBudget()-idle)*100)/100);splitFold(g,'gs')} // Hepsi ve masa parası kapalı: bütçe burada düşer. Masa parası açıkken bot wd_off ile düşürür
    const L: any[]=(o as any).xfer_req||[];if(!L.some(r=>r.id===id))(o as any).xfer_req=[...L.filter(r=>Date.now()-(r.ts||0)<3600000),...reqs]},
    `${KVN[f]} → ${KVN[t]}: ${pct===100?'hepsi':'%'+pct}`);
  KV_BUSY='';
  if(ok){fastWatch();toast(`${KVN[f]} → ${KVN[t]}: ${pct===100?'hepsi':'%'+pct} (≈ ${U(est,2)}) isteği gönderildi. Bot tutarı canlı bakiyeden hesaplar; Aktarımlar'dan izle`);XOPEN.add('aj')}
  else toast('İstek gönderilemedi, tekrar dene',patchWhy());
  renderXfer();
}
/** Tutar gir: eski ayrıntılı pencereler (elle tutar, "Hepsi tokenler dahil", Trust Wallet sayfası) */
function kvCustom(){const f=KV_FROM,t=KV_TO;
  if(f==='k'){openKasaSend(t==='tr'?'k2tr':'k2g');return}
  if(f==='m'||t==='m'){openXfer(f==='m'?'m2g':'g2m');return}
  if(f==='tr'&&t==='k'){toast('OKX TR → KASA tutarla: önce OKX TR → OKX Global, sonra OKX Global → KASA');return}
  openXfer(f+'2'+t)}
/** innerHTML sadece içerik değiştiyse yazılır (2 sn'lik yenilemede düğmeler sıfırlanmasın, dokunuş kaybolmasın) */
function setH(el: HTMLElement, h: string): boolean {if((el as any)._h===h)return false;el.innerHTML=h;(el as any)._h=h;return true}
/** Düz yazı ve sınıf için aynısı: değişmediyse dokunulmaz */
function setT(el: HTMLElement, t: string, c?: string){if((el as any)._t!==t){el.textContent=t;(el as any)._t=t}if(c!=null&&el.className!==c)el.className=c}
function renderXfer(){
  {const q=document.getElementById('qsh'),id=q?.dataset.xjob,X0: any=(S as any)?.xfer,j=id&&!q.hidden?(X0?.jobs||[]).find((x: any)=>x.id===id):null;
   if(j&&document.getElementById('qTitle').textContent===xjName(j).replace(/<[^>]+>/g,''))setH(document.getElementById('qText'),xjSheet(j))}
  const box=document.getElementById('xfer');if(!box)return;
  const X: any=(S as any)?.xfer;
  if(sel!=='live'||!S?.strategies?.live||S.strategies.live.locked){box.hidden=true;return}
  box.hidden=false;
  const D=kvData(),r=+(X?.usdtry||USDTTRY||0);
  if(KV_TO===KV_FROM)KV_TO=KVS.find(k=>k!==KV_FROM);
  const tot=KVS.every(k=>D[k].tot!=null)?KVS.reduce((a,k)=>a+(D[k].tot||0),0):null;
  const [kind,why]=kvRoute(KV_FROM,KV_TO);
  const jobs=(X?.jobs||[]).slice(0,6).map((j: any)=>{const st=XST[j.stage]||[j.stage,'i-info','w'];
    return `<div class="xr" data-xj="${escH(j.id)}" role="button"><span class="xs ${st[2]}">${ic(st[1])}</span><div class="xm"><b>${xjName(j)}<i>${U(+j.amt||0,2)}</i></b>
      <small>${xjTime(j.ts)} · ${escH(st[0])}${j.stage!=='done'&&j.msg&&j.msg!=='sırada'?' · '+ut(escH(j.msg)):''}${j.src==='split'?'<span> · otomatik bölüştürme</span>':j.src==='pay'?'<span> · Simya birikimi</span>':''}</small>${xjBar(j)}</div>${j.stage==='new'?`<button class="xc" data-xc="${escH(j.id)}">İptal</button>`:''}</div>`}).join('');
  const live=(X?.jobs||[]).filter((j: any)=>!['done','failed'].includes(j.stage)).length;
  const logRows=nCut('xlg',(X?.log||[]) as any[]).map(([t,m0]: [number,string])=>{const m=String(m0).replace(/\bMEME\b/g,'Simya').replace(/\(~([\d.,]+) \$\)/g,'(~$1 USDT)');const parts=escH(String(m).replace(/^(HATA|İptal:) /,'')).split(' · ');
    const [c,lb]: [string,string]=/^İptal/i.test(m)?['wn','İPTAL']:/çevrildi.*çevrilemedi/i.test(m)?['wn','KISMEN']:/başarısız|hata|reddetti|yapılamadı|ulaşmadı|çevrilemedi/i.test(m)?['dn','HATA']:/uzlaştırıldı|silindi/i.test(m)?['ac','TEMİZ']:/alınamadı|edilemedi|edilecek/i.test(m)?['wn','BEKLE']:/ulaştı|tamamlandı/i.test(m)?['up','ULAŞTI']:/gönderildi|aktarıldı/i.test(m)?['b','GÖNDER']
      :/çevrildi|satıldı|alındı/i.test(m)?['ac','ÇEVİR']:/bekle|sınır|iptal/i.test(m)?['wn','BEKLE']:['z','BİLGİ'];
    return `<div class="xl lg"><time>${xjTime(t)}</time><em class="lk ${c}">${lb}</em><div><b>${parts[0]}</b>${parts.length>1?`<small>${parts.slice(1).join(' · ')}</small>`:''}</div></div>`}).join('');
  const dustBtns=DUST.map(([k,f,to])=>{const l=dustList(k),u=l.reduce((a: number,x: any)=>a+(+x.usd||0),0);
    return `<button data-dust="${k}"><span class="xrt">${xEnd(f)}${ic('i-chev')}<span class="xe e5">${to}</span></span><b>${XEND[f][0]}</b><small>${l.length?`${l.length} coin · ${U(u,2)}`:'artık yok'}</small></button>`}).join('');
  const desk=['g2f','f2g','gs2g','gs2f'].map(k=>{const [f,t,sub]=XDIR[k],sh=(e: string)=>e==='g'?'Fon':XEND[e][0];return `<button data-x="${k}"><span class="xrt">${xEnd(f)}${ic('i-chev')}${xEnd(t)}</span><b>${sh(f)} → ${sh(t)}</b><small>${sub}</small></button>`}).join('');
  const sm=X?.split?.mode,mp: any=X?.mpay||{};
  const auto=sm==='simya'?smShut()?'Yeni yatırılan para Simya\'ya gider; Simya\'nın alım kapısı kapalı, SOL olarak bekler.':'Yeni yatırılan para Simya\'ya gider.':sm==='split'?'Yeni yatırılan para yarı Futures, yarı Global.':'Yeni yatırılan para OKX TR\'de kalır.';
  const acc=+mp.acc||0,busyAmt=+mp.busy||0;
  const fold=(id: string,title: string,sub: string,body: string,c='')=>`<div class="kvfold${XOPEN.has(id)?' on':''}"><button type="button" class="kvfh ${c}" data-xopen="${id}"><span class="kvfi">${ic('i-chev')}</span><b>${title}</b><small>${sub}</small></button>${XOPEN.has(id)?`<div class="kvfb xf">${body}</div>`:''}</div>`;
  const pBtn=(p: number)=>{const e=kvEst(KV_FROM,KV_TO,p),off=kind==='off'||e==null||e<1;
    return `<button type="button" class="kvpb${p===100?' all':''}${KV_BUSY===String(p)?' busy':''}" data-kvp="${p}"${off||KV_BUSY?' disabled':''}><b>${p===100?'Hepsi':'%'+p}</b><small>${e==null?'—':e<1?'boş yok':'≈ '+U(e,2)}</small></button>`};
  if(!setH(box,`<h2 class="mh">${ic('i-wallet')}Kasalar<span class="hsum">bugün ${nf(X?.day_sum||0,0)} / ${U(X?.daily_max||10000,0)}</span></h2>
    <div class="kvhero"><div class="kvht"><span>Dört kasa birlikte</span><b>${tot==null?'—':U(tot,2)}</b><small>${tot!=null&&r?tl(tot*r,0):''}</small></div>
      <div class="kvbar">${KVS.map(k=>`<i class="c-${k}" style="flex:${Math.max(0,D[k].tot||0).toFixed(2)} 1 0"></i>`).join('')}</div>
      ${kvCards(KV_FROM)}</div>
    <div class="card kvx c-${KV_FROM}">
      <div class="kvq"><span class="kvi sm c-${KV_FROM}">${ic(KVI[KV_FROM])}</span><b>${KVN[KV_FROM]}</b><span>nereye?</span></div>
      <div class="kvto">${KVS.filter(k=>k!==KV_FROM).map(k=>`<button type="button" class="kvt c-${k}${k===KV_TO?' on':''}" data-kvt="${k}"><span class="kvi sm">${ic(KVI[k])}</span><b>${KVN[k]}</b></button>`).join('')}</div>
      <div class="kvp">${[25,50,100].map(pBtn).join('')}</div>
      <p class="kvnote ${kind}">${ic(kind==='bot'?'i-shield':kind==='tw'?'i-lock':'i-info')}<span>${why}${kvHold(KV_FROM)?' '+kvHold(KV_FROM):''}</span></p>
      ${KV_FROM==='tr'||KV_FROM==='g'?`<div class="xbot">${swRow('kvDesk',KV_DESK,KV_FROM==='tr'?'Spot botunun boş nakdini de kullan':'Global spot boş nakdini de kullan',KV_DESK?'Açık: boş para yetmezse masanın boş nakdi gider, bütçesi o kadar düşer. Coin ve açık pozisyona dokunulmaz.':'Kapalı: yalnız boştaki para gider; masa parası yerinde kalır')}</div>`:''}
      <div class="kvfoot"><button type="button" class="kvcu" data-kvc="1">${ic('i-list')}Tutar gir</button><span>${auto}</span></div>
    </div>
    ${acc>=0.01||busyAmt||mp.why&&+mp.drop>0?`<div class="kvmp">${ic('i-bolt')}<span>Simya birikimi <b>${U(acc,2)}</b>${busyAmt?` · gönderiliyor ${U(busyAmt,2)}`:''}${mp.why?` · ${escH(String(mp.why))}`:''}</span></div>`:''}
    ${fold('aj','Aktarımlar',jobs?(live?`${live} süren`:'son işler'):'yok',jobs?`<div class="xj">${jobs}</div>`:'<p class="hint">Süren aktarım yok.</p>','f1')}
    ${fold('gi','OKX Global\'in içi','Fon · İşlem',xGlobalIc(X)+`<div class="xt x2" style="margin-top:8px">${desk}</div><p class="hint">Masa bütçesi aktarımları: Futures ve Global spot'a para ayırmak ya da geri almak için.</p>`,'f2')}
    ${fold('du','Küçük bakiyeler','tek dokunuşla çevir',`<div class="xt x2">${dustBtns}</div><p class="hint">${ic('i-info')} KASA'daki küçük bakiyeler burada çevrilemez: KASA'nın anahtarı sistemde yok, Trust Wallet'ta çevrilir.</p>`,'f3')}
    ${logRows?fold('lg','Kayıt','son olaylar',`<div class="xlogc">${nBar('xlg',(X?.log||[]).length)}${logRows}</div>`,'f4'):''}`))return;
  box.querySelectorAll<HTMLElement>('[data-kvf]').forEach(b=>b.onclick=()=>{KV_FROM=b.dataset.kvf;if(KV_TO===KV_FROM)KV_TO=KVS.find(k=>k!==KV_FROM&&k!=='k')||'g';renderXfer()});
  box.querySelectorAll<HTMLElement>('[data-kvt]').forEach(b=>b.onclick=()=>{KV_TO=b.dataset.kvt;renderXfer()});
  box.querySelectorAll<HTMLElement>('[data-kvp]').forEach(b=>b.onclick=()=>kvSend(+b.dataset.kvp));
  const kd=document.getElementById('kvDesk');if(kd)kd.onclick=()=>{KV_DESK=!KV_DESK;renderXfer()};
  box.querySelectorAll<HTMLElement>('[data-kvc]').forEach(b=>b.onclick=()=>kvCustom());
  box.querySelectorAll<HTMLElement>('[data-x]').forEach(b=>b.onclick=()=>openXfer(b.dataset.x));
  box.querySelectorAll<HTMLElement>('[data-xopen]').forEach(b=>b.onclick=()=>{const k=b.dataset.xopen;XOPEN.has(k)?XOPEN.delete(k):XOPEN.add(k);renderXfer()});
  box.querySelectorAll<HTMLElement>('[data-xc]').forEach(b=>b.onclick=()=>cancelXfer(b.dataset.xc,b as HTMLButtonElement));
  box.querySelectorAll<HTMLElement>('[data-dust]').forEach(b=>b.onclick=()=>openDust(b.dataset.dust));
}
const DUST: [string,string,string][]=[['tr','tr','TL'],['g','g','USDT'],['m','m','SOL']],DUST_MAX=100;
/** Küçük bakiye listesi: OKX TR ve Global'de Kasalar okuması, Simya'da cüzdan okuması (masa dışı tokenler) */
const dustList=(k: string): any[]=>k==='m'?(((S as any)?.memer?.dust)||[]):((((S as any)?.xfer||{}).dust||{})[k]||[]);
/** Küçük bakiyeler: tek tek ya da hepsi seçilir; tek seferde en fazla DUST_MAX coin çevrilir (fazlası uyarılır). */
function openDust(k: string){
  const d=DUST.find(x=>x[0]===k),list: any[]=dustList(k),q=document.getElementById('qsh');
  q.dataset.n='';qHead(XEND[d[1]][1],'Vazgeç');document.getElementById('qTitle').textContent=`${XEND[d[1]][0]} · küçük bakiyeler`;
  const TOS: Record<string,[string,string][]>={tr:[['TRY','TL'],['USDT','USDT'],['BTC','BTC'],['SOL','SOL']],g:[['USDT','USDT'],['BTC','BTC'],['SOL','SOL'],['USDC','USDC']],m:[['SOL','SOL'],['USDT','USDT'],['BTC','BTC'],['USDC','USDC']]};
  const pick=new Set<string>(list.map(x=>x.ccy));let to=localStore('masal_dust_to_'+k)||TOS[k][0][0];if(!TOS[k].some(x=>x[0]===to))to=TOS[k][0][0];
  const usd=(v: number)=>v>0&&v<0.01?'<0,01\u00a0USDT':U(v,2);
  const draw=()=>{const all=list.length&&pick.size===list.length,sum=list.filter(x=>pick.has(x.ccy)).reduce((a,x)=>a+(+x.usd||0),0);
    document.getElementById('qText').innerHTML=list.length?`<div class="dsh">
      <div class="xlab">Neye çevrilsin</div><div class="seg dto">${TOS[k].map(([c,n])=>`<button type="button" data-to="${c}" class="${to===c?'on':''}"><b>${n}</b></button>`).join('')}</div>
      <div class="dtop"><span>${list.length} coin · ${usd(list.reduce((a,x)=>a+(+x.usd||0),0))}</span><button class="dall" type="button">${all?'Hiçbiri':'Tümünü seç'}</button></div>
      <div class="dlist">${list.map(x=>`<button type="button" class="drow${pick.has(x.ccy)?' on':''}" data-dc="${x.ccy}"><span class="dck">${ic('i-check')}</span><b>${String(x.sym||x.ccy).replace(/</g,'&lt;')}</b><small>${nf(+x.amt,+x.amt>=1?2:6)}</small><em>${usd(+x.usd)}</em></button>`).join('')}</div>
      ${pick.size>DUST_MAX?`<div class="warn">${ic('i-info')}<div>Tek seferde en fazla <b>${DUST_MAX}</b> coin çevrilir. <b>${pick.size}</b> seçtin: ilk ${DUST_MAX} tanesi şimdi, kalan <b>${pick.size-DUST_MAX}</b> tanesi için bir kez daha dokun.</div></div>`:''}
      <p class="hint">${k==='m'?'Simya\'nın tokenleri ve ana coinler (SOL, USDT, USDC, BTC) listede yoktur; dokunulmaz. BTC, Solana üzerindeki sarılı BTC\'dir (cbBTC).':'Botun elindeki coinler ve nakit listede yoktur; dokunulmaz.'} Borsanın en az çevirme tutarının altındaki çok küçük artıklar çevrilemeyebilir; sonuç aşağıda yazar.</p>
      <button class="btn primary xgo" id="dGo" ${pick.size?'':'disabled'}>${ic('i-refresh')}${Math.min(pick.size,DUST_MAX)} coini ${(TOS[k].find(x=>x[0]===to)||[to,to])[1]}'ye çevir · ${usd(sum)}</button></div>`
      :`<div class="empty">${ic('i-check')}<div>Çevrilecek küçük bakiye yok</div></div>`;
    const t=document.getElementById('qText');
    t.querySelectorAll<HTMLElement>('[data-dc]').forEach(b=>b.onclick=()=>{const c=b.dataset.dc;pick.has(c)?pick.delete(c):pick.add(c);draw()});
    t.querySelectorAll<HTMLElement>('[data-to]').forEach(b=>b.onclick=()=>{to=b.dataset.to;localStore('masal_dust_to_'+k,to);draw()});
    const da=t.querySelector<HTMLElement>('.dall');if(da)da.onclick=()=>{if(all)pick.clear();else list.forEach(x=>pick.add(x.ccy));draw()};
    const go=document.getElementById('dGo') as HTMLButtonElement;if(go)go.onclick=async()=>{
      if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
      const ccys=list.map(x=>x.ccy).filter(c=>pick.has(c)).slice(0,DUST_MAX);go.disabled=true;
      const req={id:'d'+Date.now().toString(36),ts:Date.now(),ex:k,ccys,to};
      const ok=await cloudPatch(o=>{(o as any).dust=[...((o as any).dust||[]).filter((r: any)=>r.id!==req.id&&Date.now()-(r.ts||0)<3600000),req]},'Küçük bakiye çevirme: '+k);
      if(ok){q.hidden=true;toast(`${ccys.length} coin ${to}'ye çevriliyor; sonuç birkaç saniyede Kasalar'da görünür`)}else{go.disabled=false;toast('İstek gönderilemedi, tekrar dene',patchWhy())}};
  };
  draw();q.hidden=false;
}
let USDTTRY=0,xfId='';
/** OKX Global'in içindeki iki cüzdan (OKX uygulamasındaki adlarıyla): Fon (Funding) ve İşlem (Trading).
 *  Kullanıcı aradaki geçişi OKX'te elle yapmak zorunda kalmasın diye hangi paranın nerede durduğu ve kimin olduğu yazılır. */
function xGlobalIc(X: any): string {
  if(X?.g_fund==null&&X?.g_trade==null)return '';
  const R: any=(S as any)?.levr,G: any=(S as any)?.gspotr,fFree=+X.g_fund||0,fRes=+X.g_res||0,fAll=X.g_fund_all!=null?+X.g_fund_all:fFree+fRes,
    tr=X.g_trade!=null?+X.g_trade:null,fe=R?.equity!=null?+R.equity:null,gp=G?.phys!=null?+G.phys:null;
  // sayılar ayrı öğede: dil değişince yazılar çevrilir, sayılar olduğu gibi kalır
  const part=(lb: string,v: number)=>`<span class="xgi-p"><span>${lb}</span> <b>${U(v,2)}</b></span>`;
  const fOther=fAll-fFree-fRes,fParts=[part('boşta',fFree)];if(fRes>0.005)fParts.push(part('Global spot\'a ayrılmış',fRes));if(fOther>0.5)fParts.push(part('diğer',fOther));
  const tParts: string[]=[];if(tr!=null&&fe!=null){tParts.push(part('Futures + Hisse',fe));if(gp!=null&&gp>0.005)tParts.push(part('Global spot',gp));const dn=+(S as any)?.denr?.equity||0;if(dn>0.005)tParts.push(part('Atılım masası',dn));const o=tr-fe-(gp||0)-dn;if(o>0.5)tParts.push(part('diğer',o))}
  const coin=X.g_val!=null&&tr!=null?+X.g_val-fAll-tr:null;
  return `<div class="xgi"><div class="xgi-h">${ic('i-globe')}<b>OKX Global'in içinde iki cüzdan</b></div>
    <div class="xgi-r"><span class="xgi-t f">Fon<small>Funding</small></span><div><b>${U(fAll,2)}</b><small>${fParts.join('<i>·</i>')}</small></div></div>
    <div class="xgi-r"><span class="xgi-t t">İşlem<small>Trading</small></span><div><b>${tr==null?'—':U(tr,2)}</b><small>${tParts.length?tParts.join('<i>·</i>'):'<span>Futures, Hisse ve Global spot burada işlem yapar</span>'}</small></div></div>
    ${coin!=null&&coin>0.5?`<div class="xgi-r"><span class="xgi-t c">Coin<small>USDT dışı</small></span><div><b>${U(coin,2)}</b><small><span>Global spot'un coinleri ve küçük bakiyeler</span></small></div></div>`:''}
    <p class="xgi-n">Bot iki cüzdan arasında parayı kendisi taşır; OKX'te elle geçiş yapman gerekmez. Simya, OKX TR ya da KASA'ya aktarırken Fon yetmezse <b>İşlem hesabındaki boş USDT</b> de kullanılır; açık pozisyon teminatı ve Global spot'un parası kalır.</p></div>`;
}
/** KASA'nın anahtarı sistemde yok: gönderimi Trust Wallet'ta sen onaylarsın. Bu sayfa tutarı ve adresi hazırlar. */
// Adresler kodda değil: bot gizli ayardan okur, şifreli kayıtla gelir (depo herkese açık)
const KDEST: Record<string,[string,string]>={k2g:['OKX Global','g'],k2tr:['OKX TR','tr']};
function openKasaSend(dir: string,pre?: number){
  const X: any=(S as any)?.xfer||{},[nm,dk]=KDEST[dir],addr=String(X.dep?.[dk]||'');if(!/^0x[0-9a-fA-F]{40}$/.test(addr)){toast('Adres henüz gelmedi; şifreyle hesabı açıp birkaç saniye sonra tekrar dene');return}const q=document.getElementById('qsh'),have=+(X.kasa?.usd||0),eth=+(X.kasa?.eth||0),sh=addr.slice(0,6)+'…'+addr.slice(-4);
  q.dataset.n='';qHead('i-vault','Kapat');document.getElementById('qTitle').textContent=`KASA → ${nm}`;
  const draw=()=>{const a=(document.getElementById('kAmt') as HTMLInputElement)?.value||(pre!=null&&pre>0?String(Math.floor(pre*100)/100):have?String(Math.floor(have*100)/100):'');
    const link=`trust://send?asset=c10042221_t0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9&address=${addr}${+a?`&amount=${+a}`:''}`;
    document.getElementById('qText').innerHTML=`<div class="xfs">
      <div class="xroute"><div>${xEnd('k')}<b>KASA</b><small>${U(have,2)}</small></div><span class="xar">${ic('i-chev')}</span><div>${xEnd(dir==='k2tr'?'tr':'g')}<b>${nm}</b><small>Arbitrum</small></div></div>
      <p class="xnote">KASA'nın anahtarı güvenlik için sistemde yok; gönderimi <b>Trust Wallet'ta sen onaylarsın</b>. Tutar ve adres hazır gelir.</p>
      <div class="xlab">Tutar</div><div class="xamt"><input id="kAmt" type="number" inputmode="decimal" min="1" step="1" value="${a}"><span>USDT</span></div>
      <div class="xq">${[5,10,25,50].map(v=>`<button data-kq="${v}"${v>have?' class="off"':''}>${v}</button>`).join('')}<button class="xall" data-kq="${Math.floor(have*100)/100}"${have?'':' disabled'}>Tümü<small>${U(have,2)}</small></button></div>
      <div class="xinfo">
        <div>${ic('i-lock')}<span>Adres</span><b>${sh} <button class="xcp" type="button" data-cp="${addr}">${ic('i-copy')}Kopyala</button></b></div>
        <div>${ic('i-globe')}<span>Ağ</span><b>Arbitrum One · USDT</b></div>
        <div>${ic('i-shield')}<span>Ücret</span><b>~0,01 USDT ETH${eth<0.00005?' · <span class="dn">ETH yok!</span>':''}</b></div>
        <div>${ic('i-info')}<span>Önce</span><b>Trust Wallet'ta üstte KASA seçili olsun</b></div>
      </div>
      <a class="btn primary xgo" href="${link}" target="_blank" rel="noopener">${ic('i-out')}Trust Wallet'ta gönderimi aç</a>
      <p class="hint">Açılmazsa: Trust Wallet → KASA → USDT (Arbitrum) → Gönder → adres defterinden ${nm} ARB. Ulaşınca Kasalar'da görünür.</p></div>`;
    const inp=document.getElementById('kAmt') as HTMLInputElement,base=link.replace(/&amount=[^&]*/,'');
    inp.oninput=()=>{const v=+inp.value;(document.querySelector('#qText a.xgo') as HTMLAnchorElement).href=base+(v>0?`&amount=${v}`:'')};
    document.querySelectorAll<HTMLElement>('[data-kq]').forEach(b=>b.onclick=()=>{inp.value=b.dataset.kq;inp.oninput(null as any)});
    document.querySelectorAll<HTMLElement>('[data-cp]').forEach(b=>b.onclick=async()=>{try{await navigator.clipboard.writeText(b.dataset.cp);toast('Adres kopyalandı')}catch(e){toast(b.dataset.cp)}});
  };
  document.getElementById('qText').innerHTML='';draw();q.hidden=false;
}
/** Dış sayfalar (OKX, zincir gezgini) Android'de Chrome'da açılır; Chrome yoksa uygulamanın içinde açılır.
 *  Diğer cihazlarda yeni sekmede açılır. */
function openExt(url: string){
  {const id=(S as any)?.xfer?.g_uid;if(id&&/tr\.okx\.com\/balance\/withdrawal/.test(url))try{navigator.clipboard?.writeText(String(id))}catch(e){}}
  if(/Android/i.test(navigator.userAgent)){const u=new URL(url);
    location.href=`intent://${u.host}${u.pathname}${u.search}#Intent;scheme=https;package=com.android.chrome;S.browser_fallback_url=${encodeURIComponent(url)};end`;return}
  if(!window.open(url,'_blank','noopener'))location.href=url}
document.addEventListener('click',e=>{const a=(e.target as HTMLElement).closest?.('a[data-ext]') as HTMLAnchorElement;if(!a)return;e.preventDefault();openExt(a.href)});
/** OKX TR'den iç transfer: alıcı OKX Global hesabının UID'si (bot okur) kopyalanabilir */
const OKX_TR_WD='https://tr.okx.com/balance/withdrawal/usdt';
/** Aynı yönde sonuçlanmamış bir aktarım varsa ikinci istek gönderilmez (üst üste basınca para iki kez gitmesin) */
function xPending(dir: string): boolean {const X: any=(S as any)?.xfer;
  const j=(X?.jobs||[]).find((j: any)=>j.dir===dir&&!['done','failed'].includes(j.stage)&&Date.now()-(+j.ts||0)<3*3600_000);
  if(j){toast(`Bekleyen bir ${xjName(j).replace(/<[^>]+>/g,'')} aktarımı var (${U(+j.amt||0,2)}). Önce o bitsin; Aktarımlar'dan takip et.`);return true}return false}
function openXfer(dir: string){
  if(dir==='g2m'||dir==='m2g'){mmXfer(dir);return} // Simya (src/meme.ts): SOL ile, kendi penceresi
  if(dir.startsWith('k')){openKasaSend(dir);return}
  if(dir==='g2f'||dir==='gs2f'){openFutFund(dir);return}
  if(dir==='f2g'){openFutBack();return}
  if(dir==='gs2g'){openGsBack();return}
  if(XDIR[dir]?.[1]==='k'&&!(((orig||S?.settings) as any)?.xfer?.wd_on)){toast('Çekim izni kapalı: Ayarlar › Kasalar › Aktarım ve KASA › Çekim izni');return}
  if(dir==='tr2k'){const q=document.getElementById('qsh');q.dataset.n='';qHead('i-bank','Anladım');document.getElementById('qTitle').textContent=xName(dir);
    // OKX TR zincire bottan çekime izin vermiyor: KASA'ya gönderim OKX TR uygulamasından yapılır
    document.getElementById('qText').innerHTML=`<div class="xfs"><p class="xnote">Bu yönü <b>OKX TR uygulamasından</b> yap:</p>
      <div class="xinfo"><div>${ic('i-bank')}<span>1</span><b>Çek → USDT → Zincir üstü · Arbitrum One</b></div><div>${ic('i-vault')}<span>2</span><b>Adres defterinden KASA (Arbitrum)</b></div><div>${ic('i-check')}<span>3</span><b>Gelince bot kasalarda gösterir</b></div></div>
      <a class="btn primary xgo" href="${OKX_TR_WD}" data-ext="1">${ic('i-out')}OKX TR'yi aç</a></div>`;
    q.hidden=false;return}
  const X: any=(S as any)?.xfer||{},[f,t]=XDIR[dir],q=document.getElementById('qsh'),r=+(X.usdtry||USDTTRY||0);
  q.dataset.n='';qHead(XEND[t][1],'Vazgeç');document.getElementById('qTitle').textContent='Para gönder';
  xfId='x'+Date.now().toString(36);
  const bal=(k: string)=>{const o: any=S?.okx||{};const u=k==='tr'?(X.tr_total??(o.total_tl&&r?o.total_tl/r:null)):k==='g'?X.g_val:X.kasa?.usd;return u==null?'—':U(u,2)};
  // "Tümü": kaynaktan gönderilebilecek en fazla tutar (Global: fon hesabındaki boş USDT − ücret payı)
  // "Masaların parasını da kullan": açıkken boş para yetmezse eksik kısım o borsadaki masanın parasından gider
  // (OKX TR → Spot botunun nakdi, OKX Global → Global spot'un ayırdığı para); masanın bütçesi o kadar düşer
  if(XF_BOT==null||XF_BOT_DIR!==dir){XF_BOT=!!(((orig||S?.settings as any)?.xfer)||{}).use_bot;XF_BOT_DIR=dir}
  const useBot=XF_BOT,canBot=f==='tr'||f==='g',GR: any=(S as any)?.gspotr;
  const maxOf=(): number|null=>{let v: number|null=null;
    if(f==='g'&&X.g_fund!=null)v=Math.max(0,+X.g_fund+Math.max(0,+X.g_tfree||0)+(useBot?Math.max(0,+GR?.fund_res||0):0)-(t==='tr'?0:t==='k'?0.2:0.1));
    else if(f==='tr'&&r&&X.free_tl!=null)v=Math.max(0,(+X.free_tl+(useBot?Math.max(0,+(S?.strategies?.live as any)?.cash||0):0))/r*0.99);
    if(v!=null)v=Math.min(v,Math.max(0,(+X.daily_max||10000)-(+X.day_sum||0)));
    return v==null?null:Math.floor(v*100)/100};
  const mx=maxOf();
  const fee=t==='k'?'~0,003 USDT ağ ücreti':'Ücretsiz · OKX iç transfer',time_=t==='k'?'Birkaç dakika':'Birkaç saniye – birkaç dakika';
  const draw=()=>{const tx=document.getElementById('qText'),cur=(document.getElementById('xfAmt') as HTMLInputElement)?.value||'';
    tx.innerHTML=`<div class="xfs">
      <div class="xroute"><div>${xEnd(f)}<b>${XEND[f][0]}</b><small>${bal(f)}</small></div><span class="xar">${ic('i-chev')}</span><div>${xEnd(t)}<b>${XEND[t][0]}</b><small>${bal(t)}</small></div></div>
      <div class="xlab">Tutar</div>
      <div class="xamt"><input id="xfAmt" type="number" inputmode="decimal" min="1" step="1" placeholder="0" value="${cur}"><span>USDT</span></div>
      <div class="xeq" id="xfEq">${r&&+cur?'≈ '+tl(+cur*r,0):'&nbsp;'}</div>
      <div class="xq">${[5,10,25,50].map(v=>`<button data-q="${v}"${mx!=null&&v>mx?' class="off"':''}>${v}</button>`).join('')}<button class="xall" data-q="${mx??''}"${mx?'':' disabled'}>Tümü<small>${mx!=null?U(mx,2):'—'}</small></button></div>
      <div class="xinfo">
        <div>${ic('i-shield')}<span>Ücret</span><b>${fee}</b></div>
        <div>${ic('i-clock')}<span>Süre</span><b>${time_}</b></div>
        <div>${ic('i-flag')}<span>Günlük sınır</span><b>${nf(X.day_sum||0,0)} / ${U(X.daily_max||10000,0)}</b></div>
        ${dir==='g2tr'?`<div>${ic('i-info')}<span>Varınca</span><b>TL'ye çevrilip Nakit'e konur</b></div>`:''}
        ${t==='k'?`<div>${ic('i-lock')}<span>Adres</span><b>0x0113…7db7 (sabit)</b></div>`:''}
      </div>
      ${canBot?`<div class="xbot">${swRow('xfBot',useBot,'Masaların parasını da kullan',useBot?(f==='tr'?'Boş para yetmezse Spot botunun nakdinden; botun bütçesi o kadar düşer':'Boş para yetmezse Global spot\'un parasından; masanın bütçesi o kadar düşer. Açık pozisyon teminatına dokunulmaz'):'Yalnız boştaki para gider; masaların parasına dokunulmaz')}</div>`:''}
      <button class="btn primary xgo" id="xfGo">${ic('i-out')}Gönder</button></div>`;
    tx.querySelectorAll<HTMLElement>('[data-q]').forEach(b=>b.onclick=()=>{(document.getElementById('xfAmt') as HTMLInputElement).value=b.dataset.q;upd()});
    const inp=document.getElementById('xfAmt') as HTMLInputElement,upd=()=>{document.getElementById('xfEq').innerHTML=r&&+inp.value?'≈ '+tl(+inp.value*r,0):'&nbsp;'};
    inp.oninput=upd;
    document.getElementById('xfGo').onclick=()=>sendXfer(dir);
    const sw=document.getElementById('xfBot');if(sw)sw.onclick=()=>{const v=(document.getElementById('xfAmt') as HTMLInputElement).value;XF_BOT=!XF_BOT;const keep=xfId;openXfer(dir);xfId=keep;const a=document.getElementById('xfAmt') as HTMLInputElement;if(a){a.value=v;a.dispatchEvent(new Event('input'))}};};
  document.getElementById('qText').innerHTML='';draw();q.hidden=false;
  XF_OPEN={dir,ts:Date.now()};
}
/** 6: Futures → Global: futures bütçesi düşer, bot pozisyon yokken fazlasını Global fon hesabına geri geçirir */
function openFutBack(to0?: string){
  const R: any=(S as any)?.levr,st: any=orig||S?.settings||{},lv: any=st.lev||{},open_=((R?.positions||[]) as any[]).length>0,X: any=(S as any)?.xfer||{};
  const wdOn=!!st?.xfer?.wd_on,to=to0==='tr'||(to0==='k'&&wdOn)?to0:'g';
  // Nereye: Global (fon hesabı) · OKX TR (TL olur) · KASA. TR/KASA'da bütçe düşer, bot parayı fona geçirince aktarım kendiliğinden başlar
  const dayLeft=Math.max(0,(+X.daily_max||10000)-(+X.day_sum||0)),fee=to==='k'?0.01:0;
  let max=open_?0:Math.floor(Math.max(0,Math.min(+R?.funded||0,+R?.equity||0))*100)/100;
  if(to!=='g')max=Math.floor(Math.max(0,Math.min(max-fee,dayLeft))*100)/100;
  const cur=futBudget(lv),cur0=(document.getElementById('fbAmt') as HTMLInputElement)?.value||'';
  const q=document.getElementById('qsh');q.dataset.n='';qHead(XEND[to][1],'Vazgeç');document.getElementById('qTitle').textContent=`Futures'tan ${XEND[to][0]}'${to==='tr'?'ye':to==='k'?'ya':'e'}`;
  const dst=(k: string,sub: string)=>`<button data-fd="${k}"${k===to?' class="on"':''}${k==='k'&&!wdOn?' disabled':''}>${XEND[k][0]}<small>${k==='k'&&!wdOn?'izin kapalı':sub}</small></button>`;
  document.getElementById('qText').innerHTML=`<div class="xfs">
    <div class="xroute"><div>${xEnd('f')}<b>Futures</b><small>${U(+R?.equity||0,2)}</small></div><span class="xar">${ic('i-chev')}</span><div>${xEnd(to)}<b>${XEND[to][0]}</b><small>${to==='g'?'fon hesabı':to==='tr'?'TL olur':'soğuk cüzdan'}</small></div></div>
    ${open_?`<div class="warn">${ic('i-info')}<div>Açık pozisyon var (${(R.positions||[]).length}). Teminat ve pozisyon dururken Futures'tan para çıkmaz; pozisyonlar kapanınca geri alınabilir. Hisse pozisyonları da aynı masadadır.</div></div>`:''}
    <div class="xlab">Nereye</div>
    <div class="xq gbq fbd">${dst('g','fon hesabı')}${dst('tr','TL olur')}${dst('k','soğuk cüzdan')}</div>
    <div class="xlab">Tutar</div>
    <div class="xamt"><input id="fbAmt" type="number" inputmode="decimal" min="${to==='g'?0.5:1}" step="1" placeholder="0" value="${open_?'':escH(cur0)}"${open_?' disabled':''}><span>USDT</span></div>
    <div class="xq"><button class="xall" data-fb="${max}"${max>=(to==='g'?0.5:1)?'':' disabled'}>Tümü<small>${U(max,2)}</small></button></div>
    <div class="xinfo"><div>${ic('i-layers')}<span>Futures bütçesi</span><b id="fbB">${U(cur,0)}</b></div><div>${ic('i-shield')}<span>Ücret</span><b>${to==='k'?'~0,003 USDT ağ ücreti':'Ücretsiz · OKX iç transfer'}</b></div>
      ${to!=='g'?`<div>${ic('i-clock')}<span>Sıra</span><b>Önce Global'e geçer, sonra ${XEND[to][0]}'${to==='tr'?'ye':'ya'} gider</b></div>`:''}
      ${to==='tr'?`<div>${ic('i-info')}<span>Varınca</span><b>TL'ye çevrilip Nakit'e konur</b></div>`:''}</div>
    <button class="btn primary xgo" id="fbGo"${open_?' disabled':''}>${ic(to==='g'?'i-in':'i-out')}${to==='g'?'Global\'e aktar':'Gönder'}</button></div>`;
  const inp=document.getElementById('fbAmt') as HTMLInputElement,upd=()=>{const v=+inp.value||0;const fd=+R?.funded||0,b=fd>0?Math.min(cur,fd):cur;document.getElementById('fbB').textContent=v>0?`${U(cur,0)} → ${U(Math.max(0,b-v-fee),0)}`:U(cur,0)};
  inp.oninput=upd;upd();document.querySelectorAll<HTMLElement>('[data-fb]').forEach(b=>b.onclick=()=>{inp.value=b.dataset.fb;upd()});
  document.querySelectorAll<HTMLElement>('[data-fd]').forEach(b=>b.onclick=()=>{if(b.dataset.fd!==to)openFutBack(b.dataset.fd)});
  const rid=to==='g'?'':'f2'+to+Date.now();  // pencere açılırken üretilir: yeniden denemede aynı istek iki kez eklenmez
  document.getElementById('fbGo').onclick=async()=>{const amt=Math.floor((+inp.value||0)*100)/100,lo=to==='g'?0.5:1;
    if(!(amt>=lo)){toast(`Tutarı yaz (en az ${nf(lo,lo<1?1:0)} USDT)`);return}if(amt>max+0.005){toast(`En fazla ${U(max,2)} ${to==='g'?'geri alınabilir':'gönderilebilir'}`);return}
    if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
    const b=document.getElementById('fbGo') as HTMLButtonElement;b.disabled=true;const back=Math.round((amt+fee)*100)/100;
    const ok=await cloudPatch(o=>{const l: any=(o as any).lev=(o as any).lev||{},a=splitAdd('fut',l);const fd=+R?.funded||0,b0=(+l.real_budget||0)+a||fd;l.real_budget=Math.max(0,Math.round(((fd>0?Math.min(b0,fd):b0)-back)*100)/100); /* bütçe masadaki paradan büyükse (fark hiç masaya geçmemiş) düşürme masadaki paradan yapılır: bot tam tutarı geri verir */if(a>0)splitFold(l,'fut');l.ret=Date.now();
      if(to!=='g'){const L: any[]=(o as any).xfer_req||[];if(!L.some(r=>r.id===rid))(o as any).xfer_req=[...L.filter(r=>Date.now()-(r.ts||0)<3600000),{id:rid,ts:Date.now(),dir:'g2'+to,amt,src:'fut'}]}},
      to==='g'?`Futures'tan Global'e ${amt} USDT`:`Futures'tan ${XEND[to][0]}'${to==='tr'?'ye':'ya'} ${amt} USDT (bütçe düşer)`);
    if(ok){q.hidden=true;fastWatch();toast(to==='g'?`${U(amt,2)} Global'e geçiyor; bot birkaç saniyede aktarır`:`${U(amt,2)} önce Global'e geçer, sonra ${XEND[to][0]}'${to==='tr'?'ye':'ya'} gönderilir`)}else{b.disabled=false;toast('Aktarılamadı, tekrar dene',patchWhy())}};
  q.hidden=false;
}
/** Global spot'un ayırdığı boş parayı geri al: Global spot bütçesi o kadar düşer, para Fon'da boşa çıkar
 *  (sonra Kasalar'da OKX Global → KASA ile çekilebilir). Global spot'un coinlerine dokunulmaz; bot bütçe farkını nakitten düşer. */
function openGsBack(){
  const G: any=(S as any)?.gspotr,max=Math.floor(Math.max(0,+G?.cash||0)*100)/100,cur=gsBudget(); // masanın boştaki nakdi (fonda ayrılmış + işlem hesabında); bot işlem hesabındaki fazlayı fona geri gönderir
  const q=document.getElementById('qsh');q.dataset.n='';qHead('i-globe','Vazgeç');document.getElementById('qTitle').textContent='Global spot\'tan geri al';
  document.getElementById('qText').innerHTML=`<div class="xfs">
      <div class="xroute"><div>${xEnd('gs')}<b>Global spot</b><small>boşta ${U(max,2)}</small></div><span class="xar">${ic('i-chev')}</span><div>${xEnd('g')}<b>OKX Global</b><small>Fon · boşta</small></div></div>
      <div class="xlab">Tutar</div>
      <div class="xamt"><input id="gbAmt" type="number" inputmode="decimal" min="1" step="1" placeholder="0"><span>USDT</span></div>
      <div class="xq">${[5,10,20,50].map(n=>`<button data-gq="${n}"${n>max?' class="off"':''}>${n}</button>`).join('')}<button class="xall" data-gq="${max}"${max>=1?'':' disabled'}>Tümü<small>${U(max,2)}</small></button></div>
      <div class="xinfo">
        <div>${ic('i-globe')}<span>Global spot bütçesi</span><b id="gbB">${U(cur,0)} → ${U(cur,0)}</b></div>
        <div>${ic('i-shield')}<span>Ücret</span><b>Ücretsiz · hesap içi</b></div>
        <div>${ic('i-clock')}<span>Süre</span><b>Birkaç saniye</b></div>
      </div>
      <p class="hint" style="margin:8px 2px 0">Yalnız Global spot'un boştaki parası geri gelir; elindeki coinlere dokunulmaz. Para Fon'da boşa çıkınca Kasalar'da <b>OKX Global → KASA</b> ile çekebilirsin.</p>
      <button class="btn primary xgo" id="gbGo">${ic('i-out')}Geri al</button></div>`;
  const inp=document.getElementById('gbAmt') as HTMLInputElement,upd=()=>{document.getElementById('gbB').textContent=`${U(cur,0)} → ${U(Math.max(0,cur-(+inp.value||0)),0)}`};
  inp.oninput=upd;
  document.querySelectorAll<HTMLElement>('[data-gq]').forEach(b=>b.onclick=()=>{inp.value=b.dataset.gq;upd()});
  document.getElementById('gbGo').onclick=async()=>{const amt=Math.floor((+inp.value||0)*100)/100;
    if(!(amt>=1)){toast('Tutarı yaz (en az 1 USDT)');return}
    if(amt>max+0.005){toast(max<1?'Global spot\'un boşta parası yok (coinlerde)':`En fazla ${U(max,2)} geri alınabilir`);return}
    if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
    const b=document.getElementById('gbGo') as HTMLButtonElement;b.disabled=true;
    const ok=await cloudPatch(o=>{const g: any=(o as any).gspot=(o as any).gspot||{};g.budget=Math.max(0,Math.round((gsBudget()-amt)*100)/100);splitFold(g,'gs')},'Global spot bütçesi');
    if(ok){q.hidden=true;fastWatch();toast(`${U(amt,2)} Global spot'tan Fon'a geri alınıyor; birkaç saniyede boşta görünür`)}else{b.disabled=false;toast('Yapılamadı, tekrar dene',patchWhy())}};
  q.hidden=false;
}
/** Global içinde futures'a para: futures bütçesi artar, bot farkı fon hesabından futures'a geçirir.
 *  "Global spot'tan": Global spot'un bütçesi aynı kadar düşer (onun ayırdığı boş para futures'a geçer) */
function openFutFund(dir: string){
  const R: any=(S as any)?.levr,G: any=(S as any)?.gspotr,st: any=orig||S?.settings||{},lv: any=st.lev||{};
  const fromGs=dir==='gs2f',max=Math.floor((fromGs?Math.max(0,+G?.fund_res||0):Math.max(0,+gFree()||0))*100)/100,cur=futBudget(lv);
  const q=document.getElementById('qsh');q.dataset.n='';qHead('i-layers','Vazgeç');document.getElementById('qTitle').textContent='Futures\'a para';
  const draw=(v: string)=>{const a=+v||0;document.getElementById('qText').innerHTML=`<div class="xfs">
      <div class="xroute"><div>${xEnd(fromGs?'gs':'g')}<b>${fromGs?'Global spot':'OKX Global'}</b><small>${fromGs?'boşta '+U(+G?.fund_res||0,2):'boşta '+U(gFree(),2)}</small></div><span class="xar">${ic('i-chev')}</span><div>${xEnd('f')}<b>Futures</b><small>${U(+R?.equity||0,2)}</small></div></div>
      <div class="xlab">Tutar</div>
      <div class="xamt"><input id="ffAmt" type="number" inputmode="decimal" min="1" step="1" placeholder="0" value="${v}"><span>USDT</span></div>
      <div class="xq">${[5,10,20,50].map(n=>`<button data-fq="${n}"${n>max?' class="off"':''}>${n}</button>`).join('')}<button class="xall" data-fq="${max}"${max>=1?'':' disabled'}>Tümü<small>${U(max,2)}</small></button></div>
      <div class="xinfo">
        <div>${ic('i-layers')}<span>Futures bütçesi</span><b id="ffB">${U(cur,0)} → ${U(cur+a,0)}</b></div>
        ${fromGs?`<div>${ic('i-globe')}<span>Global spot bütçesi</span><b id="ffG">${U(gsBudget(),0)} → ${U(Math.max(0,gsBudget()-a),0)}</b></div>`:''}
        <div>${ic('i-shield')}<span>Ücret</span><b>Ücretsiz · hesap içi</b></div>
        <div>${ic('i-clock')}<span>Süre</span><b>Birkaç saniye</b></div>
      </div>
      <p class="hint" style="margin:8px 2px 0">Bot parayı Global fon hesabından futures işlem hesabına geçirir. Zarar sınırı bütçeyle birlikte ölçeklenir.</p>
      <button class="btn primary xgo" id="ffGo">${ic('i-out')}Futures'a aktar</button></div>`;
    // yazarken sayfa yeniden çizilmez (imleç yerinde kalır); yalnız bütçe önizlemesi güncellenir
    const inp=document.getElementById('ffAmt') as HTMLInputElement,upd=()=>{const a=+inp.value||0;
      document.getElementById('ffB').textContent=`${U(cur,0)} → ${U(cur+a,0)}`;const g=document.getElementById('ffG');if(g)g.textContent=`${U(gsBudget(),0)} → ${U(Math.max(0,gsBudget()-a),0)}`};
    inp.oninput=upd;
    document.querySelectorAll<HTMLElement>('[data-fq]').forEach(b=>b.onclick=()=>{inp.value=b.dataset.fq;upd()});
    document.getElementById('ffGo').onclick=async()=>{const amt=Math.floor((+inp.value||0)*100)/100;
      if(!(amt>=1)){toast('Tutarı yaz (en az 1 USDT)');return}
      if(amt>max+0.005){toast(max<1?(fromGs?'Global spot\'un boşta parası yok (coinlerde)':'Global\'de boşta para yok; Global spot\'tan aktarmayı dene'):`En fazla ${U(max,2)} aktarılabilir`);return}
      if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
      const b=document.getElementById('ffGo') as HTMLButtonElement;b.disabled=true;
      const ok=await cloudPatch(o=>{const l: any=(o as any).lev=(o as any).lev||{};l.real_budget=Math.round(((+l.real_budget||0)+amt)*100)/100;
        if(fromGs){const g: any=(o as any).gspot=(o as any).gspot||{};g.budget=Math.max(0,Math.round((gsBudget()-amt)*100)/100);splitFold(g,'gs')}},`Futures'a ${amt} USDT (${fromGs?'Global spot\'tan':'boştaki paradan'})`);
      if(ok){q.hidden=true;fastWatch();toast(`${U(amt,2)} futures'a aktarılıyor; bot birkaç saniyede geçirir`)}else{b.disabled=false;toast('Aktarılamadı, tekrar dene',patchWhy())}};
  };
  draw('');q.hidden=false;
}
/** Açık gönder sayfası yeni bakiyelerle güncellenir ("Tümü" tutarı ve kaynak/hedef bakiyesi senkron kalır) */
let XF_OPEN: {dir: string, ts: number}|null=null,XF_BOT: boolean|null=null,XF_BOT_DIR='';
function xfRefresh(){const q=document.getElementById('qsh');if(!XF_OPEN||q.hidden||!document.getElementById('xfAmt')){XF_OPEN=null;return}
  if(document.activeElement===document.getElementById('xfAmt')||(document.getElementById('xfGo') as HTMLButtonElement)?.disabled)return;
  const v=(document.getElementById('xfAmt') as HTMLInputElement).value,keep=xfId;openXfer(XF_OPEN.dir);xfId=keep;(document.getElementById('xfAmt') as HTMLInputElement).value=v;
  (document.getElementById('xfAmt') as HTMLInputElement).dispatchEvent(new Event('input'))}
async function cancelXfer(id: string, btn?: HTMLButtonElement){
  if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
  if(btn){btn.disabled=true;btn.textContent='…'}
  const ok=await cloudPatch((o: any)=>{o.xfer_cancel=[...(o.xfer_cancel||[]).filter((x: string)=>x!==id).slice(-20),id]},'Aktarım iptali: '+id);
  if(ok)toast('İptal isteği gönderildi; para alım-satım hesabına geri konacak.');
  else{toast('İptal gönderilemedi',patchWhy());if(btn){btn.disabled=false;btn.textContent='İptal'}}
}
async function sendXfer(dir: string){fastWatch();if(xPending(dir))return;
  const amt=Math.round((+(document.getElementById('xfAmt') as HTMLInputElement)?.value||0)*100)/100;
  if(!(amt>=1)){toast('Tutarı yaz (en az 1 USDT)');return}
  {const X: any=(S as any)?.xfer||{};
   const gMax=X.g_fund==null?null:+X.g_fund+Math.max(0,+X.g_tfree||0)+(XF_BOT?Math.max(0,+(S as any)?.gspotr?.fund_res||0):0);
   if(dir.startsWith('g')&&gMax!=null&&amt>gMax+0.005){toast(gMax<1?`OKX Global'de boşta gönderilecek para yok${XF_BOT?'':'. Masaların parasını kullanmak için alttaki düğmeyi aç'}`:`OKX Global'den en fazla ${U(gMax,2)} gönderilebilir${XF_BOT?' (futures teminatı hariç)':' (masaların parası hariç)'}`);return}
   if(dir.startsWith('tr')&&X.free_tl!=null){const r=+(X.usdtry||USDTTRY||0),tMax=r?(+X.free_tl+(XF_BOT?Math.max(0,+(S?.strategies?.live as any)?.cash||0):0))/r:null;
     if(tMax!=null&&amt>tMax+0.005){toast(tMax<1?`OKX TR'de boşta gönderilecek para yok${XF_BOT?'':'. Botun parasını kullanmak için alttaki düğmeyi aç'}`:`OKX TR'den en fazla ${U(tMax,2)} gönderilebilir`);return}}
   if(dir.startsWith('g')&&X.g_fund==null&&X.g_val!=null&&amt>+X.g_val){toast(`OKX Global'de ~${U(+X.g_val,2)} var; daha fazlası gönderilemez`);return}}
  if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');return}
  const btn=document.getElementById('xfGo') as HTMLButtonElement;if(btn?.disabled)return; // çift dokunuş: istek bir kez gider
  if(btn){btn.disabled=true;btn.lastChild.textContent='Gönderiliyor…'}
  // xfId pencere açılırken üretilir: önceki deneme aslında kaydedildiyse aynı istek ikinci kez eklenmez
  const req={id:xfId,ts:Date.now(),dir,amt,src:XF_BOT&&(dir.startsWith('tr')||dir.startsWith('g'))?'bot':'bos'};
  const ok=await cloudPatch((o: any)=>{const l: any[]=o.xfer_req||[];if(!l.some(r=>r.id===req.id))o.xfer_req=[...l.filter(r=>Date.now()-(r.ts||0)<3600000),req]},'Uygulamadan aktarım: '+dir+' '+amt+' USDT');
  if(ok){document.getElementById('qsh').hidden=true;toast(`${xName(dir)}: ${nf(amt,2)} USDT isteği gönderildi; bot birkaç saniye içinde başlar.`)}
  else{toast('İstek gönderilemedi, tekrar dene',patchWhy());if(btn){btn.disabled=false;btn.lastChild.textContent='Gönder'}}
}

/* ---------- Coin ayrıntısı: dokununca canlı fiyat, grafik ve parite seçimi (OKX TR herkese açık verisi) ---------- */
let CD: {base:string,q:string,bar:string,t:any,x?:string,mk?:[number,string,string][],info?:[string,string][],act?:[string,()=>void]}|null=null;
const CQ=['TRY','USDT','USDC','EUR'],CBAR=[['15m','15 dk'],['1H','1 sa'],['4H','4 sa'],['1D','1 gün']];
/** Coin grafiği. x: 'tr' OKX TR spot · 'g' OKX Global spot · 'sw' OKX Global futures (USDT-SWAP).
 *  mk: grafikte kesikli çizgiler (giriş, stop, hedef…); info: altta masanın pozisyon bilgisi */
function openCoin(inst: string,x='tr',mk?: [number,string,string][],info?: [string,string][],act?: [string,()=>void]){
  if(CD)clearTimeout(CD.t);
  const [base,q0]=String(inst).split('-');CD={base,q:x==='tr'?(q0||'USDT'):'USDT',bar:x==='tr'?'1H':'15m',t:null,x,mk,info,act};
  const q=document.getElementById('qsh');q.dataset.n='';qHead('i-chart','Kapat');document.getElementById('qTitle').textContent=base+(x==='g'?' · Global':x==='sw'?' · Futures':'');
  document.getElementById('qText').innerHTML=`<div class="cdv" id="cdv">${skChart()}</div>`;q.hidden=false;
  drawCoin();
  const me=CD,tick=()=>{if(CD!==me)return;if(q.hidden){CD=null;return}if(!document.hidden)drawCoin(true);me.t=setTimeout(tick,5000)};me.t=setTimeout(tick,5000);
}
async function drawCoin(live=false){
  if(!CD)return;const {base,q,bar}=CD,X=CD.x||'tr',inst=`${base}-${q}`+(X==='sw'?'-SWAP':''),host=X==='tr'?'tr.okx.com':'www.okx.com',box=document.getElementById('cdv');if(!box)return;
  try{
    const [tk,cd]=await Promise.all([
      tfetch(`https://${host}/api/v5/market/ticker?instId=${inst}`,{cache:'no-store'},6000).then(r=>r.json()),
      live?Promise.resolve(null):tfetch(`https://${host}/api/v5/market/candles?instId=${inst}&bar=${bar}&limit=120`,{cache:'no-store'},6000).then(r=>r.json())]);
    if(!CD||CD.base!==base||CD.q!==q||CD.bar!==bar)return;
    const t=tk?.data?.[0];
    if(!live){(CD as any).rows=(cd?.data||[]).slice(0,80).map((r: any)=>[+r[0],+r[1],+r[2],+r[3],+r[4],+r[5]]).reverse();
      {const h=CQ.filter(x=>LP[base+'-'+x]);(CD as any).has=new Set(h.length?h:CQ)}}
    const rows=(CD as any).rows||[],has=(CD as any).has||new Set(CQ);
    if(t&&rows.length){const r=rows[rows.length-1],v=+t.last;r[4]=v;r[2]=Math.max(r[2],v);r[3]=Math.min(r[3],v)}
    const QP=X==='tr'?`<div class="qpair">${CQ.map(x=>`<button data-cq="${x}" class="${x===q?'on':''}" ${has.has(x)?'':'disabled'}>${x}</button>`).join('')}</div>`:'';
    if(!t&&X!=='tr'){box.innerHTML=`<div class="empty">${ic('i-info')}<div>${inst} OKX Global'de bulunamadı</div></div>${cdActH()}`;cdActB();return}
    if(!t){box.innerHTML=`<div class="qpair">${CQ.map(x=>`<button data-cq="${x}" class="${x===q?'on':''}" ${has.has(x)?'':'disabled'}>${x}</button>`).join('')}</div><div class="empty">${ic('i-info')}<div>${inst} paritesi OKX TR'de yok</div></div>${cdActH()}`;bindCoin();cdActB();return}
    const VOL=X==='sw'?(+t.volCcy24h||0)*(+t.last||0):+t.volCcy24h,last=+t.last,open=+t.sodUtc8||+t.open24h,ch=open?(last/open-1)*100:0,dec=last>=100?2:last>=1?4:Math.min(8,2-Math.floor(Math.log10(last||1)));
    const L=S?.strategies?.live,pos=(L?.positions||[]).find((p: any)=>p.inst.split('-')[0]===base),coin=(L?.coins||[]).find((c: any)=>c.inst.split('-')[0]===base);
    box.innerHTML=`${QP}
      <div class="cdp"><b>${nf(last,dec)} <small>${q}</small></b><span class="${cls(ch)}">${ch>=0?'+':''}${nf(ch,2)}% · 24 sa</span></div>
      <div class="cdk"><div><span>En yüksek</span><b>${nf(+t.high24h,dec)}</b></div><div><span>En düşük</span><b>${nf(+t.low24h,dec)}</b></div><div><span>Hacim · ${q}</span><b>${VOL>=1e6?nf(VOL/1e6,1)+' Mn':VOL>=1e3?nf(VOL/1e3,1)+' B':nf(VOL,0)}</b></div></div>
      ${coinSvg(rows,CD.mk)}
      <div class="qpair sm">${CBAR.map(([b,l])=>`<button data-cb="${b}" class="${b===bar?'on':''}">${l}</button>`).join('')}</div>
      ${CD.info?`<div class="cdb">${CD.info.map(([k,v])=>`<div>${ic('i-coins')}<span>${k}</span><b>${v}</b></div>`).join('')}</div>`:''}
      ${X==='tr'&&pos?`<div class="cdb"><div>${ic('i-coins')}<span>Botta</span><b>${pos.lots||1} kademe · ${tl(pos.cost||0,0)} · ${sgn(pos.pnl||0)} TL</b></div><div>${ic('i-pnl')}<span>Ortalama alış</span><b>${tl(pos.avg||0,dec)}</b></div></div>`:''}
      ${X==='tr'&&coin?`<div class="cdb"><div>${ic('i-chart')}<span>Bu coinden toplam</span><b class="${cls(coin.realized)}">${sgn(coin.realized)} TL · ${coin.sells} satış</b></div></div>`:''}
      <div class="cdn">Canlı · 5 sn'de bir · ${X==='tr'?'OKX TR':X==='sw'?'OKX Global futures':'OKX Global'}</div>
      ${cdActH()}`;cdActB();
    bindCoin();
  }catch(e){if(!live){box.innerHTML=`<div class="empty">${ic('i-info')}<div>Grafik verisi alınamadı</div></div>${cdActH()}`;cdActB()}}
}
/** Grafik altındaki işlem düğmesi (Elle al / Elle aç): grafik yüklenmese de görünür */
const cdActH=()=>CD?.act?`<button class="btn primary xgo" type="button" id="cdAct">${ic('i-buy')}${CD.act[0]}</button>`:'';
function cdActB(){const a=document.getElementById('cdAct');if(a&&CD?.act){const f=CD.act[1];a.onclick=()=>{clearTimeout(CD?.t);CD=null;f()}}}
function bindCoin(){
  document.querySelectorAll<HTMLButtonElement>('#cdv [data-cq]').forEach(b=>b.onclick=()=>{if(CD&&!b.disabled){CD.q=b.dataset.cq;drawCoin()}});
  document.querySelectorAll<HTMLButtonElement>('#cdv [data-cb]').forEach(b=>b.onclick=()=>{if(CD){CD.bar=b.dataset.cb;drawCoin()}});
}
function coinSvg(rows: number[][],mk: [number,string,string][]=[]): string {
  if(rows.length<2)return '';
  // Mum grafiği: yeşil = kapanış açılıştan yüksek, kırmızı = düşük; altta hacim çubukları; sağda fiyat ölçeği
  // pozisyon çizgileri: mumlara yakınsa ölçeğe katılır; çok uzaksa grafiği ezmesin diye kenarda oklu gösterilir
  const rh=Math.max(...rows.map(r=>r[2])),rl=Math.min(...rows.map(r=>r[3])),rs=(rh-rl)||rh*.01||1;
  const mv=(mk||[]).map(m=>m[0]).filter(v=>v>0&&isFinite(v)&&v<=rh+rs*1.5&&v>=rl-rs*1.5);
  const W=340,H=170,VH=26,PW=W-44,n=rows.length,hi=Math.max(rh,...mv),lo=Math.min(rl,...mv),sp=(hi-lo)||1,vmax=Math.max(...rows.map(r=>r[5]))||1;
  const cw=PW/n,y=(v: number)=>4+(hi-v)/sp*(H-VH-12),dec=hi>=10000?1:hi>=100?2:hi>=1?4:Math.min(8,3-Math.floor(Math.log10(hi||1)));
  let g='';const ly0=y(rows[n-1][4]);
  for(let k=0;k<=3;k++){const v=lo+sp*k/3,yy=y(v);if(Math.abs(yy-ly0)<11){g+=`<line x1="0" x2="${PW}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}" class="gl"/>`;continue}g+=`<line x1="0" x2="${PW}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}" class="gl"/><text x="${PW+4}" y="${(yy+3).toFixed(1)}" class="gt">${nf(v,dec)}</text>`}
  const c=rows.map((r,i)=>{const [,o,h,l,cl,v]=r,up=cl>=o,x=i*cw+cw/2,bw=Math.max(1.2,cw*.62),t=y(Math.max(o,cl)),bh=Math.max(1,Math.abs(y(o)-y(cl))),col=up?'#178A5B':'#C9473F',vh=v/vmax*VH;
    return `<line x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${y(h).toFixed(1)}" y2="${y(l).toFixed(1)}" stroke="${col}" stroke-width="1"/><rect x="${(x-bw/2).toFixed(1)}" y="${t.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" fill="${col}" rx=".6"/><rect x="${(x-bw/2).toFixed(1)}" y="${(H-vh).toFixed(1)}" width="${bw.toFixed(1)}" height="${vh.toFixed(1)}" fill="${col}" opacity=".25"/>`}).join('');
  const last=rows[n-1][4],ly=y(last),lc=last>=rows[n-1][1]?'#178A5B':'#C9473F';
  const mm=(mk||[]).filter(m=>m[0]>0&&isFinite(m[0])).map(([v,l,col],i)=>{const out=v>hi?'↑':v<lo?'↓':'',yy=Math.max(4,Math.min(H-VH-8,y(v))).toFixed(1),tx=3+i*98;
    return `<line x1="0" x2="${PW}" y1="${yy}" y2="${yy}" stroke="${col}" stroke-dasharray="5 3" stroke-width="1"${out?' opacity=".5"':''}/><text x="${tx}" y="${(+yy+(+yy<14?10:-3)).toFixed(1)}" class="gm" fill="${col}">${out}${l} ${nf(v,dec)}</text>`}).join('');
  return `<svg class="cdc" viewBox="0 0 ${W} ${H}">${g}${c}${mm}<line x1="0" x2="${PW}" y1="${ly.toFixed(1)}" y2="${ly.toFixed(1)}" stroke="${lc}" stroke-dasharray="3 3" stroke-width=".8"/><rect x="${PW+1}" y="${(ly-7).toFixed(1)}" width="43" height="14" rx="3" fill="${lc}"/><text x="${PW+4}" y="${(ly+3.5).toFixed(1)}" class="gp">${nf(last,dec)}</text></svg>`;
}
document.addEventListener('click',e=>{
  const el=(e.target as HTMLElement).closest('.row');if(!el||Date.now()-swJust<400||(e.target as HTMLElement).closest('button,a,.swb'))return;
  if(el.closest('.swr.open'))return;
  const c=el.querySelector<HTMLElement>('[data-coin]');if(!c)return;
  const pf=(v: number)=>nf(v,v>=100?2:v>=1?4:Math.min(8,2-Math.floor(Math.log10(v||1))));
  if(el.closest('#denv')){const b=sym(c.dataset.coin),p: any=(((S as any)?.denr?.positions)||[]).find((x: any)=>x.sym===b);
    openCoin(c.dataset.coin,'sw',p?[[+p.entry,'Giriş','#3B6FD8'],[+p.stop,'Stop','#C9473F'],...(p.tp!=null?[[+p.tp,'Hedef','#178A5B'] as [number,string,string]]:[])]:[],
      p?[['Pozisyon',`${p.side} ${p.lev||''}x · teminat ${U(+p.margin||0,2)}`],['Kâr/zarar',`${p.pnl<0?'−':'+'}${U(Math.abs(+p.pnl||0),2)}${pTL(+p.pnl||0)}`]]:undefined,p?['Ekle',()=>openDnAdd(b)]:undefined);return}
  if(el.closest('#futBody,#viopBody')){const b=sym(c.dataset.coin),p: any=(((S as any)?.levr?.positions)||[]).find((x: any)=>x.sym===b);
    openCoin(c.dataset.coin,'sw',p?[[+p.entry,'Giriş','#3B6FD8'],[+p.stop,'Stop','#C9473F'],[+p.tp,'Hedef','#178A5B']]:[],
      p?[['Pozisyon',`${p.side} ${p.lev||''}x · teminat ${U(+p.margin||0,2)}`],['Kâr/zarar',`${p.pnl<0?'−':'+'}${U(Math.abs(+p.pnl||0),2)}`]]:undefined,p?['Ekle',()=>openLevAdd(b)]:undefined);return}
  if(el.closest('#gspotBody')){const gs: any=(orig||S?.settings as any)?.gspot||{},G: any=(S as any)?.gspotr||(S as any)?.gspot;
    const p: any=((G?.positions)||[]).find((x: any)=>x.inst===c.dataset.coin),tp=+(gs.lot_tp_pct??3.5)/100;
    openCoin(c.dataset.coin,'g',p?[[+p.avg,'Alış ort.','#3B6FD8'],[+p.avg*(1+tp),'Kâr al','#178A5B']]:[],
      p?[['Botta',`${p.lots||1} kademe · maliyet ${U(+p.cost||0,2)}`],['Kâr/zarar',`${p.pnl<0?'−':'+'}${U(Math.abs(+p.pnl||0),2)} · ort. ${pf(+p.avg||0)}`]]:undefined);return}
  openCoin(c.dataset.coin);
});

/* ---------- Bölümler: Spot (OKX TR botu), Global spot, Futures (kaldıraç masası), Kasalar — her biri ayrı ekranda ---------- */
let VIEW='home';
/** Tam ekran bir pencere (ayarlar, geçmiş, ajan masası) açılınca bölümler ve sekmeler gizlenir; kapanınca kalınan bölüme dönülür */
let ovN=0; // art arda iki pencere (ör. Kurallar kapanıp Ayarlar açılırken) bölüm ekranı alttan görünmesin
const VID: Record<string,string>={home:'homev',spot:'mainv',gspot:'gspotv',fut:'futv',kasa:'kasav',viop:'viopv',meme:'memev'};
/** Pencere kapanırken kalınan masa AYNI karede açılır; `mainv`ye elle `hidden` yazma (bir kare Spot görünüyordu) */
function mainShow(on: boolean){document.getElementById('mainv').hidden=true;if(!on)document.getElementById(isGuest()?'homev':VID[VIEW]||'homev').hidden=false}
function overlayView(on: boolean){const n0=++ovN;setTimeout(fitGuard,200);setTimeout(ofBar,0);document.getElementById('deck').hidden=on;if(on)document.getElementById('ovw').hidden=true;else setTimeout(renderOverview,0);for(const id of ['futv','kasav','homev','gspotv','viopv','memev'])document.getElementById(id).hidden=true;
  if(!on)setTimeout(()=>{if(n0===ovN)showView(VIEW)},0)}
function showView(v: string){
  if(scrollY)scrollTo(0,0); // düzen henüz geçerliyken: sonra yapılırsa tarayıcı bütün sayfayı iki kez ölçer
  if(isGuest())v='home'; // misafirde tek ekran (özet)
  VIEW=v;
  for(const [k,id] of Object.entries(VID))document.getElementById(id).hidden=k!==v;
  document.querySelectorAll<HTMLElement>('#deck button').forEach(b=>b.classList.toggle('on',b.dataset.v===v));
  if(S)render();navSave();ofBar();
}
document.querySelectorAll<HTMLElement>('#deck button').forEach(b=>b.onclick=()=>{
  if(isGuest()){const r=document.querySelector<HTMLElement>(`#guestBody [data-gd="${b.dataset.v}"]`);(r||document.getElementById('guestv')).scrollIntoView({block:r?'center':'start'});return} // misafir: sekmeler durum kutusudur
  OF_RET=false;showView(b.dataset.v)}); // alt sekmeye dokunmak ofisten ayrılmaktır
document.addEventListener('click',e=>{const g=(e.target as HTMLElement).closest<HTMLElement>('.pgo[data-v]');if(g)showView(g.dataset.v)}); // Futures › Hisse bağlantısı
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('[data-sett]') as HTMLElement;if(b)openSettingsTab(b.dataset.sett)});
function renderDeck(){
  if(!S||isGuest())return;jobWatch();deckTabs();
  renderOverview();
  if(VIEW==='home')renderHome();
  if(VIEW==='fut'&&!swDrag){const b=document.getElementById('futBody');setH(b,renderLevR()||`<div class="empty">${ic('i-layers')}<div>Kaldıraç masası verisi bekleniyor</div></div>`+dnEntry())}
  if(VIEW==='gspot'&&!swDrag){const b=document.getElementById('gspotBody');setH(b,renderGspot())}
  if(typeof hsDraw==='function')hsDraw(); // Hisse sekmesi (src/hisse.ts): sekme yazısı ve açıksa ekranı
  if(typeof mmDraw==='function')mmDraw(); // Simya sekmesi (src/meme.ts)
}
/** Alt sekmelerdeki tutarlar: bütün sekmelerde masadaki para yazar */
/** Futures kasasının anlık kripto / hisse ayrımı: her tarafın açık pozisyonları (teminat + kâr/zarar) artı boştaki
 *  paranın kendi payı (hisse payı oranında). İkisinin toplamı masanın anlık değeri; kâr/zarar her tarafa ayrı yansır. */
let OV_ALL: number = NaN;
/** Sembol hisse mi (Hisse sekmesinin dosyası yüklenmemişse hayır) */
const isStk = (s: any): boolean => typeof hsIsStock === 'function' && hsIsStock(String(s || ''));
/** Botun alım kapısı (engine.gate_why) → Spot kutusundaki kısa sebep */
const GATE_TR: Record<string, string> = {piyasa: 'piyasa kapalı', hacim: 'hacim düşük', ucret: 'ücret yüksek', haber: 'haber yasağı', esitleme: 'eşitleme', strateji: 'strateji'};
/** Masa rozeti: hisse vadelisi işlemleri Futures hesabında açılır ama kendi adı ve rengiyle (HS) ayrılır */
const ftDk = (s: any): string => isStk(s) ? '<i class="dk hs">HS</i>' : '<i class="dk fu">FT</i>'; // "fu": akıştaki .ft (not rozeti) sınıfıyla karışmasın
/** Futures kâr/zararının kripto / hisse ayrımı: hisse = hisselerin gerçekleşen + açık kâr/zararı, kripto = kalan (toplam değişmez) */
/** 1.210.0: Masanın TEK toplam kâr/zararı; Özet, sekmeler, Masalar, Ajan masası ve Sonuçlar hep bunu yazar (yeni yerde kendin hesaplama).
 *  Kapanan işlemler botun kalıcı defterinden (S.pnl: geçmiş silinse, bütçe eşleştirilse ya da masa yeniden başlatılsa da durur) + açık pozisyonlar.
 *  Global'de defterden önceki satışlar masanın kendi toplamındadır. Spot TL, diğerleri USDT. Veri yoksa null. */
const ledR = (k: string): any => {const P: any = (S as any)?.pnl || {}, v = P[k], t = P[k === 'spot' ? 'trend_tr' : k === 'global' ? 'trend_gl' : '']; // trend avcısının satışı masanın kendi satışıdır
  if (!(+t?.n > 0)) return v && +v.n > 0 ? v : null; const f = (q: string) => (+v?.[q] || 0) + (+t[q] || 0); return {n: f('n'), win: f('win'), pnl: f('pnl')}};
const sumPl = (a: any[]): number => (a || []).reduce((t: number, p: any) => t + (+p.pnl || 0), 0);
function deskNet(k: string): number | null {
  if (k === 'spot') {const x: any = S?.strategies?.live; if (!x || x.locked) return null; const L = ledR('spot'), eq = liveEquity(x); if (!L) return eq - spotBase(x);
    return +L.pnl + sumPl(x.positions) + spotMove(x)} // açık pozisyonlar canlı fiyatla (botun son yazdığından bu yana değişim)
  if (k === 'global') {const G: any = liveG((S as any)?.gspotr); return G ? +G.pnl || 0 : null}
  if (k === 'fut' || k === 'hisse') {const R: any = liveF((S as any)?.levr); if (!R) return null; const h = k === 'hisse', f = (s: any) => isStk(s) === h, L = ledR(k), any = ledR('fut') || ledR('hisse');
    const cs: any[] = (R.coins || []).filter((c: any) => f(String(c.inst || '').split('-')[0])), old = (R.coins || []).length ? cs.reduce((a: number, c: any) => a + (+c.realized || 0), 0) : sumPl((R.trades || []).filter((t: any) => f(t.sym)));
    return (any ? +L?.pnl || 0 : old) + sumPl((R.positions || []).filter((p: any) => f(p.sym)))}
  if (k === 'simya') {const M: any = typeof mmR === 'function' && !(typeof mmLocked === 'function' && mmLocked()) ? mmR() : null; if (!M) return null; const L = ledR('simya');
    return (L ? +L.pnl : ((M.coins || []) as any[]).reduce((a, c) => a + (+c.realized || 0), 0)) + ((M.positions || []) as any[]).reduce((a, p) => a + mmPl(p), 0)}
  if (k === 'trend') {const P: any = (S as any)?.pnl || {}, r = +((S as any)?.xfer?.usdtry || USDTTRY || 0) || 0; return (+P.trend_gl?.pnl || 0) + (r ? (+P.trend_tr?.pnl || 0) / r : 0)} // USDT; Spot ve Global'in içinde
  if (k === 'atilim') {const D: any = (S as any)?.denr; return D ? (+D.total || 0) + (+D.upl || 0) : null}
  return null;
}
/** Bütün masaların toplam kâr/zararı (USDT); veri ya da kur yoksa NaN. Özet kartı ve Özet sekmesi aynı sayıyı yazar, Özet hiç açılmasa da */
function allNet(): number {
  const sp: any = S?.strategies?.live, r = +((S as any)?.xfer?.usdtry || USDTTRY || 0);
  return !sp || sp.locked || !r ? NaN : (deskNet('spot') || 0) / r + ['global', 'fut', 'hisse', 'simya', 'atilim'].reduce((a, k) => a + (deskNet(k) || 0), 0);
}
function futPnlSplit(): [number, number] {return [deskNet('fut') || 0, deskNet('hisse') || 0]}
/** Bot notundaki kâr/zarar tutarı (sayı): yeni yazım "+0,32 USDT" / "−0,72 USDT", eski kayıt "+0.32$" / "-0.72$"; yoksa 0 */
const notePnl = (t: string): number => {const m = /([+\-−][\d.]*\d[.,]\d+)\s?(?:\$|USDT)/.exec(String(t)); if (!m) return 0;
  const s = m[1].replace('−', '-'); return +(s.includes(',') ? s.replace(/\./g, '').replace(',', '.') : s) || 0}; // "−1.240,55": nokta binlik ayırıcıdır
/** Bot notundaki sayı ve tutar yazımı: "$1.52" → "1,52 USDT", "%-1,85" → "−%1,85" */
const noteNum = (t: string): string => ut(String(t).replace(/(\d)\.(\d)/g, '$1,$2')).replace(/%-(\d[\d.,]*)/g, '−%$1').replace(/%\+(\d[\d.,]*)/g, '+%$1');
function futSplit(): [number, number] {const R: any = liveF((S as any)?.levr); if (!R) return [0, 0];
  const hp = typeof hsPct === 'function' ? hsPct() : 0, eq = +R.equity || 0, P = R.positions || [];
  const v = (p: any) => (+p.margin || 0) + (+p.pnl || 0), isS = (p: any) => typeof hsIsStock === 'function' && hsIsStock(p.sym);
  const ph = P.filter(isS).reduce((a: number, p: any) => a + v(p), 0);
  // Botla aynı kese mantığı (kaldirac_gercek._share): hisse kesesi = hisse pozisyonlarının değeri + payından henüz
  // kullanmadığı teminat (kasa × pay − bağlı hisse teminatı). Kalan kripto kesesidir. İkisinin toplamı kasaya eşit.
  if (!hp) return [eq, 0]; const mH = P.filter(isS).reduce((a: number, p: any) => a + (+p.margin || 0), 0);
  const h = Math.min(eq, ph + Math.max(0, eq * hp - mH)); return [Math.max(0, eq - h), h]}
/** Sekme kutusu dar (7 sekme): tutar iki satır (sayı / birim), her sekmede aynı düzen; yazı kesilmez */
function dkTxt(t: string): string {t=String(t);if(t.includes('\n'))return t;
  // sayıyla başlayan tutarda son kelime birimdir (USDT, TL, USDC, $, EUR, İngilizce…): hangisi olursa ikinci satıra iner
  const m=t.match(/^([+\-−]?[$€₺]?\s?\d[\d.,]*(?:\s?(?:bin|milyon|mn|K|M|B))?)[\s\u00a0]+(\S+)$/);return m?dkNum(m[1])+'\n'+m[2]:t+'\n\u00a0'}
/** Sekme kutusundaki sayı en çok ~5 karakter: 100 ve üstünde kuruş yazılmaz, 10.000 ve üstü kısaltılır
 *  (12.345 → 12,3B · 123.456 → 123B · 1.234.567 → 1,2M). Para birimi ne olursa olsun aynı kural; kutular taşmaz. */
function dkNum(n: string): string {
  const mm=n.match(/^([+\-−]?)([$€₺]?\s?)(\d[\d.,]*)$/);if(!mm)return n;
  const v=parseFloat(mm[3].replace(/\./g,'').replace(',','.'));if(!isFinite(v))return n;
  const k=v>=1e6?nf(v/1e6,v>=1e7?0:1)+'M':v>=1e4?nf(v/1e3,v>=1e5?0:1)+'B':v>=10?nf(v,0):mm[3]; // 10 ve üstünde kuruş yok: kutular aynı genişlikte, yazı sıkışmaz
  return mm[1]+mm[2]+k} // tutar olmayan yazıda da iki satır: bütün çerçeveler aynı boyda
function deckTabs(){
  if(!S||isGuest())return;const X: any=(S as any).xfer,sp=S.strategies?.live;
  // son yazılan Türkçe metin saklanır: İngilizcede ekrandaki yazı çevrildiği için ekranla karşılaştırmak her turda yeniden yazdırırdı
  const set=(id: string,t: string)=>{t=dkTxt(t);const e=document.getElementById(id) as any;if(e&&e._t!==t){e.textContent=t;e._t=t}};
  // sekme kutusu dar (7 sekme): binlik tutar kısaltılır (15.507 TL → 15,5B TL), yazı kesilmesin
  const cp=(v: number,u: string)=>{v=+v||0;return nf(v,Math.abs(v)>0.005&&Math.abs(v)<10?2:0)+' '+u}; // kısaltma dkTxt/dkNum'da (bütün sekmelerde aynı)
  if(sp?.locked){set('dkSpot','kilitli');set('dkFut','kilitli');set('dkG','kilitli');set('dkKasa','kilitli');set('dkViop','kilitli');return}
  if(sp&&!sp.locked)set('dkSpot',cp(spotEmpty(sp)?0:liveEquity(sp),'TL')); // boşken de tutar (0 TL): bütün sekmeler aynı düzende // bütün sekmelerde masadaki para yazar
  OV_ALL=allNet();if(isFinite(OV_ALL)){const e=document.getElementById('dkHome') as any,t=dkTxt(sgnU(OV_ALL));if(e&&e._t!==t){e.textContent=t;e._t=t;e.parentElement.classList.toggle('dneg',OV_ALL<0);e.parentElement.classList.toggle('dpos',OV_ALL>0)}} // Özet: toplam kâr/zarar
  {const R2: any=liveF((S as any).levr);set('dkFut',R2?.on?cp(futSplit()[0],'USDT'):'kapalı')}
  // (Futures sekmesi yalnız kripto kısmı; hisse kısmı Hisse sekmesinde, bkz. futSplit)
  {const G2: any=liveG((S as any).gspotr),P2: any=(S as any).gspot,gs2: any=((S?.settings as any)?.gspot)||{};set('dkG',gs2.on===false&&!G2?'kapalı':G2?cp(Math.max(0,gReal(G2)),'USDT'):P2?'hazır\ndeğil':'—')}
  if(X){const a=[X.tr_total,X.g_val,X.kasa?.usd];if(a.every((v: any)=>v!=null))set('dkKasa',cp(a.reduce((x: number,y: number)=>x+y,0)+Math.max(0,kvData().m.tot||0),'USDT'))} // dört kasa (Simya dahil)
}

/** Özet (ana sayfa): toplam varlık kartının altında dört masanın kısa durumu ve bütün masalardan son hareketler.
 *  Spot ekranındaki ayrıntılar burada tekrarlanmaz; bir masaya dokununca kendi ekranı açılır. */
/** Akış satırının ayrıntısı en fazla 60 karakter; kesilirse son tam bölümde biter (sonda yarım kelime ya da tek başına "·" kalmaz) */
function hcut(t: string): string {if(t.length<=60)return t;const c=t.slice(0,60),i=c.lastIndexOf(' · ');return i>12?c.slice(0,i):c.trimEnd()+'…'}
function renderHome(){
  const box=document.getElementById('homeBody');if(!box||!S)return;
  const sp=S.strategies?.live,X: any=(S as any).xfer,R: any=liveF((S as any).levr);
  if(!sp||sp.locked){setH(box,`<div class="empty">${ic('i-lock')}<div>Özeti görmek için Spot sekmesinden kilidi aç</div></div>`);return}
  const usd=(v: number)=>U(v,2),uh=(v: number)=>U(v,2)+(usdTL(v)?`<small class="htl">≈ ${usdTL(v)}</small>`:'');
  const pill=(v: number,t: string)=>{const z=Math.abs(v)<0.005;return `<span class="hp ${z?'z':cls(v)}">${z?'':v>0?'▲ ':'▼ '}${t}</span>`};
  const spP=deskNet('spot')||0,spT=(sp as any).today_pnl??0;
  const hsOn=typeof hsPct==='function'&&hsPct()>0,fs=futSplit(),fpS=futPnlSplit(); // Futures kartı kripto kısmı, Hisse kartı hisse payı (sekmelerle aynı)
  const kAll=X&&[X.tr_total,X.g_val,X.kasa?.usd].every((v: any)=>v!=null)?(+X.tr_total||0)+(+X.g_val||0)+(+X.kasa.usd||0)+Math.max(0,kvData().m.tot||0):null; // Kasalar sekmesindeki "Dört kasa birlikte"
  const desks=[
    ['spot','h1','i-coins','Spot',tl(liveEquity(sp),0),pill(spP,nf(Math.abs(spP),0)+' TL'),deskPill('spot',`${(sp.positions||[]).length} coin`)||['on',`${(sp.positions||[]).length} coin · bugün ${sgn(spT)} TL`]],
    ['gspot','h5','i-globe','Global',(()=>{const G: any=liveG((S as any).gspotr),P: any=(S as any).gspot,gs: any=(S.settings as any)?.gspot||{};return G?uh(gReal(G)):gs&&P?'Hazırlanıyor':'—'})(),
      (()=>{const G: any=liveG((S as any).gspotr),gs: any=(S.settings as any)?.gspot||{};return G&&gs?pill(+G.pnl||0,usd(Math.abs(+G.pnl||0))):''})(),
      (()=>{const G: any=liveG((S as any).gspotr),P: any=(S as any).gspot,gs: any=(S.settings as any)?.gspot||{},X=G;return gs.on===false?['',`kapalı${(G?.positions||[]).length?` · ${G.positions.length} coin`:''}`]:X&&deskShort('global')?deskPill('global',`${(X.positions||[]).length} coin`):X?['on',`${(X.positions||[]).length} coin · ${P?.watch?.length||0} aday`]:['','hazırlanıyor']})()],
    ['fut','h2','i-layers','Futures',R?.on||R?.funded?uh(hsOn?fs[0]:+R.equity||0):'—',R?.funded?pill(fpS[0],usd(Math.abs(fpS[0]))):'',(R?.on||R?.dead)&&deskShort('fut')?deskPill('fut',`${(R.positions||[]).filter((p: any)=>!isStk(p.sym)).length} pozisyon`):R?.on?['on',`${(R.positions||[]).filter((p: any)=>!isStk(p.sym)).length} pozisyon · ${((S as any).lev?.watch||[]).filter((w: any)=>!isStk(w.sym)).length} coin izleniyor`]:['','kapalı']],
    (()=>{const hv: any=typeof hsSet==='function'?hsSet():{on:false,list:[]},hp=(R?.positions||[]).filter((p: any)=>isStk(p.sym)),
      up=hp.reduce((a: number,p: any)=>a+(+p.pnl||0),0);
      // tutar: Futures kasasının hisse payı (sekme ve Toplam varlıktaki Hisse dilimiyle aynı); rozet: hisselerin kâr/zararı
      return ['viop','h6','i-trend','Hisse',hv.on||hp.length?(hsOn?uh(fs[1]):`${sgnU(up)}<small class="htl">açık kâr/zarar</small>`):'—',R?.funded&&(hv.on||hp.length)?pill(fpS[1],usd(Math.abs(fpS[1]))):'',
        !hv.on||R&&!R.on&&!R.dead?['',`kapalı${hp.length?` · ${hp.length} pozisyon`:''}`]:hv.on&&R&&deskShort('hisse')?deskPill('hisse',`${hp.length} pozisyon`):['on',`${hp.length} pozisyon · ${hv.list.length} hisse izleniyor`]]})(),
    (()=>{const v: any=typeof mmSet==='function'?mmSet():{on:false},R2: any=typeof mmR==='function'?mmR():null,lk=typeof mmLocked==='function'&&mmLocked(),ok=R2&&!lk,val=ok?+R2.value||0:0,pp=ok?deskNet('simya')||0:0;
      return ['meme','h7','i-bolt','Simya',ok&&(val>=0.01||v.real)?uh(val):'—',ok?pill(pp,usd(Math.abs(pp))):'',
        !v.on?['','kapalı']:!v.wallet?['pp','cüzdanı bağla']:v.real&&ok&&R2.gate?['',`yeni alım kapalı · ${(R2.positions||[]).length} token`]:v.real&&ok&&!mmState()[2]?['',mmState()[0].toLocaleLowerCase('tr')]:v.real&&ok?['on',`${(R2.positions||[]).length} token · ajanlar avda`]:['','gerçek masa kapalı']]})(),
    ['kasa','h4','i-vault','Kasalar',kAll!=null?uh(kAll):X?.kasa?.usd!=null?uh(+X.kasa.usd):'—','',['on',kAll!=null?`dört kasa birlikte · KASA ${usd(+X.kasa.usd)}`:X?.kasa?.usd!=null?'yalnız KASA':'aktarım']]];
  let h=`${ofEntry()}<h2 class="mh">${ic('i-layers')}Masalar<span class="hsum">dokun, aç</span></h2><div class="hdesk">${desks.map(([v,c,i,n,val,p,[d,st]])=>
    `<button type="button" data-goto="${v}"><span class="hi ${c}">${ic(i as string)}</span>${p}<span class="hn">${n}</span><span class="hv">${val}</span><span class="hs"><i class="${d}"></i>${st}</span></button>`).join('')}</div>${dnEntry(true)}`;
  // son hareketler: spot işlemleri + futures kayıtları, zamana göre
  type F=[number,string,string,string,string,string];const fd: F[]=[];
  for(const t of (sp.recent||[]).slice(0,40)){const sell=t.side==='SAT';fd.push([t.ts,'h1','i-coins',`${sym(t.inst)} ${sell?'satıldı':'alındı'}`,`Spot · ${t.reason||''}`,sell?`<span class="hx ${cls(t.pnl)||'z'}">${sgn(t.pnl)} TL</span>`:`<span class="hx b">${tl(t.amount,0)}</span>`])}
  for(const [ts,k,t] of ((R?.log)||[]).slice(0,40) as [number,string,string][]){if(k!=='buy'&&k!=='exit')continue;const v=notePnl(t);
    const hd0=ut(t).replace(/^GERÇEK\s+/,'').split(' · ')[0],stk=isStk(hd0.split(' ')[1]),hm=/^(AÇ|KAPAT|EKLE|KADEME) ([^\s:]+):?(?: (UZUN|KISA)\b)?/.exec(hd0),
      hw=hm?{'AÇ':'açıldı',EKLE:'eklendi',KADEME:'kademe satıldı',KAPAT:'kapandı'}[hm[1]]:'',hd=hm?`${hm[2]} ${hm[3]?hm[3]+' ':''}${hw}`:hd0;
    fd.push([ts,stk?'h6':'h2',stk?'i-trend':'i-layers',hd,stk?'Hisse':'Futures',k==='exit'?`<span class="hx ${cls(v)||'z'}">${v>=0?'+':'−'}${U(Math.abs(v),2)}</span>`:`<span class="hx b">${hw==='eklendi'?hw:'açıldı'}</span>`])}
  {const G: any=(S as any).gspotr;for(const [ts,k,t] of ((G?.log)||[]).slice(0,40) as [number,string,string][]){if(k!=='buy'&&k!=='exit')continue;const v=notePnl(t);
    fd.push([ts,'h5','i-globe',t.split(' · ')[0].replace(/ (?:\$[\d.]+|[\d.,]+ USDT)$/,'').replace(/^AL /,'').replace(/^SAT /,'')+(k==='buy'?' alındı':' satıldı'),'Global',k==='exit'?`<span class="hx ${cls(v)||'z'}">${v>=0?'+':'−'}${U(Math.abs(v),2)}</span>`:`<span class="hx b">alındı</span>`])}}
  for(const t of ((S as any).memer?.trades||[]).slice(0,40)){const sell=t.side==='SAT',v=+t.pnl||0;
    fd.push([+t.ts,'h4','i-bolt',`${String(t.sym||'').length>30?mmShort(String(t.sym)):String(t.sym||'?')} ${sell?'satıldı':'alındı'}`,'Simya',sell?`<span class="hx ${cls(v)||'z'}">${v>=0?'+':'−'}${U(Math.abs(v),2)}</span>`:`<span class="hx b">${U(+t.usd||0,2)}</span>`])}
  {const D: any=(S as any).denr; // Atılım: açılış / ekleme bot notundan, kapanış ve kademe satışı işlem kaydından
    for(const [ts,k,t] of ((D?.log)||[]) as [number,string,string][]){const m=k==='buy'?/^(AÇ|EKLE) (\S+) (UZUN|KISA)/.exec(t):null;if(!m)continue;const w=m[1]==='AÇ'?'açıldı':'eklendi';fd.push([ts,'h8','i-flag',`${m[2]} ${m[3]} ${w}`,'Atılım',`<span class="hx b">${w}</span>`])}
    for(const t of (D?.trades||[]) as any[]){const v=+t.pnl||0;fd.push([+t.ts,'h8','i-flag',`${t.sym} ${t.side} ${t.part?'kademe satıldı':'kapandı'}`,'Atılım',`<span class="hx ${cls(v)||'z'}">${v>=0?'+':'−'}${U(Math.abs(v),2)}</span>`])}}
  fd.sort((a,b)=>b[0]-a[0]);
  h+=`<h2 class="mh">${ic('i-list')}Son hareketler<span class="hsum">bütün masalar</span></h2><div class="card hfeed">${nBar('hom',fd.length)}${fd.length?nCut('hom',fd).map(([ts,c,i,t,sub,x])=>
    `<div class="hr"><span class="hk hi ${c}">${ic(i)}</span><div class="hm"><b>${String(t).replace(/</g,'&lt;')}</b><small>${ago(ts)} · ${hcut(String(sub)).replace(/</g,'&lt;')}</small></div>${x}</div>`).join(''):`<div class="empty">${ic('i-clock')}<div>Henüz hareket yok</div></div>`}</div>`;
  {const nw=!!(remoteVer&&vcmp(remoteVer.version,APP_VERSION)>0);
   // alt bilgi: küçük M logosu + sürüm rozeti + durum (yeşil güncel / turuncu yeni sürüm); dokununca sürüm ayarları açılır
   h+=`<button type="button" class="fv3${nw?' nw':''}" data-sett="app"><b>Masal</b> v${APP_VERSION} · ${nw?'yeni sürüm hazır: '+remoteVer.version:'güncel'+(remoteVer?.date?' · '+remoteVer.date.split('-').reverse().join('.'):'')}</button>`}
  setH(box,h);
}
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('[data-goto]') as HTMLElement;if(b)showView(b.dataset.goto)});
/** Tek kasa sistemi: masaların "Para gönder / Geri al" düğmeleri Kasalar'ı kaynak ve hedef seçili açar */
function kvGo(f: string,t: string){KV_FROM=f;KV_TO=t;showView('kasa');setTimeout(()=>{const p=document.querySelector('#kasav .kvx');if(p)p.scrollIntoView({block:'start',behavior:'auto'})},60)}
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('[data-kvgo]') as HTMLElement;if(!b)return;const [f,t]=String(b.dataset.kvgo).split('>');kvGo(f,t)});
/** Uzun açıklamalar iki satır görünür; dokununca açılır. Ekran her yenilendiğinde açık olanlar açık kalır (metnin başıyla tanınır). */
const NOPEN=new Set<string>(),NSEL='main .mnote,main .hint,main .catt .car small,main .warn>div,main #nowSec p,main .xw';
const noteKey=(e: Element)=>(e.textContent||'').trim().slice(0,40);
/** Uzun açıklama: tek satır görünür (yarım satır hiç görünmez), sonunda küçük "i"; dokununca tamamı açılır, yeniden dokununca kapanır.
 *  Ekran yenilense de açık olan açık kalır (metnin başıyla tanınır). Düğme ya da bağlantı içeren açıklamaya ve data-tam işaretli önemli uyarıya dokunulmaz. */
function noteWrap(){document.querySelectorAll<HTMLElement>(NSEL).forEach(e=>{
  if(e.dataset.nw||e.dataset.tam||e.querySelector('button,a,input,.ncl'))return;const t=(e.textContent||'').trim();if(t.length<64)return;
  (e as any)._o=e.innerHTML;e.dataset.nw='1';const sp=document.createElement('span');sp.className='ncl';while(e.firstChild)sp.appendChild(e.firstChild);
  e.appendChild(sp);const b=document.createElement('button');b.type='button';b.className='ni';b.setAttribute('aria-label','Ayrıntı');b.textContent='i';e.appendChild(b);
  e.classList.add('nwr');if(NOPEN.has(noteKey(e)))e.classList.add('nopen')})}
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('.nwr') as HTMLElement;if(!b)return;
  if((e.target as HTMLElement).closest('button:not(.ni),a,input'))return;const k=noteKey(b);if(b.classList.toggle('nopen'))NOPEN.add(k);else NOPEN.delete(k)});
/** Ekran değişince fn'i çizimden önce bir kez, aynı karede yeni değişiklik gelirse kare sonunda bir kez daha çalıştırır (fn'in kendi yazdığı sayılmaz) */
function keepUp(fn: ()=>void,o: MutationObserverInit){let t=0,d=false;const mo=new MutationObserver(()=>{if(t){d=true;return}
  fn();mo.takeRecords();t=requestAnimationFrame(()=>{t=0;if(d){d=false;fn();mo.takeRecords()}})});mo.observe(document.body,o)}
keepUp(noteWrap,{childList:true,subtree:true});
/** Son hareketler yığını: ilk üç satır görünür, düğmeyle tamamı açılır (cihazda oturum boyunca kalır) */

/** Ana sayfa üstü: bütün kasaların toplamı ve her masanın kâr/zararı ayrı ayrı (dolar ve TL) */
/** Toplam varlık para birimi (USDT / BTC / TRY) ve gizle-göster: bu cihazda hatırlanır */
let OV_CUR=localStore('masal-ovcur')||'usd',OV_HIDE=localStore('masal-ovhide')==='1';
document.addEventListener('click',e=>{const t=(e.target as HTMLElement).closest?.('[data-ovc],[data-ovh]') as HTMLElement;if(!t)return;
  if(t.dataset.ovc){OV_CUR=t.dataset.ovc;localStore('masal-ovcur',OV_CUR)}else{OV_HIDE=!OV_HIDE;localStore('masal-ovhide',OV_HIDE?'1':'0')}renderOverview()});
/** 1.211.0: "Hiç dokunmasaydım" — masalardaki para kaydın başından beri USDT'de ya da BTC'de dursaydı (botun hesabı: bot/kiyas.py; ekranda ayrıca hesaplama) */
function kiyH(cv: (v: number,d?: number)=>string,hide: boolean,isTl: boolean): string{
  const K: any=(S as any)?.kiyas;if(!K||!K.t0)return '';
  const f=(v: number)=>hide?'••••':(Math.abs(v)<0.005?'':v>0?'+':'−')+cv(Math.abs(v),isTl?0:undefined),c=(v: number)=>hide?'':cls(Math.abs(v)<0.005?0:v);
  const n=+K.net||0,b=+K.btc||0,best=Math.max(n,b,0),t=(l: string,v: number,w: boolean)=>`<span class="kyt${w&&!hide&&best>0.005?' w':''}"><small>${l}</small><b class="${c(v)}">${f(v)}</b></span>`;
  return `<div class="kyk"><div class="kyh"><b>Hiç dokunmasaydım</b><small>masalardaki para · ${dt(+K.t0).split(' ')[0]} sonrası</small></div>
    <div class="kyg">${t('Masal',n,n===best)}${t('USDT dursa',0,false)}${t('BTC alsam',b,b===best&&b!==n)}</div></div>`}
function renderOverview(){
  const el=document.getElementById('ovw');if(!el||!S)return;
  const X: any=(S as any).xfer,sp=S.strategies?.live,R0: any=(S as any).levr,R: any=liveF(R0),r=+(X?.usdtry||USDTTRY||0);
  if(VIEW!=='home'||document.getElementById('deck')?.hidden||!X||!sp||sp.locked||!r){el.hidden=true;return}
  // BTC fiyatı (USD): OKX TR canlı fiyatı TL'den çevrilir; yoksa futures izleme listesindeki fiyat
  const btcTL=+(LP['BTC-USDT']?.last||LP['BTC-TRY']?.last||0),btcUsd=btcTL&&r?btcTL/r:+(((S as any).lev?.watch||[]).find((w: any)=>w.sym==='BTC')?.px||0);
  const cur=OV_CUR==='btc'&&!btcUsd?'usd':OV_CUR;
  /** USD tutarını seçili birimde yazar; gizliyse yıldız */
  const cv=(usd: number,d?: number)=>OV_HIDE?'••••':cur==='try'?tl(usd*r,d??0):cur==='btc'?'₿'+nf(usd/btcUsd,d??(Math.abs(usd/btcUsd)<0.01?6:4)):U(usd,d??2);
  // Global hesap değeri futures ve Global spot masasını birlikte içerir: gerçek Global spot masası ayrı gösterilir
  const GS0: any=(S as any).gspotr,GS: any=liveG(GS0),gE=GS?gReal(GS):0;
  // Global hesap = futures masası + Global spot masası + hiçbir masaya ayrılmamış boş para (ör. yeni gelen aktarım)
  // boştaki para botun kendi rakamlarından (aynı ana ait) hesaplanır; masaların tutarı canlı fiyatla yazılır
  const fE=R?.funded?Math.max(0,+R.equity||0):0,dE=Math.max(0,+(S as any).denr?.equity||0),gFree=Math.max(0,(+X.g_val||0)-dE-(GS0?gReal(GS0):0)-(R0?.funded?Math.max(0,+R0.equity||0):0));
  const parts: [string,string,string,number][]=[['tr','Spot · OKX TR','i-bank',+X.tr_total||0],...(gE?[['gs','Global','i-globe',gE]] as [string,string,string,number][]:[]),...(R?.funded&&gFree>=0.5?[['gb','Global boşta','i-globe',gFree]] as [string,string,string,number][]:[]),['g','Futures · Global','i-layers',R?.funded?fE:Math.max(0,(+X.g_val||0)-gE-dE)],...(dE>=0.01?[['dn','Atılım masası','i-flag',dE]] as [string,string,string,number][]:[])];
  // Hisse payı açıkken Futures'ın o kısmı ayrı görünür (iki kese; toplam değişmez)
  {const hp=typeof hsPct==='function'?hsPct():0,gi=parts.findIndex(p=>p[0]==='g');if(hp>0&&gi>=0&&parts[gi][3]>0){const fs=futSplit(),h=fs[0]+fs[1]>0?parts[gi][3]*fs[1]/(fs[0]+fs[1]):parts[gi][3]*hp;parts[gi]=[...parts[gi].slice(0,3),parts[gi][3]-h] as any;parts.splice(gi+1,0,['hs','Hisse','i-trend',h])}}
  // Simya cüzdanı (Simya masası) borsaların dışında ayrı kese: toplama ve kâr/zarara katılır
  const MR: any=typeof mmR==='function'&&!(typeof mmLocked==='function'&&mmLocked())?mmR():null,mV=MR?Math.max(0,+MR.value||0):0;
  if(mV>=0.01)parts.push(['mm','Simya','i-bolt',mV]);
  parts.push(['k','KASA','i-vault',+X.kasa?.usd||0]);
  const tot=[X.tr_total,X.g_val,X.kasa?.usd].every((v: any)=>v!=null)?parts.reduce((a,p)=>a+p[3],0):null;
  const all=allNet();
  OV_ALL=all; // Özet sekmesinin kutusu: toplam kâr/zarar (bkz. deckTabs)
  
  const sum=Math.max(1,tot||0);
  const second=OV_HIDE||tot==null?'':cur==='try'?U(tot,2):tl(tot*r,0);
  // bugün: Spot (gün başından), Futures (gün başından, bot), Global spot ve Simya (bugün kapanan işlemler)
  const d0=new Date();d0.setHours(0,0,0,0);const t0=d0.getTime();
  const todayClosed=(L: any[])=>(L||[]).reduce((a: number,t: any)=>a+((+t?.ts||0)>=t0&&isFinite(+t?.pnl)&&t.side!=='AL'?+t.pnl:0),0);
  const today=(+(sp as any).today_pnl||0)/r+(+R0?.today||0)+todayClosed(GS0?.trades)+todayClosed(MR?.trades)+todayClosed((S as any).denr?.trades);
  // risk halkası: paranın ne kadarı açık pozisyonda (Spot coinleri, Futures teminatı, Global spot coinleri, Simya tokenleri)
  const inPos=((sp.positions||[]) as any[]).reduce((a,p)=>a+(+p.value||0),0)/r+((R?.positions||[]) as any[]).reduce((a,p)=>a+(+p.margin||0)+(+p.pnl||0),0)
    +((GS?.positions||[]) as any[]).reduce((a,p)=>a+(+p.val||0),0)+((MR?.positions||[]) as any[]).reduce((a,p)=>a+(+p.val||0),0)
    +(((S as any).denr?.positions||[]) as any[]).reduce((a,p)=>a+(+p.margin||0)+(+p.pnl||0),0);
  const rk=tot?Math.max(0,Math.min(100,inPos/sum*100)):0,C=2*Math.PI*16,rc=rk<40?'lo':rk<70?'md':'hi';
  setH(el,`<div class="ob ov2"><div class="oh">${ic('i-wallet')}<b>Toplam varlık</b>
      <div class="ocur">${[['usd','USDT'],['btc','BTC'],['try','TRY']].map(([k,n])=>`<button type="button" data-ovc="${k}" class="${cur===k?'on':''}">${n}</button>`).join('')}</div>
      <button type="button" class="oeye" data-ovh="1" aria-label="${OV_HIDE?'Tutarları göster':'Tutarları gizle'}">${ic(OV_HIDE?'i-lock':'i-eye')}</button></div>
    <div class="dbr"><div class="obig"><div><strong>${tot!=null?cv(tot):'—'}</strong><small>${second}</small></div></div>
      <div class="ring"><svg viewBox="0 0 40 40"><circle class="bg" cx="20" cy="20" r="16"/><circle class="fg ${rk<0.5?'z':rc}" cx="20" cy="20" r="16" stroke-dasharray="${(rk/100*C).toFixed(1)} ${C.toFixed(1)}"/></svg>
        <span>%${nf(rk,0)}<small>pozisyonda</small></span></div></div>
    <div class="dbp">
      <span class="ov2p ${OV_HIDE?'':cls(today)}">${OV_HIDE?'••••':(Math.abs(today)<0.005?'':today>0?'▲ ':'▼ ')+cv(Math.abs(today),cur==='try'?0:undefined)}<small>bugün</small></span>
      <span class="ov2p ${OV_HIDE?'':cls(all)}">${OV_HIDE?'••••':(Math.abs(all)<0.005?'':all>0?'▲ ':'▼ ')+cv(Math.abs(all),cur==='try'?0:undefined)}<small>kayıtlı kâr/zarar</small></span></div>
    <div class="kvbar">${(()=>{const D=kvData();return KVS.map(k=>`<i class="c-${k}" style="flex:${Math.max(0,D[k].tot||0).toFixed(2)} 1 0"></i>`).join('')})()}</div>
    ${kvCards('',OV_HIDE)}
    ${kiyH(cv,OV_HIDE,cur==='try')}
    ${syncAllH()}</div>`);
  {const b=document.getElementById('syncAll');if(b)b.onclick=()=>syncAll()}
  el.hidden=false;
}
const ICON_BAD = new Set<string>(), ICON_OK = new Set<string>();
// Coinin hangi paritede alınıp satıldığını gösteren küçük etiket (TRY, USDT, USDC, EUR)
function pq(inst: string): string {const q=String(inst).split('-')[1]||'';return q?`<span class="pq q-${q}">${q}</span>`:''}
/** Simge kutusundaki yazı: 5 harfe kadar adın tamamı, uzun adda yalnız baş harf (ad yanında tam yazar; yarım ad yazılmaz) */
function coinTag(s: string): string {const c=[...String(s||'').replace(/[^\p{L}\p{N}]/gu,'').toUpperCase()];return !c.length?'?':c.length<=5?c.join(''):c[0]}
function cico(inst: string, side?: Side, loss?: boolean): string {
  const raw=String(inst??''),b=sym(raw),t=escH(coinTag(b)),lc=b.toLowerCase().replace(/[^a-z0-9]/g,'');
  // Simge adresi ve olayı yalnız harf/rakam: kara liste veya dış veri satır içi koda dönüşemez
  const img=!lc||ICON_BAD.has(lc)?'':`<img class="${ICON_OK.has(lc)?'ok':''}" src="https://static.okx.com/cdn/oksupport/asset/currency/icon/${lc}.png" alt="" data-ico="${lc}">`;
  const sd=side?`<i class="sd ${side==='SAT'?'sat'+(loss?' l':''):'al'}">${side}</i>`:'';
  return `<div class="coin${coinTag(b).length>3?' sm':''}${coinTag(b).length>4?' c5':''}" data-coin="${escH(raw)}">${t}${img}${sd}</div>`}
document.addEventListener('load',ev=>{const im=ev.target as HTMLImageElement;if(!im?.dataset?.ico)return;ICON_OK.add(im.dataset.ico);im.classList.add('ok')},true);
document.addEventListener('error',ev=>{const im=ev.target as HTMLImageElement;if(!im?.dataset?.ico)return;ICON_BAD.add(im.dataset.ico);im.remove()},true);
/** Spot favorileri: kapanan satışlarda en çok kâr getiren 5 coin (yalnız toplamda kârda olanlar) */
const spotFav=(x: any): string[]=>(x?.coins||[]).filter((c: any)=>c.realized>0.005).sort((a: any,b: any)=>b.realized-a.realized).slice(0,5).map((c: any)=>c.inst);
function renderCoins(x){
  const box=document.getElementById('coins'),sumEl=document.getElementById('coinSum');
  const list=(x.coins||[]).map(c=>{const cur=c.open_qty?sellPrice(c.inst,c.price):0,op=c.open_qty?c.open_qty*cur-c.open_cost:0;return {...c,op,tot:c.realized+op}}).sort((a,b)=>b.tot-a.tot);
  if(!list.length){setH(box,`<div class="empty">${ic('i-coins')}<div>Henüz işlem yok; ilk alımdan sonra her coin burada ayrı görünür.</div></div>`);setT(sumEl,'');return}
  const T=list.reduce((a,c)=>a+c.tot,0);setT(sumEl,sgn(T)+' TL','hsum '+cls(T));
  const fav=new Set(spotFav(x)),ban=new Set(banAll(orig||S?.settings));
  setH(box,list.map(c=>{const parts=[];
    if(c.sells)parts.push(`${c.sells} satış`);else parts.push(`${c.buys} alım`);
    if(c.bought)parts.push(tl(c.bought,0)+' alındı');
    // sağ alt kısa: kapandı / elde / açıktaki kâr-zarar (sağ sütun dar kalsın, sol satır bölünmesin)
    const det=c.open_qty?(c.sells?`açıkta ${sgn(c.op)}`:'elde'):'kapandı';
    return `<div class="row">${cico(c.inst)}
      <div class="mid"><b>${sym(c.inst)}${pq(c.inst)}${fav.has(c.inst)?`<i class="fst" title="Favori">${ic('i-star')}</i>`:''}${ban.has(banKey(c.inst))?'<em class="lk wn in">KARA LİSTE</em>':''}</b><span>${parts.join(' · ')}</span></div>
      <div class="end"><span class="pill lg ${cls(c.tot)||'z'}"><i>${c.tot>=0?'▲':'▼'}</i>${nf(Math.abs(c.tot))} TL</span><span class="est">${det}</span></div></div>`}).join(''));clipList('coins',5);
}
// Satırı sola kaydırınca "Sat" düğmesi çıkar (sadece gerçek hesapta). Kaydırılırken liste yenilenmez.
let swOpen='',swDrag=false,swJust=0;const SELLING:Record<string,number>={},BUYING:Record<string,{t:number,n:number}>={};
function renderPositions(x){
  if(swDrag)return;
  const pos=x.positions,ps=document.getElementById('posSum'),canSell=sel==='live'&&!!x.armed;
  for(const k in SELLING)if(!pos.some(p=>p.inst===k))delete SELLING[k]; // satıldı: "Satılıyor" kalksın
  for(const k in BUYING){const p0: any=pos.find(p=>p.inst===k);if(p0&&(p0.lots||1)>BUYING[k].n)delete BUYING[k]} // alındı: "Alınıyor" kalksın
  {const T=pos.reduce((a,p)=>a+p.qty*sellPrice(p.inst,p.price)-p.cost,0);setT(ps,pos.length?`${pos.length} coin · ${sgn(T)} TL`:'','hsum '+cls(T))}
  const fr=freshFx('sp'+sel,pos.map(p=>p.inst));
  setH(document.getElementById('positions'),pos.length?pos.map(p=>{const cur=sellPrice(p.inst,p.price),val=p.qty*cur,pl=val-p.cost,plp=(val/p.cost-1)*100;
    const prot=p.protected===true?`<span class="shd" title="Borsa korumalı">${ic('i-shield')}</span>`:p.protected===false?`<span class="shd no" title="Koruma bekliyor">${ic('i-shield')}</span>`:'';
    let rng='';
    if(p.tp&&p.sl&&p.tp>p.sl){const lg=(px(p.sl)+px(p.tp)).length>14,k=v=>Math.max(0,Math.min(100,(v-p.sl)/(p.tp-p.sl)*100));
      rng=`<div class="rng"><i class="av" style="left:${k(p.avg).toFixed(1)}%"></i><i class="mk ${cls(pl)}" style="left:${k(cur).toFixed(1)}%"></i></div>
        <div class="rngl"><em class="dn">${lg?'Zarar':'Zarar durdur'} ${px(p.sl)}</em><em class="up">${lg?'Kâr':'Kâr al'} ${px(p.tp)}</em></div>`}
    const row=`<div class="row pos${canSell?' swc':''}">${cico(p.inst)}
      <div class="mid"><b><span class="sy">${sym(p.inst)}</span>${pq(p.inst)}${prot}${p.lots>1?`<i class="kd">${p.lots} kademe</i>`:''}${(p as any).hand?`<i class="kd hd">borsadan alındı</i>`:''}</b><span>Alış ${px(p.avg)} → satış ${px(cur)}<br>${ago(p.since)} alındı${(p as any).est?' · maliyet katılma anı fiyatı':''}${volTxt(p.inst)?` · hacim ${volTxt(p.inst)}`:''}</span>${rng}</div>
      <div class="end"><b>${tl(val,0)}</b>${SELLING[p.inst]?`<span class="sellst"><i class="spn"></i>Satılıyor</span>`:`<span class="pill ${cls(pl)||'z'}"><i>${pl>=0?'▲':'▼'}</i>${nf(Math.abs(pl))} TL</span><span class="est ${cls(pl)}">${spc(plp)}</span>`}</div></div>`;
    return canSell?`<div class="swr${swOpen===p.inst?' open':''}${SELLING[p.inst]?' busy':''}" data-i="${p.inst}"${fr(p.inst)}><button class="swb" data-sell="${p.inst}">${ic('i-sell')}${SELLING[p.inst]?'Satılıyor':'Sat'}</button>${row}</div>`:row}).join('')
    :`<div class="empty">${ic('i-box')}<div>Şu an açık pozisyon yok</div></div>`);
}
/** Sola kaydırınca düğme açılan satırlar (Elimdeki coinler: Sat · Alıma yakın coinler: Al) — tek davranış */
/** Kaydırma yeni bittiyse ya da kutu açıksa (Al düğmesi görünürken) dokunuş grafik açmasın: önce kutu kapanır */
const swBusy=(t: HTMLElement)=>Date.now()-swJust<400||!!t.closest('#now,#gspotBody,#futBody')?.querySelector('.swr.open');
/** Satır işlemi (sat / kapat / al / çıkar): satır sola kaydırılınca ALTINDAN ince renkli şerit açılır (Vazgeç + işlem).
 * Şerit satırın içinde, akışta durur: hiçbir yazının üstüne binmez, satır kendi düzeninde aşağı uzar. İşlem düğmesi
 * satırdaki gizli .swb'yi tetikler (eski işleyiciler aynen çalışır). Satırlar yenilense de şerit yeniden eklenir. */
function swipeBox(box: HTMLElement, act: (b: HTMLElement)=>void){let sx=0,sy=0,el:HTMLElement=null,dx=0,lock='';
  if(!box)return;
  const strip=(w:HTMLElement)=>{const b=w.querySelector<HTMLElement>(':scope>.swb');if(!b||w.querySelector(':scope>.swst'))return;
    const sy=(w.querySelector('.sy')?.textContent||'').trim(),d=document.createElement('div');d.className='swst'+(b.classList.contains('buy')?' buy':'');
    d.innerHTML=`<div><div class="swbar">${sy?`<span class="swq">${escH(sy)}</span>`:''}<button type="button" class="swx">${ic('i-back')}Vazgeç</button><button type="button" class="swgo">${b.innerHTML}</button></div></div>`;w.appendChild(d)};
  const all=()=>box.querySelectorAll<HTMLElement>('.swr').forEach(strip);
  all();new MutationObserver(()=>all()).observe(box,{childList:true,subtree:true});
  const start=(x,y,t)=>{const w=(t as HTMLElement).closest<HTMLElement>('.swr');if(!w||(t as HTMLElement).closest('.swst'))return;el=w;sx=x;sy=y;dx=0;lock='';swDrag=true;w.classList.add('drag')};
  const move=(x,y,ev)=>{if(!el)return;const ddx=x-sx,ddy=y-sy;if(!lock)lock=Math.abs(ddx)>8&&Math.abs(ddx)>Math.abs(ddy)?'x':(Math.abs(ddy)>8?'y':'');
    if(lock!=='x')return;ev.preventDefault?.();swDrag=true;el.classList.add('sx');dx=ddx;
    const c=el.querySelector<HTMLElement>(':scope>.swc');if(c)c.style.transform=`translateX(${Math.max(-28,Math.min(0,dx/3))}px)`}; // küçük geri bildirim, bırakınca yerine döner
  const end=()=>{if(!el){swDrag=false;return}const c=el.querySelector<HTMLElement>(':scope>.swc');if(c)c.style.transform='';el.classList.remove('drag','sx');
    if(lock==='x'){const was=el.classList.contains('open');swOpen=dx<-44?el.dataset.i:dx>44&&was?'':swOpen===el.dataset.i&&!was?'':swOpen;
      box.querySelectorAll<HTMLElement>('.swr').forEach(w=>w.classList.toggle('open',w.dataset.i===swOpen))}
    if(lock==='x')swJust=Date.now();el=null;swDrag=false;lock=''};
  box.addEventListener('touchstart',e=>start(e.touches[0].clientX,e.touches[0].clientY,e.target),{passive:true});
  box.addEventListener('touchmove',e=>move(e.touches[0].clientX,e.touches[0].clientY,e),{passive:false});
  box.addEventListener('touchend',end);box.addEventListener('touchcancel',end);
  box.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse')start(e.clientX,e.clientY,e.target)});
  box.addEventListener('pointermove',e=>{if(e.pointerType==='mouse'&&e.buttons)move(e.clientX,e.clientY,e)});
  window.addEventListener('pointerup',e=>{if(e.pointerType==='mouse')end()});
  box.addEventListener('click',e=>{const t=e.target as HTMLElement,w=t.closest<HTMLElement>('.swr');
    if(t.closest('.swgo')&&w){e.stopPropagation();const b=w.querySelector<HTMLElement>(':scope>.swb');if(b)b.dispatchEvent(new MouseEvent('click',{bubbles:true}));return} // gizli düğmenin tıklaması: kutunun ve masa komutlarının işleyicileri bir kez çalışır
    if(t.closest('.swx')){e.stopPropagation();swOpen='';box.querySelectorAll('.swr.open').forEach(x=>x.classList.remove('open'));return}
    if(t.closest('.swb')){act(t.closest<HTMLElement>('.swb'));return}
    if(Date.now()-swJust<400)return; // kaydırmanın bıraktığı tıklama satırı kapatmasın
    if(swOpen&&!t.closest('.swr.open .swst')){swOpen='';box.querySelectorAll('.swr.open').forEach(x=>x.classList.remove('open'))}});
}
swipeBox(document.getElementById('positions'),b=>sellCoin(b.dataset.sell));
document.getElementById('now').addEventListener('click',e=>{const t=(e.target as HTMLElement).closest<HTMLElement>('[data-sb]');if(!t||swBusy(t))return;
  const i=t.dataset.sb,w: any=NOWX?.watch,it: any=(w?.items||[]).find((x: any)=>x.i===i);
  const cur=it?livePrice(i,it.p):0,g=it?(cur/it.t-1)*100:0;
  openCoin(i,'tr',[],it?[['Alım seviyesi',`${px(+it.t)} TL`],['Durum',it.f?'Düşüş filtresinde · bekliyor':g<=0?`Alım seviyesinin %${nf(-g,1)} altında`:`Alım seviyesine %${nf(g,1)}`]]:undefined,['Elle al',()=>openBuy(i)])});
swipeBox(document.getElementById('gspotBody'),b=>{if(b.dataset.nb)openGBuy(b.dataset.nb)}); // Global: "Sat" masa komutu (data-desk), aday kutusunda "Al"
swipeBox(document.getElementById('memeBody'),b=>{if(b.dataset.sell)mmSell(b.dataset.sell)}); // Simya: sola kaydır → Sat
swipeBox(document.getElementById('viopBody'),()=>{});
// Pozisyona elle ekleme: satırdaki görünür "Ekle" düğmesi (Futures ve Hisse); satıra dokunmak grafiği açmaya devam eder
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest<HTMLElement>('.ladd');if(!b)return;e.preventDefault();e.stopPropagation();if(b.dataset.mm!=null){if(typeof mmBuy==='function')mmBuy(b.dataset.mm)}else if(b.dataset.g)openGBuy(b.dataset.g);else if(b.dataset.dnadd)openDnAdd(b.dataset.dnadd);else openLevAdd(b.dataset.add||'')},true); // Hisse: Kapat masa komutu (data-desk), satırın kendi düğmesi
swipeBox(document.getElementById('denv'), b => {if (b.dataset.dnclose && typeof openDnClose === 'function') openDnClose(b.dataset.dnclose)}); // Atılım: Kapat önce onay sayfası
swipeBox(document.getElementById('futBody'),b=>{if(b.dataset.nb)openLevOpen(b.dataset.nb,+b.dataset.ls||1)}); // Futures: "Kapat" masa komutu (data-desk), izlenen coinde "Aç"
swipeBox(document.getElementById('now'),b=>{if(b.dataset.nb)openBuy(b.dataset.nb)}); // Spot adayları: sola kaydır → Al
swipeBox(document.getElementById('setForm'),b=>{const d=BAN_DESK[STAB],v=b.dataset.unban;if(!d||v==null)return;banSet(draft,banKey(v),false);swOpen='';renderForm()});
// Tek coini sat: ayarlar.json'a satış isteği yazılır, bot ~5 sn içinde piyasa fiyatından satar
async function sellCoin(inst: string){
  if(SELLING[inst])return;fastWatch();
  if(!token){toast('Satmak için önce Ayarlar\'dan GitHub bağlantısını kur');return}
  SELLING[inst]=Date.now();swOpen='';if(S)render();
  // Az önce başka bir coin için istek verildiyse o da listede kalsın (arka arkaya iki satış birbirini silmesin)
  let req: any=null;
  const ok=await cloudPatch((o: any,remote)=>{if(remote){const p=o.sell,keep:string[]=p&&Date.now()-(p.ts||0)<90000?(p.insts||[]):[];req={ts:Date.now(),insts:[...new Set([...keep,inst])]}}
    if(req)o.sell=req},'Uygulamadan satış: '+inst);
  if(!ok){delete SELLING[inst];if(S)render();toast('Satış isteği gönderilemedi, tekrar dene',patchWhy());return}
  toast(`${sym(inst)} satış isteği gönderildi; bot birkaç saniye içinde satar.`);
  // coin listeden düşünce "Satılıyor" kendiliğinden kalkar (renderPositions); 2 dakikada satılmazsa düğme geri gelir
  const t0=SELLING[inst];setTimeout(()=>{if(SELLING[inst]===t0){delete SELLING[inst];if(S)render()}},120000);
}

/** Elle alım: "Alıma en yakın coinler"de satırı sola kaydır → Al. Tutar varsayılanı botun sıradaki kademe tutarıdır.
 *  Alınan coin botun kendi kademesi gibi yönetilir (kademe kârı, zarar durdur, sonraki kademeler). */
function openBuy(inst: string){
  const x: any=S?.strategies?.live;if(!x)return;
  swOpen='';document.querySelectorAll('.swr.open').forEach(w=>w.classList.remove('open'));
  const w: any=x.watch||{},it: any=(w.items||[]).find((i: any)=>i.i===inst)||{i:inst,p:0,t:0,h:0},c: any=x.cfg||{};
  const h=+it.h||0,lot=h<=0?+c.lot:+c.lot*(h===1?(c.lot2??1):(c.lot3??1)),cash=+x.cash||0;
  const cur=livePrice(inst,it.p),gap=it.t?(cur/it.t-1)*100:0,lock=!it.t||cur>it.t; // 3: hedefin üstünde elle alım yok
  const q=document.getElementById('qsh');q.dataset.n='';qHead('i-buy','Vazgeç');document.getElementById('qTitle').textContent=`${sym(inst)} al`;
  const quick=[...new Set([Math.round(lot/2),Math.round(lot),Math.round(lot*2)].filter(v=>v>=10))],bid='b'+Date.now().toString(36);
  const P: any=(x.positions||[]).find((p: any)=>p.inst===inst),pq0=P?+P.qty||0:0,pc0=P?+P.cost||0:0,tp=+c.lot_tp||0.04,stp=+c.stop||0.5;
  const calc=(a: number)=>{const q=pq0+a/cur,cost=pc0+a,avg=q?cost/q:cur,val=q*cur;
    return `${P?`<div class="pavg"><div><span>Şimdiki ortalama</span><b>${px(+P.avg||pc0/pq0)}</b></div>${ic('i-chev')}<div><span>Alımdan sonra</span><b>${px(avg)}</b></div><div><span>Toplam</span><b>${tl(cost,0)}</b></div></div>`:''}
    ${pnlCalc({u:'TL',now:val-cost,size:val,side:1,ref:cost,min:-50,max:100,what:'Fiyat şimdiden',
      marks:[['Kâr al (bu kademe)',tp*100,a*tp*0.996],['Zarar durdur (hepsi)',(avg*(1-stp)/cur-1)*100,-(cost*stp)]]})}`};
  document.getElementById('qText').innerHTML=`<div class="xfs">
    <div class="xroute"><div>${cico(inst)}<b>${sym(inst)}</b><small>şimdi ${px(cur)}</small></div><span class="xar">${ic('i-chev')}</span><div><span class="xe e1">${ic('i-layers')}</span><b>${h+1}. kademe</b><small>${it.t?'bot hedefi '+px(it.t):'elle'}</small></div></div>
    ${lock?`<div class="warn">${ic('i-lock')}<div><b>Alım kilitli.</b> ${it.t?`Fiyat botun alım hedefinin %${nf(gap,1)} üstünde (hedef ${px(it.t)}).`:'Bu coin için bot hedefi yok.'} Fiyat hedefe inince açılır.</div></div>`:`<p class="xnote">Fiyat botun alım hedefinin <b>altında</b>; şart oluşmuş.</p>`}
    <div class="xlab">Tutar</div>
    <div class="xamt"><input id="bAmt" type="number" inputmode="decimal" min="10" step="1" value="${Math.round(Math.min(lot,cash))||''}"><span>TL</span></div>
    <div class="xq">${quick.map(v=>`<button data-bq="${v}"${v>cash?' class="off"':''}>${tl(v,0)}</button>`).join('')}<button class="xall" data-bq="${Math.floor(cash)}"${cash>=10?'':' disabled'}>Tümü<small>${tl(cash,0)}</small></button></div>
    <div class="xinfo">
      <div>${ic('i-coins')}<span>Boşta nakit</span><b>${tl(cash,0)}</b></div>
      <div>${ic('i-target')}<span>Sonra</span><b>Bot yönetir: ${pp(+c.lot_tp||0)} kârda satar, zarar durdur korur</b></div>
      ${w.room===false?`<div>${ic('i-info')}<span>Not</span><b class="dn">Coinlere ayrılan sınır dolu; bu alım sınırı aşar</b></div>`:''}
    </div>
    <div id="bCalc">${calc(Math.round(Math.min(lot,cash))||lot)}</div>
    <button class="btn primary xgo" id="bGo"${lock?' disabled':''}>${ic(lock?'i-lock':'i-buy')}${lock?'Kilitli':'Al'}</button></div>`;
  const inp=document.getElementById('bAmt') as HTMLInputElement,go=document.getElementById('bGo') as HTMLButtonElement;
  const upd=()=>{if(lock)return;go.lastChild.textContent=+inp.value>=10?`${tl(+inp.value,0)} al`:'Al';if(+inp.value>=1){document.getElementById('bCalc').innerHTML=calc(+inp.value);pcInit()}};inp.oninput=upd;upd();
  document.querySelectorAll<HTMLElement>('[data-bq]').forEach(b=>b.onclick=()=>{inp.value=b.dataset.bq;upd()});
  go.onclick=()=>{if(lock)return;const a=Math.round(+inp.value||0);if(a<10){toast('Tutarı yaz (en az 10 TL)');return}
    if(a>cash+0.5){toast(`Botta boşta ${tl(cash,0)} var`);return}buyCoin(inst,a,h,go,bid)};
  q.hidden=false;
}
async function buyCoin(inst: string, amt: number, h: number, btn?: HTMLButtonElement, id?: string){
  if(!token){toast('Almak için önce Ayarlar\'dan GitHub bağlantısını kur');return}
  if(btn?.disabled)return; // çift dokunuş: istek bir kez gider
  if(btn)btn.disabled=true;fastWatch();
  const req={id:id||'b'+Date.now().toString(36),ts:Date.now(),inst,amt};
  const ok=await cloudPatch(o=>{const p: any=(o as any).buy,l: any[]=Array.isArray(p)?p:[];if(!l.some(r=>r.id===req.id))(o as any).buy=[...l.filter((r: any)=>Date.now()-(r.ts||0)<600000),req]},'Uygulamadan alım: '+inst+' '+amt+' TL');
  if(!ok){if(btn)btn.disabled=false;toast('Alım isteği gönderilemedi, tekrar dene',patchWhy());return}
  document.getElementById('qsh').hidden=true;BUYING[inst]={t:Date.now(),n:h};if(S)render();
  toast(`${sym(inst)} alım isteği gönderildi; bot birkaç saniye içinde ${tl(amt,0)} alır.`);
  const t0=BUYING[inst].t;setTimeout(()=>{if(BUYING[inst]?.t===t0){delete BUYING[inst];if(S)render()}},120000);
}

/** Kazanç hesabı (Spot ve Futures aynı bileşen): botun kâr al / zarar durdur noktalarında ne olur,
 *  ve kaydırıcıyla "fiyat %X değişirse" kâr/zarar. pnl(p) = şimdiki + yön × büyüklük × p/100 */
type PMark = [string, number, number];
function pnlCalc(o: {u: string, now: number, size: number, side: number, ref: number, min: number, max: number, marks: PMark[], what?: string}): string {
  const f = (v: number) => pcFmt(v, o.u);
  return `<div class="pcs" data-now="${o.now}" data-size="${o.size}" data-side="${o.side}" data-ref="${o.ref}" data-u="${o.u}">
    <div class="xlab">Ne kazanırım, ne kaybederim</div>
    <div class="pcm">${o.marks.map(([l, mv, v]) => `<div class="${v >= 0 ? 'up' : 'dn'}"><span>${l}</span><b>${f(v)}</b><small>fiyat ${mv >= 0 ? '+' : '−'}%${nf(Math.abs(mv), 1)}</small></div>`).join('')}</div>
    <div class="pcr"><span>${o.what || 'Fiyat'} değişirse</span><b class="pcp">%0</b></div>
    <input type="range" min="${o.min}" max="${o.max}" step="1" value="0">
    <div class="pco"></div></div>`;
}
function pcFmt(v: number, u: string){const a=Math.abs(v),s=a<0.005?'':v<0?'−':'+';return u==='TL'?`${s}${nf(a,a>=100?0:2)} TL`:`${s}${U(a,2)}`}
function pcUpd(el: HTMLElement){
  const r=el.querySelector('input') as HTMLInputElement,p=+r.value,d=el.dataset,v=+d.now+(+d.side)*(+d.size)*p/100,ref=+d.ref;
  (el.querySelector('.pcp') as HTMLElement).textContent=(p>0?'+':p<0?'−':'')+'%'+Math.abs(p);
  const o=el.querySelector('.pco') as HTMLElement;o.className='pco '+(v>=0.005?'up':v<=-0.005?'dn':'z');
  o.innerHTML=`<b>${pcFmt(v,d.u)}</b><span>${Math.abs(v)<0.005?'kâr da zarar da yok':ref>0?`yatırdığının %${nf(Math.abs(v/ref*100),1)}'i ${v>=0?'kâr':'zarar'}`:''}</span>`;
  const pc=(p-+r.min)/(+r.max-+r.min)*100;r.style.setProperty('--pc',pc.toFixed(1)+'%');
}
document.addEventListener('input',e=>{const el=(e.target as HTMLElement).closest?.('.pcs') as HTMLElement;if(el)pcUpd(el)});
function pcInit(){document.querySelectorAll<HTMLElement>('#qText .pcs').forEach(pcUpd)}

/** Akış satırı metnini düzenler: "SEMBOL $fiyat · ±kâr$ · sebep…" → kalın başlık (+ renkli kâr/zarar), altında küçük ayrıntı */
function feedTxt(raw: string): string {
  const parts = escH(String(raw).replace(/^kapatma emri (\S+)/, '$1 kapatma emri')).split(' · ');
  let head = parts.shift() || '';
  head = head.replace(/^((?:%\d+\s+)?[^\s:]+)(:?)/, '<b>$1</b>$2'); // "%50 WAFF" (kısmi satış) birlikte kalın
  // kâr/zarar parçası: "+0,32 USDT (teminata göre +%8)"; eski kayıt "+1.15$" ya da "-0.72$ (teminata göre %-2)"; parantez içi küçük ayrıntıya iner
  const m = parts.length ? /^([+\-−]\$?\d[\d.,]*(?:\$|\s?USDT)?|\$?\d[\d.,]*\$)(?:\s+\((.+)\))?$/.exec(parts[0].trim()) : null;
  if (m) {
    parts.shift(); if (m[2]) parts.unshift(m[2]);
    head += ` <span class="${/^[-−]/.test(m[1]) ? 'dn' : 'up'}">${m[1].replace(/^-/, '−')}</span>`;
  }
  return `<span class="fh">${ut(head)}</span>${parts.length ? fChips(ut(opnShort(parts.join(' · ')))) : ''}`;
}

function renderRules(R: Risk, c?: GridCfg | null){
  const tz=(v: any)=>+v>0?tl(+v,0):'—'; // masada para yokken tutarlar 0 değil boş (başlıktaki not: para gelince hesaplanır)
  const rows=c?[
    ['i-coins',!(+c.lot>0)?'—':(c.lot2??1)===1&&(c.lot3??1)===1?tlk(+c.lot):`${nfk(+c.lot)} · ${nfk(c.lot*(c.lot2??1))} · ${tlk(c.lot*(c.lot3??1))}`,'1., 2. ve 3. kademe tutarı'],
    ['i-layers',c.max_coins+' coin','Aynı anda en fazla'],
    ['i-grid',c.max_lots+' kademe','Bir coinde en fazla'],
    ['i-pnl',pp(c.lot_tp)+' kâr','Her kademe ayrı satılır'],
    ['i-stop',pp(c.stop)+' zarar','Ortalamanın altına inerse hepsini satar'],
    ['i-wallet',pp(c.max_use,0)+' bütçe','Aynı anda coinde en fazla'],
    ['i-calx',tz(R.daily_loss_limit),'Günlük kayıp sınırı'],
    ['i-power',tz(R.kill_switch),'Altına inerse acil fren']
  ]:[
    ['i-coins',tz(R.trade_size),'İşlem başına en fazla'],
    ['i-layers',R.max_positions+' pozisyon','Aynı anda en fazla'],
    ['i-stop','%'+nf(R.stop_loss*100,1)+' zarar','Bu noktada otomatik satar'],
    ['i-calx',tz(R.daily_loss_limit),'Günlük kayıp sınırı'],
    ['i-power',tz(R.kill_switch),'Altına inerse acil fren']
  ];
  rows.push(['i-info','%'+nf((S.fee+S.slippage)*100,2),'Komisyon + kayma (tek yön)']);
  setH(document.getElementById('rules'),rows.map(([i,b,s])=>`<div class="rule"><div class="ic">${ic(i)}</div><div><b>${b}</b><span>${s}</span></div></div>`).join(''));
  setT(document.getElementById('rulesSum'),c&&!(+R.kill_switch>0)&&!(+R.daily_loss_limit>0)?`Zarar kes ${pp(c.stop)} · masada para yok; sınırlar para gelince hesaplanır`:c?`Zarar kes ${pp(c.stop)} · acil fren ${tl(R.kill_switch,0)} · günlük sınır ${tl(R.daily_loss_limit,0)}`:`Zarar kes %${nf(R.stop_loss*100,1)} · acil fren ${tl(R.kill_switch,0)}`);
}

/* ---------- anlık piyasa: uygulama açıkken OKX TR'den doğrudan ---------- */
const LP: Record<string, Ticker> = {};let mkTimer: ReturnType<typeof setTimeout> = null, mkBusy = false, lastTick = 0;
function marketList(){const x=S?.strategies?.[sel];const held=x&&!x.locked?x.positions.map(p=>p.inst):[];
  return [...new Set([...held,...(S?.universe||[])])]}
/** Her yoklamada tek tek okunan pariteler: eldeki coinler + TL'ye çevirmek için gereken kurlar (tek parite ≈ 0,3 KB).
 *  Tam liste (1.260 parite ≈ 107 KB) eskiden 2 sn'de bir iniyordu: dakikada ≈ 3 MB mobil veri. Artık tam liste Spot
 *  ekranında 10 sn'de, diğer ekranlarda dakikada bir iner; aradaki yoklamalarda yalnız bu pariteler okunur. */
let mkFull=0,mkSig='';
function fastInsts(): string[]{const x=S?.strategies?.[sel],held: string[]=x&&!x.locked?x.positions.map(p=>p.inst):[],q=new Set(held.map(i=>i.split('-')[1]));
  return [...new Set(['USDT-TRY',...(q.has('USDC')?['USDC-USDT']:[]),...(q.has('EUR')?['USDT-EUR']:[]),...held])]}
async function pollMarket(){
  clearTimeout(mkTimer);
  if(!S)return;
  if(document.hidden){mkTimer=setTimeout(pollMarket,3000);return}
  if(!mkBusy){mkBusy=true;
    try{
      const list=new Set(marketList());
      const fast=fastInsts(),t0=Date.now(),full=fast.length>8||t0-mkFull>=(spotOn()?10000:60000);
      let all: any[];
      if(full){ // tek istekle OKX TR'deki tüm paritelerin anlık fiyatı ve 24 saatlik hacmi
        const r=await tfetch('https://tr.okx.com/api/v5/market/tickers?instType=SPOT',{cache:'no-store'},6000).then(r=>r.json()).catch(()=>null);
        all=r?.data||[];if(all.length)mkFull=t0}
      else all=(await Promise.all(fast.map(i=>tfetch('https://tr.okx.com/api/v5/market/ticker?instId='+i,{cache:'no-store'},6000).then(r=>r.json()).then(j=>j?.data||[]).catch(()=>[])))).flat();
      const byId=new Map<string,any>(all.map(t=>[t.instId,t])),L_=i=>+(byId.get(i)?.last||0),usd=L_('USDT-TRY');if(usd)USDTTRY=usd;
      // Fiyatlar TL karşılığıyla: USDT kuru USDT-TRY'den, USDC ve EUR farkı düşük USDT pariteleri üzerinden
      const K={TRY:1,USDT:usd,USDC:usd*L_('USDC-USDT'),EUR:L_('USDT-EUR')?usd/L_('USDT-EUR'):0};
      const rows=all.filter(t=>K[String(t.instId).split('-')[1]]);
      if(full||!rows.length)okxDown=!rows.length;
      if(okxDown&&!lastTick){const tg=document.getElementById('liveTag');setH(tg,'<i></i>Erişilemiyor');tg.classList.remove('on')}
      rows.forEach(t=>{const inst=t.instId,k=K[inst.split('-')[1]],last=+t.last*k;if(!last)return;const prev=LP[inst]?.last;
        LP[inst]={last,bid:+t.bidPx*k||0,vol:+t.volCcy24h*k,ch:(+t.last/(+t.open24h)-1)*100,dir:prev==null?0:Math.sign(last-prev),ts:+t.ts};
        if(!full||list.has(inst))lastTick=Math.max(lastTick,+t.ts)});
      liveTagUI();
      const sig=rows.map(t=>t.instId+','+t.last+','+t.bidPx+','+t.askPx+','+t.volCcy24h+','+t.open24h).join(';');
      if(sig!==mkSig){mkSig=sig;
      const x=S.strategies[sel];
      if(spotOn()){if(x&&!x.locked){renderMetrics(x);renderPositions(x);renderCoins(x);renderNow(x)}renderMarket()}
      else if(VIEW==='kasa'&&x&&!x.locked)renderXfer();
      updLine();renderDeck();}
    }catch(e){document.getElementById('liveTag').classList.remove('on')}
    mkBusy=false}
  // Spot ekranı açıkken ve tek tek okunan parite en çok 5 ise saniyede bir (2 sn'de en çok 10 istek; OKX sınırı 20);
  // daha çok parite varsa eskisi gibi 2 sn'de bir. Ayarlar ya da geçmiş açıkken fiyat gösterilmediği için seyrek (veri tasarrufu).
  mkTimer=setTimeout(pollMarket,document.getElementById('mainv').hidden?8000:spotOn()&&fastInsts().length<=5?1000:2000);
}
let okxDown=false;
function renderMarket(){
  const list=marketList(),box=document.getElementById('market');
  if(okxDown&&!list.some(i=>LP[i])){box.className='card list mk';setH(box,`<div class="empty">${ic('i-info')}<div>OKX TR'ye ulaşılamıyor. VPN açıksa OKX TR yurt dışı bağlantıyı engelliyor olabilir; VPN'i kapatınca canlı fiyatlar gelir. Bot bundan etkilenmez.</div></div>`);return}
  const all=list.filter(i=>LP[i]).sort((a,b)=>LP[b].vol-LP[a].vol),rows=mkAll?all:all.slice(0,6);
  box.className='card list mk';
  const mkH=rows.length?rows.map(i=>{const q=LP[i];
    return `<div class="row">${cico(i)}<div class="mid"><b>${sym(i)}${pq(i)}</b><span>Hacim ${volTxt(i)} · 24 sa</span></div>
      <div class="end"><b class="pxv ${q.dir>0?'flash-up':q.dir<0?'flash-dn':''}">${px(q.last)}</b><span class="pill ${cls(q.ch)||'z'}"><i>${q.ch>=0?'▲':'▼'}</i>%${nf(Math.abs(q.ch))}</span></div></div>`}).join('')
    +(all.length>6?`<button class="more" id="mkMore">${mkAll?'Daha az göster':`Tümünü göster (${all.length} coin)`}</button>`:'')
    :`<div class="empty">${ic('i-pnl')}<div>Fiyatlar yükleniyor…</div></div>`;
  if(setH(box,mkH)){const mb=document.getElementById('mkMore');if(mb)mb.onclick=()=>{mkAll=!mkAll;renderMarket()}}
}
let mkAll=false;
document.addEventListener('visibilitychange',()=>{if(!document.hidden)pollMarket()});

/* ---------- canlı fiyat akışı (Global ve Futures): OKX Global'in herkese açık WebSocket'i ----------
 * Yalnız okuma: açık pozisyonların pariteleri için "tickers" (son fiyat, alış) ve vadeli sözleşmelerde "mark-price"
 * (borsanın kâr/zararı hesapladığı gösterge fiyat) kanallarına abone olunur; anahtar ya da özel kanal yoktur.
 * Bot rakamları 5 sn'de bir gelir; arada kâr/zarar ve tutar bu fiyatlarla botun kendi formülüyle yeniden hesaplanır.
 * Bağlantı kurulamazsa (VPN, ağ, engel) hiçbir şey değişmez: ekranda botun gönderdiği rakamlar kalır. */
const LV_URL='wss://ws.okx.com/ws/v5/public',LV_BACK=[1000,2000,5000,10000,30000];
const LV: Record<string,{last:number,bid:number,mark:number}>={};
let lvWs: WebSocket|null=null,lvSubs=new Set<string>(),lvTry=0,lvRe: ReturnType<typeof setTimeout>=null,lvPing: ReturnType<typeof setInterval>=null,lvConn: ReturnType<typeof setTimeout>=null;
let lvMsg=0,lvTick=0,lvVer=0,lvDrawT: ReturnType<typeof setTimeout>=null,lvDrawAt=0,lvSlowAt=0,lvDownAt=0;
/** Canlı fiyatı gösteren bir ekran açık mı: Global, Futures, Özet ya da Ajan masası (sayfa görünürken) */
function lvWant(): boolean{if(!S||document.hidden)return false;if(masaOn||OF_ON)return true;
  return !document.getElementById('deck')?.hidden&&(VIEW==='fut'||VIEW==='gspot'||VIEW==='home')}
/** Abone olunacak pariteler: Global masasındaki coinler (SYM-USDT) ve Futures pozisyonları (SYM-USDT-SWAP; bot da böyle adlandırır) */
function lvInsts(): string[]{const o: string[]=[];
  for(const p of (((S as any)?.gspotr?.positions)||[]) as any[])if(/^[A-Z0-9]+-[A-Z0-9]+$/.test(p?.inst||''))o.push(p.inst);
  for(const p of (((S as any)?.levr?.positions)||[]) as any[])if(/^[A-Z0-9]+$/.test(p?.sym||''))o.push(p.sym+'-USDT-SWAP');
  return [...new Set(o)]}
const lvArgs=(i: string)=>/-SWAP$/.test(i)?[{channel:'tickers',instId:i},{channel:'mark-price',instId:i}]:[{channel:'tickers',instId:i}];
/** Bağlantıyı ve abonelikleri olması gerekene getirir; saniyede bir ve her çizimde çağrılır, hiçbir zaman hata fırlatmaz */
function lvSync(){try{
  const want=lvWant()&&typeof WebSocket!=='undefined'?lvInsts():[];
  if(!want.length){lvStop();return}
  if(!lvWs){if(!lvRe)lvOpen();return}
  if(lvWs.readyState!==1)return;
  const w=new Set(want),add=want.filter(i=>!lvSubs.has(i)),del=[...lvSubs].filter(i=>!w.has(i));
  if(add.length)lvWs.send(JSON.stringify({op:'subscribe',args:add.flatMap(lvArgs)}));
  if(del.length){lvWs.send(JSON.stringify({op:'unsubscribe',args:del.flatMap(lvArgs)}));for(const i of del)delete LV[i];lvVer++}
  lvSubs=w}catch(e){}}
function lvClear(){let n=0;for(const k in LV){delete LV[k];n++}if(n)lvVer++}
/** Ekran kapandı / sayfa gizlendi / pozisyon kalmadı: bağlantı kapatılır, bekleyen yeniden deneme iptal edilir */
function lvStop(){clearTimeout(lvRe);lvRe=null;lvTry=0;const ws=lvWs;lvWs=null;clearInterval(lvPing);clearTimeout(lvConn);lvSubs=new Set();lvClear();
  if(ws)try{ws.onopen=ws.onmessage=ws.onclose=ws.onerror=null;ws.close()}catch(e){}}
/** Bağlantı koptu: canlı fiyatlar silinir (ekran botun rakamlarına döner), artan aralıkla yeniden denenir (1, 2, 5, 10, 30 sn) */
function lvDrop(ws: WebSocket){if(lvWs!==ws)return;lvWs=null;clearInterval(lvPing);clearTimeout(lvConn);lvSubs=new Set();lvClear();
  try{ws.onopen=ws.onmessage=ws.onclose=ws.onerror=null;ws.close()}catch(e){}
  lvKick();if(!lvRe)lvRe=setTimeout(()=>{lvRe=null;lvSync()},LV_BACK[Math.min(lvTry++,LV_BACK.length-1)])}
function lvOpen(){let ws: WebSocket;
  try{ws=new WebSocket(LV_URL)}catch(e){if(!lvRe)lvRe=setTimeout(()=>{lvRe=null;lvSync()},LV_BACK[Math.min(lvTry++,LV_BACK.length-1)]);return}
  lvWs=ws;lvSubs=new Set();
  clearTimeout(lvConn);lvConn=setTimeout(()=>{if(lvWs===ws&&ws.readyState!==1)lvDrop(ws)},10000); // bağlanamadan asılı kalmasın
  ws.onopen=()=>{if(lvWs!==ws)return;lvMsg=Date.now();lvSync();clearInterval(lvPing);
    // OKX 30 sn sessiz kalan bağlantıyı kapatır: 20 sn'de bir "ping" gönderilir, "pong" beklenir; 45 sn hiç yanıt yoksa yeniden bağlanılır
    lvPing=setInterval(()=>{try{if(lvWs!==ws)return;if(Date.now()-lvMsg>45000){lvDrop(ws);return}if(ws.readyState===1)ws.send('ping')}catch(e){}},20000)};
  ws.onmessage=ev=>{try{if(lvWs!==ws)return;lvMsg=Date.now();const s=ev.data;if(typeof s!=='string'||s==='pong')return;
    const j=JSON.parse(s),a=j?.arg,d=j?.data?.[0];if(!a||!d||!lvSubs.has(a.instId))return;
    const q=LV[a.instId]||(LV[a.instId]={last:0,bid:0,mark:0});
    if(a.channel==='tickers'){const l=+d.last,b=+d.bidPx;if(l>0)q.last=l;q.bid=b>0?b:0}
    else if(a.channel==='mark-price'){const m=+d.markPx;if(m>0)q.mark=m}else return;
    lvTick=Math.max(lvTick,+d.ts||0);lvTry=0;lvVer++;lvKick()}catch(e){}};
  ws.onclose=ws.onerror=()=>{try{lvDrop(ws)}catch(e){}}}
/** Futures pozisyonunun coin cinsinden büyüklüğü (sözleşme × sözleşme değeri). Bot bunu yayınlamaz; kendi gönderdiği
 *  kâr/zarardan çıkarılır: borsa formülü K/Z = yön × (gösterge fiyat − giriş) × büyüklük (bot p.pnl = borsanın upl'si, p.now = markPx).
 *  Fiyat girişe çok yakınken (K/Z ≈ 0) bölme güvenilmez: o zaman daha önce bulunan değer kullanılır, o da yoksa 0 döner
 *  ve ekranda botun rakamı kalır. */
const LVQ: Record<string,{k:string,q:number}>={};
function lvQty(p: any): number{const side=p.side==='UZUN'?1:p.side==='KISA'?-1:0,e=+p.entry,n=+p.now,u=+p.pnl,k=`${p.side}|${p.ts}|${e}`;
  if(!side||!(e>0)||!(n>0)||!isFinite(u))return 0;
  if(LVQ[p.sym]&&LVQ[p.sym].k!==k)delete LVQ[p.sym]; // ekleme yapıldı / yeni pozisyon: eski büyüklük geçersiz
  const d=side*(n-e);
  if(Math.abs(u)>=0.005&&Math.abs(n-e)/e>=1e-4&&u/d>0){const q=u/d,ref=(+p.margin||0)*(+p.lev||0);
    if(!ref||(q*e>ref/4&&q*e<ref*4))LVQ[p.sym]={k,q}} // teminat × kaldıraçla kaba tutarlılık denetimi
  return LVQ[p.sym]?.q||0}
const LVM=new WeakMap<object,{v:number,o:any}>(),r2=(v: number,d=2)=>Math.round(v*10**d)/10**d;
/** Futures masasının canlı görünümü: botun nesnesi değişmez (emir/aktarım pencereleri botun rakamlarını okur), yalnız ekrana yazılan kopya üretilir */
function liveF(R: any): any{try{
  if(!R||!lvWs||!(R.positions||[]).length)return R;const m=LVM.get(R);if(m&&m.v===lvVer)return m.o;
  let d=0,ch=false;const ps=(R.positions as any[]).map(p=>{const q=LV[p.sym+'-USDT-SWAP'],px=q&&(q.mark||q.last),qty=lvQty(p);if(!px||!qty)return p;
    const pnl=r2(+p.pnl+(p.side==='UZUN'?1:-1)*qty*(px-(+p.now)),4);d+=pnl-(+p.pnl);ch=true;return {...p,now:px,pnl}});
  const o=ch?{...R,positions:ps,upl:r2((+R.upl||0)+d),pnl:r2((+R.pnl||0)+d),equity:r2((+R.equity||0)+d)}:R;
  LVM.set(R,{v:lvVer,o});return o}catch(e){return R}}
/** Global spot masasının canlı görünümü: botla aynı formül (değer = miktar × alış fiyatı, K/Z = değer − maliyet) */
function liveG(G: any): any{try{
  if(!G||!lvWs||!(G.positions||[]).length)return G;const m=LVM.get(G);if(m&&m.v===lvVer)return m.o;
  let d=0,ch=false;const ps=(G.positions as any[]).map(p=>{const b=LV[p.inst]?.bid,qty=+p.qty;if(!b||!(qty>0)||p.cost==null||p.val==null)return p;
    const val=r2(qty*b);d+=val-(+p.val);ch=true;return {...p,px:b,val,pnl:r2(qty*b-(+p.cost))}});
  const o=ch?{...G,positions:ps,pnl:r2((+G.pnl||0)+d),equity:G.equity==null?G.equity:r2(+G.equity+d)}:G;
  LVM.set(G,{v:lvVer,o});return o}catch(e){return G}}
/** "Canlı" etiketi: OKX TR yoklaması ile Global akışından hangisi daha yeniyse onun saati */
function liveTagUI(){const tag=document.getElementById('liveTag'),t=Math.max(lastTick,lvTick);if(!tag||!t)return;
  const d=new Date(t),p=(n: number)=>String(n).padStart(2,'0');setH(tag,`<i></i>Canlı · ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`);tag.classList.add('on')}
/** Yerinde güncelleme: yapı aynıysa yalnız değişen yazı ve nitelikler yazılır (satırlar yeniden kurulmaz; dokunma, kaydırma ve
 *  animasyon bozulmaz). Yapı değiştiyse parça baştan yazılır. İngilizcede ekrandaki yazı çevrildiği için son Türkçe hâli saklanır. */
const lvTpl=document.createElement('template');
function morph(el: HTMLElement,h: string){if(!el||(el as any)._m===h)return;(el as any)._m=h;lvTpl.innerHTML=h;if(!morphN(el,lvTpl.content))el.innerHTML=h}
function morphN(a: Node,b: Node): boolean{const x=a.childNodes,y=b.childNodes;if(x.length!==y.length)return false;
  for(let i=0;i<x.length;i++){const m=x[i] as any,n=y[i];if(m.nodeType!==n.nodeType||m.nodeName!==n.nodeName)return false;
    if(m.nodeType===1&&m.dataset?.nw){if(m._o===(n as Element).innerHTML)continue;return false} // tek satıra sarılmış açıklama: metni aynıysa dokunulmaz
    if(m.nodeType===1){for(const at of (n as Element).attributes){if(at.name==='aria-label'||at.name==='title'||at.name==='placeholder')continue;if(m.getAttribute(at.name)!==at.value)m.setAttribute(at.name,at.value)}
      if(!morphN(m,n))return false}
    else if((m._s??m.nodeValue)!==n.nodeValue){m.nodeValue=n.nodeValue;m._s=n.nodeValue}}
  return true}
/** Çizim saniyede en çok 4 kez; parmak ekrandayken ya da satır kaydırılırken beklenir */
function lvKick(){if(lvDrawT)return;lvDrawT=setTimeout(()=>{lvDrawT=null;lvDrawAt=Date.now();try{lvDraw()}catch(e){}},Math.max(0,250-(Date.now()-lvDrawAt)))}
function lvDraw(){if(!S||document.hidden)return;
  if(swDrag||Date.now()-lvDownAt<8000){lvDrawT=setTimeout(()=>{lvDrawT=null;lvKick()},250);return}
  updLine();liveTagUI();if(isGuest()){if(Date.now()-lvSlowAt>=1000){lvSlowAt=Date.now();renderGuest()}return}deckTabs();
  const now=Date.now(),slow=now-lvSlowAt>=1000,part=(id: string,h: string)=>{const b=document.getElementById(id);if(!b||!h)return;
    const a=h.split('\u0001'),q=(c: string)=>b.querySelector<HTMLElement>(c);
    if(!q('.lvh')){renderDeck();return} // ekran henüz kurulmamış / kilitli: tam çizim
    morph(q('.ctg'),a[0]);morph(q('.lvh'),a[1]);if(a[3]&&q('.lvp')){morph(q('.lvs'),a[2]);morph(q('.lvp'),a[3])}};
  if(masaOn){if(slow){lvSlowAt=now;renderMasa()}return}
  if(OF_ON){if(slow){lvSlowAt=now;ofTick()}return}
  if(document.getElementById('deck')?.hidden)return;
  if(VIEW==='fut')part('futBody',renderLevR(true));
  else if(VIEW==='gspot')part('gspotBody',renderGspot(true));
  else if(VIEW==='home'&&slow){lvSlowAt=now;homeCmd();renderOverview();renderHome()}} // Özet: saniyede bir (tam çizim)
document.addEventListener('pointerdown',()=>{lvDownAt=Date.now()},{capture:true,passive:true});
for(const ev of ['pointerup','pointercancel'])document.addEventListener(ev,()=>{lvDownAt=0},{capture:true,passive:true});
document.addEventListener('visibilitychange',()=>lvSync());

function okxLine(){const o=S.okx;if(!o)return '';
  return `<div class="okx ${o.ok?'ok':'bad'}">${ic(o.ok?'i-check':'i-info')}<span>OKX TR: ${String(o.status||(o.ok?'bağlı':'bağlanamadı')).replace(/</g,'&lt;')}${o.ok?` · boşta ${tl(o.try)}${o.usdt_tl?` + ${tl(o.usdt_tl)} (${o.quote||'USDT'})`:''}`:''}</span></div>`}
function renderKasa(x){
  const box=document.getElementById('kasa');
  if(!x.live||!x.kasa){setH(box,'');return}
  const active=spotBase(x),reserve=Math.max(0,x.kasa-x.start_cash),aw=Math.min(100,active/x.kasa*100),kgap=spotGap(x); // aktif: bütçeden borsada olan kısım
  const T=S?.settings?.topup||{amount:600,profit_pct:5,days:1},amt=+T.amount||0;
  const target=x.checkpoint*(1+(+T.profit_pct||5)/100),prog=Math.max(0,Math.min(1,(liveEquity(x)-x.checkpoint)/(target-x.checkpoint||1)));
  const waitMs=x.last_topup?Math.max(0,x.last_topup+(+T.days||0)*864e5-Date.now()):0,waitD=Math.ceil(waitMs/864e5);
  const full=amt<=0||reserve<amt;
  setH(box,`<div class="card kasa">
    <div class="top"><b>${ic('i-wallet')}Kasa<button class="qm" data-q="kasa" aria-label="Açıklama">?</button></b><span>${tl(x.kasa,0)}</span></div>
    ${okxLine()}
    <div class="split"><i style="width:${aw}%;background:var(--amber)"></i></div>
    <div class="kv"><div>Botta aktif<b>${tl(active,0)}</b></div><div>Kasada yedek<b>${tl(reserve,0)}</b></div><div>Eklemeler<b>${x.topups} kez</b></div></div>
    ${kgap>=1?`<p class="hint" style="margin:8px 2px 0">Bütçe ayarı ${tl(x.start_cash,0)}; ${tl(kgap,0)}'si borsada yok (aktarıldı / çekildi). Zarar sayılmaz; Spot › Eşleştir ayarı masadaki paraya indirir.</p>`:''}
    <div class="prog">${full?`<div class="lbl"><span>${amt<=0?'Kasadan ekleme kapalı.':'Kasada ekleme için yeterli yedek yok; yeni ekleme yapılmayacak.'}</span></div>`
      :`<div class="lbl"><span>Sonraki +${tl(amt,0)} için kâr hedefi</span><b>${tl(liveEquity(x),0)} / ${tl(target,0)}</b></div>
      <div class="bar2"><i style="width:${(prog*100).toFixed(1)}%"></i></div>
      <div class="hint">Aktif para son eklemeden beri %${nf(+T.profit_pct||5,(+T.profit_pct||5)%1?1:0)} kâra ulaşınca${waitD?` ve ${waitD} gün daha geçince`:''} kasadan +${tl(amt,0)} eklenir. Zarardayken ekleme yapılmaz. Başlangıç parası ve kurallar Ayarlar ekranından değiştirilebilir.</div>`}
    </div></div>`);
}

function renderLog(x){
  const sec=document.getElementById('logSec');
  if(!x.live){sec.hidden=true;return}
  sec.hidden=false;setT(document.getElementById('logSum'),x.log.length?LANG==='en'?'Last note: '+tx(String(x.log[0][1])):'Son not: '+x.log[0][1]:'Henüz kayıt yok');
  // kayıtlar Kasalar'daki kayıtla aynı düzende: saat · türe göre renkli etiket · kalın başlık + küçük ayrıntı
  const kind=(t: string): [string,string]=>/^AL /.test(t)?['b','AL']:/^SAT /.test(t)?(/sonuç −|sonuç -/.test(t)?['dn','SAT']:['up','SAT'])
    :/koruma/i.test(t)?['sh','KORUMA']:/HATA|uyarı|alınamad|yapılamad/i.test(t)?['dn','UYARI']:['z','BİLGİ'];
  setH(document.getElementById('log'),x.log.length?x.log.map(([ts,t])=>{const s=String(t).replace(/</g,'&lt;').replace(/^\[deneme\] /,''),[c,lb]=kind(s),parts=s.split(' · ');
    return `<div class="xl lg"><time>${dt(ts).split(' ')[1]}<small>${dt(ts).split(' ')[0]}</small></time><em class="lk ${c}">${lb}</em><div><b>${parts[0].replace(/^(AL|SAT) /,'')}</b>${parts.length>1?`<small>${parts.slice(1).join(' · ')}</small>`:''}</div></div>`}).join('')
    :`<div class="empty">${ic('i-info')}<div>Henüz kayıt yok</div></div>`);
}

function renderBacktest(){
  const box=document.getElementById('backtest');
  if(!B?.results){setH(box,`<div class="empty">${ic('i-flag')}<div>Geçmiş test sonucu henüz yok</div></div>`);return} // (dosyada yalnız Futures kural testi olabilir)
  const rows=Object.entries(B.results).sort((a,b)=>b[1].pnl_pct-a[1].pnl_pct);
  setH(box,rows.map(([k,r],i)=>`<div class="row ${i===0?'best':''}"><div class="rank">${i+1}</div>
      <div class="mid"><b>${r.name}${k===sel?' · seçili':''}</b><span>${r.trades} işlem · kazanma %${nf(r.win_rate,0)} · en büyük düşüş %${nf(r.max_drawdown,1)}</span></div>
      <div class="end"><b class="${cls(r.pnl_pct)}">${spc(r.pnl_pct)}</b><span>${tl(r.final,0)}</span></div></div>`).join('')
    +`<div class="note">${B.custom?`<b>Senin istediğin ayarlarla</b> (${dt(B.generated)}). `:''}Son ${B.days} gün, ${B.symbols.length} coin, gerçek OKX TR fiyatları, komisyon dahil. Aynı coinleri alıp hiç dokunmamak (al-tut): <b class="${cls(B.hold_pct)}">${spc(B.hold_pct)}</b>. Geçmiş sonuç geleceği garanti etmez.</div>`);
}

let chW=0;addEventListener('resize',()=>{chW=0});
function renderChart(){
  const box=document.getElementById('chartBox'),leg=document.getElementById('legend'),note=document.getElementById('chartNote');
  const src=view==='live'?Object.fromEntries(Object.entries(S.strategies).filter(([k,v])=>v.equity_series&&(k==='live'||!S.strategies.live||S.strategies.live.locked)).map(([k,v])=>[k,v.equity_series]))
    :(B?.results?Object.fromEntries(Object.entries(B.results).map(([k,v])=>[k,v.equity])):{});
  setT(note,view==='live'?(S.created?'Başlangıç '+dt(S.created).split(' ')[0]:''):(B?.results?'Son '+B.days+' gün':''));
  for(const k in src){const st=view==='live'?(S.strategies[k]?.start_cash||S.start_cash):S.start_cash;src[k]=[...src[k]].sort((a,b)=>a[0]-b[0]).map(([t,v,b0])=>[t,b0===0?0:(v/(b0||st)-1)*100])}
  const pts=Object.values(src).flat();
  if(pts.length<4||Object.values(src).every(s=>s.length<2)){
    setH(box,`<div class="empty">${ic('i-chart')}<div>${view==='live'?'Grafik için veri birikiyor. Bot saatte bir nokta ekler.':'Geçmiş test verisi yok'}</div></div>`);setH(leg,'');return}
  {const w=Math.round(box.clientWidth); if(!chW||Math.abs(chW-w)>2)chW=w} // kutu genişliği değişince yeniden ölçülür
  const W=Math.max(240,chW||520),H=innerWidth>=700?220:170,pl=4,pr=4,pt=10,pb=18;
  const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]).concat([0]);
  const x0=Math.min(...xs),x1=Math.max(...xs);let y0=Math.min(...ys),y1=Math.max(...ys);const pad=(y1-y0)*.12||1;y0-=pad;y1+=pad;
  const X=t=>pl+(t-x0)/(x1-x0||1)*(W-pl-pr),Y=v=>pt+(1-(v-y0)/(y1-y0))*(H-pt-pb);
  const path=s=>s.map((p,i)=>(i?'L':'M')+X(p[0]).toFixed(1)+' '+Y(p[1]).toFixed(1)).join(' ');
  let g=`<line x1="0" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--zero)" stroke-dasharray="4 4" stroke-width="1"/>`;
  let lab='';
  {const z=Y(0),zl=z+12>H-pb-16?z-5:z+12; // sıfır etiketi alttaki etiketle çakışmasın
   lab+=`<text paint-order="stroke" stroke="var(--surface)" stroke-width="3" x="2" y="${zl}" font-size="10" fill="var(--faint)">Başlangıç %0</text>`;
   if(pt+8<zl-14)lab+=`<text paint-order="stroke" stroke="var(--surface)" stroke-width="3" x="2" y="${pt+8}" font-size="10" fill="var(--faint)">${spc(y1,1)}</text>`;
   if(H-pb-3>zl+14)lab+=`<text paint-order="stroke" stroke="var(--surface)" stroke-width="3" x="2" y="${H-pb-3}" font-size="10" fill="var(--faint)">${spc(y0,1)}</text>`;}
  const order=Object.keys(src).filter(k=>k!==sel).concat(src[sel]?[sel]:[]);
  for(const k of order){const s=src[k];if(s.length<2)continue;const on=k===sel;
    g+=`<path d="${path(s)}" fill="none" stroke="${on?AMBER:COLORS[k]}" stroke-width="${on?2.4:1.3}" stroke-opacity="${on?1:.45}" stroke-linejoin="round"/>`;
    if(on){const l=s[s.length-1];g+=`<circle cx="${X(l[0])}" cy="${Y(l[1])}" r="3.5" fill="${AMBER}" stroke="var(--surface)" stroke-width="1.5"/>`}}
  g+=lab; // yazılar çizginin üstünde, zemin renginde kenarla: çizgi yazıyı kesmez
  g+=`<text x="2" y="${H-4}" font-size="10" fill="#9AA1AC">${dt(x0).split(' ')[0]}</text><text x="${W-2}" y="${H-4}" text-anchor="end" font-size="10" fill="#9AA1AC">${dt(x1).split(' ')[0]}</text>`;
  setH(box,`<svg id="chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${g}</svg>`);
  setH(leg,Object.keys(src).map(k=>`<span><i style="background:${k===sel?AMBER:COLORS[k]};opacity:${k===sel?1:.6}"></i>${S.strategies[k]?.name||B?.results?.[k]?.name||k}</span>`).join(''));
}

document.getElementById('seg').onclick = e => {const b = (e.target as HTMLElement).closest('button');if(!b)return;view = b.dataset.v as 'live' | 'bt';
  document.querySelectorAll<HTMLElement>('#seg button').forEach(x=>x.classList.toggle('on',x===b));renderChart()};
document.getElementById('reload').onclick = openCloud;
/* ---------------- Ayarlar ---------------- */
const REPO=(()=>{const h=location.hostname,m=h.match(/^([^.]+)\.github\.io$/);const seg=location.pathname.split('/').filter(Boolean)[0];
  return m&&seg?{o:m[1],r:seg}:{o:'tcmustafacelik',r:'masal'}})();
/** 1.164.0: ayarlar ayrı bir depoda durabilir (docs/ayar_deposu.json → {"repo": "sahip/ad"}). Telefondaki GitHub
 *  anahtarı yalnız o depoya yetkili olur: anahtar ele geçse de bot kodu değiştirilemez (kod ana depoda). Boşsa eskisi gibi
 *  ana depodaki docs/ayarlar.json kullanılır. Bot da aynı dosyadan okur (bot/loop.py ayar_deposu). */
let AYAR = {o: REPO.o, r: REPO.r};
const ayarReady: Promise<void> = (async () => {
  try { const j = await tfetch('ayar_deposu.json?t=' + Date.now(), {cache: 'no-store'}).then(r => r.ok ? r.json() : null);
    const m = String(j?.repo || '').match(/^([\w-]+)\/([\w.-]+)$/); if (m) AYAR = {o: m[1], r: m[2]}; } catch (e) {}
})();
const ayarAyri = () => AYAR.o !== REPO.o || AYAR.r !== REPO.r;
const apiAyar = () => `https://api.github.com/repos/${AYAR.o}/${AYAR.r}/contents/docs/ayarlar.json`;
/** Anahtarsız okuma: ayrı depoda ise o deponun ham dosyası, değilse sayfanın kendi kopyası */
const ayarRaw = async () => { await ayarReady; return ayarAyri() ? `https://raw.githubusercontent.com/${AYAR.o}/${AYAR.r}/main/docs/ayarlar.json?t=${Date.now()}` : 'ayarlar.json?t=' + Date.now(); };
let token = localStore('masal_token') || '', orig: Settings = null, draft: Settings = null, origRaw: any = null, sellArm: ReturnType<typeof setTimeout> | 0 = 0;
const SNAMES={grid:'Kademeli',dip:'Düşüşte al',trend:'Trend takibi',kural:'Kendi kuralım'};
const P=(o,k)=>k.split('.').reduce((a,x)=>a?.[x],o);
const SETP=(o,k,v)=>{const ks=k.split('.');const last=ks.pop();ks.reduce((a,x)=>a[x],o)[last]=v};
/** Futures "Otomatik kurallar": botun kullandığı, geçmiş testle seçilmiş çekirdek (bot/kaldirac.py CORE ile aynı olmalı).
 *  En fazla kayıp bütçeyle birlikte büyür (bot/settings.py scale): ayardaki tutar ile bütçe × oran'ın büyüğü. */
// botun kaldirac.CORE'u (1.149.6: 36 sa / 7 / 12 ATR); kural yenileyici değiştirdiyse onun seçimi (özet: kyen.core) geçerli
const LEV_CORE_BASE={brk_h:36,trend_h:200,trend_on:true,sl_atr:7,tp_atr:12,risk_pct:3,max_pos:8,daily_loss_pct:10};
const levCore=()=>({...LEV_CORE_BASE,...(((S as any)?.kyen?.core)||{})});
const LEV_AUTO_F=new Set(['lev.risk_pct','lev.max_pos','lev.brk_h','lev.trend_h','lev.daily_loss_pct','lev.sl_atr','lev.tp_atr']);
function levEff(l: any): any{l=l||{};const b=+l.real_budget||0,a=splitAdd('fut',l),k=a>0&&b>0?(b+a)/b:1,r=(v: number)=>Math.round(v*100)/100;
  // otomatik bölüştürmeyle eklenen para: sınır bütçeyle aynı oranda büyür (bot: kaldirac_gercek._with_add)
  if(l.auto===false)return k>1?{...l,max_loss:r((+l.max_loss||0)*k)}:l;
  return {...l,...levCore(),max_loss:r(b>0?Math.max(+l.max_loss||0,.7*b)*k:Math.max(+l.max_loss||0,.7*a))}}
/** Botun yayımladığı ayar kopyası ölçeklenmiştir (çekirdek kurallar + büyütülmüş "En fazla kayıp"). Ayar dosyası
 *  okunamayıp bu kopya düzenlenecekse kullanıcının kendi değerleri (bot: settings.scale "raw") geri konur; yoksa
 *  Kaydet, ölçeklenmiş değerleri kalıcı ayar olarak yazardı. */
function rawSet(st: any): any{if(!st)return null;const o=JSON.parse(JSON.stringify(st));for(const k of ['lev','gspot'])if(o[k]?.raw){Object.assign(o[k],o[k].raw);delete o[k].raw}return o}
/** Futures'ta masayı durduran kayıp: ayardaki bütçeye göre hesaplanan sınır, masaya bütçeden az para geçtiyse aynı oranla
 *  küçülür (bot: kaldirac_gercek._loss_floor). 5 USDT'lik masada 28 USDT'lik sınır hiç tetiklenmezdi. */
function levLoss(l: any): number{const e=+levEff(l).max_loss||0,b=futBudget(l||{}),f=+(S as any)?.levr?.funded||0,x=f>0&&f<b?e*f/b:e,p=f>0?f:b;
  return Math.round((p>0&&x>=p?.7*p:x)*100)/100} // masadaki paradan büyük sınır hiç çalışmaz: paranın %70'i (bot: kaldirac_gercek.loss_cap)
/** Futures / Hisse ortak zarar sınırı [kalan, sınır]: botun o anki değeri; masadaki paradan fazlası kaybedilemeyeceği için onunla sınırlı.
 *  Üst kart, Ayarlar ve Hisse aynı sayıyı gösterir. Formda sınır / bütçe değiştirildiyse yeni ayarın önizlemesi. */
function levRisk(l: any): [number,number]{const R: any=(S as any)?.levr,o: any=((orig||S?.settings) as any)?.lev||{};l=l||{};
  const same=['max_loss','real_budget','auto'].every(k=>JSON.stringify(l[k])===JSON.stringify(o[k])),cap=Math.max(+R?.funded||0,+R?.equity||0);
  if(!same||!R||R.loss_max==null||R.loss_left==null||cap<.01)return [Math.max(0,levLoss(l)+Math.min(0,+R?.pnl||0)),levLoss(l)];
  const ml=Math.max(+R.loss_max||0,+R.loss_left||0);return cap>0?[Math.min(Math.max(0,+R.loss_left),Math.max(0,+R.equity||0)),Math.min(ml,cap)]:[Math.max(0,+R.loss_left),ml]}
const levLossT=(v: number): string=>U(v,v<10&&v%1?2:0);
/** Kazanç ayarı (bot/settings.py GSPOT_PRESET ile aynı): kayıtlı ayarda bu sürüm yoksa bir kez uygulanır; sonra kullanıcı istediği gibi değiştirir. */
const GS_PRESET={v:2,set:{max_coins:6,lot_tp_pct:1.8,step_pct:2.5,step3_pct:6,use_pct:95,stop_pct:10,vol_filter:2,max_loss:20}},LEV_PRESET={v:1,set:{real_lev:5}};
/** Global yenileyici (bot/global_yen.py): masa açık ve "Yenileyici yönetsin" kapatılmamışsa yeni alım kapısını haftalık test
 *  yönetir (özet: gyen). gyHold: yenileyici kapalı tutuyor · gsLive: botun gerçekte kullandığı kurallar (seçim varsa
 *  adım, kâr, stop, coin sayısı ondan; bot: gspot.cfg_of). Ayar formu kullanıcının kendi değerlerini gösterir (gsEff). */
function gyMan(g?: any): boolean{g=g||(orig||S?.settings as any)?.gspot||{};return g.on!==false&&g.yen!==false}
/** Al-kaç masa başına (ayar alkac.d.<masa>; Hisse, Futures ile aynı motorda: 'fut'). Masa yazılmazsa: herhangi birinde açık mı. Bot: alkac.on */
const AK_DESKS=['spot','global','fut','atilim','simya'],AK_AD: Record<string,string>={spot:'Spot',global:'Global',fut:'Futures ve Hisse',atilim:'Atılım',simya:'Simya'};
const akIn=(o: any,d?: string): boolean=>{const a: any=o?.alkac;if(!a||a.on===false)return !a;const f=(k: string)=>a.d?.[k]!==false;return d?f(d):AK_DESKS.some(f)};
function akOn(d?: string): boolean{const o: any=orig||S?.settings;return o?.alkac?akIn(o,d):(S as any)?.alkac?.on===true&&(!d||(S as any).alkac.d?.[d]!==false)}
function gyHold(g?: any): boolean{return !akOn('global') && gyMan(g)&&!((S as any)?.gyen?.open)}
/** Spot yenileyici (bot/spot_yen.py): Kademeli stratejide, parite TL ya da USDT iken ve "Yenileyici yönetsin" kapatılmamışsa
 *  Spot'un yeni alım kapısını ve dört kuralı haftalık test yönetir (özet: syen = {tl, usdt}; TL ve USDT çiftleri ayrı sınanır).
 *  syKind: seçili paritenin türü · syHold: yenileyici o türü kapalı tutuyor · syCfg: botun gerçekte kullandığı seçim. */
function sySt(st?: any): any{return st||orig||(S?.settings as any)||{}}
function syKind(st?: any): string{const q=sySt(st).quote??'USDT';return q==='TRY'?'tl':q==='USDT'?'usdt':''}
function syMan(st?: any): boolean{st=sySt(st);return st.spot?.yen!==false&&(st.strategy??'grid')==='grid'&&!!syKind(st)}
function syHold(st?: any): boolean{return !akOn('spot') && syMan(st)&&!((S as any)?.syen?.[syKind(st)]?.open)}
function syCfg(st?: any): any{return syMan(st)?(S as any)?.syen?.[syKind(st)]?.cfg||null:null}
function gsLive(g: any): any{const e=gsEff(g),c: any=(S as any)?.gyen?.cfg;
  return c&&gyMan(g)?{...e,step_pct:+c.step,lot_tp_pct:+c.tp,stop_pct:+c.stop,max_coins:+c.coins,coins:+c.uni,instant:true,trail:false}:e}
function gsEff(g: any): any{g=g||{};const b=+g.budget||0,a=splitAdd('gs',g),k=a>0&&b>0?(b+a)/b:1,r=(v: number)=>Math.round(v*100)/100;
  if(g.auto===false)return k>1?{...g,max_loss:r((+g.max_loss||0)*k)}:g;
  return {...g,max_loss:r(b>0?Math.max(+g.max_loss||0,.3*b)*k:Math.max(+g.max_loss||0,.3*a))}}
/** Bütçe alanının açıklaması: otomatik bölüştürmeyle para eklendiyse etkin bütçe gösterilir */
function budgetHint(d: 'fut'|'gs',base: string): string{const st=(draft as any)?.[d==='fut'?'lev':'gspot']||{},a=splitAdd(d,st),
    eff=(+(d==='fut'?st.real_budget:st.budget)||0)+a,R: any=(S as any)?.[d==='fut'?'levr':'gspotr'],f=d==='fut'?(R?.equity!=null?+R.equity:R?.funded!=null?+R.funded:null):(R?gReal(R):null),
    cut=d==='fut'?Math.max(0,+(S as any)?.xfer?.fcut||0):0, // aktarımın masadan aldığı para: başlıktaki bütçe bu yüzden alandakinden düşük
    etkin=Math.max(0,eff-cut),
    // masadaki gerçek para etkin bütçeden belirgin azsa (ör. para elle çekildi) yanına yazılır: bot sınırları ona göre küçültür
    low=f!=null&&etkin>0&&f<etkin*.9?` · masada şu an ${U(f,2)} var; bot bu kadarıyla çalışır`:'';
  return (a>0||cut>0?[a>0?`Otomatik bölüştürmeyle +${U(a,2)} eklendi`:'',cut>0?`Aktarımlar ${U(cut,2)} aldı`:''].filter(Boolean).join(' · ')+`; etkin bütçe ${U(etkin,2)}`:base)+low}
const MIN_ORDER=10;
const pctTL=(p)=>tl((draft.budget||0)*p/100,0);
const sizeTL=(p)=>{const v=(draft.budget||0)*p/100;return v<MIN_ORDER?`${tl(v,2)} (${MIN_ORDER} TL altı, alım yapılamaz)`:tl(v,0)};
function checks(d: Settings = draft, o: Settings = orig || ({} as Settings), diff = true): Check[] {
  const out=[],T=(v,dd=0)=>tl(v,dd);
  const b=+d.budget||0,k=+d.kasa||0,st=d.strategy,fee=((S?.fee||.0025)+(S?.slippage||.001))*100;
  const per=st==='grid'?b*d.grid.lot_pct/100:b*d.risk.trade_pct/100;
  const maxUse=st==='grid'?Math.min(per*d.grid.max_lots*d.grid.max_coins,b*(d.grid.use_pct??40)/100):per*d.risk.max_positions;
  const add=(lv,t,dsc)=>out.push({lv,t,dsc});
  const akc = akIn(d,'spot');
  if(b>0&&b<50&&spotLow(S?.strategies?.live))add('info','Masadaki para yetersiz',`Masada ${T(b)} var; Spot 50 TL'nin altında yeni alım açmaz. Hata ya da zarar değildir. ${spotNext()}`);
  else if(per<MIN_ORDER&&b>0)add('bad','Hiç alım yapılmaz',`Her alım ${T(per,2)} çıkıyor; bot ${MIN_ORDER} TL'nin altındaki emirleri göndermez. ${st==='grid'?'Kademe büyüklüğünü':'İşlem büyüklüğünü'} en az %${Math.ceil(MIN_ORDER*100/Math.max(b,1))} yap ya da bottaki parayı artır.`);
  const L=S?.strategies?.live,inv=L&&!L.locked?(L.positions||[]).reduce((a,p)=>a+(p.cost||0),0):0;
  if(d.live&&S?.okx&&S.okx.try!=null){
    const free=S.okx.try+(S.okx.usdt_tl||0); // TL + boştaki USDT/USDC/EUR'nun TL karşılığı
    if(free<1&&!inv)add('info','Masada para yok','OKX TR alım-satım hesabı boş; para gelene kadar Spot alım yapmaz. Hata ya da zarar değildir.');
    else if(free<per)add('bad','OKX\'te para yetmiyor',`Alım-satım hesabında ${T(free,2)} var; bir alım için ${T(per)} gerekir. Fonlama'dan Alım-satım'a aktar.`);
    else if(free+inv<b*0.97)add('warn2','OKX\'te para az',`Bot ${T(b)} ile çalışacak ama alım-satım hesabında ${T(free)} boşta${inv?` ve ${T(inv)} coinde`:''} var.`)}
  if(maxUse>b*1.001&&per>=MIN_ORDER)add('warn2','Para bütün kademelere yetmez',`Hepsi dolarsa ${T(maxUse)} gerekir, botta ${T(b)} var; son alımlar yapılamaz. ${st==='grid'?'Kademe ya da coin sayısını':'Pozisyon sayısını'} azalt veya parayı artır.`);
  if(k<b)add('warn2','Kasa bottaki paradan küçük',`Kasa ${T(k)}, botta ${T(b)}. Kasadan ekleme hiç çalışmaz; kasayı en az ${T(b)} yap.`);
  else if(d.topup.amount>0&&k-b<d.topup.amount)add('info','Kasadan ekleme yapılamaz',`Kasada eklenecek ${T(k-b)} kalıyor; ${T(d.topup.amount)}'lik ekleme için yetmez.`);
  const tp=st==='grid'?d.grid.lot_tp_pct:st==='dip'?d.dip.take_profit_pct:null;
  {const kb=kuralBad(d);if(kb)add('bad','Kural eksik',kb+'. Koşul ekle ya da hazır örneği yükle.')}
  if(!akc&&tp!=null&&tp<=fee*2)add('warn2','Kâr hedefi masrafı karşılamıyor',`Alış ve satışta toplam ~%${nf(fee*2,2)} komisyon ve kayma gidiyor; %${nf(tp,1)} kâr hedefi neredeyse hiç kazandırmaz.`);
  if(akc)add('info','Al-kaç açık',`Spot yeni alımı Al-kaç kuralıyla yapar: ${akRuleLine('spot')}. Kademe kârı ve eski strateji bu kontrolde sayılmaz.`);
  if(diff&&orig&&JSON.stringify(o)!==JSON.stringify(clean(d))){
    const ch=[];
    if(o.budget!==d.budget)ch.push(`Bottaki para ${T(o.budget)} → <b>${T(b)}</b>; fark ${b>o.budget?'kullanılabilir paraya eklenir':'kullanılabilir paradan düşülür'}, coinler satılmaz`);
    const oper=o.strategy==='grid'?o.budget*o.grid.lot_pct/100:o.budget*o.risk.trade_pct/100;
    if(Math.abs(oper-per)>.005)ch.push(`Her alım ${T(oper,oper<10?2:0)} → <b>${T(per,per<10?2:0)}</b>`);
    const ok_=o.budget*(1-o.risk.kill_pct/100),nk=b*(1-d.risk.kill_pct/100);if(Math.abs(ok_-nk)>.5)ch.push(`Acil fren ${T(ok_)} altı → <b>${T(nk)} altı</b>`);
    const od=o.budget*o.risk.daily_loss_pct/100,nd=b*d.risk.daily_loss_pct/100;if(Math.abs(od-nd)>.5)ch.push(`Günlük kayıp sınırı ${T(od)} → <b>${T(nd)}</b>`);
    if(o.strategy!==d.strategy)ch.push(`Strateji ${SNAMES[o.strategy]} → <b>${SNAMES[d.strategy]}</b>${o.live?'; eldeki coinler eski kuralıyla satılana kadar yeni alım yapılmaz':''}`);
    if((o.quote||'USDT')!==(d.quote||'USDT'))ch.push(`Yeni alımlar <b>${d.quote}</b> paritesinden yapılır; eldeki coinler kendi paritesinde satılır`);
    if(!!o.target?.on!==!!d.target?.on||(d.target?.on&&(o.target?.amount!==d.target?.amount||o.target?.mode!==d.target?.mode)))ch.push(d.target?.on?(d.target.mode==='total'?`Kasa dahil toplam para <b>${T(d.target.amount)}</b> olunca`:`Toplam kâr <b>${T(d.target.amount)}</b> olunca`)+' bütün coinler satılır ve bot durur':'Kâr hedefi kapanır; bot olduğu gibi devam eder');
    if(!!o.grid?.instant!==!!d.grid?.instant)ch.push(d.grid?.instant?'<b>Anlık alım</b> açılır: fiyat alım seviyesine değince hemen alır':'Anlık alım kapanır: 15 dakikalık mum kapanışı beklenir');
    if(o.paused!==d.paused)ch.push(d.paused?'Yeni alım <b>durur</b>; korumalar çalışmaya devam eder':'Bot yeniden alım yapmaya başlar');
    if(ch.length)add('info','Kaydedince ne olacak',ch.join('<br>'));
  }
  if(diff&&L&&!L.locked&&d.budget<(o.budget||0)){const cash=L.cash||0,cut=(o.budget||0)-d.budget;
    if(cut>cash)add('info','Bütçe yatırılmış paranın altına iniyor',`Boşta ${T(cash)} var; kalan ${T(cut-cash)} coinler satıldıkça düşülür. Hiçbir coin zorla satılmaz.`)}
  if(!out.some(x=>x.lv==='bad'||x.lv==='warn2'))out.unshift({lv:'ok',t:'Ayarlar uyumlu',dsc:akc?`Al-kaç · her alım ${T(per,per<10?2:0)} · acil fren ${T(b*(1-d.risk.kill_pct/100))} altında · günlük kayıp sınırı ${T(b*d.risk.daily_loss_pct/100)}`:`Her alım ${T(per,per<10?2:0)} · en çok ${T(Math.min(maxUse,b))} kullanılır · acil fren ${T(b*(1-d.risk.kill_pct/100))} altında · günlük kayıp sınırı ${T(b*d.risk.daily_loss_pct/100)}`});
  return out}
function homeChecks(){const el=document.getElementById('homeChk');if(!el)return;const st=S?.settings;
  if(!st||!st.grid||spotLow(S?.strategies?.live)){setH(el,'');return} // para yetersizken ayar uyarısı yanıltır: neden, masanın durumunda yazar
  let list=[];try{list=checks(st,st,false).filter(c=>c.lv==='bad'||c.lv==='warn2')}catch(e){}
  const html=list.length?`<section style="margin-top:12px"><div class="card chk">${list.map(c=>`<div class="ck ${c.lv}"><span class="ci">${ic(c.lv==='bad'?'i-stop':'i-info')}</span><div><b class="t">${c.t}</b><span class="d">${c.dsc}</span></div></div>`).join('')}
    <button class="btn sm" id="homeSet" type="button" style="margin:2px 0 10px">${ic('i-gear')}Ayarlara git</button></div></section>`:'';
  if(setH(el,html)){const b=document.getElementById('homeSet');if(b)b.onclick=()=>document.getElementById('openSet').click()}}
/** Bekleyen test isteği var mı (45 dakikadan eski istek beklenmez): sonuç gelene kadar geçmiş test dosyası her yüklemede okunur. */
const testPending=(): boolean=>{const r: any=orig?.test_req;return !!r?.ts&&Date.now()-r.ts<27e5&&r.ts!==B?.custom?.ts&&r.ts!==(B as any)?.lev?.ts};
function testInfo(){const req: any=orig?.test_req,cu=B?.custom;
  if(req&&req.desk!=='lev'&&testPending())return `<div class="ck info"><span class="ci">${ic('i-refresh')}</span><div><b class="t">Test çalışıyor…</b><span class="d">Son ${req.days||30} günün 15 dakikalık fiyatlarıyla deneniyor; ${TEST_T.spot[req.days]||TEST_T.spot[30]} sürer. Bot bu sırada çalışmaya devam eder.</span></div></div>`;
  if(cu&&B?.results){const r=B.results[cu.strategy]||Object.values(B.results)[0];
    if(cu.strategy==='kural'&&B.results.kural){const o=orig?.strategy&&orig.strategy!=='kural'?orig.strategy:'grid'; // kendi kuralın, şu anki (ya da Kademeli) ile yan yana
      return `<div class="ck ${r.pnl_pct>=0?'ok':'warn2'}"><span class="ci">${ic('i-flag')}</span><div class="ckw"><b class="t">Test sonucu: son ${B.days} gün</b>${cmpTable([['Kendi kuralım',B.results.kural,true],[SNAMES[o],B.results[o],false]])}<span class="d">${dt(B.generated)} · istediğin ayarlarla · ${B.symbols.length} coin · 15 dakikalık mum · ücret ve kayma dahil · hiç dokunmasan ${spc(B.hold_pct)}. Geçmiş sonuç geleceği garanti etmez.</span></div></div>`}
    return `<div class="ck ${r.pnl_pct>=0?'ok':'warn2'}"><span class="ci">${ic('i-flag')}</span><div><b class="t">Test sonucu: ${r.name} ${spc(r.pnl_pct)}</b><span class="d">${dt(B.generated)} · istediğin ayarlarla son ${B.days} gün · ${r.trades} satış · kazanma %${nf(r.win_rate,0)} · en büyük düşüş %${nf(r.max_drawdown,1)} · hiç dokunmasan %${nf(B.hold_pct)}</span></div></div>`}
  return ''}
function updateChecks(){const el=document.getElementById('checks');if(!el||!draft)return;
  const IC={bad:'i-stop',warn2:'i-info',info:'i-refresh',ok:'i-check'};
  const cl=checks(),bad=cl.filter(c=>c.lv==='bad'),wn=cl.filter(c=>c.lv==='warn2'),acc=el.closest('.acc') as HTMLElement,sum=document.getElementById('chkSum');
  if(sum)sum.textContent=bad.length?bad[0].t:wn.length?wn[0].t:'Ayarlar uyumlu';
  if(acc){acc.classList.toggle('c-red',!!bad.length);acc.classList.toggle('c-amber',!bad.length&&!!wn.length);acc.classList.toggle('c-violet',!bad.length&&!wn.length);if(bad.length)acc.classList.add('open')} // hata varsa kendiliğinden açılır
  el.innerHTML=cl.map(c=>`<div class="ck ${c.lv}"><span class="ci">${ic(IC[c.lv])}</span><div><b class="t">${c.t}</b><span class="d">${c.dsc}</span></div></div>`).join('')+testInfo()
   +`<div class="trun">${testDaysH()}<button class="btn sm" id="runTest">${ic('i-flag')}Bu ayarlarla son ${TEST_DAYS} günü test et</button></div>`;
  el.querySelectorAll<HTMLElement>('[data-td]').forEach(b=>b.onclick=()=>{TEST_DAYS=+b.dataset.td;updateChecks();levTestDraw()});
  const b=document.getElementById('runTest');if(b)b.onclick=()=>sendTest('spot')}
const SECTIONS=[
 {t:'Kasa',i:'i-wallet',f:[
  ['budget','Bottaki başlangıç parası','Botun işlem yaptığı para','TL',100,100,1e7,0],
  ['kasa','Kasa','Hesaptaki toplam; bot aşmaz','TL',500,500,1e8,0]]},
 {t:'Kasadan ekleme',i:'i-plus',f:[
  ['topup.amount','Ekleme tutarı','Her kâr hedefinde kasadan','TL',100,0,1e7,0],
  ['topup.profit_pct','Kâr hedefi','Son eklemeden beri','%',.5,.5,100,1],
  ['topup.days','Bekleme süresi','İki ekleme arasında en az','gün',1,0,365,0]]},
 {t:'Al-kaç',i:'i-flag',sw:[['alkac.maker','Ucuz giriş','Futures, Hisse ve Atılım emri önce 8 saniye kuyrukta bekletir; dolarsa daha az ücret ödenir, dolmazsa hemen piyasadan alır']],f:[
  ['alkac.lock_pct','Kilitlenen kâr','Al-kaç açıldığından beri gerçekleşen kârın yeni işleme ayrılmayan payı','%',5,0,80,0],
  ['alkac.cap_pct','Açık işlem sınırı','Bütün masalar birlikte paranın bu kadarını aşınca yeni alım durur','%',5,20,95,0]]},
 {t:'Koruma',i:'i-shield',sw:[['spot.hand_sync','Borsadaki elle işlemler','Açık: OKX TR\'de elle alınan, satılan ya da dönüştürülen coin masaya katılır ("borsadan alındı" yazar), bot kendi kuralıyla yönetir']],f:[
  ['risk.stop_pct','Zarar sınırı','Bu zararda otomatik satılır','%',.5,.5,50,1],
  ['risk.daily_loss_pct','Günlük kayıp sınırı',()=>`Şu an ${pctTL(draft.risk.daily_loss_pct)}; aşılırsa o gün alım yok`,'%',.5,.5,50,1],
  ['risk.kill_pct','Acil fren',()=>`${tl(draft.budget*(1-draft.risk.kill_pct/100),0)} altında her şey satılır`,'%',1,1,90,0],
  ['risk.max_positions','En fazla pozisyon','Aynı anda tutulan coin','adet',1,1,30,0],
  ['risk.trade_pct','İşlem büyüklüğü',()=>`Bottaki paranın; şu an ${sizeTL(draft.risk.trade_pct)}`,'%',1,1,100,0],
  ['risk.port_day_pct','Portföy günlük düşüş',()=>'Tüm masalar birlikte bu kadar düşünce yeni alım durur (Futures, hisse ve Simya\'da elle açılış da); açık pozisyonlar korunur. 0 = kapalı','%',.5,0,50,1],
  ['risk.port_week_pct','Portföy haftalık düşüş',()=>'Haftalık birleşik düşüş bu sınırı aşınca yeni alım durur (Futures, hisse ve Simya\'da elle açılış da). 0 = kapalı','%',.5,0,80,1]]},
 {t:'Kâr hedefi',i:'i-flag',f:[
  ['target.amount','Hedef kâr',()=>`Bu kârda her şey satılır, bot durur`,'TL',500,100,1e8,0]]},
 {t:'Futures',i:'i-layers',sw:[['lev.hand_sync','Borsadaki elle pozisyonlar','Açık: OKX Global vadelide elle açtığın pozisyon masaya katılır ("borsadan alındı" yazar); bot kendi zarar durdur, kâr al, kademe ve risk kurallarını uygular · kaldıraç ve teminat türüne dokunmaz'],['lev.auto','Otomatik kurallar','Açık: bot 2,5 yıllık geçmiş testle seçilen kurallarla çalışır ve her şey kasaya oranlanır; para ekleyince ayar gerekmez. Kapalı: aşağıdaki değerler elle girilir'],['lev.lad_on','Kademeli kâr alma','Yalnız kripto. Açık: 4 / 10 ATR kârda pozisyonun %50 / %75\'ini satar; ilk satıştan sonra stop girişe çekilir (zararla kapanmaz), kalan iz süren stopla yükselişte tutulur · küçük pozisyonda ilk kademede en az bir birim satılır · kapalı: eski çıkış (tek hedef). Kademeler pozisyon çubuğunda yeşil çentik · hissede kademe yok: tek hedef ve iz süren stop'],['lev.cross_ok','Ters pozisyona izin','Açık: Global spot uzun + Futures kısa aynı coinde durabilir (çift ücret) · kapalı: aynı coinde ters pozisyon açılmaz · iki masadan birinde Al-kaç açıksa bu izin uygulanmaz']],f:[
  ['lev.real_budget','Bütçe',()=>budgetHint('fut','Global fon hesabından futures\'a geçecek para'),'USDT',5,5,10000,0],
  ['lev.max_loss','En fazla kayıp',()=>{const l=(draft as any).lev||{},e=levEff(l),x=levRisk(l)[1];return x<+e.max_loss?`Şu an ${levLossT(x)}: sınır masadaki paraya göre küçülür`:l.auto!==false&&+e.max_loss>(+l.max_loss||0)?`Otomatik: şu an ${U(e.max_loss,0)} (bütçeyle büyür)`:+e.max_loss>(+l.max_loss||0)?`Eklenen parayla şu an ${U(e.max_loss,0)} (bütçeyle aynı oranda büyür)`:'Toplam zarar buna ulaşınca masa tamamen durur'},'USDT',5,1,10000,0],
  ['lev.real_lev','Kaldıraç','İzole marjin','x',1,1,20,0],
  ['lev.risk_pct','İşlem başına risk','Zarar durdurmaya kadar kaybedilecek; kasanın','%',.5,.5,5,1],
  ['lev.max_pos','En fazla pozisyon','Aynı anda açık','adet',1,1,10,0],
  ['lev.brk_h','Kırılım süresi','Fiyat son bu kadar saatin zirvesini/dibini kırınca işlem açılır; kısa = daha sık işlem','saat',1,4,48,0],
  ['lev.trend_h','Eğilim ortalaması','İşlem bu ortalamanın yönünde açılır','saat',10,50,280,0],
  ['lev.daily_loss_pct','Günlük zarar sınırı','Aşılırsa pozisyonlar kapanır, o gün işlem yok','%',1,1,20,0],
  ['lev.sl_atr','Zarar durdur mesafesi','Saatlik oynaklığın (ATR) katı','kat',.5,1,12,1],
  ['lev.tp_atr','Kâr al mesafesi','Saatlik oynaklığın (ATR) katı','kat',.5,1,40,1]]},
 {t:'Simya',i:'i-bolt',sw:[['meme.on','Ajanlar','Açık: Gözcü, Bekçi, Pump avcısı ve Çıkışçı tokenleri izler, karar verir · gerçek alım-satım Simya sekmesindeki masa anahtarıyla'],['meme.real','Gerçek masa','Açık: kararlar Simya cüzdanında gerçek parayla uygulanır (cüzdan bağlı olmalı) · kapalıyken eldeki tokenler satılır'],['meme.gate','Test kapısı','Açık (önerilen): son 7 günün denemeleri zarardaysa yeni otomatik alım durur · kapalı: bot denemelere bakmadan gerçek parayla alır'],['meme.hand_sync','Cüzdandaki elle işlemler','Açık: Simya cüzdanında elle alınan ya da gelen token masaya katılır ("cüzdandan alındı" yazar), bot kendi kuralıyla yönetir'],['meme.dust_auto','Küçük artıkları SOL\'a çevir','Açık: Simya cüzdanında 1 USDT\'nin altında kalan, masanın tutmadığı token artıkları 6 saatte bir kendiliğinden SOL\'a çevrilir, boşalan hesapların kirası geri alınır']],f:[
  ['meme.size_pct','Giriş payı','Her girişte cüzdandaki boş paranın. Pay 1 USDT altındaysa ve boş SOL yetiyorsa 1 USDT alınır. 0,02 SOL ücret payı kalır; 10 USDT sınırı yok','%',1,1,100,0],
  ['meme.max_pos','En fazla token','Aynı anda elde','adet',1,1,20,0],
  ['meme.tp_pct','Kâr al','Pump bu kadar yükselince ilk satış','%',5,5,1000,0],
  ['meme.tp_part','Kâr alda satılan','Kalanı iz süren stopla pump\'ı sürer; 100 = hepsi','%',5,10,100,0],
  ['meme.trail_from','İz süren stop başlangıcı','Bu kârdan sonra zirve izlenir','%',1,1,500,0],
  ['meme.trail_pct','Zirveden geri çekilme','Zirveden bu kadar dönünce satar','%',1,1,90,0],
  ['meme.sl_pct','Zarar kes','Alışın bu kadar altında satar','%',1,1,90,0],
  ['meme.max_hold_h','En uzun tutma','Sonra satılır','saat',1,1,72,0],
  ['meme.max_m5','Tepeden alma sınırı','Son 5 dk\'da bundan çok yükselmişse girmez','%',1,1,200,0],
  ['meme.min_liq','En az likidite','','USDT',1000,1000,1e7,0],
  ['meme.max_slip','Fiyat etkisi sınırı','Alımda bundan büyük fiyat etkisi varsa almaz','%',.5,.5,20,1],
  ['meme.max_loss','Toplam zarar freni',()=>+((draft as any).meme?.max_loss)>0?'Bu kadar zararda masa durur, tokenler satılır':'Kapalı (0): masa hiç durmaz','USDT',5,0,1e6,0]]},
 // Simya · kademeli kâr alma (bot/meme.py ladder_of): varsayılan açık; bozuk değer botta varsayılana döner
 {t:'Kademeli kâr alma',i:'i-pnl',sw:[['meme.ladder_on','Kademeli kâr al','Açık: kâr erken korunur; stop alışa çekilir, üç kademede satılır, kalan iz süren stopla sürer · kapalı: yalnız Simya › Kâr al kuralı']],f:[
  ['meme.be_pct','Stop alışa çekilir','Bu kârdan sonra stop alış fiyatında; halı çekme dışında zarar yok','%',1,1,500,0],
  ['meme.tp1_pct','1. kademe kârı','Bu kârda ilk satış','%',1,1,1000,0],
  ['meme.tp1_part','1. kademede satılan','Pozisyonun (ilk tutarın)','%',5,5,100,0],
  ['meme.tp3_pct','2. kademe kârı',()=>{const m=(draft as any).meme||{};return +m.tp3_pct<=+m.tp1_pct?'1. kademeden büyük olmalı; bot küçük olanı önce uygular':'Ara satış: 3. kademeye varamadan dönen yükselişte kâr alınır'},'%',1,1,1000,0],
  ['meme.tp3_part','2. kademede satılan','Pozisyonun (ilk tutarın)','%',5,5,100,0],
  ['meme.tp2_pct','3. kademe kârı',()=>{const m=(draft as any).meme||{};return +m.tp2_pct<=+m.tp3_pct?'2. kademeden büyük olmalı; bot küçük olanı önce uygular':'Bu kârda son satış'},'%',1,1,1000,0],
  ['meme.tp2_part','3. kademede satılan',()=>{const m=(draft as any).meme||{},t=(+m.tp1_part||0)+(+m.tp3_part||0)+(+m.tp2_part||0);return t>100?'Kademelerin toplamı %100\'ü geçiyor; fazlası sayılmaz':`Pozisyonun (ilk tutarın); kalan ${mmPct(Math.max(0,100-t))} iz süren stopla sürer`},'%',5,5,100,0]]},
 // Simya · Bekçi tuzak kontrolleri (bot/meme.py _trap): RugCheck raporu; rapor okunamazsa girilmez
 {t:'Bekçi kontrolleri',i:'i-shield',sw:[['meme.need_lp_lock','Havuz kilidi şart','Açık: likidite havuzunun en az %80\'i kilitli ya da yakılmış değilse girmez (halı çekme)'],
   ['meme.no_authority','Yetkisi açık tokene girme','Açık: mint (yeni token basma) ya da dondurma yetkisi duruyorsa girmez']],f:[
  ['meme.max_top10','İlk 10 cüzdan sınırı',()=>+((draft as any).meme?.max_top10)>0?'En büyük 10 cüzdanın payı bunu geçiyorsa girmez (havuz adresleri sayılmaz)':'Kapalı (0): cüzdan dağılımına bakılmaz','%',5,0,100,0],
  ['meme.min_age_min','En genç havuz','','dk',5,5,1440,0]]},
 {t:'Global spot',i:'i-globe',sw:[['gspot.yen','Yenileyici yönetsin','Açık: Global\'i yeni alıma haftalık test açar ya da kapalı tutar (Ajan masası › Global yenileyici) · kapalı: masa kendi ayarınla açık kalır'],['gspot.hand_sync','Borsadaki elle işlemler','Açık: OKX Global\'de elle alınan, satılan ya da dönüştürülen coin masaya katılır ("borsadan alındı" yazar), bot kendi kuralıyla yönetir'],['gspot.instant','Anlık alım','Açık: fiyat değince hemen alır · kapalı: 15 dk mum kapanışını bekler. Satış her zaman anlık'],['gspot.trail','Kârı izleyen stop','Kademe hedefin yarısına gelince stop alışa çekilir; hedefte hemen satılmaz, zirveden hedefin yarısı kadar dönünce satar'],['gspot.auto','Zarar sınırı bütçeyle büyüsün','Açık: En fazla kayıp, bütçenin %30\'undan küçük kalmaz; para ekleyince elle artırmak gerekmez']],f:[
  ['gspot.budget','Bütçe',()=>budgetHint('gs','Gerçek masanın kullanacağı en fazla para; alım anında Global fon hesabından işlem hesabına geçer'),'USDT',10,0,100000,0],
  ['gspot.max_loss','En fazla kayıp',()=>{const g=(draft as any).gspot||{},e=gsEff(g);return g.auto!==false&&+e.max_loss>(+g.max_loss||0)?`Otomatik: şu an ${U(e.max_loss,0)} (bütçeyle büyür)`:+e.max_loss>(+g.max_loss||0)?`Eklenen parayla şu an ${U(e.max_loss,0)} (bütçeyle aynı oranda büyür)`:'Toplam zarar buna ulaşınca yeni alım durur, elle yeniden başlatılır; eldeki coinler kurallarıyla satılır'},'USDT',5,1,100000,0],
  ['gspot.lot_pct','1. kademe','Bütçenin; en az 5 USDT olmalı','%',1,1,100,0],
  ['gspot.lot2_pct','2. kademe büyüklüğü','1. kademenin','%',5,10,100,0],
  ['gspot.lot3_pct','3. ve sonraki kademeler','1. kademenin','%',5,10,100,0],
  ['gspot.sma_hours','Ortalama süresi','1. kademe bu kadar saatin ortalamasına göre alınır','saat',4,4,72,0],
  ['gspot.step_pct','Kademe aralığı','Ortalamanın / son kademenin bu kadar altında alır','%',.1,.5,30,1],
  ['gspot.step3_pct','Geniş kademe aralığı','3. kademeden sonra','%',.1,.5,40,1],
  ['gspot.lot_tp_pct','Kademe kârı','Her kademe kendi alışının bu kadar üstünde satılır','%',.1,.3,50,1],
  ['gspot.stop_pct','Zarar sınırı','Ortalamanın bu kadar altında hepsi satılır','%',1,1,90,0],
  ['gspot.max_lots','En fazla kademe','Coin başına','adet',1,1,10,0],
  ['gspot.max_coins','En fazla coin','Aynı anda','adet',1,1,20,0],
  ['gspot.use_pct','Kullanım sınırı','Coinlere yatırılan toplam, bütçenin bu kadarını aşmaz','%',5,5,100,0],
  ['gspot.trend_filter_pct','Düşüş süzgeci','48 saatlik ortalama bundan fazla düşüyorsa yeni coin alınmaz; 0 kapalı','%',.5,0,50,1],
  ['gspot.vol_filter','Hacim süzgeci','Son mumun hacmi 24 saat ortalamasının bu katını aşarsa beklenir; 0 kapalı','kat',.5,0,50,1],
  ['gspot.coins','İzlenen coin','Hacmi en yüksek USDT pariteleri','adet',5,5,60,0]]},
 {t:'Aktarım ve KASA',i:'i-vault',xk:['xfer.auto_split'],sw:[['xfer.wd_on','Çekim izni','Açık: borsalardan KASA\'ya çekim yapılabilir (Kasalar › KASA). Kapalı: çekim isteği bot tarafından da reddedilir; borsalar arası aktarım etkilenmez'],['xfer.use_bot','Aktarımda botun parasını kullan','Açık: Kasalar › Tutar gir penceresi masa parasıyla açılır (%25 / %50 / Hepsi her zaman yalnız boştaki parayı kullanır). Penceredeki düğme kapatılırsa yalnız boştaki para gider; botun bütçesi düşmez. Kapalı: pencere yalnız boş parayla açılır'],['xfer.meme_on','Simya payı','Açık: OKX Global\'e dışarıdan yatırdığın ve (Bölüştür seçiliyken) OKX TR\'ye yatırdığın her paranın aşağıdaki yüzdesi SOL\'a çevrilip Simya cüzdanına gider. Simya öncelikli seçiliyse yatırmanın tamamı zaten Simya\'ya gider. Kapalı: pay ayrılmaz, birikim gönderilmez']],f:[
  ['xfer.meme_pct','Simya payı oranı','Her yeni yatırmadan Simya\'ya ayrılan pay; birikim 1 USDT\'yi geçince tek seferde gönderilir. Borsanın en az SOL çekimi daha yüksekse o tutar yazılır ve birikim ona ulaşınca gider (en çok %50)','%',1,0,50,0],
  ['xfer.daily_max','Günlük aktarım sınırı','Bir günde borsalardan en fazla gönderilecek','USDT',500,10,10000,0],
  ['xfer.sweep_pct','Kâr süpürme oranı','Futures kârının bu kadarı KASA\'ya gider; Çekim izni açıkken çalışır, 0 kapalı','%',5,0,100,0],
  ['xfer.sweep_days','Süpürme aralığı','Bu kadar günde bir','gün',1,1,90,0],
  ['xfer.sweep_min','En az süpürme kârı','Kâr bundan azsa gönderilmez','USDT',5,1,10000,0]]},
];
// "Kasa dahil toplam" seçiliyken hedef alanı: bottaki para + kasadaki yedek
const TGT_TOTAL=['target.amount','Hedef toplam para',()=>`Bot + kasa bu tutara ulaşınca her şey satılır`,'TL',500,100,1e8,0];
// Kademeli stratejide zarar sınırı, coin sayısı ve alım tutarı kendi ayarlarından gelir; genel alanlar gizlenir
const GRID_HIDE=new Set(['risk.stop_pct','risk.max_positions','risk.trade_pct']);
const LEV_KURAL_HIDE=new Set(['lev.brk_h','lev.trend_h']); // kendi kuralım seçiliyken kırılım/eğilim pencereleri kullanılmaz
function secFields(sec){const f=draft?.strategy==='grid'?sec.f.filter(f=>!GRID_HIDE.has(f[0])):sec.f;
  if(sec.t!=='Futures')return f;const src=levSrc((draft as any)?.lev);
  return src==='cekirdek'?f.filter(x=>!LEV_AUTO_F.has(x[0])||!!etk(x[0])):src==='kural'?f.filter(x=>!LEV_KURAL_HIDE.has(x[0])):f}
const STRAT_F={
 grid:[['grid.sma_hours','Ortalama süresi','1. alım bu ortalamanın altında yapılır','saat',2,4,72,0],
  ['grid.step_pct','1. ve 2. kademe aralığı','1. alım ortalamadan, 2. alım 1. alımdan bu kadar aşağıda','%',.5,.5,20,1],
  ['grid.step3_pct','3. ve sonraki kademe aralığı','Her yeni kademe bir öncekinden bu kadar aşağıda','%',.5,.5,30,1],
  ['grid.lot_pct','1. kademe tutarı',()=>`Bottaki paranın; şu an ${sizeTL(draft.grid.lot_pct)}`,'%',.5,.5,50,1],
  ['grid.lot2_pct','2. kademe tutarı',()=>`1. kademenin; ${tlk(draft.budget*draft.grid.lot_pct/100*(draft.grid.lot2_pct??100)/100)}`,'%',5,10,100,0],
  ['grid.lot3_pct','3. ve sonraki kademe tutarı',()=>`1. kademenin; her biri ${tlk(draft.budget*draft.grid.lot_pct/100*(draft.grid.lot3_pct??100)/100)}`,'%',5,10,100,0],
  ['grid.lot_tp_pct','Kademe kârı','Her kademe kendi alış fiyatının bu kadar üstünde ayrı satılır','%',.5,.5,50,1],
  ['grid.pos_tp_pct','Toplu kâr al','Açıkken kademeler tek tek satılmaz; fiyat bütün kademelerin alış ortalamasının bu kadar üstüne çıkınca hepsi birden satılır. 0 kapalı','%',.1,0,30,1],
  ['grid.max_lots','En fazla kademe','Bir coinde en çok kaç alım','adet',1,1,10,0],
  ['grid.max_coins','En fazla coin','Aynı anda tutulan coin','adet',1,1,100,0],
  ['grid.use_pct','Toplam kullanım sınırı',()=>`Coinlere en fazla; şu an ${pctTL(draft.grid.use_pct??40)}`,'%',1,5,100,2],
  ['grid.stop_pct','Toplu zarar sınırı','Fiyat alış ortalamasının bu kadar altına inerse bütün kademeler satılır','%',.5,1,50,1],
  ['grid.trend_filter_pct','Düşüş filtresi','Günde bu kadar düşen beklenir; 0 kapalı','%',.5,0,10,1],
  ['grid.vol_filter','Hacim patlaması filtresi','Hacim ortalamanın bu katını aşarsa alım beklenir; 0 kapalı','kat',.5,0,10,1]],
 dip:[['dip.dip_pct','Düşüş eşiği','Ortalamanın bu kadar altında alır','%',.5,.5,30,1],
  ['dip.rsi_max','Aşırı satım eşiği','RSI bu değerin altındayken alınır','',1,5,60,0],
  ['dip.take_profit_pct','Kâr hedefi','Bu kâra ulaşınca satılır','%',.5,.5,50,1],
  ['dip.max_hold_hours','En uzun bekleme','Bu süre dolunca satılır','saat',1,1,500,0]],
 trend:[['trend.trailing_pct','İz süren stop','Fiyat zirveden bu kadar geri çekilince satılır','%',.5,.5,30,1]],
 kural:[], // alan yok: kart kural yapıcıyı gösterir (kuralSpot)
};

/* ---------- Kural yapıcı (Kendi kuralım): Spot ve Futures aynı şemayı kullanır ----------
   Şema (bot/engine.py kural_temiz · bot/kaldirac.py kural_lev): koşul = {a:{ind,n}, op, b:{ind,n} | {num}};
   aynı listedeki koşullar VE ile bağlıdır. Spot: kural.long_in / long_out (mum 15 dk). Futures: lev.kural
   {dir, long_in, long_out, short_in, short_out} (mum 1 saat). Değişiklik taslakta kalır; Kaydet'e basınca geçerli olur. */
const K_MAX=4;
const K_IND: [string,string,string,string][]=[
  ['ema','EMA','i-trend','EMA: son N mumun ortalama fiyatı; yeni mumlar daha ağır basar, fiyatı yakından izler'],
  ['sma','SMA','i-chart','SMA: son N mumun düz ortalama fiyatı; daha yavaş, daha sakin bir çizgi'],
  ['rsi','RSI','i-bolt','RSI: 0–100 arası güç göstergesi; 70 üstü çok alınmış, 30 altı çok satılmış sayılır'],
  ['price','Fiyat','i-coins','Fiyat: son kapanan mumun kapanış fiyatı'],
  ['num','Sayı','i-calx','Sayı: sabit bir değer; ör. RSI için 50, 30 ya da 70']];
const K_OPS: [string,string,string,string][]=[
  ['cross_up','yukarı keser','↗','Soldaki, sağdakinin altındayken üstüne çıktığı mumda (bir kez)'],
  ['cross_down','aşağı keser','↘','Soldaki, sağdakinin üstündeyken altına indiği mumda (bir kez)'],
  ['gt','büyüktür','>','Soldaki, sağdakinden büyük olduğu sürece'],
  ['lt','küçüktür','<','Soldaki, sağdakinden küçük olduğu sürece']];
const kE=(n: number)=>({ind:'ema',n});
const K_EX=(): any=>({long_in:[{a:kE(9),op:'cross_up',b:kE(21)},{a:{ind:'rsi',n:14},op:'gt',b:{num:50}}],long_out:[{a:kE(9),op:'cross_down',b:kE(21)}]});
const K_EX_LEV=(): any=>({dir:'both',...K_EX(),short_in:[{a:kE(9),op:'cross_down',b:kE(21)},{a:{ind:'rsi',n:14},op:'lt',b:{num:50}}],short_out:[{a:kE(9),op:'cross_up',b:kE(21)}]});
const kList=(p: string): any[]=>{const l=P(draft,p);return Array.isArray(l)?l:[]};
const kKind=(s: any): string=>s&&'num' in s?'num':String(s?.ind||'');
const kNumT=(v: number): string=>String(Math.round(+v*1e6)/1e6).replace('.',',');
function kSideT(s: any): string{const k=kKind(s);return k==='num'?kNumT(s.num):k==='price'?'Fiyat':`${k.toUpperCase()} ${s?.n??''}`}
const kOpT=(op: string): string=>(K_OPS.find(o=>o[0]===op)||K_OPS[0])[1];
/** Karşılaştırması anlamsız çiftler: RSI 0–100 arasındadır, fiyat türünden (EMA/SMA/Fiyat) bir değerle karşılaştırılmaz. */
function kOdd(c: any): boolean{const a=kKind(c?.a),b=kKind(c?.b),px=(k: string)=>k==='ema'||k==='sma'||k==='price';return (a==='rsi'&&px(b))||(px(a)&&b==='rsi')}
/** Futures'ta sinyali kim üretiyor (bot: kaldirac.sinyal_modu ile aynı). */
function levSrc(l: any): 'cekirdek'|'elle'|'kural'{return l?.auto!==false?'cekirdek':l?.kural_on?'kural':'elle'}
/** Futures'ta kullanılan listeler (yöne göre) ve hepsinin geçerli olup olmadığı: giriş dolu olmalı, çıkış boş kalabilir. */
function levKLists(k: any): [string,string,string,string,string,boolean][]{const d=k?.dir||'both',o: [string,string,string,string,string,boolean][]=[];
  if(d!=='short')o.push(['lev.kural.long_in','Uzun aç','Hepsi birlikte sağlanınca UZUN açar','i-buy','green',true],['lev.kural.long_out','Uzunu kapat','Hepsi birlikte sağlanınca kapatır; boşsa zarar durdur / kâr al kapatır','i-sell','gray',false]);
  if(d!=='long')o.push(['lev.kural.short_in','Kısa aç','Hepsi birlikte sağlanınca KISA açar','i-sell','red',true],['lev.kural.short_out','Kısayı kapat','Hepsi birlikte sağlanınca kapatır; boşsa zarar durdur / kâr al kapatır','i-buy','gray',false]);
  return o}
function kuralBox(path: string,title: string,sub: string,icon: string,color: string,need: boolean): string{const l=kList(path);
  const rows=l.map((c,i)=>`${i?'<div class="kand"><i></i><b>VE</b><i></i></div>':''}<div class="kr" data-ki="${i}"><button type="button" class="kp" data-kp="a">${escH(kSideT(c.a))}</button><button type="button" class="kp kop" data-kp="op"><em>${(K_OPS.find(o=>o[0]===c.op)||K_OPS[0])[2]}</em>${kOpT(c.op)}</button><button type="button" class="kp" data-kp="b">${escH(kSideT(c.b))}</button>${need&&l.length<2?'<span class="kx"></span>':`<button type="button" class="kx" data-kdel aria-label="Koşulu sil">${ic('i-trash')}</button>`}</div>${kOdd(c)?`<div class="kw">${ic('i-info')}<span>RSI 0–100 arasındadır; fiyatla ya da ortalamayla karşılaştırmak anlamlı sonuç vermez. Karşısına bir sayı koy.</span></div>`:''}`).join('');
  return `<div class="kb" data-kb="${path}"><div class="kbh"><span class="kbi c-${color}">${ic(icon)}</span><div><b>${title}</b><small>${sub}</small></div><em>${l.length}/${K_MAX}</em></div>
    ${rows||`<div class="kemp">Koşul yok</div>`}
    ${l.length<K_MAX?`<button type="button" class="kadd" data-kadd>${ic('i-plus')}Koşul ekle</button>`:''}</div>`}
const kGloss=(bar: string): string=>`<div class="kgl"><div><b>EMA</b><span>son N mumun ortalama fiyatı (yeni mumlar ağırlıklı)</span></div><div><b>SMA</b><span>son N mumun düz ortalama fiyatı</span></div><div><b>RSI</b><span>0–100 güç göstergesi (70 üstü çok alınmış, 30 altı çok satılmış)</span></div><div><b>Mum</b><span>${bar}</span></div></div>`;
/** Spot › Kendi kuralım kartı */
function kuralSpot(): string{
  return kGloss('bu masada 15 dakika; karar, kapanan mumla verilir')
    +kuralBox('kural.long_in','Alış koşulları','Hepsi birlikte sağlanınca alır','i-buy','green',true)
    +kuralBox('kural.long_out','Satış koşulları','Hepsi birlikte sağlanınca satar','i-sell','red',true)
    +`<p class="hint khint">Zarar sınırı ortak ayardan gelir: alıştan ${pc(draft.risk.stop_pct)} aşağıda satılır (Koruma). Her alım ${sizeTL(draft.risk.trade_pct)}, en fazla ${draft.risk.max_positions} coin. Haber yasağı, piyasa anahtarı ve kara liste bu kuralda da geçerlidir.</p>
    <button type="button" class="btn sm kex" id="kEx">${ic('i-refresh')}Hazır örneği yükle</button>`}
/** Futures › sinyal kaynağı seçimi ve kural yapıcı (Otomatik kurallar kapalıyken) */
function kuralLev(): string{const l: any=(draft as any).lev||{},src=levSrc(l);
  if(src==='cekirdek')return `<p class="hint ksrc">Kendi giriş/çıkış koşullarınla işlem açtırmak için <b>Otomatik kurallar</b>ı kapat, sonra <b>Kendi kuralım</b>ı seç.${l.kural_on?' Kayıtlı kuralın duruyor; otomatik açıkken kullanılmaz.':''}</p>`;
  let h=`<div class="fgh ksh">${ic('i-target')}Sinyal kaynağı</div><div class="tiles k2" data-g="levsrc">${tile(src==='elle','elle','i-gear','Elle ayar','kırılım + eğilim')}${tile(src==='kural','kural','i-list','Kendi kuralım','kendi koşulların')}</div>`;
  if(src!=='kural')return h;
  const k=l.kural||{},d=k.dir||'both';
  h+=`<div class="fgh ksh">${ic('i-layers')}Yön</div><div class="tiles" data-g="levdir">${tile(d==='both','both','i-refresh','İkisi','uzun ve kısa')}${tile(d==='long','long','i-buy','Yalnız uzun','yükselişe')}${tile(d==='short','short','i-sell','Yalnız kısa','düşüşe')}</div>`
    +kGloss('bu masada 1 saat; karar, kapanan mumla verilir')
    +levKLists(k).map(([p,t,s,i,c,n])=>kuralBox(p,t,s,i,c,n)).join('')
    +`<p class="hint khint">Çıkış: zarar durdur ${kNumT(+l.sl_atr||6)} ATR, kâr al ${kNumT(+l.tp_atr||24)} ATR (aşağıdan değişir), kâra geçince iz süren stop. Kaldıraç, işlem başına risk, günlük zarar sınırı ve tasfiye koruması aynen geçerlidir.</p>
    <button type="button" class="btn sm kex" id="kExL">${ic('i-refresh')}Hazır örneği yükle</button>`
    +`<div class="ktest" id="levTest"></div>`;
  return h}
/** Kural taslağı kaydedilebilir mi (Kaydet bunu denetler): Spot'ta iki liste de dolu; Futures'ta seçili yönlerin girişi dolu. */
function kuralBad(d: any=draft): string{
  if(d?.strategy==='kural'&&(!(d.kural?.long_in||[]).length||!(d.kural?.long_out||[]).length))return 'Kendi kuralım: alış ve satış için en az birer koşul gerekli';
  const l=d?.lev;if(levSrc(l)==='kural'){const k=l.kural||{},dr=k.dir||'both';
    if((dr!=='short'&&!(k.long_in||[]).length)||(dr!=='long'&&!(k.short_in||[]).length))return 'Futures › Kendi kuralım: açılış için en az bir koşul gerekli'}
  return ''}
/** Bir yanı seçme alt sayfası: gösterge karoları + mum sayısı / sayı. Tamam'a basınca taslağa yazılır. */
function openKSide(path: string,i: number,w: 'a'|'b'){const c=kList(path)[i];if(!c)return;
  const q=document.getElementById('qsh');q.dataset.n='';qHead('i-list','Vazgeç');document.getElementById('qTitle').textContent=w==='a'?'Sol taraf':'Sağ taraf';
  const kinds=K_IND.filter(k=>w==='b'||k[0]!=='num');let kind=kKind(c[w])||'ema',n=+c[w]?.n||(kind==='rsi'?14:9),num=c[w]?.num??50,bad=false;
  const draw=()=>{const isN=kind==='ema'||kind==='sma'||kind==='rsi',quick=kind==='rsi'?[7,14,21]:[9,21,50,100,200];
    document.getElementById('qText').innerHTML=`<div class="xfs ksheet">
      <div class="tiles" style="grid-template-columns:repeat(${kinds.length},minmax(0,1fr))">${kinds.map(([k,nm,ico])=>`<button type="button" class="tile ${k===kind?'on':''}" data-kk="${k}"><span class="ic">${ic(ico)}</span><span class="nm">${nm}</span></button>`).join('')}</div>
      <p class="kdesc">${kinds.find(k=>k[0]===kind)[3]}</p>
      ${isN?`<div class="field" id="kNf"><div class="lb"><b>Mum sayısı (N)</b><span class="h">2 ile 200 arası; küçük sayı hızlı tepki, büyük sayı sakin</span><em></em></div>
        <div class="step"><button type="button" data-kd="-1" aria-label="Azalt">${ic('i-minus')}</button><label class="sv"><input inputmode="numeric" id="kN" value="${n}"><span class="u">mum</span></label><button type="button" data-kd="1" aria-label="Artır">${ic('i-plus')}</button></div></div>
        <div class="kq">${quick.map(v=>`<button type="button" data-kq="${v}" class="${v===n?'on':''}">${v}</button>`).join('')}</div>`:''}
      ${kind==='num'?`<div class="field" id="kNf"><div class="lb"><b>Sayı</b><span class="h">Karşılaştırılacak sabit değer</span><em></em></div>
        <div class="step"><button type="button" data-kd="-1" aria-label="Azalt">${ic('i-minus')}</button><label class="sv"><input inputmode="decimal" id="kN" value="${kNumT(num)}"></label><button type="button" data-kd="1" aria-label="Artır">${ic('i-plus')}</button></div></div>
        <div class="kq">${[30,50,70].map(v=>`<button type="button" data-kq="${v}" class="${v===num?'on':''}">${v}</button>`).join('')}</div>`:''}
      <button type="button" class="btn primary xgo" id="kGo">${ic('i-check')}Tamam</button></div>`;
    const inp=document.getElementById('kN') as HTMLInputElement,f=document.getElementById('kNf');
    const chk=()=>{if(!inp)return;const isNum=kind==='num',v=isNum?parseFloat(inp.value.replace(',','.')):parseInt(inp.value,10);
      bad=isNum?!(isFinite(v)&&v>=0&&v<=1e9):!(v>=2&&v<=200&&String(v)===inp.value.trim());
      f.querySelector('.step').classList.toggle('bad',bad);f.querySelector('em').textContent=bad?(isNum?'0 ya da daha büyük bir sayı yaz':'2 ile 200 arasında tam sayı olmalı'):'';
      if(!bad){if(isNum)num=v;else n=v}inp.style.width=(Math.max(1,inp.value.length)+.4)+'ch';
      (document.getElementById('kGo') as HTMLButtonElement).disabled=bad};
    if(inp){inp.oninput=chk;chk()}else bad=false;
    q.querySelectorAll<HTMLElement>('[data-kk]').forEach(b=>b.onclick=()=>{kind=b.dataset.kk;if(kind==='rsi'&&![7,14,21].includes(n))n=14;draw()});
    q.querySelectorAll<HTMLElement>('[data-kq]').forEach(b=>b.onclick=()=>{if(kind==='num')num=+b.dataset.kq;else n=+b.dataset.kq;draw()});
    q.querySelectorAll<HTMLElement>('[data-kd]').forEach(b=>b.onclick=()=>{if(kind==='num')num=Math.max(0,Math.round((num+(+b.dataset.kd))*1e6)/1e6);else n=Math.min(200,Math.max(2,n+(+b.dataset.kd)));draw()});
    document.getElementById('kGo').onclick=()=>{if(bad)return;c[w]=kind==='num'?{num}:kind==='price'?{ind:'price'}:{ind:kind,n};q.hidden=true;renderForm()}};
  draw();q.hidden=false}
/** İşlem seçme alt sayfası: dokununca taslağa yazılır. */
function openKOp(path: string,i: number){const c=kList(path)[i];if(!c)return;
  const q=document.getElementById('qsh');q.dataset.n='';qHead('i-list','Vazgeç');document.getElementById('qTitle').textContent='Karşılaştırma';
  document.getElementById('qText').innerHTML=`<div class="xfs ksheet"><div class="kops">${K_OPS.map(([k,nm,g,ds])=>`<button type="button" class="${k===c.op?'on':''}" data-ko="${k}"><em>${g}</em><b>${nm}</b><small>${ds}</small></button>`).join('')}</div>
    <p class="hint">“Keser” koşulu yalnız kesişimin olduğu mumda sağlanır; “büyüktür / küçüktür” koşulu durum sürdükçe sağlanır.</p></div>`;
  q.querySelectorAll<HTMLElement>('[data-ko]').forEach(b=>b.onclick=()=>{c.op=b.dataset.ko;q.hidden=true;renderForm()});q.hidden=false}
function bindKural(f: HTMLElement){
  f.querySelectorAll<HTMLElement>('.kb').forEach(box=>{const path=box.dataset.kb,keep=()=>{OPEN.add(path.startsWith('lev.')?'Futures':'strat')};
    box.querySelectorAll<HTMLElement>('.kr').forEach(r=>{const i=+r.dataset.ki;
      r.querySelectorAll<HTMLElement>('[data-kp]').forEach(b=>b.onclick=()=>{keep();const w=b.dataset.kp;if(w==='op')openKOp(path,i);else openKSide(path,i,w as 'a'|'b')});
      const x=r.querySelector<HTMLElement>('[data-kdel]');if(x)x.onclick=()=>{keep();kList(path).splice(i,1);renderForm()}});
    const add=box.querySelector<HTMLElement>('[data-kadd]');
    if(add)add.onclick=()=>{keep();let l=P(draft,path);if(!Array.isArray(l)){l=[];SETP(draft,path,l)}
      if(l.length<K_MAX){l.push({a:{ind:'rsi',n:14},op:/_in$/.test(path)===/long/.test(path)?'gt':'lt',b:{num:50}});renderForm()}}});
  const ex=document.getElementById('kEx');if(ex)ex.onclick=()=>{(draft as any).kural=K_EX();OPEN.add('strat');renderForm()};
  const exl=document.getElementById('kExL');if(exl)exl.onclick=()=>{const d=(draft as any).lev.kural?.dir||'both';(draft as any).lev.kural={...K_EX_LEV(),dir:d};OPEN.add('Futures');renderForm()};
  f.querySelectorAll<HTMLElement>('[data-g=levsrc] .tile').forEach(b=>b.onclick=()=>{const l=(draft as any).lev;l.kural_on=b.dataset.t==='kural';
    if(l.kural_on&&!(l.kural?.long_in?.length||l.kural?.short_in?.length))l.kural=K_EX_LEV(); // ilk seçimde hazır örnekle başlar
    OPEN.add('Futures');renderForm()});
  f.querySelectorAll<HTMLElement>('[data-g=levdir] .tile').forEach(b=>b.onclick=()=>{const l=(draft as any).lev;l.kural={...K_EX_LEV(),...(l.kural||{}),dir:b.dataset.t};
    for(const k of ['long_in','short_in'])if(!(l.kural[k]||[]).length)l.kural[k]=K_EX_LEV()[k]; // yeni açılan yönün girişi boş kalmasın
    OPEN.add('Futures');renderForm()});
  levTestDraw()}

/* ---------- geçmiş test: süre seçimi ve yan yana karşılaştırma (Spot: Kontrol kartı · Futures: kural kartı) ---------- */
let TEST_DAYS=30;
const TEST_T: Record<string,Record<number,string>>={spot:{7:'1–2 dakika',30:'3–4 dakika',90:'10–12 dakika'},lev:{7:'yaklaşık 1 dakika',30:'1–2 dakika',90:'2–3 dakika'}};
const testDaysH=(): string=>`<div class="tdays">${[7,30,90].map(d=>`<button type="button" data-td="${d}" class="${d===TEST_DAYS?'on':''}"><b>${d}</b><small>gün</small></button>`).join('')}</div>`;
/** Yan yana sonuç tablosu: [ad, sonuç, vurgulu mu] */
function cmpTable(rows: [string,any,boolean][]): string{rows=rows.filter(r=>r[1]);if(!rows.length)return ''; // sonuçsuz (yarıda kalmış) testte boş tablo çizilmez
  return `<div class="cmp"><div class="cmt"><div class="cmh"><span></span><span>Getiri</span><span>İşlem</span><span>Kazanma</span><span>En büyük düşüş</span></div>${rows.map(([n,r,on])=>`<div class="cmr${on?' on':''}"><b>${n}</b><span class="${cls(r.pnl_pct)}">${spc(r.pnl_pct)}</span><span>${r.trades}</span><span>%${nf(r.win_rate,0)}</span><span>%${nf(r.max_drawdown,1)}</span></div>`).join('')}</div></div>`}
function sendTest(desk: 'spot'|'lev'){const s0=clean(draft);delete s0.test_req;delete s0._bad;
  const bad=desk==='lev'?kuralBad({lev:s0.lev}):kuralBad({strategy:s0.strategy,kural:s0.kural});if(bad){toast(bad);return}
  const keep=JSON.parse(JSON.stringify(orig));keep.test_req={ts:Date.now(),s:s0,days:TEST_DAYS,...(desk==='lev'?{desk:'lev'}:{})};
  save(keep,`Test istendi; sonuç ${TEST_T[desk][TEST_DAYS]} içinde burada görünür. Ayarların değişmedi.`,true)}
function levTestDraw(){const el=document.getElementById('levTest');if(!el||!draft)return;
  const req: any=orig?.test_req,lv: any=(B as any)?.lev,run=req&&req.desk==='lev'&&testPending(); // Spot ile aynı ölçüt: 45 dakikadan eski istek beklenmez
  let h=`<div class="fgh ksh">${ic('i-flag')}Geçmiş test</div>`;
  if(run)h+=`<div class="ktr">${ic('i-refresh')}<div><b>Test çalışıyor…</b><span>Son ${req.days||30} günün saatlik fiyatlarıyla deneniyor; ${TEST_T.lev[req.days]||TEST_T.lev[30]} sürer. Bot bu sırada çalışmaya devam eder.</span></div></div>`;
  else if(lv?.results&&!lv.results.kural&&!lv.results.cekirdek)h+=`<p class="hint"><span>${escH(lv.err||'Test çalıştırılamadı; ayarları kontrol edip yeniden dene')}.</span></p>`; // test yarıda kaldı: yalnız açıklama
  else if(lv?.results){const R=lv.results;
    h+=cmpTable([['Kendi kuralım',R.kural,true],['Otomatik kurallar',R.cekirdek,false]])
      +`<p class="hint"><span>${dt(lv.generated)} · son ${lv.days} gün · ${(lv.symbols||[]).length} coin · saatlik mum · ücret ve kayma dahil · hiç dokunmasan ${spc(lv.hold_pct||0)}.</span>${R.kural?` <span>Kuralın ${R.kural.long} uzun, ${R.kural.short} kısa işlem açtı.</span>`:''}${lv.err?` <span>${escH(lv.err)}.</span>`:''} <span>Sinyal motorunun benzetimidir; geçmiş sonuç geleceği garanti etmez.</span></p>`}
  h+=`${testDaysH()}<button type="button" class="btn sm ktb" id="runLevTest">${ic('i-flag')}Kuralımı son ${TEST_DAYS} günde test et</button>
    <p class="hint">Kaydetmeden dener: kendi kuralın ile Otomatik kurallar aynı mumlarda yan yana gösterilir.</p>`;
  el.innerHTML=h;
  el.querySelectorAll<HTMLElement>('[data-td]').forEach(b=>b.onclick=()=>{TEST_DAYS=+b.dataset.td;levTestDraw();updateChecks()});
  document.getElementById('runLevTest').onclick=()=>sendTest('lev')}

let OPEN=new Set();
function accOpen(id,title,icon,color,sum,dirty){return `<section class="acc c-${color}${OPEN.has(id)?' open':''}" data-acc="${id}"><button class="acch" type="button"><span class="aic">${ic(icon)}</span><span class="att"><b>${title}</b><small>${sum}</small></span>${dirty?'<i class="dot"></i>':''}<svg class="i chev"><use href="#i-back"/></svg></button><div class="accb">`}
const ACC_END='</div></section>';
function secDirty(keys){return keys.some(k=>JSON.stringify(P(draft,k))!==JSON.stringify(P(orig,k)))}
const pc=v=>'%'+String(v).replace('.',',');
const SUMS={
 'Al-kaç':()=>{const a: any=(draft as any).alkac||{};const f=akIn(draft,AK_OF[STAB]),t=STAB==='fut'?akIn(draft,'atilim'):f;return !f&&!t?'Bu masada kapalı · eski kural geçerli':f!==t?(f?'Futures ve Hisse açık · Atılım kapalı':'Futures ve Hisse kapalı · Atılım açık'):`Açık · kârın %${nf(+(a.lock_pct??40),0)} kadarı kilitli · açık işlem sınırı %${nf(+a.cap_pct||70,0)}`},
 'Kasa':()=>`${tl(draft.budget,0)} botta · kasa ${tl(draft.kasa,0)}`,
 'Kasadan ekleme':()=>`+${tl(draft.topup.amount,0)} · ${pc(draft.topup.profit_pct)} kârda · ${draft.topup.days} gün arayla`,
 'Kâr hedefi':()=>{const t=draft.target||{on:false,amount:20000},tot=t.mode==='total',a=tl(t.amount,0);
   return t.on?(tot?`Açık · kasa dahil ${a} olunca her şey satılır`:`Açık · +${a} kârda her şey satılır`):`Kapalı · ${tot?'kasa dahil ':'kâr '}${a}`},
 'Koruma':()=>akForm()||draft.strategy==='grid'?`Günlük ${pc(draft.risk.daily_loss_pct)} · acil fren ${pc(draft.risk.kill_pct)}`:`Zarar ${pc(draft.risk.stop_pct)} · günlük ${pc(draft.risk.daily_loss_pct)} · acil fren ${pc(draft.risk.kill_pct)}`,
 grid:()=>`${(()=>{const l=draft.budget*draft.grid.lot_pct/100,a=(draft.grid.lot2_pct??100)/100,c=(draft.grid.lot3_pct??100)/100;return a===1&&c===1?tlk(l)+' kademe':`${nfk(l)} → ${nfk(l*a)} → ${tlk(l*c)}`})()} · ${draft.grid.max_coins} coine kadar · en çok ${tl(draft.budget*(draft.grid.use_pct??40)/100,0)}${draft.grid.instant?' · anlık alım':''}`,
 dip:()=>`Düşüş ${pc(draft.dip.dip_pct)} · kâr ${pc(draft.dip.take_profit_pct)} · en çok ${draft.dip.max_hold_hours} saat`,
 trend:()=>`İz süren stop ${pc(draft.trend.trailing_pct)}`,
 kural:()=>{const k=(draft as any).kural||{};return `${(k.long_in||[]).length} alış · ${(k.long_out||[]).length} satış koşulu · zarar sınırı ${pc(draft.risk.stop_pct)}`},
 'Futures':()=>{const l=levEff((draft as any).lev);return `${l.on===false?'Kapalı':!akOn('fut')&&l.auto!==false&&(S as any)?.kyen?.closed===true?'Açık · yeni kripto girişi kapalı (kural testte)':akOn('fut')?'Açık · Al-kaç':'Açık'} · bütçe ${U(futBudget(l),futBudget(l)<10?2:0)} · ${l.real_lev??3}x${l.auto!==false?' · kural otomatik':` · en fazla ${levLossT(levRisk((draft as any).lev)[1])} kayıp`}${levSrc(l)==='kural'?' · kendi kuralın':''}`},
 'Simya':()=>{const m=(draft as any).meme||{};return m.on===false?'Kapalı':akOn('simya')?`${m.real?'Gerçek masa açık · Al-kaç':'Gerçek masa kapalı'} · ${akEnd('simya')}`:`${m.real?((S as any)?.memer?.gate?'Gerçek masa açık · yeni otomatik alım kapalı (kapı)':'Gerçek masa açık'):'Gerçek masa kapalı'} · giriş %${nf(+m.size_pct||15,0)} · en fazla ${+m.max_pos||10} token · kâr al %${nf(+m.tp_pct||50,0)}`},
 'Kademeli kâr alma':()=>{const m=(draft as any).meme||{};return m.ladder_on===false?'Kapalı · yalnız kâr al kuralı':`Stop alışa ${spc(+m.be_pct||0,0)} · ${spc(+m.tp1_pct||0,0)} kârda ${mmPct(+m.tp1_part||0)} · ${spc(+m.tp3_pct||0,0)} kârda ${mmPct(+m.tp3_part||0)} · ${spc(+m.tp2_pct||0,0)} kârda ${mmPct(+m.tp2_part||0)}`},
 'Bekçi kontrolleri':()=>{const m=(draft as any).meme||{},a=[m.need_lp_lock!==false?'havuz kilidi':'',m.no_authority!==false?'yetkiler':'',+m.max_top10>0?`ilk 10 cüzdan ${mmPct(+m.max_top10)}`:''].filter(Boolean);return a.length?a.join(' · '):'Tuzak kontrolleri kapalı'},
 'Global spot':()=>{const g=(draft as any).gspot||{};return g.on===false?'Kapalı':akOn('global')?`Açık · Al-kaç · bütçe ${U((+(g.budget??50)||0)+splitAdd('gs',g),0)}`:`${gyHold(g)?'Yeni alım kapalı (yenileyici)':'Açık'} · bütçe ${U((+(g.budget??50)||0)+splitAdd('gs',g),0)} · kademe kârı ${pc(g.lot_tp_pct??3.5)} · ${g.max_coins??5} coin`},
 'Aktarım ve KASA':()=>{const x=(draft as any).xfer||{};return `Günde en çok ${U(x.daily_max||10000,0)} · ${+x.sweep_pct>0&&x.wd_on?`kârın ${pc(x.sweep_pct)}'i ${x.sweep_days} günde bir KASA'ya`:+x.sweep_pct>0?'çekim izni kapalı, kâr süpürülmez':'kâr süpürme kapalı'}${x.meme_on!==false&&+x.meme_pct>0?` · Simya payı ${pc(+x.meme_pct)}`:' · Simya payı kapalı'}`}};
const SEC_C={'Al-kaç':'gold','Global spot':'teal','Futures':'violet','Simya':'amber','Kademeli kâr alma':'green','Bekçi kontrolleri':'red','Kasa':'teal','Kasadan ekleme':'teal','Koruma':'red','Kâr hedefi':'green','Aktarım ve KASA':'amber'};
/** Aday kutularının durum rengi (tüm masalarda aynı): hazır yeşil, elde mavi, aday nötr, engel amber */
function stc(t: string): string {
  return /ŞART TAMAM|ALINIYOR/.test(t) ? 'ws-ok' : /KDM|ELDE/.test(t) ? 'ws-h' : t === 'ADAY' ? 'ws-c' : 'ws-b';
}
/** Açık pozisyon özeti: kaç kârda, kaç zararda, kaç başa baş (|k/z| < 0,005) — renkli, kısa */
function kzd(v: number[]): string {
  const up = v.filter(x => x >= 0.005).length, dn = v.filter(x => x <= -0.005).length, fl = v.length - up - dn;
  const q = [up ? `<b style="color:var(--green)">${up} kâr</b>` : '', dn ? `<b style="color:var(--red)">${dn} zarar</b>` : '', fl ? `<b>${fl} düz</b>` : ''].filter(Boolean);
  return q.length ? `<span class="kzd">${q.join(' · ')}</span>` : '';
}
/** 5: Futures kaldıraç seçici (1× 2× 3× 5× 10× 20×, varsayılan 3×). Açık pozisyon varken değiştirilemez. */
const LEVS=[1,2,3,5,10,20];
function levPick(){const l: any=(draft as any).lev||{},cur=+(l.real_lev??3)||3,R: any=(S as any)?.levr,busy=((R?.positions||[]) as any[]).length>0;
  return `<div class="field lvf"><div class="lb"><b>Kaldıraç</b><span>${busy?`Açık pozisyon var: ${R?.lev_cur||cur}× ile sürüyor; kapanınca değiştirilebilir`:'İzole marjin · stop tasfiyeye çok yakınsa işlem açılmaz'}</span></div>
    <div class="lvt${busy?' off':''}">${LEVS.map(v=>`<button type="button" data-lv="${v}" class="${v===cur?'on':''}${v>3?' hi':''}"${busy?' disabled':''}><b>${v}×</b><small>${v===3?'varsayılan':v>3?'yüksek risk':'düşük risk'}</small></button>`).join('')}</div>
    ${cur>3?`<div class="warn">${ic('i-info')}<div>${cur}× kaldıraçta fiyat yaklaşık %${nf(100/cur,0)} ters giderse pozisyon tasfiye olur. Bot, zarar durdurması tasfiyeye çok yakın olan işlemi açmaz${LEV_SKIP[cur]?`: geçmiş testte (2,5 yıl, 12 coin) ${cur}× kaldıraçta sinyallerin yaklaşık %${LEV_SKIP[cur]}'i bu yüzden atlandı (günlükte ENGEL olarak görünür; hata değildir)`:''}.</div></div>`:''}</div>`}
/** Simya en az likidite (1.186.0): Otomatik ya da elle kilitli değer. Kutulardaki rakam deneme sayacından gelir (bot/meme.py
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
    ${AGES.includes(cur)?'':`<div class="lqn"><b>Şu anki sınır ${nf(cur,0)} dk</b></div>`}<div class="lqn">Rakamlar: 5–30 dk, 30–60 dk ve 60 dk üstü havuzların deneme sonucu, son 7 gün; ham ve botla, En az likidite ile aynı anlamda</div></div>`}
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('[data-ag]') as HTMLButtonElement;if(!b||!draft)return;
  ((draft as any).meme||((draft as any).meme={})).min_age_min=+b.dataset.ag;renderForm()});
const LIQS=[10000,15000,20000,25000,50000];
function liqPick(){const m: any=(draft as any).meme||{},auto=m.liq_auto!==false,cur=+m.min_liq||10000,Q: any=(S as any)?.meme?.liq||{},B: any=Q.band||{};
  const now=+(Q.auto?Q.val:Q.was)||0,k=(v: number)=>`${nf(v/1000,0)}k`;
  const top=(i: number)=>LIQS[i+1]||Infinity,own=(v: number)=>(+B[v]?.kn||0)>=8, // botla ölçüm yeterliyse uyarı ona, değilse ham çöküş oranına bakar
    bad=auto?[]:LIQS.filter((v,i)=>top(i)>cur&&(own(v)?+B[v].kavg<0:(+B[v]?.n||0)>=8&&(+B[v].med<=-10||+B[v].rug>=.35)));
  return `<div class="field lvf"><div class="lb"><b>En az likidite</b><span>${auto?'Otomatik: bot deneme sonuçlarına göre 10k–25k arasında seçer':'Kilitli: bot bu sınırı değiştirmez'}</span></div>
    <div class="lvt lqt"><button type="button" data-lq="0" class="${auto?'on':''}"><b>Otomatik</b><small>${now?`şu an ${k(now)}`:'bot seçer'}</small></button>
    ${LIQS.map(v=>{const b=B[v];return `<button type="button" data-lq="${v}" class="${!auto&&v===cur?'on':''}${bad.includes(v)?' hi':''}"><b>${k(v)}</b>${hamBot(b)}</button>`}).join('')}</div>
    <div class="lqn">Havuzu o değerle bir üstündeki arasında olan tokenler, son 7 gün. Ham: 6 saat sonraki tipik fiyat değişimi. Botla: stop, kademeli satış ve ücret sayılınca işlem başına ortalama. Yanındaki token sayısı; 8’den azı fikir vermez</div>
    ${bad.length?`<div class="lqw">${bad.map(v=>{const w=own(v)?`botla işlem başına ortalama ${pctH(+B[v].kavg)}`:`çöken ya da halı çekilen %${nf(+B[v].rug*100,0)}`;return v===50000?`<div>50k üstü: ${w}</div>`:`<div>${k(v)}–${k(top(LIQS.indexOf(v)))}: ${w}</div>`}).join('')}<div>Bu sınırla bot bu tokenleri de alabilir</div></div>`:''}</div>
    ${auto?'':numField(['meme.min_liq','Kilitli değer','Kutulardan seç ya da başka bir değer yaz','USDT',1000,10000,1e7,0])}`}
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('[data-lq]') as HTMLButtonElement;if(!b||!draft)return;
  const v=+b.dataset.lq,m: any=(draft as any).meme||((draft as any).meme={});m.liq_auto=!v;if(v)m.min_liq=v;draft._bad?.delete('meme.min_liq');renderForm()});
/** Seçilen kaldıraçta "stop tasfiyeye çok yakın" diye açılmayan sinyal oranı (%): 12 coin, 22.000 saatlik veri, çekirdek kurallar
 *  (6 ATR stop). Ölçüm: 3× %1 · 5× %5 · 10× %38 · 20× %85. Atlanan işlemlerin toplam sonucu sıfıra yakındı; düşük kaldıraçla
 *  açmak iki dönemde ve alt kümelerde daha iyi çıkmadığı için kural değiştirilmedi. */
const LEV_SKIP: Record<number, number>={5:5,10:38,20:85};
document.addEventListener('click',e=>{const b=(e.target as HTMLElement).closest?.('[data-lv]') as HTMLButtonElement;if(!b||b.disabled||!draft)return;
  SETP(draft,'lev.real_lev',+b.dataset.lv);renderForm()});
/** Botun şu an kayıtlı ayardan farklı kullandığı değer (yenileyici / otomatik kural) — Ayarlar ekranı gerçeği gösterir.
 *  Yalnız o otomatik açıkken: kullanıcı onu kapatınca alan elle düzenlenir. */
function etk(k: string): [number, string]|null{const E=(S as any)?.etkin,d: any=draft||{};if(!E||!E[k])return null;
  if(k.startsWith('lev.')&&levSrc(d.lev)!=='cekirdek')return null;
  if(k.startsWith('gspot.')&&d.gspot?.yen===false)return null;
  if(k.startsWith('grid.')&&(d.spot?.yen===false||d.strategy!=='grid'))return null;
  return E[k]}
function field(a: any[]){const k=a[0];
  if(k==='lev.real_lev')return levPick();
  if(k==='meme.min_liq')return liqPick();
  if(k==='meme.min_age_min')return agePick();
  return numField(a)}
function numField([k,label,hint,u,step,min,max,dec]: any[]){
  const e=etk(k);
  if(e)return `<div class="field etk" data-k="${k}"><div class="lb"><b>${label}</b><span class="h">${ic('i-lock')}Bot şu an bunu kullanıyor · ${escH(e[1])} yönetiyor</span></div>
   <div class="etk-v">${k==='lev.max_pos'&&hsPct()?`<b>${hsMx(hsSet().kripto_max)}</b><span class="u">kripto</span><b>${hsMx(hsSet().max_pos)}</b><span class="u">hisse</span>`:`<b>${fv(e[0],dec)}</b>${u?`<span class="u">${u}</span>`:''}`}<em>otomatik</em></div></div>`;
  const v=PV(draft,k),h=typeof hint==='function'?hint():hint;
  return `<div class="field" data-k="${k}"><div class="lb"><b>${label}</b><span class="h">${h}</span><em></em></div>
   <div class="step"><button data-d="-1" aria-label="Azalt">${ic('i-minus')}</button>
   <label class="sv"><input inputmode="decimal" value="${fv(v,dec)}" data-step="${step}" data-min="${min}" data-max="${max}" data-dec="${dec}">
   ${u?`<span class="u">${u}</span>`:''}</label><button data-d="1" aria-label="Artır">${ic('i-plus')}</button></div></div>`}

// En çok coin bulunan pariteler (OKX TR): USDT ~300, EUR ~270, USDC ~270, TRY ~130
const QUOTES: [string,string,string][]=[['USDT','₮','Önerilen'],['USDC','$','Düşük fark'],['EUR','€','Düşük fark'],['TRY','₺','Fark yüksek']];
function tile(on: boolean, key: string, icon: string, name: string, sub?: string): string {return `<button class="tile ${on?'on':''}" data-t="${key}"><span class="ic">${ic(icon)}</span><span class="nm">${name}</span>${sub?`<span class="pc" style="color:var(--muted);font-weight:500">${sub}</span>`:''}</button>`}

// ---- PIN girişi (animasyonlu) ----
function pinPad(o){return new Promise(res=>{
  const v=document.createElement('div');v.className='pinv';
  const logo=document.querySelector('#logo .lg')?.outerHTML.replace(/id="h/g,'id="p').replace(/url\(#h/g,'url(#p')||'';
  v.innerHTML=`<div class="plg">${logo}</div><h3>${o.title}</h3><p>${o.sub||''}</p>
    <div class="pbox">${'<i></i>'.repeat(6)}</div><div class="perr">${o.err||''}</div>
    <div class="pkeys">${[1,2,3,4,5,6,7,8,9].map(n=>`<button data-k="${n}">${n}</button>`).join('')}
    <button class="ghost" data-k="x">${o.cancel===false?'':'Vazgeç'}</button><button data-k="0">0</button><button class="ghost" data-k="b" aria-label="Sil">${ic('i-del')}</button></div>`;
  document.body.appendChild(v);
  let val='',busy=false;const box=v.querySelector('.pbox'),err=v.querySelector('.perr');
  const draw=()=>box.querySelectorAll<HTMLElement>('i').forEach((e,i)=>{e.className=(i<val.length?'f':'')+(i===val.length?' cur':'')});draw();
  const close=r=>{document.removeEventListener('keydown',kd);v.classList.add('out');setTimeout(()=>v.remove(),250);res(r)};
  const press=async k=>{if(busy)return;
    if(k==='x'){if(o.cancel!==false)close(null);return}
    if(k==='b'){val=val.slice(0,-1);box.classList.remove('bad');err.textContent='';draw();return}
    if(val.length>=6)return;val+=k;box.classList.remove('bad');err.textContent='';draw();navigator.vibrate?.(8);
    if(val.length<6)return;busy=true;
    const r=o.check?await o.check(val):true;
    if(r===true){box.classList.add('ok');setTimeout(()=>close(val),380)}
    else{box.classList.add('bad','shake');err.textContent=typeof r==='string'?r:'Tekrar dene';navigator.vibrate?.([30,40,30]);
      setTimeout(()=>{box.classList.remove('shake');val='';draw();busy=false;if(r===null)close(null)},450)}};
  v.querySelectorAll<HTMLElement>('.pkeys button').forEach(b=>b.onclick=()=>press(b.dataset.k));
  const kd=e=>{if(/^[0-9]$/.test(e.key))press(e.key);else if(e.key==='Backspace')press('b');else if(e.key==='Escape')press('x')};
  document.addEventListener('keydown',kd);
})}
const b64u=s=>btoa(s).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
const b64uD=s=>atob(s.replace(/-/g,'+').replace(/_/g,'/'));
async function makeLink(){
  const p1=await pinPad({title:'PIN belirle',sub:'Bağlantı linkini korumak için 6 haneli bir PIN seç. Linki açınca bu PIN sorulacak.'});if(!p1)return;
  const p2=await pinPad({title:'PIN\'i tekrar gir',sub:'Aynı 6 haneyi bir kez daha gir.',check:v=>v===p1||'PIN\'ler aynı değil'});if(!p2)return;
  // Kısa link: linkte sadece 16 baytlık rastgele anahtar durur; şifreli paket depoda saklanır.
  // Paket ancak link + PIN birlikte olursa açılır; yeni link oluşunca eskisi silinir.
  const rnd=crypto.getRandomValues(new Uint8Array(16)),key=b64u(String.fromCharCode(...rnd)),id=await bagId(key);
  const box=await seal({t:token,p:pw||''},key+':'+p1,300000);
  try{await ghPut(`docs/bag/${id}.json`,JSON.stringify(box),'Bağlantı linki');
    const old=localStore('masal_bag');if(old&&old!==id)ghDel(`docs/bag/${old}.json`).catch(()=>{});localStore('masal_bag',id)}
  catch(e){return toast('Link kaydedilemedi, bağlantını kontrol et')}
  const link=location.origin+location.pathname+'#'+key;
  const v=document.createElement('div');v.className='pinv';
  v.innerHTML=`<div class="plg">${document.querySelector('#logo .lg')?.outerHTML.replace(/id="h/g,'id="q').replace(/url\(#h/g,'url(#q')||''}</div><h3>Bağlantı linkin hazır</h3>
    <p>Yeni cihazda bir kez aç: dokununca Masal açılır, PIN'i girince GitHub'a bağlanır${pw?' ve gerçek hesabın kilidi açılır':''}. Link tek kullanımlıktır; açılınca silinir. Linki kimseyle paylaşma.</p>
    <div class="lnk" style="text-align:center">${link.replace(/^https?:\/\//,'')}</div>
    <div class="pact"><button class="btn" id="lkCopy">${ic('i-copy')}Kopyala</button><button class="btn" id="lkShare">${ic('i-link')}Paylaş</button></div>
    <button class="btn primary pdone" id="lkOk">Tamam</button>`;
  document.body.appendChild(v);
  v.querySelector<HTMLElement>('#lkCopy').onclick=()=>navigator.clipboard?.writeText(link).then(()=>toast('Link kopyalandı'),()=>toast('Kopyalanamadı'));
  v.querySelector<HTMLElement>('#lkShare').onclick=()=>navigator.share?navigator.share({title:'Masal bağlantı linki',url:link}).catch(()=>{}):navigator.clipboard?.writeText(link).then(()=>toast('Paylaşım yok; link kopyalandı'));
  v.querySelector<HTMLElement>('#lkOk').onclick=()=>{v.classList.add('out');setTimeout(()=>v.remove(),250)};
}
async function bagId(key){const h=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(key)));return [...h.slice(0,6)].map(b=>b.toString(16).padStart(2,'0')).join('')}
async function ghPut(path,text,msg){if(!token)throw 401;await ayarReady;const url=`https://api.github.com/repos/${AYAR.o}/${AYAR.r}/contents/${path}`;
  const r=await tfetch(url,{method:'PUT',headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json'},body:JSON.stringify({message:msg,content:btoa(unescape(encodeURIComponent(text)))})});if(!r.ok)throw r.status}
async function ghDel(path){if(!token)return;await ayarReady;const url=`https://api.github.com/repos/${AYAR.o}/${AYAR.r}/contents/${path}`,h={Authorization:'Bearer '+token,Accept:'application/vnd.github+json'};
  const g=await tfetch(url,{headers:h});if(!g.ok)return;const sha=(await g.json()).sha;await tfetch(url,{method:'DELETE',headers:h,body:JSON.stringify({message:'Eski bağlantı linki silindi',sha})})}
async function openLink(){
  const short=location.hash.match(/^#([\w-]{22})$/),m=location.hash.match(/^#bag=([\w-]+)/);if(!short&&!m)return;
  history.replaceState(null,'',location.pathname+location.search);
  let box,pre='',bid='';
  if(short){pre=short[1]+':';const id=bid=await bagId(short[1]);await ayarReady;
    for(const u of [`https://raw.githubusercontent.com/${AYAR.o}/${AYAR.r}/main/docs/bag/${id}.json`,...(ayarAyri()?[]:[`bag/${id}.json`])]){
      try{const r=await tfetch(u+'?t='+Date.now(),{cache:'no-store'});if(r.ok){box=await r.json();break}}catch(e){}}
    if(!box)return toast('Bu link geçersiz ya da yenisi oluşturulmuş')}
  else{try{box=JSON.parse(b64uD(m[1]))}catch(e){return toast('Bağlantı linki bozuk')}}
  let tries=0,got=null;
  const ok=await pinPad({title:'PIN\'ini gir',sub:'Bağlantı linkini oluştururken seçtiğin 6 haneli PIN.',check:async v=>{
    try{got=await unseal(box,pre+v);return true}catch(e){tries++;return tries>=5?null:`PIN yanlış · ${5-tries} hakkın kaldı`}}});
  if(!ok||!got){if(tries>=5)toast('Çok fazla yanlış deneme; link kullanılamadı');return}
  token=got.t;localStore('masal_token',token);if(got.p){pw=got.p;localStore('masal_pw',pw)}
  // 1.164.0: link tek kullanımlık: açılınca şifreli paket depodan silinir (link ele geçse de sonradan işe yaramaz)
  if(bid)ghDel(`docs/bag/${bid}.json`).catch(()=>{});
  toast('Bağlandı');
}
function renderConn(){ayarReady.then(renderConn0)}
function renderConn0(){
  const c=document.getElementById('conn');
  c.innerHTML=token?`<div class="conn1"><div class="lb"><b>${ic('i-check')}Bağlı</b><span>${AYAR.o}/${AYAR.r}</span></div>
    <button class="btn sm" id="mkLink">${ic('i-lock')}Link</button><button class="btn sm" id="unlink">Kaldır</button></div>`
  :`<div style="font-size:13px">Ayarları kaydedebilmek için bir kereye mahsus GitHub erişim anahtarı gir. Anahtar sadece bu telefonda saklanır.</div>
    <input class="inp" id="tok" type="password" placeholder="github_pat_…" autocomplete="off">
    <button class="btn primary" id="link" style="width:100%">${ic('i-link')}Bağlan</button>
    <ol class="steps"><li>GitHub'da <b>Settings → Developer settings → Fine-grained tokens → Generate new token</b></li>
    <li><b>Repository access:</b> Only select repositories → <b>${AYAR.r}</b></li><li><b>Permissions → Contents:</b> Read and write</li><li>Oluşan anahtarı kopyalayıp yukarıya yapıştır</li></ol>`;
  const mk=document.getElementById('mkLink');if(mk)mk.onclick=makeLink;
  const u=document.getElementById('unlink');if(u)u.onclick=()=>{token='';localStorage.removeItem('masal_token');if(!pw){nKnown=true;nTopic='';nBadge()}renderConn()};
  const l=document.getElementById('link');if(l)l.onclick=async()=>{const t = (document.getElementById('tok') as HTMLInputElement).value.trim();if(!t)return toast('Anahtarı yapıştır');
    l.textContent='Kontrol ediliyor…';try{await ayarReady;const r=await tfetch(apiAyar(),{headers:{Authorization:'Bearer '+t,Accept:'application/vnd.github+json'}});
      if(!r.ok)throw r.status;token=t;localStore('masal_token',t);await loadSettings();toast('Bağlandı')}catch(e){toast(e===404?'Depo ya da dosya bulunamadı: izinleri kontrol et':'Anahtar geçersiz ya da yetkisi yok');renderConn()}};
}

let STAB='spot';
const STABS: [string,string,string][]=[['spot','i-coins','Spot'],['gspot','i-globe','Global'],['fut','i-layers','Futures'],['meme','i-bolt','Simya'],['kasa','i-vault','Kasalar'],['app','i-phone','Uygulama']];
const AUTO_OPEN=new Set<string>();
const SEC_TAB: Record<string,string>={'Al-kaç':'ak', // ayrı sekme yok: işlem sekmelerinin başında çizilir, bu döngü onu atlar
  'Global spot':'gspot','Kasa':'spot','Kasadan ekleme':'spot','Koruma':'spot','Kâr hedefi':'spot','Futures':'fut','Simya':'meme','Kademeli kâr alma':'meme','Bekçi kontrolleri':'meme','Aktarım ve KASA':'kasa'};
/** Ayar sekmesinin Al-kaç masası (Futures sekmesinde eski alanlar Futures'ındır) */
const AK_OF: Record<string, string> = {spot: 'spot', gspot: 'global', fut: 'fut', meme: 'simya', hisse: 'fut', atilim: 'atilim', global: 'global', simya: 'simya'};
const akForm = (): boolean => akIn(draft, AK_OF[STAB] || 'spot');
const AK_HIDE: Record<string, string[]> = {
  'Koruma': ['risk.stop_pct', 'risk.max_positions', 'risk.trade_pct'],
  'Futures': ['lev.auto', 'lev.lad_on', 'lev.brk_h', 'lev.trend_h', 'lev.sl_atr', 'lev.tp_atr', 'lev.cross_ok'],
  'Simya': ['meme.gate', 'meme.tp_pct', 'meme.tp_part', 'meme.trail_from', 'meme.trail_pct', 'meme.sl_pct', 'meme.max_hold_h'],
  'Kademeli kâr alma': ['meme.ladder_on', 'meme.be_pct', 'meme.tp1_pct', 'meme.tp1_part', 'meme.tp3_pct', 'meme.tp3_part', 'meme.tp2_pct', 'meme.tp2_part'],
  'Global spot': ['gspot.yen', 'gspot.instant', 'gspot.trail', 'gspot.lot_pct', 'gspot.lot2_pct', 'gspot.lot3_pct', 'gspot.sma_hours', 'gspot.step_pct', 'gspot.step3_pct', 'gspot.lot_tp_pct', 'gspot.stop_pct', 'gspot.max_lots', 'gspot.max_coins', 'gspot.trend_filter_pct', 'gspot.vol_filter']};
// gspot.use_pct Al-kaç'ta da alım payını sınırlar: gizlenmez.
const AK_SPOT_OLD = ['grid.sma_hours', 'grid.step_pct', 'grid.step3_pct', 'grid.lot2_pct', 'grid.lot3_pct', 'grid.lot_tp_pct', 'grid.pos_tp_pct', 'grid.max_lots', 'grid.max_coins', 'grid.stop_pct', 'grid.trend_filter_pct', 'grid.vol_filter', 'grid.instant', 'grid.trail', 'spot.yen', 'risk.max_positions'];
/** Al-kaç kuralı masa başına (bot/alkac.py RULES ile aynı değerler; test: tools/test_alkac_ayar.py). Kullanıcı yazmadıysa bu geçerlidir. */
const AK_DEF: Record<string, Record<string, number>> = {
  spot: {tp: 2.2, sl: 1.6, hold: 8, look: 16, coins: 3}, global: {tp: 2.2, sl: 1.6, hold: 8, look: 16, coins: 3},
  fut: {tp: 3.5, sl: 2.2, hold: 16, look: 20}, hisse: {tp: 3.5, sl: 2.2, hold: 16, look: 20},
  atilim: {tp: 3.5, sl: 2.2, hold: 16}, simya: {tp: 12, sl: 8, hold: 2, part: 50, rest: 24}};
const AK_F: Record<string, [string, string, string, number, number, number, number]> = {
  tp: ['Kâr al', 'Bu kârda satılır', '%', .1, .3, 50, 1], sl: ['Zarar kes', 'Bu zararda satılır; borsadaki stop da buna göre taşınır', '%', .1, .3, 30, 1],
  hold: ['En uzun süre', 'Kâr da zarar da gelmezse satılır', 'saat', .5, .25, 72, 2], look: ['Kırılım', 'Fiyat son kaç saatin en yükseğini aşınca alınır', 'saat', 1, 2, 48, 0],
  rest: ['Kalanın süresi', 'Satılmayan kısım en çok bu kadar tutulur', 'saat', 1, .5, 720, 1],
  coins: ['En çok coin', 'Aynı anda elde tutulan', 'coin', 1, 1, 6, 0], part: ['Kârda satılan', 'Kalanı zirveden dönünce satılır; %100 yazarsan hepsi satılır', '%', 10, 10, 100, 0]};
/** Ayar değeri: Al-kaç kuralında boşsa kodun değeri */
function PV(o: any, k: string): any {const v = P(o, k); if (v != null || !k.startsWith('alkac.r.')) return v; const [, , d, f] = k.split('.'); return AK_DEF[d]?.[f]}
/** Kodun değeriyle aynı yazılan alan kayda girmez: kod kuralı ileride değişirse dokunulmamış alan onu izler */
function akSet(k: string, v: number): void {const [, , d, f] = k.split('.'), a: any = (draft as any).alkac || ((draft as any).alkac = {}), r = a.r || (a.r = {}), q = r[d] || (r[d] = {});
  if (AK_DEF[d]?.[f] === v) delete q[f]; else q[f] = v; akPrune(a);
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
  return desk === 'atilim' ? (typeof dnSet === 'function' && akLad() ? `Çıkış: 3 kademeli kâr +%${DN_LAD[0][0]} / +%${DN_LAD[1][0]} / +%${DN_LAD[2][0]} · ${dnSet().lev_auto ? 'zarar kaldıraca göre' : `zarar %${nf(dnSl(dnSet().lev, v('sl') / 100) * 100, dnSet().lev > DN_HI ? 2 : 1)}`} · en\u00a0çok\u00a0${hrs(v('hold'))}\u00a0saat` : `Çıkış: ${end}`) : `${nf(v('look'), 0)} saatlik kırılım · ${end}`;
}
/** Yalnız açık sekmenin masaları: altı masanın kuralı her sekmede tekrar etmez */
const AK_TAB: Record<string, [string, string][]> = {spot: [['spot', 'Spot']], gspot: [['global', 'Global']], fut: [['fut', 'Futures'], ['hisse', 'Hisse'], ['atilim', 'Atılım']], meme: [['simya', 'Simya']]};
let AK_SEL = '';
/** Futures ('k') / Hisse ('h') masasındaki para borsanın en küçük işlemine yetmediyse gereken tutar (bot: levr.need); yetiyorsa 0 */
/** Al-kaç açık Futures / Hisse işleminde önce çalışacak zarar durdur: kuralın yeri ile borsadaki stopun fiyata yakın olanı */
function akStop(p: any): number {const sd = p.side === 'UZUN' ? 1 : -1, r = +p.entry * (1 - sd * akSaved(hsIsStock(p.sym) ? 'hisse' : 'fut', 'sl') / 100), b = +p.stop; return b > 0 && b !== +p.tp && sd * (b - r) > 0 ? b : r}
function levNeed(k: 'k'|'h'): number {const R: any = (S as any)?.levr, n = R?.need?.[k]; return n && Date.now() - +n[1] < 864e5 && +R.equity < +n[0] ? Math.ceil(+n[0] * 1.05) : 0}
const levNeedH = (k: 'k'|'h'): string => {const v = levNeed(k); return v ? `<div class="warn" data-al="1">${ic('i-info')}<div><b>Para yetmediği için açılamayan sinyal var.</b> <span>En ucuzu için masada en az ${U(v, 0)} olması gerekiyordu.</span></div></div>` : ''};
/** Masanın durumu "para yetmiyor" mu: o tarafta açık işlem varken masa çalışıyordur, yalnız pahalı coin açılamamıştır */
const levShort = (k: 'k'|'h'): number => ((S as any)?.levr?.positions || []).some((p: any) => hsIsStock(p.sym) === (k === 'h')) ? 0 : levNeed(k);
/** Ucuz giriş sayacı: Futures ve Atılım birlikte */
const mkSay = (): string => {const a = [(S as any)?.levr?.mk, (S as any)?.denr?.mk].filter(Array.isArray), n = a.reduce((x, y) => x + (+y[0] || 0), 0), h = a.reduce((x, y) => x + (+y[1] || 0), 0); return n ? `Şimdiye kadar ${n} emrin ${h} tanesi ucuz doldu` : ((draft as any)?.alkac?.maker === false ? '' : 'Henüz denenmedi: ilk işlem bekleniyor')};
/** Zarar kes, kaldıraçta tasfiyeye çok yakın mı (bot: stop / fiyat ≥ 0,8 / kaldıraç ise açmaz) */
function akTight(d: string): boolean {const o: any = draft, lv = d === 'atilim' ? Math.min(20, o?.deneme?.lev_auto !== false ? 20 : +o?.deneme?.lev || 3) : d === 'fut' || d === 'hisse' ? +o?.lev?.real_lev || 3 : 0; return lv > 0 && akVal(d, 'sl') * lv >= 80}
/** Atılım'da kâr kademeyle mi alınıyor (otomatik ya da 10× ve üstü) */
const akLad = (): boolean => typeof dnSet === 'function' && (dnSet().lev_auto || dnSet().lev >= DN_LADLEV);
function akTopH(): string {
  const desks = AK_TAB[STAB] || [], sel = desks.some(d => d[0] === AK_SEL) ? AK_SEL : desks[0]?.[0]; if (!sel) return '';
  const own = !!(draft as any)?.alkac?.r?.[sel], on = akIn(draft, AK_OF[sel]), nm = desks.find(d => d[0] === sel)![1];
  return `${desks.length > 1 ? `<div class="seg akseg">${desks.map(([k, n]) => `<button type="button" data-akd="${k}" class="${k === sel ? 'on' : ''}">${n}</button>`).join('')}</div>` : ''}
    <div style="margin-bottom:8px">${swRow('akSw', on, sel === 'fut' || sel === 'hisse' ? 'Al-kaç · Futures ve Hisse' : `Al-kaç · ${nm}`, sel === 'atilim' ? 'Açık: çıkış aşağıdaki kuralla. Kapalı: 4 ATR zarar durdur, 24 saat. Giriş kuralları, bütçe ve kaldıraç Atılım masasında.' : 'Açık: yeni işlem aşağıdaki kuralla. Kapalı: bu masa eski stratejisine ve test kapısına döner. Bir yıllık ölçümde ücretten sonra artıda değil.')}${on && orig && !akIn(orig, AK_OF[sel]) ? `<div class="warn">${ic('i-info')}<div>Kaydedince eldeki işlemlere de bu kural uygulanır: kârı ya da zararı sınırı geçmiş olanlar hemen satılır${sel === 'simya' ? '' : ', ötekilerin borsadaki stopu bu kurala taşınır'}.</div></div>` : ''}${!on && orig && akIn(orig, AK_OF[sel]) && ['fut', 'hisse', 'atilim'].includes(sel) ? `<div class="warn">${ic('i-info')}<div>Kapatınca eldeki işlemlerin borsadaki stopu ve hedefi Al-kaç'ın koyduğu yerde kalır.</div></div>` : ''}</div>
    ${on ? `<div class="akrule"><div><span>${nm} şu an</span><b id="akLine">${akRuleLine(sel)}</b></div></div>
    ${Object.keys(AK_DEF[sel]).map(f => {const [n, h0, u, st, mn, mx, dc] = AK_F[f], h = f === 'sl' && sel === 'simya' ? 'Bu zararda satılır' : sel === 'atilim' && f === 'tp' && akLad() ? 'Son hedef en az bu uzaklıkta; kâr önce kademelerde alınır' : sel === 'atilim' && f === 'sl' ? '20× ve altında geçerli; üstünde kaldıraca göre daha yakına kurulur' : h0; return numField([`alkac.r.${sel}.${f}`, n, h, u, st, f === 'tp' && sel === 'spot' ? .8 : f === 'tp' && sel === 'global' ? .4 : mn, mx, dc])}).join('')}
    <div class="warn" id="akLiq"${akTight(sel) ? '' : ' hidden'}>${ic('i-info')}<div>Bu zarar yüzdesi kaldıraca göre çok geniş: tasfiyeye yakın olduğu için masa hiç işlem açmaz. Yüzdeyi ya da kaldıracı düşür.</div></div>
    <button type="button" class="btn sm akback" id="akBack" data-akdef="${sel}"${own ? '' : ' hidden'}>${ic('i-refresh')}Varsayılana dön</button>` : ''}
    ${sel === 'atilim' ? `<button type="button" class="btn sm akback" id="akDen">${ic('i-flag')}Bütçe, kaldıraç ve giriş kuralları</button>` : ''}
    <div class="fgh" style="margin-top:12px">Bütün masalarda ortak</div>`;
}
/** Masanın Al-kaç anahtarı. Hepsi kapanırsa mod da kapanır; mod kapalıyken bir masa açılırsa yalnız o masa açılır. */
/** Al-kaç bölümünde o sekmeyi ilgilendiren değişiklik var mı: kendi masaları + bütün masalarda ortak alanlar */
function akDirty(t: string): boolean {const D = AK_TAB[t]; return !!D && (secDirty(['alkac.lock_pct', 'alkac.cap_pct', ...(t === 'fut' ? ['alkac.maker'] : [])])
  || D.some(d => akIn(draft, AK_OF[d[0]]) !== akIn(orig, AK_OF[d[0]]) || secDirty(['alkac.r.' + d[0]])))}
function akToggle(sel: string): void {const o: any = draft, k = AK_OF[sel], a = o.alkac || (o.alkac = {}), was = akIn(o, k);
  if (a.on === false) {a.on = true; a.d = Object.fromEntries(AK_DESKS.map(x => [x, x === k]))}
  else {a.d = Object.fromEntries(AK_DESKS.map(x => [x, x === k ? !was : a.d?.[x] !== false])); if (!AK_DESKS.some(x => a.d[x])) {a.on = false; a.d = Object.fromEntries(AK_DESKS.map(x => [x, true]))}}
  if (a.on && AK_DESKS.every(x => a.d[x]) && !(orig as any)?.alkac?.d) delete a.d}
document.addEventListener('click', e => {if (!draft || !(e.target as HTMLElement).closest?.('#akSw')) return; const D = AK_TAB[STAB] || []; akToggle(D.some(d => d[0] === AK_SEL) ? AK_SEL : D[0]?.[0]); renderForm()});
document.addEventListener('click', e => {if (!(e.target as HTMLElement).closest?.('#akDen')) return;
  if (!document.getElementById('savebar')?.hidden) {toast('Önce değişikliği kaydet ya da geri al'); return} showSettings(false); showDen(true)});
document.addEventListener('click', e => {const t = e.target as HTMLElement, b = t.closest?.('[data-akd]') as HTMLElement, d = t.closest?.('[data-akdef]') as HTMLElement;
  if (b && draft) {AK_SEL = b.dataset.akd!; renderForm()}
  else if (d && draft) {const a: any = (draft as any).alkac; if (a?.r) {for (const f of Object.keys(AK_F)) draft._bad?.delete(`alkac.r.${d.dataset.akdef}.${f}`); delete a.r[d.dataset.akdef!]; akPrune(a)} renderForm()}});
/** Al-kaç kapalıyken geçerli alanlar: kartlara dağılmaz, sekmenin sonunda tek ortak açılır kartta toplanır */
function akOldAcc(parts: [string, string][], dirty: boolean): string {
  const L = parts.filter(p => p[1]); if (!L.length) return '';
  return accOpen('akold', 'Eski strateji ayarları', 'i-layers', 'gray', 'Al-kaç kapalıyken geçerli', dirty)
    + `<div class="card">${L.map(([t, h]) => `<div class="fgrp">${L.length > 1 ? `<div class="fgh">${t}</div>` : ''}${h}</div>`).join('')}</div>` + ACC_END;
}
/** Ayarlar düzeni: her işlem sekmesinde aynı sıra (çalışma, alım, para ve koruma, diğer); bölümler başlık başına tek listede.
 *  Yeni bir accOpen bölümü burada yazmıyorsa son gruba düşer, kaybolmaz. */
const SET_GROUPS: [string, string, string, string[]][] = [
  ['i-flag', 'amber', 'Alım kuralı', ['Al-kaç', 'strat', 'Global spot', 'Futures', 'Simya', 'Kademeli kâr alma', 'quote']],
  ['i-shield', 'violet', 'Para ve koruma', ['Kasa', 'Kasadan ekleme', 'Koruma', 'Kâr hedefi', 'Bekçi kontrolleri', 'ban_all']],
  ['i-layers', 'gray', 'Diğer', ['chk', 'akold']]];
function setGroup(f: HTMLElement){
  if (!['spot', 'gspot', 'fut', 'meme'].includes(STAB)) return;
  const all = [...f.children].filter(e => e.classList.contains('acc')) as HTMLElement[], known = SET_GROUPS.flatMap(g => g[3]);
  SET_GROUPS.forEach(([i, c, t, ids], n) => {
    const L = ids.map(id => all.find(e => e.dataset.acc === id)).filter(Boolean) as HTMLElement[];
    if (n === SET_GROUPS.length - 1) L.unshift(...all.filter(e => !known.includes(e.dataset.acc || '')));
    if (!L.length) return;
    const s = document.createElement('section'), b = document.createElement('div');
    s.innerHTML = `<h2><span class="hb c-${c}">${ic(i)}</span>${t}</h2>`; b.className = 'sgrp'; b.append(...L); s.append(b); f.append(s)});
}
function openSettingsTab(t: string){STAB=t;document.getElementById('openSet').click()}
function renderForm(){
  delete draft._bad;const oldP: [string,string][]=[];let oldD=false; // Al-kaç kapalıyken geçerli bölümler
  const dirtyTab=(t: string)=>(BAN_DESK[t]&&secDirty(['ban']))||akDirty(t)||(t==='spot'&&secDirty(['live','paused','quote','strategy','target','grid','dip','trend','kural','spot']))||(t==='fut'&&secDirty(['lev.kural','lev.kural_on']))||(t==='app'&&secDirty(['notify']))||SECTIONS.some(sec=>SEC_TAB[sec.t]===t&&secDirty([...sec.f.map(x=>x[0]),...((sec as any).xk||[]),...((sec as any).sw||[]).map(x=>x[0])]));
  for(const id of ['linkSec','connSec']){const e=document.getElementById(id);if(e)e.hidden=STAB!=='app'}
  let h=`<div class="stabs" style="--n:${STABS.length}">${STABS.map(([k,i,n])=>`<button type="button" class="stb ${STAB===k?'on':''}" data-stab="${k}"><span class="ic">${ic(i)}</span><span class="nm">${n}</span>${dirtyTab(k)?'<i class="dot"></i>':''}</button>`).join('')}</div>`;
  if(STAB==='spot'||STAB==='gspot'||STAB==='fut'||STAB==='meme'){const sec=SECTIONS.find(s=>s.t==='Al-kaç');if(sec){const ff=sec.f;h+=accOpen('Al-kaç','Al-kaç',sec.i,'gold',SUMS['Al-kaç'](),akDirty(STAB))+`<div class="card">`+akTopH()+(sec.sw||[]).filter(x=>x[0]!=='alkac.maker'||STAB==='fut').map(([k,a,b])=>`<div style="margin-bottom:8px">${swRow('sw_'+k.replace('.','_'),swOn(k),a,b)}<p class="hint" style="margin:4px 2px 0">${mkSay()}</p></div>`).join('')+ff.map(field).join('')+`</div>`+ACC_END}}
  if(STAB==='spot'){const pz=!!draft.paused;if(akForm()){oldP.push(['Strateji',`<div class="tiles stiles" data-g="strat">${['grid','dip','trend','kural'].map(k=>tile(draft.strategy===k,k,ICON[k],SNAMES[k])).join('')}</div>`]);oldD=secDirty(['strategy'])}h+=`<section><h2><span class="hb c-green">${ic('i-power')}</span>Çalışma</h2>
   <div class="runc${pz?' pz':''}"><div class="runh"><span class="rdot"></span><div><b>${pz?'Spot botu durduruldu':'Spot botu canlı'}</b><small>${pz?'Yeni alım yok; satışlar ve zarar sınırı çalışıyor':syHold()?'Yeni alım kapalı (yenileyici); satışlar çalışıyor':'OKX TR hesabında gerçek emir'}</small></div><em>${pz?'BEKLEMEDE':'GERÇEK'}</em></div>
   <div class="rung"><button type="button" class="rtile ${pz?'go':'pause'}" id="pauseSw"><span>${ic(pz?'i-power':'i-pause')}</span><b>${pz?'Devam et':'Botu durdur'}</b><small>${pz?'alımlar yeniden başlar':'yeni alım yapılmaz'}</small></button>
   <button type="button" class="rtile sell${sellArm?' arm':''}" id="sellAll"><span>${ic('i-sell')}</span><b>${sellArm?'Emin misin? Dokun':'Hepsini sat'}</b><small>${sellArm?'4 sn içinde dokun':'tüm coinler satılır, bot durur'}</small></button></div>
   <p class="hint">Bot kesintisiz çalışır; uygulama kapalı olsa da piyasayı, borsadaki korumaları ve para hareketlerini kontrol eder.${pz!==!!orig.paused?' <b>Kaydet</b>\'e basınca uygulanır.':''}</p></div></section>
   ${accOpen('quote','İşlem paritesi','i-coins','amber',`Yeni alımlar ${draft.quote||'USDT'} ile`,secDirty(['quote']))}<div class="card"><div class="tiles qtiles" data-g="quote">${QUOTES.map(([q,g,sub])=>`<button class="tile ${(draft.quote||'USDT')===q?'on':''}" data-t="${q}"><span class="ic"><b class="qg">${g}</b></span><span class="nm">${q}</span><span class="pc" style="color:var(--muted);font-weight:500">${sub}</span></button>`).join('')}</div>
   <div class="hint" style="margin:8px 2px 0">Yeni alımlar bu paritede yapılır; gereken para TL'den otomatik çevrilir. Eldeki coinler kendi paritesinde satılır. Bütün tutarlar TL karşılığıyla görünür.</div></div>${ACC_END}
   ${akForm()?'':`<section><h2><span class="hb c-blue">${ic('i-target')}</span>Strateji</h2><div class="tiles stiles" data-g="strat">${['grid','dip','trend','kural'].map(k=>tile(draft.strategy===k,k,ICON[k],SNAMES[k])).join('')}</div>
   ${draft.strategy!==orig.strategy&&orig.live?`<div class="warn">${ic('i-info')}<div>Strateji değişince eldeki coinler kendiliğinden satılmaz: eski strateji onları kendi kuralıyla satana (ya da sen kapatana) kadar yeni alım yapılmaz, sonra yeni strateji başlar.</div></div>`:''}</section>`}
   ${accOpen('chk','Kontrol','i-shield','violet','<span id="chkSum">değiştirdikçe güncellenir</span>',false)}<div class="card chk" id="checks"></div>${ACC_END}`;
}
  if(STAB==='gspot'||STAB==='fut')h+=deskRun(STAB==='gspot'?'gspot':'lev');
  if(STAB==='app')h+=notifySection();
  if(!draft.target)draft.target={on:false,amount:20000,mode:'profit'};
  for(const sec of SECTIONS){if(SEC_TAB[sec.t]!==STAB)continue;if(STAB!=='spot'&&!AUTO_OPEN.has(sec.t)&&STAB==='kasa'){AUTO_OPEN.add(sec.t);OPEN.add(sec.t)}const tg=sec.t==='Kâr hedefi',ff0=tg&&draft.target.mode==='total'?[TGT_TOTAL]:secFields(sec);
    const hide=akForm()?new Set(AK_HIDE[sec.t]||[]):new Set<string>();
    const ff=ff0.filter(x=>!hide.has(x[0])), oldF=ff0.filter(x=>hide.has(x[0]));
    const sw=((sec as any).sw||[]) as [string,string,string][], swOnL=sw.filter(x=>!hide.has(x[0])), swOld=sw.filter(x=>hide.has(x[0]));
    const oldH=(swOld.map(([k,a,b])=>`<div style="margin-bottom:8px">${swRow('sw_'+k.replace('.','_'),swOn(k),a,b)}</div>`).join('')+oldF.map(field).join('')+(sec.t==='Futures'&&akForm()?kuralLev():''));
    if(oldH){oldP.push([sec.t,oldH]);oldD=oldD||secDirty([...oldF.map(x=>x[0]),...swOld.map(x=>x[0]),...(sec.t==='Futures'?['lev.kural','lev.kural_on']:[])])}
    if(akForm()&&oldH&&!ff.length&&!swOnL.length)continue; // Al-kaç açıkken bütün alanları eski kartta: boş kart çizilmez
    h+=accOpen(sec.t,sec.t,sec.i,SEC_C[sec.t],SUMS[sec.t](),secDirty([...ff0.map(x=>x[0]),...(tg?['target.on','target.mode']:[]),...(sec.t==='Futures'?['lev.kural','lev.kural_on']:[]),...((sec as any).xk||[]),...sw.map(x=>x[0])]))+`<div class="card">`
      +(sec.t==='Aktarım ve KASA'?splitExtra():'')
      +swOnL.map(([k,a,b])=>`<div style="margin-bottom:8px">${swRow('sw_'+k.replace('.','_'),swOn(k),a,b)}</div>`).join('')
      +(sec.t==='Futures'?futExtra()+(akForm()?'':kuralLev()):'')
      +(sec.t==='Koruma'?spotExtra():'')
      +(sec.t==='Global spot'?gspotExtra():'')
      +(tg?`<div style="margin-bottom:4px">${swRow('tgtSw',!!draft.target.on,'Hedefte dur','Hedefte her şey satılır, bot durur')}</div>
        <div class="field"><div class="lb"><b>Hedef türü</b><span>${draft.target.mode==='total'?'Bot + kasadaki yedek para toplamı':'Sadece kâr (başlangıç parasının üstü)'}</span></div>
        <div class="seg" id="tgtMode"><button type="button" data-m="profit" class="${draft.target.mode!=='total'?'on':''}">Kâr</button><button type="button" data-m="total" class="${draft.target.mode==='total'?'on':''}">Kasa dahil</button></div></div>`:'')
      +`${ff.map(field).join('')}</div>`+ACC_END}
  if(STAB==='fut'||STAB==='gspot')h+=banSec(STAB);
  const sf=STRAT_F[draft.strategy];
  const grid=draft.strategy==='grid';
  const GG: [string,string,string[]][]=[['i-coins','Alım',['grid.sma_hours','grid.step_pct','grid.step3_pct','grid.lot_pct','grid.lot2_pct','grid.lot3_pct']],['i-pnl','Satış',['grid.lot_tp_pct','grid.pos_tp_pct','grid.stop_pct']],['i-shield','Sınırlar',['grid.max_lots','grid.max_coins','grid.use_pct']],['i-eye','Filtreler',['grid.trend_filter_pct','grid.vol_filter']]];
  const sfH=draft.strategy==='kural'?kuralSpot():grid?GG.map(([i,t,ks])=>`<div class="fgrp"><div class="fgh">${ic(i)}${t}</div>${ks.map(k=>sf.find(f=>f[0]===k)).filter(Boolean).map(field).join('')}${t==='Alım'?'<div id="ladder"></div>':''}</div>`).join(''):sf.map(field).join('');
  if(STAB==='spot'&&akForm()){const keep=sf.filter(f=>f[0]==='grid.lot_pct'||f[0]==='grid.max_coins'||f[0]==='grid.use_pct');
    const old=sf.filter(f=>AK_SPOT_OLD.includes(f[0])).map(field).join('')+(draft.strategy==='kural'?kuralSpot():draft.strategy!=='grid'?sf.map(field).join(''):'')
      +(grid?[swRow('instSw',!!draft.grid.instant,'Anlık alım','Fiyat değince hemen alır'),swRow('trailSw',(draft.grid as any).trail!==false,'Kârı izleyen stop','Kâr hedefinde hemen satmaz, geri dönünce satar'),swRow('syenSw',(draft as any).spot?.yen!==false,'Yenileyici yönetsin','Spot\'u haftalık test açar ya da kapalı tutar')].map(x=>`<div style="margin-top:10px">${x}</div>`).join(''):'');
    h+=accOpen('strat','Alım tutarı','i-coins','blue',`en çok ${akVal('spot','coins')} coin`,secDirty(['grid.lot_pct','grid.use_pct','risk.trade_pct']))+`<div class="card">${(draft.strategy==='grid'?keep.filter(f=>f[0]!=='grid.max_coins').map(f=>f[0]==='grid.lot_pct'?[f[0],'Alım tutarı',...f.slice(2)]:f):[['risk.trade_pct','Alım tutarı','Al-kaç alım tutarı','%',1,1,100,0]] as any).map(field).join('')}</div>`+ACC_END;oldP.push([SNAMES[draft.strategy],old]);oldD=oldD||secDirty([...AK_SPOT_OLD,'dip','trend','kural'])}
  else if(STAB==='spot')h+=accOpen('strat',SNAMES[draft.strategy]+' ayarları',ICON[draft.strategy],'blue',SUMS[draft.strategy](),secDirty([...sf.map(x=>x[0]),...(grid?['grid.instant','grid.trail','spot.yen']:[]),...(draft.strategy==='kural'?['kural']:[])]))+`<div class="card">${sfH}`
    +(grid?`<div style="margin-top:12px;padding-top:12px;border-top:1px solid var(--line2)">${swRow('instSw',!!draft.grid.instant,'Anlık alım','Fiyat değince hemen alır · satış her zaman anlık (borsadaki zarar durdur emriyle)')}<div style="margin-top:8px">${swRow('trailSw',(draft.grid as any).trail!==false,'Kârı izleyen stop','Kademe hedefin yarısına gelince stop alışa çekilir; hedefte hemen satılmaz, zirveden hedefin yarısı kadar dönünce satar')}</div><div style="margin-top:8px">${swRow('syenSw',(draft as any).spot?.yen!==false,'Yenileyici yönetsin','Açık: Spot\'u yeni alıma haftalık test açar ya da kapalı tutar; aralık, kademe kârı, zarar sınırı ve coin sayısını test seçer (Ajan masası › Spot yenileyici) · kapalı: masa kendi ayarınla çalışır')}</div></div>`:'')+`</div>`+ACC_END;
  if(STAB==='spot')h+=banSec('spot');
  h+=akOldAcc(oldP,oldD);
  if(STAB==='app'){h+=installSection();
  h+=`<section class="clr"><button class="btn xsync" type="button" id="clrOld">${ic('i-trash')}Eski kayıtları temizle</button><p class="hint">Canlı akış, aktarım geçmişi, masa günlükleri ve bildirimler silinir; işlem geçmişi ve kâr/zarar hesabı korunur.</p></section>`;}
  const f=document.getElementById('setForm');f.innerHTML=h;setGroup(f);
  f.querySelectorAll<HTMLElement>('[data-stab]').forEach(b=>b.onclick=()=>{STAB=b.dataset.stab;renderForm();window.scrollTo(0,0);navSave()});
  const on=(id: string,fn: ()=>void)=>{const e=document.getElementById(id);if(e)e.onclick=fn};
  if(document.getElementById('clrOld'))document.getElementById('clrOld').onclick=async()=>{if(!token){toast('Önce GitHub bağlantısını kur');return}const t=Date.now(),top=Math.ceil(t/1000);
    const ok=await cloudPatch(o=>{(o as any).clear=t;o.notify={...(o.notify||{} as any),cleared:top}},'Eski kayıtlar temizlendi');
    if(ok){localStore('masal_nclr',String(top));NOTES.length=0;nBadge()}
    toast(ok?'Eski kayıtlar temizleniyor; bot birkaç saniyede uygular':'Temizleme isteği gönderilemedi, tekrar dene',ok?'':patchWhy())};
  f.querySelectorAll<HTMLElement>('.acch').forEach(b=>b.onclick=()=>{const sec=b.parentElement,id=sec.dataset.acc;sec.classList.toggle('open');
    if(sec.classList.contains('open'))OPEN.add(id);else{OPEN.delete(id);renderForm()}});
  f.querySelectorAll<HTMLElement>('[data-g=quote] .tile').forEach(b=>b.onclick=()=>{draft.quote=b.dataset.t;renderForm()});
  f.querySelectorAll<HTMLElement>('[data-g=asplit] .tile').forEach(b=>b.onclick=()=>{SETP(draft,'xfer.auto_split',b.dataset.t);renderForm()});
  f.querySelectorAll<HTMLElement>('[data-g=strat] .tile').forEach(b=>b.onclick=()=>{draft.strategy = b.dataset.t as Settings['strategy'];
    if(draft.strategy==='kural'){const k: any=(draft as any).kural||{};if(!(k.long_in||[]).length&&!(k.long_out||[]).length)(draft as any).kural=K_EX();OPEN.add('strat')} // ilk seçimde hazır örnekle başlar
    renderForm()});
  on('pauseSw',()=>{draft.paused=!draft.paused;renderForm()});
  on('tgtSw',()=>{draft.target.on=!draft.target.on;renderForm()});
  document.querySelectorAll<HTMLElement>('#tgtMode button').forEach(b=>b.onclick=()=>{draft.target.mode=b.dataset.m;renderForm()});
  for(const sec of SECTIONS)for(const [k] of ((sec as any).sw||[])){const b=document.getElementById('sw_'+k.replace('.','_'));
    if(b)b.onclick=()=>{SETP(draft,k,!swOn(k));renderForm()}}
  const grs=document.getElementById('gsReset');if(grs)grs.onclick=()=>{SETP(draft,'gspot.reset',Date.now());renderForm()};
  const rst=document.getElementById('levReset');if(rst)rst.onclick=()=>{SETP(draft,'lev.real_reset',Date.now());renderForm()};
  const srs=document.getElementById('spotReset');if(srs)srs.onclick=()=>{(draft as any).live_reset=Date.now();renderForm()};
  const trs=document.getElementById('trailSw');if(trs)trs.onclick=()=>{(draft.grid as any).trail=(draft.grid as any).trail===false;renderForm()};
  const sys=document.getElementById('syenSw');if(sys)sys.onclick=()=>{const sp=(draft as any).spot||((draft as any).spot={});sp.yen=sp.yen===false;renderForm()};
  const isw=document.getElementById('instSw');if(isw)isw.onclick=()=>{draft.grid.instant=!draft.grid.instant;renderForm()};
  bindNotify();bindInstall();bindBan();bindKural(f);
  bindDeskRun();
  if(document.getElementById('sellAll'))document.getElementById('sellAll').onclick=()=>{if(!sellArm){sellArm=setTimeout(()=>{sellArm=0;renderForm()},4000);return renderForm()}
    clearTimeout(sellArm);sellArm=0;const keep=JSON.parse(JSON.stringify(orig));keep.liquidate=Date.now();keep.paused=true;save(keep,'Hepsini sat isteği gönderildi; bot birkaç saniye içinde satar ve durur.')};
  f.querySelectorAll<HTMLElement>('.field[data-k]').forEach(el=>{const k=el.dataset.k,inp=el.querySelector('input');
    if(!inp)return; // 1.183.15: botun kendisi yönettiği (kilitli, "otomatik") alanda kutu yok; atlanmazsa kayıttan sonra hata veriyordu
    // kutu sabit genişlikte; rakam kendi uzunluğu kadar yer kaplar, birimle birlikte ortada durur (yazarken boşluk açılmaz)
    const fit=()=>{inp.style.width=(Math.max(1,inp.value.length)+.4)+'ch'};fit();
    const set = (raw: string, fromBtn?: boolean) => {const mn=+inp.dataset.min,mx=+inp.dataset.max,dc=+inp.dataset.dec;
      const r0=String(raw).trim();let v=dc>0?parseFloat(r0.replace(',','.')):parseFloat(r0.replace(/[.,\s]/g,''));
      const em=el.querySelector('em');
      if(isNaN(v)||v<mn||v>mx){el.querySelector('.step').classList.add('bad');em.textContent=`${nf(mn,dc)} ile ${nf(mx,dc)} arasında olmalı`;draft._bad=(draft._bad||new Set()).add(k)}
      else{el.querySelector('.step').classList.remove('bad');em.textContent='';draft._bad?.delete(k);v=+v.toFixed(dc);if(k.startsWith('alkac.r.'))akSet(k,v);else SETP(draft,k,v);if(fromBtn)inp.value=fv(v,dc)}
      fit();refresh()};
    inp.oninput=()=>set(inp.value);inp.onblur=()=>{if(!draft._bad?.has(k))inp.value=fv(PV(draft,k),+inp.dataset.dec);fit()};
    el.querySelectorAll<HTMLElement>('button[data-d]').forEach(b=>b.onclick=()=>{const st=+inp.dataset.step;let v=PV(draft,k)+(+b.dataset.d)*st;
      v=Math.min(+inp.dataset.max,Math.max(+inp.dataset.min,v));set(String(+v.toFixed(+inp.dataset.dec)).replace('.',','),true)});
  });
  refresh();
}

/** Kara liste: masa başına; listedeki coinde yeni işlem açılmaz (yeni alım, kademe, elle alım/açma).
 *  Eldeki pozisyon kendi kurallarıyla (kâr al, zarar durdur) satılmaya devam eder. Silmek: satırı sola kaydır. */
const BAN_DESK: Record<string,'spot'|'lev'|'gspot'>={spot:'spot',gspot:'gspot',fut:'lev'};
function banList(): string[]{return banAll(draft)}
/** Öneriler: üç masanın elindekileri, zarar ettirenler ve izlenenler (zarar ettiren önce) */
function banSugg(): string[]{const L: any=S?.strategies?.live,have=new Set(banList());
  const c=[...(L?.coins||[]).filter((x: any)=>x.realized+x.open_pnl<0).map((x: any)=>sym(x.inst)),...(L?.positions||[]).map((p: any)=>sym(p.inst)),
    ...[...(((S as any)?.gspotr?.positions)||[])].map((p: any)=>p.sym||sym(p.inst||'')),...(((S as any)?.levr?.positions)||[]).map((p: any)=>p.sym),...(((draft as any).lev?.coins)||[])];
  return [...new Set(c.map(banKey))].filter(x=>x&&!have.has(x)).slice(0,12)}
const banTile=(x: string,k: string)=>`<button type="button" class="tile" ${k}="${escH(x)}">${cico(x+'-USDT')}<span class="nm">${escH(x)}</span></button>`;
function banSec(tab: string): string{const d=BAN_DESK[tab];if(!d)return '';const list=banList(),sg=banSugg();
  const rows=list.map(x=>`<div class="swr${swOpen==='ban:'+x?' open':''}" data-i="ban:${escH(x)}"><button class="swb" type="button" data-unban="${escH(x)}">${ic('i-trash')}Sil</button>
    <div class="row swc">${cico(x+'-USDT')}<div class="mid"><b>${escH(x)}</b><span class="bnd"><i>Spot</i><i>Global</i><i>Futures</i></span></div><div class="end"><em class="lk wn">YENİ İŞLEM YOK</em></div></div></div>`).join('');
  const hw=draft.haber_mode==='uyari';
  return accOpen('ban_all','Kara liste','i-ban','red',(list.length?`${list.length} coin · bütün masalarda ortak`:'boş · bütün masalarda ortak')+(hw&&tab!=='fut'?' · haber: uyarı':''),secDirty(['ban','haber_mode']))+`<div class="card banc">
    ${tab==='fut'?'':swRow('haberWarn',hw,'Haberde yalnız uyar','Açık: kötü haberli coin (çekim durdu, borsadan çıkarılıyor vb.) alınabilir, yalnız uyarı gösterilir. Kapalı: 24 saat yeni alım yok')/* Futures haber denetimi yapmaz: anahtar yalnız Spot ve Global'de görünür */}
    ${rows?`<div class="list banl" id="banList">${rows}</div>`:`<div class="bne">${ic('i-ban')}<span>Liste boş. Eklediğin coinde hiçbir masa yeni işlem açmaz.</span></div>`}
    <div class="banadd"><input class="inp" id="banIn" type="text" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="Coin ara, ör. IRYS"><button class="btn primary" type="button" id="banAdd">${ic('i-plus')}Ekle</button></div>
    <div class="bant coins4" id="banSug" hidden></div>
    ${sg.length?`<div class="bnh">${ic('i-plus')}<span>ÖNERİLER</span><small>dokun, ekle</small></div><div class="bant coins4">${sg.map(x=>banTile(x,'data-ban')).join('')}</div>`:''}
    <p class="hint bnp">Elindeki coin kendi kuralıyla satılır. Silmek için satırı sola kaydır; <b>Kaydet</b>'e basınca geçerli olur.</p></div>`+ACC_END}
function bindBan(){const d=BAN_DESK[STAB];if(!d)return;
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
/** Kara liste önerileri için borsadaki bütün coinler: Spot OKX TR, Global spot/Futures OKX Global (yalnız kripto) */
async function banPool(d: string): Promise<string[]>{
  let l: string[]=[];
  if(d==='spot'){l=Object.keys(LP).map(sym);if(!l.length)try{const j=await tfetch('https://tr.okx.com/api/v5/market/tickers?instType=SPOT',{cache:'no-store'},8000).then(r=>r.json());l=(j?.data||[]).map((t: any)=>t.instId.split('-')[0])}catch(e){}}
  else{const c=await gcat(d==='lev'?'sw':'g');l=c?[...c]:[]}
  return [...new Set(l.map(banKey))].sort()}
/** Global ve Futures ayar sekmelerinin başındaki çalışma kartı (Spot'taki ile aynı düzen): masayı durdur/aç (Kaydet ile)
 *  ve tek dokunuşla hepsini sat / kapat (iki dokunuşlu onay, istek hemen gider) */
const DESK_ARM: Record<string,ReturnType<typeof setTimeout>|0>={};
function deskRun(k: 'gspot'|'lev'): string{
  const d: any=(draft as any)[k]||{},on=d.on!==false,R: any=(S as any)?.[k==='gspot'?'gspotr':'levr'],n=(R?.positions||[]).length,arm=!!DESK_ARM[k];
  const nm=k==='gspot'?'Global spot':'Futures',wh=k==='gspot'?'OKX Global spot hesabında':'OKX Global futures · izole';
  return `<section><h2><span class="hb c-green">${ic('i-power')}</span>Çalışma</h2>
   <div class="runc${on?'':' pz'}"><div class="runh"><span class="rdot"></span><div><b>${nm} ${on?'canlı':'kapalı'}</b><small>${on?k==='gspot'&&gyHold()?'Yeni alım kapalı (yenileyici); satışlar çalışıyor':`${wh} gerçek emir`:k==='gspot'?'Yeni alım yok; eldeki coinler kurallarıyla satılır':'Yeni pozisyon açılmaz'}</small></div><em>${on?'GERÇEK':'KAPALI'}</em></div>
   <div class="rung"><button type="button" class="rtile ${on?'pause':'go'}" id="run_${k}"><span>${ic(on?'i-pause':'i-power')}</span><b>${on?'Masayı durdur':'Masayı aç'}</b><small>${on?(k==='gspot'?'yeni alım yapılmaz':'pozisyonlar kapanır'):'gerçek işlem başlar'}</small></button>
   <button type="button" class="rtile sell${arm?' arm':''}" id="all_${k}"${n?'':' disabled'}><span>${ic('i-sell')}</span><b>${arm?'Emin misin? Dokun':k==='gspot'?'Hepsini sat':'Tümünü kapat'}</b><small>${arm?'4 sn içinde dokun':n?`${n} ${k==='gspot'?'coin satılır':'pozisyon kapanır'}`:(k==='gspot'?'elde coin yok':'açık pozisyon yok')}</small></button></div>
   ${on!==((orig as any)?.[k]?.on!==false)?`<p class="hint"><b>Kaydet</b>'e basınca uygulanır.${!on&&k==='lev'?' Açık futures pozisyonları piyasa fiyatından kapanır.':''}</p>`:''}</div></section>`}
function bindDeskRun(){for(const k of ['gspot','lev'] as const){
  const r=document.getElementById('run_'+k);if(r)r.onclick=()=>{const d: any=(draft as any)[k]=(draft as any)[k]||{};d.on=d.on===false;d.real=d.on;renderForm()};
  const a=document.getElementById('all_'+k) as HTMLButtonElement;if(a)a.onclick=async()=>{
    if(!DESK_ARM[k]){DESK_ARM[k]=setTimeout(()=>{DESK_ARM[k]=0;renderForm()},4000);renderForm();return}
    clearTimeout(DESK_ARM[k] as any);DESK_ARM[k]=0;
    if(!token){toast('Önce Ayarlar\'dan GitHub bağlantısını kur');renderForm();return}
    const R: any=(S as any)?.[k==='gspot'?'gspotr':'levr'],ps: any[]=R?.positions||[],now=Date.now();
    const reqs=ps.map((p: any,i: number)=>({id:'a'+(now+i).toString(36),ts:now,desk:k==='gspot'?'gspotr':'lev',act:k==='gspot'?'sell':'close',sym:k==='gspot'?p.inst:p.sym}));
    if(!reqs.length){renderForm();return}
    for(const q of reqs)DESK_BUSY[(k==='gspot'?'gspotr':'lev')+':'+q.sym]=now;
    const ok=await cloudPatch(o=>{(o as any).desk_cmd=[...((o as any).desk_cmd||[]).filter((x: any)=>Date.now()-(x.ts||0)<600000),...reqs]},(k==='gspot'?'Global hepsini sat':'Futures tümünü kapat')+` (${reqs.length})`);
    toast(ok?`${reqs.length} ${k==='gspot'?'coin satılıyor':'pozisyon kapanıyor'}; bot birkaç saniyede piyasa fiyatından yapar`:'İstek gönderilemedi, tekrar dene',ok?'':patchWhy());
    if(!ok)for(const q of reqs)delete DESK_BUSY[(k==='gspot'?'gspotr':'lev')+':'+q.sym];
    renderForm()}}}
/** Acil fren: Spot durduysa Ayarlar › Koruma'dan yeniden başlatılır (kaydedince fren kalkar, bot girilen bütçeyle başlar) */
function spotExtra(){const L: any=S?.strategies?.live;if(!L?.halted)return '';
  const set=!!(draft as any).live_reset&&(draft as any).live_reset!==(orig as any)?.live_reset;
  return `<div style="margin:4px 0 8px"><button class="btn xsync${set?' on':''}" type="button" id="spotReset">${ic('i-refresh')}${set?'Kaydedince yeniden başlar':'Acil freni kaldır, yeniden başlat'}</button>
    <p class="hint">Fren devrede: ${escH(String(L.halt_reason||''))}. OKX TR'ye para yatırdıysan bütçeyi (Kasa) yatırdığın tutara göre gir, sonra buna dokunup kaydet. Bot bu bütçeyle temiz başlar.</p></div>`}
/** Simya'nın yeni otomatik alım kapısı kapalı mı (herkese açık özet: yalnız açık / kapalı) */
const smShut=(): boolean=>(S as any)?.live_public?.simya_kapi==='kapalı';
/** Ayarlar › Kasalar: OKX TR'ye yeni yatırılan paranın ne olacağı (karolarla seçilir) */
const SPLIT_OPTS: [string,string,string,string][]=[['simya','i-bolt','Simya öncelikli','yeni yatırma Simya\'ya'],['split','i-layers','Bölüştür','yarısı Futures · yarısı Global spot'],['off','i-bank','OKX TR\'de kalsın','elle aktarırsın']];
function splitExtra(): string{const x: any=(draft as any).xfer||{},v=x.auto_split==='simya'?'simya':x.auto_split==='off'?'off':'split',sp: any=(S as any)?.xfer?.split,l=sp?.last;
  const pend=sp&&(+sp.pend_tl>0||+sp.pend_usdt>0)?[+sp.pend_tl>0?tl(+sp.pend_tl,0):'',+sp.pend_usdt>0?U(+sp.pend_usdt,2):''].filter(Boolean).join(' + '):'';
  const body=v==='simya'?'Yatırma onaylanınca para OKX Global\'e geçer, Simya birikimine yazılır ve 1 USDT olunca (borsanın en az SOL çekimi daha yüksekse o tutara ulaşınca) SOL olarak Simya cüzdanına gider. Futures ve Global spot bu yatırmadan pay almaz. Bölüştürme Spot botunun parasını almaz.'
    :v==='split'?`Yatırma onaylanınca para OKX Global'e geçer. Simya payı açıksa önce o ayrılır; kalan yarısı Futures, yarısı Global spot bütçesine eklenir (kâr/zarar sayılmaz). Spot botunun parası alınmaz. ${nf(+sp?.min||10,0)} USDT altı bekler, biriktikçe gider.`
    :'Yatırılan para OKX TR\'de boşta kalır; Kasalar\'dan kendin gönderirsin.';
  const last=v==='simya'&&l?.simya?` <span>Son: Simya +${U(+l.simya,2)}.</span>`:v==='split'&&l?` <span>Son: Futures +${U(+l.fut||0,2)} · Global spot +${U(+l.gs||0,2)}.</span>`:'';
  const akg=akOn('global'),akf=akOn('fut'),akSplit=v!=='split'||!(akg||akf)?'':akg&&akf?' Al-kaç açıkken yenileyici kapısı Global spot veya Futures payını kesmez; masa kapalıysa o pay ötekine gider.'
    :akg?' <span>Al-kaç açık olan Global spot payını yenileyici kapısı kesmez.</span>':' <span>Al-kaç açık olan Futures payını yenileyici kapısı kesmez.</span>';
  return `<div class="field" style="border:0;padding-bottom:6px"><div class="lb"><b>Yeni yatırılan para</b><span class="h">Bankadan OKX TR'ye yatırdığın para</span></div></div>
   <div class="tiles spl" data-g="asplit" style="grid-template-columns:repeat(3,minmax(0,1fr));margin-bottom:8px">${SPLIT_OPTS.map(([k,i,n,sub])=>tile(v===k,k,i,n,sub)).join('')}</div>
   <p class="hint" style="margin:0 2px 12px">${body}${akSplit}${pend?` <span>Bekleyen: ${pend}.</span>`:''}${last}</p>${v==='simya'&&smShut()?`<div class="warn" style="margin:0 0 14px">${ic('i-info')}<div data-tam="1">Simya\'nın alım kapısı şu an kapalı: gönderilen para SOL olarak bekler, kapı açılana kadar yeni token alınmaz ve değeri SOL fiyatıyla değişir. Beklemesin dersen "OKX TR\'de kalsın" seç.</div></div>`:''}${mpayHint()}`}
/** Simya payı (bot/transfer._mpay_step): birikim, yoldaki tutar ve gönderilmeme sebebi. Kayıt şifreli (kilit kapalıyken yok). */
const mpayP=(): any=>{const m=(S as any)?.xfer?.mpay;return m&&typeof m==='object'?m:null};
/** [birikim yazısı, sebep] */
function mpayTxt(): [string,string]{const m=mpayP();if(!m)return ['',''];
  const acc=+m.acc||0,busy=+m.busy||0;
  return [U(acc,2)+(busy>0?` · ${U(busy,2)} yolda`:''),m.why?String(m.why):'']}
function mpayHint(): string{const m=mpayP();if(!m)return '';const [t,why]=mpayTxt(),x: any=(draft as any)?.xfer||{},on=x.meme_on!==false&&+x.meme_pct>0;
  return `<p class="hint" style="margin:0 2px 12px"><span>Simya payı birikimi: ${t}.</span>${why?` <span>${escH(noteNum(why))}</span>`:''}${on&&x.auto_split==='off'?' <span>Otomatik bölüştürme kapalıyken OKX TR yatırmasından pay ayrılmaz (para Global\'e gitmez); yalnız OKX Global\'e gelen yatırmadan ayrılır.</span>':''}${+m.sent>0?` <span>Bugüne kadar gönderilen: ${U(+m.sent,2)}.</span>`:''}</p>`}
function gspotExtra(){const g=(draft as any).gspot||{};let h='';
  {const G: any=(S as any)?.gspotr,b=+((orig as any)?.gspot?.budget)||0;  // ayardaki bütçe ile masadaki para neden farklı
    if(G&&g.on!==false&&b-(+G.start||0)>0.5&&b-gReal(G)>0.5)h+=`<div class="warn">${ic('i-info')}<div>Masada şu an ${U(gReal(G),2)} var. Bütçe ayarındaki ${U(b,0)} eski tutar: masadan çıkan para ayardan kendiliğinden düşmez, bot yalnız masadaki parayla çalışır (zarar sayılmaz). ${splitOn()?'Yeni yatırdığın para otomatik bölüştürmeyle kendiliğinden eklenir. ':''}Ayarı masadaki paraya indirmek için Global › Eşleştir.</div></div>`}
  const l1=(+g.budget||0)*(+g.lot_pct||0)/100,use=(+g.budget||0)*(+g.use_pct||0)/100;if(l1<5)h+=use>=5?`<div class="warn">${ic('i-info')}<div>1. kademe ${U(l1,2)}; borsanın en küçük emri 5 USDT olduğu için kademeler 5 USDT alınır (en çok ${Math.floor(use/5)} kademe). Bütçe büyüdükçe kendiliğinden yüzdeye döner.</div></div>`:`<div class="warn">${ic('i-info')}<div>Kullanılabilir bütçe ${U(use,2)}; 5 USDT'nin altında emir verilemez. Masa bütçe artana kadar bekler.</div></div>`;
  const GR: any=(S as any)?.gspotr;if(GR?.halt){const set=!!g.reset&&g.reset!==(orig as any)?.gspot?.reset;
    h+=`<div style="margin:4px 0 8px"><button class="btn xsync${set?' on':''}" type="button" id="gsReset">${ic('i-refresh')}${set?'Kaydedince yeniden başlar':'Yeniden başlat'}</button><p class="hint">Masa durdu: ${escH(String(GR.halt))}. Yeniden başlatınca kayıp sayacı sıfırlanır.</p></div>`}
  return h}
function futExtra(){const R=(S as any)?.levr,l=(draft as any).lev||{},e=levEff(l);let h='';
  if(l.auto!==false)h+=`<div class="corebox"><div class="cbh">${ic('i-shield')}<b>${akForm()?'Şu an geçerli kurallar':'Geçmiş testle seçilen kurallar'}</b><em>kasaya oranlı</em></div>
    <div class="cbg"><div><span>İşlem başına risk</span><b>%${nf(e.risk_pct,0)}</b></div><div><span>Zarar durdur</span><b>${akForm()?'%'+nf((+(S as any)?.alkac?.rules?.fut?.sl||.022)*100,1):nf(e.sl_atr,0)+' ATR'}</b></div><div><span>En fazla pozisyon</span><b>${hsPct() ? `${hsMx(hsSet().kripto_max)} kripto · ${hsMx(hsSet().max_pos)} hisse` : e.max_pos}</b></div>
    <div><span>Günlük zarar sınırı</span><b>%${e.daily_loss_pct}</b></div><div><span>${akForm()?'Giriş':'Kırılım · eğilim'}</span><b>${akForm()?'Al-kaç kırılım':e.brk_h+' · '+e.trend_h+' sa'}</b></div><div><span>Masayı durduran kayıp</span><b>${levLossT(levRisk(l)[1])}</b></div></div>
    <p class="hint">${akForm()?'Al-kaç açık: eski ATR stop, hedef ve kademe yeni işlemde kullanılmaz. Kaldıraç, risk ve zarar sınırları durur.':'Düşen piyasada KISA, yükselende UZUN açar; rejime göre ayar değiştirmek gerekmez.'} ${levRisk(l)[1]<+e.max_loss?`Masayı durduran kayıp, masadaki ${U(+R?.equity||0,2)} paraya göre küçüldü.`:'Masayı durduran kayıp, bütçenin %70\'inden küçük kalmaz.'}</p></div>`;
  if(+l.max_loss>+l.real_budget)h+=`<div class="warn">${ic('i-info')}<div>En fazla kayıp bütçeden büyük; bot onun yerine masadaki paraya göre küçülen sınırı (${levLossT(levRisk(l)[1])}) kullanır.</div></div>`;
  if(R?.dead)h+=`<div style="margin:4px 0 8px"><button class="btn xsync" type="button" id="levReset">${ic('i-refresh')}Yeniden başlat</button><p class="hint">Masa durdu: ${String(R.dead).replace(/</g,'&lt;')}. Yeniden başlatınca kayıp sayacı sıfırlanır ve bütçe fon hesabından yeniden tamamlanır.</p></div>`;
  return h}
/** Kademe merdiveni: ayarlara göre bir coinde her kademenin nerede, ne kadarla alınıp nerede satılacağı */
function ladder(){const el=document.getElementById('ladder');if(!el||!draft||draft.strategy!=='grid')return;
  const g=draft.grid,b=+draft.budget||0,l1=b*g.lot_pct/100,n=Math.max(1,Math.min(10,+g.max_lots||1));
  let px=1,cost=0,wc=0,qty=0,rows='',stopAt=0;
  for(let i=0;i<n;i++){px*=1-(i<2?g.step_pct:Math.max(g.step_pct,g.step3_pct||g.step_pct))/100;const amt=l1*(i===0?1:i===1?(g.lot2_pct??100)/100:(g.lot3_pct??100)/100);
    const avg=qty?wc/qty:0,dead=i>0&&px<=avg*(1-g.stop_pct/100);if(dead&&!stopAt)stopAt=i+1;
    const w=i===0?1:i===1?(g.lot2_pct??100)/100:(g.lot3_pct??100)/100;cost+=amt;wc+=w;qty+=w/px;const drop=(1-px)*100,pt=+g.pos_tp_pct||0,hep=(wc/qty*(1+pt/100)-1)*100;  // oranlar ağırlıkla: bütçe 0 olsa da NaN çıkmaz
    rows+=`<div class="lr${dead?' off':''}"><em>${i+1}</em><span><b>−%${nf(drop,1)}</b><small>ortalamadan</small></span><span><b>${tlk(amt)}</b><small>alım</small></span><span>${pt>0?`<b class="up">${hep<0?'−':'+'}%${nf(Math.abs(hep),1)}</b><small>${dead?'ulaşılmaz':'hepsi satılır'}</small>`:`<b class="up">+%${nf(g.lot_tp_pct,1)}</b><small>${dead?'ulaşılmaz':'kârla satılır'}</small>`}</span><i style="width:${Math.min(100,drop*2.2).toFixed(1)}%"></i></div>`}
  const avg=wc/qty,stopPx=(1-avg*(1-g.stop_pct/100))*100;
  setH(el,`<div class="ldh">Kademe merdiveni<span>${n} kademe · hepsi dolarsa ${tlk(cost)}</span></div>${rows}
    <p class="hint">Fiyat düştükçe sırayla alır; ${+g.pos_tp_pct>0?`kademeler tek tek satılmaz: fiyat o ana kadar alınan bütün kademelerin alış ortalamasının %${nf(g.pos_tp_pct,1)} üstüne çıkınca hepsi birden kârla satılır (son sütun: ortalamaya göre satış yeri). `:`her kademe kendi fiyatından %${nf(g.lot_tp_pct,1)} yükselince ayrı satılır. `}Fiyat alış ortalamasının %${nf(g.stop_pct,1)} altına (ortalamadan −%${nf(stopPx,1)}) inerse hepsi satılır.${stopAt?` <b class="dn">${stopAt}. kademeden itibaren zarar sınırına önce ulaşılır; bu kademeler hiç alınmaz.</b>`:''}</p>`)}
function clean(o){const c=JSON.parse(JSON.stringify(o,(k,v)=>k==='_bad'?undefined:v));return c}
function refresh(){
  const d=clean(draft),ch=JSON.stringify(orig)!==JSON.stringify(d);
  document.getElementById('savebar').hidden=!ch;document.getElementById('dirtyTag').hidden=!ch;updateChecks();ladder();
  document.querySelectorAll<HTMLElement>('.field[data-k]').forEach(el=>{const k=el.dataset.k;
    const st=el.querySelector('.step');if(!st)return; // kilitli (otomatik) alan: kilit yazısı korunur, etiketi değişmez
    st.classList.toggle('changed',P(orig,k)!==P(d,k));
    const all=[...(k==='target.amount'&&draft.target?.mode==='total'?[TGT_TOTAL]:[]),...SECTIONS.flatMap(s=>s.f),...Object.values(STRAT_F).flat()].find(f=>f[0]===k);
    if(all&&typeof all[2]==='function')el.querySelector('.h').textContent=all[2]()});
}

async function loadSettings(){
  try{
    await ayarReady;
    if(token){const r=await tfetch(apiAyar()+'?t='+Date.now(),{headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json'},cache:'no-store'});
      if(!r.ok)throw r.status;const j=await r.json(),raw=JSON.parse(utf8d(j.content));orig=await setOpen(raw);origRaw=JSON.parse(JSON.stringify(orig));
      if(pw&&!(raw.sec&&raw.sec.enc===1))toast('Ayar dosyası şifresiz geldi; içindeki ayarlar yok sayıldı');
      // 1.164.0: düz dosya kendiliğinden şifrelenmez (başkasının yazdığı ayar böylece geçerli olmasın). Eski şifreyle
      // açılan dosya yeni veri şifresiyle bir kez yeniden yazılır, sonra eski şifre silinir
      else if(setReseal)cloudPatch(()=>{},'Ayarlar yeni şifreyle').then(ok=>{if(ok){setReseal=false;pwOld='';localStorage.removeItem('masal_pw_eski')}})}
    else{orig=await setOpen(await tfetch(await ayarRaw()).then(r=>r.json()));origRaw=JSON.parse(JSON.stringify(orig))}
  }catch(e){if(e==='kilit'){orig=null;document.getElementById('setForm').innerHTML=`<div class="empty">${ic('i-lock')}<div>Ayarlar şifreli. Görmek ve değiştirmek için önce gerçek hesabın kilidini aç (veri şifren).</div></div>`;return}
    orig=rawSet(S?.settings);origRaw=null;if(e===401){token='';localStorage.removeItem('masal_token');toast('GitHub anahtarının süresi dolmuş, yeniden bağlan')}}
  if(!orig){document.getElementById('setForm').innerHTML=`<div class="empty">${ic('i-info')}<div>Ayarlar yüklenemedi</div></div>`;return}
  if(orig&&orig.grid&&orig.grid.use_pct==null)orig.grid.use_pct=40;
  if(orig&&orig.grid&&(orig.grid as any).vol_filter==null)(orig.grid as any).vol_filter=2;
  if(orig)(orig as any).lev={on:true,bank:100,auto:true,lev:3,risk_pct:1,max_pos:3,sl_atr:6,tp_atr:24,daily_loss_pct:5,fee_pct:.05,slip_pct:.05,coins:['BTC','ETH','SOL','XRP','DOGE','HYPE','ZEC','PEPE'],real:false,real_budget:30,real_lev:3,max_loss:10,real_reset:0,brk_h:20,trend_h:200,trend_on:true,kural_on:false,lad_on:true,cross_ok:false,...((orig as any).lev||{})};
  if(orig){const l=(orig as any).lev,k=l.kural;l.kural={dir:'both',long_in:[],long_out:[],short_in:[],short_out:[],...(k&&typeof k==='object'&&!Array.isArray(k)?k:{})}; // Futures kendi kuralım: eksik alanlar boş listeyle tamamlanır
    const sk=(orig as any).kural;(orig as any).kural={long_in:[],long_out:[],...(sk&&typeof sk==='object'&&!Array.isArray(sk)?sk:{})}}
  if(orig)delete (orig as any).lev.fast; // al-kaç modu kaldırıldı: eski anahtar bir sonraki kayıtta silinir
  if(orig&&typeof MM_DEF==='object'){const m=(orig as any).meme;(orig as any).meme={...MM_DEF,...(m&&typeof m==='object'&&!Array.isArray(m)?m:{})};memeSafe(orig)} // Simya masası (src/meme.ts): eksik alanlar botun varsayılanıyla
  if(orig)(orig as any).xfer={daily_max:10000,sweep_on:true,sweep_pct:50,sweep_days:7,sweep_min:10,auto_split:'split',meme_on:true,meme_pct:10,...((orig as any).xfer||{})}; // meme_on / meme_pct: Simya payı (botun varsayılanı açık, %10)
  if(orig&&orig.grid&&orig.grid.trend_filter_pct==null)orig.grid.trend_filter_pct=1;
  if(orig&&orig.grid&&(orig.grid as any).instant==null)(orig.grid as any).instant=true; // botun varsayılanı açık: kayıtta yoksa anahtar kapalı görünmesin
  if(orig&&!orig.notify)orig.notify={enabled:false,topic:'',trades:true,alerts:true,daily:true,money:true};
  if(orig?.notify&&orig.notify.daily_hour==null)orig.notify.daily_hour=21;
  if(orig)banSync(orig); // kara liste bütün masalarda ortak
  if(orig){const sp=(orig as any).spot;(orig as any).spot={yen:true,...(sp&&typeof sp==='object'&&!Array.isArray(sp)?sp:{})};delete (orig as any).spot.hold} // Spot yenileyici (bot: settings.DEFAULTS.spot); "hold" botun hesabıdır, kayda yazılmaz
  if(orig)(orig as any).gspot={on:true,real:false,yen:true,auto:true,budget:50,max_loss:15,lot_pct:10,lot2_pct:45,lot3_pct:77,step_pct:3.3,step3_pct:6.6,lot_tp_pct:3.5,stop_pct:10,max_lots:5,max_coins:5,use_pct:85,sma_hours:72,trend_filter_pct:5,vol_filter:4,coins:30,instant:true,trail:false,...((orig as any).gspot||{})};
  if(orig){const g=(orig as any).gspot;if((+g.preset||0)<GS_PRESET.v){Object.assign(g,GS_PRESET.set);g.preset=GS_PRESET.v}const l=(orig as any).lev;if(l&&(+l.preset||0)<LEV_PRESET.v){Object.assign(l,LEV_PRESET.set);l.preset=LEV_PRESET.v}} // bot: settings.GSPOT_PRESET
  if(orig){const rk=(orig as any).risk||{};(orig as any).risk={trade_pct:10,max_positions:5,stop_pct:5,daily_loss_pct:3,kill_pct:15,port_day_pct:8,port_week_pct:15,...rk};riskSafe(orig)}
  if(orig){(orig as any).alkac={on:true,fix:0,lock_pct:40,cap_pct:70,...(((orig as any).alkac&&typeof (orig as any).alkac==='object')?(orig as any).alkac:{})};alkacSafe(orig)}
  if(orig){orig.live=true;for(const k of ['gspot','lev'])if((orig as any)[k])(orig as any)[k].real=(orig as any)[k].on!==false} // deneme modu yok: masa açıksa gerçek
  topicPlain='';
  if(pw&&typeof orig.notify?.topic==='object'){try{topicPlain=await unseal(orig.notify.topic,pw)}catch(e){}}else if(typeof orig.notify?.topic==='string')topicPlain=orig.notify.topic;
  draft=JSON.parse(JSON.stringify(orig));renderConn();renderForm();
  kmAfterLoad(); // Kurallar › Yedekler'den istenen ayar geri yüklemesi taslağa uygulanır (kaydetmez)
}

/** Ayarlardaki tek bir şeyi buluta yazar (bekleyen başka değişikliklere dokunmadan): dil, tema, bildirim temizleme. */
let patchQ: Promise<unknown> = Promise.resolve(), patchErr: unknown = '';
/** Son bulut yazmasının neden başarısız olduğu, kullanıcının anlayacağı kısa sözle (bildirim balonunda parantez içinde) */
function patchWhy(): string {const e = patchErr; return e === 'kilit' ? '(önce gerçek hesabın kilidini aç)' : e === 'yok' ? '(GitHub bağlantısı kurulmamış)' : e === 401 ? '(GitHub anahtarının süresi dolmuş)' : e === 403 || e === 404 ? '(GitHub anahtarının yazma izni yok)' : '(bağlantı kurulamadı)';}
/** Bulut yazmaları (istekler, ayar kaydı, eşleştirme) tek sıradan gider: üst üste dokunuşlarda (409 çakışması) hiçbiri kaybolmaz.
 *  fn önce buluttaki güncel ayarlara (remote=true), kayıt başarılıysa bu cihazdaki kopyalara (remote=false) uygulanır. */
type PatchFn = (o: Settings, remote?: boolean) => void;
/** 1.192.1 (Mustafa'nın isteği): Futures "En fazla kayıp" bütçeden büyük kalmışsa ayar bir kez bütçenin %70'ine çekilir
 *  (bot zaten bunu kullanır: kaldirac_gercek.loss_cap); ekrandaki sayı da doğru olur. "loss_fix" ile bir daha yapılmaz. */
let LOSS_FX = false;
/** 1.192.2 (Mustafa'nın isteği): Simya zarar kes en çok %25, kapalı toplam zarar freni 10 USDT; bir kez ("safe_fix"; 1.199.0'da zarar kes için bir kez daha: 2). Bot aynısını uygular: settings.scale */
const memeSafe = (o: any): boolean => {const m = o?.meme; if (!m || typeof m !== 'object' || +m.safe_fix >= 2) return false;
  m.sl_pct = Math.min(+m.sl_pct || 25, 25); if (!m.safe_fix) m.max_loss = +m.max_loss || 10; m.safe_fix = 2; return true};
const lossFixed = (o: any): number => {const l = o?.lev, b = +l?.real_budget || 0; return l && !l.loss_fix && b > 0 && +l.max_loss >= b ? Math.round(70 * b) / 100 : 0};
/** 1.211.1 (Mustafa'nın isteği): çok genişletilmiş frenler bir kez daraltılır: portföy freni günlük %8 / haftalık %15, Spot günlük kayıp %10
 *  ("port_fix"; sonra kullanıcının yazdığı geçerlidir). Yalnız yeni alımı durduran sınırlar. Bot aynısını uygular: settings.risk_fix */
const RISK_FIX: Record<string, number> = {port_day_pct: 8, port_week_pct: 15, daily_loss_pct: 10};
const alkacSafe = (o: any): boolean => {if (!o || typeof o !== 'object') return false; const a = o.alkac && typeof o.alkac === 'object' ? o.alkac : (o.alkac = {}); let ch = false;
  if (!(+a.fix >= 1)) {a.on = true; if (a.lock_pct == null) a.lock_pct = 40; if (a.cap_pct == null) a.cap_pct = 70; a.fix = 1; ch = true}
  if (a.on !== false && !(+a.desk_fix >= 1)) {for (const k of ['gspot', 'lev', 'hisse', 'meme', 'deneme']) {const b = o[k]; if (b && typeof b === 'object' && b.on === false) b.on = true} if (o.meme && o.meme.wallet && o.meme.real === false) o.meme.real = true; a.desk_fix = 1; ch = true}
  return ch};
const riskSafe = (o: any): string[] => {const r = o?.risk, ch: string[] = []; if (!r || typeof r !== 'object' || +r.port_fix >= 1) return ch;
  for (const k in RISK_FIX) if (r[k] !== undefined && !(+r[k] > 0 && +r[k] <= RISK_FIX[k])) {r[k] = RISK_FIX[k]; ch.push(k)} r.port_fix = 1; return ch}; // dönen: daraltılan alanlar; dosyada olmayan alan yazılmaz (varsayılanı zaten dar)
const riskSay = (ch: string[]): string => 'Frenler daraltıldı: ' + Object.entries({port_day_pct: 'portföy günlük', port_week_pct: 'portföy haftalık', daily_loss_pct: 'Spot günlük kayıp'}).filter(([k]) => ch.includes(k)).map(([k, n]) => `${n} %${RISK_FIX[k]}`).join(' · ');
async function lossFix(): Promise<void> {
  if (LOSS_FX || !pw || !token) return; LOSS_FX = true;
  try {
    await ayarReady; const [o] = await cloudGet(), v = lossFixed(o), ms = !!(o as any).meme && !(+(o as any).meme.safe_fix >= 2), rk = !!(o as any).risk && !(+(o as any).risk.port_fix >= 1), ak = !(+(o as any).alkac?.fix >= 1) || ((o as any).alkac?.on !== false && !(+(o as any).alkac?.desk_fix >= 1)); if (!v && !ms && !rk && !ak) return;
    let rch: string[] = [];
    const ok = await cloudPatch((x, remote) => {const l = (x as any).lev; if (v && l && (!remote || lossFixed(x))) {l.max_loss = v; l.loss_fix = 1} memeSafe(x); {const c = riskSafe(x); if (remote) rch = c} alkacSafe(x)}, 'Zarar sınırları düzeltildi');
    if (ok) {if (rch.length || ms || v) toast(rch.length ? riskSay(rch) : ms ? 'Zarar sınırları düzeltildi: Futures ve Simya' : `Futures en fazla kayıp ${U(v, 2)} yapıldı`); else if (ak) toast('Al-kaç açıldı: masalar hızlı kâr ve süre kuralıyla işlem açabilir. Kapatmak Ayarlar › Al-kaç.'); if (!document.getElementById('setv')?.hidden) renderForm(); render()} else LOSS_FX = false;
  } catch (e) {LOSS_FX = false}
}
/** 1.176.7: ayar dosyasının şifreli kutusu eski tur sayısıyla (150 bin) yazılmışsa bir kez aynı içerikle yeniden kaydedilir
 *  (yeni kutu 600 bin turla şifrelenir; ayarlarda hiçbir şey değişmez). Kilit açık ve GitHub bağlantısı varken çalışır. */
let SEAL_UP = false;
async function sealUpgrade(): Promise<void> {
  if (SEAL_UP || !pw || !token) return; SEAL_UP = true;
  try {
    await ayarReady;
    const cur = await tfetch(apiAyar() + '?t=' + Date.now(), {headers: ghHead(), cache: 'no-store'}).then(r => { if (!r.ok) throw r.status; return r.json(); });
    const raw = JSON.parse(utf8d(cur.content)), it = +(raw?.sec?.iter || 0);
    if (raw?.sec?.enc === 1 && it > 0 && it < 600000) await cloudPatch(() => {}, 'Ayar şifrelemesi yenilendi');
  } catch (e) { SEAL_UP = false; }
}
function cloudPatch(fn: PatchFn, msg: string): Promise<boolean> {const p = patchQ.then(() => cloudPatch_(fn, msg)); patchQ = p.catch(() => {}); return p;}
const ghHead = (json?: boolean): Record<string, string> => ({Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json', ...(json ? {'Content-Type': 'application/json'} : {})});
const utf8d = (t: string) => decodeURIComponent(escape(atob(t.replace(/\n/g, '')))), utf8e = (t: string) => btoa(unescape(encodeURIComponent(t)));
/** Buluttaki ayar dosyasının güncel hâli: [ayarlar, sürüm kimliği] */
/** Ayarlar herkese açık depoda şifreli durur (OKX şifresiyle, botla aynı yöntem): linki alan biri tutarları, cüzdanı,
 *  kara listeyi göremez. Yalnız dil/tema düz kalır. Düz yazılmış alanlar şifrelinin üstüne yazılır (elle düzeltme). */
const SET_PUB = ['lang', 'theme', 'accent'];
let setReseal=false; // ayar dosyası eski şifreyle açıldı: bir sonraki fırsatta yeni şifreyle yeniden yazılır
async function setOpen(raw: any): Promise<any> {
  // 1.164.0: şifreli kutunun dışındaki düz alanlardan yalnız dil/tema/renk alınır (bot da böyle okur): depoya yazabilen
  // ama şifreyi bilmeyen biri düz alan ekleyerek ayar ya da komut değiştiremesin
  const pub: any = {}; if (raw && typeof raw === 'object') for (const k of SET_PUB) if (k in raw) pub[k] = raw[k];
  if (!raw || !raw.sec || raw.sec.enc !== 1) return pw ? pub : raw; // şifre varken kutusuz dosya: yalnız dil/tema/renk
  if (!pw) throw 'kilit';
  let sec: any;
  try { sec = await unseal(raw.sec, pw); }
  catch (e) {
    if (!pwOld || pwOld === pw) throw e;
    sec = await unseal(raw.sec, pwOld); setReseal = true;
    const n = sec?.notify; // içteki kutular (bildirim konusu, ntfy anahtarı) da yeni şifreye geçer
    if (n && typeof n === 'object') for (const f of ['topic', 'token']) {
      const v = n[f]; if (v && typeof v === 'object' && v.enc === 1) { try { n[f] = await seal(await unseal(v, pwOld), pw); } catch (er) {} }
    }
  }
  const deep = (b: any, o: any): any => {const r: any = {...b}; for (const k in o) r[k] = o[k] && typeof o[k] === 'object' && !Array.isArray(o[k]) && r[k] && typeof r[k] === 'object' && !Array.isArray(r[k]) ? deep(r[k], o[k]) : o[k]; return r;};
  return deep(sec, pub);
}
async function setSeal(o: any): Promise<any> {
  if (!pw) throw 'kilit';
  const pub: any = {}, rest: any = {};
  for (const k in o) (SET_PUB.includes(k) ? pub : rest)[k] = o[k];
  return {...pub, sec: await seal(rest, pw)};
}
async function cloudGet(): Promise<[any, string]> {
  if (!token) throw 401; // bağlantı yok: GitHub'a istek gönderilmez
  await ayarReady;
  const cur = await tfetch(apiAyar() + '?t=' + Date.now(), {headers: ghHead(), cache: 'no-store'}).then(r => { if (!r.ok) throw r.status; return r.json(); });
  return [await setOpen(JSON.parse(utf8d(cur.content))), cur.sha];
}
async function cloudPut(o: unknown, msg: string, sha0: string): Promise<Response> { void msg; // commit mesajı sabit: herkese açık depoda ayrıntı (tutar, yön, coin) görünmesin
  if (!token) throw 401; // bağlantı yok: yazma isteği gönderilmez
  const enc = await setSeal(o);
  await ayarReady;
  return tfetch(apiAyar(), {method: 'PUT', headers: ghHead(true), body: JSON.stringify({message: 'Ayarlar güncellendi', content: utf8e(JSON.stringify(enc, null, 2) + '\n'), sha: sha0, branch: 'main'})});
}
async function cloudPatch_(fn: PatchFn, msg: string, retry = true): Promise<boolean> {
  if (!token) { patchErr = 'yok'; return false; } fastWatch();
  try {
    const [o, sha0] = await cloudGet(); fn(o, true);
    const r = await cloudPut(o, msg, sha0);
    if (r.status === 409 && retry) return cloudPatch_(fn, msg, false); // aynı anda başka kayıt: güncel hâli alıp bir kez daha dene
    if (!r.ok) throw r.status;
    if (origRaw) try { fn(origRaw, false) } catch (e) { origRaw = null } if (orig) fn(orig, false); if (draft) fn(draft, false); if (S?.settings) fn(S.settings, false);
    return true;
  } catch (e) { patchErr = e; return false; }
}
/** 1.219.0: Ayarlar iki cihazda açıkken son kaydeden ötekinin değişikliğini geri çevirmesin (üç yönlü birleştirme).
 *  mine: bu ekrandan kaydedilen, base: ekran açılırkenki hâl, raw: o anda dosyada yazan (eksik alanlar tamamlanmadan),
 *  theirs: dosyanın şimdiki hâli. Bu ekranda değiştirilmemiş ama dosyada değişmiş alan dosyadan alınır; ikisinde de
 *  değiştiyse bu ekranınki geçerlidir. Listeler ve şifreli kutular bölünmez. mine yerinde değişir; dönen: ötekinden alınan var mı. */
const SET_REQ = ['deneme', 'stop_all', 'sell', 'convert', 'liquidate', 'xfer_req', 'xfer_cancel', 'dust', 'desk_cmd', 'kural_req', 'buy', 'clear', 'lang', 'theme', 'accent']; // save_ kendi kuralıyla alır
const setAtom = (v: any): boolean => !v || typeof v !== 'object' || Array.isArray(v) || v.enc === 1;
function setMerge3(mine: any, base: any, raw: any, theirs: any, skip: string[] = []): boolean {
  const eq = (a: any, b: any): boolean => JSON.stringify(a) === JSON.stringify(b), ob = (v: any): any => setAtom(v) ? {} : v; let got = false;
  for (const k of new Set([...Object.keys(mine), ...Object.keys(theirs)])) {
    if (skip.includes(k) || k === '__proto__') continue;
    const m = mine[k], b = base?.[k], t = theirs[k], known = raw != null;
    if (known && eq(t, raw[k]) || !known && t === undefined) continue; // dosyada değişmemiş
    if (!setAtom(m) && !setAtom(t) && (b === undefined || !setAtom(b))) { if (setMerge3(m, ob(b), known ? ob(raw[k]) : null, t)) got = true; continue; }
    if (!eq(m, b) || eq(m, t)) continue; // bu ekranda değişmiş
    if (t === undefined) delete mine[k]; else mine[k] = JSON.parse(JSON.stringify(t));
    got = true;
  }
  return got;
}
function setMerge(mine: any, base: any, raw: any, theirs: any): boolean {
  if (pw && Object.keys(theirs || {}).every(k => SET_PUB.includes(k))) return false; // dosya şifresiz geldi: içi okunmadı, "silinmiş" sayılmaz
  if (raw) theirs = {...raw, ...theirs}; // dosyadan kaybolan bölüm silinmiş sayılmaz
  let got = setMerge3(mine, base, raw, theirs, ['alkac', ...SET_REQ]);
  const T = theirs?.alkac, M = mine?.alkac;
  if (T && typeof T === 'object' && M && typeof M === 'object') { // Al-kaç anahtarları masa başına: on ve d birlikte okunur (akIn)
    if (setMerge3(M, base?.alkac || {}, raw ? raw.alkac || {} : null, T, ['on', 'd'])) got = true;
    const now = AK_DESKS.map(x => akIn(mine, x)), F = AK_DESKS.map((x, i) => now[i] !== akIn(base, x) ? now[i] : akIn(theirs, x));
    if (F.some((v, i) => v !== now[i])) {
      got = true; M.on = F.some(v => v); M.d = Object.fromEntries(AK_DESKS.map((x, i) => [x, M.on ? F[i] : true]));
    }
  }
  return got;
}
type SetBase = {o: any, r: any};
const setBase = (): SetBase => JSON.parse(JSON.stringify({o: orig || {}, r: origRaw}));
function save(obj?: Settings, msg?: string, keepDraft?: boolean): Promise<void> {const b = obj ? setBase() : undefined; const p = patchQ.then(() => save_(obj, msg, keepDraft, true, b)); patchQ = p.catch(() => {}); return p;}
async function save_(obj?: Settings, msg?: string, keepDraft?: boolean, retry = true, base0?: SetBase) {fastWatch();
  if(!token){toast('Kaydetmek için önce GitHub bağlantısını kur');STAB='app';renderForm();document.getElementById('connSec').scrollIntoView({behavior:'smooth'});return}
  if(draft._bad&&draft._bad.size&&obj===undefined){toast('Kırmızı alanları düzelt');return}
  if(obj===undefined){const kb=kuralBad();if(kb){toast(kb);return}} // eksik kural kaydedilmez (bot onu kullanamaz)
  const data=obj||clean(draft),btn=document.getElementById('save');btn.textContent='Kaydediliyor…';
  try{
    const [fr,sha0]=await cloudGet(),B=base0||setBase(),own=JSON.parse(JSON.stringify(data)),got=setMerge(data,B.o,B.r,fr);
    if((+(own as any).liquidate||0)>(+B.o.liquidate||0))data.paused=true; // "Hepsini sat" botu da durdurur: öteki cihaz arada açmış olsa da
    // Başka cihazdan/ekrandan gelmiş bekleyen istekler (satış, alım, aktarım, masa komutu, çevirme, hepsini sat, bildirim temizleme) bu kayıtla silinmesin
    {const d:any=data;
      d.deneme=fr.deneme;d.stop_all=fr.stop_all===true; // yalnız "Hepsini durdur" düğmesi değiştirir; ayar kaydı eski değerle geri açmasın
      for(const k of ['sell','convert'])if((fr[k]?.ts||0)>(d[k]?.ts||0))d[k]=fr[k];
      if((+fr.liquidate||0)>(+d.liquidate||0))d.liquidate=fr.liquidate;
      if(fr.notify&&d.notify&&(fr.notify.cleared||0)>(d.notify.cleared||0))d.notify.cleared=fr.notify.cleared;
      for(const k of ['xfer_req','xfer_cancel','dust','desk_cmd','kural_req','buy'])(d as any)[k]=fr[k]||[];if((+fr.clear||0)>(+(d as any).clear||0))(d as any).clear=fr.clear;for(const k of ['lang','theme','accent'])if(fr[k])(d as any)[k]=fr[k]}
    const r=await cloudPut(data,'Ayarlar uygulamadan güncellendi',sha0);
    if(r.status===409&&retry){btn.innerHTML=ic('i-check')+'Kaydet';return save_(own,msg,keepDraft,false,B)} // çakışma: güncel sürümle bir kez daha
    if(!r.ok)throw r.status;const prev=keepDraft?clean(draft):null;if(prev){const n=setBase();setMerge(prev,n.o,n.o,data)}
    orig=JSON.parse(JSON.stringify(data));draft=JSON.parse(JSON.stringify(data));origRaw=JSON.parse(JSON.stringify(data));
    if(prev)for(const k in prev)if(!['test_req','sell','convert','liquidate','xfer_req','xfer_cancel','dust','desk_cmd','kural_req','buy','clear'].includes(k))draft[k]=prev[k];
    // kayıt tamam: ekranın yeniden çizimi hata verse de "Kaydedilemedi" denmez (inceleme bulgusu 5)
    try{renderForm();if(S)render()}catch(err){console.error('Ayarlar çizilemedi',err)}
    toast((msg||'Kaydedildi. Bot birkaç saniye içinde yeni ayarlarla çalışır.')+(got?' · Öteki cihazda yapılan değişiklikler korundu.':''));
  }catch(e){toast(e==='kilit'?'Ayarlar şifreli: kaydetmek için önce gerçek hesabın kilidini aç':e===401?'GitHub anahtarının süresi dolmuş ya da silinmiş; Ayarlar → Uygulama bölümünden yeniden bağlan':e===403?'Yetki hatası: anahtarın Contents yazma izni olmalı':'Kaydedilemedi, tekrar dene ('+e+')')}
  finally{btn.innerHTML=ic('i-check')+'Kaydet'}
}

/** Bildirim balonu: yazıdan türü anlaşılır (hata kırmızı, tamam onay işareti, bilgi petrol), simge + yazı + kalan süre çizgisi */
let toastT;function toast(t,why?: string){const el=document.getElementById('toast');const s=String(t);
  const k=/yanlış|hata|yapılamadı|kaydedilemedi|edilemedi|gönderilemez|alınamadı|bulunamadı|başarısız|yetmez|olmalı|gir$|bağlı değil|süresi dolmuş/i.test(s)?'er':/gönderildi|kaydedildi|açıldı|kapatıldı|kopyalandı|eşitlendi|tamam|silindi|güncellendi|başlatıldı|değişti/i.test(s)?'ok':'in';
  el.className='toast t-'+k;el.innerHTML=`<span class="ti">${ic(k==='er'?'i-info':k==='ok'?'i-check':'i-bell')}</span><span class="tt"><span></span><span></span></span><i class="tbar"></i>`;
  // uzun bildirim: ilk parça kalın başlık, kalanı altında küçük ve en çok 4 satır (dokununca tamamı açılır)
  {const [a,b]=el.querySelectorAll<HTMLElement>('.tt span');let i=s.length>70?s.indexOf(' · '):-1;
   if(i>0&&i<14){const j=s.indexOf(' · ',i+3);if(j>0&&j<48)i=j} // "OKX TR · küçük bakiyeler" birlikte başlık
   if(i>0){a.textContent=s.slice(0,i);b.className='tb';b.textContent=s.slice(i+3).replace(/\s+·\s+/g,' · ')+(why?' '+why:'')}else{a.textContent=s;b.textContent=why?' '+why:''}}
  el.classList.toggle('long',s.length>70);el.hidden=false;el.onclick=()=>{if(el.classList.contains('long')&&!el.classList.contains('full')){el.classList.add('full');clearTimeout(toastT);toastT=setTimeout(()=>el.hidden=true,12000)}else el.hidden=true};
  if(/kopyalandı/i.test(s))mvCopied();
  clearTimeout(toastT);toastT=setTimeout(()=>el.hidden=true,k==='er'?Math.min(7000,3200+s.length*20):Math.min(4500,1900+s.length*16))}
let HIST: Trade[] = null, hCoin = '', hSide: '' | Side = '';
function showHist(on){overlayView(on);mainShow(on);document.getElementById('histv').hidden=!on;
  document.querySelector('header').hidden=on;scrollTo(0,0);if(!on)pollMarket()}
async function openHistory(){hCoin='';hSide='';showHist(true);
  const body=document.getElementById('histBody');body.innerHTML=`<div class="card">${skRows(6)}</div>`;
  const x=S.strategies[sel];document.getElementById('histTitle').textContent='İşlem geçmişi'+(x?.name?' · '+x.name:'');
  try{const d=await getData('trades.json');let list=d.strategies?.[sel];
    if(!list&&sel==='live'&&d.live_enc&&pw)list=await unseal(d.live_enc,pw);
    HIST=(list||x?.recent||[]).slice().sort((a,b)=>b.ts-a.ts)}
  catch(e){HIST=(x?.recent||[]).slice()}
  renderHist()}
function renderHist(){const body=document.getElementById('histBody');const all=HIST||[];
  if(!all.length){body.innerHTML=`<div class="card"><div class="empty">${ic('i-list')}<div>Bu hesapta henüz işlem yok.</div></div></div>`;return}
  const coins=[...new Set(all.map(t=>t.inst))].sort();
  const rows=all.filter(t=>(!hCoin||t.inst===hCoin)&&(!hSide||t.side===hSide));
  const sells=rows.filter(t=>t.side==='SAT'),pnl=sells.reduce((a,t)=>a+(t.pnl||0),0);
  let h=`<section style="margin-top:6px"><div class="hsumk"><div><b>${rows.length}</b><span>işlem</span></div><div><b>${rows.length-sells.length}</b><span>alım</span></div><div><b>${sells.length}</b><span>satış</span></div><div><b class="${cls(pnl)}">${sgn(pnl)}</b><span>TL kâr/zarar</span></div></div></section>
  <section><h2>${ic('i-coins')}Coin</h2><div class="coins4" id="hCoins"><button class="tile ${!hCoin?'on':''}" data-c=""><span class="ic">${ic('i-layers')}</span><span class="nm">Tümü</span></button>
    ${coins.map(c=>`<button class="tile ${hCoin===c?'on':''}" data-c="${c}">${cico(c)}<span class="nm">${sym(c)}</span>${pq(c)}</button>`).join('')}</div></section>
  <section><h2>${ic('i-list')}İşlemler<span class="hsum"><span class="seg" id="hSide">${[['','Tümü'],['AL','Alım'],['SAT','Satış']].map(([k,n])=>`<button class="${hSide===k?'on':''}" data-s="${k}">${n}</button>`).join('')}</span></span></h2>`;
  if(!rows.length)h+=`<div class="card"><div class="empty">${ic('i-list')}<div>Bu süzgeçte işlem yok.</div></div></div>`;
  let day='';
  for(const t of rows){const d=new Date(t.ts),dk=d.toDateString();
    if(dk!==day){if(day)h+='</div>';day=dk;const dp=rows.filter(r=>new Date(r.ts).toDateString()===dk&&r.side==='SAT').reduce((a,r)=>a+(r.pnl||0),0);
      h+=`<div class="dayh"><span>${d.toLocaleDateString(LANG==='en'?'en-GB':'tr-TR',{day:'numeric',month:'long',weekday:'long'})}</span>${dp?`<b class="${cls(dp)}">${sgn(dp)} TL</b>`:''}</div><div class="card list">`}
    const sell=t.side==='SAT',hm=String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0');
    h+=`<div class="row">${cico(t.inst,t.side,t.pnl<0)}<div class="mid"><b>${sym(t.inst)}${pq(t.inst)} ${sell?'satıldı':'alındı'}</b><span>${hm} · <span class="rz">${String(t.reason||'').replace(/</g,'&lt;')}</span> · ${px(t.price)}</span></div>
      <div class="end"><b>${tl(t.amount,0)}</b>${sell?`<span class="pill ${cls(t.pnl)||'z'}"><i>${t.pnl>=0?'▲':'▼'}</i>${nf(Math.abs(t.pnl))} TL<small>${t.pnl>=0?'kâr':'zarar'}</small></span>`:`<span class="pill buy">${ic('i-coins')}Alım</span>`}</div></div>`}
  if(day)h+='</div>';h+='</section>';
  body.innerHTML=h;
  body.querySelectorAll<HTMLElement>('#hCoins .tile').forEach(b=>b.onclick=()=>{hCoin=b.dataset.c;renderHist()});
  body.querySelectorAll<HTMLElement>('#hSide button').forEach(b=>b.onclick=()=>{hSide = b.dataset.s as '' | Side;renderHist()});
}
document.getElementById('histBtn').onclick=openHistory;
document.getElementById('closeHist').onclick=()=>showHist(false);
function showSettings(on){overlayView(on);mainShow(on);document.getElementById('setv').hidden=!on;
  document.querySelector('header').hidden=on;scrollTo(0,0);if(on)loadSettings();else pollMarket();navSave()}
document.getElementById('openSet').onclick=()=>showSettings(true);
document.getElementById('kuralBtn').onclick=()=>showKural(true);document.getElementById('closeKural').onclick=()=>showKural(false);kmBind();dnBind();ofBind();
document.getElementById('closeSet').onclick=()=>{if(draft&&JSON.stringify(orig)!==JSON.stringify(clean(draft))&&!confirmLeave())return;showSettings(false)};
let leaveArm=0;function confirmLeave(){if(leaveArm)return true;leaveArm=1;toast('Kaydedilmemiş değişiklik var. Çıkmak için geri tuşuna tekrar dokun.');setTimeout(()=>leaveArm=0,3500);return false}

/* ---------- bildirimler ---------- */
let topicPlain='';
const swRow=(id,on,title,sub)=>`<div class="sw ${on?'on':''}" id="${id}"><div class="lb"><b>${title}</b><span>${sub}</span></div><div class="track"><i></i></div></div>`;
/** Botun ntfy'a son gönderim durumu (özetteki perf.nt; tutar / kanal adı içermez): bildirim telefona gelmiyorsa sorunun
    botla ntfy arasında mı, yoksa telefonda mı olduğu buradan anlaşılır. */
function nSendH(): string {const n: any=(S as any)?.perf?.nt;if(!n||!(+n.ok_ts||+n.fail_ts))return '';
  const hm=(t: number)=>{const d=new Date(t);return String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0')},bad=(+n.fail_ts||0)>(+n.ok_ts||0);
  return bad?`<p class="hint"><b class="dn">Bot bildirimi ntfy'a gönderemiyor</b> <span>${escH(n.err||'')} · ${hm(+n.fail_ts)}</span> <span>Yeniden deniyor; sorun telefonda değil, botla ntfy arasında.</span></p>`
    :`<p class="hint"><span>Bot son bildirimi ntfy'a teslim etti</span> <span>${hm(+n.ok_ts)}</span> <span>Telefona düşmüyorsa ntfy uygulamasının pil kısıtlamasını kaldır ve otomatik başlatmaya izin ver.</span></p>`}
let NT_EDIT=false,NT_NEW: string|null=null; // bu oturumda girilen ntfy anahtarı (yalnız durum yazısı için; değer şifreli taslakta)
function notifySection(){
  const N=draft.notify||(draft.notify={enabled:false,topic:'',trades:true,alerts:true,daily:true,money:true,rules:true});
  const nOn=[N.money!==false,N.trades,N.alerts,N.daily,N.rules!==false].filter(Boolean).length;
  let h=accOpen('bild','Bildirimler','i-bell','violet',!pw?'Kilitli: önce gerçek hesabın kilidini aç':N.enabled?`Açık · ${nOn} tür bildirim`:'Kapalı',secDirty(['notify']))+`<div class="card">`;
  if(!pw)return h+`<div style="font-size:13px;color:var(--muted)">${ic('i-lock')} Bildirimleri açmak için önce ana ekranda <b>Gerçek hesap</b> kutusuna dokunup kilidi aç.</div></div>`+ACC_END;
  h+=swRow('nOn',N.enabled,'Telefona bildirim gönder','Olaylar anında telefonuna ve uygulamadaki zile düşer');
  if(N.enabled){
    const T=[['nMo',N.money!==false,'i-wallet','Para','Yatırma, çekme'],['nTr',!!N.trades,'i-coins','Al-sat','Alım, satım'],
      ['nAl',!!N.alerts,'i-shield','Uyarılar','Hata, acil fren'],['nDy',!!N.daily,'i-day','Günlük özet',`09:00 · ${String(N.daily_hour??21).padStart(2,'0')}:00`],
      ['nRu',N.rules!==false,'i-rules','Kurallar','Kural değişikliği, test sonucu']];
    const mask=topicPlain?topicPlain.slice(0,9)+'•'.repeat(Math.max(4,topicPlain.length-9)):'—';
    h+=`<div class="nsub">Hangi bildirimler gelsin</div>
      <div class="tiles ntiles">${T.map(([id,on,i,t,d])=>`<button type="button" class="tile ${on?'on':''}" id="${id}"><span class="ic">${ic(i as string)}</span><span class="nm">${t}</span><span class="pc">${d}</span><em class="ck">${ic(on?'i-check':'i-minus')}</em></button>`).join('')}</div>
      ${N.daily?`<div class="nhour">${field(['notify.daily_hour','Akşam özeti saati','Başkatip sabah 09:00\'da ve bu saatte tüm masaların özetini gönderir',':00',1,0,23,0])}</div>`:''}
      <div class="nsub">Bildirim kanalı</div>
      <div class="nchan"><span class="nci">${ic('i-lock')}</span><div class="nct"><b id="nTopic" data-m="1">${mask}</b><span>Gizli tut; bu adı bilen bildirimleri görür</span></div></div>
      <div class="nbtns"><button type="button" class="btn sm" id="nShow">${ic('i-eye')}Göster</button><button type="button" class="btn sm" id="nCopy">${ic('i-copy')}Kopyala</button><button type="button" class="btn sm" id="nTest">${ic('i-bell')}Test</button></div>
      ${nSendH()}
      <div class="nsub">ntfy hesabı</div>
      ${(() => {const a=(S as any)?.perf?.nt?.acct,ok=NT_NEW==null&&(a==='uygulama'||a==='gizli');
        const st=NT_NEW===''?'Silinecek · Kaydet\'e bas':NT_NEW?'Yeni anahtar girildi · Kaydet\'e bas':a==='red'?'Anahtar reddedildi':ok?'Bağlı':N.token?'Kayıtlı · bot birazdan kullanır':'Bağlı değil';
        const sub=NT_NEW!=null?'Kaydettikten sonra bot yeni oturumda kullanır':a==='red'?'Bildirimler hesapsız gidiyor; yeni anahtar ekle':a==='uygulama'?'Anahtar bu uygulamadan girildi; bildirimler hesabınla gidiyor':a==='gizli'?'Anahtar GitHub gizli ayarında; bildirimler hesabınla gidiyor. Bir şey yapman gerekmiyor':'İsteğe bağlı: bildirimler hesapsız da gelir';
        const form=!ok||NT_EDIT;
        return `<div class="nacc ${ok?'ok':a==='red'?'bad':''}"><span class="nci">${ic(ok?'i-check':'i-lock')}</span><div><b>${st}</b><span>${sub}</span></div>${ok&&!NT_EDIT?`<button type="button" class="btn sm" id="nTokEd">Değiştir</button>`:''}</div>
        ${form?`<div class="ntok"><input class="inp" id="nTok" type="password" autocomplete="off" spellcheck="false" placeholder="tk_… (ntfy.sh › Hesap › Erişim belirteci)"><button type="button" class="btn sm" id="nTokOk">${ic('i-check')}Ekle</button>${N.token?`<button type="button" class="btn sm" id="nTokDel">${ic('i-del')}Sil</button>`:''}</div>`:''}`})()}
      <details class="setup"${N.topic?'':' open'}><summary>${ic('i-phone')}Telefona kurulum (ntfy)</summary>
      <ol class="steps"><li><b>ntfy</b> uygulamasını kur: <a href="https://play.google.com/store/apps/details?id=io.heckel.ntfy" target="_blank" rel="noopener">Android</a> · <a href="https://apps.apple.com/app/ntfy/id1625396347" target="_blank" rel="noopener">iPhone</a></li>
      <li>ntfy'de <b>+</b> düğmesine dokun, <b>Kopyala</b> ile aldığın kanal adını yapıştır, <b>Abone ol</b>.</li>
      <li>Burada <b>Kaydet</b>'e bas, sonra <b>Test</b>'e dokun.</li></ol></details>`;
  }
  return h+'</div>'+ACC_END;
}
function bindNotify(){
  const N=draft.notify;if(!N||!pw)return;
  const t=(id,f)=>{const e=document.getElementById(id);if(e)e.onclick=f};
  t('nOn',async()=>{N.enabled=!N.enabled;
    if(N.enabled&&!topicPlain&&N.topic){N.enabled=false;toast('Kayıtlı bildirim kanalı açılamadı; sayfayı yenileyip tekrar dene');renderForm();return}
    if(N.enabled&&!topicPlain){topicPlain='masal-'+Array.from(crypto.getRandomValues(new Uint8Array(12)),b=>(b%36).toString(36)).join('');
      N.topic=await seal(topicPlain,pw)}
    renderForm()});
  t('nTr',()=>{N.trades=!N.trades;renderForm()});t('nAl',()=>{N.alerts=!N.alerts;renderForm()});t('nDy',()=>{N.daily=!N.daily;renderForm()});t('nMo',()=>{N.money=N.money===false;renderForm()});t('nRu',()=>{N.rules=N.rules===false;renderForm()});
  t('nShow',()=>{const e=document.getElementById('nTopic'),b=document.getElementById('nShow');if(!e||!topicPlain)return;const m=e.dataset.m==='1';e.dataset.m=m?'0':'1';e.textContent=m?topicPlain:topicPlain.slice(0,9)+'•'.repeat(Math.max(4,topicPlain.length-9));b.lastChild.textContent=m?'Gizle':'Göster'});
  t('nTokOk',async()=>{const v=((document.getElementById('nTok') as HTMLInputElement)?.value||'').trim();
    if(!/^tk_[A-Za-z0-9]{10,64}$/.test(v)){toast('Anahtar tk_ ile başlamalı');return}
    N.token=await seal(v,pw);NT_NEW=v;renderForm();toast('Anahtar eklendi; Kaydet\'e bas')});
  t('nTokDel',()=>{N.token='';NT_NEW='';renderForm()});
  t('nTokEd',()=>{NT_EDIT=true;renderForm()});
  t('nCopy',()=>{navigator.clipboard?.writeText(topicPlain).then(()=>toast('Konu adı kopyalandı'),()=>toast('Kopyalanamadı, elle seç'))});
  t('nTest',async()=>{try{const r=await tfetch('https://ntfy.sh/',{method:'POST',body:JSON.stringify({topic:topicPlain,title:'Masal',message:'Test bildirimi: bağlantı çalışıyor.',tags:['white_check_mark']})});
    toast(r.ok?'Test bildirimi gönderildi':'Gönderilemedi ('+r.status+')')}catch(e){toast('Gönderilemedi, bağlantını kontrol et')}});
}

/* ---------- Android uygulaması (android/ kabuğu, 1.191.0) ----------
 * Kabuk sayfaya MasalApk köprüsünü verir: WebView'da olmayan pano okuma, paylaşma ve dosya kaydetme buradan; tarayıcıda yoktur. */
const APK: any = (window as any).MasalApk;
if (APK) try {
  const def = (o: any, k: string, v: any) => Object.defineProperty(o, k, {value: v, configurable: true});
  def(navigator.clipboard, 'readText', async () => {const t = APK.paste(); if (!t) throw new Error('pano boş'); return t});
  def(navigator.clipboard, 'writeText', async (t: string) => APK.copy(String(t)));
  def(navigator, 'share', async (d: any) => APK.share(String(d.url || d.text || '')));
} catch (e) { /* eski WebView: sayfanın kendi yolu kullanılır */ }
/** Metni dosya olarak indir (APK'da İndirilenler klasörüne) */
function saveFile(name: string, text: string, mime: string): boolean {
  if (APK) return !!APK.save(name, mime, text);
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], {type: mime + ';charset=utf-8'})); a.download = name;
  document.body.appendChild(a); a.click(); setTimeout(() => {URL.revokeObjectURL(a.href); a.remove()}, 1500);
  return true;
}
/* ---------- ana ekrana ekleme ---------- */
let installEvt=null;
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();installEvt=e;if(!document.getElementById('setv').hidden&&draft)renderForm()});
window.addEventListener('appinstalled',()=>{installEvt=null;toast('Masal ana ekrana eklendi');if(draft)renderForm()});
const standalone = () => matchMedia('(display-mode: standalone)').matches || (navigator as Navigator & {standalone?: boolean}).standalone;
function themeMode(){try{return localStorage.getItem('masal-tema')||'auto'}catch(e){return 'auto'}}
const darkMQ=matchMedia('(prefers-color-scheme: dark)');
function applyTheme(){const m=themeMode(),d=m==='dark'||(m==='auto'&&darkMQ.matches);document.documentElement.dataset.theme=d?'dark':'light';
  document.querySelector<HTMLMetaElement>('meta[name=theme-color]').content=d?'#080D18':'#EDEEEA';APK?.bar(d)}
delete document.documentElement.dataset.accent;
function setTheme(m){try{localStorage.setItem('masal-tema',m)}catch(e){}applyTheme()}
darkMQ.addEventListener?.('change',applyTheme);applyTheme();
function installSection(){
  const tmn={light:LANG==='en'?'Light':'Açık',dark:'Koyu',auto:'Otomatik'}[themeMode()];
  let h=accOpen('app','Görünüm','i-phone','gray',`Tema ${tmn} · cihaz ${({auto:'otomatik',phone:'telefon',tablet:'tablet',desktop:'bilgisayar'} as any)[devMode()]} · sürüm ${APP_VERSION} · ${LANG==='en'?'English':'Türkçe'}${remoteVer&&vcmp(remoteVer.version,APP_VERSION)>0?' · yeni sürüm var':''}`,false)+`<div class="card">`;
  if(APK){const lk=APK.lock();h+=`<div style="display:flex;gap:8px;align-items:center;color:var(--acc-ink);font-weight:600;font-size:13.5px">${ic('i-check')}Android uygulaması · ${escH(APK.version())}</div>
    <div class="field" style="margin-top:10px"><div class="lb"><b>Parmak izi kilidi</b><span class="h">${lk==='none'?'Önce telefonuna ekran kilidi koy; sonra buradan açılır':'Masal açılırken ve 1 dakikadan uzun kapalı kalınca telefonunun kilidi sorulur'}</span></div>
    ${lk==='none'?'':`<button class="btn sm" id="apkLock" aria-pressed="${lk==='on'}">${ic(lk==='on'?'i-lock':'i-minus')}${lk==='on'?'Açık':'Kapalı'}</button>`}</div>`}
  else if(standalone())h+=`<div style="display:flex;gap:8px;align-items:center;color:var(--acc-ink);font-weight:600;font-size:13.5px">${ic('i-check')}Masal ana ekranında uygulama olarak yüklü</div>`;
  else if(installEvt)h+=`<div style="font-size:13px;margin-bottom:10px">Masal'ı ana ekrana ekle; kendi simgesiyle uygulama gibi açılır, internet yokken de son verileri gösterir.</div><button class="btn primary" id="instBtn" style="width:100%">${ic('i-phone')}Ana ekrana ekle</button>`;
  else h+=`<ol class="steps" style="margin-top:0"><li><b>Android (Chrome):</b> sağ üstteki ⋮ → <b>Ana ekrana ekle</b></li><li><b>iPhone (Safari):</b> Paylaş → <b>Ana Ekrana Ekle</b></li><li><b>Bilgisayar (Chrome/Edge):</b> adres çubuğundaki <b>Yükle</b> simgesi</li></ol>`;
  const tm=themeMode();
  h+=`<div class="prf prs"><b>Tema</b><div class="seg mini" id="themeTiles">${[['light','i-sun',LANG==='en'?'Light':'Açık'],['dark','i-moon','Koyu'],['auto','i-auto','Otomatik']].map(([k,i,n])=>`<button type="button" class="${tm===k?'on':''}" data-th="${k}">${ic(i)}${n}</button>`).join('')}</div></div>`;
  {const dm=devMode();h+=`<div class="prf prs"><b>Cihaz</b><div class="seg mini" id="devTiles">${[['auto','i-auto','Otomatik'],['phone','i-phone','Telefon'],['tablet','i-tablet','Tablet'],['desktop','i-desktop','Bilgisayar']].map(([k,i,n])=>`<button type="button" class="${dm===k?'on':''}" data-dv="${k}">${ic(i)}${n}</button>`).join('')}</div></div>`}
  h+=`<div class="prf prs"><b>Dil</b><div class="seg mini" id="langTiles">${[['tr','Türkçe'],['en','English']].map(([k,n])=>`<button type="button" class="${LANG===k?'on':''}" data-lg="${k}">${ic('i-globe')}${n}</button>`).join('')}</div></div>`;
  const newer=remoteVer&&vcmp(remoteVer.version,APP_VERSION)>0;
  h+=`<div class="ver"><div><b>Sürüm ${APP_VERSION}</b><span>${newer?'Yeni sürüm hazır: '+remoteVer.version:'Güncel'}${remoteVer?.date?' · '+remoteVer.date.split('-').reverse().join('.'):''}</span></div>
    <button class="btn ${newer?'primary':''}" id="verBtn">${ic('i-refresh')}${newer?'Güncelle':'Denetle'}</button></div>`;
  return h+'</div>'+ACC_END;
}
function bindInstall(){document.querySelectorAll<HTMLElement>('#langTiles button').forEach(t=>t.onclick=async()=>{const l=t.dataset.lg as 'tr'|'en';if(l===LANG)return;
    // dil bulutta tutulur: bütün cihazlar ve bildirimler aynı dilde
    localStore('masal_pref_ts',String(Date.now()));await cloudPatch(o=>{o.lang=l},'Dil değişti');
    setLang(l)});document.querySelectorAll<HTMLElement>('#devTiles button').forEach(t=>t.onclick=()=>{setDev(t.dataset.dv);document.querySelectorAll<HTMLElement>('#devTiles button').forEach(x=>x.classList.toggle('on',x===t))});document.querySelectorAll<HTMLElement>('#themeTiles button').forEach(t=>t.onclick=()=>{setTheme(t.dataset.th);localStore('masal_pref_ts',String(Date.now()));cloudPatch(o=>{(o as any).theme=t.dataset.th},'Tema değişti');document.querySelectorAll<HTMLElement>('#themeTiles button').forEach(x=>x.classList.toggle('on',x===t))});const v=document.getElementById('verBtn');if(v)v.onclick=()=>{if(remoteVer&&vcmp(remoteVer.version,APP_VERSION)>0)applyUpdate();else checkVersion(true)};const b=document.getElementById('instBtn');if(b)b.onclick=async()=>{installEvt.prompt();await installEvt.userChoice;installEvt=null;renderForm()}
  {const l=document.getElementById('apkLock');if(l)l.onclick=()=>{APK.setLock(APK.lock()!=='on');renderForm();toast(APK.lock()==='on'?'Parmak izi kilidi açık':'Parmak izi kilidi kapalı')}}}

/* ---------- sürüm ---------- */
let remoteVer=null;
const vcmp=(a,b)=>{const x=a.split('.').map(Number),y=b.split('.').map(Number);for(let i=0;i<3;i++){if((x[i]||0)!==(y[i]||0))return (x[i]||0)-(y[i]||0)}return 0};
async function checkVersion(manual?: boolean) {
  const was=remoteVer?.version;
  try{remoteVer=await tfetch('version.json?t='+Date.now(),{cache:'no-store'}).then(r=>r.json())}catch(e){if(manual)toast('Sürüm bilgisi alınamadı');return}
  const bar=document.getElementById('upbar');
  if(vcmp(remoteVer.version,APP_VERSION)>0){
    bar.innerHTML=`<div class="in">${ic('i-refresh')}<div><b>Yeni sürüm algılandı: ${remoteVer.version}</b><small>${(remoteVer.notes||[]).slice(0,2).join(' · ')}</small></div><button class="btn" id="upBtn">Güncelle</button></div>`;
    bar.hidden=false;document.getElementById('upBtn').onclick=applyUpdate;
  }else{bar.hidden=true;if(manual)toast('Masal güncel: sürüm '+APP_VERSION)}
  showNews();
  if(remoteVer.version!==was&&!document.getElementById('setv').hidden&&draft)renderForm();
}
/** Yenilikler: uygulama yeni sürümle ilk açıldığında, görülmemiş sürümlerin notları bir kez gösterilir. */
function showNews(){
  const seen=localStore('masal_seen_ver')||'1.51.1';
  if(!remoteVer||remoteVer.version!==APP_VERSION)return;
  if(vcmp(APP_VERSION,seen)<=0)return;
  const list=(remoteVer.history||[{version:remoteVer.version,notes:remoteVer.notes}]).filter((h: any)=>vcmp(h.version,seen)>0).slice(0,6);
  if(!list.length){localStore('masal_seen_ver',APP_VERSION);return}
  const q=document.getElementById('qsh');if(!q.hidden)return;
  localStore('masal_seen_ver',APP_VERSION);
  q.dataset.n='';qHead('i-spark','Tamam');document.getElementById('qTitle').textContent='Yenilikler';
  document.getElementById('qText').innerHTML=`<div class="news">${list.map((h: any)=>`<div><b>Sürüm ${h.version}</b><ul>${(h.notes||[]).map((n: string)=>`<li>${String(n).replace(/</g,'&lt;')}</li>`).join('')}</ul></div>`).join('')}</div>`;
  q.hidden=false;
}
async function applyUpdate(){
  try{const regs=await navigator.serviceWorker?.getRegistrations?.()||[];for(const r of regs)await r.update();
    const ks=await caches?.keys?.()||[];for(const k of ks)await caches.delete(k)}catch(e){}
  location.replace(location.pathname+'?v='+(remoteVer?.version||Date.now()));
}
setInterval(()=>{if(!document.hidden)checkVersion()},60000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkVersion()});
checkVersion();

/* ---------- açılış, logo, çevrimdışı ---------- */
let splashT0=Date.now();
function hideSplash(){const sp=document.getElementById('splash');if(!sp||sp.classList.contains('out'))return;
  setTimeout(()=>{sp.classList.add('out');setTimeout(()=>sp.remove(),400)},Math.max(0,450-(Date.now()-splashT0)))}
setTimeout(hideSplash,4000);
document.getElementById('logo').onclick=()=>{const l=document.querySelector('#logo .lg');const c = l.cloneNode(true) as Element;c.classList.remove('done');l.replaceWith(c);setTimeout(()=>c.classList.add('done'),1600)};
if('serviceWorker' in navigator&&location.protocol==='https:')navigator.serviceWorker.register('sw.js').catch(()=>{});
document.getElementById('save').onclick=()=>save();
document.getElementById('undo').onclick=()=>{draft=JSON.parse(JSON.stringify(orig));renderForm()};

mvKur();
(async()=>{await initLang();await openLink();load()})();
/* ---------- telefonun geri tuşu / geri kaydırma ----------
   Uygulama tek sayfa: geri tuşu tarayıcı geçmişinde geri gider ve uygulama kapanırdı. Her zaman bir "nöbetçi" geçmiş kaydı
   tutulur; geri basılınca en üstteki açık katman (PIN, alt pencere, açık satır, ayarlar, geçmiş, ajan masası) kapanır.
   Ana ekrandayken ilk geri bir uyarı gösterir, 2 sn içinde ikinci geri uygulamadan çıkar. */
let backExit = 0;
function backLayer(): boolean {
  const pin = document.querySelector<HTMLElement>('.pinv:not(.out) [data-k="x"]');
  if (document.querySelector('.pinv:not(.out)')) { if (pin && pin.textContent) pin.click(); return true; }
  const q = document.getElementById('qsh'); if (!q.hidden) { q.hidden = true; return true; }
  const sw = document.querySelectorAll('.swr.open'); if (sw.length) { swOpen = ''; sw.forEach(w => w.classList.remove('open')); return true; }
  if (!document.getElementById('setv').hidden) { document.getElementById('closeSet').click(); return true; }
  if (!document.getElementById('histv').hidden) { showHist(false); return true; }
  if (!document.getElementById('kuralv').hidden) { showKural(false); return true; }
  if (!document.getElementById('denv').hidden) { showDen(false); return true; }
  if (!document.getElementById('masav').hidden) { showMasa(false); return true; }
  if (!document.getElementById('ofisv').hidden) { showOfis(false); return true; }
  if (ofBack()) return true;
  if (VIEW !== 'home') { showView('home'); return true; }
  return false;
}
history.pushState({masal: 1}, '');
addEventListener('popstate', () => {
  if (backLayer()) { history.pushState({masal: 1}, ''); return; }
  if (Date.now() - backExit < 2000) { history.back(); return; }
  backExit = Date.now(); toast('Çıkmak için geri tuşuna tekrar bas'); history.pushState({masal: 1}, '');
});

/* ---------- sayfa yenilenince aynı yerde kal: bölüm, ayarlar sekmesi ve kaydırma konumu (bu sekmede saklanır) ---------- */
let navReady=false;
let navT: any=0;
/** Yer kaydı ekran çizildikten sonra: scrollY o anda okunursa tarayıcı çizimi yarıda kesip ölçer */
function navSave(){clearTimeout(navT);navT=setTimeout(navSave_,120)}
addEventListener('pagehide',()=>navSave_());
function navSave_(){if(!navReady)return;try{sessionStorage.setItem('masal_nav',JSON.stringify({v:VIEW,of:OF_ON?1:OF_RET?2:0,set:!document.getElementById('setv').hidden,stab:STAB,y:Math.round(scrollY)}))}catch(e){}}
{let t: any=0;addEventListener('scroll',()=>{clearTimeout(t);t=setTimeout(navSave,250)},{passive:true})}
(function navRestore(){
  let n: any=null;try{n=JSON.parse(sessionStorage.getItem('masal_nav')||'null')}catch(e){}
  if(!n){navReady=true;return}
  setTimeout(()=>{
    if(n.set){STAB=n.stab||'spot';showSettings(true)}else if((n.of===1||n.of===2&&n.v==='home')&&!isGuest())showOfis(true);else if(n.v&&n.v!=='home')showView(n.v);
    if(n.of===2&&n.v!=='home'&&!isGuest()){VIEW=n.v;OF_RET=true;ofBar()} // ofisten açılmış masa: yenilenince de ofise dönülebilir
    navReady=true;let k=0;const go=()=>{scrollTo(0,n.y||0);if(++k<6&&Math.abs(scrollY-(n.y||0))>4)setTimeout(go,400)};setTimeout(go,300);
  },60);
})();

/** Uzun listeler kısa görünür (ilk n satır); "Tümünü göster" ile açılır, tercih bu oturumda hatırlanır. */
const CLIP_OPEN=new Set<string>();
function clipList(id: string, n: number){
  const el=document.getElementById(id);if(!el)return;
  const rows=[...el.children].filter(c=>c.classList.contains('row')) as HTMLElement[];
  let b=el.querySelector<HTMLButtonElement>(':scope>.clipb');const open=CLIP_OPEN.has(id);rows.forEach((r,i)=>{const h=!open&&i>=n;if(r.hidden!==h)r.hidden=h});
  if(rows.length<=n){b?.remove();return}
  if(!b){b=document.createElement('button');b.type='button';b.className='clipb'}
  if(b!==el.lastElementChild)el.appendChild(b);
  const h=open?`${ic('i-chev')}Daha az göster`:`${ic('i-chev')}${rows.length-n} tane daha göster`;if((b as any)._h!==h){b.innerHTML=h;(b as any)._h=h}
  b.onclick=()=>{open?CLIP_OPEN.delete(id):CLIP_OPEN.add(id);clipList(id,n)};
}


/* ---------- 1.129: Asistan (Gemini, salt okur) · işlem kartları · pozisyon grafiği · son karar şeridi ----------
   Asistan: anahtar yalnız bu cihazın localStorage'ında durur (kodda, depoda, bulutta yok). 18 uygulaması aynı adresteyse
   onun kayıtlı anahtarı da kullanılır. Asistan yalnız okur ve açıklar: emir, kapatma ya da ayar değişikliği yapamaz. */
const AS_LS = 'masal-asistan-zeka', AS_18 = '18-asistan-zeka';
const AS_MODEL = ['gemini-2.5-flash', 'gemini-flash-latest'];
const AS: { h: { r: string, t: string }[], busy: boolean } = { h: [], busy: false };
function asKey(): { k: string, src: string } | null {
  for (const [n, src] of [[AS_LS, 'masal'], [AS_18, '18']]) {
    try { const j = JSON.parse(localStorage.getItem(n) || 'null'); if (j && typeof j.k === 'string' && j.k.length > 20 && j.on !== false) return { k: j.k, src }; } catch (e) {}
  }
  return null;
}
/** Asistana giden bağlam: botun açık verisinden kısa özet (anahtar, adres, şifre yok) */
function asCtx(): string {
  const s: any = S || {}, L: any = s.strategies?.live, F: any = s.levr, G: any = s.gspotr;
  const cut = (a: any[], n: number) => (a || []).slice(0, n);
  const o: any = {
    simdi: new Date().toLocaleString('tr-TR'), veri_zamani: s.updated, bot_surum: s.bot_ver,
    piyasa: s.piyasa, haber_yasaklari: s.haber?.bans,
    spot_tr: L && !L.locked ? { para_tl: liveEquity(L), bugun_tl: L.today_pnl, acil_fren: L.halted, beklemede: L.paused, gunluk_sinir: L.blocked_today,
      pozisyonlar: L.positions, son_islemler: cut(L.recent, 10), kayit: cut(L.log, 12), izleme: cut(L.watch?.items, 12) } : 'kilitli ya da yok',
    futures: F ? { acik: F.on, gunluk_sinir: F.halt, durdu: F.dead, para_usdt: F.equity, kz_usdt: deskNet('fut'), hisse_kz_usdt: deskNet('hisse'), kalan_zarar_payi: F.loss_left,
      pozisyonlar: F.positions, son_islemler: cut(F.trades, 10), kayit: cut(F.log, 15) } : 'kilitli ya da yok',
    futures_sinyal: cut(s.lev?.watch, 10),
    global_spot: G ? { durdu: G.halt, nakit: G.cash, pozisyonlar: G.positions, son_islemler: cut(G.trades, 10) } : 'kilitli ya da yok',
    global_aday: cut(s.gspot?.watch, 10),
    hisse: { acik: !!(s.settings?.hisse?.on), kapi: !akOn('fut') && (s.hsec?.closed === true || s.lev?.hisse_hold === true), secilen: cut(akOn('fut') && s.settings?.hisse?.auto !== false ? (typeof hsAuto === 'function' ? hsAuto() : s.hsec?.pick) : s.hsec?.pick, 12), ileri: s.hsec?.fwd || null },
    simya: (() => {const M: any = typeof mmR === 'function' && !(typeof mmLocked === 'function' && mmLocked()) ? mmR() : null; return M ? { deger: M.value, kapi: M.gate || '', durdu: M.dead || '', pozisyonlar: cut(M.positions, 8), son_islemler: cut(M.trades, 8) } : 'kilitli ya da yok'})(),
    atilim: s.denr ? { acik: s.denr.on, para: s.denr.equity, durdu: s.denr.dead || '', pozisyonlar: cut(s.denr.positions, 6), son_islemler: cut(s.denr.trades, 8) } : 'yok',
    yenileyici: { spot: s.syen ? { tl: s.syen.tl?.open, usdt: s.syen.usdt?.open, deneme_tl: !!s.syen.tl?.trial, deneme_usdt: !!s.syen.usdt?.trial } : null,
      global: s.gyen ? { acik: s.gyen.open, deneme: !!s.gyen.trial } : null, futures: s.kyen ? { kapali: s.kyen.closed, deneme: !!s.kyen.trial } : null },
    kagit_deneme: { spot_tl: s.syen?.tl?.trial || null, spot_usdt: s.syen?.usdt?.trial || null, global: s.gyen?.trial || null, futures: s.kyen?.trial || null },
    alkac: s.alkac || null,
  };
  let t = ''; try { t = JSON.stringify(o); } catch (e) {}
  try { const d = document.createElement('div'); d.innerHTML = nobetH(L || {}); t += '\nAJAN NÖBETİ: ' + (d.textContent || '').replace(/\s+/g, ' ').slice(0, 1800); } catch (e) {}
  return t.slice(0, 16000);
}
const AS_SYS = () => `Sen Masal adlı kişisel kripto botunun asistanısın. Kullanıcı botun sahibi Mustafa. Bot OKX TR spot, OKX Global spot, OKX Global Futures, Hisse, Simya ve Atılım masalarında gerçek parayla işlem yapar. ${akOn() ? `Al-kaç açık masalar: ${AK_DESKS.filter(d => akOn(d)).map(d => AK_AD[d]).join(', ')}. Bu masalarda yeni işlemler Al-kaç kuralıyla açılır; yenileyici ve kâğıt denemesi yeni alımı kapatmaz.${AK_DESKS.every(d => akOn(d)) ? '' : ' Öteki masalar eski kuralında: yenileyici ve test kapıları yeni alımı kapatabilir.'}` : 'Yenileyiciler ve kâğıt denemeleri yeni alımı kapatabilir.'}
Görevin: aşağıdaki güncel bot verisine bakarak soruları Türkçe, kısa ve düz yazıyla (madde işareti ve kalın yazı yok, en çok 6 cümle) cevaplamak: bot neden aldı ya da almadı, açık pozisyonlar nasıl, ajanlar ne diyor, bugün ne oldu.
Kurallar: Yalnız verideki bilgiye dayan; veride yoksa "veride göremiyorum" de, uydurma. Sen işlem açamaz, kapatamaz, emir iptal edemez, ayar değiştiremezsin; böyle bir istek gelirse bunu uygulamada kendisinin yapabileceğini söyle. Kesin kazanç vaat etme. Tutarlarda birimi yaz (TL ya da USDT).
GÜNCEL BOT VERİSİ:\n${asCtx()}`;
async function asAsk(q: string): Promise<string> {
  const key = asKey(); if (!key) throw new Error('anahtar yok');
  const contents = [...AS.h.slice(-8), { r: 'user', t: q }].map(m => ({ role: m.r, parts: [{ text: m.t }] }));
  let last = '';
  for (const m of AS_MODEL) {
    const body: any = { system_instruction: { parts: [{ text: AS_SYS() }] }, contents, generationConfig: { temperature: 0.3, maxOutputTokens: 700 } };
    if (m === 'gemini-2.5-flash') body.generationConfig.thinkingConfig = { thinkingBudget: 0 };
    const ac = new AbortController(), tm = setTimeout(() => ac.abort(), 25000);
    try {
      const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${m}:generateContent`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'x-goog-api-key': key.k }, body: JSON.stringify(body), signal: ac.signal });
      if (r.status === 400 || r.status === 401 || r.status === 403) { last = 'Anahtar kabul edilmedi'; break; }
      if (!r.ok) { last = `Model cevap vermedi (${r.status})`; continue; }
      const j = await r.json(), t = (j?.candidates?.[0]?.content?.parts || []).map((p: any) => p.text || '').join('').trim();
      if (t) return t.replace(/\*\*?|__|`+|^#+\s*/gm, '').replace(/^\s*[-•]\s+/gm, '· ');
      last = 'Boş cevap geldi';
    } catch (e) { last = 'Bağlantı kurulamadı'; } finally { clearTimeout(tm); }
  }
  throw new Error(last || 'Cevap alınamadı');
}
function openAsst() {
  const q = document.getElementById('qsh'); q.dataset.n = ''; qHead('i-spark', 'Kapat');
  document.getElementById('qTitle').textContent = 'Asistan';
  const box = document.getElementById('qText'), key = asKey();
  if (!key) {
    box.innerHTML = `<div class="xfs asst"><p class="xnote">Asistan botun verisini okuyup sorularını açıklar. Google AI Studio (Gemini) anahtarını bir kez yapıştır; yalnız bu telefonda saklanır, hiçbir yere yazılmaz.</p>
      <label class="gbin askey">${ic('i-lock')}<input id="asKeyIn" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Anahtarı yapıştır"><button type="button" class="aspaste" id="asPaste">${ic('i-copy')}Yapıştır</button></label>
      <button class="btn primary xgo" id="asSave">${ic('i-check')}Kaydet</button>
      <p class="hint">Asistan yalnız okur: işlem açamaz, kapatamaz, ayar değiştiremez.</p></div>`;
    const inp = document.getElementById('asKeyIn') as HTMLInputElement;
    (document.getElementById('asPaste') as HTMLElement).onclick = async () => { try { inp.value = (await navigator.clipboard.readText()).trim(); } catch (e) { inp.focus(); toast('Panodan okunamadı; uzun basıp yapıştır'); } };
    (document.getElementById('asSave') as HTMLElement).onclick = () => { const v = inp.value.trim(); if (v.length < 20) { toast('Anahtar eksik görünüyor'); return; }
      try { localStorage.setItem(AS_LS, JSON.stringify({ k: v, on: true })); } catch (e) { toast('Anahtar kaydedilemedi'); return; } toast('Anahtar kaydedildi'); openAsst(); };
    q.hidden = false; return;
  }
  const draw = () => {
    const log = document.getElementById('asLog'); if (!log) return;
    log.innerHTML = AS.h.length ? AS.h.map(m => `<div class="asm ${m.r === 'user' ? 'me' : 'ai'}">${escH(m.t).replace(/\n/g, '<br>')}</div>`).join('') + (AS.busy ? `<div class="asm ai wait"><i class="spn"></i>Düşünüyor…</div>` : '')
      : `<div class="asempty">${['Bot bugün neden almadı?', 'Açık pozisyonlarım nasıl?', 'Ajanlar şu an ne diyor?', 'Bugün ne oldu?'].map(s => `<button type="button" class="assug">${s}</button>`).join('')}</div>`;
    log.querySelectorAll<HTMLElement>('.assug').forEach(b => b.onclick = () => send(b.textContent || ''));
    log.scrollTop = log.scrollHeight;
  };
  const send = async (t: string) => {
    t = t.trim(); if (!t || AS.busy) return; AS.h.push({ r: 'user', t }); AS.busy = true; draw();
    const inp = document.getElementById('asIn') as HTMLInputElement; if (inp) inp.value = '';
    try { AS.h.push({ r: 'model', t: await asAsk(t) }); } catch (e: any) { AS.h.push({ r: 'model', t: `${e?.message || 'Hata'}. Biraz sonra tekrar dene.` }); }
    AS.busy = false; AS.h = AS.h.slice(-20); draw();
  };
  box.innerHTML = `<div class="xfs asst"><div class="aslog" id="asLog"></div>
    <div class="asrow"><input id="asIn" type="text" autocomplete="off" placeholder="Botla ilgili sor…" enterkeyhint="send"><button type="button" class="btn primary" id="asGo">${ic('i-spark')}Sor</button></div>
    <div class="asfoot"><span>Yalnız okur, işlem yapmaz</span>${key.src === 'masal' ? `<button type="button" id="asDel">Anahtarı sil</button>` : ''}</div></div>`;
  const inp = document.getElementById('asIn') as HTMLInputElement;
  inp.onkeydown = e => { if (e.key === 'Enter') send(inp.value); };
  (document.getElementById('asGo') as HTMLElement).onclick = () => send(inp.value);
  const del = document.getElementById('asDel'); if (del) del.onclick = () => { try { localStorage.removeItem(AS_LS); } catch (e) {} AS.h = []; toast('Anahtar silindi'); openAsst(); };
  draw(); q.hidden = false;
}
document.getElementById('asstBtn')?.addEventListener('click', openAsst);
document.addEventListener('click', e => { if ((e.target as HTMLElement).closest?.('#masaAsk')) openAsst(); });

/** İşlem kartı: yeni alım, satış, açma ya da kapatma görülünce ekranın üstünde kısa, renkli bir kart belirir.
 *  İlk açılışta eski işlemler gösterilmez; yalnız son görülen zamandan sonrakiler sırayla gelir. */
const TC_LS = 'masal_trade_seen'; let TC_Q: any[] = [], TC_ON = false;
function tradeEvents(): any[] {
  const s: any = S || {}, out: any[] = [];
  const L: any = s.strategies?.live; if (L && !L.locked) for (const t of (L.recent || []).slice(0, 10)) out.push({ ts: t.ts, k: t.side === 'AL' ? 'al' : (t.pnl || 0) >= 0 ? 'kar' : 'zar', dk: 'Spot', t: `${t.side === 'AL' ? 'Alındı' : 'Satıldı'} · ${sym(t.inst)}`, v: t.side === 'AL' ? tl(t.amount, 0) : `${sgn(t.pnl || 0)} TL` });
  const F: any = s.levr; if (F) {
    for (const t of (F.trades || []).slice(0, 10)) out.push({ ts: t.ts, k: (t.pnl || 0) >= 0 ? 'kar' : 'zar', dk: isStk(t.sym) ? 'Hisse' : 'Futures', t: `Kapandı · ${t.sym} ${t.side === 'UZUN' ? 'uzun' : 'kısa'}`, v: `${sgn(t.pnl || 0)} USDT` });
    for (const [ts, , m] of (F.log || []).filter((l: any) => l[1] === 'buy' && /^GERÇEK (AÇ|EKLE)/.test(l[2])).slice(0, 15)) out.push({ ts, k: 'al', dk: isStk(String(m).replace(/^GERÇEK (AÇ|EKLE) /, '').split(' ')[0]) ? 'Hisse' : 'Futures', t: `${/EKLE/.test(m) ? 'Eklendi' : 'Açıldı'} · ${String(m).replace(/^GERÇEK (AÇ|EKLE) /, '').split(' · ')[0]}`, v: '' });
  }
  const G: any = s.gspotr; if (G) for (const t of (G.trades || []).slice(0, 10)) out.push({ ts: t.ts, k: t.side === 'AL' ? 'al' : (t.pnl || 0) >= 0 ? 'kar' : 'zar', dk: 'Global', t: `${t.side === 'AL' ? 'Alındı' : 'Satıldı'} · ${t.sym}`, v: t.side === 'AL' ? U(t.usd || 0, 2) : `${sgn(t.pnl || 0)} USDT` });
  const R: any = typeof mmR === 'function' && !(typeof mmLocked === 'function' && mmLocked()) ? mmR() : null;
  if (R) for (const t of (R.trades || []).slice(0, 10)) out.push({ ts: +t.ts, k: t.side === 'AL' ? 'al' : (t.pnl || 0) >= 0 ? 'kar' : 'zar', dk: 'Simya', t: `${t.side === 'AL' ? 'Alındı' : 'Satıldı'} · ${t.sym || '?'}`, v: t.side === 'AL' ? U(+t.usd || 0, 2) : `${sgn(t.pnl || 0)} USDT` });
  const D: any = s.denr; if (D) {
    for (const t of (D.trades || []).slice(0, 20)) out.push({ ts: +t.ts, k: (t.pnl || 0) >= 0 ? 'kar' : 'zar', dk: 'Atılım', t: `${t.part ? 'Kademe satıldı' : 'Kapandı'} · ${t.sym} ${t.side === 'UZUN' ? 'uzun' : 'kısa'}`, v: `${sgn(t.pnl || 0)} USDT` });
    for (const [ts, , m] of (D.log || []).filter((l: any) => l[1] === 'buy').slice(0, 15)) out.push({ ts, k: 'al', dk: 'Atılım', t: `${/^EKLE/.test(m) ? 'Eklendi' : 'Açıldı'} · ${String(m).replace(/^(AÇ|EKLE) /, '').split(' · ')[0]}`, v: '' });
  }
  return out.filter(e => +e.ts > 0).sort((a, b) => a.ts - b.ts);
}
function tradeWatch() {
  const ev = tradeEvents(); if (!ev.length) return;
  const max = ev[ev.length - 1].ts, seen = +(localStore(TC_LS) || 0);
  localStore(TC_LS, String(Math.max(max, seen)));
  if (!seen) return;
  const fresh = ev.filter(e => e.ts > seen && Date.now() - e.ts < 6 * 3600e3).slice(-3);
  if (fresh.length) { TC_Q.push(...fresh); if (!TC_ON) tcNext(); }
}
function tcNext() {
  const e = TC_Q.shift(); if (!e) { TC_ON = false; return; } TC_ON = true;
  let el = document.getElementById('tcard'); if (!el) { el = document.createElement('div'); el.id = 'tcard'; document.body.appendChild(el); }
  el.className = 'tcard tc-' + e.k;
  el.innerHTML = `<span class="tci">${ic(e.k === 'al' ? 'i-buy' : e.k === 'kar' ? 'i-check' : 'i-sell')}</span><span class="tct"><small>${escH(e.dk)} · ${masaClock(e.ts)}</small><b>${escH(e.t)}</b></span>${e.v ? `<em>${escH(e.v)}</em>` : ''}`;
  el.onclick = () => { el.classList.remove('on'); };
  void el.offsetWidth; el.classList.add('on');
  setTimeout(() => { el.classList.remove('on'); setTimeout(tcNext, 350); }, 4800);
}

/** Pozisyon grafiği: tasfiye, stop, giriş, şimdi ve hedef aynı ölçekte; yeşil bölge kâr, kırmızı bölge zarar tarafı */
function levChartH(p: any): string {
  const e = +p.entry, n = +p.now || e, st = +p.stop, tp = +p.tp, lq = +p.liq, up = p.side === 'UZUN', win = up ? n >= e : n <= e;
  const pts = ([['Tasfiye', lq, 'lq'], ['Stop', st, 'st'], ['Giriş', e, 'en'], ['Şimdi', n, 'nw'], ['Hedef', tp, 'tp']] as [string, number, string][]).filter(x => x[1] > 0);
  if (pts.length < 3) return '';
  const vs = pts.map(x => x[1]), lo = Math.min(...vs), hi = Math.max(...vs), sp = (hi - lo) || 1;
  const X = (v: number) => 3 + (v - lo) / sp * 94;
  const pf = (v: number) => nf(v, v >= 100 ? 2 : v >= 1 ? 4 : Math.min(8, 2 - Math.floor(Math.log10(v || 1))));
  const seg = (a: number, b: number, c: string) => `<i class="pz ${c}" style="left:${Math.min(a, b).toFixed(1)}%;width:${Math.abs(b - a).toFixed(1)}%"></i>`;
  const zone = (tp > 0 ? seg(X(e), X(tp), 'up') : '') + (st > 0 ? seg(X(e), X(st), 'dn') : '');
  const sorted = pts.slice().sort((a, b) => a[1] - b[1]);
  // etiketler çakışmasın: her etiket boş olan ilk sıraya (üst, alt, 2. alt, 2. üst) yerleşir
  const ROWS = ['t', 'b', 'b2', 't2'], end: Record<string, number> = { t: -99, b: -99, b2: -99, t2: -99 }, used = new Set<string>();
  const marks = sorted.map(([lb, v, k]) => { const x = X(v), al = x < 14 ? 'l' : x > 86 ? 'r' : 'c', txt = pf(v);
    const w = Math.max(lb.length, txt.length) * 2.3 + 3, a = al === 'l' ? x : al === 'r' ? x - w : x - w / 2;
    const pref = k === 'nw' ? ['t', 't2', 'b', 'b2'] : ROWS, row = pref.find(r => end[r] + 1.5 <= a) || pref.reduce((m, r) => end[r] < end[m] ? r : m);
    end[row] = a + w; used.add(row);
    return `<i class="pm ${k}${k === 'nw' ? (win ? ' w' : ' l') : ''}" style="left:${x.toFixed(1)}%"></i><span class="pl ${k}${k === 'nw' ? (win ? ' w' : ' l') : ''} ${row} ${al}" style="left:${x.toFixed(1)}%"><em>${lb}</em>${txt}</span>`; }).join('');
  const mt = used.has('t2') ? 84 : 46, mb = used.has('b2') ? 86 : used.has('b') ? 48 : 12;
  const dist = (v: number) => nf(Math.abs(v / n - 1) * 100, 1);
  const chip = (c: string, i: string, lb: string, v: string) => `<span class="pc ${c}">${ic(i)}<em>${lb}</em><b>%${v}</b></span>`;
  const chips = (tp > 0 ? chip('tp', 'i-target', 'Hedefe', dist(tp)) : '') + (st > 0 ? chip('st', 'i-stop', 'Stopa', dist(st)) : '') + (lq > 0 ? chip('lq', 'i-info', 'Tasfiyeye', dist(lq)) : '');
  return `<div class="pchart"><div class="pbar" style="margin:${mt}px 0 ${mb}px">${zone}${marks}</div>
    <div class="pcs">${chips}</div><small>${ic(up ? 'i-buy' : 'i-sell')}${up ? 'Uzun: fiyat yükseldikçe kâr' : 'Kısa: fiyat düştükçe kâr'}</small></div>`;
}

/* ---------- 1.130: Komuta özeti (fikir: "önce kararlar, sonra grafikler"; Masal'a özgü noktalı göstergeler) ----------
   Üstte dikkat isteyenler riske göre sıralı, her biri yazıyla; altında masa kutuları (simge, büyük rakam, değişim oku,
   son işlemlerden noktalı mini grafik) ve bugünün saat şeridi (işlemler saat saat, "Şimdi" işaretiyle). */
function dotsH(vals: number[], cols = 14, rows = 5): string {
  const v = vals.slice(-cols), mx = Math.max(1e-9, ...v.map(Math.abs));
  let h = '';
  for (let c = 0; c < cols; c++) {
    const x = v[c - (cols - v.length)], n = x == null ? 0 : Math.max(1, Math.round(Math.abs(x) / mx * rows));
    h += `<span class="dc">${Array.from({ length: rows }, (_, r) => `<i class="${rows - r <= n ? (x >= 0 ? 'p' : 'n') : ''}"></i>`).join('')}</span>`;
  }
  return `<div class="dm">${h}</div>`;
}
/** 1.179 Bento: masa ekranlarının üstünde tek büyük özet kartı (masanın değeri, bugün / toplam, pozisyondaki pay halkası,
 *  nakit-pozisyon çubuğu) ve altında dört küçük pastel kart (açık pozisyon, kazanma, kapanan işlem, son 7 gün çubukları).
 *  Her masa kendi renginde; veriler masanın kendi kaydından (bot) gelir, burada hesap yeniden yapılmaz. */
interface DB { k: string; n: string; i: string; val: number; cur: 'tl' | 'usd'; today: number; total: number; inPos: number; pos: number[]; tr: [number, number][]; cnt?: number; n7?: number | string; win: number | null; st: string; on: boolean }
/** Kapanan pozisyonlar: aynı pozisyonun kademe satışları ve son kapanışı tek işlem (bot: config.by_position). Dönen: toplam kâr/zararlar */
const byPos = (a: any[]): number[] => {const m = new Map<string, number>(); let i = 0;
  for (const t of a || []) {if (!t || !isFinite(+t.pnl)) continue; const o = t.open || t.bts, k = o ? `${t.mint || t.sym || t.inst}|${t.side}|${o}` : `#${i++}`; m.set(k, (m.get(k) || 0) + (+t.pnl || 0))}
  return [...m.values()]};
const winP = (a: number[]): number | null => a.length ? a.filter(v => v > 0).length / a.length * 100 : null;
/** Kapanış sayısı ve kazanma: masanın listesi (kademeler tek kapanış); silinmiş geçmiş varsa daha uzun olan kalıcı defter */
const cntOld = (k: string): boolean => {const L = ledR(k), G: any = k === 'global' && L ? (S as any)?.gspotr : null; return !!G && Math.abs((+G.pnl || 0) - (+G.rp_adj || 0) - sumPl(G.positions) - +L.pnl) >= .1}; // toplamda olup sayımda olmayan eski satışlar var
const cntW = (k: string, n: number, w: number | null, known = 0): {cnt: number; win: number | null} => {const L = ledR(k); return L && +L.n > n && (!n || Math.abs(+L.pnl - known) >= .1) ? {cnt: +L.n, win: +L.win / +L.n * 100} : {cnt: n, win: n ? w : null}};
function deskData(sc: string): DB | null {
  const d7 = new Date().setHours(0, 0, 0, 0) - 6 * 864e5, wk = (a: any[], all: any[]) => {const n = byPos((a || []).filter((t: any) => +t?.ts >= d7)).length; return (all || []).length >= 40 && all.every((t: any) => +t?.ts >= d7) ? n + '+' : n}; // bot son 40 işlemi gönderir: hepsi bu haftadansa sayı eksik olabilir
  // son 7 gün: kademe satışları tek kapanış (Kazanma kutusuyla aynı sayım); Spot'ta her satış bir kapanıştır
  const day = (a: any[], f: (t: any) => boolean = () => true): [number, number][] => (a || []).filter((t: any) => t && isFinite(+t.pnl) && f(t)).map((t: any) => [+t.ts || 0, +t.pnl || 0]);
  const win = (a: [number, number][]) => a.length ? a.filter(t => t[1] > 0).length / a.length * 100 : null;
  if (sc === 'sp') {
    const x: any = S?.strategies?.live; if (!x || x.locked) return null; const eq = liveEquity(x), sells = (x.recent || []).filter((t: any) => t?.side === 'SAT');
    const tr = (x.dlog || []).length ? (x.dlog as any[]).map((d: any) => [new Date(d.day + 'T12:00:00').getTime(), +d.net || 0] as [number, number]) : day(x.recent, (t: any) => t.side === 'SAT');
    return {k: 'sp', n: 'Spot', i: 'i-coins', val: eq, cur: 'tl', today: (+x.today_pnl || 0) + spotMove(x), total: deskNet('spot') || 0, inPos: (x.positions || []).reduce((a: number, p: any) => a + (+p.value || 0), 0),
      pos: (x.positions || []).map((p: any) => +p.pnl || 0), tr, st: deskShort('spot') || 'çalışıyor', on: !deskShort('spot'),
      ...cntW('spot', Math.max(+x.trades || 0, sells.length), x.win_rate ?? win(day(x.recent, (t: any) => t.side === 'SAT')), +x.realized || 0), n7: sells.filter((t: any) => +t.ts >= d7).length + ((x.recent || []).length >= 40 && x.recent.every((t: any) => +t.ts >= d7) ? '+' : '')};
  }
  if (sc === 'gl') {
    const G: any = liveG((S as any)?.gspotr), gs: any = (S?.settings as any)?.gspot || {}; if (!G) return null;
    const tr = day(G.trades, (t: any) => t.side === 'SAT'), d0 = new Date().setHours(0, 0, 0, 0);
    return {k: 'gl', n: 'Global', i: 'i-globe', val: Math.max(0, gReal(G)), cur: 'usd', today: tr.filter(t => t[0] >= d0).reduce((a, t) => a + t[1], 0), total: deskNet('global') || 0,
      inPos: (G.positions || []).reduce((a: number, p: any) => a + (+p.val || 0), 0), pos: (G.positions || []).map((p: any) => +p.pnl || 0), tr, ...cntW('global', +G.sells || tr.length, G.win_rate ?? win(tr), +G.realized || 0),
      st: gs.on === false ? 'kapalı' : deskShort('global') || 'çalışıyor', on: gs.on !== false && !deskShort('global')};
  }
  if (sc === 'ft' || sc === 'hs') {
    const F: any = liveF((S as any)?.levr); if (!F || !(F.on || F.funded)) return null;
    const hs = sc === 'hs', f = (s: any) => hs ? isStk(s) : !isStk(s), P = (F.positions || []).filter((p: any) => f(p.sym)), tr = day(F.trades, (t: any) => f(t.sym));
    const CS = ((F.coins || []) as any[]).filter(c => f(String(c.inst || '').split('-')[0])), cn = CS.reduce((a, c) => a + (+c.sells || 0), 0), cw = CS.reduce((a, c) => a + (+c.w || 0), 0); // bütün geçmiş (bot), son 40 değil
    const fs = futSplit(), fp = futPnlSplit(), hsOn = typeof hsPct === 'function' && hsPct() > 0, d0 = new Date().setHours(0, 0, 0, 0);
    if (hs && !hsOn && !P.length && !(typeof hsSet === 'function' && hsSet().on)) return null;
    return {k: sc, n: hs ? 'Hisse' : 'Futures', i: hs ? 'i-trend' : 'i-layers', val: hs ? fs[1] : hsOn ? fs[0] : +F.equity || 0, cur: 'usd', today: tr.filter(t => t[0] >= d0).reduce((a, t) => a + t[1], 0),
      total: hs ? fp[1] : fp[0], inPos: P.reduce((a: number, p: any) => a + (+p.margin || 0) + (+p.pnl || 0), 0), pos: P.map((p: any) => +p.pnl || 0), tr, n7: wk((F.trades || []).filter((t: any) => f(t.sym)), F.trades), ...cntW(hs ? 'hisse' : 'fut', cn, cn ? cw / cn * 100 : null, CS.reduce((a, c) => a + (+c.realized || 0), 0)),
      st: F.dead ? 'durdu' : !F.on ? 'kapalı' : deskShort(hs ? 'hisse' : 'fut') || 'çalışıyor',
      on: !!F.on && !deskShort(hs ? 'hisse' : 'fut')};
  }
  if (sc === 'mm') {
    if (typeof mmR !== 'function' || (typeof mmLocked === 'function' && mmLocked())) return null; const R: any = mmR(), v: any = mmSet(); if (!R) return null;
    const tr = day(R.trades, (t: any) => t.side === 'SAT'), d0 = new Date().setHours(0, 0, 0, 0), P = R.positions || [], PM = byPos((R.trades || []).filter((t: any) => t.side === 'SAT')); // eski kayıtta (npos yok) yedek
    return {k: 'mm', n: 'Simya', i: 'i-bolt', val: +R.value || 0, cur: 'usd', today: tr.filter(t => t[0] >= d0).reduce((a, t) => a + t[1], 0), total: deskNet('simya') || 0,
      inPos: P.reduce((a: number, p: any) => a + (+p.val || +p.value || 0), 0), pos: P.map(mmPl), tr, n7: wk((R.trades || []).filter((t: any) => t.side === 'SAT'), R.trades), ...cntW('simya', R.npos ?? PM.length, R.npos != null ? R.win_rate : winP(PM), ((R.coins || []) as any[]).reduce((a, c) => a + (+c.realized || 0), 0)),
      st: !v.on ? 'kapalı' : !v.wallet ? 'cüzdanı bağla' : !v.real ? 'gerçek masa kapalı' : R.dead ? 'durdu' : R.gate ? 'yeni alım kapalı' : mmState()[2] ? 'ajanlar avda' : mmState()[0].toLocaleLowerCase('tr'),
      on: mmState()[2]};
  }
  return null;
}
/** Son 7 günün kapanan kâr/zararı: ince renkli çubuklar (bugün en sağda) */
function weekBars(tr: [number, number][], cur: string): [string, number] {
  const d0 = new Date().setHours(0, 0, 0, 0), b = Array(7).fill(0);
  for (const [ts, p] of tr) { const i = 6 - Math.floor((d0 - new Date(ts).setHours(0, 0, 0, 0)) / 864e5); if (i >= 0 && i < 7) b[i] += p; }
  const mx = Math.max(1e-9, ...b.map(Math.abs)), sum = b.reduce((a, v) => a + v, 0), dn = ['Pz', 'Pt', 'Sa', 'Ça', 'Pe', 'Cu', 'Ct'];
  return [`<span class="wkb">${b.map((v, i) => { const d = new Date(d0 - (6 - i) * 864e5).getDay();
    return `<span class="wk"><i class="${v > 0.004 ? 'up' : v < -0.004 ? 'dn' : 'z'}" style="height:${Math.max(8, Math.abs(v) / mx * 100).toFixed(0)}%" title="${cur === 'tl' ? tl(v, 0) : U(v, 2)}"></i><small>${dn[d]}</small></span>` }).join('')}</span>`, sum];
}
function deskBento(sc: string): string {
  const d = deskData(sc); if (!d) return '';
  const fm = (v: number, dd?: number) => d.cur === 'tl' ? tl(v, dd ?? 0) : U(v, dd ?? 2), sg = (v: number) => (v > 0.004 ? '▲ ' : v < -0.004 ? '▼ ' : '') + fm(Math.abs(v));
  const sub = d.cur === 'usd' ? usdTL(d.val) : (() => {const r = +((S as any)?.xfer?.usdtry || USDTTRY || 0); return r ? U(d.val / r, 2) : ''})();
  const rk = d.val > 0 ? Math.max(0, Math.min(100, d.inPos / d.val * 100)) : 0, C = 2 * Math.PI * 16, rc = rk < 40 ? 'lo' : rk < 70 ? 'md' : 'hi';
  const up = d.pos.filter(v => v >= 0.005).length, dn = d.pos.filter(v => v <= -0.005).length;
  const [wk, ws] = weekBars(d.tr, d.cur), d7 = new Date().setHours(0, 0, 0, 0) - 6 * 864e5, n7 = d.tr.filter(t => t[0] >= d7).length;
  const mini = (k: string, i: string, n: string, big: string, small: string) => `<div class="dbm dbm-${k}"><span class="dbh"><i>${ic(i)}</i>${n}</span><b>${big}</b><small>${small}</small></div>`;
  return `<div class="db db-${d.k}"><div class="dbt"><span class="dbi">${ic(d.i)}</span><b>${d.n}</b><em class="dbs${d.on ? ' on' : ''}"><i></i>${d.st}</em></div>
    <div class="dbr"><div class="dbv"><strong${fm(d.val).length > 11 ? ' class="lg"' : ''}>${fm(d.val)}</strong><small>${sub}</small></div>
      <div class="ring"><svg viewBox="0 0 40 40"><circle class="bg" cx="20" cy="20" r="16"/><circle class="fg ${rk < 0.5 ? 'z' : rc}" cx="20" cy="20" r="16" stroke-dasharray="${(rk / 100 * C).toFixed(1)} ${C.toFixed(1)}"/></svg><span>%${nf(rk, 0)}<small>pozisyonda</small></span></div></div>
    <div class="dbp"><span class="ov2p ${cls(d.today)}">${sg(d.today)}<small>bugün</small></span><span class="ov2p ${cls(d.total)}">${sg(d.total)}<small>toplam kâr/zarar</small></span></div>
    <div class="dbbar" title="nakit / pozisyonda"><i class="np" style="flex:${rk.toFixed(1)} 1 0"></i><i class="nc" style="flex:${(100 - rk).toFixed(1)} 1 0"></i></div>
    <div class="dbl"><span><i class="np"></i>pozisyonda ${fm(d.inPos)}</span><span><i class="nc"></i>boşta ${fm(Math.max(0, d.val - d.inPos))}</span></div></div>
  <div class="dbg">${mini('a', 'i-target', 'Açık pozisyon', String(d.pos.length), d.pos.length ? [up ? up + ' kârda' : '', dn ? dn + ' zararda' : ''].filter(Boolean).join(' · ') || 'başa baş' : 'şu an yok')}
    ${mini('b', 'i-check', 'Kazanma', d.win == null ? '—' : '%' + nf(d.win, 0), (d.cnt ?? d.tr.length) ? (d.k === 'gl' && cntOld('global') ? 'son ' : '') + (d.cnt ?? d.tr.length) + ' kapanış' : 'henüz kapanış yok')}
    ${mini('c', 'i-clock', 'Son 7 gün', `<span class="${cls(ws)}">${(ws > 0.004 ? '+' : ws < -0.004 ? '−' : '') + fm(Math.abs(ws))}</span>`, (d.n7 ?? n7) + ' kapanış')}
    <div class="dbm dbm-d"><span class="dbh"><i>${ic('i-chart')}</i>Günlük</span>${wk}</div></div>`;
}
function cmdH(x: any, eq: number, today: number, feed: any[], sc = 'all', only?: boolean): string {
  const A = sc === 'all';
  let F: any = A || sc === 'ft' || sc === 'hs' ? liveF((S as any)?.levr) : null; const G: any = A || sc === 'gl' ? liveG((S as any)?.gspotr) : null; if (!(A || sc === 'sp')) x = null;
  const day0 = new Date().setHours(0, 0, 0, 0);
  if (sc === 'hs' && F) F = {...F, trades: (F.trades || []).filter((t: any) => hsIsStock(t.sym)), positions: (F.positions || []).filter((p: any) => hsIsStock(p.sym))};
  // Futures kutusu yalnız kripto kısmı (sekmedeki tutarla aynı); hisseler kendi kutusunda
  const Fc: any = F && sc !== 'hs' ? {...F, trades: (F.trades || []).filter((t: any) => !isStk(t.sym)), positions: (F.positions || []).filter((p: any) => !isStk(p.sym))} : F;
  if (sc === 'ft') F = Fc;
  const hsOn = typeof hsPct === 'function' && hsPct() > 0, fs = futSplit();
  const cDay = (Fc?.trades || []).filter((t: any) => t.ts >= day0).reduce((a: number, t: any) => a + (+t.pnl || 0), 0);
  const pn = (a: any[]) => (a || []).slice(0, 14).map((t: any) => +t.pnl || 0).reverse();
  const fDay = (F?.trades || []).filter((t: any) => t.ts >= day0).reduce((a: number, t: any) => a + (+t.pnl || 0), 0);
  const gDay = (G?.trades || []).filter((t: any) => t.ts >= day0 && t.side === 'SAT').reduce((a: number, t: any) => a + (+t.pnl || 0), 0);
  const allPos = [...(x?.positions || []), ...((F?.positions || []) as any[]), ...((G?.positions || []) as any[])];
  const arrow = (v: number, u: string) => `<em class="dl ${v > 0 ? 'up' : v < 0 ? 'dn' : ''}">${v > 0 ? '↗' : v < 0 ? '↘' : '→'} ${sgn(v)} ${u}</em>`;
  const tile = (k: string, i: string, n: string, big: string, d: string, dots: string) => `<div class="ct ct-${k}"><div class="cth"><span class="cti">${ic(i)}</span><span>${n}</span>${d}</div><b>${big}</b>${dots}</div>`;
  const tiles = [
    x ? tile('sp', 'i-coins', 'Spot', tl(eq, 0), arrow(today, 'TL'), dotsH(pn((x.recent || []).filter((t: any) => t.side === 'SAT')))) : '',
    F && sc === 'hs' ? tile('hs', 'i-trend', 'Hisse', hsOn ? U(fs[1], 2) : sgnU((F.positions || []).reduce((a: number, p: any) => a + (+p.pnl || 0), 0)), arrow(fDay, 'USDT'), dotsH(pn(F.trades))) :
    F ? tile('ft', 'i-layers', 'Futures', U(hsOn ? fs[0] : +F.equity || 0, 2), arrow(cDay, 'USDT'), dotsH(pn(Fc.trades))) : '',
    // Özet'te hisse masası da kendi kutusuyla (hisse pozisyonları Futures parasıyla açılır; kutu yalnız hisse kısmını gösterir)
    A && F && typeof hsSet === 'function' && (hsSet().on || (F.positions || []).some((p: any) => hsIsStock(p.sym))) ? (() => {
      const hp = (F.positions || []).filter((p: any) => hsIsStock(p.sym)), ht = (F.trades || []).filter((t: any) => hsIsStock(t.sym));
      const hd = ht.filter((t: any) => t.ts >= day0).reduce((a: number, t: any) => a + (+t.pnl || 0), 0);
      return tile('hs', 'i-trend', 'Hisse', hsOn ? U(fs[1], 2) : sgnU(hp.reduce((a: number, p: any) => a + (+p.pnl || 0), 0)), arrow(hd, 'USDT'), dotsH(pn(ht)));
    })() : '',
    G ? tile('gl', 'i-globe', 'Global', U(Math.max(0, gReal(G)), 2), arrow(gDay, 'USDT'), dotsH(pn((G.trades || []).filter((t: any) => t.side === 'SAT')))) : '',
    // Özet'te Simya masası kendi kutusuyla (Simya cüzdanı; gerçek masa açıkken ya da elde token varken)
    A && typeof mmSet === 'function' && (mmSet().real || ((mmR()?.positions) || []).length) ? mmCmd(true, true).split('<div class="ct ct-ps"')[0] : '',
    tile('ps', 'i-target', 'Açık pozisyon', String(allPos.length) + kzd(allPos.map((p: any) => +p.pnl || 0)), '', dotsH(allPos.map((p: any) => +p.pnl || 0))),
  ].filter(Boolean).join('');
  const bento = A ? '' : deskBento(sc);
  if (only) return bento || tiles; // canlı çizim: yalnız kutucuklar (masa ekranlarında Bento kartı)
  // dikkat isteyenler: nöbetten sakin olmayanlar, riske göre sıralı ('Al-kaç' = bu nöbetçi şu an kullanılmıyor: bilgi, uyarı değil)
  const RANK: Record<string, number> = { 'devrede': 0, 'yasak var': 1, 'eşitleme bekler': 2, 'kapı kapalı': 3, 'para yok': 3.4, 'para yetersiz': 3.5, 'uyarı var': 4, 'al demez': 5, 'yarım lot': 6, 'kademede': 7 };
  const att = [...deskStop(sc), ...nobetRows(x, sc)].filter(r => r[3] !== 'sakin' && r[3] !== 'Al-kaç').sort((a, b) => (RANK[a[3]] ?? 9) - (RANK[b[3]] ?? 9));
  const tone = (v: string) => v === 'devrede' || v === 'yasak var' ? 'bad' : v === 'kademede' ? 'ok' : 'wn';
  const attH = `<div class="card catt"${att.some(r => r[3] === 'devrede') ? ' data-al="1"' : ''}><div class="cah"><b>${att.length ? `${att.length} konu dikkat istiyor` : 'Her şey sakin'}</b><span>riske göre sıralı</span></div>
    ${att.length ? att.map(([, , n, v, d], j) => `<div class="car"><em class="crk ${tone(v)}">${j + 1}</em><div><b>${n} · ${v}</b><small>${d}</small></div></div>`).join('')
      : `<div class="car"><em class="crk ok">${ic('i-check')}</em><div><b>Fren, kilit ve haber temiz</b><small>Bot kendi kuralıyla çalışıyor; sana iş düşmüyor</small></div></div>`}</div>`;
  // bugünün saat şeridi
  const hrs = Array.from({ length: 24 }, () => ({ al: 0, kar: 0, zar: 0 }));
  for (const f of feed) if (f[0] >= day0) { const h = new Date(f[0]).getHours(), k = f[1] === 'al' ? 'al' : f[1] === 'sat' ? 'kar' : f[1] === 'zar' ? 'zar' : ''; if (k) (hrs[h] as any)[k]++; }
  const nowP = (Date.now() - day0) / 864e5 * 100, cnt = hrs.reduce((a, h) => a + h.al + h.kar + h.zar, 0);
  const dayH = `<div class="card cday"><div class="cah"><b>Bugün saat saat</b><span>${cnt} işlem</span></div><div class="cds">
    ${hrs.map((h, i) => `<span class="ch${i > new Date().getHours() ? ' fut' : ''}">${[...Array(h.kar).fill('kar'), ...Array(h.zar).fill('zar'), ...Array(h.al).fill('al')].slice(0, 4).map(k => `<i class="${k}"></i>`).join('')}</span>`).join('')}
    <em class="cnow${nowP > 70 ? ' r' : ''}" style="left:${Math.min(99.5, nowP).toFixed(1)}%"><b>Şimdi</b></em></div>
    <div class="cdl"><span style="grid-column:1/4">00</span><span style="grid-column:6/9">06</span><span style="grid-column:12/15">12</span><span style="grid-column:18/21">18</span><span style="grid-column:22/25">24</span></div>
    <div class="cdk"><span><i class="al"></i>alım</span><span><i class="kar"></i>kârla satış</span><span><i class="zar"></i>zararla satış</span></div></div>`;
  return bento ? `<div class="ctg dbx">${bento}</div>${attH}${dayH}` : A ? `${attH}${dayH}` : `${attH}<div class="ctg">${tiles}</div>${dayH}`;
}

/** Komuta özeti: Özet'te bütün masalar, her masa sekmesinde yalnız o masa (1.132) */
function cmdScoped(sc: string, only?: boolean): string {
  if (sc === 'mm') return typeof mmCmd === 'function' ? mmCmd(only) : ''; // Simya (src/meme.ts): kendi nöbetçileri ve kutuları
  const x0: any = S?.strategies?.live, x = x0 && !x0.locked ? x0 : null;
  if (sc === 'sp' && !x) return '';
  const eq = x ? liveEquity(x) : 0, today = x ? x.today_pnl + spotMove(x) : 0, dk = ({ sp: 'Spot', gl: 'Global', ft: 'Futures', hs: 'Hisse' } as any)[sc];
  if (only) return cmdH(x || {}, eq, today, [], sc, true);
  const feed = tradeEvents().filter(e => !dk || e.dk === dk).map(e => [e.ts, e.k === 'al' ? 'al' : e.k === 'kar' ? 'sat' : 'zar', '', '']);
  return cmdH(x || {}, eq, today, feed, sc) + (sc === 'sp' ? '' : `<button type="button" class="btn masaGo" style="width:100%;margin:8px 0">${ic('i-grid')}Ajan masası: tüm masalar, bot ne yapıyor</button>`);
}
function homeCmd(){
  const a=document.getElementById('cmdAll');if(a)setH(a,cmdScoped('all'));
  const el=document.getElementById('cmdHome');if(el)setH(el,cmdScoped('sp'));
}

/* ---------- 1.132: Bot notları — her türün kendi rengi ve simgesi, Türkçe borsa hatası, aynı hatanın tekrarı tek satır ---------- */
const NK: Record<string, [string, string]> = { al: ['AL', 'i-buy'], sat: ['SAT', 'i-sell'], zar: ['SAT', 'i-sell'], err: ['HATA', 'i-stop'], blk: ['ENGEL', 'i-lock'], warn: ['UYARI', 'i-bell'], sync: ['EŞLEŞME', 'i-check'], xfer: ['AKTARIM', 'i-wallet'], not: ['BİLGİ', 'i-info'] };
function noteKind(k: string, t: string): string {
  if (k === 'buy') return 'al';
  if (k === 'exit') return /\+/.test(t) ? 'sat' : 'zar';
  if (/^HATA|failed|error|alınamıyor/i.test(t)) return 'err';
  if (/eşleştir/i.test(t)) return 'sync';
  if (/fon hesab|işlem hesabına|aktar|transfer/i.test(t)) return 'xfer';
  if (k === 'risk' || /^(ENGEL|DUR)/.test(t)) return 'blk';
  if (/uyarı|dikkat/i.test(t)) return 'warn';
  return 'not';
}
function noteTag(k: string, tag?: string): string {
  const n = NK[k] || NK.not;
  return `<em class="ft ${NK[k] ? k : 'not'}">${ic(n[1])}<span>${tag || n[0]}</span></em>`;
}
/** OKX'in İngilizce hata metnini kısa Türkçeye çevirir: "alım STRN: 1: All operations failed …minimum order amount" → "STRN alımı: en küçük emir tutarının altında" */
function trErr(t: string): string {
  const s = String(t).replace(/All operations failed\.?\s*/i, '');
  const c = s.indexOf(': ');
  let head = c > 0 ? s.slice(0, c) : '', body = (c > 0 ? s.slice(c + 2) : s).replace(/^\d{1,6}:\s*/, '');
  const M: [RegExp, string][] = [
    [/minimum (order )?(amount|size)|less than the minimum|minSz/i, 'en küçük emir tutarının altında; bakiye yetince yeniden dener'],
    [/insufficient|not enough|balance is not/i, 'bakiye yetersiz'],
    [/too many requests|rate limit/i, 'borsa istek sınırı; kısa süre sonra yeniden dener'],
    [/timed? ?out|timeout/i, 'borsa zamanında yanıt vermedi'],
    [/suspend|not available for trading|does ?n.t exist|does not exist/i, 'coin şu an işleme kapalı'],
    [/price.*(limit|deviat|range)|(limit|deviat).*price/i, 'fiyat borsanın izin verdiği aralığın dışında'],
    [/lot size|multiple of|precision|order quantity/i, 'miktar borsanın adım kuralına uymuyor'],
    [/leverage/i, 'kaldıraç kuralına uymuyor'],
    [/position.*(not exist|doesn)/i, 'borsada böyle bir pozisyon yok'],
  ];
  for (const [re, tr] of M) if (re.test(body)) { body = tr; break; }
  head = head.replace(/^alım (\S+)$/i, '$1 alımı').replace(/^satış (\S+)$/i, '$1 satışı');
  return head ? `${head}: ${body}` : body;
}
/** Günlüğü notlara çevirir; art arda gelen aynı not tek satırda "N kez · ilk–son" olarak toplanır */
/** Canlı akış ayrıntısı: " · " ile ayrılmış parçalar küçük renkli çiplere (stop kırmızı, hedef yeşil, teminat/tutar mor, sebep gri) */
function fChips(html: string): string {
  // uzun kısmi satış notu iki kısa kutucuğa bölünür: "%25'i satıldı, kalanı …" → "%25 satıldı" · "kalanı …"
  const ps = String(html).replace(/%(\d+)(?:'|&#39;|&#x27;|&apos;)i satıldı, kalanı /g, '%$1 satıldı · kalanı ').split(' · ').map(x => x.trim()).filter(Boolean);
  if (!ps.length) return '';
  return `<span class="fcs">${ps.map(x => {
    const t = x.replace(/<[^>]+>/g, '');
    const c = /^(stop|zarar durdur|borsada zarar|zarar kes|likidite çekildi|iz süren stop|başa baş)/i.test(t) ? 'fc-dn' : /^kâr al/i.test(t) ? 'fc-up' : /satıldı$/.test(t) ? 'fc-ac' : /^(hedef|kâr al)/i.test(t) ? 'fc-up' : /^(teminat|tutar|\d[\d.,]* sözleşme)/i.test(t) ? 'fc-ac'
      : /^sebep:/i.test(t) ? 'fc-sb' : /tuttu$|^\d+ (sa|dk|gün)$/.test(t) ? 'fc-tm' : /^(%|[+−-]%)/.test(t) ? 'fc-pc' : '';
    const y = x.replace(/^sebep: /i, ''), w = y.replace(/<[^>]+>/g, '').length > 14 ? ' fc-w' : ''; // uzun yazı tam satır kaplar
    return `<span class="fc ${c}${w}">${y}</span>`}).join('')}</span>`;
}
/** Futures AÇ ayrıntısı kısalır: "borsada zarar durdur 0,80 / kâr al 0,63" → "stop 0,80" · "hedef 0,63" */
const opnShort = (t: string) => String(t).replace(/borsada zarar durdur ([^\s/·]+)\s*\/\s*kâr al ([^\s·]+)/, 'stop $1 · hedef $2').replace(/borsada zarar durdur/, 'stop');
/** Gün ayıracı: kayıtlar farklı günlere yayılıyorsa gün değişiminde başlık (Bugün · Dün · 12.12) */
function fDay(ts: number): string { const d0 = new Date().setHours(0, 0, 0, 0), d = new Date(ts); d.setHours(0, 0, 0, 0);
  const t = +d; return t >= d0 ? 'Bugün' : t >= d0 - 86400000 ? 'Dün' : `${String(d.getDate()).padStart(2, '0')}.${String(d.getMonth() + 1).padStart(2, '0')}`; }
/** Botun noktalı sayıları Türkçe yazılır ('35.48 USDT' → '35,48 USDT', '%5.6' → '%5,6'); tarih ve saate dokunmaz */
const trNum = (t: string): string => String(t).replace(/\b\d{1,3}(?:,\d{3})+(?!\.\d)(?=[\s\u00a0]?(?:USDT|USDC|TL)\b)/g, m => m.replace(/,/g, '.')).replace(/\b\d{1,3}(?:,\d{3})+\.\d+(?=[\s\u00a0]?(?:USDT|USDC|TL)\b)/g, m => m.replace(/,/g, '\u0001').replace('.', ',').replace(/\u0001/g, '.'))
  .replace(/(zarar durdur|kâr al|hedef|ortalama|@) (\d+(?:\.\d+)?)(?!\d|[,.]\d|[%×x]|[\s\u00a0]?(?:TL|USDT|ATR|saat|coin))/g, (_, a, v) => a + ' ' + (+v >= 1000 ? nf(+v, v.includes('.') ? 1 : 0) : v.replace('.', ',')))
  .replace(/\b(\d+)\.(\d+)(?=[\s\u00a0]?(?:USDT|USDC|USD|SOL|TL|ATR)\b)/g, '$1,$2').replace(/%([+\-−]?)(\d+)\.(\d+)/g, '%$1$2,$3');
/** Akış satırları: aynı tür ve aynı metin art arda gelirse tek satırda toplanır ("3 kez · 08:10–08:40"), gün değişince ayıraç */
function feedRows(rows0: [number, string, string, string][], n = 30): string {
  const rows = rows0.map(r => [r[0], r[1], r[2], trNum(r[3])] as [number, string, string, string]);
  const g: any[] = [];
  // aynı sebepli engel farklı coinlerde art arda geldiyse de tek satır: "HIGHER, BEIGHTS: boş SOL yetersiz · 2 kez"
  const nm = (t: string) => /^<span class="fh"><b>([^<]{1,24})<\/b>:([\s\S]*)$/.exec(t);
  for (const [ts, k, tag, txt] of rows) { const l = g[g.length - 1];
    if (l && l.k === k && fDay(l.t0) === fDay(ts)) {
      if (l.txt === txt) { l.n++; l.t0 = ts; continue; }
      const a = k === 'blk' ? nm(l.txt0) : null, b = a ? nm(txt) : null;
      if (a && b && a[2] === b[2]) { if (!l.names.includes(b[1])) l.names.push(b[1]); l.n++; l.t0 = ts; l.txt = `<span class="fh"><b>${l.names.slice(0, 3).join(', ')}${l.names.length > 3 ? ` +${l.names.length - 3}` : ''}</b>:${a[2]}`; continue; }
    }
    if (g.length >= n) break; const m0 = nm(txt); g.push({ ts, t0: ts, k, tag, txt, txt0: txt, names: m0 ? [m0[1]] : [], n: 1 }); }
  const multi = g.length > 0 && (fDay(g[0].ts) !== 'Bugün' || fDay(g[0].ts) !== fDay(g[g.length - 1].ts)); // hepsi dünkü ise de gün yazılır
  let prev = '';
  return g.map(r => { const d = fDay(r.ts), sep = multi && d !== prev ? `<div class="fday"><span>${d}</span></div>` : ''; prev = d;
    return `${sep}<div class="fr"><time>${masaClock(r.ts)}</time>${noteTag(r.k, r.tag)}<div>${r.txt}${r.n > 1 ? `<small class="rep">${r.n} kez · ${masaClock(r.t0)}–${masaClock(r.ts)}</small>` : ''}</div></div>` }).join('');
}
function noteFeed(log: any[], strip: RegExp, id = ''): string {
  const rows: [number, string, string, string][] = [];
  for (const [ts, k, t] of log) {
    const kind = noteKind(k, String(t));
    let txt = String(t).replace(strip, '');
    if (kind === 'err' || kind === 'blk') txt = trErr(txt);
    rows.push([ts, kind, '', feedTxt(txt)]);
  }
  return rows.length ? nBar(id, rows.length) + feedRows(rows, nOf(id) || 99) : '';
}

/* 1.132: VPN açılıp kapanınca ya da ağ değişince uygulama kendini toparlar: veri, fiyat ve sürüm yeniden okunur */
let netT = 0;
function netBack() { if (document.hidden || Date.now() - netT < 3000) return; netT = Date.now();
  try { if (S) load(true); } catch (e) {} try { pollMarket(); } catch (e) {} try { checkVersion(); } catch (e) {} }
window.addEventListener('online', () => setTimeout(netBack, 600));
try { (navigator as any).connection?.addEventListener?.('change', () => setTimeout(netBack, 900)); } catch (e) {}

/* 1.133: Görünüm › Cihaz: Otomatik / Telefon / Tablet / Bilgisayar (cihazda saklanır).
   Dokunmatik küçük ekranda tablet/bilgisayar seçilirse sayfa o genişlikte çizilir; büyük ekranda telefon/tablet seçilirse içerik o genişliğe daralır. */
function devMode(): string { try { return localStorage.getItem('masal-cihaz') || 'auto'; } catch (e) { return 'auto'; } }
function applyDev() {
  const m = devMode(), W = ({ tablet: 820, desktop: 1280 } as any)[m] || 0, vp = document.querySelector<HTMLMetaElement>('meta[name=viewport]');
  document.documentElement.dataset.dev = m;
  const small = matchMedia('(pointer:coarse)').matches && Math.min(screen.width, screen.height) < (W || 1e9);
  if (vp) vp.content = W && small ? `width=${W}, viewport-fit=cover` : 'width=device-width, initial-scale=1, viewport-fit=cover';
  setTimeout(fitGuard, 300);
}
function setDev(m: string) { try { localStorage.setItem('masal-cihaz', m); } catch (e) {} applyDev(); }
/** Taşma bekçisi: ekrandan geniş çıkan bir kutu sayfayı yana kaydırıp küçültmesin; o kutu ekrana sığdırılır, içi kendi içinde kayar */
let fitT = 0;
function fitGuard() {
  clearTimeout(fitT); fitT = window.setTimeout(() => {
    const W = document.documentElement.clientWidth;
    document.querySelectorAll<HTMLElement>('main:not([hidden]) *').forEach(el => {
      if (el.offsetWidth > W + 1 && !el.closest('svg')) { el.style.maxWidth = '100%'; el.style.overflowX = 'auto'; }
    });
  }, 120);
}
window.addEventListener('resize', fitGuard);
try { applyDev(); } catch (e) {}

/* ---------- 1.193.0: Ortak aç / kapa sistemi (bütün ekranlar) ----------
 * Her bölüm başlığı (h2) dokunulunca altındaki bölümü açar / kapatır; ajan, masa ve kural kartları tek tek açılır; uzun bilgi
 * listeleri ilk dört satırı, uzun notlar iki satırı gösterir. Durum cihazda saklanır (masal_ac). Ekranlar sık sık yeniden
 * çizildiği için sınıflar çizimin hemen ardından (boyanmadan önce) gözcüyle yeniden konur; çizim koduna dokunulmaz. */
const AC_ROOT='#homev,#mainv,#gspotv,#futv,#viopv,#memev,#kasav,#masav,#kuralv';
/** İlk açılışta kapalı gelen uzun bölümler (açık pozisyonlar ve masa özetleri hep açık gelir) */
const AC_SHUT=['İşlemler','Son işlemler','Canlı akış','Ajanlar','Coin bazında kâr/zarar','Bakiye seyri','Bot notları','Piyasa','İzlenen coinler','Alım adayları','Emir günlüğü','Sonuçlar','Ayrıntılar'];
const acMap=(): Record<string,number>=>{try{return JSON.parse(localStore('masal_ac')||'{}')||{}}catch(e){return {}}};
let AC=acMap();
/** Uyarı işareti: içinde bunlardan biri olan bölüm kapanmaz, kapalıysa kendiliğinden açılır */
const AC_AL='[data-al],.mjob';
const AC_TXT=new Set<string>();
const acTitle=(h: Element): string=>[...h.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim().replace(/ · .*/,'');
const acShutT=(t: string): boolean=>AC_SHUT.includes(t)||LANG!=='tr'&&AC_SHUT.some(x=>tx(x)===t);
const acCls=(e: Element,c: string,on: boolean)=>{if(e.classList.contains(c)!==on)e.classList.toggle(c,on)};
const acChev=(p: Element)=>{if(!p.querySelector(':scope>.hac')){const i=document.createElement('i');i.className='hac';i.innerHTML=ic('i-chev');p.appendChild(i)}};
const acAttr=(e: Element,k: string,v: string)=>{if(e.getAttribute(k)!==v)e.setAttribute(k,v)};
function acKur(){
  document.querySelectorAll<HTMLElement>(AC_ROOT).forEach(root=>{if(root.hidden)return;
    root.querySelectorAll<HTMLElement>('h2').forEach(h=>{
      const M: Element[]=[];for(let n=h.nextElementSibling;n&&n.tagName!=='H2'&&!n.classList.contains('fv3');n=n.nextElementSibling)M.push(n);
      const t=acTitle(h);if(!t||!M.length)return;
      const k=root.id+':'+t,al=M.some(m=>m.matches(AC_AL)||!!m.querySelector(AC_AL)),open=al||(k in AC?!!AC[k]:!acShutT(t));
      acAttr(h,'data-kal',al?'1':'');
      acAttr(h,'data-ac',k);acAttr(h,'role','button');acAttr(h,'tabindex','0');acAttr(h,'aria-expanded',String(open));
      acChev(h);acCls(h,'ach',true);acCls(h,'ack',!open);M.forEach(m=>acCls(m,'acg',!open))});
  });
  document.querySelectorAll<HTMLElement>('#memev .agent,#masav .agent,#kuralForm .kmc,#kuralBody .kmc').forEach(c=>{
    const b=c.querySelector('.ah2 b,.kmt b')?.textContent||'',k='k:'+b;
    // bekleyen öneri ya da süren test varken kural kartı kapanmaz (karar gözden kaçmasın)
    const must=!!c.querySelector('.kmp,.kmq'),open=must||!!AC[k];
    acAttr(c,'data-ac',k);acCls(c,'acc1',true);acCls(c,'ack',!open);const hd=c.classList.contains('kmc')?c.querySelector('.kmh'):c;if(hd)acChev(hd)});
  document.querySelectorAll<HTMLElement>('#memev .xinfo,#viopv .xinfo').forEach(x=>{
    const n=[...x.children].filter(e=>!e.classList.contains('xmo')).length,k='x:'+(x.closest('main')?.id||''),open=!!AC[k]||!!x.querySelector('.mmulk');
    let b=x.querySelector<HTMLElement>(':scope>.xmo');if(n<=5){b?.remove();acCls(x,'xkis',false);return}
    if(!b){b=document.createElement('button');(b as HTMLButtonElement).type='button';b.className='xmo';x.appendChild(b)}
    b.dataset.ac=k;acCls(x,'xkis',!open);const h=`${open?'Daha az göster':`${n-4} satır daha`}${ic('i-chev')}`;if((b as any)._h!==h){b.innerHTML=h;(b as any)._h=h}});
  // üst kartlar (dikkat isteyenler, bugün saat saat): fren devredeyken dikkat kartı kapanmaz
  document.querySelectorAll<HTMLElement>('.catt,.cday').forEach(c=>{const k='k:'+(c.classList.contains('catt')?'dikkat':'gün'),al=c.matches(AC_AL),open=al||!(k in AC)||!!AC[k],hd=c.querySelector<HTMLElement>('.cah');if(!hd)return;
    acAttr(c,'data-ac',k);acAttr(c,'data-kal',al?'1':'');acCls(c,'acc1',true);acCls(c,'ack',!open);acChev(hd)});
  // iki satırdan uzun not: sağında ok çıkar (satır başına bir kez ölçülür)
  // önce hepsi okunur, sonra yazılır: satır satır oku-yaz yapılırsa tarayıcı sayfayı her satırda yeniden ölçer
  const fhs=[...document.querySelectorAll<HTMLElement>('main:not([hidden]) .mfeed .fr .fh')],fhn=fhs.filter(f=>(f.closest('.fr') as any)._u==null);
  fhn.forEach(f=>acCls(f,'fop',false));
  fhn.map(f=>[f,f.clientHeight,f.scrollHeight] as [HTMLElement,number,number]).forEach(([f,c,h])=>{if(c)(f.closest('.fr') as any)._u=h>c+2});
  fhs.forEach(f=>{const op=AC_TXT.has((f.textContent||'').slice(0,60)),r=f.closest('.fr') as any;
    acCls(f,'fop',op);if(r._u){acCls(r,'fuz',true);acCls(r,'ack',!op);acChev(r)}});
}
function acSet(k: string,open: boolean){AC=acMap();AC[k]=open?1:0;localStore('masal_ac',JSON.stringify(AC));acKur()}
document.addEventListener('click',e=>{const t=e.target as HTMLElement;
  const f=t.closest?.('.mfeed .fr') as HTMLElement;
  if(f&&f.classList.contains('fuz')&&!t.closest('button,a')){const h=f.querySelector('.fh');if(h){const k=(h.textContent||'').slice(0,60);if(AC_TXT.has(k))AC_TXT.delete(k);else AC_TXT.add(k);acKur()}return}
  const x=t.closest?.('.xmo') as HTMLElement;if(x){acSet(x.dataset.ac!,x.parentElement!.classList.contains('xkis'));return}
  if(t.closest?.('button,a,input,.live'))return;
  const h=t.closest?.('h2[data-ac]') as HTMLElement;if(h){const o=h.classList.contains('ack');if(!o&&h.dataset.kal){toast('Uyarı varken bu bölüm kapanmaz');return}acSet(h.dataset.ac!,o);
    if(o)for(let n=h.nextElementSibling;n&&n.tagName!=='H2';n=n.nextElementSibling){const m=n;m.classList.add('acin');setTimeout(()=>m.classList.remove('acin'),260)}return}
  const c=t.closest?.('.acc1[data-ac]') as HTMLElement;if(c&&(c.classList.contains('ack')||t.closest('.ah2,.kmh,.hac,.ast,.cah'))){if(c.dataset.kal&&!c.classList.contains('ack')){toast('Uyarı varken bu bölüm kapanmaz');return}acSet(c.dataset.ac!,c.classList.contains('ack'))}});
document.addEventListener('keydown',e=>{const h=(e.target as HTMLElement);if((e.key==='Enter'||e.key===' ')&&h.matches?.('h2[data-ac]')){e.preventDefault();h.click()}});
keepUp(acKur,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});
