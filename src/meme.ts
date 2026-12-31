/* ---------- Simya masası (Solana · Simya sıcak cüzdanı) ----------
 * Ayrı dosya (docs/meme.js): app.js'teki ortak yardımcıları yalnız çalışırken kullanır (üst düzeyde app.js işlevi çağrılmaz).
 * Ajanlar: Gözcü (DexScreener'da yeni yükselen Solana tokenleri) → Bekçi (RugCheck, likidite, yaş, piyasa değeri) →
 * Ölçücü (cüzdandaki boş SOL'un yüzdesi) → Pump avcısı (hacim patlaması + alıcı baskısı) → Çıkışçı (kademeli kâr al:
 * stop alışa, üç kademe satış, kalan iz süren stopla; zarar kes, süre, likidite çekilmesi). Elle al / Ekle: mmBuy (bot aynı
 * Bekçi kontrollerinden geçirir). Bütçe sabit değil: Simya cüzdanındaki gerçek tutar; kâr masada kalır ve büyür.
 * Simya payı (Ayarlar, birikim 1 USDT) ve "Simya öncelikli" bölüştürme de para getirir; KASA'ya aktarımı kullanıcı yapar.
 * Ayar: buluttaki şifreli ayarlarda {meme: {...}}; gizli alt anahtarlar (wallet, real, max_loss) özete düz yazılmaz. */
let MM_ULK = false, MM_ULK_T: any = 0; // Simya adresi kilidi
const MM_DEF: any = {gate: true, on: true, real: false, wallet: '', size_pct: 15, max_pos: 10, min_liq: 10000, max_fdv: 20000000, min_age_min: 5, max_age_h: 168,
  tp_pct: 100, tp_part: 50, trail_from: 30, trail_pct: 18, sl_pct: 15, max_hold_h: 6, max_m5: 20, min_ratio: 1.2, min_buys: 6, max_h1: 0, max_slip: 3, max_loss: 15,
  ladder_on: true, be_pct: 15, tp1_pct: 25, tp1_part: 25, tp2_pct: 50, tp2_part: 25, tp3_pct: 35, tp3_part: 15, need_lp_lock: true, no_authority: true, max_top10: 30};
const mmSet = (): any => {const m = ((orig || S?.settings) as any)?.meme; return {...MM_DEF, ...(m && typeof m === 'object' && !Array.isArray(m) ? m : {})}};
/** Sinyal motoru (herkese açık özet) */
const mmP = (): any => {const m = (S as any)?.meme; return m && typeof m === 'object' ? m : null};
/** Gerçek masa (şifreli kayıttan; kilit kapalıyken yok) */
const mmR = (): any => {const r = (S as any)?.memer; return r && typeof r === 'object' ? r : null};
const mmLocked = (): boolean => !!(S as any)?.live_z && !pw;
/** Simya bekçisi (bot/meme_gercek._guard): giriş payını geçici yarıya indirdi mi. Özetten (yalnız yüzde; kilit gerekmez) */
const mmGuard = (): any => {const g = (S as any)?.krl?.smy || mmR()?.guard; return g && typeof g === 'object' ? g : null};
/** Etkin giriş payı (%): ayardaki pay, bekçi küçülttüyse yarısı (ayar değişmez) */
const mmSize = (): number => {const g = mmGuard(); return (+mmSet().size_pct || 0) * (g?.on ? +g.cut || 0.5 : 1)};
const mmPct = (x: number): string => '%' + nf(x, Math.round(x * 10) % 10 ? 1 : 0);
/** Cüzdan değeri (USDT): gerçek masa varsa cüzdandaki SOL + tokenler */
const mmVal = (): number => {const R = mmR(); return R ? Math.max(0, +R.value || 0) : 0};
const mmShort = (a: string) => a && a.length > 12 ? a.slice(0, 4) + '…' + a.slice(-4) : a || '—';
/** Token sembolü: dışarıdan gelir, yalnız güvenli kısa ad */
const mmSym = (s: any, m?: string) => escH(String(s || (m || '').slice(0, 4) || '?').slice(0, 24));
/** Akış notu: kullanıcıya iç ayrıntı gösterilmez (anahtar türetme yolu, gizli ayar adı); rozet zaten ENGEL yazar */
const mmNote = (t: any): string => {const x = String(t).replace(/^GERÇEK /, '').replace(/^ENGEL /, '').replace(/ ?\((?:12 kelime[^)]*|özel anahtar)\)/g, '').replace(/\(?MEME_SOL_[A-Z]+\)?/g, '').replace(/\bmeme(coin)?\b/gi, 'Simya').replace(/\s+([;:,])/g, '$1').trim();
  return typeof noteNum === 'function' ? noteNum(x) : x};
const mmTok = (s: string) => `<div class="coin mmc${coinTag(s).length > 4 ? ' c5' : ''}">${escH(coinTag(s))}</div>`;

/** Kâr hedefleri: [kâr %, o kârda ilk tutarın satılmış olacak toplam %'si] (bot/meme.py want_sold ile aynı hesap):
 *  kademeler (açıksa) + Kâr al kuralı; kademelerle zaten satılmış olan ikinci kez sayılmaz. */
function mmTargets(v: any): [number, number][] {
  const n = (x: any, d: number, lo: number, hi: number) => {const y = +x; return isFinite(y) && y >= lo && y <= hi ? y : d};
  const out: [number, number][] = [];
  let tot = 0;
  if (v.ladder_on !== false) for (const [g, part] of ([[n(v.tp1_pct, 25, 1, 1000), n(v.tp1_part, 25, 1, 100)], [n(v.tp3_pct, 35, 1, 1000), n(v.tp3_part, 15, 1, 100)], [n(v.tp2_pct, 50, 1, 1000), n(v.tp2_part, 25, 1, 100)]] as [number, number][]).sort((a, b) => a[0] - b[0] || a[1] - b[1])) {
    tot = Math.min(100, tot + part); out.push([g, tot]);
  }
  const tp = +v.tp_pct || 100, part = Math.max(1, Math.min(100, +v.tp_part || 100));
  const before = out.filter(t => t[0] <= tp).reduce((a, t) => Math.max(a, t[1]), 0);
  if (part > before + 0.01) out.push([tp, part]);
  return out.sort((a, b) => a[0] - b[0]);
}
/** Sinyal notundan piyasa ölçüleri (canlı veri yoksa): "hacim 3,1x · alıcı 40/10 · 5 dk +%6,0 · 1 sa +%20,0" (eski kayıt "%+6.0") */
function mmWhyMk(why: any): any {
  const m = /hacim ([\d.,]+)x · alıcı (\d+)\/(\d+) · 5 dk ([+−\-%\d.,]+) · 1 sa ([+−\-%\d.,]+)/.exec(String(why || ''));
  if (!m) return null;
  const f = (x: string) => +x.replace('%', '').replace('−', '-').replace(',', '.') || 0;
  return {v: f(m[1]), b: +m[2], s: +m[3], m5: f(m[4]), h1: f(m[5])};
}
/** Elde token satırı (Futures / Global satırıyla aynı düzen): simge · ad, alınma zamanı ve maliyet, piyasa kutucukları,
 *  stop ↔ hedef çubuğu (zarar kes / alış / şimdi / kademe hedefleri) · sağda değer, kâr/zarar rozeti, Ekle. Sola kaydır: Sat. */
