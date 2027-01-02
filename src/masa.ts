/* ---------- Masa ekranları: ortak kalıp (Spot · Global · Simya; Atılım ve Hisse'nin aynı parçaları deneme.ts'te) ----------
 * Ayrı dosya (docs/masa.js, app.js'ten önce yüklenir): app.js'teki ortak yardımcıları yalnız çalışırken kullanır.
 * 1.260.0: beş masada TEK kalıp ve aynı sıra: masa kartı → açık pozisyonlar → (Atılım / Hisse: canlı grafik) → radar → kapılar (yeni alım neden
 * var / yok) → ajanlar → (Atılım / Hisse: kaldıraç · Simya: akış) → kural → bakiye seyri → sonuçlar → işlemler → coinler → notlar.
 * Ortak parçalar: pozisyon satırı posRow, masa düğmesi msRun, açıklama nasH, kapı / ajan satırı msGateH / msAgentH. Masanın rengi kabındadır
 * (#mainv, #gspotv, #denv[data-m], #memev içinde --acc): yeni parçada sabit renk yazma. Yeni bir engel eklenirse msGates'e yazılır: ekranda neden alınmadığı hep oradan okunur. */
type MsK = 'spot' | 'global' | 'atilim' | 'ahis' | 'simya';
/** Masa → [ad, simge, bölüm, ayar sekmesi, yer] */
const MS: Record<MsK, [string, string, string, string, string]> = {spot: ['Spot', 'i-coins', 'spot', 'spot', 'OKX TR'], global: ['Global', 'i-globe', 'gspot', 'gspot', 'OKX Global'],
  atilim: ['Atılım', 'i-flag', 'fut', 'fut', 'OKX Global vadeli'], ahis: ['Hisse', 'i-trend', 'viop', 'viop', 'OKX hisse vadeli'], simya: ['Simya', 'i-bolt', 'meme', 'meme', 'Solana']};
const msOn = (k: MsK): boolean => {const st = kmSt(); return k === 'spot' ? true : k === 'global' ? st.gspot?.on !== false : k === 'simya' ? !!(mmSet().on && mmSet().real) : !!dnSet(akK(k)).on};
const msX = (): any => {const x: any = S?.strategies?.live; return x && !x.locked ? x : null};
const msG = (): any => liveG((S as any)?.gspotr);
/** Masanın kısa durumu: [yazı, rozet sınıfı]. Bütün ekranlar buradan okur (sekme, Özet, Ajan masası, Ofis) */
function msState(k: MsK): [string, string] {
  if (k === 'atilim' || k === 'ahis') {const d = dnSt(akK(k)); return d[0] === 'ÇALIŞIYOR' && deskShort(k) ? [deskShort(k).toLocaleUpperCase('tr'), 'hold'] : d}
  if (!msOn(k)) return ['KAPALI', 'off'];
  if (k === 'simya') {const [s, , ok] = mmState(); return ok ? ['ÇALIŞIYOR', 'ok'] : [s.toLocaleUpperCase('tr'), 'hold']}
  const s = deskShort(k); return s ? [s.toLocaleUpperCase('tr'), 'hold'] : ['ÇALIŞIYOR', 'ok'];
}
const msHead = (k: MsK): string => {const [n, i, , , pl] = MS[k], [t, c] = msState(k); return `<h2 class="mh">${ic(i)}${n}<span class="hsum"><em class="rbadge">GERÇEK</em>${pl}</span><em class="kst s-${c}"><i></i>${t}</em></h2>`};

/** Masanın eldekileri: ortak biçim. Tutarlar masanın biriminde (Spot TL, öbürleri USDT) */
type MsP = {inst: string, sy: string, avg: number, now: number, val: number, cost: number, pnl: number, ts: number, lots: number, stop: string, tags: string, busy: boolean};
function msPos(k: 'spot' | 'global'): MsP[] {
  const tag = (p: any) => (p.lots > 1 ? `<i class="kd">${p.lots} alım</i>` : '') + (p.hand ? '<i class="kd hd">borsadan alındı</i>' : '');
  if (k === 'spot') return ((msX()?.positions || []) as any[]).map(p => {const now = sellPrice(p.inst, p.price), val = p.qty * now;
    return {inst: p.inst, sy: sym(p.inst), avg: +p.avg, now, val, cost: +p.cost, pnl: val - p.cost, ts: +p.since, lots: +p.lots || 1, tags: pq(p.inst) + tag(p), busy: !!SELLING[p.inst],
      stop: p.protected === true ? 'Zarar kes emri borsada' : p.protected === false ? 'Zarar kes emri kuruluyor' : ''}});
  return ((msG()?.positions || []) as any[]).map(p => ({inst: p.inst, sy: p.sym, avg: +p.avg, now: +p.px, val: +p.val, cost: +p.cost, pnl: +p.pnl, ts: +p.ts, lots: +p.lots || 1, tags: tag(p),
    busy: !!p.pending || Date.now() - (DESK_BUSY['gspotr:' + p.inst] || 0) < 60000, stop: p.gs ? `Zarar kes emri borsada ${msPx(+p.gs)}` : ''}));
}
const msPx = (v: number): string => nf(v, v >= 100 ? 2 : v >= 1 ? 4 : Math.min(14, 2 - Math.floor(Math.log10(v || 1))));
const msFm = (k: MsK) => k === 'spot' ? (v: number) => tlk(v) : (v: number) => U(v, 2);
const msSg = (k: MsK, v: number): string => k === 'spot' ? (Math.abs(v) < .005 ? '' : v < 0 ? '−' : '+') + tlk(Math.abs(v)) : sgnU(v);
/** Açık işlem satırı, beş masada tek biçim (1.260.0). Üstte simge · ad · değer ve kâr/zarar, altında boydan çubuk, en altta koruma notu ve Ekle.
 *  swb: satır sola kaydırılınca çalışan gizli Sat / Kapat düğmesi; bar: çubuğun işaretleri; sol / orta / sag: çubuğun altındaki yazılar */
type PosV = {id: string, fx?: string, swb: string, ico: string, sy: string, tags: string, sub: string, val: string, tl: string, pnl: number, amt: string, pct: string, busy: string, bar: string, sol: string, orta: string, sag: string, not: string, ekle: string};
const posRow = (p: PosV): string => `<div class="swr${swOpen === p.id ? ' open' : ''}${p.busy ? ' busy' : ''}" data-i="${escH(p.id)}"${p.fx || ''}>${p.swb}
    <div class="row pos swc prw">${p.ico}<div class="mid"><b><span class="sy">${p.sy}</span>${p.tags}</b><span>${p.sub}</span></div>
      <div class="end"><b>${p.val}</b><span class="pnl ${cls(p.pnl) || 'z'}"><i>${p.pnl >= 0 ? '▲' : '▼'}</i>${p.amt} <small>${p.pct}</small></span>${p.tl ? `<small class="etl">${p.tl}</small>` : ''}</div>
      <div class="prx"><div class="rng">${p.bar}</div><div class="rngl">${p.sol}<span>${p.orta}</span>${p.sag}</div>
        <div class="prf2"><div>${p.not}</div>${p.busy ? `<span class="sellst"><i class="spn"></i>${p.busy}</span>` : p.ekle}</div></div></div></div>`;
/** Uzun açıklama: satır kesilmez, "Nasıl okunur?" dokununca açılır (her masada aynı) */
const NAS: Record<string, boolean> = {};
const nasH = (id: string, h: string, t = 'Nasıl okunur?'): string => `<div class="nas${NAS[id] ? ' on' : ''}"><button type="button" data-nas="${id}" aria-expanded="${!!NAS[id]}">${ic('i-info')}<span>${t}</span>${ic('i-chev')}</button><div>${h}</div></div>`;
document.addEventListener('click', e => {const b = (e.target as HTMLElement).closest?.('[data-nas]') as HTMLElement; if (!b) return; const id = b.dataset.nas!; NAS[id] = !NAS[id];
  b.parentElement!.classList.toggle('on', NAS[id]); b.setAttribute('aria-expanded', String(NAS[id]))});
