/* ---------- Atılım masası (Futures sekmesindeki karttan açılır) ----------
 * Ayrı dosya (docs/deneme.js): app.js'teki ortak yardımcıları yalnız çalışırken kullanır (üst düzeyde app.js işlevi çağrılmaz).
 * Bir videoda anlatılan giriş fikirlerinin yorumu (bot/deneme.py): kendi bütçesi, kendi kaldıracı, kendi aç / kapa düğmesi.
 * Ayar: buluttaki şifreli ayarlarda "deneme"; kayıt: şifreli kutudaki "denr". Kapalı ve bütçesiz gelir; yalnız "Kaydet ve aç" ile başlar. */
const DN_DEF = {on: false, budget: 0, lev: 3, brk: true, vwap: false, fund: false, stop_pct: 50, start: 0}, DN_MIN = 15;
const dnMin = (lev?: number) => Math.round(DN_MIN * 3 / Math.max(1, +(lev || 3)) * 100) / 100;
/** Geçmiş test (1.04–24.12.2026, 9 coin, gerçek fonlama, her alım ve satışta %0,1 ücret + kayma): seçili kurallar (b kırılım, v VWAP, f fonlama)
 *  → DN_LV sırasıyla kaldıraca göre [kayıp %, 90 günde paranın yarısını kaybetme olasılığı %,
 *  gerçeğe yakın maliyetle (%0,05 ücret + %0,01 kayma) sonuç %, aynı olasılık %, yolda en büyük düşüş %, temkinli hesapta en büyük düşüş %] */
type DnT = [number, number, number, number, number, number];
const DN_LV = [1, 2, 3, 5, 10, 20], DN_TEST: Record<string, DnT[]> = {
  b: [[15, 0, -2, 0, 19, 26], [24, 1, 2, 0, 36, 43], [37, 10, -3, 4, 50, 58], [63, 41, -23, 26, 71, 80], [100, 100, -94, 78, 97, 100], [100, 100, -100, 100, 100, 100]], v: [[34, 0, -24, 0, 29, 38], [57, 0, -43, 0, 50, 62], [73, 15, -57, 3, 65, 77], [88, 67, -75, 36, 81, 91], [100, 100, -94, 84, 97, 100], [100, 100, -100, 100, 100, 100]],
  f: [[21, 0, -14, 0, 22, 27], [38, 0, -26, 0, 39, 47], [52, 2, -38, 1, 54, 62], [72, 30, -58, 17, 74, 82], [92, 70, -80, 52, 91, 96], [100, 100, -96, 81, 99, 100]], bv: [[41, 0, -23, 0, 34, 47], [64, 12, -39, 3, 53, 70], [80, 46, -56, 20, 70, 85], [94, 80, -77, 55, 87, 96], [100, 100, -100, 100, 100, 100], [100, 100, -100, 100, 100, 100]],
  bf: [[25, 0, -7, 0, 26, 38], [41, 4, -10, 1, 43, 60], [58, 23, -20, 10, 59, 76], [82, 59, -47, 38, 81, 92], [100, 100, -100, 100, 100, 100], [100, 100, -100, 100, 100, 100]], vf: [[45, 0, -32, 0, 37, 49], [71, 10, -55, 2, 62, 75], [85, 53, -70, 23, 77, 88], [96, 88, -87, 64, 91, 97], [100, 100, -100, 100, 100, 100], [100, 100, -100, 100, 100, 100]],
  bvf: [[45, 0, -24, 0, 37, 53], [69, 19, -41, 5, 59, 76], [84, 55, -58, 26, 75, 89], [96, 84, -80, 59, 91, 98], [100, 100, -100, 100, 100, 100], [100, 100, -100, 100, 100, 100]]};
/** Listede olmayan kaldıraç, bottaki gibi alttaki değere iner; kural seçili değilse null */
const dnTest = (d: any, lev: number): DnT | null => DN_TEST[(d.brk ? 'b' : '') + (d.vwap ? 'v' : '') + (d.fund ? 'f' : '')]?.[Math.max(0, DN_LV.filter(x => x <= lev).length - 1)] || null;
/** Kural: [ayar anahtarı, ad, simge, renk, test sonucu %, açıklama] */
const DN_RULE: [string, string, string, string, number, string][] = [
  ['brk', 'Kırılım', 'i-bolt', 'v', -15, 'Fiyat son 24 saatin en yükseğini ya da en düşüğünü 6 kat hacimle aşınca girer.'],
  ['fund', 'Fonlama', 'i-refresh', 't', -21, 'Fonlama oranı üst üste 3 kez aynı işarette kalıp dönünce, yeni işaretin tersine girer.'],
  ['vwap', 'VWAP', 'i-chart', 'b', -34, 'Fiyat günün hacimli ortalamasını 2 kat hacimle öbür yana geçince girer; stop fiyatı izler.']];