function mmRow(p: any, real: boolean, fx = ''): string {
  const v = mmSet(), M = mmP() || {};
  const pp: any = real ? ((M.positions || []) as any[]).find((x: any) => x.mint === p.mint) || {} : p; // sinyal kaydı: stop yeri, canlı piyasa ölçüleri
  const cost = +p.cost || 0, nowV = real ? +p.val || (p.np ? cost : 0) : +p.value || 0, g = nowV - cost, gp = cost ? g / cost * 100 : 0;
  const sold = Math.max(0, Math.min(100, +(p.sold ?? pp.sold) || 0));
  const T = mmTargets(v), next = T.find(t => t[1] > sold + 0.01);
  const sg = typeof pp.sg === 'number' && isFinite(pp.sg) ? +pp.sg : -(+v.sl_pct || 15), sk = String(pp.sk || 'sl');
  const lo = Math.min(sg, 0), hi = Math.max(10, gp, sg + 5, ...T.map(t => t[0]));
  const k = (x: number) => Math.max(0, Math.min(100, (x - lo) / ((hi - lo) || 1) * 100)).toFixed(1);
  const mk: any = pp.mk && typeof pp.mk === 'object' ? pp.mk : mmWhyMk(p.why);
  const sf = pp.safe, gv = typeof sf === 'number' && isFinite(sf) ? `<i class="gv ${sf >= 85 ? 'up' : sf >= 70 ? '' : 'dn'}" style="--g:${Math.max(0, Math.min(100, sf))}" title="Güven puanı"><s>${nf(sf, 0)}</s></i>` : ''; // RugCheck puanı, alım anında
  const why = String(p.why || ''), chip = (c: string, t: string) => `<em class="${c}${t.replace(/<[^>]+>/g, '').length > 14 ? ' w' : ''}">${t}</em>`;
  const chips = (sold > 0 ? chip('inf', `${mmPct(sold)} satıldı`) : p.part ? chip('inf', 'kâr alındı') : '')
    + (p.hand ? chip('inf', 'Masal\'dan alınmadı · soğuk cüzdandan alındı') : p.man || pp.man ? chip('inf', 'elle') : '')
    + (p.hand || p.est || pp.est ? chip('inf', 'maliyet katılma anı fiyatı') : '')
    + (mk ? chip(+mk.v >= 2 ? 'up' : 'z', `Hacim ${nf(+mk.v || 0, 1)}×`) + chip(+mk.b > +mk.s ? 'up' : +mk.b < +mk.s ? 'dn' : 'z', `Alıcı ${+mk.b || 0}/${+mk.s || 0}`)
      + chip(cls(+mk.m5) || 'z', `5 dk ${spc(+mk.m5 || 0, 1)}`) + chip(cls(+mk.h1) || 'z', `1 sa ${spc(+mk.h1 || 0, 1)}`)
      : why && !/^elle /.test(why) ? chip('z', escH(mmNote(why).slice(0, 40))) : '');
  const stopL = sk === 'be' ? '<em>Stop alışta</em>' : sk === 'trail' ? `<em class="${sg >= 0 ? 'up' : 'dn'}">İz süren stop ${spc(sg, 0)}</em>` : `<em class="dn">Zarar kes ${spc(sg, 0)}</em>`;
  // düzen: üstte simge · ad/zaman/maliyet · değer ve kâr/zarar; altta (adın hizasından sağ kenara) kutucuklar + Ekle, çubuk, etiketler
  return `<div class="swr${swOpen === p.mint ? ' open' : ''}" data-i="${escH(p.mint)}"${fx}><button class="swb" type="button" data-sell="${escH(p.mint)}">${ic('i-sell')}Sat</button>
      <div class="row pos swc mmrow">${mmTok(p.sym)}<div class="mid"><b><span class="sy">${mmSym(p.sym, p.mint)}</span>${gv}</b><span><span class="nw1">${ago(+p.ts)} alındı</span> <span class="nw1">maliyet ${U(cost, 2)}</span></span></div>
      <div class="end"><b>${U(nowV, 2)}</b><small class="etl">${usdTL(nowV)}</small><span class="pill ${cls(g) || 'z'}"><i>${g >= 0 ? '▲' : '▼'}</i>${U(Math.abs(g), 2)}</span><span class="est ${cls(g)}">${spc(gp, 1)}${pTL(g)}</span></div>
      <div class="mext"><div class="mxr"><div class="mchips">${chips}</div><button type="button" class="ladd" data-mm="${escH(p.mint)}">${ic('i-plus')}Ekle</button></div>
        <div class="rng">${T.map(t => `<i class="tk${t[1] <= sold + 0.01 ? ' ok' : ''}" style="left:${k(t[0])}%"></i>`).join('')}${sk === 'trail' ? `<i class="st" style="left:${k(sg)}%"></i>` : ''}<i class="av" style="left:${k(0)}%"></i><i class="mk ${cls(g)}" style="left:${k(gp)}%"></i></div>
        <div class="rngl mrl">${stopL}<em class="up">${next ? `Hedef ${spc(next[0], 0)}` : 'Tavan yok'}</em></div></div></div></div>`;
}

/** Neden alım yok (1.189.0): fren yoksa son elenen sinyal ve sebebi */
function mmWait(): string {
  const M = mmP() || {}, g: any = M.agents?.guard, p: any = M.agents?.pump;
  if (M.err) return 'Token verisi gecikmeli; yeni alım bekliyor';
  if (!g?.last || (p?.last && +p.last > +g.last)) return p?.last ? `Alıma hazır · son sinyal ${ago(+p.last)}` : 'Alıma hazır · uygun sinyal bekleniyor';
  return `Alıma hazır · son sinyal ${ago(+g.last)} elendi: ${mmNote(String(g.why || '')).slice(0, 60)}`;
}
/** Portföy freni (bütün masalar): devredeyse sebebi ve ne zaman yeniden sayılacağı (bot/port.py: gün 00:00, hafta Pazartesi 00:00); değilse '' */
function portWhy(): string {
  const P: any = (S as any)?.port || {}, w = String(P.why || 'portföy düşüş freni');
  if (P.hold !== true || P.stop === true) return '';
  return w + (/^haftalık/.test(w) ? ' · Pazartesi 00:00\'da yeniden sayılır' : /^günlük/.test(w) ? ' · gece 00:00\'da yeniden sayılır' : '');
}
/** Masanın durumu: [kısa durum, açıklama, açık mı] */
function mmState(): [string, string, boolean] {
  const v = mmSet(), R = mmR();
  if (!v.on) return ['Kapalı', 'yeni token aramaz', false];
  if (mmLocked()) return ['Kilitli', 'gerçek masayı görmek için kilidi aç', !!v.real];
  if (R?.dead) return ['Durdu', String(R.dead), false];
  if (!R) return ['Cüzdan bekleniyor', 'Simya cüzdanının gizli ayarı bot tarafında okunacak', false];
  if (!v.wallet) return ['Cüzdanı bağla', 'adresi onayla, sonra gerçek masa açılabilir', false];
  if (/tutmadı/.test(String(R.err || ''))) return ['Adres tutmuyor', 'ayardaki adres cüzdanın adresi değil; işlem yapılmaz', false];
  if (!R.addr) return ['Cüzdan bekleniyor', 'bot cüzdanı birkaç saniyede okur', false];
  if (!v.real) return ['Gerçek masa kapalı', 'sinyaller izleniyor, para kullanılmıyor', false];
  if (typeof R.gate === 'string' && R.gate) return ['Kapı kapattı', `${(R.positions || []).length} token elde · ${String(R.gate)}`, false];
  // Alım en az 1 USDT. Pay (yüzde) bundan küçükse ve boş SOL yetiyorsa 1 USDT alınır. 0,02 SOL ücret payı kalır. 10 USDT duvarı yok.
  const val = mmVal();
  if (val < 1) return [val >= 0.01 ? 'Para yetersiz' : 'Para yok', val >= 0.01 ? `Cüzdanda ${U(val, 2)} var; işlem için en az 1 USDT gönder (Para gönder)` : 'Para gönder ile en az 1 USDT gönder', false];
  const px = +R.solpx || 0, freeUsd = px > 0 ? Math.max(0, (+R.sol || 0) - 0.02) * px : val;
  if (freeUsd < 1) return ['Para yetersiz', `Cüzdanda ${U(val, 2)} var; boş SOL 1 USDT'nin altında (0,02 SOL ücret payı kalır). Biraz daha gönder`, false];
  const P: any = (S as any)?.port || {}, held = (R.positions || []).length, mx = +v.max_pos || 10;
  if (P.stop === true || (S?.settings as any)?.stop_all === true) return ['Yeni alım durdu', `${held} token elde · Hepsini durdur açık`, false];
  if (P.hold === true) return ['Yeni alım durdu', `${held} token elde · ${portWhy()}`, false];
  if (held >= mx) return [`${held} token elde`, `En fazla ${mx} token sınırı dolu; biri satılınca yeni alım yapılır`, true];
  return [`${held} token elde`, mmWait(), true];
}

