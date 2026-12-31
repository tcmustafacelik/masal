/* ---------- Canlı Ofis (Özet'teki karttan açılır) ----------
 * Ayrı dosya (docs/ofis.js): app.js'teki ortak yardımcıları yalnız çalışırken kullanır (üst düzeyde app.js işlevi çağrılmaz).
 * YALNIZ OKUR: hiçbir düğmesi emir, aktarım ya da ayar yazmaz; masaya dokunmak o masanın mevcut ekranını açar. Durumlar botun
 * kayıtlarından gelir (diğer ekranlarla aynı alanlar); veri yoksa "Veri yok", bot sessizse "son bilinen" yazar ve hareket durur.
 * Hesap kilitliyken masa bilgisi hiç çizilmez. Çizim: hafif izometrik SVG (kütüphanesiz), renkler tema değişkenlerinden. */
type OfSt = 'run' | 'open' | 'rest' | 'stop' | 'off' | 'none';
/** k: masa · n: ad · i: simge · c: renk · v: açılacak ekran · w: Kurallar'daki yenileyici · why: ofiste kısa neden · note: listedeki açıklama · bars: açık işlemlerin kâr/zararı */
interface OfD {k: string, n: string, i: string, c: string, v: string, w: string, s: OfSt, ask: boolean, why: string, note: string, bars: number[], tl: boolean, away: boolean, tag: string}
const OF_STALE = 180000, OF_SYNC = 900000;
/** OF_RET: ofisten bir masaya geçildi · OF_OV: ofis doğrudan Atılım ya da Kurallar'ı açtı (kapanınca ofise dönülür) */
let OF_ON = false, OF_RET = false, OF_OV = false, OF_T: any = 0, OF_W = 0, OF_Y = 0;

const ofLocked = (): boolean => {const L: any = S?.strategies?.live; return isGuest() || !pw || !L || !!L.locked};
const ofSum = (d: OfD): number => d.bars.reduce((a, v) => a + v, 0);
const ofAmt = (d: OfD): string => {const v = ofSum(d); return OV_HIDE ? '••••' : d.tl ? `${v < 0 ? '−' : '+'}${tl(Math.abs(v), 0)}` : sgnU(v)};