/** Masayı açan / kapatan anahtar, her masada aynı satır; at: düğmenin işi (data-* ya da id) */
const msRun = (at: string, on: boolean, t: string, d: string, warn = false): string => `<button type="button" class="hson mmon${on ? ' on' : ''}${warn ? ' kwarn' : ''}" ${at}><span>${ic('i-power')}</span><div><b>${t}</b><small>${d}</small></div><i class="track"><i></i></i></button>`;
function msPosH(k: 'spot' | 'global', p: MsP, fx: string): string {
  const pf = k === 'spot' ? px : msPx, sl = p.avg * (1 - akSaved(k, 'sl') / 100), tp = p.avg * (1 + akSaved(k, 'tp') / 100), at = (v: number) => Math.max(0, Math.min(100, (v - sl) / ((tp - sl) || 1) * 100)).toFixed(1);
  const left = p.ts + akSaved(k, 'hold') * 3600e3 - Date.now(), g = p.cost ? p.pnl / p.cost * 100 : 0, fm = msFm(k), id = k === 'spot' ? p.inst : 'g:' + p.inst;
  return posRow({id, fx, swb: `<button class="swb" type="button" ${k === 'spot' ? `data-sell="${escH(p.inst)}"` : `data-desk="gspotr" data-sym="${escH(p.inst)}"`}>${ic('i-sell')}${p.busy ? 'Satılıyor' : 'Sat'}</button>`,
    ico: cico(p.inst), sy: escH(p.sy), tags: p.tags, sub: `<span class="nw1">${ago(p.ts)} alındı</span>${left > 0 ? ` <span class="nw1">en çok ${dur(left)} daha</span>` : ''}`,
    val: fm(p.val), tl: k === 'spot' ? '' : usdTL(p.val) + pTL(p.pnl), pnl: p.pnl, amt: fm(Math.abs(p.pnl)), pct: spc(g, 1), busy: p.busy ? 'Satılıyor' : '',
    bar: `<i class="av" style="left:${at(p.avg)}%"></i><i class="mk ${cls(p.pnl)}" style="left:${at(p.now)}%"></i>`, sol: `<em class="dn">Zarar ${pf(sl)}</em>`, orta: `${pf(p.avg)} → ${pf(p.now)}`, sag: `<em class="up">Kâr ${pf(tp)}</em>`,
    not: p.stop ? `${ic('i-shield')}<span>${p.stop}</span>` : '', ekle: `<button type="button" class="ladd" data-ela="${k}" data-in="${escH(p.inst)}">${ic('i-plus')}Ekle</button>`});
}
const msHint = (t: string): string => `<p class="msh">${t}</p>`;
function msOpenH(k: 'spot' | 'global'): string {
  const P = msPos(k), T = P.reduce((a, p) => a + p.pnl, 0), fr = freshFx(k === 'spot' ? 'sp' : 'gl', P.map(p => p.inst)), [t] = msState(k);
  return `<h2 class="mh">${ic('i-coins')}Açık pozisyonlar<span class="hsum ${cls(zc(T))}">${P.length} açık${P.length ? ` · ${msSg(k, T)}` : ''}</span><button class="mset" type="button" data-ela="${k}" data-in="">${ic('i-buy')}Elle al</button></h2>
    <div class="card list gpos">${P.length ? P.map(p => msPosH(k, p, fr(p.inst))).join('') : `<div class="empty">${ic('i-eye')}<div>${t === 'ÇALIŞIYOR' ? 'Açık işlem yok; sinyal gelince alır' : 'Açık işlem yok'}</div></div>`}</div>
    ${P.length ? msHint('Sat: sola kaydır · Grafik: dokun') : ''}`;
}

/** Kapılar: yeni işlemi kesebilecek her şey, masanın kendi durumuyla. [ad, açık mı, açıklama] */
function msGates(k: MsK): [string, boolean, string][] {
  const o: [string, boolean, string][] = [], A: any = S || {}, st = kmSt(), H: any = A.haber || {}, dn = k === 'atilim' || k === 'ahis', nd = dn ? akK(k) : 'k', D: any = dn ? dnR(nd) : null, G: any = msG(), x: any = msX(), M: any = mmR();
  o.push(['Masa', msOn(k) && !(k === 'spot' && x?.paused) && !(k === 'global' && st.paused) && !(dn && D?.dead) && !(k === 'simya' && M?.dead), k === 'spot' && x?.paused ? 'Kapalı: yeni alım yapmaz, satışlar sürer' : k === 'global' && st.paused && msOn(k) ? 'Spot masası kapalıyken Global de yeni alım yapmaz; satışlar sürer' : !msOn(k) ? 'Kapalı' : dn && D?.dead || k === 'simya' && M?.dead ? 'Durdu: ' + escH(String((dn ? D : M).dead)) : 'Açık']);
  const all = allWhy(); o.push(['Ortak sınırlar', !all, all ? escH(all) : 'Bütün masaların günlük, haftalık ve açık işlem sınırına uzak']);
  if (k === 'spot') {const h = !!x?.halted, d = !!x?.blocked_today && !spotEmpty(x); o.push(['Zarar sınırı', !h && !d, h ? 'Acil fren: ' + escH(String(x.halt_reason || '')) : d ? 'Günlük kayıp sınırına ulaşıldı; yarın sürer' : `Bugün en çok ${tl((+st.budget || 0) * (+st.risk?.daily_loss_pct || 0) / 100, 0)} kayıp`])}
  else if (k === 'global') {const ml = +gsEff(st.gspot || {}).max_loss || 0; o.push(['Zarar sınırı', !G?.halt, G?.halt ? escH(String(G.halt)) : `${U(Math.max(0, ml + Math.min(0, +G?.pnl || 0)), 2)} kaldı`])}
  else if (dn) {const s = dnSet(nd), f = +D?.funded || 0; o.push(['Zarar sınırı', !D?.dead, f ? `${U(Math.max(0, Math.min(f * s.stop_pct / 100, f * .95) + (+D?.pnl || 0)), 2)} kaldı` : `Bütçenin %${s.stop_pct} kadarı`])}
  else {const ml = +mmSet().max_loss || 0; o.push(['Zarar sınırı', !M?.dead, ml > 0 ? `Toplam zarar ${U(ml, 0)} olunca durur` : 'Kapalı'])}
  const lk = k === 'simya' ? (/^Para (yok|yetersiz)$/.test(mmState()[0]) ? [mmState()[0], '', mmState()[1]] : null) : deskLack(k as DeskK);
  o.push(['Para', !lk, lk ? lk[2] : 'Yeni işleme yetiyor']);
  const n = k === 'spot' ? (x?.positions || []).length : k === 'global' ? (G?.positions || []).length : dn ? (D?.positions || []).length : (M?.positions || []).length, mx = k === 'simya' ? +mmSet().max_pos || 10 : akSaved(k, 'coins');
  const room = k !== 'spot' || x?.watch?.room !== false; o.push(['Yer', n < mx && room, n >= mx ? `Dolu: ${n} / ${mx}; biri kapanınca yenisi açılır` : room ? `${n} / ${mx} kullanımda` : 'Coinlere ayrılan pay dolu']);
  if (k === 'ahis') {const s = hsNobet(); o.push(['Borsa saati', !hsShut(), s[4]])}
  if (k === 'spot' || k === 'global' || k === 'atilim') {const b: any[] = H.bans || [], w = H.mode === 'uyari'; o.push(['Haber', !b.length || w, b.length ? `<span>${b.slice(0, 6).map(q => escH(q.sym)).join(', ')}</span><span>: ${w ? 'kötü haber var, yalnız uyarı' : 'kötü haber; 24 saat yeni alım yok, öbür coinler serbest'}</span>` : H.err ? 'Duyurular şu an okunamadı' : 'Kötü haberli coin yok'])}
  const dr = k === 'spot' ? (x?.drift || []).map(sym) : k === 'global' && G?.drift ? ['kayıt'] : []; if (k === 'spot' || k === 'global') o.push(['Borsa eşleşmesi', !dr.length, dr.length ? `${dr.map(escH).join(', ')} eşitleniyor` : 'Kayıt borsadakiyle aynı']);
  if (k === 'simya') {const P: any = mmP() || {}, g = P.agents?.guard; o.push(['Token verisi', !P.err, P.err ? 'Gecikmeli; yeni giriş beklenir' : 'Güncel']); if (g?.last) o.push(['Son elenen', true, `${ago(+g.last)} · ${escH(mmNote(String(g.why || '')).slice(0, 80))}`])}
  const bl: any[] = st.ban ? banAll(st) : []; if (bl.length && k !== 'simya') o.push(['Kara liste', true, `${bl.length} coin alınmaz`]);
  return o;
}
function msGateH(k: MsK): string {
  const L = msGates(k), pt = (n: string) => n === 'Haber', no = L.filter(g => !g[1] && !pt(g[0])).length, hb = (((S as any)?.haber?.bans) || []).length; // Haber yalnız adı geçen coinleri keser: kapı kapalı sayılmaz
  return `<h2 class="mh">${ic('i-shield')}Alım kapıları<span class="hsum ${no ? '' : 'acc'}">${no ? `${no} kapı kapalı` : 'hepsi açık'}</span></h2><div class="card msl">${L.map(([n, ok, d]) => `<div class="msr${ok ? '' : pt(n) ? ' inf' : ' no'}">${ic(ok ? 'i-check' : pt(n) ? 'i-info' : 'i-lock')}<b>${n}</b><span>${d}</span>${ok ? '' : pt(n) ? `<em class="wn">${hb} COIN</em>` : '<em class="wn">KAPALI</em>'}</div>`).join('')}</div>`;
}