/** Ajan kartları: [anahtar, simge, ad, görev, durum, gövde] (Ajan masası ve Simya sekmesi aynı kartları kullanır) */
function mmAgents(): any[][] {
  const v = mmSet(), M = mmP() || {}, R = mmR(), ag: any = M.agents || {}, st0: any = M.stats || {};
  const gate = typeof R?.gate === 'string' && R.gate ? R.gate : '';
  const on = !!v.on, real = on && !!v.real && !!R && !R.dead && !!v.wallet && v.wallet === R.addr && !gate;
  const st = (ok: boolean, a: string, b: string) => `<em class="ast ${ok ? 'on' : 'off'}"><i></i>${ok ? a : b}</em>`;
  const ln = (k: string, x: string) => `<div class="al"><span>${k}</span><b>${x}</b></div>`;
  const pos: any[] = (R && !mmLocked() ? R.positions : M.positions) || [], tr: any[] = ((R && !mmLocked() ? R.trades : M.trades) || []);
  const sells = tr.filter((t: any) => t.side === 'SAT'), buys = tr.filter((t: any) => t.side === 'AL');
  const lastBlock = (M.log || []).find((l: any) => l[1] === 'risk');
  const free = R ? Math.max(0, (+R.sol || 0) - 0.02) * (+R.solpx || 0) : 0, gd = mmGuard();
  return [
    ['mscan', 'i-eye', 'Gözcü', 'Solana\'da yeni yükselen tokenleri tarar', st(on, 'TARIYOR', 'KAPALI'),
      ln('Taranan', `${nf(+st0.scanned || 0, 0)} token`) + ln('Son tarama', M.updated ? ago(+M.updated) : '—') + (M.err ? ln('Veri', '<span class="dn">gecikmeli</span>') : '')],
    ['mguard', 'i-shield', 'Bekçi', 'Halı çekme riski, likidite, yaş ve piyasa değerini süzer', st(on, 'SÜZÜYOR', 'KAPALI'),
      ln('Engellenen', `${nf(+st0.blocked || 0, 0)}`) + ln('En az likidite', nf((+(M.liq?.val ?? v.min_liq) || 0) / 1000, 0) + 'k USDT' + (M.liq?.auto ? ' · otomatik' : M.liq ? ' · kilitli' : '')) +
      (M.golge ? ln('Deneme 15k / 10k', `${nf(+M.golge.e15?.n || 0, 0)} / ${nf(+M.golge.e10?.n || 0, 0)} token`) : '') +
      ln('Son engel', lastBlock ? escH(String(lastBlock[2]).replace(/^(GERÇEK )?ENGEL /, '').split(':')[0]) : (ag.guard?.sym ? mmSym(ag.guard.sym) : '—'))],
    ['mpump', 'i-bolt', 'Pump avcısı', 'Hacim patlaması ve alıcı baskısında erken biner', st(on && !gate, 'AV BEKLİYOR', gate ? 'KAPI KAPALI' : 'KAPALI'),
      ln('Hacim', '≥ 2× ortalama') + ln('Alıcı/satıcı', `≥ ${nf(+v.min_ratio || 1.3, 1)}×`) +
      ln('Son av', buys[0] ? `${mmSym(buys[0].sym, buys[0].mint)} · ${ago(buys[0].ts)}` : (ag.pump?.sym ? `${mmSym(ag.pump.sym)} · ${ago(+ag.pump.last)}` : '—'))],
    ['msize', 'i-wallet', 'Ölçücü', 'Cüzdandaki boş paranın payıyla girer; kâr masada büyür', st(real, 'GERÇEK PARA', gate ? 'KAPI KAPALI' : on ? 'PARA KULLANMIYOR' : 'KAPALI'),
      ln('Giriş payı', gd?.on ? `${mmPct(mmSize())} <span class="dn">yarım</span>` : mmPct(+v.size_pct || 0)) + ln('Sıradaki giriş', real && free ? U(free >= 1 ? Math.max(free * mmSize() / 100, 1) : free * mmSize() / 100, 2) : '—') + ln('En fazla', `${+v.max_pos || 0} token`) +
      ln('Simya bekçisi', !gd ? '—' : gd.on ? `<span class="dn">payı küçülttü</span>` : 'izliyor') +
      (gd?.on ? `<small class="arole">Son ${+gd.n || 10} satışın toplamı cüzdanın −${mmPct(+gd.loss || 0)} kadarı (eşik −${mmPct(+gd.lim || 0)}). Sonraki ${+gd.ok_n || 5} satış artıya dönünce pay ${mmPct(+v.size_pct || 0)} olur; ayarın değişmedi.</small>` : '')],
    ['mexit', 'i-pnl', 'Çıkışçı', 'Kâr alır, zirveden dönünce satar, zararı keser', st(pos.length > 0, 'KORUYOR', 'BEKLİYOR'),
      ln('Elde', `${pos.length} token`) + ln('Kâr al', typeof akOn === 'function' && akOn('simya') ? akEnd('simya') : v.ladder_on !== false ? mmTargets(v).map(t => '%' + nf(t[0], 0)).join(' · ') : `%${nf(+v.tp_pct || 0, 0)} · ${+v.tp_part >= 100 ? 'hepsi' : '%' + nf(+v.tp_part || 0, 0) + '\'i'}`) + ln('Zarar kes', typeof akOn === 'function' && akOn('simya') ? `%${nf(akSaved('simya', 'sl'), 0)}` : `%${nf(+v.sl_pct || 0, 0)}`) +
      ln('Son satış', sells[0] ? `${mmSym(sells[0].sym, sells[0].mint)} <span class="${cls(+sells[0].pnl || 0)}">${sgn(+sells[0].pnl || 0)}</span>` : '—')],
  ];
}
function mmAgentCards(): string {
  return mmAgents().map(([k, i, n, r, s, body]) => `<div class="agent a-${k}${/ast on/.test(s) ? ' alive' : ' aidle'}"><div class="ah2"><span class="aic">${ic(i)}</span><b>${n}</b></div>${s}<small class="arole">${r}</small>${body}</div>`).join('');
}
const mmFlow = () => flowCard((mmP() || {}).flow, 'güvenli', 'alınan');

/** Cüzdandan elle çıkan para (bot zincirden okur): 3 gün içinde ve "Ben yaptım" denmemişse uyarı gösterilir */
function mmOuts(): any[] {
  if (mmLocked()) return []; const ack = +(localStore('masal_mmout') || 0);
  return ((mmR()?.outs || []) as any[]).filter(o => Array.isArray(o) && +o[0] > ack && Date.now() - +o[0] < 3 * 864e5);
}
function mmOutCard(): string {
  const L = mmOuts(); if (!L.length) return '';
  return `<div class="mmbind bad" data-al="1"><span class="mbi">${ic('i-stop')}</span><div class="mbx"><b>Simya cüzdanından para çıktı</b>
      ${L.map(o => `<small>${U(+o[1] || 0, 2)} · ${ago(+o[0])}</small>`).join('')}<small>Sen yapmadıysan kalan parayı hemen Geri al ile Global'e çek ve cüzdanı değiştir.</small></div>
      <button type="button" class="btn" id="mmOutOk">${ic('i-check')}Ben yaptım</button></div>`;
}

/** Simya nöbetçileri (komuta özeti): cüzdan, fren, veri */
function mmNobet(): [string, string, string, string, string][] {
  const v = mmSet(), R = mmR(), M = mmP() || {}, [s, d, ok] = mmState();
  const lim = +v.max_loss || 0, pnl = R && !mmLocked() ? +R.pnl || 0 : 0, pf = portWhy(), dur = s === 'Yeni alım durdu';
  return [
    ...(mmOuts().length ? [['mo', 'i-stop', 'Cüzdandan para çıktı', 'kontrol et', 'Simya sekmesine bak; sen yapmadıysan parayı geri çek'] as [string, string, string, string, string]] : []),
    ['mw', 'i-wallet', 'Simya cüzdanı', ok || (dur && pf) ? 'sakin' : v.on ? (R?.dead ? 'masa durdu' : R?.gate ? 'yeni alım kapalı' : dur ? 'yeni alım durdu' : 'para bekliyor') : 'sakin', ok || (dur && pf) ? `Simya cüzdanı bağlı · ${U(mmVal(), 2)}` : `${s}: ${d}`],
    ['mf', 'i-power', 'Fren', R?.dead || pf || allWhy() ? 'devrede' : 'sakin', R?.dead ? `Simya masası durdu: ${escH(String(R.dead))}` : stopAll() ? allWhy() : pf ? `Portföy freni: ${escH(pf)}. Bütün masalarda yeni alım durdu, satışlar sürer` : lim > 0 ? `Toplam zarar ${U(lim, 0)} olunca durur · şu an ${sgn(pnl)}` : 'Toplam zarar sınırı kapalı'],
    ['md', 'i-eye', 'Veri', M.err ? 'uyarı var' : 'sakin', M.err ? 'DexScreener / RugCheck verisi gecikmeli; yeni giriş beklenir' : 'Token verisi güncel'],
  ];
}