/** Test sonucu aralığı: gerçek ücretle … temkinli maliyetle ('%56 ile %80 arası kayıp'; gerçek ücretle artıdaysa '+%2 ile −%24 arası') */
const dnRng = (t: DnT): string => {const a = t[2], b = -t[0], lo = Math.min(a, b), hi = Math.max(a, b); if (lo === hi) return lo < 0 ? `%${-lo} kayıp` : `+%${lo}`; if (hi <= 0) return `%${-hi} ile %${-lo} arası kayıp`; if (lo >= 0) return `+%${lo} ile +%${hi} arası`; return `+%${hi} ile −%${-lo} arası`};
const dnTwo = (a: number, b: number): string => a === b ? `%${b}` : `%${a} ile %${b} arası`, dnOdd = (t: DnT): string => dnTwo(t[3], t[1]);
let DN_ON = false, DN_D: any = null, DN_B = '', DN_BUSY = false, DN_ARM = 0, DN_T: any = 0;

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
  return `${home ? '' : `<h2 class="mh">${ic('i-flag')}Ayrı masa<span class="hsum">kendi bütçesiyle</span></h2>`}<button type="button" class="card dnin" data-dn="open"><span class="kmi k-e">${ic('i-flag')}</span><span class="dnt"><b>Atılım masası</b><small>${b ? `<span>${U(+r.equity || 0, 2)}</span> · <span class="${cls(deskNet('atilim') || 0)}">${sgnU(deskNet('atilim') || 0)}</span>` : '<span>ayrı bütçe · videodaki giriş fikirleri</span>'}</small></span><em class="kst s-${c}"><i></i>${t}</em></button>`;
}
function showDen(on: boolean) {
  if (!on && DN_ON && OF_OV) {ofBack(); return} // Canlı Ofis'ten açıldıysa oraya dönülür
  DN_ON = on; overlayView(on); document.getElementById('mainv').hidden = on; document.getElementById('denv').hidden = !on;
  document.querySelector('header').hidden = on; scrollTo(0, 0);
  clearInterval(DN_T); if (on) {DN_D = null; dnDraw(); dnCandles(); dnRadar(); DN_T = setInterval(() => {dnCandles(); dnRadar()}, 2500)} else pollMarket();
}
function dnDirty(): boolean {
  if (!DN_D) return false; const s = dnSet();
  return ['lev', 'stop_pct', 'brk', 'vwap', 'fund'].some(k => DN_D[k] !== s[k]) || dnAmt() !== (+s.budget || 0);
}
const dnAmt = (): number => Math.max(0, Math.round((parseFloat(String(DN_B).replace(',', '.')) || 0) * 100) / 100);
function dnDraw() {
  const box = document.getElementById('denBody'), form = document.getElementById('denForm'), more = document.getElementById('denMore'); if (!box) return;
  if (!pw || (S?.strategies?.live as any)?.locked) {
    setH(box, `<div class="card"><div class="empty">${ic('i-lock')}<div>Atılım masasını görmek için önce gerçek hesabın kilidini aç.</div></div></div>`); setH(form, ''); setH(more, ''); return}
  const ed = dnEdit();
  if (!DN_D) {const s = dnSet(); DN_D = {lev: s.lev, stop_pct: s.stop_pct, brk: s.brk, vwap: s.vwap, fund: s.fund}; DN_B = +s.budget > 0 ? String(s.budget).replace('.', ',') : ''}
  setH(box, dnTopH(ed));
  if (setH(form, ed ? dnFormH() : '')) {const i = document.getElementById('dnAmt') as HTMLInputElement; if (i) {i.value = DN_B; i.oninput = () => {DN_B = i.value; dnTag()}}}
  setH(more, ed ? dnTradesH() : dnLiveH());
  dnTag();
}
function dnTag() {const t = document.getElementById('dnTag'); if (t) t.hidden = !(dnEdit() && dnDirty())}
/** Her veri yenilemesinde (app.ts render) */
function dnTick() {if (DN_ON) {dnDraw(); dnCandles()}}
/* 1.197.0 · Canlı görünüm: bakiye göstergesi, adımlı canlı grafik, çubuklu son işlemler (yalnız ekran; emir ve kural yolu değişmez) */
let DN_C = '';
const DN_K: {c: string, t: number, rows: number[][], busy: string, err: boolean} = {c: '', t: 0, rows: [], busy: '', err: false};
/** Bakiye göstergesi: sol uç zarar sınırı (masa orada durur), orta bütçe, sağ uç aynı uzaklıkta kâr */
function dnGaugeH(eq: number, funded: number, lim: number, pnl: number): string {
  const f = funded > 0 && lim > 0 ? Math.max(0, Math.min(1, .5 + (eq - funded) / (2 * lim))) : .5, R = 84, P = (k: number) => {const a = (150 + 240 * k) * Math.PI / 180; return [100 + R * Math.cos(a), 100 + R * Math.sin(a)]};
  const arc = (a: number, b: number) => {const [x, y] = P(a), [u, v] = P(b); return `M${x.toFixed(1)} ${y.toFixed(1)}A${R} ${R} 0 ${(b - a) * 240 > 180 ? 1 : 0} 1 ${u.toFixed(1)} ${v.toFixed(1)}`};
  const c = pnl > 0 ? 'up' : pnl < 0 ? 'dn' : '', [x, y] = P(f), t = usdTL(eq);
  const tick = Array.from({length: 41}, (_, i) => {const a = (150 + 6 * i) * Math.PI / 180, l = i % 10 ? 73 : 70; return `M${(100 + 75.5 * Math.cos(a)).toFixed(1)} ${(100 + 75.5 * Math.sin(a)).toFixed(1)}L${(100 + l * Math.cos(a)).toFixed(1)} ${(100 + l * Math.sin(a)).toFixed(1)}`}).join('');
  return `<div class="dng1 ${c}"><svg viewBox="0 0 200 156" aria-hidden="true"><path class="g0" d="${arc(0, 1)}"/><path class="gk" d="${tick}"/>${funded > 0 && Math.abs(f - .5) > .004 ? `<path class="g1" d="${arc(Math.min(.5, f), Math.max(.5, f))}"/>` : ''}<circle class="g2" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="7"/></svg>
    <div class="dngv"><small>Bakiye</small><strong>${nf(eq, 2)}</strong><span>USDT</span>${t && eq > 0 ? `<em>≈ ${t}</em>` : ''}<b class="${c}">${funded > 0 ? `${pnl < 0 ? '−' : '+'}${U(Math.abs(pnl), 2)} · ${pnl < 0 ? '−' : '+'}%${nf(Math.abs(pnl / funded * 100), 1)}` : 'masada para yok'}</b></div></div>
    ${funded > 0 ? `<div class="dnge"><span>Durma sınırı<b>${U(Math.max(0, funded - lim), 2)}</b></span><span>Bütçe<b>${U(funded, 2)}</b></span><span>Ölçek sonu<b>${U(funded + lim, 2)}</b></span></div>` : ''}`;
}
function dnTilesH(r: any): string {
  const T: any[] = r?.trades || [], best = T.length ? Math.max(...T.map(t => +t.pnl || 0)) : null;
  const x = (k: string, v: string, c = '') => `<span><small>${k}</small><b class="${c}">${v}</b></span>`;
  return `<div class="dnt4">${x('İşlem', String(+r?.closed || 0))}${x('Kazanma', r?.win_rate == null ? '—' : '%' + r.win_rate)}${x('En iyi', best == null ? '—' : (best < 0 ? '−' : '+') + nf(Math.abs(best), 2), best == null ? '' : best < 0 ? 'dn' : 'up')}${x('Açık', String((r?.positions || []).length))}</div>`;
}
/** Canlı kart: açık işlem varsa onun, yoksa BTC'nin 15 dk grafiği (OKX Global vadeli); altında işlemin adımları */
function dnCardH(): string {
  const r = dnR(), P: any[] = r?.positions || [], p = P.find(x => x.sym === DN_C) || P[0], c = p ? p.sym : 'BTC', st = dnSt()[0];
  const on = !!r?.on && !r?.dead && +r?.funded > 0, wait = on && !(typeof stopAll === 'function' && stopAll()) && !(S as any)?.port?.hold;
  const at = p ? (p.closing ? 3 : 2) : wait ? 0 : -1;
  const ok = DN_K.c === c && DN_K.rows.length > 1, rows = ok ? DN_K.rows.map(x => x.slice()) : [];
  const steps = ['Tara', 'Giriş', 'Bekle', 'Çıkış'].map((n, i) => `<span class="${i < at ? 'ok' : i === at ? 'now' : ''}"><i>${i < at ? ic('i-check') : ''}</i>${n}</span>`).join('');
  const pick = P.length > 1 ? `<div class="dnpk">${P.map(x => `<button type="button" data-dnc="${escH(x.sym)}" class="${x.sym === c ? 'on' : ''}">${escH(x.sym)}</button>`).join('')}</div>` : '';
  const mk: [number, string, string][] = p ? [[+p.entry, 'Giriş', '#3B6FD8'], [+p.stop, 'Stop', '#C9473F'], ...(p.tp != null ? [[+p.tp, 'Hedef', '#178A5B'] as [number, string, string]] : [])] : [];
  const say = p ? escH(p.why || '') : wait ? 'Sinyal aranıyor' : on ? 'Yeni işlem durduruldu' : st === 'KAPALI' ? 'Masa kapalı; işlem açmaz' : st === 'DURDU' ? 'Masa durdu; işlem açmaz' : 'Masa hazırlanıyor';
  return `<h2 class="mh">${ic('i-chart')}Canlı<span class="hsum">OKX Global vadeli · 15 dk</span></h2><div class="card dnlv">${pick}
    <div class="dnlh">${cico(c + '-USDT')}<div class="dnlt"><b>${escH(c)}</b><small>${p ? `${ago(p.ts)} açıldı` : 'yalnız piyasa fiyatı'}</small></div>${p ? `<em class="${p.side === 'UZUN' ? 'up' : 'dn'}">${p.side} ${p.lev}×</em>` : ''}</div>
    ${ok ? coinSvg(rows, mk) : DN_K.err && DN_K.c === c ? `<div class="empty">${ic('i-chart')}<div>Grafik verisi alınamadı</div></div>` : skChart()}
    <div class="dnst">${steps}</div>
    <div class="dnlf"><span>${say}</span>${p ? `<b class="${cls(+p.pnl)}"><small>şu anki kâr/zarar</small>${sgnU(+p.pnl || 0)}</b>` : ''}</div></div>`;
}
/** Grafiğin mumları: ekran açıkken 10 sn'de bir, yalnız herkese açık fiyat */
async function dnCandles() {
  if (!DN_ON || document.hidden || !pw) return;
  const P: any[] = dnR()?.positions || [], c = (P.find(x => x.sym === DN_C) || P[0])?.sym || 'BTC';
  if (DN_K.busy === c || (DN_K.c === c && Date.now() - DN_K.t < 10000)) return;
  DN_K.busy = c;
  let rows: number[][] = [];
  try {const j = await tfetch(`https://www.okx.com/api/v5/market/candles?instId=${encodeURIComponent(c)}-USDT-SWAP&bar=15m&limit=60`, {cache: 'no-store'}, 6000).then(r => r.json());
    rows = (j?.data || []).map((x: any) => [+x[0], +x[1], +x[2], +x[3], +x[4], +x[5]]).filter((x: number[]) => x.every(isFinite)).reverse()} catch (e) {}
  if (DN_K.busy !== c) return; // bu arada başka coin seçildi
  DN_K.busy = '';
  const same = DN_K.c === c; DN_K.t = Date.now(); DN_K.c = c;
  if (rows.length > 1) {DN_K.rows = rows; DN_K.err = false} else {DN_K.err = true; if (!same || Date.now() - (DN_K.rows[DN_K.rows.length - 1]?.[0] || 0) > 1800_000) DN_K.rows = []} // bayat grafik canlı diye durmasın
  if (DN_ON) dnDraw();
}
/* 1.209.0 · Sinyal radarı (YALNIZ EKRAN): botun izlediği coinler sinyale ne kadar yakın. Hesap bot/deneme.py calc + signals ile aynı tanım
   (test: tools/test_radar.py); burada oluşmakta olan mumla yapılır. Kararı bot, mum kapanınca kendi verisiyle verir. */
