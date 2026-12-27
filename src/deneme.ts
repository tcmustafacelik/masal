/* ---------- Deneme masası (Futures sekmesindeki karttan açılır) ----------
 * Ayrı dosya (docs/deneme.js): app.js'teki ortak yardımcıları yalnız çalışırken kullanır (üst düzeyde app.js işlevi çağrılmaz).
 * Bir videoda anlatılan giriş fikirlerinin yorumu (bot/deneme.py): kendi bütçesi, kendi kaldıracı, kendi aç / kapa düğmesi.
 * Ayar: buluttaki şifreli ayarlarda "deneme"; kayıt: şifreli kutudaki "denr". Kapalı ve bütçesiz gelir; yalnız "Kaydet ve aç" ile başlar. */
const DN_DEF = {on: false, budget: 0, lev: 3, brk: true, vwap: false, fund: false, stop_pct: 50, start: 0}, DN_MIN = 20;
/** Kaldıraç → [geçmiş testin sonucu %, 90 günde paranın yarısını kaybetme olasılığı %]; yalnız kırılım kuralı, 1.04–24.12.2026 */
const DN_LEV: Record<number, [number, number]> = {1: [-17, 0], 2: [-34, 2], 3: [-49, 15], 5: [-73, 44], 10: [-96, 76], 20: [-100, 93]};
/** Kural: [ayar anahtarı, ad, simge, renk, test sonucu %, açıklama] */
const DN_RULE: [string, string, string, string, number, string][] = [
  ['brk', 'Kırılım', 'i-bolt', 'v', -16, 'Fiyat son 24 saatin en yükseğini ya da en düşüğünü 6 kat hacimle aşınca girer.'],
  ['fund', 'Fonlama', 'i-refresh', 't', -21, 'Fonlama oranı üst üste 3 kez aynı işarette kalıp dönünce, yeni işaretin tersine girer.'],
  ['vwap', 'VWAP', 'i-chart', 'b', -32, 'Fiyat günün hacimli ortalamasını 2 kat hacimle öbür yana geçince girer; stop fiyatı izler.']];
let DN_ON = false, DN_D: any = null, DN_B = '', DN_BUSY = false, DN_ARM = 0;

