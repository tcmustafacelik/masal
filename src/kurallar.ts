/* ---------- Kural geçmişi ve yedekler (Ayarlar › Genel) ----------
 * Ayrı dosya (docs/kurallar.js): app.js'teki ortak yardımcıları yalnız çalışırken kullanır (üst düzeyde app.js işlevi çağrılmaz).
 * Geçmiş: masaların kuralında yapılan her değişiklik ve Simya bekçisinin kararları (docs/data/kurallar.json, bot/kurallar.py).
 * Yedek: uygulamadaki ayarların kullanıcının şifresiyle şifrelenmiş kopyası; al, geri dön, indir, dosyadan yükle. Geri dönüş taslağa
 * yüklenir, Kaydet'e basınca geçerli olur. İstekler: {kural_req: [{id, ts, act: backup | del, ...}]} */
/** Masa → [ad, renk sınıfı, simge] */
const KM_HD: Record<string, [string, string, string]> = {spot: ['Spot', 'b', 'i-coins'], global: ['Global', 't', 'i-globe'], atilim: ['Atılım', 'e', 'i-flag'],
  ahis: ['Hisse', 'p', 'i-trend'], simya: ['Simya', 'a', 'i-bolt'], smy: ['Simya bekçisi', 'a', 'i-shield'], ortak: ['Bütün masalar', 'm', 'i-shield']};
const KM_ACT: Record<string, [string, string]> = {change: ['kural değişti', 'b'], cut: ['bekçi payı küçülttü', 'a'], back: ['bekçi payı geri aldı', 'g']};
/** Yedekten ayar geri yüklenirken DOKUNULMAYAN alanlar: tek seferlik istekler ve zaman damgalı tetikler (eski bir değer
 *  yeniden satış / sıfırlama / aktarım başlatmasın), görünüm, bildirim kanalı, cüzdan, bölüştürme sayaçları. */
const KM_KEEP = ['sell', 'convert', 'liquidate', 'clear', 'clear_all', 'buy', 'desk_cmd', 'kural_req', 'xfer_req', 'xfer_cancel', 'dust', 
  'live_reset', 'stop_all', 'deneme', 'denemeh', 'lang', 'theme', 'accent'];
const KM_KEEP_SUB: Record<string, string[]> = {lev: ['add_fold'], gspot: ['add_fold', 'reset'], meme: ['real_reset', 'wallet', 'safe_fix'],
  notify: ['cleared', 'xj_clr', 'xl_clr', 'topic', 'token']};
let KM_TAB = 'gec', KM_ON = false, KM_V = -1, KM_AT = 0, KM_BUSY = false, KM_HIST: any[] = [], KM_BAK: any[] | null = null, KM_LOCK = false;
let KM_RT: any = 0, KM_HF = '', KM_NAME = '', KM_UP: any = null, KM_DRAFT: any = null;

