/* Küçük hareketler (1.209.0, iki temada): dolan halka, sayaç, büyüyen çubuk, sekme geçişi, "Kopyalandı" onayı, iskelet ekran.
   YALNIZ görünüm: ayar / emir / aktarım okumaz, yazmaz. Hareketler element.animate ile çalışır; sayfanın yapısını değiştirmez,
   bu yüzden canlı veri kartı yeniden kurunca hareket baştan oynamaz: kaldığı yerden sürer (MV kaydı). "Hareketi azalt" açıksa hiçbiri oynamaz.
   Ayrı dosya (docs/hareket.js): app.js'teki yardımcıları yalnız çalışırken kullanır; mvKur() app.js sonunda çağrılır. */
type MvRec = {el: Element, t: number, d: number, kf: Keyframe[], ps?: string};
const MV = new Map<string, MvRec>(), MV_VAL = new Map<string, string>(), MV_SEEN = new Set<string>(), MV_ROOT = new Map<string, {k: string, n: number, t: number}>();
const mvLess = matchMedia('(prefers-reduced-motion:reduce)');
const mvOff = () => mvLess.matches || document.hidden || !Element.prototype.animate;
const MV_EASE = 'cubic-bezier(.2,.8,.2,1)';

/** Hareketi başlatır; aynı anahtar sürerken öğe yeniden çizildiyse kaldığı yerden devam ettirir */
function mvRun(key: string, el: Element, kf: Keyframe[], d: number, wait = 0, ps?: string, at = 0) {
  try {const a = el.animate(kf, {duration: d, delay: wait, easing: MV_EASE, fill: 'backwards', ...(ps ? {pseudoElement: ps} : {})}); if (at) a.currentTime = at} catch (e) {return}
  if (!at) MV.set(key, {el, t: performance.now(), d: d + wait, kf, ps});
}
function mvKeep(key: string, el: Element, wait = 0): boolean {
  const r = MV.get(key); if (!r) return false;
  const at = performance.now() - r.t;
  if (at >= r.d) {MV.delete(key); return false}
  if (r.el !== el) {r.el = el; mvRun(key, el, r.kf, r.d - wait, wait, r.ps, Math.max(1, at))}
  return true;
}

/** Yazıdaki tek sayı: [ön, değer, ondalık, son]; sayı yoksa ya da birden çoksa null */
function mvNum(s: string): [string, number, number, string] | null {
  const m = /^([^\d]*)(\d{1,3}(?:\.\d{3})*|\d+)(?:,(\d+))?([^\d]*)$/.exec(s); if (!m) return null;
  return [m[1], +(m[2].replace(/\./g, '') + '.' + (m[3] || '0')), (m[3] || '').length, m[4]];
}
const MV_CNT = new Map<string, number>();
/** Sayaç: rakam eski değerden yenisine sayar. Yazıya başkası dokunursa (yeni veri, gizle) hemen bırakır */
function mvCount(key: string, el: Element) {
  if (LANG !== 'tr') return; // İngilizcede yazı sonradan çevrilir (1.234 → 1,234): sayaç araya girerse tutar yanlış okunur
  const n = el.firstChild as Text; if (!n || n.nodeType !== 3) return;
  const run = (n as any)._mv; if (run && run.last === n.nodeValue) return; // zaten sayıyor
  const s = n.nodeValue || '', old = MV_VAL.get(key); if (old === s) return;
  MV_VAL.set(key, s);
  const b = mvNum(s), a = old == null ? null : mvNum(old), now = performance.now();
  if (!b || !b[1] || (old != null && (!a || a[0] !== b[0] || a[3] !== b[3] || a[2] !== b[2]))) return;
  if (now - (MV_CNT.get(key) ?? -1e9) < 3000) return; // canlı fiyat saniyede birkaç kez değişebilir: telefonu yorma
  MV_CNT.set(key, now);
  const from = a ? a[1] : 0, d = a ? 450 : 700, st = {last: s, src: (n as any)._s}; (n as any)._mv = st;
  const step = (t: number) => {
    if (!n.isConnected || n.nodeValue !== st.last || (n as any)._s !== st.src || (n as any)._mv !== st) {if ((n as any)._mv === st) delete (n as any)._mv; return}
    const k = Math.min(1, Math.max(0, (t - now) / d)), e = 1 - Math.pow(1 - k, 3);
    st.last = k < 1 ? b[0] + nf(from + (b[1] - from) * e, b[2]) + b[3] : s; n.nodeValue = st.last;
    if (k < 1) requestAnimationFrame(step); else delete (n as any)._mv;
  };
  step(now);
}

/** Seçili sekme / kutucuk: ışıklı zemin eski yerinden yenisine kayar (yalnız geçiş sürerken görünen ::before) */
function mvTab(key: string, g: Element) {
  const bs = [...g.children].filter(b => b.tagName === 'BUTTON'), i = bs.findIndex(b => b.classList.contains('on')), old = MV_VAL.get(key);
  if (i < 0) {MV_VAL.delete(key); return}
  MV_VAL.set(key, String(i));
  if (mvKeep(key + 'p', bs[i])) {mvKeep(key + 'b', bs[i]); return}
  if (old == null || +old === i || !bs[+old]) return;
  const a = bs[+old].getBoundingClientRect(), b = bs[i].getBoundingClientRect(); if (!a.width || !b.width) return;
  const c = getComputedStyle(bs[i]), look = {backgroundColor: c.backgroundColor, boxShadow: c.boxShadow, opacity: 1, transformOrigin: '0 0'};
  mvRun(key + 'p', bs[i], [{...look, transform: `translate(${a.left - b.left}px,${a.top - b.top}px) scale(${a.width / b.width},${a.height / b.height})`}, {...look, transform: 'none'}], 220, 0, '::before');
  mvRun(key + 'b', bs[i], [{backgroundColor: 'transparent', boxShadow: 'none'}, {backgroundColor: 'transparent', boxShadow: 'none'}], 220);
}

