/* ---------- Kurallar menüsü (üst başlıktaki düğme): Kurallar · Geçmiş · Yedekler ----------
 * Ayrı dosya (docs/kurallar.js): app.js'teki ortak yardımcıları yalnız çalışırken kullanır (üst düzeyde app.js işlevi çağrılmaz).
 * Botun dört yenileyicisi (bot/kural_yen → Futures çekirdeği, bot/global_yen → Global kapısı + kuralları, bot/hisse_sec →
 * hisse seçimi, bot/spot_yen → Spot kapısı + kuralları: TL ve USDT çiftleri ayrı) için: şu anki kural, son test, durum, sonraki test; "Şimdi test et" (bot KENDİSİ UYGULAMAZ, bekleyen öneri
 * olur; Uygula / Uygulama kararı kullanıcının); kalıcı geçmiş; yedekler (al, geri dön, indir, dosyadan geri yükle).
 * Veri: özet "krl" (öneri, sıra, sonraki test) + docs/data/kurallar.json (geçmiş düz, yedekler şifreli; bot/kurallar.py).
 * İstekler: buluttaki şifreli ayarlarda {kural_req: [{id, ts, act, ...}]} (desk_cmd ile aynı kalıp; her biri bir kez işlenir). */
type KmWho = 'kyen' | 'gyen' | 'hsec' | 'syen';
const KM_WHO: KmWho[] = ['kyen', 'gyen', 'hsec', 'syen'];
const KM_KINDS: [string, string][] = [['tl', 'TL'], ['usdt', 'USDT']]; // Spot yenileyicinin iki parite türü (bot/spot_yen.KINDS)
/** [ad, simge, renk sınıfı, alt yazı] */
const KM_DESK: Record<string, [string, string, string, string]> = {
  kyen: ['Futures kuralı', 'i-layers', 'v', 'haftada bir · 180 günlük test'],
  gyen: ['Global kuralı', 'i-globe', 't', 'haftada bir · 180 günlük test'],
  hsec: ['Hisse seçimi', 'i-trend', 'p', 'haftada bir · 90 günlük test'],
  syen: ['Spot kuralı', 'i-coins', 'b', 'haftada bir · 180 günlük test · TL ve USDT ayrı']};
const KM_SHORT: Record<string, string> = {kyen: 'Futures', gyen: 'Global', hsec: 'Hisse', syen: 'Spot', smy: 'Simya'}; // smy: Simya bekçisi (yenileyici değil; yalnız geçmiş + durum kartı)
const KM_ACT: Record<string, [string, string, string]> = { // [yazı, simge, renk]
  change: ['kural değişti', 'i-refresh', 'b'], switch: ['ayar değişti', 'i-refresh', 'b'], open: ['yeni alıma açıldı', 'i-check', 'g'],
  close: ['yeni alıma kapandı', 'i-lock', 'a'], apply: ['öneri uygulandı', 'i-check', 'g'], reject: ['öneri uygulanmadı', 'i-minus', 'm'],
  restore: ['yedekten geri dönüldü', 'i-vault', 'v'], on: ['yenileyici açıldı', 'i-power', 'g'], off: ['yenileyici kapatıldı', 'i-power', 'm'],
  cut: ['bekçi payı küçülttü', 'i-shield', 'a'], back: ['bekçi payı geri aldı', 'i-check', 'g']};
const KM_FAIL: Record<string, string> = {half: 'iki yarının ikisi de artıda değil', nb: 'komşu ayarlar iki yarıda artı değil',
  fee: '1,5 kat ücretle artıda değil', better: 'şimdiki kuraldan açıkça iyi değil', dd: 'en büyük düşüş sınırın üstünde',
  sells: 'satış sayısı az (şans payı yüksek)', none: 'şartları sağlayan aday yok'};
/** Yedekten ayar geri yüklenirken DOKUNULMAYAN alanlar: tek seferlik istekler ve zaman damgalı tetikler (eski bir değer
 *  yeniden satış / sıfırlama / aktarım başlatmasın), görünüm, bildirim kanalı, cüzdan, bölüştürme sayaçları. */
const KM_KEEP = ['sell', 'convert', 'liquidate', 'clear', 'clear_all', 'buy', 'desk_cmd', 'kural_req', 'xfer_req', 'xfer_cancel', 'dust', 'test_req',
  'live_reset', 'stop_all', 'deneme', 'lang', 'theme', 'accent'];
const KM_KEEP_SUB: Record<string, string[]> = {lev: ['real_reset', 'ret', 'add_fold', 'preset'], gspot: ['add_fold', 'preset'], meme: ['real_reset', 'wallet', 'safe_fix'],
  notify: ['cleared', 'topic', 'token']};
let KM_TAB = 'kur', KM_ON = false, KM_V = -1, KM_AT = 0, KM_BUSY = false, KM_HIST: any[] = [], KM_BAK: any[] | null = null, KM_LOCK = false;
let KM_RT: any = 0, KM_HF = '', KM_ARM = '', KM_ARMT: any = 0, KM_SET = false, KM_NAME = '', KM_UP: any = null, KM_DRAFT: any = null;
const KM_SENT: Record<string, number> = {};
const KM_STOP: Record<string, number> = {}; // 1.185.1: durdurma isteği gönderildi (bot sıradan düşürene kadar "Durduruluyor…")

const kmK = (): any => {const k = (S as any)?.krl; return k && typeof k === 'object' ? k : {}};
const kmSt = (): any => ((typeof orig !== 'undefined' && orig) || S?.settings || {}) as any;
const kmP2 = (n: number) => String(n).padStart(2, '0');
/** Tarih + saat: 15.12.2026 14:05 (t: saniye) */
const kmDT = (t: number): string => {if (!(+t > 0)) return '—'; const d = new Date(+t * 1000); return `${kmP2(d.getDate())}.${kmP2(d.getMonth() + 1)}.${d.getFullYear()} ${kmP2(d.getHours())}:${kmP2(d.getMinutes())}`};
const kmPc = (v: any): string => v == null || !isFinite(+v) ? '—' : (+v >= 0 ? '+' : '−') + '%' + nf(Math.abs(+v), 1);
const kmPcH = (v: any): string => `<span class="${+v > 0 ? 'up' : +v < 0 ? 'dn' : ''}">${kmPc(v)}</span>`;
const kmG = (v: any): string => nf(+v, Math.round(+v * 10) % 10 ? 1 : 0);
const kmCfg = (c: any): string => `adım %${kmG(c.step)} · kâr %${kmG(c.tp)} · stop %${kmG(c.stop)} · ${+c.coins} coin`;