const kmK = (): any => {const k = (S as any)?.krl; return k && typeof k === 'object' ? k : {}};
const kmSt = (): any => ((typeof orig !== 'undefined' && orig) || S?.settings || {}) as any;
const kmP2 = (n: number) => String(n).padStart(2, '0');
/** Tarih + saat: 15.12.2026 14:05 (t: saniye) */
const kmDT = (t: number): string => {if (!(+t > 0)) return '—'; const d = new Date(+t * 1000); return `${kmP2(d.getDate())}.${kmP2(d.getMonth() + 1)}.${d.getFullYear()} ${kmP2(d.getHours())}:${kmP2(d.getMinutes())}`};
const kmG = (v: any): string => nf(+v, Math.round(+v * 10) % 10 ? 1 : 0);
/** Bir kuralın okunur hâli (ekran birimiyle; bot: alkac.view) */
function kmRule(who: string, o: any): string {
  if (!o || typeof o !== 'object') return '—';
  if (who === 'smy') return o.size == null ? '—' : `<span>giriş payı %${kmG(o.size)}</span>`;
  const N: Record<string, (v: number) => string> = {look: v => `${hrs(v)} saatlik kırılım`, tp: v => `kâr %${nf(v, 1)}`, sl: v => `zarar %${nf(v, 1)}`, hold: v => `en çok ${hrs(v)} saat`,
    coins: v => `${nf(v, 0)} coin`, part: v => `kârda %${nf(v, 0)} satılır`, rest: v => `kalan ${hrs(v)} saat`,
    dk: v => `${nf(v, 0)} dakikada bir karar`, ek: v => `botun açtığı ek ${nf(v, 0)}`};
  return Object.keys(N).filter(k => o[k] != null).map(k => `<span>${N[k](+o[k])}</span>`).join(' · ') || '—';
}
function showKural(on: boolean) {
  KM_ON = on; overlayView(on); mainShow(on); document.getElementById('kuralv').hidden = !on;
  document.querySelector('header').hidden = on; scrollTo(0, 0);
  if (on) {kmDraw(); kmLoad(true)} else pollMarket();
}
/** Geçmiş ve yedekler (kurallar.json): ekran açıkken ve botun kayıt sürümü değişince indirilir */
async function kmLoad(force?: boolean) {
  const v = +kmK().v || 0;
  if (KM_BUSY || (!force && v === KM_V)) return;
  if (!force && Date.now() - KM_AT < 2000) {clearTimeout(KM_RT); KM_RT = setTimeout(() => {if (KM_ON) kmLoad()}, 2100 - (Date.now() - KM_AT)); return} // sık yenilemede tek istek; gecikmeli yeniden dene
  KM_BUSY = true; KM_AT = Date.now();
  try {
    const d: any = await getData('kurallar.json');
    KM_HIST = Array.isArray(d?.hist) ? d.hist.filter((h: any) => h && KM_HD[h.d]) : [];
    const b = d?.bak; KM_LOCK = false;
    if (b && b.enc === 1) {if (pw) {try {KM_BAK = (await unseal(b, pw))?.list || []} catch (e) {KM_BAK = null; KM_LOCK = true}} else {KM_BAK = null; KM_LOCK = true}}
    else KM_BAK = Array.isArray(b?.list) ? b.list : [];
    if (KM_BAK) KM_BAK = KM_BAK.filter((x: any) => x && typeof x === 'object' && typeof x.id === 'string' && x.set);
    KM_V = (+d?.v || 0) >= v ? v : -1; // dosya özetten eskiyse (gönderim gecikmesi) birkaç saniye sonra yeniden denenir
  } catch (e) {/* dosya henüz yok: boş liste */ if (KM_BAK == null && !KM_LOCK) KM_BAK = []}
  finally {KM_BUSY = false}
  if (KM_ON) {kmDraw(); if ((+kmK().v || 0) !== KM_V) {clearTimeout(KM_RT); KM_RT = setTimeout(() => {if (KM_ON) kmLoad()}, 2500)}}
}
/** Her veri yenilemesinde (app.ts render): açık ekranın çizimi */
function kmTick() {if (!KM_ON) return; kmDraw(); if ((+kmK().v || 0) !== KM_V) kmLoad()}
async function kmSend(r: any, why: string, okMsg: string): Promise<boolean> {
  if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return false}
  if (!pw) {toast('Önce gerçek hesabın kilidini aç'); return false}
  const req = {id: 'k' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), ts: Date.now(), ...r};
  const ok = await cloudPatch(o => {(o as any).kural_req = [...((o as any).kural_req || []).filter((x: any) => x && x.id !== req.id && Date.now() - (x.ts || 0) < 1800000), req]}, why);
  toast(ok ? okMsg : 'İstek gönderilemedi, tekrar dene', ok ? '' : patchWhy());
  return ok;
}

