/* ---------- Hisse masası (OKX Global hisse/fon vadelisi: NVDA-USDT-SWAP gibi) ----------
 * Ayrı dosya (docs/hisse.js): app.js'teki ortak yardımcıları çalışırken kullanır.
 * Masa ayrı bir motor değildir: açıkken seçili semboller Futures masasının izlediği coinlere eklenir (bot/run.py lev_view).
 * Aynı sinyal kuralı, aynı bütçe, kaldıraç (sözleşmenin sınırı düşükse o), zarar durdur ve günlük/toplam zarar sınırı.
 * Ayar: buluttaki şifreli ayarlarda {hisse: {on, list}}; kapalı gelir. */
const HS_DEF: any = {on: false, auto: true, gate: true, list: [], pct: 50, max_pos: 5, kripto_max: 5};
/** Hisse payı (0–0.9): masa açıkken Futures kasasının hisseye ayrılan oranı (bot: settings.hisse_pct) */
const hsPct = (): number => {const v = hsSet(); if (!v.on || !v.list.length) return 0; const p = +v.pct; return !isFinite(p) ? 0.5 : p <= 0 ? 0 : Math.min(90, Math.max(10, p)) / 100};
// (liste dizi değilse / içinde metin olmayan öğe varsa ekran çökmesin: bozuk ayar boş liste gibi görünür)
const hsSet = (): any => {const h = ((orig || S?.settings) as any)?.hisse, v: any = {...HS_DEF, ...(h && typeof h === 'object' && !Array.isArray(h) ? h : {})}; v.list = Array.isArray(v.list) ? v.list.filter((x: any) => typeof x === 'string' && x) : []; v.manual = v.list;
  // Otomatik seçim açıksa (varsayılan) botun haftalık testinin seçtikleri izlenir; test artı hisse bulamadıysa elle liste (bot: settings.hisse_list)
  const pk = hsAuto(); if (v.auto !== false && pk.length) v.list = pk; v.isAuto = v.auto !== false && pk.length > 0; return v};
/** Botun haftalık hisse testi (özet: hsec) — {ts, days, r: {SYM: [getiri %, iki yarının kötüsü %, işlem, düşüş %, kaldıraç]}, pick} */
const hsSec = (): any => {const h = (S as any)?.hsec; return h && typeof h === 'object' && h.r ? h : null};
const hsBoth = (t: any) => Array.isArray(t) && +t[0] > 0 && +t[1] > 0;
const hsAuto = (): string[] => {
  const ak = ((orig || S?.settings) as any)?.alkac;
  if (!ak || ak.on !== false) return ['NVDA', 'TSM', 'AVGO', 'GOOGL', 'AAPL', 'MSFT', 'AMZN', 'META', 'TSLA', 'AMD', 'NFLX', 'COIN'];
  const h = hsSec(), r = h?.r || HS_TEST;
  return (h?.pick || []).filter((x: any) => typeof x === 'string' && x && (!r[x] || hsBoth(r[x]))).slice(0, 8);
};
/** Geçmiş test (14.12.2026, Futures çekirdek kuralı, 3x, OKX saatlik verisi, liste tarihinden bugüne): sembol → [tüm dönem %, son yarı %] */
const HS_TEST: Record<string, [number, number]> = {};
let HS_INS: {s: string, l: number}[] = [];
let HS_INS_T = 0;