/** Simya komuta özeti: dikkat kartı + kutular (Özet'teki cmdH ile aynı biçim) */
function mmCmd(only?: boolean, raw?: boolean): string {
  const R = mmR(), M = mmP() || {}, lk = mmLocked(), day0 = new Date().setHours(0, 0, 0, 0);
  const tr: any[] = (R && !lk ? R.trades : M.trades) || [], pos: any[] = (R && !lk ? R.positions : M.positions) || [];
  const dP = tr.filter((t: any) => t.ts >= day0 && t.side === 'SAT').reduce((a: number, t: any) => a + (+t.pnl || 0), 0);
  const arrow = (x: number) => `<em class="dl ${x > 0 ? 'up' : x < 0 ? 'dn' : ''}">${x > 0 ? '↗' : x < 0 ? '↘' : '→'} ${sgn(x)} USDT</em>`;
  const tile = (k: string, i: string, n: string, big: string, d: string, dots: string) => `<div class="ct ct-${k}"><div class="cth"><span class="cti">${ic(i)}</span><span>${n}</span>${d}</div><b>${big}</b>${dots}</div>`;
  const pn = tr.filter((t: any) => t.side === 'SAT').slice(0, 14).map((t: any) => +t.pnl || 0).reverse();
  const tiles = tile('mm', 'i-bolt', 'Simya', R && !lk ? U(mmVal(), 2) : '—', arrow(dP), dotsH(pn))
    + tile('ps', 'i-layers', 'Elde token', String(pos.length) + kzd(pos.map(mmPl)), '', dotsH(pos.map(mmPl)));
  if (raw) return tiles;
  const bento = typeof deskBento === 'function' ? deskBento('mm') : '';
  if (only) return bento || tiles;
  const att = mmNobet().filter(r => r[3] !== 'sakin');
  const tone = (x: string) => x === 'devrede' ? 'bad' : 'wn';
  return `${bento ? `<div class="ctg dbx">${bento}</div>` : ''}<div class="card catt"${att.some(r => ['devrede', 'kontrol et', 'masa durdu'].includes(r[3])) ? ' data-al="1"' : ''}><div class="cah"><b>${att.length ? `${att.length} konu dikkat istiyor` : 'Her şey sakin'}</b><span>riske göre sıralı</span></div>
    ${att.length ? att.map(([, , n, x, d], j) => `<div class="car"><em class="crk ${tone(x)}">${j + 1}</em><div><b>${n} · ${x}</b><small>${d}</small></div></div>`).join('')
      : `<div class="car"><em class="crk ok">${ic('i-check')}</em><div><b>Cüzdan, fren ve veri temiz</b><small>Ajanlar kendi kuralıyla çalışıyor</small></div></div>`}</div>
    ${bento ? '' : `<div class="ctg">${tiles}</div>`}
    <button type="button" class="btn masaGo" style="width:100%;margin:8px 0">${ic('i-grid')}Ajan masası: tüm masalar, bot ne yapıyor</button>`;
}