/* ---------- çizim ---------- */
const KM_TABS: [string, string, string][] = [['gec', 'i-clock', 'Geçmiş'], ['yed', 'i-vault', 'Yedekler']];
function kmDraw() {
  const box = document.getElementById('kuralBody'); if (!box) return;
  setH(document.getElementById('kuralTabs'), `<div class="stabs" style="--n:2">${KM_TABS.map(([k, i, n]) => `<button type="button" class="stb ${KM_TAB === k ? 'on' : ''}" data-ktab="${k}"><span class="ic">${ic(i)}</span><span class="nm">${n}</span></button>`).join('')}</div>`);
  const form = document.getElementById('kuralForm');
  form.hidden = KM_TAB !== 'yed';
  if (KM_TAB === 'yed' && setH(form, kmFormH())) {const i = document.getElementById('kmName') as HTMLInputElement; if (i) {i.value = KM_NAME; i.oninput = () => {KM_NAME = i.value}}
    const f = document.getElementById('kmFile') as HTMLInputElement; if (f) f.onchange = () => kmFile(f)}
  setH(box, KM_TAB === 'gec' ? kmHistH() : kmBakH());
}
function kmHistH(): string {
  const all = KM_HIST.slice().reverse(), own = (d: string) => d === 'smy' ? 'simya' : d, rows = all.filter(x => !KM_HF || own(x.d) === KM_HF);
  let h = `<div class="kmhf kmhf6" id="kmHf">${[['', 'Tümü', 'm', 'i-clock'], ...AK_DESKS.map(k => [k, ...KM_HD[k]])].map(([k, n, c, i]) => `<button type="button" class="k-${c} ${KM_HF === k ? 'on' : ''}" data-hf="${k}"><span>${ic(i)}</span><b>${n}</b></button>`).join('')}</div>`;
  if (!rows.length) return h + `<div class="card"><div class="empty">${ic('i-clock')}<div>${all.length ? 'Bu masada kural değişikliği yok' : 'Henüz kural değişikliği yok'}</div></div></div>`;
  h += nBar('krh', rows.length);
  let day = '';
  for (const x of nCut('krh', rows)) {
    const d = new Date(+x.t * 1000), dk = d.toDateString(), [txt, col] = KM_ACT[x.a] || [String(x.a || ''), 'm'], [nm, dc, di] = KM_HD[x.d];
    if (dk !== day) {day = dk; h += `<div class="dayh"><span>${d.toLocaleDateString(LANG === 'en' ? 'en-GB' : 'tr-TR', {day: 'numeric', month: 'long', year: 'numeric', weekday: 'long'})}</span></div>`}
    h += `<div class="card kme k-${dc}"><div class="kmeh"><span class="kmi">${ic(di)}</span><div class="kmet"><b>${nm}</b><span class="kmes"><em class="kmsc ka-${col}">${escH(txt)}</em><em class="kby ${x.by === 'elle' ? 'man' : ''}">${x.by === 'elle' ? 'elle' : 'otomatik'}</em></span></div>
        <time>${kmP2(d.getHours())}:${kmP2(d.getMinutes())}</time></div>
      ${x.old && x.new ? `<div class="kmch"><div class="kmcr"><small>Eski</small><div><span class="kmrl">${kmRule(x.d, x.old)}</span></div></div><div class="kmcr nw"><small>Yeni</small><div><span class="kmrl">${kmRule(x.d, x.new)}</span></div></div></div>` : ''}
      ${x.why ? `<details class="kmwy"><summary><span>Ayrıntı</span><i></i></summary><p>${escH(x.why)}</p></details>` : ''}</div>`;
  }
  return h + `<p class="hint kmhint">Son 200 kayıt kalıcıdır; bildirim geçmişini temizlemek bunları silmez.</p>`;
}
function kmFormH(): string {
  return `<section><h2>${ic('i-plus')}Yedek al</h2><div class="card kmf">
    <input class="inp" id="kmName" type="text" maxlength="40" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Yedeğin adı (ör. yılbaşı ayarı)">
    <p class="hint" style="margin:0 2px 10px">Bütün masaların kuralı ve uygulamadaki ayarların şifreli olarak saklanır.</p>
    <div class="kmb"><button type="button" class="btn primary" data-km="bak">${ic('i-vault')}Yedek al</button><button type="button" class="btn" data-km="file">${ic('i-in')}Dosyadan yükle</button></div>
    <input type="file" id="kmFile" accept=".json,application/json" hidden></div></section>`;
}
function kmBakRow(b: any, up?: boolean): string {
  return `<div class="kmbk${up ? ' kup' : ''}"><div class="kmh"><span class="kmi a">${ic(up ? 'i-in' : 'i-vault')}</span><div class="kmt"><b>${escH(String(b.name || 'Yedek'))}</b><small><time>${kmDT(b.t)}</time></small></div></div>
    <div class="kma">${up ? `<button type="button" class="btn sm primary" data-km="upgo">${ic('i-check')}Geri yükle</button><button type="button" class="btn sm" data-km="upno">${ic('i-minus')}Vazgeç</button>`
      : `<button type="button" class="btn sm" data-km="res" data-id="${escH(b.id)}">${ic('i-refresh')}Geri dön</button><button type="button" class="btn sm" data-km="dl" data-id="${escH(b.id)}">${ic('i-out')}İndir</button><button type="button" class="btn sm kdel" data-km="del" data-id="${escH(b.id)}">${ic('i-trash')}Sil</button>`}</div></div>`;
}
function kmBakH(): string {
  const m = kmK().msg?.yedek;
  let h = m && Date.now() / 1000 - (+m.t || 0) < 600 ? `<p class="kmn ${m.ok ? 'ok' : 'bad'}">${ic(m.ok ? 'i-check' : 'i-info')}<span>${escH(m.txt)}</span></p>` : '';
  if (KM_UP) h += `<section><h2>${ic('i-in')}Dosyadan yüklenen yedek</h2><div class="card kml">${kmBakRow(KM_UP, true)}</div></section>`;
  const list = (KM_BAK || []).slice().sort((a, b) => (+b.t || 0) - (+a.t || 0));
  h += `<section><h2>${ic('i-vault')}Yedekler<span class="hsum">${list.length}</span></h2>`;
  if (KM_LOCK) return h + `<div class="card"><div class="empty">${ic('i-lock')}<div>Yedekler şifreli. Görmek için önce gerçek hesabın kilidini aç.</div></div></div></section>`;
  if (!list.length) return h + `<div class="card"><div class="empty">${ic('i-vault')}<div>${KM_BAK == null ? 'Yükleniyor…' : 'Henüz yedek yok'}</div></div></div></section>`;
  return h + `<div class="card kml">${nBar('krb', list.length)}${nCut('krb', list).map(b => kmBakRow(b)).join('')}</div>
    <p class="hint kmhint">Geri dön: yedekteki ayarlar taslağa yüklenir; gözden geçirip Kaydet'e basınca geçerli olur. Para, açık işlemler ve masaların açık / kapalı durumu değişmez.</p></section>`;
}