/** Masaların şu anki durumu (yalnız kayıttan; tahmin yok) */
function ofDesks(): OfD[] {
  const s: any = S as any, st: any = kmSt(), L: any = s.strategies.live, G: any = liveG(s.gspotr), F: any = liveF(s.levr), M: any = mmR(), D: any = dnR();
  const P: any = s.port || {}, PY: any = s.piyasa, pend: any = kmK().pend || {}, pn = (a: any[]) => (a || []).map((p: any) => +p.pnl || 0);
  const all: [string, string] | null = stopAll() ? ['Hepsini durdur açık', 'Hepsini durdur açık: yeni işlem açılmaz, eldekiler korunur'] : P.hold === true ? (P.alkac ? ['Al-kaç sınırı', `<span>Al-kaç:</span> <span>${escH(portWhy() || 'yeni alım yok')}</span>`] : ['Portföy freni devrede', `<span>Portföy freni:</span> <span>${escH(portWhy() || 'devrede')}</span>`]) : null;
  const old = (R: any): boolean => +R?.sync > 0 && +s.updated - +R.sync > OF_SYNC;
  const o: OfD[] = [];
  const add = (k: string, n: string, i: string, c: string, v: string, w: string, x: {has: boolean, off?: boolean, old?: boolean, dead?: string[] | null, offWhy?: [string, string], rest?: [string, string] | null, pos: number[], idle: string, err?: string, tl?: boolean}) => {
    const n0 = x.pos.length, off = !!x.off;
    let s2: OfSt, why = '', note = x.idle, tag = '';
    if (!x.has && !off) {s2 = 'none'; why = 'Veri yok'; note = 'Bu masanın kaydı henüz gelmedi'}
    else if (off) {s2 = 'off'; [why, note] = x.offWhy || ['Masa kapalı', n0 ? 'Masa kapalı; eldekiler kurallarıyla yönetilir' : 'Masa kapalı; işlem açmaz']} // açık işlemi olsa da sandalye boş; ekranı işlemi gösterir
    else if (x.dead) {s2 = 'stop'; [why, note, tag = ''] = x.dead}
    else if (x.old) {s2 = 'none'; why = 'Veri eski'; note = 'Bu masa 15 dakikadan uzun süredir borsayla eşleşmedi'}
    else if (x.rest) {s2 = 'rest'; [why, note] = x.rest}
    else s2 = n0 ? 'open' : 'run';
    if (off && x.dead && x.dead[2] !== 'BUGÜN DURDU') note += `<br>${x.dead[1]}`;
    if (x.err && !x.dead && s2 !== 'none' && s2 !== 'off') note += `<br><span>Uyarı:</span> <span>${escH(trErr(String(x.err)).slice(0, 110))}</span>`;
    const p = w && pend[w];
    o.push({k, n, i, c, v, w, s: s2, ask: !!(p && p.new != null), why, note, bars: s2 === 'none' ? [] : x.pos, tl: !!x.tl, away: s2 === 'rest', tag})};
  // Spot ve Global'in ortak piyasa kapısı (bot/gates.py): BTC 5 günlük ortalamanın altındayken yeni kademe alınmaz
  const mkt: [string, string] | null = PY?.stale ? ['BTC verisi bekleniyor', 'BTC verisi gelene kadar yeni kademe alınmaz'] : PY?.down ? ['BTC ortalamanın altında', 'BTC 5 günlük ortalamasının altında: yeni kademe alınmaz'] : null;
  const yen: [string, string] = ['Yenileyici kapalı tutuyor', 'Yenileyicinin testi artıda değil: yeni alım yok, eldekiler kurallarıyla satılır'];
  const az: [string, string] = ['Para yetersiz', 'Masadaki para en küçük alıma yetmiyor']; // botun en küçük emri: Spot 50 TL (engine._can_open), Global 5 USDT (gspot.MIN_ORDER)
  const day = ['Günlük zarar sınırı', 'Günlük zarar sınırı doldu; bugün yeni işlem yok', 'BUGÜN DURDU'];
  add('spot', 'Spot', 'i-coins', 'var(--blue)', 'spot', 'syen', {has: true, tl: true, pos: pn(L.positions), idle: 'OKX TR · alım fırsatı aranıyor',
    dead: L.halted ? ['Acil fren', `<span>Acil fren:</span> <span>${escH(L.halt_reason || 'zarar sınırı')}</span>`, 'ACİL FREN'] : L.blocked_today ? day : null,
    rest: all || (!L.armed ? ['OKX TR bağlı değil', 'Botta OKX TR anahtarı yok: gerçek alım yapılmaz'] : s.okx?.ok === false ? ['OKX TR bağlantısı yok', 'OKX TR bağlantısı kurulamıyor: yeni alım yok'] : L.paused ? ['Beklemede', 'Masa beklemede: yeni alım yok'] : L.key_wait ? ['Strateji bekliyor', 'Strateji değişikliği bekliyor: yeni alım yok'] : syHold() ? yen : spotEmpty(L) ? ['Masada para yok', 'Masada para yok; hata ya da zarar değil'] : spotLow(L) ? az : (typeof akOn === 'function' && akOn('spot') ? null : mkt))});
  const gs: any = st.gspot || {}, g0 = !!G && !(G.positions || []).length;
  add('gspot', 'Global', 'i-globe', 'var(--teal)', 'gspot', 'gyen', {has: !!G, off: gs.on === false, pos: pn(G?.positions), idle: 'OKX Global spot · alım fırsatı aranıyor', err: G?.err,
    dead: G?.halt ? ['Zarar sınırında durdu', `<span>Yeni alım durdu:</span> <span>${escH(G.halt)}</span>`] : null,
    rest: all || (st.paused ? ['Beklemede', 'Masa beklemede: yeni alım yok'] : gyHold() ? yen : g0 && gReal(G) < 0.5 ? ['Masada para yok', 'Masada para yok; hata ya da zarar değil'] : g0 && gReal(G) < 5 ? az : (typeof akOn === 'function' && akOn('global') ? null : mkt))});
  const lv: any = st.lev || {}, fo = lv.on === false || (F?.on === false && !F.dead && !F.halt), fp: any[] = F?.positions || [];
  const fd: string[] | null = F?.dead ? ['Zarar sınırında durdu', `<span>Durdu:</span> <span>${escH(F.dead)}</span>`] : F?.halt ? day : s.lev?.halt ? ['Günlük zarar sınırı', 'Sinyal motoru günlük zarar sınırında; bugün yeni işlem yok', 'BUGÜN DURDU'] : null; // motorun kendi günlük sınırı (kaldirac._daily) gerçek masadan ayrı dolabilir
  const ort = (a: string[] | null, t: string) => a && [a[0], `${a[1]}<br><span>${t}</span>`, a[2] || '']; // tek borsa hesabı: iki masa birlikte durur
  const fe: [string, string] | null = F && !(+F.funded > 0) && !fp.length ? ['Masada para yok', 'Masada para yok; hata ya da zarar değil'] : null;
  const nd = (k: 'k'|'h'): [string, string] | null => {const v = levShort(k); return v ? ['Para yetersiz', `En küçük işlem için masada en az ${U(v, 0)} olmalı`] : null};
  add('fut', 'Futures', 'i-layers', 'var(--violet)', 'fut', 'kyen', {has: !!F, off: fo, old: old(F), pos: pn(fp.filter(p => !isStk(p.sym))), idle: 'OKX Global vadeli · kripto sinyali aranıyor', err: F?.err, dead: ort(fd, 'Sınır Hisse masasıyla ortak'),
    rest: all || (akOn('fut') ? fe || nd('k') : (s.kyen?.closed === true ? ['Kural testi kapalı tutuyor', 'Futures kuralı testte artıda değil ya da sınanıyor: yeni kripto girişi yok'] : fe || nd('k')))});
  const hv: any = hsSet(), hp = fp.filter(p => isStk(p.sym));
  add('hisse', 'Hisse', 'i-trend', 'var(--plum)', 'viop', 'hsec', {has: !!F, off: !hv.on || fo, old: old(F), pos: pn(hp), idle: hp.length && levNeed('h') > 0 ? 'Hisseye ayrılan para bu işlemde; kapanmadan yenisi açılmaz' : 'OKX hisse vadelisi · hisse sinyali aranıyor', err: F?.err, dead: hv.on ? ort(fd, 'Sınır Futures masasıyla ortak') : null,
    rest: all || (typeof akOn === 'function' && akOn('fut') ? (!hv.list.length ? ['Hisse seçilmedi', 'İzlenecek hisse seçilmedi'] : hsShut() ? ['ABD borsası kapalı', hsHoliday() ? 'ABD borsası resmî tatilde: yeni hisse işlemi açılmaz' : 'ABD borsası hafta sonu arasında: yeni hisse işlemi açılmaz'] : fe || nd('h')) : hv.gate !== false && !s.hsec ? ['Test kapısı kapalı', 'İlk test henüz bitmedi: yeni otomatik giriş yok'] : hsHold() ? ['Test kapısı kapalı', 'İleriye dönük test artıda değil: yeni otomatik giriş yok'] : !hv.list.length ? ['Hisse seçilmedi', 'İzlenecek hisse seçilmedi'] : hsShut() ? ['ABD borsası kapalı', hsHoliday() ? 'ABD borsası resmî tatilde: yeni hisse işlemi açılmaz' : 'ABD borsası hafta sonu arasında: yeni hisse işlemi açılmaz'] : fe || nd('h'))});
  const mv: any = mmSet(), ms = mmState(), mr = !!M && !!mv.on && !!mv.real;
  add('simya', 'Simya', 'i-bolt', 'var(--coral)', 'meme', 'smy', {has: !!M, off: !mv.on || !mv.real, old: mr && old(M), pos: (M?.positions || []).map((p: any) => p.pnl != null ? +p.pnl || 0 : mmPl(p)), idle: 'Solana · yeni token aranıyor', err: M?.err,
    dead: M?.dead && mv.on ? ['Zarar sınırında durdu', `<span>Durdu:</span> <span>${escH(M.dead)}</span>`] : null,
    rest: all || (ms[2] ? null : typeof M?.gate === 'string' && M.gate ? ['Test kapısı kapalı', OV_HIDE && /USDT/.test(String(ms[1])) ? 'Test kapısı kapalı: yeni otomatik alım yok' : escH(String(ms[1]))] : [escH(ms[0]), OV_HIDE && /\d USDT/.test(String(ms[1]).replace(/\u00a0/g, ' ')) ? 'Cüzdandaki para işlem için yetmiyor' : escH(String(ms[1]))])});
  const [dt0] = dnSt(), dd = dnSet();
  add('atilim', 'Atılım', 'i-flag', 'var(--gold)', 'den', '', {has: !!D, off: dt0 === 'KAPALI' || dt0 === 'KAPANIYOR', offWhy: dt0 === 'KAPANIYOR' ? ['Kapanıyor', 'İşlemler kapanıyor, kalan para Global Fon hesabına dönüyor'] : undefined, old: !!dd.on && old(D), pos: pn(D?.positions), idle: 'Ayrı bütçe · sinyal aranıyor', err: D?.err,
    dead: dt0 === 'DURDU' ? ['Zarar sınırında durdu', `<span>Durdu:</span> <span>${escH(D?.dead)}</span>`] : null,
    rest: all || (dt0 === 'PARA BEKLİYOR' ? ['Para bekliyor', 'Global Fon hesabında yeterli boş USDT yok'] : dt0 === 'BAŞLIYOR' ? ['Hazırlanıyor', 'Bot bütçeyi alıyor'] : null)});
  return o;
}