/** Ajanlar: masanın kendi görevlileri. [simge, ad, görev, şu anki durumu, çalışıyor mu] */
function msAgents(k: MsK): [string, string, string, string, boolean][] {
  const on = msState(k)[0] === 'ÇALIŞIYOR', tr = msTrades(k), buy = tr.find(t => t.side === 'AL'), last = tr.find(t => t.side !== 'AL'), fm = (t: any) => `${escH(t.sy)} <span class="${cls(t.pnl)}">${msSg(k, t.pnl)}</span> · ${ago(t.ts)}`;
  if (k === 'simya') {const M = mmP() || {}, st: any = M.stats || {}, g = mmGuard(), R = mmR(), n = (R?.positions || []).length, v = mmSet();
    return [['i-eye', 'Gözcü', 'Solana\'da yeni yükselen tokenleri tarar', `${nf(+st.scanned || 0, 0)} token tarandı`, !!v.on],
      ['i-shield', 'Bekçi', 'Halı çekme, likidite, yaş ve yetkileri süzer', `${nf(+st.blocked || 0, 0)} elendi · en az likidite ${nf((+(M.liq?.val ?? v.min_liq) || 0) / 1000, 0)}k`, !!v.on],
      ['i-bolt', 'Pump avcısı', 'Hacim patlaması ve alıcı baskısında alır', buy ? `son alım ${escH(buy.sy)} · ${ago(buy.ts)}` : 'sinyal bekliyor', on],
      ['i-wallet', 'Ölçücü', 'Her girişte cüzdanın ne kadarının kullanılacağını ayarlar', g?.on ? `giriş payı ${mmPct(mmSize())} · küçültüldü` : `giriş payı ${mmPct(mmSize())}`, on],
      ['i-pnl', 'Çıkışçı', 'Kâr alır, zirveden dönünce satar, zararı keser', n ? `${n} tokeni izliyor` : last ? 'son satış ' + fm(last) : 'elde token yok', n > 0]]}
  if (k === 'atilim' || k === 'ahis') {const d = akK(k), D: any = dnR(d) || {}, P: any[] = D.positions || [], s = dnSet(d), lv = P.map(p => +p.lev || 0).filter(Boolean), rad = dnOto(d).length, wd = DN_M[d].coins.length + dnWide(d).length, pt = (D.trades || []).find((t: any) => t.part);
    return [['i-target', 'Avcı', `Her ${akDk()} dakikada bir kırılım ve hacim arar`, `${rad} ${k === 'ahis' ? 'hisseyi' : 'coini'} izliyor${wd > rad ? ` · radarda ${wd}` : on && !dnWide(d).length && +PV((S as any)?.settings || {}, 'alkac.ek') > 0 ? ' · ek liste bekleniyor' : ''}`, on],
      ['i-bolt', 'Kaldıraççı', s.lev_auto ? 'Kaldıracı oynaklığa göre kendisi seçer' : 'Seçtiğin kaldıracı kullanır', lv.length ? `açık işlemlerde ${Math.min(...lv) === Math.max(...lv) ? lv[0] + '×' : `${Math.min(...lv)}× – ${Math.max(...lv)}×`}` : s.lev_auto ? 'otomatik' : s.lev + '×', on],
      ['i-pnl', 'Kademeci', 'Kârı üç kademede alır, kalanı izler', pt ? `son kademe ${escH(pt.sym)} <span class="${cls(+pt.pnl)}">${sgnU(+pt.pnl || 0)}</span> · ${ago(+pt.ts)}` : `ilk kademe teminata göre +%${DN_LAD[0][0]}`, P.length > 0],
      ['i-shield', 'Bekçi', 'Zarar kes emrini borsada tutar, süreyi sayar', P.length ? `${P.length} işlemi koruyor` : last ? 'son kapanış ' + fm(last) : 'açık işlem yok', P.length > 0]]}
  const W = msRadar(k), P = msPos(k), top = W.find(w => !w.h);
  return [['i-eye', 'Gözcü', 'En hacimli coinleri kesintisiz izler', W.length ? `en yakın ${escH(sym(top?.i || W[0].i))} ${(top || W[0]).g >= 0 ? 'zirveyi aştı' : `zirveye %${nf(-(top || W[0]).g, 1)}`}` : 'fiyatlar toplanıyor', msOn(k)],
    ['i-target', 'Avcı', `Fiyat ${hrs(akSaved(k, 'look'))} saatin zirvesini hacimle aşınca alır`, buy ? `son alım ${escH(buy.sy)} · ${ago(buy.ts)}` : 'sinyal bekliyor', on],
    ['i-pnl', 'Çıkışçı', akEnd(k), last ? 'son satış ' + fm(last) : 'henüz satış yok', P.length > 0],
    ['i-shield', 'Bekçi', 'Zarar kes emrini borsada tutar', P.length ? `${P.length} coini koruyor` : 'elde coin yok', P.length > 0]];
}
/** Ajan masası kartının sayıları: Atılım'da son tarama ve kural sonuçları, Simya'da süzgeç ve satış sonuçları */
function agentReport(k: MsK): string {
  if (!S?.strategies?.live || S.strategies.live.locked || (k !== 'atilim' && k !== 'simya')) return '';
  const ft = k === 'atilim', r: any = ft ? dnR('k') : mmLocked() ? null : mmR(); if (!r) return '';
  const scan = r.last_scan, flow: any = (mmP() as any)?.flow, cell = (l: string, v: any) => `<span><small>${l}</small><b>${v == null ? '—' : nf(+v, 0)}</b></span>`;
  const line = (n: string, c: number, pnl: number, rate: any) => `<div class="kmd"><span>${escH(n.charAt(0).toLocaleUpperCase('tr') + n.slice(1))} <small>${c} işlem${rate == null ? '' : ` · %${nf(+rate, 0)} kazanan`}</small></span><b class="${cls(pnl)}">${sgnU(pnl)}</b></div>`;
  let rows = '', top: any = null;
  if (ft) rows = (r.rule_stats || []).filter((x: any) => x.closed).map((x: any) => line(String(x.rule), x.closed, x.pnl, x.win_rate)).join('');
  else {
    const sales = (r.trades || []).filter((t: any) => t.side === 'SAT' && t.pnl != null && Number.isFinite(+t.pnl));
    for (const sign of [1, -1, 0]) {const g = sales.filter((t: any) => Math.sign(+t.pnl) === sign); if (g.length) rows += line(sign > 0 ? 'Kârlı satış' : sign < 0 ? 'Zararlı satış' : 'Başabaş', g.length, g.reduce((a: number, t: any) => a + Number(t.pnl), 0), null)}
    top = flow?.red?.[0];
  }
  return `<div class="ozx"><div class="ozc">${ft ? cell('Sinyal', scan?.signals) + cell('Yer yok', scan?.full) + cell('Geç kaldı', scan?.late) : cell('Sinyal', flow?.sig) + cell('Bekçi geçti', flow?.ok) + cell('Alındı', flow?.got)}</div>
    <p>${ft ? scan ? `Son tarama ${dt(scan.ts)} · kurallar son 300 kapanış` : 'Tarama bekleniyor' : `Son 24 saat${top ? ` · en çok elenen: ${escH(String(top[0]))} (${nf(+top[1], 0)})` : ''}`}</p>${rows}</div>`;
}
function msAgentH(k: MsK): string {
  const L = msAgents(k), n = L.filter(a => a[4]).length;
  return `<h2 class="mh">${ic('i-spark')}Ajanlar<span class="hsum">${n} / ${L.length} çalışıyor</span></h2><div class="card msl msa">${L.map(([i, a, r, s, on]) => `<div class="msr">${ic(i)}<b>${a}<i class="msd${on ? ' on' : ''}"></i></b><span>${s}</span><small>${r}</small></div>`).join('')}</div>`;
}

