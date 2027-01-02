/* ---------- Atılım masaları (alt sekmeler: Atılım = kripto, Hisse) ----------
 * Ayrı dosya (docs/deneme.js): app.js'teki ortak yardımcıları yalnız çalışırken kullanır (üst düzeyde app.js işlevi çağrılmaz).
 * Bir videoda anlatılan giriş fikirlerinin yorumu (bot/deneme.py): kendi bütçesi, kendi kaldıracı, kendi aç / kapa düğmesi.
 * Ayar: buluttaki şifreli ayarlarda "deneme"; kayıt: şifreli kutudaki "denr". Kapalı ve bütçesiz gelir; yalnız "Kaydet ve aç" ile başlar. */
const DN_DEF = {on: false, budget: 0, lev: 3, brk: true, vwap: false, fund: false, stop_pct: 50, start: 0, lev_auto: true}, DN_MIN = 15;
const dnMin = (lev?: number) => Math.max(DN_MIN, Math.round(DN_MIN * 3 / Math.max(1, +(lev || 3)) * 100) / 100);
const DN_LV = [1, 2, 3, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100];
/** Giriş kuralı: [ayar anahtarı, ad, simge, renk, açıklama] */
const DN_RULE: [string, string, string, string, string][] = [
  ['brk', 'Kırılım', 'i-bolt', 'v', 'Fiyat son 24 saatin en yükseğini ya da en düşüğünü 6 kat hacimle aşınca girer.'],
  ['fund', 'Fonlama', 'i-refresh', 't', 'Fonlama oranı üst üste 3 kez aynı işarette kalıp dönünce, yeni işaretin tersine girer.'],
  ['vwap', 'VWAP', 'i-chart', 'b', 'Fiyat günün hacimli ortalamasını 2 kat hacimle öbür yana geçince girer; stop fiyatı izler.']];
/** Tek satırlık risk notu: geçmiş ölçümün dürüst özeti (Atılım 2.374, Hisse 2.670 sinyal; 31.12.2026) */
const dnRiskH = (): string => `<p class="dnn">Risk notu: ${DNX === 'h' ? 'geçmiş ölçümde bu kurallar hisselerde hiçbir kaldıraçta ücretten sonra kâr bırakmadı; kaldıraç büyüdükçe kayıp büyüdü.' : 'geçmiş ölçümde bu kurallar 20×\'e kadar başa baş, daha yüksek ve otomatik kaldıraçta zararla sonuçlandı.'} Yalnız kaybetmeyi göze aldığın parayla çalıştır.</p>`;
let DN_ON = false, DN_D: any = null, DN_B = '', DN_BUSY = false, DN_ARM = 0, DN_T: any = 0;

/** 1.228.0 · Aynı ekran iki masayı da çizer. k: kripto (deneme / denr) · h: hisse (denemeh / denh); bottaki deneme.py ve deneme_h.py ile aynı adlar.
 *  DNX: ekranda açık olan masa. Başka ekranlar masayı açıkça yazar: dnR('k'), dnSt('h') … */
type DnK = 'k' | 'h';
const DN_M: Record<DnK, {set: string, rec: string, ak: string, nm: string, v: string, net: string, coins: string[], base: string}> = {
  k: {set: 'deneme', rec: 'denr', ak: 'atilim', nm: 'Atılım', v: 'fut', net: 'atilim', base: 'BTC', coins: ['BTC', 'ETH', 'SOL', 'HYPE', 'XRP', 'ZEC', 'DOGE', 'CL', 'BZ']},
  h: {set: 'denemeh', rec: 'denh', ak: 'ahis', nm: 'Hisse', v: 'viop', net: 'ahis', base: 'NVDA', coins: ['NVDA', 'TSM', 'AVGO', 'GOOGL', 'AAPL', 'MSFT', 'AMZN', 'META', 'TSLA', 'AMD', 'NFLX', 'COIN']}};
let DNX: DnK = 'k';
function dnSet(k: DnK = DNX): any {const d = kmSt()[DN_M[k].set]; return {...DN_DEF, ...(d && typeof d === 'object' ? d : {})}}
function dnR(k: DnK = DNX): any {const r = (S as any)?.[DN_M[k].rec]; return r && typeof r === 'object' ? r : null}
const dnBusy = (r: any): boolean => !!r && (+r.funded > 0 || (r.positions || []).length > 0 || !!r.mv);
/** Durum: [yazı, rozet sınıfı] */
function dnSt(k: DnK = DNX): [string, string] {
  const s = dnSet(k), r = dnR(k);
  if (r?.dead && s.on) return dnBusy(r) ? ['KAPANIYOR', 'run'] : ['DURDU', 'hold'];
  if (!s.on) return dnBusy(r) ? [(r.positions || []).length ? 'BİTİYOR' : 'KAPANIYOR', 'run'] : ['KAPALI', 'off']; // 1.259.0: kapatmak açık işlemi kapatmaz
  if (r?.on && r.gone) return ['MASA BOŞ', 'hold']; // parasının hepsi Kasalar'dan gönderildi
  if (r?.on && +r.funded > 0) return ['ÇALIŞIYOR', 'ok'];
  return r?.on && r.wait === 'nofund' ? ['PARA BEKLİYOR', 'hold'] : ['BAŞLIYOR', 'run'];
}
/** Masa boşta mı (ayarlar düzenlenebilir)? */
const dnEdit = (): boolean => ['KAPALI', 'DURDU'].includes(dnSt()[0]);
/** Sekme değişince (app.ts showView): '' = masa ekranı kapalı. Zamanlayıcılar yalnız ekran açıkken çalışır */
function dnView(v: string) {
  clearInterval(DN_T); const k: DnK | '' = v === 'fut' ? 'k' : v === 'viop' ? 'h' : ''; DN_ON = !!k; if (!k) return;
  if (k !== DNX) {DNX = k; DN_C = ''; DN_ARM = 0; DN_LARM = -1; DN_VARM = 0; DN_RD.t = 0; DN_K.t = 0; for (const id of ['denBody', 'denForm', 'denMore']) {const e = document.getElementById(id) as any; e.innerHTML = ''; e._h = undefined; e._m = null}}
  DN_D = null; dnDraw(); dnCandles(); dnRadar(); DN_T = setInterval(() => {dnCandles(); dnRadar()}, 2500);
}
function dnDirty(): boolean {
  if (!DN_D) return false; const s = dnSet();
  return ['lev', 'stop_pct', 'brk', 'vwap', 'fund', 'lev_auto'].some(k => DN_D[k] !== s[k]) || dnAmt() !== (+s.budget || 0);
}
const dnAmt = (): number => Math.max(0, Math.round((parseFloat(String(DN_B).replace(',', '.')) || 0) * 100) / 100);
function dnDraw() {
  const box = document.getElementById('denBody'), form = document.getElementById('denForm'), more = document.getElementById('denMore'); if (!box) return;
  if (!pw || (S?.strategies?.live as any)?.locked) {
    setH(box, lockCard()); (box as any)._m = null; setH(form, ''); setH(more, ''); return}
  const ed = dnEdit();
  if (!DN_D) {const s = dnSet(); DN_D = {lev: s.lev, stop_pct: s.stop_pct, brk: s.brk, vwap: s.vwap, fund: s.fund, lev_auto: s.lev_auto}; DN_B = +s.budget > 0 ? String(s.budget).replace('.', ',') : ''}
  morph(box, dnTopH(ed)); // yerinde günceller: basılan düğme yenilemede silinip basış kaybolmaz
  if (setH(form, ed ? dnFormH() : '')) {const i = document.getElementById('dnAmt') as HTMLInputElement; if (i) {i.value = DN_B; i.oninput = () => {DN_B = i.value; dnTag()}}}
  setH(more, ed ? dnTradesH() : dnLiveH());
  dnTag();
}
function dnTag() {const t = document.getElementById('dnTag'); if (t) t.hidden = !(dnEdit() && dnDirty())}
/** Kendiliğinden yenileme parmak ekrandayken beklenir: basılan düğme altından çekilirse basış kaybolur */
let DN_AT: any = 0;
function dnAuto() {
  if (!DN_ON) return; clearTimeout(DN_AT);
  if (Date.now() - lvDownAt < 8000) DN_AT = setTimeout(dnAuto, 250); else dnDraw();
}
/** Her veri yenilemesinde (app.ts render) */
function dnTick() {if (DN_ON) {dnAuto(); dnCandles()}}
/* 1.197.0 · Canlı görünüm: bakiye göstergesi, adımlı canlı grafik, çubuklu son işlemler (yalnız ekran; emir ve kural yolu değişmez) */
let DN_C = '';
const DN_K: {c: string, t: number, rows: number[][], busy: string, err: boolean} = {c: '', t: 0, rows: [], busy: '', err: false};
/** Canlı kart: açık işlem varsa onun, yoksa BTC'nin grafiği (OKX Global vadeli); altında işlemin adımları */
function dnCardH(): string {
  const r = dnR(), P: any[] = r?.positions || [], p = P.find(x => x.sym === DN_C) || P[0], c = p ? p.sym : DN_M[DNX].base, st = dnSt()[0];
  const on = !!r?.on && !r?.dead && +r?.funded > 0, wait = on && !(typeof stopAll === 'function' && stopAll()) && !(S as any)?.port?.hold;
  const at = p ? (p.closing ? 3 : 2) : wait ? 0 : -1;
  const ok = DN_K.c === c && DN_K.rows.length > 1, rows = ok ? DN_K.rows.map(x => x.slice()) : [];
  const steps = ['Tara', 'Giriş', 'Bekle', 'Çıkış'].map((n, i) => `<span class="${i < at ? 'ok' : i === at ? 'now' : ''}"><i>${i < at ? ic('i-check') : ''}</i>${n}</span>`).join('');
  const pick = P.length > 1 ? `<div class="dnpk">${P.map(x => `<button type="button" data-dnc="${escH(x.sym)}" class="${x.sym === c ? 'on' : ''}">${escH(x.sym)}</button>`).join('')}</div>` : '';
  const mk: [number, string, string][] = p ? [[+p.entry, 'Giriş', '#3B6FD8'], [+p.stop, 'Stop', '#C9473F'], ...(p.tp != null ? [[+p.tp, 'Hedef', '#178A5B'] as [number, string, string]] : [])] : [];
  const say = p ? escH(rsn(p.why)) : wait ? 'Sinyal aranıyor' : on ? 'Yeni işlem durduruldu' : st === 'KAPALI' ? 'Masa kapalı; işlem açmaz' : st === 'DURDU' ? 'Masa durdu; işlem açmaz' : 'Masa hazırlanıyor';
  return `<h2 class="mh">${ic('i-chart')}Canlı<span class="hsum">OKX Global vadeli · ${akDk()} dk</span></h2><div class="card dnlv">${pick}
    <div class="dnlh">${cico(c + '-USDT')}<div class="dnlt"><b>${escH(c)}</b><small>${p ? `${ago(p.ts)} açıldı` : 'yalnız piyasa fiyatı'}</small></div>${p ? `<em class="${p.side === 'UZUN' ? 'up' : 'dn'}">${p.side} ${p.lev}×</em>` : ''}</div>
    ${ok ? coinSvg(rows, mk) : DN_K.err && DN_K.c === c ? `<div class="empty">${ic('i-chart')}<div>Grafik verisi alınamadı</div></div>` : skChart()}
    <div class="dnst">${steps}</div>
    <div class="dnlf"><span>${say}</span>${p ? `<b class="${cls(+p.pnl)}"><small>şu anki kâr/zarar</small>${sgnU(+p.pnl || 0)}</b>` : ''}</div></div>`;
}
/** Grafiğin mumları: ekran açıkken 10 sn'de bir, yalnız herkese açık fiyat */
async function dnCandles() {
  if (!DN_ON || document.hidden || !pw) return;
  const P: any[] = dnR()?.positions || [], c = (P.find(x => x.sym === DN_C) || P[0])?.sym || DN_M[DNX].base;
  if (DN_K.busy === c || (DN_K.c === c && Date.now() - DN_K.t < 10000)) return;
  DN_K.busy = c;
  let rows: number[][] = [];
  try {const j = await tfetch(`https://www.okx.com/api/v5/market/candles?instId=${encodeURIComponent(c)}-USDT-SWAP&bar=${akDk()}m&limit=60`, {cache: 'no-store'}, 6000).then(r => r.json());
    rows = (j?.data || []).map((x: any) => [+x[0], +x[1], +x[2], +x[3], +x[4], +x[5]]).filter((x: number[]) => x.every(isFinite)).reverse()} catch (e) {}
  if (DN_K.busy !== c) return; // bu arada başka coin seçildi
  DN_K.busy = '';
  const same = DN_K.c === c; DN_K.t = Date.now(); DN_K.c = c;
  if (rows.length > 1) {DN_K.rows = rows; DN_K.err = false} else {DN_K.err = true; if (!same || Date.now() - (DN_K.rows[DN_K.rows.length - 1]?.[0] || 0) > 1800_000) DN_K.rows = []} // bayat grafik canlı diye durmasın
  dnAuto();
}
/* 1.209.0 · Sinyal radarı (YALNIZ EKRAN): botun izlediği coinler sinyale ne kadar yakın. Hesap bot/deneme.py calc + signals ile aynı tanım
   (test: tools/test_radar.py); burada oluşmakta olan mumla yapılır. Kararı bot, mum kapanınca kendi verisiyle verir. */