/* ---- izometrik çizim: x sağ-aşağı, y sol-aşağı, z yukarı ---- */
const ofP = (x: number, y: number, z = 0): [number, number] => [x - y, (x + y) / 2 - z];
const ofG = (a: [number, number][]): string => a.map(p => p.map(v => Math.round(v * 10) / 10).join(',')).join(' ');
/** Kutu: üst, sol ve sağ yüz; renk tek değişkenden, gölge sınıftan */
function ofBox(x: number, y: number, z: number, w: number, d: number, h: number, c: string): string {
  const X = x + w, Y = y + d, Z = z + h;
  return `<g style="--c:${c}"><polygon class="ol" points="${ofG([ofP(x, Y, z), ofP(X, Y, z), ofP(X, Y, Z), ofP(x, Y, Z)])}"/><polygon class="or" points="${ofG([ofP(X, y, z), ofP(X, Y, z), ofP(X, Y, Z), ofP(X, y, Z)])}"/><polygon class="ot" points="${ofG([ofP(x, y, Z), ofP(X, y, Z), ofP(X, Y, Z), ofP(x, Y, Z)])}"/></g>`;
}
const ofPlate = (x: number, y: number, w: number, d: number, c: string): string => `<polygon class="${c}" points="${ofG([ofP(x, y), ofP(x + w, y), ofP(x + w, y + d), ofP(x, y + d)])}"/>`;
const ofPlant = (x: number, y: number): string => `<g transform="translate(${x},${y})"><ellipse class="osh" cx="0" cy="3" rx="24" ry="11"/><path class="opt" d="M-13 -22h26l-4 22a10 4.5 0 0 1 -18 0z"/><ellipse class="opl" cx="0" cy="-22" rx="13" ry="5"/><path class="olf" d="M0 -22C-6 -44 -24 -50 -30 -48C-28 -34 -16 -24 0 -22ZM0 -22C-3 -50 2 -66 8 -72C16 -58 12 -36 0 -22ZM0 -22C8 -38 22 -46 32 -42C28 -28 14 -20 0 -22Z"/></g>`;