/** Kapanan ve açılan işlemler ortak biçimde (yeni önce) */
function msTrades(k: MsK): {ts: number, sy: string, inst: string, side: string, pnl: number, amt: number}[] {
  const a: any[] = k === 'spot' ? msX()?.recent || [] : k === 'global' ? (S as any)?.gspotr?.trades || [] : k === 'simya' ? (mmLocked() ? [] : mmR()?.trades || []) : dnR(akK(k))?.trades || [];
  return a.map((t: any) => ({ts: +t.ts, inst: t.inst || `${t.sym}-USDT`, sy: k === 'simya' ? mmSym(t.sym, t.mint) : sym(t.inst || String(t.sym || '')), side: t.side === 'AL' ? 'AL' : t.part ? 'KADEME' : 'SAT', pnl: +t.pnl || 0, amt: +(t.amount ?? t.usd) || 0}));
}
/** Radar satırı, bütün masalarda aynı: [sinyale yakınlık %] [ad · durum] [elle aç düğmeleri]; alttaki ince çizgi yakınlığı çizer.
 *  st: 'hot' şart tamam · 'near' az kaldı · 'open' elde / açık · 'no' alınamaz (düğme yerine sebep) · '' */
type RdRow = {ad: string, ek?: string, say: string, pr: number, st: string, btn?: string, at?: string};
const RD_NEAR = .7;
const rdSt = (ok: boolean, pr: number): string => ok ? 'hot' : pr >= RD_NEAR ? 'near' : '';
const rdRow = (r: RdRow): string => {const p = Math.round(Math.min(1, Math.max(0, r.pr)) * 100), tag = r.st === 'hot' ? 'şart tamam' : r.st === 'near' ? 'az kaldı' : r.st === 'open' ? 'açık' : '';
  return `<div class="rdr${r.st ? ' r-' + r.st : ''}"><em>%${p}</em><div${r.at || ''}><b>${r.ad}${r.ek ? `<small>${r.ek}</small>` : ''}${tag ? `<i>${tag}</i>` : ''}</b><span>${r.say}</span></div>${r.btn ? `<p>${r.btn}</p>` : ''}<u style="width:${p}%"></u></div>`};
/** Radar kartı: yakın olan üstte; ilk RD_TOP satır, kalanı düğmeyle */
const RD_TOP = 8, RD_ALL: Record<string, boolean> = {};
function rdCard(id: string, L: RdRow[], left: string, not: string, son = ''): string {
  const n = L.filter(r => r.st === 'hot' || r.st === 'near').length, all = RD_ALL[id] || L.length <= RD_TOP + 2;
  return `<h2 class="mh">${ic('i-target')}Sinyal radarı<span class="hsum">${n ? `<b class="rdn">${n} yakın</b><i aria-hidden="true">·</i>` : ''}<span class="rdCountdown"><span>Karara</span><b data-ak-countdown>${left}</b></span></span></h2><div class="card rdc">${L.length ? (all ? L : L.slice(0, RD_TOP)).map(rdRow).join('') + (L.length > RD_TOP + 2 ? `<button type="button" class="btn rdm" data-rdm="${id}">${all ? 'Daha az göster' : `Tümünü göster (${L.length})`}</button>` : '') : not}${son}</div>`;
}
function akTick(): void {const left = akLeft(); document.querySelectorAll<HTMLElement>('[data-ak-countdown]').forEach(e => {if (e.textContent !== left) e.textContent = left})}
setInterval(() => {if (!document.hidden) akTick()}, 1000);
/** Kırılıma en yakın coinler (botun taraması; bot: alkac_trade.adaylar) */
const msRadar = (k: 'spot' | 'global'): any[] => ((k === 'spot' ? msX()?.watch?.items : (S as any)?.gspot?.watch) || []).filter((w: any) => w && w.vr !== undefined && isFinite(+w.g));
function msRadarH(k: 'spot' | 'global'): string {
  const pf = k === 'spot' ? px : msPx, L: RdRow[] = msRadar(k).map(w => {const g = +w.g, vr = +w.vr || 0, ok = g >= 0 && vr >= 1.3, pr = ok ? 1 : Math.min(.99, Math.min(1, vr / 1.3) * .5 + (1 - Math.min(1, Math.max(0, -g) / 5)) * .5), no = !w.h && w.kw;
    return {ad: escH(sym(w.i)), ek: pf(+w.p), pr, st: w.h ? 'open' : no ? 'no' : rdSt(ok, pr), at: ` data-gr="${k}" data-in="${escH(w.i)}"`,
      say: no ? escH(w.kw) : ok ? 'mum kapanışı bekleniyor' : `${g >= 0 ? 'zirveyi aştı' : `zirveye %${nf(-g, 1)}`}${w.vr == null ? '' : ` · hacim ${nf(vr, 1)}/1,3`}`,
      btn: `<button type="button" class="ladd" data-ela="${k}" data-in="${escH(w.i)}">Al</button>`}}).sort((a, b) => b.pr - a.pr);
  return rdCard(k, L, akLeft(), skRows(4),
    `${nasH('rd' + k, `<p>Yüzde, sinyale yakınlıktır: son ${hrs(akSaved(k, 'look'))} saatin zirvesine uzaklık ve hacim. Bot ${akDk()} dakikada bir, mum kapanınca bakar; fiyat zirvenin üstünde, hacim ortalamanın en az 1,3 katıysa alır. Grafik için coinin adına dokun.</p>`)}`);
}
/** Kural özeti ve ayarların yeri */
const msRuleH = (k: MsK, x = ''): string => `<h2 class="mh">${ic('i-gear')}Kural ve ayarlar<button class="mset" type="button" data-sett="${MS[k][3]}">${ic('i-gear')}Değiştir</button></h2><div class="card">
    ${k === 'simya' ? '<div class="kmd"><span>Giriş</span><b>hacim patlaması ve alıcı baskısı</b></div>' : `<div class="kmd"><span>Giriş</span><b>${hrs(akSaved(k, 'look'))} saatlik zirve + hacim</b></div>`}
    <div class="kmd"><span>Çıkış</span><b>${akEnd(k)}</b></div>${x}</div>`;