/* ---------- işlemler ---------- */
function kmBind() {
  const root = document.getElementById('kuralv'); if (!root || (root as any)._km) return; (root as any)._km = 1;
  root.addEventListener('click', e => {
    const t = e.target as HTMLElement;
    const tb = t.closest<HTMLElement>('[data-ktab]'); if (tb) {KM_TAB = tb.dataset.ktab; scrollTo(0, 0); kmDraw(); return}
    const hf = t.closest<HTMLElement>('[data-hf]'); if (hf) {KM_HF = hf.dataset.hf; kmDraw(); return}
    const b = t.closest<HTMLElement>('[data-km]'); if (!b || (b as HTMLButtonElement).disabled) return;
    kmAct(b.dataset.km, b.dataset.id || '');
  });
}
async function kmAct(act: string, arg: string) {
  if (act === 'bak') {
    if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
    if (!pw) {toast('Önce gerçek hesabın kilidini aç'); return}
    let box: any; try {box = await seal(kmStrip((await cloudGet())[0]), pw)} catch (e) {toast('Ayarlar okunamadı; yedek alınmadı'); return}
    const ok = await kmSend({act: 'backup', name: (KM_NAME || '').trim().slice(0, 40) || 'Yedek', set: box}, 'Yedek al', 'Yedek isteği gönderildi; birkaç saniyede listede görünür');
    if (ok) {KM_NAME = ''; const i = document.getElementById('kmName') as HTMLInputElement; if (i) i.value = ''}
  } else if (act === 'file') (document.getElementById('kmFile') as HTMLInputElement)?.click();
  else if (act === 'upno') {KM_UP = null; kmDraw()}
  else if (act === 'upgo') {const u = KM_UP; KM_UP = null; if (u) kmSetBack(u.set)}
  else {
    const b = (KM_BAK || []).find(x => x.id === arg); if (!b) return;
    if (act === 'res') kmSetBack(b.set);
    else if (act === 'dl') kmDownload(b);
    else if (act === 'del') {const ok = await kmSend({act: 'del', bid: b.id}, 'Yedek sil', 'Yedek silindi'); if (ok) {KM_BAK = (KM_BAK || []).filter(x => x.id !== b.id); kmDraw()}}
  }
}
/** Yedeğe giren ayarlar: tek seferlik istekler ve tetikler hariç */
function kmStrip(o: any): any {
  const c = JSON.parse(JSON.stringify(o || {}));
  for (const k of KM_KEEP) delete c[k];
  c.alkac = {...(c.alkac || {}), dk: PV(c, 'alkac.dk'), ek: PV(c, 'alkac.ek')}; // varsayılan ileride değişse de yedek bugünkü düzeni taşır
  return c;
}
/** Yedeği dosya olarak indir: içerik kullanıcının şifresiyle şifreli (depo dışında da açık durmaz) */
async function kmDownload(b: any) {
  if (!pw) {toast('Önce gerçek hesabın kilidini aç'); return}
  try {
    const box = await seal({masal_yedek: 1, t: b.t, name: b.name, set: b.set}, pw);
    const d = new Date((+b.t || Date.now() / 1000) * 1000), fn = `masal-yedek-${d.getFullYear()}${kmP2(d.getMonth() + 1)}${kmP2(d.getDate())}-${kmP2(d.getHours())}${kmP2(d.getMinutes())}.json`;
    if (!saveFile(fn, JSON.stringify({masal_yedek: 1, box}), 'application/json')) {toast('Dosya kaydedilemedi'); return}
    toast('Yedek dosyası indirildi (şifreli)');
  } catch (e) {toast('Dosya hazırlanamadı')}
}
/** Dosyayı açar: şifre tutmazsa / biçim yanlışsa hiçbir şey değişmez; tutarsa önce ekranda gösterilir */
async function kmOpenFile(text: string): Promise<any> {
  let j: any; try {j = JSON.parse(text)} catch (e) {return null}
  if (!j || j.masal_yedek !== 1 || !j.box || j.box.enc !== 1 || !pw) return null;
  let o: any; try {o = await unseal(j.box, pw)} catch (e) {return null}
  if (!o || o.masal_yedek !== 1) return null;
  if (!(o.set && o.set.enc === 1 && typeof o.set.ct === 'string')) return null;
  return {id: '', t: +o.t || 0, name: String(o.name || 'dosya').slice(0, 40), set: o.set};
}
async function kmFile(inp: HTMLInputElement) {
  const f = inp.files?.[0]; inp.value = ''; if (!f) return;
  if (!pw) {toast('Önce gerçek hesabın kilidini aç'); return}
  let u: any = null;
  try {if (f.size <= 400000) u = await kmOpenFile(await f.text())} catch (e) {}
  if (!u) {toast('Dosya açılamadı: Masal yedeği değil, bozuk ya da başka şifreyle şifrelenmiş. Hiçbir şey değişmedi.'); return}
  KM_UP = u; kmDraw(); toast('Yedek dosyası okundu; aşağıda gözden geçir');
}
/** Yedekteki ayarlar: doğrudan kaydedilmez. Ayarlar ekranı açılır, yedek taslağa yüklenir; değişen alanlar işaretli
 *  görünür ve ancak Kaydet'e basınca geçerli olur (gerçek para: kullanıcı neyin değiştiğini görsün). */