const DN_CN: Record<string, string> = {CL: 'Petrol (CL)', BZ: 'Brent (BZ)'};
/** Onay pencerelerindeki fiyat: ucuz coinde sıfıra yuvarlanmaz */
const dnPf = (v: number): string => nf(v, v >= 100 ? 2 : Math.max(4, Math.min(14, 3 - Math.floor(Math.log10(v || 1)))));
/** Karar mumu (dakika) → kanal: kaç mum (bot: deneme.PEN) */
const DN_PEN: Record<number, number> = {15: 96, 5: 288};
type DnRad = {vr: number, up: number, dn: number, vw: number, turn: number, px: number, atr: number};
/** Sözleşme bilgisi (herkese açık; oturumda bir kez): en küçük işlem ve en yüksek kaldıraç */
const DN_SP: Record<string, {ct: number, lot: number, min: number, lev: number}> = {};
const DN_RD: {t: number, busy: boolean, v: Record<string, DnRad>} = {t: 0, busy: false, v: {}};
let DN_VARM = 0;
/** Geniş liste (bot/genis.py): [sembol, en yüksek kaldıraç, sözleşme, miktar adımı, en az miktar, bot kendisi de açar mı]. Hepsi elle açılır */
const dnWide = (k: DnK = DNX): any[] => (dnR(k)?.wide || []).filter((w: any) => Array.isArray(w) && w[0] && !DN_M[k].coins.includes(w[0]));
const dnOwn = (c: string, k: DnK = DNX): boolean => DN_M[k].coins.includes(c);
/** Botun kendiliğinden işlem açtığı semboller: ölçülen liste + Ayarlar › Genel'deki ek sayısı kadarı */
const dnOto = (k: DnK = DNX): string[] => [...DN_M[k].coins, ...dnWide(k).filter(w => w[5]).map(w => String(w[0]))];
/** Radarın sembolleri: masanın ölçülen listesi, açık işlemler, geniş liste */
const dnSyms = (k: DnK = DNX): string[] => [...new Set([...DN_M[k].coins, ...(dnR(k)?.positions || []).map((p: any) => String(p.sym)), ...dnWide(k).map(w => w[0])])];
/** Sözleşme bilgisi: eklenenlerde bottan gelir (kaldıraç botun sınırıyla), masanın ölçülen listesinde borsadan okunur */
function dnSp(c: string): {ct: number, lot: number, min: number, lev: number} | undefined {
  const w = dnOwn(c) ? null : dnWide().find(x => x[0] === c); return w ? {lev: +w[1], ct: +w[2], lot: +w[3], min: +w[4]} : DN_SP[c];
}
/** Mumlar [an, yüksek, düşük, kapanış, USDT hacmi] eskiden yeniye → hacim katı, zirveye / dibe uzaklık (oran; aşıldıysa ≤ 0), VWAP'a uzaklık, dönüş yönü (0: şartı yok) */
function dnRadCalc(k: number[][], dk = 15): DnRad | null {
  const n = DN_PEN[dk], w = 180 / dk; if (k.length < n + 2) return null;
  const l = k[k.length - 1], prev = k.slice(-n - 1, -1), m = prev.reduce((a, x) => a + x[4], 0) / n, day = Math.floor(l[0] / 864e5), side: boolean[] = [];
  let pv = 0, v = 0, vw = l[3], atr = 0, pc = k[0][3];
  k.forEach((x, i) => {const tr = Math.max(x[1] - x[2], Math.abs(x[1] - pc), Math.abs(x[2] - pc)); atr = i ? atr + 2 / 15 * (tr - atr) : tr; pc = x[3]});
  for (const x of k) if (Math.floor(x[0] / 864e5) === day) {pv += (x[1] + x[2] + x[3]) / 3 * x[4]; v += x[4]; vw = v > 0 ? pv / v : x[3]; side.push(x[3] > vw)}
  const old = side.slice(-w - 1, -1), one = old.length === w && old.every(x => x === old[0]);
  return {vr: m > 0 ? l[4] / m : 0, up: (Math.max(...prev.map(x => x[1])) - l[3]) / l[3], dn: (l[3] - Math.min(...prev.map(x => x[2]))) / l[3], vw: (l[3] - vw) / l[3], turn: one ? (old[0] ? -1 : 1) : 0, px: l[3], atr: atr * Math.sqrt(15 / dk)};
}
/** Radar satırı: [yakınlık 0–1, ne eksik, hacim yazısı, tamam mı, yön] */
function dnRadRow(x: DnRad, s: any): [number, string, string, boolean, number] {
  const pc = (v: number) => '%' + nf(Math.abs(v) * 100, 1), near = (d: number, w: number) => 1 - Math.min(1, Math.max(0, d) / w), out: [number, string, string, boolean, number][] = [];
  if (s.brk) {const u = x.up <= x.dn, d = Math.min(x.up, x.dn); out.push([Math.min(1, x.vr / 6) * .5 + near(d, .03) * .5, d < 0 ? `${u ? 'zirveyi' : 'dibi'} aştı` : `${u ? 'zirveye' : 'dibe'} ${pc(d)}`, `${nf(x.vr, 1)}/6`, d < 0 && x.vr >= 6, u ? 1 : -1])}
  if (s.vwap && x.turn) {const d = -x.turn * x.vw; out.push([Math.min(1, x.vr / 2) * .5 + near(d, .015) * .5, d < 0 ? 'VWAP\'ı geçti' : `VWAP\'a ${pc(d)}`, `${nf(x.vr, 1)}/2`, d < 0 && x.vr >= 2, x.turn])}
  return out.sort((a, b) => +b[3] - +a[3] || b[0] - a[0])[0] || [0, 'şart oluşmadı', `${nf(x.vr, 1)} kat`, false, 0];
}
/** Şart tamam olsa bile bu coinde işlem açılmaz mı? Botun bakacağı engellerin ekranda bilinenleri ('' yoksa) */
function dnRadNo(c: string, side: number, x: DnRad): string {
  const A: any = S, H: any = A?.haber, r = dnR(), P: any[] = r?.positions || [], s = dnSet(), p = dnSp(c);
  if (DNX === 'h' && hsShut()) return hsHoliday() ? 'ABD borsası tatilde' : 'ABD borsası kapalı';
  if (banAll(kmSt()).includes(banKey(c))) return 'kara listede';
  if (H && H.mode !== 'uyari' && (H.bans || []).some((b: any) => b?.sym === c)) return 'haber yasağı';
  if (P.length >= 5) return 'yer yok: 5 işlem açık';
  const held = (A?.gspotr?.positions || []).some((g: any) => g.sym === c) || (A?.strategies?.live?.positions || []).some((g: any) => String(g.sym || g.inst || '').split('-')[0] === c);
  if (side < 0 && held) return 'Spot\'ta elde, kısa açılmaz';
  const eq = +r?.equity || 0, free = Math.max(0, eq - P.reduce((a, q) => a + (+q.margin || 0) + (+q.pnl || 0), 0));
  const sl = +(((A?.alkac?.rules || {})[DN_M[DNX].ak] || {}).sl || 0.022);
  const lev = dnLevFor(s, x.px > 0 ? x.atr / x.px : 0, p?.lev || 0, true, sl);
  if (sl > 0 && dnSl(lev, sl) >= .8 / lev) return 'stop, tasfiyeye çok yakın';
  return p && eq > 0 && Math.floor(Math.min(eq / 5, free) * .97 / (lev > DN_HI ? 1 + .0012 * lev : 1) * lev / x.px / p.ct / p.lot + 1e-9) * p.lot < p.min ? 'tutar çok küçük' : '';
}
function dnRadH(): string {
  const s = dnSet(); if (!s.brk && !s.vwap) return '';
  const P: any[] = dnR()?.positions || [], can = s.brk || s.fund, para = +dnR()?.funded > 0, oto = dnOto(), ayri = dnSyms().some(c => !oto.includes(c)), L: RdRow[] = dnSyms().filter(c => DN_RD.v[c]).map(c => {
    const own = dnOwn(c), bot = oto.includes(c), x = DN_RD.v[c], r = dnRadRow(x, own ? s : {brk: s.brk}), op = P.find(p => p.sym === c), both = op ? '' : dnRadNo(c, 1, x), kn = op ? '' : dnRadNo(c, -1, x), no = both || (r[4] < 0 ? kn : ''), pr = r[3] ? 1 : Math.min(.99, r[0]);
    const lv = op ? op.lev : s.lev_auto && dnSp(c)?.lev ? dnCoinLev(c, x) : 0;
    return {ad: escH(DN_CN[c] || c), ek: (lv ? lv + '×' : '') + (bot && ayri ? ic('i-spark') : ''), pr, st: op ? 'open' : both ? 'no' : rdSt(r[3], pr), say: no || (r[3] ? bot ? 'mum kapanışı bekleniyor' : 'bot açmaz, elle açabilirsin' : `${r[1]} · hacim ${r[2]}`),
      btn: op || both || !para ? '' : (kn ? [1] : [1, -1]).map(d => `<button type="button" class="ladd" data-dnopen="${escH(c)}" data-sd="${d}">${d > 0 ? 'UZUN' : 'KISA'}</button>`).join('')}}).sort((a, b) => b.pr - a.pr);
  return rdCard(DNX, L, akLeft(), DN_RD.t && !DN_RD.busy ? `<div class="empty">${ic('i-target')}<div>Fiyatlar alınamadı</div></div>` : skRows(4),
    `${para ? '' : `<p class="mnote">${ic('i-wallet')}Masada henüz para yok: bütçe gelince UZUN ve KISA burada görünür.</p>`}<p class="dnn">Yüzde, sinyale yakınlıktır: fiyatın kırılıma uzaklığı ve hacim; yeni mumda hacim düşük başlar. Bot ${akDk()} dakikada bir, mum kapanınca karar verir; çıkış anlık fiyatladır. UZUN ya da KISA önce onay penceresini açar.</p>${ayri ? `<p class="dnn">${ic('i-spark')}<span>İşaretli ${oto.length} ${DNX === 'h' ? 'hissede' : 'coinde'} bot kendisi de işlem açar. Öbürlerini yalnız sen açarsın; stop, hedef ve kademeyi yine bot yönetir. Sayı Ayarlar › Genel'de.</span></p>` : ''}
    ${s.vwap && !can ? '' : `<div class="dnvw"><span><b>${s.vwap ? 'VWAP açık' : 'VWAP kapalı'}</b><small>${s.vwap ? 'Fiyat günün hacimli ortalamasını geçince de girer; işlem sayısı artar' : 'Açılırsa fiyat günün hacimli ortalamasını geçince de girer; geçmişte kırılımdan daha çok kaybettirdi'}</small></span><button type="button" class="btn${DN_VARM ? ' kwarn' : ''}" data-dn="vwap"${DN_BUSY ? ' disabled' : ''}>${DN_VARM ? 'Onayla' : s.vwap ? 'VWAP\'ı kapat' : 'VWAP\'ı aç'}</button></div>`}`);
}
/** Radarın mumları: ekran açıkken 30 sn'de bir, yalnız herkese açık fiyat. İlk okumada kanal kadar mum, sonra yalnız son 3 mum (veri ve istek az kalsın);
 *  aynı anda en çok 4 istek. 2 dakikadan uzun okunamayan sembol listeden düşer, bayat yakınlık görünmez */
const DN_RW: Record<string, {t: number, k: number[][], dk: number}> = {};
async function dnRow(c: string): Promise<void> {
  const dk = akDk(), N = Math.min(300, DN_PEN[dk] + 14);
  const get = async (n: number): Promise<number[][]> => {const j = await tfetch(`https://www.okx.com/api/v5/market/candles?instId=${encodeURIComponent(c)}-USDT-SWAP&bar=${dk}m&limit=${n}`, {cache: 'no-store'}, 8000).then(r => r.json());
    return (j?.data || []).map((r: any) => [+r[0], +r[2], +r[3], +r[4], +r[7]]).filter((r: number[]) => r.every(isFinite)).reverse()};
  try {
    const o = DN_RW[c]; let k: number[][] = [];
    if (o && o.dk === dk && o.k.length >= DN_PEN[dk] + 2 && Date.now() - o.k[o.k.length - 1][0] < dk * 18e4) {const n = await get(3); if (n.length && n[0][0] <= o.k[o.k.length - 1][0]) k = [...o.k.filter(r => r[0] < n[0][0]), ...n].slice(-N)}
    if (!k.length) k = await get(N);
    if (k.length) DN_RW[c] = {t: Date.now(), k, dk};
  } catch (e) {}
}
async function dnRadar() {
  const s = dnSet(); if (!DN_ON || document.hidden || !pw || DN_RD.busy || !s.on || (!s.brk && !s.vwap) || Date.now() - DN_RD.t < 30000) return;
  DN_RD.busy = true; const me = DNX, all = dnSyms(me), put = () => {try {const v: Record<string, DnRad> = {};
    for (const c of all) {const o = DN_RW[c], x = o && o.dk === akDk() && Date.now() - o.t < 12e4 ? dnRadCalc(o.k, o.dk) : null; if (x) v[c] = x} if (me === DNX) {DN_RD.v = v; dnAuto()}} catch (e) {}};
  for (const c of DN_M[me].coins) if (!DN_SP[c]) tfetch(`https://www.okx.com/api/v5/public/instruments?instType=SWAP&instId=${c}-USDT-SWAP`, {}, 8000).then(r => r.json()).then(j => {const z = j?.data?.[0]; if (z && +z.ctVal > 0 && +z.lotSz > 0) DN_SP[c] = {ct: +z.ctVal, lot: +z.lotSz, min: +z.minSz, lev: +z.lever || 0}}).catch(() => {});
  const q = all.slice(), n = DN_M[me].coins.length; let done = 0;
  try {await Promise.all(Array.from({length: 4}, async () => {for (let c = q.shift(); c; c = q.shift()) {if (me !== DNX || !DN_ON) return; const t0 = Date.now(); await dnRow(c); if (++done === n && all.length > n) put(); const w = 250 - Date.now() + t0; if (w > 0 && q.length) await new Promise(r => setTimeout(r, w))}})); // masanın kendi listesi gelince hemen görünür; 2 sn'de en çok 32 istek (OKX sınırı 40)
  } finally {DN_RD.busy = false}
  if (me !== DNX || done < all.length) return; DN_RD.t = Date.now(); put(); // yarıda kaldıysa ekran açılınca kalanı hemen okunur
}
/** VWAP kuralını masa açıkken açar (iki dokunuş) ya da kapatır (tek dokunuş; riski azaltır). Yalnız vwap alanı değişir; açık işlemler kendi kuralıyla
 *  sürer. Tek kural VWAP ise kapatılmaz: kuralsız masa kapanmış sayılır */