/** Masa kartının düğmeleri: aç / durdur ve dört iş */
let MS_ARM = '', MS_T: any = 0;
const msArm = (id: string): boolean => {if (MS_ARM === id) {MS_ARM = ''; clearTimeout(MS_T); return true} MS_ARM = id; clearTimeout(MS_T); MS_T = setTimeout(() => {MS_ARM = ''; msDraw()}, 5000); msDraw(); return false};
function msActH(k: 'spot' | 'global'): string {
  const on = msOn(k) && !(k === 'spot' && msX()?.paused), n = msPos(k).length, b = (a: string, i: string, t: string, off = false) => `<button type="button" class="btn${MS_ARM === k + a ? ' kwarn' : ''}" data-ms="${a}" data-k="${k}"${off ? ' disabled' : ''}>${ic(i)}${MS_ARM === k + a ? 'Emin misin?' : t}</button>`;
  return `${msRun(`data-ms="run" data-k="${k}"`, on, MS_ARM === k + 'run' ? 'Açmak için tekrar dokun' : `Masa ${on ? 'AÇIK' : 'KAPALI'}`, on ? 'sinyal gelince gerçek parayla alır' : 'yeni alım yok; eldekiler kurallarıyla satılır', MS_ARM === k + 'run')}
    <div class="mmacts"><button type="button" class="btn" data-kvgo="${k === 'spot' ? 'g>tr' : 'tr>g'}">${ic('i-in')}Para gönder</button>${b('sell', 'i-sell', 'Hepsini sat', !n)}${k === 'spot' ? b('hist', 'i-list', 'Geçmiş') : `<button type="button" class="btn" data-kvgo="g>tr">${ic('i-out')}Geri al</button>`}<button type="button" class="btn" data-sett="${MS[k][3]}">${ic('i-gear')}Ayarlar</button></div>`;
}
/** Spot ekranı */
function msSpot(): string {
  const x = msX(), eq = liveEquity(x), base = spotBase(x), pnl = deskNet('spot') || 0, today = (+x.today_pnl || 0) + spotMove(x), st = kmSt(), ml = (+st.budget || 0) * (+st.risk?.daily_loss_pct || 0) / 100, d = deskData('sp'), T: any = st.target;
  const alert = x.halted ? `<p class="mnote" data-al="1">${ic('i-stop')}Acil fren devrede: ${escH(String(x.halt_reason || ''))}. Kaldırmak için: Ayarlar › Spot › Zarar sınırı.</p>` : x.target_done ? `<p class="mnote" data-al="1">${ic('i-flag')}Kâr hedefi tuttu: ${tl(parseFloat(x.target_done), 0)}. Bütün coinler satıldı, masa durdu. Devam etmek için hedefi kapat ya da yükselt.</p>` : '';
  const tot = T?.mode === 'total', cur = tot ? eq + Math.max(0, (+x.kasa || 0) - x.start_cash) : eq - base, r = T?.on && +T.amount > 0 ? Math.max(0, Math.min(100, cur / +T.amount * 100)) : 0;
  return msHead('spot') + `<div class="card mdesk lvh">${deskHero('Masa', eq, `<span class="nw1">boşta ${tlk(+x.cash || 0)}</span> · <span class="nw1">bugün ${msSg('spot', today)}</span>`, pnl, base, x.halted ? 0 : Math.max(0, ml + Math.min(0, today)), eq >= 50 ? ml : 0,
      [['Pozisyon', String((x.positions || []).length)], ['Satış', String(d?.cnt || 0)], ['Kazanma', d?.win == null ? '—' : '%' + nf(d.win, 0)], ['Ekleme', `${x.topups || 0} kez`]], 'toplam', true)}
    ${alert}${T?.on && +T.amount > 0 ? `<div class="atg"><div class="tl">${ic('i-target')}<span>Kâr hedefi</span><b>%${nf(r, 0)}</b></div><div class="tb"><i style="width:${r.toFixed(1)}%"></i></div><div class="th"><span>${tl(cur, 0)}</span><span>${tl(+T.amount, 0)}</span></div></div>` : ''}
    ${msActH('spot')}${realLine(x, eq + Math.max(0, (+x.kasa || 0) - x.start_cash))}</div>${msOpenH('spot')}${msRadarH('spot')}${msGateH('spot')}${msAgentH('spot')}
    ${msRuleH('spot', `<div class="kmd"><span>Her alım</span><b>${tlk((+st.budget || 0) * (+st.grid?.lot_pct || 0) / 100)}</b></div><div class="kmd"><span>İşlem paritesi</span><b>${st.quote || 'USDT'}</b></div>`)}
    ${eqCard((x.equity_series || []).map((q: any) => [q[0], q[1]]), base, '', true)}
    ${deskTrades('sptr', (x.recent || []).map((t: any) => ({...t, usd: t.amount})), 'tl')}
    ${deskCoins('spco', x.coins || [], Object.fromEntries((x.positions || []).map((p: any) => [p.inst, p.qty * sellPrice(p.inst, p.price) - p.cost])), 'tl', spotFav(x).map(i => ({sym: sym(i)})))}
    ${msNotes((x.log || []).filter((l: any) => !/^(AL|SAT) /.test(l[1])).map(([t, m]: any) => [t, '', m]), 'spn')}`;
}
/** Global ekranı */
function msGlobal(): string {
  const G = msG(), gs = gsEff(kmSt().gspot || {}), P: any = (S as any)?.gspot;
  if (!G) return msHead('global') + `<div class="card"><div class="empty">${ic('i-globe')}<div>Masa hazırlanıyor; ilk veriler birkaç dakika içinde gelir</div></div></div>`;
  const val = gReal(G), empty = val < .5, base = +G.start || 0, ml = +gs.max_loss || 0, d = deskData('gl'), free = (+G.phys || 0) + (+G.fund_res || 0);
  return msHead('global') + `<div class="card mdesk lvh">${deskHero('Masa', val, `<span class="nw1">bütçe ${U(base, 2)}</span> · <span class="nw1">boşta ${U(free, 2)}</span>`, deskNet('global') || 0, empty ? 0 : base, Math.max(0, ml + Math.min(0, +G.pnl || 0)), empty ? 0 : ml,
      [['Pozisyon', String((G.positions || []).length)], ['Satış', String(d?.cnt || 0)], ['Kazanma', d?.win == null ? '—' : '%' + nf(d.win, 0)], ['Bugün', msSg('global', d?.today || 0).replace(/\u00a0USDT/, '')]], 'toplam')}
    ${G.halt ? `<p class="mnote" data-al="1">${ic('i-stop')}Yeni alım durdu: ${escH(G.halt)}. Yeniden başlatmak için: Ayarlar › Global › Zarar sınırı.</p>` : ''}${G.err ? `<p class="mnote">${ic('i-info')}${escH(String(G.err).slice(0, 120))}</p>` : ''}
    ${msActH('global')}${deskReal('gspotr')}</div>${jobCard('gspotr')}${msOpenH('global')}${msRadarH('global')}
    ${P && P.uni && P.warm < P.uni ? msHint(`Fiyat geçmişi yükleniyor: ${P.warm} / ${P.uni} coin hazır.`) : ''}${msGateH('global')}${msAgentH('global')}
    ${msRuleH('global', `<div class="kmd"><span>İzlenen</span><b>hacmi en yüksek ${gs.coins ?? 30} coin</b></div>`)}
    ${eqCard(G.equity_series, base)}${gsBreak(G)}${deskTrades('gtr', G.trades, 'gspot')}${deskCoins('gco', G.coins, Object.fromEntries((G.positions || []).map((p: any) => [p.inst, +p.pnl || 0])), 'gspot', G.fav || [])}
    ${msNotes((G.log || []).filter((l: any) => l[1] !== 'buy' && l[1] !== 'exit'), 'gln')}`;
}
const msNotes = (log: any[], id: string): string => {const f = log.length ? noteFeed(log, /^(?:AL|SAT|HATA|ENGEL:?|DUR:) ?/, id) : ''; return f ? `<h2 class="mh">${ic('i-info')}Bot notları<span class="hsum">engel · bilgi · uyarı</span></h2><div class="card mfeed">${f}</div>` : ''};
/** Kilit: şifre girilene kadar her masada ve Özet'te aynı kart */
const lockCard = (): string => `<div class="card lock" style="margin-top:12px"><b>${ic('i-lock')}Gerçek hesap kilitli</b>
      <p>Bakiye ve işlemler herkese açık sayfada şifreli durur. Görmek için veri şifreni gir (tanımlamadıysan OKX şifren). Şifre yalnız bu cihazda saklanır.</p>
      <input class="inp lkIn" type="password" placeholder="Veri şifresi" autocomplete="off"><button class="btn primary lkGo" type="button" style="width:100%">${ic('i-lock')}Kilidi aç</button></div>`;
/** Açık olan masa ekranını çizer (Spot / Global; Simya meme.ts, Atılım ve Hisse deneme.ts çizer) */
function msDraw() {
  if (!S || isGuest() || swDrag) return;
  const id = VIEW === 'spot' ? 'spotBody' : VIEW === 'gspot' ? 'gspotBody' : ''; if (!id) return;
  const b = document.getElementById(id); if (!b) return;
  if (VIEW === 'spot') for (const k in SELLING) if (!(msX()?.positions || []).some((p: any) => p.inst === k)) delete SELLING[k]; // satıldı: "Satılıyor" kalksın
  const h = !msX() ? lockCard() : VIEW === 'spot' ? msSpot() : msGlobal();
  if (!msX()) setH(b, h); else morph(b, h);
}
document.addEventListener('click', e => {const b = (e.target as HTMLElement).closest?.('[data-rdm]') as HTMLElement; if (!b) return; const id = b.dataset.rdm; RD_ALL[id] = !RD_ALL[id]; if (id === 'k' || id === 'h') dnDraw(); else msDraw()});
document.addEventListener('click', async e => {
  const t = e.target as HTMLElement, lk = t.closest?.('.lkGo'), gr = t.closest?.('[data-gr]') as HTMLElement, b = t.closest?.('[data-ms]') as HTMLButtonElement;
  if (lk) {const v = (lk.parentElement.querySelector('.lkIn') as HTMLInputElement).value; if (!v) {toast('Şifreyi gir'); return}
    try {const o = await unsealLive(S, v); pw = v; localStore('masal_pw', v); applyBox(S, o); render(); loadSettings(); toast('Kilit açıldı')} catch (er) {toast('Şifre yanlış')} return}
  if (gr) {const k = gr.dataset.gr as 'spot' | 'global', i = gr.dataset.in, w = msRadar(k).find(x => x.i === i); openCoin(i, k === 'spot' ? 'tr' : 'g', w ? [[+w.t, 'Zirve', '#3B6FD8']] : [], undefined, ['Elle al', () => openAl(k, i)]); return}
  if (!b || b.disabled) return; const k = b.dataset.k as 'spot' | 'global', a = b.dataset.ms;
  if (a === 'hist') {openHistory(k); return}
  if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
  const on = msOn(k) && !(k === 'spot' && msX()?.paused);
  if (a === 'run') {
    if (!on && !msArm(k + 'run')) return; b.disabled = true;
    const ok = await cloudPatch(o => {if (k === 'spot') o.paused = on; else {const g = (o as any).gspot || ((o as any).gspot = {}); g.on = g.real = !on}}, `${MS[k][0]} masası`);
    if (ok && k === 'spot' && msX()) msX().paused = on;
    toast(ok ? on ? `${MS[k][0]} masası durduruldu: yeni alım yok` : `${MS[k][0]} masası açıldı` : 'Kaydedilemedi, tekrar dene', ok ? '' : patchWhy()); b.disabled = false; msDraw(); return}
  if (a === 'sell') {
    if (!msArm(k + 'sell')) return; const P = msPos(k), now = Date.now(); if (!P.length) return;
    const ok = await cloudPatch(o => {if (k === 'spot') {o.liquidate = now; o.paused = true}
      else (o as any).desk_cmd = [...((o as any).desk_cmd || []).filter((x: any) => now - (x.ts || 0) < 600000), ...P.map((p, i) => ({id: 'a' + (now + i).toString(36), ts: now, desk: 'gspotr', act: 'sell', sym: p.inst}))]}, `${MS[k][0]} hepsini sat`);
    if (ok) {if (k === 'global') for (const p of P) DESK_BUSY['gspotr:' + p.inst] = now; else for (const p of P) SELLING[p.inst] = now}
    toast(ok ? `${P.length} coin satılıyor; bot birkaç saniyede piyasa fiyatından yapar` + (k === 'spot' ? ' ve masa durur' : '') : 'İstek gönderilemedi, tekrar dene', ok ? '' : patchWhy()); msDraw()}
});