/** Bir kuralın okunur hâli (HTML; her parça ayrı yazı düğümü: çeviri kalıpları kısa kalır) */
function kmRule(who: string, o: any): string {
  if (!o || typeof o !== 'object') return '—';
  if (who === 'smy') return o.size == null ? '—' : `<span>giriş payı %${kmG(o.size)}</span>`;
  if (who === 'kyen') return o.brk_h == null ? '—' : `<span>${+o.brk_h} sa · stop ${kmG(o.sl_atr)} · hedef ${kmG(o.tp_atr)} ATR</span>`;
  if (who === 'gyen') return `<span>${o.open ? 'yeni alıma açık' : 'yeni alıma kapalı'}</span>${o.cfg ? `<br><span>${kmCfg(o.cfg)}</span>` : ''}`;
  if (who === 'syen') return KM_KINDS.map(([k, n]) => {const d = o[k] || {}; // tür başına: ad · durum, altında seçim
    return `<span class="kmq"><b>${n}</b> · <span>${d.open ? 'yeni alıma açık' : 'yeni alıma kapalı'}</span></span>${d.cfg ? `<br><span>${kmCfg(d.cfg)}</span>` : ''}`}).join('<br>');
  if ('hbrk' in o && !('pick' in o)) return `<span>hisse kırılımı ${o.hbrk ? +o.hbrk + ' sa' : 'ortak kural'}</span>`;
  const p: string[] = Array.isArray(o.pick) ? o.pick.filter((x: any) => typeof x === 'string') : [];
  return p.length ? `<span class="kmsy">${p.map(x => escH(x)).join(' · ')}</span>` : '<span>seçim yok (elle liste geçerli)</span>';
}
/** Açıklama: çok satırlıysa (Spot: tür başına bir satır) her satır ayrı yazı düğümü olur (satır satır çevrilir) */
const kmWhy = (w: any): string => String(w).split('\n').filter(Boolean).map(l => `<span>${escH(l)}</span>`).join('<br>');
/** Şu an yürürlükteki kural (özetten) */
function kmCur(who: string): any {
  const s: any = S || {};
  if (who === 'kyen') return {...(typeof levCore === 'function' ? levCore() : {}), ...(s.kyen?.core || {})};
  if (who === 'gyen') return {open: !!s.gyen?.open, cfg: s.gyen?.cfg || null};
  if (who === 'syen') {const o: any = {}; for (const [k] of KM_KINDS) o[k] = {open: !!s.syen?.[k]?.open, cfg: s.syen?.[k]?.cfg || null}; return o}
  return {pick: s.hsec?.pick || []};
}
/** Yenileyici açık mı (ayarlardan) */
function kmOn(who: string): boolean {
  const st = kmSt();
  if (who === 'kyen') return st.lev?.auto !== false;
  if (who === 'gyen') return typeof gyMan === 'function' ? gyMan(st.gspot || {}) : true;
  if (who === 'syen') return typeof syMan === 'function' ? syMan(st) : true;
  return st.hisse?.auto !== false;
}
/** Son testin sonucu: [rakamlar | null, ek satır] */
function kmLast(who: string): [any, string] {
  const s: any = S || {};
  if (who === 'kyen') {const K = s.kyen; if (!K?.ts) return [null, ''];
    if (K.changed === K.ts && K.pick) return [K.pick, ''];
    return [Array.isArray(K.cur) ? {tot: K.cur[0], h1: K.cur[1], h2: K.cur[2], dd: K.cur[3], fee: K.curh} : null, '']}
  if (who === 'gyen') {const Y = s.gyen; if (!Y?.ts) return [null, ''];
    if (Y.open && Array.isArray(Y.res)) return [{tot: Y.res[0], h1: Y.res[1], h2: Y.res[2], dd: Y.res[3], fee: Y.res[4]}, ''];
    const b = Y.best?.res; return [Array.isArray(b) ? {tot: b[0], h1: b[1], h2: b[2], dd: b[3]} : null, Array.isArray(b) ? (Y.trial ? 'en iyi ayar; şartları sağlayan ayar aşağıda deneniyor' : 'en iyi ayar; şartları sağlayan yok') : '']}
  if (who === 'syen') {const Y = s.syen; if (!Y?.ts) return [null, ''];
    const o: any = {}; let none = 0;
    for (const [k] of KM_KINDS) {const d = Y[k] || {}, r = d.open && Array.isArray(d.res) ? d.res : null, b = d.best?.res;
      if (r) o[k] = {tot: r[0], h1: r[1], h2: r[2], dd: r[3], fee: r[4]}; else if (Array.isArray(b)) {o[k] = {tot: b[0], h1: b[1], h2: b[2], dd: b[3]}; none++}}
    return [o.tl || o.usdt ? o : null, none && KM_KINDS.some(([k]) => Y[k]?.trial && !Y[k]?.open) ? 'en iyi ayarlar; şartları sağlayan ayar aşağıda deneniyor' : none ? (none === 2 ? 'en iyi ayarlar; şartları sağlayan yok' : 'kapalı türde en iyi ayar; şartları sağlayan yok') : '']}
  const H = s.hsec; if (!H?.ts) return [null, ''];
  return [null, `${(H.pick || []).length} / ${Object.keys(H.r || {}).length} hisse şartları sağladı · ${(S as any)?.hsec?.fwd ? 'ileriye dönük test ' + hsFwd() : 'ileriye dönük ilk test sürüyor'}`];
}
/** 1.211.0: kâğıt üstünde deneme (bot/kagit.py): yeni ayar gerçek parayla açılmadan önce geçen gün, sonuç ve ilerleme çubuğu */
function kmTrialH(who: string): string {
  const s: any = (S as any)?.[who]; if (!s) return '';
  const L: [string, any][] = who === 'syen' ? KM_KINDS.map(([k, n]) => [n, s[k]?.trial] as [string, any]) : [['', s.trial]];
  return L.filter(x => x[1]?.ts).map(([n, t]) => {const D = +t.days || 30, d = Math.min(D, Math.max(0, Math.floor((Date.now() / 1000 - t.ts) / 86400)));
    return `<div class="kmd kmdb kmtr"><span>Kâğıt üstünde deneme${n ? ` · ${n}` : ''}</span><b>${who === 'kyen' ? kmRule('kyen', t.cfg) : `<span>${kmCfg(t.cfg)}</span>`}</b>
      <div class="kmtb"><i style="width:${(d / D * 100).toFixed(0)}%"></i></div><small>${d} / ${D} gün${t.pct == null ? ' · ilk sonuç haftalık testte' : ` · şimdiye dek ${kmPc(+t.pct)}`}${t.n == null ? '' : ` · ${t.n} ${who === 'kyen' ? 'işlem' : 'satış'}`}</small></div>`}).join('');
}
/** Durum rozeti: [yazı, sınıf] — izliyor / değiştirdi / kapalı tutuyor / test sürüyor / kapalı */
function kmStatus(who: string): [string, string] {
  const k = kmK(), s: any = S || {}, rec = s[who];
  if (k.q?.[who]?.st || k.busy?.[who]) return ['TEST SÜRÜYOR', 'run'];
  if (k.q?.[who] || Date.now() - (KM_SENT[who] || 0) < 60000) return ['TEST SIRADA', 'run'];
  if (!kmOn(who)) return ['KAPALI', 'off'];
  if (!rec?.ts) return ['İLK TEST SÜRÜYOR', 'run'];
  if (who === 'gyen') return rec.open ? (rec.changed === rec.ts ? ['DEĞİŞTİRDİ', 'chg'] : ['İZLİYOR', 'ok']) : ['KAPALI TUTUYOR', 'hold'];
  if (who === 'kyen') return rec.closed === true || (rec.closed == null && (rec.weak === true || rec.open === false)) ? ['KAPALI TUTUYOR', 'hold'] // 1.183.17: yeni kripto girişi kapalıyken "izliyor" yazmasın
    : rec.changed === rec.ts ? ['DEĞİŞTİRDİ', 'chg'] : ['İZLİYOR', 'ok'];
  if (who === 'syen') {const d = rec[typeof syKind === 'function' ? syKind() : ''] || {}; // rozet seçili paritenin türüne göre
    return d.open ? (d.changed === rec.ts ? ['DEĞİŞTİRDİ', 'chg'] : ['İZLİYOR', 'ok']) : ['KAPALI TUTUYOR', 'hold']}
  if (typeof hsHold === 'function' ? hsHold() : rec.closed === true) return ['KAPALI TUTUYOR', 'hold']; // 1.196.0: ileriye dönük test artıda değil
  const last = KM_HIST.filter(h => h.d === 'hsec' && h.a === 'change').pop();
  return last && Math.abs(last.t - rec.ts) < 3600 ? ['DEĞİŞTİRDİ', 'chg'] : ['İZLİYOR', 'ok'];
}

