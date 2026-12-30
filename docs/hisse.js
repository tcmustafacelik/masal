"use strict";
const HS_DEF = { on: false, auto: true, gate: true, list: [], pct: 50, max_pos: 5, kripto_max: 5 };
const hsPct = () => { const v = hsSet(); if (!v.on || !v.list.length)
    return 0; const p = +v.pct; return !isFinite(p) ? 0.5 : p <= 0 ? 0 : Math.min(90, Math.max(10, p)) / 100; };
const hsSet = () => {
    const h = (orig || S?.settings)?.hisse, v = { ...HS_DEF, ...(h && typeof h === 'object' && !Array.isArray(h) ? h : {}) };
    v.list = Array.isArray(v.list) ? v.list.filter((x) => typeof x === 'string' && x) : [];
    v.manual = v.list;
    const pk = hsAuto();
    if (v.auto !== false && pk.length)
        v.list = pk;
    v.isAuto = v.auto !== false && pk.length > 0;
    return v;
};
const hsSec = () => { const h = S?.hsec; return h && typeof h === 'object' && h.r ? h : null; };
const hsBoth = (t) => Array.isArray(t) && +t[0] > 0 && +t[1] > 0;
const hsAuto = () => {
    const ak = (orig || S?.settings)?.alkac;
    if (!ak || ak.on !== false)
        return ['NVDA', 'TSM', 'AVGO', 'GOOGL', 'AAPL', 'MSFT', 'AMZN', 'META', 'TSLA', 'AMD', 'NFLX', 'COIN'];
    const h = hsSec(), r = h?.r || HS_TEST;
    return (h?.pick || []).filter((x) => typeof x === 'string' && x && (!r[x] || hsBoth(r[x]))).slice(0, 8);
};
const HS_TEST = {};
let HS_INS = [];
let HS_INS_T = 0;
async function hsTestLoad() {
    const h = hsSec();
    if (h) {
        for (const [k, v] of Object.entries(h.r))
            HS_TEST[k] = v;
        return;
    }
    if (Object.keys(HS_TEST).length)
        return;
    try {
        const j = await (await fetch('hisse_test.json?t=' + Math.floor(Date.now() / 3600_000))).json();
        for (const [k, v] of Object.entries(j?.r || {}))
            HS_TEST[k] = v;
    }
    catch (e) { }
}
async function hsLoad(force = false) {
    if (!HS_INS.length) {
        try {
            const c = JSON.parse(localStore('masal_hs_ins') || 'null');
            if (c && c.l) {
                HS_INS = c.l;
                HS_INS_T = c.t || 0;
            }
        }
        catch (e) { }
    }
    if (!force && HS_INS.length && Date.now() - HS_INS_T < 86400_000)
        return;
    try {
        const j = await (await fetch('https://www.okx.com/api/v5/public/instruments?instType=SWAP')).json();
        const l = (j?.data || []).filter((i) => i.instCategory === '3' && i.state === 'live' && /-USDT-SWAP$/.test(i.instId))
            .map((i) => ({ s: i.instId.split('-')[0], l: +i.lever || 0 })).sort((a, b) => a.s.localeCompare(b.s));
        if (l.length) {
            HS_INS = l;
            HS_INS_T = Date.now();
            localStore('masal_hs_ins', JSON.stringify({ t: HS_INS_T, l }));
        }
    }
    catch (e) { }
}
const hsLev = (s) => HS_INS.find(i => i.s === s)?.l || 0;
const hsBrk = () => {
    const a = (orig || S?.settings)?.alkac || S?.alkac;
    if (a && a.on !== false)
        return `${hrs(akSaved('hisse', 'look'))} sa · Al-kaç`;
    const h = S?.hsec, b = h && 'hbrk' in h ? h.hbrk : 48;
    return b ? `${b} sa · hisseye özel` : `${S?.kyen?.core?.brk_h || 36} sa · ortak`;
};
const hsIsStock = (s) => { const r = S?.hsec?.r; return hsSet().list.includes(s) || HS_INS.some(i => i.s === s) || !!(r && Object.prototype.hasOwnProperty.call(r, s)); };
const hsHold = () => { const a = (orig || S?.settings)?.alkac || S?.alkac; if (a && a.on !== false)
    return false; const v = hsSet(); return !!v.on && v.gate !== false && S?.hsec?.closed === true; };