/** Elle al / Ekle: Spot ve Global için aynı pencere */
function openAl(k: 'spot' | 'global', inst0: string) {
  const x = msX(), G = msG(), tr = k === 'spot'; if (!x || !tr && !G) {toast('Masa henüz hazır değil'); return}
  if (tr && stopAll() || !tr && !msOn(k)) {toast(tr ? 'Hepsini durdur açık: elle alım da yapılmaz' : 'Global masası kapalı; önce masayı aç'); return}
  swOpen = ''; document.querySelectorAll('.swr.open').forEach(w => w.classList.remove('open'));
  let inst = inst0, amt = 0; const q = document.getElementById('qsh'), st = kmSt(), qt = tr ? st.quote || 'USDT' : 'USDT', fm = msFm(k), mn = tr ? 10 : 5, bid = 'b' + Date.now().toString(36);
  const gs = st.gspot || {}, base = +G?.start || 0, used = msPos('global').reduce((a, p) => a + p.cost, 0), free = tr ? +x.cash || 0 : Math.max(0, Math.min(+G.cash || 0, (+gs.use_pct || 85) / 100 * base - used));
  const lot = tr ? (+st.budget || 0) * (+st.grid?.lot_pct || 0) / 100 : base * (+gs.use_pct || 85) / 100 / Math.max(1, akSaved(k, 'coins'));
  q.dataset.n = ''; qHead(MS[k][1], 'Vazgeç');
  const draw = () => {
    const sy = inst ? sym(inst) : '', p = msPos(k).find(r => r.inst === inst), w = msRadar(k).find(r => r.i === inst), px0 = p?.now || (tr ? LP[inst]?.last : +w?.p) || 0, P = msPos(k), mx = akSaved(k, 'coins');
    if (!amt) amt = Math.floor(Math.min(Math.max(lot, mn), free) * (tr ? 1 : 100)) / (tr ? 1 : 100);
    const why = !sy ? '' : banAll(st).includes(banKey(sy)) ? 'Bu coin kara listede.' : tr && !LP[inst] ? `${sy} OKX TR'de ${qt} paritesinde bulunamadı.` : !tr && !p && P.length >= mx ? `En çok ${mx} coin tutulur; önce birini sat.` : (p?.lots || 0) >= 5 ? 'Bir coinde en çok 5 alım yapılır.' : free < mn ? `Kullanılabilir para ${fm(mn)} altında.` : '';
    document.getElementById('qTitle').textContent = p ? `${sy} · ekle` : sy ? `${sy} · elle al` : `${MS[k][0]} · elle al`;
    document.getElementById('qText').innerHTML = `<div class="xfs">
      <label class="gbin">${ic('i-coins')}<input id="alSy" type="text" autocapitalize="characters" autocomplete="off" spellcheck="false" placeholder="Coin (ör. BTC)" value="${escH(sy)}"><span>/${qt}</span></label>
      <div class="xinfo">${px0 ? `<div>${ic('i-chart')}<span>Fiyat</span><b>${tr ? px(px0) + ' TL' : msPx(px0) + ' USDT'}</b></div>` : ''}
        ${p ? `<div>${ic('i-layers')}<span>Elde</span><b>${fm(p.val)} · <span class="${cls(p.pnl)}">${msSg(k, p.pnl)}</span></b></div>` : ''}
        <div>${ic('i-wallet')}<span>Kullanılabilir</span><b>${fm(free)}</b></div>
        <div>${ic('i-target')}<span>Sonra</span><b>${akEnd(k)}</b></div></div>
      <div class="xlab">Tutar</div><div class="xamt"><input id="alAmt" type="number" inputmode="decimal" min="${mn}" value="${amt || ''}"><span>${tr ? 'TL' : 'USDT'}</span></div>
      <div class="xq">${[lot, free / 2, free].map((v, i) => {const a = Math.floor(Math.min(v, free) * (tr ? 1 : 100)) / (tr ? 1 : 100); return `<button type="button" data-aq="${a}"${a < mn ? ' disabled' : ''}>${['Olağan', 'Yarısı', 'Hepsi'][i]}<small>${fm(a)}</small></button>`}).join('')}</div>
      ${why ? `<div class="warn">${ic('i-info')}<div>${why}</div></div>` : ''}
      <p class="hint">Gerçek parayla piyasa fiyatından alınır; sonrasını bot masanın kuralıyla yönetir.</p>
      <button class="btn primary xgo" id="alGo"${!sy || why || free < mn ? ' disabled' : ''}>${ic('i-buy')}${sy ? escH(sy) + ' al' : 'Coin yaz'}</button></div>`;
    const s = document.getElementById('alSy') as HTMLInputElement, i = document.getElementById('alAmt') as HTMLInputElement, go = document.getElementById('alGo') as HTMLButtonElement;
    s.onchange = () => {const v = banKey(s.value).replace(/[^A-Z0-9]/g, ''); inst = v ? `${v}-${tr && !LP[`${v}-${qt}`] && LP[`${v}-TRY`] ? 'TRY' : qt}` : ''; amt = +i.value || 0; draw()};
    i.oninput = () => {amt = +i.value || 0};
    document.querySelectorAll<HTMLElement>('[data-aq]').forEach(b => b.onclick = () => {amt = +b.dataset.aq; i.value = String(amt)});
    go.onclick = async () => {
      if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
      amt = +i.value || 0; if (!(amt >= mn)) {toast(`Tutarı yaz (en az ${mn} ${tr ? 'TL' : 'USDT'})`); return} if (amt > free + .5) {toast(`Kullanılabilir para ${fm(free)}; tutar en çok bu olmalı`); return}
      if (tr) {buyCoin(inst, Math.round(amt), (p?.lots || 0), go, bid); return}
      go.disabled = true; fastWatch(); const req = {id: bid, ts: Date.now(), desk: 'gspotr', act: 'buy', sym: inst, amt};
      const ok = await cloudPatch(o => {(o as any).desk_cmd = [...((o as any).desk_cmd || []).filter((r: any) => r.id !== bid && Date.now() - (r.ts || 0) < 600000), req]}, 'Global elle al: ' + sy);
      if (ok) {q.hidden = true; jobStart('gspotr', sy, sy, 'bot alıyor'); toast(`${sy} alım isteği gönderildi; bot birkaç saniyede alır`)} else {go.disabled = false; toast('İstek gönderilemedi, tekrar dene', patchWhy())}};
  };
  draw(); q.hidden = false;
}

/* ---------- Özet: genel koordinasyon ekranı ----------
 * Sıra: toplam para (renderOverview) → karar ve dikkat bekleyenler → masaların durumu ve karşılaştırması → ortak koruma → bugün → son
 * hareketler. Masanın ayrıntısı burada tekrarlanmaz; satıra dokununca masa açılır. */