const DN_COINS = ['BTC', 'ETH', 'SOL', 'HYPE', 'XRP', 'ZEC', 'DOGE', 'CL', 'BZ'], DN_CN: Record<string, string> = {CL: 'Petrol (CL)', BZ: 'Brent (BZ)'};
type DnRad = {vr: number, up: number, dn: number, vw: number, turn: number, px: number, atr: number};
/** Sözleşme bilgisi (herkese açık; oturumda bir kez): en küçük işlem ve en yüksek kaldıraç */
const DN_SP: Record<string, {ct: number, lot: number, min: number, lev: number}> = {};
const DN_RD: {t: number, busy: boolean, v: Record<string, DnRad>} = {t: 0, busy: false, v: {}};
let DN_VARM = 0;
/** Mumlar [an, yüksek, düşük, kapanış, USDT hacmi] eskiden yeniye → hacim katı, zirveye / dibe uzaklık (oran; aşıldıysa ≤ 0), VWAP'a uzaklık, dönüş yönü (0: şartı yok) */
function dnRadCalc(k: number[][]): DnRad | null {
  if (k.length < 98) return null;
  const l = k[k.length - 1], prev = k.slice(-97, -1), m = prev.reduce((a, x) => a + x[4], 0) / 96, day = Math.floor(l[0] / 864e5), side: boolean[] = [];
  let pv = 0, v = 0, vw = l[3], atr = 0, pc = k[0][3];
  k.forEach((x, i) => {const tr = Math.max(x[1] - x[2], Math.abs(x[1] - pc), Math.abs(x[2] - pc)); atr = i ? atr + 2 / 15 * (tr - atr) : tr; pc = x[3]});
  for (const x of k) if (Math.floor(x[0] / 864e5) === day) {pv += (x[1] + x[2] + x[3]) / 3 * x[4]; v += x[4]; vw = v > 0 ? pv / v : x[3]; side.push(x[3] > vw)}
  const old = side.slice(-13, -1), one = old.length === 12 && old.every(x => x === old[0]);
  return {vr: m > 0 ? l[4] / m : 0, up: (Math.max(...prev.map(x => x[1])) - l[3]) / l[3], dn: (l[3] - Math.min(...prev.map(x => x[2]))) / l[3], vw: (l[3] - vw) / l[3], turn: one ? (old[0] ? -1 : 1) : 0, px: l[3], atr};
}
/** Radar satırı: [yakınlık 0–1, ne eksik, hacim yazısı, tamam mı, yön] */
function dnRadRow(x: DnRad, s: any): [number, string, string, boolean, number] {
  const pc = (v: number) => '%' + nf(Math.abs(v) * 100, 1), near = (d: number, w: number) => 1 - Math.min(1, Math.max(0, d) / w), out: [number, string, string, boolean, number][] = [];
  if (s.brk) {const u = x.up <= x.dn, d = Math.min(x.up, x.dn); out.push([Math.min(1, x.vr / 6) * .5 + near(d, .03) * .5, d < 0 ? `${u ? 'zirveyi' : 'dibi'} aştı` : `${u ? 'zirveye' : 'dibe'} ${pc(d)}`, `${nf(x.vr, 1)} / 6 kat`, d < 0 && x.vr >= 6, u ? 1 : -1])}
  if (s.vwap && x.turn) {const d = -x.turn * x.vw; out.push([Math.min(1, x.vr / 2) * .5 + near(d, .015) * .5, d < 0 ? 'VWAP\'ı geçti' : `VWAP\'a ${pc(d)}`, `${nf(x.vr, 1)} / 2 kat`, d < 0 && x.vr >= 2, x.turn])}
  return out.sort((a, b) => +b[3] - +a[3] || b[0] - a[0])[0] || [0, 'şart oluşmadı', `${nf(x.vr, 1)} kat`, false, 0];
}
/** Şart tamam olsa bile bu coinde işlem açılmaz mı? Botun bakacağı engellerin ekranda bilinenleri ('' yoksa) */
function dnRadNo(c: string, side: number, x: DnRad): string {
  const A: any = S, H: any = A?.haber, r = dnR(), P: any[] = r?.positions || [], s = dnSet(), p = DN_SP[c];
  if ((A?.levr?.positions || []).some((p: any) => p.sym === c)) return 'Futures\'ta açık';
  if (banAll(kmSt()).includes(banKey(c))) return 'kara listede';
  if (H && H.mode !== 'uyari' && (H.bans || []).some((b: any) => b?.sym === c)) return 'haber yasağı';
  if (P.length >= 5) return 'yer yok: 5 işlem açık';
  if (side < 0 && !(kmSt()?.lev?.cross_ok) && (A?.gspotr?.positions || []).some((g: any) => g.sym === c)) return 'Global spot\'ta elde, kısa açılmaz';
  const lev = p?.lev ? Math.min(s.lev, Math.max(1, Math.floor(p.lev))) : s.lev, eq = +r?.equity || 0, free = Math.max(0, eq - P.reduce((a, q) => a + (+q.margin || 0) + (+q.pnl || 0), 0));
  if (x.atr > 0 && 4 * x.atr / x.px >= .8 / lev) return 'stop, tasfiyeye çok yakın';
  return p && eq > 0 && Math.floor(Math.min(eq / 5, free) * .97 * lev / x.px / p.ct / p.lot + 1e-9) * p.lot < p.min ? 'tutar çok küçük' : '';
}
function dnRadH(): string {
  const s = dnSet(); if (!s.brk && !s.vwap) return '';
  const P: any[] = dnR()?.positions || [], L = DN_COINS.filter(c => DN_RD.v[c]).map(c => ({c, r: dnRadRow(DN_RD.v[c], s)})).sort((a, b) => +b.r[3] - +a.r[3] || b.r[0] - a.r[0]);
  const left = Math.max(1, Math.ceil((9e5 - Date.now() % 9e5) / 6e4)), tv = dnTest({...s, vwap: true}, s.lev), can = s.brk || s.fund;
  return `<h2 class="mh">${ic('i-target')}Sinyal radarı<span class="hsum">karara ${left} dk</span></h2><div class="card dnrd">${L.length ? L.map(({c, r}) => {const o = P.some(p => p.sym === c), no = o ? '' : dnRadNo(c, r[4], DN_RD.v[c]);
    return `<div class="dnrr${r[3] && !o && !no ? ' hot' : ''}${no ? ' no' : ''}"><b>${DN_CN[c] || c}</b><span>${o ? 'işlem açık' : no || (r[3] ? 'şart tamam, kapanış bekleniyor' : r[1])}</span><em>${r[2]}</em><i class="dnrb"><u style="width:${(r[0] * 100).toFixed(0)}%"></u></i></div>`}).join('') : DN_RD.t && !DN_RD.busy ? `<div class="empty">${ic('i-target')}<div>Fiyatlar alınamadı</div></div>` : skRows(4)}
    <p class="dnn">Sağdaki sayı, son mumun hacminin normale göre katı; mum yeni açıldıysa düşük görünür. Bot 15 dakikada bir, mum kapanınca karar verir; bu ekran emir vermez.</p>
    ${s.vwap && !can ? '' : `<div class="dnvw"><span><b>${s.vwap ? 'VWAP açık' : 'VWAP kapalı'}</b><small>${s.vwap ? 'Bu kurallarla' : 'Açılırsa'} ${s.lev}× testte ${dnRng(tv)}; 90 günde paranın yarısını kaybetme olasılığı ${dnOdd(tv)}</small></span><button type="button" class="btn${DN_VARM ? ' kwarn' : ''}" data-dn="vwap"${DN_BUSY ? ' disabled' : ''}>${DN_VARM ? 'Onayla' : s.vwap ? 'VWAP\'ı kapat' : 'VWAP\'ı aç'}</button></div>`}</div>`;
}
/** Radarın mumları: Atılım ekranı açıkken 30 sn'de bir, yalnız herkese açık fiyat */
async function dnRadar() {
  const s = dnSet(); if (!DN_ON || document.hidden || !pw || DN_RD.busy || !s.on || (!s.brk && !s.vwap) || Date.now() - DN_RD.t < 30000) return;
  DN_RD.busy = true; const v: Record<string, DnRad> = {};
  await Promise.all(DN_COINS.map(async c => {try {
    if (!DN_SP[c]) tfetch(`https://www.okx.com/api/v5/public/instruments?instType=SWAP&instId=${c}-USDT-SWAP`, {}, 8000).then(r => r.json()).then(j => {const z = j?.data?.[0]; if (z && +z.ctVal > 0 && +z.lotSz > 0) DN_SP[c] = {ct: +z.ctVal, lot: +z.lotSz, min: +z.minSz, lev: +z.lever || 0}}).catch(() => {});
    const j = await tfetch(`https://www.okx.com/api/v5/market/candles?instId=${c}-USDT-SWAP&bar=15m&limit=110`, {cache: 'no-store'}, 8000).then(r => r.json());
    const x = dnRadCalc((j?.data || []).map((r: any) => [+r[0], +r[2], +r[3], +r[4], +r[7]]).filter((r: number[]) => r.every(isFinite)).reverse()); if (x) v[c] = x} catch (e) {}}));
  DN_RD.t = Date.now(); DN_RD.busy = false; DN_RD.v = v;
  if (DN_ON) dnDraw();
}
/** VWAP kuralını masa açıkken açar (iki dokunuş) ya da kapatır (tek dokunuş; riski azaltır). Yalnız vwap alanı değişir; açık işlemler kendi kuralıyla
 *  sürer. Tek kural VWAP ise kapatılmaz: kuralsız masa kapanmış sayılır */