const dnPc = (v: number): string => `<span class="${v < 0 ? 'dn' : 'up'}">${v < 0 ? '−' : '+'}%${nf(Math.abs(v), 0)}</span>`;
function dnSet(): any {const d = kmSt().deneme; return {...DN_DEF, ...(d && typeof d === 'object' ? d : {})}}
function dnR(): any {const r = (S as any)?.denr; return r && typeof r === 'object' ? r : null}
const dnBusy = (r: any): boolean => !!r && (+r.funded > 0 || (r.positions || []).length > 0 || !!r.mv);
/** Durum: [yazı, rozet sınıfı] */
function dnSt(): [string, string] {
  const s = dnSet(), r = dnR();
  if (r?.dead && s.on) return dnBusy(r) ? ['KAPANIYOR', 'run'] : ['DURDU', 'hold'];
  if (!s.on) return dnBusy(r) ? ['KAPANIYOR', 'run'] : ['KAPALI', 'off'];
  if (r?.on && +r.funded > 0) return ['ÇALIŞIYOR', 'ok'];
  return r?.on && r.wait === 'nofund' ? ['PARA BEKLİYOR', 'hold'] : ['BAŞLIYOR', 'run'];
}
/** Masa boşta mı (ayarlar düzenlenebilir)? */
const dnEdit = (): boolean => ['KAPALI', 'DURDU'].includes(dnSt()[0]);
/** Futures sekmesindeki ve (para varken) Özet'teki giriş kartı */
function dnEntry(home?: boolean): string {
  if (!pw || !(S as any)?.live_z) return '';
  const r = dnR(), [t, c] = dnSt(), b = dnBusy(r);
  if (home && !b) return '';
  return `${home ? '' : `<h2 class="mh">${ic('i-flag')}Ayrı deneme<span class="hsum">kendi bütçesiyle</span></h2>`}<button type="button" class="card dnin" data-dn="open"><span class="kmi k-v">${ic('i-flag')}</span><span class="dnt"><b>Deneme masası</b><small>${b ? `<span>${U(+r.equity || 0, 2)}</span> · <span class="${cls(+r.pnl || 0)}">${sgnU(+r.pnl || 0)}</span>` : '<span>ayrı bütçe · videodaki giriş fikirleri</span>'}</small></span><em class="kst s-${c}"><i></i>${t}</em></button>`;
}
function showDen(on: boolean) {
  DN_ON = on; overlayView(on); document.getElementById('mainv').hidden = on; document.getElementById('denv').hidden = !on;
  document.querySelector('header').hidden = on; scrollTo(0, 0);
  if (on) {DN_D = null; dnDraw()} else pollMarket();
}
function dnDirty(): boolean {
  if (!DN_D) return false; const s = dnSet();
  return ['lev', 'stop_pct', 'brk', 'vwap', 'fund'].some(k => DN_D[k] !== s[k]) || dnAmt() !== (+s.budget || 0);
}
const dnAmt = (): number => Math.max(0, Math.round((parseFloat(String(DN_B).replace(',', '.')) || 0) * 100) / 100);
function dnDraw() {
  const box = document.getElementById('denBody'), form = document.getElementById('denForm'), more = document.getElementById('denMore'); if (!box) return;
  if (!pw || (S?.strategies?.live as any)?.locked) {
    setH(box, `<div class="card"><div class="empty">${ic('i-lock')}<div>Deneme masasını görmek için önce gerçek hesabın kilidini aç.</div></div></div>`); setH(form, ''); setH(more, ''); return}
  const ed = dnEdit();
  if (!DN_D) {const s = dnSet(); DN_D = {lev: s.lev, stop_pct: s.stop_pct, brk: s.brk, vwap: s.vwap, fund: s.fund}; DN_B = +s.budget > 0 ? String(s.budget).replace('.', ',') : ''}
  setH(box, dnTopH(ed));
  if (setH(form, ed ? dnFormH() : '')) {const i = document.getElementById('dnAmt') as HTMLInputElement; if (i) {i.value = DN_B; i.oninput = () => {DN_B = i.value; dnTag()}}}
  setH(more, ed ? dnTradesH() : dnLiveH());
  dnTag();
}
function dnTag() {const t = document.getElementById('dnTag'); if (t) t.hidden = !(dnEdit() && dnDirty())}
/** Her veri yenilemesinde (app.ts render) */
function dnTick() {if (DN_ON) dnDraw()}
function dnTopH(ed: boolean): string {
  const s = dnSet(), r = dnR(), [t, c] = dnSt(), b = dnBusy(r), hold = typeof stopAll === 'function' && stopAll() ? 'Hepsini durdurdun: bu masa da yeni işlem açmaz.' : (S as any)?.port?.hold ? 'Portföy freni devrede: bu masa da yeni işlem açmaz. Açık işlemler kurallarıyla sürer.' : '';
  const lim = (+r?.funded || 0) * s.stop_pct / 100, left = Math.max(0, lim + Math.min(0, +r?.pnl || 0));
  let h = `<div class="card kmc k-v"><div class="kmh"><span class="kmi">${ic('i-flag')}</span><div class="kmt"><b>Deneme masası</b><small>OKX Global vadeli · ayrı bütçe, ayrı kaldıraç</small></div><em class="kst s-${c}"><i></i>${t}</em></div>`;
  if (b) h += `<div class="mdesk">${deskHero('Masa', +r.equity || 0, `bütçe ${U(+r.funded || 0, 2)} · ${s.lev}x izole`, +r.pnl || 0, +r.funded || 0, left, lim, [['Pozisyon', String((r.positions || []).length)], ['İşlem', String(+r.closed || 0)], ['Kazanma', r.win_rate == null ? '—' : '%' + r.win_rate]])}</div>`;
  else if (ed) h += `<p class="kmn">${ic('i-info')}<span>Videodaki kesin kurallar bilinmiyor. Buradakiler, anlatılan üç giriş fikrinin bizim yorumumuz.</span></p>`;
  if (r?.dead) h += `<p class="kmn bad">${ic('i-stop')}<span>Durdu: ${escH(r.dead)}. Kalan para Global Fon hesabına döner. Yeniden açmak senin elinde.</span></p>`;
  else if (t === 'PARA BEKLİYOR') h += `<p class="kmn bad">${ic('i-wallet')}<span>Global Fon hesabında yeterli boş USDT yok. Para gelince kendiliğinden başlar.</span></p>`;
  else if (t === 'BAŞLIYOR') h += `<p class="kmn">${ic('i-clock')}<span>Bot bütçeyi alıyor; birkaç saniye sürer.</span></p>`;
  else if (t === 'KAPANIYOR') h += `<p class="kmn">${ic('i-clock')}<span>İşlemler kapanıyor, kalan para Global Fon hesabına dönüyor.</span></p>`;
  if (r?.err && (b || s.on)) h += `<p class="kmn bad">${ic('i-info')}<span>${escH(typeof trErr === 'function' ? trErr(String(r.err)) : r.err)}</span></p>`;
  if (hold && s.on) h += `<p class="kmn bad">${ic('i-shield')}<span>${hold}</span></p>`;
  if (s.on && !r?.dead) h += `<button type="button" class="btn dnoff${DN_ARM ? ' kwarn' : ''}" data-dn="close"${DN_BUSY ? ' disabled' : ''}>${ic('i-power')}${DN_ARM ? 'Emin misin? Tekrar dokun' : 'Kapat ve parayı geri al'}</button>`;
  return h + '</div>' + (ed ? dnTestH() : '');
}
function dnTestH(): string {
  return `<div class="card kmc dnte"><div class="kmh"><span class="kmi a">${ic('i-info')}</span><div class="kmt"><b>Geçmiş testte kazandırmadı</b><small>1 Nisan – 24 Aralık 2026 · 7 kripto ve petrol</small></div></div>
    <div class="kmng dng">${DN_RULE.map(([, n, , , v]) => `<span class="kmtl"><small>${n}</small>${dnPc(v)}</span>`).join('')}</div>
    <p class="kmy">Ücret, kayma ve fonlama dahil, kaldıraçsız. Denenen 40 ayarın hepsi bu dönemde zarar etti. Yalnız kaybetmeyi göze aldığın parayla aç.</p></div>`;
}
function dnFormH(): string {
  const d = DN_D, X: any = (S as any)?.xfer || {}, [tot, half] = DN_LEV[d.lev] || DN_LEV[3], st = dnSt()[0];
  const lv = Object.keys(DN_LEV).map(Number), on = DN_RULE.filter(x => d[x[0]]);
  return `<h2 class="mh">${ic('i-gear')}Ayarlar<button class="mset" type="button" data-dn="def">${ic('i-refresh')}Varsayılan</button></h2><div class="card dnf">
    <div class="dnl"><b>Bütçe</b><span>Global Fon hesabından geçer; en fazla bunu kaybedersin</span></div>
    <div class="dna"><input class="inp" id="dnAmt" type="text" inputmode="decimal" autocomplete="off" maxlength="9" placeholder="en az ${DN_MIN}" aria-label="Bütçe"><em>USDT</em></div>
    ${X.g_fund != null ? `<p class="dnn">Fon hesabında boşta: <b>${U(Math.max(0, +X.g_fund), 2)}</b></p>` : ''}
    <div class="dnl"><b>Giriş kuralları</b><span>Birini ya da birkaçını seç; yüzde, geçmiş testin sonucu</span></div>
    <div class="lvt dnr">${DN_RULE.map(([k, n, i, c, v]) => `<button type="button" class="k-${c}${d[k] ? ' on' : ''}" data-dnr="${k}"><i>${ic(i)}</i><b>${n}</b><small>${dnPc(v)}</small></button>`).join('')}</div>
    ${on.map(x => `<p class="dnn"><b>${x[1]}:</b> <span>${x[5]}</span></p>`).join('')}
    <div class="dnl"><b>Kaldıraç</b><span>Altındaki yüzde, yalnız kırılım açıkken testin sonucu</span></div>
    <div class="lvt">${lv.map(v => `<button type="button" data-dnl="${v}" class="${v === d.lev ? 'on' : ''}${v > 3 ? ' hi' : ''}"><b>${v}×</b><small>${dnPc(DN_LEV[v][0])}</small></button>`).join('')}</div>
    <p class="kmn${d.lev > 3 ? ' bad' : ''}">${ic('i-info')}<span>Testte ${d.lev}× ile masa ${tot < 0 ? '−' : ''}%${Math.abs(tot)} oldu; 90 günde paranın yarısını kaybetme olasılığı %${half} çıktı.</span></p>
    <div class="dnl"><b>Zarar sınırı</b><span>Bütçenin bu kadarı gidince masa durur, kalan para geri döner</span></div>
    <div class="lvt dns">${[30, 50, 70, 100].map(v => `<button type="button" data-dns="${v}" class="${v === d.stop_pct ? 'on' : ''}${v > 50 ? ' hi' : ''}"><b>%${v}</b><small>${v === 50 ? 'varsayılan' : v === 100 ? 'tamamı' : v < 50 ? 'temkinli' : 'gevşek'}</small></button>`).join('')}</div>
    <div class="kmb"><button type="button" class="btn" data-dn="save"${DN_BUSY ? ' disabled' : ''}>${ic('i-check')}Kaydet</button><button type="button" class="btn primary" data-dn="go"${DN_BUSY ? ' disabled' : ''}>${ic('i-power')}${st === 'DURDU' ? 'Yeniden aç' : 'Kaydet ve aç'}</button></div>
    <p class="dnn">Kaydet masayı açmaz. ${st === 'DURDU' ? 'Yeniden aç' : 'Kaydet ve aç'}, bütçeyi hemen gerçek işleme ayırır.</p></div>`;
}
function dnPosH(p: any): string {
  const up = p.side === 'UZUN', pf = (v: number) => nf(v, v >= 100 ? 2 : v >= 1 ? 4 : Math.min(8, 2 - Math.floor(Math.log10(v || 1))));
  const a = +p.stop, z = p.tp != null ? +p.tp : +p.entry + (+p.entry - a) * 2, k = (v: number) => Math.max(0, Math.min(100, (v - a) / ((z - a) || 1) * 100));
  return `<div class="row pos">${cico(p.sym + '-USDT')}<div class="mid"><b><span class="sy">${escH(p.sym)}</span><i class="kd ${up ? 'lu' : 'ls'}">${p.side} ${p.lev}x</i></b><span>Giriş ${pf(+p.entry)} → şimdi ${pf(+p.now)}<br>${ago(p.ts)} açıldı · ${escH(p.why)}</span>
      <div class="rng"><i class="av" style="left:${k(+p.entry).toFixed(1)}%"></i><i class="mk ${cls(p.pnl)}" style="left:${k(+p.now).toFixed(1)}%"></i></div><div class="rngl"><em class="dn">Stop ${pf(a)}</em><em class="up">${p.tp != null ? 'Hedef ' + pf(z) : 'iz süren stop'}</em></div></div>
    <div class="end"><b>${U((+p.margin || 0) + (+p.pnl || 0), 2)}</b>${p.closing ? `<span class="sellst"><i class="spn"></i>Kapanıyor</span>` : `<span class="pill ${cls(p.pnl) || 'z'}"><i>${p.pnl >= 0 ? '▲' : '▼'}</i>${U(Math.abs(p.pnl), 2)}</span>`}</div></div>`;
}
function dnTradesH(): string {
  const r = dnR(), n = (r?.trades || []).length, log = (r?.log || []).filter((l: any) => l[1] !== 'buy' && l[1] !== 'exit'), f = log.length ? noteFeed(log, /^$/, 'dnn') : '';
  return (n ? deskTrades('dnt', r.trades, 'lev') : '') + (f ? `<h2 class="mh">${ic('i-info')}Bot notları<span class="hsum">engel · bilgi · uyarı</span></h2><div class="card mfeed">${f}</div>` : '');
}
function dnLiveH(): string {
  const s = dnSet(), r = dnR() || {}, P: any[] = r.positions || [], rl = DN_RULE.filter(x => s[x[0]]).map(x => x[1]).join(' · ');
  return `<h2 class="mh">${ic('i-coins')}Açık pozisyonlar<span class="hsum ${cls(+r.upl || 0)}">${P.length} açık · ${sgnU(+r.upl || 0)}</span></h2>
    <div class="card list gpos">${P.length ? P.map(dnPosH).join('') : `<div class="empty">${ic('i-eye')}<div>Açık işlem yok; sinyal gelince açılır</div></div>`}</div>
    ${eqCard(r.equity_series, +r.funded || 0)}${dnTradesH()}
    <h2 class="mh">${ic('i-gear')}Ayarlar<span class="hsum">değiştirmek için önce kapat</span></h2>
    <div class="card"><div class="kmd"><span>Bütçe</span><b>${U(+s.budget || 0, 2)}</b></div><div class="kmd"><span>Kaldıraç</span><b>${s.lev}×</b></div><div class="kmd"><span>Giriş kuralları</span><b>${rl}</b></div><div class="kmd dnlast"><span>Zarar sınırı</span><b>%${s.stop_pct}</b></div></div>${dnTestH()}`;
}
async function dnSave(open: boolean) {
  if (DN_BUSY) return; const b = dnAmt(), X: any = (S as any)?.xfer || {}, d = DN_D;
  if (open) {
    if (!(b >= DN_MIN)) {toast(`Bütçe en az ${DN_MIN} USDT olmalı`); return}
    if (!DN_RULE.some(x => d[x[0]])) {toast('En az bir giriş kuralı seç'); return}
    if (X.g_fund != null && b > +X.g_fund + 0.005) {toast(`Global Fon hesabında boşta ${U(Math.max(0, +X.g_fund), 2)} var; bütçeyi düşür ya da Kasalar'dan para gönder`); return}
  }
  if (b > 100000) {toast('Bütçe çok yüksek'); return}
  const v = {budget: b, lev: d.lev, stop_pct: d.stop_pct, brk: !!d.brk, vwap: !!d.vwap, fund: !!d.fund, ...(open ? {on: true, start: Date.now()} : {on: false})};
  DN_BUSY = true; dnDraw();
  const ok = await cloudPatch(o => {(o as any).deneme = {...DN_DEF, ...((o as any).deneme || {}), ...v}}, 'Deneme masası');
  DN_BUSY = false; if (ok) DN_D = null;
  toast(ok ? open ? 'Deneme masası açıldı; bot birkaç saniyede başlar' : 'Kaydedildi. Masa kapalı' : 'Kaydedilemedi, tekrar dene', ok ? '' : patchWhy());
  dnDraw(); if (S) render();
}
async function dnClose() {
  if (DN_BUSY) return;
  if ((dnR()?.positions || []).length && !DN_ARM) {DN_ARM = 1; setTimeout(() => {DN_ARM = 0; if (DN_ON) dnDraw()}, 5000); dnDraw(); return} // açık işlem piyasa fiyatından kapanır: ikinci dokunuş
  DN_ARM = 0; DN_BUSY = true; dnDraw();
  const ok = await cloudPatch(o => {(o as any).deneme = {...DN_DEF, ...((o as any).deneme || {}), on: false}}, 'Deneme masası');
  DN_BUSY = false; if (ok) DN_D = null;
  toast(ok ? 'Masa kapanıyor; kalan para Global Fon hesabına dönecek' : 'Kapatılamadı, tekrar dene', ok ? '' : patchWhy());
  dnDraw(); if (S) render();
}
function dnBind() {
  document.getElementById('closeDen').onclick = () => showDen(false);
  document.addEventListener('click', e => {
    const b = (e.target as HTMLElement).closest?.('[data-dn],[data-dnr],[data-dnl],[data-dns]') as HTMLButtonElement; if (!b || b.disabled) return;
    const {dn, dnr, dnl, dns} = b.dataset;
    if (dn === 'open') showDen(true); else if (dn === 'close') dnClose(); else if (dn === 'save' || dn === 'go') dnSave(dn === 'go');
    else if (!DN_D) return;
    else if (dn === 'def') {const {lev, stop_pct, brk, vwap, fund} = DN_DEF; DN_D = {lev, stop_pct, brk, vwap, fund}; dnDraw()} // bütçeye dokunmaz
    else if (dnr) {DN_D[dnr] = !DN_D[dnr]; dnDraw()} else if (dnl) {DN_D.lev = +dnl; dnDraw()} else if (dns) {DN_D.stop_pct = +dns; dnDraw()}
  });
}