const hsFwd = () => { const f = S?.hsec?.fwd; return !f ? 'ilk test sürüyor' : f.err ? 'yapılamadı; yeniden denenecek' : `${f.pnl >= 0 ? '+' : '−'}%${nf(Math.abs(+f.pnl || 0), 1)} · ${+f.weeks || 0} hafta · ${+f.n || 0} işlem`; };
function renderHisse() {
    const v = hsSet(), set = (orig || S?.settings), lvs = set?.lev || {}, R = liveF(S?.levr);
    const locked = !!S?.live_z && !pw, n = v.list.length, futOn = lvs.on !== false;
    const st = !v.on ? 'Kapalı' : !n ? 'Hisse seçilmedi' : !futOn ? 'Futures masası kapalı' : R?.dead ? 'Futures masası durdu' : R?.halt ? 'Bugün durdu: günlük zarar sınırı' : hsHold() ? 'Yeni giriş kapalı' : n + ' hisse izleniyor';
    const steps = [
        [n > 0, 'Hisseler', n ? n + (v.isAuto ? ' hisse · otomatik seçim' : ' hisse seçili') : 'izlenecek hisseleri seç', 'hsPick'],
    ].map(([ok, t, s, id]) => `<button type="button" class="vistep${ok ? ' ok' : ''}" id="${id}"><span>${ic(ok ? 'i-check' : 'i-list')}</span><div><b>${t}</b><small>${s}</small></div>${ic('i-chev')}</button>`).join('')
        + `<button type="button" class="hson${v.on ? ' on' : ''}" id="hsOn"><span>${ic('i-power')}</span><div><b>Masa ${v.on ? 'AÇIK' : 'KAPALI'}</b><small>${v.on ? (hsHold() ? 'ileriye dönük test artıda değil; yeni otomatik giriş yok' : 'sinyal gelince işlem açar') : 'yeni işlem açmaz'}</small></div><i class="track"><i></i></i></button>`;
    const tiles = n ? `<div class="hsgrid hsmine">${v.list.map((s) => hsTile(s, false)).join('')}</div>` : '';
    const info = `<div class="xfs"><div class="xinfo">
      <div class="hspct" id="hsPct" role="button">${ic('i-wallet')}<span>Hisse payı</span><b>${(() => { const p = hsPct(); return !v.on ? 'masa kapalı' : p ? `%${Math.round(p * 100)} · şu an ${U(futSplit()[1], 2)}` : 'Futures ile ortak'; })()} ›</b></div>
      <div class="hspct" id="hsMax" role="button">${ic('i-coins')}<span>Pozisyon hakkı</span><b>${hsPct() ? `${hsMx(v.max_pos)} hisse · ${hsMx(v.kripto_max)} kripto` : `ortak · toplam ${escH(lvs.max_pos ?? 8)}`} ›</b></div>
      <div>${ic('i-trend')}<span>Kırılım</span><b>${hsBrk()}</b></div>
      <div class="hspct" id="hsGate" role="button">${ic('i-shield')}<span>Test kapısı</span><b>${(() => { const a = (orig || S?.settings)?.alkac || S?.alkac; return a && a.on !== false ? 'Al-kaç açık · kapı yeni alımı kesmez' : v.gate !== false ? 'açık' : 'kapalı'; })()} ›</b></div>
      <div>${ic('i-trend')}<span>İleriye dönük test</span><b>${hsFwd()}</b></div>
      <div>${ic('i-layers')}<span>Kaldıraç</span><b>${escH(lvs.real_lev ?? 3)}x izole</b></div>
      <div>${ic('i-stop')}<span>Toplam zarar sınırı</span><b>${U(levRisk(lvs)[1], 2)} · ortak</b></div>
      <div>${ic('i-clock')}<span>İşlem saati</span><b>7/24 · hafta sonu yeni giriş yok</b></div></div></div>`;
    const pos = locked ? [] : (R?.positions || []).filter((p) => hsIsStock(p.sym));
    const fr = freshFx('hs', pos.map((p) => p.sym)), prow = pos.map((p) => levRow(p, fr(p.sym))).join(''), upl = pos.reduce((a, p) => a + (+p.pnl || 0), 0);
    const trades = locked ? [] : (R?.trades || []).filter((t) => hsIsStock(t.sym));
    return `${typeof cmdScoped === 'function' ? cmdScoped('hs') : ''}
    <h2 class="mh">${ic('i-trend')}Hisse vadelisi<span class="hsum">OKX Global · USDT</span></h2>
    <div class="card mdesk">
      <div class="vihd"><b>${st}</b><em class="${v.on ? 'on' : ''}">${v.on ? 'AÇIK' : 'KAPALI'}</em></div>
      <div class="visteps">${steps}</div>${tiles}${info}
      <p class="mnote">${ic('i-shield')}${(() => { const a = (orig || S?.settings)?.alkac || S?.alkac; return a && a.on !== false ? `Al-kaç açık: hisse ${hrs(akSaved('hisse', 'look'))} saatlik kırılımla alınır; ${akEnd('hisse')}. Günlük ve toplam zarar sınırı Futures ile ortak.` : 'Futures masasının stop, hedef ve korumaları geçerli (kırılım hisseye özel, haftada bir test edilir): zarar durdur borsada kayıtlı, günlük ve toplam zarar sınırı ortak. Hisse sınırı seçilen kaldıraçtan düşükse o kullanılır.'; })()}</p></div>
    ${jobCard('lev', true)}${prow ? `<h2 class="mh">${ic('i-coins')}Hisse pozisyonları<span class="hsum ${cls(upl)}">${pos.length} açık · ${sgnU(upl)}</span></h2><div class="card list gpos">${prow}</div><p class="hint" style="margin:6px 2px 0">Eklemek için satırdaki Ekle'ye, kapatmak için satırı sola kaydır. Yeni pozisyon için yukarıdaki hisse kutusuna dokun.</p>` : ''}
    ${v.on ? levFlow(true) : ''}${deskTrades('hstr', trades, 'lev', v.on ? 'Henüz kapanan hisse işlemi yok; sinyal gelince açılır' : '')}`;
}
function hsTile(s, on) {
    const t = HS_TEST[s], l = hsLev(s);
    const sub = [l ? l + 'x' : '', t ? (t[0] >= 0 ? '+' : '−') + '%' + nf(Math.abs(t[0]), 0) : ''].filter(Boolean).join(' · ');
    return `<button type="button" class="hst${on ? ' on' : ''}${t ? (t[0] > 0 && t[1] > 0 ? ' up' : t[0] < 0 ? ' dn' : '') : ''}" data-s="${escH(s)}">${cico(s + '-USDT')}<b>${escH(s)}</b><small>${sub || '—'}</small></button>`;
}
async function hsOpenPick() {
    const v = hsSet(), sel = new Set(v.list), sec = hsSec();
    let auto = v.auto !== false;
    await hsTestLoad();
    const tested = Object.keys(HS_TEST).length > 0;
    let F = 'all';
    const FL = [
        ['all', 'Tümü', () => true],
        ['sel', 'Seçili', s => sel.has(s)],
        ['test', 'Test artı', s => !!HS_TEST[s] && HS_TEST[s][0] > 0 && HS_TEST[s][1] > 0],
        ['x10', '≤10x', s => hsLev(s) > 0 && hsLev(s) <= 10],
        ['x20', '20x', s => hsLev(s) > 10 && hsLev(s) <= 25],
        ['x50', '50x+', s => hsLev(s) > 25],
    ];
    const draw = () => {
        const q = (document.getElementById('hsQ')?.value || '').trim().toUpperCase();
        const all = [...new Set([...v.list, ...HS_INS.map(i => i.s)])], fl = FL.find(f => f[0] === F)[2];
        document.querySelectorAll('#hsF [data-f]').forEach(b => b.classList.toggle('on', b.dataset.f === F));
        const l = all.filter(s => (!q || s.includes(q)) && fl(s)).sort((a, b) => (+sel.has(b) - +sel.has(a)) || ((HS_TEST[b]?.[0] ?? -1e9) - (HS_TEST[a]?.[0] ?? -1e9)) || a.localeCompare(b));
        const g = document.getElementById('hsAll');
        if (g)
            g.innerHTML = l.length ? l.map(s => hsTile(s, sel.has(s))).join('') : `<div class="empty" style="grid-column:1/-1">${ic('i-eye')}<div>${HS_INS.length ? 'Eşleşen hisse yok' : 'Hisse listesi OKX\'ten alınamadı; internet bağlantısını kontrol et'}</div></div>`;
        const c = document.getElementById('hsCnt');
        if (c)
            c.textContent = String(sel.size);
    };
    hsSheet('i-list', 'Hisse seçimi', `<div class="xfs">
    <p class="hint" style="margin-top:0">${HS_INS.length || 255} hisse ve fon. Kutudaki sayı en yüksek kaldıraç${tested ? ', yüzde Futures kuralının bu hissedeki 90 günlük geçmiş testi (yeşil: iki yarıda da artı)' : ''}. En çok 40 seçilir.</p>
    <button type="button" class="hson hsauto${auto ? ' on' : ''}" id="hsAuto"><span>${ic('i-refresh')}</span><div><b>Otomatik seçim</b><small>${S?.settings?.alkac?.on !== false ? 'Al-kaç açık: ölçülen likit 12 hisse izlenir; eski haftalık seçim kullanılmaz' : sec ? `haftada bir test · son: ${new Date(sec.ts * 1000).toLocaleDateString('tr-TR')} · ${hsAuto().length} hisse` : 'bot ilk testi yapınca devreye girer'}</small></div><i class="track"><i></i></i></button>
    <input class="inp" id="hsQ" type="search" autocomplete="off" spellcheck="false" placeholder="Ara: NVDA, TSLA, SPY…">
    <div class="hsf" id="hsF">${FL.filter(f => tested || f[0] !== 'test').map(f => `<button type="button" data-f="${f[0]}">${f[1]}</button>`).join('')}</div>
    <div class="hsbar">${tested ? `<button type="button" class="btn" id="hsRec">${ic('i-star')}Önerilenler</button>` : ''}<button type="button" class="btn" id="hsClr">${ic('i-del')}Temizle</button></div>
    <div class="hsgrid" id="hsAll"></div>
    <button class="btn primary xgo" id="hsSave">${ic('i-check')}Kaydet · <span id="hsCnt">${sel.size}</span> hisse</button></div>`);
    draw();
    document.getElementById('hsAuto').onclick = () => {
        auto = !auto;
        document.getElementById('hsAuto').classList.toggle('on', auto);
        if (auto && hsAuto().length) {
            sel.clear();
            hsAuto().forEach(s => sel.add(s));
        }
        else if (!auto) {
            sel.clear();
            v.manual.forEach((s) => sel.add(s));
        }
        draw();
    };
    if (!HS_INS.length) {
        await hsLoad(true);
        draw();
    }
    document.getElementById('hsQ').oninput = draw;
    document.getElementById('hsAll').onclick = e => {
        const b = e.target.closest('[data-s]');
        if (!b)
            return;
        const s = b.dataset.s;
        if (auto) {
            auto = false;
            document.getElementById('hsAuto').classList.remove('on');
        }
        if (sel.has(s))
            sel.delete(s);
        else if (sel.size >= 40) {
            toast('En çok 40 hisse seçilir');
            return;
        }
        else
            sel.add(s);
        b.classList.toggle('on', sel.has(s));
        const c = document.getElementById('hsCnt');
        if (c)
            c.textContent = String(sel.size);
    };
    const rec = document.getElementById('hsRec');
    if (rec)
        rec.onclick = () => {
            const r = Object.entries(HS_TEST).filter(([s, t]) => t[0] > 0 && t[1] > 0 && HS_INS.some(i => i.s === s)).sort((a, b) => b[1][0] - a[1][0]).slice(0, 12).map(x => x[0]);
            if (auto) {
                auto = false;
                document.getElementById('hsAuto').classList.remove('on');
            }
            r.forEach(s => { if (sel.size < 40)
                sel.add(s); });
            draw();
        };
    document.getElementById('hsF').onclick = e => { const b = e.target.closest('[data-f]'); if (b) {
        F = b.dataset.f;
        draw();
    } };
    document.getElementById('hsClr').onclick = () => {
        const q = document.getElementById('hsQ');
        if (q.value || F !== 'all') {
            q.value = '';
            F = 'all';
        }
        else {
            sel.clear();
            if (auto) {
                auto = false;
                document.getElementById('hsAuto').classList.remove('on');
            }
        }
        draw();
    };
    document.getElementById('hsSave').onclick = async () => {
        if (!token) {
            toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
            return;
        }
        const list = auto ? v.manual.slice(0, 40) : [...sel].slice(0, 40);
        const ok = await cloudPatch(o => { o.hisse = { ...HS_DEF, ...(o.hisse || {}), list, auto }; }, auto ? 'Hisse seçimi otomatik' : 'Hisse listesi güncellendi');
        if (ok) {
            hsClose();
            toast(auto ? 'Otomatik seçim açık: bot haftada bir test edip seçer' : list.length + ' hisse kaydedildi');
            hsDraw();
        }
        else
            toast('Kaydedilemedi, tekrar dene', patchWhy());
    };
}
async function hsToggle() {
    const v = hsSet();
    if (!v.on && !v.list.length) {
        toast('Önce izlenecek hisseleri seç');
        hsOpenPick();
        return;
    }
    if (!token) {
        toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
        return;
    }
    const on = !v.on;
    const ok = await cloudPatch(o => { o.hisse = { ...HS_DEF, ...(o.hisse || {}), on }; }, on ? 'Hisse masası açıldı' : 'Hisse masası kapatıldı');
    if (ok) {
        toast(on ? 'Hisse masası açıldı; sinyal gelince işlem açar' : 'Hisse masası kapatıldı; açık pozisyonlar kurallarıyla yönetilir');
        hsDraw();
    }
    else
        toast('Kaydedilemedi, tekrar dene', patchWhy());
}
function hsOpenPct() {
    const cur = Math.round((+hsSet().pct >= 0 ? +hsSet().pct : 50));
    const opts = [[0, 'Ortak', 'ayrım yok'], [25, '%25', 'çoğu kripto'], [50, '%50', 'yarı yarıya'], [75, '%75', 'çoğu hisse']];
    hsSheet('i-wallet', 'Hisse payı', `<div class="xfs"><p class="hint" style="margin-top:0">Futures parası iki keseye ayrılır: hisseler bu payla, kripto kalanla işlem açar; biri ötekinin parasını kullanmaz. Para ekledikçe iki kese birlikte büyür. Zarar sınırları ortak kalır.</p>
    <div class="hsf hspc">${opts.map(([p, n, d]) => `<button type="button" data-p="${p}" class="${p === cur ? 'on' : ''}"><b>${n}</b><small>${d}</small></button>`).join('')}</div></div>`);
    document.querySelectorAll('.hspc [data-p]').forEach(e => e.onclick = async () => {
        if (!token) {
            toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
            return;
        }
        const pct = +e.dataset.p;
        const ok = await cloudPatch(o => { o.hisse = { ...HS_DEF, ...(o.hisse || {}), pct }; }, 'Hisse payı: ' + (pct ? '%' + pct : 'ortak'));
        if (ok) {
            hsClose();
            toast(pct ? `Hisse payı %${pct}` : 'Hisse ve kripto ortak bütçe');
            hsDraw();
        }
        else
            toast('Kaydedilemedi, tekrar dene', patchWhy());
    });
}
function hsOpenGate() {
    const cur = hsSet().gate !== false;
    hsSheet('i-shield', 'Test kapısı', `<div class="xfs"><p class="hint" style="margin-top:0">${(() => { const a = (orig || S?.settings)?.alkac || S?.alkac; return a && a.on !== false ? 'Al-kaç açıkken bu kapı yeni hisse alımını kesmez. Kayıtlı seçim durur; Al-kaç kapanınca yeniden geçerli olur. Son sonuç: ' + hsFwd() + '.' : 'Açıkken bot yalnız ileriye dönük test artıdaysa yeni hisse alır. Son sonuç: ' + hsFwd() + '. Kapatırsan bot test zarardayken de gerçek parayla yeni hisse alır.'; })()}</p>
    <div class="hsf hspc hsmx">${[[true, 'Açık', 'önerilen'], [false, 'Kapalı', 'teste bakmaz']].map(([g, n, d]) => `<button type="button" data-g="${g ? 1 : 0}" class="${g === cur ? 'on' : ''}"><b>${n}</b><small>${d}</small></button>`).join('')}</div></div>`);
    document.querySelectorAll('.hspc [data-g]').forEach(e => e.onclick = async () => {
        if (!token) {
            toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
            return;
        }
        const gate = e.dataset.g === '1';
        const ok = await cloudPatch(o => { o.hisse = { ...HS_DEF, ...(o.hisse || {}), gate }; }, gate ? 'Hisse test kapısı açıldı' : 'Hisse test kapısı kapatıldı');
        if (ok) {
            hsClose();
            toast(gate ? 'Test kapısı açık' : 'Test kapısı kapalı: bot teste bakmadan alır');
            hsDraw();
        }
        else
            toast('Kaydedilemedi, tekrar dene', patchWhy());
    });
}
const hsMx = (x) => Math.min(10, Math.max(1, +x || 5));
function hsOpenMax() {
    if (!hsPct()) {
        toast('Önce hisse payını seç; ortak bütçede haklar da ortak');
        hsOpenPct();
        return;
    }
    const v = hsSet(), cur = { max_pos: hsMx(v.max_pos), kripto_max: hsMx(v.kripto_max) };
    const grp = (k, t) => `<div class="xlab">${t}</div><div class="hsf hspc hsmx">${[3, 4, 5, 6].map(n => `<button type="button" data-k="${k}" data-m="${n}" class="${n === cur[k] ? 'on' : ''}"><b>${n}</b><small>pozisyon</small></button>`).join('')}</div>`;
    hsSheet('i-coins', 'Pozisyon hakkı', `<div class="xfs"><p class="hint" style="margin-top:0">Hisseler ve kripto aynı anda en çok bu kadar pozisyon açar; biri ötekinin yerini doldurmaz. Pozisyon başına teminat kendi kesesinin bu sayıya bölünmüşü kadardır.</p>
    ${grp('max_pos', 'Hisse')}${grp('kripto_max', 'Kripto (Futures coinleri)')}</div>`);
    document.querySelectorAll('.hsmx [data-m]').forEach(e => e.onclick = async () => {
        if (!token) {
            toast('Önce Ayarlar\'dan GitHub bağlantısını kur');
            return;
        }
        const k = e.dataset.k, m = +e.dataset.m;
        const ok = await cloudPatch(o => { o.hisse = { ...HS_DEF, ...(o.hisse || {}), [k]: m }; }, (k === 'max_pos' ? 'Hisse' : 'Kripto') + ' pozisyon hakkı: ' + m);
        if (ok) {
            document.querySelectorAll(`.hsmx [data-k="${k}"]`).forEach(b => b.classList.toggle('on', b === e));
            toast(`${k === 'max_pos' ? 'Hisselerde' : 'Kriptoda'} en çok ${m} pozisyon`);
            hsDraw();
        }
        else
            toast('Kaydedilemedi, tekrar dene', patchWhy());
    });
}
function hsBind() {
    const b = (id, f) => { const e = document.getElementById(id); if (e)
        e.onclick = f; };
    b('hsGate', hsOpenGate);
    b('hsPct', hsOpenPct);
    b('hsMax', hsOpenMax);
    b('hsPick', hsOpenPick);
    b('hsOn', hsToggle);
    const m = document.querySelector('.hsmine');
    if (m)
        m.onclick = e => {
            const t = e.target.closest('[data-s]');
            const s = t?.dataset.s;
            const w = (S?.lev?.watch || []).find((x) => x.sym === s);
            if (s && (w || (S?.levr?.positions || []).some((x) => x.sym === s)))
                openLevOpen(s, w?.up === false ? -1 : 1);
            else if (s && hsShut())
                toast('ABD borsası kapalı: hisselerde yeni işlem açılmaz');
            else if (s)
                toast(hsSet().on ? 'Bu hisse bir sonraki turda izlenmeye başlar; birazdan tekrar dene' : 'Önce Hisse masasını aç');
            else
                hsOpenPick();
        };
}
function hsSheet(icon, title, html) {
    const q = document.getElementById('qsh');
    q.dataset.n = '';
    qHead(icon, 'Kapat');
    document.getElementById('qTitle').textContent = title;
    document.getElementById('qText').innerHTML = html;
    q.hidden = false;
}
const hsClose = () => { document.getElementById('qsh').hidden = true; };
function hsDraw() {
    if (typeof isGuest === 'function' && isGuest())
        return;
    const t = document.getElementById('dkViop'), h = hsSet();
    const R = typeof liveF === 'function' ? liveF(S?.levr) : null, hp = hsPct();
    const s = dkTxt(!h.on || !h.list.length ? 'kapalı' : R && hp > 0 ? (v => nf(v, Math.abs(v) > 0.005 && Math.abs(v) < 10 ? 2 : 0) + ' USDT')(+futSplit()[1] || 0) : h.list.length + ' hisse');
    if (t && t._t !== s) {
        t.textContent = s;
        t._t = s;
    }
    if (VIEW !== 'viop')
        return;
    if (!HS_INS.length)
        hsLoad().then(() => { if (HS_INS.length)
            hsDraw(); });
    if (!Object.keys(HS_TEST).length)
        hsTestLoad().then(() => { if (Object.keys(HS_TEST).length)
            hsDraw(); });
    const b = document.getElementById('viopBody');
    if (b && setH(b, renderHisse()))
        hsBind();
}