async function dnVwap() {
  const s = dnSet(), on = !s.vwap; if (DN_BUSY || !s.on) return;
  if (on && !DN_VARM) {DN_VARM = 1; setTimeout(() => {DN_VARM = 0; if (DN_ON) dnDraw()}, 5000); dnDraw(); return}
  DN_VARM = 0; DN_BUSY = true; dnDraw(); let was = false;
  const ok = await cloudPatch((o, cloud) => {const d = (o as any).deneme, y = d?.on === true && (on || d.brk === true || d.fund === true); if (cloud) was = y; if (y) d.vwap = on}, 'Atılım masası');
  DN_BUSY = false;
  toast(!ok ? 'Kaydedilemedi, tekrar dene' : !was ? 'Masa kapalı olduğu için VWAP değişmedi' : on ? 'Kaydedildi: VWAP açık; bot sonraki mumda bakar' : 'Kaydedildi: VWAP kapalı', ok ? '' : patchWhy());
  dnDraw(); if (S) render();
}
function dnTopH(ed: boolean): string {
  const s = dnSet(), r = dnR(), [t, c] = dnSt(), b = dnBusy(r), hold = typeof stopAll === 'function' && stopAll() ? 'Hepsini durdurdun: bu masa da yeni işlem açmaz.' : (S as any)?.port?.hold ? ((S as any).port.alkac ? 'Al-kaç sınırı: bu masa da yeni işlem açmaz. Açık işlemler kurallarıyla sürer.' : 'Portföy freni devrede: bu masa da yeni işlem açmaz. Açık işlemler kurallarıyla sürer.') : '';
  const funded = +r?.funded || 0, lim = Math.min(funded * s.stop_pct / 100, funded * 0.95), left = Math.max(0, lim + (+r?.pnl || 0));
  let h = `<div class="card kmc k-e"><div class="kmh"><span class="kmi">${ic('i-flag')}</span><div class="kmt"><b>Atılım masası</b><small>OKX Global vadeli · ayrı bütçe, ayrı kaldıraç</small></div><em class="kst s-${c}"><i></i>${t}</em></div>`;
  h += dnGaugeH(b ? +r.equity || 0 : 0, b ? +r.funded || 0 : 0, lim, b ? +r.pnl || 0 : 0) + dnTilesH(r);
  if (b && lim > 0) h += `<p class="kmn">${ic('i-shield')}<span>Masanın durmasına kalan: <b>${U(left, 2)}</b> · ${s.lev}× izole</span></p>`;
  if (b && s.on && !r?.dead && +r.funded > 0 && +r.funded < (+s.budget || 0) - 0.5) h += `<p class="kmn">${ic('i-info')}<span>Bütçenin ${U(+r.funded, 2)} kadarı geldi; masa bu tutarla çalışıyor. Artırmak için kapatıp yeniden aç.</span></p>`;
  if (!b && ed) h += `<p class="kmn">${ic('i-info')}<span>Videodaki kesin kurallar bilinmiyor. Buradakiler, anlatılan üç giriş fikrinin bizim yorumumuz.</span></p>`;
  if (r?.dead) h += `<p class="kmn bad">${ic('i-stop')}<span>Durdu: ${escH(r.dead)}. Kalan para Global Fon hesabına döner. Yeniden açmak senin elinde.</span></p>`;
  else if (t === 'PARA BEKLİYOR') h += `<p class="kmn bad">${ic('i-wallet')}<span>Global Fon hesabında yeterli boş USDT yok. Para gelince kendiliğinden başlar; gelen para bu masaya ayrılır.</span></p>${dnGetH()}`;
  else if (t === 'BAŞLIYOR') h += `<p class="kmn">${ic('i-clock')}<span>Bot bütçeyi alıyor; birkaç saniye sürer.</span></p>`;
  else if (t === 'KAPANIYOR') h += `<p class="kmn">${ic('i-clock')}<span>İşlemler kapanıyor, kalan para Global Fon hesabına dönüyor.</span></p>`;
  if (r?.err && (b || s.on)) h += `<p class="kmn bad">${ic('i-info')}<span>${escH(typeof trErr === 'function' ? trErr(String(r.err)) : r.err)}</span></p>`;
  if (hold && s.on) h += `<p class="kmn bad">${ic('i-shield')}<span>${hold}</span></p>`;
  if (s.on && !r?.dead) h += `<button type="button" class="btn dnoff${DN_ARM ? ' kwarn' : ''}" data-dn="close"${DN_BUSY ? ' disabled' : ''}>${ic('i-power')}${DN_ARM ? 'Emin misin? Tekrar dokun' : 'Kapat ve parayı geri al'}</button>`;
  return h + '</div>' + dnCardH() + (s.on && !r?.dead ? dnRadH() : '') + (ed ? dnTestH() : '');
}
/** Simya'dan para getirme: yalnız Kasalar'ı Simya → OKX Global seçili açar; göndermek kullanıcının dokunuşudur */
const dnGetH = (): string => `<button type="button" class="btn dnget" data-dn="get">${ic('i-out')}Simya'dan getir: Kasalar'ı aç</button>`;
function dnTestH(): string {
  return `<div class="card kmc dnte"><div class="kmh"><span class="kmi a">${ic('i-info')}</span><div class="kmt"><b>Geçmiş testte kazandırmadı</b><small>1 Nisan – 24 Aralık 2026 · 7 kripto ve petrol</small></div></div>
    <div class="kmng dng">${DN_RULE.map(([, n, , , v]) => `<span class="kmtl"><small>${n}</small>${dnPc(v)}</span>`).join('')}</div>
    <p class="kmy">Gerçek fonlama ve her alım satımda %0,1 maliyetle, kaldıraçsız. Denenen 40 ayarın hepsi bu dönemde zarar etti. Yalnız kaybetmeyi göze aldığın parayla aç.</p></div>`;
}
function dnFormH(): string {
  const d = DN_D, X: any = (S as any)?.xfer || {}, tst = dnTest(d, d.lev), st = dnSt()[0];
  const lv = DN_LV, on = DN_RULE.filter(x => d[x[0]]);
  return `<h2 class="mh">${ic('i-gear')}Ayarlar<button class="mset" type="button" data-dn="def">${ic('i-refresh')}Varsayılan</button></h2><div class="card dnf">
    <div class="dnl"><b>Bütçe</b><span>Global Fon hesabından geçer; en fazla bunu kaybedersin</span></div>
    <div class="dna"><input class="inp" id="dnAmt" type="text" inputmode="decimal" autocomplete="off" maxlength="9" placeholder="en az ${dnMin(d.lev)}" aria-label="Bütçe"><em>USDT</em></div>
    ${X.g_fund != null ? `<p class="dnn">Fon hesabında boşta: <b>${U(Math.max(0, +X.g_fund), 2)}</b>${+X.g_fund < dnMin(d.lev) ? '<span> · önce masayı açabilirsin; gelen para ona ayrılır</span>' : ''}</p>` : ''}
    <div class="dnl"><b>Giriş kuralları</b><span>Birini ya da birkaçını seç; yüzde, geçmiş testin sonucu</span></div>
    <div class="lvt dnr">${DN_RULE.map(([k, n, i, c, v]) => `<button type="button" class="k-${c}${d[k] ? ' on' : ''}" data-dnr="${k}"><i>${ic(i)}</i><b>${n}</b><small>${dnPc(v)}</small></button>`).join('')}</div>
    ${on.map(x => `<p class="dnn"><b>${x[1]}:</b> <span>${x[5]}</span></p>`).join('')}
    <div class="dnl"><b>Kaldıraç</b><span>Altındaki yüzde, seçtiğin kurallarla testin sonucu</span></div>
    <div class="lvt">${lv.map(v => `<button type="button" data-dnl="${v}" class="${v === d.lev ? 'on' : ''}${v > 3 ? ' hi' : ''}"><b>${v}×</b><small>${tst ? dnPc(-dnTest(d, v)[0]) : '—'}</small></button>`).join('')}</div>
    ${tst ? `<p class="kmn${d.lev > 3 ? ' bad' : ''}">${ic('i-info')}<span>${d.lev}× testte sonuç: ${dnRng(tst)} (gerçek ücret – temkinli hesap); yolda en büyük düşüş ${dnTwo(tst[4], tst[5])}; 90 günde paranın yarısını kaybetme olasılığı ${dnOdd(tst)}</span></p>` : ''}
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
  return (n ? deskTrades('dnt', r.trades, 'lev', '', true) : '') + (f ? `<h2 class="mh">${ic('i-info')}Bot notları<span class="hsum">engel · bilgi · uyarı</span></h2><div class="card mfeed">${f}</div>` : '');
}
function dnLiveH(): string {
  const s = dnSet(), r = dnR() || {}, P: any[] = r.positions || [], rl = DN_RULE.filter(x => s[x[0]]).map(x => x[1]).join(' · ');
  return `<h2 class="mh">${ic('i-coins')}Açık pozisyonlar<span class="hsum ${cls(+r.upl || 0)}">${P.length} açık · ${sgnU(+r.upl || 0)}</span></h2>
    <div class="card list gpos">${P.length ? P.map(dnPosH).join('') : `<div class="empty">${ic('i-eye')}<div>Açık işlem yok; sinyal gelince açılır</div></div>`}</div>
    ${eqCard(r.equity_series, +r.funded || 0)}${dnTradesH()}
    <h2 class="mh">${ic('i-gear')}Ayarlar<span class="hsum">değiştirmek için önce kapat</span></h2>
    <div class="card"><div class="kmd"><span>Bütçe</span><b>${U(+s.budget || 0, 2)}</b></div><div class="kmd"><span>Kaldıraç</span><b>${s.lev}×</b></div><div class="kmd"><span>Giriş kuralları</span><b>${rl}</b></div>${r.fee != null ? `<div class="kmd"><span>OKX'in senden aldığı ücret</span><b>%${nf(+r.fee, 3)}</b></div>` : ''}<div class="kmd dnlast"><span>Zarar sınırı</span><b>%${s.stop_pct}</b></div></div>${dnTestH()}`;
}
async function dnSave(open: boolean) {
  if (DN_BUSY) return; const b = dnAmt(), X: any = (S as any)?.xfer || {}, d = DN_D;
  if (open) {
    if (!(b >= dnMin(d.lev))) {toast(`Bütçe en az ${dnMin(d.lev)} USDT olmalı`); return}
    if (!DN_RULE.some(x => d[x[0]])) {toast('En az bir giriş kuralı seç'); return}
  }
  if (b > 100000) {toast('Bütçe çok yüksek'); return}
  const v = {budget: b, lev: d.lev, stop_pct: d.stop_pct, brk: !!d.brk, vwap: !!d.vwap, fund: !!d.fund, ...(open ? {on: true, start: Date.now()} : {on: false})};
  DN_BUSY = true; dnDraw();
  const ok = await cloudPatch(o => {(o as any).deneme = {...DN_DEF, ...((o as any).deneme || {}), ...v}}, 'Atılım masası');
  DN_BUSY = false; if (ok) DN_D = null;
  toast(ok ? open ? X.g_fund != null && +X.g_fund < dnMin(d.lev) ? 'Atılım açıldı; para Global Fon hesabına gelince başlar' : X.g_fund != null && b > +X.g_fund + 0.005 ? `Atılım açıldı; başlangıç en çok ${U(Math.min(b, +X.g_fund), 2)}, kalanı para gelince tamamlanır` : 'Atılım masası açıldı; bot birkaç saniyede başlar' : 'Kaydedildi. Masa kapalı' : 'Kaydedilemedi, tekrar dene', ok ? '' : patchWhy());
  dnDraw(); if (S) render();
}
async function dnClose() {
  if (DN_BUSY) return;
  if ((dnR()?.positions || []).length && !DN_ARM) {DN_ARM = 1; setTimeout(() => {DN_ARM = 0; if (DN_ON) dnDraw()}, 5000); dnDraw(); return} // açık işlem piyasa fiyatından kapanır: ikinci dokunuş
  DN_ARM = 0; DN_BUSY = true; dnDraw();
  const ok = await cloudPatch(o => {(o as any).deneme = {...DN_DEF, ...((o as any).deneme || {}), on: false}}, 'Atılım masası');
  DN_BUSY = false; if (ok) DN_D = null;
  toast(ok ? 'Masa kapanıyor; kalan para Global Fon hesabına dönecek' : 'Kapatılamadı, tekrar dene', ok ? '' : patchWhy());
  dnDraw(); if (S) render();
}
function dnBind() {
  document.getElementById('closeDen').onclick = () => showDen(false);
  document.addEventListener('click', e => {
    const b = (e.target as HTMLElement).closest?.('[data-dn],[data-dnc],[data-dnr],[data-dnl],[data-dns]') as HTMLButtonElement; if (!b || b.disabled) return;
    const {dn, dnc, dnr, dnl, dns} = b.dataset;
    if (dnc) {DN_C = dnc; dnDraw(); dnCandles()} else if (dn === 'open') showDen(true); else if (dn === 'close') dnClose(); else if (dn === 'vwap') dnVwap(); else if (dn === 'get') {OF_RET = OF_OV = false; showDen(false); KV_FROM = 'm'; KV_TO = 'g'; showView('kasa')} else if (dn === 'save' || dn === 'go') dnSave(dn === 'go');
    else if (!DN_D) return;
    else if (dn === 'def') {const {lev, stop_pct, brk, vwap, fund} = DN_DEF; DN_D = {lev, stop_pct, brk, vwap, fund}; dnDraw()} // bütçeye dokunmaz
    else if (dnr) {DN_D[dnr] = !DN_D[dnr]; dnDraw()} else if (dnl) {DN_D.lev = +dnl; dnDraw()} else if (dns) {DN_D.stop_pct = +dns; dnDraw()}
  });
}