function showKural(on: boolean) {
  if (!on && KM_ON && OF_OV) {ofBack(); return} // Canlı Ofis'ten açıldıysa oraya dönülür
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
    KM_HIST = Array.isArray(d?.hist) ? d.hist.filter((h: any) => h && typeof h === 'object') : [];
    const b = d?.bak; KM_LOCK = false;
    if (b && b.enc === 1) {if (pw) {try {KM_BAK = (await unseal(b, pw))?.list || []} catch (e) {KM_BAK = null; KM_LOCK = true}} else {KM_BAK = null; KM_LOCK = true}}
    else KM_BAK = Array.isArray(b?.list) ? b.list : [];
    if (KM_BAK) KM_BAK = KM_BAK.filter((x: any) => x && typeof x === 'object' && typeof x.id === 'string');
    KM_V = (+d?.v || 0) >= v ? v : -1; // dosya özetten eskiyse (gönderim gecikmesi) birkaç saniye sonra yeniden denenir
  } catch (e) {/* dosya henüz yok: boş liste */ if (KM_BAK == null && !KM_LOCK) KM_BAK = []}
  finally {KM_BUSY = false}
  if (KM_ON) {kmDraw(); if ((+kmK().v || 0) !== KM_V) {clearTimeout(KM_RT); KM_RT = setTimeout(() => {if (KM_ON) kmLoad()}, 2500)}}
}
/** Her veri yenilemesinde (app.ts render): başlıktaki rozet, açık ekranın çizimi */
function kmTick() {
  const b = document.getElementById('kuralN'); if (b) { const on = KM_WHO.some(w => kmK().pend?.[w]); b.hidden = !on; try { if (on) localStorage.setItem('masal_kdot', '1'); else localStorage.removeItem('masal_kdot'); } catch (e) {} }
  for (const w of KM_WHO) {const k = kmK(), s = KM_SENT[w] || 0; // bot isteği gördüyse (sırada / sonuç / yanıt) "gönderildi" beklemesi biter
    if (s && (k.q?.[w] || (+k.pend?.[w]?.t || 0) * 1000 > s - 5000 || (+k.msg?.[w]?.t || 0) * 1000 > s - 5000)) KM_SENT[w] = 0
    if (KM_STOP[w] && (!k.q?.[w] || Date.now() - KM_STOP[w] > 300000)) KM_STOP[w] = 0} // bot sıradan düşürdü: "Durduruldu" yazısı bot mesajından gelir
  if (!KM_ON) return;
  kmDraw(); if ((+kmK().v || 0) !== KM_V) kmLoad();
}
async function kmSend(r: any, why: string, okMsg: string): Promise<boolean> {
  if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return false}
  if (!pw) {toast('Önce gerçek hesabın kilidini aç'); return false}
  const req = {id: 'k' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), ts: Date.now(), ...r};
  const ok = await cloudPatch(o => {(o as any).kural_req = [...((o as any).kural_req || []).filter((x: any) => x && x.id !== req.id && Date.now() - (x.ts || 0) < 1800000), req]}, why);
  toast(ok ? okMsg : 'İstek gönderilemedi, tekrar dene', ok ? '' : patchWhy());
  return ok;
}

/* ---------- çizim ---------- */
const KM_TABS: [string, string, string][] = [['kur', 'i-rules', 'Kurallar'], ['gec', 'i-clock', 'Geçmiş'], ['yed', 'i-vault', 'Yedekler']];
function kmDraw() {
  const box = document.getElementById('kuralBody'); if (!box) return;
  const tabs = document.getElementById('kuralTabs');
  setH(tabs, `<div class="stabs" style="--n:3">${KM_TABS.map(([k, i, n]) => `<button type="button" class="stb ${KM_TAB === k ? 'on' : ''}" data-ktab="${k}"><span class="ic">${ic(i)}</span><span class="nm">${n}</span>${k === 'kur' && KM_WHO.some(w => kmK().pend?.[w]) ? '<i class="dot"></i>' : ''}</button>`).join('')}</div>`);
  const form = document.getElementById('kuralForm');
  form.hidden = KM_TAB !== 'yed';
  if (KM_TAB === 'yed' && setH(form, kmFormH())) {const i = document.getElementById('kmName') as HTMLInputElement; if (i) {i.value = KM_NAME; i.oninput = () => {KM_NAME = i.value}}
    const f = document.getElementById('kmFile') as HTMLInputElement; if (f) f.onchange = () => kmFile(f)}
  setH(box, KM_TAB === 'kur' ? kmRulesH() : KM_TAB === 'gec' ? kmHistH() : kmBakH());
}
function kmPendH(who: string, p: any): string {
  const none = p.new == null, arm = KM_ARM === who;
  return `<div class="kmp ${none ? 'no' : p.ok ? 'ok' : 'bad'}"><div class="kmph"><b>${none ? 'Test bitti: değişiklik önerisi yok' : 'Bekleyen öneri'}</b><time>${kmDT(p.t)}</time></div>
    ${none ? '' : `<div class="kmd"><span>Şimdiki</span><b>${kmRule(who, p.old)}</b></div><div class="kmd"><span>Öneri</span><b>${kmRule(who, p.new)}</b></div>`}
    ${p.res ? `<div class="kmd kmdb"><span>${none ? 'En iyi aday' : 'Önerinin testi'}</span>${kmTiles(p.res)}</div>` : ''}
    ${p.cur ? `<div class="kmd kmdb"><span>Şimdikinin testi</span>${kmTiles(p.cur)}</div>` : ''}
    ${none ? '' : p.ok ? `<div class="kmk ok">${ic('i-check')}<div><b>Şartları sağlıyor</b><span class="kmw">Uygularsan kâğıt üstündeki deneme beklenmez, hemen gerçek parayla kullanılır.</span></div></div>`
      : `<div class="kmk bad">${ic('i-info')}<div><b>Şartları sağlamıyor</b>${(p.fails || []).map((f: string) => `<span>${KM_FAIL[f] || escH(f)}</span>`).join('')}<span class="kmw">Bot bu ayarı kendisi seçmezdi. Uygularsan karar senin; haftalık otomatik test izlemeye devam eder.</span></div></div>`}
    ${p.why ? `<p class="kmy">${kmWhy(p.why)}</p>` : ''}
    <div class="kmb">${none ? `<button type="button" class="btn" data-km="reject" data-w="${who}">${ic('i-check')}Tamam</button>`
      : `<button type="button" class="btn ${p.ok ? 'primary' : 'kwarn'}" data-km="apply" data-w="${who}">${ic('i-check')}${p.ok ? 'Uygula' : arm ? 'Emin misin? Tekrar dokun' : 'Yine de uygula'}</button><button type="button" class="btn" data-km="reject" data-w="${who}">${ic('i-minus')}Öneriyi geç</button>`}</div></div>`;
}
const AK_DESK: [string, string, string, string, string][] = [
  ['fut', 'Futures', 'i-layers', 'v', 'kyen'], ['global', 'Global', 'i-globe', 't', 'gyen'],
  ['hisse', 'Hisse', 'i-trend', 'p', 'hsec'], ['spot', 'Spot', 'i-coins', 'b', 'syen'],
  ['atilim', 'Atılım', 'i-flag', 'e', 'atilim'], ['simya', 'Simya', 'i-bolt', 'a', 'simya']];