/** Ekrandaki görüntü (86 × 54): açık işlem = her işleme bir çubuk; arama = tarama satırları; ara = bekleme; durdu = uyarı */
function ofScreen(d: OfD): string {
  if (d.bars.length) {
    const b = d.bars.slice().sort((x, y) => Math.abs(y) - Math.abs(x)).slice(0, 8), m = Math.max(...b.map(Math.abs), 1e-9), w = Math.min(14, 74 / b.length - 3), x0 = 43 - (b.length * (w + 3) - 3) / 2;
    return `<path class="ozr" d="M5 27H81"/>` + b.map((v, i) => {const h = Math.max(2, Math.abs(v) / m * 20); return `<rect class="${v < 0 ? 'obn' : v > 0 ? 'obp' : 'obz'}" x="${(x0 + i * (w + 3)).toFixed(1)}" y="${(v < 0 ? 27 : 27 - h).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="1.5"/>`}).join('');
  }
  if (d.s === 'run') return `<path class="osr" d="M9 13H52M9 23H66M9 33H44M9 43H58"/><rect class="osc" x="5" y="7" width="76" height="11" rx="3"/>`;
  if (d.s === 'rest') return '<path class="osp" d="M37 19V35M49 19V35"/>';
  if (d.s === 'stop') return '<path class="osw" d="M43 11L61 42H25Z"/><path class="osx" d="M43 22V31M43 36.5V37"/>';
  return d.s === 'none' ? '<path class="osp" d="M35 27H51"/>' : '';
}
/** Ayakta duran kişi (ayak ucu 0,0): el sallayan ya da molada kahvesini tutan */
function ofStand(c: string, wave: boolean): string {
  return `<g class="ofp" style="--c:${c}"><ellipse class="osh" cx="0" cy="1" rx="19" ry="8"/><path class="olg" d="M-6 -44L-7 -3M6 -44L7 -3"/><path class="ofe" d="M-7 -2H-12M7 -2H12"/>
    <path class="oam" d="M-13 -76Q-19 -62 -15 -48"/><path class="oto" d="M-14 -74Q-14 -83 -5 -83H5Q14 -83 14 -74L12 -42H-12Z"/>
    <g class="${wave ? 'owv' : 'osi'}">${wave ? '<path class="oam" d="M13 -76Q24 -84 23 -103"/><circle class="osk" cx="23" cy="-106" r="4.5"/>' : '<path class="oam" d="M13 -76Q21 -64 11 -60"/><path class="ocu" d="M4 -68h9v9a3 3 0 0 1 -3 3h-3a3 3 0 0 1 -3 -3z"/>'}</g>
    <path class="osk" d="M-4 -88h8v7q-4 3 -8 0z"/><circle class="osk" cx="0" cy="-96" r="11"/><path class="ohr" d="M-11.5 -95Q-13 -109 0 -109Q13 -109 11.5 -95Q8 -102 1 -102Q-7 -102 -11.5 -95Z"/></g>`;
}
/** Masasında oturan kişi (arkadan; ekrana bakar) */
const ofSit = (c: string): string => `<g class="ofp" style="--c:${c}"><path class="oto" d="M-81 -42Q-80 -52 -70 -52H-58Q-48 -52 -47 -42L-49 -4H-79Z"/><g class="oty"><path class="oam" d="M-50 -42Q-38 -30 -24 -28"/></g><path class="oam" d="M-79 -42Q-82 -28 -70 -20"/><path class="osk" d="M-68 -58h8v8h-8z"/><circle class="ohr" cx="-64" cy="-67" r="12"/><path class="osk" d="M-54 -70q5 1 3 6q-1 3 -4 2z"/></g>`;