/** Simya sekmesi */
function renderMeme(): string {
  const v = mmSet(), R = mmR(), M = mmP() || {}, lk = mmLocked(), [st, sd, live] = mmState();
  const real = R && !lk;
  const r = +((S as any)?.xfer?.usdtry || USDTTRY || 0);
  const val = mmVal(), pnl = real ? +R.pnl || 0 : 0;
  const tlx = (u: number) => r ? ` <small class="mtl">≈ ${tl(u * r, 0)}</small>` : '';
  // Simya payı (Ayarlar › Aktarım ve KASA): dışarıdan yatırılan paranın yüzdesi burada birikir, yetince SOL olarak gelir
  const mp: any = typeof mpayP === 'function' ? mpayP() : null, [mpT, mpWhy] = typeof mpayTxt === 'function' ? mpayTxt() : ['', ''];
  // cüzdan bağlama: bot anahtardan adresi türetti, ayarda adres yoksa ya da tutmuyorsa
  const adr: string[] = real ? ((R.addrs || []) as any[]).filter((a: any) => typeof a === 'string' && /^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(a)) : [];
  if (!MM_PICK || !adr.includes(MM_PICK)) MM_PICK = adr[0] || '';
  const miss = real && !!v.wallet && /tutmadı/.test(String(R.err || ''));
  const bind = real && !v.wallet && adr.length ? `<div class="mmbind"><span class="mbi">${ic('i-link')}</span><div class="mbx"><b>Simya cüzdanını bağla</b>
      <small>Bot gizli ayardaki anahtardan ${adr.length > 1 ? 'bu adresleri buldu; Trust Wallet\'taki Solana cüzdanının adresiyle aynı olanı seç' : 'bu adresi buldu; Trust Wallet\'taki Solana cüzdanının adresiyle aynıysa onayla'}:</small>
      <div class="mmadr">${adr.map(a => `<button type="button" class="mma${a === MM_PICK ? ' on' : ''}" data-mma="${escH(a)}"><code class="adr1">${escH(a)}</code></button>`).join('')}</div>
      <small>Bot, adres birebir tutmadıkça hiçbir işlem yapmaz.</small></div>
      <button type="button" class="btn primary" id="mmBind">${ic('i-check')}Bu adres Simya cüzdanım</button></div>`
    : miss ? `<div class="mmbind bad"><span class="mbi">${ic('i-stop')}</span><div class="mbx"><b>Ayardaki adres cüzdanla tutmuyor</b>
      <small>Kayıtlı adres: <code>${escH(mmShort(String(v.wallet)))}</code>. Gizli ayardaki anahtar bu adresin değil; bot işlem yapmaz. Bağlantıyı kaldırınca bot doğru adresleri gösterir.</small></div>
      <button type="button" class="btn" id="mmUnbind">${ic('i-del')}Bağlantıyı kaldır</button></div>` : '';
  // Cüzdan farkı = değer − başlangıç: cüzdandan elle gönderilen para da eksi görünür. Toplam = deskNet (bütün satışlar + eldekiler)
  const trd = real ? deskNet('simya') || 0 : 0, sinc = real && R.start_ts ? dt(+R.start_ts).split(' ')[0] : '';
  const rst = real && R.dead ? `<p class="mnote" data-al="1">${ic('i-info')}Yeniden başlatınca masa yeniden alım yapar ve bugünden itibaren ${U(+v.max_loss || 0, 0)} daha kaybedebilir.</p>
      <button type="button" class="btn${MM_RST ? ' kwarn' : ' primary'}" id="mmRst">${ic('i-refresh')}${MM_RST ? 'Emin misin? Tekrar dokun' : 'Yeniden başlat'}</button>`
    : real && R.start && Math.abs(pnl - trd) >= 2 ? `<p class="mnote">${ic('i-info')}Cüzdan farkı yalnız son sıfırlamadan beri sayılır, giren çıkan parayı da içerebilir. Botun gerçek sonucu Toplam kâr/zarar satırında.</p>
      <button type="button" class="btn${MM_RST ? ' kwarn' : ''}" id="mmRst">${ic('i-refresh')}${MM_RST ? 'Emin misin? Tekrar dokun' : 'Cüzdan farkını bugünden say'}</button>` : '';
  const steps = `<button type="button" class="hson mmon${v.real ? ' on' : ''}" id="mmReal"><span>${ic('i-power')}</span><div><b>Gerçek masa ${v.real ? 'AÇIK' : 'KAPALI'}</b><small>${v.real ? (real && R.dead ? 'masa durdu; Yeniden başlat ile açılır' : real && R.gate ? 'yeni otomatik alım kapalı; satışlar sürer' : 'sinyal gelince Simya cüzdanından alır') : 'sinyaller izlenir, para kullanılmaz'}</small></div><i class="track"><i></i></i></button>`;
  const info = `<div class="xfs"><div class="xinfo mminfo">
      <div>${ic('i-wallet')}<span>Cüzdan</span><b>${real ? U(val, 2) : lk ? 'kilitli' : '—'}${real ? tlx(val) : ''}</b></div>
      ${real && R.start ? `<div>${ic('i-chart')}<span>Toplam kâr/zarar</span><b class="${cls(trd)}">${sgn(trd)} USDT</b></div>` : ''}
      <div>${ic('i-pnl')}<span>Cüzdan farkı${sinc ? ` · ${sinc} sonrası` : ''}</span><b class="${cls(pnl)}">${real && R.start ? sgn(pnl) + ' USDT' : '—'}</b></div>
      <div>${ic('i-coins')}<span>SOL</span><b>${real ? nf(+R.sol || 0, 4) + ' SOL' : '—'}</b></div>
      <div class="mmadrow" id="mmAdr" role="button">${ic(MM_ULK ? 'i-link' : 'i-lock')}<span>Adres</span><b>${real && R.addr ? mmShort(String(R.addr)) : '—'}</b></div>
      ${MM_ULK && v.wallet ? `<div class="mmulk"><code class="adr1">${escH(String(v.wallet))}</code><div class="mmub"><button type="button" class="btn" id="mmCp">${ic('i-copy')}Kopyala</button><button type="button" class="btn" id="mmUnbind2">${ic('i-del')}Değiştir</button></div><small>Kilit açık: 60 saniye sonra kendiliğinden kapanır.</small></div>` : ''}
      <div>${ic('i-target')}<span>Giriş · en fazla</span><b>${mmPct(mmSize())}${mmGuard()?.on ? ' (bekçi)' : ''} · ${+v.max_pos || 0} token</b></div>
      ${mp ? `<div>${ic('i-in')}<span>Simya payı birikimi</span><b>${mpT}</b></div>` : ''}
      <div>${ic('i-stop')}<span>Toplam zarar sınırı</span><b>${+v.max_loss > 0 ? U(+v.max_loss, 0) : 'kapalı'}</b></div></div></div>`;
  const acts = `<div class="mmacts">
      <button type="button" class="btn" data-kvgo="g>m">${ic('i-in')}Para gönder</button>
      <button type="button" class="btn" data-kvgo="m>g">${ic('i-out')}Geri al</button>
      <button type="button" class="btn" id="mmSync">${ic('i-refresh')}Eşleştir</button>
      <button type="button" class="btn" data-sett="meme">${ic('i-gear')}Ayarlar</button></div>`;
  // Para gönder / Geri al: tek kasa sistemi (Kasalar) açılır, kaynak ve hedef seçili gelir; Simya'nın ayrı aktarım penceresi yok
  // elde tokenler: gerçek masa (kilit açıkken) ya da sinyal motoru
  const pos: any[] = (real ? R.positions : M.positions) || [];
  const fresh = freshFx(real ? 'mmR' : 'mm', pos.map((p: any) => String(p.mint))), prow = pos.map((p: any) => mmRow(p, !!real, fresh(String(p.mint)))).join('');
  const wait: any[] = ((M.mreq || []) as any[]).filter((x: any) => Date.now() - (+x.ts || 0) < 180000);
  const trA: any[] = ((real ? R.trades : M.trades) || []).slice(0, 40), tr: any[] = nCut('mmtr', trA, (t: any) => t.side === 'SAT' ? +t.pnl || 0 : null);
  const trow = tr.map((t: any) => {const sell = t.side === 'SAT';
    // sebep kısa çiplere bölünür: "1. kademe · %25'i satıldı, kalanı…" → "1. kademe" "%25 satıldı"; parantez içi ayrı çip
    const why = String(t.reason || '').replace(/%(\d+)'i satıldı.*$/, '%$1 satıldı').replace(/\s*\(([^)]*)\)?\s*$/, ' · $1').replace(/%([-+−])(\d)/g, (_, k, d) => (k === '+' ? '+' : '−') + '%' + d).replace(/(\d)\.(\d)/g, '$1,$2');
    return `<div class="row mmtr">${mmTok(t.sym)}<div class="mid"><b><span class="sy">${mmSym(t.sym, t.mint)}</span><i class="kd ${sell ? 'ls' : 'lu'}">${sell ? 'SAT' : 'AL'}</i></b>${fChips(escH(ago(+t.ts) + (why ? ' · ' + why : '')))}</div>
      <div class="end"><b>${U(+t.usd || 0, 2)}</b>${sell ? `<span class="est ${cls(+t.pnl || 0)}">${sgn(+t.pnl || 0)} · ${spc(+t.pct || 0, 1)}</span>` : ''}</div></div>`}).join('');
  const lg: any[] = ((real ? R.log : M.log) || []).slice(0, 40);
  const lrow = feedRows(lg.map(([ts, k, t]: any) => [+ts, noteKind(k, String(t)), '', feedTxt(mmNote(t))]), nOf('mmlg') || 60);
  const wr = real ? R.win_rate : M.win_rate;
  return `${mmCmd()}
    <h2 class="mh">${ic('i-bolt')}Simya avcısı<span class="hsum">Solana · Simya cüzdanı</span></h2>
    <div class="card mdesk">
      <div class="vihd"><b>${escH(st)}</b><em class="${live ? 'on' : ''}">${live ? 'CANLI' : v.real ? 'BEKLİYOR' : 'KAPALI'}</em></div>
      <p class="mmsd">${escH(sd)}</p>
      ${mmOutCard()}${bind}<div class="visteps">${steps}</div>${info}${rst}${acts}
      ${mp && mpWhy ? `<p class="mnote">${ic('i-info')}Simya payı bekliyor: ${escH(typeof noteNum === 'function' ? noteNum(mpWhy) : mpWhy)}</p>` : ''}
      <p class="mnote">${ic('i-shield')}Bütçe cüzdandaki gerçek para; kâr masada kalır. ${mp?.on ? `Yatırdığın her paranın ${mmPct(+mp.pct || 0)} kadarı buraya gelir.` : 'Para yalnız senin gönderdiğin kadardır.'}</p></div>
    ${mmFlow()}
    <h2 class="mh">${ic('i-coins')}Elde tokenler<span class="hsum">${pos.length} token${real ? '' : lk ? ' · sinyal masası (kilitli)' : ' · sinyal masası'}</span><button class="mset" type="button" id="mmBuyBtn">${ic('i-buy')}Elle al</button></h2>
    ${jobCard('meme')}${wait.length && !jobOf('meme') ? `<p class="mnote">${ic('i-shield')}Elle alım isteği Bekçi kontrolünde: ${wait.map((x: any) => `<b>${escH(mmShort(String(x.q || '')))}</b>`).join(', ')}. Geçerse birkaç saniyede alınır; geçmezse sebebi canlı akışta yazar.</p>` : ''}
    ${prow ? `<div class="card list gpos">${prow}</div><p class="hint" style="margin:6px 2px 0">Elle satmak için satırı sola kaydır. Çubuk: zarar kes ↔ hedef; çizgiler kâr al kademeleri. Halka: RugCheck güven puanı (100 en iyi, 70 altı alınmaz), alım anında.</p>` : `<div class="card"><div class="empty">${ic('i-eye')}<div>${!v.on ? 'Masa kapalı' : real && R.gate ? 'Yeni otomatik alım kapalı; elle alabilirsin' : 'Gözcü pump arıyor; şart oluşunca alır'}</div></div></div>`}
    ${trA.length ? `<h2 class="mh">${ic('i-list')}İşlemler<span class="hsum">${trA.length} işlem</span></h2><div class="card list">${nBar('mmtr', trA.length, true)}${trow || nNone('mmtr')}</div>` : ''}
    <h2 class="mh">${ic('i-spark')}Ajanlar<span class="hsum">${wr == null ? 'henüz satış yok' : 'kazanma %' + nf(+wr, 0)}</span></h2>
    <div class="agrid">${mmAgentCards()}</div>
    ${lrow ? `<h2 class="mh">${ic('i-info')}Canlı akış<span class="hsum">ajanların kararları</span></h2><div class="card mfeed">${nBar('mmlg', lg.length)}${lrow}</div>` : ''}`;
}

/** Ayar kaydı (bulut): kısmi değişiklik; Kaydet düğmesi yerine tek dokunuşla geçerli olan anahtarlar */
async function mmPatch(fn: (m: any) => void, why: string): Promise<boolean> {
  if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return false}
  return cloudPatch(o => {const m = {...MM_DEF, ...(((o as any).meme) || {})}; fn(m); (o as any).meme = m}, why);
}
let MM_PICK = '', MM_RST = false;
function mmBind() {
  const b = document.getElementById('memeBody');
  if (!b) return;
  b.querySelectorAll<HTMLElement>('[data-mmx]').forEach(x => x.onclick = () => mmXfer(x.dataset.mmx));
  b.querySelectorAll<HTMLElement>('[data-mma]').forEach(x => x.onclick = () => {MM_PICK = x.dataset.mma; b.querySelectorAll('.mma').forEach(y => y.classList.toggle('on', y === x))});
  const ar = document.getElementById('mmAdr'); // adres kilitli: önce kilidi aç, sonra değiştir (kullanıcı kuralı)
  if (ar) ar.onclick = () => {if (!mmSet().wallet) return; MM_ULK = !MM_ULK; clearTimeout(MM_ULK_T); if (MM_ULK) MM_ULK_T = setTimeout(() => {MM_ULK = false; mmDraw()}, 60000); mmDraw()};
  const cp = document.getElementById('mmCp');
  if (cp) cp.onclick = async () => {try {await navigator.clipboard.writeText(String(mmSet().wallet || '')); toast('Adres kopyalandı')} catch (e) {toast('Kopyalanamadı')}};
  const ub2 = document.getElementById('mmUnbind2');
  if (ub2) ub2.onclick = async () => {const ok = await mmPatch(m => {m.wallet = ''; m.real = false}, 'Simya cüzdan bağlantısı kaldırıldı');
    MM_ULK = false; if (ok) {toast('Adres kaldırıldı; bot birkaç saniyede adresleri gösterir, yenisini seç'); mmDraw()} else toast('Kaydedilemedi, tekrar dene', patchWhy())};
  const ub = document.getElementById('mmUnbind');
  if (ub) ub.onclick = async () => {const ok = await mmPatch(m => {m.wallet = ''; m.real = false}, 'Simya cüzdan bağlantısı kaldırıldı');
    if (ok) {toast('Bağlantı kaldırıldı; bot birkaç saniyede adresleri gösterir'); mmDraw()} else toast('Kaydedilemedi, tekrar dene', patchWhy())};
  const rl = document.getElementById('mmReal');
  if (rl) rl.onclick = async () => {
    const v = mmSet(), R = mmR(), on = !v.real;
    if (on && (!v.wallet || !R?.addr)) {toast(v.wallet ? 'Cüzdan henüz okunmadı; birkaç saniye sonra tekrar dene' : 'Önce Simya cüzdanını bağla'); return}
    const ok = await mmPatch(m => {m.real = on; m.on = true}, on ? 'Simya gerçek masa açıldı' : 'Simya gerçek masa kapatıldı');
    if (ok) {toast(on ? 'Gerçek masa açıldı: sinyal gelince Simya cüzdanından alır' : 'Gerçek masa kapatıldı: eldeki tokenler satılır'); mmDraw()} else toast('Kaydedilemedi, tekrar dene', patchWhy());
  };
  const oo = document.getElementById('mmOutOk');
  if (oo) oo.onclick = () => {localStore('masal_mmout', String(Date.now())); mmDraw()};
  const rs = document.getElementById('mmRst');
  if (rs) rs.onclick = async () => {
    if (!MM_RST) {MM_RST = true; mmDraw(); setTimeout(() => {MM_RST = false; mmDraw()}, 5000); return}
    MM_RST = false;
    const dead = !!mmR()?.dead, ok = await mmPatch(m => {m.real_reset = Date.now()}, 'Simya cüzdan farkı bugünden sayılıyor');
    if (ok) {toast(dead ? 'Simya birkaç saniyede yeniden başlar' : 'Kaydedildi: fark bugünkü değerden sayılacak'); mmDraw()} else {toast('Kaydedilemedi, tekrar dene', patchWhy()); mmDraw()}
  };
  const bd = document.getElementById('mmBind');
  if (bd) bd.onclick = async () => {
    const a = MM_PICK;
    if (!/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(a)) {toast('Adres geçersiz'); return}
    const ok = await mmPatch(m => {m.wallet = a; m.on = true; m.real = true}, 'Simya cüzdanı bağlandı'); // bağlayınca gerçek masa da açılır (kullanıcı kararı: Simya aktif)
    if (ok) {toast('Simya cüzdanı bağlandı'); mmDraw()} else toast('Kaydedilemedi, tekrar dene', patchWhy());
  };
  const bb = document.getElementById('mmBuyBtn');
  if (bb) bb.onclick = () => mmBuy('');
  const sy = document.getElementById('mmSync');
  if (sy) sy.onclick = () => mmCmdSend({desk: 'memer', act: 'sync', sym: ''}, 'Simya eşleştir', 'Simya cüzdanı yeniden okunuyor');
}
async function mmCmdSend(c: any, why: string, msg: string): Promise<boolean> {
  if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return false}
  const req = {id: 'm' + Date.now().toString(36), ts: Date.now(), ...c};
  const ok = await cloudPatch(o => {(o as any).desk_cmd = [...((o as any).desk_cmd || []).filter((x: any) => Date.now() - (x.ts || 0) < 600000), req]}, why);
  toast(ok ? msg : 'İstek gönderilemedi, tekrar dene', ok ? '' : patchWhy());
  return ok;
}
/** Elle sat (sola kaydır → Sat): sinyal masası satar, gerçek masa aynı tokeni satar */
function mmSell(mint: string) {
  if (!mint) return;
  const p = [...((mmR()?.positions) || []), ...((mmP()?.positions) || [])].find((x: any) => x.mint === mint);
  mmCmdSend({desk: 'meme', act: 'sell', sym: mint}, 'Simya elle sat: ' + (p?.sym || mint.slice(0, 6)), `${p?.sym ? String(p.sym) : 'Token'} satılıyor; birkaç saniyede görünür`);
}