const akRules = (desk: string): any => ((S as any)?.alkac?.rules || {})[desk] || {};
function akRuleText(desk: string): string {
  const r = akRules(desk), pc = (v: any) => '%' + nf(Math.abs(+v || 0) * 100, 1);
  if (desk === 'simya') return `<span>kâr ${pc(r.tp_pct != null ? +r.tp_pct / 100 : 0.12)} · zarar ${pc(r.sl_pct != null ? +r.sl_pct / 100 : 0.08)} · en çok ${hrs(+r.hold_h || 2)} saat · kârda ${+r.tp_part >= 100 || r.tp_part == null ? 'tamamı' : `%${nf(+r.tp_part, 0)} kadarı`} satılır</span>`;
  if (desk === 'atilim') {const s = typeof dnSet === 'function' ? dnSet() : {}; const g = [s.brk ? 'kırılım' : '', s.vwap ? 'VWAP' : '', s.fund ? 'fonlama' : ''].filter(Boolean).join(' · ') || 'giriş kuralı yok';
    return `<span>giriş: ${g}</span><br><span>çıkış: ${(s as any).lev_auto || +s.lev >= DN_LADLEV ? `3 kademeli kâr +%${DN_LAD[0][0]} / +%${DN_LAD[1][0]} / +%${DN_LAD[2][0]}` : `kâr ${pc(r.tp || 0.035)}`} · zarar ${(s as any).lev_auto ? 'kaldıraca göre' : +s.lev > DN_HI ? '%' + nf(dnSl(+s.lev, +r.sl || 0.022) * 100, 2) : pc(r.sl || 0.022)} · en çok ${hrs(+r.hold_h || 16)} saat</span>`}
  if (desk === 'spot' || desk === 'global') return `<span>${+r.look || 16} saatlik kırılım · kâr ${pc(r.tp || 0.022)} · zarar ${pc(r.sl || 0.016)} · en çok ${hrs(+r.hold_h || 8)} saat</span>`;
  return `<span>${+r.brk || 20} saatlik kırılım · kâr ${pc(r.tp || 0.035)} · zarar ${pc(r.sl || 0.022)} · en çok ${hrs(+r.hold_h || 16)} saat</span>`;
}
function akStatus(desk: string): [string, string] {
  const st = kmSt(), P: any = (S as any)?.port || {}, A: any = (S as any)?.alkac || {};
  if (A.q && (A.busy || (A.q || []).includes(desk))) return ['ÖLÇÜM SÜRÜYOR', 'run'];
  if (desk === 'fut' && st.lev?.on === false) return ['SAHİBİ KAPATTI', 'off'];
  if (desk === 'global' && st.gspot?.on === false) return ['SAHİBİ KAPATTI', 'off'];
  if (desk === 'spot' && (S as any)?.strategies?.live?.paused) return ['SAHİBİ KAPATTI', 'off'];
  if (desk === 'hisse' && (st.hisse?.on !== true || st.lev?.on === false)) return ['SAHİBİ KAPATTI', 'off'];
  if (desk === 'atilim' && st.deneme?.on !== true) return ['SAHİBİ KAPATTI', 'off'];
  if (desk === 'simya' && st.meme?.real !== true) return ['SAHİBİ KAPATTI', 'off'];
  // Durum öteki ekranlarla aynı yerden: tam duruş → bütün masaları kesen fren → masanın kendi sebebi
  const four = desk === 'spot' || desk === 'global' || desk === 'fut' || desk === 'hisse', sh = four ? deskShort(desk as any) : '', dn = desk === 'atilim' ? dnSt() : null, M: any = desk === 'simya' ? mmR() : null;
  if (sh === 'durdu' || M?.dead) return ['DURDU', 'hold'];
  if (dn && (dn[0] === 'DURDU' || dn[0] === 'KAPANIYOR')) return dn;
  if (allWhy()) return [P.hold && P.alkac && !stopAll() ? 'AL-KAÇ SINIRI' : 'ALIM DURDURULDU', 'hold'];
  if (sh) return [sh.toLocaleUpperCase('tr'), 'hold'];
  if (dn && dn[0] !== 'ÇALIŞIYOR') return dn; // PARA BEKLİYOR / BAŞLIYOR
  if (desk === 'simya' && !M) return ['VERİ BEKLİYOR', 'run'];
  if (M) {if (typeof M.gate === 'string' && M.gate) return ['KAPI KAPATTI', 'hold'];
    const px = +M.solpx || 0, val = +M.value || 0, free = px > 0 ? Math.max(0, (+M.sol || 0) - 0.02) * px : val;
    if (free < 1) return [val >= 0.01 ? 'PARA YETERSİZ' : 'PARA YOK', 'hold']}
  return ['AÇIK', 'ok'];
}
function kmAkH(): string {
  const A: any = (S as any)?.alkac || {}, meas = A.meas || {};
  let h = `<p class="kmn">${ic('i-flag')}<span>Al-kaç açık. Kartlar botun şu an kullandığı kuralı gösterir; kuralı ve masanın anahtarını Ayarlar'dan değiştirirsin. Ölçüm sonucu yalnız bilgidir; kural kendiliğinden değişmez, masa kapanmaz.</span></p>`;
  for (const [desk, name, icn, col, who] of AK_DESK) {
    if (!akOn(AK_OF[desk])) continue; // bu masa eski kuralda: kartı aşağıda
    const [stt, stc] = akStatus(desk), m = meas[desk] || {}, sent = Date.now() - (KM_SENT[who] || 0) < 60000;
    const stocks = desk === 'hisse' && typeof hsSet === 'function' ? (hsSet().list || []).slice(0, 8).join(' · ') : '';
    h += `<div class="card kmc k-${col}"><div class="kmh"><span class="kmi">${ic(icn)}</span><div class="kmt"><b>${name}</b><small>Al-kaç · botun kullandığı kural</small></div><em class="kst s-${stc}"><i></i>${stt}</em></div>
      <div class="kmd"><span>Şu anki kural</span><b>${akRuleText(desk)}</b></div>
      ${stocks ? `<div class="kmd"><span>İşlem gören hisseler</span><b>${escH(stocks)}</b></div>` : ''}
      ${desk === 'simya' ? `<div class="kmd"><span>Ölçüm</span><b><span>Simya için uzun mum geçmişi yok</span></b></div>`
        : m.err ? `<div class="kmd"><span>Ölçüm</span><b><span>${escH(m.err)}</span></b></div>`
        : m.ts ? `<div class="kmd kmdb"><span>Al-kaç ölçümü</span>${kmTiles({tot: m.test, h1: m.train, h2: m.test, dd: m.dd})}<small>seçim ${kmPc(m.train)} · doğrulama ${kmPc(m.test)}${m.n != null ? ` · ${nf(+m.n, 1)} işlem` : ''}</small></div>`
        : `<div class="kmd"><span>Ölçüm</span><b><span>henüz yok</span></b></div>`}
      ${m.better && m.best ? `<p class="kmn">${ic('i-info')}<span>Daha iyi aday: ${escH(m.best)} · doğrulama ${kmPc(m.best_test)}. Yalnız öneri; uygulanmaz.</span></p>` : ''}
      <div class="kmd kmd2"><span>Ölçüm</span><b><span class="kmdl"><small>son</small>${m.ts ? kmDT(m.ts) : '<span>henüz yok</span>'}</span></b></div>
      <button type="button" class="btn kmgo" data-km="test" data-w="${who}"${sent || A.busy ? ' disabled' : ''}>${ic('i-refresh')}${sent ? 'İstek gönderildi…' : A.busy ? 'Ölçüm sürüyor…' : 'Şimdi test et'}</button></div>`;
  }
  const old = KM_WHO.filter(w => !akOn(KM_AK[w]));
  return h + (old.length ? `<p class="kmn">${ic('i-info')}<span>Al-kaç kapalı masalar (eski kural)</span></p>` + kmOldH(old) : '') + kmSmyH() + kmEglH() + `<p class="hint kmhint">Al-kaç açıkken ölçüm 180 gün, seçim 120 gün / doğrulama 60 gün, ücret, kayma ve vadelide fonlama ile yapılır. Sonuç kuralı değiştirmez. Al-kaç kapanınca eski yenileyici ve 30 günlük kâğıt denemesi geri gelir.</p>`;
}
function kmRulesH(): string {
  if (akOn()) return kmAkH();
  return kmOldH(KM_WHO) + kmSmyH() + kmEglH() + `<p class="hint kmhint">Haftalık otomatik test şartları sağlayan kuralı önce 30 gün kâğıt üstünde dener; artıda biterse kendisi uygular. Elle testte bot uygulamaz: sonucu gösterir, kararı sen verirsin. Şartlar: iki yarı artı · komşular artı · 1,5 kat ücretle artı.</p>`;
}
const KM_AK: Record<string, string> = {kyen: 'fut', hsec: 'fut', gyen: 'global', syen: 'spot'};
/** Eski kural (yenileyici) kartları */
function kmOldH(list: KmWho[]): string {
  const k = kmK();
  let h = '';
  for (const who of list) {
    const [name, icn, col, sub] = KM_DESK[who], [stt, stc] = kmStatus(who), rec: any = (S as any)?.[who], [res, note] = kmLast(who);
    const q = k.q?.[who], sent = Date.now() - (KM_SENT[who] || 0) < 60000, on = kmOn(who), m = k.msg?.[who], p = k.pend?.[who];
    const next = +k.next?.[who] || 0;
    const btn = q?.st ? 'Test sürüyor…' : q ? 'Sırada' : sent ? 'İstek gönderildi…' : 'Şimdi test et';
    const qn = !q || q.st ? '' : q.w === 'wait' ? 'Bot sonraki oturumda başlatır.' : q.w === 'busy' ? 'Süren test bitince başlar.' : ''; // düğmeye sığmayan açıklama altta
    h += `<div class="card kmc k-${col}"><div class="kmh"><span class="kmi">${ic(icn)}</span><div class="kmt"><b>${name}</b><small>${sub}</small></div><em class="kst s-${stc}"><i></i>${stt}</em></div>
      <div class="kmd"><span>Şu anki kural</span><b>${kmRule(who, kmCur(who))}</b></div>
      ${res || note ? `<div class="kmd kmdb"><span>Test sonucu</span>${note ? `<small>${note}</small>` : ''}${res ? kmTiles(res) : ''}</div>` : ''}
      ${on ? kmTrialH(who) : ''}
      <div class="kmd kmd2"><span>Test</span><b><span class="kmdl"><small>son</small>${rec?.ts ? kmDT(rec.ts) : '<span>henüz yok</span>'}</span><span class="kmdl"><small>sonraki</small>${!on ? '<span>kapalı</span>' : next ? (next * 1000 < Date.now() ? '<span>sırası geldi</span>' : kmDT(next)) : '<span>ilk test bekleniyor</span>'}</span></b></div>
      ${!on ? `<p class="kmn">${ic('i-info')}<span>${who === 'kyen' ? 'Futures kendi ayarınla çalışıyor; otomatik kural kapalı.' : who === 'gyen' ? 'Global yenileyici kapalı (masa kapalı ya da kendi yönetiminde).' : who === 'syen' ? 'Spot yenileyici kapalı (kendi yönetiminde, başka strateji ya da sınanmayan parite).' : 'Hisseler elle seçiliyor; otomatik seçim kapalı.'}</span></p>` : ''}
      ${m && !p && !q && Date.now() / 1000 - (+m.t || 0) < 86400 ? (() => {const nt = m.tone ? m.tone === 'info' : m.ok && /uygulanmadı|değişiklik önerisi yok|aynı kaldı/i.test(String(m.txt)); // bot işareti (tone); eski kayıtta metinden
        const okc = m.tone ? m.tone === 'ok' : m.ok;
        return `<p class="kmn ${nt ? '' : okc ? 'ok' : 'bad'}">${ic(nt ? 'i-minus' : okc ? 'i-check' : 'i-info')}<span>${escH(m.txt)}</span></p>`})() : ''}
      ${p ? kmPendH(who, p) : ''}
      ${q ? `<div class="kmb kmq"><button type="button" class="btn" data-km="test" data-w="${who}" disabled>${ic('i-refresh')}${btn}</button><button type="button" class="btn kstop" data-km="stop" data-w="${who}"${KM_STOP[who] ? ' disabled' : ''}>${ic('i-minus')}${KM_STOP[who] ? 'Durduruluyor…' : q.st ? 'Durdur' : 'Sıradan çıkar'}</button></div>${qn ? `<p class="kmn">${ic('i-clock')}<span>${qn}</span></p>` : ''}`
        : `<button type="button" class="btn kmgo" data-km="test" data-w="${who}"${sent || (!on && who !== 'hsec') ? ' disabled' : ''}>${ic('i-refresh')}${btn}</button>`}
      ${who === 'gyen' && on && !q ? `<p class="hint kmhint">Global testi yaklaşık 25 dakika sürer; bot yalnız oturumunun başında başlatabilir.</p>` : ''}
      ${who === 'syen' && on && !q ? `<p class="hint kmhint">Spot testi yaklaşık 10 dakika sürer; bot yalnız oturumunun başında başlatabilir. Kapıyı seçili paritenin türü belirler.</p>` : ''}</div>`;
  }
  const nq = KM_WHO.filter(w => k.q?.[w]).length, allStop = nq > 1 && KM_WHO.every(w => !k.q?.[w] || KM_STOP[w]);
  if (nq > 1) h = `<div class="kmall"><span>${ic('i-clock')}${nq} elle test sırada / sürüyor</span><button type="button" class="btn sm kstop" data-km="stopall"${allStop ? ' disabled' : ''}>${ic('i-minus')}${allStop ? 'Durduruluyor…' : 'Hepsini durdur'}</button></div>` + h;
  return h;
}
/** 1.203.0 · Eğilim izleme (bot/egilim.py): parasız kâğıt kaydı; düğmesi yok, hiçbir masayı etkilemez */
const KM_EGL_DAYS = 90;
function kmEglH(): string {
  const e: any = (S as any)?.egl, d = +e?.days || 0, r = +e?.ret || 0, pc = (v: number) => `<span class="${v < 0 ? 'dn' : v > 0 ? 'up' : ''}">${v < 0 ? '−' : '+'}%${nf(Math.abs(v), 1)}</span>`;
  const l = (a: any): string => Array.isArray(a) && a.length ? a.map((x: any) => escH(x)).join(' · ') : 'yok';
  const hs: number[] = (Array.isArray(e?.h) ? e.h : []).map(Number).filter(isFinite);
  let g = '';
  if (hs.length > 2) {const lo = Math.min(100, ...hs), hi = Math.max(100, ...hs), sp = hi - lo || 1, Y = (v: number) => (4 + (hi - v) / sp * 48).toFixed(1);
    g = `<svg class="egl ${r < 0 ? 'dn' : 'up'}" viewBox="0 0 320 56" preserveAspectRatio="none" aria-hidden="true"><line x1="0" x2="320" y1="${Y(100)}" y2="${Y(100)}"/><path d="${hs.map((v, i) => `${i ? 'L' : 'M'}${(i / (hs.length - 1) * 320).toFixed(1)} ${Y(v)}`).join('')}"/></svg>`}
  return `<div class="card kmc k-e"><div class="kmh"><span class="kmi">${ic('i-eye')}</span><div class="kmt"><b>Eğilim izleme</b><small>parasız kayıt · gerçek emir vermez</small></div><em class="kgs s-${e ? 'ok' : 'run'}"><i></i>${e ? 'İZLENİYOR' : 'BAŞLIYOR'}</em></div>
      ${e ? `<div class="kmng dng"><span class="kmtl"><small>Sonuç</small>${pc(r)}</span><span class="kmtl"><small>En büyük düşüş</small><span>%${nf(+e.dd || 0, 1)}</span></span><span class="kmtl"><small>Gün</small><span>${d} / ${KM_EGL_DAYS}</span></span></div>${g}
      <div class="kmd"><span>Yükseliş yönünde</span><b>${l(e.up)}</b></div><div class="kmd"><span>Düşüş yönünde</span><b>${l(e.dn)}</b></div>
      <div class="kmd"><span>Başlangıç</span><b>${kmDT(+e.since / 1000 + 86400)}</b></div>` : `<p class="kmn">${ic('i-clock')}<span>Bot ilk günlük veriyi okuyor.</span></p>`}
      <p class="kmy">${d >= KM_EGL_DAYS ? 'İzleme süresi doldu: sonucu değerlendirme zamanı.' : '18 kripto · 40, 60 ve 90 günlük yön · günde bir güncellenir. Ücret ve fonlama dahil, kaldıraçsız.'}</p>
      <p class="kmn bad">${ic('i-info')}<span>2020–2025 verisinde kaldı: yılda −%7,4 · en büyük düşüş %79 · gerçek paraya geçirilmeyecek; kayıt yalnız bilgi için sürüyor.</span></p></div>`;
}
/** Simya bekçisi kartı (rozeti "kgs": yenileyici rozetlerinden "kst" ayrı sayılır): test düğmesi yok (masanın geçmiş testi yapılamıyor); canlı satışlara bakar, giriş payını geçici küçültür */
function kmSmyH(): string {
  const g: any = kmK().smy, m: any = kmSt().meme || {}, on = m.on !== false, set = +m.size_pct || 15, cut = +g?.cut || 0.5;
  const lim = +g?.lim || Math.min(25, Math.max(8, 5 * set * (+m.sl_pct || 15) / 100)); // bot/meme_gercek.guard_limit ile aynı
  const [stt, stc] = !on ? ['KAPALI', 'off'] : !g ? ['VERİ BEKLİYOR', 'run'] : g.on ? ['PAYI KÜÇÜLTTÜ', 'hold'] : ['İZLİYOR', 'ok'];
  return `<div class="card kmc" style="--kc:var(--amber);--kb:var(--amber-bg)"><div class="kmh"><span class="kmi">${ic('i-shield')}</span><div class="kmt"><b>Simya bekçisi</b><small>canlı satışlara bakar · geçmiş test yok</small></div><em class="kgs s-${stc}"><i></i>${stt}</em></div>
      <div class="kmd"><span>Giriş payı</span><b>${g?.on ? `<span>%${kmG(set * cut)} (geçici) · ayarın %${kmG(set)}</span>` : `<span>%${kmG(set)} (ayarın)</span>`}</b></div>
      <div class="kmd"><span>Küçültme</span><b><span>son ${+g?.n || 10} satışın toplamı cüzdanın %${kmG(lim)} kadarını aşan zarardaysa pay yarıya iner</span></b></div>
      <div class="kmd"><span>Geri alma</span><b><span>sonraki ${+g?.ok_n || 5} satışın toplamı artıdaysa pay eski haline döner</span></b></div>
      ${g?.t ? `<div class="kmd"><span>Son değişiklik</span><b>${kmDT(+g.t)}</b></div>` : ''}
      ${g?.on ? `<p class="kmn bad">${ic('i-info')}<span>Son satışların toplamı cüzdanın −%${kmG(+g.loss || 0)} kadarı (eşik −%${kmG(lim)}). Ayarın değişmedi; bot yalnız etkin payı küçülttü.</span></p>` : ''}</div>`;
}
/** Geçmiş kartında masa rengi ve simgesi: [renk sınıfı, simge] */
const KM_HD: Record<string, [string, string]> = {kyen: ['v', 'i-layers'], gyen: ['t', 'i-globe'], hsec: ['b', 'i-trend'], syen: ['g', 'i-coins'], smy: ['a', 'i-shield']};
const kmCfgH = (c: any): string => kmCfg(c).split(' · ').map(x => `<span>${x}</span>`).join(' · '); // parça ortasından bölünmez
/** Kural (tek satır, sade): değişiklik kutusunda Önce / Sonra satırı */
function kmRuleLine(who: string, o: any): string {
  if (who === 'syen' && o && typeof o === 'object' && (o.tl || o.usdt)) return KM_KINDS.filter(([k]) => o[k]).map(([k, n]) => {const d = o[k] || {};
    return `<span class="kmrl"><b>${n}</b><span>${d.open ? 'yeni alıma açık' : 'yeni alıma kapalı'}</span>${d.cfg ? `<small>${kmCfgH(d.cfg)}</small>` : ''}</span>`}).join('');
  if (who === 'gyen' && o && typeof o === 'object') return `<span class="kmrl"><span>${o.open ? 'yeni alıma açık' : 'yeni alıma kapalı'}</span>${o.cfg ? `<small>${kmCfgH(o.cfg)}</small>` : ''}</span>`;
  return `<span class="kmrl">${kmRule(who, o)}</span>`;
}
/** Test rakamları kutucuk dizisi: toplam · 1. yarı · 2. yarı · 1,5 kat ücret · düşüş (eşit kutular) */
function kmTiles(r: any): string {
  if (!r || typeof r !== 'object') return '';
  if (r.tl || r.usdt) return KM_KINDS.filter(([k]) => r[k]).map(([k, n]) => `<div class="kmtk"><b>${n}</b>${kmTiles(r[k])}</div>`).join('');
  const t = (lb: string, v: any, pc = true) => `<span class="kmtl"><small>${lb}</small>${pc ? kmPcH(v) : `<b>%${nf(Math.abs(+v), 0)}</b>`}</span>`;
  return `<div class="kmng">${t('Toplam', r.tot)}${t('1. yarı', r.h1)}${t('2. yarı', r.h2)}${r.fee != null ? t('1,5 kat', r.fee) : ''}${r.dd != null ? t('Düşüş', r.dd, false) : ''}</div>`;
}
function kmHistH(): string {
  const all = KM_HIST.slice().reverse(), rows = all.filter(x => !KM_HF || x.d === KM_HF);
  const F: [string, string, string, string][] = [['', 'Tümü', 'i-clock', 'm'], ['kyen', 'Futures', 'i-layers', 'v'], ['gyen', 'Global', 'i-globe', 't'], ['hsec', 'Hisse', 'i-trend', 'b'], ['syen', 'Spot', 'i-coins', 'g'], ['smy', 'Simya', 'i-shield', 'a']];
  let h = `<div class="kmhf kmhf6" id="kmHf">${F.map(([k, n, i, c]) => `<button type="button" class="k-${c} ${KM_HF === k ? 'on' : ''}" data-hf="${k}"><span>${ic(i)}</span><b>${n}</b></button>`).join('')}</div>`;
  const ak = [...new Set(Object.values(KM_AK))].filter(d => akOn(d)), all_ = ak.length === new Set(Object.values(KM_AK)).size;
  if (ak.length) h = `<p class="kmn">${ic('i-info')}${all_ ? '<span>Al-kaç açık. Aşağıdaki kayıtlar eski kural dönemindendir; yeni alımı kapatmaz.</span>' : `<span>Al-kaç açık masalarda aşağıdaki kayıtlar yeni alımı kapatmaz:</span> <span>${ak.map(d => tx(AK_AD[d])).join(', ')}</span>`}</p>` + h;
  if (!rows.length) return h + `<div class="card"><div class="empty">${ic('i-clock')}<div>${all.length ? 'Bu süzgeçte kayıt yok' : 'Henüz kural değişikliği yok'}</div></div></div>`;
  h += nBar('krh', rows.length);
  let day = '';
  for (const x of nCut('krh', rows)) {
    const d = new Date(+x.t * 1000), dk = d.toDateString(), [txt, , col] = KM_ACT[x.a] || [String(x.a || ''), 'i-info', 'm'];
    const [dc, di] = KM_HD[x.d] || ['m', 'i-info'];
    if (dk !== day) {day = dk; h += `<div class="dayh"><span>${d.toLocaleDateString(LANG === 'en' ? 'en-GB' : 'tr-TR', {day: 'numeric', month: 'long', year: 'numeric', weekday: 'long'})}</span></div>`}
    const chg = x.old && x.new, why = x.why ? kmWhy(x.why) : '';
    h += `<div class="card kme k-${dc}"><div class="kmeh"><span class="kmi">${ic(di)}</span><div class="kmet"><b>${KM_SHORT[x.d] || escH(x.d)}</b><span class="kmes"><em class="kmsc ka-${col}">${txt}</em><em class="kby ${x.by === 'elle' ? 'man' : ''}">${x.by === 'elle' ? 'elle' : 'otomatik'}</em></span></div>
        <time>${kmP2(d.getHours())}:${kmP2(d.getMinutes())}</time></div>
      ${chg ? `<div class="kmch"><div class="kmcr"><small>Eski</small><div>${kmRuleLine(x.d, x.old)}</div></div><div class="kmcr nw"><small>${x.a === 'reject' ? 'Öneri' : 'Yeni'}</small><div>${kmRuleLine(x.d, x.new)}</div></div></div>` : ''}
      ${x.res ? kmTiles(x.res) : ''}
      ${why ? `<details class="kmwy"><summary><span>Ayrıntı</span><i></i></summary><p>${why}</p></details>` : ''}</div>`;
  }
  return h + `<p class="hint kmhint">Son 200 kayıt kalıcıdır; bildirim geçmişini temizlemek bunları silmez.</p>`;
}
function kmFormH(): string {
  return `<section><h2>${ic('i-plus')}Yedek al</h2><div class="card kmf">
    <input class="inp" id="kmName" type="text" maxlength="40" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Yedeğin adı (ör. deneme öncesi)">
    <div class="sw ${KM_SET ? 'on' : ''}" data-km="set"><div class="lb"><b>Ayarlarımı da ekle</b><span>Uygulamadaki ayarların şifreli olarak yedeğe girer</span></div><div class="track"><i></i></div></div>
    <div class="kmb"><button type="button" class="btn primary" data-km="bak">${ic('i-vault')}Yedek al</button><button type="button" class="btn" data-km="file">${ic('i-in')}Dosyadan geri yükle</button></div>
    <input type="file" id="kmFile" accept=".json,application/json" hidden></div></section>`;
}
function kmBakRow(b: any, up?: boolean): string {
  const r = b.rules || {};
  return `<div class="kmbk${up ? ' kup' : ''}"><div class="kmh"><span class="kmi ${b.auto ? 'm' : 'a'}">${ic(up ? 'i-in' : 'i-vault')}</span><div class="kmt"><b>${escH(String(b.name || 'Yedek').replace(/^(otomatik|elle)\s*·\s*/i, ''))}</b><small><time>${kmDT(b.t)}</time></small></div>
      <div class="kmtg"><em class="kby ${b.auto ? '' : 'man'}">${up ? 'dosya' : b.auto ? 'otomatik' : 'elle'}</em>${b.set ? `<em class="kby set">ayarlar dahil</em>` : ''}</div></div>
    <div class="kmd"><span>Futures</span><b>${kmRule('kyen', r.kyen)}</b></div><div class="kmd"><span>Global</span><b>${kmRule('gyen', r.gyen)}</b></div><div class="kmd"><span>Hisse</span><b>${kmRule('hsec', r.hsec)}</b></div>${r.syen ? `<div class="kmd"><span>Spot</span><b>${kmRule('syen', r.syen)}</b></div>` : ''}
    <div class="kma">${up ? `<button type="button" class="btn sm primary" data-km="upgo">${ic('i-check')}Geri yükle</button><button type="button" class="btn sm" data-km="upno">${ic('i-minus')}Vazgeç</button>`
      : `<button type="button" class="btn sm" data-km="res" data-id="${escH(b.id)}">${ic('i-refresh')}Geri dön</button>${b.set ? `<button type="button" class="btn sm" data-km="resset" data-id="${escH(b.id)}">${ic('i-gear')}Ayarlar</button>` : ''}<button type="button" class="btn sm" data-km="dl" data-id="${escH(b.id)}">${ic('i-out')}İndir</button><button type="button" class="btn sm kdel" data-km="del" data-id="${escH(b.id)}">${ic('i-trash')}Sil</button>`}</div></div>`;
}
function kmBakH(): string {
  const m = kmK().msg?.yedek;
  const tn = m ? (m.tone || (m.ok ? 'ok' : 'warn')) : ''; // bot işareti: ok yeşil · info gri · warn turuncu
  let h = m && Date.now() / 1000 - (+m.t || 0) < 600 ? `<p class="kmn ${tn === 'ok' ? 'ok' : tn === 'info' ? '' : 'bad'}">${ic(tn === 'ok' ? 'i-check' : tn === 'info' ? 'i-minus' : 'i-info')}<span>${escH(m.txt)}</span></p>` : '';
  if (KM_UP) h += `<section><h2>${ic('i-in')}Dosyadan yüklenen yedek</h2><div class="card kml">${kmBakRow(KM_UP, true)}</div>
    <p class="hint kmhint">Geri yükle: kuralları bot uygular ve geçmişe yazar${KM_UP.set ? '; ayarlar taslağa yüklenir, Kaydet\'e basınca geçerli olur' : ''}.</p></section>`;
  const list = (KM_BAK || []).slice().sort((a, b) => (+b.t || 0) - (+a.t || 0));
  h += `<section><h2>${ic('i-vault')}Yedekler<span class="hsum">${list.length}</span></h2>`;
  if (KM_LOCK) return h + `<div class="card"><div class="empty">${ic('i-lock')}<div>Yedekler şifreli. Görmek için önce gerçek hesabın kilidini aç.</div></div></div></section>`;
  if (!list.length) return h + `<div class="card"><div class="empty">${ic('i-vault')}<div>${KM_BAK == null ? 'Yükleniyor…' : 'Henüz yedek yok. Bot bir kuralı değiştirmeden önce kendisi yedek alır.'}</div></div></div></section>`;
  return h + `<div class="card kml">${nBar('krb', list.length)}${nCut('krb', list).map(b => kmBakRow(b)).join('')}</div>
    <p class="hint kmhint">${typeof akOn === 'function' && akOn() ? 'Al-kaç açıkken yedekten geri dönüş Al-kaç kuralını değiştirmez; bot geri yüklemeyi uygulamaz. ' : ''}Geri dön: bot kuralları yedekteki hâline getirir, önce şimdiki hâli yedekler, geçmişe yazar. Testi 75 günden eski bir yedek Global'i ya da Spot'u yeni alıma açmaz. Futures'ta geri dönüş ve şartları sağlamayan öneriyi zorla uygulamak yeni kripto girişini hemen açmaz; bot kuralı hemen yeniden sınar, sağlam bulursa açılır. Haftalık otomatik test sürer.</p></section>`;
}