async function dnVwap() {
  const s = dnSet(), on = !s.vwap; if (DN_BUSY || !s.on) return;
  if (on && !DN_VARM) {DN_VARM = 1; setTimeout(() => {DN_VARM = 0; if (DN_ON) dnDraw()}, 5000); dnDraw(); return}
  DN_VARM = 0; DN_BUSY = true; dnDraw(); let was = false; const me = DN_M[DNX];
  const ok = await cloudPatch((o, cloud) => {const d = (o as any)[me.set], y = d?.on === true && (on || d.brk === true || d.fund === true); if (cloud) was = y; if (y) d.vwap = on}, me.nm + ' masası');
  DN_BUSY = false;
  toast(!ok ? 'Kaydedilemedi, tekrar dene' : !was ? 'Masa kapalı olduğu için VWAP değişmedi' : on ? 'Kaydedildi: VWAP açık; bot sonraki mumda bakar' : 'Kaydedildi: VWAP kapalı', ok ? '' : patchWhy());
  dnDraw(); if (S) render();
}
/** 20× üstünün kısa uyarısı */
const dnHiH = (lev: number): string => `<p class="kmn bad">${ic('i-info')}<span>${lev}×: fiyat yaklaşık %${nf((1 / lev - (lev <= 50 ? .0065 : .004)) * 100, 1)} ters giderse borsa pozisyonu siler. Zarar durdur bu yüzden %${dnSlS(lev)} uzağa kurulur; küçük dalgalanmada sık çalışır.</span></p>${lev > 50 ? `<p class="dnn">OKX sınırı daha düşük olan coin kendi sınırıyla açılır: DOGE ve HYPE 50×, ZEC 70×.</p>` : ''}`;
/** Seçilebilen kaldıraçlar: hisselerde OKX sınırı en çok 50× (çoğunda 20×) */
const dnLvs = (): number[] => DNX === 'h' ? DN_LV.filter(v => v <= 50) : DN_LV;
/** Otomatik kaldıraç düğmesi (formda ve çalışan masada aynı) */
const dnAutoB = (on: boolean, at: string): string => `<button type="button" ${at} class="dnau dnlev-auto${on ? ' on' : ''}"${DN_BUSY ? ' disabled' : ''}><i>${ic('i-spark')}</i><span><b>Otomatik</b><small>${DNX === 'h' ? 'Bot her hisseye uygun kaldıracı seçer; hissenin OKX sınırı geçilmez <span class="nw1">(çoğu 20×, bazıları 50×)</span>' : 'Bot her coine uygun kaldıracı seçer: sakin coin yüksek, oynak coin düşük <span class="nw1">(10× – 100×)</span>'}</small></span>${on ? ic('i-check') : ''}</button>`;
/** Masa çalışırken kaldıraç: yalnız bundan sonra açılacak işlemler; açık işlemlere dokunmaz. 0 = otomatik, -1 = seçim yok */
let DN_LARM = -1, DN_LT: any = 0;
function dnLevH(s: any): string {
  const arm = DN_LARM >= 0, cur = dnL(s), a = arm ? DN_LARM : cur, ad = (v: number) => v ? v + '×' : 'otomatik';
  return `<h2 class="mh">${ic('i-bolt')}Kaldıraç<span class="hsum">yeni işlemler ${ad(cur)}</span></h2><div class="card dnkx dnlev-panel">
    <div class="dnlev-auto-wrap">${dnAutoB(!a, 'data-dnlv="0"')}</div>
    <div class="dnlev-label"><span>Elle seç</span><small>${arm ? 'alttaki düğmeyle onayla' : 'yalnız yeni işlemlere uygulanır'}</small></div>
    <div class="lvt lv${DNX === 'h' ? 3 : 4} dnlev-grid">${dnLvs().map(v => {const tier = v <= 5 ? 'low' : v <= 30 ? 'mid' : v <= 70 ? 'high' : 'max'; return `<button type="button" data-dnlv="${v}" class="dnlev-opt ${tier}${v === a ? ' on' : ''}"${DN_BUSY ? ' disabled' : ''}><b>${v}×</b><small>stop %${dnSlS(v)}</small></button>`}).join('')}</div>
    ${a > DN_HI ? `<div class="dnlev-warning">${dnHiH(a)}</div>` : ''}${arm ? `<button type="button" class="btn kwarn dnlgo" data-dnlv="${a}" data-ok="1">${ic('i-check')}Yeni işlemler ${ad(a)} olsun</button>` : ''}
    <div class="dnlev-risk">${dnRiskH()}</div>
    <p class="dnn dnlev-foot">${a ? 'Bu seçim yalnız yeni açılacak işlemlere uygulanır. Açık pozisyonlar kendi kaldıraçlarıyla devam eder.' : 'Otomatik seçim açık. Bir sayı seçersen otomatik mod kapanır ve yeni işlemlerde seçtiğin kaldıraç kullanılır.'}</p></div>`;
}
async function dnLevSet(v: number, go: boolean) {
  const s = dnSet(); if (DN_BUSY || !s.on || v && !DN_LV.includes(v)) return; clearTimeout(DN_LT);
  if (v && (+dnR()?.funded || +s.budget || 0) < dnMin(v)) {toast(`${v}× için bütçe en az ${dnMin(v)} USDT olmalı`); return}
  if (!go) {DN_LARM = v === dnL(s) ? -1 : v; DN_LT = setTimeout(() => {DN_LARM = -1; if (DN_ON) dnDraw()}, 15000); dnDraw(); return}
  if (DN_LARM !== v) return;
  DN_BUSY = true; dnDraw(); let was = false; const me = DN_M[DNX];
  const ok = await cloudPatch((o, cloud) => {const d = (o as any)[me.set], y = d?.on === true; if (cloud) was = y; if (y) {d.lev_auto = !v; if (v) d.lev = v}}, me.nm + ' masası');
  DN_BUSY = false; DN_LARM = -1;
  toast(!ok ? 'Kaydedilemedi, tekrar dene' : !was ? 'Masa kapalı olduğu için kaldıraç değişmedi' : v ? `Kaydedildi: yeni işlemler ${v}×` : 'Kaydedildi: kaldıracı bot seçer', ok ? '' : patchWhy());
  dnDraw(); if (S) render();
}
function dnTopH(ed: boolean): string {
  const s = dnSet(), r = dnR(), [t, c] = dnSt(), b = dnBusy(r), hold = typeof stopAll === 'function' && stopAll() ? 'Hepsini durdurdun: bu masa da yeni işlem açmaz.' : (S as any)?.port?.hold ? ((S as any).port.alkac ? 'Açık işlem sınırı doldu: bu masa da yeni işlem açmaz. Açık işlemler kurallarıyla sürer.' : 'Portföy freni devrede: bu masa da yeni işlem açmaz. Açık işlemler kurallarıyla sürer.') : '';
  const funded = +r?.funded || 0, eq = b ? +r.equity || 0 : 0, pnl = b ? deskNet(DN_M[DNX].net) || +r.pnl || 0 : 0, lim = +r?.lim > 0 ? +r.lim : Math.min(funded * s.stop_pct / 100, funded * 0.95), left = Math.max(0, lim + (+r?.pnl || 0));
  const hero = typeof deskHero === 'function' ? deskHero('Masa', eq, `<span class="nw1">bütçe ${U(funded, 2)}</span>${b && funded > 0 ? ` · <span class="nw1">bu açılışta ${sgnU(+r?.pnl || 0)}</span>` : ''}`, pnl, funded, left, lim,
    [['Pozisyon', String((r?.positions || []).length)], ['İşlem', String(+r?.closed || 0)], ['Kazanma', r?.win_rate == null ? '—' : '%' + r.win_rate], ['Kaldıraç', s.lev_auto ? 'Oto' : s.lev + 'x']], 'toplam') : '';
  let h = `<h2 class="mh">${ic(DNX === 'h' ? 'i-trend' : 'i-flag')}${DN_M[DNX].nm}<span class="hsum"><em class="rbadge">GERÇEK</em>OKX Global</span><em class="kst s-${c}"><i></i>${t}</em></h2><div class="card mdesk lvh">${hero}`;
  if (b && s.on && !r?.dead && +r.funded > 0 && +r.funded < (+s.budget || 0) - 0.5) h += `<p class="mnote">${ic('i-info')}Masa ${U(+r.funded, 2)} ile çalışıyor; ayardaki bütçe ${U(+s.budget, 2)}. Tamamlamak için kapatıp yeniden aç.</p>`;
  if (r?.dead) h += `<p class="mnote" data-al="1">${ic('i-stop')}Durdu: ${escH(r.dead)}. Kalan para Global Fon hesabına döner. Yeniden açmak senin elinde.</p>`;
  else if (t === 'PARA BEKLİYOR') h += `<p class="mnote" data-al="1">${ic('i-wallet')}Global Fon hesabında yeterli boş USDT yok. Para gelince kendiliğinden başlar; gelen para bu masaya ayrılır.</p>${dnGetH()}`;
  else if (t === 'BAŞLIYOR') h += `<p class="mnote">${ic('i-clock')}Bot bütçeyi alıyor; birkaç saniye sürer.</p>`;
  else if (t === 'KAPANIYOR') h += `<p class="mnote">${ic('i-clock')}Kalan para Global Fon hesabına dönüyor.</p>`;
  else if (t === 'BİTİYOR') h += `<p class="mnote">${ic('i-clock')}Masa kapalı, yeni işlem açmaz. Açık işlemler kendi stop ve hedefiyle biter, boşalan para Global Fon hesabına döner.</p>`;
  else if (t === 'MASA BOŞ') h += `<p class="mnote" data-al="1">${ic('i-wallet')}Masanın parasını Kasalar'dan gönderdin. Yeniden açınca bütçe Global Fon hesabından dolar.</p>`;
  if (r?.err && (b || s.on)) h += `<p class="mnote" data-al="1">${ic('i-info')}${escH(typeof trErr === 'function' ? trErr(String(r.err)) : r.err)}</p>`;
  if (hold && s.on) h += `<p class="mnote" data-al="1">${ic('i-shield')}${hold}</p>`;
  const np = (r?.positions || []).length;
  if (t === 'BİTİYOR' || t === 'MASA BOŞ') h += `<button type="button" class="btn dnoff${DN_ARM ? ' kwarn' : ''}" data-dn="reopen"${DN_BUSY ? ' disabled' : ''}>${ic('i-power')}${DN_ARM ? `Bütçe ${U(+s.budget || 0, 2)}: tekrar dokun` : 'Yeniden aç'}</button>`;
  if (s.on && !r?.dead && t !== 'MASA BOŞ') h += `<button type="button" class="btn dnoff" data-dn="close"${DN_BUSY ? ' disabled' : ''}>${ic('i-power')}${np ? 'Kapat: yeni işlem açmasın' : 'Kapat ve parayı geri al'}</button>${np ? `<p class="mnote">${ic('i-info')}Kapatınca ${np} açık işlem kapanmaz; kendi stop ve hedefiyle biter.</p>` : ''}`;
  return h + '</div>' + (typeof jobCard === 'function' ? jobCard(DN_M[DNX].set) : '') + dnCardH() + (s.on && !r?.dead ? dnRadH() : '');
}
/** Simya'dan para getirme: yalnız Kasalar'ı Simya → OKX Global seçili açar; göndermek kullanıcının dokunuşudur */
const dnGetH = (): string => `<button type="button" class="btn dnget" data-dn="get">${ic('i-out')}Simya'dan getir: Kasalar'ı aç</button>`;
function dnFormH(): string {
  const d = DN_D, X: any = (S as any)?.xfer || {}, st = dnSt()[0];
  const lv = dnLvs(), on = DN_RULE.filter(x => d[x[0]]);
  return `<h2 class="mh">${ic('i-gear')}Ayarlar<button class="mset" type="button" data-dn="def">${ic('i-refresh')}Varsayılan</button></h2><div class="card dnf">
    <div class="dnl"><b>Bütçe</b><span>Global Fon hesabından geçer; en fazla bunu kaybedersin</span></div>
    <div class="dna"><input class="inp" id="dnAmt" type="text" inputmode="decimal" autocomplete="off" maxlength="9" placeholder="en az ${dnMin(d.lev_auto ? 3 : d.lev)}" aria-label="Bütçe"><em>USDT</em></div>
    ${X.g_fund != null ? `<p class="dnn">Fon hesabında boşta: <b>${U(Math.max(0, +X.g_fund), 2)}</b>${+X.g_fund < dnMin(d.lev_auto ? 3 : d.lev) ? '<span> · önce masayı açabilirsin; gelen para ona ayrılır</span>' : ''}</p>` : ''}
    <div class="dnl"><b>Giriş kuralları</b><span>Çıkış: ${dnEnd(dnL(d))}</span></div>
    <div class="lvt dnr">${DN_RULE.map(([k, n, i, c]) => `<button type="button" class="k-${c}${d[k] ? ' on' : ''}" data-dnr="${k}"><i>${ic(i)}</i><b>${n}</b></button>`).join('')}</div>
    ${on.map(x => `<p class="dnn"><b>${x[1]}:</b> <span>${x[4]}</span></p>`).join('')}
    <div class="dnl"><b>Kaldıraç</b><span>Altındaki yüzde, zarar durdurun girişe uzaklığı</span></div>
    ${dnAutoB(d.lev_auto, 'data-dnl="0"')}<div class="lvt lv${DNX === 'h' ? 3 : 4}${d.lev_auto ? ' dim' : ''}">${lv.map(v => `<button type="button" data-dnl="${v}" class="${v === d.lev && !d.lev_auto ? 'on' : ''}${v > 3 ? ' hi' : ''}"><b>${v}×</b><small>${`stop %${dnSlS(v)}`}</small></button>`).join('')}</div>${!d.lev_auto && d.lev > DN_HI ? dnHiH(d.lev) : ''}
    ${dnRiskH()}
    <div class="dnl"><b>Zarar sınırı</b><span>Bütçenin bu kadarı gidince masa durur, kalan para geri döner</span></div>
    <div class="lvt dns">${[30, 50, 70, 100].map(v => `<button type="button" data-dns="${v}" class="${v === d.stop_pct ? 'on' : ''}${v > 50 ? ' hi' : ''}"><b>%${v}</b><small>${v === 50 ? 'varsayılan' : v === 100 ? 'tamamı' : v < 50 ? 'temkinli' : 'gevşek'}</small></button>`).join('')}</div>
    <div class="kmb"><button type="button" class="btn" data-dn="save"${DN_BUSY ? ' disabled' : ''}>${ic('i-check')}Kaydet</button><button type="button" class="btn primary" data-dn="go"${DN_BUSY ? ' disabled' : ''}>${ic('i-power')}${st === 'DURDU' ? 'Yeniden aç' : 'Kaydet ve aç'}</button></div>
    <p class="dnn">Kaydet masayı açmaz. ${st === 'DURDU' ? 'Yeniden aç' : 'Kaydet ve aç'}, bütçeyi hemen gerçek işleme ayırır.</p></div>`;
}
/** 20× üstünde stopun girişe en çok uzaklığı, oran (bot: lad_sl; test ikisinin aynı olduğuna bakar) */
const DN_HI = 20, dnSl = (lev: number, base: number): number => lev <= DN_HI ? base : Math.min(base, .7 * (1 / lev - (lev <= 50 ? .0065 : .004) - .001));
/** Otomatik kaldıraç (bot: lev_for, LEV_K): stopu coinin 15 dk oynaklığının 3 katını karşılayan en yüksek kaldıraç; kapalıysa seçilen. Borsa sınırı geçilmez */
const DN_LEVK = 3, dnLevFor = (s: any, atr: number, top: number, ak: boolean, base: number): number => {
  if (!s.lev_auto) return top ? Math.min(s.lev, Math.max(1, Math.floor(top))) : s.lev;
  const t = Math.max(1, Math.floor(top || s.lev)), b = ak ? base : 4 * atr, ok = DN_LV.filter(x => x >= DN_LADLEV && x <= t && dnSl(x, b) >= Math.min(b, DN_LEVK * atr) && dnSl(x, b) < .8 / x);
  return ok.length && atr > 0 ? Math.max(...ok) : Math.min(DN_LADLEV, t);
};
/** Radarın mumundan bu coinde bot kaç x açardı */
const dnCoinLev = (c: string, x: any): number => {return dnLevFor(dnSet(), x?.px > 0 ? x.atr / x.px : 0, dnSp(c)?.lev || 0, true, akSaved(DN_M[DNX].ak, 'sl') / 100)};
/** Ekran yazıları için: 0 = otomatik */
const dnL = (s: any): number => s.lev_auto ? 0 : s.lev;
const dnSlS = (lev: number): string => nf(dnSl(lev, akSaved(DN_M[DNX].ak, 'sl') / 100) * 100, lev > DN_HI ? 2 : 1);
/** Kademeli kâr alma (bot: deneme.LAD, LAD_MIN, LAD_LEV; test ikisinin aynı olduğuna bakar): [teminata göre kâr %, satılmış olacak toplam %, en az fiyat %] */
const DN_LAD: [number, number, number][] = [[40, 25, .3], [70, 40, .4], [100, 65, .55]], DN_LADLEV = 10;
/** Masanın çıkışı: 10x ve üstünde kâr üç kademede alınır */
function dnEnd(lev: number): string {
  return !lev || lev >= DN_LADLEV ? `3 kademeli kâr +%${DN_LAD[0][0]} / +%${DN_LAD[1][0]} / +%${DN_LAD[2][0]} · ${lev ? `zarar %${dnSlS(lev)}` : 'zarar kaldıraca göre'} · en\u00a0çok\u00a0${hrs(akSaved(DN_M[DNX].ak, 'hold'))}\u00a0saat` : akEnd(DN_M[DNX].ak);
}
/** Açılışta borsaya konan hedefin uzaklığı (oran): kademeliyse son kademenin üstünde (bot: lad_tp) */
function dnTp(lev: number): number {
  const b = akSaved(DN_M[DNX].ak, 'tp') / 100, l = DN_LAD[2]; return lev >= DN_LADLEV ? Math.max(b, 1.2 * Math.max(l[0] / lev, l[2]) / 100) : b;
}
/** Kademe satırı: sıradaki kademenin fiyatı ve payı ya da alınan kâr */
function dnLadH(p: any, pf: (v: number) => string): string {
  const L: any[] = Array.isArray(p.lad) ? p.lad : [], sold = +p.sold || 0, got = +p.got || 0, i = L.findIndex(t => +t[1] > sold + 1e-6); if (!L.length) return '';
  const tr = p.tr ? ' <span>stop kârda</span>' : '';
  return i >= 0 ? `<div class="rngk">${ic('i-target')}${i + 1}. kademe ${pf(+L[i][0])} · %${nf((+L[i][1] - (i ? +L[i - 1][1] : 0)) * 100, 0)}${got > 0 ? ` <span>%${nf(got * 100, 0)} satıldı</span>` : ''}${tr}</div>`
    : `<div class="rngk">${ic('i-check')}${got > 0 ? `Kâr alındı · %${nf(got * 100, 0)}` : ''}<span>kalan iz süren stopla</span></div>`;
}
function dnPosH(p: any): string {
  const up = p.side === 'UZUN', pf = (v: number) => nf(v, v >= 100 ? 2 : v >= 1 ? 4 : Math.min(14, 2 - Math.floor(Math.log10(v || 1))));
  const a = +p.stop, z = p.tp != null ? +p.tp : +p.entry + (+p.entry - a) * 2, k = (v: number) => Math.max(0, Math.min(100, (v - a) / ((z - a) || 1) * 100));
  const val = (+p.margin || 0) + (+p.pnl || 0), g = p.margin ? p.pnl / p.margin * 100 : 0, busy = p.closing || (typeof DESK_BUSY !== 'undefined' && DESK_BUSY[DN_M[DNX].set + ':' + p.sym] && Date.now() - DESK_BUSY[DN_M[DNX].set + ':' + p.sym] < 60000);
  const row = `<div class="row pos swc">${cico(p.sym + '-USDT')}<div class="mid"><b><span class="sy">${escH(p.sym)}</span><i class="kd ${up ? 'lu' : 'ls'}">${p.side} ${p.lev}x</i></b><span>Giriş ${pf(+p.entry)} → şimdi ${pf(+p.now)}<br>${ago(p.ts)} açıldı · teminat ${U(+p.margin || 0, 2)} · ${escH(p.why)}</span>
      <div class="rng">${(Array.isArray(p.lad) ? p.lad : []).map((t: any) => `<i class="tk${+p.got > 0 && +t[1] <= +p.sold + 1e-6 ? ' ok' : ''}" style="left:${k(+t[0]).toFixed(1)}%"></i>`).join('')}<i class="av" style="left:${k(+p.entry).toFixed(1)}%"></i><i class="mk ${cls(p.pnl)}" style="left:${k(+p.now).toFixed(1)}%"></i></div><div class="rngl"><em class="dn">Stop ${pf(a)}</em><em class="up">${p.tp != null ? 'Hedef ' + pf(z) : 'iz süren stop'}</em></div>${dnLadH(p, pf)}</div>
    <div class="end"><b>${U(val, 2)}</b><small class="etl">${usdTL(val)}</small>${busy ? `<span class="sellst"><i class="spn"></i>Kapanıyor</span>` : `<span class="pill ${cls(p.pnl) || 'z'}"><i>${p.pnl >= 0 ? '▲' : '▼'}</i>${U(Math.abs(p.pnl), 2)}</span><span class="est ${cls(p.pnl)}">${spc(g, 1)}${typeof pTL === 'function' ? pTL(p.pnl) : ''}</span><button type="button" class="ladd" data-dnadd="${escH(p.sym)}">${ic('i-plus')}Ekle</button>`}</div></div>`;
  return `<div class="swr${busy ? ' busy' : ''}" data-i="d:${escH(p.sym)}"><button class="swb" type="button" data-dnclose="${escH(p.sym)}">${ic('i-sell')}${busy ? 'Kapanıyor' : 'Kapat'}</button>${row}</div>`;
}
function dnTradesH(): string {
  const r = dnR(), n = (r?.trades || []).length, log = (r?.log || []).filter((l: any) => l[1] !== 'buy' && l[1] !== 'exit'), f = log.length ? noteFeed(log, /^$/, 'dnn') : '';
  return (n ? deskTrades('dnt', r.trades, 'lev', '', true) : '') + (f ? `<h2 class="mh">${ic('i-info')}Bot notları<span class="hsum">engel · bilgi · uyarı</span></h2><div class="card mfeed">${f}</div>` : '');
}
function dnPerfH(r: any): string {
  const total = +r?.total || 0, floating = +r?.upl || 0, n = Math.max(0, +r?.closed || 0);
  if (!n && !Math.abs(total) && !Math.abs(floating) && !(r?.positions || []).length) return '';
  const rate = r?.win_rate == null ? '—' : '%' + nf(+r.win_rate, 0);
  return '<h2 class="mh">' + ic('i-chart') + 'Sonuç özeti<span class="hsum">gerçekleşen · açık</span></h2>' +
    '<div class="card"><div class="kmd"><span>Kapanan işlemler neti</span><b class="' + cls(total) + '">' + sgnU(total) + (typeof pTL === 'function' ? pTL(total) : '') + '</b></div>' +
    '<div class="kmd"><span>Açık işlemler K/Z</span><b class="' + cls(floating) + '">' + sgnU(floating) + (typeof pTL === 'function' ? pTL(floating) : '') + '</b></div>' +
    '<div class="kmd"><span>Kapanan işlem</span><b>' + n + '</b></div>' +
    '<div class="kmd dnlast"><span>Kazanma oranı</span><b>' + rate + '</b></div>' +
    '<p class="dnn">Kapanan işlemlerin sonucu ile henüz açık pozisyonların anlık kâr/zararı ayrı gösterilir.</p></div>';
}
function dnRulePerfH(r: any): string {
  const rows: any[] = Array.isArray(r?.rule_stats) ? r.rule_stats : [];
  if (!rows.length) return '';
  const body = rows.map(x => {
    const n = Math.max(0, +x.closed || 0), rate = x.win_rate == null ? '—' : '%' + nf(+x.win_rate, 0);
    const pnl = +x.pnl || 0, avg = +x.avg || 0;
    return '<div class="card" style="padding:10px 12px;margin:0 0 7px"><div class="kmd"><b>' + escH(x.rule) + '</b><b>' + n + ' işlem</b></div>' +
      '<div class="kmd"><span>Kazanma oranı</span><b>' + rate + '</b></div>' +
      '<div class="kmd"><span>Net sonuç</span><b class="' + cls(pnl) + '">' + sgnU(pnl) + '</b></div>' +
      '<div class="kmd dnlast"><span>İşlem başı ortalama</span><b class="' + cls(avg) + '">' + sgnU(avg) + '</b></div></div>';
  }).join('');
  return '<h2 class="mh">' + ic('i-chart') + 'Giriş kuralı performansı<span class="hsum">son 300 kapanış</span></h2>' +
    '<div class="card" style="padding:10px 12px"><p class="dnn" style="margin:0 0 9px">Kademeli satışlar tek pozisyon sayılır. Bu rapor ölçüm içindir; giriş kararlarını değiştirmez.</p>' + body + '</div>';
}
function dnLiveH(): string {
  const s = dnSet(), r = dnR() || {}, P: any[] = r.positions || [], rl = DN_RULE.filter(x => s[x[0]]).map(x => x[1]).join(' · ');
  const upl = +r.upl || 0;
  return `<h2 class="mh">${ic('i-coins')}Açık pozisyonlar<span class="hsum ${cls(upl)}">${P.length} açık · ${sgnU(upl)}${typeof pTL === 'function' ? pTL(upl) : ''}</span></h2>
    <div class="card list gpos">${P.length ? P.map(dnPosH).join('') : `<div class="empty">${ic('i-eye')}<div>Açık işlem yok; sinyal gelince açılır</div></div>`}</div>
    <p class="hint" style="margin:6px 2px 0">Kapatmak için satırı sola kaydır; grafiği görmek için dokun. Ekle aynı yön ve kaldıraçla yapılır.</p>
    ${msGateH(DN_M[DNX].ak as MsK)}${msAgentH(DN_M[DNX].ak as MsK)}
    ${dnLevH(s)}
    ${eqCard([...(r.equity_series || []), ...(+r.equity > 0 ? [[Date.now(), +r.equity]] : [])], +r.funded || 0)}${dnPerfH(r)}${dnRulePerfH(r)}${dnTradesH()}
    <h2 class="mh">${ic('i-gear')}Kural ve ayarlar<button class="mset" type="button" data-sett="${DN_M[DNX].v}">${ic('i-gear')}Çıkış kuralı</button></h2>
    <div class="card"><div class="kmd"><span>Bütçe</span><b>${U(+r.funded || +s.budget || 0, 2)}${usdTL(+r.funded || +s.budget || 0) ? ' · ' + usdTL(+r.funded || +s.budget || 0) : ''}</b></div><div class="kmd"><span>Giriş kuralları</span><b>${rl}</b></div>${`<div class="kmd"><span>Çıkış</span><b>${dnEnd(dnL(s))}</b></div>`}${r.fee != null ? `<div class="kmd"><span>OKX'in senden aldığı ücret</span><b>%${nf(+r.fee, 3)}</b></div>` : ''}<div class="kmd dnlast"><span>Zarar sınırı</span><b>%${s.stop_pct}</b></div><p class="dnn">Bütçeyi ve giriş kurallarını değiştirmek için masayı kapat.</p>${dnRiskH()}</div>`;
}
/** Botun kullanacağı çıkış; değilse pozisyonun borsa stopu ve hedefi */
function dnExit(p: any): {stop: number, tp: number | null, note: string} {
  const side = p.side === 'UZUN' ? 1 : -1, e = +p.entry || 0;
  if (e) return {stop: +p.stop > 0 ? +p.stop : e * (1 - side * dnSl(+p.lev, akSaved(DN_M[DNX].ak, 'sl') / 100)), tp: +p.tp > 0 ? +p.tp : e * (1 + side * akSaved(DN_M[DNX].ak, 'tp') / 100), // bot önce çalışacak yeri gönderir (deneme._levels)
    note: `Çıkış: ${dnEnd(+p.lev)}. Borsadaki stop da bu zarar seviyesindedir.`};
  return {stop: +p.stop, tp: p.tp != null ? +p.tp : null, note: 'Bot kendi kuralıyla yönetir: borsa stopu, hedef ve süre.'};
}
function dnSend(act: string, sym: string, side?: number) {
  const req: any = {id: act[0] + Date.now().toString(36), ts: Date.now(), desk: DN_M[DNX].set, act, sym};
  if (side) req.side = side;
  return cloudPatch(o => {(o as any).desk_cmd = [...((o as any).desk_cmd || []).filter((x: any) => Date.now() - (x.ts || 0) < 600000), req]}, DN_M[DNX].nm + ' elle ' + act + ': ' + sym);
}
function openDnClose(sym: string) {
  const p: any = (dnR()?.positions || []).find((x: any) => x.sym === sym); if (!p) {toast(`${sym} bu masada açık değil`); return}
  const q = document.getElementById('qsh'), x = dnExit(p), tl = typeof pTL === 'function' ? pTL(+p.pnl || 0) : '';
  q.dataset.n = ''; qHead('i-sell', 'Vazgeç'); document.getElementById('qTitle').textContent = `${sym} · kapat`;
  document.getElementById('qText').innerHTML = `<div class="xfs"><div class="xinfo">
      <div>${ic(p.side === 'UZUN' ? 'i-buy' : 'i-sell')}<span>Pozisyon</span><b>${p.side} · ${p.lev}x</b></div>
      <div>${ic('i-chart')}<span>Giriş / şimdi</span><b>${dnPf(+p.entry)} / ${dnPf(+p.now)}</b></div>
      <div>${ic('i-layers')}<span>Teminat</span><b>${U(+p.margin || 0, 2)}${usdTL(+p.margin || 0) ? ' · ' + usdTL(+p.margin || 0) : ''}</b></div>
      <div>${ic('i-pnl')}<span>Kâr/zarar</span><b class="${cls(+p.pnl)}">${sgnU(+p.pnl || 0)}${tl}</b></div>
      <div>${ic('i-stop')}<span>Stop / hedef</span><b>${dnPf(x.stop)} / ${x.tp == null ? 'iz' : dnPf(x.tp)}</b></div></div>
    <p class="hint">Piyasa fiyatından kapanır. Aynı mumda ${DNX === 'h' ? 'bu hisse' : 'bu coin'} yeniden açılmaz. ${x.note}</p>
    <button class="btn primary xgo" id="dnClGo">${ic('i-sell')}Kapat</button></div>`;
  (document.getElementById('dnClGo') as HTMLButtonElement).onclick = async () => {
    if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
    const go = document.getElementById('dnClGo') as HTMLButtonElement; go.disabled = true; // iki kez dokunulsa da tek istek
    const ok = await dnSend('close', sym); go.disabled = false;
    if (ok) {q.hidden = true; jobStart(DN_M[DNX].set, sym, sym + ' · kapat', 'bot kapatıyor'); toast(`${sym} kapatma isteği gönderildi`)} else toast('İstek gönderilemedi, tekrar dene', patchWhy());
  };
  q.hidden = false;
}
function openDnAdd(sym: string) {
  const r = dnR(), p: any = (r?.positions || []).find((x: any) => x.sym === sym);
  if (!p) {toast(`${sym} bu masada açık değil; ekleme yalnız açık pozisyona yapılır`); return}
  const eq = +r.equity || +r.funded || 0, used = (r.positions || []).reduce((a: number, q: any) => a + (+q.margin || 0), 0), free = Math.max(0, eq - used);
  const mg = Math.max(0, Math.min(eq / 5, free) * 0.97), x = dnExit(p), why = r.dead ? 'masa durdu' : mg < 0.5 ? 'boş teminat yetmiyor' : '';
  const q = document.getElementById('qsh'); q.dataset.n = ''; qHead('i-layers', 'Vazgeç'); document.getElementById('qTitle').textContent = `${sym} · pozisyona ekle`;
  document.getElementById('qText').innerHTML = `<div class="xfs"><div class="xinfo">
      <div>${ic(p.side === 'UZUN' ? 'i-buy' : 'i-sell')}<span>Pozisyon</span><b>${p.side} · ${p.lev}x · izole</b></div>
      <div>${ic('i-chart')}<span>Giriş / şimdi</span><b>${dnPf(+p.entry)} / ${dnPf(+p.now)}</b></div>
      <div>${ic('i-layers')}<span>Teminat</span><b>${U(+p.margin || 0, 2)}${usdTL(+p.margin || 0) ? ' · ' + usdTL(+p.margin || 0) : ''}</b></div>
      <div>${ic('i-plus')}<span>Eklenebilir</span><b>≈ ${U(mg, 2)}${usdTL(mg) ? ' · ' + usdTL(mg) : ''}</b></div>
      <div>${ic('i-stop')}<span>Stop / hedef</span><b>${dnPf(x.stop)} / ${x.tp == null ? 'iz' : dnPf(x.tp)}</b></div></div>
    ${why ? `<div class="warn">${ic('i-info')}<div>Şu an eklenemez: ${why}.</div></div>` : ''}
    <p class="hint">Aynı yön ve kaldıraçla bir giriş payı eklenir; ortalama yenilenir, koruma pozisyonun tamamına kurulur. ${x.note} Kaldıraç ${p.lev}x.</p>
    <button class="btn primary xgo" id="dnAdGo"${why ? ' disabled' : ''}>${ic('i-layers')}Pozisyona ekle</button></div>`;
  (document.getElementById('dnAdGo') as HTMLButtonElement).onclick = async () => {
    if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
    const go = document.getElementById('dnAdGo') as HTMLButtonElement; go.disabled = true; // iki kez dokunulsa da tek istek
    const ok = await dnSend('add', sym); go.disabled = false;
    if (ok) {q.hidden = true; jobStart(DN_M[DNX].set, sym, sym + ' · ekle', 'bot ekliyor'); toast(`${sym} ekleme isteği gönderildi`)} else toast('İstek gönderilemedi, tekrar dene', patchWhy());
  };
  q.hidden = false;
}
function openDnOpen(sym: string, side0: number) {
  if ((dnR()?.positions || []).some((x: any) => x.sym === sym)) {openDnAdd(sym); return}
  let side = side0; const s = dnSet(), r = dnR(), x0 = DN_RD.v[sym], px = x0?.px || 0, atr = x0?.atr || 0;
  const q = document.getElementById('qsh'); q.dataset.n = ''; qHead('i-layers', 'Vazgeç'); document.getElementById('qTitle').textContent = `${sym} · ${DN_M[DNX].nm}`;
  const draw = () => {
    const up = side > 0, d = 4 * atr, stop = px - side * d, tp = px + side * 2 * d, eq = +r?.equity || +r?.funded || 0;
    const lv = dnCoinLev(sym, x0), aStop = px ? px * (1 - side * dnSl(lv, akSaved(DN_M[DNX].ak, 'sl') / 100)) : stop, aTp = px ? px * (1 + side * dnTp(lv)) : tp;
    document.getElementById('qText').innerHTML = `<div class="xfs">
      <div class="seg lseg"><button type="button" data-sd="1" class="${up ? 'on up' : ''}">${ic('i-buy')}<b>UZUN</b><small>yükselişe</small></button><button type="button" data-sd="-1" class="${!up ? 'on dn' : ''}">${ic('i-sell')}<b>KISA</b><small>düşüşe</small></button></div>
      <div class="xinfo">
        <div>${ic('i-chart')}<span>Fiyat</span><b>${px ? dnPf(px) + ' USDT' : '—'}${px && pxTL(px) ? ' · ' + pxTL(px) : ''}</b></div>
        <div>${ic('i-layers')}<span>Kaldıraç</span><b>${lv}x · izole${s.lev_auto ? ' · otomatik' : ''}</b></div>
        <div>${ic('i-wallet')}<span>Pay</span><b>≈ ${U(eq / 5, 2)}${usdTL(eq / 5) ? ' · ' + usdTL(eq / 5) : ''}</b></div>
        <div>${ic('i-stop')}<span>Zarar durdur</span><b>${px ? dnPf(aStop) : '—'}</b></div>
        <div>${ic('i-target')}<span>Kâr al</span><b>${px ? dnPf(aTp) : '—'}</b></div>
      </div>
      <p class="hint">${`Bot kapatır: ${dnEnd(lv)}. Borsada stop ve hedef de kurulur.`}</p>${dnOwn(sym) ? '' : '<p class="hint">Geniş listeden: kaldıraç en çok 20×, açtıktan sonra bot yönetir.</p>'}
      <button class="btn primary xgo lgo ${up ? 'up' : 'dn'}" id="dnOpGo">${ic(up ? 'i-buy' : 'i-sell')}${up ? 'UZUN' : 'KISA'} aç</button></div>`;
    document.querySelectorAll<HTMLElement>('#qText [data-sd]').forEach(b => b.onclick = () => {side = +b.dataset.sd; draw()});
    (document.getElementById('dnOpGo') as HTMLButtonElement).onclick = async () => {
      if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
      const go = document.getElementById('dnOpGo') as HTMLButtonElement; go.disabled = true;
      const ok = await dnSend('open', sym, side); go.disabled = false;
      if (ok) {q.hidden = true; jobStart(DN_M[DNX].set, sym, `${sym} ${side > 0 ? 'UZUN' : 'KISA'}`, 'bot açıyor'); toast(`${sym} açma isteği gönderildi`)} else toast('İstek gönderilemedi, tekrar dene', patchWhy());
    };
  };
  draw(); q.hidden = false;
}
async function dnSave(open: boolean) {
  if (DN_BUSY) return; const b = dnAmt(), X: any = (S as any)?.xfer || {}, d = DN_D;
  if (open) {
    if (!(b >= dnMin(d.lev_auto ? 3 : d.lev))) {toast(`Bütçe en az ${dnMin(d.lev_auto ? 3 : d.lev)} USDT olmalı`); return}
    if (!DN_RULE.some(x => d[x[0]])) {toast('En az bir giriş kuralı seç'); return}
  }
  if (b > 100000) {toast('Bütçe çok yüksek'); return}
  const v = {budget: b, lev: d.lev, lev_auto: !!d.lev_auto, stop_pct: d.stop_pct, brk: !!d.brk, vwap: !!d.vwap, fund: !!d.fund, ...(open ? {on: true, start: Date.now()} : {on: false})};
  const me = DN_M[DNX]; DN_BUSY = true; dnDraw();
  const ok = await cloudPatch(o => {(o as any)[me.set] = {...DN_DEF, ...((o as any)[me.set] || {}), ...v}}, me.nm + ' masası');
  DN_BUSY = false; if (ok) DN_D = null;
  toast(ok ? open ? X.g_fund != null && +X.g_fund < dnMin(d.lev_auto ? 3 : d.lev) ? 'Masa açıldı; para Global Fon hesabına gelince başlar' : X.g_fund != null && b > +X.g_fund + 0.005 ? `Masa açıldı; başlangıç en çok ${U(Math.min(b, +X.g_fund), 2)}, kalanı para gelince tamamlanır` : 'Masa açıldı; bot birkaç saniyede başlar' : 'Kaydedildi. Masa kapalı' : 'Kaydedilemedi, tekrar dene', ok ? '' : patchWhy());
  dnDraw(); if (S) render();
}
async function dnClose() {
  if (DN_BUSY) return;
  const me = DN_M[DNX], n = (dnR()?.positions || []).length; DN_ARM = 0; DN_BUSY = true; dnDraw();
  const ok = await cloudPatch(o => {(o as any)[me.set] = {...DN_DEF, ...((o as any)[me.set] || {}), on: false}}, me.nm + ' masası');
  DN_BUSY = false; if (ok) DN_D = null;
  toast(ok ? n ? 'Masa kapatıldı; açık işlemler kendi stop ve hedefiyle bitecek' : 'Masa kapanıyor; kalan para Global Fon hesabına dönecek' : 'Kapatılamadı, tekrar dene', ok ? '' : patchWhy());
  dnDraw(); if (S) render();
}
/** Kayıtlı ayarla yeniden açar: açık işlemler kapanmaz, eksik bütçe Global Fon hesabından tamamlanır. Para ayırdığı için ikinci dokunuşla */
async function dnReopen() {
  const me = DN_M[DNX], s = dnSet(); if (DN_BUSY) return;
  if (!(+s.budget >= dnMin(s.lev_auto ? 3 : s.lev))) {toast(`Bütçe en az ${dnMin(s.lev_auto ? 3 : s.lev)} USDT olmalı`); return}
  if (!DN_ARM) {DN_ARM = 1; setTimeout(() => {DN_ARM = 0; if (DN_ON) dnDraw()}, 5000); dnDraw(); return}
  DN_ARM = 0; DN_BUSY = true; dnDraw();
  const ok = await cloudPatch(o => {(o as any)[me.set] = {...DN_DEF, ...((o as any)[me.set] || {}), on: true, start: Date.now()}}, me.nm + ' masası');
  DN_BUSY = false; if (ok) DN_D = null;
  toast(ok ? 'Masa açıldı; bot birkaç saniyede başlar' : 'Kaydedilemedi, tekrar dene', ok ? '' : patchWhy());
  dnDraw(); if (S) render();
}
function dnBind() {
    document.addEventListener('click', e => {
    const b = (e.target as HTMLElement).closest?.('[data-dn],[data-dnc],[data-dnr],[data-dnl],[data-dnlv],[data-dns]') as HTMLButtonElement; if (!b || b.disabled) return;
    const {dn, dnc, dnr, dnl, dnlv, dns} = b.dataset as any; // data-dnopen / data-dnadd: app.ts .ladd · data-dnclose: app.ts swipeBox
    if (dnlv) {dnLevSet(+dnlv, !!b.dataset.ok); return}
    if (dnc) {DN_C = dnc; dnDraw(); dnCandles()} else if (dn === 'close') dnClose(); else if (dn === 'reopen') dnReopen(); else if (dn === 'vwap') dnVwap(); else if (dn === 'get') {OF_RET = false; KV_FROM = 'm'; KV_TO = 'g'; showView('kasa')} else if (dn === 'save' || dn === 'go') dnSave(dn === 'go');
    else if (!DN_D) return;
    else if (dn === 'def') {const {lev, lev_auto, stop_pct, brk, vwap, fund} = DN_DEF; DN_D = {lev, lev_auto, stop_pct, brk, vwap, fund}; dnDraw()} // bütçeye dokunmaz
    else if (dnr) {DN_D[dnr] = !DN_D[dnr]; dnDraw()} else if (dnl) {if (+dnl) DN_D.lev = +dnl; DN_D.lev_auto = !+dnl; dnDraw()} else if (dns) {DN_D.stop_pct = +dns; dnDraw()}
  });
}