const MS_ALL: MsK[] = ['spot', 'global', 'atilim', 'ahis', 'simya'];
let OZ_R = localStore0('masal_ozr') || 'toplam';
function localStore0(k: string): string | null {try {return localStorage.getItem(k)} catch (e) {return null}}
const msRate = (): number => +((S as any)?.xfer?.usdtry || USDTTRY || 0) || 0;
/** Masanın değeri ve dönem sonucu, hepsi USDT (karşılaştırma için tek birim). Dönem: kapanan işlemler; toplam: açık işlemler dahil, para girişi sayılmaz */
function msSum(k: MsK): {val: number, day: number, wk: number, tot: number, n: number, win: number | null, open: number} {
  const r = k === 'spot' ? msRate() || 1 : 1, d0 = new Date().setHours(0, 0, 0, 0), T = msTrades(k).filter(t => t.side !== 'AL'), s = (from: number) => T.filter(t => t.ts >= from).reduce((a, t) => a + t.pnl, 0) / r;
  const dn = k === 'atilim' || k === 'ahis', D: any = dn ? dnR(akK(k)) : null, a = dn ? atRow(0, akK(k)) : null, d = dn ? null : deskData(({spot: 'sp', global: 'gl', simya: 'mm'} as any)[k]);
  return {val: (dn ? dnBusy(D) ? +D.equity || 0 : 0 : k === 'simya' ? mmLocked() ? 0 : mmVal() : d?.val || 0) / r, day: k === 'spot' ? (d?.today || 0) / r : s(d0), wk: s(d0 - 6 * 864e5), tot: (deskNet(k) || 0) / r,
    n: a ? a.n : d?.cnt || 0, win: a ? a.n ? a.win / a.n * 100 : null : d?.win ?? null, open: dn ? (D?.positions || []).length : d?.pos.length || 0};
}
/** Karar ve dikkat bekleyenler: kapalı kapılar aynı sebepte tek satırda toplanır; kapalı masa ve normal durumlar (borsa saati, yer dolu) sayılmaz */
function ozAtt(): [string, string, string, boolean, string][] {
  const m = new Map<string, [string[], string, boolean, string]>(), all = allWhy(), o: [string, string, string, boolean, string][] = [];
  if (all) o.push(['i-power', stopAll() ? 'Hepsini durdur açık' : 'Ortak sınır devrede', escH(all) + '. Açık işlemler korunur', true, '']);
  for (const k of MS_ALL) {if (!msOn(k)) continue; for (const [n, ok, d] of msGates(k)) if (!ok && !['Ortak sınırlar', 'Yer', 'Borsa saati', 'Haber'].includes(n)) {const key = n + (n === 'Para' ? '' : d), e = m.get(key) || [[], d, n === 'Zarar sınırı' || n === 'Masa' && /^Durdu/.test(d), MS[k][2]]; e[0].push(MS[k][0]); m.set(key, e)}}
  for (const [key, [L, d, bad, v]] of m) {const n = key.startsWith('Para') ? 'Para' : key.slice(0, key.length - d.length); o.push([n === 'Para' ? 'i-wallet' : n === 'Zarar sınırı' ? 'i-stop' : 'i-lock', `${L.join(' · ')}`, n === 'Para' ? 'Yeni işleme yetecek para yok' : d, bad, v])}
  if (mmOuts().length) o.unshift(['i-stop', 'Simya cüzdanından para çıktı', 'Sen yapmadıysan parayı hemen geri çek', true, 'meme']);
  const H: any = (S as any)?.haber; if (H?.bans?.length) o.push(['i-info', 'Haber', `${H.bans.slice(0, 6).map((b: any) => escH(b.sym)).join(', ')}: kötü haber${H.mode === 'uyari' ? ', yalnız uyarı' : '; 24 saat alınmaz'}`, false, '']);
  return o.sort((a, b) => +b[3] - +a[3]);
}
function ozAttH(): string {
  const L = ozAtt();
  return `<div class="card catt"${L.some(r => r[3]) ? ' data-al="1"' : ''}><div class="cah"><b>${L.length ? 'Dikkat isteyenler' : 'Her şey yolunda'}</b><span>${L.length ? L.length : ''}</span></div>
    ${L.length ? L.map(([i, n, d, bad, v]) => `<div class="car"${v ? ` data-goto="${v}" role="button"` : ''}><em class="crk ${bad ? 'bad' : 'wn'}">${ic(i)}</em><div><b>${n}</b><small>${d}</small></div></div>`).join('') : `<div class="car"><em class="crk ok">${ic('i-check')}</em><div><b>Bütün kapılar açık</b><small>Masalar kendi kuralıyla çalışıyor; sana iş düşmüyor</small></div></div>`}</div>`;
}
/** Masalar: durum, para ve seçilen dönemin sonucu; en çok kazandıran üstte */
function ozDeskH(): string {
  const R: [string, string][] = [['bugun', 'Bugün'], ['hafta', '7 gün'], ['toplam', 'Toplam']], L = MS_ALL.map(k => ({k, s: msSum(k)})).map(x => ({...x, v: OZ_R === 'bugun' ? x.s.day : OZ_R === 'hafta' ? x.s.wk : x.s.tot})).sort((a, b) => b.v - a.v), mx = Math.max(.01, ...L.map(x => Math.abs(x.v))), h = OV_HIDE, T = L.reduce((a, x) => a + x.v, 0) + (OZ_R === 'toplam' ? oldNet() : 0);
  return `<h2 class="mh">${ic('i-layers')}Masalar<span class="hsum ${h ? '' : cls(zc(T))}">${h ? '••••' : sgnU(T)}</span></h2><div class="card ozd"><div class="nbar"><span class="nseg">${R.map(([k, n]) => `<button type="button" data-ozr="${k}" class="${OZ_R === k ? 'on' : ''}">${n}</button>`).join('')}</span></div>
    ${L.map(({k, s, v}) => {const [n, i, go] = MS[k], [st, c] = msState(k); return `<div class="ozr" data-goto="${go}" role="button"><span class="ozi d-${k}">${ic(i)}</span><div class="ozm"><b>${n}</b><em class="kst s-${c}"><i></i>${st}</em></div>
      <div class="oze"><b class="${h ? '' : cls(zc(v))}">${h ? '••••' : sgnU(v)}</b><small>${h ? '••••' : U(s.val, 2)} masada</small></div>
      <i class="ozb ${v < 0 ? 'dn' : 'up'}"><u style="width:${(Math.abs(zc(v)) / mx * 100).toFixed(0)}%"></u></i><small class="ozs">${s.open ? `${s.open} açık işlem` : 'açık işlem yok'} · ${s.n ? `${s.n} kapanış · %${nf(s.win || 0, 0)} kârlı` : 'henüz kapanış yok'}</small></div>`}).join('')}
    ${OZ_R === 'toplam' && oldNet() ? `<p class="hint" style="margin:8px 2px 0">Toplamda kapatılan eski vadeli masanın ${h ? '••••' : sgnU(oldNet())} sonucu da var.</p>` : ''}</div>`;
}
/** Ortak koruma: bütün masaları birlikte durduran sınırlar ve "Hepsini durdur" */
function ozGuardH(): string {
  const P: any = (S as any)?.port || {}, st = kmSt(), A: any = (S as any)?.alkac || {}, on = stopAll();
  const row = (n: string, v: number, m: number, t: string) => `<div class="ozg"><span>${n}</span><b>${t}</b><i class="dnrb"><u class="${m > 0 && v / m > .75 ? 'hi' : ''}" style="width:${m > 0 ? Math.min(100, Math.max(0, v / m * 100)).toFixed(0) : 0}%"></u></i></div>`;
  const dd = Math.max(0, +P.day_dd || 0), wd = Math.max(0, +P.week_dd || 0), dm = +(st.risk?.port_day_pct ?? 8), wm = +(st.risk?.port_week_pct ?? 15), val = MS_ALL.map(k => msSum(k).val).reduce((a, v) => a + v, 0), cap = +(st.alkac?.cap_pct ?? 70);
  const inP = MS_ALL.reduce((a, k) => a + (k === 'spot' ? msPos('spot').reduce((q, p) => q + p.val, 0) / (msRate() || 1) : k === 'global' ? msPos('global').reduce((q, p) => q + p.val, 0) : k === 'simya' ? ((mmLocked() ? [] : mmR()?.positions || []) as any[]).reduce((q, p) => q + (+p.val || 0), 0) : ((dnR(akK(k))?.positions || []) as any[]).reduce((q, p) => q + (+p.margin || 0), 0)), 0), op = val > 0 ? inP / val * 100 : 0;
  return `<h2 class="mh">${ic('i-shield')}Ortak koruma<button class="mset" type="button" data-sett="app">${ic('i-gear')}Sınırlar</button></h2><div class="card">
    ${row('Günlük düşüş', dd, dm, dm > 0 ? `%${nf(dd, 1)} / %${nf(dm, 0)}` : 'kapalı')}${row('Haftalık düşüş', wd, wm, wm > 0 ? `%${nf(wd, 1)} / %${nf(wm, 0)}` : 'kapalı')}${row('Açık işlem', op, cap, `%${nf(op, 0)} / %${nf(cap, 0)}`)}
    ${A.why && P.hold ? `<p class="mnote" data-al="1">${ic('i-info')}${escH(rsn(A.why))}</p>` : ''}
    <button type="button" class="stpall${on ? ' go' : ''}" id="ozStop">${ic(on ? 'i-power' : 'i-pause')}<span><b>${on ? 'Hepsini devam ettir' : 'Hepsini durdur'}</b><small>${on ? 'Masalar kendi kurallarıyla yeniden işlem açar' : 'Yeni işlem açılmaz · açık işlemler korunur'}</small></span></button></div>`;
}
/** Bugün saat saat: bütün masaların alım ve satışları */
function ozDayH(): string {
  const day0 = new Date().setHours(0, 0, 0, 0), H = Array.from({length: 24}, () => ({al: 0, kar: 0, zar: 0} as Record<string, number>));
  for (const f of tradeEvents()) if (f.ts >= day0 && f.k in H[0]) H[new Date(f.ts).getHours()][f.k]++;
  const nowP = (Date.now() - day0) / 864e5 * 100, cnt = H.reduce((a, h) => a + h.al + h.kar + h.zar, 0);
  return `<h2 class="mh">${ic('i-clock')}Bugün<span class="hsum">${cnt} işlem</span></h2><div class="card cday"><div class="cds">
    ${H.map((h, i) => `<span class="ch${i > new Date().getHours() ? ' fut' : ''}">${[...Array(h.kar).fill('kar'), ...Array(h.zar).fill('zar'), ...Array(h.al).fill('al')].slice(0, 4).map(k => `<i class="${k}"></i>`).join('')}</span>`).join('')}
    <em class="cnow${nowP > 70 ? ' r' : ''}" style="left:${Math.min(99.5, nowP).toFixed(1)}%"><b>Şimdi</b></em></div>
    <div class="cdl"><span style="grid-column:1/4">00</span><span style="grid-column:6/9">06</span><span style="grid-column:12/15">12</span><span style="grid-column:18/21">18</span><span style="grid-column:22/25">24</span></div>
    <div class="cdk"><span><i class="al"></i>alım</span><span><i class="kar"></i>kârla satış</span><span><i class="zar"></i>zararla satış</span></div></div>`;
}
const ozMoves = (n: number): any[] => tradeEvents().slice(-n).reverse();
function ozFeedH(): string {
  const F = ozMoves(60), v2k = Object.fromEntries(MS_ALL.map(k => [MS[k][0], k]));
  return `<h2 class="mh">${ic('i-list')}Son hareketler<span class="hsum">bütün masalar</span></h2><div class="card hfeed">${nBar('hom', F.length)}${F.length ? nCut('hom', F).map((e: any) => {const k = v2k[e.dk] as MsK; return `<div class="hr"><span class="ozi sm d-${k || 'x'}">${ic(k ? MS[k][1] : 'i-layers')}</span><div class="hm"><b>${escH(e.t)}</b><small>${ago(e.ts)} · ${escH(e.dk)}</small></div><span class="hx ${e.k === 'al' ? 'b' : e.k === 'kar' ? 'up' : 'dn'}">${OV_HIDE ? '••' : e.v || 'açıldı'}</span></div>`}).join('') : `<div class="empty">${ic('i-clock')}<div>Henüz hareket yok</div></div>`}</div>`;
}
function renderHome() {
  const box = document.getElementById('homeBody'); if (!box || !S) return;
  if (!msX()) {setH(box, lockCard()); return}
  const nw = !!(remoteVer && vcmp(remoteVer.version, APP_VERSION) > 0);
  setH(box, `${ozAttH()}${ozDeskH()}${ozGuardH()}${ozDayH()}${ozFeedH()}
    <div class="ozl"><button type="button" class="btn masaGo">${ic('i-spark')}Ajan masası</button>${ofEntry()}</div>
    <button type="button" class="fv3${nw ? ' nw' : ''}" data-sett="app"><b>Masal</b> v${APP_VERSION} · ${nw ? 'yeni sürüm hazır: ' + remoteVer.version : 'güncel' + (remoteVer?.date ? ' · ' + remoteVer.date.split('-').reverse().join('.') : '')}</button>`);
}
document.addEventListener('click', async e => {
  const t = e.target as HTMLElement, r = t.closest?.('[data-ozr]') as HTMLElement, s = t.closest?.('#ozStop') as HTMLButtonElement;
  if (r) {OZ_R = r.dataset.ozr; localStore('masal_ozr', OZ_R); renderHome()}
  else if (s) {s.disabled = true; await setStopAll(!stopAll()); render()}
});
/** Ajan masası: bütün masaların ajanları ve son kararları tek ekranda */
function renderMasa() {
  if (!masaOn || !S) return; const box = document.getElementById('masaBody');
  if (!msX()) {setH(box, lockCard()); return}
  const F = tradeEvents().slice().reverse(), f0 = F[0], notes: [number, string, string, string][] = [], nt = (n: string, l: any[], ix: number) => {for (const q of (l || []).slice(0, 15)) {const m = String(q[ix]); if (/^(AL|SAT|AÇ|EKLE|KAPAT|KADEME|GERÇEK) /.test(m)) continue; const k = noteKind(ix === 2 ? q[1] : '', m); notes.push([+q[0], k, NK[k][0], `<b>${n}</b> ${feedTxt(k === 'err' || k === 'blk' ? trErr(m.replace(/^HATA:? ?/, '')) : m)}`])}};
  nt('Spot', msX().log, 1); nt('Global', (S as any).gspotr?.log, 2); for (const d of ['k', 'h'] as DnK[]) nt(DN_M[d].nm, dnR(d)?.log, 2); if (!mmLocked()) nt('Simya', (mmR()?.log || []).map((l: any) => [l[0], l[1], mmNote(l[2])]), 2);
  notes.sort((a, b) => b[0] - a[0]);
  const order: MsK[] = ['atilim', 'simya', 'global', 'spot', 'ahis'], n = order.filter(k => msState(k)[1] === 'ok').length;
  const desk = (k: MsK) => {const [n, i, go] = MS[k], [st, c] = msState(k), no = msGates(k).filter(g => !g[1] && g[0] !== 'Haber');
    return `<div class="card ozk"><div class="ozh"><div class="ozr" data-mgo="${go}" role="button" aria-label="${n} masasını aç"><span class="ozi d-${k}">${ic(i)}</span><div class="ozm"><b>${n}</b><small>${!msOn(k) ? 'masa kapalı' : no.length ? `kapalı kapı: ${no.map(g => g[0]).join(', ')}` : 'bütün kapılar açık'}</small></div><em class="kst s-${c}"><i></i>${st}</em></div><button type="button" class="ozgo" data-arset="${go}" aria-label="${n} ayarları">${ic('i-gear')}</button></div>
      ${agentReport(k)}${msAgents(k).map(([ai, a, , s, on]) => `<div class="ozag"><i class="msd${on ? ' on' : ''}"></i>${ic(ai)}<b>${a}</b><span>${s.replace(/^son (kademe|kapanış|satış) /, '')}</span></div>`).join('')}</div>`};
  setH(box, `${f0 ? `<div class="mlast"><span class="mlp"><i></i></span><div><small>Son işlem · ${masaClock(f0.ts)}</small><div class="mlt"><b>${escH(f0.dk)}</b> ${escH(f0.t)}${f0.v ? ' · ' + escH(f0.v) : ''}</div></div></div>` : ''}
    ${!S.updated || Date.now() - S.updated > 180000 ? `<div class="warn">${ic('i-info')}<div data-tam="1">Bot verisi güncel olmayabilir. Son rapor gösteriliyor.</div></div>` : ''}
    <button type="button" class="more mask" id="masaAsk">${ic('i-spark')}Asistana sor: bot neden aldı, neden almadı</button>
    <h2 class="mh">${ic('i-layers')}Masalar<span class="hsum">${n} / ${order.length} çalışıyor</span></h2><div class="ozw">${order.map(desk).join('')}</div>
    ${journalH(msX())}
    <h2 class="mh">${ic('i-info')}Bot notları<span class="hsum">bütün masalar</span></h2><div class="card mfeed">${notes.length ? nBar('msf', notes.length) + feedRows(notes, nOf('msf') || 60) : `<div class="empty">${ic('i-list')}<div>Henüz kayıt yok</div></div>`}</div>`);
}
document.addEventListener('click', e => {const b = (e.target as HTMLElement).closest?.('[data-mgo]') as HTMLElement; if (b) {showMasa(false); showView(b.dataset.mgo)}});

document.addEventListener('click', e => {const b = (e.target as HTMLElement).closest?.('[data-arset]') as HTMLElement; if (b) {STAB = b.dataset.arset!; showMasa(false); showSettings(true)}});