const MV_BARS: [string, (i: number) => Keyframe[], number][] = [
  ['.wkb i', () => [{transform: 'scaleY(0)', transformOrigin: '50% 100%'}, {transform: 'none', transformOrigin: '50% 100%'}], 35],
  ['.kvb i,.bar2 i,.rb i,.dnb u,.dnrb u', () => [{transform: 'scaleX(0)', transformOrigin: '0 50%'}, {transform: 'none', transformOrigin: '0 50%'}], 25],
  ['.kvbar,.dbbar', () => [{clipPath: 'inset(0 100% 0 0)'}, {clipPath: 'inset(0 0 0 0)'}], 0]];
/** Her çizimden sonra: yalnız görünen ekran taranır. Çubuk ve halka ekran açılınca bir kez oynar; sonraki veri yenilemesinde yalnız değişen halka / rakam kayar */
function mvScan() {
  if (mvOff()) return;
  const now = performance.now(), live = new Set<string>();
  document.querySelectorAll<HTMLElement>('main.wrap:not([hidden]),#ovw:not([hidden]),.dnav,#qsh:not([hidden])').forEach(root => {
    const id = root.id || 'dnav', v = id === 'ovw' ? VIEW : ''; live.add(id);
    let o = MV_ROOT.get(id); if (!o || o.k !== v) {o = {k: v, n: (o?.n || 0) + 1, t: now}; MV_ROOT.set(id, o)}
    const kb = id + v;
    root.querySelectorAll('.deck,.stabs,.seg,.nseg,.ocur').forEach((g, i) => mvTab(`${kb}t${i}${g.className}`, g));
    if (id === 'dnav' || id === 'qsh') return;
    root.querySelectorAll('.obig strong,.dbv strong,.dngv strong,.kvht b').forEach((e, i) => mvCount(`${kb}n${i}`, e));
    const first = (k: string) => {const nk = k + '#' + o.n; if (MV_SEEN.has(nk)) return false; MV_SEEN.add(nk); if (MV_SEEN.has(k) && now - o.t > 1200) return false; MV_SEEN.add(k); return true};
    root.querySelectorAll('.ring .fg').forEach((e, i) => {
      const k = `${kb}r${i}`, val = e.getAttribute('stroke-dasharray') || '', old = MV_VAL.get(k), f = first(k); MV_VAL.set(k, val);
      if (!f && Math.abs(parseFloat(old) - parseFloat(val)) < .5) {mvKeep(k, e); return} // %0,5'ten küçük oynama kaydırılmaz
      const from = f || !old ? '0 ' + (val.split(' ')[1] || '101') : old;
      mvRun(k, e, [{strokeDasharray: from}, {strokeDasharray: val}], f ? 700 : 400)});
    MV_BARS.forEach(([sel, kf, gap], s) => root.querySelectorAll(sel).forEach((e, i) => {
      const k = `${kb}b${s}_${i}`, w = gap * Math.min(i % 7, 6); if (first(k)) mvRun(k, e, kf(i), 420, w); else mvKeep(k, e, w)}));
  });
  for (const id of MV_ROOT.keys()) if (!live.has(id)) {const o = MV_ROOT.get(id); o.k = '\0'}
  if (MV_SEEN.size > 4000) MV_SEEN.clear();
}

/* ── İskelet ekran: veri gelirken kutuların yeri belli olur ── */
const skRows = (n = 4) => `<div class="skr" aria-hidden="true">${'<div><i class="sk q"></i><span><i class="sk"></i><i class="sk s"></i></span><i class="sk e"></i></div>'.repeat(n)}</div><span class="skt" role="status">Yükleniyor…</span>`;
const skChart = () => `<div class="skc" aria-hidden="true">${[38, 56, 44, 70, 60, 84, 66, 92, 74, 58].map(h => `<i class="sk" style="height:${h}%"></i>`).join('')}</div><span class="skt" role="status">Yükleniyor…</span>`;
/** Açılış iskeleti: ilk veri gelince kalkar; veri alınamazsa durur ve nedenini yazar */
function mvReady() {document.getElementById('skl')?.remove()}
function mvFail(t: string) {const e = document.getElementById('skl'); if (!e) return; e.classList.add('bad');
  const m = e.querySelector<HTMLElement>('.skm'); m.hidden = false; m.querySelector('div').textContent = t}

/* ── "Kopyalandı": dokunulan düğme kısa süre onay işaretine döner ── */
let MV_BTN: HTMLElement = null, mvBtnT = 0;
function mvCopied() {
  const b = MV_BTN; if (!b || !b.isConnected || Date.now() - mvBtnT > 4000 || b.classList.contains('cpd')) return;
  const h = b.innerHTML, w = b.getBoundingClientRect().width, txt = !!b.textContent.trim();
  b.style.minWidth = w + 'px'; b.classList.add('cpd'); b.innerHTML = ic('i-check') + (txt ? '<span>Kopyalandı</span>' : '');
  const mine = b.firstElementChild; // düğme bu arada yeniden çizildiyse dokunulmaz
  setTimeout(() => {if (!b.isConnected) return; b.classList.remove('cpd'); b.style.minWidth = ''; if (mine?.parentNode === b) b.innerHTML = h}, 1500);
}
function mvKur() {
  document.addEventListener('click', e => {const b = (e.target as HTMLElement).closest?.('button'); if (b) {MV_BTN = b; mvBtnT = Date.now()}}, true);
  keepUp(mvScan, {childList: true, subtree: true, attributes: true, attributeFilter: ['hidden']});
  mvScan();
}