/** OKX'teki hisse/fon vadelileri (instCategory 3) ve en yüksek kaldıraçları; günde bir alınır, cihazda saklanır */
/** Futures kuralının hisselerdeki geçmiş testi (docs/hisse_test.json, Claude'un çalıştırdığı 90 günlük test): [getiri %, iki yarının kötüsü %, işlem, en büyük düşüş %] */
async function hsTestLoad(): Promise<void> {
  const h = hsSec();
  if (h) {for (const [k, v] of Object.entries(h.r)) HS_TEST[k] = v as any; return}
  if (Object.keys(HS_TEST).length) return;
  try {const j = await (await fetch('hisse_test.json?t=' + Math.floor(Date.now() / 3600_000))).json(); for (const [k, v] of Object.entries(j?.r || {})) HS_TEST[k] = v as any} catch (e) {}
}
async function hsLoad(force = false): Promise<void> {
  if (!HS_INS.length) {try {const c = JSON.parse(localStore('masal_hs_ins') || 'null'); if (c && c.l) {HS_INS = c.l; HS_INS_T = c.t || 0}} catch (e) {}}
  if (!force && HS_INS.length && Date.now() - HS_INS_T < 86400_000) return;
  try {
    const j = await (await fetch('https://www.okx.com/api/v5/public/instruments?instType=SWAP')).json();
    const l = (j?.data || []).filter((i: any) => i.instCategory === '3' && i.state === 'live' && /-USDT-SWAP$/.test(i.instId))
      .map((i: any) => ({s: i.instId.split('-')[0], l: +i.lever || 0})).sort((a: any, b: any) => a.s.localeCompare(b.s));
    if (l.length) {HS_INS = l; HS_INS_T = Date.now(); localStore('masal_hs_ins', JSON.stringify({t: HS_INS_T, l}))}
  } catch (e) {}
}
const hsLev = (s: string) => HS_INS.find(i => i.s === s)?.l || 0;
/** Hisse kırılımı: haftalık hisse testi seçer (hsec.hbrk); null → Futures kuralının kırılımı (ortak) */
const hsBrk = (): string => {const a: any = ((orig || S?.settings) as any)?.alkac || (S as any)?.alkac; if (a && a.on !== false) return `${hrs(akSaved('hisse', 'look'))} sa · Al-kaç`;
  const h: any = (S as any)?.hsec, b = h && 'hbrk' in h ? h.hbrk : 48;
  return b ? `${b} sa · hisseye özel` : `${(S as any)?.kyen?.core?.brk_h || 36} sa · ortak`};
/** Hisse mi: seçili liste, OKX hisse listesi ya da botun haftalık testindeki semboller (OKX listesi inmeden de, listeden çıkan hisse kripto sayılmaz) */
const hsIsStock = (s: string): boolean => {const r = (S as any)?.hsec?.r; return hsSet().list.includes(s) || HS_INS.some(i => i.s === s) || !!(r && Object.prototype.hasOwnProperty.call(r, s))};

/** 1.196.0: ileriye dönük test artıda değilse bot yeni hisse girişini kapatır (bot: hisse_sec.allow); elle listede de geçerli, hisse.gate ile kapatılır */
const hsHold = (): boolean => {const a: any = ((orig || S?.settings) as any)?.alkac || (S as any)?.alkac; if (a && a.on !== false) return false; const v = hsSet(); return !!v.on && v.gate !== false && (S as any)?.hsec?.closed === true};
const hsFwd = (): string => {const f: any = (S as any)?.hsec?.fwd; return !f ? 'ilk test sürüyor' : f.err ? 'yapılamadı; yeniden denenecek' : `${f.pnl >= 0 ? '+' : '−'}%${nf(Math.abs(+f.pnl || 0), 1)} · ${+f.weeks || 0} hafta · ${+f.n || 0} işlem`};