/* ---------- işlemler ---------- */
function kmBind() {
  const root = document.getElementById('kuralv'); if (!root || (root as any)._km) return; (root as any)._km = 1;
  root.addEventListener('click', e => {
    const t = e.target as HTMLElement;
    const tb = t.closest<HTMLElement>('[data-ktab]'); if (tb) {KM_TAB = tb.dataset.ktab; scrollTo(0, 0); kmDraw(); return}
    const hf = t.closest<HTMLElement>('[data-hf]'); if (hf) {KM_HF = hf.dataset.hf; kmDraw(); return}
    const b = t.closest<HTMLElement>('[data-km]'); if (!b || (b as HTMLButtonElement).disabled) return;
    kmAct(b.dataset.km, b.dataset.w || b.dataset.id || '');
  });
}
async function kmAct(act: string, arg: string) {
  const k = kmK();
  if (act === 'stop' || act === 'stopall') { // 1.185.1: elle testi durdur / sıradan çıkar (onay penceresi yok)
    const ws = act === 'stopall' ? KM_WHO.filter(w => k.q?.[w] && !KM_STOP[w]) : [arg];
    if (!ws.length || ws.some(w => KM_STOP[w])) return;
    for (const w of ws) KM_STOP[w] = Date.now();
    kmDraw();
    const ok = await kmSend({act: 'stop', who: act === 'stopall' ? 'all' : arg}, act === 'stopall' ? 'Kural testleri: hepsini durdur' : 'Kural testi durdur: ' + KM_SHORT[arg],
      'Durdurma isteği gönderildi; bot birkaç saniye içinde durdurur');
    if (!ok) {for (const w of ws) KM_STOP[w] = 0; kmDraw()}
    return;
  }
  if (act === 'test') {
    if (KM_SENT[arg] && Date.now() - KM_SENT[arg] < 60000) return;
    KM_SENT[arg] = Date.now(); kmDraw();
    const ok = await kmSend({act: 'test', who: arg}, 'Kural testi: ' + KM_SHORT[arg], 'Test isteği gönderildi; bot sonucu öneri olarak gösterecek');
    if (!ok) {KM_SENT[arg] = 0; kmDraw()}
  } else if (act === 'apply' || act === 'reject') {
    const p = k.pend?.[arg]; if (!p) return;
    if (act === 'apply' && p.new != null && !p.ok && KM_ARM !== arg) { // şartları sağlamayan öneri: ikinci dokunuşla (açık uyarı ekranda)
      KM_ARM = arg; clearTimeout(KM_ARMT); KM_ARMT = setTimeout(() => {KM_ARM = ''; if (KM_ON) kmDraw()}, 5000); kmDraw(); return}
    KM_ARM = '';
    const ok = await kmSend({act: p.new == null ? 'reject' : act, who: arg, pid: p.id, ...(act === 'apply' && !p.ok ? {force: true} : {})}, (act === 'apply' ? 'Kural önerisi uygula: ' : 'Kural önerisi reddet: ') + KM_SHORT[arg],
      act === 'apply' ? 'Karar gönderildi; bot kuralı uygulayıp geçmişe yazacak' : 'Karar gönderildi; kural aynı kalıyor');
    if (ok) {delete k.pend[arg]; kmDraw(); kmTick()}
  } else if (act === 'set') {KM_SET = !KM_SET; kmDraw()}
  else if (act === 'bak') {
    let box: any = null;
    if (!token) {toast('Önce Ayarlar\'dan GitHub bağlantısını kur'); return}
    if (!pw) {toast('Önce gerçek hesabın kilidini aç'); return}
    if (KM_SET) {try {const cur = (await cloudGet())[0]; box = await seal(kmStrip(cur), pw)} catch (e) {toast('Ayarlar okunamadı; yedek alınmadı'); return}}
    const ok = await kmSend({act: 'backup', name: (KM_NAME || '').trim().slice(0, 40) || 'Yedek', ...(box ? {set: box} : {})}, 'Kural yedeği al', 'Yedek isteği gönderildi; birkaç saniyede listede görünür');
    if (ok) {KM_NAME = ''; const i = document.getElementById('kmName') as HTMLInputElement; if (i) i.value = ''}
  } else if (act === 'file') {(document.getElementById('kmFile') as HTMLInputElement)?.click()}
  else if (act === 'upno') {KM_UP = null; kmDraw()}
  else if (act === 'upgo') {const u = KM_UP; if (!u) return;
    const ok = await kmSend({act: 'restore', rules: u.rules, name: String(u.name || 'dosya').slice(0, 40)}, 'Kural yedeği dosyadan geri yükle', 'Geri yükleme isteği gönderildi; bot kuralları uygulayacak');
    if (ok) {KM_UP = null; kmDraw(); if (u.set) kmSetBack(u.set)}
  } else {
    const b = (KM_BAK || []).find(x => x.id === arg); if (!b) return;
    if (act === 'res') await kmSend({act: 'restore', bid: b.id}, 'Kural yedeğine geri dön', 'Geri dönüş isteği gönderildi; bot kuralları uygulayacak');
    else if (act === 'resset') kmSetBack(b.set);
    else if (act === 'dl') kmDownload(b);
    else if (act === 'del') {const ok = await kmSend({act: 'del', bid: b.id}, 'Kural yedeği sil', 'Yedek silindi'); if (ok) {KM_BAK = (KM_BAK || []).filter(x => x.id !== b.id); kmDraw()}}
  }
}
/** Yedeğe giren ayarlar: tek seferlik istekler ve tetikler hariç */
function kmStrip(o: any): any {
  const c = JSON.parse(JSON.stringify(o || {}));
  for (const k of KM_KEEP) delete c[k];
  return c;
}
/** Yedekteki kurallar bölümü biçimce doğru mu (asıl denetim botta: bot/kurallar.valid_rules) */
function kmValid(r: any): boolean {
  const n = (v: any) => typeof v === 'number' && isFinite(v);
  if (!r || typeof r !== 'object' || !r.kyen || !r.gyen || !r.hsec) return false;
  if (!n(r.kyen.brk_h) || !n(r.kyen.sl_atr) || !n(r.kyen.tp_atr)) return false;
  if (typeof r.gyen.open !== 'boolean' || (r.gyen.open && !r.gyen.cfg)) return false;
  if (r.gyen.cfg != null && !['step', 'tp', 'stop', 'coins', 'uni'].every(x => n(r.gyen.cfg?.[x]))) return false;
  if (r.syen != null) { // Spot bölümü eski yedeklerde yok; varsa iki tür de biçimce doğru olmalı
    if (typeof r.syen !== 'object') return false;
    for (const [k] of KM_KINDS) {const d = r.syen[k];
      if (!d || typeof d.open !== 'boolean' || (d.open && !d.cfg) || (d.cfg != null && !['step', 'tp', 'stop', 'coins'].every(x => n(d.cfg?.[x])))) return false}}
  return Array.isArray(r.hsec.pick) && r.hsec.pick.length <= 40 && r.hsec.pick.every((x: any) => typeof x === 'string' && /^[A-Z0-9]{1,16}$/.test(x));
}
/** Yedeği dosya olarak indir: içerik kullanıcının şifresiyle şifreli (depo dışında da açık durmaz) */
async function kmDownload(b: any) {
  if (!pw) {toast('Önce gerçek hesabın kilidini aç'); return}
  try {
    const box = await seal({masal_yedek: 1, t: b.t, name: b.name, rules: b.rules, ...(b.set ? {set: b.set} : {})}, pw);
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
  if (!o || o.masal_yedek !== 1 || !kmValid(o.rules)) return null;
  if (o.set != null && !(o.set && o.set.enc === 1 && typeof o.set.ct === 'string')) return null;
  return {id: '', t: +o.t || 0, name: String(o.name || 'dosya').slice(0, 40), auto: false, rules: o.rules, ...(o.set ? {set: o.set} : {})};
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
  KM_DRAFT = o; OF_RET = OF_OV = false; showKural(false); showSettings(true);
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
  renderForm(); toast('Yedekteki ayarlar taslağa yüklendi · gözden geçir, geçerli olması için Kaydet\'e bas');
}
