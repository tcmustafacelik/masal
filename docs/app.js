"use strict";
const APP_VERSION = '1.261.0';
let S = null, sel = 'live';
function localStore(k, v) { try {
    if (v === undefined)
        return localStorage.getItem(k);
    localStorage.setItem(k, v);
}
catch (e) {
    return null;
} }
const NF = {};
const nf = (v, d = 2) => (NF[d] || (NF[d] = new Intl.NumberFormat('tr-TR', { minimumFractionDigits: d, maximumFractionDigits: d }))).format(v);
const tl = (v, d = 2) => nf(v, d) + '\u00a0TL';
const U = (v, d = 2) => nf(v, d) + '\u00a0USDT';
const ut = (x) => x.replace(/([+\-−]?)\$(\d[\d.,]*)/g, '$1$2\u00a0USDT').replace(/(\d[\d.,]*) ?\$/g, '$1\u00a0USDT').replace(/\u00a0USDT USDT/g, '\u00a0USDT');
const atRow = (t0, k = 'k') => { const D = dnR(k); if (!t0 && D && D.closed != null) {
    const n = +D.closed || 0;
    return { n, win: Math.round((+D.win_rate || 0) * n / 100), pnl: +D.total || 0 };
} const v = (D?.trades || []).filter(t => +t.ts >= (+t0 || 0)).map(t => +t.pnl || 0); return { n: v.length, win: v.filter(x => x > 0).length, pnl: v.reduce((a, x) => a + x, 0) }; };
const tlk = (v) => tl(v, Math.abs(v) < 10 && Math.abs(v - Math.round(v)) > .004 ? 2 : 0);
const sgn = v => (v > 0 ? '+' : v < 0 ? '−' : '') + nf(Math.abs(v));
const spc = (v, d = 2) => (v > 0 ? '+' : v < 0 ? '−' : '') + '%' + nf(Math.abs(v), d);
const cls = v => v > 0 ? 'up' : v < 0 ? 'dn' : '';
function px(v) { const a = Math.abs(v); return nf(v, a >= 1000 ? 0 : a >= 10 ? 2 : a >= 1 ? 3 : a >= 0.01 || !(a > 0) ? 5 : Math.min(14, 3 - Math.floor(Math.log10(a)))); }
function fv(v, dec) { return dec > 0 ? String(Math.round(+v * 100) / 100).replace('.', ',') : Number(v).toLocaleString('tr-TR'); }
function dt(ts, withYear) {
    const d = new Date(ts);
    const p = n => String(n).padStart(2, '0');
    return p(d.getDate()) + '.' + p(d.getMonth() + 1) + (withYear ? '.' + d.getFullYear() : '') + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
}
function ago(ts) { const m = Math.round((Date.now() - ts) / 60000); if (m < 1)
    return 'az önce'; if (m < 60)
    return m + ' dk önce'; const h = Math.floor(m / 60); return h < 24 ? h + ' sa önce' : Math.floor(h / 24) + ' gün önce'; }
const ic = (id, c = 'i') => `<svg class="${c}"><use href="#${id}"/></svg>`;
const sym = inst => inst.split('-')[0];
const escH = (t) => String(t ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
let LANG = (localStore('masal_lang') === 'en' ? 'en' : 'tr');
let EN = {};
const I18N_TOK = /[+−-]?%?\d[\d.,:]*%?|\b[A-Z][A-Z0-9]{1,11}\b/g;
const I18N_MISS = new Set();
const I18N_CAPS = { KAPAT: 'CLOSE', KISA: 'SHORT', UZUN: 'LONG' };
function enNum(v) {
    if (I18N_CAPS[v])
        return I18N_CAPS[v];
    if (/\d,$/.test(v))
        return enNum(v.slice(0, -1)) + ',';
    if (/^\d+\.$/.test(v))
        return v.slice(0, -1);
    if (/\d\.$/.test(v))
        return enNum(v.slice(0, -1)) + '.';
    if (/\.(\d{1,2}|\d{4,})(?!\d)/.test(v))
        return v;
    if (!/\d/.test(v) || v.includes(':') || !/^[+−-]?%?[\d.,]+%?$/.test(v))
        return v;
    const pct = v.includes('%');
    let x = v.replace(/%/g, '');
    x = x.replace(/\./g, '\u0001').replace(/,/g, '.').replace(/\u0001/g, ',');
    return pct ? x + '%' : x;
}
function trKey(core) {
    const vals = [];
    let n = 0;
    const key = core.replace(I18N_TOK, m => { vals.push(m); return '{' + (n++) + '}'; });
    return [key, vals];
}
function tx(s, ctx = '') {
    if (LANG === 'tr' || !s)
        return s;
    const core = s.replace(/\s+/g, ' ').trim();
    if (!core)
        return s;
    if (ctx && EN[core + ctx] != null)
        return s.replace(s.trim(), EN[core + ctx]);
    if (EN[core] != null)
        return s.replace(s.trim(), /\S\n\S/.test(s) && !EN[core].includes('\n') ? EN[core].replace(/ (?=\S+$)/, '\n') : EN[core]);
    const [key, vals] = trKey(core);
    const e = !/[^\s{}0-9·/:()-]/.test(key) ? null : (vals.some(v => /^\d+\.$/.test(v)) ? EN[key + '#ord'] : null) ?? EN[key];
    if (/^(AL|SAT) [A-Z0-9%]/.test(core) && vals[0])
        vals[0] = vals[0] === 'AL' ? 'BUY' : 'SELL';
    if (e == null) {
        if (!/[a-zçğıöşü]/.test(key)) {
            let n = 0;
            return s.replace(/^(\s*),(?=\d)/, '$1.').replace(I18N_TOK, m => enNum(n++ === 0 && (m === 'AL' || m === 'SAT') && vals[0] !== m ? vals[0] : m));
        }
        if (/\S\n\S/.test(s)) {
            const L = s.split('\n'), O = L.map(x => tx(x));
            if (O.every((x, i) => x !== L[i] || !/[a-zçğıöşü]{2}/.test(x)))
                return O.join('\n');
        }
        I18N_MISS.add(key);
        return s;
    }
    const lead = s.match(/^\s*/)[0], tail = s.match(/\s*$/)[0];
    const out = e.replace(/\{(\d+)\}/g, (_, i) => enNum(vals[+i] ?? '')).replace(/(?<![\d.,%])1 (day|coin|item|trade|close|token|stock|step|signal|position|row|sell|buy|trial|setting|run|desk)s\b/g, '1 $1');
    return lead + (/\S\n\S/.test(s) && !out.includes('\n') ? out.replace(/ (?=\S+$)/, '\n') : out) + tail;
}
const I18N_DONE = new WeakMap();
function txNode(root) {
    if (LANG === 'tr')
        return;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let n = root;
    while (n) {
        if (n.nodeType === 3) {
            const p = n.parentElement?.tagName;
            const t = n;
            if (p !== 'SCRIPT' && p !== 'STYLE' && I18N_DONE.get(t) !== t.data) {
                const v = tx(t.data, p === 'B' && t.parentElement.parentElement?.parentElement?.id === 'deck' ? '#deck' : '');
                if (v !== t.data)
                    t.data = v;
                I18N_DONE.set(t, t.data);
            }
        }
        else if (n.nodeType === 1) {
            const el = n;
            for (const a of ['aria-label', 'placeholder', 'title']) {
                const v = el.getAttribute(a);
                if (v) {
                    const nv = tx(v);
                    if (nv !== v)
                        el.setAttribute(a, nv);
                }
            }
        }
        n = w.nextNode();
    }
}
async function initLang() {
    document.documentElement.lang = LANG;
    if (LANG === 'tr')
        return;
    try {
        EN = await tfetch('en.json?v=' + APP_VERSION, { cache: 'no-cache' }).then(r => r.json());
    }
    catch (e) {
        EN = {};
    }
    txNode(document.body);
    new MutationObserver(ms => { for (const m of ms) {
        if (m.type === 'characterData')
            txNode(m.target);
        else
            m.addedNodes.forEach(a => txNode(a));
    } })
        .observe(document.body, { subtree: true, childList: true, characterData: true });
}
window.__miss = I18N_MISS;
function setLang(l) { localStore('masal_lang', l); location.reload(); }
const b64d = s => Uint8Array.from(atob(s), c => c.charCodeAt(0)), b64e = u => btoa(String.fromCharCode(...new Uint8Array(u)));
async function deriveKey(pw, salt, iter) {
    const km = await crypto.subtle.importKey('raw', new TextEncoder().encode(pw), 'PBKDF2', false, ['deriveKey']);
    return crypto.subtle.deriveKey({ name: 'PBKDF2', salt, iterations: iter, hash: 'SHA-256' }, km, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
}
const KEYS = new Map();
async function unseal(box, pw) {
    const id = pw + '|' + box.salt + '|' + (box.iter || 150000);
    if (!KEYS.has(id)) {
        if (KEYS.size > 20)
            KEYS.clear();
        KEYS.set(id, deriveKey(pw, b64d(box.salt), box.iter || 150000));
    }
    let k;
    try {
        k = await KEYS.get(id);
    }
    catch (e) {
        KEYS.delete(id);
        throw e;
    }
    let raw = new Uint8Array(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b64d(box.iv) }, k, b64d(box.ct)));
    if (box.z)
        raw = await inflate(raw);
    return JSON.parse(new TextDecoder().decode(raw));
}
async function inflate(u) {
    const DS = window.DecompressionStream;
    if (DS) {
        try {
            return new Uint8Array(await new Response(new Blob([u]).stream().pipeThrough(new DS('deflate'))).arrayBuffer());
        }
        catch (e) { }
    }
    return inflateRaw(u.subarray(2));
}
function inflateRaw(src) {
    let pos = 0, bit = 0, out = new Uint8Array(src.length * 6 + 64), n = 0;
    const need = (k) => { if (n + k > out.length) {
        const o = new Uint8Array(Math.max(out.length * 2, n + k));
        o.set(out);
        out = o;
    } };
    const bits = (k) => { let v = 0; for (let i = 0; i < k; i++) {
        if (pos >= src.length)
            throw new Error('inflate');
        v |= ((src[pos] >> bit) & 1) << i;
        if (++bit === 8) {
            bit = 0;
            pos++;
        }
    } return v; };
    const build = (lens) => {
        const count = new Uint16Array(16), offs = new Uint16Array(16), sym = new Uint16Array(lens.length);
        for (let i = 0; i < lens.length; i++)
            count[lens[i]]++;
        count[0] = 0;
        for (let i = 1; i < 16; i++)
            offs[i] = offs[i - 1] + count[i - 1];
        for (let i = 0; i < lens.length; i++)
            if (lens[i])
                sym[offs[lens[i]]++] = i;
        return { count, sym };
    };
    const decode = (h) => {
        let code = 0, first = 0, index = 0;
        for (let len = 1; len < 16; len++) {
            code |= bits(1);
            const c = h.count[len];
            if (code - c < first)
                return h.sym[index + (code - first)];
            index += c;
            first += c;
            first <<= 1;
            code <<= 1;
        }
        throw new Error('inflate');
    };
    const LB = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258], LE = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
    const DB = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577], DE = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13];
    const ORD = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];
    let last = 0;
    do {
        last = bits(1);
        const type = bits(2);
        if (type === 0) {
            if (bit) {
                bit = 0;
                pos++;
            }
            const len = src[pos] | src[pos + 1] << 8;
            pos += 4;
            need(len);
            out.set(src.subarray(pos, pos + len), n);
            n += len;
            pos += len;
        }
        else if (type === 3)
            throw new Error('inflate');
        else {
            let lh, dh;
            if (type === 1) {
                const l = new Uint8Array(288);
                l.fill(8, 0, 144);
                l.fill(9, 144, 256);
                l.fill(7, 256, 280);
                l.fill(8, 280, 288);
                lh = build(l);
                dh = build(new Uint8Array(30).fill(5));
            }
            else {
                const hlit = bits(5) + 257, hdist = bits(5) + 1, hclen = bits(4) + 4, cl = new Uint8Array(19);
                for (let i = 0; i < hclen; i++)
                    cl[ORD[i]] = bits(3);
                const ch = build(cl), l = new Uint8Array(hlit + hdist);
                let i = 0;
                while (i < hlit + hdist) {
                    const sy = decode(ch);
                    if (sy < 16)
                        l[i++] = sy;
                    else {
                        let v = 0, r = 0;
                        if (sy === 16) {
                            v = l[i - 1];
                            r = 3 + bits(2);
                        }
                        else if (sy === 17)
                            r = 3 + bits(3);
                        else
                            r = 11 + bits(7);
                        while (r--)
                            l[i++] = v;
                    }
                }
                lh = build(l.subarray(0, hlit));
                dh = build(l.subarray(hlit));
            }
            for (;;) {
                const sy = decode(lh);
                if (sy < 256) {
                    need(1);
                    out[n++] = sy;
                }
                else if (sy === 256)
                    break;
                else {
                    const len = LB[sy - 257] + bits(LE[sy - 257]), ds = decode(dh), dist = DB[ds] + bits(DE[ds]);
                    if (dist > n)
                        throw new Error('inflate');
                    need(len);
                    for (let i = 0; i < len; i++, n++)
                        out[n] = out[n - dist];
                }
            }
        }
    } while (!last);
    return out.subarray(0, n);
}
async function seal(obj, pw, iter = 600000) {
    const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
    const k = await deriveKey(pw, salt, iter);
    const ct = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, k, new TextEncoder().encode(JSON.stringify(obj)));
    return { enc: 1, iter, salt: b64e(salt), iv: b64e(iv), ct: b64e(ct) };
}
let pw = localStore('masal_pw') || '';
let pwOld = localStore('masal_pw_eski') || '';
async function openLive(s) {
    if (!s.live_z)
        return;
    const pub = s.live_public || { armed: false, paused: false };
    s.strategies.live = { locked: true, name: 'Gerçek hesap', live: true, armed: pub.armed, paused: pub.paused, pnl_pct: 0 };
    if (!pw)
        return;
    try {
        const o = await unsealLive(s, pw);
        applyBox(s, o);
    }
    catch (e) {
        if (pw && !pwOld) {
            pwOld = pw;
            localStore('masal_pw_eski', pw);
        }
        pw = '';
        localStorage.removeItem('masal_pw');
        nKnown = true;
        nTopic = '';
        nBadge();
        toast('Şifre uyuşmadı, gerçek hesap kilitli kaldı');
    }
    if (pw)
        setTimeout(() => { sealUpgrade().then(lossFix); }, 8000);
}
async function unsealLive(s, p) {
    return unseal(s.live_z, p);
}
function applyBox(s, o) {
    s.strategies.live = o.strategy;
    s.okx = o.okx;
    s.xfer = o.xfer;
    s.levr = o.levr;
    s.gspotr = o.gspotr;
    s.memer = o.memer;
    s.denr = o.denr;
    s.deskTime = o.deskTime;
    s.denh = o.denh;
    s.kiyas = o.kiyas;
    if (o.pnl)
        s.pnl = o.pnl;
    if (o.port)
        s.port = o.port;
    if (o.alkac)
        s.alkac = o.alkac;
    if (o.meme)
        s.meme = o.meme;
    if (o.gspot)
        s.gspot = o.gspot;
    s.etkin = o.etkin;
    if (o.settings)
        s.settings = o.settings;
}
let netW = 0, netWT = 0;
function netBusy(p) { netW++; return p.finally(() => { netW--; netWT = Date.now(); }); }
async function tfetch(url, opt = {}, ms = 8000, retry = 1) {
    const w = !!opt.method && opt.method !== 'GET';
    if (w) {
        netW++;
        netWT = Date.now();
    }
    const c = new AbortController(), t = setTimeout(() => c.abort(), ms);
    try {
        return await fetch(url, { ...opt, signal: c.signal });
    }
    catch (e) {
        if (retry > 0 && (!opt.method || opt.method === 'GET')) {
            await new Promise(r => setTimeout(r, 700));
            return tfetch(url, opt, ms, retry - 1);
        }
        throw e;
    }
    finally {
        clearTimeout(t);
        if (w) {
            netW--;
            netWT = Date.now();
        }
    }
}
const CACHE_KEY = 'masal_cache_';
async function getData(f) {
    const t = Date.now();
    const tries = [];
    if (token && !ayarAyri())
        tries.push([`https://api.github.com/repos/${REPO.o}/${REPO.r}/contents/docs/data/${f}?ref=data&t=${t}`, { headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github.raw+json' }, cache: 'no-store' }]);
    tries.push([`https://raw.githubusercontent.com/${REPO.o}/${REPO.r}/data/docs/data/${f}?t=${t}`, { cache: 'no-store' }]);
    for (const [u, o] of tries) {
        try {
            const r = await tfetch(u, o);
            if (r.ok) {
                const t = await r.text(), j = JSON.parse(t);
                try {
                    localStorage.setItem(CACHE_KEY + f, t);
                }
                catch (e) { }
                return j;
            }
        }
        catch (e) { }
    }
    try {
        const c = localStorage.getItem(CACHE_KEY + f);
        if (c) {
            offlineData = true;
            return JSON.parse(c);
        }
    }
    catch (e) { }
    throw new Error('veri alınamadı');
}
let offlineData = false, retryTimer = null;
let lastLoad = 0, dataSha = '', dataTag = '';
let watching = false, watchHold = 0;
async function watchData() {
    if (document.hidden || !S || watching)
        return;
    watching = true;
    try {
        if (token && !ayarAyri() && Date.now() >= watchHold) {
            try {
                const h = { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github.sha' };
                if (dataTag)
                    h['If-None-Match'] = dataTag;
                const r = await tfetch(`https://api.github.com/repos/${REPO.o}/${REPO.r}/commits/data`, { headers: h, cache: 'no-store' });
                if (r.status === 304) {
                    syncMark(true);
                    return;
                }
                if (r.ok) {
                    dataTag = r.headers.get('ETag') || '';
                    const sha = (await r.text()).trim();
                    syncMark(true);
                    if (dataSha && sha !== dataSha)
                        load(true);
                    dataSha = sha;
                    return;
                }
                watchHold = Date.now() + (r.status === 403 || r.status === 429 ? Math.max(60000, (+r.headers.get('Retry-After') || 0) * 1000) : 30000);
            }
            catch (e) {
                watchHold = Date.now() + 30000;
            }
        }
        if (Date.now() - lastLoad > 15000)
            load(true);
    }
    finally {
        watching = false;
    }
}
const fastWatch = () => { };
(function tick() { watchData(); try {
    lvSync();
}
catch (e) { } setTimeout(tick, 1000); })();
document.addEventListener('visibilitychange', () => { if (!document.hidden && S)
    load(true); });
let loadP = null;
function load(quiet) { return loadP || (loadP = load_(quiet).finally(() => { loadP = null; })); }
async function load_(quiet) {
    lastLoad = Date.now();
    offlineData = false;
    clearTimeout(retryTimer);
    const btn = document.getElementById('reload');
    if (!quiet && S)
        btn.classList.add('spin');
    const err = document.getElementById('err');
    err.style.display = 'none';
    try {
        if (!S) {
            try {
                const c = localStorage.getItem(CACHE_KEY + 'summary.json');
                if (c) {
                    const s0 = JSON.parse(c);
                    await openLive(s0);
                    S = s0;
                    if (S.strategies.live)
                        sel = 'live';
                    if (!S.strategies[sel])
                        sel = Object.keys(S.strategies)[0];
                    render();
                    hideSplash();
                }
            }
            catch (e) {
                S = null;
            }
            if (!S)
                hideSplash();
        }
        const s = await getData('summary.json');
        const same = !!S && +s?.updated > 0 && +s.updated === +S.updated;
        await openLive(s);
        S = s;
        if (same && !offlineData) {
            syncMark(true);
            return;
        }
        if (draft && !document.getElementById('setv').hidden) {
            updateChecks();
        }
        syncMark(!offlineData);
        {
            const st = S.settings, recent = Date.now() - +(localStore('masal_pref_ts') || 0) < 180000;
            if (st && !recent) {
                if (st.theme && st.theme !== themeMode())
                    setTheme(st.theme);
                if (st.lang && st.lang !== LANG) {
                    localStore('masal_pref_ts', String(Date.now()));
                    setLang(st.lang);
                    return;
                }
            }
        }
        nMerge();
        if (offlineData) {
            err.innerHTML = `Bağlantı kurulamadı; <b>${dt(S.updated)}</b> tarihli son veri gösteriliyor. Kendiliğinden yeniden deneniyor…`;
            err.style.display = 'block';
            retryTimer = setTimeout(() => load(true), 15000);
        }
        if (S.strategies.live)
            sel = 'live';
        if (!S.strategies[sel])
            sel = Object.keys(S.strategies)[0];
        render();
        pollMarket();
        startNotes();
        try {
            tradeWatch();
        }
        catch (e) { }
        if (token && pw && !window._setChk) {
            window._setChk = 1;
            setTimeout(() => { if (!orig)
                loadSettings(); }, 4000);
        }
    }
    catch (e) {
        syncMark(false);
        console.error(e);
        err.textContent = 'Veriler alınamadı (bağlantı ya da VPN). Kendiliğinden yeniden deneniyor…';
        err.style.display = 'block';
        mvFail(err.textContent);
        retryTimer = setTimeout(() => load(true), 10000);
    }
    finally {
        btn.classList.remove('spin');
        hideSplash();
        cloudUI();
    }
}
const stopAll = () => { const v = orig?.stop_all; return typeof v === 'boolean' ? v : S?.port?.stop === true; };
async function setStopAll(v) {
    if (!token) {
        toast('Önce GitHub bağlantısını kur');
        return;
    }
    const ok = await cloudPatch(o => { o.stop_all = v; }, v ? 'Hepsini durdur' : 'Hepsini devam ettir');
    toast(ok ? (v ? 'Bütün masalar durduruldu; bot birkaç saniyede uygular' : 'Bütün masalar yeniden başlatıldı') : 'Durdurma isteği gönderilemedi, tekrar dene', ok ? '' : patchWhy());
    if (ok && S)
        render();
}
function openModes() {
    const q = document.getElementById('qsh');
    q.dataset.n = '';
    qHead('i-coins', 'Kapat');
    document.getElementById('qTitle').textContent = 'Masaların durumu';
    document.getElementById('qText').innerHTML = `<div class="mdl">${MS_ALL.map(k => { const [n, i, v, , pl] = MS[k], [t, c] = msState(k); return `<button type="button" class="mdr m-${c}" data-mv="${v}"><span class="mdi">${ic(i)}</span><span class="mdt"><b>${n}</b><small>${pl}</small></span><em class="kst s-${c}"><i></i>${t}</em></button>`; }).join('')}</div>
    <button type="button" class="stpall${stopAll() ? ' go' : ''}" id="mdStop">${ic(stopAll() ? 'i-power' : 'i-pause')}<span><b>${stopAll() ? 'Hepsini devam ettir' : 'Hepsini durdur'}</b><small>${stopAll() ? 'Masalar kendi kurallarıyla yeniden işlem açar' : 'Hiçbir masa yeni işlem açmaz · eldekiler kâr al ve zarar durdurla korunur'}</small></span></button>
    <button type="button" class="more" id="mdSet">${ic('i-gear')}Ayarlarda değiştir</button>`;
    q.querySelectorAll('[data-mv]').forEach(b => b.onclick = () => { q.hidden = true; showView(b.dataset.mv); });
    {
        const b = document.getElementById('mdStop');
        b.onclick = async () => { b.disabled = true; await setStopAll(!stopAll()); if (!q.hidden && document.getElementById('mdStop') === b)
            openModes(); };
    }
    document.getElementById('mdSet').onclick = () => { q.hidden = true; document.getElementById('openSet').click(); };
    q.hidden = false;
}
let OWNER = false;
function isGuest() {
    try {
        return !OWNER && !pw && !token;
    }
    catch (e) {
        return !OWNER && !localStore('masal_pw') && !localStore('masal_token');
    }
}
function guestOn() {
    const g = isGuest(), d = document.documentElement;
    if ((d.dataset.guest === '1') !== g) {
        if (g)
            d.dataset.guest = '1';
        else
            delete d.dataset.guest;
        document.getElementById('guestv').hidden = !g;
    }
    return g;
}
function renderGuest() {
    const A = S, st = A.settings || {}, lp = A.live_public || {}, py = A.piyasa || {}, hb = A.haber || {};
    const alive = !!S.updated && Date.now() - S.updated <= 180000;
    const spotOn_ = !!lp.armed && !lp.paused && !st.paused, gsOn = st.gspot?.on !== false, mmOn = st.meme?.on !== false;
    const desks = [
        ['spot', 'i-coins', 'Spot', !spotOn_ ? 'off' : 'on', !spotOn_ ? (lp.paused || st.paused ? 'Bot beklemede: yeni alım yok' : 'Masa kapalı')
                : 'Kırılım sinyallerini izler'],
        ['gspot', 'i-globe', 'Global', !gsOn ? 'off' : 'on', !gsOn ? 'Masa kapalı' : 'Kırılım sinyallerini izler'],
        ['fut', 'i-flag', 'Atılım', 'private', '<span>Kripto vadelisi · ayrı bütçe</span><span> · OKX Global</span>'],
        ['viop', 'i-trend', 'Hisse', 'private', '<span>Hisse vadelisi · ayrı bütçe</span><span> · OKX Global</span>'],
        ['meme', 'i-bolt', 'Simya', !mmOn ? 'off' : (lp.simya === 'bağlı') ? 'on' : 'wait', !mmOn ? 'Masa kapalı' : (lp.simya === 'bağlı' ? '<span>Solana</span><span> · cüzdan bağlı</span>' : 'Cüzdan bağlı değil')],
    ];
    const lbl = { on: 'AÇIK', wait: 'BEKLİYOR', off: 'KAPALI', private: 'GİZLİ' }, dk = { on: 'açık', wait: 'bekler', off: 'kapalı', private: 'gizli' };
    const set = (id, t) => { t = dkTxt(t); const e = document.getElementById(id); if (e && e._t !== t) {
        e.textContent = t;
        e._t = t;
    } };
    set('dkHome', alive ? 'canlı' : 'sessiz');
    set('dkKasa', 'gizli');
    for (const [k, , , s2] of desks)
        set({ spot: 'dkSpot', gspot: 'dkG', fut: 'dkFut', viop: 'dkViop', meme: 'dkMeme' }[k], dk[s2]);
    {
        const h = document.querySelector('#deck [data-v=home]');
        if (h) {
            h.classList.remove('dneg', 'dpos');
            document.querySelectorAll('#deck button').forEach(b => b.classList.toggle('on', b === h));
        }
    }
    const bans = Array.isArray(hb.bans) ? hb.bans : [];
    const cnt = (v) => typeof v === 'number' && isFinite(v) ? nf(v, 0) : '—';
    const ms = A.meme?.stats || {};
    const px = typeof py.px === 'number' ? py.px : 0, ma = typeof py.ma === 'number' ? py.ma : 0, dv = px && ma ? (px / ma - 1) * 100 : NaN;
    const live = [];
    if (px)
        live.push(`<div class="gvr"><span class="gvn">${ic('i-coins')}<b>BTC</b></span><em class="gvb ${isFinite(dv) ? (dv >= 0 ? 'on' : 'dn') : 'off'}">${isFinite(dv) ? (dv >= 0 ? '+' : '−') + '%' + nf(Math.abs(dv), 1) : '—'}</em>
      <small><span>${nf(px, 0)}</span>${ma ? `<span> · 5 günlük ortalama ${nf(ma, 0)}</span>` : ''}${typeof py.at === 'number' && py.at > 0 ? `<span> · ${ago(py.at)}</span>` : ''}</small></div>`);
    if (ms.scanned)
        live.push(`<div class="gvr"><span class="gvn">${ic('i-bolt')}<b>Simya taraması</b></span>
      <small><span>${cnt(ms.scanned)} token tarandı</span><span> · ${cnt(ms.entered)} alım</span><span> · ${cnt(ms.blocked)} engel</span></small></div>`);
    const html = `<div class="card gvi"><span class="gvic">${ic('i-eye')}</span><div><b>Salt okunur görünüm</b>
      <p>Bakiye, işlemler ve vadeli masaların durumu için giriş yap. Bu ekrandan işlem yapılamaz.</p></div></div>
    <h2>${ic('i-pnl')}Bot</h2>
    <div class="card gvl"><div class="gvr"><span class="gvn">${ic('i-power')}<b>Durum</b></span><em class="gvb ${alive ? 'on' : 'off'}">${alive ? 'ÇALIŞIYOR' : 'SESSİZ'}</em>
        <small><span>${S.updated ? 'Son tur ' + (alive ? Math.max(0, Math.round((Date.now() - S.updated) / 1000)) + ' sn önce' : ago(S.updated)) : 'Bot henüz çalışmadı'}</span>${A.bot_ver ? `<span> · sürüm ${escH(A.bot_ver)}</span>` : ''}</small></div>
      <div class="gvr"><span class="gvn">${ic('i-info')}<b>Haber denetimi</b></span><em class="gvb ${bans.length ? 'wait' : 'on'}">${bans.length ? bans.length + ' YASAK' : 'SAKİN'}</em>
        <small>${bans.length ? `<span>${bans.slice(0, 8).map(b => escH(b?.sym)).join(', ')}</span><span>: 24 saat yeni alım yok</span>` : 'Kötü haberli coin yok'}</small></div></div>
    ${live.length ? `<h2>${ic('i-chart')}Canlı</h2><div class="card gvl">${live.join('')}</div>` : ''}
    <h2>${ic('i-layers')}Masalar</h2>
    <div class="card gvl">${desks.map(([k, i, n, s2, note]) => `<div class="gvr" data-gd="${k}"><span class="gvn">${ic(i)}<b>${n}</b></span><em class="gvb ${s2}">${lbl[s2]}</em><small>${note}</small></div>`).join('')}</div>
    <div class="card gvo"><div><b>Hesabın sahibi misin?</b><small>Şifreni ve bağlantını girince bütün ekranlar açılır.</small></div><button class="btn" id="gLogin">${ic('i-lock')}Giriş yap</button></div>`;
    if (setH(document.getElementById('guestBody'), html)) {
        document.getElementById('gLogin').onclick = () => { OWNER = true; guestOn(); showView('home'); };
    }
}
const spotOn = () => VIEW === 'spot' && !document.getElementById('mainv').hidden;
function render() {
    mvReady();
    if (guestOn()) {
        updLine();
        renderGuest();
        return;
    }
    updLine();
    renderMasa();
    renderDeck();
    try {
        kmTick();
    }
    catch (e) { }
    try {
        dnTick();
    }
    catch (e) { }
    try {
        ofTick();
    }
    catch (e) { }
    fitGuard();
    const L = S.strategies.live;
    {
        const m = document.getElementById('mode'), halt = L && L.halted;
        {
            const mc = 'mode' + (halt || stopAll() ? ' halt' : ' real');
            if (m.className !== mc)
                m.className = mc;
            try {
                localStorage.setItem('masal_mode', halt || stopAll() ? 'halt' : 'real');
            }
            catch (e) { }
        }
        setH(m, halt ? `<span class="mi">${ic('i-stop')}</span><span><b>Durdu</b><small>Acil fren</small></span>`
            : stopAll() ? `<span class="mi">${ic('i-pause')}</span><span><b>Durduruldu</b><small>Bütün masalar</small></span>`
                : L && L.paused ? `<span class="mi">${ic('i-pause')}</span><span><b>Beklemede</b><small>Yeni alım yok</small></span>`
                    : (() => {
                        const n = MS_ALL.filter(k => msState(k)[1] === 'ok').length;
                        return `<span class="mi">${ic('i-power')}</span><span><b>Canlı</b><small>${n}/${MS_ALL.length} masa</small></span>`;
                    })());
        m.onclick = openModes;
    }
    if (S.strategies.live && sel !== 'live')
        sel = 'live';
    if (VIEW === 'kasa') {
        if (S.strategies.live?.locked) {
            const k = document.getElementById('xfer');
            k.hidden = false;
            setH(k, lockCard());
        }
        else
            renderXfer();
    }
}
let masaOn = false;
function showMasa(on) {
    masaOn = on;
    overlayView(on);
    mainShow(on);
    document.getElementById('masav').hidden = !on;
    document.querySelector('header').hidden = on;
    scrollTo(0, 0);
    if (on)
        renderMasa();
    else
        pollMarket();
}
function dur(ms) { const m = Math.max(0, ms) / 60000; return m < 1 ? `${Math.round(m * 60)} sn` : m < 60 ? `${Math.round(m)} dk` : m < 1440 ? `${Math.floor(m / 60)} sa${m % 60 >= 1 ? ' ' + Math.floor(m % 60) + ' dk' : ''}` : `${Math.floor(m / 1440)} gün`; }
function masaClock(ts) { const d = new Date(ts), p = (n) => String(n).padStart(2, '0'); return `${p(d.getHours())}:${p(d.getMinutes())}`; }
const rsn = (s) => { const t = String(s || '').replace(/^Al-kaç:?\s*/, ''); return { 'kâr': 'kâr al', 'zarar': 'zarar kes', 'süre': 'süre doldu', 'kırılım': 'zirve kırılımı' }[t] || t; };
const allWhy = () => stopAll() ? 'Hepsini durdur açık: yeni alım yok' : S?.port?.hold === true ? (S?.port?.alkac ? rsn(S.port.why || 'Açık işlem sınırı doldu: yeni alım yok') : 'Portföy freni: yeni alım yok') : '';
function usDst(t) { const y = new Date(t).getUTCFullYear(), sun = (mo, nth, h) => { const f = Date.UTC(y, mo, 1, h); return f + ((7 - new Date(f).getUTCDay()) % 7 + 7 * (nth - 1)) * 864e5; }; return t >= sun(2, 2, 7) && t < sun(10, 1, 6); }
const US_HOL = new Set(['2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25',
    '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18', '2027-07-05', '2027-09-06', '2027-11-25', '2027-12-24',
    '2028-01-17', '2028-02-21', '2028-04-14', '2028-05-29', '2028-06-19', '2028-07-04', '2028-09-04', '2028-11-23', '2028-12-25']);
const usTrade = (ny) => { const d = new Date(ny); return d.getUTCDay() > 0 && d.getUTCDay() < 6 && !US_HOL.has(d.toISOString().slice(0, 10)); };
function hsShut(t = Date.now()) {
    const ny = t - (usDst(t) ? 4 : 5) * 3600e3, n = new Date(ny), m = n.getUTCHours() * 60 + n.getUTCMinutes();
    if (!usTrade(ny))
        return true;
    return m >= 960 && !usTrade(ny + 864e5) || m < 570 && !usTrade(ny - 864e5);
}
const hsHoliday = (t = Date.now()) => {
    const ny = t - (usDst(t) ? 4 : 5) * 3600e3, d = new Date(ny), m = d.getUTCHours() * 60 + d.getUTCMinutes(), k = (x) => new Date(x).toISOString().slice(0, 10);
    return US_HOL.has(k(ny)) || m >= 960 && US_HOL.has(k(ny + 864e5)) || m < 570 && US_HOL.has(k(ny - 864e5));
};
function hsNobet() {
    const shut = hsShut();
    return ['ss', 'i-clock', 'Seans', shut ? 'kapı kapalı' : 'sakin', shut ? (hsHoliday() ? 'ABD borsası resmî tatilde kapalı: hisselerde yeni işlem açılmaz, açık pozisyonlar korunur' : usDst(Date.now()) ? 'ABD borsası hafta sonu kapalı (Cuma 23:00 – Pazartesi 16:30): hisselerde yeni işlem açılmaz, açık pozisyonlar korunur' : 'ABD borsası hafta sonu kapalı (Cumartesi 00:00 – Pazartesi 17:30): hisselerde yeni işlem açılmaz, açık pozisyonlar korunur') : 'ABD borsası açık; hisselerde sinyal gelince işlem açılır'];
}
function journalRows(x, spot) {
    const GR = S?.gspotr, FR = S?.levr, fee = +(S?.fee || 0.001);
    const cat = (side, r) => /elle/i.test(r) ? 'elle' : side === 'AL' ? 'kademe' : /acil|fren|günlük|toplam zarar/i.test(r) ? 'fren'
        : /zarar|stop|başa baş/i.test(r) && !/izleyen/i.test(r) ? 'stop' : 'kâr';
    const gk = { piyasa: 'rejim', rejim: 'rejim', btc: 'rejim', bicak: 'bıçak', hacim: 'hacim', haber: 'haber', esitleme: 'eşitleme', ucret: 'ücret', strateji: 'strateji' };
    const out = [];
    const r = +(S?.xfer?.usdtry || USDTTRY || 0) || 1, q = (_) => r;
    for (const t of (spot || x?.recent || []))
        out.push([t.ts, 'TR', t.inst, t.side, cat(t.side, t.reason || ''), (+t.fee || (+t.amount || 0) * fee) / q(t.inst), (+t.amount || 0) / q(t.inst)]);
    for (const t of (GR?.trades || []))
        out.push([t.ts, 'GL', t.inst, t.side, cat(t.side, t.reason || ''), +t.fee || (+t.usd || 0) * 0.001, +t.usd || 0]);
    for (const t of (FR?.trades || []))
        out.push([t.ts, isStk(t.sym) ? 'HS' : 'FT', t.sym + '-USDT-SWAP', 'KAPAT', cat('SAT', t.reason || ''), +t.fee || 0, +t.pnl || 0]);
    const why = (t) => t.part ? 'kademe' : /elle/i.test(t.reason || '') ? 'elle' : /fren|toplam zarar|masa zarar/i.test(t.reason || '') ? 'fren' : /stop|zarar|başa baş/i.test(t.reason || '') && !/izleyen/i.test(t.reason || '') ? 'stop' : (+t.pnl || 0) >= 0 ? 'kâr' : 'zarar';
    for (const k of ['k', 'h']) {
        const D = dnR(k), d = k === 'h' ? 'HS' : 'AT';
        for (const t of (D?.trades || []))
            out.push([+t.ts, d, t.sym + '-USDT-SWAP', t.part ? 'SAT' : 'KAPAT', why(t), +t.fee || 0, +t.pnl || 0]);
        for (const [ts, , m] of (D?.log || []).filter((l) => l[1] === 'buy')) {
            const c = String(m).replace(/^(AÇ|EKLE) /, '').split(/[ ·]/)[0];
            if (c)
                out.push([+ts, d, c + '-USDT-SWAP', 'AL', /^EKLE/.test(m) ? 'ekleme' : 'giriş', 0, 0]);
        }
    }
    const MR = typeof mmR === 'function' && !(typeof mmLocked === 'function' && mmLocked()) ? mmR() : null;
    for (const t of (MR?.trades || []))
        out.push([+t.ts, 'SM', (t.sym || '?') + '-USDT', t.side, t.side === 'AL' ? 'giriş' : why(t), +t.fee || 0, +t.usd || 0]);
    for (const b of (x?.blk || []))
        out.push([b.ts, 'TR', b.inst, 'ENGEL', gk[b.gate] || b.gate, 0, 0]);
    for (const b of (GR?.blk || []))
        out.push([b.ts, 'GL', b.inst, 'ENGEL', gk[b.gate] || b.gate, 0, 0]);
    return out.sort((a, b) => b[0] - a[0]);
}
function journalH(x) {
    const all = journalRows(x).slice(0, 60), r = nCut('jrn', all);
    let day = '';
    const dh = (ts) => {
        const k = new Date(ts).toDateString();
        if (k === day)
            return '';
        day = k;
        return `<div class="jd">${k === new Date().toDateString() ? 'Bugün' : new Date(ts).toLocaleDateString(LANG === 'en' ? 'en-GB' : 'tr-TR', { day: 'numeric', month: 'long' })}<span>ücret · USDT</span></div>`;
    };
    return `<h2 class="mh">${ic('i-list')}Emir günlüğü<span class="hsum"><button class="mset" type="button" id="jExp">${ic('i-out')}Dışa aktar</button></span></h2>
    <div class="card jrn">${nBar('jrn', all.length)}${r.length ? r.map(([ts, d, inst, side, why, fee]) => `${dh(ts)}<div class="jr"><time>${masaClock(ts)}</time><i class="dk ${d.toLowerCase()}">${d}</i><b>${escH(sym(inst))}</b><em class="js ${side === 'AL' ? 'al' : side === 'ENGEL' ? 'en' : 'sat'}">${side}</em><span class="jw w-${why.replace(/[^a-zçğıöşü]/g, '')}">${escH(why)}</span><small>${fee ? nf(fee, fee < 1 ? 3 : 2) : '—'}</small></div>`).join('')
        + '<p class="hint" style="margin:6px 0 2px">TR Spot · GL Global · AT Atılım · HS Hisse · SM Simya. Ücret borsanın kestiği tutardır; yazılmayan satırda çizgi görünür.</p>'
        : `<div class="empty">${ic('i-list')}<div>Henüz kayıt yok</div></div>`}</div>`;
}
document.addEventListener('click', async (e) => {
    if (!e.target.closest?.('#jExp'))
        return;
    const x = S?.strategies?.live;
    let spot;
    try {
        const d = await getData('trades.json');
        spot = d.strategies?.live || (d.live_enc && pw ? await unseal(d.live_enc, pw) : undefined);
    }
    catch (er) {
        spot = undefined;
    }
    const rows = journalRows(x, spot);
    const iso = (t) => { const d = new Date(t), p = (n) => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`; };
    const csv = 'saat;masa;cift;islem;sebep;ucret_usdt;tutar_usdt\n' + rows.map(([ts, d, inst, side, why, fee, amt]) => [iso(ts), d, inst, side, why, nf(fee, 4), nf(amt, 2)].join(';')).join('\n');
    if (!saveFile(`masal-emir-gunlugu-${iso(Date.now()).slice(0, 10)}.csv`, '\ufeff' + csv, 'text/csv')) {
        toast('Dosya kaydedilemedi');
        return;
    }
    toast(`${rows.length} satır dışa aktarıldı`);
});
const usdTL = (v) => { const r = +(S?.xfer?.usdtry || USDTTRY || 0); return r && isFinite(v) ? tl(v * r, 0) : ''; };
const pxTL = (v) => { const r = +(S?.xfer?.usdtry || USDTTRY || 0); return r && isFinite(v) && v > 0 ? px(v * r) + ' TL' : ''; };
const pTL = (v) => { const t = usdTL(Math.abs(+v || 0)); return t ? ` · ${(+v || 0) < 0 ? '−' : '+'}${t}` : ''; };
function deskHero(lbl, val, sub, pnl, base, left, ml, chips, tag = '', tlm = false) {
    if (base > 0 && -pnl > base)
        base = 0;
    const usd = (v) => tlm ? tlk(v) : U(v, 2), uO = (v) => { const r = +(S?.xfer?.usdtry || USDTTRY || 0); return !tlm ? usdTL(v) : r ? U(v / r, 2) : ''; }, pc = base > 0 ? pnl / base * 100 : 0, r = ml > 0 ? Math.max(0, Math.min(100, left / ml * 100)) : 0;
    const tv = uO(val), z = Math.abs(pnl) < 0.005, tp = z ? '' : uO(Math.abs(pnl)), ok = z ? '' : pnl > 0 ? '▲ ' : '▼ ';
    return `<div class="dhero"><div><small>${lbl}</small><strong>${usd(val)}</strong>${tv ? `<em class="dtl">≈ ${tv}</em>` : ''}<span>${sub}</span></div>
    <div class="adf ${z ? '' : cls(pnl)}">${tag ? `<small>${tag}</small>` : ''}${base > 0 ? `${ok}%${nf(Math.abs(pc), 1)}<small>${z ? '' : pnl < 0 ? '−' : '+'}${usd(Math.abs(pnl))}</small>` : `${ok}${usd(Math.abs(pnl))}`}${tp ? `<small>${pnl < 0 ? '−' : '+'}${tp}</small>` : ''}${base > 0 || Math.abs(pnl) < 0.005 ? '' : '<small>geçmiş sonuç</small>'}</div></div>
    ${ml > 0 ? `<div class="drisk"><div><span>${ic('i-shield')}Kalan risk</span><b>${left > ml + 0.005 ? `${usd(left)}<small class="drk">sınır ${nf(ml, 2)} + kâr ${nf(left - ml, 2)}</small>` : `${usd(left)} / ${tlm ? tlk(ml) : U(ml, Math.abs(ml - Math.round(ml)) > 0.005 ? 2 : 0)}`}</b></div><div class="rb"><i class="${r > 60 ? 'ok' : r > 25 ? 'mid' : 'low'}" style="width:${r.toFixed(1)}%"></i></div></div>` : ''}
    <div class="dchips">${chips.map(([k, v]) => `<span>${k}<b>${v}</b></span>`).join('')}</div>`;
}
function gsBreak(G) {
    const tot = +G?.pnl || 0, rs = +G?.realized || 0, op = (G?.positions || []).reduce((a, p) => a + (+p.pnl || 0), 0), ot = tot - rs - op;
    const outs = (G?.outs || []).slice(-3).reverse();
    if (Math.abs(ot) < 0.5 && !outs.length)
        return '';
    const z = (v) => Math.abs(v) >= 0.05;
    const rows = [['g', 'i-sell', 'Satışlar', 'her satışta değişir', rs], ['b', 'i-coins', 'Açık coinler', 'fiyatla anlık değişir', op]];
    if (G?.rpnl != null) {
        const adj = +G.rp_adj || 0, cut = +G.rp_cut || 0, old = (+G.rpnl) - rs - adj - cut;
        if (z(adj))
            rows.push(['a', 'i-refresh', 'Eşleştirme farkı', 'borsada bulunamayıp kayıttan çıkan coin', adj]);
        if (z(cut))
            rows.push(['n', 'i-trash', 'Silinen / listeden düşen satışlar', 'geçmiş silinince ya da 300 işlemi aşınca eklenir · sonra sabit', cut]);
        if (z(old))
            rows.push(['n', 'i-clock', 'Listede olmayan eski satışlar', 'sabit · geçmiş silinmeden önceki', old]);
    }
    else if (z(ot))
        rows.push(['n', 'i-clock', 'Önceki kayıt', 'sabit', ot]);
    const r = rows.map(([c, i, a, h, v]) => `<div class="gsb-r"><i class="gsb-i ${c}">${ic(i)}</i><span><b>${a}</b><small>${h}</small></span><em class="${cls(v)}">${sgnU(v)}</em></div>`).join('');
    const o = outs.map((x) => `<div class="gsb-o"><span>${dt(x.ts)}</span><b>${U(+x.usd, 2)}</b><small>${escH(String(x.why || ''))}</small></div>`).join('');
    return `<div class="gsb"><div class="gsb-h">${ic('i-list')}<b>Sonucun dökümü</b></div>${r}
    <div class="gsb-r gsb-t"><span><b>Toplam sonuç</b></span><em class="${cls(tot)}">${sgnU(tot)}</em></div>
    ${o ? `<div class="gsb-h gsb-h2">${ic('i-out')}<b>Masadan çıkan para</b><small>kâr/zarar sayılmaz</small></div>${o}` : ''}</div>`;
}
function eqCard(ser, base, sub = '', tlm = false) {
    const fm = (v) => tlm ? tlk(v) : U(v, 2);
    const s = (ser || []).filter((p) => p && isFinite(+p[1])).map((p) => [+p[0], +p[1]]).sort((a, b) => a[0] - b[0]);
    if (s.length < 3)
        return '';
    const W = 340, H = 120, pt = 8, pb = 16, pr = 46, b0 = +base || s[0][1];
    const xs = s.map((p) => p[0]), ys = s.map((p) => p[1]).concat([b0]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs);
    let y0 = Math.min(...ys), y1 = Math.max(...ys);
    const pad = (y1 - y0) * .12 || 1;
    y0 -= pad;
    y1 += pad;
    const X = (t) => (t - x0) / (x1 - x0 || 1) * (W - pr), Y = (v) => pt + (1 - (v - y0) / (y1 - y0)) * (H - pt - pb);
    const last = s[s.length - 1][1], col = 'var(--acc)', ln = s.map((p, i) => (i ? 'L' : 'M') + X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join(' ');
    const g = `<line x1="0" x2="${W - pr}" y1="${Y(b0).toFixed(1)}" y2="${Y(b0).toFixed(1)}" stroke="var(--zero)" stroke-dasharray="4 4"/>
    <path d="${ln} L${X(x1).toFixed(1)} ${H - pb} L0 ${H - pb}Z" fill="${col}" opacity=".08"/><path d="${ln}" fill="none" stroke="${col}" stroke-width="1.8" stroke-linejoin="round"/>
    <circle cx="${X(x1).toFixed(1)}" cy="${Y(last).toFixed(1)}" r="3" fill="${col}"/>
    <text x="${W - pr + 4}" y="${(Y(b0) + 3).toFixed(1)}" class="gt">${nf(b0, 2)}</text>
    <text x="0" y="${H - 3}" class="gt">${dt(x0).split(' ')[0]}</text><text x="${W - pr}" y="${H - 3}" text-anchor="end" class="gt">${dt(x1).split(' ')[0]}</text>`;
    return `<h2 class="mh">${ic('i-chart')}Bakiye seyri${sub}<span class="hsum">şu an ${fm(last)}</span></h2><div class="card"><svg class="cdc eqc" viewBox="0 0 ${W} ${H}">${g}</svg><p class="hint" style="margin-top:4px">Kesikli çizgi başlangıç (${fm(b0)}). Para giriş çıkışı da çizgiyi oynatır; kâr/zarar üstteki kutuda.</p></div>`;
}
const DALL = new Set();
const dMore = (id, n) => n > 5 ? `<button class="more" type="button" data-dall="${id}">${DALL.has(id) ? 'Daha az göster' : `Tümünü göster (${n})`}</button>` : '';
document.addEventListener('click', e => { const b = e.target.closest?.('[data-dall]'); if (!b)
    return; const k = b.dataset.dall; if (DALL.has(k))
    DALL.delete(k);
else
    DALL.add(k); renderDeck(); });
const nOf = (id) => { const v = localStore('masal_n_' + id); return v == null || v === '' ? 5 : +v || 0; };
const nfOf = (id) => localStore('masal_nf_' + id) || '';
function nBar(id, total, flt = false) {
    if (total <= 5 && !flt || !total)
        return '';
    const n = nOf(id), f = nfOf(id);
    return `<div class="nbar"><span class="nseg">${[[5, '5'], [10, '10'], [20, '20'], [0, 'Tümü']].map(([v, t]) => `<button type="button" data-nn="${id}" data-v="${v}" class="${n === v ? 'on' : ''}">${t}</button>`).join('')}</span>${flt ? `<span class="nseg nf">${[['', 'Hepsi'], ['k', 'Kâr'], ['z', 'Zarar']].map(([v, t]) => `<button type="button" data-nfl="${id}" data-v="${v}" class="${v ? 'n' + v + ' ' : ''}${f === v ? 'on' : ''}">${t}</button>`).join('')}</span>` : ''}</div>`;
}
function nCut(id, a, pnl) {
    const f = pnl ? nfOf(id) : '', l = f ? a.filter(t => { const p = pnl(t); return p != null && (f === 'k' ? p > 0 : p < 0); }) : a, n = nOf(id);
    return n ? l.slice(0, n) : l;
}
const nNone = (id) => `<div class="empty nno">${nfOf(id) === 'k' ? 'Kârlı işlem yok' : 'Zararlı işlem yok'}</div>`;
document.addEventListener('click', e => {
    const b = e.target.closest?.('[data-nn],[data-nfl]');
    if (!b)
        return;
    if (b.dataset.nn != null)
        localStore('masal_n_' + b.dataset.nn, b.dataset.v);
    else
        localStore('masal_nf_' + b.dataset.nfl, b.dataset.v);
    render();
    renderDeck();
    renderXfer();
    if (masaOn)
        renderMasa();
    if (typeof kmDraw === 'function' && !document.getElementById('kuralv')?.hidden)
        kmDraw();
});
const dCut = (id, a) => (DALL.has(id) ? a : a.slice(0, 5)).join('') + dMore(id, a.length);
function deskCoins(id, coins, open, kind, favs = []) {
    const tm = kind === 'tl', fm = (v) => tm ? tlk(v) : U(v, 2), sg = (v) => tm ? (Math.abs(v) < .005 ? '' : v < 0 ? '−' : '+') + tlk(Math.abs(v)) : sgnU(v), pT = (v) => tm ? '' : pTL(v);
    const fv = new Set((favs || []).map((f) => banKey(f.sym)));
    const m = {};
    for (const c of coins || [])
        m[c.inst] = { ...c };
    for (const k in open)
        if (!m[k])
            m[k] = { inst: k, buys: 1, sells: 0, realized: 0 };
    const list = Object.values(m).map((c) => ({ ...c, op: open[c.inst], tot: (+c.realized || 0) + (open[c.inst] || 0) })).sort((a, b) => b.tot - a.tot);
    if (!list.length)
        return '';
    const T = list.reduce((a, c) => a + c.tot, 0), ban = new Set(banAll(orig || S?.settings));
    const rows = list.map((c) => {
        const parts = [];
        if (kind === 'lev')
            parts.push(c.sells ? `${c.sells} işlem · ${c.w || 0} kârlı` : 'ilk işlem');
        else {
            parts.push(c.sells ? `${c.sells} satış` : `${c.buys || 0} alım`);
            if (c.bought)
                parts.push((tm ? tl(c.bought, 0) : U(c.bought, 0)) + ' alındı');
        }
        const det = c.op != null ? (c.sells ? `açıkta ${sg(c.op)}` : (kind !== 'lev' ? 'elde' : 'açık')) : 'kapandı', star = fv.has(banKey(c.inst));
        return `<div class="row">${cico(c.inst)}<div class="mid"><b>${escH(sym(c.inst))}${star ? `<i class="fst" title="Favori: en çok kâr getirenlerden">${ic('i-star')}</i>` : ''}${ban.has(banKey(c.inst)) ? '<em class="lk wn in">KARA LİSTE</em>' : ''}</b><span>${parts.join(' · ')}</span></div>
      <div class="end"><span class="pill lg ${cls(c.tot) || 'z'}"><i>${c.tot >= 0 ? '▲' : '▼'}</i>${fm(Math.abs(c.tot))}</span><span class="est">${det}${pT(c.tot)}</span></div></div>`;
    });
    return `<h2 class="mh">${ic('i-pnl')}Coin bazında kâr/zarar<span class="hsum ${cls(T)}">${sg(T)}</span></h2><div class="card list">${dCut(id, rows)}</div>`;
}
function deskTrades(id, trades, kind, empty = '', bars = false) {
    const tm = kind === 'tl', fm = (v) => tm ? tlk(v) : U(v, 2), pT = (v) => tm ? '' : pTL(v);
    if (!(trades || []).length)
        return empty ? `<h2 class="mh">${ic('i-list')}Son işlemler<span class="hsum">0 işlem</span></h2><div class="card"><div class="empty">${ic('i-eye')}<div>${empty}</div></div></div>` : '';
    const pnlT = (t) => t.side === 'AL' ? null : +t.pnl || 0, bmx = Math.max(1e-9, ...trades.slice(0, 40).map((t) => Math.abs(+t.pnl || 0))), rows = nCut(id, trades.slice(0, 40), pnlT).map((t) => {
        const inst = t.inst || `${t.sym}-USDT`, pnl = +t.pnl || 0, buy = t.side === 'AL';
        const what = kind === 'lev' ? (t.part ? `${t.side} kademe` : `${t.side} kapandı`) : buy ? 'alındı' : 'satıldı', why = escH(rsn(t.reason));
        const end = buy ? `<b>${fm(+t.usd || 0)}</b>${tm ? '' : `<small class="etl">${usdTL(+t.usd || 0)}</small>`}`
            : `<span class="pill ${cls(pnl) || 'z'}"><i>${pnl >= 0 ? '▲' : '▼'}</i>${fm(Math.abs(pnl))}</span><span class="est ${cls(pnl)}">${t.pct != null ? spc(+t.pct, 1) + pT(pnl) : pT(pnl).replace(/^ · /, '')}</span>`;
        return `<div class="row">${cico(inst, kind === 'lev' ? undefined : (buy ? 'AL' : 'SAT'), !buy && pnl < 0)}<div class="mid"><b>${escH(sym(inst))} ${what}</b><span>${ago(t.ts)}${why ? ' · ' + why : ''}</span>${bars ? `<i class="dnb ${cls(pnl)}"><u style="width:${Math.max(3, Math.abs(pnl) / bmx * 100).toFixed(0)}%"></u></i>` : ''}</div><div class="end">${end}</div></div>`;
    });
    return `<h2 class="mh">${ic('i-list')}Son işlemler<span class="hsum">${(n => n ? `${trades.length - n} işlem · ${n} kademe` : `${trades.length} işlem`)(trades.filter((t) => t.part).length)}</span></h2><div class="card list">${nBar(id, trades.length, true)}${rows.join('') || nNone(id)}</div>`;
}
const GCAT = { g: null, sw: null };
async function gcat(x) {
    if (GCAT[x])
        return GCAT[x];
    const k = 'masal_gcat_' + x;
    try {
        const c = JSON.parse(localStorage.getItem(k) || 'null');
        if (c && Date.now() - c.t < 86400000) {
            GCAT[x] = new Set(c.l);
            return GCAT[x];
        }
    }
    catch (e) { }
    try {
        const j = await tfetch(`https://www.okx.com/api/v5/public/instruments?instType=${x === 'g' ? 'SPOT' : 'SWAP'}`, { cache: 'no-store' }, 12000).then(r => r.json());
        const l = (j?.data || []).filter((i) => (i.instCategory ?? '1') === '1').map((i) => i.instId.split('-')[0]);
        if (l.length) {
            GCAT[x] = new Set(l);
            try {
                localStorage.setItem(k, JSON.stringify({ t: Date.now(), l }));
            }
            catch (e) { }
        }
    }
    catch (e) { }
    return GCAT[x];
}
function flowCard(F, mid, last) {
    if (!F || typeof F !== 'object')
        return '';
    const sig = +F.sig || 0, ok = +F.ok || 0, got = F.got == null ? null : +F.got || 0, g = Math.min(got || 0, ok);
    const st = (c, n, v) => `<div class="fl-${c}"><b>${v}</b><span>${n}</span></div>`;
    const why = (t, l, c = '') => Array.isArray(l) && l.length ? `<div class="flr${c}"><span>${t}</span>${l.slice(0, 4).map((x) => `<em>${escH(String(x[0]).slice(0, 40))} <b>${nf(+x[1] || 0, 0)}</b></em>`).join('')}</div>` : '';
    const w = why('Elenme sebebi', F.red) + why('Geçti ama masa almadı', F.no, ' no');
    return `<h2 class="mh">${ic('i-chart')}Akış<span class="hsum">${Date.now() - (+F.t0 || 0) < 864e5 ? `sayım ${new Date(+F.t0).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' })} sonrası` : 'son 24 saat'}</span></h2><div class="card mflw">
    <div class="fls">${st('a', 'sinyal', nf(sig, 0))}${ic('i-chev')}${st('b', mid, nf(ok, 0))}${ic('i-chev')}${st('c', last, got == null ? '—' : nf(got, 0))}</div>
    <div class="flb"><i class="fl-c" style="flex:${g}"></i><i class="fl-b" style="flex:${ok - g}"></i><i class="fl-x" style="flex:${sig ? sig - ok : 1}"></i></div>
    ${w || `<p class="mnote">${sig ? 'Hiçbiri elenmedi' : 'Henüz sinyal yok'}</p>`}</div>`;
}
let JOBS = (() => { try {
    return JSON.parse(localStore('masal_jobs') || '[]').filter(j => j && j.desk && Array.isArray(j.steps) && Date.now() - j.ts < 270000);
}
catch (e) {
    return [];
} })();
const jobSave = () => localStore('masal_jobs', JSON.stringify(JOBS));
const jobOf = (d) => JOBS.find(j => j.desk === d && !j.end);
function jobAdd(j) { JOBS = [...JOBS.filter(x => !(x.desk === j.desk && (j.desk === 'meme' || x.sym === j.sym))), j].slice(-4); jobSave(); }
function jobEnd(J, st, err) { if (!J)
    return; J.st = st; J.end = Date.now(); if (err)
    J.err = err.slice(0, 90); jobSave(); }
const jobLogs = (d) => (d === 'deneme' || d === 'denemeh' ? (dnR(d === 'deneme' ? 'k' : 'h')?.log || []) : S?.gspotr?.log || []).filter((l) => Array.isArray(l));
function jobStart(desk, sym, n, run) {
    jobAdd({ desk, sym, n, ts: Date.now(), st: 1, seen: jobLogs(desk).reduce((m, l) => Math.max(m, +l[0] || 0), 0), steps: [['İstek', ''], ['Kontrol ve emir', run]] });
    renderDeck();
}
function jobWatch() {
    for (const J of JOBS)
        if (!J.end && J.desk !== 'meme')
            jobStep(J);
}
function jobStep(J) {
    const s = J.sym.replace(/[^A-Za-z0-9]/g, ''), no = (e) => { jobEnd(J, 1, e); toast(`${J.n} · emir yapılmadı`, J.err); };
    if (Date.now() - J.ts > 240000)
        return no('sonuç gelmedi; bot notlarına bak');
    for (const l of jobLogs(J.desk).filter((l) => +l[0] > J.seen).sort((a, b) => +a[0] - +b[0])) {
        const t = String(l[2]), bad = (/^deneme/.test(J.desk) ? new RegExp(`^ENGEL ${s}(?: \\S+)? \\(elle\\): (.+)$`)
            : new RegExp(`^(?:${s}: elle alım yapılmadı ·|ENGEL ${s}:|HATA alım ${s}:) (.+)$`)).exec(t);
        if (bad)
            return no(bad[1]);
        if (new RegExp(/^deneme/.test(J.desk) ? `^(?:AÇ|EKLE) ${s} |^Kapatma emri ${s} ` : `^AL ${s} `).test(t)) {
            jobEnd(J, 1);
            return toast(`${J.n} · emir gerçekleşti`);
        }
    }
}
function jobCard(desk, stk) {
    const now = Date.now(), keep = JOBS.filter(J => !(J.end && now - J.end > 20000) && now - J.ts < 270000);
    if (keep.length !== JOBS.length) {
        JOBS = keep;
        jobSave();
    }
    return JOBS.filter(J => J.desk === desk && (stk == null || (typeof hsIsStock === 'function' && hsIsStock(J.sym)) === stk)).map(J => `<div class="card mjob${J.end ? J.err ? ' bad' : ' good' : ''}"><div class="mjt"><b>${escH(J.n)}</b><span>elle emir</span></div>${J.steps.map(([t, d], i) => {
        const s = J.err && i === J.st ? 'no' : i < J.st || (i === J.st && J.end) ? 'ok' : i === J.st ? 'run' : 'w';
        return `<div class="js ${s}"><i>${s === 'ok' ? ic('i-check') : s === 'no' ? '!' : ''}</i><b>${escH(t)}</b><span>${s === 'run' ? escH(d) : s === 'ok' ? 'tamam' : s === 'no' ? escH(J.err) : 'sırada'}</span></div>`;
    }).join('')}</div>`).join('');
}
const FRESH = {};
function freshFx(k, ids) {
    const now = Date.now(), old = FRESH[k], m = new Map(ids.map(i => [i, old ? old.get(i) ?? now : 0]));
    FRESH[k] = m;
    return id => { const a = now - (m.get(id) || 0); return a < 4000 ? ` style="--nd:-${a}ms"` : ''; };
}
const banKey = (x) => { x = String(x || '').trim(); return x.replace(/[İıi]/g, 'I').toUpperCase().split(/[-/]/)[0]; };
const LPD = { mainv: 'spot', gspotv: 'gspot' };
const swOn = (k) => /\.(hand_sync|dust_auto|maker)$/.test(k) ? P(draft, k) !== false : !!P(draft, k);
const LPN = { spot: 'Spot · OKX TR', gspot: 'Global spot' };
function lpRow(t) {
    const e = t;
    if (!e?.closest || e.closest('button,a,input,.swb,.more,.mset'))
        return null;
    const v = e.closest('#mainv,#gspotv,#futv');
    if (!v)
        return null;
    const r = e.closest('[data-gr],[data-lo],.row');
    if (!r || r.closest('.swr.open'))
        return null;
    const raw = r.dataset.gr && r.dataset.in || r.dataset.lo || r.querySelector('[data-coin]')?.dataset.coin || '';
    return raw ? [r, LPD[v.id], raw] : null;
}
const lpSet = (k, d) => k === 'ban' ? banAll(orig || S?.settings) : (((orig || S?.settings)?.[k] || {})[d] || []).map(banKey);
const BAN_DS = ['spot', 'gspot', 'lev'];
function banAll(o) { const b = o?.ban || {}; return [...new Set(BAN_DS.flatMap(d => (Array.isArray(b[d]) ? b[d] : []).map(banKey)))].filter(Boolean); }
function banSync(o) { if (!o)
    return; const l = banAll(o); o.ban = { ...(o.ban || {}) }; for (const d of BAN_DS)
    o.ban[d] = [...l]; }
function banSet(o, sy, on) { if (!o)
    return; const l = banAll(o).filter(x => x !== sy); if (on)
    l.push(sy); o.ban = { ...(o.ban || {}) }; for (const d of BAN_DS)
    o.ban[d] = [...l]; }
let LP_T = 0, LP_X = 0, LP_Y = 0, LP_FIRED = 0;
document.addEventListener('pointerdown', e => {
    const h = lpRow(e.target);
    clearTimeout(LP_T);
    if (!h)
        return;
    LP_X = e.clientX;
    LP_Y = e.clientY;
    LP_T = setTimeout(() => { LP_FIRED = Date.now(); try {
        navigator.vibrate?.(12);
    }
    catch (_) { } openCoinMenu(h[1], h[2]); }, 480);
}, { passive: true });
document.addEventListener('pointermove', e => { if (Math.abs(e.clientX - LP_X) + Math.abs(e.clientY - LP_Y) > 10)
    clearTimeout(LP_T); }, { passive: true });
for (const ev of ['pointerup', 'pointercancel', 'scroll'])
    document.addEventListener(ev, () => clearTimeout(LP_T), { passive: true, capture: true });
document.addEventListener('click', e => { if (LP_FIRED && Date.now() - LP_FIRED < 900) {
    LP_FIRED = 0;
    e.stopPropagation();
    e.preventDefault();
} }, true);
document.addEventListener('contextmenu', e => { if (lpRow(e.target))
    e.preventDefault(); });
function openCoinMenu(d, raw) {
    const sy = banKey(sym(raw)), inst = raw.includes('-') ? raw.replace(/-SWAP$/, '') : sy + '-USDT', q = document.getElementById('qsh');
    const fav = lpSet('fav', d).includes(sy), ban = lpSet('ban', d).includes(sy);
    q.dataset.n = '';
    qHead('i-coins', 'Kapat');
    document.getElementById('qTitle').textContent = LPN[d];
    const t = (k, c, i, b, sm, on = false) => `<button type="button" class="lpt ${c}${on ? ' on' : ''}" data-lp="${k}"><span>${ic(i)}</span><b>${b}</b><small>${sm}</small></button>`;
    document.getElementById('qText').innerHTML = `<div class="lph">${cico(inst)}<div class="lpn"><b>${escH(sy)}</b><small>${fav || ban ? '' : 'Basılı tutma menüsü'}</small></div>${fav ? `<em class="lk am">FAVORİ</em>` : ''}${ban ? `<em class="lk wn">KARA LİSTE</em>` : ''}</div>
    <div class="lpg">${t('fav', 'lam', 'i-star', fav ? 'Favoriden çıkar' : 'Favoriye al', fav ? 'yıldız kalkar' : 'listelerde yıldızla görünür', fav)}
      ${t('ban', 'lrd', 'i-ban', ban ? 'Listeden çıkar' : 'Kara listeye al', ban ? 'yeniden işlem açılabilir' : 'bot yeni işlem açmaz', ban)}
      ${t('chart', 'lbl', 'i-chart', 'Grafik', 'mumlar · canlı fiyat')}
      ${t('go', 'lgr', 'i-buy', 'Elle al', ban ? 'kara listede: kapalı' : 'piyasa fiyatından')}</div>
    <p class="hint">Kara liste bütün masalarda ortaktır: listedeki coinde bot hiçbir masada yeni işlem açmaz; elindekini kendi kuralıyla satar. Favori yalnız işarettir, botun kararını değiştirmez.</p>`;
    q.querySelectorAll('[data-lp]').forEach(b => b.onclick = async () => {
        const k = b.dataset.lp;
        if (k === 'chart') {
            q.hidden = true;
            openCoin(inst, d === 'spot' ? 'tr' : 'g');
            return;
        }
        if (k === 'go') {
            if (ban) {
                toast(`${sy} kara listede; önce listeden çıkar`);
                return;
            }
            q.hidden = true;
            openAl(d === 'spot' ? 'spot' : 'global', inst);
            return;
        }
        if (!token) {
            toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
            return;
        }
        const key = k, had = key === 'fav' ? fav : ban;
        b.classList.add('busy');
        const upd = (o) => { if (key === 'ban') {
            banSet(o, sy, !had);
            return;
        } const m = o[key] = o[key] || {}, l = (m[d] || []).filter((x) => banKey(x) !== sy); m[d] = had ? l : [...l, sy]; };
        const ok = await cloudPatch(upd, `${sy} ${key === 'fav' ? 'favori' : 'kara liste'} ${had ? 'çıkarıldı' : 'eklendi'} (${key === 'fav' ? d : 'tüm masalar'})`);
        if (ok) {
            for (const o of [orig, draft, S?.settings])
                if (o)
                    upd(o);
            q.hidden = true;
            lpMark();
            toast(key === 'fav' ? (had ? `${sy} favorilerden çıkarıldı` : `${sy} favorilere eklendi`) : (had ? `${sy} kara listeden çıkarıldı (tüm masalar)` : `${sy} kara listede: hiçbir masada yeni işlem açılmaz`));
        }
        else {
            b.classList.remove('busy');
            toast('Kaydedilemedi, tekrar dene', patchWhy());
        }
    });
    q.hidden = false;
}
function lpMark() {
    for (const [id, d] of Object.entries(LPD)) {
        const v = document.getElementById(id);
        if (!v || v.hidden)
            continue;
        const F = new Set(lpSet('fav', d)), B = new Set(lpSet('ban', d));
        v.querySelectorAll('[data-gr],[data-lo],.row').forEach(r => {
            const raw = r.dataset.gr && r.dataset.in || r.dataset.lo || r.querySelector('[data-coin]')?.dataset.coin || '';
            if (!raw)
                return;
            const k = banKey(sym(raw));
            r.classList.toggle('isfav', F.has(k));
            r.classList.toggle('isban', B.has(k));
        });
    }
}
{
    let lpQ = 0;
    const mo = new MutationObserver(() => { if (!lpQ)
        lpQ = requestAnimationFrame(() => { lpQ = 0; lpMark(); }); });
    for (const id of Object.keys(LPD)) {
        const v = document.getElementById(id);
        if (v)
            mo.observe(v, { childList: true, subtree: true });
    }
}
const gReal = (G) => (+G?.phys || 0) + (+G?.fund_res || 0) + (G?.positions || []).reduce((a, p) => a + (+p.val || 0), 0);
const zc = (v) => Math.abs(v) < 0.005 ? 0 : v;
const sgnU = (v) => (zc(v) ? v < 0 ? '−' : '+' : '') + U(Math.abs(v), 2);
const DESK_BUSY = {};
document.addEventListener('click', async (e) => {
    const b = e.target.closest?.('[data-desk]');
    if (!b)
        return;
    if (!token) {
        toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
        return;
    }
    const desk = b.dataset.desk, sym = b.dataset.sym, lbl = b.textContent;
    DESK_BUSY[desk + ':' + sym] = Date.now();
    swOpen = '';
    {
        const r = b.closest('.swr');
        if (r) {
            r.classList.remove('open', 'drag', 'sx');
            r.classList.add('busy');
        }
    }
    b.disabled = true;
    const req = { id: 'c' + Date.now().toString(36), ts: Date.now(), desk, act: /^deneme/.test(desk) ? 'close' : 'sell', sym };
    const ok = await cloudPatch(o => { o.desk_cmd = [...(o.desk_cmd || []).filter((r) => r.id !== req.id && Date.now() - (r.ts || 0) < 600000), req]; }, 'Masa komutu: ' + desk + ' ' + sym);
    toast(ok ? 'İstek gönderildi; bot birkaç saniyede piyasa fiyatından kapatır' : 'İstek gönderilemedi, tekrar dene', ok ? '' : patchWhy());
    const w = b.closest('.swr');
    if (w && swOpen === w.dataset.i)
        swOpen = '';
    document.querySelectorAll('.swr.open').forEach(x => { if (x.dataset.i !== swOpen)
        x.classList.remove('open'); });
    if (ok)
        renderDeck();
    if (!ok) {
        delete DESK_BUSY[desk + ':' + sym];
        b.disabled = false;
        b.textContent = lbl;
        renderDeck();
    }
});
document.addEventListener('click', e => { if (e.target.closest?.('.masaGo'))
    showMasa(true); });
document.getElementById('closeMasa').onclick = () => showMasa(false);
let syncOk = 0, syncBad = false;
function syncMark(ok) { if (ok) {
    syncOk = Date.now();
    syncBad = false;
}
else
    syncBad = true; cloudUI(); }
function cloudUI() {
    const b = document.getElementById('reload');
    if (!b)
        return;
    const wait = !syncOk && !syncBad;
    const off = syncBad || (!wait && Date.now() - syncOk > 90000);
    b.classList.toggle('cok', !off);
    b.classList.toggle('coff', off);
    b.querySelector('use').setAttribute('href', off ? '#i-cloud-off' : '#i-cloud');
    b.setAttribute('aria-label', off ? 'Bulut: bağlantı yok' : 'Bulut: eşitlendi');
}
setInterval(cloudUI, 5000);
function openCloud() {
    const q = document.getElementById('qsh');
    q.dataset.n = '';
    qHead('i-cloud', 'Kapat');
    const wait = !syncOk && !syncBad, off = syncBad || (!wait && Date.now() - syncOk > 90000), p = (n) => String(n).padStart(2, '0');
    const tm = (t) => { if (!t)
        return '—'; const d = new Date(t); return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`; };
    document.getElementById('qTitle').textContent = 'Bulut eşitleme';
    document.getElementById('qText').innerHTML = `<div class="cld ${off ? 'off' : 'ok'}">${ic(off ? 'i-cloud-off' : 'i-cloud')}<b>${off ? 'Bağlantı yok, son veri gösteriliyor' : 'Eşitlendi'}</b></div>
    <div class="kvl"><span>Son eşitleme</span><b>${tm(syncOk)}</b></div>
    <div class="kvl"><span>Botun son kaydı</span><b>${tm(S?.updated || 0)}</b></div>
    <div class="kvl"><span>Otomatik eşitleme</span><b class="up">Her zaman açık · ${token ? 2 : 15} sn</b></div>
    ${S?.perf?.turn ? `<div class="kvl"><span>Botun tur süresi</span><b>${nf(S.perf.turn, 1)} sn</b></div>` : ''}
    <p class="cldn">Bot her işlemde ve en geç 10 saniyede bir bütün kayıtları buluta (GitHub) yedekler. Uygulama buluta sürekli bakar, değişiklik olunca hemen yeniler; fiyatlar 2 saniyede bir borsadan canlı gelir. Ayarlar <b>Kaydet</b>'e basınca buluta yazılır.</p>
    <button class="btn" id="syncNow" style="width:100%;margin-bottom:10px">${ic('i-refresh')}Şimdi eşitle</button>`;
    q.hidden = false;
    document.getElementById('syncNow').onclick = async () => { q.hidden = true; await load(); toast(syncBad ? 'Eşitlenemedi, bağlantını kontrol et' : 'Eşitlendi'); };
}
const NOTES = [];
let nES = null, nTopic = '', nKnown = false, nHours = +(localStore('masal_nh') || 24), nCat = '';
const nRule = (m) => /^(?:(?:Kural yenileyici|Global yenileyici|Spot yenileyici|Kurallar|Rule refresher|Global refresher|Spot refresher|Rules) ·|Hisse yeni girişi (?:açıldı|kapandı)|Simya yeni alımı (?:açıldı|durdu)|Simya bekçisi |Stocks: new entries |Simya: new buys |Simya guard)/.test(String(m.title));
const nSeen = () => +(localStore('masal_nseen') || 0);
const nClr = () => Math.max(+(S?.settings?.notify?.cleared || 0), +(localStore('masal_nclr') || 0));
const nKey = (m) => m.title + '|' + m.message;
function nMerge() {
    const cloud = (S?.strategies?.live?.notifs || []);
    for (const c of cloud) {
        const time = Math.round(c.t / 1000);
        if (NOTES.some(x => nKey(x) === nKey(c) && Math.abs(x.time - time) < 120))
            continue;
        NOTES.push({ id: 'c' + c.t + c.title, time, title: c.title, message: c.message, tags: c.tags });
    }
    NOTES.sort((a, b) => b.time - a.time);
    if (NOTES.length > 200)
        NOTES.length = 200;
    nBadge();
}
const nClean = (t) => String(t || '').replace(/\bMEME\b|\bMemecoin\b|\bmemecoin\b/g, 'Simya').replace(/\(~([\d.,]+) \$\)/g, '(~$1 USDT)');
const nVisible = () => NOTES.filter(m => m.time > nClr() && m.time > Date.now() / 1000 - 86400).map(m => ({ ...m, title: nClean(m.title), message: nClean(m.message) }));
function nKind(t) {
    const g = t || [];
    if (g.includes('rotating_light') || g.includes('warning'))
        return ['i-info', 'r'];
    if (g.includes('shopping_cart'))
        return ['i-coins', 'b'];
    if (g.includes('moneybag') || g.includes('trophy') || g.includes('white_check_mark'))
        return ['i-check', 'g'];
    return ['i-bell', 'm'];
}
function nBadge() {
    const b = document.getElementById('bellBtn'), n = document.getElementById('bellN');
    if (!b)
        return;
    if (!nKnown) {
        let keep = false;
        try {
            keep = localStorage.getItem('masal_bell') === '1' && !!pw && !isGuest();
        }
        catch (e) { }
        if (keep)
            b.hidden = false;
        const k = keep ? nVisible().filter(m => m.time > nSeen()).length : 0;
        if (n) {
            n.hidden = !k;
            n.textContent = k > 9 ? '9+' : String(k);
        }
        return;
    }
    const on = !!nTopic && !!pw && !isGuest();
    b.hidden = !on;
    const k = on ? nVisible().filter(m => m.time > nSeen()).length : 0;
    if (n) {
        n.hidden = !k;
        n.textContent = k > 9 ? '9+' : String(k);
    }
    try {
        if (on)
            localStorage.setItem('masal_bell', '1');
        else
            localStorage.removeItem('masal_bell');
    }
    catch (e) { }
    if (on)
        document.documentElement.dataset.bell = '1';
    else
        delete document.documentElement.dataset.bell;
}
let nBusy = false;
async function startNotes() {
    if (!pw) {
        nKnown = true;
        nTopic = '';
        nBadge();
        return;
    }
    if (nES || nBusy)
        return;
    nBusy = true;
    try {
        const st = (S?.settings?.notify ? S.settings : await setOpen(await tfetch(await ayarRaw()).then(r => r.json())));
        const tp = st?.notify?.topic;
        if (!st?.notify?.enabled || !tp) {
            nKnown = true;
            nTopic = '';
            nBadge();
            return;
        }
        nTopic = typeof tp === 'object' ? await unseal(tp, pw) : String(tp);
        nKnown = true;
    }
    catch (e) {
        return;
    }
    finally {
        nBusy = false;
    }
    if (nES || !nTopic)
        return;
    const t0 = Date.now() / 1000;
    nES = new EventSource(`https://ntfy.sh/${encodeURIComponent(nTopic)}/sse?since=24h`);
    nES.onmessage = ev => {
        let m;
        try {
            m = JSON.parse(ev.data);
        }
        catch (e) {
            return;
        }
        if (m.event !== 'message' || NOTES.some(x => x.id === m.id || (nKey(x) === nKey({ title: m.title || 'Masal', message: m.message || '' }) && Math.abs(x.time - m.time) < 120)))
            return;
        NOTES.push({ id: m.id, time: m.time, title: m.title || 'Masal', message: m.message || '', tags: m.tags });
        NOTES.sort((a, b) => b.time - a.time);
        if (NOTES.length > 200)
            NOTES.length = 200;
        if (m.time >= t0 - 5) {
            toast(`${m.title || 'Masal'} · ${(m.message || '').split('\n')[0]}`);
            setTimeout(() => load(true), 1500);
        }
        nBadge();
        if (!document.getElementById('qsh').hidden && document.getElementById('qsh').dataset.n)
            openNotes();
    };
    nBadge();
}
function qHead(i, b) { document.querySelector('#qIco use').setAttribute('href', '#' + i); const k = document.getElementById('qOk'); k.textContent = b; k.hidden = false; }
function openNotes() {
    const q = document.getElementById('qsh');
    q.dataset.n = '1';
    qHead('i-bell', 'Kapat');
    document.getElementById('qTitle').textContent = 'Bildirimler';
    const from = Date.now() / 1000 - nHours * 3600, all = nVisible().filter(m => m.time > from), list = nCat ? all.filter(nRule) : all, p = n => String(n).padStart(2, '0');
    const bar = `<div class="nbar"><div class="seg" id="nRange">${[1, 6, 12, 24].map(h => `<button type="button" data-h="${h}" class="${h === nHours ? 'on' : ''}">${h} sa</button>`).join('')}</div>
    <button type="button" class="nclr" id="nClear"${all.length ? '' : ' disabled'}>${ic('i-trash')}Temizle</button></div>
    <div class="seg ncat" id="nCat">${[['', 'i-bell', 'Tümü', all.length], ['r', 'i-rules', 'Kurallar', all.filter(nRule).length]].map(([k, i, n, c]) => `<button type="button" data-c="${k}" class="${k === nCat ? 'on' : ''}">${ic(i)}${n}<em>${c}</em></button>`).join('')}</div>`;
    document.getElementById('qText').innerHTML = bar + (list.length ? `<div class="nlist">${list.map(m => {
        const [i, c] = nKind(m.tags), d = new Date(m.time * 1000);
        return `<div class="nrow${m.time > nSeen() ? ' new' : ''}"><span class="ni ${c}">${ic(i)}</span><div><b>${escH(m.title)}</b><p>${escH(m.message)}</p>${/^Bot (durdu|stopped)/.test(String(m.title)) && S?.updated && Date.now() - S.updated < 120000 ? `<p class="nok">${ic('i-check')}Bot şu an çalışıyor (son tur ${Math.max(1, Math.round((Date.now() - S.updated) / 1000))} sn önce). Bildirim servisi nabzı alamadığı için bu uyarı yanlış düşmüş olabilir.</p>` : ''}</div><time>${p(d.getHours())}:${p(d.getMinutes())}</time></div>`;
    }).join('')}</div>`
        : `<div class="empty">${ic('i-bell')}<div>${nCat ? `Son ${nHours} saatte kural bildirimi yok` : `Son ${nHours} saatte bildirim yok`}</div></div>`);
    q.hidden = false;
    document.querySelectorAll('#nRange button').forEach(b => b.onclick = () => { nHours = +b.dataset.h; localStore('masal_nh', String(nHours)); openNotes(); });
    document.querySelectorAll('#nCat button').forEach(b => b.onclick = () => { nCat = b.dataset.c; openNotes(); });
    document.getElementById('nClear').onclick = async () => {
        const top = Math.ceil(Date.now() / 1000);
        localStore('masal_nclr', String(top));
        NOTES.length = 0;
        openNotes();
        await cloudPatch(o => { o.notify = { ...(o.notify || {}), cleared: top }; }, 'Bildirim geçmişi temizlendi');
        toast('Bildirim geçmişi temizlendi');
    };
    const v = nVisible();
    if (v.length)
        localStore('masal_nseen', String(v[0].time));
    nBadge();
}
document.getElementById('bellBtn').onclick = openNotes;
document.getElementById('qOk').onclick = () => document.getElementById('qsh').hidden = true;
new MutationObserver(() => { const q = document.getElementById('qsh'); if (!q.hidden)
    q.firstElementChild.scrollTop = 0; }).observe(document.getElementById('qsh'), { attributes: true, attributeFilter: ['hidden'] });
document.getElementById('qsh').onclick = e => { if (e.target === e.currentTarget)
    e.currentTarget.hidden = true; };
function deskTimings() {
    const data = S?.strategies?.live && !S.strategies.live.locked ? S?.deskTime : null;
    for (const id of ['ft', 'mm']) {
        const panel = document.getElementById(id + 'Timing');
        if (!panel)
            continue;
        const hide = !data || VIEW !== (id === 'ft' ? 'fut' : 'meme');
        if (panel.hidden !== hide)
            panel.hidden = hide;
        const body = panel.querySelector('div');
        if (hide) {
            if (body.childElementCount)
                setH(body, '');
            continue;
        }
        if (!panel.hasAttribute('open') || body._sample === data && body.childElementCount)
            continue;
        body._sample = data;
        const rows = id === 'ft' ? [['ftWait', 'Kapanış → karar'], ['ftScan', 'Son mum taraması'], ['ftDecision', 'Karar ve işlemler'], ['ftOpen', 'Pozisyon açma']] : [['mmScan', 'Token taraması'], ['mmRisk', 'RugCheck aşaması'], ['mmAge', 'Fiyat yaşı'], ['mmExecute', 'Takas yürütme']];
        const fmt = (v) => v < 1000 ? v + ' ms' : (v / 1000).toFixed(2).replace('.', ',') + ' sn';
        let html = '<div class="latGrid latLabels"><span>Aşama</span><span>Son</span><span>Ort.</span><span>En uzun</span></div>';
        for (const [key, label] of rows) {
            const a = data[key];
            const valid = Array.isArray(a) && a.length === 5 && a.every(Number.isFinite);
            const sub = valid ? masaClock(a[4]) + ' · ' + a[3] + ' ölçüm' : 'Ölçüm bekleniyor';
            html += `<div class="latGrid"><span>${label}<small>${sub}</small></span><b>${valid ? fmt(a[0]) : '—'}</b><span>${valid ? fmt(a[1]) : '—'}</span><span>${valid ? fmt(a[2]) : '—'}</span></div>`;
        }
        const note = id === 'ft' ? 'Kapanıştan karar başlangıcına kadar bekleme ve tarama dahildir. Karar süresi açma çağrısını da içerebilir.' : 'Tarama RugCheck aşamasını içerir. Fiyat yaşı, verinin değerlendirmeye alındığı anda ölçülür. Takas süresine ön kontrol ve tekrarlar dahildir.';
        setH(body, html + '<p>' + note + ' Süreler toplanmaz. Son 30 örnek, başarısız çağrılar dahil. Bot yeniden başladığında sıfırlanır.</p>');
    }
}
function updLine() {
    deskTimings();
    const ftAge = document.getElementById('ftAge'), mmAge = document.getElementById('mmAge');
    if (ftAge && mmAge) {
        ftAge.hidden = VIEW !== 'fut';
        mmAge.hidden = VIEW !== 'meme';
        const row = VIEW === 'fut' ? ftAge : VIEW === 'meme' ? mmAge : null;
        if (row) {
            const age = S?.updated > 0 ? Math.floor((Date.now() - S.updated) / 1000) : NaN;
            const value = !(age >= 0) ? '—' : age >= 3600 ? Math.floor(age / 3600) + ' sa ' + Math.floor(age / 60) % 60 + ' dk' : Math.floor(age / 60) + ' dk ' + String(age % 60).padStart(2, '0') + ' sn';
            row.classList.toggle('late', age > 180);
            const out = row.querySelector('b');
            if (out && out.textContent !== value)
                out.textContent = value;
        }
    }
    const p = (n, l = 2) => String(n).padStart(l, '0'), d = new Date();
    try {
        localStorage.setItem('masal_live', String(d.getTime()));
    }
    catch (e) { }
    const live = `<b class="up">● Canlı ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}</b> · `;
    let bot = 'Bot henüz çalışmadı';
    if (S?.updated) {
        const sec = Math.max(0, Math.round((Date.now() - S.updated) / 1000));
        bot = sec <= 180 ? `Bot çalışıyor · son tur ${sec < 60 ? sec + ' sn' : Math.round(sec / 60) + ' dk'} önce`
            : `<b class="dn">Bot sessiz · ${ago(S.updated)}</b>`;
    }
    setH(document.getElementById('updated'), live + bot);
}
function sellPrice(inst, fallback) { return LP[inst]?.bid || LP[inst]?.last || fallback; }
const spotMove = (x) => (x?.positions || []).reduce((a, p) => a + (+p.qty || 0) * (sellPrice(p.inst, p.price) - (+p.price || 0)), 0) || 0;
const mmPl = (p) => (+p.val || +p.value || (p.np ? +p.cost : 0) || 0) - (+p.cost || 0);
function liveEquity(x) { return (+x.cash || 0) + (x.positions || []).reduce((a, p) => a + p.qty * sellPrice(p.inst, p.price), 0); }
const spotGap = (x) => Math.max(0, +x?.cash_gap || 0);
const spotBase = (x) => Math.max(0, (+x?.start_cash || 0) - spotGap(x));
const splitMode = () => { const m = S?.xfer?.split?.mode ?? (S?.settings?.xfer?.auto_split ?? 'split'); return m === 'simya' || m === 'off' ? m : 'split'; };
const splitOn = () => splitMode() === 'split';
const spotEmpty = (x) => !!x && !x.locked && !!x.armed && !(x.positions || []).length && (+x.cash || 0) < 1;
const spotNext = () => splitMode() === 'simya' ? 'Yeni yatırdığın para Simya\'ya gider.' : splitOn() ? 'Yeni yatırdığın para otomatik bölüştürmeyle Global spota gider.' : 'Para gelince kendiliğinden başlar.';
function deskLack(k) {
    const s = S || {}, no = (t) => ['para yok', 'PARA YOK', t], az = (t) => ['para yetersiz', 'PARA YETERSİZ', t];
    if (k === 'spot') {
        const x = s.strategies?.live;
        return spotEmpty(x) ? no('Masada para yok; hata ya da zarar değil') : spotLow(x) ? az("Spot 50 TL'nin altında yeni alım açmaz. Hata ya da zarar değildir.") : null;
    }
    if (k === 'global') {
        const G = s.gspotr;
        if (!G || s.settings?.gspot?.on === false || (G.positions || []).length)
            return null;
        const v = gReal(G);
        return v < .5 ? no('Masada para yok; hata ya da zarar değil') : v < 5 ? az('Global 5 USDT\'nin altında yeni alım açmaz. Hata ya da zarar değildir.') : null;
    }
    return dnSt(k === 'ahis' ? 'h' : 'k')[0] === 'PARA BEKLİYOR' ? no('Global Fon hesabında yeterli boş USDT yok') : null;
}
function deskShort(k) {
    const s = S || {}, x = s.strategies?.live;
    if (k === 'atilim' || k === 'ahis') {
        const d = dnSt(k === 'ahis' ? 'h' : 'k')[0];
        return d === 'ÇALIŞIYOR' ? (allWhy() ? 'alım durduruldu' : k === 'ahis' && hsShut() ? 'borsa kapalı' : '') : d === 'PARA BEKLİYOR' ? 'para bekliyor' : d.toLocaleLowerCase('tr');
    }
    if (k === 'spot' && x?.halted || k === 'global' && s.gspotr?.halt)
        return 'durdu';
    if (k === 'spot' && x?.paused)
        return 'kapalı';
    if (k === 'global' && kmSt().paused)
        return 'beklemede';
    if (allWhy())
        return 'alım durduruldu';
    if (k === 'spot' && x?.blocked_today && !spotEmpty(x))
        return 'bugün durdu';
    return deskLack(k)?.[0] || '';
}
const spotLow = (x) => !!x && !x.locked && !!x.armed && !(x.positions || []).length && (+x.cash || 0) < 50;
function gsBudget() { const f = S?.gspotr?.funded, g = ((orig || S?.settings)?.gspot || {}), b = (+g.budget || 0) + splitAdd('gs', g); return f != null && isFinite(+f) ? Math.min(b, Math.max(0, +f)) : b; }
function splitAdd(d, st) {
    const sp = S?.xfer?.split;
    if (!sp)
        return 0;
    st = st || (orig || S?.settings)?.[d === 'fut' ? 'lev' : 'gspot'] || {};
    return Math.max(0, Math.round(((+sp[d + '_total'] || 0) - Math.max(0, +st.add_fold || 0)) * 100) / 100);
}
function splitFold(st, d) { const t = +(S?.xfer?.split?.[d + '_total']) || 0; if (t > 0)
    st.add_fold = t; }
function gsStale() {
    const G = S?.gspotr;
    if (!G || G.start == null)
        return null;
    const st = Math.max(0, Math.round((+G.start || 0) * 100) / 100);
    return gsBudget() - st > 0.5 ? st : null;
}
function gFree() {
    const G = S?.gspotr, r = G?.recon;
    if (r?.free != null && Date.now() - (r.ts || 0) < 300000)
        return Math.max(0, +r.free);
    return Math.max(0, +(S?.xfer?.g_fund) || 0);
}
function syncBtnH(desk, st, id = '') {
    return `<button class="btn xsync${st ? ' ' + st : ''}" type="button"${desk ? ` data-dsync="${desk}"` : ''}${id ? ` id="${id}"` : ''}${st === 'sent' ? ' disabled' : ''} aria-label="Borsayla eşleştir">${st === 'sent' ? '<i class="spn"></i>Gönderildi' : st === 'ok' ? ic('i-check') + 'Eşleştirildi' : ic('i-refresh') + 'Eşleştir'}</button>`;
}
function syncDone(desk) { const o = S?.[desk]; return desk === 'gspotr' ? +(o?.recon?.ts || 0) : +(o?.sync || 0); }
function deskReal(desk) {
    const bt = DESK_BUSY['sync:' + desk] || 0, sy = bt && Date.now() - bt < 60000;
    let lbl = '', val = '', small = '', ok = true, warn = '', info = '';
    {
        const G = S?.gspotr;
        if (!G)
            return '';
        const r = G.recon || {}, it = r.items || [], bad = it.filter((x) => x.ex < x.bot * .98);
        lbl = 'OKX Global\'de gerçek';
        val = r.ts ? `${it.length - bad.length}/${it.length} coin borsada` : 'kontrol bekleniyor';
        small = r.usdt != null ? `işlem ${nf(+r.usdt, 2)} · fon ${nf(+r.fund, 2)} USDT · ${ago(r.ts)}` : '';
        ok = !bad.length && !r.err;
        if (bad.length)
            warn = `Borsada kayıttakinden az: ${bad.map((x) => escH(x.sym)).join(', ')}. Eşleştir'e basınca kayıt borsadakine iner.`;
        else if (r.err)
            warn = 'Kontrol yapılamadı: ' + escH(r.err);
        const fr = gFree();
        if (fr >= 1)
            info = `Fon hesabında masaya ayrılmamış ${U(fr, 2)} var; Eşleştir'e basınca bütçeye eklenir.`;
    }
    return `<div class="areal${ok ? '' : ' bad'}">${ic('i-bank')}<div><span>${lbl}</span><b>${val}</b>${small ? `<small>${small}</small>` : ''}</div>
    <em>${ok ? ic('i-check') + 'Eşleşik' : 'Tutmuyor'}</em>${syncBtnH(desk, sy ? (syncDone(desk) > bt ? 'ok' : 'sent') : '')}</div>${warn ? `<div class="xw dn">${warn}</div>` : ''}${info ? `<div class="xw">${info}</div>` : ''}`;
}
document.addEventListener('click', async (e) => {
    const b = e.target.closest?.('[data-dsync]');
    if (!b)
        return;
    if (!token) {
        toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
        return;
    }
    const desk = b.dataset.dsync;
    DESK_BUSY['sync:' + desk] = Date.now();
    b.disabled = true;
    fastWatch();
    const req = { id: 's' + Date.now().toString(36), ts: Date.now(), desk, act: 'sync', sym: '' };
    const free = desk === 'gspotr' ? Math.floor(gFree() * 100) / 100 : 0, cur = gsBudget(), stale = desk === 'gspotr' && free < 1 ? gsStale() : null, nb = stale != null ? stale : Math.round((cur + free) * 100) / 100;
    const ok = await cloudPatch(o => {
        o.desk_cmd = [...(o.desk_cmd || []).filter((x) => Date.now() - (x.ts || 0) < 600000), req];
        if (free >= 1 || stale != null) {
            o.gspot = { ...(o.gspot || {}), budget: nb };
            splitFold(o.gspot, 'gs');
        }
    }, 'Borsayla eşleştir: ' + desk + (free >= 1 || stale != null ? ` · bütçe ${nb}` : ''));
    toast(ok ? (free >= 1 ? `Eşleştirildi: boştaki ${U(free, 2)} masaya eklendi, bütçe ${U(nb, 2)}. Bot birkaç saniyede uygular` : stale != null ? `Eşleştirildi: bütçe ayarı masadaki paraya indirildi (${U(nb, 2)}). Kâr/zarar değişmez` : 'Eşleştirme isteği gönderildi; bot birkaç saniyede borsayla karşılaştırır') : 'İstek gönderilemedi, tekrar dene', ok ? '' : patchWhy());
    if (!ok) {
        delete DESK_BUSY['sync:' + desk];
        b.disabled = false;
    }
});
function realLine(x, now) {
    const o = S?.okx || {}, real = +(o.total_tl || x.real_total || 0);
    if (!real)
        return '';
    const gap = now - real, f = +(o.fund_tl || 0), bad = Math.abs(gap) > Math.max(50, real * .01);
    const more = bad && gap < 0;
    const warn = more ? `<div class="xw">Borsada bota verilmemiş ${tl(-gap, 0)} var; bot ona dokunmaz.</div>` : bad ? `<div class="xw dn">Uygulamadaki hesap borsadan ${tl(Math.abs(gap), 0)} fazla. Kasa/bütçe borsadakinden yüksek girilmiş olabilir; bot olmayan parayı kullanmaz.</div>` : '';
    return `<div class="areal${bad && !more ? ' bad' : ''}">${ic('i-bank')}<div><span>OKX TR'de gerçek</span><b>${tl(real, 0)}</b>${f >= 1 ? `<small>fon hesabında ${tl(f, 0)}</small>` : ''}</div>
    <em>${more ? 'Boşta para' : bad ? 'Tutmuyor' : ic('i-check') + 'Eşleşik'}</em>${syncBtnH('', SYNC_AT && Date.now() - SYNC_AT < 60000 ? (S.updated > SYNC_AT + 5000 ? 'ok' : 'sent') : '', 'syncBtn')}</div>${warn}`;
}
let SYNC_AT = 0, SYNCALL_AT = 0;
function syncAllH() {
    const st = SYNCALL_AT && Date.now() - SYNCALL_AT < 90000 ? (['gspotr', 'memer'].every(d => !S?.[d] || syncDone(d) > SYNCALL_AT) && S.updated > SYNCALL_AT + 5000 ? 'ok' : 'sent') : '';
    return `<button type="button" id="syncAll" class="sall${st ? ' ' + st : ''}"${st === 'sent' ? ' disabled' : ''}>${st === 'sent' ? '<i class="spn"></i>Gönderildi' : st === 'ok' ? ic('i-check') + 'Eşleştirildi' : ic('i-refresh') + 'Tümünü eşleştir'}</button>`;
}
async function syncAll() {
    if (!token) {
        toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
        return;
    }
    const x = S?.strategies?.live;
    const now = Date.now(), desks = ['gspotr', 'memer'].filter(d => S?.[d]), all = [...desks, ...(x ? ['spot'] : [])], reqs = all.map((d, i) => ({ id: 's' + (now + i).toString(36), ts: now, desk: d, act: 'sync', sym: '' }));
    SYNCALL_AT = now;
    for (const d of desks)
        DESK_BUSY['sync:' + d] = now;
    renderOverview();
    fastWatch();
    const ok = await cloudPatch(c => { c.desk_cmd = [...(c.desk_cmd || []).filter((r) => Date.now() - (r.ts || 0) < 600000), ...reqs]; }, 'Tümünü eşleştir');
    if (ok) {
        toast('Eşleştirme gönderildi: borsalar ve Simya cüzdanı hemen okunuyor. Bütçe ve kasa değişmez.');
    }
    else {
        SYNCALL_AT = 0;
        for (const d of desks)
            delete DESK_BUSY['sync:' + d];
        toast('Eşleştirilemedi, tekrar dene', patchWhy());
    }
    renderOverview();
}
document.addEventListener('click', e => { if (e.target.closest?.('#syncBtn'))
    syncReal(); });
async function syncReal() {
    const x = S?.strategies?.live, o = S?.okx;
    if (!x || !o || o.try == null) {
        toast('Borsa bilgisi henüz gelmedi, biraz sonra dene');
        return;
    }
    if (!token) {
        toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
        return;
    }
    if ((x.recent || []).some((t) => t.ts > (o.ts || 0) - 5000)) {
        toast('Az önce işlem oldu; borsa bilgisi yenilensin, 1 dk sonra dene');
        return;
    }
    const free = o.cash_tl != null ? +o.cash_tl : (+o.try || 0) + (+o.usdt_tl || 0), base = +(x.base ?? x.start_cash) || 0, b = Math.max(0, Math.round(base + free - (+x.cash || 0) - (+x.cash_gap || 0))), k = Math.round(b + (+o.fund_tl || 0));
    const btn = document.getElementById('syncBtn');
    if (btn)
        btn.disabled = true;
    const ok = await cloudPatch(o => { o.budget = b; o.kasa = k; o.desk_cmd = [...(o.desk_cmd || []).filter((r) => Date.now() - (r.ts || 0) < 600000), { id: 's' + Date.now().toString(36), ts: Date.now(), desk: 'spot', act: 'sync', sym: '' }]; }, 'Borsayla eşleştir: bütçe ' + b + ' · kasa ' + k);
    if (ok) {
        SYNC_AT = Date.now();
        render();
    }
    toast(ok ? `Eşleştirildi: botta ${tl(b, 0)}, kasa ${tl(k, 0)}. Bot birkaç saniyede uygular.` : 'Eşleştirilemedi, tekrar dene', ok ? '' : patchWhy());
    if (btn)
        btn.disabled = false;
}
const XEND = { tr: ['OKX TR', 'i-bank', 'e1'], g: ['OKX Global', 'i-globe', 'e2'], k: ['KASA', 'i-vault', 'e3'], gs: ['Global spot', 'i-globe', 'e7'], m: ['Simya', 'i-bolt', 'e8'] };
const XDIR = { gs2g: ['gs', 'g', 'Global spot\'tan geri'], tr2g: ['tr', 'g', 'Uygulamadan'], g2tr: ['g', 'tr', 'TL olur'], tr2k: ['tr', 'k', 'Uygulamadan'], g2k: ['g', 'k', 'Soğuk cüzdan'], k2g: ['k', 'g', 'Trust Wallet'], k2tr: ['k', 'tr', 'Trust Wallet'], g2m: ['g', 'm', 'Solana · SOL'], m2g: ['m', 'g', 'SOL → USDT'] };
const xName = (d) => `${XEND[XDIR[d][0]][0]} → ${XEND[XDIR[d][1]][0]}`;
const XJ_STEPS = ['İstek', 'Gönderim', 'Onay', 'Ulaştı'];
function xjName(j) { return XDIR[j.dir] ? xName(j.dir) : escH(j.dir); }
function xjIdx(j) { const m = String(j.msg || ''); return j.stage === 'done' ? 3 : j.stage === 'arriving' || (j.stage === 'sent' && /onay|gönderildi|zincir/i.test(m)) ? 2 : j.stage === 'sent' ? 1 : 0; }
function xjTime(t) { const d = new Date(t), n = new Date(); return d.toDateString() === n.toDateString() ? masaClock(t) : d.toLocaleDateString(LANG === 'en' ? 'en-GB' : 'tr-TR', { day: 'numeric', month: 'short' }) + ' ' + masaClock(t); }
const xjCap = (x) => x ? x.charAt(0).toLocaleUpperCase('tr-TR') + x.slice(1) : x;
const xjNum = (x) => ut(x.replace(/(\d+)\.(\d+)(?=(?: → \d+\.\d+)? ?(?:USDT|USDC)\b)/g, (_m, a, b) => nf(+(a + '.' + b), 2)).replace(/(\d+)\.(\d+)(?= ?SOL\b)/g, '$1,$2'));
const XJ_UNK = /öğrenilemedi|saattir|sonucu okunamadı|olabilir|yanıt alınamadı|timed out|urlopen|connection|bağlantı hatası|kontrol edilemedi|^5(?:0004|0026):/i;
const xjOver = (j) => j.stage === 'done' || j.stage === 'failed' && !j.again && !XJ_UNK.test(String(j.msg || ''));
const xjEnd = (j) => Math.max(+j.ts || 0, ...(j.steps || []).map(x => +x[0] || 0));
function xjWhy(m, src = '') {
    const t = String(m || '').trim(), v = +(t.match(/([\d.]+) USDT alım-satım/)?.[1] || 0), at = (k) => k === 'g' ? 'para OKX Global\'de' : k === 'tr' ? 'para OKX TR\'de' : '';
    if (XJ_UNK.test(t))
        return 'Sonucu öğrenilemedi. Yeniden göndermeden önce OKX geçmişine bak.';
    if (/^iptal edildi/i.test(t)) {
        if (/boşta yok/.test(t))
            return 'Gönderilmedi. Bu para OKX TR\'de boşta yok; başka yere gönderilmiş ya da kullanılmış.';
        if (/elle gönderildi/.test(t))
            return 'Gönderilmedi; bu parayı elle gönderdin.';
        if (/çevrilen/.test(t))
            return 'Gönderilmedi; çevrilen USDT OKX TR\'de duruyor.';
        if (/masada kaldı/.test(t))
            return 'Gönderilmedi; para masada kaldı.';
        if (/fon hesabında kaldı/.test(t))
            return 'Gönderilmedi; para fon hesabında kaldı.';
        return v > 0 && at(src) ? `Gönderilmedi; ${at(src)}.` : 'Para gönderilmedi.';
    }
    if (/SOL emri verilmedi|alıma izin veriyor/.test(t))
        return 'SOL alınamadı; para OKX Global\'de kaldı.';
    if (/para Simya cüzdanında duruyor/.test(t))
        return 'SOL gönderilemedi; para Simya cüzdanında.';
    if (/^OKX (?:TR|Global)'de boşta gönderilecek para yok|boş para oluşmadı/.test(t))
        return 'Boşta para yoktu, gönderilmedi.';
    if (/günlük sınır/.test(t))
        return 'Günlük sınır doldu, gönderilmedi.';
    return t.length <= 90 ? xjCap(xjNum(t)) : '';
}
function xjSay(j) {
    const m = String(j.msg || ''), [a, b] = XDIR[j.dir] || ['', ''];
    if (j.again)
        return 'Gönderilemedi; bir saat içinde yeniden denenecek.';
    if (j.stage === 'failed')
        return xjWhy(m, a) || 'Gönderilemedi; sebebi ayrıntıda.';
    if (j.stage !== 'done')
        return !m || m === 'sırada' ? 'Sırada, birazdan gönderilir.' : xjCap(xjNum(m));
    if (j.src === 'split') {
        if (/^bölüştürülmedi/.test(m))
            return 'OKX Global\'e ulaştı; açık masa yok, fonda duruyor.';
        if (/Simya'ya aktarılacak/.test(m))
            return 'OKX Global\'e ulaştı, Simya\'ya ayrıldı.';
        if (+(m.match(/Global spot ([\d.]+)/)?.[1] || 0) > 0)
            return 'Global spot masasına eklendi.';
    }
    return b === 'k' ? 'KASA\'ya ulaştı.' : b === 'm' ? 'SOL olarak Simya\'ya ulaştı.' : b === 'tr' ? (+j.tl > 0 ? 'OKX TR\'ye ulaştı, TL oldu.' : 'OKX TR\'ye ulaştı; TL\'ye çevrildiği görülmedi.') : a === 'm' ? 'OKX Global\'e ulaştı, USDT oldu.' : b === 'g' ? 'OKX Global\'e ulaştı.' : 'Tamamlandı.';
}
function xjTag(j) { return j.stage === 'done' ? ['TAMAM', 'ac'] : j.stage !== 'failed' ? [j.stage === 'new' ? 'SIRADA' : 'YOLDA', 'b'] : j.again ? ['TEKRAR', 'wn'] : !xjOver(j) ? ['BELİRSİZ', 'wn'] : /^iptal edildi/i.test(String(j.msg || '')) ? ['İPTAL', 'z'] : ['OLMADI', 'dn']; }
const XJ_IC = { ac: 'i-check', b: 'i-clock', wn: 'i-info', z: 'i-calx', dn: 'i-stop' };
function xjRow(j) {
    const on = XJ_ON === j.id, [tg, c] = xjTag(j), live = !['done', 'failed'].includes(j.stage), k = xjIdx(j);
    const from = j.desk ? `<span>${KV_SRC[j.desk]?.[0] || ''} parasından</span>` : j.src === 'split' ? '<span>otomatik bölüştürme</span>' : j.src === 'pay' ? '<span>Simya birikimi</span>' : '';
    return `<div class="xr s-${c}${on ? ' on' : ''}" data-xj="${escH(j.id)}" role="button" aria-expanded="${on}">${ic(XJ_IC[c])}<b class="xn">${xjName(j)}</b><b class="xa">${U(+j.amt || 0, 2)}</b>
    <p><time>${xjTime(j.ts)}</time> · ${from ? from + ' · ' : ''}<span>${escH(xjSay(j).replace(/\.$/, ''))}</span></p><em class="lk ${c}">${tg}</em>
    ${live ? `<div class="xlv"><span class="xpg">${XJ_STEPS.map((_n, i) => `<i class="${i < k ? 'ok' : i === k ? 'on' : ''}"></i>`).join('')}</span><small>${k + 1} / 4 · <span>${XJ_STEPS[k]}</span></small>${j.stage === 'new' ? `<button type="button" class="xc" data-xc="${escH(j.id)}">İptal</button>` : ''}</div>` : ''}</div>${on ? xjSheet(j) : ''}`;
}
function xjSheet(j) {
    const sol = /m/.test(String(j.dir).slice(0, 3)) || j.sol, row = (a, b) => `<div class="kmd"><span>${a}</span><b>${b}</b></div>`;
    const link = j.txId ? `<a class="xtx" href="${sol ? 'https://solscan.io/tx/' : 'https://arbiscan.io/tx/'}${encodeURIComponent(j.txId)}" data-ext="1">${ic('i-link')}<span>Zincirde gör</span> · ${escH(String(j.txId).slice(0, 10))}…</a>` : '';
    const L = (j.steps || []).map(([t, sg, m]) => [t, sg, !m || m === 'sırada' ? sg === 'new' ? '' : (XST[sg] || [sg])[0] : xjCap(xjNum(m.replace(/^iptal edildi; 0\.00 USDT alım-satım hesabına geri kondu/, 'iptal edildi; para gönderilmedi')))]).filter((x, i, a) => x[2] && x[2] !== a[i - 1]?.[2]);
    const steps = L.reverse().map(([t, sg, m]) => `<div class="xst${sg === 'failed' ? ' bad' : sg === 'done' ? ' ok' : ''}"><time>${xjTime(t)}</time><i></i><span>${escH(m)}</span></div>`).join('');
    return `<div class="xsh">${j.got && Math.abs(+j.got - +j.amt) >= .01 ? row('Ulaşan', U(+j.got, 2)) : ''}${j.fee ? row('Ücret', feU(+j.fee)) : ''}${j.chain ? row('Ağ', escH(j.chain)) : ''}
    <div class="xsteps">${steps || '<p class="hint">Adım kaydı yok (eski aktarım)</p>'}</div>${link}</div>`;
}
const kvClr = (k) => Math.max(+(S?.settings?.notify?.[k] || 0), +(localStore('masal_' + k) || 0));
const kvJobs = () => { const t = kvClr('xj_clr'); return (S?.xfer?.jobs || []).filter(j => !xjOver(j) || xjEnd(j) > t); };
const kvLog = () => { const t = kvClr('xl_clr'); return (S?.xfer?.log || []).filter(x => +x[0] > t); };
async function kvClear(k) {
    const L = k === 'xj_clr' ? kvJobs().filter(xjOver).map(xjEnd) : kvLog().map(x => +x[0]), top = Math.max(0, ...L);
    if (!top)
        return;
    localStore('masal_' + k, String(top));
    if (k === 'xj_clr')
        XJ_ON = '';
    renderXfer();
    const ok = !!token && await cloudPatch(o => { const n = o.notify = o.notify || {}; n[k] = Math.max(+n[k] || 0, top); }, k === 'xj_clr' ? 'Aktarım listesi temizlendi' : 'Aktarım kaydı temizlendi');
    toast(ok ? (k === 'xj_clr' ? 'Biten aktarımlar temizlendi' : 'Kayıt temizlendi') : 'Bu cihazda temizlendi; öteki cihazlara yazılamadı');
}
const kvClrBtn = (k, n) => n ? `<button class="mset" type="button" data-kvclr="${k}">${ic('i-trash')}Temizle</button>` : '';
let XJ_ON = '';
document.addEventListener('click', e => { const t = e.target; if (t.closest('.xc'))
    return; const r = t.closest?.('[data-xj]'); if (r) {
    XJ_ON = XJ_ON === r.dataset.xj ? '' : r.dataset.xj;
    renderXfer();
} });
const XST = { new: ['Sırada', 'i-clock', 'w'], sent: ['Yolda', 'i-out', 'w'], arriving: ['Ulaşıyor', 'i-in', 'w'], done: ['Tamam', 'i-check', 'ok'], failed: ['Olmadı', 'i-stop', 'bad'] };
function xEnd(k) { const e = XEND[k]; return `<span class="xe ${e[2]}">${ic(e[1])}</span>`; }
const KVS = ['tr', 'g', 'm', 'k'];
const KVN = { tr: 'OKX TR', g: 'OKX Global', m: 'Simya', k: 'KASA' };
const KVI = { tr: 'i-bank', g: 'i-globe', m: 'i-bolt', k: 'i-vault' };
let KV_FROM = 'g', KV_TO = 'm', KV_BUSY = '', KV_DESK = false, KV_PULL = '';
const KV_SRC = { k: ['Atılım', 'i-flag', 'gold'], h: ['Hisse', 'i-trend', 'plum'], g: ['Global spot', 'i-globe', 'teal'] };
const kvIdle = (q) => { if (q === 'g')
    return gsIdle(); const k = q, v = dnSet(k).on === true ? +dnR(k)?.free || 0 : 0; return v > 0 ? Math.floor(v * 100) / 100 : 0; };
const kvPull = () => KV_FROM === 'g' && KV_PULL && kvIdle(KV_PULL) >= 1 && !(KV_PULL === 'g' && KV_MODE === 't' && KV_TO === 'm') ? KV_PULL : '';
const kvPullAmt = () => kvPull() ? kvIdle(kvPull()) : 0;
function kvSrcH() {
    if (KV_FROM !== 'g')
        return '';
    const L = Object.keys(KV_SRC).filter(q => kvIdle(q) >= 1 && !(q === 'g' && KV_MODE === 't' && KV_TO === 'm')), p = kvPull();
    if (!L.length)
        return '';
    const d = p === 'k' || p === 'h' ? dnR(p) : null, s = d ? dnSet(p) : null, left = d ? Math.max(0, (+d.equity || 0) - kvIdle(p)) : 0, mn = s ? dnMin(s.lev_auto ? 3 : s.lev) : 0, n = (d?.positions || []).length;
    return `<div class="kvlb">Boştaki yetmezse hangi masadan?</div><div class="kvsrc n${L.length + 1}"><button type="button" data-kvs="" class="c-none${p ? '' : ' on'}">${ic('i-lock')}<b>Hiçbiri</b><small>yalnız boştaki</small></button>${L.map(q => `<button type="button" data-kvs="${q}" class="c-${KV_SRC[q][2]}${p === q ? ' on' : ''}">${ic(KV_SRC[q][1])}<b>${KV_SRC[q][0]}</b><small>${U(kvIdle(q), 2)}</small></button>`).join('')}</div>
    ${d ? `<p class="kvnote">${ic('i-info')}<span><span>${KV_SRC[p][0]}'${p === 'k' ? 'ın' : 'nin'} yalnız işlemde olmayan parası gider, bütçesi o kadar düşer.</span>${n ? ' <span>Açık işlemler, stop ve hedefler aynı kalır.</span>' : ''} ${left < mn ? `<span>Hepsini gönderirsen masada</span> ${U(left, 2)} <span>kalır; bununla yeni işlem açamayabilir. Doldurmak için masayı kapatıp yeniden aç.</span>` : `<span>Hepsini gönderirsen masada</span> ${U(left, 2)} <span>kalır.</span>`}</span></p>`
        : p === 'g' ? `<p class="kvnote">${ic('i-info')}<span>Global spot'un boş nakdi gider, bütçesi o kadar düşer; coinlere dokunulmaz.</span></p>` : ''}`;
}
let KV_MODE = 'q', KV_KEY = '', KV_GS = false;
const kvBusy = (m) => { const a = document.activeElement; return !!(a && a.tagName === 'INPUT' && m.contains(a)) || m.querySelector('.xgo')?.disabled === true; };
const kvForm = () => document.getElementById('kvForm');
function gsIdle() {
    const st = (orig || S?.settings), G = S?.gspotr, g = st?.gspot || {};
    if (!G || g.on === false)
        return 0;
    ;
    return Math.floor(Math.max(0, +G.cash || 0) * 100) / 100;
}
function spotIdleUsd() { const r = +(S?.xfer?.usdtry || USDTTRY || 0), c = +(S?.strategies?.live?.cash) || 0; return r > 0 ? Math.floor(c / r * 100) / 100 : 0; }
function kvHold(f) {
    const X = S?.xfer || {}, L = S?.strategies?.live, G = S?.gspotr, R = S?.levr;
    if (f === 'tr') {
        const cash = +L?.cash || 0, coins = (L?.positions || []).length;
        return cash > 1 || coins ? `Spot botunda ${tl(cash, 0)} nakit${coins ? ` ve ${coins} coin` : ''} var; boşta görünen, bot nakdi düşülmüş tutardır.` : '';
    }
    if (f === 'g') {
        const bits = [];
        if (+X.g_res > 0.5)
            bits.push(`Global spot'a ayrılmış ${U(+X.g_res, 2)}`);
        if (+G?.cash > 0.5)
            bits.push(`Global spot boş nakdi ${U(+G.cash, 2)}`);
        if ((R?.positions || []).length)
            bits.push(`Eski Futures açık pozisyon ${(R.positions || []).length}`);
        for (const k of ['k', 'h'])
            if (+dnR(k)?.equity > 0.5)
                bits.push(`${DN_M[k].nm} ${U(+dnR(k).equity, 2)}`);
        return (bits.length && !kvSrcH() ? '<span>Masalarda:</span> ' + bits.map(b => `<span>${b}</span>`).join(' · ') + '. ' : '') + '<span>Açık işlemlerin parasına dokunulmaz.</span>';
    }
    if (f === 'm')
        return 'Yalnız boş SOL gider; eldeki tokenler satılmaz.';
    if (f === 'k') {
        const u = X.kasa?.usdt;
        return u != null ? `Gönderilebilir USDT ${U(+u, 2)}; ETH yalnız ağ ücretidir, tutara katılmaz.` : '';
    }
    return '';
}
function kvData() {
    const X = S?.xfer || {}, r = +(X.usdtry || USDTTRY || 0), o = S?.okx || {};
    const M = typeof mmR === 'function' && !(typeof mmLocked === 'function' && mmLocked()) ? mmR() : null;
    const trT = X.tr_total != null ? +X.tr_total : (o.total_tl && r ? o.total_tl / r : null), trF = X.free_tl != null && r ? Math.max(0, +X.free_tl / r) : null;
    const gF = X.g_fund != null ? Math.max(0, +X.g_fund) + Math.max(0, +X.g_tfree || 0) : null;
    const mF = M ? Math.max(0, (+M.sol || 0) - 0.02) * (+M.solpx || 0) : null;
    return { tr: { tot: trT, free: trF, sub: 'boşta' }, g: { tot: X.g_val != null ? +X.g_val : null, free: gF, sub: 'boşta' },
        m: { tot: M ? mmVal() : null, free: mF, sub: 'boş SOL' }, k: { tot: X.kasa?.usd != null ? +X.kasa.usd : null, free: X.kasa?.usdt != null ? +X.kasa.usdt : null, sub: 'USDT' } };
}
function kvCards(sel, hide = false) {
    const D = kvData(), r = +(S?.xfer?.usdtry || USDTTRY || 0), sum = KVS.reduce((a, k) => a + Math.max(0, D[k].tot || 0), 0);
    const hv = (v) => hide ? '••••' : U(v, 2);
    return `<div class="kvg">${KVS.map(k => {
        const d = D[k], pc = sum > 0 && d.tot != null ? Math.max(0, d.tot) / sum * 100 : 0;
        return `<button type="button" class="kvc c-${k}${sel === k ? ' on' : ''}" ${sel ? 'data-kvf' : 'data-goto'}="${sel ? k : 'kasa'}">
      <span class="kvi">${ic(KVI[k])}</span><span class="kvn">${KVN[k]}</span>
      <b class="kvv">${d.tot == null ? '—' : hide ? '••••' : nf(d.tot, 2)}<em>${d.tot == null || hide ? '' : 'USDT'}</em></b>
      <small class="kvs">${d.tot != null && r && !hide ? tl(d.tot * r, 0) : '&nbsp;'}</small>
      <span class="kvb"><i style="width:${pc.toFixed(1)}%"></i></span>
      <small class="kvf">${sel && d.free != null && k !== 'k' ? `${d.sub} <b>${hv(d.free)}</b>` : sel && k === 'k' ? `soğuk cüzdan · %${nf(pc, 0)}` : `%${nf(pc, 0)} pay`}</small></button>`;
    }).join('')}</div>`;
}
function kvRoute(f, t) {
    const st = (orig || S?.settings), wd = !!st?.xfer?.wd_on, mw = !!(st?.meme || {}).wallet;
    if ((f === 'm' || t === 'm') && !mw)
        return ['off', 'Simya cüzdanı bağlı değil (Simya sekmesi).'];
    if (t === 'k' && f !== 'k' && !wd)
        return ['off', 'Çekim izni kapalı: Ayarlar › Aktarım ve KASA › Çekim izni.'];
    if (f === 'k')
        return ['tw', t === 'm' ? 'KASA\'nın anahtarı sistemde yok: Trust Wallet\'ta OKX Global\'e gönderirsin, gelince bot Simya\'ya geçirir.' : 'KASA\'nın anahtarı sistemde yok: gönderimi Trust Wallet\'ta sen onaylarsın; tutar ve adres hazır gelir.'];
    const n = {
        'tr>g': 'OKX TR\'deki boş TL/USDT gider; Spot botunun parası ve coinleri kalır.',
        'tr>m': 'OKX TR → OKX Global → SOL olarak Simya. Spot botunun parasına dokunulmaz.',
        'tr>k': 'OKX TR zincire çekim yapamıyor: para OKX Global üzerinden KASA\'ya gider (ağ ücreti Global\'den).',
        'g>tr': 'Fon ve İşlem hesabındaki boş USDT; varınca TL\'ye çevrilip Nakit\'e konur.',
        'g>m': 'Fon ve İşlem hesabındaki boş USDT SOL\'a çevrilip gider.',
        'g>k': 'Fon ve İşlem hesabındaki boş USDT, Arbitrum ağıyla KASA\'ya.',
        'm>g': 'Simya\'daki boş SOL satılıp USDT olur; tokenlere dokunulmaz.',
        'm>tr': 'Simya\'daki boş SOL → OKX Global → TL olarak OKX TR.',
        'm>k': 'Simya\'daki boş SOL → OKX Global → USDT olarak KASA.'
    };
    return ['bot', n[f + '>' + t] || ''];
}
function kvFee(f, t, a) {
    const X = S?.xfer || {}, F = X.fees || {}, n = (...k) => k.every(x => F[x] != null && isFinite(+F[x]));
    const sol = f === 'm' || t === 'm', tr = f === 'tr' || (t === 'tr' && f !== 'k');
    if (!(a > 0) || (sol && !n('gt', 'gs', 'px')) || (t === 'm' && !n('s')) || (tr && !n('tt', 'ts')) || (t === 'k' && !n('k')) || (f === 'k' && !(+X.kasa?.gas > 0)))
        return null;
    const cs = +F.gt + +F.gs, ct = +F.tt + +F.ts;
    let v = a, conv = 0, net = 0;
    if (f === 'k')
        net += +X.kasa.gas;
    if (f === 'tr')
        conv += v * ct;
    if (f === 'm') {
        const c = v * cs;
        conv += c;
        net += 0.000005 * +F.px;
        v -= c;
    }
    if (t === 'm') {
        v -= Math.max(0.02, v * 0.005);
        const c = v * cs, w = +F.s * +F.px;
        conv += c;
        net += w;
        v -= c + w;
    }
    if (t === 'tr' && f !== 'k') {
        const c = v * ct;
        conv += c;
        v -= c;
    }
    if (t === 'k') {
        net += +F.k;
        if (f !== 'g')
            v -= +F.k;
    }
    return { conv, net, got: Math.max(0, v) };
}
const feU = (v) => v > 0 && v < 0.0001 ? '<0,0001\u00a0USDT' : U(v, v < 0.01 ? 4 : v < 1 ? 3 : 2);
function kvFeeH(f, t, a, got = true) {
    const F = kvFee(f, t, a), r = +(S?.xfer?.usdtry || USDTTRY || 0), row = (i, k, v) => `<div>${ic(i)}<span>${k}</span><b>${v}</b></div>`;
    if (!F)
        return a > 0 ? row('i-shield', 'Ücret', '<span>henüz okunmadı</span>') : row('i-shield', 'Ücret', '<span>tutarı yazınca görünür</span>');
    const sum = F.conv + F.net, pc = sum / a * 100, p = [];
    if (F.conv > 0)
        p.push(`<span>${f === 'tr' && t !== 'm' ? 'TL → USDT çevirme, en çok' : t === 'tr' && f !== 'm' ? 'USDT → TL çevirme, en çok' : 'çevirme'}</span> ${feU(F.conv)}`);
    if (F.net > 0)
        p.push(`<span>${f === 'k' && t !== 'm' ? 'ağ, ETH ile' : 'ağ'}</span> ${feU(F.net)}`);
    return row('i-shield', 'Ücret', `≈ ${feU(sum)}<small>%${nf(pc, pc < 0.1 ? 3 : 2)} · ${p.join(' + ')}</small>`)
        + (!got ? '' : row('i-flag', 'Ulaşacak', `≈ ${t === 'tr' && f !== 'k' && r ? tl(F.got * r, 0) : U(F.got, 2)}${t === 'm' ? '<small>SOL olarak; %0,5 alım payı Global\'de kalır</small>' : f === 'tr' ? '<small>çevirme ücreti kalan TL\'den; elde USDT varsa daha az</small>' : ''}`));
}
const kvKeep = () => { const k = +S?.xfer?.fees?.k; return S?.xfer?.fees?.k != null && k >= 0 ? k + 0.1 : 0.2; };
function kvEst(f, t, pct) {
    const X = S?.xfer || {}, d = kvData()[f];
    if (d.free == null)
        return null;
    let v = d.free + (f === 'g' ? kvPull() ? kvPullAmt() : pct === 100 ? gsIdle() : 0 : 0) + (f === 'tr' && KV_DESK ? spotIdleUsd() : 0);
    v = v * pct / 100;
    if (t === 'k' && f !== 'k')
        v -= kvKeep();
    if (f !== 'k')
        v = Math.min(v, Math.max(0, (+X.daily_max || 10000) - (+X.day_sum || 0)));
    return Math.max(0, Math.floor(v * 100) / 100);
}
async function kvSend(pct) {
    const f = KV_FROM, t = KV_TO, [kind, why] = kvRoute(f, t), est = kvEst(f, t, pct);
    if (kind === 'off') {
        toast(why);
        return;
    }
    if (est == null || est < 1) {
        toast(`${KVN[f]}'de boşta gönderilecek para yok`);
        return;
    }
    if (kind === 'tw') {
        if (t === 'm') {
            if (!token) {
                toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
                return;
            }
            const id = 'kv' + Date.now().toString(36);
            const ok = await cloudPatch(o => { const L = o.xfer_req || []; if (!L.some(r => r.id === id))
                o.xfer_req = [...L.filter(r => Date.now() - (r.ts || 0) < 3600000), { id, ts: Date.now(), dir: 'g2m', amt: est, src: 'bos', wait: true, via: 'k' }]; }, `KASA → Simya: ${est} USDT`);
            if (!ok) {
                toast('İstek gönderilemedi, tekrar dene', patchWhy());
                return;
            }
        }
        kvTrust(f, t, est);
        return;
    }
    const main = f === 'tr' ? 'tr2g' : f === 'm' ? 'm2g' : t === 'm' ? 'g2m' : t === 'tr' ? 'g2tr' : 'g2k';
    if (xPending(main))
        return;
    if (!token) {
        toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
        return;
    }
    const id = 'kv' + Date.now().toString(36), ts = Date.now(), amt = Math.max(1, est), reqs = [], useDesk = f === 'tr' ? KV_DESK : kvPull() === 'g', desk = kvPull() === 'g' ? '' : kvPull(), rel = f === 'g' && gsIdle() >= 1 && pct === 100 && !useDesk && !desk;
    const b = { ts, amt, src: useDesk ? 'bot' : 'bos', pct, ...(desk ? { desk } : {}) };
    if (f === 'tr') {
        if (t === 'g')
            reqs.push({ ...b, id, dir: 'tr2g' });
        else if (t === 'm') {
            reqs.push({ ...b, id: id + 't', dir: 'tr2g', next: id });
            reqs.push({ id, ts, dir: 'g2m', amt, src: 'bos', wait: true, via: 'tr' });
        }
        else
            reqs.push({ ...b, id, dir: 'tr2g', then: 'k' });
    }
    else if (f === 'g')
        reqs.push({ ...b, id, dir: main, ...(rel ? (t === 'm' ? { wait: true, via: 'masa' } : { rel: 1 }) : {}) });
    else
        reqs.push({ ...b, id, dir: 'm2g', ...(t !== 'g' ? { then: t } : {}) });
    KV_BUSY = String(pct);
    renderXfer();
    const idle = rel ? gsIdle() : 0;
    const ok = await cloudPatch(o => {
        if (idle >= 1 && !useDesk) {
            const g = o.gspot = o.gspot || {};
            g.budget = Math.max(0, Math.round((gsBudget() - idle) * 100) / 100);
            splitFold(g, 'gs');
        }
        const L = o.xfer_req || [];
        if (!L.some(r => r.id === id))
            o.xfer_req = [...L.filter(r => Date.now() - (r.ts || 0) < 3600000), ...reqs];
    }, `${KVN[f]} → ${KVN[t]}: ${pct === 100 ? 'hepsi' : '%' + pct}`);
    KV_BUSY = '';
    if (ok) {
        KV_PULL = '';
        fastWatch();
        toast(`${KVN[f]} → ${KVN[t]}: ${pct === 100 ? 'hepsi' : '%' + pct} (≈ ${U(est, 2)}) isteği gönderildi. Bot tutarı canlı bakiyeden hesaplar; Aktarımlar'dan izle`);
    }
    else
        toast('İstek gönderilemedi, tekrar dene', patchWhy());
    renderXfer();
}
function kvTrust(f, t, amt) {
    const m = kvForm();
    if (!m || KV_FROM !== f || KV_TO !== t) {
        toast(`${KVN[f]} → ${KVN[t]}: parayı Trust Wallet'ta sen göndereceksin; sayfası için bu yolu yeniden seç`);
        return;
    }
    KV_MODE = 't';
    KV_KEY = f + '>' + t;
    setH(m, '');
    renderXfer();
    openKasaSend(t === 'tr' ? 'k2tr' : 'k2g', amt);
}
function kvCustom(keep = false) {
    const f = KV_FROM, t = KV_TO, m = kvForm(), [kind, why] = kvRoute(f, t), X = S?.xfer || {};
    KV_KEY = f + '>' + t;
    keep = keep && !!m.querySelector('.xamt input');
    const no = (x) => { setH(m, `<div class="xfs"><p class="kvnote off">${ic('i-info')}<span>${x}</span></p></div>`); };
    if (kind === 'off') {
        no(why);
        return;
    }
    if (f === 'tr' && t === 'k') {
        no('OKX TR → KASA tutarla: önce OKX TR → OKX Global, sonra OKX Global → KASA');
        return;
    }
    if (f === 'k' && keep && m.querySelector('#kAmt'))
        return;
    if (f === 'm' || t === 'm') {
        const eks = mmLocked() ? 'Önce kilidi aç' : !mmR()?.addr ? 'Önce Simya cüzdanını bağla (Simya sekmesi)' : '';
        if (eks) {
            if (!keep)
                no(eks);
            return;
        }
        mmXfer(f === 'm' ? 'm2g' : 'g2m', f === 'm' ? (t === 'g' ? '' : t) : f, keep);
        return;
    }
    if (f === 'k') {
        if (!/^0x[0-9a-fA-F]{40}$/.test(String(X.dep?.[t] || ''))) {
            no('Adres henüz gelmedi; gelince bu sayfa kendiliğinden açılır');
            return;
        }
        openKasaSend(t === 'tr' ? 'k2tr' : 'k2g');
        return;
    }
    openXfer(f + '2' + t, keep);
}
function kvFormShut() { KV_MODE = 'q'; KV_KEY = ''; const e = kvForm(); if (e)
    setH(e, ''); }
function kvClose() { KV_MODE = 'q'; KV_KEY = ''; KV_GS = false; DU = null; for (const id of ['kvForm', 'kvGsM', 'kvDuM']) {
    const e = document.getElementById(id);
    if (e)
        setH(e, '');
} }
function setH(el, h) { if (el._h === h)
    return false; el.innerHTML = h; el._h = h; return true; }
const KV_SK = () => `<div id="kvA"></div>
  <div><h2 class="mh">${ic('i-out')}Para gönder<span class="hsum" id="kvHs"></span></h2>
  <div class="card kvx" id="kvX"><div id="kvTo"></div><div id="kvS"></div><div id="kvQ"></div><div id="kvForm"></div></div></div>
  <div id="kvB"></div>
  <div><h2 class="mh">${ic('i-globe')}OKX Global'in içi<span class="hsum" id="kvGs"></span></h2><div class="card xf"><div id="kvG"></div><div id="kvGsM"></div></div></div>
  <div><h2 class="mh">${ic('i-refresh')}Küçük bakiyeler<span class="hsum" id="kvDs"></span></h2><div class="card xf"><div id="kvD"></div><div id="kvDuM"></div></div></div>
  <div id="kvL"></div>`;
function renderXfer() {
    const box = document.getElementById('xfer');
    if (!box)
        return;
    const X = S?.xfer;
    if (sel !== 'live' || !S?.strategies?.live || S.strategies.live.locked) {
        box.hidden = true;
        return;
    }
    box.hidden = false;
    const D = kvData(), r = +(X?.usdtry || USDTTRY || 0);
    if (KV_TO === KV_FROM)
        KV_TO = KVS.find(k => k !== KV_FROM);
    const tot = KVS.every(k => D[k].tot != null) ? KVS.reduce((a, k) => a + (D[k].tot || 0), 0) : null;
    const [kind, why] = kvRoute(KV_FROM, KV_TO);
    const all = kvJobs(), jobs = all.slice(0, 6).map(xjRow).join(''), live = all.filter((j) => !['done', 'failed'].includes(j.stage)).length, log = kvLog();
    const logRows = nCut('xlg', log).map(([t, m0]) => {
        const m = String(m0).replace(/\bMEME\b/g, 'Simya').replace(/\(~([\d.,]+) \$\)/g, '(~$1 USDT)');
        const [c, lb] = /denemede olmadı/i.test(m) ? ['dn', 'OLMADI'] : /^İptal|^Bölüştürme yapılmadı|bölüştürülmeyecek|durduruldu/i.test(m) ? ['z', 'İPTAL'] : /çevrildi.*çevrilemedi/i.test(m) ? ['wn', 'KISMEN'] : /başarısız|hata|reddetti|yapılamadı|ulaşmadı|çevrilemedi/i.test(m) ? ['dn', 'OLMADI'] : /uzlaştırıldı|silindi/i.test(m) ? ['ac', 'DÜZELTME'] : /alınamadı|edilemedi|edilecek/i.test(m) ? ['wn', 'BEKLE'] : /ulaştı|tamamlandı/i.test(m) ? ['ac', 'ULAŞTI'] : /gönderildi|aktarıldı/i.test(m) ? ['b', 'GÖNDER']
            : /çevrildi|satıldı|alındı/i.test(m) ? ['ac', 'ÇEVİR'] : /bekle|sınır|iptal/i.test(m) ? ['wn', 'BEKLE'] : ['z', 'BİLGİ'];
        const [a, ...b] = m.replace(/^(?:HATA|İptal:|Aktarım başarısız:) /, '').split(' · '), hep = b.join(' · '), x = /^Aktarım başarısız:/.test(m) ? ['Aktarım olmadı', xjWhy([a, ...b].join(' · ')) || xjNum([a, ...b].join(' · '))] : [xjNum(a), /^iptal edildi/i.test(hep) ? xjWhy(hep) : xjNum(hep)];
        return `<div class="xlr"><time>${xjTime(t)}</time><em class="lk ${c}">${lb}</em><p><span>${escH(x[0])}</span>${x[1] ? `<small>${escH(x[1])}</small>` : ''}</p></div>`;
    }).join('');
    const dustBtns = DUST.map(([k, f, to]) => {
        const l = dustList(k), u = l.reduce((a, x) => a + (+x.usd || 0), 0);
        return `<button type="button" class="${DU?.k === k ? 'on' : ''}" data-dust="${k}"><span class="xrt">${xEnd(f)}${ic('i-chev')}<span class="xe e5">${to}</span></span><b>${XEND[f][0]}</b><small>${l.length ? `${l.length} coin · ${U(u, 2)}` : 'yok'}</small></button>`;
    }).join(''), dustN = DUST.reduce((a, [k]) => a + dustList(k).length, 0);
    const back = +S?.gspotr?.cash || 0;
    const sm = X?.split?.mode, mp = X?.mpay || {};
    const auto = sm === 'simya' ? 'Simya\'ya gider' : sm === 'split' ? 'Global spot masasına gider' : 'OKX TR\'de kalır';
    const acc = +mp.acc || 0, busyAmt = +mp.busy || 0;
    const pBtn = (p) => {
        const e = kvEst(KV_FROM, KV_TO, p), off = kind === 'off' || e == null || e < 1;
        return `<button type="button" class="kvpb${p === 100 ? ' all' : ''}${KV_BUSY === String(p) ? ' busy' : ''}" data-kvp="${p}"${off || KV_BUSY ? ' disabled' : ''}><b>${p === 100 ? 'Hepsi' : '%' + p}</b>${e == null || e < 1 ? '' : `<small>≈ ${U(e, 2)}</small>`}</button>`;
    };
    const e100 = kvEst(KV_FROM, KV_TO, 100), none = kind !== 'off' && (e100 == null || e100 < 1);
    if (!document.getElementById('kvX')) {
        box._h = '';
        box.innerHTML = KV_SK();
    }
    const put = (id, h) => { const e = document.getElementById(id); return setH(e, h) ? e : null; }, on = (e, q, f) => e?.querySelectorAll(q).forEach(b => b.onclick = () => f(b));
    on(put('kvA', `<h2 class="mh">${ic('i-wallet')}Kasalar<span class="hsum">bugün ${nf(X?.day_sum || 0, 0)} / ${U(X?.daily_max || 10000, 0)}</span></h2>
    <div class="kvhero"><div class="kvht"><span>Dört kasa birlikte</span><b>${tot == null ? '—' : U(tot, 2)}</b><small>${tot != null && r ? tl(tot * r, 0) : ''}</small></div>
      <div class="kvbar">${KVS.map(k => `<i class="c-${k}" style="flex:${Math.max(0, D[k].tot || 0).toFixed(2)} 1 0"></i>`).join('')}</div>
      ${kvCards(KV_FROM)}</div>`), '[data-kvf]', b => { KV_FROM = b.dataset.kvf; if (KV_TO === KV_FROM)
        KV_TO = KVS.find(k => k !== KV_FROM && k !== 'k') || 'g'; renderXfer(); });
    put('kvHs', `<span>${KVN[KV_FROM]}</span> → <span>${KVN[KV_TO]}</span>`);
    document.getElementById('kvX').className = 'card kvx c-' + KV_FROM;
    const to = put('kvTo', `<div class="kvq"><span class="kvi sm c-${KV_FROM}">${ic(KVI[KV_FROM])}</span><b>${KVN[KV_FROM]}</b><span>nereye?</span></div>
      <div class="kvto">${KVS.filter(k => k !== KV_FROM).map(k => `<button type="button" class="kvt c-${k}${k === KV_TO ? ' on' : ''}" data-kvt="${k}"><span class="kvi sm">${ic(KVI[k])}</span><b>${KVN[k]}</b></button>`).join('')}</div>
      <div class="seg kvseg"><button type="button" data-kvm="q" class="${KV_MODE === 'q' ? 'on' : ''}">Tek dokunuş</button><button type="button" data-kvm="t" class="${KV_MODE === 't' ? 'on' : ''}">Tutar gir</button></div>`);
    on(to, '[data-kvt]', b => { KV_TO = b.dataset.kvt; renderXfer(); });
    on(to, '[data-kvm]', b => { if (KV_MODE === b.dataset.kvm)
        return; KV_MODE = b.dataset.kvm; KV_KEY = ''; setH(kvForm(), ''); renderXfer(); });
    on(put('kvS', kvSrcH()), '[data-kvs]', b => { KV_PULL = b.dataset.kvs; renderXfer(); });
    const kq = put('kvQ', KV_MODE === 'q' ? `<div class="kvp${none || kind === 'off' ? ' bos' : ''}">${[25, 50, 100].map(pBtn).join('')}</div>
      <p class="kvnote ${none ? 'off' : kind}">${ic(none || kind === 'off' ? 'i-info' : kind === 'tw' ? 'i-lock' : 'i-shield')}<span><span>${none ? e100 == null ? 'Bakiye henüz okunmadı.' : `${KVN[KV_FROM]}'${KV_FROM === 'g' || KV_FROM === 'tr' ? 'de' : 'da'} gönderilecek boş para yok.` : why}</span>${kind !== 'off' && kvHold(KV_FROM) ? ' ' + kvHold(KV_FROM) : ''}</span></p>
      ${kind !== 'off' && (kvEst(KV_FROM, KV_TO, 100) || 0) >= 1 ? `<div class="xfs kvfee"><div class="xlab">Hepsi gönderilirse</div><div class="xinfo">${kvFeeH(KV_FROM, KV_TO, kvEst(KV_FROM, KV_TO, 100))}</div></div>` : ''}
      ${KV_FROM === 'tr' ? `<div class="xbot">${swRow('kvDesk', KV_DESK, 'Spot botunun boş nakdini de kullan', KV_DESK ? 'Açık: boş para yetmezse masanın boş nakdi gider, bütçesi o kadar düşer. Coin ve açık pozisyona dokunulmaz.' : 'Kapalı: yalnız boştaki para gider; masa parası yerinde kalır')}</div>` : ''}` : '');
    on(kq, '[data-kvp]', b => { kvSend(+b.dataset.kvp); });
    if (kq && KV_MODE === 'q') {
        const kd = document.getElementById('kvDesk');
        if (kd)
            kd.onclick = () => { KV_DESK = !KV_DESK; renderXfer(); };
    }
    if (KV_MODE === 't') {
        const same = KV_KEY === KV_FROM + '>' + KV_TO;
        if (!same) {
            setH(kvForm(), '');
            kvCustom();
        }
        else if (!kvBusy(kvForm()))
            kvCustom(true);
    }
    const kb = put('kvB', `${acc >= 0.01 || busyAmt || mp.why && +mp.drop > 0 ? `<div class="kvmp">${ic('i-bolt')}<span>Simya birikimi <b>${!busyAmt && +mp.min > 0 ? nf(acc, 2) + ' / ' + U(+mp.min, 2) : U(acc, 2)}</b>${busyAmt ? ` · gönderiliyor ${U(busyAmt, 2)}` : ''}${mp.why ? ` · ${escH(String(mp.why))}` : ''}</span></div>` : ''}
    <h2 class="mh">${ic('i-list')}Aktarımlar<span class="hsum">${live ? `${live} süren` : jobs ? '' : 'yok'}</span>${kvClrBtn('xj_clr', all.filter(xjOver).length)}</h2><div class="card xf">${jobs ? `${jobs}${nasH('xj', '<p>Aktarım karşı hesapta görülünce TAMAM olur; KASA\'ya gidende Arbitrum ağının onayı beklenir. Adımlar için satıra dokun.</p><p>Temizle yalnız biten, olmayan ve iptal edilenleri listeden kaldırır. Süren ve sonucu belirsiz olan kalır.</p>')}` : `<div class="empty">${ic('i-check')}<div>Süren aktarım yok</div></div>`}</div>`);
    on(kb, '[data-xc]', b => { cancelXfer(b.dataset.xc, b); });
    on(kb, '[data-kvclr]', () => { kvClear('xj_clr'); });
    const [gTot, gIc] = xGlobalIc(X);
    put('kvGs', gTot);
    on(put('kvG', gIc + (back >= 1 || KV_GS ? `<button type="button" class="btn kvbk${KV_GS ? ' on' : ''}" data-x="gs2g">${ic('i-back')}Global spot'tan Fon'a geri al</button>` : '')), '[data-x]', () => { KV_GS = !KV_GS; if (KV_GS)
        openGsBack();
    else
        setH(document.getElementById('kvGsM'), ''); renderXfer(); });
    if (KV_GS && !kvBusy(document.getElementById('kvGsM')))
        openGsBack(true);
    put('kvDs', dustN ? `${dustN} coin` : 'yok');
    on(put('kvD', `${dustN || DU ? `<div class="xt x3">${dustBtns}</div>` : `<div class="empty">${ic('i-check')}<div>Çevrilecek küçük bakiye yok</div></div>`}<p class="hint">KASA'daki küçük bakiyeler yalnız Trust Wallet'ta çevrilir.</p>`), '[data-dust]', b => { const k = b.dataset.dust; if (DU?.k === k) {
        DU = null;
        setH(document.getElementById('kvDuM'), '');
    }
    else
        openDust(k); renderXfer(); });
    if (DU)
        duDraw();
    on(put('kvL', `${logRows ? `<h2 class="mh">${ic('i-clock')}Kayıt<span class="hsum">${log.length} olay</span>${kvClrBtn('xl_clr', log.length)}</h2><div class="card kvlog">${nBar('xlg', log.length)}${logRows}</div>` : ''}
    <h2 class="mh">${ic('i-gear')}Kural ve ayarlar<button class="mset" type="button" data-sett="kasa">${ic('i-gear')}Değiştir</button></h2><div class="card">
      <div class="kmd"><span>Yeni yatırılan para</span><b>${auto}</b></div><div class="kmd"><span>Günlük sınır</span><b>${U(X?.daily_max || 10000, 0)}</b></div><div class="kmd"><span>KASA'ya çekim izni</span><b>${(orig || S?.settings)?.xfer?.wd_on ? 'Açık' : 'Kapalı'}</b></div></div>`), '[data-kvclr]', () => { kvClear('xl_clr'); });
}
const DUST = [['tr', 'tr', 'TL'], ['g', 'g', 'USDT'], ['m', 'm', 'SOL']], DUST_MAX = 100;
const dustList = (k) => k === 'm' ? ((S?.memer?.dust) || []) : (((S?.xfer || {}).dust || {})[k] || []);
const DU_TO = { tr: [['TRY', 'TL'], ['USDT', 'USDT'], ['BTC', 'BTC'], ['SOL', 'SOL']], g: [['USDT', 'USDT'], ['BTC', 'BTC'], ['SOL', 'SOL'], ['USDC', 'USDC']], m: [['SOL', 'SOL'], ['USDT', 'USDT'], ['BTC', 'BTC'], ['USDC', 'USDC']] };
let DU = null;
function openDust(k) {
    let to = localStore('masal_dust_to_' + k) || DU_TO[k][0][0];
    if (!DU_TO[k].some(x => x[0] === to))
        to = DU_TO[k][0][0];
    DU = { k, pick: new Set(dustList(k).map(x => x.ccy)), to };
    duDraw();
}
function duDraw() {
    const D = DU;
    if (!D || D.busy)
        return;
    const k = D.k, pick = D.pick, to = D.to, list = dustList(k), m = document.getElementById('kvDuM');
    for (const c of [...pick])
        if (!list.some(x => x.ccy === c))
            pick.delete(c);
    const usd = (v) => v > 0 && v < 0.01 ? '<0,01\u00a0USDT' : U(v, 2);
    const all = list.length && pick.size === list.length, sum = list.filter(x => pick.has(x.ccy)).reduce((a, x) => a + (+x.usd || 0), 0);
    const top = m.querySelector('.dlist')?.scrollTop || 0;
    if (!setH(m, list.length ? `<div class="dsh">
      <div class="dhd">${xEnd(DUST.find(x => x[0] === k)[1])}<b>${XEND[DUST.find(x => x[0] === k)[1]][0]} · küçük bakiyeler</b></div>
      <div class="xlab">Neye çevrilsin</div><div class="seg dto">${DU_TO[k].map(([c, n]) => `<button type="button" data-to="${c}" class="${to === c ? 'on' : ''}"><b>${n}</b></button>`).join('')}</div>
      <div class="dtop"><span>${list.length} coin · ${usd(list.reduce((a, x) => a + (+x.usd || 0), 0))}</span><button class="dall" type="button">${all ? 'Hiçbiri' : 'Tümünü seç'}</button></div>
      <div class="dlist">${list.map(x => `<button type="button" class="drow${pick.has(x.ccy) ? ' on' : ''}" data-dc="${x.ccy}"><span class="dck">${ic('i-check')}</span><b>${String(x.sym || x.ccy).replace(/</g, '&lt;')}</b><small>${nf(+x.amt, +x.amt >= 1 ? 2 : 6)}</small><em>${usd(+x.usd)}</em></button>`).join('')}</div>
      ${pick.size > DUST_MAX ? `<div class="warn">${ic('i-info')}<div>Tek seferde en fazla <b>${DUST_MAX}</b> coin çevrilir. <b>${pick.size}</b> seçtin: ilk ${DUST_MAX} tanesi şimdi, kalan <b>${pick.size - DUST_MAX}</b> tanesi için bir kez daha dokun.</div></div>` : ''}
      <p class="hint">${k === 'm' ? 'Simya\'nın tokenleri ve ana coinler (SOL, USDT, USDC, BTC) listede yoktur; dokunulmaz. BTC, Solana üzerindeki sarılı BTC\'dir (cbBTC).' : 'Botun elindeki coinler ve nakit listede yoktur; dokunulmaz.'} Borsanın en az çevirme tutarının altındaki çok küçük artıklar çevrilemeyebilir; sonuç aşağıda yazar.</p>
      <button class="btn primary xgo" id="dGo" ${pick.size ? '' : 'disabled'}>${ic('i-refresh')}${Math.min(pick.size, DUST_MAX)} coini ${(DU_TO[k].find(x => x[0] === to) || [to, to])[1]}'ye çevir · ${usd(sum)}</button></div>`
        : `<div class="empty">${ic('i-check')}<div>Çevrilecek küçük bakiye yok</div></div>`))
        return;
    const t = m, dl = t.querySelector('.dlist');
    if (dl)
        dl.scrollTop = top;
    t.querySelectorAll('[data-dc]').forEach(b => b.onclick = () => { const c = b.dataset.dc; pick.has(c) ? pick.delete(c) : pick.add(c); duDraw(); });
    t.querySelectorAll('[data-to]').forEach(b => b.onclick = () => { D.to = b.dataset.to; localStore('masal_dust_to_' + k, D.to); duDraw(); });
    const da = t.querySelector('.dall');
    if (da)
        da.onclick = () => { if (all)
            pick.clear();
        else
            list.forEach(x => pick.add(x.ccy)); duDraw(); };
    const go = document.getElementById('dGo');
    if (go)
        go.onclick = async () => {
            if (!token) {
                toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
                return;
            }
            const ccys = list.map(x => x.ccy).filter(c => pick.has(c)).slice(0, DUST_MAX);
            go.disabled = true;
            D.busy = true;
            const req = { id: 'd' + Date.now().toString(36), ts: Date.now(), ex: k, ccys, to };
            const ok = await cloudPatch(o => { o.dust = [...(o.dust || []).filter((r) => r.id !== req.id && Date.now() - (r.ts || 0) < 3600000), req]; }, 'Küçük bakiye çevirme: ' + k);
            D.busy = false;
            if (ok) {
                if (DU === D) {
                    DU = null;
                    setH(m, '');
                }
                renderXfer();
                toast(`${ccys.length} coin ${to}'ye çevriliyor; sonuç birkaç saniyede Kasalar'da görünür`);
            }
            else {
                go.disabled = false;
                toast('İstek gönderilemedi, tekrar dene', patchWhy());
            }
        };
}
let USDTTRY = 0, xfId = '';
function xGlobalIc(X) {
    if (X?.g_fund == null && X?.g_trade == null)
        return ['', ''];
    const c = (v) => Math.max(0, Math.round((+v || 0) * 100)), on = (k) => { const d = dnR(k); return +d?.funded > 0 || +d?.equity > 0; }, G = S?.gspotr;
    const fAll = c(X.g_fund_all != null ? X.g_fund_all : (+X.g_fund || 0) + (+X.g_res || 0)), tr = c(X.g_trade), tot = X.g_val != null ? c(X.g_val) : fAll + tr;
    let left = tot;
    const take = (v) => { const x = Math.min(left, Math.max(0, v)); left -= x; return x; };
    const send = take(Math.min(c(X.g_fund), fAll) + c(X.g_tfree)), pos = take(c(['k', 'h'].reduce((n, k) => n + (dnR(k)?.positions || []).reduce((a, p) => a + Math.max(0, (+p.margin || 0) + (+p.pnl || 0)), 0), 0))), coin = Math.max(0, tot - fAll - tr), spot = take(Math.min(c(X.g_res), fAll) + c(G?.phys) + (coin > 50 ? coin : 0)), kept = take(fAll - Math.min(c(X.g_fund), fAll) - Math.min(c(X.g_res), fAll)), dk = on('k'), dh = on('h'), desk = dk || dh;
    const row = (cl, lb, v, why) => `<div class="kmd xgk"><span><i class="${cl}"></i><span>${lb}</span><small>${why}</small></span><b>${U(v / 100, 2)}</b></div>`;
    return [U(tot / 100, 2), `${pos ? row('c', 'İşlemde', pos, 'Açık işlemlerde duruyor') : ''}
    ${desk ? row('t', 'Masada', left, dk && dh ? 'Atılım ve Hisse\'de boşta bekliyor' : dh ? 'Hisse\'de boşta bekliyor' : 'Atılım\'da boşta bekliyor') : left >= 50 ? row('t', 'Diğer', left, 'Masalara ait olmayan para') : ''}
    ${spot ? row('t', 'Global spot', spot, 'Global spot masasının parası') : ''}
    ${kept ? row('c', 'Ayrılmış', kept, 'Simya payı ya da yoldaki aktarım') : ''}
    ${row('f', 'Boşta', send, send ? 'Simya, OKX TR ya da KASA\'ya gönderebilirsin' : 'Şu an gönderilecek para yok')}`];
}
const KDEST = { k2g: ['OKX Global', 'g'], k2tr: ['OKX TR', 'tr'] };
function openKasaSend(dir, pre) {
    const X = S?.xfer || {}, [nm, dk] = KDEST[dir], addr = String(X.dep?.[dk] || '');
    if (!/^0x[0-9a-fA-F]{40}$/.test(addr)) {
        toast('Adres henüz gelmedi; şifreyle hesabı açıp birkaç saniye sonra tekrar dene');
        return;
    }
    const m = kvForm(), have = +(X.kasa?.usd || 0), eth = +(X.kasa?.eth || 0), sh = addr.slice(0, 6) + '…' + addr.slice(-4);
    const draw = () => {
        const a = document.getElementById('kAmt')?.value || (pre != null && pre > 0 ? String(Math.floor(pre * 100) / 100) : have ? String(Math.floor(have * 100) / 100) : '');
        const link = `trust://send?asset=c10042221_t0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9&address=${addr}${+a ? `&amount=${+a}` : ''}`;
        setH(m, `<div class="xfs">
      <p class="xnote">KASA'nın anahtarı güvenlik için sistemde yok; gönderimi <b>Trust Wallet'ta sen onaylarsın</b>. Tutar ve adres hazır gelir.</p>
      <div class="xlab">Tutar</div><div class="xamt"><input id="kAmt" type="number" inputmode="decimal" min="1" step="1" value="${a}"><span>USDT</span></div>
      <div class="xq">${[5, 10, 25, 50].map(v => `<button data-kq="${v}"${v > have ? ' class="off"' : ''}>${v}</button>`).join('')}<button class="xall" data-kq="${Math.floor(have * 100) / 100}"${have ? '' : ' disabled'}>Tümü<small>${U(have, 2)}</small></button></div>
      <div class="xinfo">
        <div>${ic(dir === 'k2tr' ? 'i-bank' : 'i-globe')}<span>Nereye</span><b>${nm}</b></div>
        <div>${ic('i-lock')}<span>Adres</span><b>${sh} <button class="xcp" type="button" data-cp="${addr}">${ic('i-copy')}Kopyala</button></b></div>
        <div>${ic('i-globe')}<span>Ağ</span><b>Arbitrum One · USDT</b></div>
        <div>${ic('i-shield')}<span>Ücret</span><b>${+X.kasa?.gas > 0 ? '≈ ' + feU(+X.kasa.gas) : '~0,01 USDT'} ETH${eth < 0.00005 ? ' · <span class="dn">ETH yok!</span>' : ''}</b></div>
        <div>${ic('i-info')}<span>Önce</span><b>Trust Wallet'ta üstte KASA seçili olsun</b></div>
      </div>
      <a class="btn primary xgo" href="${link}" target="_blank" rel="noopener">${ic('i-out')}Trust Wallet'ta gönderimi aç</a>
      <p class="hint">Açılmazsa: Trust Wallet → KASA → USDT (Arbitrum) → Gönder → adres defterinden ${nm} ARB. Ulaşınca Kasalar'da görünür.</p></div>`);
        const inp = document.getElementById('kAmt'), base = link.replace(/&amount=[^&]*/, '');
        inp.oninput = () => { const v = +inp.value; m.querySelector('a.xgo').href = base + (v > 0 ? `&amount=${v}` : ''); };
        m.querySelectorAll('[data-kq]').forEach(b => b.onclick = () => { inp.value = b.dataset.kq; inp.oninput(null); });
        m.querySelectorAll('[data-cp]').forEach(b => b.onclick = async () => { try {
            await navigator.clipboard.writeText(b.dataset.cp);
            toast('Adres kopyalandı');
        }
        catch (e) {
            toast(b.dataset.cp);
        } });
    };
    setH(m, '');
    draw();
}
function openExt(url) {
    {
        const id = S?.xfer?.g_uid;
        if (id && /tr\.okx\.com\/balance\/withdrawal/.test(url))
            try {
                navigator.clipboard?.writeText(String(id));
            }
            catch (e) { }
    }
    if (/Android/i.test(navigator.userAgent)) {
        const u = new URL(url);
        location.href = `intent://${u.host}${u.pathname}${u.search}#Intent;scheme=https;package=com.android.chrome;S.browser_fallback_url=${encodeURIComponent(url)};end`;
        return;
    }
    if (!window.open(url, '_blank', 'noopener'))
        location.href = url;
}
document.addEventListener('click', e => { const a = e.target.closest?.('a[data-ext]'); if (!a)
    return; e.preventDefault(); openExt(a.href); });
function xPending(dir) {
    const X = S?.xfer;
    const j = (X?.jobs || []).find((j) => j.dir === dir && !['done', 'failed'].includes(j.stage) && Date.now() - (+j.ts || 0) < 3 * 3600_000);
    if (j) {
        toast(`Bekleyen bir ${xjName(j).replace(/<[^>]+>/g, '')} aktarımı var (${U(+j.amt || 0, 2)}). Önce o bitsin; Aktarımlar'dan takip et.`);
        return true;
    }
    return false;
}
function openXfer(dir, keep = false) {
    const X = S?.xfer || {}, [f, t] = XDIR[dir], tx = kvForm(), r = +(X.usdtry || USDTTRY || 0);
    if (!keep)
        xfId = 'x' + Date.now().toString(36);
    if (XF_BOT == null || XF_BOT_DIR !== dir) {
        XF_BOT = !!(((orig || S?.settings)?.xfer) || {}).use_bot;
        XF_BOT_DIR = dir;
    }
    const useBot = XF_BOT, canBot = f === 'tr';
    const maxOf = () => {
        let v = null;
        if (f === 'g' && X.g_fund != null)
            v = Math.max(0, +X.g_fund + Math.max(0, +X.g_tfree || 0) + kvPullAmt() - (t === 'tr' ? 0 : t === 'k' ? kvKeep() : 0.1));
        else if (f === 'tr' && r && X.free_tl != null)
            v = Math.max(0, (+X.free_tl + (useBot ? Math.max(0, +S?.strategies?.live?.cash || 0) : 0)) / r * 0.99);
        if (v != null)
            v = Math.min(v, Math.max(0, (+X.daily_max || 10000) - (+X.day_sum || 0)));
        return v == null ? null : Math.floor(v * 100) / 100;
    };
    const mx = maxOf();
    const time_ = t === 'k' ? 'Birkaç dakika' : 'Birkaç saniye – birkaç dakika';
    const draw = () => {
        const cur = document.getElementById('xfAmt')?.value || '';
        if (!setH(tx, `<div class="xfs">
      <div class="xlab">Tutar</div>
      <div class="xamt"><input id="xfAmt" type="number" inputmode="decimal" min="1" step="1" placeholder="0"><span>USDT</span></div>
      <div class="xeq" id="xfEq">&nbsp;</div>
      <div class="xq">${[5, 10, 25, 50].map(v => `<button data-q="${v}"${mx != null && v > mx ? ' class="off"' : ''}>${v}</button>`).join('')}<button class="xall" data-q="${mx ?? ''}"${mx ? '' : ' disabled'}>Tümü<small>${mx != null ? U(mx, 2) : '—'}</small></button></div>
      <div class="xinfo">
        <div id="xfFee" class="xfee">${kvFeeH(f, t, 0)}</div>
        <div>${ic('i-clock')}<span>Süre</span><b>${time_}</b></div>
        <div>${ic('i-flag')}<span>Günlük sınır</span><b>${nf(X.day_sum || 0, 0)} / ${U(X.daily_max || 10000, 0)}</b></div>
        ${dir === 'g2tr' ? `<div>${ic('i-info')}<span>Varınca</span><b>TL'ye çevrilip Nakit'e konur</b></div>` : ''}
        ${t === 'k' ? `<div>${ic('i-lock')}<span>Adres</span><b>0x0113…7db7 (sabit)</b></div>` : ''}
      </div>
      ${canBot ? `<div class="xbot">${swRow('xfBot', useBot, 'Masaların parasını da kullan', useBot ? 'Boş para yetmezse Spot botunun nakdinden; botun bütçesi o kadar düşer' : 'Yalnız boştaki para gider; masaların parasına dokunulmaz')}</div>` : ''}
      <button class="btn primary xgo" id="xfGo">${ic('i-out')}Gönder</button></div>`))
            return;
        tx.querySelectorAll('[data-q]').forEach(b => b.onclick = () => { document.getElementById('xfAmt').value = b.dataset.q; upd(); });
        const inp = document.getElementById('xfAmt'), upd = () => { document.getElementById('xfEq').innerHTML = r && +inp.value ? '≈ ' + tl(+inp.value * r, 0) : '&nbsp;'; document.getElementById('xfFee').innerHTML = kvFeeH(f, t, +inp.value || 0); };
        inp.oninput = upd;
        if (cur) {
            inp.value = cur;
            upd();
        }
        document.getElementById('xfGo').onclick = () => sendXfer(dir);
        const sw = document.getElementById('xfBot');
        if (sw)
            sw.onclick = () => { XF_BOT = !XF_BOT; openXfer(dir, true); };
    };
    if (!keep)
        setH(tx, '');
    draw();
}
function openGsBack(keep = false) {
    const G = S?.gspotr, max = Math.floor(Math.max(0, +G?.cash || 0) * 100) / 100, cur = gsBudget();
    const m = document.getElementById('kvGsM'), old = keep ? document.getElementById('gbAmt')?.value || '' : '';
    if (!setH(m, `<div class="xfs">
      <div class="xroute"><div>${xEnd('gs')}<b>Global spot</b><small>boşta ${U(max, 2)}</small></div><span class="xar">${ic('i-chev')}</span><div>${xEnd('g')}<b>OKX Global</b><small>Fon · boşta</small></div></div>
      <div class="xlab">Tutar</div>
      <div class="xamt"><input id="gbAmt" type="number" inputmode="decimal" min="1" step="1" placeholder="0"><span>USDT</span></div>
      <div class="xq">${[5, 10, 20, 50].map(n => `<button data-gq="${n}"${n > max ? ' class="off"' : ''}>${n}</button>`).join('')}<button class="xall" data-gq="${max}"${max >= 1 ? '' : ' disabled'}>Tümü<small>${U(max, 2)}</small></button></div>
      <div class="xinfo">
        <div>${ic('i-globe')}<span>Global spot bütçesi</span><b id="gbB">${U(cur, 0)} → ${U(cur, 0)}</b></div>
        <div>${ic('i-shield')}<span>Ücret</span><b>Ücretsiz · hesap içi</b></div>
        <div>${ic('i-clock')}<span>Süre</span><b>Birkaç saniye</b></div>
      </div>
      <p class="hint" style="margin:8px 2px 0">Yalnız Global spot'un boştaki parası geri gelir; elindeki coinlere dokunulmaz. Para Fon'da boşa çıkınca Kasalar'da <b>OKX Global → KASA</b> ile çekebilirsin.</p>
      <button class="btn primary xgo" id="gbGo">${ic('i-out')}Geri al</button></div>`))
        return;
    const inp = document.getElementById('gbAmt'), upd = () => { document.getElementById('gbB').textContent = `${U(cur, 0)} → ${U(Math.max(0, cur - (+inp.value || 0)), 0)}`; };
    inp.oninput = upd;
    if (old) {
        inp.value = old;
        upd();
    }
    m.querySelectorAll('[data-gq]').forEach(b => b.onclick = () => { inp.value = b.dataset.gq; upd(); });
    document.getElementById('gbGo').onclick = async () => {
        const amt = Math.floor((+inp.value || 0) * 100) / 100;
        if (!(amt >= 1)) {
            toast('Tutarı yaz (en az 1 USDT)');
            return;
        }
        if (amt > max + 0.005) {
            toast(max < 1 ? 'Global spot\'un boşta parası yok (coinlerde)' : `En fazla ${U(max, 2)} geri alınabilir`);
            return;
        }
        if (!token) {
            toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
            return;
        }
        const b = document.getElementById('gbGo');
        b.disabled = true;
        const ok = await cloudPatch(o => { const g = o.gspot = o.gspot || {}; g.budget = Math.max(0, Math.round((gsBudget() - amt) * 100) / 100); splitFold(g, 'gs'); }, 'Global spot bütçesi');
        if (ok) {
            KV_GS = false;
            setH(m, '');
            renderXfer();
            fastWatch();
            toast(`${U(amt, 2)} Global spot'tan Fon'a geri alınıyor; birkaç saniyede boşta görünür`);
        }
        else {
            b.disabled = false;
            toast('Yapılamadı, tekrar dene', patchWhy());
        }
    };
}
let XF_BOT = null, XF_BOT_DIR = '';
async function cancelXfer(id, btn) {
    if (!token) {
        toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
        return;
    }
    if (btn) {
        btn.disabled = true;
        btn.textContent = '…';
    }
    const ok = await cloudPatch((o) => { o.xfer_cancel = [...(o.xfer_cancel || []).filter((x) => x !== id).slice(-20), id]; }, 'Aktarım iptali: ' + id);
    if (ok)
        toast('İptal isteği gönderildi; henüz yola çıkmadıysa durur');
    else {
        toast('İptal gönderilemedi', patchWhy());
        if (btn) {
            btn.disabled = false;
            btn.textContent = 'İptal';
        }
    }
}
async function sendXfer(dir) {
    fastWatch();
    if (xPending(dir))
        return;
    const amt = Math.round((+document.getElementById('xfAmt')?.value || 0) * 100) / 100;
    if (!(amt >= 1)) {
        toast('Tutarı yaz (en az 1 USDT)');
        return;
    }
    {
        const X = S?.xfer || {};
        const gMax = X.g_fund == null ? null : +X.g_fund + Math.max(0, +X.g_tfree || 0) + kvPullAmt() - (dir === 'g2k' ? kvKeep() - 0.1 : 0);
        if (dir.startsWith('g') && gMax != null && amt > gMax + (dir === 'g2k' ? 0 : 0.005)) {
            toast(gMax < 1 ? `OKX Global'de boşta gönderilecek para yok` : `OKX Global'den en fazla ${U(gMax, 2)} gönderilebilir${kvPull() ? ' (açık işlemlerin parası hariç)' : ' (masaların parası hariç)'}`);
            return;
        }
        if (dir.startsWith('tr') && X.free_tl != null) {
            const r = +(X.usdtry || USDTTRY || 0), tMax = r ? (+X.free_tl + (XF_BOT ? Math.max(0, +S?.strategies?.live?.cash || 0) : 0)) / r : null;
            if (tMax != null && amt > tMax + 0.005) {
                toast(tMax < 1 ? `OKX TR'de boşta gönderilecek para yok${XF_BOT ? '' : '. Botun parasını kullanmak için alttaki düğmeyi aç'}` : `OKX TR'den en fazla ${U(tMax, 2)} gönderilebilir`);
                return;
            }
        }
        if (dir.startsWith('g') && X.g_fund == null && X.g_val != null && amt > +X.g_val) {
            toast(`OKX Global'de ~${U(+X.g_val, 2)} var; daha fazlası gönderilemez`);
            return;
        }
    }
    if (!token) {
        toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
        return;
    }
    const btn = document.getElementById('xfGo');
    if (btn?.disabled)
        return;
    if (btn) {
        btn.disabled = true;
        btn.lastChild.textContent = 'Gönderiliyor…';
    }
    const key = KV_KEY, req = { id: xfId, ts: Date.now(), dir, amt, src: (dir.startsWith('tr') ? XF_BOT : kvPull() === 'g') ? 'bot' : 'bos', ...(dir.startsWith('g') && /^[kh]$/.test(kvPull()) ? { desk: kvPull() } : {}) };
    const ok = await cloudPatch((o) => { const l = o.xfer_req || []; if (!l.some(r => r.id === req.id))
        o.xfer_req = [...l.filter(r => Date.now() - (r.ts || 0) < 3600000), req]; }, 'Uygulamadan aktarım: ' + dir + ' ' + amt + ' USDT');
    if (ok) {
        KV_PULL = '';
        if (KV_KEY === key)
            kvFormShut();
        renderXfer();
        toast(`${xName(dir)}: ${nf(amt, 2)} USDT isteği gönderildi; bot birkaç saniye içinde başlar.`);
    }
    else {
        toast('İstek gönderilemedi, tekrar dene', patchWhy());
        if (btn) {
            btn.disabled = false;
            btn.lastChild.textContent = 'Gönder';
        }
    }
}
let CD = null;
const CQ = ['TRY', 'USDT', 'USDC', 'EUR'], CBAR = [['15m', '15 dk'], ['1H', '1 sa'], ['4H', '4 sa'], ['1D', '1 gün']];
function openCoin(inst, x = 'tr', mk, info, act) {
    if (CD)
        clearTimeout(CD.t);
    const [base, q0] = String(inst).split('-');
    CD = { base, q: x === 'tr' ? (q0 || 'USDT') : 'USDT', bar: x === 'tr' ? '1H' : '15m', t: null, x, mk, info, act };
    const q = document.getElementById('qsh');
    q.dataset.n = '';
    qHead('i-chart', 'Kapat');
    document.getElementById('qTitle').textContent = base + (x === 'g' ? ' · Global' : x === 'sw' ? ' · Futures' : '');
    document.getElementById('qText').innerHTML = `<div class="cdv" id="cdv">${skChart()}</div>`;
    q.hidden = false;
    drawCoin();
    const me = CD, tick = () => { if (CD !== me)
        return; if (q.hidden) {
        CD = null;
        return;
    } if (!document.hidden)
        drawCoin(true); me.t = setTimeout(tick, 5000); };
    me.t = setTimeout(tick, 5000);
}
async function drawCoin(live = false) {
    if (!CD)
        return;
    const { base, q, bar } = CD, X = CD.x || 'tr', inst = `${base}-${q}` + (X === 'sw' ? '-SWAP' : ''), host = X === 'tr' ? 'tr.okx.com' : 'www.okx.com', box = document.getElementById('cdv');
    if (!box)
        return;
    try {
        const [tk, cd] = await Promise.all([
            tfetch(`https://${host}/api/v5/market/ticker?instId=${inst}`, { cache: 'no-store' }, 6000).then(r => r.json()),
            live ? Promise.resolve(null) : tfetch(`https://${host}/api/v5/market/candles?instId=${inst}&bar=${bar}&limit=120`, { cache: 'no-store' }, 6000).then(r => r.json())
        ]);
        if (!CD || CD.base !== base || CD.q !== q || CD.bar !== bar)
            return;
        const t = tk?.data?.[0];
        if (!live) {
            CD.rows = (cd?.data || []).slice(0, 80).map((r) => [+r[0], +r[1], +r[2], +r[3], +r[4], +r[5]]).reverse();
            {
                const h = CQ.filter(x => LP[base + '-' + x]);
                CD.has = new Set(h.length ? h : CQ);
            }
        }
        const rows = CD.rows || [], has = CD.has || new Set(CQ);
        if (t && rows.length) {
            const r = rows[rows.length - 1], v = +t.last;
            r[4] = v;
            r[2] = Math.max(r[2], v);
            r[3] = Math.min(r[3], v);
        }
        const QP = X === 'tr' ? `<div class="qpair">${CQ.map(x => `<button data-cq="${x}" class="${x === q ? 'on' : ''}" ${has.has(x) ? '' : 'disabled'}>${x}</button>`).join('')}</div>` : '';
        if (!t && X !== 'tr') {
            box.innerHTML = `<div class="empty">${ic('i-info')}<div>${inst} OKX Global'de bulunamadı</div></div>${cdActH()}`;
            cdActB();
            return;
        }
        if (!t) {
            box.innerHTML = `<div class="qpair">${CQ.map(x => `<button data-cq="${x}" class="${x === q ? 'on' : ''}" ${has.has(x) ? '' : 'disabled'}>${x}</button>`).join('')}</div><div class="empty">${ic('i-info')}<div>${inst} paritesi OKX TR'de yok</div></div>${cdActH()}`;
            bindCoin();
            cdActB();
            return;
        }
        const VOL = X === 'sw' ? (+t.volCcy24h || 0) * (+t.last || 0) : +t.volCcy24h, last = +t.last, open = +t.sodUtc8 || +t.open24h, ch = open ? (last / open - 1) * 100 : 0, dec = last >= 100 ? 2 : last >= 1 ? 4 : Math.min(8, 2 - Math.floor(Math.log10(last || 1)));
        const L = S?.strategies?.live, pos = (L?.positions || []).find((p) => p.inst.split('-')[0] === base), coin = (L?.coins || []).find((c) => c.inst.split('-')[0] === base);
        box.innerHTML = `${QP}
      <div class="cdp"><b>${nf(last, dec)} <small>${q}</small></b><span class="${cls(ch)}">${ch >= 0 ? '+' : ''}${nf(ch, 2)}% · 24 sa</span></div>
      <div class="cdk"><div><span>En yüksek</span><b>${nf(+t.high24h, dec)}</b></div><div><span>En düşük</span><b>${nf(+t.low24h, dec)}</b></div><div><span>Hacim · ${q}</span><b>${VOL >= 1e6 ? nf(VOL / 1e6, 1) + ' Mn' : VOL >= 1e3 ? nf(VOL / 1e3, 1) + ' B' : nf(VOL, 0)}</b></div></div>
      ${coinSvg(rows, CD.mk)}
      <div class="qpair sm">${CBAR.map(([b, l]) => `<button data-cb="${b}" class="${b === bar ? 'on' : ''}">${l}</button>`).join('')}</div>
      ${CD.info ? `<div class="cdb">${CD.info.map(([k, v]) => `<div>${ic('i-coins')}<span>${k}</span><b>${v}</b></div>`).join('')}</div>` : ''}
      ${X === 'tr' && pos ? `<div class="cdb"><div>${ic('i-coins')}<span>Botta</span><b>${pos.lots || 1} kademe · ${tl(pos.cost || 0, 0)} · ${sgn(pos.pnl || 0)} TL</b></div><div>${ic('i-pnl')}<span>Ortalama alış</span><b>${tl(pos.avg || 0, dec)}</b></div></div>` : ''}
      ${X === 'tr' && coin ? `<div class="cdb"><div>${ic('i-chart')}<span>Bu coinden toplam</span><b class="${cls(coin.realized)}">${sgn(coin.realized)} TL · ${coin.sells} satış</b></div></div>` : ''}
      <div class="cdn">Canlı · 5 sn'de bir · ${X === 'tr' ? 'OKX TR' : X === 'sw' ? 'OKX Global futures' : 'OKX Global'}</div>
      ${cdActH()}`;
        cdActB();
        bindCoin();
    }
    catch (e) {
        if (!live) {
            box.innerHTML = `<div class="empty">${ic('i-info')}<div>Grafik verisi alınamadı</div></div>${cdActH()}`;
            cdActB();
        }
    }
}
const cdActH = () => CD?.act ? `<button class="btn primary xgo" type="button" id="cdAct">${ic('i-buy')}${CD.act[0]}</button>` : '';
function cdActB() { const a = document.getElementById('cdAct'); if (a && CD?.act) {
    const f = CD.act[1];
    a.onclick = () => { clearTimeout(CD?.t); CD = null; f(); };
} }
function bindCoin() {
    document.querySelectorAll('#cdv [data-cq]').forEach(b => b.onclick = () => { if (CD && !b.disabled) {
        CD.q = b.dataset.cq;
        drawCoin();
    } });
    document.querySelectorAll('#cdv [data-cb]').forEach(b => b.onclick = () => { if (CD) {
        CD.bar = b.dataset.cb;
        drawCoin();
    } });
}
function coinSvg(rows, mk = []) {
    if (rows.length < 2)
        return '';
    const rh = Math.max(...rows.map(r => r[2])), rl = Math.min(...rows.map(r => r[3])), rs = (rh - rl) || rh * .01 || 1;
    const mv = (mk || []).map(m => m[0]).filter(v => v > 0 && isFinite(v) && v <= rh + rs * 1.5 && v >= rl - rs * 1.5);
    const W = 340, H = 170, VH = 26, PW = W - 44, n = rows.length, hi = Math.max(rh, ...mv), lo = Math.min(rl, ...mv), sp = (hi - lo) || 1, vmax = Math.max(...rows.map(r => r[5])) || 1;
    const cw = PW / n, y = (v) => 4 + (hi - v) / sp * (H - VH - 12), dec = hi >= 10000 ? 1 : hi >= 100 ? 2 : hi >= 1 ? 4 : Math.min(8, 3 - Math.floor(Math.log10(hi || 1)));
    let g = '';
    const ly0 = y(rows[n - 1][4]);
    for (let k = 0; k <= 3; k++) {
        const v = lo + sp * k / 3, yy = y(v);
        if (Math.abs(yy - ly0) < 11) {
            g += `<line x1="0" x2="${PW}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}" class="gl"/>`;
            continue;
        }
        g += `<line x1="0" x2="${PW}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}" class="gl"/><text x="${PW + 4}" y="${(yy + 3).toFixed(1)}" class="gt">${nf(v, dec)}</text>`;
    }
    const c = rows.map((r, i) => {
        const [, o, h, l, cl, v] = r, up = cl >= o, x = i * cw + cw / 2, bw = Math.max(1.2, cw * .62), t = y(Math.max(o, cl)), bh = Math.max(1, Math.abs(y(o) - y(cl))), col = up ? '#178A5B' : '#C9473F', vh = v / vmax * VH;
        return `<line x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${y(h).toFixed(1)}" y2="${y(l).toFixed(1)}" stroke="${col}" stroke-width="1"/><rect x="${(x - bw / 2).toFixed(1)}" y="${t.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" fill="${col}" rx=".6"/><rect x="${(x - bw / 2).toFixed(1)}" y="${(H - vh).toFixed(1)}" width="${bw.toFixed(1)}" height="${vh.toFixed(1)}" fill="${col}" opacity=".25"/>`;
    }).join('');
    const last = rows[n - 1][4], ly = y(last), lc = last >= rows[n - 1][1] ? '#178A5B' : '#C9473F';
    const mm = (mk || []).filter(m => m[0] > 0 && isFinite(m[0])).map(([v, l, col], i) => {
        const out = v > hi ? '↑' : v < lo ? '↓' : '', yy = Math.max(4, Math.min(H - VH - 8, y(v))).toFixed(1), tx = 3 + i * 98;
        return `<line x1="0" x2="${PW}" y1="${yy}" y2="${yy}" stroke="${col}" stroke-dasharray="5 3" stroke-width="1"${out ? ' opacity=".5"' : ''}/><text x="${tx}" y="${(+yy + (+yy < 14 ? 10 : -3)).toFixed(1)}" class="gm" fill="${col}">${out}${l} ${nf(v, dec)}</text>`;
    }).join('');
    return `<svg class="cdc" viewBox="0 0 ${W} ${H}">${g}${c}${mm}<line x1="0" x2="${PW}" y1="${ly.toFixed(1)}" y2="${ly.toFixed(1)}" stroke="${lc}" stroke-dasharray="3 3" stroke-width=".8"/><rect x="${PW + 1}" y="${(ly - 7).toFixed(1)}" width="43" height="14" rx="3" fill="${lc}"/><text x="${PW + 4}" y="${(ly + 3.5).toFixed(1)}" class="gp">${nf(last, dec)}</text></svg>`;
}
document.addEventListener('click', e => {
    const el = e.target.closest('.row');
    if (!el || Date.now() - swJust < 400 || e.target.closest('button,a,.swb'))
        return;
    if (el.closest('.swr.open'))
        return;
    const c = el.querySelector('[data-coin]');
    if (!c)
        return;
    const pf = (v) => nf(v, v >= 100 ? 2 : v >= 1 ? 4 : Math.min(8, 2 - Math.floor(Math.log10(v || 1))));
    if (el.closest('#denv')) {
        const b = sym(c.dataset.coin), p = (dnR()?.positions || []).find((x) => x.sym === b);
        openCoin(c.dataset.coin, 'sw', p ? [[+p.entry, 'Giriş', '#3B6FD8'], [+p.stop, 'Stop', '#C9473F'], ...(p.tp != null ? [[+p.tp, 'Hedef', '#178A5B']] : [])] : [], p ? [['Pozisyon', `${p.side} ${p.lev || ''}x · teminat ${U(+p.margin || 0, 2)}`], ['Kâr/zarar', `${p.pnl < 0 ? '−' : '+'}${U(Math.abs(+p.pnl || 0), 2)}${pTL(+p.pnl || 0)}`]] : undefined, p ? ['Ekle', () => openDnAdd(b)] : undefined);
        return;
    }
    if (el.closest('#gspotBody')) {
        const gs = (orig || S?.settings)?.gspot || {}, G = S?.gspotr || S?.gspot;
        const p = ((G?.positions) || []).find((x) => x.inst === c.dataset.coin), tp = +(gs.lot_tp_pct ?? 3.5) / 100;
        openCoin(c.dataset.coin, 'g', p ? [[+p.avg, 'Alış ort.', '#3B6FD8'], [+p.avg * (1 + tp), 'Kâr al', '#178A5B']] : [], p ? [['Botta', `${p.lots || 1} kademe · maliyet ${U(+p.cost || 0, 2)}`], ['Kâr/zarar', `${p.pnl < 0 ? '−' : '+'}${U(Math.abs(+p.pnl || 0), 2)} · ort. ${pf(+p.avg || 0)}`]] : undefined);
        return;
    }
    openCoin(c.dataset.coin);
});
let VIEW = 'home';
let ovN = 0;
const VID = { home: 'homev', spot: 'mainv', gspot: 'gspotv', fut: 'denv', kasa: 'kasav', viop: 'denv', meme: 'memev' };
function mainShow(on) { document.getElementById('mainv').hidden = true; if (!on)
    document.getElementById(isGuest() ? 'homev' : VID[VIEW] || 'homev').hidden = false; }
function overlayView(on) {
    const n0 = ++ovN;
    setTimeout(fitGuard, 200);
    setTimeout(ofBar, 0);
    document.getElementById('deck').hidden = on;
    if (on)
        document.getElementById('ovw').hidden = true;
    else
        setTimeout(renderOverview, 0);
    for (const id of ['denv', 'kasav', 'homev', 'gspotv', 'memev'])
        document.getElementById(id).hidden = true;
    if (on)
        dnView('');
    if (!on)
        setTimeout(() => { if (n0 === ovN)
            showView(VIEW); }, 0);
}
function showView(v) {
    if (scrollY)
        scrollTo(0, 0);
    if (isGuest())
        v = 'home';
    if (v !== 'kasa' && VIEW === 'kasa')
        kvClose();
    VIEW = v;
    for (const id of new Set(Object.values(VID)))
        document.getElementById(id).hidden = id !== VID[v];
    dnView(v);
    document.querySelectorAll('#deck button').forEach(b => b.classList.toggle('on', b.dataset.v === v));
    if (S)
        render();
    navSave();
    ofBar();
}
document.querySelectorAll('#deck button').forEach(b => b.onclick = () => {
    if (isGuest()) {
        const r = document.querySelector(`#guestBody [data-gd="${b.dataset.v}"]`);
        (r || document.getElementById('guestv')).scrollIntoView({ block: r ? 'center' : 'start' });
        return;
    }
    OF_RET = false;
    showView(b.dataset.v);
});
document.addEventListener('click', e => { const b = e.target.closest?.('[data-sett]'); if (b)
    openSettingsTab(b.dataset.sett); });
function renderDeck() {
    if (!S || isGuest())
        return;
    jobWatch();
    deckTabs();
    renderOverview();
    if (VIEW === 'home' && !swDrag)
        renderHome();
    msDraw();
    if (typeof mmDraw === 'function')
        mmDraw();
}
let OV_ALL = NaN;
const isStk = (s) => typeof hsIsStock === 'function' && hsIsStock(String(s || ''));
const ledR = (k) => {
    const P = S?.pnl || {}, v = P[k], t = P[k === 'spot' ? 'trend_tr' : k === 'global' ? 'trend_gl' : ''];
    if (!(+t?.n > 0))
        return v && +v.n > 0 ? v : null;
    const f = (q) => (+v?.[q] || 0) + (+t[q] || 0);
    return { n: f('n'), win: f('win'), pnl: f('pnl') };
};
const sumPl = (a) => (a || []).reduce((t, p) => t + (+p.pnl || 0), 0);
function deskNet(k) {
    if (k === 'spot') {
        const x = S?.strategies?.live;
        if (!x || x.locked)
            return null;
        const L = ledR('spot'), eq = liveEquity(x);
        if (!L)
            return eq - spotBase(x);
        return +L.pnl + sumPl(x.positions) + spotMove(x);
    }
    if (k === 'global') {
        const G = liveG(S?.gspotr);
        return G ? +G.pnl || 0 : null;
    }
    if (k === 'fut' || k === 'hisse') {
        const R = liveF(S?.levr);
        if (!R)
            return null;
        const h = k === 'hisse', f = (s) => isStk(s) === h, L = ledR(k), any = ledR('fut') || ledR('hisse');
        const cs = (R.coins || []).filter((c) => f(String(c.inst || '').split('-')[0])), old = (R.coins || []).length ? cs.reduce((a, c) => a + (+c.realized || 0), 0) : sumPl((R.trades || []).filter((t) => f(t.sym)));
        return (any ? +L?.pnl || 0 : old) + sumPl((R.positions || []).filter((p) => f(p.sym)));
    }
    if (k === 'simya') {
        const M = typeof mmR === 'function' && !(typeof mmLocked === 'function' && mmLocked()) ? mmR() : null;
        if (!M)
            return null;
        const L = ledR('simya');
        return (L ? +L.pnl : (M.coins || []).reduce((a, c) => a + (+c.realized || 0), 0)) + (M.positions || []).reduce((a, p) => a + mmPl(p), 0);
    }
    if (k === 'trend') {
        const P = S?.pnl || {}, r = +(S?.xfer?.usdtry || USDTTRY || 0) || 0;
        return (+P.trend_gl?.pnl || 0) + (r ? (+P.trend_tr?.pnl || 0) / r : 0);
    }
    if (k === 'atilim' || k === 'ahis') {
        const D = dnR(k === 'ahis' ? 'h' : 'k');
        return D ? (+D.total || 0) + (+D.upl || 0) : null;
    }
    return null;
}
function allNet() {
    const sp = S?.strategies?.live, r = +(S?.xfer?.usdtry || USDTTRY || 0);
    return !sp || sp.locked || !r ? NaN : (deskNet('spot') || 0) / r + ['global', 'fut', 'hisse', 'simya', 'atilim', 'ahis'].reduce((a, k) => a + (deskNet(k) || 0), 0);
}
const oldNet = () => zc((deskNet('fut') || 0) + (deskNet('hisse') || 0));
const noteNum = (t) => ut(String(t).replace(/(\d)\.(\d)/g, '$1,$2')).replace(/%-(\d[\d.,]*)/g, '−%$1').replace(/%\+(\d[\d.,]*)/g, '+%$1');
function dkTxt(t) {
    t = String(t);
    if (t.includes('\n'))
        return t;
    const m = t.match(/^([+\-−]?[$€₺]?\s?\d[\d.,]*(?:\s?(?:bin|milyon|mn|K|M|B))?)[\s\u00a0]+(\S+)$/);
    return m ? dkNum(m[1]) + '\n' + m[2] : t + '\n\u00a0';
}
function dkNum(n) {
    const mm = n.match(/^([+\-−]?)([$€₺]?\s?)(\d[\d.,]*)$/);
    if (!mm)
        return n;
    const v = parseFloat(mm[3].replace(/\./g, '').replace(',', '.'));
    if (!isFinite(v))
        return n;
    const k = v >= 1e6 ? nf(v / 1e6, v >= 1e7 ? 0 : 1) + 'M' : v >= 1e4 ? nf(v / 1e3, v >= 1e5 ? 0 : 1) + 'B' : v >= 10 ? nf(v, 0) : mm[3];
    return mm[1] + mm[2] + k;
}
function deckTabs() {
    if (!S || isGuest())
        return;
    const X = S.xfer, sp = S.strategies?.live;
    const set = (id, t) => { t = dkTxt(t); const e = document.getElementById(id); if (e && e._t !== t) {
        e.textContent = t;
        e._t = t;
    } };
    const cp = (v, u) => { v = +v || 0; return nf(v, Math.abs(v) > 0.005 && Math.abs(v) < 10 ? 2 : 0) + ' ' + u; };
    if (sp?.locked) {
        set('dkSpot', 'kilitli');
        set('dkFut', 'kilitli');
        set('dkG', 'kilitli');
        set('dkKasa', 'kilitli');
        set('dkViop', 'kilitli');
        return;
    }
    if (sp && !sp.locked)
        set('dkSpot', cp(spotEmpty(sp) ? 0 : liveEquity(sp), 'TL'));
    OV_ALL = allNet();
    if (isFinite(OV_ALL)) {
        const e = document.getElementById('dkHome'), t = dkTxt(sgnU(OV_ALL));
        if (e && e._t !== t) {
            e.textContent = t;
            e._t = t;
            e.parentElement.classList.toggle('dneg', OV_ALL < 0);
            e.parentElement.classList.toggle('dpos', OV_ALL > 0);
        }
    }
    for (const k of ['k', 'h']) {
        const r = dnR(k);
        set(k === 'h' ? 'dkViop' : 'dkFut', dnBusy(r) ? cp(+r.equity || 0, 'USDT') : dnSt(k)[0].toLocaleLowerCase('tr').replace(' ', '\n'));
    }
    {
        const G2 = liveG(S.gspotr), P2 = S.gspot, gs2 = (S?.settings?.gspot) || {};
        set('dkG', gs2.on === false && !G2 ? 'kapalı' : G2 ? cp(Math.max(0, gReal(G2)), 'USDT') : P2 ? 'hazır\ndeğil' : '—');
    }
    if (X) {
        const a = [X.tr_total, X.g_val, X.kasa?.usd];
        if (a.every((v) => v != null))
            set('dkKasa', cp(a.reduce((x, y) => x + y, 0) + Math.max(0, kvData().m.tot || 0), 'USDT'));
    }
}
document.addEventListener('click', e => { const b = e.target.closest?.('[data-goto]'); if (b)
    showView(b.dataset.goto); });
function kvGo(f, t) { kvClose(); KV_FROM = f; KV_TO = t; showView('kasa'); setTimeout(() => { const p = document.querySelector('#kasav .kvx'); if (p)
    p.scrollIntoView({ block: 'start', behavior: 'auto' }); }, 60); }
document.addEventListener('click', e => { const b = e.target.closest?.('[data-kvgo]'); if (!b)
    return; const [f, t] = String(b.dataset.kvgo).split('>'); kvGo(f, t); });
const NOPEN = new Set(), NSEL = 'main:not(#mainv,#gspotv,#denv,#memev) .mnote,main:not(#setv,#mainv,#gspotv,#denv,#memev,#kasav) .hint,main .catt .car small,main .warn>div,main #nowSec p,main:not(#mainv,#gspotv) .xw';
const noteKey = (e) => (e.textContent || '').trim().slice(0, 40);
function noteWrap() {
    document.querySelectorAll(NSEL).forEach(e => {
        if (e.dataset.nw || e.dataset.tam || e.querySelector('button,a,input,.ncl'))
            return;
        const t = (e.textContent || '').trim();
        if (t.length < 64)
            return;
        e._o = e.innerHTML;
        e.dataset.nw = '1';
        const sp = document.createElement('span');
        sp.className = 'ncl';
        while (e.firstChild)
            sp.appendChild(e.firstChild);
        e.appendChild(sp);
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'ni';
        b.setAttribute('aria-label', 'Ayrıntı');
        b.textContent = 'i';
        e.appendChild(b);
        e.classList.add('nwr');
        if (NOPEN.has(noteKey(e)))
            e.classList.add('nopen');
    });
}
document.addEventListener('click', e => {
    const b = e.target.closest?.('.nwr');
    if (!b)
        return;
    if (e.target.closest('button:not(.ni),a,input'))
        return;
    const k = noteKey(b);
    if (b.classList.toggle('nopen'))
        NOPEN.add(k);
    else
        NOPEN.delete(k);
});
function keepUp(fn, o) {
    let t = 0, d = false;
    const mo = new MutationObserver(() => {
        if (t) {
            d = true;
            return;
        }
        fn();
        mo.takeRecords();
        t = requestAnimationFrame(() => { t = 0; if (d) {
            d = false;
            fn();
            mo.takeRecords();
        } });
    });
    mo.observe(document.body, o);
}
keepUp(noteWrap, { childList: true, subtree: true });
let OV_CUR = localStore('masal-ovcur') || 'usd', OV_HIDE = localStore('masal-ovhide') === '1';
document.addEventListener('click', e => {
    const t = e.target.closest?.('[data-ovc],[data-ovh]');
    if (!t)
        return;
    if (t.dataset.ovc) {
        OV_CUR = t.dataset.ovc;
        localStore('masal-ovcur', OV_CUR);
    }
    else {
        OV_HIDE = !OV_HIDE;
        localStore('masal-ovhide', OV_HIDE ? '1' : '0');
    }
    renderOverview();
});
function kiyH(cv, hide, isTl) {
    const K = S?.kiyas;
    if (!K || !K.t0)
        return '';
    const f = (v) => hide ? '••••' : (Math.abs(v) < 0.005 ? '' : v > 0 ? '+' : '−') + cv(Math.abs(v), isTl ? 0 : undefined), c = (v) => hide ? '' : cls(Math.abs(v) < 0.005 ? 0 : v);
    const n = +K.net || 0, b = +K.btc || 0, best = Math.max(n, b, 0), t = (l, v, w) => `<span class="kyt${w && !hide && best > 0.005 ? ' w' : ''}"><small>${l}</small><b class="${c(v)}">${f(v)}</b></span>`;
    return `<div class="kyk"><div class="kyh"><b>Hiç dokunmasaydım</b><small>masalardaki para · ${dt(+K.t0).split(' ')[0]} sonrası</small></div>
    <div class="kyg">${t('Masal', n, n === best)}${t('USDT dursa', 0, false)}${t('BTC alsam', b, b === best && b !== n)}</div></div>`;
}
function renderOverview() {
    const el = document.getElementById('ovw');
    if (!el || !S)
        return;
    const X = S.xfer, sp = S.strategies?.live, R0 = S.levr, R = liveF(R0), r = +(X?.usdtry || USDTTRY || 0);
    if (VIEW !== 'home' || document.getElementById('deck')?.hidden || !X || !sp || sp.locked || !r) {
        el.hidden = true;
        return;
    }
    const btcTL = +(LP['BTC-USDT']?.last || LP['BTC-TRY']?.last || 0), btcUsd = btcTL && r ? btcTL / r : 0;
    const cur = OV_CUR === 'btc' && !btcUsd ? 'usd' : OV_CUR;
    const cv = (usd, d) => OV_HIDE ? '••••' : cur === 'try' ? tl(usd * r, d ?? 0) : cur === 'btc' ? '₿' + nf(usd / btcUsd, d ?? (Math.abs(usd / btcUsd) < 0.01 ? 6 : 4)) : U(usd, d ?? 2);
    const GS0 = S.gspotr, GS = liveG(GS0), gE = GS ? gReal(GS) : 0;
    const fE = R?.funded ? Math.max(0, +R.equity || 0) : 0, dE = Math.max(0, +dnR('k')?.equity || 0), hE = Math.max(0, +dnR('h')?.equity || 0), gFree = Math.max(0, (+X.g_val || 0) - dE - hE - (GS0 ? gReal(GS0) : 0) - (R0?.funded ? Math.max(0, +R0.equity || 0) : 0));
    const parts = [['tr', 'Spot · OKX TR', 'i-bank', +X.tr_total || 0], ...(gE ? [['gs', 'Global', 'i-globe', gE]] : []), ...(gFree >= 0.5 ? [['gb', 'Global boşta', 'i-globe', gFree]] : []), ...(fE >= 0.01 ? [['g', 'Eski Futures', 'i-layers', fE]] : []), ...(dE >= 0.01 ? [['dn', 'Atılım', 'i-flag', dE]] : []), ...(hE >= 0.01 ? [['hs', 'Hisse', 'i-trend', hE]] : [])];
    const MR = typeof mmR === 'function' && !(typeof mmLocked === 'function' && mmLocked()) ? mmR() : null, mV = MR ? Math.max(0, +MR.value || 0) : 0;
    if (mV >= 0.01)
        parts.push(['mm', 'Simya', 'i-bolt', mV]);
    parts.push(['k', 'KASA', 'i-vault', +X.kasa?.usd || 0]);
    const tot = [X.tr_total, X.g_val, X.kasa?.usd].every((v) => v != null) ? parts.reduce((a, p) => a + p[3], 0) : null;
    const all = allNet();
    OV_ALL = all;
    const sum = Math.max(1, tot || 0);
    const second = OV_HIDE || tot == null ? '' : cur === 'try' ? U(tot, 2) : tl(tot * r, 0);
    const d0 = new Date();
    d0.setHours(0, 0, 0, 0);
    const t0 = d0.getTime();
    const todayClosed = (L) => (L || []).reduce((a, t) => a + ((+t?.ts || 0) >= t0 && isFinite(+t?.pnl) && t.side !== 'AL' ? +t.pnl : 0), 0);
    const today = (+sp.today_pnl || 0) / r + (+R0?.today || 0) + todayClosed(GS0?.trades) + todayClosed(MR?.trades) + todayClosed(dnR('k')?.trades) + todayClosed(dnR('h')?.trades);
    const inPos = (sp.positions || []).reduce((a, p) => a + (+p.value || 0), 0) / r + (R?.positions || []).reduce((a, p) => a + (+p.margin || 0) + (+p.pnl || 0), 0)
        + (GS?.positions || []).reduce((a, p) => a + (+p.val || 0), 0) + (MR?.positions || []).reduce((a, p) => a + (+p.val || 0), 0)
        + [...(dnR('k')?.positions || []), ...(dnR('h')?.positions || [])].reduce((a, p) => a + (+p.margin || 0) + (+p.pnl || 0), 0);
    const rk = tot ? Math.max(0, Math.min(100, inPos / sum * 100)) : 0, C = 2 * Math.PI * 16, rc = rk < 40 ? 'lo' : rk < 70 ? 'md' : 'hi';
    setH(el, `<div class="ob ov2"><div class="oh">${ic('i-wallet')}<b>Toplam varlık</b>
      <div class="ocur">${[['usd', 'USDT'], ['btc', 'BTC'], ['try', 'TRY']].map(([k, n]) => `<button type="button" data-ovc="${k}" class="${cur === k ? 'on' : ''}">${n}</button>`).join('')}</div>
      <button type="button" class="oeye" data-ovh="1" aria-label="${OV_HIDE ? 'Tutarları göster' : 'Tutarları gizle'}">${ic(OV_HIDE ? 'i-lock' : 'i-eye')}</button></div>
    <div class="dbr"><div class="obig"><div><strong>${tot != null ? cv(tot) : '—'}</strong><small>${second}</small></div></div>
      <div class="ring"><svg viewBox="0 0 40 40"><circle class="bg" cx="20" cy="20" r="16"/><circle class="fg ${rk < 0.5 ? 'z' : rc}" cx="20" cy="20" r="16" stroke-dasharray="${(rk / 100 * C).toFixed(1)} ${C.toFixed(1)}"/></svg>
        <span>%${nf(rk, 0)}<small>pozisyonda</small></span></div></div>
    <div class="dbp">
      <span class="ov2p ${OV_HIDE ? '' : cls(today)}">${OV_HIDE ? '••••' : (Math.abs(today) < 0.005 ? '' : today > 0 ? '▲ ' : '▼ ') + cv(Math.abs(today), cur === 'try' ? 0 : undefined)}<small>bugün</small></span>
      <span class="ov2p ${OV_HIDE ? '' : cls(all)}">${OV_HIDE ? '••••' : (Math.abs(all) < 0.005 ? '' : all > 0 ? '▲ ' : '▼ ') + cv(Math.abs(all), cur === 'try' ? 0 : undefined)}<small>kayıtlı kâr/zarar</small></span></div>
    <div class="kvbar">${(() => { const D = kvData(); return KVS.map(k => `<i class="c-${k}" style="flex:${Math.max(0, D[k].tot || 0).toFixed(2)} 1 0"></i>`).join(''); })()}</div>
    ${kvCards('', OV_HIDE)}
    ${kiyH(cv, OV_HIDE, cur === 'try')}
    ${syncAllH()}</div>`);
    {
        const b = document.getElementById('syncAll');
        if (b)
            b.onclick = () => syncAll();
    }
    el.hidden = false;
}
const ICON_BAD = new Set(), ICON_OK = new Set();
function pq(inst) { const q = String(inst).split('-')[1] || ''; return q ? `<span class="pq q-${q}">${q}</span>` : ''; }
function coinTag(s) { const c = [...String(s || '').replace(/[^\p{L}\p{N}]/gu, '').toUpperCase()]; return !c.length ? '?' : c.length <= 5 ? c.join('') : c[0]; }
function cico(inst, side, loss) {
    const raw = String(inst ?? ''), b = sym(raw), t = escH(coinTag(b)), lc = b.toLowerCase().replace(/[^a-z0-9]/g, '');
    const img = !lc || ICON_BAD.has(lc) ? '' : `<img class="${ICON_OK.has(lc) ? 'ok' : ''}" src="https://static.okx.com/cdn/oksupport/asset/currency/icon/${lc}.png" alt="" data-ico="${lc}">`;
    const sd = side ? `<i class="sd ${side === 'SAT' ? 'sat' + (loss ? ' l' : '') : 'al'}">${side}</i>` : '';
    return `<div class="coin${coinTag(b).length > 3 ? ' sm' : ''}${coinTag(b).length > 4 ? ' c5' : ''}" data-coin="${escH(raw)}">${t}${img}${sd}</div>`;
}
document.addEventListener('load', ev => { const im = ev.target; if (!im?.dataset?.ico)
    return; ICON_OK.add(im.dataset.ico); im.classList.add('ok'); }, true);
document.addEventListener('error', ev => { const im = ev.target; if (!im?.dataset?.ico)
    return; ICON_BAD.add(im.dataset.ico); im.remove(); }, true);
const spotFav = (x) => (x?.coins || []).filter((c) => c.realized > 0.005).sort((a, b) => b.realized - a.realized).slice(0, 5).map((c) => c.inst);
let swOpen = '', swDrag = false, swJust = 0;
const SELLING = {}, BUYING = {};
function swipeBox(box, act) {
    let sx = 0, sy = 0, el = null, dx = 0, lock = '';
    if (!box)
        return;
    const strip = (w) => {
        const b = w.querySelector(':scope>.swb');
        if (!b || w.querySelector(':scope>.swst'))
            return;
        const sy = (w.querySelector('.sy')?.textContent || '').trim(), d = document.createElement('div');
        d.className = 'swst' + (b.classList.contains('buy') ? ' buy' : '');
        d.innerHTML = `<div><div class="swbar">${sy ? `<span class="swq">${escH(sy)}</span>` : ''}<button type="button" class="swx">${ic('i-back')}Vazgeç</button><button type="button" class="swgo">${b.innerHTML}</button></div></div>`;
        w.appendChild(d);
    };
    const all = () => box.querySelectorAll('.swr').forEach(strip);
    all();
    new MutationObserver(() => all()).observe(box, { childList: true, subtree: true });
    const start = (x, y, t) => { const w = t.closest('.swr'); if (!w || t.closest('.swst'))
        return; el = w; sx = x; sy = y; dx = 0; lock = ''; swDrag = true; w.classList.add('drag'); };
    const move = (x, y, ev) => {
        if (!el)
            return;
        const ddx = x - sx, ddy = y - sy;
        if (!lock)
            lock = Math.abs(ddx) > 8 && Math.abs(ddx) > Math.abs(ddy) ? 'x' : (Math.abs(ddy) > 8 ? 'y' : '');
        if (lock !== 'x')
            return;
        ev.preventDefault?.();
        swDrag = true;
        el.classList.add('sx');
        dx = ddx;
        const c = el.querySelector(':scope>.swc');
        if (c)
            c.style.transform = `translateX(${Math.max(-28, Math.min(0, dx / 3))}px)`;
    };
    const end = () => {
        if (!el) {
            swDrag = false;
            return;
        }
        const c = el.querySelector(':scope>.swc');
        if (c)
            c.style.transform = '';
        el.classList.remove('drag', 'sx');
        if (lock === 'x') {
            const was = el.classList.contains('open');
            swOpen = dx < -44 ? el.dataset.i : dx > 44 && was ? '' : swOpen === el.dataset.i && !was ? '' : swOpen;
            box.querySelectorAll('.swr').forEach(w => w.classList.toggle('open', w.dataset.i === swOpen));
        }
        if (lock === 'x')
            swJust = Date.now();
        el = null;
        swDrag = false;
        lock = '';
    };
    box.addEventListener('touchstart', e => start(e.touches[0].clientX, e.touches[0].clientY, e.target), { passive: true });
    box.addEventListener('touchmove', e => move(e.touches[0].clientX, e.touches[0].clientY, e), { passive: false });
    box.addEventListener('touchend', end);
    box.addEventListener('touchcancel', end);
    box.addEventListener('pointerdown', e => { if (e.pointerType === 'mouse')
        start(e.clientX, e.clientY, e.target); });
    box.addEventListener('pointermove', e => { if (e.pointerType === 'mouse' && e.buttons)
        move(e.clientX, e.clientY, e); });
    window.addEventListener('pointerup', e => { if (e.pointerType === 'mouse')
        end(); });
    box.addEventListener('click', e => {
        const t = e.target, w = t.closest('.swr');
        if (t.closest('.swgo') && w) {
            e.stopPropagation();
            const b = w.querySelector(':scope>.swb');
            if (b)
                b.dispatchEvent(new MouseEvent('click', { bubbles: true }));
            return;
        }
        if (t.closest('.swx')) {
            e.stopPropagation();
            swOpen = '';
            box.querySelectorAll('.swr.open').forEach(x => x.classList.remove('open'));
            return;
        }
        if (t.closest('.swb')) {
            act(t.closest('.swb'));
            return;
        }
        if (Date.now() - swJust < 400)
            return;
        if (swOpen && !t.closest('.swr.open .swst')) {
            swOpen = '';
            box.querySelectorAll('.swr.open').forEach(x => x.classList.remove('open'));
        }
    });
}
swipeBox(document.getElementById('spotBody'), b => { if (b.dataset.sell)
    sellCoin(b.dataset.sell); });
swipeBox(document.getElementById('gspotBody'), () => { });
swipeBox(document.getElementById('memeBody'), b => { if (b.dataset.sell)
    mmSell(b.dataset.sell); });
document.addEventListener('click', e => { const b = e.target.closest?.('.mset[data-ela]'); if (b)
    openAl(b.dataset.ela, ''); });
document.addEventListener('click', e => { const b = e.target.closest('.ladd'); if (!b)
    return; e.preventDefault(); e.stopPropagation(); if (b.dataset.mm != null) {
    if (typeof mmBuy === 'function')
        mmBuy(b.dataset.mm);
}
else if (b.dataset.ela)
    openAl(b.dataset.ela, b.dataset.in || '');
else if (b.dataset.dnadd)
    openDnAdd(b.dataset.dnadd);
else if (b.dataset.dnopen)
    openDnOpen(b.dataset.dnopen, +b.dataset.sd || 1); }, true);
swipeBox(document.getElementById('denv'), b => { if (b.dataset.dnclose && typeof openDnClose === 'function') {
    swOpen = '';
    document.querySelectorAll('#denv .swr.open').forEach(x => x.classList.remove('open'));
    openDnClose(b.dataset.dnclose);
} });
swipeBox(document.getElementById('setForm'), b => { const v = b.dataset.unban; if (v == null)
    return; banSet(draft, banKey(v), false); swOpen = ''; renderForm(); });
async function sellCoin(inst) {
    if (SELLING[inst])
        return;
    fastWatch();
    if (!token) {
        toast('Satmak için önce Ayarlar\'dan GitHub bağlantısını kur');
        return;
    }
    SELLING[inst] = Date.now();
    swOpen = '';
    if (S)
        render();
    let req = null;
    const ok = await cloudPatch((o, remote) => {
        if (remote) {
            const p = o.sell, keep = p && Date.now() - (p.ts || 0) < 90000 ? (p.insts || []) : [];
            req = { ts: Date.now(), insts: [...new Set([...keep, inst])] };
        }
        if (req)
            o.sell = req;
    }, 'Uygulamadan satış: ' + inst);
    if (!ok) {
        delete SELLING[inst];
        if (S)
            render();
        toast('Satış isteği gönderilemedi, tekrar dene', patchWhy());
        return;
    }
    toast(`${sym(inst)} satış isteği gönderildi; bot birkaç saniye içinde satar.`);
    const t0 = SELLING[inst];
    setTimeout(() => { if (SELLING[inst] === t0) {
        delete SELLING[inst];
        if (S)
            render();
    } }, 120000);
}
async function buyCoin(inst, amt, h, btn, id) {
    if (!token) {
        toast('Almak için önce Ayarlar\'dan GitHub bağlantısını kur');
        return;
    }
    if (btn?.disabled)
        return;
    if (btn)
        btn.disabled = true;
    fastWatch();
    const req = { id: id || 'b' + Date.now().toString(36), ts: Date.now(), inst, amt };
    const ok = await cloudPatch(o => { const p = o.buy, l = Array.isArray(p) ? p : []; if (!l.some(r => r.id === req.id))
        o.buy = [...l.filter((r) => Date.now() - (r.ts || 0) < 600000), req]; }, 'Uygulamadan alım: ' + inst + ' ' + amt + ' TL');
    if (!ok) {
        if (btn)
            btn.disabled = false;
        toast('Alım isteği gönderilemedi, tekrar dene', patchWhy());
        return;
    }
    document.getElementById('qsh').hidden = true;
    BUYING[inst] = { t: Date.now(), n: h };
    if (S)
        render();
    toast(`${sym(inst)} alım isteği gönderildi; bot birkaç saniye içinde ${tl(amt, 0)} alır.`);
    const t0 = BUYING[inst].t;
    setTimeout(() => { if (BUYING[inst]?.t === t0) {
        delete BUYING[inst];
        if (S)
            render();
    } }, 120000);
}
function feedTxt(raw) {
    const parts = escH(String(raw).replace(/^kapatma emri (\S+)/, '$1 kapatma emri')).split(' · ');
    let head = parts.shift() || '';
    head = head.replace(/^((?:%\d+\s+)?[^\s:]+)(:?)/, '<b>$1</b>$2');
    const m = parts.length ? /^([+\-−]\$?\d[\d.,]*(?:\$|\s?USDT)?|\$?\d[\d.,]*\$)(?:\s+\((.+)\))?$/.exec(parts[0].trim()) : null;
    if (m) {
        parts.shift();
        if (m[2])
            parts.unshift(m[2]);
        head += ` <span class="${/^[-−]/.test(m[1]) ? 'dn' : 'up'}">${m[1].replace(/^-/, '−')}</span>`;
    }
    return `<span class="fh">${ut(head)}</span>${parts.length ? fChips(ut(opnShort(parts.join(' · ')))) : ''}`;
}
const LP = {};
let mkTimer = null, mkBusy = false, lastTick = 0;
function marketList() {
    const x = S?.strategies?.[sel];
    const held = x && !x.locked ? x.positions.map(p => p.inst) : [];
    return [...new Set([...held, ...(S?.universe || [])])];
}
let mkFull = 0, mkSig = '';
function fastInsts() {
    const x = S?.strategies?.[sel], held = x && !x.locked ? x.positions.map(p => p.inst) : [], q = new Set(held.map(i => i.split('-')[1]));
    return [...new Set(['USDT-TRY', ...(q.has('USDC') ? ['USDC-USDT'] : []), ...(q.has('EUR') ? ['USDT-EUR'] : []), ...held])];
}
async function pollMarket() {
    clearTimeout(mkTimer);
    if (!S)
        return;
    if (document.hidden) {
        mkTimer = setTimeout(pollMarket, 3000);
        return;
    }
    if (!mkBusy) {
        mkBusy = true;
        try {
            const list = new Set(marketList());
            const fast = fastInsts(), t0 = Date.now(), full = fast.length > 8 || t0 - mkFull >= (spotOn() ? 10000 : 60000);
            let all;
            if (full) {
                const r = await tfetch('https://tr.okx.com/api/v5/market/tickers?instType=SPOT', { cache: 'no-store' }, 6000).then(r => r.json()).catch(() => null);
                all = r?.data || [];
                if (all.length)
                    mkFull = t0;
            }
            else
                all = (await Promise.all(fast.map(i => tfetch('https://tr.okx.com/api/v5/market/ticker?instId=' + i, { cache: 'no-store' }, 6000).then(r => r.json()).then(j => j?.data || []).catch(() => [])))).flat();
            const byId = new Map(all.map(t => [t.instId, t])), L_ = i => +(byId.get(i)?.last || 0), usd = L_('USDT-TRY');
            if (usd)
                USDTTRY = usd;
            const K = { TRY: 1, USDT: usd, USDC: usd * L_('USDC-USDT'), EUR: L_('USDT-EUR') ? usd / L_('USDT-EUR') : 0 };
            const rows = all.filter(t => K[String(t.instId).split('-')[1]]);
            if (full || !rows.length)
                okxDown = !rows.length;
            if (okxDown && !lastTick) {
                const tg = document.getElementById('liveTag');
                if (tg) {
                    setH(tg, '<i></i>Erişilemiyor');
                    tg.classList.remove('on');
                }
            }
            rows.forEach(t => {
                const inst = t.instId, k = K[inst.split('-')[1]], last = +t.last * k;
                if (!last)
                    return;
                const prev = LP[inst]?.last;
                LP[inst] = { last, bid: +t.bidPx * k || 0, vol: +t.volCcy24h * k, ch: (+t.last / (+t.open24h) - 1) * 100, dir: prev == null ? 0 : Math.sign(last - prev), ts: +t.ts };
                if (!full || list.has(inst))
                    lastTick = Math.max(lastTick, +t.ts);
            });
            liveTagUI();
            const sig = rows.map(t => t.instId + ',' + t.last + ',' + t.bidPx + ',' + t.askPx + ',' + t.volCcy24h + ',' + t.open24h).join(';');
            if (sig !== mkSig) {
                mkSig = sig;
                const x = S.strategies[sel];
                if (VIEW === 'kasa' && x && !x.locked)
                    renderXfer();
                updLine();
                renderDeck();
            }
        }
        catch (e) { }
        mkBusy = false;
    }
    mkTimer = setTimeout(pollMarket, document.getElementById('mainv').hidden ? 8000 : spotOn() && fastInsts().length <= 5 ? 1000 : 2000);
}
let okxDown = false;
document.addEventListener('visibilitychange', () => { if (!document.hidden)
    pollMarket(); });
const LV_URL = 'wss://ws.okx.com/ws/v5/public', LV_BACK = [1000, 2000, 5000, 10000, 30000];
const LV = {};
let lvWs = null, lvSubs = new Set(), lvTry = 0, lvRe = null, lvPing = null, lvConn = null;
let lvMsg = 0, lvTick = 0, lvVer = 0, lvDrawT = null, lvDrawAt = 0, lvSlowAt = 0, lvDownAt = 0;
function lvWant() {
    if (!S || document.hidden)
        return false;
    if (masaOn || OF_ON)
        return true;
    return !document.getElementById('deck')?.hidden && (VIEW === 'gspot' || VIEW === 'home');
}
function lvInsts() {
    const o = [];
    for (const p of ((S?.gspotr?.positions) || []))
        if (/^[A-Z0-9]+-[A-Z0-9]+$/.test(p?.inst || ''))
            o.push(p.inst);
    for (const p of ((S?.levr?.positions) || []))
        if (/^[A-Z0-9]+$/.test(p?.sym || ''))
            o.push(p.sym + '-USDT-SWAP');
    return [...new Set(o)];
}
const lvArgs = (i) => /-SWAP$/.test(i) ? [{ channel: 'tickers', instId: i }, { channel: 'mark-price', instId: i }] : [{ channel: 'tickers', instId: i }];
function lvSync() {
    try {
        const want = lvWant() && typeof WebSocket !== 'undefined' ? lvInsts() : [];
        if (!want.length) {
            lvStop();
            return;
        }
        if (!lvWs) {
            if (!lvRe)
                lvOpen();
            return;
        }
        if (lvWs.readyState !== 1)
            return;
        const w = new Set(want), add = want.filter(i => !lvSubs.has(i)), del = [...lvSubs].filter(i => !w.has(i));
        if (add.length)
            lvWs.send(JSON.stringify({ op: 'subscribe', args: add.flatMap(lvArgs) }));
        if (del.length) {
            lvWs.send(JSON.stringify({ op: 'unsubscribe', args: del.flatMap(lvArgs) }));
            for (const i of del)
                delete LV[i];
            lvVer++;
        }
        lvSubs = w;
    }
    catch (e) { }
}
function lvClear() { let n = 0; for (const k in LV) {
    delete LV[k];
    n++;
} if (n)
    lvVer++; }
function lvStop() {
    clearTimeout(lvRe);
    lvRe = null;
    lvTry = 0;
    const ws = lvWs;
    lvWs = null;
    clearInterval(lvPing);
    clearTimeout(lvConn);
    lvSubs = new Set();
    lvClear();
    if (ws)
        try {
            ws.onopen = ws.onmessage = ws.onclose = ws.onerror = null;
            ws.close();
        }
        catch (e) { }
}
function lvDrop(ws) {
    if (lvWs !== ws)
        return;
    lvWs = null;
    clearInterval(lvPing);
    clearTimeout(lvConn);
    lvSubs = new Set();
    lvClear();
    try {
        ws.onopen = ws.onmessage = ws.onclose = ws.onerror = null;
        ws.close();
    }
    catch (e) { }
    lvKick();
    if (!lvRe)
        lvRe = setTimeout(() => { lvRe = null; lvSync(); }, LV_BACK[Math.min(lvTry++, LV_BACK.length - 1)]);
}
function lvOpen() {
    let ws;
    try {
        ws = new WebSocket(LV_URL);
    }
    catch (e) {
        if (!lvRe)
            lvRe = setTimeout(() => { lvRe = null; lvSync(); }, LV_BACK[Math.min(lvTry++, LV_BACK.length - 1)]);
        return;
    }
    lvWs = ws;
    lvSubs = new Set();
    clearTimeout(lvConn);
    lvConn = setTimeout(() => { if (lvWs === ws && ws.readyState !== 1)
        lvDrop(ws); }, 10000);
    ws.onopen = () => {
        if (lvWs !== ws)
            return;
        lvMsg = Date.now();
        lvSync();
        clearInterval(lvPing);
        lvPing = setInterval(() => { try {
            if (lvWs !== ws)
                return;
            if (Date.now() - lvMsg > 45000) {
                lvDrop(ws);
                return;
            }
            if (ws.readyState === 1)
                ws.send('ping');
        }
        catch (e) { } }, 20000);
    };
    ws.onmessage = ev => {
        try {
            if (lvWs !== ws)
                return;
            lvMsg = Date.now();
            const s = ev.data;
            if (typeof s !== 'string' || s === 'pong')
                return;
            const j = JSON.parse(s), a = j?.arg, d = j?.data?.[0];
            if (!a || !d || !lvSubs.has(a.instId))
                return;
            const q = LV[a.instId] || (LV[a.instId] = { last: 0, bid: 0, mark: 0 });
            if (a.channel === 'tickers') {
                const l = +d.last, b = +d.bidPx;
                if (l > 0)
                    q.last = l;
                q.bid = b > 0 ? b : 0;
            }
            else if (a.channel === 'mark-price') {
                const m = +d.markPx;
                if (m > 0)
                    q.mark = m;
            }
            else
                return;
            lvTick = Math.max(lvTick, +d.ts || 0);
            lvTry = 0;
            lvVer++;
            lvKick();
        }
        catch (e) { }
    };
    ws.onclose = ws.onerror = () => { try {
        lvDrop(ws);
    }
    catch (e) { } };
}
const LVQ = {};
function lvQty(p) {
    const side = p.side === 'UZUN' ? 1 : p.side === 'KISA' ? -1 : 0, e = +p.entry, n = +p.now, u = +p.pnl, k = `${p.side}|${p.ts}|${e}`;
    if (!side || !(e > 0) || !(n > 0) || !isFinite(u))
        return 0;
    if (LVQ[p.sym] && LVQ[p.sym].k !== k)
        delete LVQ[p.sym];
    const d = side * (n - e);
    if (Math.abs(u) >= 0.005 && Math.abs(n - e) / e >= 1e-4 && u / d > 0) {
        const q = u / d, ref = (+p.margin || 0) * (+p.lev || 0);
        if (!ref || (q * e > ref / 4 && q * e < ref * 4))
            LVQ[p.sym] = { k, q };
    }
    return LVQ[p.sym]?.q || 0;
}
const LVM = new WeakMap(), r2 = (v, d = 2) => Math.round(v * 10 ** d) / 10 ** d;
function liveF(R) {
    try {
        if (!R || !lvWs || !(R.positions || []).length)
            return R;
        const m = LVM.get(R);
        if (m && m.v === lvVer)
            return m.o;
        let d = 0, ch = false;
        const ps = R.positions.map(p => {
            const q = LV[p.sym + '-USDT-SWAP'], px = q && (q.mark || q.last), qty = lvQty(p);
            if (!px || !qty)
                return p;
            const pnl = r2(+p.pnl + (p.side === 'UZUN' ? 1 : -1) * qty * (px - (+p.now)), 4);
            d += pnl - (+p.pnl);
            ch = true;
            return { ...p, now: px, pnl };
        });
        const o = ch ? { ...R, positions: ps, upl: r2((+R.upl || 0) + d), pnl: r2((+R.pnl || 0) + d), equity: r2((+R.equity || 0) + d) } : R;
        LVM.set(R, { v: lvVer, o });
        return o;
    }
    catch (e) {
        return R;
    }
}
function liveG(G) {
    try {
        if (!G || !lvWs || !(G.positions || []).length)
            return G;
        const m = LVM.get(G);
        if (m && m.v === lvVer)
            return m.o;
        let d = 0, ch = false;
        const ps = G.positions.map(p => {
            const b = LV[p.inst]?.bid, qty = +p.qty;
            if (!b || !(qty > 0) || p.cost == null || p.val == null)
                return p;
            const val = r2(qty * b);
            d += val - (+p.val);
            ch = true;
            return { ...p, px: b, val, pnl: r2(qty * b - (+p.cost)) };
        });
        const o = ch ? { ...G, positions: ps, pnl: r2((+G.pnl || 0) + d), equity: G.equity == null ? G.equity : r2(+G.equity + d) } : G;
        LVM.set(G, { v: lvVer, o });
        return o;
    }
    catch (e) {
        return G;
    }
}
function liveTagUI() {
    const tag = document.getElementById('liveTag'), t = Math.max(lastTick, lvTick);
    if (!tag || !t)
        return;
    const d = new Date(t), p = (n) => String(n).padStart(2, '0');
    setH(tag, `<i></i>Canlı · ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`);
    tag.classList.add('on');
}
const lvTpl = document.createElement('template');
function morph(el, h) { if (!el || el._m === h)
    return; el._m = h; lvTpl.innerHTML = h; if (!morphN(el, lvTpl.content))
    el.innerHTML = h; }
function morphN(a, b) {
    const x = a.childNodes, y = b.childNodes;
    if (x.length !== y.length)
        return false;
    for (let i = 0; i < x.length; i++) {
        const m = x[i], n = y[i];
        if (m.nodeType !== n.nodeType || m.nodeName !== n.nodeName)
            return false;
        if (m.nodeType === 1 && m.dataset?.nw) {
            if (m._o === n.innerHTML)
                continue;
            return false;
        }
        if (m.nodeType === 1) {
            for (const at of n.attributes) {
                if (at.name === 'aria-label' || at.name === 'title' || at.name === 'placeholder')
                    continue;
                if (m.getAttribute(at.name) !== at.value)
                    m.setAttribute(at.name, at.value);
            }
            if (m.hasAttribute('disabled') && !n.hasAttribute('disabled'))
                m.removeAttribute('disabled');
            if (!morphN(m, n))
                return false;
        }
        else if ((m._s ?? m.nodeValue) !== n.nodeValue) {
            m.nodeValue = n.nodeValue;
            m._s = n.nodeValue;
        }
    }
    return true;
}
function lvKick() { if (lvDrawT)
    return; lvDrawT = setTimeout(() => { lvDrawT = null; lvDrawAt = Date.now(); try {
    lvDraw();
}
catch (e) { } }, Math.max(0, 250 - (Date.now() - lvDrawAt))); }
function lvDraw() {
    if (!S || document.hidden)
        return;
    if (swDrag || Date.now() - lvDownAt < 8000) {
        lvDrawT = setTimeout(() => { lvDrawT = null; lvKick(); }, 250);
        return;
    }
    updLine();
    liveTagUI();
    if (isGuest()) {
        if (Date.now() - lvSlowAt >= 1000) {
            lvSlowAt = Date.now();
            renderGuest();
        }
        return;
    }
    deckTabs();
    const now = Date.now(), slow = now - lvSlowAt >= 1000;
    if (masaOn) {
        if (slow) {
            lvSlowAt = now;
            renderMasa();
        }
        return;
    }
    if (OF_ON) {
        if (slow) {
            lvSlowAt = now;
            ofTick();
        }
        return;
    }
    if (document.getElementById('deck')?.hidden)
        return;
    if (VIEW === 'gspot')
        msDraw();
    else if (VIEW === 'home' && slow) {
        lvSlowAt = now;
        renderOverview();
        renderHome();
    }
}
document.addEventListener('pointerdown', () => { lvDownAt = Date.now(); }, { capture: true, passive: true });
for (const ev of ['pointerup', 'pointercancel'])
    document.addEventListener(ev, () => { lvDownAt = 0; }, { capture: true, passive: true });
document.addEventListener('visibilitychange', () => lvSync());
document.getElementById('reload').onclick = openCloud;
const REPO = (() => {
    const h = location.hostname, m = h.match(/^([^.]+)\.github\.io$/);
    const seg = location.pathname.split('/').filter(Boolean)[0];
    return m && seg ? { o: m[1], r: seg } : { o: 'tcmustafacelik', r: 'masal' };
})();
let AYAR = { o: REPO.o, r: REPO.r };
const ayarReady = (async () => {
    try {
        const j = await tfetch('ayar_deposu.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null);
        const m = String(j?.repo || '').match(/^([\w-]+)\/([\w.-]+)$/);
        if (m)
            AYAR = { o: m[1], r: m[2] };
    }
    catch (e) { }
})();
const ayarAyri = () => AYAR.o !== REPO.o || AYAR.r !== REPO.r;
const apiAyar = () => `https://api.github.com/repos/${AYAR.o}/${AYAR.r}/contents/docs/ayarlar.json`;
const ayarRaw = async () => { await ayarReady; return ayarAyri() ? `https://raw.githubusercontent.com/${AYAR.o}/${AYAR.r}/main/docs/ayarlar.json?t=${Date.now()}` : 'ayarlar.json?t=' + Date.now(); };
let token = localStore('masal_token') || '', orig = null, draft = null, origRaw = null;
function pinPad(o) {
    return new Promise(res => {
        const v = document.createElement('div');
        v.className = 'pinv';
        const logo = document.querySelector('#logo .lg')?.outerHTML.replace(/id="h/g, 'id="p').replace(/url\(#h/g, 'url(#p') || '';
        v.innerHTML = `<div class="plg">${logo}</div><h3>${o.title}</h3><p>${o.sub || ''}</p>
    <div class="pbox">${'<i></i>'.repeat(6)}</div><div class="perr">${o.err || ''}</div>
    <div class="pkeys">${[1, 2, 3, 4, 5, 6, 7, 8, 9].map(n => `<button data-k="${n}">${n}</button>`).join('')}
    <button class="ghost" data-k="x">${o.cancel === false ? '' : 'Vazgeç'}</button><button data-k="0">0</button><button class="ghost" data-k="b" aria-label="Sil">${ic('i-del')}</button></div>`;
        document.body.appendChild(v);
        let val = '', busy = false;
        const box = v.querySelector('.pbox'), err = v.querySelector('.perr');
        const draw = () => box.querySelectorAll('i').forEach((e, i) => { e.className = (i < val.length ? 'f' : '') + (i === val.length ? ' cur' : ''); });
        draw();
        const close = r => { document.removeEventListener('keydown', kd); v.classList.add('out'); setTimeout(() => v.remove(), 250); res(r); };
        const press = async (k) => {
            if (busy)
                return;
            if (k === 'x') {
                if (o.cancel !== false)
                    close(null);
                return;
            }
            if (k === 'b') {
                val = val.slice(0, -1);
                box.classList.remove('bad');
                err.textContent = '';
                draw();
                return;
            }
            if (val.length >= 6)
                return;
            val += k;
            box.classList.remove('bad');
            err.textContent = '';
            draw();
            navigator.vibrate?.(8);
            if (val.length < 6)
                return;
            busy = true;
            const r = o.check ? await o.check(val) : true;
            if (r === true) {
                box.classList.add('ok');
                setTimeout(() => close(val), 380);
            }
            else {
                box.classList.add('bad', 'shake');
                err.textContent = typeof r === 'string' ? r : 'Tekrar dene';
                navigator.vibrate?.([30, 40, 30]);
                setTimeout(() => { box.classList.remove('shake'); val = ''; draw(); busy = false; if (r === null)
                    close(null); }, 450);
            }
        };
        v.querySelectorAll('.pkeys button').forEach(b => b.onclick = () => press(b.dataset.k));
        const kd = e => { if (/^[0-9]$/.test(e.key))
            press(e.key);
        else if (e.key === 'Backspace')
            press('b');
        else if (e.key === 'Escape')
            press('x'); };
        document.addEventListener('keydown', kd);
    });
}
const b64u = s => btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const b64uD = s => atob(s.replace(/-/g, '+').replace(/_/g, '/'));
async function makeLink() {
    const p1 = await pinPad({ title: 'PIN belirle', sub: 'Bağlantı linkini korumak için 6 haneli bir PIN seç. Linki açınca bu PIN sorulacak.' });
    if (!p1)
        return;
    const p2 = await pinPad({ title: 'PIN\'i tekrar gir', sub: 'Aynı 6 haneyi bir kez daha gir.', check: v => v === p1 || 'PIN\'ler aynı değil' });
    if (!p2)
        return;
    const rnd = crypto.getRandomValues(new Uint8Array(16)), key = b64u(String.fromCharCode(...rnd)), id = await bagId(key);
    const box = await seal({ t: token, p: pw || '' }, key + ':' + p1, 300000);
    try {
        await ghPut(`docs/bag/${id}.json`, JSON.stringify(box), 'Bağlantı linki');
        const old = localStore('masal_bag');
        if (old && old !== id)
            ghDel(`docs/bag/${old}.json`).catch(() => { });
        localStore('masal_bag', id);
    }
    catch (e) {
        return toast('Link kaydedilemedi, bağlantını kontrol et');
    }
    const link = location.origin + location.pathname + '#' + key;
    const v = document.createElement('div');
    v.className = 'pinv';
    v.innerHTML = `<div class="plg">${document.querySelector('#logo .lg')?.outerHTML.replace(/id="h/g, 'id="q').replace(/url\(#h/g, 'url(#q') || ''}</div><h3>Bağlantı linkin hazır</h3>
    <p>Yeni cihazda bir kez aç: dokununca Masal açılır, PIN'i girince GitHub'a bağlanır${pw ? ' ve gerçek hesabın kilidi açılır' : ''}. Link tek kullanımlıktır; açılınca silinir. Linki kimseyle paylaşma.</p>
    <div class="lnk" style="text-align:center">${link.replace(/^https?:\/\//, '')}</div>
    <div class="pact"><button class="btn" id="lkCopy">${ic('i-copy')}Kopyala</button><button class="btn" id="lkShare">${ic('i-link')}Paylaş</button></div>
    <button class="btn primary pdone" id="lkOk">Tamam</button>`;
    document.body.appendChild(v);
    v.querySelector('#lkCopy').onclick = () => navigator.clipboard?.writeText(link).then(() => toast('Link kopyalandı'), () => toast('Kopyalanamadı'));
    v.querySelector('#lkShare').onclick = () => navigator.share ? navigator.share({ title: 'Masal bağlantı linki', url: link }).catch(() => { }) : navigator.clipboard?.writeText(link).then(() => toast('Paylaşım yok; link kopyalandı'));
    v.querySelector('#lkOk').onclick = () => { v.classList.add('out'); setTimeout(() => v.remove(), 250); };
}
async function bagId(key) { const h = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(key))); return [...h.slice(0, 6)].map(b => b.toString(16).padStart(2, '0')).join(''); }
async function ghPut(path, text, msg) {
    if (!token)
        throw 401;
    await ayarReady;
    const url = `https://api.github.com/repos/${AYAR.o}/${AYAR.r}/contents/${path}`;
    const r = await tfetch(url, { method: 'PUT', headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json' }, body: JSON.stringify({ message: msg, content: btoa(unescape(encodeURIComponent(text))) }) });
    if (!r.ok)
        throw r.status;
}
async function ghDel(path) {
    if (!token)
        return;
    await ayarReady;
    const url = `https://api.github.com/repos/${AYAR.o}/${AYAR.r}/contents/${path}`, h = { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json' };
    const g = await tfetch(url, { headers: h });
    if (!g.ok)
        return;
    const sha = (await g.json()).sha;
    await tfetch(url, { method: 'DELETE', headers: h, body: JSON.stringify({ message: 'Eski bağlantı linki silindi', sha }) });
}
async function openLink() {
    const short = location.hash.match(/^#([\w-]{22})$/), m = location.hash.match(/^#bag=([\w-]+)/);
    if (!short && !m)
        return;
    history.replaceState(null, '', location.pathname + location.search);
    let box, pre = '', bid = '';
    if (short) {
        pre = short[1] + ':';
        const id = bid = await bagId(short[1]);
        await ayarReady;
        for (const u of [`https://raw.githubusercontent.com/${AYAR.o}/${AYAR.r}/main/docs/bag/${id}.json`, ...(ayarAyri() ? [] : [`bag/${id}.json`])]) {
            try {
                const r = await tfetch(u + '?t=' + Date.now(), { cache: 'no-store' });
                if (r.ok) {
                    box = await r.json();
                    break;
                }
            }
            catch (e) { }
        }
        if (!box)
            return toast('Bu link geçersiz ya da yenisi oluşturulmuş');
    }
    else {
        try {
            box = JSON.parse(b64uD(m[1]));
        }
        catch (e) {
            return toast('Bağlantı linki bozuk');
        }
    }
    let tries = 0, got = null;
    const ok = await pinPad({ title: 'PIN\'ini gir', sub: 'Bağlantı linkini oluştururken seçtiğin 6 haneli PIN.', check: async (v) => {
            try {
                got = await unseal(box, pre + v);
                return true;
            }
            catch (e) {
                tries++;
                return tries >= 5 ? null : `PIN yanlış · ${5 - tries} hakkın kaldı`;
            }
        } });
    if (!ok || !got) {
        if (tries >= 5)
            toast('Çok fazla yanlış deneme; link kullanılamadı');
        return;
    }
    token = got.t;
    localStore('masal_token', token);
    if (got.p) {
        pw = got.p;
        localStore('masal_pw', pw);
    }
    if (bid)
        ghDel(`docs/bag/${bid}.json`).catch(() => { });
    toast('Bağlandı');
}
function renderConn() { ayarReady.then(renderConn0); }
function renderConn0() {
    const c = document.getElementById('conn');
    c.innerHTML = token ? `<div class="conn1"><span class="aic c-green">${ic('i-check')}</span><div class="lb"><b>Bağlı</b><span>${AYAR.o}/${AYAR.r}</span></div>
    <button class="btn sm" id="mkLink">${ic('i-lock')}Link</button><button class="btn sm" id="unlink">Kaldır</button></div>`
        : `<div style="font-size:13px">Ayarları kaydedebilmek için bir kereye mahsus GitHub erişim anahtarı gir. Anahtar sadece bu telefonda saklanır.</div>
    <input class="inp" id="tok" type="password" placeholder="github_pat_…" autocomplete="off">
    <button class="btn primary" id="link" style="width:100%">${ic('i-link')}Bağlan</button>
    <ol class="steps"><li>GitHub'da <b>Settings → Developer settings → Fine-grained tokens → Generate new token</b></li>
    <li><b>Repository access:</b> Only select repositories → <b>${AYAR.r}</b></li><li><b>Permissions → Contents:</b> Read and write</li><li>Oluşan anahtarı kopyalayıp yukarıya yapıştır</li></ol>`;
    const mk = document.getElementById('mkLink');
    if (mk)
        mk.onclick = makeLink;
    const u = document.getElementById('unlink');
    if (u)
        u.onclick = () => { token = ''; localStorage.removeItem('masal_token'); if (!pw) {
            nKnown = true;
            nTopic = '';
            nBadge();
        } renderConn(); };
    const l = document.getElementById('link');
    if (l)
        l.onclick = async () => {
            const t = document.getElementById('tok').value.trim();
            if (!t)
                return toast('Anahtarı yapıştır');
            l.textContent = 'Kontrol ediliyor…';
            try {
                await ayarReady;
                const r = await tfetch(apiAyar(), { headers: { Authorization: 'Bearer ' + t, Accept: 'application/vnd.github+json' } });
                if (!r.ok)
                    throw r.status;
                token = t;
                localStore('masal_token', t);
                await loadSettings();
                toast('Bağlandı');
            }
            catch (e) {
                toast(e === 404 ? 'Depo ya da dosya bulunamadı: izinleri kontrol et' : 'Anahtar geçersiz ya da yetkisi yok');
                renderConn();
            }
        };
}
async function loadSettings() {
    try {
        await ayarReady;
        if (token) {
            const r = await tfetch(apiAyar() + '?t=' + Date.now(), { headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json' }, cache: 'no-store' });
            if (!r.ok)
                throw r.status;
            const j = await r.json(), raw = JSON.parse(utf8d(j.content));
            orig = await setOpen(raw);
            origRaw = JSON.parse(JSON.stringify(orig));
            if (pw && !(raw.sec && raw.sec.enc === 1))
                toast('Ayar dosyası şifresiz geldi; içindeki ayarlar yok sayıldı');
            else if (setReseal)
                cloudPatch(() => { }, 'Ayarlar yeni şifreyle').then(ok => { if (ok) {
                    setReseal = false;
                    pwOld = '';
                    localStorage.removeItem('masal_pw_eski');
                } });
        }
        else {
            orig = await setOpen(await tfetch(await ayarRaw()).then(r => r.json()));
            origRaw = JSON.parse(JSON.stringify(orig));
        }
    }
    catch (e) {
        if (e === 'kilit') {
            orig = null;
            document.getElementById('setForm').innerHTML = `<div class="empty">${ic('i-lock')}<div>Ayarlar şifreli. Görmek ve değiştirmek için önce gerçek hesabın kilidini aç (veri şifren).</div></div>`;
            return;
        }
        orig = rawSet(S?.settings);
        origRaw = null;
        if (e === 401) {
            token = '';
            localStorage.removeItem('masal_token');
            toast('GitHub anahtarının süresi dolmuş, yeniden bağlan');
        }
    }
    if (!orig) {
        document.getElementById('setForm').innerHTML = `<div class="empty">${ic('i-info')}<div>Ayarlar yüklenemedi</div></div>`;
        return;
    }
    {
        const o = orig, fill = (k, d) => { const v = o[k]; o[k] = { ...d, ...(v && typeof v === 'object' && !Array.isArray(v) ? v : {}) }; };
        fill('grid', { lot_pct: 4, use_pct: 40 });
        fill('topup', { amount: 250, profit_pct: 5, days: 7 });
        fill('spot', { hand_sync: true });
        delete o.spot.hold;
        fill('gspot', { on: true, auto: true, budget: 50, max_loss: 15, use_pct: 85, coins: 30, hand_sync: true });
        fill('alkac', { lock_pct: 40, cap_pct: 70, maker: true });
        fill('risk', { daily_loss_pct: 3, kill_pct: 15, port_day_pct: 8, port_week_pct: 15 });
        riskSafe(o);
        o.lev = { ...(o.lev || {}), on: false, real: false };
        o.live = true;
        o.gspot.real = o.gspot.on !== false;
    }
    if (orig && typeof MM_DEF === 'object') {
        const m = orig.meme;
        orig.meme = { ...MM_DEF, ...(m && typeof m === 'object' && !Array.isArray(m) ? m : {}) };
        memeSafe(orig);
    }
    if (orig)
        orig.xfer = { daily_max: 10000, sweep_on: true, sweep_pct: 50, sweep_days: 7, sweep_min: 10, auto_split: 'split', meme_on: true, meme_pct: 10, ...(orig.xfer || {}) };
    if (orig && !orig.notify)
        orig.notify = { enabled: false, topic: '', trades: true, alerts: true, daily: true, money: true };
    if (orig?.notify && orig.notify.daily_hour == null)
        orig.notify.daily_hour = 21;
    if (orig)
        banSync(orig);
    topicPlain = '';
    if (pw && typeof orig.notify?.topic === 'object') {
        try {
            topicPlain = await unseal(orig.notify.topic, pw);
        }
        catch (e) { }
    }
    else if (typeof orig.notify?.topic === 'string')
        topicPlain = orig.notify.topic;
    draft = JSON.parse(JSON.stringify(orig));
    renderConn();
    renderForm();
    kmAfterLoad();
}
let patchQ = Promise.resolve(), patchErr = '';
function patchWhy() { const e = patchErr; return e === 'kilit' ? '(önce gerçek hesabın kilidini aç)' : e === 'yok' ? '(GitHub bağlantısı kurulmamış)' : e === 401 ? '(GitHub anahtarının süresi dolmuş)' : e === 403 || e === 404 ? '(GitHub anahtarının yazma izni yok)' : '(bağlantı kurulamadı)'; }
let LOSS_FX = false;
const memeSafe = (o) => {
    const m = o?.meme;
    if (!m || typeof m !== 'object' || +m.safe_fix >= 2)
        return false;
    if (!m.safe_fix)
        m.max_loss = +m.max_loss || 10;
    m.safe_fix = 2;
    return true;
};
const RISK_FIX = { port_day_pct: 8, port_week_pct: 15, daily_loss_pct: 10 };
const riskSafe = (o) => {
    const r = o?.risk, ch = [];
    if (!r || typeof r !== 'object' || +r.port_fix >= 1)
        return ch;
    for (const k in RISK_FIX)
        if (r[k] !== undefined && !(+r[k] > 0 && +r[k] <= RISK_FIX[k])) {
            r[k] = RISK_FIX[k];
            ch.push(k);
        }
    r.port_fix = 1;
    return ch;
};
const riskSay = (ch) => 'Frenler daraltıldı: ' + Object.entries({ port_day_pct: 'portföy günlük', port_week_pct: 'portföy haftalık', daily_loss_pct: 'Spot günlük kayıp' }).filter(([k]) => ch.includes(k)).map(([k, n]) => `${n} %${RISK_FIX[k]}`).join(' · ');
async function lossFix() {
    if (LOSS_FX || !pw || !token)
        return;
    LOSS_FX = true;
    try {
        await ayarReady;
        const [o] = await cloudGet(), ms = !!o.meme && !(+o.meme.safe_fix >= 2), rk = !!o.risk && !(+o.risk.port_fix >= 1);
        if (!ms && !rk)
            return;
        let rch = [];
        const ok = await cloudPatch((x, remote) => { memeSafe(x); {
            const c = riskSafe(x);
            if (remote)
                rch = c;
        } }, 'Zarar sınırları düzeltildi');
        if (ok) {
            if (rch.length || ms)
                toast(rch.length ? riskSay(rch) : 'Zarar sınırları düzeltildi: Simya');
            if (!document.getElementById('setv')?.hidden)
                renderForm();
            render();
        }
        else
            LOSS_FX = false;
    }
    catch (e) {
        LOSS_FX = false;
    }
}
let SEAL_UP = false;
async function sealUpgrade() {
    if (SEAL_UP || !pw || !token)
        return;
    SEAL_UP = true;
    try {
        await ayarReady;
        const cur = await tfetch(apiAyar() + '?t=' + Date.now(), { headers: ghHead(), cache: 'no-store' }).then(r => { if (!r.ok)
            throw r.status; return r.json(); });
        const raw = JSON.parse(utf8d(cur.content)), it = +(raw?.sec?.iter || 0);
        if (raw?.sec?.enc === 1 && it > 0 && it < 600000)
            await cloudPatch(() => { }, 'Ayar şifrelemesi yenilendi');
    }
    catch (e) {
        SEAL_UP = false;
    }
}
function cloudPatch(fn, msg) { const p = patchQ.then(() => cloudPatch_(fn, msg)); patchQ = p.catch(() => { }); return netBusy(p); }
const ghHead = (json) => ({ Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json', ...(json ? { 'Content-Type': 'application/json' } : {}) });
const utf8d = (t) => decodeURIComponent(escape(atob(t.replace(/\n/g, '')))), utf8e = (t) => btoa(unescape(encodeURIComponent(t)));
const SET_PUB = ['lang', 'theme', 'accent'];
let setReseal = false;
async function setOpen(raw) {
    const pub = {};
    if (raw && typeof raw === 'object')
        for (const k of SET_PUB)
            if (k in raw)
                pub[k] = raw[k];
    if (!raw || !raw.sec || raw.sec.enc !== 1)
        return pw ? pub : raw;
    if (!pw)
        throw 'kilit';
    let sec;
    try {
        sec = await unseal(raw.sec, pw);
    }
    catch (e) {
        if (!pwOld || pwOld === pw)
            throw e;
        sec = await unseal(raw.sec, pwOld);
        setReseal = true;
        const n = sec?.notify;
        if (n && typeof n === 'object')
            for (const f of ['topic', 'token']) {
                const v = n[f];
                if (v && typeof v === 'object' && v.enc === 1) {
                    try {
                        n[f] = await seal(await unseal(v, pwOld), pw);
                    }
                    catch (er) { }
                }
            }
    }
    const deep = (b, o) => { const r = { ...b }; for (const k in o)
        r[k] = o[k] && typeof o[k] === 'object' && !Array.isArray(o[k]) && r[k] && typeof r[k] === 'object' && !Array.isArray(r[k]) ? deep(r[k], o[k]) : o[k]; return r; };
    return deep(sec, pub);
}
async function setSeal(o) {
    if (!pw)
        throw 'kilit';
    const pub = {}, rest = {};
    for (const k in o)
        (SET_PUB.includes(k) ? pub : rest)[k] = o[k];
    return { ...pub, sec: await seal(rest, pw) };
}
async function cloudGet() {
    if (!token)
        throw 401;
    await ayarReady;
    const cur = await tfetch(apiAyar() + '?t=' + Date.now(), { headers: ghHead(), cache: 'no-store' }).then(r => { if (!r.ok)
        throw r.status; return r.json(); });
    return [await setOpen(JSON.parse(utf8d(cur.content))), cur.sha];
}
async function cloudPut(o, msg, sha0) {
    void msg;
    if (!token)
        throw 401;
    const enc = await setSeal(o);
    await ayarReady;
    return tfetch(apiAyar(), { method: 'PUT', headers: ghHead(true), body: JSON.stringify({ message: 'Ayarlar güncellendi', content: utf8e(JSON.stringify(enc, null, 2) + '\n'), sha: sha0, branch: 'main' }) });
}
async function cloudPatch_(fn, msg, retry = true) {
    if (!token) {
        patchErr = 'yok';
        return false;
    }
    fastWatch();
    try {
        const [o, sha0] = await cloudGet();
        fn(o, true);
        const r = await cloudPut(o, msg, sha0);
        if (r.status === 409 && retry)
            return cloudPatch_(fn, msg, false);
        if (!r.ok)
            throw r.status;
        if (origRaw)
            try {
                fn(origRaw, false);
            }
            catch (e) {
                origRaw = null;
            }
        if (orig)
            fn(orig, false);
        if (draft)
            fn(draft, false);
        if (S?.settings)
            fn(S.settings, false);
        return true;
    }
    catch (e) {
        patchErr = e;
        return false;
    }
}
const SET_REQ = ['deneme', 'denemeh', 'stop_all', 'sell', 'convert', 'liquidate', 'xfer_req', 'xfer_cancel', 'dust', 'desk_cmd', 'kural_req', 'buy', 'clear', 'lang', 'theme', 'accent'];
const setAtom = (v) => !v || typeof v !== 'object' || Array.isArray(v) || v.enc === 1;
function setMerge3(mine, base, raw, theirs, skip = []) {
    const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b), ob = (v) => setAtom(v) ? {} : v;
    let got = false;
    for (const k of new Set([...Object.keys(mine), ...Object.keys(theirs)])) {
        if (skip.includes(k) || k === '__proto__')
            continue;
        const m = mine[k], b = base?.[k], t = theirs[k], known = raw != null;
        if (known && eq(t, raw[k]) || !known && t === undefined)
            continue;
        if (!setAtom(m) && !setAtom(t) && (b === undefined || !setAtom(b))) {
            if (setMerge3(m, ob(b), known ? ob(raw[k]) : null, t))
                got = true;
            continue;
        }
        if (!eq(m, b) || eq(m, t))
            continue;
        if (t === undefined)
            delete mine[k];
        else
            mine[k] = JSON.parse(JSON.stringify(t));
        got = true;
    }
    return got;
}
function setMerge(mine, base, raw, theirs) {
    if (pw && Object.keys(theirs || {}).every(k => SET_PUB.includes(k)))
        return false;
    if (raw)
        theirs = { ...raw, ...theirs };
    return setMerge3(mine, base, raw, theirs, SET_REQ);
}
const setBase = () => JSON.parse(JSON.stringify({ o: orig || {}, r: origRaw }));
function save(obj, msg, keepDraft) { const b = obj ? setBase() : undefined; const p = patchQ.then(() => save_(obj, msg, keepDraft, true, b)); patchQ = p.catch(() => { }); return netBusy(p); }
async function save_(obj, msg, keepDraft, retry = true, base0) {
    fastWatch();
    if (!token) {
        toast('Kaydetmek için önce GitHub bağlantısını kur');
        STAB = 'app';
        renderForm();
        document.getElementById('connSec').scrollIntoView({ behavior: 'smooth' });
        return;
    }
    if (draft._bad && draft._bad.size && obj === undefined) {
        toast('Kırmızı alanları düzelt');
        return;
    }
    const data = obj || clean(draft), btn = document.getElementById('save');
    btn.textContent = 'Kaydediliyor…';
    try {
        const [fr, sha0] = await cloudGet(), B = base0 || setBase(), own = JSON.parse(JSON.stringify(data)), got = setMerge(data, B.o, B.r, fr);
        if ((+own.liquidate || 0) > (+B.o.liquidate || 0))
            data.paused = true;
        {
            const d = data;
            d.deneme = fr.deneme;
            d.denemeh = fr.denemeh;
            d.stop_all = fr.stop_all === true;
            for (const k of ['sell', 'convert'])
                if ((fr[k]?.ts || 0) > (d[k]?.ts || 0))
                    d[k] = fr[k];
            if ((+fr.liquidate || 0) > (+d.liquidate || 0))
                d.liquidate = fr.liquidate;
            if (fr.notify && d.notify && (fr.notify.cleared || 0) > (d.notify.cleared || 0))
                d.notify.cleared = fr.notify.cleared;
            for (const k of ['xj_clr', 'xl_clr'])
                if (fr.notify && d.notify && (+fr.notify[k] || 0) > (+d.notify[k] || 0))
                    d.notify[k] = fr.notify[k];
            for (const k of ['xfer_req', 'xfer_cancel', 'dust', 'desk_cmd', 'kural_req', 'buy'])
                d[k] = fr[k] || [];
            if ((+fr.clear || 0) > (+d.clear || 0))
                d.clear = fr.clear;
            for (const k of ['lang', 'theme', 'accent'])
                if (fr[k])
                    d[k] = fr[k];
        }
        const r = await cloudPut(data, 'Ayarlar uygulamadan güncellendi', sha0);
        if (r.status === 409 && retry) {
            btn.innerHTML = ic('i-check') + 'Kaydet';
            return save_(own, msg, keepDraft, false, B);
        }
        if (!r.ok)
            throw r.status;
        const prev = keepDraft ? clean(draft) : null;
        if (prev) {
            const n = setBase();
            setMerge(prev, n.o, n.o, data);
        }
        orig = JSON.parse(JSON.stringify(data));
        draft = JSON.parse(JSON.stringify(data));
        origRaw = JSON.parse(JSON.stringify(data));
        if (prev)
            for (const k in prev)
                if (!['test_req', 'sell', 'convert', 'liquidate', 'xfer_req', 'xfer_cancel', 'dust', 'desk_cmd', 'kural_req', 'buy', 'clear'].includes(k))
                    draft[k] = prev[k];
        try {
            renderForm();
            if (S)
                render();
        }
        catch (err) {
            console.error('Ayarlar çizilemedi', err);
        }
        toast((msg || 'Kaydedildi. Bot birkaç saniye içinde yeni ayarlarla çalışır.') + (got ? ' · Öteki cihazda yapılan değişiklikler korundu.' : ''));
    }
    catch (e) {
        toast(e === 'kilit' ? 'Ayarlar şifreli: kaydetmek için önce gerçek hesabın kilidini aç' : e === 401 ? 'GitHub anahtarının süresi dolmuş ya da silinmiş; Ayarlar → Uygulama bölümünden yeniden bağlan' : e === 403 ? 'Yetki hatası: anahtarın Contents yazma izni olmalı' : 'Kaydedilemedi, tekrar dene (' + e + ')');
    }
    finally {
        btn.innerHTML = ic('i-check') + 'Kaydet';
    }
}
let toastT;
function toast(t, why) {
    const el = document.getElementById('toast');
    const s = String(t);
    const k = /yanlış|hata|yapılamadı|kaydedilemedi|edilemedi|gönderilemez|alınamadı|bulunamadı|başarısız|yetmez|olmalı|gir$|bağlı değil|süresi dolmuş/i.test(s) ? 'er' : /gönderildi|kaydedildi|açıldı|kapatıldı|kopyalandı|eşitlendi|tamam|silindi|güncellendi|başlatıldı|değişti/i.test(s) ? 'ok' : 'in';
    el.className = 'toast t-' + k;
    el.innerHTML = `<span class="ti">${ic(k === 'er' ? 'i-info' : k === 'ok' ? 'i-check' : 'i-bell')}</span><span class="tt"><span></span><span></span></span><i class="tbar"></i>`;
    {
        const [a, b] = el.querySelectorAll('.tt span');
        let i = s.length > 70 ? s.indexOf(' · ') : -1;
        if (i > 0 && i < 14) {
            const j = s.indexOf(' · ', i + 3);
            if (j > 0 && j < 48)
                i = j;
        }
        if (i > 0) {
            a.textContent = s.slice(0, i);
            b.className = 'tb';
            b.textContent = s.slice(i + 3).replace(/\s+·\s+/g, ' · ') + (why ? ' ' + why : '');
        }
        else {
            a.textContent = s;
            b.textContent = why ? ' ' + why : '';
        }
    }
    el.classList.toggle('long', s.length > 70);
    el.hidden = false;
    el.onclick = () => { if (el.classList.contains('long') && !el.classList.contains('full')) {
        el.classList.add('full');
        clearTimeout(toastT);
        toastT = setTimeout(() => el.hidden = true, 12000);
    }
    else
        el.hidden = true; };
    if (/kopyalandı/i.test(s))
        mvCopied();
    clearTimeout(toastT);
    toastT = setTimeout(() => el.hidden = true, k === 'er' ? Math.min(7000, 3200 + s.length * 20) : Math.min(4500, 1900 + s.length * 16));
}
let HIST = null, hCoin = '', hSide = '';
function showHist(on) {
    overlayView(on);
    mainShow(on);
    document.getElementById('histv').hidden = !on;
    document.querySelector('header').hidden = on;
    scrollTo(0, 0);
    if (!on)
        pollMarket();
}
async function openHistory(_k) {
    hCoin = '';
    hSide = '';
    showHist(true);
    const body = document.getElementById('histBody');
    body.innerHTML = `<div class="card">${skRows(6)}</div>`;
    const x = S.strategies[sel];
    document.getElementById('histTitle').textContent = 'İşlem geçmişi' + (x?.name ? ' · ' + x.name : '');
    try {
        const d = await getData('trades.json');
        let list = d.strategies?.[sel];
        if (!list && sel === 'live' && d.live_enc && pw)
            list = await unseal(d.live_enc, pw);
        HIST = (list || x?.recent || []).slice().sort((a, b) => b.ts - a.ts);
    }
    catch (e) {
        HIST = (x?.recent || []).slice();
    }
    renderHist();
}
function renderHist() {
    const body = document.getElementById('histBody');
    const all = HIST || [];
    if (!all.length) {
        body.innerHTML = `<div class="card"><div class="empty">${ic('i-list')}<div>Bu hesapta henüz işlem yok.</div></div></div>`;
        return;
    }
    const coins = [...new Set(all.map(t => t.inst))].sort();
    const rows = all.filter(t => (!hCoin || t.inst === hCoin) && (!hSide || t.side === hSide));
    const sells = rows.filter(t => t.side === 'SAT'), pnl = sells.reduce((a, t) => a + (t.pnl || 0), 0);
    let h = `<section style="margin-top:6px"><div class="hsumk"><div><b>${rows.length}</b><span>işlem</span></div><div><b>${rows.length - sells.length}</b><span>alım</span></div><div><b>${sells.length}</b><span>satış</span></div><div><b class="${cls(pnl)}">${sgn(pnl)}</b><span>TL kâr/zarar</span></div></div></section>
  <section><h2>${ic('i-coins')}Coin</h2><div class="coins4" id="hCoins"><button class="tile ${!hCoin ? 'on' : ''}" data-c=""><span class="ic">${ic('i-layers')}</span><span class="nm">Tümü</span></button>
    ${coins.map(c => `<button class="tile ${hCoin === c ? 'on' : ''}" data-c="${c}">${cico(c)}<span class="nm">${sym(c)}</span>${pq(c)}</button>`).join('')}</div></section>
  <section><h2>${ic('i-list')}İşlemler<span class="hsum"><span class="seg" id="hSide">${[['', 'Tümü'], ['AL', 'Alım'], ['SAT', 'Satış']].map(([k, n]) => `<button class="${hSide === k ? 'on' : ''}" data-s="${k}">${n}</button>`).join('')}</span></span></h2>`;
    if (!rows.length)
        h += `<div class="card"><div class="empty">${ic('i-list')}<div>Bu süzgeçte işlem yok.</div></div></div>`;
    let day = '';
    for (const t of rows) {
        const d = new Date(t.ts), dk = d.toDateString();
        if (dk !== day) {
            if (day)
                h += '</div>';
            day = dk;
            const dp = rows.filter(r => new Date(r.ts).toDateString() === dk && r.side === 'SAT').reduce((a, r) => a + (r.pnl || 0), 0);
            h += `<div class="dayh"><span>${d.toLocaleDateString(LANG === 'en' ? 'en-GB' : 'tr-TR', { day: 'numeric', month: 'long', weekday: 'long' })}</span>${dp ? `<b class="${cls(dp)}">${sgn(dp)} TL</b>` : ''}</div><div class="card list">`;
        }
        const sell = t.side === 'SAT', hm = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
        h += `<div class="row">${cico(t.inst, t.side, t.pnl < 0)}<div class="mid"><b>${sym(t.inst)}${pq(t.inst)} ${sell ? 'satıldı' : 'alındı'}</b><span>${hm} · <span class="rz">${escH(rsn(t.reason))}</span> · ${px(t.price)}</span></div>
      <div class="end"><b>${tl(t.amount, 0)}</b>${sell ? `<span class="pill ${cls(t.pnl) || 'z'}"><i>${t.pnl >= 0 ? '▲' : '▼'}</i>${nf(Math.abs(t.pnl))} TL<small>${t.pnl >= 0 ? 'kâr' : 'zarar'}</small></span>` : `<span class="pill buy">${ic('i-coins')}Alım</span>`}</div></div>`;
    }
    if (day)
        h += '</div>';
    h += '</section>';
    body.innerHTML = h;
    body.querySelectorAll('#hCoins .tile').forEach(b => b.onclick = () => { hCoin = b.dataset.c; renderHist(); });
    body.querySelectorAll('#hSide button').forEach(b => b.onclick = () => { hSide = b.dataset.s; renderHist(); });
}
document.getElementById('closeHist').onclick = () => showHist(false);
function showSettings(on) {
    overlayView(on);
    mainShow(on);
    document.getElementById('setv').hidden = !on;
    document.querySelector('header').hidden = on;
    scrollTo(0, 0);
    if (on)
        loadSettings();
    else
        pollMarket();
    navSave();
}
document.getElementById('openSet').onclick = () => showSettings(true);
document.getElementById('closeKural').onclick = () => showKural(false);
kmBind();
dnBind();
ofBind();
document.getElementById('closeSet').onclick = () => { if (draft && JSON.stringify(orig) !== JSON.stringify(clean(draft)) && !confirmLeave())
    return; showSettings(false); };
let leaveArm = 0;
function confirmLeave() { if (leaveArm)
    return true; leaveArm = 1; toast('Kaydedilmemiş değişiklik var. Çıkmak için geri tuşuna tekrar dokun.'); setTimeout(() => leaveArm = 0, 3500); return false; }
let topicPlain = '';
const swRow = (id, on, title, sub) => `<div class="sw ${on ? 'on' : ''}" id="${id}"><div class="lb"><b>${title}</b><span>${sub}</span></div><div class="track"><i></i></div></div>`;
function nSendH() {
    const n = S?.perf?.nt;
    if (!n || !(+n.ok_ts || +n.fail_ts))
        return '';
    const hm = (t) => { const d = new Date(t); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); }, bad = (+n.fail_ts || 0) > (+n.ok_ts || 0);
    return bad ? `<p class="hint"><b class="dn">Bot bildirimi ntfy'a gönderemiyor</b> <span>${escH(n.err || '')} · ${hm(+n.fail_ts)}</span> <span>Yeniden deniyor; sorun telefonda değil, botla ntfy arasında.</span></p>`
        : `<p class="hint"><span>Bot son bildirimi ntfy'a teslim etti</span> <span>${hm(+n.ok_ts)}</span> <span>Telefona düşmüyorsa ntfy uygulamasının pil kısıtlamasını kaldır ve otomatik başlatmaya izin ver.</span></p>`;
}
let NT_EDIT = false, NT_NEW = null;
function notifySection() {
    const N = draft.notify || (draft.notify = { enabled: false, topic: '', trades: true, alerts: true, daily: true, money: true, rules: true });
    const nOn = [N.money !== false, N.trades, N.alerts, N.daily, N.rules !== false].filter(Boolean).length;
    let h = accOpen('bild', 'Bildirimler', 'i-bell', 'violet', !pw ? 'Kilitli: önce gerçek hesabın kilidini aç' : N.enabled ? `Açık · ${nOn} tür bildirim` : 'Kapalı', secDirty(['notify'])) + `<div class="card">`;
    if (!pw)
        return h + `<div style="font-size:13px;color:var(--muted)">${ic('i-lock')} Bildirimleri açmak için önce ana ekranda <b>Gerçek hesap</b> kutusuna dokunup kilidi aç.</div></div>` + ACC_END;
    h += swRow('nOn', N.enabled, 'Telefona bildirim gönder', 'Olaylar anında telefonuna ve uygulamadaki zile düşer');
    if (N.enabled) {
        const T = [['nMo', N.money !== false, 'i-wallet', 'Para', 'Yatırma, çekme'], ['nTr', !!N.trades, 'i-coins', 'Al-sat', 'Alım, satım'],
            ['nAl', !!N.alerts, 'i-shield', 'Uyarılar', 'Hata, acil fren'], ['nDy', !!N.daily, 'i-day', 'Günlük özet', `09:00 · ${String(N.daily_hour ?? 21).padStart(2, '0')}:00`],
            ['nRu', N.rules !== false, 'i-rules', 'Kurallar', 'Kural değişikliği ve yedekler']];
        const mask = topicPlain ? topicPlain.slice(0, 9) + '•'.repeat(Math.max(4, topicPlain.length - 9)) : '—';
        h += `<div class="nsub">Hangi bildirimler gelsin</div>
      <div class="tiles ntiles">${T.map(([id, on, i, t, d]) => `<button type="button" class="tile ${on ? 'on' : ''}" id="${id}"><span class="ic">${ic(i)}</span><span class="nm">${t}</span><span class="pc">${d}</span><em class="ck">${ic(on ? 'i-check' : 'i-minus')}</em></button>`).join('')}</div>
      ${N.daily ? `<div class="nhour">${field(['notify.daily_hour', 'Akşam özeti saati', 'Başkatip sabah 09:00\'da ve bu saatte tüm masaların özetini gönderir', ':00', 1, 0, 23, 0])}</div>` : ''}
      <div class="nsub">Bildirim kanalı</div>
      <div class="nchan"><span class="nci">${ic('i-lock')}</span><div class="nct"><b id="nTopic" data-m="1">${mask}</b><span>Gizli tut; bu adı bilen bildirimleri görür</span></div></div>
      <div class="nbtns"><button type="button" class="btn sm" id="nShow">${ic('i-eye')}Göster</button><button type="button" class="btn sm" id="nCopy">${ic('i-copy')}Kopyala</button><button type="button" class="btn sm" id="nTest">${ic('i-bell')}Test</button></div>
      ${nSendH()}
      <div class="nsub">ntfy hesabı</div>
      ${(() => {
            const a = S?.perf?.nt?.acct, ok = NT_NEW == null && (a === 'uygulama' || a === 'gizli');
            const st = NT_NEW === '' ? 'Silinecek · Kaydet\'e bas' : NT_NEW ? 'Yeni anahtar girildi · Kaydet\'e bas' : a === 'red' ? 'Anahtar reddedildi' : ok ? 'Bağlı' : N.token ? 'Kayıtlı · bot birazdan kullanır' : 'Bağlı değil';
            const sub = NT_NEW != null ? 'Kaydettikten sonra bot yeni oturumda kullanır' : a === 'red' ? 'Bildirimler hesapsız gidiyor; yeni anahtar ekle' : a === 'uygulama' ? 'Anahtar bu uygulamadan girildi; bildirimler hesabınla gidiyor' : a === 'gizli' ? 'Anahtar GitHub gizli ayarında; bildirimler hesabınla gidiyor. Bir şey yapman gerekmiyor' : 'İsteğe bağlı: bildirimler hesapsız da gelir';
            const form = !ok || NT_EDIT;
            return `<div class="nacc ${ok ? 'ok' : a === 'red' ? 'bad' : ''}"><span class="nci">${ic(ok ? 'i-check' : 'i-lock')}</span><div><b>${st}</b><span>${sub}</span></div>${ok && !NT_EDIT ? `<button type="button" class="btn sm" id="nTokEd">Değiştir</button>` : ''}</div>
        ${form ? `<div class="ntok"><input class="inp" id="nTok" type="password" autocomplete="off" spellcheck="false" placeholder="tk_… (ntfy.sh › Hesap › Erişim belirteci)"><button type="button" class="btn sm" id="nTokOk">${ic('i-check')}Ekle</button>${N.token ? `<button type="button" class="btn sm" id="nTokDel">${ic('i-del')}Sil</button>` : ''}</div>` : ''}`;
        })()}
      <details class="setup"${N.topic ? '' : ' open'}><summary>${ic('i-phone')}Telefona kurulum (ntfy)</summary>
      <ol class="steps"><li><b>ntfy</b> uygulamasını kur: <a href="https://play.google.com/store/apps/details?id=io.heckel.ntfy" target="_blank" rel="noopener">Android</a> · <a href="https://apps.apple.com/app/ntfy/id1625396347" target="_blank" rel="noopener">iPhone</a></li>
      <li>ntfy'de <b>+</b> düğmesine dokun, <b>Kopyala</b> ile aldığın kanal adını yapıştır, <b>Abone ol</b>.</li>
      <li>Burada <b>Kaydet</b>'e bas, sonra <b>Test</b>'e dokun.</li></ol></details>`;
    }
    return h + '</div>' + ACC_END;
}
function bindNotify() {
    const N = draft.notify;
    if (!N || !pw)
        return;
    const t = (id, f) => { const e = document.getElementById(id); if (e)
        e.onclick = f; };
    t('nOn', async () => {
        N.enabled = !N.enabled;
        if (N.enabled && !topicPlain && N.topic) {
            N.enabled = false;
            toast('Kayıtlı bildirim kanalı açılamadı; sayfayı yenileyip tekrar dene');
            renderForm();
            return;
        }
        if (N.enabled && !topicPlain) {
            topicPlain = 'masal-' + Array.from(crypto.getRandomValues(new Uint8Array(12)), b => (b % 36).toString(36)).join('');
            N.topic = await seal(topicPlain, pw);
        }
        renderForm();
    });
    t('nTr', () => { N.trades = !N.trades; renderForm(); });
    t('nAl', () => { N.alerts = !N.alerts; renderForm(); });
    t('nDy', () => { N.daily = !N.daily; renderForm(); });
    t('nMo', () => { N.money = N.money === false; renderForm(); });
    t('nRu', () => { N.rules = N.rules === false; renderForm(); });
    t('nShow', () => { const e = document.getElementById('nTopic'), b = document.getElementById('nShow'); if (!e || !topicPlain)
        return; const m = e.dataset.m === '1'; e.dataset.m = m ? '0' : '1'; e.textContent = m ? topicPlain : topicPlain.slice(0, 9) + '•'.repeat(Math.max(4, topicPlain.length - 9)); b.lastChild.textContent = m ? 'Gizle' : 'Göster'; });
    t('nTokOk', async () => {
        const v = (document.getElementById('nTok')?.value || '').trim();
        if (!/^tk_[A-Za-z0-9]{10,64}$/.test(v)) {
            toast('Anahtar tk_ ile başlamalı');
            return;
        }
        N.token = await seal(v, pw);
        NT_NEW = v;
        renderForm();
        toast('Anahtar eklendi; Kaydet\'e bas');
    });
    t('nTokDel', () => { N.token = ''; NT_NEW = ''; renderForm(); });
    t('nTokEd', () => { NT_EDIT = true; renderForm(); });
    t('nCopy', () => { navigator.clipboard?.writeText(topicPlain).then(() => toast('Konu adı kopyalandı'), () => toast('Kopyalanamadı, elle seç')); });
    t('nTest', async () => {
        try {
            const r = await tfetch('https://ntfy.sh/', { method: 'POST', body: JSON.stringify({ topic: topicPlain, title: 'Masal', message: 'Test bildirimi: bağlantı çalışıyor.', tags: ['white_check_mark'] }) });
            toast(r.ok ? 'Test bildirimi gönderildi' : 'Gönderilemedi (' + r.status + ')');
        }
        catch (e) {
            toast('Gönderilemedi, bağlantını kontrol et');
        }
    });
}
const APK = window.MasalApk;
if (APK)
    try {
        const def = (o, k, v) => Object.defineProperty(o, k, { value: v, configurable: true });
        def(navigator.clipboard, 'readText', async () => { const t = APK.paste(); if (!t)
            throw new Error('pano boş'); return t; });
        def(navigator.clipboard, 'writeText', async (t) => APK.copy(String(t)));
        def(navigator, 'share', async (d) => APK.share(String(d.url || d.text || '')));
    }
    catch (e) { }
function saveFile(name, text, mime) {
    if (APK)
        return !!APK.save(name, mime, text);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type: mime + ';charset=utf-8' }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
    return true;
}
let installEvt = null;
window.addEventListener('beforeinstallprompt', e => { e.preventDefault(); installEvt = e; if (!document.getElementById('setv').hidden && draft)
    renderForm(); });
window.addEventListener('appinstalled', () => { installEvt = null; toast('Masal ana ekrana eklendi'); if (draft)
    renderForm(); });
const standalone = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone;
function themeMode() { try {
    return localStorage.getItem('masal-tema') || 'auto';
}
catch (e) {
    return 'auto';
} }
const darkMQ = matchMedia('(prefers-color-scheme: dark)');
function applyTheme() {
    const m = themeMode(), d = m === 'dark' || (m === 'auto' && darkMQ.matches);
    document.documentElement.dataset.theme = d ? 'dark' : 'light';
    document.querySelector('meta[name=theme-color]').content = d ? '#080D18' : '#EDEEEA';
    APK?.bar(d);
}
delete document.documentElement.dataset.accent;
function setTheme(m) { try {
    localStorage.setItem('masal-tema', m);
}
catch (e) { } applyTheme(); }
darkMQ.addEventListener?.('change', applyTheme);
applyTheme();
function installSection() {
    const tmn = { light: LANG === 'en' ? 'Light' : 'Açık', dark: 'Koyu', auto: 'Otomatik' }[themeMode()];
    let h = accOpen('app', 'Görünüm', 'i-palette', 'blue', `Tema ${tmn.toLocaleLowerCase(LANG === 'en' ? 'en' : 'tr')} · ${LANG === 'en' ? 'English' : 'Türkçe'} · sürüm ${APP_VERSION}${remoteVer && vcmp(remoteVer.version, APP_VERSION) > 0 ? ' · yeni sürüm var' : ''}`, false) + `<div class="card">`;
    if (APK) {
        const lk = APK.lock();
        h += `<div style="display:flex;gap:8px;align-items:center;color:var(--acc-ink);font-weight:600;font-size:13.5px">${ic('i-check')}Android uygulaması · ${escH(APK.version())}</div>
    <div class="field" style="margin-top:10px"><div class="lb"><b>Parmak izi kilidi</b><span class="h">${lk === 'none' ? 'Önce telefonuna ekran kilidi koy; sonra buradan açılır' : 'Masal açılırken ve 1 dakikadan uzun kapalı kalınca telefonunun kilidi sorulur'}</span></div>
    ${lk === 'none' ? '' : `<button class="btn sm" id="apkLock" aria-pressed="${lk === 'on'}">${ic(lk === 'on' ? 'i-lock' : 'i-minus')}${lk === 'on' ? 'Açık' : 'Kapalı'}</button>`}</div>`;
    }
    else if (standalone())
        h += `<div style="display:flex;gap:8px;align-items:center;color:var(--acc-ink);font-weight:600;font-size:13.5px">${ic('i-check')}Masal ana ekranında uygulama olarak yüklü</div>`;
    else if (installEvt)
        h += `<div style="font-size:13px;margin-bottom:10px">Masal'ı ana ekrana ekle; kendi simgesiyle uygulama gibi açılır, internet yokken de son verileri gösterir.</div><button class="btn primary" id="instBtn" style="width:100%">${ic('i-phone')}Ana ekrana ekle</button>`;
    else
        h += `<ol class="steps" style="margin-top:0"><li><b>Android (Chrome):</b> sağ üstteki ⋮ → <b>Ana ekrana ekle</b></li><li><b>iPhone (Safari):</b> Paylaş → <b>Ana Ekrana Ekle</b></li><li><b>Bilgisayar (Chrome/Edge):</b> adres çubuğundaki <b>Yükle</b> simgesi</li></ol>`;
    const tm = themeMode();
    h += `<div class="prf prs"><b>Tema</b><div class="seg mini" id="themeTiles">${[['light', 'i-sun', LANG === 'en' ? 'Light' : 'Açık'], ['dark', 'i-moon', 'Koyu'], ['auto', 'i-auto', 'Otomatik']].map(([k, i, n]) => `<button type="button" class="${tm === k ? 'on' : ''}" data-th="${k}">${ic(i)}${n}</button>`).join('')}</div></div>`;
    {
        const dm = devMode();
        h += `<div class="prf prs"><b>Cihaz</b><div class="seg mini" id="devTiles">${[['auto', 'i-auto', 'Otomatik'], ['phone', 'i-phone', 'Telefon'], ['tablet', 'i-tablet', 'Tablet'], ['desktop', 'i-desktop', 'Bilgisayar']].map(([k, i, n]) => `<button type="button" class="${dm === k ? 'on' : ''}" data-dv="${k}">${ic(i)}${n}</button>`).join('')}</div></div>`;
    }
    h += `<div class="prf prs"><b>Dil</b><div class="seg mini" id="langTiles">${[['tr', 'Türkçe'], ['en', 'English']].map(([k, n]) => `<button type="button" class="${LANG === k ? 'on' : ''}" data-lg="${k}">${ic('i-globe')}${n}</button>`).join('')}</div></div>`;
    const newer = remoteVer && vcmp(remoteVer.version, APP_VERSION) > 0;
    h += `<div class="ver"><div><b>Sürüm ${APP_VERSION}</b><span>${newer ? 'Yeni sürüm hazır: ' + remoteVer.version : 'Güncel'}${remoteVer?.date ? ' · ' + remoteVer.date.split('-').reverse().join('.') : ''}</span></div>
    <button class="btn ${newer ? 'primary' : ''}" id="verBtn">${ic('i-refresh')}${newer ? 'Güncelle' : 'Denetle'}</button></div>`;
    return h + '</div>' + ACC_END;
}
function bindInstall() {
    document.querySelectorAll('#langTiles button').forEach(t => t.onclick = async () => {
        const l = t.dataset.lg;
        if (l === LANG)
            return;
        localStore('masal_pref_ts', String(Date.now()));
        await cloudPatch(o => { o.lang = l; }, 'Dil değişti');
        setLang(l);
    });
    document.querySelectorAll('#devTiles button').forEach(t => t.onclick = () => { setDev(t.dataset.dv); document.querySelectorAll('#devTiles button').forEach(x => x.classList.toggle('on', x === t)); });
    document.querySelectorAll('#themeTiles button').forEach(t => t.onclick = () => { setTheme(t.dataset.th); localStore('masal_pref_ts', String(Date.now())); cloudPatch(o => { o.theme = t.dataset.th; }, 'Tema değişti'); document.querySelectorAll('#themeTiles button').forEach(x => x.classList.toggle('on', x === t)); });
    const v = document.getElementById('verBtn');
    if (v)
        v.onclick = () => { if (remoteVer && vcmp(remoteVer.version, APP_VERSION) > 0)
            applyUpdate();
        else
            checkVersion(true); };
    const b = document.getElementById('instBtn');
    if (b)
        b.onclick = async () => { installEvt.prompt(); await installEvt.userChoice; installEvt = null; renderForm(); };
    {
        const l = document.getElementById('apkLock');
        if (l)
            l.onclick = () => { APK.setLock(APK.lock() !== 'on'); renderForm(); toast(APK.lock() === 'on' ? 'Parmak izi kilidi açık' : 'Parmak izi kilidi kapalı'); };
    }
}
let remoteVer = null;
const vcmp = (a, b) => { const x = a.split('.').map(Number), y = b.split('.').map(Number); for (let i = 0; i < 3; i++) {
    if ((x[i] || 0) !== (y[i] || 0))
        return (x[i] || 0) - (y[i] || 0);
} return 0; };
async function checkVersion(manual) {
    const was = remoteVer?.version;
    try {
        remoteVer = await tfetch('version.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.json());
    }
    catch (e) {
        if (manual)
            toast('Sürüm bilgisi alınamadı');
        return;
    }
    const bar = document.getElementById('upbar');
    if (vcmp(remoteVer.version, APP_VERSION) > 0) {
        bar.innerHTML = `<div class="in">${ic('i-refresh')}<div><b>Yeni sürüm algılandı: ${remoteVer.version}</b><small>${(remoteVer.notes || []).slice(0, 2).join(' · ')}</small></div><button class="btn" id="upBtn">Güncelle</button></div>`;
        bar.hidden = false;
        document.getElementById('upBtn').onclick = () => { applyUpdate(); };
        upLoad().catch(() => { });
    }
    else {
        bar.hidden = true;
        if (manual)
            toast('Masal güncel: sürüm ' + APP_VERSION);
    }
    showNews();
    if (remoteVer.version !== was && !document.getElementById('setv').hidden && draft)
        renderForm();
}
function showNews() {
    const seen = localStore('masal_seen_ver') || '1.51.1';
    if (!remoteVer || remoteVer.version !== APP_VERSION)
        return;
    if (vcmp(APP_VERSION, seen) <= 0)
        return;
    const list = (remoteVer.history || [{ version: remoteVer.version, notes: remoteVer.notes }]).filter((h) => vcmp(h.version, seen) > 0).slice(0, 6);
    if (!list.length) {
        localStore('masal_seen_ver', APP_VERSION);
        return;
    }
    const q = document.getElementById('qsh');
    if (!q.hidden)
        return;
    localStore('masal_seen_ver', APP_VERSION);
    q.dataset.n = '';
    qHead('i-spark', 'Tamam');
    document.getElementById('qTitle').textContent = 'Yenilikler';
    document.getElementById('qText').innerHTML = `<div class="news">${list.map((h) => `<div><b>Sürüm ${h.version}</b><ul>${(h.notes || []).map((n) => `<li>${String(n).replace(/</g, '&lt;')}</li>`).join('')}</ul></div>`).join('')}</div>`;
    q.hidden = false;
}
let upV = '', upP = null, upGo = false, upTouch = Date.now();
function upLoad() {
    const v = String(remoteVer?.version || '');
    if (upP && upV === v)
        return upP;
    upV = v;
    const p = Promise.race([upLoad_(), new Promise((_, no) => setTimeout(no, 20000))]).catch(() => { if (upP === p)
        upP = null; });
    upP = p;
    return p;
}
async function upLoad_() {
    const C = navigator.serviceWorker;
    if (!C?.controller)
        return;
    const taken = new Promise(res => C.addEventListener('controllerchange', () => res(), { once: true }));
    for (const reg of await C.getRegistrations()) {
        if (reg.active !== C.controller)
            continue;
        await reg.update();
        const w = reg.installing || reg.waiting;
        if (!w)
            continue;
        const dead = new Promise(res => w.addEventListener('statechange', () => { if (w.state === 'redundant')
            res(); }));
        await Promise.race([taken, dead, new Promise(res => setTimeout(res, 15000))]);
    }
}
async function applyUpdate(auto = false) {
    const t0 = Date.now();
    const btn = document.getElementById('upBtn');
    if (btn && !auto) {
        btn.disabled = true;
        btn.textContent = 'Yükleniyor…';
    }
    try {
        await upLoad();
    }
    catch (e) { }
    if (auto && (upTouch > t0 || !upFree() || !upTry()))
        return;
    const u = new URL(location.href);
    u.searchParams.set('v', remoteVer?.version || String(Date.now()));
    u.searchParams.set('refresh', String(Date.now()));
    location.replace(u.toString());
}
function upFree() {
    const el = (id) => document.getElementById(id), a = document.activeElement;
    if (document.querySelector('.pinv,.swr.open') || !el('qsh').hidden)
        return false;
    if (['setv', 'histv', 'kuralv', 'masav'].some(id => !el(id).hidden))
        return false;
    if (a && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))
        return false;
    if (VIEW === 'kasa' && (KV_MODE === 't' || KV_GS || !!DU || !!KV_BUSY))
        return false;
    if (DN_BUSY || KM_BUSY || nBusy || AS.busy || DN_ON && dnEdit() && dnDirty())
        return false;
    return !netW && Date.now() - netWT > 300000;
}
function upTry() {
    try {
        const v = String(remoteVer?.version || ''), o = JSON.parse(localStorage.getItem('masal_up') || 'null'), n = o?.v === v ? +o.n || 0 : 0;
        if (n >= 3 || n && Date.now() - (+o.t || 0) < 600000)
            return false;
        localStorage.setItem('masal_up', JSON.stringify({ v, n: n + 1, t: Date.now() }));
        return true;
    }
    catch (e) {
        return false;
    }
}
async function upAuto(back = false) {
    if (upGo || document.hidden || !remoteVer || vcmp(remoteVer.version, APP_VERSION) <= 0)
        return;
    if (!back && Date.now() - upTouch < 30000 || !upFree())
        return;
    upGo = true;
    try {
        await applyUpdate(true);
    }
    finally {
        upGo = false;
    }
}
['pointerdown', 'touchmove', 'keydown', 'wheel'].forEach(n => addEventListener(n, () => { upTouch = Date.now(); }, { passive: true, capture: true }));
setInterval(() => { if (!document.hidden)
    checkVersion().then(() => upAuto()); }, 60000);
setInterval(() => upAuto(), 10000);
let upAway = 0;
document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
        upAway = Date.now();
        return;
    }
    const back = Date.now() - upAway > 5000, t = Date.now();
    checkVersion().then(() => upAuto(back && upTouch < t));
});
checkVersion();
setInterval(() => { if (!document.hidden)
    updLine(); }, 1000);
let splashT0 = Date.now();
function hideSplash() {
    const sp = document.getElementById('splash');
    if (!sp || sp.classList.contains('out'))
        return;
    setTimeout(() => { sp.classList.add('out'); setTimeout(() => sp.remove(), 400); }, Math.max(0, 450 - (Date.now() - splashT0)));
}
setTimeout(hideSplash, 4000);
document.getElementById('logo').onclick = () => { const l = document.querySelector('#logo .lg'); const c = l.cloneNode(true); c.classList.remove('done'); l.replaceWith(c); setTimeout(() => c.classList.add('done'), 1600); };
if ('serviceWorker' in navigator && location.protocol === 'https:')
    navigator.serviceWorker.register('sw.js').catch(() => { });
document.getElementById('save').onclick = () => save();
document.getElementById('undo').onclick = () => { draft = JSON.parse(JSON.stringify(orig)); renderForm(); };
mvKur();
(async () => { await initLang(); await openLink(); load(); })();
let backExit = 0;
function backLayer() {
    const pin = document.querySelector('.pinv:not(.out) [data-k="x"]');
    if (document.querySelector('.pinv:not(.out)')) {
        if (pin && pin.textContent)
            pin.click();
        return true;
    }
    const q = document.getElementById('qsh');
    if (!q.hidden) {
        q.hidden = true;
        return true;
    }
    const sw = document.querySelectorAll('.swr.open');
    if (sw.length) {
        swOpen = '';
        sw.forEach(w => w.classList.remove('open'));
        return true;
    }
    if (!document.getElementById('setv').hidden) {
        document.getElementById('closeSet').click();
        return true;
    }
    if (!document.getElementById('histv').hidden) {
        showHist(false);
        return true;
    }
    if (!document.getElementById('kuralv').hidden) {
        showKural(false);
        return true;
    }
    if (!document.getElementById('masav').hidden) {
        showMasa(false);
        return true;
    }
    if (!document.getElementById('ofisv').hidden) {
        showOfis(false);
        return true;
    }
    if (VIEW === 'kasa' && (KV_MODE === 't' || KV_GS || DU || XJ_ON)) {
        kvClose();
        XJ_ON = '';
        renderXfer();
        return true;
    }
    if (ofBack())
        return true;
    if (VIEW !== 'home') {
        showView('home');
        return true;
    }
    return false;
}
history.pushState({ masal: 1 }, '');
addEventListener('popstate', () => {
    if (backLayer()) {
        history.pushState({ masal: 1 }, '');
        return;
    }
    if (Date.now() - backExit < 2000) {
        history.back();
        return;
    }
    backExit = Date.now();
    toast('Çıkmak için geri tuşuna tekrar bas');
    history.pushState({ masal: 1 }, '');
});
let navReady = false;
let navT = 0;
function navSave() { clearTimeout(navT); navT = setTimeout(navSave_, 120); }
addEventListener('pagehide', () => navSave_());
function navSave_() { if (!navReady)
    return; try {
    sessionStorage.setItem('masal_nav', JSON.stringify({ v: VIEW, of: OF_ON ? 1 : OF_RET ? 2 : 0, set: !document.getElementById('setv').hidden, stab: STAB, y: Math.round(scrollY) }));
}
catch (e) { } }
{
    let t = 0;
    addEventListener('scroll', () => { clearTimeout(t); t = setTimeout(navSave, 250); }, { passive: true });
}
(function navRestore() {
    let n = null;
    try {
        n = JSON.parse(sessionStorage.getItem('masal_nav') || 'null');
    }
    catch (e) { }
    if (!n) {
        navReady = true;
        return;
    }
    setTimeout(() => {
        if (n.set) {
            STAB = n.stab || 'spot';
            showSettings(true);
        }
        else if ((n.of === 1 || n.of === 2 && n.v === 'home') && !isGuest())
            showOfis(true);
        else if (n.v && n.v !== 'home')
            showView(n.v);
        if (n.of === 2 && n.v !== 'home' && !isGuest()) {
            VIEW = n.v;
            OF_RET = true;
            ofBar();
        }
        navReady = true;
        let k = 0;
        const go = () => { scrollTo(0, n.y || 0); if (++k < 6 && Math.abs(scrollY - (n.y || 0)) > 4)
            setTimeout(go, 400); };
        setTimeout(go, 300);
    }, 60);
})();
const CLIP_OPEN = new Set();
function clipList(id, n) {
    const el = document.getElementById(id);
    if (!el)
        return;
    const rows = [...el.children].filter(c => c.classList.contains('row'));
    let b = el.querySelector(':scope>.clipb');
    const open = CLIP_OPEN.has(id);
    rows.forEach((r, i) => { const h = !open && i >= n; if (r.hidden !== h)
        r.hidden = h; });
    if (rows.length <= n) {
        b?.remove();
        return;
    }
    if (!b) {
        b = document.createElement('button');
        b.type = 'button';
        b.className = 'clipb';
    }
    if (b !== el.lastElementChild)
        el.appendChild(b);
    const h = open ? `${ic('i-chev')}Daha az göster` : `${ic('i-chev')}${rows.length - n} tane daha göster`;
    if (b._h !== h) {
        b.innerHTML = h;
        b._h = h;
    }
    b.onclick = () => { open ? CLIP_OPEN.delete(id) : CLIP_OPEN.add(id); clipList(id, n); };
}
const AS_LS = 'masal-asistan-zeka', AS_18 = '18-asistan-zeka';
const AS_MODEL = ['gemini-2.5-flash', 'gemini-flash-latest'];
const AS = { h: [], busy: false };
function asKey() {
    for (const [n, src] of [[AS_LS, 'masal'], [AS_18, '18']]) {
        try {
            const j = JSON.parse(localStorage.getItem(n) || 'null');
            if (j && typeof j.k === 'string' && j.k.length > 20 && j.on !== false)
                return { k: j.k, src };
        }
        catch (e) { }
    }
    return null;
}
function asCtx() {
    const s = S || {}, L = s.strategies?.live, G = s.gspotr;
    const cut = (a, n) => (a || []).slice(0, n);
    const o = {
        simdi: new Date().toLocaleString('tr-TR'), veri_zamani: s.updated, bot_surum: s.bot_ver,
        piyasa: s.piyasa, haber_yasaklari: s.haber?.bans,
        spot_tr: L && !L.locked ? { para_tl: liveEquity(L), bugun_tl: L.today_pnl, acil_fren: L.halted, beklemede: L.paused, gunluk_sinir: L.blocked_today,
            pozisyonlar: L.positions, son_islemler: cut(L.recent, 10), kayit: cut(L.log, 12), izleme: cut(L.watch?.items, 12) } : 'kilitli ya da yok',
        global_spot: G ? { durdu: G.halt, nakit: G.cash, pozisyonlar: G.positions, son_islemler: cut(G.trades, 10) } : 'kilitli ya da yok',
        global_aday: cut(s.gspot?.watch, 10),
        simya: (() => { const M = typeof mmR === 'function' && !(typeof mmLocked === 'function' && mmLocked()) ? mmR() : null; return M ? { deger: M.value, kapi: '', durdu: M.dead || '', pozisyonlar: cut(M.positions, 8), son_islemler: cut(M.trades, 8) } : 'kilitli ya da yok'; })(),
        ...Object.fromEntries(['k', 'h'].map(k => { const r = dnR(k); return [k === 'h' ? 'hisse' : 'atilim', r ? { acik: r.on, para: r.equity, kz_usdt: deskNet(DN_M[k].net), durdu: r.dead || '', pozisyonlar: cut(r.positions, 6), son_islemler: cut(r.trades, 8), kayit: cut(r.log, 10) } : 'yok']; })),
        alkac: s.alkac || null,
    };
    let t = '';
    try {
        t = JSON.stringify(o);
    }
    catch (e) { }
    try {
        const d = document.createElement('div');
        d.innerHTML = MS_ALL.map(k => `<p>${MS[k][0]}: ${msState(k)[0]}. ${msGates(k).map(g => `${g[0]} ${g[1] ? 'açık' : 'KAPALI'} (${g[2]})`).join('; ')}</p>`).join('');
        t += '\nMASALAR VE ALIM KAPILARI: ' + (d.textContent || '').replace(/\s+/g, ' ').slice(0, 3500);
    }
    catch (e) { }
    return t.slice(0, 16000);
}
const AS_SYS = () => `Sen Masal adlı kişisel kripto botunun asistanısın. Kullanıcı botun sahibi Mustafa. Bot OKX TR spot, OKX Global spot, Atılım (kripto vadeli), Hisse (hisse vadelisi) ve Simya masalarında gerçek parayla işlem yapar. Yeni işlemler tek kuralla açılır: hızlı giriş, hızlı kâr al, zarar kes ve süre sınırı; vadeli masalarda kâr kademeyle alınır.
Görevin: aşağıdaki güncel bot verisine bakarak soruları Türkçe, kısa ve düz yazıyla (madde işareti ve kalın yazı yok, en çok 6 cümle) cevaplamak: bot neden aldı ya da almadı, açık pozisyonlar nasıl, ajanlar ne diyor, bugün ne oldu.
Kurallar: Yalnız verideki bilgiye dayan; veride yoksa "veride göremiyorum" de, uydurma. Sen işlem açamaz, kapatamaz, emir iptal edemez, ayar değiştiremezsin; böyle bir istek gelirse bunu uygulamada kendisinin yapabileceğini söyle. Kesin kazanç vaat etme. Tutarlarda birimi yaz (TL ya da USDT).
GÜNCEL BOT VERİSİ:\n${asCtx()}`;
async function asAsk(q) {
    const key = asKey();
    if (!key)
        throw new Error('anahtar yok');
    const contents = [...AS.h.slice(-8), { r: 'user', t: q }].map(m => ({ role: m.r, parts: [{ text: m.t }] }));
    let last = '';
    for (const m of AS_MODEL) {
        const body = { system_instruction: { parts: [{ text: AS_SYS() }] }, contents, generationConfig: { temperature: 0.3, maxOutputTokens: 700 } };
        if (m === 'gemini-2.5-flash')
            body.generationConfig.thinkingConfig = { thinkingBudget: 0 };
        const ac = new AbortController(), tm = setTimeout(() => ac.abort(), 25000);
        try {
            const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${m}:generateContent`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'x-goog-api-key': key.k }, body: JSON.stringify(body), signal: ac.signal });
            if (r.status === 400 || r.status === 401 || r.status === 403) {
                last = 'Anahtar kabul edilmedi';
                break;
            }
            if (!r.ok) {
                last = `Model cevap vermedi (${r.status})`;
                continue;
            }
            const j = await r.json(), t = (j?.candidates?.[0]?.content?.parts || []).map((p) => p.text || '').join('').trim();
            if (t)
                return t.replace(/\*\*?|__|`+|^#+\s*/gm, '').replace(/^\s*[-•]\s+/gm, '· ');
            last = 'Boş cevap geldi';
        }
        catch (e) {
            last = 'Bağlantı kurulamadı';
        }
        finally {
            clearTimeout(tm);
        }
    }
    throw new Error(last || 'Cevap alınamadı');
}
function openAsst() {
    const q = document.getElementById('qsh');
    q.dataset.n = '';
    qHead('i-spark', 'Kapat');
    document.getElementById('qTitle').textContent = 'Asistan';
    const box = document.getElementById('qText'), key = asKey();
    if (!key) {
        box.innerHTML = `<div class="xfs asst"><p class="xnote">Asistan botun verisini okuyup sorularını açıklar. Google AI Studio (Gemini) anahtarını bir kez yapıştır; yalnız bu telefonda saklanır, hiçbir yere yazılmaz.</p>
      <label class="gbin askey">${ic('i-lock')}<input id="asKeyIn" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Anahtarı yapıştır"><button type="button" class="aspaste" id="asPaste">${ic('i-copy')}Yapıştır</button></label>
      <button class="btn primary xgo" id="asSave">${ic('i-check')}Kaydet</button>
      <p class="hint">Asistan yalnız okur: işlem açamaz, kapatamaz, ayar değiştiremez.</p></div>`;
        const inp = document.getElementById('asKeyIn');
        document.getElementById('asPaste').onclick = async () => { try {
            inp.value = (await navigator.clipboard.readText()).trim();
        }
        catch (e) {
            inp.focus();
            toast('Panodan okunamadı; uzun basıp yapıştır');
        } };
        document.getElementById('asSave').onclick = () => {
            const v = inp.value.trim();
            if (v.length < 20) {
                toast('Anahtar eksik görünüyor');
                return;
            }
            try {
                localStorage.setItem(AS_LS, JSON.stringify({ k: v, on: true }));
            }
            catch (e) {
                toast('Anahtar kaydedilemedi');
                return;
            }
            toast('Anahtar kaydedildi');
            openAsst();
        };
        q.hidden = false;
        return;
    }
    const draw = () => {
        const log = document.getElementById('asLog');
        if (!log)
            return;
        log.innerHTML = AS.h.length ? AS.h.map(m => `<div class="asm ${m.r === 'user' ? 'me' : 'ai'}">${escH(m.t).replace(/\n/g, '<br>')}</div>`).join('') + (AS.busy ? `<div class="asm ai wait"><i class="spn"></i>Düşünüyor…</div>` : '')
            : `<div class="asempty">${['Bot bugün neden almadı?', 'Açık pozisyonlarım nasıl?', 'Ajanlar şu an ne diyor?', 'Bugün ne oldu?'].map(s => `<button type="button" class="assug">${s}</button>`).join('')}</div>`;
        log.querySelectorAll('.assug').forEach(b => b.onclick = () => send(b.textContent || ''));
        log.scrollTop = log.scrollHeight;
    };
    const send = async (t) => {
        t = t.trim();
        if (!t || AS.busy)
            return;
        AS.h.push({ r: 'user', t });
        AS.busy = true;
        draw();
        const inp = document.getElementById('asIn');
        if (inp)
            inp.value = '';
        try {
            AS.h.push({ r: 'model', t: await asAsk(t) });
        }
        catch (e) {
            AS.h.push({ r: 'model', t: `${e?.message || 'Hata'}. Biraz sonra tekrar dene.` });
        }
        AS.busy = false;
        AS.h = AS.h.slice(-20);
        draw();
    };
    box.innerHTML = `<div class="xfs asst"><div class="aslog" id="asLog"></div>
    <div class="asrow"><input id="asIn" type="text" autocomplete="off" placeholder="Botla ilgili sor…" enterkeyhint="send"><button type="button" class="btn primary" id="asGo">${ic('i-spark')}Sor</button></div>
    <div class="asfoot"><span>Yalnız okur, işlem yapmaz</span>${key.src === 'masal' ? `<button type="button" id="asDel">Anahtarı sil</button>` : ''}</div></div>`;
    const inp = document.getElementById('asIn');
    inp.onkeydown = e => { if (e.key === 'Enter')
        send(inp.value); };
    document.getElementById('asGo').onclick = () => send(inp.value);
    const del = document.getElementById('asDel');
    if (del)
        del.onclick = () => { try {
            localStorage.removeItem(AS_LS);
        }
        catch (e) { } AS.h = []; toast('Anahtar silindi'); openAsst(); };
    draw();
    q.hidden = false;
}
document.getElementById('asstBtn')?.addEventListener('click', openAsst);
document.addEventListener('click', e => { if (e.target.closest?.('#masaAsk'))
    openAsst(); });
const TC_LS = 'masal_trade_seen';
let TC_Q = [], TC_ON = false;
function tradeEvents() {
    const s = S || {}, out = [];
    const L = s.strategies?.live;
    if (L && !L.locked)
        for (const t of (L.recent || []).slice(0, 10))
            out.push({ ts: t.ts, k: t.side === 'AL' ? 'al' : (t.pnl || 0) >= 0 ? 'kar' : 'zar', dk: 'Spot', t: `${t.side === 'AL' ? 'Alındı' : 'Satıldı'} · ${sym(t.inst)}`, v: t.side === 'AL' ? tl(t.amount, 0) : `${sgn(t.pnl || 0)} TL` });
    const F = s.levr;
    if (F) {
        for (const t of (F.trades || []).slice(0, 10))
            out.push({ ts: t.ts, k: (t.pnl || 0) >= 0 ? 'kar' : 'zar', dk: 'Eski Futures', t: `Kapandı · ${t.sym} ${t.side === 'UZUN' ? 'uzun' : 'kısa'}`, v: `${sgn(t.pnl || 0)} USDT` });
    }
    const G = s.gspotr;
    if (G)
        for (const t of (G.trades || []).slice(0, 10))
            out.push({ ts: t.ts, k: t.side === 'AL' ? 'al' : (t.pnl || 0) >= 0 ? 'kar' : 'zar', dk: 'Global', t: `${t.side === 'AL' ? 'Alındı' : 'Satıldı'} · ${t.sym}`, v: t.side === 'AL' ? U(t.usd || 0, 2) : `${sgn(t.pnl || 0)} USDT` });
    const R = typeof mmR === 'function' && !(typeof mmLocked === 'function' && mmLocked()) ? mmR() : null;
    if (R)
        for (const t of (R.trades || []).slice(0, 10))
            out.push({ ts: +t.ts, k: t.side === 'AL' ? 'al' : (t.pnl || 0) >= 0 ? 'kar' : 'zar', dk: 'Simya', t: `${t.side === 'AL' ? 'Alındı' : 'Satıldı'} · ${t.sym || '?'}`, v: t.side === 'AL' ? U(+t.usd || 0, 2) : `${sgn(t.pnl || 0)} USDT` });
    for (const k of ['k', 'h']) {
        const D = dnR(k), dk = DN_M[k].nm;
        if (!D)
            continue;
        for (const t of (D.trades || []).slice(0, 20))
            out.push({ ts: +t.ts, k: (t.pnl || 0) >= 0 ? 'kar' : 'zar', dk, t: `${t.part ? 'Kademe satıldı' : 'Kapandı'} · ${t.sym} ${t.side === 'UZUN' ? 'uzun' : 'kısa'}`, v: `${sgn(t.pnl || 0)} USDT` });
        for (const [ts, , m] of (D.log || []).filter((l) => l[1] === 'buy').slice(0, 15))
            out.push({ ts, k: 'al', dk, t: `${/^EKLE/.test(m) ? 'Eklendi' : 'Açıldı'} · ${String(m).replace(/^(AÇ|EKLE) /, '').split(' · ')[0]}`, v: '' });
    }
    return out.filter(e => +e.ts > 0).sort((a, b) => a.ts - b.ts);
}
function tradeWatch() {
    const ev = tradeEvents();
    if (!ev.length)
        return;
    const max = ev[ev.length - 1].ts, seen = +(localStore(TC_LS) || 0);
    localStore(TC_LS, String(Math.max(max, seen)));
    if (!seen)
        return;
    const fresh = ev.filter(e => e.ts > seen && Date.now() - e.ts < 6 * 3600e3).slice(-3);
    if (fresh.length) {
        TC_Q.push(...fresh);
        if (!TC_ON)
            tcNext();
    }
}
function tcNext() {
    const e = TC_Q.shift();
    if (!e) {
        TC_ON = false;
        return;
    }
    TC_ON = true;
    let el = document.getElementById('tcard');
    if (!el) {
        el = document.createElement('div');
        el.id = 'tcard';
        document.body.appendChild(el);
    }
    el.className = 'tcard tc-' + e.k;
    el.innerHTML = `<span class="tci">${ic(e.k === 'al' ? 'i-buy' : e.k === 'kar' ? 'i-check' : 'i-sell')}</span><span class="tct"><small>${escH(e.dk)} · ${masaClock(e.ts)}</small><b>${escH(e.t)}</b></span>${e.v ? `<em>${escH(e.v)}</em>` : ''}`;
    el.onclick = () => { el.classList.remove('on'); };
    void el.offsetWidth;
    el.classList.add('on');
    setTimeout(() => { el.classList.remove('on'); setTimeout(tcNext, 350); }, 4800);
}
const byPos = (a) => {
    const m = new Map();
    let i = 0;
    for (const t of a || []) {
        if (!t || !isFinite(+t.pnl))
            continue;
        const o = t.open || t.bts, k = o ? `${t.mint || t.sym || t.inst}|${t.side}|${o}` : `#${i++}`;
        m.set(k, (m.get(k) || 0) + (+t.pnl || 0));
    }
    return [...m.values()];
};
const winP = (a) => a.length ? a.filter(v => v > 0).length / a.length * 100 : null;
const cntW = (k, n, w, known = 0) => { const L = ledR(k); return L && +L.n > n && (!n || Math.abs(+L.pnl - known) >= .1) ? { cnt: +L.n, win: +L.win / +L.n * 100 } : { cnt: n, win: n ? w : null }; };
function deskData(sc) {
    const d7 = new Date().setHours(0, 0, 0, 0) - 6 * 864e5, wk = (a, all) => { const n = byPos((a || []).filter((t) => +t?.ts >= d7)).length; return (all || []).length >= 40 && all.every((t) => +t?.ts >= d7) ? n + '+' : n; };
    const day = (a, f = () => true) => (a || []).filter((t) => t && isFinite(+t.pnl) && f(t)).map((t) => [+t.ts || 0, +t.pnl || 0]);
    const win = (a) => a.length ? a.filter(t => t[1] > 0).length / a.length * 100 : null;
    if (sc === 'sp') {
        const x = S?.strategies?.live;
        if (!x || x.locked)
            return null;
        const eq = liveEquity(x), sells = (x.recent || []).filter((t) => t?.side === 'SAT');
        const tr = (x.dlog || []).length ? x.dlog.map((d) => [new Date(d.day + 'T12:00:00').getTime(), +d.net || 0]) : day(x.recent, (t) => t.side === 'SAT');
        return { k: 'sp', n: 'Spot', i: 'i-coins', val: eq, cur: 'tl', today: (+x.today_pnl || 0) + spotMove(x), total: deskNet('spot') || 0, inPos: (x.positions || []).reduce((a, p) => a + (+p.value || 0), 0),
            pos: (x.positions || []).map((p) => +p.pnl || 0), tr, st: deskShort('spot') || 'çalışıyor', on: !deskShort('spot'),
            ...cntW('spot', Math.max(+x.trades || 0, sells.length), x.win_rate ?? win(day(x.recent, (t) => t.side === 'SAT')), +x.realized || 0), n7: sells.filter((t) => +t.ts >= d7).length + ((x.recent || []).length >= 40 && x.recent.every((t) => +t.ts >= d7) ? '+' : '') };
    }
    if (sc === 'gl') {
        const G = liveG(S?.gspotr), gs = S?.settings?.gspot || {};
        if (!G)
            return null;
        const tr = day(G.trades, (t) => t.side === 'SAT'), d0 = new Date().setHours(0, 0, 0, 0);
        return { k: 'gl', n: 'Global', i: 'i-globe', val: Math.max(0, gReal(G)), cur: 'usd', today: tr.filter(t => t[0] >= d0).reduce((a, t) => a + t[1], 0), total: deskNet('global') || 0,
            inPos: (G.positions || []).reduce((a, p) => a + (+p.val || 0), 0), pos: (G.positions || []).map((p) => +p.pnl || 0), tr, ...cntW('global', +G.sells || tr.length, G.win_rate ?? win(tr), +G.realized || 0),
            st: gs.on === false ? 'kapalı' : deskShort('global') || 'çalışıyor', on: gs.on !== false && !deskShort('global') };
    }
    if (sc === 'mm') {
        if (typeof mmR !== 'function' || (typeof mmLocked === 'function' && mmLocked()))
            return null;
        const R = mmR(), v = mmSet();
        if (!R)
            return null;
        const tr = day(R.trades, (t) => t.side === 'SAT'), d0 = new Date().setHours(0, 0, 0, 0), P = R.positions || [], PM = byPos((R.trades || []).filter((t) => t.side === 'SAT'));
        return { k: 'mm', n: 'Simya', i: 'i-bolt', val: +R.value || 0, cur: 'usd', today: tr.filter(t => t[0] >= d0).reduce((a, t) => a + t[1], 0), total: deskNet('simya') || 0,
            inPos: P.reduce((a, p) => a + (+p.val || +p.value || 0), 0), pos: P.map(mmPl), tr, n7: wk((R.trades || []).filter((t) => t.side === 'SAT'), R.trades), ...cntW('simya', R.npos ?? PM.length, R.npos != null ? R.win_rate : winP(PM), (R.coins || []).reduce((a, c) => a + (+c.realized || 0), 0)),
            st: !v.on ? 'kapalı' : !v.wallet ? 'cüzdanı bağla' : !v.real ? 'gerçek masa kapalı' : R.dead ? 'durdu' : (mmState()[2] ? 'ajanlar avda' : mmState()[0].toLocaleLowerCase('tr')),
            on: mmState()[2] };
    }
    return null;
}
const NK = { al: ['AL', 'i-buy'], sat: ['SAT', 'i-sell'], zar: ['SAT', 'i-sell'], err: ['HATA', 'i-stop'], blk: ['ENGEL', 'i-lock'], warn: ['UYARI', 'i-bell'], sync: ['EŞLEŞME', 'i-check'], xfer: ['AKTARIM', 'i-wallet'], not: ['BİLGİ', 'i-info'] };
function noteKind(k, t) {
    if (k === 'buy')
        return 'al';
    if (k === 'exit')
        return /\+/.test(t) ? 'sat' : 'zar';
    if (/^HATA|failed|error|alınamıyor/i.test(t))
        return 'err';
    if (/eşleştir/i.test(t))
        return 'sync';
    if (/fon hesab|işlem hesabına|aktar|transfer/i.test(t))
        return 'xfer';
    if (k === 'risk' || /^(ENGEL|DUR)/.test(t))
        return 'blk';
    if (/uyarı|dikkat/i.test(t))
        return 'warn';
    return 'not';
}
function noteTag(k, tag) {
    const n = NK[k] || NK.not;
    return `<em class="ft ${NK[k] ? k : 'not'}">${ic(n[1])}<span>${tag || n[0]}</span></em>`;
}
function trErr(t) {
    const s = String(t).replace(/All operations failed\.?\s*/i, '');
    const c = s.indexOf(': ');
    let head = c > 0 ? s.slice(0, c) : '', body = (c > 0 ? s.slice(c + 2) : s).replace(/^\d{1,6}:\s*/, '');
    const M = [
        [/minimum (order )?(amount|size)|less than the minimum|minSz/i, 'en küçük emir tutarının altında; bakiye yetince yeniden dener'],
        [/insufficient|not enough|balance is not/i, 'bakiye yetersiz'],
        [/too many requests|rate limit/i, 'borsa istek sınırı; kısa süre sonra yeniden dener'],
        [/timed? ?out|timeout/i, 'borsa zamanında yanıt vermedi'],
        [/suspend|not available for trading|does ?n.t exist|does not exist/i, 'coin şu an işleme kapalı'],
        [/price.*(limit|deviat|range)|(limit|deviat).*price/i, 'fiyat borsanın izin verdiği aralığın dışında'],
        [/lot size|multiple of|precision|order quantity/i, 'miktar borsanın adım kuralına uymuyor'],
        [/leverage/i, 'kaldıraç kuralına uymuyor'],
        [/position.*(not exist|doesn)/i, 'borsada böyle bir pozisyon yok'],
    ];
    for (const [re, tr] of M)
        if (re.test(body)) {
            body = tr;
            break;
        }
    head = head.replace(/^alım (\S+)$/i, '$1 alımı').replace(/^satış (\S+)$/i, '$1 satışı');
    return head ? `${head}: ${body}` : body;
}
function fChips(html) {
    const ps = String(html).replace(/%(\d+)(?:'|&#39;|&#x27;|&apos;)i satıldı, kalanı /g, '%$1 satıldı · kalanı ').split(' · ').map(x => x.trim()).filter(Boolean);
    if (!ps.length)
        return '';
    return `<span class="fcs">${ps.map(x => {
        const t = x.replace(/<[^>]+>/g, '');
        const c = /^(stop|zarar durdur|borsada zarar|zarar kes|likidite çekildi|iz süren stop|başa baş)/i.test(t) ? 'fc-dn' : /^kâr al/i.test(t) ? 'fc-up' : /satıldı$/.test(t) ? 'fc-ac' : /^(hedef|kâr al)/i.test(t) ? 'fc-up' : /^(teminat|tutar|\d[\d.,]* sözleşme)/i.test(t) ? 'fc-ac'
            : /^sebep:/i.test(t) ? 'fc-sb' : /tuttu$|^\d+ (sa|dk|gün)$/.test(t) ? 'fc-tm' : /^(%|[+−-]%)/.test(t) ? 'fc-pc' : '';
        const y = x.replace(/^sebep: /i, ''), w = y.replace(/<[^>]+>/g, '').length > 14 ? ' fc-w' : '';
        return `<span class="fc ${c}${w}">${y}</span>`;
    }).join('')}</span>`;
}
const opnShort = (t) => String(t).replace(/borsada zarar durdur ([^\s/·]+)\s*\/\s*kâr al ([^\s·]+)/, 'stop $1 · hedef $2').replace(/borsada zarar durdur/, 'stop');
function fDay(ts) {
    const d0 = new Date().setHours(0, 0, 0, 0), d = new Date(ts);
    d.setHours(0, 0, 0, 0);
    const t = +d;
    return t >= d0 ? 'Bugün' : t >= d0 - 86400000 ? 'Dün' : `${String(d.getDate()).padStart(2, '0')}.${String(d.getMonth() + 1).padStart(2, '0')}`;
}
const trNum = (t) => String(t).replace(/\b\d{1,3}(?:,\d{3})+(?!\.\d)(?=[\s\u00a0]?(?:USDT|USDC|TL)\b)/g, m => m.replace(/,/g, '.')).replace(/\b\d{1,3}(?:,\d{3})+\.\d+(?=[\s\u00a0]?(?:USDT|USDC|TL)\b)/g, m => m.replace(/,/g, '\u0001').replace('.', ',').replace(/\u0001/g, '.'))
    .replace(/(zarar durdur|kâr al|hedef|ortalama|@) (\d+(?:\.\d+)?)(?!\d|[,.]\d|[%×x]|[\s\u00a0]?(?:TL|USDT|ATR|saat|coin))/g, (_, a, v) => a + ' ' + (+v >= 1000 ? nf(+v, v.includes('.') ? 1 : 0) : v.replace('.', ',')))
    .replace(/\b(\d+)\.(\d+)(?=[\s\u00a0]?(?:USDT|USDC|USD|SOL|TL|ATR)\b)/g, '$1,$2').replace(/%([+\-−]?)(\d+)\.(\d+)/g, '%$1$2,$3');
function feedRows(rows0, n = 30) {
    const rows = rows0.map(r => [r[0], r[1], r[2], trNum(r[3])]);
    const g = [];
    const nm = (t) => /^<span class="fh"><b>([^<]{1,24})<\/b>:([\s\S]*)$/.exec(t);
    for (const [ts, k, tag, txt] of rows) {
        const l = g[g.length - 1];
        if (l && l.k === k && fDay(l.t0) === fDay(ts)) {
            if (l.txt === txt) {
                l.n++;
                l.t0 = ts;
                continue;
            }
            const a = k === 'blk' ? nm(l.txt0) : null, b = a ? nm(txt) : null;
            if (a && b && a[2] === b[2]) {
                if (!l.names.includes(b[1]))
                    l.names.push(b[1]);
                l.n++;
                l.t0 = ts;
                l.txt = `<span class="fh"><b>${l.names.slice(0, 3).join(', ')}${l.names.length > 3 ? ` +${l.names.length - 3}` : ''}</b>:${a[2]}`;
                continue;
            }
        }
        if (g.length >= n)
            break;
        const m0 = nm(txt);
        g.push({ ts, t0: ts, k, tag, txt, txt0: txt, names: m0 ? [m0[1]] : [], n: 1 });
    }
    const multi = g.length > 0 && (fDay(g[0].ts) !== 'Bugün' || fDay(g[0].ts) !== fDay(g[g.length - 1].ts));
    let prev = '';
    return g.map(r => {
        const d = fDay(r.ts), sep = multi && d !== prev ? `<div class="fday"><span>${d}</span></div>` : '';
        prev = d;
        return `${sep}<div class="fr"><time>${masaClock(r.ts)}</time>${noteTag(r.k, r.tag)}<div>${r.txt}${r.n > 1 ? `<small class="rep">${r.n} kez · ${masaClock(r.t0)}–${masaClock(r.ts)}</small>` : ''}</div></div>`;
    }).join('');
}
function noteFeed(log, strip, id = '') {
    const rows = [];
    for (const [ts, k, t] of log) {
        const kind = noteKind(k, String(t));
        let txt = String(t).replace(strip, '');
        if (kind === 'err' || kind === 'blk')
            txt = trErr(txt);
        rows.push([ts, kind, '', feedTxt(txt)]);
    }
    return rows.length ? nBar(id, rows.length) + feedRows(rows, nOf(id) || 99) : '';
}
let netT = 0;
function netBack() {
    if (document.hidden || Date.now() - netT < 3000)
        return;
    netT = Date.now();
    try {
        if (S)
            load(true);
    }
    catch (e) { }
    try {
        pollMarket();
    }
    catch (e) { }
    try {
        checkVersion();
    }
    catch (e) { }
}
window.addEventListener('online', () => setTimeout(netBack, 600));
try {
    navigator.connection?.addEventListener?.('change', () => setTimeout(netBack, 900));
}
catch (e) { }
function devMode() { try {
    return localStorage.getItem('masal-cihaz') || 'auto';
}
catch (e) {
    return 'auto';
} }
function applyDev() {
    const m = devMode(), W = { tablet: 820, desktop: 1280 }[m] || 0, vp = document.querySelector('meta[name=viewport]');
    document.documentElement.dataset.dev = m;
    const small = matchMedia('(pointer:coarse)').matches && Math.min(screen.width, screen.height) < (W || 1e9);
    if (vp)
        vp.content = W && small ? `width=${W}, viewport-fit=cover` : 'width=device-width, initial-scale=1, viewport-fit=cover';
    setTimeout(fitGuard, 300);
}
function setDev(m) { try {
    localStorage.setItem('masal-cihaz', m);
}
catch (e) { } applyDev(); }
let fitT = 0;
function fitGuard() {
    clearTimeout(fitT);
    fitT = window.setTimeout(() => {
        const W = document.documentElement.clientWidth;
        document.querySelectorAll('main:not([hidden]) *').forEach(el => {
            if (el.offsetWidth > W + 1 && !el.closest('svg')) {
                el.style.maxWidth = '100%';
                el.style.overflowX = 'auto';
            }
        });
    }, 120);
}
window.addEventListener('resize', fitGuard);
try {
    applyDev();
}
catch (e) { }
const AC_ROOT = '#homev,#mainv,#gspotv,#denv,#memev,#kasav,#masav,#kuralv';
const AC_SHUT = ['Coin bazında kâr/zarar', 'Bakiye seyri', 'Bot notları', 'Emir günlüğü', 'OKX Global\'in içi', 'Küçük bakiyeler', 'Kayıt', 'Kaldıraç'];
const acMap = () => { try {
    return JSON.parse(localStore('masal_ac') || '{}') || {};
}
catch (e) {
    return {};
} };
let AC = acMap();
const AC_AL = '[data-al],.mjob';
const AC_TXT = new Set();
const acTitle = (h) => [...h.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim().replace(/ · .*/, '');
const acShutT = (t) => AC_SHUT.includes(t) || LANG !== 'tr' && AC_SHUT.some(x => tx(x) === t);
const acCls = (e, c, on) => { if (e.classList.contains(c) !== on)
    e.classList.toggle(c, on); };
const acChev = (p) => { if (!p.querySelector(':scope>.hac')) {
    const i = document.createElement('i');
    i.className = 'hac';
    i.innerHTML = ic('i-chev');
    p.appendChild(i);
} };
const acAttr = (e, k, v) => { if (e.getAttribute(k) !== v)
    e.setAttribute(k, v); };
function acKur() {
    document.querySelectorAll(AC_ROOT).forEach(root => {
        if (root.hidden)
            return;
        root.querySelectorAll('h2').forEach(h => {
            const M = [];
            for (let n = h.nextElementSibling; n && n.tagName !== 'H2' && !n.classList.contains('fv3'); n = n.nextElementSibling)
                M.push(n);
            const t = acTitle(h);
            if (!t || !M.length)
                return;
            const k = root.id + ':' + t, al = M.some(m => m.matches(AC_AL) || !!m.querySelector(AC_AL)), open = al || (k in AC ? !!AC[k] : !acShutT(t));
            acAttr(h, 'data-kal', al ? '1' : '');
            acAttr(h, 'data-ac', k);
            acAttr(h, 'role', 'button');
            acAttr(h, 'tabindex', '0');
            acAttr(h, 'aria-expanded', String(open));
            acChev(h);
            acCls(h, 'ach', true);
            acCls(h, 'ack', !open);
            M.forEach(m => acCls(m, 'acg', !open));
        });
    });
    document.querySelectorAll('#memev .agent,#masav .agent,#kuralForm .kmc,#kuralBody .kmc').forEach(c => {
        const b = c.querySelector('.ah2 b,.kmt b')?.textContent || '', k = 'k:' + b;
        const must = !!c.querySelector('.kmp,.kmq'), open = must || !!AC[k];
        acAttr(c, 'data-ac', k);
        acCls(c, 'acc1', true);
        acCls(c, 'ack', !open);
        const hd = c.classList.contains('kmc') ? c.querySelector('.kmh') : c;
        if (hd)
            acChev(hd);
    });
    document.querySelectorAll('#memev .xinfo,#viopv .xinfo').forEach(x => {
        const n = [...x.children].filter(e => !e.classList.contains('xmo')).length, k = 'x:' + (x.closest('main')?.id || ''), open = !!AC[k] || !!x.querySelector('.mmulk');
        let b = x.querySelector(':scope>.xmo');
        if (n <= 5) {
            b?.remove();
            acCls(x, 'xkis', false);
            return;
        }
        if (!b) {
            b = document.createElement('button');
            b.type = 'button';
            b.className = 'xmo';
            x.appendChild(b);
        }
        b.dataset.ac = k;
        acCls(x, 'xkis', !open);
        const h = `${open ? 'Daha az göster' : `${n - 4} satır daha`}${ic('i-chev')}`;
        if (b._h !== h) {
            b.innerHTML = h;
            b._h = h;
        }
    });
    document.querySelectorAll('.catt,.cday').forEach(c => {
        const k = 'k:' + (c.classList.contains('catt') ? 'dikkat' : 'gün'), al = c.matches(AC_AL), open = al || !(k in AC) || !!AC[k], hd = c.querySelector('.cah');
        if (!hd)
            return;
        acAttr(c, 'data-ac', k);
        acAttr(c, 'data-kal', al ? '1' : '');
        acCls(c, 'acc1', true);
        acCls(c, 'ack', !open);
        acChev(hd);
    });
    const fhs = [...document.querySelectorAll('main:not([hidden]) .mfeed .fr .fh')], fhn = fhs.filter(f => f.closest('.fr')._u == null);
    fhn.forEach(f => acCls(f, 'fop', false));
    fhn.map(f => [f, f.clientHeight, f.scrollHeight]).forEach(([f, c, h]) => { if (c)
        f.closest('.fr')._u = h > c + 2; });
    fhs.forEach(f => {
        const op = AC_TXT.has((f.textContent || '').slice(0, 60)), r = f.closest('.fr');
        acCls(f, 'fop', op);
        if (r._u) {
            acCls(r, 'fuz', true);
            acCls(r, 'ack', !op);
            acChev(r);
        }
    });
}
function acSet(k, open) { AC = acMap(); AC[k] = open ? 1 : 0; localStore('masal_ac', JSON.stringify(AC)); acKur(); }
document.addEventListener('click', e => {
    const t = e.target;
    const f = t.closest?.('.mfeed .fr');
    if (f && f.classList.contains('fuz') && !t.closest('button,a')) {
        const h = f.querySelector('.fh');
        if (h) {
            const k = (h.textContent || '').slice(0, 60);
            if (AC_TXT.has(k))
                AC_TXT.delete(k);
            else
                AC_TXT.add(k);
            acKur();
        }
        return;
    }
    const x = t.closest?.('.xmo');
    if (x) {
        acSet(x.dataset.ac, x.parentElement.classList.contains('xkis'));
        return;
    }
    if (t.closest?.('button,a,input,.live'))
        return;
    const h = t.closest?.('h2[data-ac]');
    if (h) {
        const o = h.classList.contains('ack');
        if (!o && h.dataset.kal) {
            toast('Uyarı varken bu bölüm kapanmaz');
            return;
        }
        acSet(h.dataset.ac, o);
        if (o)
            for (let n = h.nextElementSibling; n && n.tagName !== 'H2'; n = n.nextElementSibling) {
                const m = n;
                m.classList.add('acin');
                setTimeout(() => m.classList.remove('acin'), 260);
            }
        return;
    }
    const c = t.closest?.('.acc1[data-ac]');
    if (c && (c.classList.contains('ack') || t.closest('.ah2,.kmh,.hac,.ast,.cah'))) {
        if (c.dataset.kal && !c.classList.contains('ack')) {
            toast('Uyarı varken bu bölüm kapanmaz');
            return;
        }
        acSet(c.dataset.ac, c.classList.contains('ack'));
    }
});
document.addEventListener('keydown', e => { const h = e.target; if ((e.key === 'Enter' || e.key === ' ') && h.matches?.('h2[data-ac]')) {
    e.preventDefault();
    h.click();
} });
keepUp(acKur, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden'] });