function renderHisse(): string {
  const v = hsSet(), set: any = (orig || S?.settings) as any, lvs = set?.lev || {}, R = liveF((S as any)?.levr);
  const locked = !!(S as any)?.live_z && !pw, n = v.list.length, futOn = lvs.on !== false;
  const st = !v.on ? 'Kapalı' : !n ? 'Hisse seçilmedi' : !futOn ? 'Futures masası kapalı' : R?.dead ? 'Futures masası durdu' : R?.halt ? 'Bugün durdu: günlük zarar sınırı' : hsHold() ? 'Yeni giriş kapalı' : n + ' hisse izleniyor';
  const steps = [
    [n > 0, 'Hisseler', n ? n + (v.isAuto ? ' hisse · otomatik seçim' : ' hisse seçili') : 'izlenecek hisseleri seç', 'hsPick'],
  ].map(([ok, t, s, id]) => `<button type="button" class="vistep${ok ? ' ok' : ''}" id="${id}"><span>${ic(ok ? 'i-check' : 'i-list')}</span><div><b>${t}</b><small>${s}</small></div>${ic('i-chev')}</button>`).join('')
    // Masa: açık/kapalı tek bakışta anlaşılsın diye anahtar düğme (yeşil AÇIK / gri KAPALI)
    + `<button type="button" class="hson${v.on ? ' on' : ''}" id="hsOn"><span>${ic('i-power')}</span><div><b>Masa ${v.on ? 'AÇIK' : 'KAPALI'}</b><small>${v.on ? (hsHold() ? 'ileriye dönük test artıda değil; yeni otomatik giriş yok' : 'sinyal gelince işlem açar') : 'yeni işlem açmaz'}</small></div><i class="track"><i></i></i></button>`;
  const tiles = n ? `<div class="hsgrid hsmine">${v.list.map((s: string) => hsTile(s, false)).join('')}</div>` : '';
  const info = `<div class="xfs"><div class="xinfo">
      <div class="hspct" id="hsPct" role="button">${ic('i-wallet')}<span>Hisse payı</span><b>${(() => {const p = hsPct(); return !v.on ? 'masa kapalı' : p ? `%${Math.round(p * 100)} · şu an ${U(futSplit()[1], 2)}` : 'Futures ile ortak'})()} ›</b></div>
      <div class="hspct" id="hsMax" role="button">${ic('i-coins')}<span>Pozisyon hakkı</span><b>${hsPct() ? `${hsMx(v.max_pos)} hisse · ${hsMx(v.kripto_max)} kripto` : `ortak · toplam ${escH(lvs.max_pos ?? 8)}`} ›</b></div>
      <div>${ic('i-trend')}<span>Kırılım</span><b>${hsBrk()}</b></div>
      <div class="hspct" id="hsGate" role="button">${ic('i-shield')}<span>Test kapısı</span><b>${(() => {const a: any = ((orig || S?.settings) as any)?.alkac || (S as any)?.alkac; return a && a.on !== false ? 'Al-kaç açık · kapı yeni alımı kesmez' : v.gate !== false ? 'açık' : 'kapalı'})()} ›</b></div>
      <div>${ic('i-trend')}<span>İleriye dönük test</span><b>${hsFwd()}</b></div>
      <div>${ic('i-layers')}<span>Kaldıraç</span><b>${escH(lvs.real_lev ?? 3)}x izole</b></div>
      <div>${ic('i-stop')}<span>Toplam zarar sınırı</span><b>${U(levRisk(lvs)[1], 2)} · ortak</b></div>
      <div>${ic('i-clock')}<span>İşlem saati</span><b>7/24 · hafta sonu yeni giriş yok</b></div></div></div>`;
  const pos = locked ? [] : (R?.positions || []).filter((p: any) => hsIsStock(p.sym));
  const fr = freshFx('hs', pos.map((p: any) => p.sym)), prow = pos.map((p: any) => levRow(p, fr(p.sym))).join(''), upl = pos.reduce((a: number, p: any) => a + (+p.pnl || 0), 0); // Futures'taki satırın aynısı: sola kaydır Kapat, dokun grafik + Ekle
  const trades = locked ? [] : (R?.trades || []).filter((t: any) => hsIsStock(t.sym));
  // Diğer masa sekmeleri gibi en üstte komuta özeti (nöbetçiler, kutular, saat şeridi) ve Ajan masası düğmesi (cmdScoped)
  return `${typeof cmdScoped === 'function' ? cmdScoped('hs') : ''}
    <h2 class="mh">${ic('i-trend')}Hisse vadelisi<span class="hsum">OKX Global · USDT</span></h2>
    <div class="card mdesk">
      <div class="vihd"><b>${st}</b><em class="${v.on ? 'on' : ''}">${v.on ? 'AÇIK' : 'KAPALI'}</em></div>
      <div class="visteps">${steps}</div>${tiles}${info}
      <p class="mnote">${ic('i-shield')}${(() => {const a: any = ((orig || S?.settings) as any)?.alkac || (S as any)?.alkac; return a && a.on !== false ? `Al-kaç açık: hisse ${hrs(akSaved('hisse', 'look'))} saatlik kırılımla alınır; ${akEnd('hisse')}. Günlük ve toplam zarar sınırı Futures ile ortak.` : 'Futures masasının stop, hedef ve korumaları geçerli (kırılım hisseye özel, haftada bir test edilir): zarar durdur borsada kayıtlı, günlük ve toplam zarar sınırı ortak. Hisse sınırı seçilen kaldıraçtan düşükse o kullanılır.'})()}</p></div>
    ${jobCard('lev', true)}${prow ? `<h2 class="mh">${ic('i-coins')}Hisse pozisyonları<span class="hsum ${cls(upl)}">${pos.length} açık · ${sgnU(upl)}</span></h2><div class="card list gpos">${prow}</div><p class="hint" style="margin:6px 2px 0">Eklemek için satırdaki Ekle'ye, kapatmak için satırı sola kaydır. Yeni pozisyon için yukarıdaki hisse kutusuna dokun.</p>` : ''}
    ${v.on ? levFlow(true) : ''}${deskTrades('hstr', trades, 'lev', v.on ? 'Henüz kapanan hisse işlemi yok; sinyal gelince açılır' : '')}`;
}

function hsTile(s: string, on: boolean): string {
  const t = HS_TEST[s], l = hsLev(s);
  const sub = [l ? l + 'x' : '', t ? (t[0] >= 0 ? '+' : '−') + '%' + nf(Math.abs(t[0]), 0) : ''].filter(Boolean).join(' · ');
  return `<button type="button" class="hst${on ? ' on' : ''}${t ? (t[0] > 0 && t[1] > 0 ? ' up' : t[0] < 0 ? ' dn' : '') : ''}" data-s="${escH(s)}">${cico(s + '-USDT')}<b>${escH(s)}</b><small>${sub || '—'}</small></button>`;
}

/** Hisse seçimi: arama, önerilenler, dokun-seç; Kaydet'e basınca buluta yazılır */
async function hsOpenPick() {
  const v = hsSet(), sel = new Set<string>(v.list), sec = hsSec();
  let auto = v.auto !== false;
  await hsTestLoad();
  const tested = Object.keys(HS_TEST).length > 0;
  let F = 'all';
  const FL: [string, string, (s: string) => boolean][] = [
    ['all', 'Tümü', () => true],
    ['sel', 'Seçili', s => sel.has(s)],
    ['test', 'Test artı', s => !!HS_TEST[s] && HS_TEST[s][0] > 0 && HS_TEST[s][1] > 0],
    ['x10', '≤10x', s => hsLev(s) > 0 && hsLev(s) <= 10],
    ['x20', '20x', s => hsLev(s) > 10 && hsLev(s) <= 25],
    ['x50', '50x+', s => hsLev(s) > 25],
  ];
  const draw = () => {
    const q = ((document.getElementById('hsQ') as HTMLInputElement)?.value || '').trim().toUpperCase();
    const all = [...new Set([...v.list, ...HS_INS.map(i => i.s)])], fl = FL.find(f => f[0] === F)[2];
    document.querySelectorAll<HTMLElement>('#hsF [data-f]').forEach(b => b.classList.toggle('on', b.dataset.f === F));
    const l = all.filter(s => (!q || s.includes(q)) && fl(s)).sort((a, b) => (+sel.has(b) - +sel.has(a)) || ((HS_TEST[b]?.[0] ?? -1e9) - (HS_TEST[a]?.[0] ?? -1e9)) || a.localeCompare(b));
    const g = document.getElementById('hsAll');
    if (g) g.innerHTML = l.length ? l.map(s => hsTile(s, sel.has(s))).join('') : `<div class="empty" style="grid-column:1/-1">${ic('i-eye')}<div>${HS_INS.length ? 'Eşleşen hisse yok' : 'Hisse listesi OKX\'ten alınamadı; internet bağlantısını kontrol et'}</div></div>`;
    const c = document.getElementById('hsCnt'); if (c) c.textContent = String(sel.size);
  };
  hsSheet('i-list', 'Hisse seçimi', `<div class="xfs">
    <p class="hint" style="margin-top:0">${HS_INS.length || 255} hisse ve fon. Kutudaki sayı en yüksek kaldıraç${tested ? ', yüzde Futures kuralının bu hissedeki 90 günlük geçmiş testi (yeşil: iki yarıda da artı)' : ''}. En çok 40 seçilir.</p>
    <button type="button" class="hson hsauto${auto ? ' on' : ''}" id="hsAuto"><span>${ic('i-refresh')}</span><div><b>Otomatik seçim</b><small>${(S as any)?.settings?.alkac?.on !== false ? 'Al-kaç açık: ölçülen likit 12 hisse izlenir; eski haftalık seçim kullanılmaz' : sec ? `haftada bir test · son: ${new Date(sec.ts * 1000).toLocaleDateString('tr-TR')} · ${hsAuto().length} hisse` : 'bot ilk testi yapınca devreye girer'}</small></div><i class="track"><i></i></i></button>
    <input class="inp" id="hsQ" type="search" autocomplete="off" spellcheck="false" placeholder="Ara: NVDA, TSLA, SPY…">
    <div class="hsf" id="hsF">${FL.filter(f => tested || f[0] !== 'test').map(f => `<button type="button" data-f="${f[0]}">${f[1]}</button>`).join('')}</div>
    <div class="hsbar">${tested ? `<button type="button" class="btn" id="hsRec">${ic('i-star')}Önerilenler</button>` : ''}<button type="button" class="btn" id="hsClr">${ic('i-del')}Temizle</button></div>
    <div class="hsgrid" id="hsAll"></div>
    <button class="btn primary xgo" id="hsSave">${ic('i-check')}Kaydet · <span id="hsCnt">${sel.size}</span> hisse</button></div>`);
  draw();
  document.getElementById('hsAuto').onclick = () => {auto = !auto; document.getElementById('hsAuto').classList.toggle('on', auto);
    if (auto && hsAuto().length) {sel.clear(); hsAuto().forEach(s => sel.add(s))} else if (!auto) {sel.clear(); v.manual.forEach((s: string) => sel.add(s))} draw()};
  if (!HS_INS.length) {await hsLoad(true); draw()}
  (document.getElementById('hsQ') as HTMLInputElement).oninput = draw;
  document.getElementById('hsAll').onclick = e => {
    const b = (e.target as HTMLElement).closest('[data-s]') as HTMLElement; if (!b) return;
    const s = b.dataset.s;
    if (auto) {auto = false; document.getElementById('hsAuto').classList.remove('on')} // elle değişiklik: otomatik seçim kapanır
    if (sel.has(s)) sel.delete(s); else if (sel.size >= 40) {toast('En çok 40 hisse seçilir'); return} else sel.add(s);
    b.classList.toggle('on', sel.has(s)); const c = document.getElementById('hsCnt'); if (c) c.textContent = String(sel.size);
  };
  const rec = document.getElementById('hsRec');
  if (rec) rec.onclick = () => {
    const r = Object.entries(HS_TEST).filter(([s, t]) => t[0] > 0 && t[1] > 0 && HS_INS.some(i => i.s === s)).sort((a, b) => b[1][0] - a[1][0]).slice(0, 12).map(x => x[0]);
    if (auto) {auto = false; document.getElementById('hsAuto').classList.remove('on')}
    r.forEach(s => {if (sel.size < 40) sel.add(s)}); draw();
  };
  document.getElementById('hsF').onclick = e => {const b = (e.target as HTMLElement).closest('[data-f]') as HTMLElement; if (b) {F = b.dataset.f; draw()}};
  // Temizle: önce arama ve süzgeç; ikinci basışta (arama boşken) seçimi siler
  document.getElementById('hsClr').onclick = () => {
    const q = document.getElementById('hsQ') as HTMLInputElement;
    if (q.value || F !== 'all') {q.value = ''; F = 'all'} else {sel.clear(); if (auto) {auto = false; document.getElementById('hsAuto').classList.remove('on')}}
    draw();
  };
  document.getElementById('hsSave').onclick = async () => {
    if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
    // Otomatik açıkken elle liste korunur (otomatik seçim kapanınca o geçerli olur)
    const list = auto ? v.manual.slice(0, 40) : [...sel].slice(0, 40);
    const ok = await cloudPatch(o => {(o as any).hisse = {...HS_DEF, ...((o as any).hisse || {}), list, auto}}, auto ? 'Hisse seçimi otomatik' : 'Hisse listesi güncellendi');
    if (ok) {hsClose(); toast(auto ? 'Otomatik seçim açık: bot haftada bir test edip seçer' : list.length + ' hisse kaydedildi'); hsDraw()} else toast('Kaydedilemedi, tekrar dene', patchWhy());
  };
}

async function hsToggle() {
  const v = hsSet();
  if (!v.on && !v.list.length) {toast('Önce izlenecek hisseleri seç'); hsOpenPick(); return}
  if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
  const on = !v.on;
  const ok = await cloudPatch(o => {(o as any).hisse = {...HS_DEF, ...((o as any).hisse || {}), on}}, on ? 'Hisse masası açıldı' : 'Hisse masası kapatıldı');
  if (ok) {toast(on ? 'Hisse masası açıldı; sinyal gelince işlem açar' : 'Hisse masası kapatıldı; açık pozisyonlar kurallarıyla yönetilir'); hsDraw()} else toast('Kaydedilemedi, tekrar dene', patchWhy());
}

/** Hisse payı seçimi: Futures parasının ne kadarı hisselere ayrılsın (kese ayrımı; para eklendikçe ikisi birlikte büyür) */
function hsOpenPct() {
  const cur = Math.round((+hsSet().pct >= 0 ? +hsSet().pct : 50));
  const opts: [number, string, string][] = [[0, 'Ortak', 'ayrım yok'], [25, '%25', 'çoğu kripto'], [50, '%50', 'yarı yarıya'], [75, '%75', 'çoğu hisse']];
  hsSheet('i-wallet', 'Hisse payı', `<div class="xfs"><p class="hint" style="margin-top:0">Futures parası iki keseye ayrılır: hisseler bu payla, kripto kalanla işlem açar; biri ötekinin parasını kullanmaz. Para ekledikçe iki kese birlikte büyür. Zarar sınırları ortak kalır.</p>
    <div class="hsf hspc">${opts.map(([p, n, d]) => `<button type="button" data-p="${p}" class="${p === cur ? 'on' : ''}"><b>${n}</b><small>${d}</small></button>`).join('')}</div></div>`);
  document.querySelectorAll<HTMLElement>('.hspc [data-p]').forEach(e => e.onclick = async () => {
    if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
    const pct = +e.dataset.p;
    const ok = await cloudPatch(o => {(o as any).hisse = {...HS_DEF, ...((o as any).hisse || {}), pct}}, 'Hisse payı: ' + (pct ? '%' + pct : 'ortak'));
    if (ok) {hsClose(); toast(pct ? `Hisse payı %${pct}` : 'Hisse ve kripto ortak bütçe'); hsDraw()} else toast('Kaydedilemedi, tekrar dene', patchWhy());
  });
}

/** Test kapısı: ileriye dönük test artıda değilken yeni otomatik giriş durur; kapatmak kullanıcının açık seçimi */
function hsOpenGate() {
  const cur = hsSet().gate !== false;
  hsSheet('i-shield', 'Test kapısı', `<div class="xfs"><p class="hint" style="margin-top:0">${(() => {const a: any = ((orig || S?.settings) as any)?.alkac || (S as any)?.alkac; return a && a.on !== false ? 'Al-kaç açıkken bu kapı yeni hisse alımını kesmez. Kayıtlı seçim durur; Al-kaç kapanınca yeniden geçerli olur. Son sonuç: ' + hsFwd() + '.' : 'Açıkken bot yalnız ileriye dönük test artıdaysa yeni hisse alır. Son sonuç: ' + hsFwd() + '. Kapatırsan bot test zarardayken de gerçek parayla yeni hisse alır.'})()}</p>
    <div class="hsf hspc hsmx">${[[true, 'Açık', 'önerilen'], [false, 'Kapalı', 'teste bakmaz']].map(([g, n, d]) => `<button type="button" data-g="${g ? 1 : 0}" class="${g === cur ? 'on' : ''}"><b>${n}</b><small>${d}</small></button>`).join('')}</div></div>`);
  document.querySelectorAll<HTMLElement>('.hspc [data-g]').forEach(e => e.onclick = async () => {
    if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
    const gate = e.dataset.g === '1';
    const ok = await cloudPatch(o => {(o as any).hisse = {...HS_DEF, ...((o as any).hisse || {}), gate}}, gate ? 'Hisse test kapısı açıldı' : 'Hisse test kapısı kapatıldı');
    if (ok) {hsClose(); toast(gate ? 'Test kapısı açık' : 'Test kapısı kapalı: bot teste bakmadan alır'); hsDraw()} else toast('Kaydedilemedi, tekrar dene', patchWhy());
  });
}

const hsMx = (x: any) => Math.min(10, Math.max(1, +x || 5));
/** Pozisyon hakları: hisseler ve kripto ayrı sayılır; biri ötekinin yerini doldurmaz */
function hsOpenMax() {
  if (!hsPct()) {toast('Önce hisse payını seç; ortak bütçede haklar da ortak'); hsOpenPct(); return}
  const v = hsSet(), cur: any = {max_pos: hsMx(v.max_pos), kripto_max: hsMx(v.kripto_max)};
  const grp = (k: string, t: string) => `<div class="xlab">${t}</div><div class="hsf hspc hsmx">${[3, 4, 5, 6].map(n => `<button type="button" data-k="${k}" data-m="${n}" class="${n === cur[k] ? 'on' : ''}"><b>${n}</b><small>pozisyon</small></button>`).join('')}</div>`;
  hsSheet('i-coins', 'Pozisyon hakkı', `<div class="xfs"><p class="hint" style="margin-top:0">Hisseler ve kripto aynı anda en çok bu kadar pozisyon açar; biri ötekinin yerini doldurmaz. Pozisyon başına teminat kendi kesesinin bu sayıya bölünmüşü kadardır.</p>
    ${grp('max_pos', 'Hisse')}${grp('kripto_max', 'Kripto (Futures coinleri)')}</div>`);
  document.querySelectorAll<HTMLElement>('.hsmx [data-m]').forEach(e => e.onclick = async () => {
    if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
    const k = e.dataset.k, m = +e.dataset.m;
    const ok = await cloudPatch(o => {(o as any).hisse = {...HS_DEF, ...((o as any).hisse || {}), [k]: m}}, (k === 'max_pos' ? 'Hisse' : 'Kripto') + ' pozisyon hakkı: ' + m);
    if (ok) {document.querySelectorAll<HTMLElement>(`.hsmx [data-k="${k}"]`).forEach(b => b.classList.toggle('on', b === e)); toast(`${k === 'max_pos' ? 'Hisselerde' : 'Kriptoda'} en çok ${m} pozisyon`); hsDraw()} else toast('Kaydedilemedi, tekrar dene', patchWhy());
  });
}

function hsBind() {
  const b = (id: string, f: () => void) => {const e = document.getElementById(id); if (e) e.onclick = f};
  b('hsGate', hsOpenGate); b('hsPct', hsOpenPct); b('hsMax', hsOpenMax);
  b('hsPick', hsOpenPick); b('hsOn', hsToggle);
  // Seçili hisse kutusu: elle pozisyon aç (Futures'taki "Aç" ile aynı pencere: yön, tutar, onay); izlenmiyorsa seçim açılır
  const m = document.querySelector('.hsmine') as HTMLElement; if (m) m.onclick = e => {const t = (e.target as HTMLElement).closest<HTMLElement>('[data-s]'); const s = t?.dataset.s;
    const w = ((S as any)?.lev?.watch || []).find((x: any) => x.sym === s);
    if (s && (w || ((S as any)?.levr?.positions || []).some((x: any) => x.sym === s))) openLevOpen(s, w?.up === false ? -1 : 1);
    else if (s && hsShut()) toast('ABD borsası kapalı: hisselerde yeni işlem açılmaz');
    else if (s) toast(hsSet().on ? 'Bu hisse bir sonraki turda izlenmeye başlar; birazdan tekrar dene' : 'Önce Hisse masasını aç'); else hsOpenPick()};
}

function hsSheet(icon: string, title: string, html: string) {
  const q = document.getElementById('qsh'); q.dataset.n = ''; qHead(icon, 'Kapat');
  document.getElementById('qTitle').textContent = title; document.getElementById('qText').innerHTML = html; q.hidden = false;
}
const hsClose = () => {document.getElementById('qsh').hidden = true};

/** Hisse sekmesi (OKX hisse vadelisi) ve alt sekmedeki kısa durum */
function hsDraw() {
  if (typeof isGuest === 'function' && isGuest()) return; // misafir: sekme yazısını renderGuest yazar
  const t = document.getElementById('dkViop') as any, h = hsSet();
  // diğer sekmeler gibi para: Futures kasasının hisse payı (Toplam varlıktaki Hisse dilimiyle aynı hesap)
  const R: any = typeof liveF === 'function' ? liveF((S as any)?.levr) : null, hp = hsPct();
  const s = dkTxt(!h.on || !h.list.length ? 'kapalı' : R && hp > 0 ? (v => nf(v, Math.abs(v) > 0.005 && Math.abs(v) < 10 ? 2 : 0) + ' USDT')(+futSplit()[1] || 0) : h.list.length + ' hisse');
  if (t && t._t !== s) {t.textContent = s; t._t = s}
  if (VIEW !== 'viop') return;
  if (!HS_INS.length) hsLoad().then(() => {if (HS_INS.length) hsDraw()});
  if (!Object.keys(HS_TEST).length) hsTestLoad().then(() => {if (Object.keys(HS_TEST).length) hsDraw()});
  const b = document.getElementById('viopBody');
  if (b && setH(b, renderHisse())) hsBind();
}