/** Bir masa: bölme, masa, ekran, lamba, sandalye ve (varsa) kişi */
function ofDesk(d: OfD): string {
  const lit = d.s === 'run' || d.s === 'open' || d.s === 'rest', wood = 'color-mix(in srgb,var(--gold) 26%,var(--surface))', met = 'color-mix(in srgb,var(--zero) 80%,var(--surface))';
  const pc = d.s === 'off' || d.s === 'none' ? 'color-mix(in srgb,var(--zero) 60%,var(--surface))' : `color-mix(in srgb,${d.c} 42%,var(--surface))`;
  const [mx, my] = ofP(-34, -8, 114), man = d.ask ? 'ask' : d.away || d.s === 'off' || d.s === 'none' ? '' : 'sit';
  const [sx, sy] = ofP(-22, 77, 72);
  return `<g class="ofd o-${d.s}${d.tag === 'BUGÜN DURDU' ? ' o-day' : ''}${lit ? ' lit' : ''}">${ofBox(-80, -48, 0, 158, 5, 74, pc)}${ofBox(-85, -48, 0, 5, 92, 74, pc)}
    ${ofBox(-68, -32, 0, 6, 64, 42, wood)}${ofBox(28, -30, 0, 40, 60, 42, met)}<path class="odr" d="M${ofP(31, 30, 28).join(' ')}L${ofP(65, 30, 28).join(' ')}M${ofP(31, 30, 14).join(' ')}L${ofP(65, 30, 14).join(' ')}"/>
    ${ofBox(-72, -35, 42, 144, 70, 5, wood)}<ellipse class="ogl" cx="${ofP(56, 4, 47)[0]}" cy="${ofP(56, 4, 47)[1]}" rx="34" ry="16"/>
    ${ofBox(-2, -20, 47, 22, 12, 2, met)}${ofBox(6, -17, 49, 6, 4, 12, met)}${ofBox(-37, -13, 58, 92, 4, 58, 'var(--ofm)')}
    <g transform="matrix(1,.5,0,1,${mx},${my})"><rect class="osb" width="86" height="54" rx="2"/>${ofScreen(d)}</g>
    <polygon class="okb" points="${ofG([ofP(-24, 12, 48), ofP(14, 12, 48), ofP(14, 26, 48), ofP(-24, 26, 48)])}"/>
    <g transform="translate(${ofP(62, -22, 47).join(',')})"><ellipse class="olb" cx="0" cy="0" rx="9" ry="4.5"/><path class="ols" d="M0 0L6 -30L-10 -46"/><path class="olh" d="M-20 -42L-6 -53L0 -44L-14 -33Z"/></g>
    <g class="ofc"><ellipse class="osh" cx="-64" cy="33" rx="27" ry="12"/><path class="ols" d="M-64 30V8"/>${ofBox(-20, 43, 24, 32, 32, 6, 'var(--ofm)')}</g>
    ${man === 'sit' ? ofSit(d.c) : ''}<g class="ofc" transform="matrix(1,.5,0,1,${sx},${sy})"><rect class="och" width="32" height="38" rx="7"/></g>
    ${man === 'ask' ? `<g transform="translate(-112,30)">${ofStand(d.c, true)}<g class="oqm"><rect x="-13" y="-146" width="26" height="26" rx="8"/><text x="0" y="-127" text-anchor="middle">?</text></g></g>` : ''}${d.s === 'stop' ? '<g class="oal"><path class="osw" d="M-30 -140L-13 -110H-47Z"/><path class="osx" d="M-30 -130V-122M-30 -116.5V-116"/></g>' : ''}</g>`;
}
const ofClock = (): string => {const t = new Date(), m = t.getMinutes(), h = (t.getHours() % 12) * 30 + m / 2; return `<circle class="ock" r="17"/><path class="och2" d="M0 0V-9" transform="rotate(${h})"/><path class="och2" d="M0 0V-13" transform="rotate(${m * 6})"/>`};