/** Elle al / Ekle (Simya): token adı ya da mint adresi + tutar (USDT karşılığı SOL). Bot isteği Bekçi'nin aynı tuzak
 *  kontrollerinden geçirir; geçmezse alım yapılmaz, sebebi akışa yazılır (mmWatch bildirir). Yalnız gerçek masada. */
let MM_PEND: {ts: number, seen: number, ok?: boolean} | null = null;
function mmBuy(mint0: string) {
  const v = mmSet(), R = mmR(), M = mmP() || {}, r = +((S as any)?.xfer?.usdtry || USDTTRY || 0);
  if (mmLocked()) {toast('Önce kilidi aç'); return}
  if (!v.on) {toast('Simya masası kapalı; Ayarlar › Simya\'dan aç'); return}
  if (!v.wallet || !R?.addr) {toast('Önce Simya cüzdanını bağla (Simya sekmesi)'); return}
  if (!v.real) {toast('Gerçek masa kapalı; elle alım yalnız gerçek masada yapılır'); return}
  if (R.dead) {toast('Simya masası durdu; elle alım yapılamaz'); return}
  const held: any = mint0 ? [...((R.positions || []) as any[]), ...((M.positions || []) as any[])].find((x: any) => x.mint === mint0) : null;
  if (mint0 && !held) {toast('Token artık elde değil'); return}
  const px = +R.solpx || 0, free = Math.max(0, Math.floor(((+R.sol || 0) - 0.02) * px * 100) / 100);
  const q = document.getElementById('qsh'); q.dataset.n = ''; qHead('i-bolt', 'Vazgeç');
  document.getElementById('qTitle').textContent = held ? `${String(held.sym || '')} · ekle` : 'Simya elle al';
  const full = !held && ((R.positions || []) as any[]).length >= (+v.max_pos || 0);
  const why = free < 1 ? 'Simya cüzdanında boşta SOL yok (ücret payı için 0,02 SOL ayrılır). Önce Para gönder.' : full ? `En fazla ${+v.max_pos || 0} token tutulur; önce birini sat.` : '';
  document.getElementById('qText').innerHTML = `<div class="xfs">
      ${held ? `<div class="xinfo"><div>${ic('i-coins')}<span>Token</span><b>${mmSym(held.sym, held.mint)} · ${escH(mmShort(String(held.mint)))}</b></div>
        <div>${ic('i-layers')}<span>Elde</span><b>${U(+held.val || +held.value || 0, 2)} · maliyet ${U(+held.cost || 0, 2)}</b></div></div>`
      : `<label class="gbin askey mbin">${ic('i-coins')}<input id="mbQ" type="text" inputmode="text" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" maxlength="45" placeholder="Token adı ya da adresi"><button type="button" class="aspaste" id="mbPaste">${ic('i-copy')}Yapıştır</button></label>`}
      <div class="xlab">Tutar</div>
      <div class="xamt"><input id="mbAmt" type="number" inputmode="decimal" min="1" step="1" placeholder="0"><span>USDT</span></div>
      <div class="xeq" id="mbEq">&nbsp;</div>
      <div class="xq">${[5, 10, 25, 50].map(n => `<button type="button" data-mb="${n}"${n > free ? ' class="off"' : ''}>${n}</button>`).join('')}<button type="button" class="xall" data-mb="${free}"${free >= 1 ? '' : ' disabled'}>Tümü<small>${U(free, 2)}</small></button></div>
      <div class="xinfo">
        <div>${ic('i-wallet')}<span>Boşta</span><b>${U(free, 2)}${r ? ' · ' + tl(free * r, 0) : ''}</b></div>
        <div>${ic('i-shield')}<span>Bekçi</span><b>havuz kilidi · yetkiler · ilk 10 cüzdan</b></div>
        <div>${ic('i-pnl')}<span>Sonrası</span><b>${typeof akOn === 'function' && akOn('simya') ? `Al-kaç · ${akEnd('simya')}` : `${v.ladder_on !== false ? 'kademeli kâr al' : 'kâr al'} · zarar kes ${mmPct(+v.sl_pct || 0)}`}</b></div>
      </div>
      ${why ? `<div class="warn">${ic('i-info')}<div>${why}</div></div>` : ''}
      <p class="hint" style="margin:8px 2px 0">Gerçek parayla piyasa fiyatından alınır (USDT karşılığı SOL ile). Bekçi tuzak görürse alım yapılmaz; sebebi canlı akışta yazar.${held ? ' Eklemeden sonra kademeler yeni ortalama maliyete göre baştan kurulur.' : ' Adla aramada aynı adlı tokenlerden en likit olanı seçilir; emin olmak için adresi yapıştır.'}</p>
      <button class="btn primary xgo" id="mbGo"${why ? ' disabled' : ''}>${ic(held ? 'i-plus' : 'i-buy')}${held ? 'Ekle' : 'Al'}</button></div>`;
  const inp = document.getElementById('mbAmt') as HTMLInputElement, qi = document.getElementById('mbQ') as HTMLInputElement, go = document.getElementById('mbGo') as HTMLButtonElement;
  const upd = () => {const a = +inp.value || 0; document.getElementById('mbEq').innerHTML = a > 0 ? `≈ ${nf(px ? a / px : 0, 4)} SOL${r ? ' · ' + tl(a * r, 0) : ''}` : '&nbsp;'};
  inp.oninput = upd;
  document.querySelectorAll<HTMLElement>('[data-mb]').forEach(b => b.onclick = () => {inp.value = b.dataset.mb; upd()});
  const ps = document.getElementById('mbPaste');
  if (ps) ps.onclick = async () => {try {qi.value = (await navigator.clipboard.readText()).trim().slice(0, 45)} catch (e) {qi.focus(); toast('Panodan okunamadı; uzun basıp yapıştır')}};
  go.onclick = async () => {
    const sym = held ? String(held.mint) : String(qi?.value || '').trim().replace(/^\$/, ''), amt = Math.round((+inp.value || 0) * 100) / 100;
    if (!/^[A-Za-z0-9]{1,44}$/.test(sym)) {toast('Token adını ya da adresini yaz (yalnız harf ve rakam)'); return}
    if (!(amt >= 1)) {toast('Tutarı yaz (en az 1 USDT)'); return}
    if (amt > free + 0.005) {toast(`En fazla ${U(free, 2)} alınabilir`); return}
    if (go.disabled) return; go.disabled = true;
    const ok = await mmCmdSend({desk: 'meme', act: 'buy', sym, amt}, held ? 'Simya elle ekle' : 'Simya elle al', `${held ? String(held.sym || '') : sym.length > 12 ? mmShort(sym) : sym} isteği gönderildi; Bekçi kontrolünden geçerse birkaç saniyede alınır`);
    if (ok) {q.hidden = true; // o ana kadar görünen notlar bu isteğin sonucu sayılmaz (telefon saati botunkinden farklı olabilir: zaman yerine sıra)
      const last = [...(((mmP() || {}).log || []) as any[]), ...((mmR()?.log || []) as any[])].reduce((m: number, l: any) => Math.max(m, +l?.[0] || 0), 0);
      MM_PEND = {ts: Date.now(), seen: last}; jobAdd({desk: 'meme', n: held ? String(held.sym || '') : sym.length > 12 ? mmShort(sym) : sym, ts: Date.now(), st: 0, seen: last, steps: [['İstek', 'bota gidiyor'], ['Bekçi kontrolü', 'havuz ve rapor okunuyor'], ['Alım', 'Simya cüzdanından alınıyor']]}); if (typeof fastWatch === 'function') fastWatch()} else go.disabled = false;
  };
  q.hidden = false;
}
/** Elle alım isteğinin sonucu, bir kez bildirilir: Bekçi engeli (sinyal akışı) ya da gerçek masanın alım / engel notu */
function mmWatch() {
  if (!MM_PEND) {const j = jobOf('meme'); if (j) MM_PEND = {ts: j.ts, seen: j.seen, ok: j.st > 1}} // uygulama yeniden açıldıysa süren istek (bu dosya app.js'ten önce yüklenir)
  const P = MM_PEND;
  if (!P) return;
  if (Date.now() - P.ts > 240000) {MM_PEND = null; const j = jobOf('meme'); jobEnd(j, j?.st || 0, 'sonuç gelmedi; canlı akışa bak'); return}
  const J = jobOf('meme'); if (J && !J.st && ((mmP() || {}).mreq || []).length) {J.st = 1; jobSave()}
  const fresh = (l: any) => Array.isArray(l) && +l[0] > P.seen;
  const tell = (raw: any) => {MM_PEND = null; const t = mmNote(raw), i = t.indexOf(' · '), j = t.indexOf(': '), w = i > 0 ? t.slice(i + 3) : j > 0 ? t.slice(j + 2) : t;
    jobEnd(J, P.ok ? 2 : 1, w); toast('Elle alım yapılmadı', w)};
  for (const l of (((mmP() || {}).log || []) as any[]).filter(fresh).sort((a: any, b: any) => +a[0] - +b[0])) {
    const t = String(l[2]);
    if (/elle alım yapılmadı|elle alım: istek okunamadı/.test(t)) return tell(t);
    if (/^AL .* · elle (alındı|eklendi)$/.test(t)) {P.seen = +l[0]; P.ok = true; if (J) {J.st = 2; J.seen = P.seen; jobSave()}}
  }
  if (!P.ok || mmLocked()) return;
  for (const l of ((mmR()?.log || []) as any[]).filter(fresh).sort((a: any, b: any) => +a[0] - +b[0])) {
    const t = String(l[2]);
    if (/^GERÇEK AL /.test(t)) {MM_PEND = null; jobEnd(J, 2); toast('Elle alım yapıldı'); return}
    if (/^GERÇEK (ENGEL |\S+ alınamadı)/.test(t)) return tell(t);
  }
}

/** Simya sekmesi ve alt sekmedeki kısa durum */
function mmDraw() {
  if (typeof isGuest === 'function' && isGuest()) return; // misafir: sekme yazısını renderGuest yazar
  mmWatch();
  const t = document.getElementById('dkMeme') as any, v = mmSet(), R = mmR();
  const s = dkTxt(mmLocked() ? 'kilitli' : !v.on ? 'kapalı' : R && mmVal() >= 0.01 ? U(mmVal(), mmVal() < 10 ? 2 : 0) : U(0, 0));
  if (t && t._t !== s) {t.textContent = s; t._t = s}
  if (VIEW !== 'meme' || swDrag) return;
  const b = document.getElementById('memeBody');
  if (b && setH(b, renderMeme())) mmBind();
}

/** Simya aktarımı: g2m (Global → Simya: Global'de SOL alınıp Simya adresine çekilir; "TR üzerinden" seçilirse önce
 *  OKX TR → Global iç transferi istenir, para gelince Simya'ya geçer) · m2g (Simya → Global: SOL gönderilir, Global'de
 *  USDT'ye çevrilir; istenirse KASA'ya ya da OKX TR'ye devam eder). Simya payı ve Simya öncelikli bölüştürme de aynı yolu kullanır. */
/** all: '' tutar · 'sol' Yalnız SOL (tokenlere dokunmaz) · 'all' Hepsi (tokenler, USDT/USDC SOL'a çevrilir) */
let MMX: {via: string, all: string, then: string, tl?: boolean} = {via: 'g', all: '', then: ''};
/** KASA'dan gönderim: kullanıcı Trust Wallet'tan USDT'yi (Arbitrum One) Global'in yatırma adresine yollar; bot gelince SOL alıp Simya'ya çeker */
const mmKasaNote = (X: any) => {const a = String(X?.dep?.g || '');
  return `<div class="mxk">${ic('i-vault')}<div><b>KASA'dan Global'e gönder</b><small>Trust Wallet › KASA › USDT · ağ: Arbitrum One</small>${a ? `<code class="adr1">${escH(a)}</code><button type="button" class="btn" id="mxCopy">${ic('i-copy')}Adresi kopyala</button>` : '<small>Global yatırma adresi kilit açılınca görünür</small>'}</div></div>`};
function mmXfer(dir: string) {
  const R = mmR(), v = mmSet(), X: any = (S as any)?.xfer || {}, q = document.getElementById('qsh'), r = +(X.usdtry || USDTTRY || 0);
  if (mmLocked()) {toast('Önce kilidi aç'); return}
  if (!v.wallet || !R?.addr) {toast('Önce Simya cüzdanını bağla (Simya sekmesi)'); return}
  const g2m = dir === 'g2m', id = 'x' + Date.now().toString(36);
  const solFree = Math.max(0, (+R.sol || 0) - 0.02) * (+R.solpx || 0);
  const draw = () => {
    const cur = (document.getElementById('mxAmt') as HTMLInputElement)?.value || '';
    const gMax = Math.max(0, (+X.g_fund || 0) + Math.max(0, +X.g_tfree || 0) - 0.1), tMax = r && X.free_tl != null ? Math.max(0, +X.free_tl / r * 0.99) : null;
    const mx = g2m ? (MMX.via === 'tr' ? tMax : MMX.via === 'k' ? null : gMax) : solFree;
    const opt = (k: string, on: boolean, n: string, d: string) => `<button type="button" class="mxo${on ? ' on' : ''}" data-mxo="${k}"><b>${n}</b><small>${d}</small></button>`;
    document.getElementById('qText').innerHTML = `<div class="xfs">
      <div class="xroute"><div>${xEnd(g2m ? (MMX.via === 'tr' ? 'tr' : 'g') : 'm')}<b>${g2m ? (MMX.via === 'tr' ? 'OKX TR' : 'OKX Global') : 'Simya'}</b><small>${g2m ? (MMX.via === 'tr' ? 'üzerinden Global' : 'fon hesabı') : U(mmVal(), 2)}</small></div><span class="xar">${ic('i-chev')}</span>
        <div>${xEnd(g2m ? 'm' : MMX.then === 'k' ? 'k' : MMX.then === 'tr' ? 'tr' : 'g')}<b>${g2m ? 'Simya' : MMX.then === 'k' ? 'KASA' : MMX.then === 'tr' ? 'OKX TR' : 'OKX Global'}</b><small>${g2m ? 'Solana · SOL' : 'USDT'}</small></div></div>
      ${g2m ? `<div class="mxg x3">${opt('g', MMX.via === 'g', 'Global\'den', 'boştaki USDT')}${opt('tr', MMX.via === 'tr', 'TR üzerinden', 'önce TR → Global')}${opt('k', MMX.via === 'k', 'KASA\'dan', 'Trust Wallet')}</div>${MMX.via === 'k' ? mmKasaNote(X) : ''}`
        : `<div class="mxg x3">${opt('', MMX.then === '', 'Global\'de kalsın', 'USDT fon hesabı')}${opt('k', MMX.then === 'k', 'KASA\'ya', 'soğuk cüzdan')}${opt('tr', MMX.then === 'tr', 'OKX TR\'ye', 'TL olur')}</div>`}
      <div class="xlab">Tutar${r ? `<span class="xunit"><button type="button" data-mu="u" class="${MMX.tl ? '' : 'on'}">USDT</button><button type="button" data-mu="t" class="${MMX.tl ? 'on' : ''}">TL</button></span>` : ''}</div>
      <div class="xamt"><input id="mxAmt" type="number" inputmode="decimal" min="1" step="1" placeholder="0" value="${MMX.all ? (MMX.all === 'sol' ? (MMX.tl && r ? Math.round(solFree * r) : Math.floor(solFree * 100) / 100) : '') : cur}"${MMX.all ? ' disabled' : ''}><span>${MMX.tl && r ? 'TL' : 'USDT'}</span></div>
      <div class="xeq" id="mxEq">${r && +cur && !MMX.all ? (MMX.tl ? '≈ ' + U(+cur / r, 2) : '≈ ' + tl(+cur * r, 0)) : MMX.all === 'all' ? 'Simya\'daki her şey: tokenler ve USDT/USDC önce kendiliğinden SOL\'a çevrilir' : MMX.all === 'sol' ? 'Yalnız boştaki SOL gönderilir; tokenlere dokunulmaz' : '&nbsp;'}</div>
      <div class="xq">${g2m ? [5, 10, 25, 50].map(n => `<button data-mq="${MMX.tl && r ? Math.round(n * r) : n}"${mx != null && n > mx ? ' class="off"' : ''}>${MMX.tl && r ? nf(n * r, 0) : n}</button>`).join('')
        : [25, 50, 75].map(p => `<button data-mp="${p}"${solFree * p / 100 < 1 ? ' class="off"' : ''}>%${p}</button>`).join('')}${g2m ? `<button class="xall" data-mq="${mx == null ? '' : Math.floor(mx * 100) / 100}"${mx && mx >= 1 ? '' : ' disabled'}>Tümü${mx == null ? '' : `<small>${U(mx, 2)}</small>`}</button>`
        : `<button class="xall${MMX.all === 'sol' ? ' on' : ''}" data-mall="sol"${solFree >= 1 ? '' : ' disabled'}>Yalnız SOL<small>${U(solFree, 2)}</small></button><button class="xall${MMX.all === 'all' ? ' on' : ''}" data-mall="all">Hepsi<small>tokenler dahil</small></button>`}</div>
      <div class="xinfo">
        <div>${ic('i-shield')}<span>Ücret</span><b>${g2m ? 'SOL alım + Solana çekim ücreti' : '~0,000005 SOL ağ ücreti'}</b></div>
        <div>${ic('i-clock')}<span>Süre</span><b>${g2m && MMX.via === 'tr' ? 'TR → Global, sonra birkaç dakika' : g2m && MMX.via === 'k' ? 'Global\'e ulaşınca · en çok 3 sa' : 'Birkaç dakika'}</b></div>
        <div>${ic('i-link')}<span>Simya adresi</span><b>${escH(mmShort(String(R.addr)))}</b></div>
        <div>${ic('i-flag')}<span>Günlük sınır</span><b>${nf(X.day_sum || 0, 0)} / ${U(X.daily_max || 10000, 0)}</b></div>
      </div>
      ${g2m ? '<p class="hint" style="margin:8px 2px 0">Simya adresi OKX Global adres defterinde doğrulanmış olmalı. En az 1 USDT gider; borsanın SOL çekim alt sınırı daha yüksekse bot SOL almadan durur ve sebebi yazar.</p>'
        : '<p class="hint" style="margin:8px 2px 0">Aktarımlar kâr/zarar sayılmaz. Ücret payı için Simya\'da en az 0,02 SOL kalır.</p>'}
      <button class="btn primary xgo" id="mxGo">${ic(g2m ? 'i-in' : 'i-out')}Gönder</button></div>`;
    const inp = document.getElementById('mxAmt') as HTMLInputElement, upd = () => {document.getElementById('mxEq').innerHTML = r && +inp.value ? (MMX.tl ? '≈ ' + U(+inp.value / r, 2) : '≈ ' + tl(+inp.value * r, 0)) : '&nbsp;'};
    document.querySelectorAll<HTMLElement>('[data-mu]').forEach(b => b.onclick = () => {const t = b.dataset.mu === 't'; if (t === !!MMX.tl) return;
      const v = +inp.value; MMX.tl = t; if (v && r) inp.value = String(t ? Math.round(v * r) : Math.floor(v / r * 100) / 100); draw()});
    document.querySelectorAll<HTMLElement>('[data-mp]').forEach(b => b.onclick = () => {const u = Math.floor(solFree * (+b.dataset.mp) / 100 * 100) / 100; if (u < 1) return;
      MMX.all = ''; inp.disabled = false; inp.value = String(MMX.tl && r ? Math.round(u * r) : u); upd()});
    inp.oninput = upd;
    document.querySelectorAll<HTMLElement>('[data-mq]').forEach(b => b.onclick = () => {MMX.all = ''; inp.disabled = false; inp.value = b.dataset.mq; upd()});
    document.querySelectorAll<HTMLElement>('[data-mall]').forEach(b => b.onclick = () => {MMX.all = MMX.all === b.dataset.mall ? '' : b.dataset.mall; draw()});
    {const c = document.getElementById('mxCopy'); if (c) c.onclick = () => {navigator.clipboard?.writeText(String(X?.dep?.g || '')).then(() => toast('Adres kopyalandı'), () => toast('Kopyalanamadı'))}}
    document.querySelectorAll<HTMLElement>('[data-mxo]').forEach(b => b.onclick = () => {if (g2m) MMX.via = b.dataset.mxo; else MMX.then = b.dataset.mxo; draw()});
    document.getElementById('mxGo').onclick = async () => {
      const amt = Math.round((MMX.tl && r ? (+inp.value || 0) / r : (+inp.value || 0)) * 100) / 100, all = !g2m && MMX.all === 'all', solall = !g2m && MMX.all === 'sol';
      if (solall && !(solFree >= 1)) {toast('Simya\'da boşta gönderilecek SOL yok'); return}
      if (!all && !solall && !(amt >= 1)) {toast('Tutarı yaz (en az 1 USDT)'); return}
      if (!all && !solall && mx != null && amt > mx + 0.005) {toast(mx < 1 ? (g2m ? 'Kaynakta boşta gönderilecek para yok' : 'Simya\'da boşta SOL yok') : `En fazla ${U(mx, 2)} gönderilebilir`); return}
      if (!g2m && MMX.then === 'k' && !(((orig || S?.settings) as any)?.xfer?.wd_on)) {toast('Çekim izni kapalı: Ayarlar › Kasalar › Aktarım ve KASA › Çekim izni'); return}
      if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
      const btn = document.getElementById('mxGo') as HTMLButtonElement; if (btn.disabled) return; btn.disabled = true;
      const now = Date.now(), reqs: any[] = [];
      if (g2m && MMX.via === 'tr') reqs.push({id: id + 't', ts: now, dir: 'tr2g', amt, src: 'bos'});
      reqs.push({id, ts: now, dir, amt: all || solall ? Math.max(1, Math.floor(solFree * 100) / 100) : amt, src: 'bos',
        ...(g2m && MMX.via !== 'g' ? {wait: true, via: MMX.via} : {}), ...(all ? {all: true} : {}), ...(solall ? {solall: true} : {}), ...(!g2m && MMX.then ? {then: MMX.then} : {})});
      const ok = await cloudPatch((o: any) => {const l: any[] = o.xfer_req || []; if (!l.some(x => x.id === id)) o.xfer_req = [...l.filter(x => Date.now() - (x.ts || 0) < 3600000), ...reqs]},
        `Simya aktarımı: ${dir} ${all ? 'hepsi' : solall ? 'yalnız SOL' : amt + ' USDT'}`);
      if (ok) {q.hidden = true; toast(g2m ? `Global → Simya: ${all ? '' : nf(amt, 2) + ' USDT '}isteği gönderildi; bot SOL alıp gönderir` : `Simya → Global: ${all ? 'hepsi (tokenler dahil)' : solall ? 'boştaki SOL' : nf(amt, 2) + ' USDT'} isteği gönderildi`)}
      else {btn.disabled = false; toast('İstek gönderilemedi, tekrar dene', patchWhy())}
    };
  };
  q.dataset.n = ''; qHead(g2m ? 'i-in' : 'i-out', 'Vazgeç'); document.getElementById('qTitle').textContent = g2m ? 'Simya\'ya para gönder' : 'Simya\'dan geri al';
  MMX = {via: 'g', all: g2m ? '' : 'sol', then: '', tl: MMX.tl}; // geri alırken varsayılan: Yalnız SOL (tokenlere dokunmaz) // geri alırken varsayılan: hepsi (tokenler kendiliğinden SOL'a çevrilir)
  document.getElementById('qText').innerHTML = ''; draw(); q.hidden = false;
}