async function kmSetBack(box: any) {
  if (!pw) {toast('Önce gerçek hesabın kilidini aç'); return}
  let o: any; try {o = await unseal(box, pw)} catch (e) {toast('Yedekteki ayarlar açılamadı (şifre farklı); hiçbir şey değişmedi'); return}
  if (!o || typeof o !== 'object' || Array.isArray(o) || !o.risk || !o.grid) {toast('Yedekteki ayarlar okunamadı; hiçbir şey değişmedi'); return}
  KM_DRAFT = o; showKural(false); showSettings(true);
}
/** app.ts loadSettings sonunda çağırır: bekleyen yedek ayarı varsa taslağa uygular (korunan alanlar hariç) */
function kmAfterLoad() {
  const o = KM_DRAFT; KM_DRAFT = null; if (!o || typeof draft === 'undefined' || !draft) return;
  const d: any = draft;
  for (const k of Object.keys(o)) {
    if (KM_KEEP.includes(k) || !(k in d)) continue;
    if (KM_KEEP_SUB[k] && o[k] && typeof o[k] === 'object' && d[k] && typeof d[k] === 'object') {const keep: any = {}; for (const s of KM_KEEP_SUB[k]) if (s in d[k]) keep[s] = d[k][s]; d[k] = {...d[k], ...JSON.parse(JSON.stringify(o[k])), ...keep}}
    else if (o[k] && typeof o[k] === 'object' && !Array.isArray(o[k]) && d[k] && typeof d[k] === 'object' && !Array.isArray(d[k])) d[k] = {...d[k], ...JSON.parse(JSON.stringify(o[k]))};
    else if (typeof o[k] === typeof d[k] && Array.isArray(o[k]) === Array.isArray(d[k])) d[k] = JSON.parse(JSON.stringify(o[k]));
  }
  if (d.risk && typeof d.risk === 'object' && o.risk && typeof o.risk === 'object' && !(+o.risk.port_fix >= 1)) { // 1.211.1'den önceki yedek: geniş frenler geri gelmesin (yedekte olmayan alana dokunulmaz)
    const t: any = {risk: {}}; for (const k in RISK_FIX) if (o.risk[k] !== undefined) t.risk[k] = o.risk[k];
    riskSafe(t); Object.assign(d.risk, t.risk)}
  if (o.alkac?.dk === undefined) d.alkac = {...(d.alkac || {}), dk: 15, ek: 0}; // 1.237.0'dan önceki yedek: o günün karar süresi ve listesi
  renderForm(); toast('Yedekteki ayarlar taslağa yüklendi · gözden geçir, geçerli olması için Kaydet\'e bas');
}