/** Sahne: telefonda 2 × 3 masa + altta mola köşesi; genişte 3 × 2 masa + sağda mola köşesi */
function ofScene(D: OfD[], wide: boolean, stale: boolean, alarm: boolean): string {
  const W = wide ? 1200 : 720, cw = wide ? 272 : 360, rh = wide ? 312 : 326, top = wide ? 262 : 262, cols = wide ? 3 : 2, rows = wide ? 2 : 3;
  const deskH = top - 150 + rows * rh, H = wide ? deskH + 14 : deskH + 262, at = (i: number): [number, number] => [cw / 2 + (i % cols) * cw, top + Math.floor(i / cols) * rh];
  const spot = (i: number): [number, number] => wide ? [880 + (i % 3) * 122, 452 + Math.floor(i / 3) * 186 + (i % 3 === 1 ? 26 : 0)] : [62 + i * 119, deskH + 176 + (i % 2) * 36];
  const pc = (v: number, t: number) => (v / t * 100).toFixed(2) + '%';
  const win = (x: number, y: number, k: number) => `<g transform="matrix(1,${k},0,1,${x},${y})"><rect class="owf" width="58" height="50" rx="3"/><path class="owg" d="M4 4H27V46H4ZM31 4H54V46H31Z"/></g>`;
  const sign = `<rect class="ofbd" x="-27" y="-17" width="54" height="34" rx="4"/><path class="obc" d="${alarm ? 'M0 -9V3M0 9V9.5' : stale ? 'M-9 0H9' : 'M-9 0L-3 7L10 -7'}"/>`; // duvar panosu: her şey yolunda ✓ · fren / durdurma ! · veri eski –
  const wall = wide ? `<path class="owl" d="M0 0H${W}V84H0Z"/><path class="osk0" d="M0 84H${W}"/>${[60, 200, 480, 620, 760, 1040].map(x => win(x, 16, 0)).join('')}<g transform="translate(410,42)">${ofClock()}</g><g transform="translate(940,42)">${sign}</g>`
    : `<path class="owl" d="M0 0H360V82L0 262Z"/><path class="owr" d="M360 0H720V262L360 82Z"/><path class="osk0" d="M0 262L360 82L720 262"/><path class="oed" d="M360 0V82"/>${win(28, 148, -.5)}${win(122, 101, -.5)}${win(540, 72, .5)}${win(634, 119, .5)}<g transform="matrix(1,-.5,0,1,262,66)">${ofClock()}</g><g transform="matrix(1,.5,0,1,452,60)">${sign}</g>`;
  const bx = (x: number, y: number, g: string) => `<g transform="translate(${x},${y})">${g}</g>`;
  const sofa = ofBox(-70, -30, 0, 140, 14, 52, 'var(--oso)') + ofBox(-70, -16, 0, 14, 44, 38, 'var(--oso)') + ofBox(-56, -16, 0, 112, 42, 24, 'var(--oso2)') + ofBox(56, -16, 0, 14, 44, 38, 'var(--oso)');
  const bar = ofBox(-60, -20, 0, 120, 40, 56, 'color-mix(in srgb,var(--gold) 26%,var(--surface))') + ofBox(-40, -12, 56, 34, 24, 34, 'var(--ofm)') + ofBox(14, -8, 56, 10, 10, 12, 'var(--surface)') + ofBox(32, -4, 56, 10, 10, 12, 'var(--surface)');
  const lounge = wide ? `${bx(1002, 540, ofPlate(-98, -98, 196, 196, 'oru'))}${bx(1104, 238, bar)}${bx(906, 238, sofa)}${ofPlant(1008, 262)}${ofPlant(1164, 372)}`
    : `<path class="oru" d="M360 ${deskH + 6}L712 ${deskH + 134}L360 ${deskH + 258}L8 ${deskH + 134}Z"/>${bx(206, deskH + 104, sofa)}${bx(520, deskH + 116, bar)}${ofPlant(360, deskH + 78)}`;
  const out = D.filter(d => d.away && !d.ask).map(d => {const [x, y] = spot(D.indexOf(d)); return [d, x, y] as [OfD, number, number]});
  const art = `<svg viewBox="0 0 ${W} ${H}" aria-hidden="true"><defs><pattern id="ofFl" width="88" height="44" patternUnits="userSpaceOnUse"><path class="oft" d="M0 22L44 0L88 22L44 44Z"/></pattern></defs><rect class="off0" width="${W}" height="${H}"/><rect width="${W}" height="${H}" fill="url(#ofFl)"/>${wall}
    ${D.map((d, i) => `<g transform="translate(${at(i).join(',')})">${ofDesk(d)}</g>`).join('')}${wide ? '' : ofPlant(360, 420) + ofPlant(360, 746)}${lounge}
    ${out.slice().sort((a, b) => a[2] - b[2]).map(([d, x, y]) => `<g transform="translate(${x},${y})">${ofStand(d.c, false)}</g>`).join('')}</svg>`;
  const lab = (d: OfD) => `<span class="ofn"><i style="background:${d.s === 'off' || d.s === 'none' ? 'var(--zero)' : d.c}"></i><b>${d.n}</b></span>${d.bars.length ? `<span class="ofx"><span>${d.bars.length} işlem</span> <b class="${cls(d.tl ? ofSum(d) : zc(ofSum(d)))}">${ofAmt(d)}</b></span>` : d.s === 'run' ? '<span class="ofx">Sinyal arıyor</span>' : ''}${d.ask ? '<span class="ofx am">Kararını bekliyor</span>' : ''}${d.why && !(d.ask && d.bars.length) ? `<span class="ofx${d.s === 'stop' ? ' dn' : ''}">${d.why}</span>` : ''}`;
  const btn = D.map((d, i) => {const [x, y] = at(i); return `<button type="button" class="ofb" data-of="${d.k}" style="left:${pc(x - cw / 2, W)};top:${pc(y - 150, H)};width:${pc(cw, W)};height:${pc(rh, H)}" aria-label="${d.n} masasını aç"><span class="ofw">${lab(d)}</span></button>`}).join('');
  const tag = out.map(([d, x, y]) => `<button type="button" class="ofg" data-of="${d.k}" style="left:${pc(x - 58, W)};top:${pc(y - 112, H)};width:${pc(116, W)};height:${pc(wide ? 164 : 160, H)}"><span>${d.n}</span></button>`).join('');
  return `<div class="ofs${wide ? ' ofwd' : ''}${stale ? ' ofz' : ''}${alarm ? ' ofal' : ''}">${art}${btn}${tag}</div>`;
}
const OF_TX: Record<OfSt, [string, string]> = {run: ['ÇALIŞIYOR', 'ok'], open: ['İŞLEMDE', 'ok'], rest: ['MOLADA', 'wn'], stop: ['DURDU', 'bad'], off: ['KAPALI', 'mu'], none: ['VERİ YOK', 'mu']};
function ofList(D: OfD[], stale: boolean): string {
  return `<div class="card ofl${stale ? ' old' : ''}">${D.map(d => {const [t, c] = d.why === 'Veri eski' ? ['VERİ ESKİ', 'mu'] : d.ask && d.s !== 'stop' ? ['KARAR BEKLİYOR', 'wn'] : d.tag ? [d.tag, d.tag === 'BUGÜN DURDU' ? 'wn' : 'bad'] : OF_TX[d.s];
    return `<div class="ofr1"><button type="button" class="ofq" data-of="${d.k}"><span class="ofi" style="--dc:${d.c}">${ic(d.i)}</span><span class="oft1"><b>${d.n}</b><small>${d.note}</small>${d.bars.length ? `<small class="ofm"><span>${d.bars.length} açık işlem</span> · <b class="${cls(d.tl ? ofSum(d) : zc(ofSum(d)))}">${ofAmt(d)}</b></small>` : ''}</span><em class="${c}">${t}</em></button>${d.ask ? `<button type="button" class="btn ofk" data-of="kural">${ic('i-rules')}Kurallar'da öneriyi gör</button>` : ''}</div>`}).join('')}</div>`;
}
/** Tek masaya ait olmayan iki bekçi: coine konan haber yasağı ve Spot ile Global'de çalışan trend avcısı */
function ofExtra(D: OfD[]): string {
  const H: any = (S as any).haber, L: any = S.strategies.live, G: any = (S as any).gspotr, b: any[] = H?.bans || [], can = (k: string) => D.some(d => d.k === k && (d.s === 'run' || d.s === 'open')), t0 = !!L?.trend?.on || !!G?.trend?.on, ts = !!L?.trend?.on && can('spot') && !akOn('spot'), tg = !!G?.trend?.on && can('gspot') && !akOn('global');
  const nh = !H ? 'Veri yok' : H.err ? 'Duyurular okunamadı; eldeki yasaklar sürer' : b.length ? `<span>${b.slice(0, 6).map(x => escH(x?.sym)).join(', ')}</span><span>${H.mode === 'uyari' ? ': yalnız uyarı' : ': 24 saat yeni alım yok'}</span>${b.length > 6 ? ` <span>ve ${b.length - 6} coin daha</span>` : ''}` : 'Kötü haberli coin yok';
  const nt = akOn('spot') && akOn('global') ? 'Al-kaç açık: trend avcısı yeni alım açmaz' : t0 && !ts && !tg ? 'Testi artıda ama masalar yeni alıma kapalı' : !t0 ? 'Geçmiş testi artıda değil ya da kapalı: alım yapmıyor' : ts && tg ? 'Spot ve Global masalarında açık' : ts ? 'Yalnız Spot masasında açık' : 'Yalnız Global masasında açık';
  const row = (i: string, n: string, t: string, e: string, c: string) => `<div class="ofr1"><div class="ofq"><span class="ofi" style="--dc:var(--muted)">${ic(i)}</span><span class="oft1"><b>${n}</b><small>${t}</small></span><em class="${c}">${e}</em></div></div>`;
  return `<h2 class="mh">${ic('i-shield')}Ortak bekçiler</h2><div class="card ofl">${row('i-info', 'Haber yasağı', nh, !H ? 'VERİ YOK' : b.length ? 'VAR' : H.err ? 'OKUNAMADI' : 'SAKİN', !H ? 'mu' : b.length || H.err ? 'wn' : 'ok')}${row('i-trend', 'Trend avcısı', nt, ts || tg ? 'AÇIK' : t0 ? 'BEKLİYOR' : 'KAPALI', ts || tg ? 'ok' : t0 ? 'wn' : 'mu')}</div>`;
}
function ofDraw() {
  const box = document.getElementById('ofisBody'); if (!box || !OF_ON) return;
  if (!S) {morph(box, `<div class="card">${skRows(5)}</div>`); return}
  if (ofLocked()) {morph(box, `<div class="card"><div class="empty">${ic('i-lock')}<div>Ofisi görmek için önce gerçek hesabın kilidini aç.</div></div></div>`); return}
  const wide = (OF_W = box.clientWidth || OF_W) >= 620, stale = !(+S.updated > 0) || Date.now() - +S.updated > OF_STALE, P: any = (S as any).port || {}, stop = stopAll(), hold = !stop && P.hold === true, D = ofDesks();
  const say = (c: string, i: string, b: string, t: string) => `<div class="alert ${c}">${ic(i)}<div><b>${b}</b> <span>${t}</span></div></div>`;
  morph(box, `${stale ? say('amb', 'i-clock', 'Veri eski.', +S.updated > 0 ? `Bot sessiz, son kayıt ${ago(S.updated)}. Ofis son bilinen durumu gösteriyor.` : 'Bot henüz çalışmadı.') : ''}${stop ? say('red', 'i-stop', 'Hepsini durdur açık.', 'Hiçbir masa yeni işlem açmaz; eldekiler korunur.') : hold ? say('red', 'i-shield', 'Portföy freni devrede.', escH(portWhy() || 'Yeni işlem açılmaz; eldekiler korunur.')) : ''}
    ${ofScene(D, wide, stale, stop || hold)}<h2 class="mh">${ic('i-list')}Masaların durumu<span class="hsum">${stale ? 'son bilinen' : 'dokun, aç'}</span></h2>${ofList(D, stale)}${ofExtra(D)}`);
}
/** Özet'teki giriş kartı (hesap açıkken; masa bilgisi içermez) */
const ofEntry = (): string => ofLocked() ? '' : `<button type="button" class="card dnin ofin" data-of="open"><span class="kmi" style="--kc:var(--acc)">${ic('i-desktop')}</span><span class="dnt"><b>Canlı Ofis</b><small>Masaların şu an ne yaptığını izle</small></span>${ic('i-chev')}</button>`;
/** Kapanan ofisin çizimi silinir: gizli sayfada tutar ve durum kalmaz */
function ofClear() {const b = document.getElementById('ofisBody') as any; b.innerHTML = ''; b._m = null}
function showOfis(on: boolean) {
  OF_ON = on; OF_RET = OF_OV = false; overlayView(on);
  mainShow(on); document.getElementById('ofisv').hidden = !on; document.querySelector('header').hidden = on;
  clearInterval(OF_T); if (on) {ofDraw(); scrollTo(0, OF_Y); OF_T = setInterval(ofTick, 5000)} else {OF_Y = 0; ofClear(); scrollTo(0, 0); pollMarket()}
  navSave();
}
/** Veri yenilenince, canlı fiyat gelince ve 5 sn'de bir (saat, verinin yaşı); sayfa gizliyken çizmez */
function ofTick() {if (OF_ON && !document.hidden) ofDraw()}
/** Masanın mevcut ekranını açar; geri dönünce ofise dönülür */
function ofGo(k: string) {
  if (k === 'open') {OF_Y = 0; showOfis(true); return}
  if (ofLocked()) return;
  OF_Y = scrollY; OF_ON = false; clearInterval(OF_T); document.getElementById('ofisv').hidden = true; ofClear();
  if (k === 'kural') showKural(true); else if (k === 'atilim') showDen(true);
  else {VIEW = ({spot: 'spot', gspot: 'gspot', fut: 'fut', hisse: 'viop', simya: 'meme'} as Record<string, string>)[k] || 'home'; document.querySelector('header').hidden = false; overlayView(false); mainShow(false)}
  OF_RET = true; OF_OV = k === 'kural' || k === 'atilim'; ofBar(); navSave();
}
/** Ofisten açılan ekran kapanıyor mu: öyleyse ofise dönülür (true) */
function ofBack(): boolean {
  if (!OF_RET || OF_ON) return false;
  document.getElementById('denv').hidden = true; document.getElementById('kuralv').hidden = true; DN_ON = KM_ON = false; clearInterval(DN_T); VIEW = 'home'; showOfis(true); return true; // ofis kapanınca Özet'e dönülür
}
/** Masa ekranının üstündeki "Ofise dön" satırı (telefonun geri tuşu da aynı işi yapar) */
function ofBar() {const b = document.getElementById('ofBar'); if (b) b.hidden = !OF_RET || ['setv', 'histv', 'masav', 'denv', 'kuralv', 'ofisv'].some(id => !document.getElementById(id).hidden)}
function ofBind() {
  document.getElementById('closeOfis').onclick = () => showOfis(false);
  document.getElementById('ofRet').onclick = () => {ofBack()};
  document.addEventListener('click', e => {const b = (e.target as HTMLElement).closest?.('[data-of]') as HTMLElement; if (b) ofGo(b.dataset.of)});
  document.addEventListener('visibilitychange', () => {document.getElementById('ofisv').classList.toggle('ofhid', document.hidden); ofTick()});
  addEventListener('resize', () => {if (OF_ON && (document.getElementById('ofisBody').clientWidth >= 620) !== (OF_W >= 620)) ofDraw()});
}
